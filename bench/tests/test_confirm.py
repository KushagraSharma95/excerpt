"""The confirm stage on synthetic data only: a full run, each refusal, the order of the checks, the
hypotheses at their bars, max excess and its interval against independent computations, the token
scale and replay mode."""
from __future__ import annotations

import builtins
import copy
import hashlib
import io
import json
import math
import os
import random
import re
import shutil
import subprocess
from pathlib import Path
from typing import List

import pytest

from conftest import QASPER_ENTRY, make_qasper, write_live_data
from ogbench import confirm, costs, predict, readers, retrieval
from ogbench import datasets as ds
from ogbench.__main__ import PILOT, STAGES, _code_state, main
from ogbench.files import InputError, clean, read_jsonl
from ogbench.report import ci, num, pct
from ogbench.stats import Bootstrap
from test_hygiene import FORBIDDEN

RESAMPLES = 200  # as quick_stages in test_pipeline.py
OUTPUTS = (confirm.ROWS, confirm.SUMMARY, confirm.REPORT)
N_BLOCKS = len(predict.INNER) * len(costs.CACHED) * len(predict.regimes())
HYPOTHESES = {
    "A1": {"policy": "break-even, blind", "max_excess_at_most": 0.05},
    "A2": {"policies": ["always whole", "always inner", "whole up to 1,200", "whole up to 4,000",
                        "share rule 0.8"], "max_excess_at_least": 0.25},
    "A3": {"reader": "bm25-nodes@4", "recall_upper_below": 0.8},
    "A4": {"policy": "break-even, blind", "against": "tuned threshold", "max_excess_gap_at_most": 0.01},
}
SPLITS = {"datasets": ("qasper",), "calibration_split": "train", "test_split": "test"}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def loaded_counts(data: Path, split: str) -> dict:
    """Documents, questions and kept questions of a QASPER split, counted here from the loader."""
    sp = ds.load("qasper", data, split)
    kept = sum(ds.prepare(q, ds.canon(sp.docs[q.doc_id].markdown))[0] is not None for q in sp.questions)
    return {"documents": len(sp.docs), "questions": len(sp.questions), "kept": kept}


def bars_for(data: Path, pilot: Path, test_split: str = "test", **changes) -> dict:
    """The content of a bars file that fits the data and the pilot summary."""
    bars = {"version": 1, "dataset": "qasper", "calibration_split": "train", "test_split": test_split,
            "seed": 0,
            "inputs": {"calibration_file_sha256": digest(confirm.data_file(data, "train")),
                       "test_file_sha256": digest(confirm.data_file(data, test_split)),
                       "pilot_predict_summary_sha256": digest(pilot)},
            "expected": loaded_counts(data, test_split), "bars": copy.deepcopy(HYPOTHESES),
            "token_scale": 1.15}
    bars.update(changes)
    return bars


def qasper_record(records: List[dict], **match) -> dict:
    """The first QASPER record that has every value in `match`."""
    return next(r for r in records if r["dataset"] == "qasper" and all(r[k] == v for k, v in match.items()))


class Setup:
    """A test's own copy of the synthetic data and of the pilot's predict summary."""

    def __init__(self, data: Path, pilot: Path, root: Path):
        self.data, self.pilot = root / "data", root / predict.SUMMARY
        self.bars, self.out = root / "bars.json", root / "out"
        shutil.copytree(data, self.data)
        shutil.copy(pilot, self.pilot)

    def bars_file(self, content: object) -> str:
        """Write the bars file (text as it is, anything else as JSON) and return its SHA-256."""
        text = content if isinstance(content, str) else json.dumps(content, indent=1)
        self.bars.write_text(text, encoding="utf-8")
        return digest(self.bars)

    def argv(self, sha: str, *extra: str) -> List[str]:
        return ["confirm", "--data", str(self.data), "--out", str(self.out), "--bars", str(self.bars),
                "--bars-sha256", sha, "--pilot", str(self.pilot), *extra]

    def no_outputs(self) -> bool:
        return not any((self.out / name).exists() for name in OUTPUTS)

    def edit_pilot(self, bars: dict, edit) -> None:
        """Change the pilot summary and give the bars file its new digest, so that only the edit differs."""
        pub = json.loads(self.pilot.read_text(encoding="utf-8"))
        edit(pub)
        self.pilot.write_text(json.dumps(pub), encoding="utf-8")
        bars["inputs"]["pilot_predict_summary_sha256"] = digest(self.pilot)


@pytest.fixture(scope="module")
def pilot(tmp_path_factory):
    """Synthetic data with a QASPER test split, and the predict summary of a pilot run over it."""
    root = tmp_path_factory.mktemp("pilot")
    data = write_live_data(root / "data")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(predict, "RESAMPLES", RESAMPLES)
        for stage in ("retrieval", "predict"):
            assert main([stage, "--data", str(data), "--out", str(root / "out")]) == 0
    return data, root / "out" / predict.SUMMARY


@pytest.fixture(scope="module")
def confirmed(pilot, tmp_path_factory):
    """A completed run on consistent inputs: its output directory, bars and bars file."""
    data, summary = pilot
    root = tmp_path_factory.mktemp("confirmed")
    bars, path = bars_for(data, summary), root / "bars.json"
    path.write_text(json.dumps(bars, indent=1), encoding="utf-8")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(predict, "RESAMPLES", RESAMPLES)
        assert main(["confirm", "--data", str(data), "--out", str(root / "out"), "--bars", str(path),
                     "--bars-sha256", digest(path), "--pilot", str(summary)]) == 0
    return root / "out", bars, path


@pytest.fixture(autouse=True)
def few_resamples(monkeypatch):
    monkeypatch.setattr(predict, "RESAMPLES", RESAMPLES)


@pytest.fixture
def setup(pilot, tmp_path) -> Setup:
    return Setup(*pilot, tmp_path)


def refusal(capsys, argv: List[str]) -> str:
    """The one-line error of a run that must end with status 2."""
    capsys.readouterr()
    status = main(argv)
    err = capsys.readouterr().err.strip().splitlines()
    assert status == 2 and len(err) == 1, err
    return err[0]


# ---------------------------------------------------------------- 1. a full run

def test_a_run_on_consistent_inputs_is_complete_and_deterministic(pilot, confirmed, tmp_path):
    data, summary_path = pilot
    one, bars, bars_path = confirmed
    sha = digest(bars_path)
    two = tmp_path / "two"
    assert main(["confirm", "--data", str(data), "--out", str(two), "--bars", str(bars_path),
                 "--bars-sha256", sha.upper(), "--pilot", str(summary_path)]) == 0
    assert sorted(p.name for p in one.iterdir()) == sorted(OUTPUTS + ("manifest.json",))
    for name in OUTPUTS:
        assert (one / name).read_bytes() == (two / name).read_bytes(), name

    manifest = json.loads((one / "manifest.json").read_text())
    assert set(manifest["stages"]) == {"confirm"} and "inputs" not in manifest
    stage = manifest["stages"]["confirm"]
    assert stage["args"] == {"data": str(data), "bars": str(bars_path), "bars_sha256": sha,
                             "pilot": str(summary_path)}
    frozen = [bars_path, summary_path, confirm.data_file(data, "train"), confirm.data_file(data, "test")]
    assert stage["inputs"] == {str(f): digest(f) for f in frozen}
    assert set(stage["code"]) == {"commit", "clean"}
    assert manifest["outputs"] == {name: digest(one / name) for name in OUTPUTS}

    s = json.loads((one / confirm.SUMMARY).read_text())
    assert s["bars"] == bars and s["bars_sha256"] == sha and s["seed"] == 0
    assert s["inputs"] == bars["inputs"] and s["test_counts"] == bars["expected"]
    assert s["rows_sha256"] == digest(one / confirm.ROWS) and "replay" not in s
    assert len(s["blocks"]) == N_BLOCKS
    assert s["calibration_check"]["equal"] is True and s["calibration_check"]["values"] > N_BLOCKS
    assert [h["id"] for h in s["hypotheses"]] == list(HYPOTHESES)
    assert [h["bar"] for h in s["hypotheses"]] == list(HYPOTHESES.values())
    assert all(isinstance(h["passed"], bool) for h in s["hypotheses"])
    assert set(s["exclusions"]["qasper"]) == set(s["evidence_handling"]["qasper"]) == {"train", "test"}
    assert [r["policy"] for r in s["max_excess"]] == list(predict.POLICIES)
    assert all((r["ci"] is None) == (r["policy"] == predict.ORACLE) for r in s["max_excess"])
    assert all(r["ci"][0] <= r["ci"][1] and r["single_doc"] is False for r in s["max_excess"] if r["ci"])
    assert {r["split"] for r in s["recall"]} == {"train", "test"}
    kept = bars["expected"]["kept"]
    assert s["comparisons"] and all(c["dataset"] == "qasper" and c["n"] == kept for c in s["comparisons"])
    assert [sc["name"] for sc in s["sensitivity"]] == [sc.name for sc in predict.SENSITIVITY]
    ts = s["token_scale"]
    assert ts["scale"] == 1.15 and ts["regret"] != s["regret"]
    assert [q["id"] for q in ts["quantities"]] == ["A1", "A2", "A4"]
    assert all(q["bar"] is None for q in ts["quantities"])

    rows = list(read_jsonl(one / confirm.ROWS))
    pilot_rows = list(read_jsonl(summary_path.parent / "retrieval.jsonl"))
    assert all(set(r) == set(pilot_rows[0]) for r in rows)
    assert {(r["dataset"], r["split"]) for r in rows} == {("qasper", "train"), ("qasper", "test")}
    assert [r for r in rows if r["split"] == "train"] == [
        r for r in pilot_rows if r["dataset"] == "qasper" and r["split"] == "train"]

    report = (one / confirm.REPORT).read_text(encoding="utf-8")
    for heading in ("## What was run", "## Frozen inputs", "## Hypotheses", "## Calibration check",
                    "## Max excess per policy", "## Evidence recall on the test split", "### By file size",
                    "## Sensitivity: lenient hits", "## Sensitivity: whole-file follow-up",
                    "## Token-scale check"):
        assert heading in report
    assert "## Replay" not in report and "not metered" in report
    for h in s["hypotheses"]:
        row = next(line for line in report.splitlines() if line.startswith(f"| {h['id']} |"))
        assert row.endswith("| PASS |" if h["passed"] else "| FAIL |")
    assert all(d in report for d in [sha] + list(bars["inputs"].values()))
    assert chr(0x2013) not in report and chr(0x2014) not in report
    assert not any(p.search(report) for p in FORBIDDEN)


# ---------------------------------------------------------------- 2. refusals

def test_a_wrong_malformed_or_missing_bars_file_digest_is_refused(setup, capsys):
    setup.bars_file(bars_for(setup.data, setup.pilot))
    err = refusal(capsys, setup.argv("0" * 64))
    assert f"{setup.bars}: SHA-256 is {digest(setup.bars)}, but --bars-sha256 gives {'0' * 64}" in err
    for bad in ("0" * 63, "0" * 65, "g" * 64, ""):
        assert f"--bars-sha256 {bad!r}: expected 64 hex digits" in refusal(capsys, setup.argv(bad))
    setup.bars.unlink()
    assert f"{setup.bars}: not found" in refusal(capsys, setup.argv("0" * 64))
    assert setup.no_outputs()


def test_an_invalid_bars_file_is_refused_naming_the_key(setup, capsys):
    bars = bars_for(setup.data, setup.pilot)
    bars["bars"]["A1"]["policy"] = "always cheapest"
    err = refusal(capsys, setup.argv(setup.bars_file(bars)))
    assert f"{setup.bars}: bars.A1.policy: unknown policy 'always cheapest'" in err
    del bars["bars"]["A1"]
    assert "bars: missing key A1" in refusal(capsys, setup.argv(setup.bars_file(bars)))
    assert "not valid JSON" in refusal(capsys, setup.argv(setup.bars_file("{")))
    assert setup.no_outputs()


GOOD = {"version": 1, "dataset": "qasper", "calibration_split": "train", "test_split": "test", "seed": 0,
        "inputs": {k: "a" * 64 for k in confirm.INPUT_KEYS},
        "expected": {"documents": 416, "questions": 1451, "kept": 1310},
        "bars": HYPOTHESES, "token_scale": 1.15}
DROP = object()


@pytest.mark.parametrize("path, value, message", [
    (("seed",), DROP, "top level: missing key seed"),
    (("colour",), "blue", "top level: unknown key colour"),
    (("version",), 2, "version: must be 1"),
    (("version",), True, "version: must be 1"),
    (("dataset",), "quality", "dataset: must be qasper"),
    (("calibration_split",), "test", "calibration_split: must be train"),
    (("test_split",), "validation", "test_split: must be one of train, dev, test"),
    (("test_split",), "train", "test_split: must differ from calibration_split"),
    (("seed",), -1, "seed: expected an integer of at least 0"),
    (("seed",), 0.0, "seed: expected an integer of at least 0"),
    (("inputs",), [], "inputs: expected an object"),
    (("inputs", "test_file_sha256"), "a" * 63, "inputs.test_file_sha256: expected 64 hex digits"),
    (("inputs", "test_file_sha256"), 7, "inputs.test_file_sha256: expected 64 hex digits"),
    (("inputs", "test_sha"), "a" * 64, "inputs: unknown key test_sha"),
    (("expected", "documents"), "416", "expected.documents: expected an integer of at least 1"),
    (("expected", "kept"), 0, "expected.kept: expected an integer of at least 1"),
    (("expected", "kept"), 1452, "expected.kept: exceeds expected.questions"),
    (("bars", "A5"), {}, "bars: unknown key A5"),
    (("bars", "A4", "max_excess_gap_at_most"), DROP, "bars.A4: missing key max_excess_gap_at_most"),
    (("bars", "A1", "policy"), "always cheapest", "bars.A1.policy: unknown policy 'always cheapest'"),
    (("bars", "A1", "max_excess_at_most"), "0.05", "bars.A1.max_excess_at_most: expected a number"),
    (("bars", "A1", "max_excess_at_most"), float("nan"), "bars.A1.max_excess_at_most: must be finite"),
    (("bars", "A2", "policies"), [], "bars.A2.policies: expected a non-empty list"),
    (("bars", "A2", "policies"), "always whole", "bars.A2.policies: expected a non-empty list"),
    (("bars", "A2", "policies"), ["always whole", "always whole"], "bars.A2.policies: names a policy twice"),
    (("bars", "A2", "policies"), ["always whole", 3], "bars.A2.policies: unknown policy 3"),
    (("bars", "A2", "max_excess_at_least"), False, "bars.A2.max_excess_at_least: expected a number"),
    (("bars", "A3", "reader"), "bm25-nodes@3", "bars.A3.reader: unknown reader 'bm25-nodes@3'"),
    (("bars", "A3", "recall_upper_below"), 0, "bars.A3.recall_upper_below: must be above 0"),
    (("bars", "A3", "recall_upper_below"), 1.5, "bars.A3.recall_upper_below: must be at most 1"),
    (("bars", "A4", "against"), "break-even, blind", "bars.A4.against: must differ from bars.A4.policy"),
    (("bars", "A4", "max_excess_gap_at_most"), float("inf"),
     "bars.A4.max_excess_gap_at_most: must be finite"),
    (("token_scale",), 0, "token_scale: must be at least 0.5"),
    (("token_scale",), 0.49999, "token_scale: must be at least 0.5"),
    (("token_scale",), 2.00001, "token_scale: must be at most 2"),
    (("token_scale",), True, "token_scale: expected a number"),
    (("token_scale",), 10 ** 400, "token_scale: too large for a floating-point number"),
    (("bars", "A1", "max_excess_at_most"), -10 ** 400,
     "bars.A1.max_excess_at_most: too large for a floating-point number"),
])
def test_validation_refuses_each_kind_of_problem(path, value, message):
    bars = copy.deepcopy(GOOD)
    *parents, last = path
    where = bars
    for key in parents:
        where = where[key]
    if value is DROP:
        del where[last]
    else:
        where[last] = value
    with pytest.raises(InputError, match=re.escape(message)):
        confirm.validate(bars)


def test_validation_accepts_a_good_file_and_its_variants():
    assert confirm.validate(copy.deepcopy(GOOD)) == GOOD
    variant = dict(copy.deepcopy(GOOD), test_split="dev", token_scale=1,
                   inputs={k: "AbCdEf" + "0" * 58 for k in confirm.INPUT_KEYS})
    assert confirm.validate(variant) == variant
    for scale in (0.5, 2, 2.0):  # the ends of the range
        variant = dict(copy.deepcopy(GOOD), token_scale=scale)
        assert confirm.validate(variant) == variant


def test_the_smallest_token_scale_keeps_every_size_of_one_token():
    rows = [{"file_tokens": 1, "tokens": 1, "covered": 1, "call_tokens": [1, 2, 3]}]
    assert confirm.scale_rows(rows, 0.5) == [{"file_tokens": 1, "tokens": 1, "covered": 1, "call_tokens": [1, 1, 2]}]


def test_a_huge_integer_or_deep_nesting_in_the_bars_file_is_a_one_line_error(setup, capsys):
    bars = bars_for(setup.data, setup.pilot)
    for where in (("bars", "A1", "max_excess_at_most"), ("token_scale",)):
        target = copy.deepcopy(bars)
        *parents, last = where
        node = target
        for key in parents:
            node = node[key]
        node[last] = "HUGE"
        text = json.dumps(target, indent=1).replace('"HUGE"', "1" + "0" * 400)  # 401 digits
        err = refusal(capsys, setup.argv(setup.bars_file(text)))
        assert err == (f"ogbench: error: {setup.bars}: {'.'.join(where)}: "
                       "too large for a floating-point number")
    for text in ("[" * 100000 + "]" * 100000, '{"seed": ' + "[" * 100000 + "]" * 100000 + "}"):
        err = refusal(capsys, setup.argv(setup.bars_file(text)))
        assert err.startswith(f"ogbench: error: {setup.bars}: not valid JSON (")
    assert setup.no_outputs()


def test_a_key_given_twice_is_refused(tmp_path):
    path = tmp_path / "bars.json"
    path.write_text(json.dumps(GOOD)[:-1] + ', "seed": 1}', encoding="utf-8")
    with pytest.raises(InputError, match=re.escape(f"{path}: not valid JSON (key seed given twice)")):
        confirm.read_bars(path, digest(path))


def test_changed_frozen_inputs_are_refused(setup, capsys):
    sha = setup.bars_file(bars_for(setup.data, setup.pilot))
    for path in (setup.pilot, confirm.data_file(setup.data, "train"), confirm.data_file(setup.data, "test")):
        original, frozen = path.read_bytes(), digest(path)
        path.write_bytes(original + b" ")
        err = refusal(capsys, setup.argv(sha))
        assert f"{path}: SHA-256 is {digest(path)}, but the bars file gives {frozen}" in err
        path.write_bytes(original)
    assert setup.no_outputs()


def test_wrong_expected_counts_are_refused(setup, capsys):
    bars = bars_for(setup.data, setup.pilot)
    right = dict(bars["expected"])
    for key, wrong in (("documents", right["documents"] + 1), ("questions", right["questions"] + 1),
                       ("kept", right["kept"] - 1)):
        bars["expected"] = dict(right, **{key: wrong})
        err = refusal(capsys, setup.argv(setup.bars_file(bars)))
        assert (f"the test split does not hold what the bars file expects: {key} {right[key]:,} "
                f"where the bars file expects {wrong:,}") in err
    assert setup.no_outputs()


NOT_FRESH = "must not exist or must be an empty directory; each run needs a new one"


@pytest.mark.parametrize("name, content", [(n, "earlier\n") for n in OUTPUTS] + [
    ("manifest.json", "{"), ("manifest.json", "[]"), ("notes.txt", ""), ("sub", None)])
def test_an_out_that_is_not_empty_is_refused(setup, capsys, name, content):
    sha = setup.bars_file(bars_for(setup.data, setup.pilot))
    setup.out.mkdir()
    if content is None:
        (setup.out / name).mkdir()
    else:
        (setup.out / name).write_text(content, encoding="utf-8")
    err = refusal(capsys, setup.argv(sha))
    assert err == f"ogbench: error: {setup.out}: {NOT_FRESH}"
    assert [p.name for p in setup.out.iterdir()] == [name]
    if content is not None:
        assert (setup.out / name).read_text(encoding="utf-8") == content


def test_an_out_that_is_a_file_is_refused(setup, capsys, monkeypatch):
    setup.out.write_text("a file\n", encoding="utf-8")
    loads = spy_on_loads(monkeypatch)
    with pytest.raises(InputError, match=re.escape(f"{setup.out}: {NOT_FRESH}")):
        confirm.run(setup.data, setup.out, setup.bars, "not a digest", setup.pilot)
    # From the command line, creating the directory fails first, with a one-line error as well.
    assert str(setup.out) in refusal(capsys, setup.argv("0" * 64))
    assert setup.out.read_text(encoding="utf-8") == "a file\n" and loads == []


def test_an_empty_out_is_accepted(setup):
    setup.out.mkdir()
    assert main(setup.argv(setup.bars_file(bars_for(setup.data, setup.pilot)))) == 0
    assert sorted(p.name for p in setup.out.iterdir()) == sorted(OUTPUTS + ("manifest.json",))


def test_limit_and_seed_are_refused(setup, capsys):
    sha = setup.bars_file(bars_for(setup.data, setup.pilot))
    for extra in (["--limit", "5"], ["--seed", "0"], ["--seed", "3", "--limit", "1"]):
        err = refusal(capsys, setup.argv(sha, *extra))
        assert "confirm refuses --limit and --seed" in err
    assert setup.no_outputs()


def test_the_cli_keeps_the_confirm_arguments_to_confirm(pilot, tmp_path, monkeypatch):
    monkeypatch.delenv("OGBENCH_DATA", raising=False)
    data, summary = pilot
    assert "confirm" in STAGES and "confirm" not in PILOT
    given = ["--bars", str(tmp_path / "b.json"), "--bars-sha256", "0" * 64, "--pilot", str(summary)]
    with pytest.raises(SystemExit):  # no --bars-sha256
        main(["confirm", "--data", str(data), "--out", str(tmp_path)] + given[:2] + given[4:])
    with pytest.raises(SystemExit):  # no --data
        main(["confirm", "--out", str(tmp_path)] + given)
    with pytest.raises(SystemExit):
        main(["predict", "--out", str(tmp_path), "--pilot", str(summary)])
    # The other stages still record seed 0 when --seed is not given.
    manifest = json.loads((summary.parent / "manifest.json").read_text())
    assert manifest["stages"]["retrieval"]["args"] == {"data": str(data), "limit": None, "seed": 0}
    assert manifest["stages"]["predict"]["args"] == {"seed": 0}


def test_the_code_state_is_best_effort(tmp_path, monkeypatch):
    here = Path(confirm.__file__).resolve().parent
    state = _code_state(here)
    assert set(state) == {"commit", "clean"}
    if state["commit"] is not None:
        assert re.fullmatch(r"[0-9a-f]{40,64}", state["commit"]) and isinstance(state["clean"], bool)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    assert _code_state(tmp_path) == {"commit": None, "clean": None}  # not a checkout
    monkeypatch.setenv("PATH", str(tmp_path))
    assert _code_state(here) == {"commit": None, "clean": None}  # no git


# ---------------------------------------------------------------- 3. order of the checks

def spy_on_loads(monkeypatch) -> List[tuple]:
    loads: List[tuple] = []
    real = ds.load

    def load(dataset, root, split):
        loads.append((dataset, split))
        return real(dataset, root, split)

    monkeypatch.setattr(ds, "load", load)
    return loads


def test_a_calibration_difference_stops_before_the_test_split_is_touched(setup, capsys, monkeypatch):
    bars = bars_for(setup.data, setup.pilot)
    published = {}

    def edit(pub):
        rec = qasper_record(pub["calibration"], inner="grep-2call")
        published["miss_rate"] = rec["miss_rate"]
        rec["miss_rate"] += 0.01

    setup.edit_pilot(bars, edit)
    sha = setup.bars_file(bars)
    confirm.data_file(setup.data, "test").unlink()  # anything that opened, hashed or stat'ed it would fail
    loads = spy_on_loads(monkeypatch)
    err = refusal(capsys, setup.argv(sha))
    assert "the calibration recomputed on train differs from the pilot's published values (1 of " in err
    mr = published["miss_rate"]
    assert f"calibration / grep-2call / miss_rate: published {mr + 0.01!r}, recomputed {mr!r}" in err
    assert loads == [("qasper", "train")]
    assert setup.no_outputs()


def test_a_value_missing_from_the_pilot_file_is_an_error(setup, capsys, monkeypatch):
    bars = bars_for(setup.data, setup.pilot)

    def edit(pub):
        del qasper_record(pub["calibration"], inner="best passages")["covered"]
        gone = qasper_record(pub["blocks"], inner="grep-2call", profile="fable-5.2", C=150000, T=50, a=400)
        pub["blocks"].remove(gone)
        del qasper_record(pub["sensitivity"][0]["calibration"], inner="bm25-nodes@4")["miss_rate"]

    setup.edit_pilot(bars, edit)
    loads = spy_on_loads(monkeypatch)
    err = refusal(capsys, setup.argv(setup.bars_file(bars)))
    assert "(3 of " in err
    for missing in ("calibration / best passages / covered",
                    "tuned_theta / grep-2call / fable-5.2 / 150000 / 50 / 400",
                    "lenient hits / bm25-nodes@4 / miss_rate"):
        assert f"{missing}: missing from the pilot file" in err
    assert loads == [("qasper", "train")]


def test_compare_names_each_kind_of_difference_and_caps_the_list():
    assert confirm.compare({("x",): [], ("y", 1): 0.5}, {("x",): [], ("y", 1): 0.5}, "the check") == 2
    with pytest.raises(InputError) as e:
        confirm.compare({("a",): 1, ("b",): 2, ("c",): 3}, {("a",): 1, ("b",): 2.5, ("d",): 3},
                        "the check")
    assert str(e.value) == ("the check differs from the pilot's published values (3 of 3 values): "
                            "b: published 2, recomputed 2.5; d: missing from the pilot file; "
                            "c: in the pilot file, not recomputed")
    published = {("a", i): i for i in range(8)}
    with pytest.raises(InputError) as e:
        confirm.compare(published, {k: v + (v >= 2) for k, v in published.items()}, "the check")
    assert str(e.value) == ("the check differs from the pilot's published values (6 of 8 values): "
                            + "; ".join(f"a / {i}: published {i}, recomputed {i + 1}" for i in range(2, 7))
                            + "; and 1 more")


# ---------------------------------------------------------------- 4. hypotheses at their bars

def block(cost: List[float], **setting) -> dict:
    out = {"inner": "bm25-nodes@4", "profile": "sonnet-5.5", "C": 50000, "T": 10, "a": 150, "cost": cost}
    out.update(setting)
    return out


# Costs in POLICIES order; in each block the cheapest price-blind policy costs 1. Max excess:
# always whole 0.5 (second block), share rule 0.8 1.0, tuned threshold 0.25, break-even, blind 0.375.
BLOCKS = [block([1.0, 1.4, 2, 2, 2, 1.25, 1, 1, 1.375, 0.5], C=5000),
          block([1.5, 1.0, 2, 2, 2, 1.0, 1, 1, 1.125, 0.5], C=150000)]
RECALL = [{"dataset": "qasper", "split": "test", "variant": "question", "subset": "all",
           "reader": "bm25-nodes@4", "n": 19, "recall": 0.7, "recall_lo": 0.6, "recall_hi": 0.8}]
RECALL += [dict(RECALL[0], recall_hi=0.1, **change) for change in (
    {"split": "train"}, {"variant": "scenario+question"}, {"subset": "strict"}, {"reader": "bm25-nodes@1"})]
HAND = {"A1": {"policy": "break-even, blind", "max_excess_at_most": 0.375},
        "A2": {"policies": ["always whole", "share rule 0.8"], "max_excess_at_least": 0.5},
        "A3": {"reader": "bm25-nodes@4", "recall_upper_below": 0.8},
        "A4": {"policy": "break-even, blind", "against": "tuned threshold", "max_excess_gap_at_most": 0.125}}


def judged(hyp: str = "A1", key: str = "max_excess_at_most", bar: float = 0.375) -> dict:
    bars = {"dataset": "qasper", "test_split": "test", "bars": copy.deepcopy(HAND)}
    bars["bars"][hyp][key] = bar
    return {h["id"]: h for h in confirm.hypotheses(bars, BLOCKS, RECALL)}


@pytest.mark.parametrize("hyp, key, value, passes", [
    ("A1", "max_excess_at_most", 0.375, (True, False, True)),
    ("A2", "max_excess_at_least", 0.5, (True, True, False)),
    ("A3", "recall_upper_below", 0.8, (False, False, True)),
    ("A4", "max_excess_gap_at_most", 0.125, (True, False, True)),
])
def test_each_hypothesis_at_its_bar_and_one_step_either_side(hyp, key, value, passes):
    # The observed value exactly at the bar, just above it and just below it.
    below, above = math.nextafter(value, -math.inf), math.nextafter(value, math.inf)
    for bar, passed in zip((value, below, above), passes):
        h = judged(hyp, key, bar)[hyp]
        assert h["passed"] is passed and h["bar"][key] == bar, (bar, h)


def test_the_hypotheses_record_what_they_observed():
    h = judged()
    assert list(h) == ["A1", "A2", "A3", "A4"]
    assert h["A1"]["observed"] == {"policy": "break-even, blind", "max_excess": 0.375}
    assert h["A2"]["observed"] == {"short": [], "max_excess": [
        {"policy": "always whole", "max_excess": 0.5}, {"policy": "share rule 0.8", "max_excess": 1.0}]}
    assert h["A3"]["observed"] == {"n": 19, "recall": 0.7, "recall_lo": 0.6, "recall_hi": 0.8}
    assert h["A4"]["observed"] == {"policy": "break-even, blind", "max_excess": 0.375,
                                   "against": "tuned threshold", "against_max_excess": 0.25, "gap": 0.125}


def test_a2_fails_when_one_policy_falls_short():
    h = judged("A2", "max_excess_at_least", 0.75)["A2"]
    assert h["observed"]["short"] == ["always whole"] and h["passed"] is False


# ---------------------------------------------------------------- 5. max excess against a brute force

def test_max_excess_and_its_worst_setting_match_a_brute_force_from_the_rows(confirmed):
    out, _, _ = confirmed
    rows = list(read_jsonl(out / confirm.ROWS))
    s = json.loads((out / confirm.SUMMARY).read_text())
    passage = predict.best_passages(rows, "qasper", "train")[0]
    best = {}
    for inner in predict.INNER:  # in the order of the blocks: inner reader, profile, regime
        reader = passage if inner == "best passages" else inner
        tests = predict.outcomes(rows, "qasper", "test", reader)
        cal = predict.Calibration(predict.outcomes(rows, "qasper", "train", reader))
        for profile in costs.CACHED:
            for c, t, a in predict.regimes():
                per = predict.policy_costs(tests, cal, costs.Regime(c, t, a), costs.PROFILES[profile])[0]
                means = {k: math.fsum(x[0] for x in v) / len(v) for k, v in per.items()}
                low = min(means[k] for k in predict.PRICE_BLIND)
                for k, m in means.items():
                    if k not in best or m / low - 1 > best[k][0]:
                        best[k] = (m / low - 1, (inner, profile, c, t, a))
    assert [r["policy"] for r in s["max_excess"]] == list(best)
    for r in s["max_excess"]:
        assert r["max_excess"] == pytest.approx(best[r["policy"]][0], rel=1e-5)
        assert tuple(r[k] for k in confirm.SETTING) == best[r["policy"]][1]
    every = [max(r["excess_max"][i] for r in s["regret"] if r["regimes"] == "all")
             for i in range(len(predict.POLICIES))]
    assert every == pytest.approx([r["max_excess"] for r in s["max_excess"]], rel=1e-5)


def test_ties_go_to_the_first_block():
    tied = [block([1.0, 1.5, 2, 2, 2, 1, 1, 1, 1, 1], profile="sonnet-5.5"),
            block([1.0, 1.5, 2, 2, 2, 1, 1, 1, 1, 1], profile="opus-5.5")]
    rec = confirm.max_excess(tied)[1]
    assert rec["policy"] == "always inner" and rec["max_excess"] == 0.5 and rec["profile"] == "sonnet-5.5"


# ---------------------------------------------------------------- 6. the interval of the excess

def independent_interval(cost: dict, policy: str, docs: List[str], resamples: int, seed: object) -> tuple:
    """Resample whole documents with the draws stats.Bootstrap makes, the rest written out here."""
    labels = list(dict.fromkeys(docs))
    draw = random.Random(seed)
    excess = []
    for _ in range(resamples):
        picked = draw.choices(range(len(labels)), k=len(labels))
        units = [i for j in picked for i, d in enumerate(docs) if d == labels[j]]
        means = {k: sum(cost[k][i] for i in units) / len(units) for k in cost}
        excess.append(means[policy] / min(means[k] for k in predict.PRICE_BLIND) - 1)
    excess.sort()

    def quantile(q: float) -> float:
        pos = q * (len(excess) - 1)
        i = int(pos)
        return excess[i] + (excess[min(i + 1, len(excess) - 1)] - excess[i]) * (pos - i)

    return quantile(0.025), quantile(0.975)


def test_the_excess_interval_matches_an_independent_bootstrap():
    rng = random.Random(5)
    docs = [f"d{i % 4}" for i in range(13)]
    cost = {k: [rng.uniform(1, 3) for _ in docs] for k in predict.POLICIES}
    for policy in ("break-even, blind", "always inner"):
        boot = Bootstrap(len(docs), docs, 300, seed="7|predict|qasper")
        got = confirm.excess_interval(cost, policy, boot)
        want = independent_interval(cost, policy, docs, 300, "7|predict|qasper")
        assert got == pytest.approx(want, rel=1e-12) and got[0] < got[1]


def test_one_document_gives_the_point_excess_as_the_interval():
    docs = ["d0"] * 5
    cost = {k: [1.0 + i + j / 10 for j in range(5)] for i, k in enumerate(predict.POLICIES)}
    lo, hi = confirm.excess_interval(cost, "tuned threshold", Bootstrap(5, docs, 100, seed=1))
    point = math.fsum(cost["tuned threshold"]) / min(math.fsum(cost[k]) for k in predict.PRICE_BLIND) - 1
    assert lo == hi == pytest.approx(point, rel=1e-12)
    # A stage run whose test split has one document: every interval collapses on the max excess.
    rows = []
    for split, n, n_docs in (("train", 40, 3), ("test", 6, 1)):
        for i in range(n):
            for reader in ("bm25-nodes@4", "grep-2call") + predict.PASSAGE_READERS:
                f = 1000 + 400 * i
                rows.append({"qid": f"{split}{i}", "doc_id": f"{split}{i % n_docs}", "dataset": "qasper",
                             "split": split, "variant": "question", "reader": reader, "file_tokens": f,
                             "call_tokens": [f // 4], "hit": i % 3 != 0, "any": True, "covered": f // 5})
    calibration, blocks, _ = predict.run_scenario(rows, predict.MAIN, 0, **SPLITS)
    bars = {"dataset": "qasper", "calibration_split": "train", "test_split": "test", "seed": 0}
    for r in confirm.intervals(rows, bars, calibration, confirm.max_excess(blocks)):
        assert r["single_doc"] is True
        if r["policy"] == predict.ORACLE:
            assert r["ci"] is None
        else:
            assert r["ci"][0] == r["ci"][1] == pytest.approx(r["max_excess"], rel=1e-12)


# ---------------------------------------------------------------- 7. token scale

def test_scaling_multiplies_every_size_and_rounds_half_up():
    rows = [{"qid": "q0", "file_tokens": 50, "tokens": 30, "covered": 3, "call_tokens": [50, 30, 1]},
            {"qid": "q1", "file_tokens": 7, "tokens": 0, "covered": None, "call_tokens": [0]}]
    before = copy.deepcopy(rows)
    # 50 x 1.15 = 57.5 and 30 x 1.15 = 34.5 go up to 58 and 35. In floats the first product is
    # 57.49999999999999, and round() takes 34.5 down to 34.
    assert confirm.scale_rows(rows, 1.15) == [
        {"qid": "q0", "file_tokens": 58, "tokens": 35, "covered": 3, "call_tokens": [58, 35, 1]},
        {"qid": "q1", "file_tokens": 8, "tokens": 0, "covered": None, "call_tokens": [0]}]
    assert [r["call_tokens"] for r in confirm.scale_rows(rows, 1.5)] == [[75, 45, 2], [0]]
    assert confirm.scale_rows(rows, 1) == rows and rows == before


def test_a_token_scale_of_one_reproduces_the_main_results(setup):
    bars = bars_for(setup.data, setup.pilot, token_scale=1)
    assert main(setup.argv(setup.bars_file(bars))) == 0
    s = json.loads((setup.out / confirm.SUMMARY).read_text())
    ts = s["token_scale"]
    assert ts["scale"] == 1 and ts["regret"] == s["regret"]
    assert ts["max_excess"] == [{k: v for k, v in r.items() if k not in ("ci", "single_doc")}
                                for r in s["max_excess"]]
    observed = {h["id"]: h["observed"] for h in s["hypotheses"]}
    assert [q["observed"] for q in ts["quantities"]] == [
        observed["A1"], {"max_excess": observed["A2"]["max_excess"]}, observed["A4"]]
    rows = list(read_jsonl(setup.out / confirm.ROWS))
    assert confirm.scale_rows(rows, 1) == rows
    blocks = predict.run_scenario(rows, predict.MAIN, 0, **SPLITS)[1]
    assert predict.run_scenario(confirm.scale_rows(rows, 1), predict.MAIN, 0, **SPLITS)[1] == blocks
    assert clean(blocks) == s["blocks"]


# ---------------------------------------------------------------- 8. replay

def test_replay_on_the_dev_split_reports_equality(setup):
    bars = bars_for(setup.data, setup.pilot, test_split="dev")
    assert main(setup.argv(setup.bars_file(bars))) == 0
    s = json.loads((setup.out / confirm.SUMMARY).read_text())
    assert s["replay"] == {"blocks": N_BLOCKS, "equal": True}
    report = (setup.out / confirm.REPORT).read_text(encoding="utf-8")
    assert "This is a replay, not a confirmatory result" in report and "## Replay" in report


def test_replay_stops_when_a_published_block_differs(setup, capsys):
    bars = bars_for(setup.data, setup.pilot, test_split="dev")

    def edit(pub):
        b = qasper_record(pub["blocks"], inner="grep-2call", profile="opus-5.5", C=5000, T=50, a=60)
        b["cost"][3] *= 1.001
        qasper_record(pub["calibration"], inner="bm25-nodes@4")["test_docs"] += 1

    setup.edit_pilot(bars, edit)
    err = refusal(capsys, setup.argv(setup.bars_file(bars)))
    assert "the replay on dev differs from the pilot's published values (2 of " in err
    assert "block / grep-2call / opus-5.5 / 5000 / 50 / 60 / cost / 3: published " in err
    assert "calibration / bm25-nodes@4 / test_docs: published " in err
    assert setup.no_outputs()


# ---------------------------------------------------------------- 9. further checks: order, compared values, outputs

def touches(monkeypatch, target: Path) -> List[str]:
    """Record each stat or open of `target` through os, io, builtins and pathlib, by the name of the call."""
    seen: List[str] = []

    def spy(real, name):
        def call(path, *args, **kwargs):
            try:
                hit = os.fspath(path) == str(target)
            except TypeError:  # a file descriptor
                hit = False
            if hit:
                seen.append(name)
            return real(path, *args, **kwargs)
        return call

    for module, name in ((os, "stat"), (os, "lstat"), (os, "open"), (io, "open"), (builtins, "open")):
        monkeypatch.setattr(module, name, spy(getattr(module, name), name))
    for name in ("stat", "exists", "is_file", "open"):
        monkeypatch.setattr(Path, name, spy(getattr(Path, name), "Path." + name))
    return seen


def test_nothing_stats_or_opens_the_test_split_file_before_the_calibration_check(setup, capsys, monkeypatch):
    # Unlike a missing file, an existing one shows a stat that does not fail.
    test_file = confirm.data_file(setup.data, "test")
    assert test_file.is_file()
    bars = bars_for(setup.data, setup.pilot)
    consistent, good = copy.deepcopy(bars), setup.pilot.read_bytes()

    def edit(pub):
        qasper_record(pub["calibration"], inner="bm25-nodes@4")["size_groups"][0]["count"] = -1

    setup.edit_pilot(bars, edit)
    refused = setup.bars_file(bars)
    seen = touches(monkeypatch, test_file)
    err = refusal(capsys, setup.argv(refused))
    assert "calibration / bm25-nodes@4 / size_groups / 0 / count: published -1, recomputed " in err
    assert seen == []
    # The same spy sees the file once the calibration check has passed.
    setup.pilot.write_bytes(good)
    seen.clear()
    assert main(setup.argv(setup.bars_file(consistent))) == 0 and seen


def test_an_out_that_is_not_empty_is_refused_before_any_input_is_read(setup, capsys, monkeypatch):
    setup.out.mkdir()
    (setup.out / "manifest.json").write_text("{", encoding="utf-8")
    loads = spy_on_loads(monkeypatch)
    # Neither the bars file (never written here) nor the malformed digest is looked at.
    err = refusal(capsys, setup.argv("not a digest"))
    assert err == f"ogbench: error: {setup.out}: {NOT_FRESH}"
    assert loads == []


def test_the_bars_digest_is_checked_before_the_file_is_parsed_or_validated(setup, capsys):
    for text in ("{", json.dumps({"version": 2})):
        setup.bars_file(text)
        err = refusal(capsys, setup.argv("0" * 64))
        assert err == (f"ogbench: error: {setup.bars}: SHA-256 is {digest(setup.bars)}, "
                       f"but --bars-sha256 gives {'0' * 64}")


def changed(value: object) -> object:
    """A JSON value that differs from `value` in exactly one leaf."""
    if isinstance(value, bool) or value is None:
        return 1
    if isinstance(value, (int, float)):
        return value + 1
    if isinstance(value, str):
        return value + "!"
    if isinstance(value, list):
        return [changed(value[0])] + value[1:] if value else [0]
    key = sorted(value)[0]
    return dict(value, **{key: changed(value[key])})


# The values the brief lists for the calibration check, written out here rather than taken from confirm.
LISTED = [("calibration", f) for f in ("reader", "calibration_questions", "passage_candidates", "miss_rate", "reads",
                                       "covered", "share_bins", "size_groups")]
LISTED += [(sc.name, f) for sc in predict.SENSITIVITY for f in ("reader", "calibration_questions", "miss_rate")]


@pytest.mark.parametrize("where, field", LISTED)
def test_each_value_the_calibration_check_lists_is_compared(setup, capsys, where, field):
    bars = bars_for(setup.data, setup.pilot)

    def edit(pub):
        records = pub["calibration"] if where == "calibration" else next(
            sc["calibration"] for sc in pub["sensitivity"] if sc["name"] == where)
        rec = qasper_record(records, inner="best passages")
        rec[field] = changed(rec[field])

    setup.edit_pilot(bars, edit)
    err = refusal(capsys, setup.argv(setup.bars_file(bars)))
    assert "the calibration recomputed on train differs from the pilot's published values (1 of " in err
    assert f"{where} / best passages / {field}" in err
    assert setup.no_outputs()


@pytest.mark.parametrize("field", ["test_questions", "test_docs"])
def test_a_replay_compares_each_test_count(setup, capsys, field):
    bars = bars_for(setup.data, setup.pilot, test_split="dev")

    def edit(pub):
        qasper_record(pub["calibration"], inner="best passages")[field] += 1

    setup.edit_pilot(bars, edit)
    err = refusal(capsys, setup.argv(setup.bars_file(bars)))
    assert "the replay on dev differs from the pilot's published values (1 of " in err
    assert f"calibration / best passages / {field}: published " in err


def leaves(value: object) -> int:
    """How many scalars, empty lists and empty objects `value` holds."""
    if isinstance(value, dict) and value:
        return sum(leaves(v) for v in value.values())
    if isinstance(value, list) and value:
        return sum(leaves(v) for v in value)
    return 1


def test_the_calibration_check_counts_every_listed_value(pilot, confirmed):
    pub = json.loads(pilot[1].read_text(encoding="utf-8"))
    s = json.loads((confirmed[0] / confirm.SUMMARY).read_text(encoding="utf-8"))
    fields = [f for where, f in LISTED if where == "calibration"]
    want = sum(leaves(c[f]) for c in pub["calibration"] if c["dataset"] == "qasper" for f in fields)
    want += sum(1 for b in pub["blocks"] if b["dataset"] == "qasper")  # one tuned threshold per block
    want += sum(3 for sc in pub["sensitivity"] for c in sc["calibration"] if c["dataset"] == "qasper")
    assert s["calibration_check"]["values"] == want


def quantile(xs: List[float], q: float) -> float:
    """The q-quantile of `xs`, interpolating linearly between order statistics."""
    xs = sorted(xs)
    pos = q * (len(xs) - 1)
    i = int(pos)
    return xs[i] + (xs[min(i + 1, len(xs) - 1)] - xs[i]) * (pos - i)


def test_each_interval_is_an_independent_bootstrap_at_the_worst_setting(confirmed):
    out, bars, _ = confirmed
    rows = list(read_jsonl(out / confirm.ROWS))
    s = json.loads((out / confirm.SUMMARY).read_text(encoding="utf-8"))
    reader_of = {c["inner"]: c["reader"] for c in s["calibration"]}
    docs = [o.doc_id for o in predict.outcomes(rows, "qasper", "test", "bm25-nodes@4")]
    for r in s["max_excess"]:
        if r["policy"] == predict.ORACLE:
            continue
        reader = reader_of[r["inner"]]
        cal = predict.Calibration(predict.outcomes(rows, "qasper", "train", reader))
        per = predict.policy_costs(predict.outcomes(rows, "qasper", "test", reader), cal,
                                   costs.Regime(r["C"], r["T"], r["a"]), costs.PROFILES[r["profile"]])[0]
        cost = {k: [x[0] for x in v] for k, v in per.items()}
        want = independent_interval(cost, r["policy"], docs, RESAMPLES, f"{bars['seed']}|predict|qasper")
        assert r["ci"] == pytest.approx(list(want), rel=1e-5, abs=1e-9), r["policy"]


def recall_interval(hits: List[float], docs: List[str], seed: str) -> List[float]:
    """Recall and its 95% interval, resampling whole documents with the draws stats.Bootstrap makes."""
    labels = list(dict.fromkeys(docs))
    sums = [sum(h for h, d in zip(hits, docs) if d == label) for label in labels]
    sizes = [docs.count(label) for label in labels]
    draw = random.Random(seed)
    means = []
    for _ in range(retrieval.RESAMPLES):
        picked = draw.choices(range(len(labels)), k=len(labels))
        means.append(sum(sums[j] for j in picked) / sum(sizes[j] for j in picked))
    tail = (1 - 0.95) / 2
    return [sum(hits) / len(hits), quantile(means, tail), quantile(means, 1 - tail)]


def test_a3_observes_an_independent_bootstrap_of_the_test_recall(setup):
    # Thirty test documents, so that the interval depends on the resampling plan.
    confirm.data_file(setup.data, "test").write_text(json.dumps(make_qasper(5, 30)), encoding="utf-8")
    bars = bars_for(setup.data, setup.pilot)
    assert main(setup.argv(setup.bars_file(bars))) == 0
    s = json.loads((setup.out / confirm.SUMMARY).read_text(encoding="utf-8"))
    rows = [r for r in read_jsonl(setup.out / confirm.ROWS) if r["split"] == "test" and r["variant"] == "question"
            and r["reader"] == bars["bars"]["A3"]["reader"]]
    hits, docs = [1.0 if r["hit"] else 0.0 for r in rows], [r["doc_id"] for r in rows]
    want = recall_interval(hits, docs, "0|qasper|test|question|all")  # the plan retrieval.summarize uses
    assert want != recall_interval(hits, docs, "1|qasper|test|question|all")  # the data tell plans apart
    observed = next(h["observed"] for h in s["hypotheses"] if h["id"] == "A3")
    assert observed["n"] == len(hits) and len(set(docs)) == 30
    assert [observed["recall"], observed["recall_lo"], observed["recall_hi"]] == pytest.approx(want, rel=1e-5)


def scaling_rows() -> List[dict]:
    """Every reader on 40 questions per split, all hits, where the token scale changes the passage
    reader chosen: one call of 2,100 tokens costs less than two of 100 at the reference regime, and
    more once every size is scaled by 1.15."""
    rows = []
    for split, n_docs in (("train", 4), ("test", 3)):
        for i in range(40):
            f = 8000 + 50 * i
            for reader in readers.NAMES:
                calls = {"bm25-passages@4x1": [2100], "bm25-passages@4x2": [100, 100], "whole": [f],
                         "share-rule@0.8": [f]}.get(reader, [f // 4])
                rows.append({"qid": f"{split}{i}", "doc_id": f"{split}{i % n_docs}", "dataset": "qasper",
                             "split": split, "variant": "question", "reader": reader, "file_tokens": f,
                             "tokens": sum(calls), "covered": None if reader == readers.ORACLE else min(sum(calls), f),
                             "call_tokens": calls, "whole": reader in ("whole", "share-rule@0.8"),
                             "tool_calls": len(calls), "hit": True, "strict": True, "any": True,
                             "coverage": 1.0, "has_strict": True, "text_only": True})
    return rows


def test_the_token_scale_check_scales_both_splits_and_chooses_the_passage_reader_again():
    rows = scaling_rows()
    # 1.15 is 23/20, so n tokens become floor(23n/20 + 1/2) = (23n + 10) // 20.
    scaled = [dict(r, file_tokens=(23 * r["file_tokens"] + 10) // 20, tokens=(23 * r["tokens"] + 10) // 20,
                   covered=None if r["covered"] is None else (23 * r["covered"] + 10) // 20,
                   call_tokens=[(23 * x + 10) // 20 for x in r["call_tokens"]]) for r in rows]
    assert predict.best_passages(rows, "qasper", "train")[0] == "bm25-passages@4x1"
    assert predict.best_passages(scaled, "qasper", "train")[0] == "bm25-passages@4x2"
    bars = {"dataset": "qasper", "calibration_split": "train", "test_split": "test", "seed": 0,
            "bars": copy.deepcopy(HYPOTHESES), "token_scale": 1.15}
    ts = confirm.results(rows, bars)["token_scale"]
    assert ts["regret"] == predict.regret(predict.run_scenario(scaled, predict.MAIN, 0, **SPLITS)[1])


def test_expected_counts_are_the_documents_questions_and_kept_questions_of_the_file(setup, capsys):
    test_file = confirm.data_file(setup.data, "test")
    split = json.loads(test_file.read_text(encoding="utf-8"))
    # The hand-written entry has six questions, four of them excluded; the second document only an
    # unanswerable one, so it has no kept question.
    split["D0"] = QASPER_ENTRY
    split["D1"] = dict(QASPER_ENTRY, qas=[dict(q, question_id="q-unans-2") for q in QASPER_ENTRY["qas"]
                                           if q["question_id"] == "q-unans"])
    test_file.write_text(json.dumps(split), encoding="utf-8")
    questions = sum(len(e["qas"]) for e in split.values())
    right = {"documents": len(split), "questions": questions, "kept": questions - 5}
    assert main(setup.argv(setup.bars_file(bars_for(setup.data, setup.pilot, expected=right)))) == 0
    s = json.loads((setup.out / confirm.SUMMARY).read_text(encoding="utf-8"))
    assert s["test_counts"] == right
    assert s["exclusions"]["qasper"]["test"] == {"unanswerable": 2, "tables or figures only": 1, "no evidence": 1,
                                                  "evidence not found": 1, "included": right["kept"],
                                                  "total": questions}


def test_a_replay_reproduces_the_pilot_beyond_the_blocks(setup, pilot):
    bars = bars_for(setup.data, setup.pilot, test_split="dev")
    assert main(setup.argv(setup.bars_file(bars))) == 0
    s = json.loads((setup.out / confirm.SUMMARY).read_text(encoding="utf-8"))
    pub = json.loads(setup.pilot.read_text(encoding="utf-8"))
    ret = json.loads((pilot[1].parent / "retrieval_summary.json").read_text(encoding="utf-8"))

    def qasper(records: List[dict]) -> List[dict]:
        return [r for r in records if r["dataset"] == "qasper"]

    assert s["calibration"] == qasper(pub["calibration"]) and s["regret"] == qasper(pub["regret"])
    assert s["recall"] == qasper(ret["summary"])
    assert [sc["name"] for sc in s["sensitivity"]] == [sc["name"] for sc in pub["sensitivity"]]
    for mine, theirs in zip(s["sensitivity"], pub["sensitivity"]):
        assert mine["regret"] == qasper(theirs["regret"]) and mine["calibration"] == qasper(theirs["calibration"])
        assert [mine[k] for k in ("rule", "follow", "a_values")] == [theirs[k] for k in ("rule", "follow", "a_values")]


def test_a_pilot_file_that_is_missing_or_not_a_json_object_is_refused(setup, capsys):
    bars = bars_for(setup.data, setup.pilot)
    for content, problem in ((b"[]", "expected a JSON object"), (b"{", "not valid JSON"),
                             (b"\xff", "not valid JSON"), (b"", "not valid JSON")):
        setup.pilot.write_bytes(content)
        bars["inputs"]["pilot_predict_summary_sha256"] = digest(setup.pilot)
        assert f"{setup.pilot}: {problem}" in refusal(capsys, setup.argv(setup.bars_file(bars)))
    setup.pilot.unlink()
    assert f"{setup.pilot}: not found" in refusal(capsys, setup.argv(setup.bars_file(bars)))
    assert setup.no_outputs()


def table_rows(report: str, heading: str, which: int = 0) -> List[List[str]]:
    """The body rows, as cells, of the `which`-th table in the section under `heading`."""
    tables: List[List[List[str]]] = []
    current = None
    for line in report.split(heading + "\n", 1)[1].splitlines():
        if line.startswith("#"):
            break
        if line.startswith("| "):
            if current is None:
                current = []
                tables.append(current)
            current.append([c.strip() for c in line[2:-2].split(" | ")])
        else:
            current = None
    return tables[which][2:]


def test_the_report_prints_the_values_of_the_summary(confirmed):
    out, _, _ = confirmed
    s = json.loads((out / confirm.SUMMARY).read_text(encoding="utf-8"))
    report = (out / confirm.REPORT).read_text(encoding="utf-8")

    def where(r: dict) -> str:
        return f"{r['inner']}, {r['profile']}, C = {num(r['C'])}, T = {r['T']}, a = {r['a']}"

    counts = s["exclusions"]["qasper"]
    assert table_rows(report, "## What was run") == [
        [split, role] + [num(counts[split][k]) for k in ("total", "included") + ds.REASONS]
        for split, role in (("train", "calibration"), ("test", "test"))]
    h = {x["id"]: x["observed"] for x in s["hypotheses"]}
    seen = {r[0]: r[2] for r in table_rows(report, "## Hypotheses")}
    assert seen["A1"] == pct(h["A1"]["max_excess"], 2)
    assert seen["A2"].startswith("; ".join(f"{r['policy']} {pct(r['max_excess'], 2)}" for r in h["A2"]["max_excess"]))
    assert seen["A3"] == (f"{pct(h['A3']['recall_hi'], 2)} (recall {pct(h['A3']['recall'], 2)}, interval "
                          f"{ci(h['A3']['recall_lo'], h['A3']['recall_hi'], digits=2)}, {num(h['A3']['n'])} questions)")
    assert seen["A4"] == (f"{pct(h['A4']['max_excess'], 2)} minus {pct(h['A4']['against_max_excess'], 2)} "
                          f"is {num(100 * h['A4']['gap'], 2)} points")
    assert table_rows(report, "## Max excess per policy") == [
        [r["policy"], pct(r["max_excess"]), where(r), ci(*r["ci"], single=r["single_doc"]) if r["ci"] else "n/a"]
        for r in s["max_excess"]]
    by = {r["reader"]: r for r in s["recall"]
          if r["split"] == "test" and r["variant"] == "question" and r["subset"] == "all"}
    def recall(r: dict) -> str:
        return f"{pct(r['recall'])} {ci(r['recall_lo'], r['recall_hi'], single=r['single_doc'])}"

    assert table_rows(report, "## Evidence recall on the test split") == [
        [n, num(by[n]["n"]), recall(by[n])] for n in readers.NAMES]
    ts = s["token_scale"]
    assert table_rows(report, "## Token-scale check") == [
        [m["policy"], pct(m["max_excess"]), pct(t["max_excess"]), where(t)]
        for m, t in zip(s["max_excess"], ts["max_excess"])]
    q = {x["id"]: x["observed"] for x in ts["quantities"]}
    assert [r[1:] for r in table_rows(report, "## Token-scale check", 1)] == [
        [pct(a, 2), pct(b, 2), "none"] for a, b in
        [(h["A1"]["max_excess"], q["A1"]["max_excess"])]
        + [(x["max_excess"], y["max_excess"]) for x, y in zip(h["A2"]["max_excess"], q["A2"]["max_excess"])]
    ] + [[f"{num(100 * h['A4']['gap'], 2)} points", f"{num(100 * q['A4']['gap'], 2)} points", "none"]]


def test_a4_is_printed_in_points():
    h = {"id": "A4", "passed": True,
         "bar": {"policy": "break-even, blind", "against": "tuned threshold", "max_excess_gap_at_most": 0.01},
         "observed": {"policy": "break-even, blind", "max_excess": 0.0168, "against": "tuned threshold",
                      "against_max_excess": 0.0303, "gap": 0.0168 - 0.0303}}
    assert confirm._hypothesis_row(h) == [
        "A4", "max excess of break-even, blind minus that of tuned threshold at most 1.00 points",
        "1.68% minus 3.03% is -1.35 points", "PASS"]
    assert confirm._quantity_rows([h]) == [
        ("A4: max excess of break-even, blind minus that of tuned threshold", "-1.35 points")]


def test_the_report_is_rendered_from_the_summary_file(confirmed, setup):
    out, _, _ = confirmed
    s = json.loads((out / confirm.SUMMARY).read_text(encoding="utf-8"))
    assert confirm.render(s).encode("utf-8") == (out / confirm.REPORT).read_bytes()
    # And on a replay, which adds a section.
    assert main(setup.argv(setup.bars_file(bars_for(setup.data, setup.pilot, test_split="dev")))) == 0
    s = json.loads((setup.out / confirm.SUMMARY).read_text(encoding="utf-8"))
    assert confirm.render(s).encode("utf-8") == (setup.out / confirm.REPORT).read_bytes()


@pytest.mark.parametrize("split", ["train", "test"])
def test_a_data_file_that_changes_during_the_run_stops_it_before_any_output(setup, capsys, monkeypatch, split):
    sha = setup.bars_file(bars_for(setup.data, setup.pilot))
    path = confirm.data_file(setup.data, split)
    frozen, real = digest(path), ds.load

    def load(dataset, root, which):
        loaded = real(dataset, root, which)
        if which == split:  # rewritten once it has been read, with the same content
            path.write_bytes(path.read_bytes() + b" ")
        return loaded

    monkeypatch.setattr(ds, "load", load)
    err = refusal(capsys, setup.argv(sha))
    assert err == f"ogbench: error: {path}: changed during the run (SHA-256 {frozen} when checked, {digest(path)} now)"
    assert list(setup.out.iterdir()) == []


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_the_code_state_names_the_commit_and_whether_the_tree_is_clean(tmp_path, monkeypatch):
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)
    repo = tmp_path / "repo"
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t", "-c", "commit.gpgsign=false"]
    repo.mkdir()
    subprocess.run(git + ["init", "-q"], check=True)
    (repo / "a.txt").write_text("a\n", encoding="utf-8")
    subprocess.run(git + ["add", "a.txt"], check=True)
    subprocess.run(git + ["commit", "-q", "-m", "a"], check=True)
    head = subprocess.run(git + ["rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    assert _code_state(repo) == {"commit": head, "clean": True}
    (repo / "a.txt").write_text("b\n", encoding="utf-8")
    assert _code_state(repo) == {"commit": head, "clean": False}


def test_the_code_state_survives_a_git_that_hangs(monkeypatch):
    def hang(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, kwargs.get("timeout"))

    monkeypatch.setattr(subprocess, "run", hang)
    assert _code_state(Path(confirm.__file__).resolve().parent) == {"commit": None, "clean": None}


def test_the_manifest_records_the_commit_of_the_package_checkout(confirmed):
    manifest = json.loads((confirmed[0] / "manifest.json").read_text(encoding="utf-8"))
    package = Path(confirm.__file__).resolve().parent
    assert manifest["stages"]["confirm"]["code"]["commit"] == _code_state(package)["commit"]


def test_validation_takes_any_policy_and_reader_and_exactly_64_hex_digits():
    bars = copy.deepcopy(GOOD)
    bars["bars"]["A2"]["policies"] = ["tuned threshold", "hindsight oracle"]
    bars["bars"]["A3"]["reader"] = "grep-1call"
    assert confirm.validate(bars) == bars
    for bad in ("a" * 65, "a" * 64 + "\n", "a" * 32 + " " + "a" * 31):
        bars = copy.deepcopy(GOOD)
        bars["inputs"]["test_file_sha256"] = bad
        with pytest.raises(InputError, match=re.escape("inputs.test_file_sha256: expected 64 hex digits")):
            confirm.validate(bars)
