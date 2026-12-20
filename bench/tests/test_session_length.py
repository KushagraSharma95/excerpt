"""The session-length stage on a synthetic pilot directory: the QASPER report against a confirm replay, the
ConditionalQA report against the ledger, the seed, the refusals, the report and its determinism, and the share
stage on the stage's directory."""
from __future__ import annotations

import bisect
import json
import math
import os
import shutil
import subprocess
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path
from typing import Dict, List, Tuple

import pytest

from conftest import write_live_data
from excerptbench import confirm, costs, predict, retrieval, session_length, share
from excerptbench.__main__ import main
from excerptbench.files import clean, read_jsonl, write_jsonl
from excerptbench.report import NAMES_OF, ci, num, pct
from test_confirm import (BLIND, COVERED, N_BLOCKS, NEAR, avg, bars_for, digest, pick, refusal, rich_rows,
                          table_rows)
from test_hygiene import BENCH, FORBIDDEN

RESAMPLES = 40  # the predict summary's intervals are drawn with this many, so every stage here must draw as many
OUTPUTS = (session_length.SUMMARY, session_length.REPORT)
DATASETS = ("qasper", "conditionalqa")


@pytest.fixture(autouse=True)
def few_resamples(monkeypatch):
    monkeypatch.setattr(predict, "RESAMPLES", RESAMPLES)


@pytest.fixture(scope="module")
def pilot(tmp_path_factory):
    """Synthetic data, and a pilot directory of retrieval.jsonl and predict_summary.json: the QASPER rows of the
    retrieval stage on that data, and varied ConditionalQA rows (test_confirm's, with dev as the evaluation
    split) on which the assumed T changes decisions."""
    root = tmp_path_factory.mktemp("pilot")
    data, out = write_live_data(root / "data"), root / "out"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(predict, "RESAMPLES", RESAMPLES)
        assert main(["retrieval", "--data", str(data), "--out", str(root / "retrieval")]) == 0
        rows = [r for r in read_jsonl(root / "retrieval" / retrieval.LINES) if r["dataset"] == "qasper"]
        rows += [dict(r, dataset="conditionalqa", split={"train": "train", "test": "dev"}[r["split"]])
                 for r in rich_rows(5, cal_docs=24, test_docs=16)]
        out.mkdir()
        write_jsonl(out / retrieval.LINES, rows)
        assert main(["predict", "--out", str(out)]) == 0
    return data, out


def copy_of(pilot_dir: Path, root: Path, *names: str) -> Path:
    """A new directory, root/out, with the named files of the pilot directory, or all of them."""
    out = root / "out"
    if not names:
        shutil.copytree(pilot_dir, out)
        return out
    out.mkdir(parents=True)
    for name in names:
        shutil.copy(pilot_dir / name, out)
    return out


@pytest.fixture(scope="module")
def measured(pilot, tmp_path_factory):
    """The stage run on a copy of the pilot directory: that directory, and the summary the stage returned,
    unrounded."""
    out = copy_of(pilot[1], tmp_path_factory.mktemp("measured"))
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(predict, "RESAMPLES", RESAMPLES)
        got = session_length.run(out)
    return out, got


def no_outputs(out: Path) -> bool:
    return not any((out / name).exists() for name in OUTPUTS)


def where(r: dict) -> str:
    return f"{r['inner']}, {r['profile']}, C = {num(r['C'])}, T = {r['T']}, a = {r['a']}"


# ---------------------------------------------------------------- 8. QASPER against a confirm replay

def test_the_qasper_report_is_that_of_a_confirm_replay_on_the_same_data_and_seed(pilot, measured, tmp_path):
    data, pilot_dir = pilot
    summary = pilot_dir / predict.SUMMARY
    bars = bars_for(data, summary, test_split="dev")
    bars["bars"]["A1"]["max_excess_at_most"] = session_length.LINE  # the count above the line follows it
    path = tmp_path / "bars.json"
    path.write_text(json.dumps(bars), encoding="utf-8")
    assert main(["confirm", "--data", str(data), "--out", str(tmp_path / "replay"), "--bars", str(path),
                 "--bars-sha256", digest(path), "--pilot", str(summary)]) == 0
    replay = json.loads((tmp_path / "replay" / confirm.SUMMARY).read_text(encoding="utf-8"))
    s = json.loads((measured[0] / session_length.SUMMARY).read_text(encoding="utf-8"))
    assert s["session_length"]["qasper"] == replay["session_length"]
    assert s["replay"]["qasper"] == replay["replay"] == {"blocks": N_BLOCKS, "equal": True}
    assert [b for b in s["blocks"] if b["dataset"] == "qasper"] == [
        {k: b[k] for k in ("dataset",) + confirm.SETTING + ("cost",)} for b in replay["blocks"]]
    # And the report's QASPER part is the replay report's section, text and tables, one heading level lower.
    section = (tmp_path / "replay" / confirm.REPORT).read_text(encoding="utf-8").split(
        "\n## Session length unknown\n", 1)[1].split("\n## ", 1)[0]
    part = (measured[0] / session_length.REPORT).read_text(encoding="utf-8").split(
        "\n## QASPER\n\n### Session length unknown\n", 1)[1].split("\n## ", 1)[0]
    assert part == section.replace("\n### ", "\n#### ")


def test_the_summary_records_its_inputs_and_the_setting_and_costs_of_each_block(pilot, measured):
    out, got = measured
    s = json.loads((out / session_length.SUMMARY).read_text(encoding="utf-8"))
    pub = json.loads((pilot[1] / predict.SUMMARY).read_text(encoding="utf-8"))
    assert s == clean(got)
    assert sorted(s) == sorted(["seed", "resamples", "policies", "price_blind", "calibration_split", "test_split",
                                "line", "input_sha256", "predict_summary_sha256", "replay", "blocks",
                                "session_length"])
    assert (s["seed"], s["resamples"], s["calibration_split"], s["test_split"], s["line"]) == (
        pub["seed"], RESAMPLES, "train", "dev", session_length.LINE)
    assert s["policies"] == pub["policies"] and s["price_blind"] == pub["price_blind"]
    assert s["input_sha256"] == digest(out / retrieval.LINES) == pub["input_sha256"]
    assert s["predict_summary_sha256"] == digest(out / predict.SUMMARY)
    assert s["replay"] == {d: {"blocks": N_BLOCKS, "equal": True} for d in DATASETS}
    assert s["blocks"] == [{k: b[k] for k in ("dataset",) + confirm.SETTING + ("cost",)} for b in pub["blocks"]]
    assert [b["dataset"] for b in s["blocks"]] == [d for d in DATASETS for _ in range(N_BLOCKS)]
    assert set(s["session_length"]) == set(DATASETS)


def test_the_seed_is_the_one_the_predict_summary_records(pilot, tmp_path):
    out = copy_of(pilot[1], tmp_path)
    assert main(["predict", "--out", str(out), "--seed", "7"]) == 0
    assert main(["session-length", "--out", str(out)]) == 0
    s = json.loads((out / session_length.SUMMARY).read_text(encoding="utf-8"))
    assert s["seed"] == 7 and s["replay"] == {d: {"blocks": N_BLOCKS, "equal": True} for d in DATASETS}
    assert "split, and seed 7." in (out / session_length.REPORT).read_text(encoding="utf-8")


# ---------------------------------------------------------------- 9. ConditionalQA against the ledger

def test_the_conditionalqa_report_equals_an_independent_ledger_computation(pilot, measured):
    report = measured[1]["session_length"]["conditionalqa"]
    rows = list(read_jsonl(pilot[1] / retrieval.LINES))
    inner, profile, assumed = "bm25-nodes@4", "haiku-5.5", [1, 10, 20, 50]
    p = costs.PROFILES[profile]
    tests = predict.outcomes(rows, "conditionalqa", "dev", inner)
    cal = predict.Calibration(predict.outcomes(rows, "conditionalqa", "train", inner))
    assert report["policies"] == list(COVERED) and report["assumed"] == assumed
    want, means = [], []
    for c, t, a in predict.regimes():
        g = costs.Regime(c, t, a)
        whole = [costs.read_cost([o.f], g, p) for o in tests]
        part = [costs.read_cost(list(o.calls) + ([] if o.hit else [o.f - o.covered]), g, p) for o in tests]
        cost = {"always whole": whole, "always inner": part,
                "whole up to 1,200": pick([o.f <= 1200 for o in tests], whole, part),
                "whole up to 4,000": pick([o.f <= 4000 for o in tests], whole, part),
                "share rule 0.8": pick([sum(o.calls) >= 0.8 * o.f for o in tests], whole, part)}
        for policy in COVERED:
            for assumption in ["told"] + assumed:
                ga = costs.Regime(c, t if assumption == "told" else assumption, a)
                if policy == "tuned threshold":
                    theta = predict.tuned_theta(cal.outs, ga, p)
                    reads_whole = [o.f <= theta for o in tests]
                else:
                    reads_whole = [not predict.decide_blind(o.f, cal, ga, p) for o in tests]
                cost[(policy, assumption)] = pick(reads_whole, whole, part)
            want.append({"inner": inner, "profile": profile, "C": c, "T": t, "a": a, "policy": policy,
                         "cost": [avg(cost[(policy, x)]) for x in assumed]})
        means.append({k: avg(v) for k, v in cost.items()})

    # Every setting's cost under every assumption, for both covered policies.
    got = [r for r in report["costs"] if (r["inner"], r["profile"]) == (inner, profile)]
    assert [dict(r, cost=None) for r in got] == [dict(r, cost=None) for r in want]
    assert [x for r in got for x in r["cost"]] == pytest.approx([x for r in want for x in r["cost"]], **NEAR)
    assert sum(len(set(r["cost"])) > 1 for r in got) > len(got) // 2  # the assumption changes costs here

    # The pair's workload: each price-blind policy, the per-regime pick and every variant, summed over regimes.
    fixed = [math.fsum(m[k] for m in means) for k in BLIND]
    record = next(r for r in report["workload_fixed"] if (r["inner"], r["profile"]) == (inner, profile))
    assert record["fixed_cost"] == pytest.approx(fixed, **NEAR)
    assert record["best_fixed"] == BLIND[min(range(len(BLIND)), key=lambda n: (fixed[n], n))]
    assert record["per_regime_cost"] == pytest.approx(math.fsum(min(m[k] for k in BLIND) for m in means), **NEAR)
    assert {(r["policy"], r["assumed"]): r["cost"] for r in report["workload_variants"]
            if (r["inner"], r["profile"]) == (inner, profile)} == {
        (policy, x): pytest.approx(math.fsum(m[(policy, x)] for m in means), **NEAR)
        for policy in COVERED for x in ["told"] + assumed}


# ---------------------------------------------------------------- 10. refusals

def test_missing_or_malformed_inputs_are_refused(pilot, tmp_path, capsys):
    out = copy_of(pilot[1], tmp_path, predict.SUMMARY)
    argv = ["session-length", "--out", str(out)]
    lines, path = out / retrieval.LINES, out / predict.SUMMARY
    assert refusal(capsys, argv) == f"excerptbench: error: {lines}: not found; run the retrieval stage first"
    shutil.copy(pilot[1] / retrieval.LINES, out)
    pub = json.loads(path.read_text(encoding="utf-8"))
    del pub["seed"]
    path.write_text(json.dumps(pub), encoding="utf-8")
    assert refusal(capsys, argv) == f"excerptbench: error: {path}: seed: expected an integer"
    for text, problem in (("{", "not valid JSON"), ("[]", "expected a JSON object")):
        path.write_text(text, encoding="utf-8")
        assert refusal(capsys, argv).startswith(f"excerptbench: error: {path}: {problem}")
    path.unlink()
    assert refusal(capsys, argv) == f"excerptbench: error: {path}: not found"
    lines.write_text("{}\n", encoding="utf-8")
    assert refusal(capsys, argv).startswith(f"excerptbench: error: {lines}: line 1: missing doc_id, dataset")
    assert no_outputs(out)


def test_a_predict_summary_of_other_rows_is_refused(pilot, tmp_path, capsys):
    out = copy_of(pilot[1], tmp_path)
    lines = (out / retrieval.LINES).read_text(encoding="utf-8").splitlines(keepends=True)
    (out / retrieval.LINES).write_text("".join(lines[:-1]), encoding="utf-8")
    assert refusal(capsys, ["session-length", "--out", str(out)]) == (
        f"excerptbench: error: {out}: {predict.SUMMARY} was not computed from the {retrieval.LINES} beside it; "
        "rerun predict")
    assert no_outputs(out)


def test_a_predict_summary_whose_block_differs_is_refused_before_any_output(pilot, tmp_path, capsys):
    out = copy_of(pilot[1], tmp_path)
    path = out / predict.SUMMARY
    pub = json.loads(path.read_text(encoding="utf-8"))
    b = next(b for b in pub["blocks"] if (b["dataset"], b["inner"], b["profile"], b["C"], b["T"], b["a"])
             == ("conditionalqa", "grep-2call", "opus-5.5", 5000, 50, 60))
    b["cost"][3] *= 1.001
    path.write_text(json.dumps(pub), encoding="utf-8")
    err = refusal(capsys, ["session-length", "--out", str(out)])
    # QASPER, which comes first, is equal; nothing is written all the same.
    assert err.startswith("excerptbench: error: the main-scenario blocks recomputed for conditionalqa differ from "
                          f"{path}: the replay on dev differs from the pilot's published values (1 of ")
    assert "block / grep-2call / opus-5.5 / 5000 / 50 / 60 / cost / 3: published " in err
    # Why a pilot from an interpreter on the other side of Python 3.12 can differ, and what to do.
    assert err.endswith(". The values are compared after rounding to six significant digits, and if predict ran "
                        "under a Python on the other side of 3.12 a last digit can differ: run this stage with the "
                        "Python that ran predict, which manifest.json records")
    assert no_outputs(out)


@pytest.mark.parametrize("extra", [["--seed", "0"], ["--limit", "5"]])
def test_seed_and_limit_are_refused(pilot, tmp_path, capsys, extra):
    out = copy_of(pilot[1], tmp_path)
    assert refusal(capsys, ["session-length", "--out", str(out)] + extra) == (
        "excerptbench: error: session-length refuses --limit and --seed: the seed is the one predict_summary.json "
        "records, whose blocks it must reproduce, and a limit would make a partial run")
    assert no_outputs(out)


# ---------------------------------------------------------------- 11. the report and determinism

def test_the_report_holds_the_confirmatory_section_for_each_dataset_with_the_summary_values(measured):
    out = measured[0]
    s = json.loads((out / session_length.SUMMARY).read_text(encoding="utf-8"))
    report = (out / session_length.REPORT).read_text(encoding="utf-8")
    assert [line for line in report.splitlines() if line.startswith("#")] == [
        "# excerptbench session length on the pilot's evaluation splits"] + [
        h for d in DATASETS for h in (f"## {NAMES_OF[d]}", "### Session length unknown",
                                      "#### Max excess by inner reader", "#### Mixed workload")]
    head = report.split("\n## ", 1)[0]
    compared = " and ".join(f"{num(s['replay'][d]['blocks'])} blocks of {NAMES_OF[d]}" for d in DATASETS)
    for words in (f"split of each dataset, {s['test_split']}, with every parameter taken from the "
                  f"{s['calibration_split']} split, and seed {s['seed']}.",
                  "so this is exploratory, and nothing here has a bar", f"A1 bar value, {pct(s['line'], 2)},",
                  f"{retrieval.LINES} (SHA-256 {s['input_sha256']})",
                  f"{predict.SUMMARY} (SHA-256 {s['predict_summary_sha256']})", f"{compared} compared.",
                  "not metered bills"):
        assert words in head

    def label(t: object) -> str:
        return "told" if t == "told" else f"assumes {t}"

    for d in DATASETS:
        part = report.split(f"## {NAMES_OF[d]}\n", 1)[1].split("\n## ", 1)[0]
        sl = s["session_length"][d]
        variants = ["told"] + sl["assumed"]
        # The numbers of the text are this dataset's: its settings, its regimes and the resamples.
        settings = [b for b in s["blocks"] if b["dataset"] == d]
        regimes = {tuple(b[k] for k in ("C", "T", "a")) for b in settings}
        assert f"its max excess over the {len(settings)} main-scenario settings" in part
        assert f"every test question once in each of the {len(regimes)} regimes" in part
        assert part.count(f"from {num(s['resamples'])} resamples of the test documents") == 2
        assert table_rows(part, "### Session length unknown") == [
            [r["policy"], label(r["assumed"]), pct(r["max_excess"]), where(r),
             ci(*r["ci"], single=r["single_doc"]), pct(r["mean_excess"]), num(r["above_a1_bar"])]
            for r in sl["max_excess"]]
        assert f"| Settings above {pct(s['line'], 2)} |" in part
        by = {(r["inner"], r["policy"], r["assumed"]): r["max_excess"] for r in sl["max_excess_by_inner"]}
        rows = []
        for inner in predict.INNER:
            low, name = min(((by[(inner, k, None)], k) for k in s["price_blind"]), key=lambda x: x[0])
            rows += [[inner, p] + [pct(by[(inner, p, t)]) for t in variants] + [f"{name} ({pct(low)})"]
                     for p in sl["policies"]]
        assert table_rows(part, "#### Max excess by inner reader") == rows
        rows = []
        for r in sl["workload_fixed"]:
            best = r["fixed_cost"][s["price_blind"].index(r["best_fixed"])]
            rows.append([r["inner"], r["profile"], r["best_fixed"]] + [pct(c / best - 1) for c in r["fixed_cost"]]
                        + [pct(r["per_regime_cost"] / best - 1)])
        assert table_rows(part, "#### Mixed workload") == rows
        cells: dict = {}
        for r in sl["workload_variants"]:
            cells.setdefault((r["inner"], r["profile"], r["policy"]), {})[r["assumed"]] = (
                f"{pct(r['excess'])} {ci(*r['ci'], single=r['single_doc'])}")
        assert table_rows(part, "#### Mixed workload", 1) == [list(k) + [v[t] for t in variants]
                                                               for k, v in cells.items()]
    assert session_length.render(s) == report  # rendered from the summary file alone
    assert chr(0x2013) not in report and chr(0x2014) not in report
    assert not any(p.search(report) for p in FORBIDDEN)


def test_both_outputs_repeat_on_a_second_run_and_under_other_hash_seeds(pilot, measured, tmp_path):
    first = {name: (measured[0] / name).read_bytes() for name in OUTPUTS}
    again = copy_of(pilot[1], tmp_path / "again")
    assert main(["session-length", "--out", str(again)]) == 0
    assert {name: (again / name).read_bytes() for name in OUTPUTS} == first
    manifest = json.loads((again / "manifest.json").read_text(encoding="utf-8"))
    assert set(manifest["stages"]) == {"predict", "session-length"}
    assert manifest["stages"]["session-length"]["args"] == {}
    assert {name: manifest["outputs"][name] for name in OUTPUTS} == {
        name: digest(again / name) for name in OUTPUTS}
    code = ("import sys\nfrom pathlib import Path\nfrom excerptbench import predict, session_length\n"
            f"predict.RESAMPLES = {RESAMPLES}\nsession_length.run(Path(sys.argv[1]))\n")
    for seed in (1, 2):
        out = copy_of(pilot[1], tmp_path / f"hash{seed}")
        subprocess.run([sys.executable, "-c", code, str(out)], env=dict(os.environ, PYTHONHASHSEED=str(seed)),
                       cwd=BENCH, capture_output=True, text=True, check=True)
        assert {name: (out / name).read_bytes() for name in OUTPUTS} == first


# ---------------------------------------------------------------- 12. share on the stage's directory

def test_share_on_the_directory_covers_both_datasets(measured, tmp_path):
    out = tmp_path / "out"
    shutil.copytree(measured[0], out)
    assert main(["share", "--out", str(out)]) == 0
    s = json.loads((out / share.SUMMARY).read_text(encoding="utf-8"))
    blocks = json.loads((out / session_length.SUMMARY).read_text(encoding="utf-8"))["blocks"]
    assert s["source"] == {"file": session_length.SUMMARY, "sha256": digest(out / session_length.SUMMARY)}
    keys = ("dataset",) + confirm.SETTING
    assert [tuple(r[k] for k in keys) for r in s["settings"]] == [tuple(b[k] for k in keys) for b in blocks]
    for key in ("read_share", "read_share_by_C", "largest_excess", "reference", "session_length", "workload"):
        assert list(dict.fromkeys(r["dataset"] for r in s[key])) == list(DATASETS), key
    report = (out / share.REPORT).read_text(encoding="utf-8")
    for section in ("Read share", "Largest excess per policy", "Reference setting",
                    "Session length unknown on both yardsticks", "Mixed workload on both yardsticks"):
        text = report.split(f"## {section}\n", 1)[1].split("\n## ", 1)[0]
        assert [line for line in text.splitlines() if line.startswith("### ")] == [
            f"### {NAMES_OF[d]}" for d in DATASETS]
    assert "so this is exploratory" in report


# ---------------------------------------------------------------- 13. the line, the seed, independent recomputations

def test_the_line_is_five_percent_and_counts_the_settings_above_it(measured):
    s = json.loads((measured[0] / session_length.SUMMARY).read_text(encoding="utf-8"))
    assert s["line"] == 0.05  # the confirmatory run's A1 bar value
    assert "the confirmatory run's A1 bar value, 5.00%," in (measured[0] / session_length.REPORT).read_text(
        encoding="utf-8")
    blind = [s["policies"].index(k) for k in s["price_blind"]]
    between = 0
    for d in DATASETS:
        sl = s["session_length"][d]
        blocks = [b for b in s["blocks"] if b["dataset"] == d]
        assumed = {(tuple(r[k] for k in confirm.SETTING), r["policy"]): r["cost"] for r in sl["costs"]}
        for r in sl["max_excess"]:
            if r["assumed"] == confirm.TOLD:
                column = [b["cost"][s["policies"].index(r["policy"])] for b in blocks]
            else:
                j = sl["assumed"].index(r["assumed"])
                column = [assumed[(tuple(b[k] for k in confirm.SETTING), r["policy"])][j] for b in blocks]
            excess = [x / min(b["cost"][i] for i in blind) - 1 for x, b in zip(column, blocks)]
            # The file's costs are rounded, so an excess within 1e-4 of the line may count either way.
            assert sum(e > 0.05 + 1e-4 for e in excess) <= r["above_a1_bar"] <= sum(e > 0.05 - 1e-4 for e in excess)
            between += sum(0.03 < e <= 0.05 for e in excess)
    assert between  # settings between 3% and 5%, which a lower line would count


def test_the_intervals_are_drawn_with_the_seed_of_the_predict_summary(pilot, measured, tmp_path):
    out = copy_of(pilot[1], tmp_path)
    assert main(["predict", "--out", str(out), "--seed", "7"]) == 0
    assert main(["session-length", "--out", str(out)]) == 0
    s = json.loads((out / session_length.SUMMARY).read_text(encoding="utf-8"))
    first = json.loads((measured[0] / session_length.SUMMARY).read_text(encoding="utf-8"))
    for d in DATASETS:  # the costs do not depend on the seed, and the intervals do
        now, then = s["session_length"][d], first["session_length"][d]
        assert now["costs"] == then["costs"]
        for key in ("max_excess", "workload_variants"):
            assert [r["ci"] for r in now[key]] != [r["ci"] for r in then[key]]
    # Those of QASPER are confirm's for the pilot's splits and seed 7.
    rows = list(read_jsonl(out / retrieval.LINES))
    bars = {"dataset": "qasper", "calibration_split": "train", "test_split": "dev", "seed": 7,
            "bars": {"A1": {"max_excess_at_most": 0.05}}}
    calibration, blocks, _ = predict.run_scenario(rows, predict.MAIN, 7, datasets=("qasper",))
    assert s["session_length"]["qasper"] == clean(confirm.session_length(rows, bars, calibration, blocks))


def test_rows_of_one_dataset_give_the_report_of_that_dataset_alone(pilot, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    write_jsonl(out / retrieval.LINES, [r for r in read_jsonl(pilot[1] / retrieval.LINES)
                                        if r["dataset"] == "conditionalqa"])
    assert main(["predict", "--out", str(out)]) == 0
    assert main(["session-length", "--out", str(out)]) == 0
    s = json.loads((out / session_length.SUMMARY).read_text(encoding="utf-8"))
    assert list(s["replay"]) == list(s["session_length"]) == ["conditionalqa"]
    assert s["replay"]["conditionalqa"] == {"blocks": N_BLOCKS, "equal": True}
    assert {b["dataset"] for b in s["blocks"]} == {"conditionalqa"}
    report = (out / session_length.REPORT).read_text(encoding="utf-8")
    assert [line for line in report.splitlines() if line.startswith("## ")] == ["## ConditionalQA"]
    assert f"after the same rounding: {num(N_BLOCKS)} blocks of ConditionalQA compared." in report
    assert main(["share", "--out", str(out)]) == 0
    got = json.loads((out / share.SUMMARY).read_text(encoding="utf-8"))
    assert {r["dataset"] for r in got["settings"]} == {"conditionalqa"}


@pytest.mark.parametrize("seed", [True, 0.0, "0", None])
def test_a_seed_that_is_not_an_integer_is_refused(pilot, tmp_path, capsys, seed):
    out = copy_of(pilot[1], tmp_path)
    path = out / predict.SUMMARY
    pub = json.loads(path.read_text(encoding="utf-8"))
    pub["seed"] = seed  # 0.0 would draw as the pilot's seed 0 does, and True as the seed 1
    path.write_text(json.dumps(pub), encoding="utf-8")
    assert refusal(capsys, ["session-length", "--out", str(out)]) == (
        f"excerptbench: error: {path}: seed: expected an integer")
    assert no_outputs(out)


def test_the_report_takes_the_resamples_from_the_summary(measured):
    s = json.loads((measured[0] / session_length.SUMMARY).read_text(encoding="utf-8"))
    report = session_length.render(dict(s, resamples=123))
    assert report.count("from 123 resamples of the test documents") == 2 * len(DATASETS)
    assert f"from {num(RESAMPLES)} resamples" not in report


def close(got: object, want: object, path: str = "") -> int:
    """Assert that `got`, as a summary file holds it, is `want` up to the file's rounding to six significant
    digits; return how many values that compares."""
    if isinstance(want, dict):
        assert isinstance(got, dict) and sorted(got) == sorted(want), path
        return sum(close(got[k], want[k], f"{path}/{k}") for k in want)
    if isinstance(want, (list, tuple)):
        assert isinstance(got, list) and len(got) == len(want), path
        return sum(close(g, w, f"{path}/{i}") for i, (g, w) in enumerate(zip(got, want)))
    if isinstance(want, float):
        assert got == pytest.approx(want, rel=1e-5, abs=1e-12), path
    else:
        assert got == want and type(got) is type(want), path
    return 1


def recomputed_report(rows: List[dict], dataset: str) -> Tuple[dict, List[Tuple[dict, dict]]]:
    """The session-length report of `dataset` without its intervals, and each main-scenario setting with the
    mean cost of every policy there, recomputed from the rows from the definitions of the README: costs.read_cost
    prices each question in the true regime, and nothing else of the package is used."""
    passages = ("bm25-passages@4x1", "bm25-passages@4x2", "bm25-passages@4x3")
    profiles = ("haiku-5.5", "sonnet-5.5", "opus-5.5", "fable-5.2")
    regimes = [(c, t, a) for a in (150, 60, 400) for c in (5000, 50000, 150000) for t in (1, 10, 50)]
    fixed_policies = ("always whole", "always inner", "whole up to 1,200", "whole up to 4,000", "share rule 0.8")
    assumed = (1, 10, 20, 50)
    priced: Dict[tuple, float] = {}

    def price(reads: list, c: int, t: int, a: int, profile: str) -> float:
        key = (tuple(reads), c, t, a, profile)
        if key not in priced:
            priced[key] = costs.read_cost(list(reads), costs.Regime(c, t, a), costs.PROFILES[profile])
        return priced[key]

    def mean(xs: list) -> float:
        return math.fsum(xs) / len(xs)

    def questions(split: str, reader: str) -> List[dict]:
        return [r for r in rows if (r["dataset"], r["split"], r["reader"], r["variant"]) ==
                (dataset, split, reader, "question")]

    def inner_reads(r: dict) -> list:
        return list(r["call_tokens"]) + ([] if r["hit"] else [r["file_tokens"] - r["covered"]])

    def typical(outs: List[dict]) -> tuple:
        n = Counter(len(r["call_tokens"]) for r in outs)
        k = min(n, key=lambda x: (-n[x], x))
        same = [r for r in outs if len(r["call_tokens"]) == k]
        return [mean([float(r["call_tokens"][i]) for r in same]) for i in range(k)], mean(
            [float(r["covered"]) for r in same])

    def cuts(values: list, parts: int) -> list:
        xs, out = sorted(values), []
        for j in range(1, parts):
            if not out or xs[j * len(xs) // parts] != out[-1]:
                out.append(xs[j * len(xs) // parts])
        return out

    def miss(outs: List[dict]) -> float:
        return mean([0.0 if r["hit"] else 1.0 for r in outs])

    def share_of(r: dict) -> float:
        return sum(r["call_tokens"]) / r["file_tokens"]

    by_passage = {k: mean([price(inner_reads(r), 50000, 10, 150, "sonnet-5.5") for r in questions("train", k)])
                  for k in passages}
    readers = {"bm25-nodes@4": "bm25-nodes@4", "best passages": min(passages, key=lambda k: (by_passage[k], k)),
               "grep-2call": "grep-2call"}
    settings = []
    for inner, reader in readers.items():
        cal, test = questions("train", reader), questions("dev", reader)
        q = miss(cal)
        size_cuts, share_cuts = cuts([r["file_tokens"] for r in cal], 10), cuts([share_of(r) for r in cal], 5)
        groups: List[List[dict]] = [[] for _ in range(len(size_cuts) + 1)]
        bins: List[List[dict]] = [[] for _ in range(len(share_cuts) + 1)]
        for r in cal:
            groups[bisect.bisect_right(size_cuts, r["file_tokens"])].append(r)
            bins[bisect.bisect_right(share_cuts, share_of(r))].append(r)
        rule = [typical(g) + (miss(g),) if len(g) >= 30 else typical(cal) + (q,) for g in groups]
        bin_q = [miss(b) if len(b) >= 30 else q for b in bins]
        ordered = sorted(cal, key=lambda r: r["file_tokens"])
        thetas: Dict[tuple, int] = {}
        blind: Dict[tuple, bool] = {}

        def theta(*g: object) -> int:
            """The size up to which reading whole costs the calibration questions least (0: none), the smallest
            on a tie, in exact arithmetic."""
            if g not in thetas:
                best, low, run = 0, Fraction(0), Fraction(0)
                for i, r in enumerate(ordered):
                    run += Fraction(price([r["file_tokens"]], *g)) - Fraction(price(inner_reads(r), *g))
                    last = i + 1 == len(ordered) or ordered[i + 1]["file_tokens"] > r["file_tokens"]
                    if last and run < low:
                        best, low = r["file_tokens"], run
                thetas[g] = best
            return thetas[g]

        def blind_reads_whole(f: int, *g: object) -> bool:
            if (f,) + g not in blind:
                reads, covered, qq = rule[bisect.bisect_right(size_cuts, f)]
                partial = (1 - qq) * price(reads, *g) + qq * price(list(reads) + [max(f - covered, 0)], *g)
                blind[(f,) + g] = not partial < price([f], *g)
            return blind[(f,) + g]

        for profile in profiles:
            for c, t, a in regimes:
                g = (c, t, a, profile)
                whole = [price([r["file_tokens"]], *g) for r in test]
                part = [price(inner_reads(r), *g) for r in test]

                def pick(flags: list) -> float:
                    return mean([w if x else p for x, w, p in zip(flags, whole, part)])

                def break_even(q_of: object) -> float:
                    flags = []
                    for r in test:
                        qq = q_of(r)
                        partial = (1 - qq) * price(r["call_tokens"], *g) + qq * price(
                            list(r["call_tokens"]) + [r["file_tokens"] - r["covered"]], *g)
                        flags.append(not partial < price([r["file_tokens"]], *g))
                    return pick(flags)

                m = {"always whole": mean(whole), "always inner": mean(part),
                     "whole up to 1,200": pick([r["file_tokens"] <= 1200 for r in test]),
                     "whole up to 4,000": pick([r["file_tokens"] <= 4000 for r in test]),
                     "share rule 0.8": pick([sum(r["call_tokens"]) >= 0.8 * r["file_tokens"] for r in test]),
                     "break-even": break_even(lambda r: q),
                     "break-even, binned q": break_even(lambda r: bin_q[bisect.bisect_right(share_cuts, share_of(r))]),
                     "hindsight oracle": mean([min(w, p) for w, p in zip(whole, part)])}
                for told in ("told",) + assumed:
                    ga = (c, t if told == "told" else told, a, profile)
                    m[("tuned threshold", told)] = pick([r["file_tokens"] <= theta(*ga) for r in test])
                    m[("break-even, blind", told)] = pick([blind_reads_whole(r["file_tokens"], *ga) for r in test])
                m["tuned threshold"] = m[("tuned threshold", "told")]
                m["break-even, blind"] = m[("break-even, blind", "told")]
                settings.append(({"inner": inner, "profile": profile, "C": c, "T": t, "a": a}, m))
    covered = ("break-even, blind", "tuned threshold")
    variants = [(p, t) for p in covered for t in ("told",) + assumed]
    low = [min(m[k] for k in fixed_policies) for _, m in settings]
    excess = {k: [m[k] / lo - 1 for (_, m), lo in zip(settings, low)] for k in list(fixed_policies) + variants}
    report: dict = {"policies": list(covered), "assumed": list(assumed), "mean_T": 20,
                    "told_check": {"values": len(covered) * len(settings), "equal": True},
                    "costs": [dict(w, policy=p, cost=[m[(p, t)] for t in assumed]) for w, m in settings
                              for p in covered],
                    "max_excess": [], "max_excess_by_inner": [], "workload_fixed": [], "workload_variants": []}
    for k in variants:
        column = excess[k]
        n = column.index(max(column))
        report["max_excess"].append({"policy": k[0], "assumed": k[1], "max_excess": column[n], **settings[n][0],
                                     "mean_excess": mean(column), "above_a1_bar": sum(e > 0.05 for e in column)})
    for inner in readers:
        idx = [i for i, (w, _) in enumerate(settings) if w["inner"] == inner]
        report["max_excess_by_inner"] += [
            {"inner": inner, "policy": k[0], "assumed": k[1], "max_excess": max(excess[k][i] for i in idx)}
            for k in variants] + [{"inner": inner, "policy": k, "assumed": None,
                                   "max_excess": max(excess[k][i] for i in idx)} for k in fixed_policies]
    for inner in readers:
        for profile in profiles:
            idx = [i for i, (w, _) in enumerate(settings) if (w["inner"], w["profile"]) == (inner, profile)]
            fixed = [math.fsum(settings[i][1][k] for i in idx) for k in fixed_policies]
            b = min(range(len(fixed)), key=lambda n: (fixed[n], n))
            report["workload_fixed"].append({"inner": inner, "profile": profile, "fixed_cost": fixed,
                                             "best_fixed": fixed_policies[b],
                                             "per_regime_cost": math.fsum(low[i] for i in idx)})
            for k in variants:
                cost = math.fsum(settings[i][1][k] for i in idx)
                report["workload_variants"].append({"inner": inner, "profile": profile, "policy": k[0],
                                                    "assumed": k[1], "cost": cost, "excess": cost / fixed[b] - 1})
    return report, settings


def test_each_report_and_its_blocks_equal_a_recomputation_from_the_rows(measured):
    out = measured[0]
    s = json.loads((out / session_length.SUMMARY).read_text(encoding="utf-8"))
    rows = list(read_jsonl(out / retrieval.LINES))
    compared = 0
    for d in DATASETS:
        want, settings = recomputed_report(rows, d)
        got = dict(s["session_length"][d])
        for key in ("max_excess", "workload_variants"):  # the intervals are checked against confirm above
            got[key] = [{k: v for k, v in r.items() if k not in ("ci", "single_doc")} for r in got[key]]
        compared += close(got, want, d)
        compared += close([b for b in s["blocks"] if b["dataset"] == d],
                          [dict(w, dataset=d, cost=[m[k] for k in s["policies"]]) for w, m in settings], d)
    assert compared > 20000


def shared_by_hand(profile: str, c: int, t: int, a: int) -> float:
    """The ledger of the session with an empty read in exact arithmetic: the user message and a tool call, the
    empty result and the answer, and t later calls, each reading the previous prompt from the cache and writing
    the previous output and what it appends, times the tier factor when its prompt is above the threshold."""
    p = costs.PROFILES[profile]
    w, r, o = (Fraction(str(x)) for x in (p.w, p.r, p.o))
    limit, factor = p.tier if p.tier else (None, 1)
    prompt, previous, total = c, 0, Fraction(0)
    for append, out in [(50, a), (0, 200)] + [(100, 100)] * t:
        read, write = prompt, previous + append
        prompt = read + write
        total += (r * read + w * write + o * out) * (factor if limit is not None and prompt > limit else 1)
        previous = out
    return float(total)


def recomputed_share(s: dict) -> dict:
    """The results of share_summary.json recomputed from a session-length summary as its file holds it."""
    policies, blind = s["policies"], s["price_blind"]

    def median(xs: list) -> float:
        xs, n = sorted(xs), len(xs)
        return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2

    def first_max(xs: list) -> int:
        return xs.index(max(xs))

    at = ("profile", "C", "T", "a")
    out: Dict[str, list] = {key: [] for key in ("settings", "read_share", "read_share_by_C", "largest_excess",
                                                 "reference", "session_length", "workload")}
    rows = []
    for b in s["blocks"]:
        shared = shared_by_hand(b["profile"], b["C"], b["T"], b["a"])
        best = min(b["cost"][policies.index(k)] for k in blind)
        rows.append(dict({k: b[k] for k in ("dataset",) + confirm.SETTING}, shared=shared, best_fixed_cost=best,
                         read_share=best / (shared + best), on_read=[x / best - 1 for x in b["cost"]],
                         on_session=[(x - best) / (shared + best) for x in b["cost"]]))
    out["settings"] = rows
    for d in dict.fromkeys(r["dataset"] for r in rows):
        mine = [r for r in rows if r["dataset"] == d]
        costs_of = [b["cost"] for b in s["blocks"] if b["dataset"] == d]
        shares = [r["read_share"] for r in mine]
        out["read_share"].append(dict({k: mine[first_max(shares)][k] for k in confirm.SETTING}, dataset=d,
                                      settings=len(shares), min=min(shares), median=median(shares),
                                      max=max(shares)))
        for c in dict.fromkeys(r["C"] for r in mine):
            xs = [r["read_share"] for r in mine if r["C"] == c]
            out["read_share_by_C"].append({"dataset": d, "C": c, "settings": len(xs), "min": min(xs),
                                           "median": median(xs), "max": max(xs)})
        report = s["session_length"][d]
        assumed = report["assumed"]
        records = {(tuple(r[k] for k in confirm.SETTING), r["policy"]): r["cost"] for r in report["costs"]}
        for inner in dict.fromkeys(r["inner"] for r in mine):
            idx = [i for i, r in enumerate(mine) if r["inner"] == inner]

            def largest(on_read: list, on_session: list) -> dict:
                i, j = idx[first_max(on_read)], idx[first_max(on_session)]
                return {"on_read": dict({k: mine[i][k] for k in at}, excess=max(on_read)),
                        "on_session": dict({k: mine[j][k] for k in at}, excess=max(on_session))}

            fixed = {}
            for n, policy in enumerate(policies):
                fixed[policy] = dict(largest([mine[i]["on_read"][n] for i in idx],
                                             [mine[i]["on_session"][n] for i in idx]),
                                     dataset=d, inner=inner, policy=policy)
                out["largest_excess"].append(fixed[policy])
            ref = [i for i in idx if (mine[i]["profile"], mine[i]["C"], mine[i]["T"], mine[i]["a"]) ==
                   ("sonnet-5.5", 50000, 10, 150)]
            if ref:
                r, cost = mine[ref[0]], costs_of[ref[0]]
                name = next(k for k in blind if cost[policies.index(k)] == r["best_fixed_cost"])
                out["reference"].append(dict(r, best_fixed=name, cost=cost))
            for policy in report["policies"]:
                for t in ["told"] + assumed:
                    xs = [costs_of[i][policies.index(policy)] if t == "told" else
                          records[(tuple(mine[i][k] for k in confirm.SETTING), policy)][assumed.index(t)]
                          for i in idx]
                    bests = [(mine[i]["best_fixed_cost"], mine[i]["shared"]) for i in idx]
                    out["session_length"].append(dict(largest(
                        [x / best - 1 for x, (best, _) in zip(xs, bests)],
                        [(x - best) / (shared + best) for x, (best, shared) in zip(xs, bests)]),
                        dataset=d, inner=inner, policy=policy, assumed=t))
            out["session_length"] += [dict(fixed[k], assumed=None) for k in blind]
        for inner, profile in dict.fromkeys((r["inner"], r["profile"]) for r in mine):
            shared = math.fsum(r["shared"] for r in mine if (r["inner"], r["profile"]) == (inner, profile))
            wf = next(w for w in report["workload_fixed"] if (w["inner"], w["profile"]) == (inner, profile))
            best = wf["fixed_cost"][blind.index(wf["best_fixed"])]
            items = [(k, None, x) for k, x in zip(blind, wf["fixed_cost"])] + [
                (share.PICK, None, wf["per_regime_cost"])] + [
                (w["policy"], w["assumed"], w["cost"]) for policy in report["policies"] for t in ["told"] + assumed
                for w in report["workload_variants"]
                if (w["inner"], w["profile"], w["policy"], w["assumed"]) == (inner, profile, policy, t)]
            out["workload"] += [{"dataset": d, "inner": inner, "profile": profile, "shared": shared,
                                 "best_fixed": wf["best_fixed"], "best_fixed_cost": best,
                                 "read_share": best / (shared + best), "policy": policy, "assumed": t, "cost": x,
                                 "on_read": x / best - 1, "on_session": (x - best) / (shared + best)}
                                for policy, t, x in items]
    return dict(out, policies=policies, price_blind=blind)


def test_share_on_the_directory_equals_a_recomputation_from_the_summary(measured, tmp_path):
    out = tmp_path / "out"
    shutil.copytree(measured[0], out)
    assert main(["share", "--out", str(out)]) == 0
    s = json.loads((out / session_length.SUMMARY).read_text(encoding="utf-8"))
    want = dict(recomputed_share(s), source={"file": session_length.SUMMARY,
                                             "sha256": digest(out / session_length.SUMMARY)})
    assert close(json.loads((out / share.SUMMARY).read_text(encoding="utf-8")), want) > 20000


# ---------------------------------------------------------------- 14. rows without the evaluation split

def test_rows_without_a_question_of_the_evaluation_split_are_refused(pilot, tmp_path, capsys):
    out = tmp_path / "out"
    out.mkdir()
    lines = out / retrieval.LINES
    write_jsonl(lines, [r for r in read_jsonl(pilot[1] / retrieval.LINES) if r["split"] == "train"])
    assert main(["predict", "--out", str(out)]) == 0
    assert refusal(capsys, ["session-length", "--out", str(out)]) == (
        f"excerptbench: error: {lines}: no dataset has a question of the evaluation split, dev")
    assert no_outputs(out)
