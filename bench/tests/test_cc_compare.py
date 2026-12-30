"""The comparison of the arms of protocol cc-2 (excerptbench.cc.compare and compare_text) and the earlier run on the
same questions (excerptbench.cc.earlier): a small study made by hand, whose answers can be worked out on paper."""
from __future__ import annotations

import json
import re

import pytest

from test_cc_support import MODEL

from excerptbench.cc import cli, compare, compare_text, earlier, forecast, plan as plans
from excerptbench.cc.spec import ARMS_2, PLUGIN_SHA256

SONNET = "claude-sonnet-5-5"
DAY = "2026-12-17"  # of the earlier run
QUESTIONS = [("q0", "d0", 0), ("q1", "d0", 0), ("q2", "d1", 1), ("q3", "d2", 2)]  # qid, document, size group
# The cost of every session in units: its one call has that many uncached input tokens.
COST = {"whole": [1000, 2000, 3000, 4000], "nodes": [800, 1600, 2400, 3200], "builtin": [1000, 1000, 1000, 1000],
        "plugin": [900, 1300, 900, 1100], "plugin-only": [1100, 2200, 3300, 4400]}
FIRST = {"whole": ("mcp__docstore__read_file", "study"), "nodes": ("mcp__docstore__read_file", "study"),
         "builtin": ("Read", "builtin"), "plugin": ("excerpt_search", "plugin"),
         "plugin-only": ("excerpt_search", "plugin")}


def make_plan(arms=ARMS_2, model=MODEL):
    sessions = [{"n": 0, "qid": q, "doc_id": d, "arm": a, "stratum": k, "file_tokens": 100}
                for q, d, k in QUESTIONS for a in plans.arm_order(1, q, list(arms))]
    plan = {"protocol": "cc-2", "kind": "installed", "seed": 1, "dataset": "qasper", "split": "test", "model": model,
            "thresholds": [], "arms": [a for a in ARMS_2 if a in arms], "instructions": "neutral",
            "sessions": [dict(s, n=n) for n, s in enumerate(sessions)]}
    plans.validate(plan)
    return plan


def received(tool, kind, hit=True, whole=False, share=0.5, **more):
    row = [tool, kind, None, False, False, False, 100, 25, True, share]
    judgement = None if hit is None else {"hit": hit}
    out = {"calls": [row], "first": {"index": 0, "tool": tool, "kind": kind, "share": share, "judgement": judgement},
           "end": {"share": share, "whole": whole, "judgement": judgement, "reads": 1},
           "plugin_calls": int(kind == "plugin"), "plugin_reads": int(kind == "plugin"), "tool_search": 0,
           "skill_plugin": 0, "denied": 0, "pointers": 0, "subagent_calls": 0, "side_calls": 0}
    out.update(more)
    return out


def line(plan, i, arm, calls=None, model=MODEL, **change):
    """One export line of the hand-made study."""
    calls = calls or [[COST[arm][i], 0, 0, 0, 0]]
    units = float(forecast.session_units(calls, model))
    usd = round(units * {MODEL: 0.10, SONNET: 2.0}[model] / 1e6, 8)
    study = arm in ("whole", "nodes")
    totals = [sum(c[k] for c in calls) for k in range(5)]
    n = next(s["n"] for s in plan["sessions"] if (s["qid"], s["arm"]) == (QUESTIONS[i][0], arm))
    rec = {"n": n, "agent": "claude", "qid": QUESTIONS[i][0], "arm": arm, "stratum": QUESTIONS[i][2], "status": "ok",
           "flags": [], "calls": calls, "identity": [], "tools": ["read_file"] if study else None,
           "first_read": {"whole": arm == "whole", "hit": True, "strict": True, "any": True, "coverage": 1.0}
           if study else None,
           "fallback": False if study else None, "tool_tokens": [25] if study else None, "f1_final": 0.5,
           "f1_full": 0.5, "has_final": True, "num_turns": 2, "total_cost_usd": usd, "usd": usd,
           "wall_s": 2.0 + i, "units": units, "side": 0, "whole_by_end": arm == "whole" if study else None,
           "reads": 1 if study else None, "manifest_sha256": None, "protocol": "cc-2",
           "received": received(*FIRST[arm], whole=arm in ("whole", "builtin")), "denials": 0, "init": "a" * 64,
           "version": "2.1.358", "lists_sha256": "b" * 64, "plugin_sha256": PLUGIN_SHA256,
           "plan_sha256": plans.plan_hash(plan), "cycles": 1, "answer_cycle": 1,
           "side_same": 0, "side_prompt": None, "side_prompts": [], "spawned": 0, "side_usd": [],
           "models": [[model, *totals, usd]], "log_end_hit": True if study else None}
    rec.update(change)
    return rec


def lines(plan, change=None):
    """The whole study; `change` maps (question number, arm) to fields that differ, or to None for no line."""
    change = change or {}
    return [line(plan, i, a, **change.get((i, a), {})) for i in range(len(QUESTIONS)) for a in plan["arms"]
            if change.get((i, a), {}) is not None]


def written(tmp_path, rows, name="export.jsonl"):
    path = tmp_path / name
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def run(tmp_path, plan, rows, before=None, resamples=2000):
    records, _ = compare.read([written(tmp_path, rows)])
    compare.check_records(records, plan)
    return compare.compare(records, plan, resamples, 20261228, before)


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    plan = make_plan()
    return run(tmp_path_factory.mktemp("compare"), plan, lines(plan))


# ---------------------------------------------------------------- two arms

def test_the_named_comparisons(result):
    c = result["comparisons"]
    assert {k: (v["x"], v["y"]) for k, v in c.items()} == {
        "A": ("plugin", "builtin"), "C": ("plugin-only", "whole"), "D": ("plugin-only", "nodes"),
        "E": ("builtin", "whole"), "F": ("nodes", "whole")}
    assert all(v["pairs"] == 4 and v["documents"] == 3 for v in c.values())
    a, f = c["A"], c["F"]
    assert a["mean"]["x"] == {"units": 1050.0, "cents": pytest.approx(0.0105)} and a["mean"]["y"]["units"] == 1000.0
    assert a["relative"] == pytest.approx(0.05) and a["interval"][0] < 0 < a["interval"][1]
    assert a["reading"] == "no_difference_shown" and (a["x_cheaper"], a["ties"]) == (2, 0)
    assert a["difference"]["units"] == 50.0 and a["difference"]["cents"] == pytest.approx(0.0005)
    # every nodes session cost a fifth less than its whole session, so every draw of the documents says the same
    assert f["relative"] == pytest.approx(-0.2) == f["interval"][0] == pytest.approx(f["interval"][1])
    assert f["reading"] == "cheaper" and f["x_cheaper"] == 4 and f["difference"]["units"] == -500.0
    assert c["C"]["reading"] == "dearer" and c["C"]["relative"] == pytest.approx(0.1)
    assert c["D"]["relative"] == pytest.approx(11000 / 8000 - 1) and c["E"]["relative"] == pytest.approx(-0.6)
    assert [(p["x"], p["y"]) for p in result["other_pairs"]] == [
        ("plugin", "whole"), ("builtin", "nodes"), ("plugin", "nodes"), ("plugin-only", "builtin"),
        ("plugin-only", "plugin")]


def test_an_interval_covers_its_estimate(result):
    for c in list(result["comparisons"].values()) + result["other_pairs"]:
        assert c["interval"][0] <= c["relative"] + 1e-12 and c["relative"] - 1e-12 <= c["interval"][1]
        low, high = c["difference"]["units_interval"]
        assert low <= c["difference"]["units"] <= high
        for name in compare.MEASURES:
            low, high = c[name]["interval"]
            assert low <= c[name]["difference"] <= high


def test_the_readings():
    assert [compare.reading(i) for i in ([-0.2, -0.1], [0.1, 0.2], [-0.1, 0.1], [0.0, 0.1], [-0.1, 0.0], None)] == \
        ["cheaper", "dearer", "no_difference_shown", "no_difference_shown", "no_difference_shown", None]


def test_the_measures_of_a_pair(tmp_path):
    plan = make_plan(["builtin", "plugin"])
    change = {(0, "plugin"): {"wall_s": 9.0, "f1_final": 1.0, "side_same": 3, "side": 3},
              (1, "plugin"): {"received": received("excerpt_search", "plugin", hit=False), "wall_s": None},
              (2, "plugin"): {"has_final": False}, (3, "builtin"): {"received": received("Read", "builtin", hit=None)}}
    a = run(tmp_path, plan, lines(plan, change))["comparisons"]["A"]
    assert (a["calls"]["x"], a["calls"]["y"], a["calls"]["difference"]) == (1.75, 1.0, 0.75)  # a helper's 3 calls
    assert a["seconds"]["pairs"] == 3 and a["seconds"]["difference"] == pytest.approx((9 - 2) / 3)
    assert a["f1"]["pairs"] == 4 and a["f1"]["difference"] == pytest.approx((0.5 - 0.5) / 4)
    assert a["first_hit"]["pairs"] == 3 and a["first_hit"]["difference"] == pytest.approx(-1 / 3)
    assert a["end_hit"]["pairs"] == 3 and a["whole_by_end"]["difference"] == pytest.approx(-3 / 4)


def test_a_session_without_a_read_did_not_hold_the_evidence_at_first(tmp_path):
    plan = make_plan(["builtin", "plugin"])
    none = dict(received("Read", "builtin", hit=False), calls=[], first=None)
    got = run(tmp_path, plan, lines(plan, {(0, "plugin"): {"received": none}}))
    assert got["arms"]["plugin"]["first_hit"] == {"known": 4, "count": 3, "share": 0.75}
    assert got["arms"]["plugin"]["read"] == {"known": 4, "count": 3, "share": 0.75}
    assert got["choice"]["no_read"]["count"] == 1
    assert ["", 1] in got["sequences"]["plugin"]


def test_unusable_and_missing_sessions(tmp_path):
    plan = make_plan()
    got = run(tmp_path, plan, lines(plan, {(0, "plugin"): {"status": "error"}, (1, "plugin"): None,
                                           (2, "plugin"): {"status": "max_turns", "num_turns": 16,
                                                           "flags": ["names_changed"]}}))
    counts = got["counts"]
    assert (counts["planned"], counts["found"], counts["missing"], counts["foreign"]) == (20, 19, 1, 0)
    assert counts["usable"] == {"whole": 4, "nodes": 4, "builtin": 4, "plugin": 2, "plugin-only": 4}
    assert counts["by_status"]["error"] == {"plugin": 1} and counts["flags"]["plugin"] == {"names_changed": 1}
    assert counts["complete_sets"] == 2 and got["comparisons"]["A"]["pairs"] == 2 == got["choice"]["sessions"]
    assert got["comparisons"]["A"]["relative"] == pytest.approx(0.0) and got["comparisons"]["F"]["pairs"] == 4
    table = got["arms"]["plugin"]
    assert (table["sessions"], table["over_8_turns"], table["turn_limit"]) == (2, 1, 1)
    assert got["arms_complete_sets"]["whole"]["units"] == 3500.0 and got["arms"]["whole"]["units"] == 2500.0


def test_too_few_documents_for_an_interval(tmp_path):
    plan = make_plan(["builtin", "plugin"])
    only = {(2, a): {"status": "error"} for a in plan["arms"]}
    only.update({(3, a): {"status": "error"} for a in plan["arms"]})
    got = run(tmp_path, plan, lines(plan, only))
    a = got["comparisons"]["A"]
    assert a["pairs"] == 2 and a["relative"] == pytest.approx(0.1) and a["interval"] is None is a["reading"]
    assert "too few documents" in compare_text.sentence(a, got)
    group = got["by_stratum"]["2"]["comparisons"]["A"]
    assert group["pairs"] == 0 and group["relative"] is None and group["mean"]["x"] == {"units": None, "cents": None}
    assert "No question has a usable session" in compare_text.sentence(group, got)
    assert compare_text.markdown(got)


# ---------------------------------------------------------------- costs

def test_what_the_totals_hold_beyond_the_main_loop_is_paid(tmp_path):
    plan = make_plan(["builtin", "plugin"])
    change = {(0, "plugin"): {"models": [[MODEL + "-20261001", 900 + 100, 80, 10, 1000, 20, 0.0]]},
              (1, "plugin"): {"models": [[MODEL, 1300, 0, 0, 0, 0, 0.0], [SONNET, 10, 0, 0, 0, 0, 0.0]]},
              (2, "plugin"): {"models": [[MODEL, 800, 0, 0, 0, 0, 0.0]], "side_prompt": 100001,
                              "side_prompts": [[MODEL, 100001]]},
              (3, "plugin"): {"models": [[MODEL, 1100, 0, 0, 0, 0, 0.0], ["claude-other-1", 1, 0, 0, 0, 0, 0.0]]}}
    got = run(tmp_path, plan, lines(plan, change))
    check = got["cost_check"]["plugin"]
    assert {k: check[k] for k in ("remainder", "usage_short", "unpriced", "over_tier", "compared")} == \
        {"remainder": 3, "usage_short": 1, "unpriced": 1, "over_tier": 1, "compared": 3}
    # 900 + 100 + 80 x 1.25 + 10 x 2 + 1000 / 10 + 20 x 5; 1300 and ten sonnet tokens at twenty times the price; 900
    assert got["arms"]["plugin"]["units"] == pytest.approx((1320 + 1500 + 900) / 3)
    assert got["arms"]["plugin"]["priced"] == 3 and got["comparisons"]["A"]["pairs"] == 3
    assert got["choice"]["sessions"] == 4  # a session without a cost still says which tool the agent picked
    assert check["largest_usd_difference"] == pytest.approx((1320 - 900) * 0.1 / 1e6)
    assert got["cost_check"]["builtin"]["remainder"] == 0


def test_a_session_without_a_cost_is_in_every_comparison_but_that_of_cost(tmp_path):
    plan = make_plan(["builtin", "plugin"])
    change = {(3, "plugin"): {"models": [[MODEL, 1100, 0, 0, 0, 0, 0.0], ["claude-other-1", 1, 0, 0, 0, 0, 0.0]],
                              "wall_s": 9.0, "f1_final": 1.0, "side": 2, "side_same": 2,
                              "received": received("excerpt_search", "plugin", hit=False, whole=True)}}
    got = run(tmp_path, plan, lines(plan, change))
    a = got["comparisons"]["A"]
    assert (a["pairs"], a["documents"], a["x_cheaper"], a["ties"]) == (3, 2, 2, 0)
    assert a["mean"]["x"]["units"] == pytest.approx(3100 / 3) and a["relative"] == pytest.approx(3100 / 3000 - 1)
    assert {name: a[name]["pairs"] for name in compare.MEASURES} == dict.fromkeys(compare.MEASURES, 4)
    assert a["calls"]["difference"] == 0.5 and a["seconds"]["difference"] == 1.0 and a["f1"]["difference"] == 0.125
    assert a["first_hit"]["difference"] == a["end_hit"]["difference"] == -0.25
    assert a["whole_by_end"]["difference"] == -0.75 and got["repriced"]["A"]["pairs"] == 3
    group = got["by_stratum"]["2"]["comparisons"]["A"]
    assert group["pairs"] == 0 and group["relative"] is None and group["calls"]["pairs"] == 1
    text = compare_text.markdown(got)
    assert "| Cost, units | 3 |" in text and "| Model calls | 4 |" in text


def test_how_the_costs_came_about(tmp_path):
    plan = make_plan(["builtin", "plugin"])
    change = {(0, "plugin"): {"models": None, "flags": ["cycle_open"], "total_cost_usd": None},
              (1, "plugin"): {"models": [], "flags": ["cycle_open", "task_open"]},
              (2, "plugin"): {"flags": ["model_suffix", "totals_order"]}, (3, "plugin"): {"flags": ["cycle_open"]},
              (0, "builtin"): {"flags": ["model_suffix"]}, (1, "builtin"): {"flags": ["cycle_open"], "status": "error"}}
    got = run(tmp_path, plan, lines(plan, change))
    names = ("no_totals", "usage_short", "model_suffix", "totals_order", "cycle_open", "task_open", "compared")
    assert [got["cost_check"]["plugin"][k] for k in names] == [2, 0, 1, 1, 3, 1, 2]
    assert [got["cost_check"]["builtin"][k] for k in names] == [0, 0, 1, 0, 0, 0, 3]  # of usable sessions only
    assert got["arms"]["plugin"]["units"] == 1050.0  # without totals the calls alone are the cost
    text = compare_text.markdown(got)
    for row in ("priced from the main loop's calls alone: the result line had no totals | 0 | 2 |",
                "whose totals name the model with a suffix (flag model_suffix) | 1 | 1 |",
                "that ended with a cycle still open (flag cycle_open) | 0 | 3 |",
                "that ended with a background task still open (flag task_open) | 0 | 1 |"):
        assert f"| {row}" in text


def test_a_long_prompt_is_judged_by_the_prices_of_the_helpers_model(tmp_path):
    plan = make_plan(["builtin"], SONNET)
    change = {(0, "builtin"): {"side_prompts": [[MODEL, 100001], [SONNET, 5]], "side_prompt": 100001},
              (1, "builtin"): {"side_prompts": [[MODEL, 100000], [SONNET, 900000]], "side_prompt": 900000},
              (2, "builtin"): {"side_prompts": [["claude-other-1", 900000], [None, 900000]], "side_prompt": 900000},
              (3, "builtin"): {"side_prompt": 900000}}
    rows = [dict(line(plan, i, "builtin", model=SONNET), **change[(i, "builtin")]) for i in range(4)]
    del rows[3]["side_prompts"], rows[3]["spawned"], rows[3]["answer_cycle"]  # a line from before there were these fields
    assert run(tmp_path, plan, rows)["cost_check"]["builtin"]["over_tier"] == 1
    plan = make_plan(["builtin"])
    rows = lines(plan, {(1, "builtin"): {"side_prompt": 100001}})
    del rows[1]["side_prompts"]
    assert run(tmp_path, plan, rows)["cost_check"]["builtin"]["over_tier"] == 1


def test_totals_without_a_split_in_a_line(tmp_path):
    plan = make_plan(["builtin", "plugin"])
    calls = [[0, 0, 400, 0, 0]]  # 400 writes for an hour cost 800 units
    change = {(i, a): {"calls": calls} for i in range(4) for a in plan["arms"]}
    change[(0, "plugin")]["models"] = [[MODEL, 0, 500, None, 0, 0, None]]  # 100 writes more, for five minutes
    change[(1, "plugin")]["models"] = [[MODEL, 0, None, 500, 0, 0, None]]  # and for an hour
    change[(2, "plugin")]["models"] = [[MODEL, 0, 400, None, 0, 0, None]]  # the same writes
    got = run(tmp_path, plan, lines(plan, change))
    assert got["arms"]["plugin"]["units"] == (3200 + 125 + 200) / 4
    assert (got["cost_check"]["plugin"]["remainder"], got["cost_check"]["plugin"]["usage_short"]) == (2, 0)
    assert got["repriced"]["A"]["hour_writes"]["mean"] == {"x": (3200 + 200 + 200) / 4, "y": 800}
    with pytest.raises(forecast.ExportError, match="models must be null or a list"):
        run(tmp_path, plan, lines(plan, {(0, "plugin"): {"models": [[MODEL, 0, None, None, 0, 0, None]]}}))


def test_a_line_priced_at_another_models_prices_is_refused(tmp_path):
    plan = make_plan(["builtin"])
    with pytest.raises(compare.CompareError, match="its calls cost 1000.0 units at the prices of claude-haiku-5-5"):
        run(tmp_path, plan, lines(plan, {(0, "builtin"): {"units": 999.0}}))


def test_the_two_repricings(tmp_path):
    plan = make_plan(["builtin", "plugin"])
    calls = {"builtin": [[0, 100, 0, 1000, 0], [0, 40, 0, 1100, 0]], "plugin": [[0, 200, 0, 0, 0]]}
    change = {(i, a): {"calls": calls[a]} for i in range(4) for a in plan["arms"]}
    change[(0, "plugin")] = {"calls": calls["plugin"], "models": [[MODEL, 0, 300, 0, 0, 0, None]]}
    got = run(tmp_path, plan, lines(plan, change))
    a = got["repriced"]["A"]
    assert got["comparisons"]["A"]["mean"]["y"]["units"] == 125 + 100 + 50 + 110
    assert a["started_cold"]["mean"]["y"] == 1.25 * 1100 + 50 + 110  # the read of the first call becomes a write
    assert a["started_cold"]["mean"]["x"] == pytest.approx((250 * 4 + 125) / 4)  # and a helper's 100 writes stay
    assert a["hour_writes"]["mean"] == {"x": (2 * 200 * 4 + 200) / 4, "y": 200 + 100 + 80 + 110}
    assert a["hour_writes"]["relative"] == pytest.approx(450 / 490 - 1)
    cold = got["arms"]["plugin"]["cold"]
    assert (cold["nothing_read"], cold["median_read"]) == (4, 0) and got["arms"]["builtin"]["cold"]["under_half"] == 0


def test_the_two_counts_of_cold_starts(tmp_path):
    plan = make_plan(["builtin"])
    reads = [0, 400, 1000, 1000]
    change = {(i, "builtin"): {"calls": [[1, 5, 0, n, 1]]} for i, n in enumerate(reads)}
    table = run(tmp_path, plan, lines(plan, change))["arms"]["builtin"]
    assert table["cold"] == {"nothing_read": 1, "under_half": 1, "median_read": 700.0}  # 400 is over half of 700
    assert table["first_prompt"] == 706.0


# ---------------------------------------------------------------- which tool the agent picked

def test_b_counts_the_tools_that_deliver_text(tmp_path):
    plan = make_plan(["builtin", "plugin"])
    change = {(0, "plugin"): {"received": received("excerpt_index", "plugin")},
              (1, "plugin"): {"received": received("Read", "builtin", tool_search=2, skill_plugin=1)},
              (2, "plugin"): {"received": received("excerpt_read", "plugin", plugin_calls=2)}}
    got = run(tmp_path, plan, lines(plan, change))
    b = got["choice"]
    assert {k: b[k]["count"] for k in b if isinstance(b[k], dict)} == {
        "first_read_through_plugin": 2, "first_read_any_plugin_tool": 3, "any_plugin_call": 3, "any_plugin_read": 3,
        "tool_search": 1, "skill": 1, "no_read": 0, "no_read_helper": 0}
    share = b["first_read_through_plugin"]
    assert share["share"] == 0.5 and share["wilson"] == pytest.approx([0.1500, 0.8500], abs=1e-4)
    assert 0 <= share["interval"][0] <= 0.5 <= share["interval"][1] <= 1
    assert b["first_read_by_tool"] == [["Read", 1], ["excerpt_index", 1], ["excerpt_read", 1], ["excerpt_search", 1]]
    halves = got["split_by_first_read"]
    assert halves["through_plugin"]["plugin"]["sessions"] == 2 == halves["through_plugin"]["builtin"]["sessions"]
    assert halves["through_plugin"]["plugin"]["units"] == 1000.0  # q2 and q3
    assert halves["not_through_plugin"]["plugin"]["units"] == 1100.0  # q0 and q1
    assert "The agent's first read went through the plugin in 2 of 4 sessions." in compare_text.markdown(got)


def test_the_counts_of_an_arm(tmp_path):
    plan = make_plan(["builtin"])
    rows = [["Grep", "unlisted", None, True, False, False, 10, 3, False, 0.0],
            ["[unlisted]", "unlisted", None, True, False, False, 10, 3, False, 0.0],
            ["Read", "builtin", "full", False, False, False, 100, 25, True, 1.0]]
    change = {(0, "builtin"): {"received": received("Read", "builtin", calls=rows, denied=2, pointers=1), "cycles": 3,
                               "side": 2, "num_turns": 9},
              (1, "builtin"): {"received": received("Read", "builtin", subagent_calls=1, denied=1), "num_turns": 8}}
    table = run(tmp_path, plan, lines(plan, change))["arms"]["builtin"]
    assert table["unlisted"] == [["Grep", 1], ["[unlisted]", 1]] and (table["helper"], table["cycles"]) == (2, 1)
    assert table["denied"] == {"calls": 3, "sessions": 2} and table["pointers"] == {"calls": 1, "sessions": 1}
    assert table["over_8_turns"] == 1


def test_the_sessions_whose_answer_is_from_an_earlier_result_line(tmp_path):
    plan = make_plan(["builtin"])
    change = {(0, "builtin"): {"cycles": 3, "answer_cycle": 1}, (1, "builtin"): {"cycles": 2, "answer_cycle": 2},
              (2, "builtin"): {"cycles": 2, "answer_cycle": None}}
    got = run(tmp_path, plan, lines(plan, change))
    assert got["arms"]["builtin"]["early_answer"] == 1
    assert "| Sessions whose answer is not from the last result line | 1 |" in compare_text.markdown(got)


def test_a_session_without_a_read_whose_helper_may_have_read(tmp_path):
    plan = make_plan(["plugin"])
    task = ["Task", "builtin", None, False, False, False, 5, 1, False, 0.0]

    def nothing(refused, **more):
        got = received("Read", "builtin", calls=[task[:3] + [refused] + task[4:]], subagent_calls=1, **more)
        return dict(got, first=None, end=dict(got["end"], share=0.0, reads=0))
    change = {(0, "plugin"): {"received": nothing(False)}, (1, "plugin"): {"received": nothing(True, denied=1)},
              (2, "plugin"): {"received": dict(nothing(None), subagent_calls=0, calls=[])},
              (3, "plugin"): {"received": received("Read", "builtin", subagent_calls=1)}}
    got = run(tmp_path, plan, lines(plan, change))
    assert (got["choice"]["no_read"]["count"], got["choice"]["no_read_helper"]["count"]) == (3, 1)
    assert got["arms"]["plugin"]["helper"] == 2  # a call that was refused started nothing
    text = compare_text.markdown(got)
    assert "| No read in the main loop, and a helper agent was started (such a session may have read through its " \
           "helper) | 1 | 25.00% |" in text
    assert "A helper may also read in a session whose main loop reads later; those sessions are in \"Sessions with a " \
           "helper agent\" above." in text


def test_a_refused_call_starts_no_helper_and_a_started_one_does(tmp_path):
    plan = make_plan(["builtin", "plugin"])

    def asked(*refused):
        got = received("Read", "builtin", subagent_calls=len(refused), calls=[
            ["Task", "builtin", None, r, False, False, 5, 1, False, 0.0] for r in refused])
        return {"received": dict(got, first=None, end=dict(got["end"], share=0.0, reads=0))}
    change = {(0, "plugin"): asked(True), (1, "plugin"): asked(True, True), (2, "plugin"): asked(False),
              (3, "plugin"): asked(True), (0, "builtin"): asked(False), (1, "builtin"): asked(None, True),
              (2, "builtin"): asked(True)}
    got = run(tmp_path, plan, lines(plan, change))
    assert (got["arms"]["plugin"]["helper"], got["arms"]["builtin"]["helper"]) == (1, 2)
    assert (got["choice"]["no_read"]["count"], got["choice"]["no_read_helper"]["count"]) == (4, 1)
    assert "| Sessions with a helper agent | 2 | 1 |" in compare_text.markdown(got)


def test_the_most_frequent_sequences(tmp_path):
    plan = make_plan(["plugin"])
    found = ["ToolSearch", "plugin", None, False, False, False, 5, 1, False, 0.0]
    row = received("excerpt_search", "plugin")["calls"][0]
    change = {(i, "plugin"): {"received": received("excerpt_search", "plugin", calls=[found, row])} for i in (1, 3)}
    got = run(tmp_path, plan, lines(plan, change))
    assert got["sequences"]["plugin"] == [["ToolSearch > excerpt_search", 2], ["excerpt_search", 2]]
    assert got["comparisons"] == {} == got["repriced"] and "split_by_first_read" in got


def test_how_often_the_text_and_the_log_agree(tmp_path):
    plan = make_plan(["whole", "nodes"])
    change = {(0, "nodes"): {"log_end_hit": False}, (1, "nodes"): {"first_read": None},
              (2, "nodes"): {"whole_by_end": True}, (3, "nodes"): {"log_end_hit": None}}
    got = run(tmp_path, plan, lines(plan, change))
    assert got["agreement"]["nodes"] == {"first_hit": {"known": 3, "count": 2, "share": pytest.approx(2 / 3)},
                                         "end_hit": {"known": 3, "count": 2, "share": pytest.approx(2 / 3)},
                                         "whole_by_end": {"known": 4, "count": 3, "share": 0.75}}
    assert "choice" not in got and list(got["comparisons"]) == ["F"]


def test_the_size_groups(result):
    groups = result["by_stratum"]
    assert list(groups) == ["0", "1", "2"]
    assert groups["0"]["comparisons"]["A"]["relative"] == pytest.approx(2200 / 2000 - 1)
    assert groups["1"]["comparisons"]["A"]["interval"] is None  # one document
    assert groups["2"]["choice"]["sessions"] == 1 and groups["0"]["arms"]["whole"]["units"] == 1500.0


# ---------------------------------------------------------------- the text

def test_the_sentences_have_the_signed_form(result):
    c = result["comparisons"]
    setting = "Setting: Claude Haiku 5.5, Claude Code 2.1.358, "
    rest = "scientific papers as the files, one question per session."
    # plugin against builtin: +10% on the first document, -10% on the second, +10% on the third
    assert compare_text.sentence(c["A"], result) == (
        "The test showed no difference in cost; the interval was 10.0% less to 10.0% more. "
        f"{setting}plugin excerpt 0.2.0, {rest}")
    assert compare_text.sentence(dict(c["A"], reading="cheaper", relative=-0.1234, interval=[-0.2, -0.05]), result) \
        == ("In this test a session with the plugin installed cost 12.3% less than Claude Code alone (interval 5.0% "
            f"to 20.0%). {setting}plugin excerpt 0.2.0, {rest}")
    assert compare_text.sentence(dict(c["A"], reading="dearer", relative=0.1, interval=[0.05, 0.15]), result) == (
        "In this test a session with the plugin installed cost 10.0% more than Claude Code alone (interval 5.0% to "
        f"15.0%). {setting}plugin excerpt 0.2.0, {rest}")
    assert compare_text.sentence(c["F"], result).endswith(f"(interval 20.0% to 20.0%). {setting}{rest}")
    other = dict(result, plugin_sha256=["0" * 64])
    assert "a plugin that is not the release under test" in compare_text.sentence(c["A"], other)


CHEAPER = "a session with the plugin installed cost 12.3% less than Claude Code alone (interval 5.0% to 20.0%). " \
          "Setting: "
NOTHING = "no difference in cost was shown; the interval was 10.0% less to 5.0% more. Setting: "


@pytest.mark.parametrize("arms, subset, pairs, cost, none", [
    (5, False, 60, "In this test ", None), (5, False, 4, "In this test, on 4 of its 60 questions, ", ""),
    (5, True, 60, "In this test, on the 60 questions of the subset, ", ""),
    (5, True, 4, "In this test, on 4 of the 60 questions of the subset, ", ""),
    (2, False, 60, "In this sample of 60 questions ", None),
    (2, False, 59, "In this sample, on 59 of its 60 questions, ", ""),
    (2, True, 60, "In this sample of 60 questions ", None),
    (2, True, 1, "In this sample, on 1 of the 60 questions of the subset, ", "")])
def test_a_sentence_gives_the_questions_behind_its_figure(result, arms, subset, pairs, cost, none):
    d = dict(result, arms=dict(list(result["arms"].items())[:arms]), counts=dict(result["counts"], questions=60),
             **({"subset_sha256": "e" * 64, "subset_questions": 60} if subset else {}))
    c = dict(result["comparisons"]["A"], pairs=pairs)
    assert compare_text.sentence(dict(c, reading="cheaper", relative=-0.1234, interval=[-0.2, -0.05]), d).startswith(
        cost + CHEAPER)
    said = cost + NOTHING if none is not None else \
        f"The {'test' if arms == 5 else 'sample'} showed " + NOTHING.replace(" was shown", "")
    assert compare_text.sentence(dict(c, reading="no_difference_shown", interval=[-0.1, 0.05]), d).startswith(said)


def test_an_export_that_is_not_complete_is_called_so(tmp_path, capsys):
    plan, some = make_plan(), other_plan(["q0", "q2", "q3"])
    plans.dump(plan, tmp_path / "plan")
    plans.dump(some, tmp_path / "some")

    def said(name, change, *more):
        code, out, err = call(capsys, "compare", "--plan", tmp_path / "plan", "--export",
                              written(tmp_path, lines(plan, change)), "--out", tmp_path / name, "--resamples", 50,
                              *more)
        assert (code, err) == (0, "")
        text = (tmp_path / name / "compare.md").read_text(encoding="utf-8")
        assert out.count("The export holds") == text.count("The export holds")
        return text.split("## In words\n\n")[1].split("## Sessions")[0], out
    less = {(1, "plugin"): None, (3, "plugin"): None, (3, "nodes"): {"status": "error"}}
    end = "The sentences below describe those sessions only and are no result of the test as planned."
    text, out = said("a", less)
    warning = f"The export holds 18 of the plan's 20 sessions. {end}"
    assert text.startswith(f"**{warning}**\n\n- **A. ") and out.index(warning) < out.index("\nA: ")
    assert "\nA: In this test, on 2 of its 4 questions, a session with the plugin installed cost 10.0% less " in out
    assert "\nF: In this test, on 3 of its 4 questions, a session with the study's tool giving sections cost " in out
    assert "\nC: In this test a session with the plugin's tools alone cost 10.0% more " in out
    assert "** The agent's first read went through the plugin in 2 of 2 sessions." in text  # as signed
    text, out = said("b", less, "--subset", tmp_path / "some")
    warning = f"The export holds 14 of the plan's 15 sessions on the questions of the subset. {end}"
    assert text.startswith(f"**{warning}**\n\n") and warning in out
    assert "F: In this test, on 2 of the 3 questions of the subset, a session with" in out
    assert "** In this test, on 2 of the 3 questions of the subset, the agent's first read went through the plugin " \
           "in 2 of 2 sessions." in text
    text, out = said("c", {(1, "plugin"): None, (3, "nodes"): {"status": "error"}}, "--subset", tmp_path / "some")
    assert "The export holds" not in text  # the session that is missing is not one of the subset, and one failed
    assert "** In this test, on the 3 questions of the subset, the agent's first read went through the plugin in " \
           "3 of 3 sessions." in text
    assert "F: In this test, on 2 of the 3 questions of the subset, " in out


SAMPLE = "A sample shows a direction and is no test."


def test_a_sample_is_called_one(tmp_path):
    plan = make_plan(["whole", "nodes", "plugin-only"])
    got = run(tmp_path, plan, lines(plan))
    text = compare_text.markdown(got)
    assert text.startswith("# Sample. The plugin as installed: Claude Haiku 5.5\n")
    said = text.split("## In words")[1].split("## Sessions")[0]
    assert said.count(SAMPLE) == 1 == text.count(SAMPLE)
    assert "In this test" not in text and "The test showed" not in text
    assert "** In this sample of 4 questions a session with the study's tool giving sections cost 20.0% less" in said
    even = dict(got["comparisons"]["F"], reading="no_difference_shown", interval=[-0.1, 0.05])
    assert compare_text.sentence(even, got).startswith(
        "The sample showed no difference in cost; the interval was 10.0% less to 5.0% more. Setting: ")
    full = make_plan()
    text = compare_text.markdown(run(tmp_path, full, lines(full)))
    assert text.startswith("# The plugin as installed: ") and "ample" not in text


@pytest.mark.parametrize("arms", [ARMS_2, ("builtin", "plugin")])
def test_a_rehearsal_is_put_in_no_words(tmp_path, capsys, arms):
    plan = dict(make_plan(arms), kind="rehearsal", split="train")
    plans.dump(plan, tmp_path / "plan")
    code, out, err = call(capsys, "compare", "--plan", tmp_path / "plan", "--export", written(tmp_path, lines(plan)),
                          "--out", tmp_path / "out", "--resamples", 50)
    text = (tmp_path / "out" / "compare.md").read_text(encoding="utf-8")
    what = "This is a rehearsal on train questions: it checks that the run works, and its numbers are no results."
    assert text.startswith("# Rehearsal. The plugin as installed: ") and text.count(what) == 1
    for words in ("## In words", "In this", "showed no difference", SAMPLE, "Setting:"):
        assert words not in text and words not in out
    assert (code, err) == (0, "") and out.endswith(what + "\n") and "## The named comparisons" in text


def test_the_sentences_on_a_subset(tmp_path, capsys):
    def said(plan, subset, name):
        plans.dump(plan, tmp_path / f"{name}.plan")
        plans.dump(subset, tmp_path / f"{name}.subset")
        code, out, err = call(capsys, "compare", "--plan", tmp_path / f"{name}.plan", "--subset",
                              tmp_path / f"{name}.subset", "--export", written(tmp_path, lines(plan)), "--out",
                              tmp_path / name, "--resamples", 50)
        assert (code, err) == (0, "")
        text = (tmp_path / name / "compare.md").read_text(encoding="utf-8")
        for spoken in re.findall(r"^[A-F]: (.*)$", out, re.M):
            assert spoken in text
        return text, out
    text, out = said(make_plan(), other_plan(["q0", "q3"]), "test")
    assert text.startswith("# The plugin as installed: ") and SAMPLE not in text + out
    for spoken in ("F: In this test, on the 2 questions of the subset, a session with the study's tool giving sections "
                   "cost 20.0% less than a session with the study's tool giving the whole file (interval ",
                   "E: In this test, on the 2 questions of the subset, no difference in cost was shown; the interval "
                   "was 75.0% less to 0.0% more. Setting: "):  # q0 cost the same in both arms, q3 a quarter
        assert spoken in out
    text, out = said(make_plan(["whole", "nodes"]), other_plan(["q0", "q3"]), "sample")
    assert "In this sample of 2 questions a session with" in text and out.endswith(SAMPLE + "\n")


@pytest.mark.parametrize("arms", [ARMS_2, ("builtin", "plugin"), ("builtin",), ("whole", "nodes"), ("plugin-only",)])
def test_the_report_of_any_plan(tmp_path, arms):
    plan = make_plan(arms)
    text = compare_text.markdown(run(tmp_path, plan, lines(plan)))
    assert "This analysis was added after the study's results were known. It has no bar and gives no verdict." in text
    assert "too small" not in text and "The plan makes no claim about the quality of answers" in text
    assert not re.search(r"\bsav(e|es|ed|ing)\b|confirm|replicat|\bpassed\b|\bfailed\b", text.lower())
    assert "None" not in text and "nan" not in text and "stand-in" not in text and "Claude code" not in text
    for row in re.findall(r"^\|.*$", text, re.M):  # every table has whole rows
        assert row.endswith("|")
    assert ("## The named comparisons" in text) is any(set(pair) <= set(arms) for pair in compare.NAMED.values())


def test_the_model_in_words():
    assert [compare_text.model_name(m) for m in (MODEL, "claude-fable-5-2")] == ["Claude Haiku 5.5",
                                                                                 "Claude Fable 5.2"]


# ---------------------------------------------------------------- the lines

@pytest.mark.parametrize("change, words", [
    ({"received": None}, "received must be an object"),
    ({"received": received("a b", "plugin")}, "received.calls must be"),
    ({"received": received("Read", "builtin", first={"tool": "Read"})}, "the key received.first.kind is absent"),
    ({"received": received("Read", "builtin", first=1)}, "received.first must be"),
    ({"received": received("Read", "builtin", end={"whole": 1})}, "the key received.end.share is absent"),
    ({"received": received("Read", "builtin", end=[])}, "received.end must be"),
    ({"received": received("Read", "builtin", denied=-1)}, "received.denied must be a count"),
    ({"models": [["m", 1, 2, 3]]}, "models must be null or a list"), ({"cycles": "1"}, "cycles must be null"),
    ({"answer_cycle": 0}, "answer_cycle must be"), ({"answer_cycle": 2}, "answer_cycle must be"),
    ({"answer_cycle": True}, "answer_cycle must be"), ({"cycles": None}, "answer_cycle must be"),
    ({"plan_sha256": "x"}, "plan_sha256 must be"), ({"version": "2 | 3"}, "version must be"),
    ({"log_end_hit": 1}, "log_end_hit must be"), ({"tools": []}, "tools must be null in the arm builtin"),
    ({"units": -1}, "units must be"), ({"status": 3}, "status must be"),
    ({"protocol": "cc-1"}, "a session of protocol cc-1; this command reads exports of protocol cc-2 only")])
def test_a_line_of_another_shape_is_refused(tmp_path, change, words):
    plan = make_plan(["builtin"])
    with pytest.raises(forecast.ExportError, match=re.escape(words)):
        compare.read([written(tmp_path, lines(plan, {(1, "builtin"): change}))])


@pytest.mark.parametrize("counts", [[None, 1, 2, 3, 4], [1, 2, 3, None, 4], [1, 2, 3, 4, None], [1, None, None, 3, 4],
                                    [None] * 5])
def test_null_counts_in_the_totals_are_refused_with_their_line(tmp_path, counts):
    plan = make_plan(["builtin"])
    rows = lines(plan, {(2, "builtin"): {"models": [[MODEL, 1000, 0, 0, 0, 0, 0.1], [SONNET, *counts, 0.1]]}})
    with pytest.raises(forecast.ExportError, match="line 3: models must be null or a list of"):
        compare.read([written(tmp_path, rows)])


def test_a_line_of_an_unknown_arm_is_refused(tmp_path):
    rows = lines(make_plan(["builtin"]))
    rows[1]["arm"] = "other"
    with pytest.raises(forecast.ExportError, match="arm must be one of"):
        compare.read([written(tmp_path, rows)])


def test_the_lines_of_another_plan_are_refused(tmp_path):
    plan, other = make_plan(["builtin"]), make_plan(["builtin", "plugin"])
    records, _ = compare.read([written(tmp_path, lines(other))])
    with pytest.raises(compare.CompareError, match="was run under the plan"):
        compare.check_records(records, plan)
    with pytest.raises(compare.CompareError, match="hold no record"):
        compare.check_records({}, plan)


def test_the_stand_in_is_named(tmp_path):
    plan = make_plan(["builtin"])
    rows = lines(plan, {(i, "builtin"): {"agent": "stand-in"} for i in range(4)})
    with pytest.raises(forecast.ExportError, match="--allow-stand-in"):
        compare.read([written(tmp_path, rows)])
    records, _ = compare.read([written(tmp_path, rows)], allow_stand_in=True)
    assert "These are sessions of the stand-in agent." in compare_text.markdown(
        compare.compare(records, plan, 10, 1))


KEYS = ("agent", "qid", "arm", "stratum", "status", "flags", "calls", "first_read", "f1_final", "has_final", "units",
        "wall_s", "num_turns", "total_cost_usd", "side", "whole_by_end", "received", "version", "models", "log_end_hit",
        "plan_sha256", "lists_sha256", "plugin_sha256", "init", "cycles", "denials", "side_same",
        "side_prompt")


@pytest.mark.parametrize("way", [(k,) for k in KEYS] + [("received", k) for k in received("Read", "builtin")]
                         + [("received", "first", k) for k in ("tool", "kind", "share", "judgement")]
                         + [("received", "end", k) for k in ("share", "whole", "judgement")]
                         + [("received", part, "judgement", "hit") for part in ("first", "end")], ids=".".join)
def test_an_absent_key_is_named_with_its_line(tmp_path, capsys, way):
    plan = make_plan(["builtin", "plugin"])
    rows = json.loads(json.dumps(lines(plan)))
    part = rows[2]
    for key in way[:-1]:
        part = part[key]
    del part[way[-1]]
    plans.dump(plan, tmp_path / "plan")
    code, out, err = call(capsys, "compare", "--plan", tmp_path / "plan", "--export", written(tmp_path, rows), "--out",
                          tmp_path / "out")
    assert (code, out) == (2, "") and f"line 3: the key {'.'.join(way)} is absent" in err and err.count("\n") == 1


def test_a_version_that_was_withheld_is_one_like_any_other(tmp_path):
    plan = make_plan(["builtin", "plugin"])
    got = run(tmp_path, plan, lines(plan, {(1, "plugin"): {"version": "[withheld]"}}))
    assert got["versions"] == ["2.1.358", "[withheld]"] and got["comparisons"]["A"]["pairs"] == 4
    text = compare_text.markdown(got)
    assert "**The sessions ran on more than one version of Claude Code.**" in text
    assert "Claude Code 2.1.358 and [withheld]" in text


# ---------------------------------------------------------------- the earlier run

@pytest.mark.parametrize("text", ["2026-02-30", "2026-13-01", "20261217", "2026-12-7", "17 December 2026", "",
                                  "2026-12-17T00:00", "0000-01-01", "\u0662026-12-17"])
def test_the_day_of_the_earlier_run_is_a_calendar_date(tmp_path, capsys, text):
    plans.dump(make_plan(), tmp_path / "plan")
    code, out, err = call(capsys, "earlier", "--plan", tmp_path / "plan", "--export", written(tmp_path, old_lines()),
                          "--out", tmp_path / "out", "--ran-on", text)
    assert (code, out) == (2, "") and "is no calendar date of the form YYYY-MM-DD" in err
    assert not (tmp_path / "out").exists()


def test_the_day_of_the_earlier_run_is_in_both_documents(tmp_path, capsys):
    plan = make_plan()
    plans.dump(plan, tmp_path / "plan")
    code, out, err = call(capsys, "earlier", "--plan", tmp_path / "plan", "--export", written(tmp_path, old_lines()),
                          "--out", tmp_path / "e", "--ran-on", "2028-02-29", "--resamples", 70, "--seed", 9)
    assert (code, err) == (0, "") and earlier.load(tmp_path / "e" / "earlier.json", plan)["ran_on"] == "2028-02-29"
    code, out, err = call(capsys, "compare", "--plan", tmp_path / "plan", "--export", written(tmp_path, lines(plan)),
                          "--out", tmp_path / "c", "--earlier", tmp_path / "e" / "earlier.json", "--resamples", 50)
    assert (code, err) == (0, "")
    said = "The earlier run ran on 29 February 2028, as stated when the record was made. Its intervals are 95%, from " \
           "70 draws of the documents with the seed 9."
    for path in (tmp_path / "e" / "earlier.md", tmp_path / "c" / "compare.md"):
        assert path.read_text(encoding="utf-8").count(said) == 1
    kept = json.loads((tmp_path / "c" / "compare.json").read_text(encoding="ascii"))["earlier"]
    assert (kept["ran_on"], kept["resamples"], kept["seed"]) == ("2028-02-29", 70, 9)


def old_lines(model=MODEL, change=None):
    """Lines of protocol cc-1 on the same questions: the nodes sessions cost half of the whole sessions."""
    out = []
    for i, (qid, _, k) in enumerate(QUESTIONS):
        for arm, units in (("whole", COST["whole"][i]), ("nodes", COST["whole"][i] // 2)):
            price = {MODEL: 0.10, SONNET: 2.0}[model]
            rec = {"n": len(out), "agent": "claude", "qid": qid, "arm": arm, "stratum": k, "status": "ok", "flags": [],
                   "calls": [[units, 0, 0, 0, 0]], "identity": [], "tools": ["read_file"], "first_read": None,
                   "fallback": False, "tool_tokens": [5], "f1_final": 0.5 if arm == "whole" else 0.75, "f1_full": 0.5,
                   "has_final": True, "num_turns": 2, "total_cost_usd": 0.1, "usd": round(units * price / 1e6, 8),
                   "wall_s": 3.0, "units": float(units), "side": 0, "whole_by_end": arm == "whole", "reads": 1,
                   "manifest_sha256": "c" * 64}
            rec.update((change or {}).get((i, arm), {}))
            out.append(rec)
    return out


def test_the_earlier_run(tmp_path):
    plan = make_plan()
    rows = [r for r in old_lines(change={(1, "nodes"): {"status": "timeout"}}) if r["qid"] != "q2"]
    rows.append(dict(rows[0], qid="elsewhere"))
    records, _ = forecast.read_exports([written(tmp_path, rows)])
    got = earlier.earlier(records, plan, DAY, 200, 7)
    assert got["questions"] == {"planned": 4, "compared": 2, "not_found": 1, "not_complete": 1}
    block = got["all"]
    assert (block["x"], block["y"], block["pairs"], block["relative"]) == ("nodes", "whole", 2, -0.5)
    assert block["mean"]["x"]["units"] == 1250.0 and block["difference"]["units"] == -1250.0
    assert block["f1"]["difference"] == 0.25 and block["whole_by_end"]["x"] == 0.0 and block["calls"]["x"] == 1.0
    assert got["per_question"] == [["q0", 1000.0, 500.0], ["q3", 4000.0, 2000.0]]
    assert [b["pairs"] for b in got["by_stratum"].values()] == [1, 0, 1]
    assert "first_hit" not in block and earlier.markdown(dict(got, export_sha256=["d" * 64]))


@pytest.mark.parametrize("key", ["wall_s", "f1_final", "whole_by_end", "num_turns", "has_final"])
def test_an_absent_key_of_an_earlier_line_is_named_with_its_line(tmp_path, capsys, key):
    plans.dump(make_plan(), tmp_path / "plan")
    rows = old_lines()
    argv = ["earlier", "--plan", tmp_path / "plan", "--ran-on", DAY, "--resamples", 50, "--out"]
    rows[4][key] = None  # as the cc-1 writer writes what a session does not have
    assert call(capsys, *argv, tmp_path / "a", "--export", written(tmp_path, rows))[0] == 0
    del rows[4][key]
    code, out, err = call(capsys, *argv, tmp_path / "b", "--export", written(tmp_path, rows))
    assert (code, out) == (2, "") and f"line 5: the key {key} is absent" in err and err.count("\n") == 1
    assert not (tmp_path / "b").exists()


def test_the_earlier_run_must_be_one_of_the_plans_model(tmp_path):
    records, _ = forecast.read_exports([written(tmp_path, old_lines(SONNET))])
    with pytest.raises(earlier.EarlierError, match="was not priced as a session of claude-haiku-5-5"):
        earlier.earlier(records, make_plan(), DAY, 10, 1)
    assert earlier.earlier(records, make_plan(model=SONNET), DAY, 10, 1)["questions"]["compared"] == 4
    records, _ = forecast.read_exports([written(tmp_path, old_lines(change={(0, "whole"): {"units": None}}))])
    with pytest.raises(earlier.EarlierError, match="its model cannot be told"):
        earlier.earlier(records, make_plan(), DAY, 10, 1)
    with pytest.raises(earlier.EarlierError, match="no question of the plan"):
        earlier.earlier({}, make_plan(), DAY, 10, 1)


def call(capsys, *argv):
    code = cli.main([str(a) for a in argv])
    out, err = capsys.readouterr()
    return code, out, err


def test_the_commands_from_the_earlier_run_to_the_report(tmp_path, capsys):
    plan = make_plan()
    plans.dump(plan, tmp_path / "two.plan")
    old, new = written(tmp_path, old_lines(), "old.jsonl"), written(tmp_path, lines(plan), "new.jsonl")
    small = ["--resamples", 100]
    first = ["earlier", "--plan", tmp_path / "two.plan", "--export", old, "--out", tmp_path / "earlier", *small,
             "--ran-on", DAY]
    code, out, err = call(capsys, *first)
    assert (code, err) == (0, "") and "questions 4 of 4" in out and "nodes against whole -50.00%" in out
    code, out, err = call(capsys, *first)
    assert (code, out) == (2, "") and "a file is never overwritten" in err
    second = ["compare", "--plan", tmp_path / "two.plan", "--export", new, "--earlier",
              tmp_path / "earlier" / "earlier.json", *small, "--out"]
    code, out, err = call(capsys, *second, tmp_path / "a")
    assert (code, err) == (0, "") and "A: The test showed no difference in cost" in out
    assert call(capsys, *second, tmp_path / "b")[0] == 0
    for name in ("compare.json", "compare.md"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    data = json.loads((tmp_path / "a" / "compare.json").read_text(encoding="ascii"))
    assert data["earlier"]["all"]["relative"] == -0.5 and data["comparisons"]["F"]["relative"] == -0.2
    assert data["earlier"]["then_and_now"]["nodes"]["difference"] == 750.0  # 2000 today, 1250 then
    assert data["earlier"]["then_and_now"]["whole"]["difference"] == 0.0
    text = (tmp_path / "a" / "compare.md").read_text(encoding="utf-8")
    assert "Sections against whole file, then:" in text and "| Study, sections | 4 | 1250.0 | 2000.0 | +750.0 |" in text
    code, out, err = call(capsys, *second, tmp_path / "a")
    assert (code, out) == (2, "") and "compare.json exists; a file is never overwritten" in err
    (tmp_path / "c").write_text("x")
    code, out, err = call(capsys, *second, tmp_path / "c")
    assert (code, out) == (2, "") and "--out must be a directory" in err


def test_a_record_for_another_plan_is_refused(tmp_path, capsys):
    plan, other = make_plan(), make_plan(["whole", "nodes"])
    records, shas = forecast.read_exports([written(tmp_path, old_lines())])
    earlier.write(dict(earlier.earlier(records, other, DAY, 50, 1), export_sha256=shas), tmp_path / "e")
    path = tmp_path / "e" / "earlier.json"
    assert earlier.load(path, other)["questions"]["compared"] == 4
    with pytest.raises(earlier.EarlierError, match="made for the plan"):
        earlier.load(path, plan)
    good = json.loads(path.read_text(encoding="ascii"))
    for change in ({"all": None}, {"all": dict(good["all"], pairs="4")}, {"per_question": [["q0", 1.0]]},
                   {"per_question": [["elsewhere", 1.0, 2.0]]}, {"questions": {}}, {"export_sha256": ["x"]},
                   {"more": 1}, {"record": "other"}):
        path.write_text(json.dumps(dict(good, **change)), encoding="utf-8")
        with pytest.raises(earlier.EarlierError, match="not a record of cc earlier"):
            earlier.load(path, other)
    for change in ({"ran_on": "2026-02-30"}, {"ran_on": None}, {"resamples": "9"}, {"seed": 1.5}):
        path.write_text(json.dumps(dict(good, **change)), encoding="utf-8")
        with pytest.raises(earlier.EarlierError, match="not a record of cc earlier"):
            earlier.load(path, other)
    for way in [(k,) for k in good if k != "record"] + [("questions", "planned"), ("all", "mean"), ("all", "relative"),
                                                       ("all", "mean", "x"), ("all", "mean", "y", "cents"),
                                                       ("all", "difference", "units_interval"), ("all", "interval"),
                                                       ("all", "f1", "pairs"), ("all", "seconds", "interval"),
                                                       ("by_stratum", "2", "mean", "x", "units"),
                                                       ("by_stratum", "0", "difference", "cents")]:
        less = json.loads(json.dumps(good))
        part = less
        for key in way[:-1]:
            part = part[key]
        del part[way[-1]]
        path.write_text(json.dumps(less), encoding="utf-8")
        with pytest.raises(earlier.EarlierError, match=f"the key {re.escape('.'.join(way))} is absent"):
            earlier.load(path, other)
    path.write_text("{", encoding="utf-8")
    with pytest.raises(earlier.EarlierError, match="not a record of cc earlier"):
        earlier.load(path, other)
    with pytest.raises(earlier.EarlierError, match="cannot read"):
        earlier.load(tmp_path / "none.json", other)


# ---------------------------------------------------------------- the questions of another plan

def other_plan(qids, protocol="cc-1", **change):
    """A plan of either protocol on some questions, with its own arms and seed."""
    names = ["whole", "nodes"] if protocol == "cc-1" else ["builtin"]
    kept = [(q, d, k) for q, d, k in QUESTIONS + [("elsewhere", "d9", 0)] if q in qids]
    plan = dict(make_plan(names), sessions=[
        {"n": 0, "qid": q, "doc_id": d, "arm": a, "stratum": k, "file_tokens": 100} for q, d, k in kept
        for a in ([names, names[::-1]][plans.first_arm(1, q) != "whole"] if protocol == "cc-1" else names)])
    plan["sessions"] = [dict(s, n=n) for n, s in enumerate(plan["sessions"])]
    if protocol == "cc-1":
        plan = dict({k: v for k, v in plan.items() if k != "arms"}, protocol="cc-1", kind="secondary")
    return dict(plan, **change)


@pytest.mark.parametrize("protocol", ["cc-1", "cc-2"])
def test_a_subset_counts_and_measures_its_own_questions(tmp_path, capsys, protocol):
    plan, subset = make_plan(), other_plan(["q0", "q3"], protocol)
    plans.dump(plan, tmp_path / "all.plan")
    plans.dump(subset, tmp_path / "some.plan")
    rows = lines(plan, {(3, "plugin"): None, (1, "plugin"): {"units": 1.0}})  # q1 is outside, so it is not even priced
    rows.append(dict(rows[0], qid="nowhere"))
    old, new = written(tmp_path, old_lines(), "old.jsonl"), written(tmp_path, rows, "new.jsonl")
    more = ["--plan", tmp_path / "all.plan", "--subset", tmp_path / "some.plan", "--resamples", 100]
    code, out, err = call(capsys, "earlier", *more, "--export", old, "--out", tmp_path / "e", "--ran-on", DAY)
    assert (code, err) == (0, "") and "questions 2 of 2" in out
    before = json.loads((tmp_path / "e" / "earlier.json").read_text(encoding="ascii"))
    assert before["questions"] == {"planned": 2, "compared": 2, "not_found": 0, "not_complete": 0, "outside_subset": 4}
    assert before["all"]["mean"]["y"]["units"] == 2500.0 and [r[0] for r in before["per_question"]] == ["q0", "q3"]
    code, out, err = call(capsys, "compare", *more, "--export", new, "--earlier", tmp_path / "e" / "earlier.json",
                          "--out", tmp_path / "c")
    assert (code, err) == (0, "") and "sessions 9 of 10" in out
    data = json.loads((tmp_path / "c" / "compare.json").read_text(encoding="ascii"))
    counts = data["counts"]
    assert [counts[k] for k in ("questions", "planned", "found", "missing", "foreign", "outside_subset")] == \
        [2, 10, 9, 1, 1, 10]
    assert data["plan_sha256"] == before["plan_sha256"] == plans.plan_hash(plan)
    assert (data["subset_sha256"], data["subset_questions"]) == (plans.plan_hash(subset), 2) == \
        (before["subset_sha256"], before["subset_questions"])
    assert data["comparisons"]["E"]["mean"]["y"]["units"] == 2500.0 and data["comparisons"]["A"]["pairs"] == 1
    assert list(data["by_stratum"]) == ["0", "2"] and data["choice"]["sessions"] == 1
    said = f"Only the 2 questions of the plan {plans.plan_hash(subset)} are analysed here"
    for path in (tmp_path / "c" / "compare.md", tmp_path / "e" / "earlier.md"):
        assert path.read_text(encoding="utf-8").split("\n")[2].startswith(said)
    # as if the plan had no other questions, whatever the draws are made from
    alone = dict(plan, sessions=[dict(s, n=n) for n, s in enumerate(
        s for s in plan["sessions"] if s["qid"] in ("q0", "q3"))])
    kept = {(s["qid"], s["arm"]) for s in alone["sessions"]} - {("q3", "plugin")}
    mine = [dict(r, plan_sha256=plans.plan_hash(alone)) for r in rows if (r["qid"], r["arm"]) in kept]
    got = run(tmp_path, alone, mine, resamples=100)
    assert json.loads(json.dumps(compare.analyse.rounded(got["comparisons"]))) == data["comparisons"]


def test_the_questions_of_a_subset_stand_in_its_own_order():
    plan, subset = make_plan(), other_plan(["q0", "q1", "q3"], "cc-2")
    subset["sessions"].reverse()
    found = compare.within(plan, subset)["sessions"]
    assert list(dict.fromkeys(s["qid"] for s in found)) == ["q3", "q1", "q0"] and len(found) == 15
    assert compare.within(plan, None) is plan


def test_what_is_no_subset(tmp_path, capsys):
    plans.dump(make_plan(), tmp_path / "all.plan")
    new = written(tmp_path, lines(make_plan()), "new.jsonl")
    for name, subset, words in (
            ("a", other_plan(["q0", "elsewhere"]), "1 of the subset's 2 questions are not in the plan"),
            ("b", other_plan(["q0"], dataset="other"), "the subset is of other test, the plan of qasper test"),
            ("c", other_plan(["q0"], kind="smoke", split="train"), "the subset is of qasper train"),
            ("d", other_plan(["elsewhere"]), "1 of the subset's 1 questions are not in the plan")):
        plans.dump(subset, tmp_path / name)
        for command, export in ((["compare"], new),
                                (["earlier", "--ran-on", DAY], written(tmp_path, old_lines(), "old.jsonl"))):
            code, out, err = call(capsys, *command, "--plan", tmp_path / "all.plan", "--subset", tmp_path / name,
                                  "--export", export, "--out", tmp_path / "out")
            assert (code, out) == (2, "") and words in err and not (tmp_path / "out").exists()
    with pytest.raises(compare.CompareError, match="holds no question"):
        compare.within(make_plan(), dict(make_plan(), sessions=[]))
    records, _ = compare.read([written(tmp_path, [r for r in lines(make_plan()) if r["qid"] != "q0"])])
    with pytest.raises(compare.CompareError, match="no record of the subset's 5 sessions"):
        compare.check_records(records, make_plan(), other_plan(["q0"]))


def test_the_earlier_record_must_be_of_the_same_subset(tmp_path):
    plan, one, two = make_plan(), other_plan(["q0", "q3"]), other_plan(["q0", "q3"], "cc-2")
    records, shas = forecast.read_exports([written(tmp_path, old_lines())])
    for name, subset in (("all", None), ("one", one), ("two", two)):
        earlier.write(dict(earlier.earlier(records, plan, DAY, 50, 1, subset), export_sha256=shas), tmp_path / name)
    for name, mine in (("all", None), ("one", one), ("two", two)):
        for asked in (None, one, two):
            path = tmp_path / name / "earlier.json"
            if asked is mine:
                assert earlier.load(path, plan, asked)["record"] == "earlier"
            else:
                with pytest.raises(earlier.EarlierError, match="made for the (subset|whole plan)"):
                    earlier.load(path, plan, asked)
    path = tmp_path / "one" / "earlier.json"
    good = json.loads(path.read_text(encoding="ascii"))
    for change in ({"per_question": [["q1", 1.0, 2.0]]}, {"questions": dict(good["questions"], outside_subset=None)}):
        path.write_text(json.dumps(dict(good, **change)), encoding="utf-8")
        with pytest.raises(earlier.EarlierError, match="not a record of cc earlier"):
            earlier.load(path, plan, one)


def without(record, *keys):
    return {k: v for k, v in record.items() if k not in keys}


@pytest.mark.parametrize("edit, words", [
    (lambda d: without(d, "subset_sha256", "subset_questions"), "names no subset"),
    (lambda d: dict(d, questions=dict(d["questions"], planned=4, not_found=1)), "it has 4 questions, not the 3"),
    (lambda d: dict(d, questions=dict(d["questions"], not_found=1)), "do not add up"),
    (lambda d: dict(d, questions=dict(d["questions"], compared=0, not_complete=3), per_question=[]), "do not add up"),
    (lambda d: dict(d, questions=dict(d["questions"], compared=1, not_complete=2)), "2 entries for 1 compared"),
    (lambda d: dict(d, questions=dict(d["questions"], outside_subset=3)), "more lines outside the subset"),
    (lambda d: dict(d, per_question=[]), "0 entries for 2 compared"),
    (lambda d: dict(d, per_question=d["per_question"][:1]), "1 entries for 2 compared"),
    (lambda d: dict(d, per_question=[["q1", 1000.0, 500.0], d["per_question"][1]]), "per_question names a question"),
    (lambda d: dict(d, per_question=d["per_question"][:1] * 2), "per_question names a question"),
    (lambda d: dict(d, per_question=d["per_question"][::-1]), "per_question names a question"),
    (lambda d: dict(d, per_question=[["q0", 1000.0, 501.0], d["per_question"][1]]), "its figures are not those"),
    (lambda d: dict(d, all=dict(d["all"], pairs=3)), "its figures are not those"),
    (lambda d: dict(d, all=dict(d["all"], relative=-0.51)), "its figures are not those"),
    (lambda d: dict(d, by_stratum=dict(d["by_stratum"], **{"0": d["all"]})), "its figures are not those"),
    (lambda d: dict(d, by_stratum=without(d["by_stratum"], "2")), "its figures are not those"),
    (lambda d: dict(d, by_stratum=[]), "not a record of cc earlier"),
    (lambda d: dict(d, profile="opus-5.5"), "not a record of cc earlier")])
def test_a_record_whose_parts_do_not_agree_is_refused(tmp_path, capsys, edit, words):
    plan, some = make_plan(), other_plan(["q0", "q2", "q3"])
    records, shas = forecast.read_exports([written(tmp_path, old_lines(change={(3, "nodes"): {"status": "timeout"}}))])
    earlier.write(dict(earlier.earlier(records, plan, DAY, 50, 1, some), export_sha256=shas), tmp_path / "e")
    path = tmp_path / "e" / "earlier.json"
    good = earlier.load(path, plan, some)
    assert good["questions"] == {"planned": 3, "compared": 2, "not_found": 0, "not_complete": 1, "outside_subset": 2}
    edited = edit(good)
    path.write_text(json.dumps(edited), encoding="utf-8")
    subset = some if "subset_sha256" in edited else None
    with pytest.raises(earlier.EarlierError, match=f"not a record of cc earlier.*{words}|{words}"):
        earlier.load(path, plan, subset)
    plans.dump(plan, tmp_path / "plan")
    plans.dump(some, tmp_path / "some")
    code, out, err = call(capsys, "compare", "--plan", tmp_path / "plan", "--earlier", path, "--export",
                          written(tmp_path, lines(plan)), "--out", tmp_path / "out",
                          *([] if subset is None else ["--subset", tmp_path / "some"]))
    assert (code, out) == (2, "") and words in err and not (tmp_path / "out").exists()


def test_the_lines_outside_a_subset(tmp_path):
    rows = old_lines()[1:] + [dict(old_lines()[0], qid="nowhere")]  # one of q0's lines is not there
    records, _ = forecast.read_exports([written(tmp_path, rows)])
    for qids, outside in ((["q3"], 5), (["q1", "q2", "q3"], 1), (["q1", "q2"], 3)):
        got = earlier.earlier(records, make_plan(), DAY, 10, 1, other_plan(qids))
        assert got["questions"]["outside_subset"] == outside
    assert "outside_subset" not in earlier.earlier(records, make_plan(), DAY, 10, 1)["questions"]


def test_both_documents_say_whose_questions_they_count(tmp_path, capsys):
    plans.dump(make_plan(), tmp_path / "plan")
    plans.dump(other_plan(["q0", "q3"]), tmp_path / "some")
    old, new = written(tmp_path, old_lines(), "old.jsonl"), written(tmp_path, lines(make_plan()), "new.jsonl")
    for name, more, whose, other, head in (
            ("all", [], "4 of the plan's", "subset", "## All questions\n"),
            ("some", ["--subset", tmp_path / "some"], "2 of the subset's", "plan", "## All questions of the subset\n")):
        argv = ["--plan", tmp_path / "plan", "--resamples", 50, *more]
        assert call(capsys, "earlier", *argv, "--ran-on", DAY, "--export", old, "--out", tmp_path / f"{name}-e")[0] == 0
        assert call(capsys, "compare", *argv, "--earlier", tmp_path / f"{name}-e" / "earlier.json", "--export", new,
                    "--out", tmp_path / f"{name}-c")[0] == 0
        text = (tmp_path / f"{name}-c" / "compare.md").read_text(encoding="utf-8")
        assert f"\n{whose} questions have both sessions of the study's two arms in the earlier run." in text
        assert f"of the {other}'s questions have both" not in text
        text = (tmp_path / f"{name}-e" / "earlier.md").read_text(encoding="utf-8")
        assert f"Of {whose[5:]} {whose[0]} questions, {whose[0]} have a usable session" in text and head in text
        assert f"Of the {other}'s" not in text


def test_a_session_of_today_without_a_price_beside_the_earlier_run(tmp_path, capsys):
    plan = make_plan()
    plans.dump(plan, tmp_path / "plan")
    argv = ["--plan", tmp_path / "plan", "--resamples", 50]
    assert call(capsys, "earlier", *argv, "--ran-on", DAY, "--export", written(tmp_path, old_lines()), "--out",
                tmp_path / "e")[0] == 0
    rows = lines(plan, {(3, "nodes"): {"models": [[MODEL, 3200, 0, 0, 0, 0, 0.0],
                                                  ["claude-other-1", 1, 0, 0, 0, 0, 0.0]]}})
    code, out, err = call(capsys, "compare", *argv, "--earlier", tmp_path / "e" / "earlier.json", "--export",
                          written(tmp_path, rows), "--out", tmp_path / "c")
    assert (code, err) == (0, "")
    got = json.loads((tmp_path / "c" / "compare.json").read_text(encoding="ascii"))
    change, units = got["earlier"]["change"], got["earlier"]["change"]["units"]
    # q0 to q2: then -500, -1000 and -1500, today -200, -400 and -600
    assert (change["questions"], units["then"], units["now"], units["difference"]) == (3, -1000.0, -400.0, 600.0)
    assert {a: t["questions"] for a, t in got["earlier"]["then_and_now"].items()} == {"whole": 4, "nodes": 3}
    assert got["cost_check"]["nodes"]["unpriced"] == 1 and got["comparisons"]["F"]["pairs"] == 3
    assert "\nF: In this test, on 3 of its 4 questions, a session" in out


def test_the_signs_of_then_and_today():
    m = {"then": 1.0, "now": -1.0, "difference": -2.0, "interval": None}
    for then, now, row in ((0.25, -0.125, "+25.00% | -12.50%"), (-0.25, 0.125, "-25.00% | +12.50%")):
        lines_ = compare_text._change({"questions": 3, "units": m, "cents": m, "relative": {"then": then, "now": now}})
        assert f"| Cost, relative | 3 | {row} |  |  |" in lines_


def test_the_change_of_the_paired_difference(tmp_path):
    plan = make_plan()
    records, shas = forecast.read_exports([written(tmp_path, [r for r in old_lines() if r["qid"] != "q1"])])
    before = dict(earlier.earlier(records, plan, DAY, 100, 1), export_sha256=shas)
    got = run(tmp_path, plan, lines(plan, {(2, "nodes"): {"status": "error"}}), before)
    change = got["earlier"]["change"]  # q0 and q3: then -500 and -2000, today -200 and -800
    assert (change["questions"], change["units"]["then"], change["units"]["now"]) == (2, -1250.0, -500.0)
    assert change["units"]["difference"] == 750.0 and change["units"]["interval"] == [300.0, 1200.0]
    assert change["cents"]["difference"] == pytest.approx(0.0075) == change["cents"]["interval"][1] - 0.0045
    assert change["relative"] == {"then": pytest.approx(-0.5), "now": pytest.approx(-0.2)}
    text = compare_text.markdown(got)
    assert "| Cost, units | 2 | -1250.0 | -500.0 | +750.0 | +300.0 to +1200.0 |" in text
    assert "| Cost, relative | 2 | -50.00% | -20.00% |  |  |" in text
    alone = make_plan(["builtin", "whole"])
    before = dict(earlier.earlier(records, alone, DAY, 100, 1), export_sha256=shas)
    assert "change" not in run(tmp_path, alone, lines(alone), before)["earlier"]


@pytest.mark.parametrize("command", [["compare"], ["earlier", "--ran-on", DAY]], ids=["compare", "earlier"])
def test_a_plan_of_cc_1_is_refused(tmp_path, capsys, command):
    plan = {k: v for k, v in make_plan(["whole", "nodes"]).items() if k != "arms"}
    plan.update(protocol="cc-1", kind="smoke", split="train")
    (tmp_path / "one.plan").write_text(json.dumps(plan), encoding="utf-8")
    code, out, err = call(capsys, *command, "--plan", tmp_path / "one.plan", "--export",
                          written(tmp_path, old_lines()), "--out", tmp_path / "out")
    assert (code, out) == (2, "") and "plan: protocol must be cc-2 here, not cc-1" in err
