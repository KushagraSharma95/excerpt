"""The whole pipeline on synthetic data: outputs, fields, determinism, CLI checks."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from ogbench import predict, simulate
from ogbench.__main__ import main
from ogbench.files import read_jsonl

FIELDS = {"qid", "doc_id", "dataset", "split", "variant", "reader", "file_tokens", "tokens",
          "call_tokens", "whole", "tool_calls", "hit", "strict", "has_strict"}


@pytest.fixture
def quick_stages(monkeypatch):
    monkeypatch.setattr(predict, "RESAMPLES", 200)
    monkeypatch.setattr(simulate, "C_VALUES", (5000, 50000))
    monkeypatch.setattr(simulate, "T_VALUES", (1, 10))
    monkeypatch.setattr(simulate, "A_VALUES", (150,))
    monkeypatch.setattr(simulate, "CHECK_F", (4000,))
    monkeypatch.setattr(simulate, "ONLINE_GRID", {
        "C": (5000, 150000), "F": (1200, 16000), "P": (800,), "a": (150,),
        "K": (1, 3), "s": (1, 5), "T_end": (1, 10)})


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
    assert set(manifest["stages"]) == {"retrieval", "predict", "simulate", "report"}
    assert manifest["stages"]["retrieval"]["args"]["seed"] == 7

    rows = list(read_jsonl(outs[0] / "retrieval.jsonl"))
    assert rows and all(set(r) == FIELDS for r in rows)
    assert all(r["hit"] for r in rows if r["reader"] in ("whole", "oracle-evidence"))
    assert all(r["hit"] for r in rows if r["strict"])
    assert {r["variant"] for r in rows if r["dataset"] == "conditionalqa"} == {"question", "scenario+question"}

    summary = (outs[0] / "summary.md").read_text()
    for heading in ("## Questions included", "## Evidence recall on the test split", "## Reading policies",
                    "## Calibration", "## Predicted cost per question, middle regime",
                    "## Break-even against each other policy", "## Regret across regimes",
                    "## Cost model checks", "## Repeated lookups in one file"):
        assert heading in summary
    assert "\u2014" not in summary and "\u2013" not in summary
    sim = json.loads((outs[0] / "simulate_summary.json").read_text())
    assert sim["ledger_check"]["mismatches"] == 0
    points = 2 * 2 * 1 * 1 * 2 * 2  # C, F, P, a, s, T_end of the small grid
    assert sim["first_read"]["points"] == 4 * points and sim["online"]["points"] == 4 * points * 2
    pred = json.loads((outs[0] / "predict_summary.json").read_text())
    others = sorted(set(pred["policies"]) - {"break-even", "hindsight oracle"})
    assert pred["blocks"] and all(sorted(b["be_minus"]) == others for b in pred["blocks"])
    assert len(pred["regret"]) == 2 * 3 * 4 * 2  # datasets, inner readers, profiles, regime sets

    assert main(["pilot", "--data", str(data_dir), "--out", str(outs[1]), "--seed", "8"]) == 0
    assert (outs[0] / "retrieval.jsonl").read_bytes() == (outs[1] / "retrieval.jsonl").read_bytes()
    assert (outs[0] / "retrieval_summary.json").read_bytes() != (outs[1] / "retrieval_summary.json").read_bytes()


def test_limit_takes_the_first_questions_of_each_split(data_dir: Path, tmp_path: Path):
    out = tmp_path / "out"
    assert main(["retrieval", "--data", str(data_dir), "--out", str(out), "--limit", "2"]) == 0
    summary = json.loads((out / "retrieval_summary.json").read_text())
    for dataset in summary["exclusions"].values():
        assert [split["total"] for split in dataset.values()] == [2, 2]


def test_cli_checks_its_arguments(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("OGBENCH_DATA", raising=False)
    with pytest.raises(SystemExit):
        main(["retrieval", "--out", str(tmp_path)])
    with pytest.raises(SystemExit):
        main(["retrieval", "--data", str(tmp_path), "--limit", "0"])
    with pytest.raises(SystemExit):
        main(["nonsense"])
