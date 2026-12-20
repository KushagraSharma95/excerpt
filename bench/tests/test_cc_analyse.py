"""The study's measures (excerptbench.cc.analyse, `cc analyse`)."""
from __future__ import annotations

import hashlib
import json
import math
import random
from statistics import NormalDist

import pytest

from test_cc_forecast import make_plan, params_file, record, table_file, write_export
from test_cc_support import MODEL

from excerptbench.cc import analyse, cli, forecast
from excerptbench.cc import plan as plans

Z = NormalDist().inv_cdf(0.975)


def replay(seed, labels, resamples):
    """The cluster index of every unit and the clusters each resample draws, as `stats.Bootstrap` draws them:
    clusters numbered in order of first appearance, k of them drawn with replacement by random.Random(seed)."""
    index = {}
    for c in labels:
        index.setdefault(c, len(index))
    rng = random.Random(seed)
    return [index[c] for c in labels], [rng.choices(range(len(index)), k=len(index)) for _ in range(resamples)]


def resampled_means(values, labels, seed, resamples):
    member, draws = replay(seed, labels, resamples)
    out = []
    for draw in draws:
        total = sum(v for m, v in zip(member, values) for d in draw if d == m)
        count = sum(1 for m in member for d in draw if d == m)
        out.append(total / count)
    return out


def percentile(xs, q):
    """Linear interpolation between order statistics, written out."""
    xs = sorted(xs)
    pos = q * (len(xs) - 1)
    lo = math.floor(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


TAIL = (1 - 0.95) / 2


def call(capsys, *argv):
    code = cli.main([str(a) for a in argv])
    out, err = capsys.readouterr()
    return code, out, err


def interval(values, labels, seed, resamples):
    means = resampled_means(values, labels, seed, resamples)
    return [percentile(means, TAIL), percentile(means, 1 - TAIL)]


# ---------------------------------------------------------------- small rules

def test_wilson_by_hand():
    z2 = Z * Z
    assert analyse.wilson(0, 0) is None
    lo, hi = analyse.wilson(0, 1)  # p = 0: centre = half = (z^2 / 2) / (1 + z^2)
    assert lo == 0.0 and hi == pytest.approx(z2 / (1 + z2), abs=1e-12)
    lo, hi = analyse.wilson(1, 1)  # p = 1: centre - half = 1 / (1 + z^2)
    assert lo == pytest.approx(1 / (1 + z2), abs=1e-12) and hi == 1.0
    lo, hi = analyse.wilson(2, 3)
    centre = (2 / 3 + z2 / 6) / (1 + z2 / 3)
    half = Z * math.sqrt((2 / 3) * (1 / 3) / 3 + z2 / 36) / (1 + z2 / 3)
    assert (lo, hi) == (pytest.approx(centre - half, abs=1e-12), pytest.approx(centre + half, abs=1e-12))
    assert analyse.wilson(1, 3) == pytest.approx([1 - hi, 1 - lo], abs=1e-12)  # the interval mirrors


def test_measured_cost():
    calls = [[2, 690, 0, 3268, 100], [2, 1247, 0, 3958, 40]]
    assert analyse.measured({"units": 12.5, "calls": calls}, MODEL) == (12.5, False)
    # 2 + 1.25 * 690 + 0.1 * 3268 + 5 * 100 = 1691.3 and 2 + 1.25 * 1247 + 0.1 * 3958 + 5 * 40 = 2156.55
    assert analyse.measured({"calls": calls}, MODEL) == (pytest.approx(3847.85, abs=1e-9), True)
    assert analyse.measured({"units": None, "calls": calls}, MODEL)[1] is True
    assert analyse.measured({"calls": []}, MODEL) == (0.0, True)


def test_scores_and_events():
    assert analyse.score({"f1_final": 0.6, "has_final": True}) == 0.6
    assert analyse.score({"f1_final": 0.6, "has_final": False}) == 0.0  # no final line
    assert analyse.score({"f1_final": None, "has_final": True}) == 0.0
    assert analyse.score({"f1_final": 0.6}) == 0.6  # an older record without has_final
    assert analyse.score({"f1_full": 0.7, "has_final": False}, "f1_full") == 0.7
    assert analyse.score({"f1_full": None}, "f1_full") == 0.0
    assert analyse.whole_by_end({"whole_by_end": True, "fallback": False}) is True
    assert analyse.whole_by_end({"whole_by_end": None, "fallback": True}) is False
    assert analyse.whole_by_end({"fallback": True}) is True  # older record
    assert analyse.further_read({"reads": 2, "tools": ["read_file"]}) is True
    assert analyse.further_read({"reads": 1, "tools": ["read_file", "read_more"]}) is False
    assert analyse.further_read({"tools": ["read_file", "read_more"]}) is True  # older record


# ---------------------------------------------------------------- B1

def test_b1_by_hand():
    sessions = [record("q1", "whole", identity=[True]), record("q2", "nodes", identity=[True, False]),
                record("q3", "nodes", identity=[])]
    out = analyse.b1(sessions)
    assert (out["sessions"], out["entries"], out["true"]) == (3, 3, 2) and out["share_true"] == 2 / 3
    assert out["false_sessions"] == [["q2", "nodes"]]
    assert out["by_arm"] == {"whole": {"sessions": 1, "entries": 1, "true": 1, "share_true": 1.0},
                             "nodes": {"sessions": 2, "entries": 2, "true": 1, "share_true": 0.5}}
    assert analyse.b1([])["share_true"] is None


# ---------------------------------------------------------------- B2

PRED = {"q1": {"hit": True, "M": {"whole": 100, "nodes": 60}, "C": {"whole": 110, "nodes": 70}},
        "q2": {"hit": False, "M": {"whole": 200, "nodes": 250}, "C": {"whole": 210, "nodes": 190}},
        "q3": {"hit": True, "M": {"whole": 300, "nodes": 150}, "C": {"whole": 300, "nodes": 300}},
        "q4": {"hit": False, "M": {"whole": 50, "nodes": 40}, "C": {"whole": 50, "nodes": 40}}}
COST = {("q1", "whole"): 120.0, ("q1", "nodes"): 80.0, ("q2", "whole"): 220.0, ("q2", "nodes"): 200.0,
        ("q3", "whole"): 330.0, ("q3", "nodes"): 165.0}
DOCS = {"q1": "d1", "q2": "d2", "q3": "d3", "q4": "d3"}
STRATA = {"q1": 0, "q2": 1, "q3": 2, "q4": 2}


def test_b2_by_hand():
    pairs = ["q1", "q2", "q3"]
    m = analyse.b2(pairs, PRED, COST, "M", DOCS, STRATA, 6, 11)
    # differences whole - nodes, predicted and measured: q1 40 and 40 (right), q2 -50 and 20 (wrong),
    # q3 150 and 165 (right)
    assert (m["pairs"], m["right"], m["wrong"], m["zero"]) == (3, 2, 1, 0)
    assert m["sign_right"] == 2 / 3
    assert m["sign_right_interval"] == pytest.approx(interval([1.0, 0.0, 1.0], ["d1", "d2", "d3"], 11, 6))
    # errors |p - m| / m: q1 20/120 = 1/6, 20/80 = 1/4; q2 20/220 = 1/11, 50/200 = 1/4; q3 30/330 = 1/11,
    # 15/165 = 1/11; sorted 1/11 1/11 1/11 1/6 1/4 1/4, median (1/11 + 1/6) / 2 = 17/132
    assert m["median_abs_error"] == pytest.approx(17 / 132, abs=1e-15)
    assert m["median_abs_error_by_arm"] == pytest.approx({"whole": 1 / 11, "nodes": 1 / 4}, abs=1e-15)
    assert m["median_abs_error_by_stratum"] == pytest.approx({"0": 5 / 24, "1": 15 / 88, "2": 1 / 11}, abs=1e-15)
    assert m["median_abs_error_nodes_by_offline_hit"] == pytest.approx({"offline_hit": 15 / 88, "offline_miss": 0.25},
                                                                       abs=1e-15)
    assert m["pass"] is False and m["measured_zero"] == 0
    c = analyse.b2(pairs, PRED, COST, "C", DOCS, STRATA, 6, 11)
    # q1 40 and 40, q2 20 and 20 (right), q3 0 and 165 (a zero difference: wrong)
    assert (c["right"], c["wrong"], c["zero"]) == (2, 1, 1)
    # errors 1/12, 1/8, 1/22, 1/20, 1/11, 135/165 = 9/11: median (1/12 + 1/11) / 2 = 23/264
    assert c["median_abs_error"] == pytest.approx(23 / 264, abs=1e-15)


def test_b2_bar_edges():
    # four right pairs and one wrong (0.8), every relative error exactly 0.15: the bar passes at both edges
    pred, cost, docs, strata = {}, {}, {}, {}
    for i in range(5):
        q = f"p{i}"
        docs[q], strata[q] = f"d{i}", 0
        if i < 4:
            pred[q] = {"hit": True, "M": {"whole": 115.0, "nodes": 57.5}}  # 15/100 and 7.5/50
            cost[(q, "whole")], cost[(q, "nodes")] = 100.0, 50.0
        else:
            pred[q] = {"hit": False, "M": {"whole": 85.0, "nodes": 103.5}}  # 15/100 and 13.5/90, sign wrong
            cost[(q, "whole")], cost[(q, "nodes")] = 100.0, 90.0
    out = analyse.b2(list(pred), pred, cost, "M", docs, strata, 5, 1)
    assert out["sign_right"] == 0.8 and out["median_abs_error"] == 0.15 and out["pass"] is True
    cost[("p0", "nodes")] = 0.0  # a session measured at 0 is left out of the errors and counted
    out = analyse.b2(list(pred), pred, cost, "M", docs, strata, 5, 1)
    assert out["measured_zero"] == 1
    tie = dict(cost)
    tie[("p0", "nodes")] = 100.0  # a measured tie is wrong: 3 right of 5
    out = analyse.b2(list(pred), pred, tie, "M", docs, strata, 5, 1)
    assert (out["right"], out["zero"], out["sign_right"], out["pass"]) == (3, 1, 0.6, False)
    empty = analyse.b2([], pred, cost, "M", docs, strata, 5, 1)
    assert (empty["sign_right"], empty["median_abs_error"], empty["pass"]) == (None, None, False)


# ---------------------------------------------------------------- B3

def nodes_record(qid, first, whole=False, reads=1, **kw):
    kw.setdefault("tools", ["read_file"] * reads)
    return record(qid, "nodes", first_read=first, whole_by_end=whole, reads=reads, **kw)


def b3_sessions():
    return [nodes_record("q1", {"whole": False, "hit": False}, True, 2),
            nodes_record("q2", {"whole": False, "hit": True}, False, 1),
            nodes_record("q3", {"whole": False, "hit": False}, False, 2),
            nodes_record("q4", {"whole": False, "hit": True}, False, 1),
            nodes_record("q5", {"whole": False, "hit": False}, True, 3),
            nodes_record("q6", {"whole": False, "hit": True}, True, 2),
            nodes_record("q7", {"whole": True, "hit": True}, True, 1),  # first read was the whole file
            nodes_record("q8", None, False, 0),  # no first read
            nodes_record("q9", {"whole": False, "hit": None}, False, 1)]  # no judgement


B3_DOCS = {"q1": "a", "q2": "a", "q3": "b", "q4": "b", "q5": "c", "q6": "c", "q7": "c", "q8": "d", "q9": "d"}


def test_b3_by_hand():
    out = analyse.b3(b3_sessions(), B3_DOCS, 7, 5)
    assert (out["sessions"], out["first_read_whole"], out["no_first_read"], out["no_judgement"]) == (6, 1, 1, 1)
    w = out["whole_by_end"]
    # misses q1 (yes), q3 (no), q5 (yes): 2/3; hits q2 (no), q4 (no), q6 (yes): 1/3
    assert (w["misses"], w["miss_events"], w["hits"], w["hit_events"]) == (3, 2, 3, 1)
    assert w["rate_miss"] == 2 / 3 and w["rate_hit"] == 1 / 3 and w["difference"] == pytest.approx(1 / 3)
    assert w["rate_miss_interval"] == analyse.wilson(2, 3) and w["rate_hit_interval"] == analyse.wilson(1, 3)
    # documents a, b, c each hold one miss and one hit; a resample drawing a n_a times, b n_b times and c n_c
    # times has rate(miss) = (n_a + n_c) / 3 and rate(hit) = n_c / 3, so the difference is n_a / 3
    _, draws = replay(5, ["a", "a", "b", "b", "c", "c"], 7)
    diffs = [draw.count(0) / 3 for draw in draws]
    assert w["lower_97_5"] == pytest.approx(percentile(diffs, 0.025), abs=1e-12) and w["left_out"] == 0
    assert w["pass"] is (w["lower_97_5"] > 0) and w["evaluable"] is True
    f = out["further_read"]
    # reads above 1: misses 3 of 3, hits q6 only: 1 - 1/3; per resample 1 - n_c / 3
    assert (f["rate_miss"], f["rate_hit"]) == (1.0, 1 / 3)
    assert f["lower_97_5"] == pytest.approx(percentile([1 - draw.count(2) / 3 for draw in draws], 0.025), abs=1e-12)


def test_b3_without_misses_is_not_evaluable():
    sessions = [s for s in b3_sessions() if (s["first_read"] or {}).get("hit") is not False]
    w = analyse.b3(sessions, B3_DOCS, 20, 5)["whole_by_end"]
    assert (w["misses"], w["rate_miss"], w["rate_miss_interval"], w["difference"]) == (0, None, None, None)
    assert (w["evaluable"], w["pass"], w["lower_97_5"], w["left_out"]) == (False, False, None, None)
    nothing = analyse.b3([], B3_DOCS, 20, 5)
    assert nothing["sessions"] == 0 and nothing["whole_by_end"]["evaluable"] is False


def test_b3_counts_the_resamples_left_out():
    # document a holds only a miss (with the event), document b only a hit (without): a resample that draws a
    # single document has no hit or no miss and is left out; the others give 1 - 0 = 1
    sessions = [nodes_record("m", {"whole": False, "hit": False}, True, 2),
                nodes_record("h", {"whole": False, "hit": True}, False, 1)]
    w = analyse.b3(sessions, {"m": "a", "h": "b"}, 40, 3)["whole_by_end"]
    _, draws = replay(3, ["a", "b"], 40)
    left = sum(1 for d in draws if d[0] == d[1])
    assert w["left_out"] == left and 0 < left < 40
    assert w["lower_97_5"] == 1.0 and w["pass"] is True


def test_b3_reads_older_records():
    older = []
    for qid, hit, more in (("o1", False, True), ("o2", True, False)):
        r = nodes_record(qid, {"whole": False, "hit": hit}, fallback=more,
                         tools=["read_file", "read_more"] if more else ["read_file"])
        del r["whole_by_end"], r["reads"]
        older.append(r)
    out = analyse.b3(older, {"o1": "a", "o2": "a"}, 10, 1)
    assert out["whole_by_end"]["difference"] == 1.0 and out["further_read"]["difference"] == 1.0
    # one document: every resample is the sample itself
    assert out["whole_by_end"]["lower_97_5"] == 1.0 and out["whole_by_end"]["left_out"] == 0


# ---------------------------------------------------------------- B4

def b4_arms():
    whole = {"q1": record("q1", "whole", f1_final=0.5, f1_full=0.5),
             "q2": record("q2", "whole", f1_final=0.8, f1_full=0.9),
             "q3": record("q3", "whole", f1_final=None, f1_full=None)}
    nodes = {"q1": record("q1", "nodes", f1_final=0.75, f1_full=0.75, first_read={"whole": False, "hit": True}),
             "q2": record("q2", "nodes", f1_final=0.6, f1_full=0.7, has_final=False,
                          first_read={"whole": False, "hit": False}),
             "q3": record("q3", "nodes", f1_final=0.4, f1_full=0.4, first_read=None)}
    return {"whole": whole, "nodes": nodes}


def test_b4_by_hand():
    by_arm = b4_arms()
    out = analyse.b4(["q1", "q2", "q3"], by_arm, PRED, DOCS, STRATA, 6, 3)
    # scores whole 0.5, 0.8, 0 (null); nodes 0.75, 0 (no final line), 0.4: differences x 100: 25, -80, 40
    assert out["mean_whole"] == pytest.approx(130 / 3) and out["mean_nodes"] == pytest.approx(115 / 3)
    assert out["difference"] == -5.0 and out["pairs"] == 3
    assert out["interval"] == pytest.approx(interval([25.0, -80.0, 40.0], ["d1", "d2", "d3"], 3, 6))
    assert (out["claim_allowed"], out["equal_within_3"]) == (False, False)
    hit, miss = out["by_offline_hit"]["offline_hit"], out["by_offline_hit"]["offline_miss"]
    assert (hit["pairs"], hit["difference"], miss["pairs"], miss["difference"]) == (2, 32.5, 1, -80.0)
    live = out["by_live_first_hit"]
    assert (live["live_hit"]["difference"], live["live_miss"]["difference"], live["no_judgement"]) == (25.0, -80.0, 1)
    assert {k: v["difference"] for k, v in out["by_stratum"].items()} == {"0": 25.0, "1": -80.0, "2": 40.0}
    # f1_full: whole 0.5, 0.9, 0; nodes 0.75, 0.7, 0.4: 25, -20, 40
    assert out["secondary_f1_full"]["difference"] == pytest.approx(15.0)
    assert "claim_allowed" not in out["secondary_f1_full"]


def claim_arms(n, whole, nodes):
    qids = [f"c{i}" for i in range(n)]
    return qids, {"whole": {q: record(q, "whole", f1_final=whole) for q in qids},
                  "nodes": {q: record(q, "nodes", f1_final=nodes) for q in qids}}, {q: q for q in qids}


def test_b4_claim_needs_870_pairs_and_a_narrow_interval(monkeypatch):
    pred = {}
    qids, arms, docs = claim_arms(870, 0.5, 0.5)
    pred = {q: {"hit": True} for q in qids}
    strata = {q: 0 for q in qids}
    out = analyse.b4(qids, arms, pred, docs, strata, 10, 1)
    assert (out["claim_allowed"], out["interval"], out["equal_within_3"]) == (True, [0.0, 0.0], True)
    out = analyse.b4(qids[:869], arms, pred, docs, strata, 10, 1)
    assert (out["claim_allowed"], out["equal_within_3"]) == (False, False)
    qids, arms, docs = claim_arms(870, 0.5, 0.53125)  # every difference 3.125
    out = analyse.b4(qids, arms, pred, docs, strata, 10, 1)
    assert out["interval"] == [3.125, 3.125] and out["equal_within_3"] is False
    monkeypatch.setattr(analyse, "EQUAL_MARGIN", 3.125)  # an interval on the edge is not strictly inside
    assert analyse.b4(qids, arms, pred, docs, strata, 10, 1)["equal_within_3"] is False


# ---------------------------------------------------------------- the whole analysis

def study_records():
    """Records of the main plan of q1..q4 (q4's nodes session failed), one session not in the plan."""
    rec = []
    for q, (mw, mn) in {"q1": (120.0, 80.0), "q2": (220.0, 200.0), "q3": (330.0, 165.0)}.items():
        rec.append(record(q, "whole", "no_final_line" if q == "q3" else "ok", calls=[(2, 10, 0, 4000, 5)] * 2,
                          tools=["read_file"], tool_tokens=[9], units=mw, f1_final=0.5, f1_full=0.5,
                          first_read={"whole": True, "hit": True}, whole_by_end=True, reads=1))
        rec.append(record(q, "nodes", "max_turns" if q == "q3" else "ok", calls=[(2, 10, 0, 4000, 5)] * 2,
                          tools=["read_file"], tool_tokens=[9], units=mn, f1_final=0.5, f1_full=0.5,
                          first_read={"whole": False, "hit": q != "q2"}, whole_by_end=q == "q2", reads=1))
    rec.append(record("q4", "whole", calls=[[2, 690, 0, 3268, 100], [2, 1247, 0, 3958, 40]], tools=["read_file"],
                      tool_tokens=[9]))
    del rec[-1]["units"]  # an older record: priced from its calls, 3847.85 units
    rec.append(record("q4", "nodes", "error", calls=[(2, 10, 0, 0, 5)], identity=[], units=3.0))
    rec.append(record("q9", "whole", units=1000.0))
    return rec


def study_plan():
    sessions = []
    for q in ("q1", "q2", "q3", "q4"):
        for arm in ("whole", "nodes"):
            sessions.append({"n": len(sessions), "qid": q, "doc_id": DOCS[q], "arm": arm, "stratum": STRATA[q],
                             "file_tokens": 100})
    plan = {"protocol": "cc-1", "kind": "main", "seed": 1, "dataset": "qasper", "split": "test", "model": MODEL,
            "thresholds": [0, 0], "sessions": sessions, "instructions": "neutral", "source": {}}
    plans.validate(plan)
    return plan


def test_analyse_by_hand():
    records = {(r["qid"], r["arm"]): r for r in study_records()}
    plan = study_plan()
    out = analyse.analyse(records, plan, PRED, 6, 11)
    assert (out["kind"], out["model"], out["profile"], out["instructions"]) == ("main", MODEL, "haiku-5.5", "neutral")
    assert out["plan_sha256"] == plans.plan_hash(plan) and (out["resamples"], out["seed"]) == (6, 11)
    assert out["B2"]["M"] == analyse.b2(["q1", "q2", "q3"], PRED, COST, "M", DOCS, STRATA, 6, 11)
    assert out["B2"]["C"]["zero"] == 1
    assert out["B1"]["entries"] == 7 and out["B1"]["share_true"] == 1.0  # one entry each, the q4 error left out
    b3 = out["B3"]
    assert (b3["sessions"], b3["whole_by_end"]["misses"], b3["whole_by_end"]["hits"]) == (3, 1, 2)
    assert b3["whole_by_end"]["rate_miss"] == 1.0 and b3["whole_by_end"]["rate_hit"] == 0.0
    assert out["B4"]["pairs"] == 3 and out["B4"]["difference"] == 0.0
    d = out["description"]
    assert (d["planned_pairs"], d["complete_pairs"], d["foreign"], d["missing"], d["priced_from_calls"]) == \
        (4, 3, 1, 0, 1)
    assert d["sessions"] == {"error": {"nodes": 1}, "max_turns": {"nodes": 1}, "no_final_line": {"whole": 1},
                             "ok": {"nodes": 2, "whole": 3}}
    assert d["usable"] == {"max_turns": {"nodes": 1}, "no_final_line": {"whole": 1}, "ok": {"nodes": 2, "whole": 3}}
    assert d["no_first_read"] == {"whole": 1, "nodes": 0}  # q4's whole session
    assert d["nodes_cheaper_share"] == 1.0  # 80 < 120, 200 < 220, 165 < 330
    assert d["median_cost_ratio"] == pytest.approx(2 / 3)  # 2/3, 10/11, 1/2
    assert d["cost_ratio_left_out"] == 0
    assert d["mean_cost"] == {"whole": {"all": pytest.approx(670 / 3), "0": 120.0, "1": 220.0, "2": 330.0},
                              "nodes": {"all": pytest.approx(445 / 3), "0": 80.0, "1": 200.0, "2": 165.0}}
    assert d["calls"] == {"whole": [[2, 3]], "nodes": [[2, 3]]}
    assert d["tool_sequences"] == {"whole": [["read_file", 3]], "nodes": [["read_file", 3]]}
    assert d["call1_cached_share"] == 1.0
    assert d["agreement"] == {"live_hit_offline_hit": 2, "live_hit_offline_miss": 0, "live_miss_offline_hit": 0,
                              "live_miss_offline_miss": 1}
    # all eight sessions of the plan: 120 + 80 + 220 + 200 + 330 + 165 + 3847.85 + 3
    assert d["total"]["units"] == pytest.approx(4965.85) and d["total"]["profile"] == "haiku-5.5"
    assert d["total"]["usd"] == pytest.approx(4965.85 * 0.10 / 1e6)


SENTENCE = ("The predictions were made from the parameters of the instruction variant neutral, not of this plan's "
            "variant urged.")


def test_predictions_from_another_variant_are_named():
    records = {(r["qid"], r["arm"]): r for r in study_records()}
    plan = dict(study_plan(), instructions="urged")
    for given in (None, "urged", "neutral"):
        out = analyse.analyse(records, plan, PRED, 6, 11, params_instructions=given)
        assert (out["instructions"], out["params_instructions"]) == ("urged", given)
        lines = analyse.markdown(out).split("\n")
        assert (SENTENCE in lines) is (given == "neutral")
        if given == "neutral":
            assert lines[2].startswith("Model ") and lines[3:6] == ["", SENTENCE, ""]
    assert analyse.analyse(records, study_plan(), PRED, 6, 11)["params_instructions"] is None


def test_write_rounds_and_never_overwrites(tmp_path):
    records = {(r["qid"], r["arm"]): r for r in study_records()}
    out = analyse.analyse(records, study_plan(), PRED, 6, 11)
    json_sha, md_sha = analyse.write(out, tmp_path / "a")
    text = (tmp_path / "a" / "analysis.json").read_text(encoding="ascii")
    assert hashlib.sha256(text.encode("ascii")).hexdigest() == json_sha
    data = json.loads(text)
    assert text == json.dumps(data, indent=1, sort_keys=True) + "\n"
    assert data["B2"]["M"]["median_abs_error"] == round(17 / 132, 6) == 0.128788
    md = (tmp_path / "a" / "analysis.md").read_text(encoding="ascii")
    assert hashlib.sha256(md.encode("ascii")).hexdigest() == md_sha
    assert "| M | 3 | 2 | 1 | 0 | 0.667 |" in md and "| failed |" in md
    assert "\u2014" not in md and "\u2013" not in md  # long dashes (the file is also read as ASCII above)
    with pytest.raises(forecast.InputError, match="analysis.json exists"):
        analyse.write(out, tmp_path / "a")
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "analysis.md").write_text("keep\n", encoding="utf-8")
    with pytest.raises(forecast.InputError, match="analysis.md exists"):
        analyse.write(out, tmp_path / "b")
    assert [p.name for p in (tmp_path / "b").iterdir()] == ["analysis.md"]


def test_rounded():
    assert analyse.rounded({"a": [1 / 3, -1e-9, 2], "b": (0.1234565,)}) == {"a": [0.333333, 0.0, 2],
                                                                          "b": [round(0.1234565, 6)]}
    assert math.copysign(1, analyse.rounded(-1e-9)) == 1.0


# ---------------------------------------------------------------- the command

def test_analyse_command(tmp_path, capsys):
    plan = make_plan("main", "test", ["qX", "qY"], strata=[0, 2])
    plan_path = tmp_path / "main.plan"
    plan_path.write_text(plans.dumps(plan), encoding="utf-8")
    offline = table_file(tmp_path / "offline.jsonl")
    params = params_file(tmp_path / "params.json")
    assert cli.main(["predict", "--plan", str(plan_path), "--offline", str(offline), "--params", str(params),
                     "--out", str(tmp_path / "pred")]) == 0
    capsys.readouterr()
    sha = hashlib.sha256((tmp_path / "pred" / "manifest.json").read_bytes()).hexdigest()
    rows = [record("qX", "whole", units=3800.0, first_read={"whole": True, "hit": True}, f1_final=0.5),
            record("qX", "nodes", units=2900.0, first_read={"whole": False, "hit": True}, f1_final=0.5),
            record("qY", "whole", units=5300.0, first_read={"whole": True, "hit": True}, f1_final=0.5),
            record("qY", "nodes", units=6400.0, first_read={"whole": False, "hit": False}, f1_final=0.25,
                   whole_by_end=True)]
    rows = [dict(r, manifest_sha256=sha) for r in rows]
    export = write_export(tmp_path / "main.jsonl", rows)
    out = tmp_path / "analysis"
    argv = ["analyse", "--export", export, "--plan", plan_path, "--predictions", tmp_path / "pred", "--out", out,
            "--resamples", 50]
    code, printed, err = call(capsys, *argv)
    assert (code, err) == (0, ""), err
    data = json.loads((out / "analysis.json").read_text(encoding="ascii"))
    # predicted M: qX 3847.85 / 2892.85, qY 5260.35 / 6442.8: both signs right (measured 900 and -1100) and
    # every relative error below 0.013, so M passes; C: qX 4140.04 / 3104.34 right, qY 5580.79 / 5135.82 wrong
    assert (data["B2"]["M"]["right"], data["B2"]["C"]["right"]) == (2, 1)
    assert (data["B2"]["M"]["pass"], data["B2"]["C"]["pass"]) == (True, False)
    # B3: qY's nodes session missed and had the whole file by the end, qX's hit and did not; every resample
    # that has both gives 1 - 0
    assert data["B3"]["whole_by_end"]["lower_97_5"] == 1.0 and data["B3"]["whole_by_end"]["pass"] is True
    assert data["export_sha256"] == [hashlib.sha256(export.read_bytes()).hexdigest()]
    assert data["manifest_sha256"] == hashlib.sha256((tmp_path / "pred" / "manifest.json").read_bytes()).hexdigest()
    assert (data["seed"], data["resamples"]) == (20261215, 50)
    assert (data["instructions"], data["params_instructions"]) == ("neutral", "neutral")
    assert "were made from the parameters" not in (out / "analysis.md").read_text(encoding="ascii")
    lines = printed.splitlines()
    assert len(lines) == 3 and lines[0].startswith(f"{out / 'analysis.json'}: sha256 ")
    assert lines[1] == "complete pairs 2 of 2; B2 M passed, B2 C failed, B3 passed"
    assert lines[2].startswith("B4 nodes - whole -12.50 (interval ")
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    code, printed, err = call(capsys, *argv)
    assert code == 2 and "exists" in err and {p.name: p.read_bytes() for p in out.iterdir()} == before
    other = make_plan("main", "test", ["qX"])
    other_path = tmp_path / "other.plan"
    other_path.write_text(plans.dumps(other), encoding="utf-8")
    code, printed, err = call(capsys, "analyse", "--export", export, "--plan", other_path, "--predictions",
                              tmp_path / "pred", "--out", tmp_path / "x")
    assert code == 2 and "are for the plan" in err and not (tmp_path / "x").exists()
    code, printed, err = call(capsys, "analyse", "--export", export, "--plan", plan_path, "--predictions",
                              tmp_path / "pred", "--out", tmp_path / "y", "--resamples", 0)
    assert code == 2 and "positive integer" in err



def test_analyse_names_predictions_from_another_variant(tmp_path, capsys):
    plan = make_plan("exploratory", "train", ["qA", "qC"], instructions="urged")
    plan_path = tmp_path / "exploratory.plan"
    plan_path.write_text(plans.dumps(plan), encoding="utf-8")
    offline = table_file(tmp_path / "offline.jsonl")
    params = params_file(tmp_path / "params.json")  # the instructions neutral
    pred = tmp_path / "pred"
    assert cli.main(["predict", "--plan", str(plan_path), "--offline", str(offline), "--params", str(params),
                     "--out", str(pred), "--allow-other-instructions"]) == 0
    capsys.readouterr()
    rows = [record(q, arm, units=units, first_read={"whole": arm == "whole", "hit": True}, f1_final=0.5)
            for q, arm, units in (("qA", "whole", 3800.0), ("qA", "nodes", 2900.0), ("qC", "whole", 4500.0),
                                  ("qC", "nodes", 3100.0))]
    export = write_export(tmp_path / "exploratory.jsonl", rows)
    argv = ["analyse", "--export", export, "--plan", plan_path, "--resamples", 20]
    code, printed, err = call(capsys, *argv, "--predictions", pred, "--out", tmp_path / "analysis")
    assert (code, err) == (0, ""), err
    data = json.loads((tmp_path / "analysis" / "analysis.json").read_text(encoding="ascii"))
    assert (data["kind"], data["instructions"], data["params_instructions"]) == ("exploratory", "urged", "neutral")
    assert (tmp_path / "analysis" / "analysis.md").read_text(encoding="ascii").count(SENTENCE) == 1
    # a manifest written without the two variants: params_instructions is null and nothing is said
    old = tmp_path / "old"
    old.mkdir()
    (old / "predictions.jsonl").write_bytes((pred / "predictions.jsonl").read_bytes())
    manifest = json.loads((pred / "manifest.json").read_text(encoding="ascii"))
    (old / "manifest.json").write_text(json.dumps({k: v for k, v in manifest.items()
                                                   if k not in ("instructions", "params_instructions")}),
                                       encoding="ascii")
    code, printed, err = call(capsys, *argv, "--predictions", old, "--out", tmp_path / "old-analysis")
    assert (code, err) == (0, ""), err
    data = json.loads((tmp_path / "old-analysis" / "analysis.json").read_text(encoding="ascii"))
    assert data["params_instructions"] is None
    md = (tmp_path / "old-analysis" / "analysis.md").read_text(encoding="ascii")
    assert "were made from the parameters" not in md


# ---------------------------------------------------------------- the predictions a main plan's sessions ran with

def main_study(tmp_path, capsys, kind="main"):
    """A plan of qX and qY with its predictions from `cc predict`; returns the plan's path, the predictions'
    directory, the manifest's SHA-256 and four records of the plan's sessions."""
    plan = make_plan(kind, "test", ["qX", "qY"], strata=[0, 2])
    plan_path = tmp_path / f"{kind}.plan"
    plan_path.write_text(plans.dumps(plan), encoding="utf-8")
    offline = table_file(tmp_path / "offline.jsonl")
    params = params_file(tmp_path / "params.json")
    pred = tmp_path / "pred"
    assert cli.main(["predict", "--plan", str(plan_path), "--offline", str(offline), "--params", str(params),
                     "--out", str(pred)]) == 0
    capsys.readouterr()
    sha = hashlib.sha256((pred / "manifest.json").read_bytes()).hexdigest()
    rows = [record(q, arm, units=units, first_read={"whole": arm == "whole", "hit": True}, f1_final=0.5)
            for q, arm, units in (("qX", "whole", 3800.0), ("qX", "nodes", 2900.0), ("qY", "whole", 5300.0),
                                  ("qY", "nodes", 6400.0))]
    return plan_path, pred, sha, rows


@pytest.mark.parametrize("kind", ["main", "secondary"])
def test_a_main_plan_is_measured_only_against_the_predictions_its_sessions_ran_with(tmp_path, capsys, kind):
    plan_path, pred, sha, rows = main_study(tmp_path, capsys, kind)
    other = "0123456789ab" + "c" * 52
    for name, change, first, words in (
            ("none", {}, ("qX", "whole"), f"has the SHA-256 none, not {sha[:12]}"),
            ("other", {"manifest_sha256": other}, ("qX", "whole"), f"has the SHA-256 0123456789ab, not {sha[:12]}"),
            ("last", "last", ("qY", "nodes"), f"has the SHA-256 none, not {sha[:12]}")):
        if change == "last":
            records = [dict(r, manifest_sha256=sha) for r in rows[:3]] + [rows[3]]
        else:
            records = [dict(r, **change) for r in rows]
        export = write_export(tmp_path / f"{name}.jsonl", records)
        out = tmp_path / f"analysis-{name}"
        code, printed, err = call(capsys, "analyse", "--export", export, "--plan", plan_path, "--predictions", pred,
                                  "--out", out, "--resamples", 20)
        assert code == 2 and printed == "" and err.count("\n") == 1 and not out.exists(), err
        assert f"question {first[0]} arm {first[1]} was run with the predictions whose manifest {words}" in err
        assert f"a {kind} plan is measured only against the predictions its sessions ran with" in err
        with pytest.raises(analyse.AnalysisError, match=f"question {first[0]} arm {first[1]}"):
            analyse.check_records({(r["qid"], r["arm"]): r for r in records}, plans.load(plan_path), sha)
    export = write_export(tmp_path / "right.jsonl", [dict(r, manifest_sha256=sha) for r in rows])
    code, printed, err = call(capsys, "analyse", "--export", export, "--plan", plan_path, "--predictions", pred,
                              "--out", tmp_path / "analysis", "--resamples", 20)
    assert (code, err) == (0, ""), err
    assert json.loads((tmp_path / "analysis" / "analysis.json").read_text(encoding="ascii"))["manifest_sha256"] == sha


def test_records_outside_the_plan_need_no_manifest(tmp_path, capsys):
    plan_path, pred, sha, rows = main_study(tmp_path, capsys)
    stranger = record("qZ", "whole", units=1.0)  # not in the plan: counted as foreign, not checked
    export = write_export(tmp_path / "main.jsonl", [dict(r, manifest_sha256=sha) for r in rows] + [stranger])
    code, printed, err = call(capsys, "analyse", "--export", export, "--plan", plan_path, "--predictions", pred,
                              "--out", tmp_path / "analysis", "--resamples", 20)
    assert (code, err) == (0, ""), err
    assert json.loads((tmp_path / "analysis" / "analysis.json").read_text(encoding="ascii"))["description"][
        "foreign"] == 1


def test_a_main_plan_is_analysed_only_with_predictions_of_its_own_variant(tmp_path, capsys):
    plan_path, pred, sha, rows = main_study(tmp_path, capsys)
    manifest = json.loads((pred / "manifest.json").read_text(encoding="ascii"))
    for name, change, words in (("foreign", {"params_instructions": "urged"},
                                 "made from the parameters of the instructions urged, and this main plan runs neutral"),
                                ("old", None, "has no instructions; a plan of the kinds main and secondary")):
        d = tmp_path / name
        d.mkdir()
        (d / "predictions.jsonl").write_bytes((pred / "predictions.jsonl").read_bytes())
        text = json.dumps(dict(manifest, **change) if change else
                          {k: v for k, v in manifest.items() if k not in ("instructions", "params_instructions")})
        (d / "manifest.json").write_text(text, encoding="ascii")
        d_sha = hashlib.sha256(text.encode("ascii")).hexdigest()
        export = write_export(tmp_path / f"{name}.jsonl", [dict(r, manifest_sha256=d_sha) for r in rows])
        code, printed, err = call(capsys, "analyse", "--export", export, "--plan", plan_path, "--predictions", d,
                                  "--out", tmp_path / f"analysis-{name}", "--resamples", 20)
        assert code == 2 and printed == "" and err.count("\n") == 1 and words in err, err
        assert not (tmp_path / f"analysis-{name}").exists()


def test_an_exploratory_plan_needs_no_manifest_in_its_records(tmp_path, capsys):
    plan = make_plan("exploratory", "train", ["qA", "qC"])
    plan_path = tmp_path / "exploratory.plan"
    plan_path.write_text(plans.dumps(plan), encoding="utf-8")
    pred = tmp_path / "pred"
    assert cli.main(["predict", "--plan", str(plan_path), "--offline", str(table_file(tmp_path / "offline.jsonl")),
                     "--params", str(params_file(tmp_path / "params.json")), "--out", str(pred)]) == 0
    capsys.readouterr()
    rows = [record(q, arm, units=units, first_read={"whole": arm == "whole", "hit": True}, f1_final=0.5)
            for q, arm, units in (("qA", "whole", 3800.0), ("qA", "nodes", 2900.0), ("qC", "whole", 4500.0),
                                  ("qC", "nodes", 3100.0))]
    for name, records in (("none", rows), ("mixed", [dict(rows[0], manifest_sha256="ab" * 32)] + rows[1:])):
        export = write_export(tmp_path / f"{name}.jsonl", records)
        code, printed, err = call(capsys, "analyse", "--export", export, "--plan", plan_path, "--predictions", pred,
                                  "--out", tmp_path / name, "--resamples", 20)
        assert (code, err) == (0, ""), err
    a = json.loads((tmp_path / "none" / "analysis.json").read_text(encoding="ascii"))
    b = json.loads((tmp_path / "mixed" / "analysis.json").read_text(encoding="ascii"))
    assert {k: v for k, v in a.items() if k != "export_sha256"} == {k: v for k, v in b.items() if k != "export_sha256"}
    analyse.check_records({(r["qid"], r["arm"]): r for r in rows}, plan, "f" * 64)


def test_an_export_without_a_record_of_the_plan_is_refused(tmp_path, capsys):
    plan_path, pred, sha, rows = main_study(tmp_path, capsys)
    export = write_export(tmp_path / "elsewhere.jsonl", [dict(record("qQ", arm, units=1.0), manifest_sha256=sha)
                                                         for arm in ("whole", "nodes")])
    code, printed, err = call(capsys, "analyse", "--export", export, "--plan", plan_path, "--predictions", pred,
                              "--out", tmp_path / "analysis", "--resamples", 20)
    assert code == 2 and printed == "" and err.count("\n") == 1 and not (tmp_path / "analysis").exists()
    assert "the export files hold no record of the plan's 4 sessions" in err
    with pytest.raises(analyse.AnalysisError, match="no record of the plan's 4 sessions"):
        analyse.check_records({}, plans.load(plan_path), sha)
    exploratory = make_plan("exploratory", "train", ["qA"])
    with pytest.raises(analyse.AnalysisError, match="no record of the plan's 2 sessions"):
        analyse.check_records({("qX", "whole"): rows[0]}, exploratory, sha)


def test_a_measure_that_is_not_finite_writes_nothing(tmp_path):
    records = {(r["qid"], r["arm"]): dict(r, units=1e-320) for r in study_records()}  # relative errors overflow
    out = analyse.analyse(records, study_plan(), PRED, 6, 11)
    assert out["B2"]["M"]["median_abs_error"] == math.inf
    with pytest.raises(analyse.AnalysisError, match="not a finite number"):
        analyse.write(out, tmp_path / "a")
    assert not (tmp_path / "a").exists()


# ---------------------------------------------------------------- bars on rounded numbers

def test_bars_compare_numbers_rounded_to_twelve_decimals():
    assert analyse.BAR_DECIMALS == 12 and analyse.at_bar(0.1 + 0.05) == 0.15
    assert analyse.b2_passes(0.8, 0.15000000000000002) is True
    assert analyse.b2_passes(0.8, 0.150000000001) is False
    assert analyse.b2_passes(0.799999999999, 0.1) is False
    assert analyse.b2_passes(0.7999999999999999, 0.1) is True  # 0.8 once rounded
    assert analyse.b2_passes(None, 0.1) is False and analyse.b2_passes(0.9, None) is False
    assert analyse.b3_passes(1e-17) is False and analyse.b3_passes(1e-12) is True and analyse.b3_passes(0.0) is False
    assert analyse.b4_inside([-1.0, 2.9999999999999996]) is False
    assert analyse.b4_inside([-2.9999999999999996, 1.0]) is False
    assert analyse.b4_inside([-2.999999999999, 2.999999999999]) is True
    assert analyse.b4_inside([-3.0, 0.0]) is False and analyse.b4_inside(None) is False


def test_b2_passes_at_its_boundary_despite_floating_point_noise():
    # every pair: whole measured 100, predicted 110 (error 0.1); nodes measured 50, predicted 60 (error 0.2);
    # the median error is (0.1 + 0.2) / 2, which floating point gives as 0.15000000000000002
    pred, cost, docs, strata = {}, {}, {}, {}
    for i in range(4):
        q = f"e{i}"
        docs[q], strata[q] = f"d{i}", 0
        pred[q] = {"hit": True, "M": {"whole": 110.0, "nodes": 60.0}}
        cost[(q, "whole")], cost[(q, "nodes")] = 100.0, 50.0
    out = analyse.b2(list(pred), pred, cost, "M", docs, strata, 5, 1)
    assert out["median_abs_error"] == 0.15000000000000002 and out["sign_right"] == 1.0 and out["pass"] is True
    for q in pred:  # every relative error 0.150000000001, up to floating point
        pred[q]["M"] = {"whole": 100.0 * 1.150000000001, "nodes": 50.0 * 1.150000000001}
    out = analyse.b2(list(pred), pred, cost, "M", docs, strata, 5, 1)
    assert round(out["median_abs_error"], 12) == 0.150000000001 and out["pass"] is False


def test_b4_lower_end_on_the_margin_is_not_inside():
    qids, arms, docs = claim_arms(870, 0.5, 0.47)  # every difference (0.47 - 0.5) x 100, -3 up to rounding
    pred = {q: {"hit": True} for q in qids}
    out = analyse.b4(qids, arms, pred, docs, {q: 0 for q in qids}, 10, 1)
    assert analyse.at_bar(out["interval"][0]) == -3.0 and out["equal_within_3"] is False
    qids, arms, docs = claim_arms(870, 0.5, 0.4725)
    out = analyse.b4(qids, arms, pred, docs, {q: 0 for q in qids}, 10, 1)
    assert out["claim_allowed"] is True and out["equal_within_3"] is True


# ---------------------------------------------------------------- rules pinned by hand

def test_a_zero_difference_is_never_a_right_sign():
    docs, strata = {"z1": "a", "z2": "b"}, {"z1": 0, "z2": 0}
    # z1: predicted difference 0, measured -10; z2: predicted -10, measured 0
    pred = {"z1": {"hit": True, "M": {"whole": 50.0, "nodes": 50.0}},
            "z2": {"hit": True, "M": {"whole": 40.0, "nodes": 50.0}}}
    cost = {("z1", "whole"): 40.0, ("z1", "nodes"): 50.0, ("z2", "whole"): 50.0, ("z2", "nodes"): 50.0}
    out = analyse.b2(["z1", "z2"], pred, cost, "M", docs, strata, 5, 1)
    assert (out["right"], out["wrong"], out["zero"], out["sign_right"]) == (0, 2, 2, 0.0)


def test_b3_counts_a_first_read_whose_whole_is_null_under_no_judgement():
    sessions = b3_sessions() + [nodes_record("n1", {"whole": None, "hit": False}, True, 2),
                                nodes_record("n2", {"hit": True}, False, 1),
                                nodes_record("n3", {"whole": None, "hit": None}, False, 1)]
    docs = dict(B3_DOCS, n1="a", n2="b", n3="c")
    out = analyse.b3(sessions, docs, 7, 5)
    assert (out["sessions"], out["first_read_whole"], out["no_first_read"], out["no_judgement"]) == (6, 1, 1, 4)
    assert out == dict(analyse.b3(b3_sessions(), B3_DOCS, 7, 5), no_judgement=4)  # neither rate changes


def test_a_cost_tie_is_not_cheaper():
    records = {(r["qid"], r["arm"]): r for r in study_records()}
    records[("q1", "nodes")] = dict(records[("q1", "nodes")], units=120.0)  # the same as q1's whole session
    d = analyse.analyse(records, study_plan(), PRED, 6, 11)["description"]
    assert d["nodes_cheaper_share"] == 2 / 3  # q2 and q3 only


def test_a_score_that_is_not_a_finite_number_counts_0():
    for value in (True, False, "0.6", math.nan, math.inf, [0.6], {"f1": 0.6}):
        assert analyse.score({"f1_final": value, "has_final": True}) == 0.0, value
        assert analyse.score({"f1_full": value}, "f1_full") == 0.0, value
    assert analyse.score({"f1_final": 1, "has_final": True}) == 1.0


def test_tool_sequences_are_joined_with_a_comma():
    records = {(r["qid"], r["arm"]): r for r in study_records()}
    records[("q2", "nodes")] = dict(records[("q2", "nodes")], tools=["read_file", "read_more"])
    records[("q3", "nodes")] = dict(records[("q3", "nodes")], tools=[])
    d = analyse.analyse(records, study_plan(), PRED, 6, 11)["description"]
    assert d["tool_sequences"] == {"whole": [["read_file", 3]],
                                   "nodes": [["", 1], ["read_file", 1], ["read_file,read_more", 1]]}
