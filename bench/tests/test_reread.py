"""The reread stage: its definitions on hand-made questions, its decisions and costs against predict under the
pair (0, 1), the tuned threshold, the rates of a synthetic session study, the corners, the whole stage on
synthetic runs against a recomputation on the ledger, the report, the manifest entry and determinism, and each
refusal."""
from __future__ import annotations

import bisect
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Dict, List, Tuple

import pytest

from excerptbench import confirm, costs, files, predict, reread, sensitivity, token_scale
from excerptbench.__main__ import STAGES, _code_state, main
from excerptbench.cc import analyse, cli, forecast
from excerptbench.cc import plan as plans
from excerptbench.files import InputError, clean, read_jsonl, write_jsonl
from excerptbench.report import ci, num, pct
from excerptbench.stats import Bootstrap
from test_cc_forecast import record, table_file, write_export
from test_cc_support import MODEL
# confirmed, pilot and few_resamples are fixtures: pytest finds them by name in this module.
from test_confirm import (NEAR, RESAMPLES, avg, confirmed, digest, few_resamples, leaves, on_ledger, pilot,
                          rich_rows, table_rows)
from test_hygiene import BENCH
from test_sensitivity import by_a, worst_of
from test_token_scale import (NOTE, assert_clean_text, copy_of, cut_points, edited, interval_by_hand, opened,
                              passage_by_hand, refused, run_of_rows, scenario_questions, typical_of)

STAGE = "reread"
OUTPUTS = (reread.SUMMARY, reread.REPORT)
BARS = {"dataset": "qasper", "test_split": "test"}  # what the study's checks take from the bars
A1 = "break-even, blind"  # the policy of bar A1 in test_confirm's HYPOTHESES

# ---------------------------------------------------------------- a synthetic session study

# Per split, qid: (document, file tokens, tokens of the bm25-nodes@4 row, offline hit).
TRAIN = {"cA": ("dA", 3000, 800, True), "cB": ("dB", 5000, 900, False), "cC": ("dC", 2500, 700, True),
         "cD": ("dD", 8000, 1200, False), "cE": ("dE", 4000, 1000, True), "cF": ("dF", 6000, 900, False),
         "cG": ("dG", 7000, 1100, False)}
TEST = {f"t{i}": (f"e{i}", 1500 + 700 * i, 400 + 60 * i, hit)
        for i, hit in enumerate((True, False, True, False, False, True, False, True, True, False), 1)}
# Calibration sessions, qid: (whole arm usable, passage arm usable, the passage session's tool calls, whole file
# by the end). cE's whole session and cG's passage session failed.
CALIBRATION = {"cA": (True, True, 1, False), "cB": (True, True, 2, True), "cC": (True, True, 2, False),
               "cD": (True, True, 2, False), "cE": (False, True, 2, True), "cF": (True, True, 2, True),
               "cG": (True, False, 1, False)}
# Main sessions, qid: (whole arm usable, the passage session's first read, whole file by the end, reads). t7's
# whole session failed; t5's first read was the whole file, t6 had none and t8's was not judged.
MAIN = {"t1": (True, {"whole": False, "hit": True}, False, 1),
        "t2": (True, {"whole": False, "hit": False}, True, 2),
        "t3": (True, {"whole": False, "hit": False}, True, 3),
        "t4": (True, {"whole": False, "hit": True}, False, 2),
        "t5": (True, {"whole": True, "hit": True}, True, 1),
        "t6": (True, None, False, 0),
        "t7": (False, {"whole": False, "hit": False}, True, 2),
        "t8": (True, {"whole": False, "hit": None}, True, 2),
        "t9": (True, {"whole": False, "hit": True}, False, 2),
        "t10": (True, {"whole": False, "hit": False}, False, 2)}
# What each counted pair gives on this study, worked out from the tables above: (events after a hit, hits, events
# after a miss, misses).
COUNTS = {
    # The usable passage sessions with a read, cE's included (forecast.parameters needs no complete pair): a
    # second tool call after cC and cE of the hits cA, cC, cE, and after each of the misses cB, cD, cF.
    reread.TOLD_SHARES: (2, 3, 3, 3),
    # The complete pairs only (neither cE nor cG): whole by the end after none of cA, cC and after cB, cF of cB,
    # cD, cF.
    reread.TOLD_RATES: (0, 2, 2, 3),
    # The complete pairs (not t7) by the hit of the predictions: t3, t8 of t1, t3, t6, t8, t9; t2, t5 of t2, t4,
    # t5, t10.
    reread.WHOLE_OFFLINE: (2, 5, 2, 4),
    # B3's sessions (not t5, t6, t8 either) by first_read.hit: none of t1, t4, t9; t2, t3 of t2, t3, t10.
    reread.WHOLE_LIVE: (0, 3, 2, 3),
    # Reads above 1: t3, t8, t9 of the hits; t2, t4, t10 of the misses.
    reread.FURTHER_OFFLINE: (3, 5, 3, 4),
}


def plan_of(kind: str, split: str, questions: dict, dataset: str = "qasper", model: str = MODEL) -> dict:
    """A plan of both arms of each question, whole first."""
    sessions = [{"n": 2 * i + j, "qid": q, "doc_id": doc, "arm": arm, "stratum": 0, "file_tokens": f}
                for i, (q, (doc, f, _, _)) in enumerate(questions.items()) for j, arm in enumerate(("whole", "nodes"))]
    plan = {"protocol": "cc-1", "kind": kind, "seed": 1, "dataset": dataset, "split": split, "model": model,
            "thresholds": [0, 0], "sessions": sessions}
    plans.validate(plan)
    return plan


def session(qid: str, arm: str, tokens: int, usable: bool, tools: int, **kw) -> dict:
    """An export record: one call per tool call and one for the answer, the first tool result of about `tokens`."""
    return record(qid, arm, "ok" if usable else "error", calls=[(2, 690, 0, 3268, 100)] * (tools + 1),
                  tools=["read_file"] + ["read_more"] * (tools - 1) if tools else [],
                  tool_tokens=[tokens + 15] + [400] * (tools - 1) if tools else [], **kw)


def build_study(root: Path, train: dict = TRAIN, test: dict = TEST, calibration: dict = CALIBRATION,
                sessions: dict = MAIN, dataset: str = "qasper") -> Path:
    """A session study laid out in `root` as the stage reads it, with its parameters, predictions and analysis
    written by the cc commands themselves."""
    def at(name: str) -> Path:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        return root / name

    table = {split: {q: {"doc_id": d, "file_tokens": f, "nodes_tokens": n, "hit": h, "strict": h}
                     for q, (d, f, n, h) in questions.items()}
             for split, questions in (("train", train), ("test", test))}
    offline = table_file(at(reread.OFFLINE), table)
    at(reread.CALIBRATION_PLAN).write_text(plans.dumps(plan_of("calibration", "train", train, dataset)), "utf-8")
    at(reread.MAIN_PLAN).write_text(plans.dumps(plan_of("main", "test", test, dataset)), "utf-8")
    write_export(at(reread.CALIBRATION_EXPORT), [
        r for q, (whole, nodes, tools, end) in calibration.items()
        for r in (session(q, "whole", train[q][1], whole, 1, whole_by_end=True),
                  session(q, "nodes", train[q][2], nodes, tools, whole_by_end=end))])
    assert cli.main(["params", "--export", str(root / reread.CALIBRATION_EXPORT), "--plan",
                     str(root / reread.CALIBRATION_PLAN), "--offline", str(offline), "--out",
                     str(at(reread.PARAMS))]) == 0
    assert cli.main(["predict", "--plan", str(root / reread.MAIN_PLAN), "--offline", str(offline), "--params",
                     str(root / reread.PARAMS), "--out", str(root / reread.PREDICTIONS)]) == 0
    sha = digest(root / reread.PREDICTIONS / forecast.MANIFEST)
    write_export(at(reread.MAIN_EXPORT), [
        r for q, (whole, first, end, reads) in sessions.items()
        for r in (session(q, "whole", test[q][1], whole, 1, first_read={"whole": True, "hit": True},
                          whole_by_end=True, manifest_sha256=sha),
                  session(q, "nodes", test[q][2], True, reads, first_read=first, whole_by_end=end,
                          manifest_sha256=sha))])
    assert cli.main(["analyse", "--export", str(root / reread.MAIN_EXPORT), "--plan", str(root / reread.MAIN_PLAN),
                     "--predictions", str(root / reread.PREDICTIONS), "--out", str(root / "analysis" / "main"),
                     "--resamples", "20"]) == 0
    return root


@pytest.fixture(scope="module")
def study(tmp_path_factory) -> Path:
    return build_study(tmp_path_factory.mktemp("study") / "study")


@pytest.fixture
def own_study(study, tmp_path) -> Path:
    """A test's own copy of the study."""
    return Path(shutil.copytree(study, tmp_path / "study"))


@pytest.fixture(scope="module")
def rich(study, tmp_path_factory):
    """A run with seed 5 on rows of test_confirm's rich_rows (seed 3), with the study: its directory, its rows and
    the stage's results, unrounded."""
    rows = [dict(r, tokens=sum(r["call_tokens"])) for r in rich_rows(3, cal_docs=40, test_docs=20)]
    out = tmp_path_factory.mktemp("rich") / "run"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(predict, "RESAMPLES", RESAMPLES)
        run_of_rows(rows, out, 5, 1.15)
        return out, rows, reread.run(out, study)


def loaded(out: Path, name: str) -> dict:
    return json.loads((out / name).read_text(encoding="utf-8"))


def pairs_of(result: dict) -> Dict[str, Tuple[float, float]]:
    """Each pair of a result by name, as (r_hit, r_miss)."""
    return {r["name"]: (r["rate_hit"], r["rate_miss"]) for r in result["rates"]}


# ---------------------------------------------------------------- 1. the definitions on hand-made questions

def outcome(doc: str, f: int, calls: Tuple[int, ...], hit: bool) -> predict.Outcome:
    return predict.Outcome(doc, f, calls, hit, min(f, sum(calls)))


class HandCalibration:
    """A calibration with chosen values: the overall miss rate, each test question's binned miss rate and the miss
    rate of the size group of each file size."""

    def __init__(self, outs: List[predict.Outcome], q: float, binned: Dict[str, float], by_size: Dict[int, float]):
        self.outs, self.q, self.binned, self.by_size = outs, q, binned, by_size

    def binned_q(self, o: predict.Outcome) -> float:
        return self.binned[o.doc_id]

    def blind(self, f: int) -> tuple:
        return (), 0.0, self.by_size[f]


def hand_made() -> SimpleNamespace:
    """Three test questions, x (a hit), y and z (misses), and three calibration questions, each with chosen costs
    w, c0 and c1 (the whole read, the reader's calls, those calls and the follow-up call), and for each test
    question the chosen costs of the blind rule's typical session without and with its follow-up call: what
    reread.Priced holds."""
    outs = [outcome("x", 1000, (300,), True), outcome("y", 5000, (900,), False), outcome("z", 900, (850,), False)]
    cal = [outcome("c1", 800, (200,), True), outcome("c2", 2000, (500,), False), outcome("c3", 6000, (900,), True)]
    return SimpleNamespace(
        outs=outs, cal=HandCalibration(cal, 0.5, {"x": 0.2, "y": 0.9, "z": 0.05}, {1000: 0.4, 5000: 0.7, 900: 0.2}),
        test=[(100.0, 40.0, 130.0), (300.0, 120.0, 400.0), (90.0, 85.0, 170.0)],
        calibration=[(80.0, 30.0, 100.0), (150.0, 60.0, 200.0), (400.0, 100.0, 450.0)],
        blind=[(50.0, 140.0), (130.0, 420.0), (80.0, 160.0)])


def test_the_probability_of_a_follow_up_call_mixes_the_two_rates_by_the_miss_rate():
    for q in (0.0, 0.05, 0.25, 0.3, 0.5, 0.7, 1 / 3, 1.0):
        assert reread.follow_up(q, (0.0, 0.0)) == 0.0
        assert reread.follow_up(q, (1.0, 1.0)) == pytest.approx(1.0, abs=1e-15)
        assert reread.follow_up(q, (0.0, 1.0)) == q  # exactly: the miss rate, as the main scenario takes it
        assert reread.follow_up(q, (1.0, 0.0)) == 1 - q
    assert reread.follow_up(0.25, (0.5, 0.75)) == 0.25 * 0.75 + 0.75 * 0.5 == 0.5625
    assert reread.follow_up(0.5, (0.2, 0.6)) == pytest.approx(0.4)


def test_a_passage_read_is_charged_at_the_rate_of_its_offline_judgement():
    hit, miss = outcome("h", 1000, (300,), True), outcome("m", 1000, (300,), False)
    assert reread.charged(hit, 40.0, 130.0, (0.25, 0.75)) == 0.75 * 40 + 0.25 * 130 == 62.5
    assert reread.charged(miss, 40.0, 130.0, (0.25, 0.75)) == 0.25 * 40 + 0.75 * 130 == 107.5
    assert reread.charged(hit, 40.0, 130.0, reread.FROZEN) == 40.0  # as predict.Prices.inner: no follow-up call
    assert reread.charged(miss, 40.0, 130.0, reread.FROZEN) == 130.0  # and one after a miss
    assert reread.charged(hit, 40.0, 130.0, (0.0, 0.0)) == reread.charged(miss, 40.0, 130.0, (0.0, 0.0)) == 40.0
    assert reread.charged(hit, 40.0, 130.0, (1.0, 1.0)) == reread.charged(miss, 40.0, 130.0, (1.0, 1.0)) == 130.0
    assert reread.charged(hit, 40.0, 130.0, (1.0, 0.0)) == 130.0
    assert reread.charged(miss, 40.0, 130.0, (1.0, 0.0)) == 40.0


def test_the_rules_told_a_pair_decide_and_pay_as_worked_out_by_hand():
    s = hand_made()
    told = {
        # q' = q for every rule. Break-even: x 40 + 90 * 0.5 = 85 < 100 and y 120 + 280 * 0.5 = 260 < 300 read in
        # part, z 85 + 85 * 0.5 = 127.5 is not below 90. Binned: x 40 + 90 * 0.2 = 58 < 100, y 120 + 280 * 0.9 =
        # 372, z 85 + 85 * 0.05 = 89.25 < 90. Blind: x 50 + 90 * 0.4 = 86 < 100, y 130 + 290 * 0.7 = 333, z 80 +
        # 80 * 0.2 = 96. The tuned threshold is 0 (see the tuned-threshold test).
        reread.FROZEN: {"tuned threshold": [False] * 3, "break-even": [False, False, True],
                        "break-even, binned q": [False, True, False], "break-even, blind": [False, True, True]},
        # q' = 0.5 + 0.5 q. Break-even: 0.75 for all: x 107.5, y 330, z 148.75, each at least w. Binned: x 0.6 gives
        # 94 < 100, y 0.95 and z 0.525 do not. Blind: x 0.7 gives 113, y 0.85 and z 0.6 neither. Theta 2000.
        (0.5, 1.0): {"tuned threshold": [True, False, True], "break-even": [True] * 3,
                     "break-even, binned q": [False, True, True], "break-even, blind": [True] * 3},
    }
    fixed = {"always whole": [True] * 3, "always inner": [False] * 3, "whole up to 1,200": [True, False, True],
             "whole up to 4,000": [True, False, True], "share rule 0.8": [False, False, True]}  # z: 850 >= 720
    for pair, want in told.items():
        assert reread.decisions(s, pair) == dict(fixed, **want)
    # Charged at (0.25, 0.75): x pays 0.75 * 40 + 0.25 * 130 = 62.5, y 0.25 * 120 + 0.75 * 400 = 330 and z 0.25 *
    # 85 + 0.75 * 170 = 148.75 when read in part, and w (100, 300, 90) when read whole.
    cost = reread.question_costs(s, reread.decisions(s, (0.5, 1.0)), (0.25, 0.75))
    assert list(cost) == list(predict.POLICIES)
    assert cost == {"always whole": [100.0, 300.0, 90.0], "always inner": [62.5, 330.0, 148.75],
                    "whole up to 1,200": [100.0, 330.0, 90.0], "whole up to 4,000": [100.0, 330.0, 90.0],
                    "share rule 0.8": [62.5, 330.0, 90.0], "tuned threshold": [100.0, 330.0, 90.0],
                    "break-even": [100.0, 300.0, 90.0], "break-even, binned q": [62.5, 300.0, 90.0],
                    "break-even, blind": [100.0, 300.0, 90.0], "hindsight oracle": [62.5, 300.0, 90.0]}
    # The oracle pays the smaller of w and the cost charged at the charged pair, whatever the rules were told.
    assert reread.question_costs(s, reread.decisions(s, (0.5, 1.0)), reread.FROZEN)[predict.ORACLE] == [
        40.0, 300.0, 90.0]


def test_the_tuned_threshold_under_a_pair_is_the_cheapest_candidate_and_the_smallest_on_a_tie():
    s = hand_made()

    def total(theta: int, pair: Tuple[float, float]) -> float:
        """The calibration questions' total cost of `whole up to theta`, each passage read charged at the pair."""
        out = 0.0
        for o, (w, c0, c1) in zip(s.cal.outs, s.calibration):
            r = pair[0] if o.hit else pair[1]
            out += w if o.f <= theta else (1 - r) * c0 + r * c1
        return out

    # (0, 1): 0 and 2000 tie at 30 + 200 + 100 = 80 + 150 + 100 = 330; (0.5, 1): 540, 555, 505, 630; (1, 1): 750,
    # 730, 680, 630; (0, 0): 190, 240, 330, 630; (0.25, 0.75): 400, 432.5, 417.5, 630.
    for pair, want in ((reread.FROZEN, 0), ((0.5, 1.0), 2000), ((1.0, 1.0), 6000), ((0.0, 0.0), 0),
                       ((0.25, 0.75), 0)):
        totals = {t: total(t, pair) for t in (0, 800, 2000, 6000)}
        assert reread.tuned_theta(s.cal.outs, s.calibration, pair) == want == min(totals, key=lambda t: (totals[t], t))
    assert total(0, reread.FROZEN) == total(2000, reread.FROZEN) == 330
    # Questions of one file size are one candidate: after the first of these two whole is cheaper by 40, after both
    # dearer by 40, so 1000 does not win; with the second cheaper whole too, it does.
    same = [outcome("a", 1000, (100,), True), outcome("b", 1000, (100,), True)]
    assert reread.tuned_theta(same, [(10.0, 50.0, 60.0), (100.0, 20.0, 30.0)], reread.FROZEN) == 0
    assert reread.tuned_theta(same, [(10.0, 50.0, 60.0), (20.0, 30.0, 40.0)], reread.FROZEN) == 1000


# ---------------------------------------------------------------- 2. under (0, 1), predict's decisions and costs

def generated(seed: int) -> List[tuple]:
    """Each inner reader's test outcomes and calibration on rows of test_confirm's rich_rows."""
    rows = rich_rows(seed, cal_docs=40, test_docs=12)
    return [(predict.outcomes(rows, "qasper", "test", reader),
             predict.Calibration(predict.outcomes(rows, "qasper", "train", reader)))
            for reader in ("bm25-nodes@4", "bm25-passages@4x2", "grep-2call")]


def test_under_the_frozen_pair_each_decision_and_cost_is_predict_s_question_by_question():
    seen = set()
    for test, cal in generated(11) + generated(12):
        for name in costs.CACHED:
            for c, t, a in predict.regimes()[::4]:
                g, p = costs.Regime(c, t, a), costs.PROFILES[name]
                s = reread.Priced(test, cal, g, p)
                whole = reread.decisions(s, reread.FROZEN)
                cost = reread.question_costs(s, whole, reread.FROZEN)
                per, theta, _ = predict.policy_costs(test, cal, g, p)
                assert reread.tuned_theta(cal.outs, s.calibration, reread.FROZEN) == theta == predict.tuned_theta(
                    cal.outs, g, p)
                for k in predict.POLICIES:
                    assert cost[k] == [x[0] for x in per[k]], k  # exactly
                    if k != predict.ORACLE:
                        assert whole[k] == [x[1] for x in per[k]], k
                    seen.update((k, x[1]) for x in per[k])
    # Every policy that decides reads whole somewhere and in part somewhere.
    assert {(k, d) for k in predict.POLICIES[2:] for d in (True, False)} <= seen


def test_each_policy_s_cost_is_linear_in_each_charged_rate_and_the_oracle_is_never_above_any_policy():
    test, cal = generated(13)[0]
    s = reread.Priced(test, cal, costs.Regime(50000, 10, 150), costs.PROFILES["haiku-5.5"])
    for told in ((0.2, 0.7), reread.FROZEN, (0.9, 0.1)):
        whole = reread.decisions(s, told)
        for fixed in (0.0, 0.4, 1.0):
            for side in (0, 1):
                def at(r: float) -> Dict[str, List[float]]:
                    return reread.question_costs(s, whole, (r, fixed) if side == 0 else (fixed, r))

                lo, hi, mid = at(0.0), at(1.0), at(0.3)
                for k in predict.POLICIES[:-1]:
                    assert mid[k] == pytest.approx([0.7 * x + 0.3 * y for x, y in zip(lo[k], hi[k])], rel=1e-12)
                    assert files.mean(mid[k]) == pytest.approx(0.7 * files.mean(lo[k]) + 0.3 * files.mean(hi[k]),
                                                               rel=1e-12)
        for charged in ((0.0, 0.0), (0.3, 0.8), (1.0, 1.0), reread.FROZEN):
            cost = reread.question_costs(s, whole, charged)
            for i in range(len(test)):
                assert cost[predict.ORACLE][i] <= min(cost[k][i] for k in predict.POLICIES)
            assert all(files.mean(cost[predict.ORACLE]) <= files.mean(cost[k]) for k in predict.POLICIES)


# ---------------------------------------------------------------- 3. the rates of a synthetic study

def test_the_rates_count_the_passage_sessions_of_complete_pairs_by_offline_and_by_live_judgement(study):
    record_, rates, compared = reread._study(study, BARS)
    assert [r["name"] for r in rates] == list(reread.DECISION) + list(reread.CHARGED)
    assert [r["role"] for r in rates] == ["decision"] * 3 + ["charged"] * 4
    for r in rates:
        if r["name"] in (reread.AS_FROZEN, reread.MAIN_SCENARIO):
            assert (r["rate_hit"], r["rate_miss"]) == (0.0, 1.0) and r["plan"] is None
            assert all(r[k] is None for k in ("hits", "hit_events", "misses", "miss_events", "rate_hit_interval",
                                              "rate_miss_interval"))
            continue
        kh, nh, km, nm = COUNTS[r["name"]]
        assert (r["hit_events"], r["hits"], r["miss_events"], r["misses"]) == (kh, nh, km, nm), r["name"]
        assert r["rate_hit_interval"] == analyse.wilson(kh, nh) and r["rate_miss_interval"] == analyse.wilson(km, nm)
        if r["name"] == reread.TOLD_SHARES:  # the parameters file's shares, rounded half up to six decimals
            assert (r["rate_hit"], r["rate_miss"]) == (0.666667, 1.0)
        else:
            assert (r["rate_hit"], r["rate_miss"]) == (kh / nh, km / nm), r["name"]
    plan_of_pair = {r["name"]: r["plan"] for r in rates}
    assert plan_of_pair[reread.TOLD_SHARES] == plan_of_pair[reread.TOLD_RATES] == reread.CALIBRATION_PLAN
    assert plan_of_pair[reread.WHOLE_OFFLINE] == plan_of_pair[reread.FURTHER_OFFLINE] == reread.MAIN_PLAN
    params = json.loads((study / reread.PARAMS).read_text(encoding="utf-8"))
    assert (params["offline_hit"], params["offline_miss"]) == (3, 3)  # the group sizes of the calibrated shares
    assert record_["model"] == MODEL and list(record_["files"]) == list(reread.STUDY_FILES)
    assert record_["files"] == {name: digest(study / name) for name in reread.STUDY_FILES}
    assert record_["plan_sha256"] == {"main": plans.plan_hash(plans.load(study / reread.MAIN_PLAN)),
                                      "calibration": plans.plan_hash(plans.load(study / reread.CALIBRATION_PLAN))}
    # Parameters, B3's counts, the analysis's hashes, models, the calibration plan's dataset, the parameters'
    # two hashes and the predictions' two, and the main plan's dataset and split.
    assert compared == 4 + 12 + 2 + 2 + 1 + 2 + 2 + 2 == 27


def test_a_session_of_an_incomplete_pair_counts_once_its_pair_is_complete(tmp_path):
    """t7's passage session, a miss that had the whole file by the end, enters the groups of the main plan once
    its whole session is usable, and cE's, a hit that had it too, the group of the calibration run; the
    parameters' shares, which need no complete pair, do not move."""
    root = build_study(tmp_path / "study", calibration=dict(CALIBRATION, cE=(True, True, 2, True)),
                       sessions=dict(MAIN, t7=(True,) + MAIN["t7"][1:]))
    rates = {r["name"]: r for r in reread._study(root, BARS)[1]}
    assert (rates[reread.WHOLE_OFFLINE]["miss_events"], rates[reread.WHOLE_OFFLINE]["misses"]) == (3, 5)
    assert (rates[reread.WHOLE_LIVE]["miss_events"], rates[reread.WHOLE_LIVE]["misses"]) == (3, 4)
    assert (rates[reread.TOLD_RATES]["hit_events"], rates[reread.TOLD_RATES]["hits"]) == (1, 3)
    assert (rates[reread.TOLD_SHARES]["hit_events"], rates[reread.TOLD_SHARES]["hits"]) == (2, 3)


@pytest.mark.parametrize("change, name, group, counted, plan", [
    # Every main question an offline hit: the offline groups have no miss.
    ({"test": {q: v[:3] + (True,) for q, v in TEST.items()}}, reread.WHOLE_OFFLINE, "miss", reread.PAIRED,
     reread.MAIN_PLAN),
    # Every judged first read a hit: the live group has no miss.
    ({"sessions": {q: (v[0], dict(v[1], hit=True) if v[1] and v[1]["hit"] is False else v[1]) + v[2:]
                   for q, v in MAIN.items()}}, reread.WHOLE_LIVE, "miss", reread.OF_B3, reread.MAIN_PLAN),
    # The calibration misses only in incomplete pairs; their passage sessions still give the parameters' shares.
    ({"calibration": {q: (v[0] and TRAIN[q][3],) + v[1:] for q, v in CALIBRATION.items()}}, reread.TOLD_RATES,
     "miss", reread.PAIRED, reread.CALIBRATION_PLAN),
    # No usable passage session of a calibration hit.
    ({"calibration": {q: (v[0], v[1] and not TRAIN[q][3]) + v[2:] for q, v in CALIBRATION.items()}},
     reread.TOLD_SHARES, "hit", reread.WITH_A_READ, reread.CALIBRATION_PLAN),
])
def test_a_group_without_sessions_is_refused(tmp_path, change, name, group, counted, plan):
    root = build_study(tmp_path / "study", **change)
    with pytest.raises(InputError) as e:
        reread._study(root, BARS)
    assert str(e.value) == (f"{name}: the {group} group has no session among the {counted} of {plan}; a rate over "
                            "nothing is not a rate")


# ---------------------------------------------------------------- 4. the whole stage, against the ledger

def told_and_charged_by_hand(cal: List[dict], tests: List[dict], where: dict, told: Tuple[float, float],
                             charged: Tuple[float, float]) -> Dict[str, List[float]]:
    """Each test question's cost under each policy at the setting `where`, every read priced on the ledger, from
    the README's definitions, with the rules told the pair `told` and the passage reads charged at the pair
    `charged`; a bin or group of fewer than 30 calibration questions takes the reader's overall values. Nothing
    of predict, confirm or reread is called."""
    g, p = costs.Regime(where["C"], where["T"], where["a"]), costs.PROFILES[where["profile"]]

    def price(reads: List[float]) -> float:
        return on_ledger(list(reads), g, p)

    def told_q(miss: float) -> float:
        """The probability of a follow-up call that a rule with this miss rate takes."""
        return miss * told[1] + (1 - miss) * told[0]

    def passage(q: dict, pair: Tuple[float, float]) -> float:
        r = pair[0] if q["hit"] else pair[1]
        return (1 - r) * price(q["calls"]) + r * price(q["calls"] + [q["rest"]])

    def expected(reads: List[float], rest: float, follow: float) -> float:
        return (1 - follow) * price(reads) + follow * price(list(reads) + [rest])

    def share_of(q: dict) -> float:
        return sum(q["calls"]) / q["f"]

    def grouped(edges: List[float], key) -> List[List[dict]]:
        out: List[List[dict]] = [[] for _ in range(len(edges) + 1)]
        for q in cal:
            out[bisect.bisect_right(edges, key(q))].append(q)
        return out

    overall = typical_of(cal)
    shares, sizes = cut_points([share_of(q) for q in cal], 5), cut_points([q["f"] for q in cal], 10)
    binned = [typical_of(b)[2] if len(b) >= 30 else overall[2] for b in grouped(shares, share_of)]
    by_size = [typical_of(b) if len(b) >= 30 else overall for b in grouped(sizes, lambda q: q["f"])]
    at_whole, at_told = [price([q["f"]]) for q in cal], [passage(q, told) for q in cal]
    total = {t: math.fsum(w if q["f"] <= t else x for q, w, x in zip(cal, at_whole, at_told))
             for t in [0] + sorted({q["f"] for q in cal})}
    theta = min(total, key=lambda t: (total[t], t))
    out: Dict[str, List[float]] = {k: [] for k in predict.POLICIES}
    for q in tests:
        whole, part = price([q["f"]]), passage(q, charged)
        reads, covered, miss = by_size[bisect.bisect_right(sizes, q["f"])]
        reads_whole = {
            "always whole": True, "always inner": False, "whole up to 1,200": q["f"] <= 1200,
            "whole up to 4,000": q["f"] <= 4000, "share rule 0.8": sum(q["calls"]) >= 0.8 * q["f"],
            "tuned threshold": q["f"] <= theta,
            "break-even": not expected(q["calls"], q["rest"], told_q(overall[2])) < whole,
            "break-even, binned q": not expected(q["calls"], q["rest"],
                                                 told_q(binned[bisect.bisect_right(shares, share_of(q))])) < whole,
            "break-even, blind": not expected(reads, max(q["f"] - covered, 0), told_q(miss)) < whole,
            "hindsight oracle": not part < whole}
        for k in out:
            out[k].append(whole if reads_whole[k] else part)
    return out


def readers_of(rows: List[dict]) -> Dict[str, str]:
    return {"bm25-nodes@4": "bm25-nodes@4", "best passages": passage_by_hand(rows), "grep-2call": "grep-2call"}


def test_each_combination_at_each_worst_setting_equals_a_recomputation_on_the_ledger(rich):
    """Every combination: each policy's block costs, max excess and interval at its worst setting, against the
    README's definitions worked out here with the pairs of the combination."""
    out, rows, result = rich
    pairs = pairs_of(result)
    readers = readers_of(rows)
    assert [c["reader"] for c in loaded(out, confirm.SUMMARY)["calibration"]] == list(readers.values())
    docs = [q["doc"] for q in scenario_questions(rows, "test", "bm25-nodes@4", "hit", False)]
    assert len(set(docs)) > 1
    assert len(result["combinations"]) == 12
    done: Dict[tuple, Dict[str, List[float]]] = {}
    moved = set()
    for c in result["combinations"]:
        told, charged = pairs[c["decision"]], pairs[c["charged"]]
        for i, r in enumerate(c["max_excess"]):
            key = (tuple(r[k] for k in confirm.SETTING), told, charged)
            if key not in done:
                reader = readers[r["inner"]]
                done[key] = told_and_charged_by_hand(scenario_questions(rows, "train", reader, "hit", False),
                                                     scenario_questions(rows, "test", reader, "hit", False), r,
                                                     told, charged)
            cost = done[key]
            means = [avg(cost[k]) for k in predict.POLICIES]
            block = next(b for b in c["blocks"] if all(b[k] == r[k] for k in confirm.SETTING))
            assert block["cost"] == pytest.approx(means, **NEAR), (c["decision"], c["charged"], r["policy"])
            best = min(avg(cost[k]) for k in predict.PRICE_BLIND)
            assert r["max_excess"] == pytest.approx(means[i] / best - 1, **NEAR)
            if r["policy"] == predict.ORACLE:
                assert r["ci"] is None
            else:
                assert r["ci"] == pytest.approx(interval_by_hand(cost, r["policy"], docs, result["seed"]), **NEAR)
            assert r["single_doc"] is False
        moved.add(tuple(r["max_excess"] for r in c["max_excess"]))
    assert len(moved) == 12  # each combination gives other results


def test_the_frozen_pairs_give_the_run_s_main_results(rich):
    out, rows, result = rich
    s = loaded(out, confirm.SUMMARY)
    first = result["combinations"][0]
    assert (first["decision"], first["charged"]) == (reread.AS_FROZEN, reread.MAIN_SCENARIO)
    assert first["corners"] is None
    _, blocks, _ = predict.run_scenario(rows, predict.MAIN, s["seed"], datasets=("qasper",),
                                        calibration_split="train", test_split="test")
    assert [b["cost"] for b in first["blocks"]] == [b["cost"] for b in blocks]  # exactly, unrounded
    assert [{k: b[k] for k in token_scale.BLOCK_FIELDS} for b in first["blocks"]] == [
        {k: b[k] for k in token_scale.BLOCK_FIELDS} for b in blocks]
    assert clean([{k: v for k, v in r.items() if k not in sensitivity.ADDED} for r in first["max_excess"]]) == s[
        "max_excess"]
    assert first["quantities"] == [{"id": k, "bar": None, "observed": v}
                                   for k, v in confirm.quantities(s["bars"], blocks).items()]
    test_questions = len(scenario_questions(rows, "test", "bm25-nodes@4", "hit", False))
    assert result["checks"] == {
        "main": {"values": leaves(s["calibration"]) + leaves(s["blocks"]), "equal": True},
        # 3 inner readers x 3 distinct price profiles x 27 regimes, each policy on each question
        "decisions": {"values": 3 * 3 * 27 * len(predict.POLICIES) * test_questions, "equal": True},
        "as_frozen": {"values": leaves([{k: b[k] for k in token_scale.BLOCK_FIELDS} for b in s["blocks"]]),
                      "equal": True},
        "study": {"values": 27, "equal": True}}


def test_the_counts_by_a_and_by_inner_reader_and_the_quantities_follow_the_blocks(rich):
    _, _, result = rich
    bar = result["bars"]["bars"]["A1"]["max_excess_at_most"]
    for c in result["combinations"]:
        want = worst_of(c["blocks"], bar)
        assert [{k: r[k] for k in w} for r, w in zip(c["max_excess"], want)] == want
        assert c["max_excess_by_a"] == by_a(c["blocks"])
        assert [x["inner"] for x in c["max_excess_by_inner"]] == list(predict.INNER)
        for x in c["max_excess_by_inner"]:
            mine = [b for b in c["blocks"] if b["inner"] == x["inner"]]
            assert len(mine) == 108
            assert x["max_excess"] == [w["max_excess"] for w in worst_of(mine, bar)]
            assert x["above_a1_bar"] == [w["above_a1_bar"] for w in worst_of(mine, bar)]
        worst = {w["policy"]: w["max_excess"] for w in want}
        observed = {q["id"]: q["observed"] for q in c["quantities"]}
        assert observed["A1"] == {"policy": A1, "max_excess": worst[A1]}
        assert [q["id"] for q in c["quantities"]] == ["A1", "A2", "A4"]
        assert all(q["bar"] is None for q in c["quantities"])


def test_a_setting_counts_above_a1_s_bar_only_when_its_excess_is_strictly_above_it():
    def block(inner: str, cost: List[float]) -> dict:
        return {"dataset": "qasper", "inner": inner, "profile": "haiku-5.5", "C": 5000, "T": 1, "a": 150,
                "cost": cost}

    # The cheapest price-blind mean cost is 1 in both blocks, so each excess is the cost minus 1: tuned threshold
    # 0.25 and 0, break-even 0.5 and 0, the blind rule 0.25 and 0.5.
    blind = [1.0, 2.0, 2.0, 2.0, 2.0]
    blocks = [block("bm25-nodes@4", blind + [1.25, 1.5, 1.0, 1.25, 1.0]),
              block("grep-2call", blind + [1.0, 1.0, 1.0, 1.5, 0.5])]
    same = {k: [1.0, 1.5] for k in predict.POLICIES}
    records = reread._max_excess(blocks, 0.25, lambda r: same, Bootstrap(2, ["d1", "d2"], 10, seed=0))
    assert [r["above_a1_bar"] for r in records] == [0, 2, 2, 2, 2, 0, 1, 0, 1, 0]
    assert [r["mean_excess"] for r in records] == [0.0, 1.0, 1.0, 1.0, 1.0, 0.125, 0.25, 0.0, 0.375, -0.25]
    assert [r["ci"] for r in records] == [[0.0, 0.0]] * 9 + [None]
    assert reread._by_inner(blocks, 0.25) == [
        {"inner": "bm25-nodes@4", "max_excess": [0.0, 1.0, 1.0, 1.0, 1.0, 0.25, 0.5, 0.0, 0.25, 0.0],
         "above_a1_bar": [0, 1, 1, 1, 1, 0, 1, 0, 0, 0]},
        {"inner": "grep-2call", "max_excess": [0.0, 1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.5, -0.5],
         "above_a1_bar": [0, 1, 1, 1, 1, 0, 0, 0, 1, 0]}]


def test_the_corners_are_the_ends_of_the_two_intervals_with_the_decisions_kept(rich):
    """Each measured charged pair's four corners, and the smallest and largest max excess over them, recomputed
    here with the rules told the combination's decision pair; one corner's block on the ledger; and told the
    corner instead, the rules give other results."""
    out, rows, result = rich
    assert reread.corner_pairs({"rate_hit_interval": [0.1, 0.4], "rate_miss_interval": [0.5, 0.9]}) == [
        (0.1, 0.5), (0.1, 0.9), (0.4, 0.5), (0.4, 0.9)]
    rates = {r["name"]: r for r in result["rates"]}
    pairs = pairs_of(result)
    s = loaded(out, confirm.SUMMARY)
    test, cal, _ = confirm._test_split(rows, s["bars"], s["calibration"])
    measured = [c for c in reread.CHARGED if c != reread.MAIN_SCENARIO]
    corners = {(c, k): pair for c in measured for k, pair in enumerate(
        (h, m) for h in rates[c]["rate_hit_interval"] for m in rates[c]["rate_miss_interval"])}
    assert len(set(corners.values())) == 12
    kept, _ = reread._blocks("qasper", test, cal, {d: pairs[d] for d in reread.DECISION}, corners)
    for c in result["combinations"]:
        if c["charged"] == reread.MAIN_SCENARIO:
            assert c["corners"] is None
            continue
        assert c["corners"]["pairs"] == [list(corners[(c["charged"], k)]) for k in range(4)]
        worst = [[r["max_excess"] for r in confirm.max_excess(kept[(c["decision"], (c["charged"], k))])]
                 for k in range(4)]
        assert c["corners"]["smallest"] == [min(v) for v in zip(*worst)]
        assert c["corners"]["largest"] == [max(v) for v in zip(*worst)]

    # A corner's block at A1's worst setting there, on the ledger.
    corner = corners[(reread.WHOLE_OFFLINE, 1)]  # the lower end after a hit, the upper end after a miss
    blocks = kept[(reread.TOLD_SHARES, (reread.WHOLE_OFFLINE, 1))]
    r = confirm.max_excess(blocks)[predict.POLICIES.index(A1)]
    block = next(b for b in blocks if all(b[k] == r[k] for k in confirm.SETTING))
    reader = readers_of(rows)[r["inner"]]
    cost = told_and_charged_by_hand(scenario_questions(rows, "train", reader, "hit", False),
                                    scenario_questions(rows, "test", reader, "hit", False), r,
                                    pairs[reread.TOLD_SHARES], corner)
    assert block["cost"] == pytest.approx([avg(cost[k]) for k in predict.POLICIES], **NEAR)

    # Told each corner of the pair instead of the decision pair, the rules give other extremes.
    each = {k: corners[(reread.WHOLE_OFFLINE, k)] for k in range(4)}
    again, _ = reread._blocks("qasper", test, cal, each, each)
    worst = [[r["max_excess"] for r in confirm.max_excess(again[(k, k)])] for k in range(4)]
    frozen = next(c for c in result["combinations"]
                  if (c["decision"], c["charged"]) == (reread.AS_FROZEN, reread.WHOLE_OFFLINE))
    assert ([min(v) for v in zip(*worst)], [max(v) for v in zip(*worst)]) != (frozen["corners"]["smallest"],
                                                                              frozen["corners"]["largest"])


# ---------------------------------------------------------------- 5. the report and the summary

def test_the_report_is_rendered_from_the_summary_and_says_what_it_read_checked_and_assumed(rich):
    out, _, _ = rich
    s = loaded(out, reread.SUMMARY)
    report = (out / reread.REPORT).read_text(encoding="utf-8")
    assert reread.render(s) == report  # rendered from the summary file alone
    assert [line for line in report.splitlines() if line.startswith("#")] == [
        "# excerptbench main results with the measured rates of reading again", "## Rates of reading again",
        f"## Overview: {A1}"] + [f"## Decision pair: {d}. Charged pair: {c}"
                                 for d in reread.DECISION for c in reread.CHARGED]
    head = report.split("\n## ", 1)[0]
    for words in (f"This report reads {confirm.SUMMARY} (SHA-256 {digest(out / confirm.SUMMARY)}).",
                  f"{confirm.ROWS} (SHA-256 {digest(out / confirm.ROWS)})",
                  f"sessions run before this stage with the model {MODEL}; this stage runs no session",
                  f"{num(s['checks']['main']['values'])} values compared",
                  f"{num(s['checks']['decisions']['values'])} decisions compared",
                  f"{num(s['checks']['as_frozen']['values'])} values compared",
                  f"{num(s['checks']['study']['values'])} values compared",
                  "plus one follow-up call that reads the rest of the file after a miss and none after a hit",
                  "how often the agent goes back and reads again after an offline hit and after an offline miss",
                  "pays (1 - r) c0 + r c1 for a passage read", "q r_miss + (1 - q) r_hit",
                  "Nothing here has a bar, and nothing here judges a hypothesis.",
                  "one reader, bm25-nodes@4 with its top 4 sections, one model and one question per session",
                  "for the two other inner readers that is an assumption",
                  "is either ignored or priced as the rest",
                  "do not include the uncertainty of the rates; the corners give a rough view of it.",
                  "every percentage of this report is a share of the read's cost", "not metered bills"):
        assert words in head, words
    assert report.count("share of the read's cost") == 1
    for name in reread.STUDY_FILES:
        assert f"| {name} | {s['study']['files'][name]} |" in head
    assert "sav" not in report.lower()
    assert_clean_text(report)

    # Every number of the opening is read from the summary.
    text = reread.render(dict(s, checks={"main": {"values": 12345, "equal": True},
                                         "decisions": {"values": 678, "equal": True},
                                         "as_frozen": {"values": 91011, "equal": True},
                                         "study": {"values": 21, "equal": True}}))
    for words in ("12,345 values compared", "678 decisions compared", "91,011 values compared",
                  "21 values compared"):
        assert words in text


def test_the_tables_print_the_summary(rich):
    out, _, _ = rich
    s = loaded(out, reread.SUMMARY)
    report = (out / reread.REPORT).read_text(encoding="utf-8")
    rows = table_rows(report, "## Rates of reading again")
    assert [r[:6] for r in rows] == [[r["name"], r["role"], r["plan"] or "none", r["counted"] or "none",
                                      r["event"] or "none", r["judgement"] or "none"] for r in s["rates"]]
    for row, r in zip(rows, s["rates"]):
        if r["plan"] is None:
            assert row[6:] == ["0 (fixed)", "1 (fixed)"]
        else:
            assert row[6:] == [f"{r[f'rate_{side}']:.3f} ({r[f'{side}_events']} of {r[size]}) "
                               + ci(*r[f"rate_{side}_interval"], scale=1, digits=3)
                               for side, size in (("hit", "hits"), ("miss", "misses"))]
    assert rows[1][6].startswith("0.667 (2 of 3) [")
    i = s["policies"].index(A1)
    overview = table_rows(report, f"## Overview: {A1}")
    assert [r[:2] for r in overview] == [[c["decision"], c["charged"]] for c in s["combinations"]]
    for row, c in zip(overview, s["combinations"]):
        r = c["max_excess"][i]
        assert row[2:] == [pct(r["max_excess"]), confirm._where(r), ci(*r["ci"]), pct(r["mean_excess"]),
                           num(r["above_a1_bar"])] + [pct(x["max_excess"][i]) for x in c["max_excess_by_inner"]]
    for c in s["combinations"]:
        heading = f"## Decision pair: {c['decision']}. Charged pair: {c['charged']}"
        full = table_rows(report, heading)
        assert [r[0] for r in full] == s["policies"]
        for k, (row, r) in enumerate(zip(full, c["max_excess"])):
            span = (f"{pct(c['corners']['smallest'][k])} to {pct(c['corners']['largest'][k])}" if c["corners"]
                    else "n/a")
            assert row[1:] == [pct(r["max_excess"]), confirm._where(r), ci(*r["ci"]) if r["ci"] else "n/a",
                               pct(r["mean_excess"]), num(r["above_a1_bar"]), span]
        assert table_rows(report, heading, 1) == [[p] + [pct(x["max_excess"][k]) for x in c["max_excess_by_a"]]
                                                  for k, p in enumerate(s["policies"])]


def test_the_summary_holds_what_the_stage_read_and_computed(rich, study):
    out, _, result = rich
    s = loaded(out, reread.SUMMARY)
    assert set(s) == {"seed", "resamples", "policies", "price_blind", "bars", "bars_sha256", "source", "study",
                      "checks", "rates", "a_values", "settings", "combinations"}
    assert s["seed"] == 5 and s["resamples"] == RESAMPLES and s["settings"] == 324 and s["a_values"] == [150, 60, 400]
    assert s["policies"] == list(predict.POLICIES) and s["price_blind"] == list(predict.PRICE_BLIND)
    assert s["bars"] == loaded(out, confirm.SUMMARY)["bars"] and s["bars_sha256"] == "0" * 64
    assert s["source"] == {"file": confirm.SUMMARY, "sha256": digest(out / confirm.SUMMARY), "rows": confirm.ROWS,
                           "rows_sha256": digest(out / confirm.ROWS), "test_split": "test", "replay": False}
    assert s["study"]["files"] == {name: digest(study / name) for name in reread.STUDY_FILES}
    assert [(c["decision"], c["charged"]) for c in s["combinations"]] == [
        (d, c) for d in reread.DECISION for c in reread.CHARGED]
    for c in s["combinations"]:
        assert set(c) == {"decision", "charged", "max_excess", "max_excess_by_a", "max_excess_by_inner", "quantities",
                          "corners", "blocks"}
        assert len(c["blocks"]) == 324 and all(set(b) == set(token_scale.BLOCK_FIELDS) for b in c["blocks"])
        assert (c["corners"] is None) == (c["charged"] == reread.MAIN_SCENARIO)
        assert all(set(r) == {"policy", "max_excess", "inner", "profile", "C", "T", "a", "mean_excess",
                              "above_a1_bar", "ci", "single_doc"} for r in c["max_excess"])
    assert clean(result) == s


# ---------------------------------------------------------------- 6. a run through the command line

def run_reread(run: Path, study: Path) -> int:
    return main([STAGE, "--out", str(run), "--study", str(study)])


def test_a_run_adds_its_two_files_and_its_entry_and_repeats_byte_for_byte(confirmed, study, tmp_path):
    out = copy_of(confirmed[0], tmp_path / "run")
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    assert run_reread(out, study) == 0
    assert sorted(p.name for p in out.iterdir()) == sorted([*before, *OUTPUTS])
    assert {name: (out / name).read_bytes() for name in before if name != "manifest.json"} == {
        name: content for name, content in before.items() if name != "manifest.json"}
    manifest = loaded(out, "manifest.json")
    entry = manifest["stages"].pop(STAGE)
    assert manifest["stages"] == json.loads(before["manifest.json"])["stages"]  # confirm's entry as it was
    assert entry["args"] == {"study": str(study)} and set(entry["code"]) == {"commit", "clean"}
    assert entry["code"]["commit"] == _code_state(Path(reread.__file__).resolve().parent)["commit"]
    assert manifest["outputs"] == {p.name: digest(p) for p in out.iterdir() if p.name != "manifest.json"}

    first = {name: (out / name).read_bytes() for name in OUTPUTS}
    assert run_reread(out, study) == 0
    assert {name: (out / name).read_bytes() for name in OUTPUTS} == first
    code = ("import sys\nfrom pathlib import Path\nfrom excerptbench import predict, reread\n"
            f"predict.RESAMPLES = {RESAMPLES}\nreread.run(Path(sys.argv[1]), Path(sys.argv[2]))\n")
    for seed in (1, 2):
        again = copy_of(confirmed[0], tmp_path / f"hash{seed}")
        subprocess.run([sys.executable, "-c", code, str(again), str(study)],
                       env=dict(os.environ, PYTHONHASHSEED=str(seed)), cwd=BENCH, capture_output=True, text=True,
                       check=True)
        assert {name: (again / name).read_bytes() for name in OUTPUTS} == first


def test_the_stage_opens_only_the_run_s_two_files_the_study_s_files_and_its_outputs(confirmed, study, tmp_path,
                                                                                    monkeypatch):
    out = copy_of(confirmed[0], tmp_path / "run")
    seen = opened(monkeypatch)
    reread.run(out, study)
    assert set(seen) == {str(out / name) for name in (confirm.SUMMARY, confirm.ROWS) + OUTPUTS} | {
        str(study / name) for name in reread.STUDY_FILES}


def test_the_command_line_needs_a_study_for_this_stage_only(confirmed, study, tmp_path, capsys):
    out = copy_of(confirmed[0], tmp_path / "run")
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    with pytest.raises(SystemExit) as done:
        main([STAGE, "--out", str(out)])
    assert done.value.code == 2 and "this stage needs --study DIR" in capsys.readouterr().err
    with pytest.raises(SystemExit) as done:
        main(["sensitivity", "--out", str(out), "--study", str(study)])
    assert done.value.code == 2 and "--study is for the reread stage only" in capsys.readouterr().err
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before
    assert STAGE in STAGES


@pytest.mark.parametrize("extra", [["--seed", "0"], ["--limit", "5"]])
def test_seed_and_limit_are_refused(confirmed, study, tmp_path, capsys, extra):
    out = copy_of(confirmed[0], tmp_path / "run")
    assert refused(capsys, out, "--study", str(study), *extra, stage=STAGE) == (
        "excerptbench: error: reread refuses --limit and --seed: the seed is the one the bars in confirm_summary.json "
        "fix, and a limit would make a partial run")


def test_a_study_that_is_missing_or_not_a_directory_is_refused(confirmed, tmp_path, capsys):
    out = copy_of(confirmed[0], tmp_path / "run")
    assert refused(capsys, out, "--study", str(tmp_path / "none"), stage=STAGE) == (
        f"excerptbench: error: no study directory {tmp_path / 'none'}")
    (tmp_path / "file").write_text("", encoding="utf-8")
    assert refused(capsys, out, "--study", str(tmp_path / "file"), stage=STAGE) == (
        f"excerptbench: error: --study {tmp_path / 'file'} is not a directory")


# ---------------------------------------------------------------- 7. refusals: the confirm run

@pytest.mark.parametrize("edit, problem", [
    (lambda s: s.pop("bars"), "bars: missing"),
    (lambda s: s["bars"].update(version=2), "bars: version: must be 1"),
    (lambda s: s.update(policies=s["policies"][::-1]),
     "policies: the summary was written with other values than this package holds"),
    (lambda s: s.update(price_blind=s["price_blind"][1:]),
     "price_blind: the summary was written with other values than this package holds"),
    (lambda s: s.update(resamples=RESAMPLES + 1),
     "resamples: the summary was written with other values than this package holds"),
    (lambda s: s.pop("bars_sha256"), "bars_sha256: missing"),
    (lambda s: s.update(rows_sha256=None), "rows_sha256: expected a string"),
    (lambda s: s.pop("calibration"), "calibration: missing"),
    (lambda s: s.update(blocks={}), "blocks: expected a list"),
    (lambda s: s.update(replay={"blocks": 1, "equal": True}),
     "replay: present, but confirm writes it only when the bars' test split is the pilot's evaluation split, dev, "
     "and theirs is test"),
])
def test_a_summary_field_that_is_missing_wrong_or_not_this_package_s_is_refused(confirmed, study, tmp_path, capsys,
                                                                               edit, problem):
    out = copy_of(confirmed[0], tmp_path / "run")
    path = edited(out, edit)
    assert refused(capsys, out, "--study", str(study), stage=STAGE) == f"excerptbench: error: {path}: {problem}"


def test_the_stage_reads_no_other_field_of_the_summary(confirmed, study, tmp_path):
    out = copy_of(confirmed[0], tmp_path / "run")
    edited(out, lambda s: [s.pop(k) for k in ("max_excess", "sensitivity", "session_length", "token_scale")])
    assert run_reread(out, study) == 0


def test_rows_that_are_not_the_summary_s_are_refused(confirmed, study, tmp_path, capsys):
    out = copy_of(confirmed[0], tmp_path / "run")
    write_jsonl(out / confirm.ROWS, list(read_jsonl(out / confirm.ROWS))[1:])
    assert refused(capsys, out, "--study", str(study), stage=STAGE) == (
        f"excerptbench: error: {out}: {confirm.SUMMARY} was not computed from the {confirm.ROWS} beside it; the stage "
        "needs the rows file its run wrote")


@pytest.mark.parametrize("key, at", [("calibration", (0, "miss_rate")), ("blocks", (3, "cost", 2))])
def test_a_calibration_or_block_the_rows_do_not_reproduce_is_refused(confirmed, study, tmp_path, capsys, key, at):
    out = copy_of(confirmed[0], tmp_path / "run")
    values = leaves(loaded(out, confirm.SUMMARY)[key])
    found: Dict[str, object] = {}

    def edit(content: dict) -> None:
        parent = content[key]
        for k in at[:-1]:
            parent = parent[k]
        found["old"], found["new"] = parent[at[-1]], parent[at[-1]] + 1
        parent[at[-1]] = found["new"]

    path = edited(out, edit)
    name = " / ".join(str(k) for k in (key,) + at)
    assert refused(capsys, out, "--study", str(study), stage=STAGE) == (
        f"excerptbench: error: {key}: the value recomputed from {confirm.ROWS} differs from {path} (1 of {values} "
        f"values): {name}: published {found['new']!r}, recomputed {found['old']!r}. {NOTE}")


def test_a_run_without_a_test_question_is_refused(confirmed, study, tmp_path, capsys):
    out = copy_of(confirmed[0], tmp_path / "run")
    write_jsonl(out / confirm.ROWS, [r for r in read_jsonl(out / confirm.ROWS) if r["split"] != "test"])
    path = edited(out, lambda s: s.update(calibration=[], blocks=[], rows_sha256=digest(out / confirm.ROWS)))
    assert refused(capsys, out, "--study", str(study), stage=STAGE) == (
        f"excerptbench: error: {path}: blocks: empty; the rows hold no test question of the bars' dataset and test "
        "split, so there is no setting to recompute")


def test_decisions_under_the_frozen_pair_other_than_predict_s_are_refused(confirmed, study, tmp_path, capsys,
                                                                          monkeypatch):
    out = copy_of(confirmed[0], tmp_path / "run")
    real = reread.cheaper
    monkeypatch.setattr(reread, "cheaper", lambda c0, c1, w, q: not real(c0, c1, w, q))
    test, _, _ = confirm._test_split(list(read_jsonl(out / confirm.ROWS)), loaded(out, confirm.SUMMARY)["bars"],
                                     loaded(out, confirm.SUMMARY)["calibration"])
    first = test["bm25-nodes@4"][0]
    pr = predict.Prices(costs.Regime(5000, 1, 150), costs.PROFILES["haiku-5.5"])
    theirs = "whole" if not pr.decide(first, predict.Calibration(
        predict.outcomes(list(read_jsonl(out / confirm.ROWS)), "qasper", "train", "bm25-nodes@4")).q) else "in part"
    mine = "in part" if theirs == "whole" else "whole"
    assert refused(capsys, out, "--study", str(study), stage=STAGE) == (
        "excerptbench: error: bm25-nodes@4, haiku-5.5, C = 5,000, T = 1, a = 150: under the pair (0, 1) the policy "
        f"break-even reads question 1 of {len(test['bm25-nodes@4'])} (document {first.doc_id}) {mine}, and "
        f"predict.policy_costs reads it {theirs}; the definitions of this stage do not reproduce the main scenario")


def test_blocks_of_the_frozen_pairs_other_than_the_summary_s_are_refused(confirmed, study, tmp_path, capsys,
                                                                         monkeypatch):
    out = copy_of(confirmed[0], tmp_path / "run")
    monkeypatch.setattr(reread, "mean", lambda xs: files.mean(xs) * 1.001)
    err = refused(capsys, out, "--study", str(study), stage=STAGE)
    assert err.startswith("excerptbench: error: the blocks of the pairs (0, 1) as this stage computes them: blocks: the "
                          f"value recomputed from {confirm.ROWS} differs from {out / confirm.SUMMARY} (")
    assert err.endswith(NOTE)


def test_a_study_refusal_comes_in_one_line_after_the_run_s_checks_and_writes_nothing(confirmed, own_study,
                                                                                     tmp_path, capsys):
    out = copy_of(confirmed[0], tmp_path / "run")
    (own_study / reread.PARAMS).unlink()
    assert refused(capsys, out, "--study", str(own_study), stage=STAGE) == (
        f"excerptbench: error: cannot read the parameters {own_study / reread.PARAMS}: No such file or directory")
    assert not any((out / name).exists() for name in OUTPUTS)


# ---------------------------------------------------------------- 8. refusals: the study

def refused_study(root: Path, bars: dict = BARS) -> str:
    with pytest.raises(InputError) as e:
        reread._study(root, bars)
    return str(e.value)


def rewrite(path: Path, edit) -> None:
    """Apply `edit` to the JSON object in `path`."""
    content = json.loads(path.read_text(encoding="utf-8"))
    edit(content)
    path.write_text(json.dumps(content, indent=1), encoding="utf-8")


def test_a_plan_that_is_missing_or_invalid_is_refused_naming_it(own_study):
    path = own_study / reread.CALIBRATION_PLAN
    path.unlink()
    assert refused_study(own_study).startswith(f"cannot read the plan {path}: ")
    path.write_text("{}", encoding="utf-8")
    assert refused_study(own_study).startswith(f"{path}: plan: missing keys [")


def test_an_offline_table_that_cannot_be_read_is_refused(own_study):
    (own_study / reread.OFFLINE).unlink()
    assert refused_study(own_study) == (
        f"cannot read the offline table {own_study / reread.OFFLINE}: No such file or directory")


def test_an_export_that_is_missing_or_malformed_is_refused(own_study):
    calibration = own_study / reread.CALIBRATION_EXPORT
    calibration.unlink()
    assert refused_study(own_study) == f"cannot read the export file {calibration}: No such file or directory"
    main_export = own_study / reread.MAIN_EXPORT
    main_export.write_text("{\n", encoding="utf-8")
    assert refused_study(own_study).startswith(f"{main_export}: line 1: not valid JSON (")


def test_predictions_of_another_plan_are_refused(own_study):
    path = own_study / reread.MAIN_PLAN
    old = plans.plan_hash(plans.load(path))
    rewrite(path, lambda p: p.update(seed=2))
    predictions = own_study / reread.PREDICTIONS
    assert refused_study(own_study) == (
        f"{predictions / forecast.MANIFEST}, {predictions / forecast.PREDICTIONS}: the predictions in {predictions} "
        f"are for the plan {old}, not this plan {plans.plan_hash(plans.load(path))}")


def test_a_session_run_with_other_predictions_is_refused(own_study):
    path = own_study / reread.MAIN_EXPORT
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    rows[3]["manifest_sha256"] = "ab" * 32
    write_export(path, rows)
    sha = digest(own_study / reread.PREDICTIONS / forecast.MANIFEST)
    assert refused_study(own_study) == (
        f"{path}: question t2 arm nodes was run with the predictions whose manifest has the SHA-256 {'ab' * 6}, not "
        f"{sha[:12]}; a main plan is measured only against the predictions its sessions ran with")


@pytest.mark.parametrize("text, problem", [(None, "cannot read the analysis {}: No such file or directory"),
                                           ("{", "{}: not an analysis file ("), ("[]", "{}: expected a JSON object")])
def test_an_analysis_that_cannot_be_read_is_refused(own_study, text, problem):
    path = own_study / reread.ANALYSIS
    if text is None:
        path.unlink()
    else:
        path.write_text(text, encoding="utf-8")
    assert refused_study(own_study).startswith(problem.format(path))


@pytest.mark.parametrize("key, value", [("p_back_hit", 0.5), ("p_back_miss", 0.9), ("offline_hit", 4),
                                        ("offline_miss", 2), ("offline_miss", 3.0), ("offline_miss", "3")])
def test_parameters_the_calibration_sessions_do_not_give_are_refused(own_study, key, value):
    path = own_study / reread.PARAMS
    given = json.loads(path.read_text(encoding="utf-8"))[key]
    rewrite(path, lambda p: p.update({key: value}))
    assert refused_study(own_study) == (
        f"{path}: {key} is {value!r}, not {given!r} (forecast.parameters on {own_study / reread.CALIBRATION_EXPORT})")


def test_parameters_without_their_group_sizes_are_refused(own_study):
    rewrite(own_study / reread.PARAMS, lambda p: p.pop("offline_hit"))
    assert refused_study(own_study) == f"{own_study / reread.PARAMS}: offline_hit: missing"


def test_calibration_sessions_the_parameters_cannot_come_from_are_refused(own_study):
    path = own_study / reread.CALIBRATION_EXPORT
    write_export(path, [dict(json.loads(line), calls=[[2, 690, 0, 3268, 100]])
                        for line in path.read_text(encoding="utf-8").splitlines()])
    assert refused_study(own_study) == (
        f"{path}, {own_study / reread.CALIBRATION_PLAN}, {own_study / reread.OFFLINE}: the arm whole has 0 usable "
        "sessions with a read; at least 2 are needed")


@pytest.mark.parametrize("keys", reread.B3_COUNTS)
def test_each_count_of_b3_the_main_sessions_do_not_give_is_refused(own_study, keys):
    path = own_study / reread.ANALYSIS
    analysis = json.loads(path.read_text(encoding="utf-8"))
    parent = analysis["B3"]
    for k in keys[:-1]:
        parent = parent[k]
    given = parent[keys[-1]]
    name = " / ".join(("B3",) + keys)
    for value in (given + 1, float(given)):
        parent[keys[-1]] = value
        path.write_text(json.dumps(analysis), encoding="utf-8")
        assert refused_study(own_study) == (f"{path}: {name} is {value!r}, not {given!r} (measure B3 recomputed from "
                                            f"{own_study / reread.MAIN_EXPORT})")
    del parent[keys[-1]]
    path.write_text(json.dumps(analysis), encoding="utf-8")
    assert refused_study(own_study) == f"{path}: {name}: missing"


@pytest.mark.parametrize("key", ["plan_sha256", "export_sha256"])
def test_an_analysis_of_other_files_is_refused(own_study, key):
    path = own_study / reread.ANALYSIS
    given = json.loads(path.read_text(encoding="utf-8"))[key]
    other = ["cd" * 32] if key == "export_sha256" else "cd" * 32
    rewrite(path, lambda a: a.update({key: other}))
    source = (f"the SHA-256 of {own_study / reread.MAIN_EXPORT}" if key == "export_sha256"
              else f"the hash of {own_study / reread.MAIN_PLAN}")
    assert refused_study(own_study) == f"{path}: {key} is {other!r}, not {given!r} ({source})"


def test_a_calibration_plan_or_parameters_of_another_model_are_refused(own_study):
    params = own_study / reread.PARAMS
    rewrite(params, lambda p: p.update(model="claude-opus-5-5"))
    assert refused_study(own_study) == (
        f"{params}: model is 'claude-opus-5-5', not '{MODEL}' (the model of {own_study / reread.MAIN_PLAN})")
    rewrite(params, lambda p: p.update(model=MODEL))
    path = own_study / reread.CALIBRATION_PLAN
    rewrite(path, lambda p: p.update(model="claude-sonnet-5-5"))
    assert refused_study(own_study) == (
        f"{path}: model is 'claude-sonnet-5-5', not '{MODEL}' (the model of {own_study / reread.MAIN_PLAN})")


def test_a_main_plan_of_another_dataset_or_split_than_the_bars_is_refused(own_study, tmp_path):
    path = own_study / reread.MAIN_PLAN
    assert refused_study(own_study, {"dataset": "qasper", "test_split": "dev"}) == (
        f"{path}: split is 'test', not 'dev' (the test split of the confirmatory run's bars: the rates must come "
        "from the questions its offline results are on)")
    other = build_study(tmp_path / "other", dataset="other")
    assert refused_study(other) == (
        f"{other / reread.MAIN_PLAN}: dataset is 'other', not 'qasper' (the dataset of the confirmatory run's bars: "
        "the rates must come from the questions its offline results are on)")


# ---------------------------------------------------------------- 9. more cases of the definitions, rates and report

def cal_stub(covered: float, q: float = 0.5) -> SimpleNamespace:
    """A calibration with no outcome whose every size group's typical session makes one read of 300 tokens and
    covers `covered` tokens, with miss rate q, and whose follow-up call reads the remainder."""
    return SimpleNamespace(outs=[], follow=predict.REMAINDER, q=q, binned_q=lambda o: q,
                           blind=lambda f: ((300.0,), covered, q))


def test_the_blind_rule_s_rest_is_never_below_nothing_when_its_group_covers_more_than_the_file():
    g, p = costs.Regime(5000, 1, 150), costs.PROFILES["haiku-5.5"]
    s = reread.Priced([outcome("x", 600, (300,), True)], cal_stub(covered=900.0), g, p)
    pr = predict.Prices(g, p)
    assert s.blind == [(pr.cost([300.0]), pr.cost([300.0, 0]))]


def test_the_share_rule_reads_whole_when_the_reader_s_calls_are_exactly_its_share_of_the_file():
    g, p = costs.Regime(5000, 1, 150), costs.PROFILES["haiku-5.5"]
    outs = [outcome("x", 1000, (800,), True), outcome("y", 1000, (799,), True)]
    s = reread.Priced(outs, cal_stub(covered=300.0), g, p)
    for pair in (reread.FROZEN, (0.3, 0.6)):
        assert reread.decisions(s, pair)["share rule 0.8"] == [True, False]


def edited_study(root: Path, monkeypatch, table_edit, export_edit, **kw) -> Path:
    """build_study with `table_edit` applied to the offline table and `export_edit(path, records)` to each export
    before the cc commands read them."""
    real_table, real_export = table_file, write_export

    def table(path, content):
        return real_table(path, table_edit(content))

    def export(path, records):
        return real_export(path, export_edit(Path(path), [dict(r) for r in records]))

    with monkeypatch.context() as mp:
        mp.setitem(globals(), "table_file", table)
        mp.setitem(globals(), "write_export", export)
        return build_study(root, **kw)


def test_each_pair_counts_its_own_sessions_event_and_judgement(tmp_path, monkeypatch):
    """On the study with these differences: cA's passage session made no read; cF's made two tool calls but one
    read; an export record of a question that is not in the calibration plan; the strict judgement differs from
    the hit of cB (train) and t1 (test); t9 made two tool calls but one read; t2 is an older record, with no
    whole_by_end and fallback true. Only the hit judges a question offline, the calibrated shares count second tool
    calls of the plan's sessions with a read, any further read counts reads, and an older record's fallback is
    its whole file by the end."""
    def table_edit(content):
        out = {split: {q: dict(v) for q, v in by_q.items()} for split, by_q in content.items()}
        out["train"]["cB"]["strict"] = True
        out["test"]["t1"]["strict"] = False
        return out

    def export_edit(path, records):
        for r in records:
            if (r["qid"], r["arm"]) == ("cF", "nodes"):
                r["reads"] = 1
            if (r["qid"], r["arm"]) == ("t9", "nodes"):
                r["reads"] = 1
            if (r["qid"], r["arm"]) == ("t2", "nodes"):
                del r["whole_by_end"]
                r["fallback"] = True
        if path.name == Path(reread.CALIBRATION_EXPORT).name:
            records.append(session("cZ", "nodes", 700, True, 2, whole_by_end=True))
        return records

    root = edited_study(tmp_path / "study", monkeypatch, table_edit, export_edit,
                        calibration=dict(CALIBRATION, cA=(True, True, 0, False)))
    rates = {r["name"]: r for r in reread._study(root, BARS)[1]}
    expected = {reread.TOLD_SHARES: (2, 2, 3, 3), reread.TOLD_RATES: (0, 2, 2, 3), reread.WHOLE_OFFLINE: (2, 5, 2, 4),
                reread.WHOLE_LIVE: (0, 3, 2, 3), reread.FURTHER_OFFLINE: (2, 5, 3, 4)}
    for name, counts in expected.items():
        r = rates[name]
        assert (r["hit_events"], r["hits"], r["miss_events"], r["misses"]) == counts, name


def test_predictions_without_both_instruction_variants_are_refused_for_a_main_plan(own_study):
    path = own_study / reread.PREDICTIONS / forecast.MANIFEST
    rewrite(path, lambda m: [m.pop("instructions"), m.pop("params_instructions")])
    assert refused_study(own_study).startswith(f"{path} has no instructions")


def test_a_run_without_a_test_question_is_refused_only_after_its_calibration_is_compared(confirmed, study, tmp_path,
                                                                                        capsys):
    out = copy_of(confirmed[0], tmp_path / "run")
    write_jsonl(out / confirm.ROWS, [r for r in read_jsonl(out / confirm.ROWS) if r["split"] != "test"])
    edited(out, lambda s: s.update(blocks=[], rows_sha256=digest(out / confirm.ROWS)))
    err = refused(capsys, out, "--study", str(study), stage=STAGE)
    assert err.startswith("excerptbench: error: calibration: ") and "blocks: empty" not in err


def test_the_report_is_rendered_from_exactly_what_the_summary_file_holds(confirmed, study, tmp_path, monkeypatch):
    out = copy_of(confirmed[0], tmp_path / "run")
    seen: List[dict] = []
    real = reread.render
    monkeypatch.setattr(reread, "render", lambda s: seen.append(s) or real(s))
    reread.run(out, study)
    assert seen == [loaded(out, reread.SUMMARY)]


def test_the_report_names_each_combination_s_pairs_with_their_rates_and_each_plan_with_its_own_hash(rich, study):
    out, _, _ = rich
    s, text = loaded(out, reread.SUMMARY), (out / reread.REPORT).read_text(encoding="utf-8")
    rates = {r["name"]: r for r in s["rates"]}

    def shown(name: str) -> str:
        return f"{name}, ({rates[name]['rate_hit']:.3f}, {rates[name]['rate_miss']:.3f})"

    for c in s["combinations"]:
        assert (f"The rules are told the decision pair {shown(c['decision'])}, and the passage reads are charged at "
                f"the pair {shown(c['charged'])}.") in text
    main_hash = plans.plan_hash(plans.load(study / reread.MAIN_PLAN))
    cal_hash = plans.plan_hash(plans.load(study / reread.CALIBRATION_PLAN))
    assert main_hash != cal_hash
    assert (f"The main plan's hash, as the predictions' manifest and the analysis name it, is {main_hash}, and the "
            f"calibration plan's hash, as the parameters file names it, is {cal_hash}.") in text


def resealed(root: Path) -> None:
    """After the predictions' manifest changed: every main record names its new SHA-256, and the analysis is
    written again from the main export by cc analyse."""
    sha = digest(root / reread.PREDICTIONS / forecast.MANIFEST)
    path = root / reread.MAIN_EXPORT
    write_export(path, [dict(json.loads(line), manifest_sha256=sha)
                        for line in path.read_text(encoding="utf-8").splitlines()])
    shutil.rmtree(root / "analysis" / "main")
    assert cli.main(["analyse", "--export", str(path), "--plan", str(root / reread.MAIN_PLAN), "--predictions",
                     str(root / reread.PREDICTIONS), "--out", str(root / "analysis" / "main"),
                     "--resamples", "20"]) == 0


@pytest.mark.parametrize("key, name", [("params_sha256", reread.PARAMS), ("offline_sha256", reread.OFFLINE)])
def test_predictions_made_from_another_parameters_file_or_offline_table_are_refused(own_study, key, name):
    rewrite(own_study / reread.PREDICTIONS / forecast.MANIFEST, lambda m: m.update({key: "cd" * 32}))
    resealed(own_study)
    assert str(own_study / name) in refused_study(own_study)


def test_a_calibration_plan_of_another_dataset_than_the_main_plan_is_refused(own_study):
    path = own_study / reread.CALIBRATION_PLAN
    rewrite(path, lambda p: p.update(dataset="other"))
    assert str(path) in refused_study(own_study)


def test_a_refusal_of_the_calibration_sessions_names_their_file(own_study):
    path = own_study / reread.CALIBRATION_EXPORT
    write_export(path, [dict(json.loads(line), calls=[[2, 690, 0, 3268, 100]])
                        for line in path.read_text(encoding="utf-8").splitlines()])
    assert str(path) in refused_study(own_study)


def test_a_manifest_the_command_line_cannot_read_is_reported_after_the_stage_wrote_its_two_files(confirmed, study,
                                                                                                tmp_path, capsys):
    """The stage's own refusals come before it writes an output file; the command line reads manifest.json
    afterwards, as for every stage, so a manifest it cannot read is reported once the two files are written."""
    good = copy_of(confirmed[0], tmp_path / "good")
    assert run_reread(good, study) == 0
    capsys.readouterr()
    out = copy_of(confirmed[0], tmp_path / "run")
    manifest = out / "manifest.json"
    manifest.write_text("{", encoding="utf-8")
    assert run_reread(out, study) == 2
    assert f"excerptbench: error: {manifest}: not valid JSON; remove it to start a new manifest" in (
        capsys.readouterr().err.splitlines())
    assert manifest.read_text(encoding="utf-8") == "{"
    assert {name: (out / name).read_bytes() for name in OUTPUTS} == {
        name: (good / name).read_bytes() for name in OUTPUTS}


def repredicted(root: Path) -> None:
    """After the parameters file changed: the predictions made again from it by cc predict, then resealed."""
    shutil.rmtree(root / reread.PREDICTIONS)
    assert cli.main(["predict", "--plan", str(root / reread.MAIN_PLAN), "--offline", str(root / reread.OFFLINE),
                     "--params", str(root / reread.PARAMS), "--out", str(root / reread.PREDICTIONS)]) == 0
    resealed(root)


@pytest.mark.parametrize("key, name", [("offline_sha256", reread.OFFLINE), ("params_sha256", reread.PARAMS)])
def test_a_predictions_manifest_must_name_the_sha256_of_the_offline_table_and_parameters_file_read(own_study, key,
                                                                                                    name):
    path = own_study / reread.PREDICTIONS / forecast.MANIFEST
    given = digest(own_study / name)
    assert json.loads(path.read_text(encoding="utf-8"))[key] == given  # as cc predict computes it
    other = "cd" * 32
    rewrite(path, lambda m: m.update({key: other}))
    resealed(own_study)
    assert refused_study(own_study) == (
        f"{path}: {key} is {other!r}, not {given!r} (the SHA-256 of {own_study / name})")
    rewrite(path, lambda m: m.pop(key))
    resealed(own_study)
    assert refused_study(own_study) == f"{path}: {key}: missing"


def test_parameters_of_another_offline_table_or_calibration_plan_are_refused(own_study):
    params = own_study / reread.PARAMS
    offline_sha = digest(own_study / reread.OFFLINE)
    plan_hash = plans.plan_hash(plans.load(own_study / reread.CALIBRATION_PLAN))
    content = json.loads(params.read_text(encoding="utf-8"))
    assert (content["offline_sha256"], content["plan_sha256"]) == (offline_sha, plan_hash)  # as cc params wrote them
    other = "cd" * 32
    for key, given, source in (("offline_sha256", offline_sha, f"the SHA-256 of {own_study / reread.OFFLINE}"),
                               ("plan_sha256", plan_hash, f"the hash of {own_study / reread.CALIBRATION_PLAN}")):
        rewrite(params, lambda p: p.update({key: other}))
        assert refused_study(own_study) == f"{params}: {key} is {other!r}, not {given!r} ({source})"
        rewrite(params, lambda p: p.update({key: given}))


def test_parameters_that_record_no_offline_table_pass_and_parameters_without_the_plan_s_hash_are_refused(own_study):
    params = own_study / reread.PARAMS
    rewrite(params, lambda p: p.pop("offline_sha256"))
    repredicted(own_study)
    assert reread._study(own_study, BARS)[2] == 27 - 1
    rewrite(params, lambda p: p.pop("plan_sha256"))
    repredicted(own_study)
    assert refused_study(own_study) == f"{params}: plan_sha256: missing"


def test_a_calibration_plan_of_another_dataset_than_the_main_plan_is_refused_naming_both_plans(own_study):
    path = own_study / reread.CALIBRATION_PLAN
    rewrite(path, lambda p: p.update(dataset="other"))
    assert refused_study(own_study) == (
        f"{path}: dataset is 'other', not 'qasper' (the dataset of {own_study / reread.MAIN_PLAN})")


def test_an_error_of_the_cc_readers_is_raised_again_with_its_files_in_front_unless_it_names_one():
    def failing(error: Exception):
        def call():
            raise error
        return call

    a, b = Path("/x/a.json"), Path("/x/b.json")
    for error in (InputError("no good"), forecast.ParamsError("no good"), plans.PlanError("no good")):
        with pytest.raises(InputError) as e:
            reread._naming([a], failing(error))
        assert str(e.value) == "/x/a.json: no good"
    with pytest.raises(InputError) as e:
        reread._naming([a, b], failing(InputError("no good")))
    assert str(e.value) == "/x/a.json, /x/b.json: no good"
    for error in (InputError("/x/b.json: line 2: no good"), plans.PlanError("cannot read the plan /x/b.json: gone")):
        with pytest.raises(InputError) as e:
            reread._naming([a, b], failing(error))
        assert str(e.value) == str(error)
    assert reread._naming([a], lambda: 7) == 7


@pytest.mark.parametrize("edit, problem", [
    (lambda root: (root / reread.PREDICTIONS / forecast.PREDICTIONS).unlink(),
     "cannot read the predictions in {dir}: No such file or directory: predictions.jsonl"),
    (lambda root: rewrite(root / reread.PREDICTIONS / forecast.MANIFEST,
                          lambda m: m.update(params_instructions="urged")),
     "the predictions in {dir} were made from the parameters of the instructions urged, and this main plan runs "
     "neutral; a plan of the kinds main and secondary runs only against predictions from its own variant's "
     "parameters"),
])
def test_a_refusal_of_the_predictions_that_names_no_file_names_both_of_theirs(own_study, edit, problem):
    edit(own_study)
    directory = own_study / reread.PREDICTIONS
    assert refused_study(own_study) == (f"{directory / forecast.MANIFEST}, {directory / forecast.PREDICTIONS}: "
                                        + problem.format(dir=directory))


def test_a_main_export_without_a_record_of_the_plan_is_refused_naming_it(own_study):
    path = own_study / reread.MAIN_EXPORT
    write_export(path, [session("zz", "nodes", 500, True, 1)])
    assert refused_study(own_study) == (
        f"{path}: the export files hold no record of the plan's {2 * len(TEST)} sessions")


def test_an_offline_table_without_a_calibration_question_is_refused_naming_the_files_of_the_parameters(own_study):
    path = own_study / reread.OFFLINE
    path.write_text("".join(line + "\n" for line in path.read_text(encoding="utf-8").splitlines()
                            if json.loads(line)["qid"] != "cA"), encoding="utf-8")
    assert refused_study(own_study) == (
        f"{own_study / reread.CALIBRATION_EXPORT}, {own_study / reread.CALIBRATION_PLAN}, {path}: question cA of the "
        "plan is not in the offline table's train")


def test_the_announced_recomputation_comes_first_among_the_measured_charged_pairs(rich):
    out, _, result = rich
    assert reread.CHARGED == (reread.MAIN_SCENARIO, reread.WHOLE_LIVE, reread.WHOLE_OFFLINE, reread.FURTHER_OFFLINE)
    assert [r["name"] for r in result["rates"]] == list(reread.DECISION) + list(reread.CHARGED)
    assert [(c["decision"], c["charged"]) for c in result["combinations"][:3]] == [
        (reread.AS_FROZEN, reread.MAIN_SCENARIO), (reread.AS_FROZEN, reread.WHOLE_LIVE),
        (reread.AS_FROZEN, reread.WHOLE_OFFLINE)]
    report = (out / reread.REPORT).read_text(encoding="utf-8")
    assert ("The first row is the main result of the confirmatory run. The second row is the recomputation the plan "
            "announced.") in report
    assert table_rows(report, f"## Overview: {A1}")[1][:2] == [reread.AS_FROZEN, reread.WHOLE_LIVE]
    assert [row[0] for row in table_rows(readme_section(), "## Rates of reading again")] == list(
        reread.DECISION) + list(reread.CHARGED)


def readme_section() -> str:
    """The README's section on this stage."""
    text = (BENCH / "README.md").read_text(encoding="utf-8")
    return "## Rates of reading again" + text.split("\n## Rates of reading again", 1)[1].split("\n## ", 1)[0]


def flat(text: str) -> str:
    return " ".join(text.split())


# Distinctive phrases of what the plan announced and of what the corners are and bound.
ANNOUNCED = ("The frozen test plan says that measure B3 measures how far real behaviour is from the main scenario",
             "recomputes the offline results with the measured rates",
             "live judgement is that recomputation: the two rates of B3, with the rules as they were frozen",
             "the rate of B3 after a live hit is charged after an offline hit",
             "Every other pair and every other combination was chosen after the sessions had been seen",
             "Nothing here has a bar, and nothing here judges a hypothesis.")
CORNERS = ("the four pairs made of the ends of the charged pair's two 95% Wilson intervals, with the decisions kept",
           "the mean cost of every policy but the hindsight oracle is linear in the two rates",
           "is quasi-convex in them and largest at a corner of the box of the two intervals",
           "is therefore an upper bound of the max excess over the whole box",
           "the smallest of the four is not a lower bound",
           "the box of two separate 95% intervals is not a joint 95% region")


def test_the_report_the_module_and_the_readme_say_what_the_plan_announced_and_what_the_corners_bound(rich):
    out, _, _ = rich
    report = (out / reread.REPORT).read_text(encoding="utf-8")
    head = report.split("\n## ", 1)[0]
    texts = {"report": head, "module": flat(reread.__doc__), "readme": flat(readme_section())}
    for where, text in texts.items():
        for words in ANNOUNCED + CORNERS:
            assert words in text, (where, words)
        for words in ("fixed neither", "the corners show it", "made after the sessions had been seen"):
            assert words not in text, (where, words)
    assert "do not include the uncertainty of the rates; the corners give a rough view of it." in head
    assert "not include the uncertainty of the rates; the corners give a rough view of it." in texts["readme"]
    assert "for that run its report is an analysis added afterwards" in texts["readme"]
    for c in loaded(out, reread.SUMMARY)["combinations"]:
        paragraph = report.split(f"## Decision pair: {c['decision']}. Charged pair: {c['charged']}\n", 1)[1].split(
            "\n|", 1)[0]
        for words in CORNERS:
            assert (words in paragraph) == (c["charged"] != reread.MAIN_SCENARIO), (c["charged"], words)
