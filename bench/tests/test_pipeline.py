"""The whole pipeline on synthetic data: outputs, key numbers against a reference, CLI checks."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from excerptbench import predict, simulate
from excerptbench.__main__ import main
from excerptbench.costs import PROFILES, Call, Regime, bill
from excerptbench.files import read_jsonl

FIELDS = {"qid", "doc_id", "dataset", "split", "variant", "reader", "file_tokens", "tokens", "covered",
          "call_tokens", "whole", "tool_calls", "hit", "strict", "any", "coverage", "has_strict",
          "text_only"}


@pytest.fixture
def quick_stages(monkeypatch):
    monkeypatch.setattr(predict, "RESAMPLES", 200)
    monkeypatch.setattr(simulate, "C_VALUES", (5000, 50000))
    monkeypatch.setattr(simulate, "CHECK_C", (5000, 95000))
    monkeypatch.setattr(simulate, "T_VALUES", (1, 10))
    monkeypatch.setattr(simulate, "A_VALUES", (150,))
    monkeypatch.setattr(simulate, "CHECK_F", (4000,))
    monkeypatch.setattr(simulate, "ONLINE_GRID", {
        "C": (5000, 150000), "F": (1200, 16000), "P": (800,), "a": (150,),
        "K": (1, 3), "s": (1, 5), "T_end": (1, 10)})


def ledger(reads, g, p):
    """Net cost of a read on the per-call ledger, sessions built here."""
    def calls(rs):
        out = [Call(g.u, g.a)] + [Call(x, g.ans if i == len(rs) - 1 else g.a) for i, x in enumerate(rs)]
        return out + [Call(g.d, g.e)] * g.t
    return float(bill(calls(list(reads)), p, g.c0).total - bill(calls([0]), p, g.c0).total)


def test_pilot_outputs_are_complete_and_deterministic(data_dir: Path, tmp_path: Path, quick_stages):
    outs = [tmp_path / "one", tmp_path / "two"]
    for out in outs:
        assert main(["pilot", "--data", str(data_dir), "--out", str(out), "--seed", "7"]) == 0
    names = sorted(p.name for p in outs[0].iterdir())
    assert names == ["manifest.json", "predict_summary.json", "retrieval.jsonl",
                     "retrieval_summary.json", "simulate_summary.json", "summary.md"]
    for name in names:
        if name != "manifest.json":
            assert (outs[0] / name).read_bytes() == (outs[1] / name).read_bytes(), name

    manifest = json.loads((outs[0] / "manifest.json").read_text())
    assert {k: v["args"] for k, v in manifest["stages"].items()} == {
        "retrieval": {"data": str(data_dir), "limit": None, "seed": 7}, "predict": {"seed": 7},
        "simulate": {}, "report": {}}

    rows = list(read_jsonl(outs[0] / "retrieval.jsonl"))
    assert rows and all(set(r) == FIELDS for r in rows)
    assert all(r["hit"] and r["any"] and r["coverage"] == 1 for r in rows
               if r["reader"] in ("whole", "oracle-evidence"))
    assert all(r["covered"] == r["file_tokens"] for r in rows if r["reader"] == "whole")
    assert all(r["covered"] is None for r in rows if r["reader"] == "oracle-evidence")
    assert all(0 <= r["covered"] <= r["file_tokens"] for r in rows if r["reader"] != "oracle-evidence")
    assert all(r["hit"] for r in rows if r["strict"]) and all(r["any"] for r in rows if r["hit"])
    assert {r["variant"] for r in rows if r["dataset"] == "conditionalqa"} == {"question", "scenario+question"}

    summary = (outs[0] / "summary.md").read_text()
    for heading in ("## Questions included", "### Table and figure evidence",
                    "## Evidence recall on the test split", "### Text-only questions, test split",
                    "### Delivered and covered tokens, test split", "## Reading policies",
                    "## Calibration", "## Predicted cost per question, middle regime",
                    "## Break-even against each other policy", "## Regret across regimes",
                    "## Sensitivity: lenient hits", "## Sensitivity: whole-file follow-up",
                    "## Cost model checks", "## Repeated lookups in one file"):
        assert heading in summary
    assert "\u2014" not in summary and "\u2013" not in summary
    sim = json.loads((outs[0] / "simulate_summary.json").read_text())
    lc = sim["ledger_check"]
    assert lc["mismatches"] == 0 and lc["straddling"] > 0 and lc["above"] == 0
    assert lc["cases"] == lc["below"] + lc["straddling"]
    points = 2 * 2 * 1 * 1 * 2 * 2  # C, F, P, a, s, T_end of the small grid
    assert sim["first_read"]["points"] == 4 * points and sim["online"]["points"] == 4 * points * 2
    pred = json.loads((outs[0] / "predict_summary.json").read_text())
    others = sorted(set(pred["policies"]) - {"break-even", "hindsight oracle"})
    assert pred["blocks"] and all(sorted(b["be_minus"]) == others for b in pred["blocks"])
    assert len(pred["regret"]) == 2 * 3 * 4 * 2  # datasets, inner readers, profiles, regime sets

    assert main(["pilot", "--data", str(data_dir), "--out", str(outs[1]), "--seed", "8"]) == 0
    assert (outs[0] / "retrieval.jsonl").read_bytes() == (outs[1] / "retrieval.jsonl").read_bytes()
    assert (outs[0] / "retrieval_summary.json").read_bytes() != (outs[1] / "retrieval_summary.json").read_bytes()


def test_key_numbers_match_a_reference_computed_from_the_rows(data_dir: Path, tmp_path: Path, quick_stages):
    out = tmp_path / "out"
    assert main(["pilot", "--data", str(data_dir), "--out", str(out)]) == 0
    rows = list(read_jsonl(out / "retrieval.jsonl"))
    ret = json.loads((out / "retrieval_summary.json").read_text())
    pred = json.loads((out / "predict_summary.json").read_text())

    def sel(dataset, split, reader):
        return [r for r in rows if r["dataset"] == dataset and r["split"] == split
                and r["variant"] == "question" and r["reader"] == reader]

    # Exclusions of the hand-written QASPER entry: one each of unanswerable, tables or
    # figures only, no evidence and not found, among the dev questions.
    dev = ret["exclusions"]["qasper"]["dev"]
    assert (dev["unanswerable"], dev["tables or figures only"], dev["no evidence"],
            dev["evidence not found"]) == (1, 1, 1, 1)
    assert ret["evidence_handling"]["qasper"]["dev"]["kept_set_lost_floats"] == 1  # q-hit
    for dataset in ("qasper", "conditionalqa"):
        for reader in ("bm25-nodes@4", "grep-2call"):
            mine = sel(dataset, "dev", reader)
            rec = next(r for r in ret["summary"] if r["dataset"] == dataset and r["split"] == "dev"
                       and r["variant"] == "question" and r["subset"] == "all" and r["reader"] == reader)
            assert rec["n"] == len(mine)
            assert rec["recall"] == pytest.approx(sum(r["hit"] for r in mine) / len(mine), rel=1e-5)
            assert rec["any_recall"] == pytest.approx(sum(r["any"] for r in mine) / len(mine), rel=1e-5)
            assert rec["covered_mean"] == pytest.approx(sum(r["covered"] for r in mine) / len(mine), rel=1e-5)
            text = next(r for r in ret["summary"] if r["dataset"] == dataset and r["split"] == "dev"
                        and r["variant"] == "question" and r["subset"] == "text only" and r["reader"] == reader)
            assert text["n"] == sum(r["text_only"] for r in mine)

        # Middle regime at sonnet-5.5, main scenario: always whole, always inner and the
        # oracle, each priced here on the ledger; the miss reads the file text not covered.
        g, p = Regime(50000, 10, 150), PROFILES["sonnet-5.5"]
        mine = sel(dataset, "dev", "bm25-nodes@4")
        whole = [ledger([r["file_tokens"]], g, p) for r in mine]
        inner = [ledger(r["call_tokens"] + ([] if r["hit"] else [r["file_tokens"] - r["covered"]]), g, p)
                 for r in mine]
        b = next(b for b in pred["blocks"] if b["dataset"] == dataset and b["inner"] == "bm25-nodes@4"
                 and b["profile"] == "sonnet-5.5" and (b["C"], b["T"], b["a"]) == (50000, 10, 150))
        pol = pred["policies"]
        assert b["cost"][pol.index("always whole")] == pytest.approx(sum(whole) / len(mine), rel=1e-5)
        assert b["cost"][pol.index("always inner")] == pytest.approx(sum(inner) / len(mine), rel=1e-5)
        assert b["cost"][pol.index("hindsight oracle")] == pytest.approx(
            sum(min(x, y) for x, y in zip(whole, inner)) / len(mine), rel=1e-5)
        cal = sel(dataset, "train", "bm25-nodes@4")
        c = next(c for c in pred["calibration"] if c["dataset"] == dataset and c["inner"] == "bm25-nodes@4")
        assert c["miss_rate"] == pytest.approx(sum(not r["hit"] for r in cal) / len(cal), rel=1e-5)
        lenient = next(c for c in pred["sensitivity"][0]["calibration"]
                       if c["dataset"] == dataset and c["inner"] == "bm25-nodes@4")
        assert lenient["miss_rate"] == pytest.approx(sum(not r["any"] for r in cal) / len(cal), rel=1e-5)


def test_limit_takes_the_first_questions_of_each_split(data_dir: Path, tmp_path: Path):
    out = tmp_path / "out"
    assert main(["retrieval", "--data", str(data_dir), "--out", str(out), "--limit", "2"]) == 0
    summary = json.loads((out / "retrieval_summary.json").read_text())
    for dataset in summary["exclusions"].values():
        assert [split["total"] for split in dataset.values()] == [2, 2]


def test_cli_checks_its_arguments(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("EXCERPTBENCH_DATA", raising=False)
    with pytest.raises(SystemExit):
        main(["retrieval", "--out", str(tmp_path)])
    with pytest.raises(SystemExit):
        main(["retrieval", "--data", str(tmp_path), "--limit", "0"])
    with pytest.raises(SystemExit):
        main(["nonsense"])


def error_of(capsys, argv):
    capsys.readouterr()
    status = main(argv)
    err = capsys.readouterr().err.strip().splitlines()
    return status, err


def test_input_problems_end_in_one_line_errors(data_dir: Path, tmp_path: Path, capsys):
    out = str(tmp_path / "out")
    status, err = error_of(capsys, ["retrieval", "--data", str(tmp_path / "nowhere"), "--out", out])
    assert status == 2 and len(err) == 1 and "no data directory" in err[0]
    afile = tmp_path / "afile"
    afile.write_text("x")
    status, err = error_of(capsys, ["retrieval", "--data", str(afile), "--out", out])
    assert status == 2 and len(err) == 1 and "is not a directory" in err[0]
    status, err = error_of(capsys, ["predict", "--out", out])
    assert status == 2 and len(err) == 1 and "retrieval.jsonl: not found" in err[0]
    status, err = error_of(capsys, ["report", "--out", out])
    assert status == 2 and len(err) == 1 and "missing retrieval_summary.json" in err[0]
    # A truncated data file names the file.
    bad = tmp_path / "bad"
    shutil.copytree(data_dir, bad)
    path = bad / "qasper" / "qasper-train-v0.3.json"
    path.write_text(path.read_text()[:100])
    status, err = error_of(capsys, ["retrieval", "--data", str(bad), "--out", out])
    assert status == 2 and len(err) == 1 and "qasper-train-v0.3.json: not valid JSON" in err[0]
    # A truncated retrieval.jsonl names the file and the line.
    Path(out, "retrieval.jsonl").write_text('{"a": 1}\n{"b"', encoding="utf-8")
    status, err = error_of(capsys, ["predict", "--out", out])
    assert status == 2 and len(err) == 1 and "retrieval.jsonl: line 1: missing" in err[0]


def test_report_refuses_to_mix_runs(data_dir: Path, tmp_path: Path, quick_stages, capsys):
    one, two = tmp_path / "one", tmp_path / "two"
    assert main(["pilot", "--data", str(data_dir), "--out", str(one)]) == 0
    assert main(["retrieval", "--data", str(data_dir), "--out", str(two), "--limit", "3"]) == 0
    shutil.copy(one / "predict_summary.json", two / "predict_summary.json")
    shutil.copy(one / "simulate_summary.json", two / "simulate_summary.json")
    status, err = error_of(capsys, ["report", "--out", str(two)])
    assert status == 2 and len(err) == 1 and "was not computed from the retrieval.jsonl" in err[0]
    assert not (two / "summary.md").exists()
    (one / "simulate_summary.json").unlink()
    status, err = error_of(capsys, ["report", "--out", str(one)])
    assert status == 2 and "missing simulate_summary.json" in err[0]
    (one / "predict_summary.json").write_text("{", encoding="utf-8")
    shutil.copy(two / "simulate_summary.json", one / "simulate_summary.json")
    status, err = error_of(capsys, ["report", "--out", str(one)])
    assert status == 2 and len(err) == 1 and "predict_summary.json: not valid JSON" in err[0]
