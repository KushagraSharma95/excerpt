"""One small study with other values in every arm and every measure, and the whole of its `compare.json` and
`compare.md`.

Every number below was worked out by hand from the tables COST to OLD, not
taken from the program. Two questions with a document each make that
possible: a draw of two documents is the first alone in one of four cases and
the second alone in another, so both ends of a 95% interval are the values of
the two questions. `data/compare_small.md` is the document, with PLAN for the
plan's hash; its numbers were checked one by one against the same tables."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from test_cc_compare import DAY, FIRST, received
from test_cc_support import MODEL

from excerptbench.cc import compare, compare_text, earlier, forecast, plan as plans
from excerptbench.cc.spec import ARMS_2, PLUGIN_SHA256

RESAMPLES, SEED = 1000, 5
# Per arm, for the questions q0 and q1. A million units are 0.10 USD.
COST = {"whole": (4000, 8000), "nodes": (2000, 5000), "builtin": (1000, 4000), "plugin": (800, 4000),
        "plugin-only": (3000, 10000)}
CALLS = {"whole": (1, 2), "nodes": (2, 4), "builtin": (3, 5), "plugin": (4, 7), "plugin-only": (6, 8)}
# The first call's uncached input, five-minute write and cache read; every further call is 100 uncached tokens. One
# call of a helper is among CALLS in builtin q1 (free here) and in plugin q0 (100 tokens, in the totals alone).
FIRST_CALL = {"whole": ((3400, 400, 1000), (6700, 800, 2000)), "nodes": ((1700, 0, 2000), (3900, 400, 3000)),
              "builtin": ((200, 400, 1000), (1800, 1200, 4000)), "plugin": ((300, 160, 0), (1000, 1600, 4000)),
              "plugin-only": ((700, 1200, 3000), (8300, 400, 5000))}
HELPED = {("builtin", 1), ("plugin", 0)}
SECONDS = {"whole": (10, 20), "nodes": (12, 16), "builtin": (30, 44), "plugin": (25, 45), "plugin-only": (8, 10)}
F1 = {"whole": (0.5, 0.7), "nodes": (0.4, 0.5), "builtin": (0.9, 0.5), "plugin": (0.8, 0.8), "plugin-only": (0.3, 0.4)}
FIRST_HIT = {"whole": (1, 1), "nodes": (1, 0), "builtin": (0, 1), "plugin": (0, 0), "plugin-only": (0, 1)}
END_HIT = {"whole": (1, 1), "nodes": (1, 1), "builtin": (0, 1), "plugin": (1, 0), "plugin-only": (0, 1)}
WHOLE = {"whole": (1, 1), "nodes": (0, 0), "builtin": (0, 1), "plugin": (0, 0), "plugin-only": (1, 0)}
FIRST_SHARE = {"whole": (0.98, 1.0), "nodes": (0.2, 0.3), "builtin": (0.4, 0.6), "plugin": (0.1, None),
               "plugin-only": (0.3, 0.5)}  # None: no read
END_SHARE = {"whole": (1.0, 1.0), "nodes": (0.2, 0.4), "builtin": (0.5, 1.0), "plugin": (0.3, 0.1),
             "plugin-only": (1.0, 0.6)}
TURNS = {"whole": (2, 3), "nodes": (3, 3), "builtin": (9, 16), "plugin": (10, 4), "plugin-only": (4, 9)}
TOOLS = {"whole": (["mcp__docstore__read_file"], ["mcp__docstore__read_file", "mcp__docstore__read_more"]),
         "nodes": (["mcp__docstore__read_file"], ["mcp__docstore__read_file"]),
         "builtin": (["Read", "Bash"], ["Read"]),
         "plugin": (["Skill", "ToolSearch", "excerpt_search", "Read"], ["excerpt_index", "Grep"]),
         "plugin-only": (["excerpt_search", "excerpt_read"], ["excerpt_search"])}
COUNTS = {("builtin", 1): {"denied": 1, "subagent_calls": 1},
          ("plugin", 0): {"plugin_calls": 1, "plugin_reads": 1, "tool_search": 1, "skill_plugin": 1,
                          "subagent_calls": 1},
          ("plugin", 1): {"plugin_calls": 1, "plugin_reads": 0, "skill_plugin": 2, "denied": 2},
          ("plugin-only", 0): {"plugin_calls": 2, "plugin_reads": 2, "pointers": 3}}
FLAGS = {("nodes", 1): ["model_suffix"], ("builtin", 0): ["cycle_open"], ("builtin", 1): ["cycle_open", "task_open"],
         ("plugin", 0): ["task_open"], ("plugin-only", 1): ["totals_order"]}
OLD = {"whole": {"cost": (4400, 8200), "seconds": (3, 5), "f1": (0.5, 0.5), "ended": (True, True)},
       "nodes": {"cost": (2100, 4500), "seconds": (2, 6), "f1": (0.6, 0.4), "ended": (False, True)}}


def small_plan():
    sessions = [{"n": 0, "qid": f"q{i}", "doc_id": f"d{i}", "arm": a, "stratum": i, "file_tokens": 100}
                for i in (0, 1) for a in plans.arm_order(1, f"q{i}", list(ARMS_2))]
    plan = {"protocol": "cc-2", "kind": "installed", "seed": 1, "dataset": "qasper", "split": "test", "model": MODEL,
            "thresholds": [], "arms": list(ARMS_2), "instructions": "neutral",
            "sessions": [dict(s, n=n) for n, s in enumerate(sessions)]}
    plans.validate(plan)
    return plan


def tool_row(name):
    kind = "unlisted" if name == "Grep" else "plugin" if name.startswith("excerpt") else \
        "study" if name.startswith("mcp") else "builtin"
    return [name, kind, None, False, False, False, 100, 25, True, 0.1]


def small_line(plan, arm, i):
    given, write, read = FIRST_CALL[arm][i]
    helped = (arm, i) in HELPED
    calls = [[given, write, 0, read, 0]] + [[100, 0, 0, 0, 0]] * (CALLS[arm][i] - helped - 1)
    usd = COST[arm][i] / 1e7
    total = [sum(c[k] for c in calls) for k in range(5)]
    total[0] += {("plugin", 0): 100, ("whole", 0): -1}.get((arm, i), 0)  # a helper's tokens; one token too few
    study = arm in ("whole", "nodes")
    tool, kind = FIRST[arm]
    share = FIRST_SHARE[arm][i]
    got = received(tool, kind)
    got.update(plugin_calls=0, plugin_reads=0, calls=[tool_row(name) for name in TOOLS[arm][i]],
               first=None if share is None else dict(got["first"], share=share,
                                                     judgement={"hit": bool(FIRST_HIT[arm][i])}),
               end={"share": END_SHARE[arm][i], "whole": bool(WHOLE[arm][i]), "reads": 1,
                    "judgement": {"hit": bool(END_HIT[arm][i])}})
    if arm == "plugin-only":
        got.update(plugin_calls=1, plugin_reads=1)
    got.update(COUNTS.get((arm, i), {}))
    several = (arm, i) == ("plugin", 0)
    return {
        "n": next(s["n"] for s in plan["sessions"] if (s["qid"], s["arm"]) == (f"q{i}", arm)), "agent": "claude",
        "qid": f"q{i}", "arm": arm, "stratum": i, "status": "max_turns" if (arm, i) == ("builtin", 1) else "ok",
        "flags": FLAGS.get((arm, i), []), "calls": calls, "identity": [], "tools": [] if study else None,
        "first_read": {"hit": True} if study else None, "fallback": None, "tool_tokens": [] if study else None,
        "f1_final": F1[arm][i], "f1_full": 0.0, "has_final": True, "num_turns": TURNS[arm][i],
        "total_cost_usd": usd + (0.002 if (arm, i) == ("whole", 1) else 0), "usd": usd, "wall_s": SECONDS[arm][i],
        "units": float(COST[arm][i] - (100 if several else 0)), "side": int(helped),
        "whole_by_end": {"whole": True, "nodes": i == 1}.get(arm), "reads": 1 if study else None,
        "manifest_sha256": None, "protocol": "cc-2", "received": got, "denials": 0, "init": "a" * 64,
        "version": "2.1.358", "lists_sha256": "b" * 64, "plugin_sha256": PLUGIN_SHA256,
        "plan_sha256": plans.plan_hash(plan), "cycles": 3 if several else 1, "answer_cycle": 1,
        "side_same": int(helped), "side_prompt": None, "side_prompts": [[MODEL, 100001 if arm == "builtin" else 100]]
        if helped else [], "spawned": int(helped), "side_usd": [],
        "models": None if (arm, i) == ("nodes", 0) else [[MODEL, *total, usd]],
        "log_end_hit": True if arm == "whole" or (arm, i) == ("nodes", 0) else None}


def old_line(arm, i):
    then = OLD[arm]
    return {"n": i, "agent": "claude", "qid": f"q{i}", "arm": arm, "stratum": i, "status": "ok", "flags": [],
            "calls": [[then["cost"][i], 0, 0, 0, 0]], "identity": [], "tools": [], "first_read": None,
            "tool_tokens": [], "f1_final": then["f1"][i], "has_final": True, "usd": then["cost"][i] / 1e7,
            "wall_s": then["seconds"][i], "units": float(then["cost"][i]), "whole_by_end": then["ended"][i]}


def written(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def outputs(tmp_path_factory):
    """(compare.json as read back, compare.md, the plan), as the commands write them."""
    tmp_path, plan = tmp_path_factory.mktemp("whole"), small_plan()
    old, _ = forecast.read_exports([written(tmp_path / "old", [old_line(a, i) for a in OLD for i in (0, 1)])])
    earlier.write(dict(earlier.earlier(old, plan, DAY, RESAMPLES, SEED), export_sha256=["e" * 64]), tmp_path / "e")
    before = earlier.load(tmp_path / "e" / "earlier.json", plan)
    records, _ = compare.read([written(tmp_path / "new", [small_line(plan, a, i) for i in (0, 1) for a in ARMS_2])])
    compare.check_records(records, plan)
    result = compare.compare(records, plan, RESAMPLES, SEED, before)
    compare_text.write(dict(result, export_sha256=["f" * 64]), tmp_path / "out")
    return (json.loads((tmp_path / "out" / "compare.json").read_text(encoding="ascii")),
            (tmp_path / "out" / "compare.md").read_text(encoding="utf-8"), plan)


# ---------------------------------------------------------------- what compare.json must hold

def block(x, y, reading, relative, units, cheaper, ties=0, **measures):
    """A comparison over both questions: `relative` and each measure as (value, low, high) and (x, y, difference, low,
    high)."""
    mx, my, diff, low, high = units
    cents = [round(v / 1e5, 6) for v in units]  # 0.10 USD per million units are 10 cents
    out = {"x": x, "y": y, "pairs": 2, "documents": 2, "reading": reading, "relative": relative[0],
           "interval": list(relative[1:]), "x_cheaper": cheaper, "ties": ties,
           "mean": {"x": {"units": mx, "cents": cents[0]}, "y": {"units": my, "cents": cents[1]}},
           "difference": {"units": diff, "units_interval": [low, high], "cents": cents[2], "cents_interval": cents[3:]}}
    for name, (a, b, d, lo, hi) in measures.items():
        out[name] = {"pairs": 2, "x": a, "y": b, "difference": d, "interval": [lo, hi]}
    return out


NAMED = {
    "A": block("plugin", "builtin", "no_difference_shown", (-0.04, -0.2, 0), (2400, 2500, -100, -200, 0), 1, 1,
               calls=(5.5, 4, 1.5, 1, 2), seconds=(35, 37, -2, -5, 1), first_hit=(0, 0.5, -0.5, -1, 0),
               end_hit=(0.5, 0.5, 0, -1, 1), whole_by_end=(0, 0.5, -0.5, -1, 0), f1=(0.8, 0.7, 0.1, -0.1, 0.3)),
    "C": block("plugin-only", "whole", "no_difference_shown", (0.083333, -0.25, 0.25), (6500, 6000, 500, -1000, 2000),
               1, calls=(7, 1.5, 5.5, 5, 6), seconds=(9, 15, -6, -10, -2), first_hit=(0.5, 1, -0.5, -1, 0),
               end_hit=(0.5, 1, -0.5, -1, 0), whole_by_end=(0.5, 1, -0.5, -1, 0), f1=(0.35, 0.6, -0.25, -0.3, -0.2)),
    "D": block("plugin-only", "nodes", "dearer", (0.857143, 0.5, 1), (6500, 3500, 3000, 1000, 5000), 0,
               calls=(7, 3, 4, 4, 4), seconds=(9, 14, -5, -6, -4), first_hit=(0.5, 0.5, 0, -1, 1),
               end_hit=(0.5, 1, -0.5, -1, 0), whole_by_end=(0.5, 0, 0.5, 0, 1), f1=(0.35, 0.45, -0.1, -0.1, -0.1)),
    "E": block("builtin", "whole", "cheaper", (-0.583333, -0.75, -0.5), (2500, 6000, -3500, -4000, -3000), 2,
               calls=(4, 1.5, 2.5, 2, 3), seconds=(37, 15, 22, 20, 24), first_hit=(0.5, 1, -0.5, -1, 0),
               end_hit=(0.5, 1, -0.5, -1, 0), whole_by_end=(0.5, 1, -0.5, -1, 0), f1=(0.7, 0.6, 0.1, -0.2, 0.4)),
    "F": block("nodes", "whole", "cheaper", (-0.416667, -0.5, -0.375), (3500, 6000, -2500, -3000, -2000), 2,
               calls=(3, 1.5, 1.5, 1, 2), seconds=(14, 15, -1, -4, 2), first_hit=(0.5, 1, -0.5, -1, 0),
               end_hit=(1, 1, 0, 0, 0), whole_by_end=(0, 1, -1, -1, -1), f1=(0.45, 0.6, -0.15, -0.2, -0.1))}
OTHERS = [
    block("plugin", "whole", "cheaper", (-0.6, -0.8, -0.5), (2400, 6000, -3600, -4000, -3200), 2,
          calls=(5.5, 1.5, 4, 3, 5), seconds=(35, 15, 20, 15, 25), first_hit=(0, 1, -1, -1, -1),
          end_hit=(0.5, 1, -0.5, -1, 0), whole_by_end=(0, 1, -1, -1, -1), f1=(0.8, 0.6, 0.2, 0.1, 0.3)),
    block("builtin", "nodes", "cheaper", (-0.285714, -0.5, -0.2), (2500, 3500, -1000, -1000, -1000), 2,
          calls=(4, 3, 1, 1, 1), seconds=(37, 14, 23, 18, 28), first_hit=(0.5, 0.5, 0, -1, 1),
          end_hit=(0.5, 1, -0.5, -1, 0), whole_by_end=(0.5, 0, 0.5, 0, 1), f1=(0.7, 0.45, 0.25, 0, 0.5)),
    block("plugin", "nodes", "cheaper", (-0.314286, -0.6, -0.2), (2400, 3500, -1100, -1200, -1000), 2,
          calls=(5.5, 3, 2.5, 2, 3), seconds=(35, 14, 21, 13, 29), first_hit=(0, 0.5, -0.5, -1, 0),
          end_hit=(0.5, 1, -0.5, -1, 0), whole_by_end=(0, 0, 0, 0, 0), f1=(0.8, 0.45, 0.35, 0.3, 0.4)),
    block("plugin-only", "builtin", "dearer", (1.6, 1.5, 2), (6500, 2500, 4000, 2000, 6000), 0,
          calls=(7, 4, 3, 3, 3), seconds=(9, 37, -28, -34, -22), first_hit=(0.5, 0.5, 0, 0, 0),
          end_hit=(0.5, 0.5, 0, 0, 0), whole_by_end=(0.5, 0.5, 0, -1, 1), f1=(0.35, 0.7, -0.35, -0.6, -0.1)),
    block("plugin-only", "plugin", "dearer", (1.708333, 1.5, 2.75), (6500, 2400, 4100, 2200, 6000), 0,
          calls=(7, 5.5, 1.5, 1, 2), seconds=(9, 35, -26, -35, -17), first_hit=(0.5, 0, 0.5, 0, 1),
          end_hit=(0.5, 0.5, 0, -1, 1), whole_by_end=(0.5, 0, 0.5, 0, 1), f1=(0.35, 0.8, -0.45, -0.5, -0.4))]


def known(count, of):
    return {"known": of, "count": count, "share": count / of}


def in_sessions(calls, sessions):
    return {"calls": calls, "sessions": sessions}


# What of the table of the arms is no plain mean, worked out for both questions together.
ARMS = {
    "whole": dict(units=6000, cents=0.06, calls=1.5, seconds=15, f1=0.6, read=known(2, 2), first_share=0.99,
                  end_share=1, whole_by_end=known(2, 2), first_hit=known(2, 2), end_hit=known(2, 2), first_prompt=7150,
                  cold={"nothing_read": 0, "under_half": 0, "median_read": 1500}),
    "nodes": dict(units=3500, cents=0.035, calls=3, seconds=14, f1=0.45, read=known(2, 2), first_share=0.25,
                  end_share=0.3, whole_by_end=known(0, 2), first_hit=known(1, 2), end_hit=known(2, 2),
                  first_prompt=5500, cold={"nothing_read": 0, "under_half": 0, "median_read": 2500}),
    "builtin": dict(units=2500, cents=0.025, calls=4, seconds=37, f1=0.7, read=known(2, 2), first_share=0.5,
                    end_share=0.75, whole_by_end=known(1, 2), first_hit=known(1, 2), end_hit=known(1, 2),
                    first_prompt=4300, over_8_turns=2, turn_limit=1, denied=in_sessions(1, 1), helper=1,
                    cold={"nothing_read": 0, "under_half": 1, "median_read": 2500}),
    "plugin": dict(units=2400, cents=0.024, calls=5.5, seconds=35, f1=0.8, read=known(1, 2), first_share=0.1,
                   end_share=0.2, whole_by_end=known(0, 2), first_hit=known(0, 2), end_hit=known(1, 2),
                   first_prompt=3530, over_8_turns=1, denied=in_sessions(2, 1), helper=1, cycles=1, early_answer=1,
                   unlisted=[["Grep", 1]], cold={"nothing_read": 1, "under_half": 1, "median_read": 2000}),
    "plugin-only": dict(units=6500, cents=0.065, calls=7, seconds=9, f1=0.35, read=known(2, 2), first_share=0.4,
                        end_share=0.8, whole_by_end=known(1, 2), first_hit=known(1, 2), end_hit=known(1, 2),
                        first_prompt=9300, over_8_turns=1, pointers=in_sessions(3, 1),
                        cold={"nothing_read": 0, "under_half": 0, "median_read": 4000})}
NOTHING = dict(over_8_turns=0, turn_limit=0, denied=in_sessions(0, 0), pointers=in_sessions(0, 0), helper=0, cycles=0,
               early_answer=0, unlisted=[])


def one_arm(arm, i):
    """The table of an arm for one question: the values of its only session."""
    given, write, read = FIRST_CALL[arm][i]
    there = FIRST_SHARE[arm][i]
    at = (arm, i)
    return dict(NOTHING, sessions=1, priced=1, units=COST[arm][i], cents=COST[arm][i] / 1e5, calls=CALLS[arm][i],
                seconds=SECONDS[arm][i], f1=F1[arm][i], read=known(int(there is not None), 1), first_share=there,
                end_share=END_SHARE[arm][i], whole_by_end=known(WHOLE[arm][i], 1), first_hit=known(FIRST_HIT[arm][i], 1),
                end_hit=known(END_HIT[arm][i], 1), first_prompt=given + write + read,
                over_8_turns=int(at in {("builtin", 0), ("builtin", 1), ("plugin", 0), ("plugin-only", 1)}),
                turn_limit=int(at == ("builtin", 1)), helper=int(at in HELPED), cycles=int(at == ("plugin", 0)),
                early_answer=int(at == ("plugin", 0)), unlisted=[["Grep", 1]] if at == ("plugin", 1) else [],
                denied=in_sessions(*{("builtin", 1): (1, 1), ("plugin", 1): (2, 1)}.get(at, (0, 0))),
                pointers=in_sessions(*((3, 1) if at == ("plugin-only", 0) else (0, 0))),
                cold={"nothing_read": int(read == 0), "under_half": 0, "median_read": read})


def one_pair(x, y, i):
    """A comparison on one question: a difference and no interval, so nothing is said."""
    a, b = COST[x][i], COST[y][i]
    out = {"x": x, "y": y, "pairs": 1, "documents": 1, "reading": None, "relative": round(a / b - 1, 6),
           "interval": None, "x_cheaper": int(a < b), "ties": int(a == b),
           "mean": {"x": {"units": a, "cents": a / 1e5}, "y": {"units": b, "cents": b / 1e5}},
           "difference": {"units": a - b, "units_interval": None, "cents": round((a - b) / 1e5, 6),
                          "cents_interval": None}}
    for name, table in (("calls", CALLS), ("seconds", SECONDS), ("first_hit", FIRST_HIT), ("end_hit", END_HIT),
                        ("whole_by_end", WHOLE), ("f1", F1)):
        out[name] = {"pairs": 1, "x": table[x][i], "y": table[y][i],
                     "difference": round(table[x][i] - table[y][i], 6), "interval": None}
    return out


# Wilson intervals of 0, 1 and 2 of 2, and of 0 and 1 of 1, with z = 1.959964: from the printed formula.
OF_TWO = {0: [0, 0.657620], 1: [0.094531, 0.905469], 2: [0.342380, 1]}
OF_ONE = {0: [0, 0.793450], 1: [0.206550, 1]}


def picked(sessions, first, **counts):
    """The block of B: `first` are the first reads by tool, `counts` the sessions that each line counts."""
    out = {"sessions": sessions, "first_read_by_tool": first}
    for name, n in counts.items():
        out[name] = {"count": n, "share": n / sessions, "wilson": (OF_TWO if sessions == 2 else OF_ONE)[n],
                     "interval": None if sessions == 1 else [[0, 0], [0, 1], [1, 1]][n]}
    return out


CHOICE = picked(2, [["excerpt_search", 1]], first_read_through_plugin=1, first_read_any_plugin_tool=1,
                any_plugin_call=2, any_plugin_read=1, tool_search=1, skill=2, no_read=1, no_read_helper=0)
CHOICE_OF = (picked(1, [["excerpt_search", 1]], first_read_through_plugin=1, first_read_any_plugin_tool=1,
                    any_plugin_call=1, any_plugin_read=1, tool_search=1, skill=1, no_read=0, no_read_helper=0),
             picked(1, [], first_read_through_plugin=0, first_read_any_plugin_tool=0, any_plugin_call=1,
                    any_plugin_read=0, tool_search=0, skill=1, no_read=1, no_read_helper=0))


def check(largest, **counts):
    """How an arm's costs came about: the counts that are not 0."""
    return {**dict.fromkeys(("remainder", "usage_short", "no_totals", "unpriced", "over_tier", "model_suffix",
                             "totals_order", "cycle_open", "task_open"), 0),
            "compared": 2, "largest_usd_difference": largest, **counts}


def other_price(x, y, reading, relative, low, high):
    return {"mean": {"x": x, "y": y}, "relative": relative, "interval": [low, high], "reading": reading}


REPRICED = {
    "A": {"x": "plugin", "y": "builtin", "pairs": 2,
          "started_cold": other_price(4700, 5375, "no_difference_shown", -0.125581, -0.627907, 0),
          "hour_writes": other_price(3060, 3100, "no_difference_shown", -0.012903, -0.292308, 0.061224)},
    "C": {"x": "plugin-only", "y": "whole", "pairs": 2,
          "started_cold": other_price(11100, 7725, "dearer", 0.436893, 0.252427, 0.529126),
          "hour_writes": other_price(7100, 6450, "no_difference_shown", 0.100775, -0.093023, 0.197674)},
    "F": {"x": "nodes", "y": "whole", "pairs": 2,
          "started_cold": other_price(6375, 7725, "cheaper", -0.174757, -0.179612, -0.165049),
          "hour_writes": other_price(3650, 6450, "cheaper", -0.434109, -0.534884, -0.383721)}}
EARLIER = block("nodes", "whole", "cheaper", (-0.476190, -0.522727, -0.451220), (3300, 6300, -3000, -3700, -2300), 2,
                calls=(1, 1, 0, 0, 0), seconds=(4, 4, 0, -1, 1), f1=(0.5, 0.5, 0, -0.1, 0.1),
                whole_by_end=(0.5, 1, -0.5, -1, 0))


def brief(arm, i):
    return {"sessions": 1, "units": COST[arm][i], "cents": COST[arm][i] / 1e5, "calls": CALLS[arm][i],
            "f1": F1[arm][i]}


def expected(plan):
    tables = {a: {**NOTHING, "sessions": 2, "priced": 2, **ARMS[a]} for a in ARMS_2}
    return {
        "kind": "installed", "dataset": "qasper", "split": "test", "model": MODEL, "profile": "haiku-5.5",
        "instructions": "neutral", "plan_sha256": plans.plan_hash(plan), "resamples": 1000, "seed": 5,
        "prices": {"usd_per_million_units": 0.1, "input": 1, "write_5m": 1.25, "write_1h": 2, "read": 0.1, "output": 5,
                   "tier": {"threshold": 100000, "factor": 5}},
        "agents": ["claude"], "versions": ["2.1.358"], "plugin_sha256": [PLUGIN_SHA256], "lists_sha256": ["b" * 64],
        "export_sha256": ["f" * 64],
        "counts": {"questions": 2, "planned": 10, "found": 10, "missing": 0, "foreign": 0, "complete_sets": 2,
                   "by_status": {"max_turns": {"builtin": 1}, "ok": {"whole": 2, "nodes": 2, "builtin": 1, "plugin": 2,
                                                                     "plugin-only": 2}},
                   "usable": dict.fromkeys(ARMS_2, 2),
                   "flags": {"whole": {}, "nodes": {"model_suffix": 1}, "builtin": {"cycle_open": 2, "task_open": 1},
                             "plugin": {"task_open": 1}, "plugin-only": {"totals_order": 1}}},
        "cost_check": {"whole": check(0.002, usage_short=1),
                       "nodes": check(0, no_totals=1, model_suffix=1, compared=1),
                       "builtin": check(0, over_tier=1, cycle_open=2, task_open=1),
                       "plugin": check(0, remainder=1, task_open=1), "plugin-only": check(0, totals_order=1)},
        "arms": tables, "arms_complete_sets": tables, "comparisons": NAMED, "other_pairs": OTHERS, "choice": CHOICE,
        "by_stratum": {str(i): {"arms": {a: one_arm(a, i) for a in ARMS_2}, "choice": CHOICE_OF[i],
                                "comparisons": {k: one_pair(c["x"], c["y"], i) for k, c in NAMED.items()}}
                       for i in (0, 1)},
        "sequences": {a: sorted([[" > ".join(TOOLS[a][i]), 1] for i in (0, 1)]) if a != "nodes" else
                      [["mcp__docstore__read_file", 2]] for a in ARMS_2},
        "repriced": REPRICED,
        "split_by_first_read": {"through_plugin": {"plugin": brief("plugin", 0), "builtin": brief("builtin", 0)},
                                "not_through_plugin": {"plugin": brief("plugin", 1), "builtin": brief("builtin", 1)}},
        "agreement": {"whole": {"first_hit": known(2, 2), "end_hit": known(2, 2), "whole_by_end": known(2, 2)},
                      "nodes": {"first_hit": known(1, 1), "end_hit": known(1, 1), "whole_by_end": known(1, 2)}},
        "earlier": {
            "ran_on": DAY, "resamples": 1000, "seed": 5, "all": EARLIER, "export_sha256": ["e" * 64],
            "questions": {"planned": 2, "compared": 2, "not_found": 0, "not_complete": 0},
            "then_and_now": {"whole": {"questions": 2, "then": 6300, "now": 6000, "difference": -300,
                                       "interval": [-400, -200]},
                             "nodes": {"questions": 2, "then": 3300, "now": 3500, "difference": 200,
                                       "interval": [-100, 500]}},
            "change": {"questions": 2, "units": {"then": -3000, "now": -2500, "difference": 500, "interval": [300, 700]},
                       "cents": {"then": -0.03, "now": -0.025, "difference": 0.005, "interval": [0.003, 0.007]},
                       "relative": {"then": -0.476190, "now": -0.416667}}}}


def differences(got, want, at=""):
    """Where two values differ, as a list of (place, got, wanted); numbers may differ in the last kept digit."""
    if isinstance(want, dict) and isinstance(got, dict):
        out = [(f"{at}.{k}", got.get(k, "absent"), want.get(k, "absent")) for k in sorted(set(got) ^ set(want))]
        return out + [d for k in sorted(set(got) & set(want)) for d in differences(got[k], want[k], f"{at}.{k}")]
    if isinstance(want, list) and isinstance(got, list) and len(want) == len(got):
        return [d for i, (a, b) in enumerate(zip(got, want)) for d in differences(a, b, f"{at}[{i}]")]
    number = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (got, want))
    return [] if (abs(got - want) < 1.5e-6 if number else got == want) else [(at, got, want)]


def test_the_whole_of_compare_json(outputs):
    data, _, plan = outputs
    assert differences(data, expected(plan)) == []


def test_the_whole_of_compare_md(outputs):
    _, text, plan = outputs
    want = (Path(__file__).parent / "data" / "compare_small.md").read_text(encoding="utf-8")
    assert text.replace(plans.plan_hash(plan), "PLAN").split("\n") == want.split("\n")
