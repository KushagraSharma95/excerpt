"""The study from the offline rows to the measures, through the command line, with the stand-in agent."""
from __future__ import annotations

import hashlib
import json
import math
import statistics
from fractions import Fraction
from pathlib import Path

from conftest import make_qasper, write_data
from test_cc_support import READ_MORE_STEPS, make_config

from excerptbench import files, retrieval, tokens
from excerptbench.cc import cli
from excerptbench.cc import plan as plans
from excerptbench.live import prompts as live_prompts


def call(capsys, *argv):
    code = cli.main([str(a) for a in argv])
    out, err = capsys.readouterr()
    return code, out, err


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def config_with_read_more(tmp_path: Path, name: str, plan_path: Path) -> Path:
    """A configuration whose first nodes session of the plan reads the rest of the file with read_more."""
    plan = plans.load(plan_path)
    first = next(s for s in plan["sessions"] if s["arm"] == "nodes")
    home = tmp_path / name
    home.mkdir()
    cfg = make_config(home, {"sessions": {f"{first['n']}-nodes-a1": {"steps": READ_MORE_STEPS}}},
                      session_cwd=str(tmp_path / "cwd"))
    path = home / "config.json"
    path.write_text(cfg.to_json(), encoding="utf-8")
    return path


def half_up(x: Fraction, digits: int = 0) -> Fraction:
    return Fraction(math.floor(x * 10 ** digits + Fraction(1, 2)), 10 ** digits)


def haiku_units(call_counts) -> Fraction:
    """The haiku profile's units of one call: input + 1.25 per 5-minute write + 2 per 1-hour write + 0.1 per read
    + 5 per output (no prompt here is over 100000 tokens, so no higher tier)."""
    i, w5, w1h, r, o = call_counts
    assert i + w5 + w1h + r <= 100000
    return i + Fraction(5, 4) * w5 + 2 * w1h + Fraction(1, 10) * r + 5 * o


def test_the_study_end_to_end(tmp_path, capsys):
    data = write_data(tmp_path / "data")
    (data / "qasper" / "qasper-test-v0.3.json").write_text(json.dumps(make_qasper(2, 4)), encoding="utf-8")
    rows, _, _ = retrieval.run_readers(data, datasets=("qasper",), splits=("train", "test"))
    files.write_jsonl(tmp_path / "confirm_rows.jsonl", rows)  # as the offline stage writes them
    written = {}

    def done(code_out_err, path):
        code, out, err = code_out_err
        assert code == 0, err
        written[path] = sha(path)
        return out

    offline = tmp_path / "offline.jsonl"
    out = done(call(capsys, "offline-rows", "--rows", tmp_path / "confirm_rows.jsonl", "--out", offline), offline)
    assert out.endswith(f"; sha256 {sha(offline)}\n") and "train" in out and "test" in out

    calibration = tmp_path / "plans" / "calibration.plan"
    done(call(capsys, "plan-study", "--offline", offline, "--split", "train", "--kind", "calibration", "--seed", 7,
              "--per-stratum", 1, "--out", calibration), calibration)
    cal_plan = plans.load(calibration)
    assert len(cal_plan["sessions"]) == 6 and cal_plan["source"]["offline_sha256"] == sha(offline)

    cal_cfg = config_with_read_more(tmp_path, "calibration", calibration)
    code, out, err = call(capsys, "run", "--config", cal_cfg, "--plan", calibration, "--data", data, "--run-dir",
                          tmp_path / "cal-run")
    assert code == 0 and "stopped: done" in out, err
    cal_export = tmp_path / "exports" / "calibration.jsonl"
    out = done(call(capsys, "export", "--run-dir", tmp_path / "cal-run", "--out", cal_export), cal_export)
    assert out == f"{cal_export}: 6 sessions, sha256 {sha(cal_export)}\n"

    params_path = tmp_path / "params.json"
    out = done(call(capsys, "params", "--export", cal_export, "--plan", calibration, "--offline", offline, "--out",
                    params_path, "--allow-stand-in"), params_path)
    assert out == params_path.read_text(encoding="ascii")
    params = json.loads(params_path.read_text(encoding="ascii"))
    exported = [json.loads(x) for x in cal_export.read_text(encoding="ascii").splitlines()]
    table = {}
    for line in offline.read_text(encoding="ascii").splitlines():
        row = json.loads(line)
        table.setdefault((row["split"], row["qid"]), {})[row["reader"]] = row
    # the stand-in's usage: input 3 on every call, call 1 reads the warm prefix of 4000 tokens, and a later
    # call writes exactly the previous output and the tool result's estimate (ratio 1)
    assert (params["input"], params["prefix_read"], params["ratio"]) == (3.0, 4000.0, 1.0)
    whole = [r for r in exported if r["arm"] == "whole"]
    nodes = [r for r in exported if r["arm"] == "nodes"]
    paths = [live_prompts.doc_path("qasper", table[("train", r["qid"])]["whole"]["doc_id"]) for r in whole]
    heads = [tokens.count(f"[whole file: {path}]") for path in paths]
    assert params["header_whole"] == float(statistics.median(heads))  # the whole result's first line
    assert params["header_nodes"] == float(statistics.median(
        [r["tool_tokens"][0] - table[("train", r["qid"])]["bm25-nodes@4"]["tokens"] for r in nodes]))
    assert params["call1_write"] == float(statistics.median([r["calls"][0][1] + r["calls"][0][2] for r in exported]))
    assert params["out_call"] == float(statistics.median([c[4] for r in exported for c in r["calls"][:-1]]))
    assert params["out_answer"] == float(statistics.median([r["calls"][-1][4] for r in exported]))
    assert (params["sessions"], params["whole"], params["nodes"], params["no_read"]) == (6, 3, 3, 0)
    assert params["statuses"] == {"ok": 6} and params["p_more_whole"] == 0.0
    assert params["second_tool"] == {"whole": {"read_file": 0, "read_more": 0}, "nodes": {"read_file": 0,
                                                                                         "read_more": 1}}
    back = [r for r in nodes if len(r["tools"]) > 1]
    hit_of = {r["qid"]: table[("train", r["qid"])]["bm25-nodes@4"]["hit"] for r in nodes}
    group = [q for q in hit_of if hit_of[q] == hit_of[back[0]["qid"]]]
    assert params["p_back_hit" if hit_of[back[0]["qid"]] else "p_back_miss"] == round(1 / len(group), 6)

    main = tmp_path / "plans" / "main.plan"
    done(call(capsys, "plan-study", "--offline", offline, "--split", "test", "--kind", "main", "--seed", 7,
              "--per-stratum", 1, "--out", main), main)
    main_plan = plans.load(main)
    pred = tmp_path / "pred"
    out = done(call(capsys, "predict", "--plan", main, "--offline", offline, "--params", params_path, "--out", pred),
               pred / "predictions.jsonl")
    written[pred / "manifest.json"] = sha(pred / "manifest.json")
    manifest = json.loads((pred / "manifest.json").read_text(encoding="ascii"))
    assert manifest["plan_sha256"] == plans.plan_hash(main_plan) and manifest["questions"] == 3
    assert manifest["predictions_sha256"] == sha(pred / "predictions.jsonl")
    assert manifest["params_sha256"] == sha(params_path) and manifest["offline_sha256"] == sha(offline)
    lines = [json.loads(x) for x in (pred / "predictions.jsonl").read_text(encoding="ascii").splitlines()]
    assert [x["qid"] for x in lines] == list(dict.fromkeys(s["qid"] for s in main_plan["sessions"]))
    cheaper = {m: sum(1 for x in lines if x[m]["nodes"] < x[m]["whole"]) for m in ("M", "C")}
    assert manifest["nodes_cheaper"] == cheaper
    assert out == (f"{pred}: 3 questions, nodes predicted cheaper M {cheaper['M']}, C {cheaper['C']}; predictions "
                   f"sha256 {sha(pred / 'predictions.jsonl')}, manifest sha256 {sha(pred / 'manifest.json')}\n")
    # the first question's M whole by hand: call 1 [i, w1, 0, r0, oc], call 2 [i, oc + k (F + hw), 0, r0 + w1, oa]
    p = json.loads(params_path.read_text(encoding="ascii"), parse_float=Fraction)
    f = lines[0]["file_tokens"]
    call1 = [p["input"], p["call1_write"], 0, p["prefix_read"], p["out_call"]]
    call2 = [p["input"], p["out_call"] + p["ratio"] * (f + p["header_whole"]), 0, p["prefix_read"] + p["call1_write"],
             p["out_answer"]]
    expected = sum(haiku_units([half_up(Fraction(x)) for x in c]) for c in (call1, call2))
    assert lines[0]["M"]["whole"] == float(half_up(expected, 2))

    main_run = tmp_path / "main-run"
    main_cfg = config_with_read_more(tmp_path, "main", main)
    code, out, err = call(capsys, "run", "--config", main_cfg, "--plan", main, "--data", data, "--run-dir", main_run)
    assert code == 2 and "runs only with --predictions" in err and not main_run.exists()
    code, out, err = call(capsys, "check-plan", "--plan", main, "--data", data, "--predictions", pred)
    assert code == 0 and out.startswith(f"{main}: 3 questions, 6 sessions"), err
    code, out, err = call(capsys, "run", "--config", main_cfg, "--plan", main, "--data", data, "--run-dir", main_run,
                          "--predictions", pred)
    assert code == 0 and "stopped: done" in out, err
    main_export = tmp_path / "exports" / "main.jsonl"
    done(call(capsys, "export", "--run-dir", main_run, "--out", main_export), main_export)

    analysis = tmp_path / "analysis"
    argv = ["analyse", "--export", main_export, "--plan", main, "--predictions", pred, "--out", analysis,
            "--resamples", 200, "--allow-stand-in"]
    out = done(call(capsys, *argv), analysis / "analysis.json")
    written[analysis / "analysis.md"] = sha(analysis / "analysis.md")
    assert out.splitlines()[0] == (f"{analysis / 'analysis.json'}: sha256 {sha(analysis / 'analysis.json')}; "
                                   f"{analysis / 'analysis.md'}: sha256 {sha(analysis / 'analysis.md')}")
    result = json.loads((analysis / "analysis.json").read_text(encoding="ascii"))
    measured = [json.loads(x) for x in main_export.read_text(encoding="ascii").splitlines()]
    by = {(r["qid"], r["arm"]): r for r in measured}
    assert [r["manifest_sha256"] for r in measured] == [sha(pred / "manifest.json")] * 6
    assert result["description"]["complete_pairs"] == result["description"]["planned_pairs"] == 3
    assert result["description"]["sessions"] == {"ok": {"nodes": 3, "whole": 3}}
    assert result["B1"]["entries"] == sum(len(r["calls"]) - 1 for r in measured) and result["B1"]["share_true"] == 1.0
    right = sum(1 for x in lines if (x["M"]["whole"] - x["M"]["nodes"]) * (by[(x["qid"], "whole")]["units"]
                                                                           - by[(x["qid"], "nodes")]["units"]) > 0)
    assert result["B2"]["M"]["right"] == right and result["B2"]["M"]["pairs"] == 3
    diffs = [(by[(x["qid"], "nodes")]["f1_final"] - by[(x["qid"], "whole")]["f1_final"]) * 100 for x in lines]
    assert result["B4"]["difference"] == round(math.fsum(diffs) / 3, 6)
    assert result["description"]["total"]["units"] == round(math.fsum(r["units"] for r in measured), 6)
    assert result["B3"]["sessions"] + result["B3"]["first_read_whole"] + result["B3"]["no_first_read"] == 3
    # where a whole session's counts are the parameters themselves, M predicts its measured cost exactly
    same = [x for x in lines if by[(x["qid"], "whole")]["calls"] == [
        [3, params["call1_write"], 0, 4000, params["out_call"]],
        [3, params["out_call"] + x["file_tokens"] + params["header_whole"], 0, 4000 + params["call1_write"],
         params["out_answer"]]]]
    assert same and all(x["M"]["whole"] == by[(x["qid"], "whole")]["units"] for x in same)
    assert result["manifest_sha256"] == sha(pred / "manifest.json")
    assert result["export_sha256"] == [sha(main_export)]
    assert (manifest["instructions"], manifest["params_instructions"], result["params_instructions"]) == \
        ("neutral", "neutral", "neutral")

    # an exploratory plan with the instructions urged gets its predictions before it runs, from the calibration
    # run's parameters (instructions neutral); it runs without them, and its measures say where they came from
    exploratory = tmp_path / "plans" / "exploratory.plan"
    code, out, err = call(capsys, "plan-study", "--offline", offline, "--split", "train", "--kind", "exploratory",
                          "--seed", 7, "--per-stratum", 1, "--instructions", "urged", "--within", calibration,
                          "--out", exploratory)
    assert code == 0, err
    x_pred = tmp_path / "x-pred"
    predict = ["predict", "--plan", exploratory, "--offline", offline, "--params", params_path, "--out", x_pred]
    code, out, err = call(capsys, *predict)
    assert code == 2 and "--allow-other-instructions" in err and not x_pred.exists()
    code, out, err = call(capsys, *predict, "--allow-other-instructions")
    assert code == 0, err
    x_manifest = json.loads((x_pred / "manifest.json").read_text(encoding="ascii"))
    assert (x_manifest["instructions"], x_manifest["params_instructions"]) == ("urged", "neutral")
    x_run = tmp_path / "x-run"
    x_cfg = config_with_read_more(tmp_path, "exploratory", exploratory)
    code, out, err = call(capsys, "run", "--config", x_cfg, "--plan", exploratory, "--data", data, "--run-dir", x_run,
                          "--predictions", x_pred)
    assert code == 2 and "--predictions is only for plans of the kinds" in err and not x_run.exists()
    code, out, err = call(capsys, "run", "--config", x_cfg, "--plan", exploratory, "--data", data, "--run-dir", x_run)
    assert code == 0 and "stopped: done" in out, err
    x_export = tmp_path / "exports" / "exploratory.jsonl"
    assert call(capsys, "export", "--run-dir", x_run, "--out", x_export)[0] == 0
    x_analysis = tmp_path / "x-analysis"
    code, out, err = call(capsys, "analyse", "--export", x_export, "--plan", exploratory, "--predictions", x_pred,
                          "--out", x_analysis, "--resamples", 50, "--allow-stand-in")
    assert code == 0, err
    x_result = json.loads((x_analysis / "analysis.json").read_text(encoding="ascii"))
    assert (x_result["kind"], x_result["instructions"], x_result["params_instructions"]) == \
        ("exploratory", "urged", "neutral")
    assert ("The predictions were made from the parameters of the instruction variant neutral, not of this plan's "
            "variant urged.") in (x_analysis / "analysis.md").read_text(encoding="ascii")

    # every file was written once: each command refuses to write it again, and nothing changed
    again = {offline: ["offline-rows", "--rows", tmp_path / "confirm_rows.jsonl", "--out", offline],
             calibration: ["plan-study", "--offline", offline, "--split", "train", "--kind", "calibration", "--seed",
                           7, "--per-stratum", 1, "--out", calibration],
             cal_export: ["export", "--run-dir", tmp_path / "cal-run", "--out", cal_export],
             params_path: ["params", "--export", cal_export, "--plan", calibration, "--offline", offline, "--out",
                           params_path, "--allow-stand-in"],
             main: ["plan-study", "--offline", offline, "--split", "test", "--kind", "main", "--seed", 7,
                    "--per-stratum", 1, "--out", main],
             pred / "predictions.jsonl": ["predict", "--plan", main, "--offline", offline, "--params", params_path,
                                          "--out", pred],
             main_export: ["export", "--run-dir", main_run, "--out", main_export],
             analysis / "analysis.json": argv}
    for path, args in again.items():
        code, out, err = call(capsys, *args)
        assert code == 2 and "exists" in err and out == "", path
    assert {path: sha(path) for path in written} == written
    assert len(written) == 10
