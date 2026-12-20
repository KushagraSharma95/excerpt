"""Shared helpers of the live runner tests (this module holds no tests).

Runs are prepared from the synthetic datasets of conftest.py with a
synthetic filler and estimated counts, and run against the fake client with
a fake clock, so every test is offline and deterministic.
"""
from __future__ import annotations

import random
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from conftest import write_data

from excerptbench import costs, tokens
from excerptbench.live import journal as jn
from excerptbench.live import prepare as prep
from excerptbench.live import spec as specs
from excerptbench.live.fake import FakeClient, FakeClock, render
from excerptbench.live.runner import Runner

FILLER_WORDS = ("def class return value index node graph token cache read write import self "
                "args kwargs result items count total parse render load save path line text").split()
QASPER_TRAIN = ("qasper", "train")
QASPER_DEV = ("qasper", "dev")
CQA_TRAIN = ("conditionalqa", "train")


def filler(files: int = 40, lines: int = 60, seed: int = 5) -> List[Tuple[str, str]]:
    """Deterministic source-like files: (name, text)."""
    rng = random.Random(seed)
    out = []
    for i in range(files):
        body = "\n".join("    " * (j % 3) + " ".join(rng.choice(FILLER_WORDS) for _ in range(10))
                         for j in range(lines))
        out.append((f"src/module_{i}.py", body))
    return out


def block(name: str = "haiku-3k", model: str = "claude-haiku-5-5", context: int = 3000,
          corpora: Sequence[Tuple[str, str]] = (QASPER_TRAIN,), arms: Sequence[str] = specs.ARMS,
          questions: int = 1, later: int = 2, **kw: Any) -> specs.Block:
    return specs.Block(name, model, specs.MODELS[model], context, tuple(corpora), tuple(arms),
                       questions, later, **kw)


def make_run(tmp_path: Path, blocks: Sequence[specs.Block], name: str = "t", data: Optional[Path] = None,
             fill: Optional[List[Tuple[str, str]]] = None, run_dir: str = "run",
             **spec_kw: Any) -> prep.Run:
    """Prepare a run directory with estimated counts and load it."""
    if data is None:
        data = tmp_path / "data"
        if not data.exists():
            write_data(data)
    spec = specs.RunSpec(name, "test", tuple(blocks), **spec_kw)
    prep.prepare(spec, data, tmp_path / run_dir, fill if fill is not None else filler(), "estimate")
    return prep.load(tmp_path / run_dir)


def make_runner(run: prep.Run, client: Optional[FakeClient] = None, cap: float = 10.0, workers: int = 1,
                clock: Optional[FakeClock] = None, out: Optional[List[str]] = None,
                **kw: Any) -> Tuple[Runner, FakeClient, FakeClock]:
    clock = clock or (client.clock if client is not None else FakeClock())
    client = client or FakeClient(clock=clock)
    lines = out if out is not None else []
    r = Runner(run, client, cap, workers=workers, clock=clock, out=lines.append, pulse_thread=False, **kw)
    return r, client, clock


def records(run_dir: Path) -> List[jn.Record]:
    return jn.read(run_dir)


def of(recs: Sequence[jn.Record], rtype: str) -> List[Any]:
    return [r for r in recs if r.type == rtype]


def sessions_by_id(recs: Sequence[jn.Record]) -> Dict[str, Dict[str, Any]]:
    """Per session id: its start, end, calls and tools."""
    out: Dict[str, Dict[str, Any]] = {}
    for r in recs:
        if r.type == "session_start":
            out[r.session] = {"start": r, "end": None, "calls": [], "tools": []}
        elif r.type == "session_end":
            out[r.session]["end"] = r
        elif r.type == "call" and r.session is not None:
            out[r.session]["calls"].append(r)
        elif r.type == "tool":
            out[r.session]["tools"].append(r)
    return out


def message_tokens(message: Dict[str, Any], count: Any = tokens.count) -> int:
    """Tokens of one message as the fake counts it."""
    return sum(count(b.text) for b in render({"messages": [message]}))


def prefix_tokens(request: Dict[str, Any], count: Any = tokens.count) -> int:
    return sum(count(b.text) for b in render({"tools": request["tools"], "system": request["system"],
                                              "messages": []}))


def session_requests(client: FakeClient, nonce: str) -> List[Tuple[Dict[str, Any], Any]]:
    """(request, response) pairs of one session that got a response, in order."""
    out = []
    for e in client.log:
        first = e["request"]["messages"][0]["content"]
        if e["response"] is not None and isinstance(first, str) \
                and first.startswith(f"[request {nonce}]"):
            out.append((e["request"], e["response"]))
    return out


def exact_usd(units: Fraction, profile: str) -> Fraction:
    return units * Fraction(str(costs.PROFILES[profile].usd_per_mtok)) / 1000000
