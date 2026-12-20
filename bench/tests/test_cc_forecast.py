"""Parameters, predicted costs and the predictions' manifest (excerptbench.cc.forecast, `cc params`, `cc predict`)."""
from __future__ import annotations

import hashlib
import json
import re
from fractions import Fraction
from pathlib import Path

import pytest

from test_cc_support import MODEL

from excerptbench.cc import analyse, cli, forecast, study
from excerptbench.cc import plan as plans
from excerptbench.cc.forecast import ExportError, ParamsError, PredictionsError
from excerptbench.files import InputError
from excerptbench.live import tools as live_tools

TABLE = {
    "train": {"qA": {"doc_id": "doc-a", "file_tokens": 1000, "nodes_tokens": 300, "hit": True, "strict": True},
              "qB": {"doc_id": "doc-b", "file_tokens": 2000, "nodes_tokens": 500, "hit": False, "strict": False},
              "qC": {"doc_id": "doc-c", "file_tokens": 1500, "nodes_tokens": 400, "hit": True, "strict": False},
              "qD": {"doc_id": "doc-d", "file_tokens": 800, "nodes_tokens": 200, "hit": False, "strict": False}},
    "test": {"qX": {"doc_id": "doc-x", "file_tokens": 1000, "nodes_tokens": 300, "hit": True, "strict": True},
             "qY": {"doc_id": "doc-y", "file_tokens": 2000, "nodes_tokens": 500, "hit": False, "strict": False},
             "qZ": {"doc_id": "doc-z", "file_tokens": 100000, "nodes_tokens": 300, "hit": True, "strict": True}},
}


def make_plan(kind, split, qids, strata=None, **extra):
    """A plan of both arms of each question (whole first), with the table's documents and sizes."""
    sessions = []
    for i, qid in enumerate(qids):
        for arm in ("whole", "nodes"):
            sessions.append({"n": len(sessions), "qid": qid, "doc_id": TABLE[split][qid]["doc_id"], "arm": arm,
                             "stratum": (strata or [0] * len(qids))[i],
                             "file_tokens": TABLE[split][qid]["file_tokens"]})
    plan = dict({"protocol": "cc-1", "kind": kind, "seed": 1, "dataset": "qasper", "split": split, "model": MODEL,
                 "thresholds": [0, 0], "sessions": sessions}, **extra)
    plans.validate(plan)
    return plan


def record(qid, arm, status="ok", calls=(), tools=(), tool_tokens=(), **kw):
    """An export record with the keys `cc export` writes."""
    out = {"n": 0, "agent": "claude", "qid": qid, "arm": arm, "stratum": 0, "status": status, "flags": [],
           "calls": [list(c) for c in calls], "identity": [True] * max(len(calls) - 1, 0), "tools": list(tools),
           "first_read": None, "fallback": None, "tool_tokens": list(tool_tokens), "f1_final": None,
           "f1_full": None, "has_final": True, "num_turns": 2, "total_cost_usd": 0.01, "usd": 0.001, "wall_s": 1.0,
           "units": 1.0, "side": 0, "whole_by_end": None, "reads": len(tools)}
    out.update(kw)
    return out


def write_export(path: Path, records) -> Path:
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return path


def table_file(path: Path, table=TABLE) -> Path:
    """The table as a reduced offline file."""
    rows = []
    for split, by_qid in table.items():
        for qid, t in by_qid.items():
            for reader, tokens, hit in (("whole", t["file_tokens"], True), ("bm25-nodes@4", t["nodes_tokens"],
                                                                             t["hit"])):
                rows.append({"split": split, "qid": qid, "doc_id": t["doc_id"], "reader": reader,
                             "file_tokens": t["file_tokens"], "tokens": tokens, "hit": hit,
                             "strict": t["strict"] if reader != "whole" else True, "any": hit,
                             "coverage": 1.0 if hit else 0.0})
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def call(capsys, *argv):
    code = cli.main([str(a) for a in argv])
    out, err = capsys.readouterr()
    return code, out, err


# ---------------------------------------------------------------- numbers

def test_half_up():
    assert forecast.half_up(Fraction(5, 2)) == 3 and forecast.half_up(Fraction(7, 2)) == 4
    assert forecast.half_up(Fraction(-5, 2)) == -2  # a tie goes towards plus infinity
    assert forecast.half_up(Fraction(3104335, 1000), 2) == Fraction(310434, 100)
    assert forecast.half_up(Fraction(1, 3), 6) == Fraction(333333, 10 ** 6)
    assert forecast.decimals(Fraction(2, 3), 6) == 0.666667 and forecast.decimals(Fraction(1, 8), 2) == 0.13
    assert forecast.share(0, 0) == 0 and forecast.share(1, 3) == Fraction(1, 3)


# ---------------------------------------------------------------- parameters

def calibration_records():
    """Records of a calibration plan of qA..qD (see the hand computation in test_parameters_by_hand)."""
    return [
        record("qA", "whole", calls=[(2, 690, 0, 3268, 100), (2, 1130, 0, 3958, 40)], tools=["read_file"],
               tool_tokens=[1030]),
        record("qB", "whole", calls=[(2, 600, 100, 3268, 90), (2, 2150, 0, 3968, 50), (2, 80, 0, 6118, 30)],
               tools=["read_file", "read_more"], tool_tokens=[2040, 15]),
        record("qC", "whole", "no_final_line", calls=[(3, 680, 0, 3268, 110), (2, 1000, 660, 3948, 60)],
               tools=["read_file"], tool_tokens=[1520]),
        record("qA", "nodes", calls=[(2, 690, 0, 3268, 100), (2, 450, 0, 3958, 40)], tools=["read_file"],
               tool_tokens=[340]),
        record("qB", "nodes", "max_turns",
               calls=[(2, 695, 0, 3268, 95), (2, 650, 0, 3963, 70), (2, 1600, 0, 4613, 45)],
               tools=["read_file", "read_file"], tool_tokens=[545, 1520]),
        record("qC", "nodes", "error", calls=[(2, 690, 0, 3268, 100)]),
        record("qD", "whole", calls=[(2, 690, 0, 3268, 50)]),  # usable, without a read
        record("qQ", "whole", calls=[(2, 690, 0, 3268, 50)]),  # not in the plan
    ]


def by_key(records):
    return {(r["qid"], r["arm"]): r for r in records}


def test_parameters_by_hand():
    plan = make_plan("calibration", "train", ["qA", "qB", "qC", "qD"])
    out = forecast.parameters(by_key(calibration_records()), plan, TABLE)
    # used: the whole sessions of qA, qB, qC and the nodes sessions of qA, qB (qC nodes is an error, qD whole
    # has no read, qD nodes has no record, qQ is not in the plan)
    assert out["input"] == 2.0  # call 1 input 2, 2, 3, 2, 2
    assert out["prefix_read"] == 3268.0
    assert out["call1_write"] == 690.0  # 690, 600 + 100, 680, 690, 695
    assert out["out_call"] == 95.0  # 100; 90, 50; 110; 100; 95, 70: the 4th of 7 sorted
    assert out["out_answer"] == 40.0  # 40, 30, 60, 40, 45
    # (1130 - 100) / 1030 = 1, (2150 - 90) / 2040 = 1.0098, (1000 + 660 - 110) / 1520 = 1.0197,
    # (450 - 100) / 340 = 1.0294, (650 - 95) / 545 = 111 / 109 = 1.01834862...: the median, half up
    assert out["ratio"] == 1.018349
    assert out["header_whole"] == 30.0  # 1030 - 1000, 2040 - 2000, 1520 - 1500
    assert out["header_nodes"] == 42.5  # 340 - 300, 545 - 500
    assert out["p_more_whole"] == 0.333333  # qB of qA, qB, qC
    assert out["p_back_hit"] == 0.0  # qA (offline hit) read once
    assert out["p_back_miss"] == 1.0  # qB (offline miss) read twice
    assert (out["sessions"], out["whole"], out["nodes"], out["offline_hit"], out["offline_miss"]) == (5, 3, 2, 1, 1)
    assert (out["no_read"], out["foreign"], out["missing"]) == (1, 1, 1)
    assert out["statuses"] == {"max_turns": 1, "no_final_line": 1, "ok": 4}
    assert out["unusable"] == {"error": {"nodes": 1}}
    assert out["second_tool"] == {"whole": {"read_file": 0, "read_more": 1}, "nodes": {"read_file": 1, "read_more": 0}}
    assert (out["model"], out["profile"], out["instructions"]) == (MODEL, "haiku-5.5", "neutral")
    assert set(out) == set(forecast.PARAMS) | {"model", "profile", "instructions", "sessions", "whole", "nodes",
                                               "offline_hit", "offline_miss", "no_read", "statuses", "unusable",
                                               "foreign", "missing", "second_tool"}


def test_parameters_record_the_plans_instructions():
    records = by_key(calibration_records())
    urged = make_plan("exploratory", "train", ["qA", "qB", "qC", "qD"], instructions="urged")
    assert forecast.parameters(records, urged, TABLE)["instructions"] == "urged"
    trial = make_plan("trial", "train", ["qA", "qB", "qC", "qD"])
    assert forecast.parameters(records, trial, TABLE)["instructions"] == "neutral"


def test_parameters_refusals():
    records = by_key(calibration_records())
    for kind, split, words in (("main", "test", "kinds"), ("smoke", "train", "kinds")):
        plan = make_plan(kind, split, ["qX"] if split == "test" else ["qA"])
        with pytest.raises(ParamsError, match=words):
            forecast.parameters(records, plan, TABLE)
    relabelled = dict(make_plan("main", "test", ["qX"]), kind="calibration")  # plan.validate refuses it too
    with pytest.raises(ParamsError, match="split train"):
        forecast.parameters(records, relabelled, TABLE)
    few = {k: v for k, v in records.items() if k != ("qB", "nodes")}
    with pytest.raises(ParamsError, match="the arm nodes has 1 usable sessions with a read"):
        forecast.parameters(few, make_plan("calibration", "train", ["qA", "qB", "qC", "qD"]), TABLE)
    table = {"train": {k: v for k, v in TABLE["train"].items() if k != "qD"}}
    with pytest.raises(ParamsError, match="question qD of the plan is not in the offline table's train"):
        forecast.parameters(records, make_plan("calibration", "train", ["qA", "qB", "qC", "qD"]), table)
    moved = {"train": dict(TABLE["train"], qA=dict(TABLE["train"]["qA"], doc_id="doc-q"))}
    with pytest.raises(ParamsError, match="the plan's document is doc-a, the offline table's doc-q"):
        forecast.parameters(records, make_plan("calibration", "train", ["qA", "qB", "qC", "qD"]), moved)
    empty = {k: dict(v, tool_tokens=[0] + v["tool_tokens"][1:]) if v["tool_tokens"] else v
             for k, v in records.items()}
    with pytest.raises(ParamsError, match="ratio"):
        forecast.parameters(empty, make_plan("calibration", "train", ["qA", "qB", "qC", "qD"]), TABLE)


def test_read_exports(tmp_path):
    records = calibration_records()
    a = write_export(tmp_path / "a.jsonl", records[:4])
    b = write_export(tmp_path / "b.jsonl", records[3:])  # qA nodes in both files, the same
    merged, shas = forecast.read_exports([a, b])
    assert merged == by_key(records)
    assert shas == [hashlib.sha256(a.read_bytes()).hexdigest(), hashlib.sha256(b.read_bytes()).hexdigest()]
    c = write_export(tmp_path / "c.jsonl", [dict(records[3], units=2.0)])
    with pytest.raises(ExportError, match=f"question qA arm nodes has two different records \\({a} line 4 and {c} "
                                          f"line 1\\)"):
        forecast.read_exports([a, c])
    stand_in = write_export(tmp_path / "s.jsonl", [dict(records[0], agent="stand-in")])
    with pytest.raises(ExportError, match="the agent 'stand-in'"):
        forecast.read_exports([stand_in])
    assert forecast.read_exports([stand_in], allow_stand_in=True)[0][("qA", "whole")]["agent"] == "stand-in"
    for text, words in (("{bad\n", "line 1: not valid JSON"), ("[]\n", "line 1: expected a JSON object"),
                        (json.dumps(dict(records[0], arm="grep")) + "\n", "arm must be one of"),
                        (json.dumps(dict(records[0], calls=[[1, 2, 3]])) + "\n", "calls must be"),
                        (json.dumps(dict(records[0], calls=[[1, 2, 3, 4, -5]])) + "\n", "calls must be"),
                        (json.dumps(dict(records[0], qid="")) + "\n", "qid must be"),
                        (json.dumps(dict(records[0], tools=None)) + "\n", "tools must be a list")):
        bad = tmp_path / "bad.jsonl"
        bad.write_text("\n" + text, encoding="utf-8")
        with pytest.raises(ExportError, match=words.replace("line 1", "line 2")) as e:
            forecast.read_exports([bad])
        assert str(bad) in str(e.value)
    with pytest.raises(ExportError, match="cannot read"):
        forecast.read_exports([tmp_path / "missing.jsonl"])


SHA = "ab" * 32


def bad_records():
    """(a change to a good record, words of the error) for every refusal of an export record's values."""
    for key in ("units", "usd", "wall_s"):
        for value in (-1, -0.5, True, "1", [1], 1e15, 2e300):
            yield {key: value}, f"{key} must be null or a finite number not below 0"
    for value in (True, "0.01", 1e15, -1e16):
        yield {"total_cost_usd": value}, "total_cost_usd must be null or a finite number"
    for key in ("f1_final", "f1_full"):
        for value in (-0.01, 1.5, True, False, "0.5", 3):
            yield {key: value}, f"{key} must be null or a number from 0 to 1"
    for key in ("has_final", "fallback", "whole_by_end"):
        for value in (0, 1, "true", [], 0.0):
            yield {key: value}, f"{key} must be null, true or false"
    for key in ("reads", "n", "num_turns", "side"):
        for value in (-1, 1.0, True, "2"):
            yield {key: value}, f"{key} must be null or a count"
    for value in (1.0, True, "0", [0]):
        yield {"stratum": value}, "stratum must be null or an integer"
    for value in (None, "ok", [1], [None]):
        yield {"flags": value}, "flags must be a list of strings"
    for value in ([], "whole", True):
        yield {"first_read": value}, "first_read must be null or an object"
    for key in ("whole", "hit", "strict", "any"):
        for value in (0, 1, "false"):
            yield {"first_read": {key: value}}, f"first_read.{key} must be null, true or false"
    for value in (1.5, -0.1, True, "1"):
        yield {"first_read": {"whole": False, "coverage": value}}, "first_read.coverage must be null or a number"
    yield {"tools": ["read_file", 7]}, "every entry of tools must be null or a string"
    yield {"tool_tokens": [3, -1]}, "every entry of tool_tokens must be null or a count"
    yield {"tool_tokens": [True]}, "every entry of tool_tokens must be null or a count"
    yield {"tool_tokens": [1.5]}, "every entry of tool_tokens must be null or a count"
    yield {"identity": [True, 1]}, "every entry of identity must be null or a boolean"
    for value in ("AB" * 32, "ab" * 31, "ab" * 33, "g" * 64, 7, True):
        yield {"manifest_sha256": value}, "manifest_sha256 must be null or 64 lowercase hexadecimal digits"


def test_export_records_that_are_valid():
    good = calibration_records()[0]
    assert forecast._export_problem(good) is None
    for change in ({"units": 0, "usd": 0.0, "wall_s": 999999999999999}, {"total_cost_usd": -0.5},
                   {"f1_final": 0, "f1_full": 1}, {"f1_final": 1.0, "has_final": False},
                   {"stratum": None}, {"stratum": 7}, {"n": None, "reads": 0, "num_turns": None, "side": None},
                   {"first_read": None}, {"first_read": {}},
                   {"first_read": {"whole": None, "hit": None, "strict": None, "any": None, "coverage": None}},
                   {"first_read": {"whole": True, "hit": False, "strict": False, "any": True, "coverage": 0.25}},
                   {"tools": [None, "read_more"], "tool_tokens": [None, 0], "identity": [None, False]},
                   {"flags": []}, {"manifest_sha256": None}, {"manifest_sha256": SHA}):
        assert forecast._export_problem(dict(good, **change)) is None, change
    older = {k: v for k, v in good.items() if k not in ("units", "side", "whole_by_end", "reads", "flags", "first_read")}
    assert forecast._export_problem(older) is None  # an export written before these keys existed


@pytest.mark.parametrize("change, words", list(bad_records()))
def test_each_refusal_of_an_export_record(tmp_path, change, words):
    good = calibration_records()[0]
    bad = write_export(tmp_path / "bad.jsonl", [good, dict(good, qid="qB", **change)])
    with pytest.raises(ExportError, match=f"{re.escape(str(bad))}: line 2: {re.escape(words)}"):
        forecast.read_exports([bad])


def export_text_cases():
    """(text replaced in a written export line, its replacement, words of the error)."""
    yield '"units": 1.0', '"units": NaN', "NaN is not a number"
    yield '"units": 1.0', '"units": Infinity', "Infinity is not a number"
    yield '"wall_s": 1.0', '"wall_s": -Infinity', "-Infinity is not a number"
    yield '"f1_final": null', '"f1_final": ' + "1" * 300, "an integer of 300 digits"
    yield '"units": 1.0', '"units": ' + "9" * 400, "an integer of 400 digits"
    yield '"units": 1.0', '"units": 1e999', "1e999 is not a finite number"
    yield '"n": 0', '"n": 1234567890123456', "an integer of 16 digits"
    yield '"units": 1.0', '"units": 1.0, "units": 2.0', "the key 'units' occurs twice in one object"
    yield '"calls": [[2, 690', '"calls": [[' + "7" * 100 + ', 690', "an integer of 100 digits"


@pytest.mark.parametrize("old, new, words", list(export_text_cases()))
def test_the_commands_read_exports_strictly(tmp_path, capsys, old, new, words):
    plan = make_plan("calibration", "train", ["qA", "qB", "qC", "qD"])
    plan_path = tmp_path / "calibration.plan"
    plan_path.write_text(plans.dumps(plan), encoding="utf-8")
    offline = table_file(tmp_path / "offline.jsonl")
    export = write_export(tmp_path / "cal.jsonl", calibration_records())
    text = export.read_text(encoding="utf-8")
    assert text.count(old) >= 1
    export.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(ExportError, match=f"line 1: not valid JSON \\(.*{re.escape(words)}"):
        forecast.read_exports([export])
    for argv in (["params", "--export", export, "--plan", plan_path, "--offline", offline, "--out",
                  tmp_path / "params.json"],
                 ["analyse", "--export", export, export, "--plan", plan_path, "--predictions", tmp_path / "pred",
                  "--out", tmp_path / "analysis"]):
        code, printed, err = call(capsys, *argv)
        assert code == 2 and printed == "" and err.count("\n") == 1 and words in err, err
    assert sorted(p.name for p in tmp_path.iterdir()) == ["cal.jsonl", "calibration.plan", "offline.jsonl"]


def test_the_commands_refuse_an_export_record_with_a_bad_value(tmp_path, capsys):
    plan = make_plan("calibration", "train", ["qA", "qB", "qC", "qD"])
    plan_path = tmp_path / "calibration.plan"
    plan_path.write_text(plans.dumps(plan), encoding="utf-8")
    offline = table_file(tmp_path / "offline.jsonl")
    for change, words in (({"f1_final": 1.5}, "f1_final must be null or a number from 0 to 1"),
                          ({"units": 2e300}, "units must be null or a finite number not below 0"),
                          ({"first_read": {"whole": "no"}}, "first_read.whole must be null, true or false"),
                          ({"manifest_sha256": "x"}, "manifest_sha256 must be null or 64 lowercase")):
        records = calibration_records()
        records[2] = dict(records[2], **change)
        export = write_export(tmp_path / "cal.jsonl", records)
        code, printed, err = call(capsys, "params", "--export", export, "--plan", plan_path, "--offline", offline,
                                  "--out", tmp_path / "params.json")
        assert code == 2 and printed == "" and err.count("\n") == 1 and f"line 3: {words}" in err, err
        assert not (tmp_path / "params.json").exists()


# ---------------------------------------------------------------- rules pinned by hand

def test_a_record_with_one_call_has_no_read():
    one = record("qD", "whole", calls=[(2, 690, 0, 3268, 50)], tools=["read_file"], tool_tokens=[800])
    assert forecast.has_read(one) is False  # a first tool result, but a single call
    assert forecast.has_read(dict(one, calls=one["calls"] * 2)) is True
    assert forecast.has_read(dict(one, calls=one["calls"] * 2, tool_tokens=[None])) is False
    assert forecast.has_read(dict(one, calls=one["calls"] * 2, tool_tokens=[])) is False
    records = by_key(calibration_records())
    records[("qD", "whole")] = one
    plan = make_plan("calibration", "train", ["qA", "qB", "qC", "qD"])
    assert forecast.parameters(records, plan, TABLE) == forecast.parameters(by_key(calibration_records()), plan,
                                                                            TABLE)


def test_offline_misses_are_hit_false_not_strict_false(tmp_path):
    # qC: the offline hit is true and strict is false; its nodes session reads twice
    records = by_key(calibration_records())
    records[("qC", "nodes")] = record("qC", "nodes", calls=[(2, 690, 0, 3268, 100), (2, 450, 0, 3958, 40),
                                                            (2, 1100, 0, 4408, 40)],
                                      tools=["read_file", "read_more"], tool_tokens=[440, 1100])
    assert (TABLE["train"]["qC"]["hit"], TABLE["train"]["qC"]["strict"]) == (True, False)
    out = forecast.parameters(records, make_plan("calibration", "train", ["qA", "qB", "qC", "qD"]), TABLE)
    assert (out["offline_hit"], out["offline_miss"]) == (2, 1)  # hits qA and qC, miss qB
    assert (out["p_back_hit"], out["p_back_miss"]) == (0.5, 1.0)
    # prediction M of an offline hit is nodes0, whatever strict says
    params = forecast.load_params(params_file(tmp_path / "params.json"))[0]
    line = forecast.predict(make_plan("trial", "train", ["qC"]), TABLE, params)[0]
    c = forecast.costs(params, 1500, 400, MODEL)
    assert line["M"]["nodes"] == forecast.decimals(c["nodes0"], 2) != forecast.decimals(c["nodes1"], 2)
    assert line["C"]["nodes"] == forecast.decimals(Fraction(9, 10) * c["nodes0"] + Fraction(1, 10) * c["nodes1"], 2)


def test_one_hour_writes_count_in_call1_write():
    rows = [record(q, arm, calls=[(2, 100, 600, 3268, 100), (2, 1130, 0, 3968, 40)], tools=["read_file"],
                   tool_tokens=[1030]) for q in ("qA", "qB") for arm in ("whole", "nodes")]
    out = forecast.parameters(by_key(rows), make_plan("calibration", "train", ["qA", "qB"]), TABLE)
    assert out["call1_write"] == 700.0  # 100 five-minute and 600 one-hour writes
    assert out["ratio"] == 1.0  # (1130 - 100) / 1030


def test_one_hour_writes_are_priced_as_one_hour_writes():
    # haiku-5.5: 1.25 units per five-minute write, 2 per one-hour write, 0.1 per read, 5 per output
    assert forecast.session_units([[0, 0, 100, 0, 0]], MODEL) == 200
    assert forecast.session_units([[0, 100, 0, 0, 0]], MODEL) == 125
    calls = [[2, 100, 600, 3268, 100], [2, 1130, 0, 3968, 40]]
    assert forecast.session_units(calls, MODEL) == \
        (2 + 125 + 1200 + Fraction("326.8") + 500) + (2 + Fraction("1412.5") + Fraction("396.8") + 200)
    assert analyse.measured({"calls": [[0, 0, 100, 0, 0]]}, MODEL) == (200.0, True)


def test_a_tie_is_not_cheaper_in_the_manifest(tmp_path):
    # question qT: the file and the nodes' first read have the same size, both headers 15 (the tokens of
    # NOTHING_LEFT), and p_more_whole = p_back_hit: both predictions cost the same in both arms
    table = {"train": {"qT": {"doc_id": "doc-t", "file_tokens": 500, "nodes_tokens": 500, "hit": True,
                              "strict": True}}}
    plan = {"protocol": "cc-1", "kind": "trial", "seed": 1, "dataset": "qasper", "split": "train", "model": MODEL,
            "thresholds": [0, 0], "sessions": [{"n": 0, "qid": "qT", "doc_id": "doc-t", "arm": "whole", "stratum": 0,
                                                 "file_tokens": 500},
                                                {"n": 1, "qid": "qT", "doc_id": "doc-t", "arm": "nodes", "stratum": 0,
                                                 "file_tokens": 500}]}
    params = forecast.load_params(params_file(tmp_path / "p.json", dict(PARAMS, header_whole=15.0, header_nodes=15.0,
                                                                         p_more_whole=0.25, p_back_hit=0.25)))
    assert live_tools.result_tokens(live_tools.NOTHING_LEFT) == 15
    manifest, _ = forecast.write_predictions(plan, table, "0" * 64, params[0], params[1], tmp_path / "pred")
    line = json.loads((tmp_path / "pred" / "predictions.jsonl").read_text(encoding="ascii"))
    assert line["M"]["whole"] == line["M"]["nodes"] and line["C"]["whole"] == line["C"]["nodes"]
    assert manifest["nodes_cheaper"] == {"M": 0, "C": 0}


def test_usable_follows_the_runners_final_statuses():
    assert [s for s in ("ok", "no_final_line", "max_turns", "budget", "error", "timeout", "guard", "interrupted",
                        "record_error") if forecast.usable({"status": s})] == \
        ["ok", "no_final_line", "max_turns", "budget"]
    assert forecast.FINAL is __import__("excerptbench.cc.runner", fromlist=["FINAL"]).FINAL


# ---------------------------------------------------------------- predictions

PARAMS = {"model": MODEL, "profile": "haiku-5.5", "instructions": "neutral", "input": 2.0, "prefix_read": 3268.0,
          "call1_write": 690.0, "out_call": 100.0, "out_answer": 40.0, "ratio": 1.13, "header_whole": 15.0,
          "header_nodes": 39.0, "p_more_whole": 0.25, "p_back_hit": 0.1, "p_back_miss": 0.6}


def params_file(path: Path, params=None) -> Path:
    path.write_text(json.dumps(params or PARAMS, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def params(tmp_path):
    return forecast.load_params(params_file(tmp_path / "params.json"))[0]


def test_load_params_reads_decimals_exactly(tmp_path, params):
    assert params["ratio"] == Fraction(113, 100) and params["p_back_hit"] == Fraction(1, 10)
    path = params_file(tmp_path / "p.json")
    assert forecast.load_params(path)[1] == hashlib.sha256(path.read_bytes()).hexdigest()
    for change, words in (({"ratio": "1.13"}, "ratio must be a number"), ({"input": True}, "input must be"),
                          ({"out_call": -1.0}, "out_call must not be below 0"),
                          ({"p_back_miss": 1.5}, "p_back_miss must be at most 1"),
                          ({"model": None}, "model must be a string"),
                          ({"instructions": "loud"}, "instructions must be one of \\['neutral', 'urged'\\]")):
        with pytest.raises(ParamsError, match=words):
            forecast.load_params(params_file(tmp_path / "bad.json", dict(PARAMS, **change)))
    (tmp_path / "nan.json").write_text('{"ratio": NaN}', encoding="utf-8")
    with pytest.raises(ParamsError, match="not a parameters file"):
        forecast.load_params(tmp_path / "nan.json")
    (tmp_path / "list.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ParamsError, match="expected a JSON object"):
        forecast.load_params(tmp_path / "list.json")
    missing = {k: v for k, v in PARAMS.items() if k != "header_nodes"}
    with pytest.raises(ParamsError, match="header_nodes must be a number"):
        forecast.load_params(params_file(tmp_path / "missing.json", missing))


def params_text_cases():
    """(text replaced in the parameters file, its replacement, words of the error)."""
    yield '"ratio": 1.13', '"ratio": NaN', "not a parameters file (NaN is not a number)"
    yield '"ratio": 1.13', '"ratio": Infinity', "not a parameters file (Infinity is not a number)"
    yield '"ratio": 1.13', '"ratio": 1e999', "not a parameters file (1e999 is not a finite number)"
    yield '"ratio": 1.13', '"ratio": -1e999', "not a parameters file (-1e999 is not a finite number)"
    yield '"input": 2.0', '"input": 1234567890123456', "not a parameters file (an integer of 16 digits"
    yield '"input": 2.0', '"input": ' + "9" * 400, "not a parameters file (an integer of 400 digits"
    yield '"input": 2.0', '"input": 2.0, "input": 3.0', "not a parameters file (the key 'input' occurs twice"
    yield '"ratio": 1.13', '"ratio": 1e300', "ratio must be below 1000000000000000 in magnitude"
    yield '"header_nodes": 39.0', '"header_nodes": -1e15', "header_nodes must be below"
    yield '"out_call": 100.0', '"out_call": 999999999999999', None  # 15 digits: read, and not below 0


@pytest.mark.parametrize("old, new, words", list(params_text_cases()))
def test_a_parameters_file_is_read_strictly(tmp_path, capsys, old, new, words):
    plan, plan_path, offline, params_path = write_predictions(tmp_path)
    text = params_path.read_text(encoding="utf-8")
    assert text.count(old) == 1
    params_path.write_text(text.replace(old, new), encoding="utf-8")
    argv = ["predict", "--plan", plan_path, "--offline", offline, "--params", params_path, "--out", tmp_path / "out"]
    if words is None:
        assert forecast.load_params(params_path)[0]["out_call"] == 999999999999999
        return
    with pytest.raises(ParamsError, match=re.escape(f"{params_path}: {words}")):
        forecast.load_params(params_path)
    code, printed, err = call(capsys, *argv)
    assert code == 2 and printed == "" and err.count("\n") == 1 and words in err and not (tmp_path / "out").exists()


def test_predicted_calls_by_hand(params):
    # i = 2, r0 = 3268, w1 = 690, oc = 100, oa = 40, E(x) = 1.13 x
    # one result T1 = 1015: call 2 writes oc + E(T1) = 100 + 1146.95 = 1246.95 -> 1247 and reads r0 + w1 = 3958
    assert forecast.predicted_calls(params, [1015]) == [[2, 690, 0, 3268, 100], [2, 1247, 0, 3958, 40]]
    # two results T1 = 1015, T2 = 15: call 3 writes 100 + 16.95 = 116.95 -> 117 and reads
    # 3958 + 1246.95 = 5204.95 -> 5205
    assert forecast.predicted_calls(params, [1015, 15]) == \
        [[2, 690, 0, 3268, 100], [2, 1247, 0, 3958, 100], [2, 117, 0, 5205, 40]]
    assert forecast.predicted_calls(dict(params, ratio=Fraction(1, 2)), [3]) == \
        [[2, 690, 0, 3268, 100], [2, 102, 0, 3958, 40]]  # 100 + 1.5 = 101.5 -> 102, half up
    with pytest.raises(PredictionsError, match="negative"):
        forecast.predicted_calls(dict(params, ratio=Fraction(-1)), [1015])


def test_one_prediction_priced_by_hand(params):
    assert live_tools.result_tokens(live_tools.NOTHING_LEFT) == 15  # [ nothing left : the whole file has been
    # delivered ]: 3 marks, and words of 7, 4, 3, 5, 4, 3, 4, 9 letters at one token per 4 letters or part: 12
    # haiku-5.5: units = input + 1.25 write + 0.1 read + 5 output, times 5 above 100000 prompt tokens.
    # call 1 [2, 690, 0, 3268, 100]: 2 + 862.5 + 326.8 + 500 = 1691.3
    # question qX: F = 1000, S = 300, offline hit
    # whole0, T1 = 1015: call 2 [2, 1247, 0, 3958, 40]: 2 + 1558.75 + 395.8 + 200 = 2156.55; 3847.85
    # whole1, T2 = 15: call 2 [2, 1247, 0, 3958, 100]: 2456.55; call 3 [2, 117, 0, 5205, 40]:
    #   2 + 146.25 + 520.5 + 200 = 868.75; 1691.3 + 2456.55 + 868.75 = 5016.6
    # nodes0, T1 = 339: call 2 [2, 483, 0, 3958, 40]: 2 + 603.75 + 395.8 + 200 = 1201.55; 2892.85
    # nodes1, T2 = 700 + 39 = 739: call 2 [2, 483, 0, 3958, 100]: 1501.55; call 3 [2, 935, 0, 4441, 40]
    #   (100 + 835.07 and 3958 + 483.07): 2 + 1168.75 + 444.1 + 200 = 1814.85; 5007.7
    c = forecast.costs(params, 1000, 300, MODEL)
    assert c == {"whole0": Fraction("3847.85"), "whole1": Fraction("5016.6"), "nodes0": Fraction("2892.85"),
                 "nodes1": Fraction("5007.7")}
    p = forecast.predictions_of(c, True, params)
    assert p["M"] == {"whole": Fraction("3847.85"), "nodes": Fraction("2892.85")}
    # C: whole 0.75 * 3847.85 + 0.25 * 5016.6 = 41400375 / 10^4; nodes 0.9 * 2892.85 + 0.1 * 5007.7 = 3104.335
    assert p["C"] == {"whole": Fraction(41400375, 10 ** 4), "nodes": Fraction("3104.335")}
    # question qY: F = 2000, S = 500, offline miss: M nodes is nodes1, C uses p_back_miss = 0.6
    c = forecast.costs(params, 2000, 500, MODEL)
    assert c == {"whole0": Fraction("5260.35"), "whole1": Fraction("6542.1"), "nodes0": Fraction("3175.35"),
                 "nodes1": Fraction("6442.8")}
    p = forecast.predictions_of(c, False, params)
    assert p["M"] == {"whole": Fraction("5260.35"), "nodes": Fraction("6442.8")}
    # C: whole 0.75 * 5260.35 + 0.25 * 6542.1 = 55807875 / 10^4; nodes 0.4 * 3175.35 + 0.6 * 6442.8 = 5135.82
    assert p["C"] == {"whole": Fraction(55807875, 10 ** 4), "nodes": Fraction("5135.82")}


def test_the_long_prompt_tier(params):
    # F = 100000: call 2 writes 100 + 1.13 * 100015 = 113116.95 -> 113117; its prompt 2 + 113117 + 3958 = 117077
    # is over 100000, so every price is 5 times: 5 * (2 + 141396.25 + 395.8 + 200) = 709970.25
    assert forecast.costs(params, 100000, 300, MODEL)["whole0"] == Fraction("1691.3") + Fraction("709970.25")


def write_predictions(tmp_path, params_path=None, plan=None):
    plan = plan or make_plan("main", "test", ["qX", "qY"], strata=[0, 2])
    plan_path = tmp_path / "main.plan"
    plan_path.write_text(plans.dumps(plan), encoding="utf-8")
    offline = table_file(tmp_path / "offline.jsonl")
    params_path = params_path or params_file(tmp_path / "params.json")
    return plan, plan_path, offline, params_path


LINES = ('{"C":{"nodes":3104.34,"whole":4140.04},"M":{"nodes":2892.85,"whole":3847.85},"file_tokens":1000,'
         '"hit":true,"nodes_tokens":300,"qid":"qX","stratum":0,"strict":true}\n'
         '{"C":{"nodes":5135.82,"whole":5580.79},"M":{"nodes":6442.8,"whole":5260.35},"file_tokens":2000,'
         '"hit":false,"nodes_tokens":500,"qid":"qY","stratum":2,"strict":false}\n')


def test_predict_command(tmp_path, capsys):
    plan, plan_path, offline, params_path = write_predictions(tmp_path)
    out = tmp_path / "pred"
    code, printed, err = call(capsys, "predict", "--plan", plan_path, "--offline", offline, "--params", params_path,
                              "--out", out)
    assert (code, err) == (0, ""), err
    assert (out / "predictions.jsonl").read_text(encoding="ascii") == LINES  # 3104.335 and 55807875 / 10^4 round up
    manifest = json.loads((out / "manifest.json").read_text(encoding="ascii"))
    assert manifest == {"protocol": "cc-1", "kind": "predictions", "plan_sha256": plans.plan_hash(plan),
                        "offline_sha256": hashlib.sha256(offline.read_bytes()).hexdigest(),
                        "params_sha256": hashlib.sha256(params_path.read_bytes()).hexdigest(),
                        "predictions_sha256": hashlib.sha256(LINES.encode("ascii")).hexdigest(), "questions": 2,
                        "model": MODEL, "profile": "haiku-5.5", "instructions": "neutral",
                        "params_instructions": "neutral", "nodes_cheaper": {"M": 1, "C": 2}}
    manifest_sha = hashlib.sha256((out / "manifest.json").read_bytes()).hexdigest()
    assert printed == (f"{out}: 2 questions, nodes predicted cheaper M 1, C 2; predictions sha256 "
                       f"{manifest['predictions_sha256']}, manifest sha256 {manifest_sha}\n")
    assert forecast.verify_predictions(plan, out)[0] == manifest_sha
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    code, printed, err = call(capsys, "predict", "--plan", plan_path, "--offline", offline, "--params", params_path,
                              "--out", out)
    assert code == 2 and "exists" in err and printed == ""
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before


def test_predict_refuses_when_either_file_exists(tmp_path, capsys):
    plan, plan_path, offline, params_path = write_predictions(tmp_path)
    for name in ("predictions.jsonl", "manifest.json"):
        out = tmp_path / name.split(".")[0]
        out.mkdir()
        (out / name).write_text("keep\n", encoding="utf-8")
        code, printed, err = call(capsys, "predict", "--plan", plan_path, "--offline", offline, "--params",
                                  params_path, "--out", out)
        assert code == 2 and f"{name} exists" in err
        assert [p.name for p in out.iterdir()] == [name] and (out / name).read_text(encoding="utf-8") == "keep\n"


def test_predict_refusals(tmp_path, capsys):
    plan, plan_path, offline, _ = write_predictions(tmp_path)
    for change, words in (({"model": "claude-sonnet-5-5"}, "the parameters are for claude-sonnet-5-5"),
                          ({"instructions": "urged"}, "the parameters are for the instructions urged")):
        bad = params_file(tmp_path / "bad.json", dict(PARAMS, **change))
        code, _, err = call(capsys, "predict", "--plan", plan_path, "--offline", offline, "--params", bad, "--out",
                            tmp_path / "out")
        assert code == 2 and words in err and not (tmp_path / "out").exists()
        bad.unlink()
    small = {"test": {k: v for k, v in TABLE["test"].items() if k != "qY"}}
    with pytest.raises(PredictionsError, match="question qY of the plan is not in the offline table's test"):
        forecast.predict(plan, small, forecast.load_params(params_file(tmp_path / "p.json"))[0])


def test_predictions_from_the_parameters_of_another_variant(tmp_path, capsys):
    plan = make_plan("exploratory", "train", ["qA", "qB"], instructions="urged")
    _, plan_path, offline, params_path = write_predictions(tmp_path, plan=plan)  # the parameters are neutral
    out = tmp_path / "pred"
    argv = ["predict", "--plan", plan_path, "--offline", offline, "--params", params_path, "--out", out]
    code, printed, err = call(capsys, *argv)
    assert code == 2 and printed == "" and err.count("\n") == 1 and not out.exists()
    assert ("the parameters are for the instructions neutral, the plan runs urged; --allow-other-instructions takes "
            "the parameters of another variant") in err
    code, printed, err = call(capsys, *argv, "--allow-other-instructions")
    assert (code, err) == (0, ""), err
    manifest = json.loads((out / "manifest.json").read_text(encoding="ascii"))
    assert (manifest["instructions"], manifest["params_instructions"]) == ("urged", "neutral")
    # the predictions are those of the same plan with the instructions neutral
    params = forecast.load_params(params_path)[0]
    neutral = forecast.predict(make_plan("exploratory", "train", ["qA", "qB"]), TABLE, params)
    assert (out / "predictions.jsonl").read_text(encoding="ascii") == "".join(study.compact(x) + "\n" for x in neutral)
    assert forecast.verify_predictions(plan, out)[2] == manifest
    with pytest.raises(PredictionsError, match="made from the parameters of the instructions neutral, and this "
                                               "exploratory plan runs urged"):
        forecast.verify_predictions(plan, out, own_variant=True)
    other_model = params_file(tmp_path / "sonnet.json", dict(PARAMS, model="claude-sonnet-5-5"))
    code, printed, err = call(capsys, "predict", "--plan", plan_path, "--offline", offline, "--params", other_model,
                              "--out", tmp_path / "sonnet", "--allow-other-instructions")
    assert code == 2 and "the parameters are for claude-sonnet-5-5" in err and not (tmp_path / "sonnet").exists()


def test_a_manifest_without_the_variants_still_verifies(tmp_path, capsys):
    plan, plan_path, offline, params_path = write_predictions(tmp_path)
    out = tmp_path / "pred"
    assert call(capsys, "predict", "--plan", plan_path, "--offline", offline, "--params", params_path, "--out",
                out)[0] == 0
    manifest = json.loads((out / "manifest.json").read_text(encoding="ascii"))
    old = {k: v for k, v in manifest.items() if k not in ("instructions", "params_instructions")}
    (tmp_path / "old").mkdir()
    (tmp_path / "old" / "predictions.jsonl").write_bytes((out / "predictions.jsonl").read_bytes())
    (tmp_path / "old" / "manifest.json").write_text(json.dumps(old, indent=1, sort_keys=True) + "\n",
                                                    encoding="ascii")
    sha, found, read = forecast.verify_predictions(plan, tmp_path / "old")
    assert sha == hashlib.sha256((tmp_path / "old" / "manifest.json").read_bytes()).hexdigest()
    assert read == old and sorted(found) == ["qX", "qY"]
    for own_variant in (False, True):
        assert forecast.verify_predictions(plan, out, own_variant=own_variant)[1] == found


def test_a_main_plan_needs_both_variants_in_its_manifest(tmp_path, capsys):
    plan, plan_path, offline, params_path = write_predictions(tmp_path)
    out = tmp_path / "pred"
    assert call(capsys, "predict", "--plan", plan_path, "--offline", offline, "--params", params_path, "--out",
                out)[0] == 0
    manifest = json.loads((out / "manifest.json").read_text(encoding="ascii"))
    for dropped in (("instructions",), ("params_instructions",), ("instructions", "params_instructions")):
        d = tmp_path / "-".join(dropped)
        d.mkdir()
        (d / "predictions.jsonl").write_bytes((out / "predictions.jsonl").read_bytes())
        (d / "manifest.json").write_text(json.dumps({k: v for k, v in manifest.items() if k not in dropped}),
                                         encoding="ascii")
        assert forecast.verify_predictions(plan, d)[2]["questions"] == 2  # optional without own_variant
        with pytest.raises(PredictionsError, match=f"has no {dropped[0]}; a plan of the kinds main and secondary"):
            forecast.verify_predictions(plan, d, own_variant=True)


def test_any_plan_kind_can_be_predicted(tmp_path):
    params = forecast.load_params(params_file(tmp_path / "p.json"))[0]
    trial = make_plan("trial", "train", ["qA"])
    lines = forecast.predict(trial, TABLE, params)
    assert [x["qid"] for x in lines] == ["qA"] and lines[0]["M"] == {"whole": 3847.85, "nodes": 2892.85}


def test_verify_predictions_refusals(tmp_path, capsys):
    plan, plan_path, offline, params_path = write_predictions(tmp_path)
    out = tmp_path / "pred"
    assert call(capsys, "predict", "--plan", plan_path, "--offline", offline, "--params", params_path, "--out",
                out)[0] == 0
    other = make_plan("main", "test", ["qX"])
    with pytest.raises(PredictionsError, match="are for the plan"):
        forecast.verify_predictions(other, out)

    def variant(name, manifest=None, lines=None):
        d = tmp_path / name
        d.mkdir()
        text = LINES if lines is None else lines
        (d / "predictions.jsonl").write_text(text, encoding="ascii")
        m = json.loads((out / "manifest.json").read_text(encoding="ascii"))
        m["predictions_sha256"] = hashlib.sha256(text.encode("ascii")).hexdigest()
        m.update(manifest or {})
        (d / "manifest.json").write_text(json.dumps(m), encoding="ascii")
        return d

    altered = variant("altered", {"predictions_sha256": "0" * 64})
    with pytest.raises(PredictionsError, match="does not have the SHA-256 its manifest names"):
        forecast.verify_predictions(plan, altered)
    first = LINES.splitlines()[0] + "\n"
    with pytest.raises(PredictionsError, match="no prediction for question qY"):
        forecast.verify_predictions(plan, variant("short", lines=first))
    extra = LINES + first.replace('"qX"', '"qW"')
    with pytest.raises(PredictionsError, match="question qW, which is not in the plan"):
        forecast.verify_predictions(plan, variant("extra", lines=extra))
    with pytest.raises(PredictionsError, match="question qX has two predictions"):
        forecast.verify_predictions(plan, variant("twice", lines=LINES + first))
    with pytest.raises(PredictionsError, match="line 1: M must give a number for each arm"):
        forecast.verify_predictions(plan, variant("shape", lines=first.replace('"M":{"nodes":2892.85,', '"M":{')))
    with pytest.raises(PredictionsError, match="not a predictions manifest"):
        forecast.verify_predictions(plan, variant("kind", {"kind": "plan"}))
    with pytest.raises(PredictionsError, match="names the instructions 'urged'; the plan runs neutral"):
        forecast.verify_predictions(plan, variant("named", {"instructions": "urged"}))
    for name, value in (("loud", "loud"), ("none", None)):
        with pytest.raises(PredictionsError, match="params_instructions must be one of"):
            forecast.verify_predictions(plan, variant(name, {"params_instructions": value}))
    urged = variant("urged", {"params_instructions": "urged"})
    assert forecast.verify_predictions(plan, urged)[2]["params_instructions"] == "urged"
    with pytest.raises(PredictionsError, match="from the parameters of the instructions urged, and this main plan "
                                               "runs neutral"):
        forecast.verify_predictions(plan, urged, own_variant=True)
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "manifest.json").write_text("{", encoding="ascii")
    (tmp_path / "broken" / "predictions.jsonl").write_text(LINES, encoding="ascii")
    with pytest.raises(PredictionsError, match="not a manifest"):
        forecast.verify_predictions(plan, tmp_path / "broken")
    with pytest.raises(PredictionsError, match="cannot read the predictions"):
        forecast.verify_predictions(plan, tmp_path / "nowhere")
    assert issubclass(PredictionsError, InputError)


def prediction_text_cases():
    """(file, text replaced in it, its replacement, words of the error) for predictions read strictly."""
    yield "predictions.jsonl", '"nodes":2892.85', '"nodes":NaN', "line 1: not valid JSON (NaN is not a number)"
    yield "predictions.jsonl", '"whole":3847.85', '"whole":Infinity', "line 1: not valid JSON (Infinity is not"
    yield "predictions.jsonl", '"whole":3847.85', '"whole":1e999', "line 1: not valid JSON (1e999 is not a finite"
    yield "predictions.jsonl", '"whole":3847.85', '"whole":' + "3" * 400, "line 1: not valid JSON (an integer of 400"
    yield "predictions.jsonl", '"whole":3847.85', '"whole":2e300', "line 1: M must give a number for each arm"
    yield "predictions.jsonl", '"qid":"qX"', '"qid":"qX","qid":"qY"', "the key 'qid' occurs twice in one object"
    yield "manifest.json", '"questions": 2', '"questions": 2, "questions": 3', "not a manifest (the key 'questions'"
    yield "manifest.json", '"questions": 2', '"questions": NaN', "not a manifest (NaN is not a number)"
    yield "manifest.json", '"questions": 2', '"questions": 12345678901234567', "not a manifest (an integer of 17"


@pytest.mark.parametrize("name, old, new, words", list(prediction_text_cases()))
def test_predictions_are_read_strictly(tmp_path, capsys, name, old, new, words):
    plan, plan_path, offline, params_path = write_predictions(tmp_path)
    out = tmp_path / "pred"
    assert call(capsys, "predict", "--plan", plan_path, "--offline", offline, "--params", params_path, "--out",
                out)[0] == 0
    text = (out / name).read_text(encoding="ascii")
    assert text.count(old) >= 1
    (out / name).write_text(text.replace(old, new, 1), encoding="ascii")
    if name == "predictions.jsonl":  # the manifest names the new file's SHA-256
        manifest = json.loads((out / "manifest.json").read_text(encoding="ascii"))
        manifest["predictions_sha256"] = hashlib.sha256((out / name).read_bytes()).hexdigest()
        (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="ascii")
    with pytest.raises(PredictionsError, match=re.escape(words)):
        forecast.verify_predictions(plan, out)
    export = write_export(tmp_path / "main.jsonl", [record("qX", "whole", units=1.0)])
    code, printed, err = call(capsys, "analyse", "--export", export, "--plan", plan_path, "--predictions", out,
                              "--out", tmp_path / "analysis")
    assert code == 2 and printed == "" and err.count("\n") == 1 and words in err and not (tmp_path / "analysis").exists()


# ---------------------------------------------------------------- the params command

def test_params_command(tmp_path, capsys):
    plan = make_plan("calibration", "train", ["qA", "qB", "qC", "qD"])
    plan_path = tmp_path / "calibration.plan"
    plan_path.write_text(plans.dumps(plan), encoding="utf-8")
    offline = table_file(tmp_path / "offline.jsonl")
    records = calibration_records()
    a = write_export(tmp_path / "a.jsonl", records[:5])
    b = write_export(tmp_path / "b.jsonl", records[5:])
    out = tmp_path / "params.json"
    code, printed, err = call(capsys, "params", "--export", a, b, "--plan", plan_path, "--offline", offline,
                              "--out", out)
    assert (code, err) == (0, "")
    assert out.read_text(encoding="ascii") == printed
    got = json.loads(printed)
    expected = forecast.parameters(by_key(records), plan, TABLE)
    expected.update(export_sha256=[hashlib.sha256(p.read_bytes()).hexdigest() for p in (a, b)],
                    plan_sha256=plans.plan_hash(plan), offline_sha256=hashlib.sha256(offline.read_bytes()).hexdigest())
    assert got == expected and printed == json.dumps(expected, indent=1, sort_keys=True) + "\n"
    assert forecast.load_params(out)[0]["ratio"] == Fraction("1.018349")
    code, printed, err = call(capsys, "params", "--export", a, b, "--plan", plan_path, "--offline", offline,
                              "--out", out)
    assert code == 2 and "exists" in err and printed == ""
    code, printed, err = call(capsys, "params", "--export", a, b, "--plan", plan_path, "--offline", offline)
    assert code == 0 and json.loads(printed) == expected
    stand_in = write_export(tmp_path / "s.jsonl", [dict(r, agent="stand-in") for r in records])
    code, printed, err = call(capsys, "params", "--export", stand_in, "--plan", plan_path, "--offline", offline)
    assert code == 2 and "--allow-stand-in" in err
    code, printed, err = call(capsys, "params", "--export", stand_in, "--plan", plan_path, "--offline", offline,
                              "--allow-stand-in")
    assert code == 0 and json.loads(printed)["ratio"] == 1.018349
