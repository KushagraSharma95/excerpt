"""Ledger agreement: what the runner meters equals costs.bill for the same token sizes, exactly."""
from __future__ import annotations

from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, List

import pytest
from test_live_support import (CQA_TRAIN, QASPER_TRAIN, block, filler, make_run, make_runner,
                               message_tokens, prefix_tokens, records, session_requests,
                               sessions_by_id)

from excerptbench import costs
from excerptbench.costs import Call, bill
from excerptbench.live import meter
from excerptbench.live.fake import FakeClient, FakeClock

BIG_FILLER = filler(files=90, lines=100)  # about 140000 tokens


def _run(tmp_path: Path, blk: Any, fill: Any = None) -> Dict[str, Any]:
    run = make_run(tmp_path, [blk], fill=fill)
    client = FakeClient(clock=FakeClock(), follow_up=0.5, out_tool=280, out_answer=310, out_later=140)
    r, client, _ = make_runner(run, client)
    assert r.run() == 0
    return {"run": run, "client": client, "recs": records(run.run_dir)}


def _check_sessions(res: Dict[str, Any], profile_name: str) -> List[List[Fraction]]:
    """Check every session against the ledger; returns the tier factors per session."""
    p = costs.PROFILES[profile_name]
    exact = p.exact()
    prefix_records = [r for r in res["recs"] if r.type == "prefix" and r.source == "warmup"]
    factors = []
    sessions = sessions_by_id(res["recs"])
    assert sessions
    for sid, s in sessions.items():
        assert s["end"].status == "ok", sid
        pairs = session_requests(res["client"], s["start"].nonce)
        calls = s["calls"]
        assert len(pairs) == len(calls) >= 3
        # The ledger from the token sizes of what was sent and returned.
        ledger = [Call(message_tokens(req["messages"][-1]), resp.usage["output_tokens"],
                       carry=message_tokens({"role": "assistant", "content": resp.content}))
                  for req, resp in pairs]
        cached = prefix_tokens(pairs[0][0])
        b = bill(ledger, exact, cached)
        units = []
        for line, call in zip(b.lines, calls):
            m = meter.price(call.usage, p)
            assert call.usage["input_tokens"] == 0
            assert (line.prompt, line.cache_read, line.cache_write, line.output) == (
                call.prompt_tokens, call.usage["cache_read_input_tokens"],
                call.usage["cache_creation_input_tokens"], call.output_tokens)
            assert line.cost == m.units
            assert call.units == pytest.approx(float(m.units), rel=1e-12)
            assert call.usd == p.usd(m.units)
            units.append(m.units)
        assert b.total == sum(units)
        assert s["end"].usd == pytest.approx(p.usd(b.total), rel=1e-12, abs=1e-15)
        # The same ledger from the journal alone: the warm-up's prefix size and each call's prompt.
        family = s["start"].key["family"]
        journal_prefix = [r.prefix_tokens for r in prefix_records if r.family == family][0]
        assert journal_prefix == cached
        prompts = [c.prompt_tokens for c in calls]
        news = [prompts[0] - cached] + [b2 - a2 for a2, b2 in zip(prompts, prompts[1:])]
        again = bill([Call(n, c.output_tokens, carry=0) for n, c in zip(news, calls)], exact, cached)
        assert again.total == b.total
        # Truncated after t later calls: the lookup calls and the first t later calls.
        later = s["start"].key["later"]
        for t in range(later + 1):
            kept = [c for c in calls if c.purpose == "lookup" or c.later_index <= t]
            assert kept == calls[:len(kept)]
            truncated = bill(ledger[:len(kept)], exact, cached).total
            assert sum(c.usd for c in kept) == pytest.approx(p.usd(truncated), rel=1e-12, abs=1e-15)
        assert [c.later_index for c in calls if c.purpose == "later"] == list(range(1, later + 1))
        factors.append([Fraction(str(c.tier_factor)) for c in calls])
    return factors


@pytest.mark.parametrize("model", ["claude-sonnet-5-5", "claude-fable-5-2", "claude-haiku-5-5"])
def test_metered_sessions_equal_the_ledger(tmp_path, model):
    blk = block(name="b", model=model, context=3000, corpora=(QASPER_TRAIN, CQA_TRAIN), later=3)
    res = _run(tmp_path, blk)
    factors = _check_sessions(res, blk.profile)
    assert len(factors) == 8 and all(f == 1 for fs in factors for f in fs)
    # follow-up reads happened in some sessions and not in others
    lookups = {len([c for c in s["calls"] if c.purpose == "lookup"])
               for s in sessions_by_id(res["recs"]).values()}
    assert len(lookups) > 1


def test_haiku_tier_above_the_threshold(tmp_path):
    blk = block(name="b", context=101000, later=2)
    res = _run(tmp_path, blk, BIG_FILLER)
    factors = _check_sessions(res, "haiku-5.5")
    assert all(f == 5 for fs in factors for f in fs)


def test_haiku_session_crossing_the_threshold(tmp_path):
    blk = block(name="b", context=99600, later=3)
    res = _run(tmp_path, blk, BIG_FILLER)
    factors = _check_sessions(res, "haiku-5.5")
    for fs in factors:  # every session starts below the threshold and ends above it
        assert fs[0] == 1 and fs[-1] == 5
