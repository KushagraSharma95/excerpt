"""The annotators stage on synthetic QASPER files: every count, mean and share worked out by hand, the digests,
absent splits and the order of the splits, a split without questions, the refusals, what the stage opens, the
report and the manifest."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import List

import pytest

from conftest import QASPER_ENTRY, write_live_data
from excerptbench import annotators
from excerptbench import datasets as ds
from excerptbench.__main__ import _code_state, main
from excerptbench.files import InputError
from test_confirm import digest, refusal, spy_on_loads, table_rows
from test_hygiene import FORBIDDEN
from test_token_scale import opened

SPLITS = ("train", "dev", "test")
ANSWER = {"answer": {"unanswerable": False, "evidence": [QASPER_ENTRY["full_text"][0]["paragraphs"][0]]}}
UNANSWERABLE = {"answer": {"unanswerable": True, "evidence": []}}


def paper(tag: str, *answers: List[dict]) -> dict:
    """A QASPER entry with the text of conftest's entry and one question per list of answers."""
    return dict(copy.deepcopy(QASPER_ENTRY), qas=[{"question": f"Question {i}?", "question_id": f"{tag}-{i}",
                                                   "answers": a} for i, a in enumerate(answers)])


# Answers per question: train 1, 2, 1 and 1; dev none, an unanswerable one, three (one unanswerable), three
# and 1, with a paper without questions; test a paper without questions.
CONTENT = {
    "train": {"T0": paper("t0", [ANSWER], [ANSWER, ANSWER], [ANSWER]), "T1": paper("t1", [ANSWER])},
    "dev": {"D0": paper("d0", [], [UNANSWERABLE], [ANSWER, ANSWER, UNANSWERABLE]),
            "D1": paper("d1", [ANSWER, ANSWER, ANSWER], [ANSWER]), "D2": paper("d2")},
    "test": {"E0": paper("e0")},
}
COUNTED = {
    "train": {"papers": 2, "questions": 4, "by_answers": [{"answers": 1, "questions": 3},
                                                          {"answers": 2, "questions": 1}],
              "mean_answers": 5 / 4, "share_more_than_one": 1 / 4},
    "dev": {"papers": 3, "questions": 5, "by_answers": [{"answers": 0, "questions": 1}, {"answers": 1, "questions": 2},
                                                        {"answers": 3, "questions": 2}],
            "mean_answers": 8 / 5, "share_more_than_one": 2 / 5},
    "test": {"papers": 1, "questions": 0, "by_answers": [], "mean_answers": None, "share_more_than_one": None},
}


def split_file(data: Path, split: str) -> Path:
    return data / "qasper" / f"qasper-{split}-v0.3.json"


@pytest.fixture
def data(tmp_path) -> Path:
    """Synthetic data of every dataset, with the QASPER split files of CONTENT."""
    root = write_live_data(tmp_path / "data")
    for split in SPLITS:
        split_file(root, split).write_text(json.dumps(CONTENT[split]), encoding="utf-8")
    return root


def run(data: Path, out: Path) -> dict:
    assert main(["annotators", "--data", str(data), "--out", str(out)]) == 0
    return json.loads((out / annotators.SUMMARY).read_text(encoding="utf-8"))


def no_outputs(out: Path) -> bool:
    return not (out / annotators.SUMMARY).exists() and not (out / annotators.REPORT).exists()


# ---------------------------------------------------------------- 8. the counts

def test_each_split_holds_the_counts_worked_out_by_hand_and_its_file_s_digest(data, tmp_path):
    assert run(data, tmp_path / "out") == {"dataset": "qasper", "splits": [
        dict(COUNTED[split], split=split, file=f"qasper/qasper-{split}-v0.3.json",
             sha256=digest(split_file(data, split))) for split in SPLITS]}


@pytest.mark.parametrize("absent", SPLITS)
def test_a_split_whose_file_is_absent_is_left_out_and_the_others_keep_their_order(data, tmp_path, absent):
    split_file(data, absent).unlink()
    s = run(data, tmp_path / "out")
    assert [r["split"] for r in s["splits"]] == [split for split in SPLITS if split != absent]
    assert all(r == dict(COUNTED[r["split"]], split=r["split"], file=r["file"], sha256=r["sha256"])
               for r in s["splits"])


# ---------------------------------------------------------------- 9. refusals and what the stage opens

def test_a_data_directory_without_a_split_file_is_refused(data, tmp_path, capsys):
    for split in SPLITS:
        split_file(data, split).unlink()
    out = tmp_path / "out"
    assert refusal(capsys, ["annotators", "--data", str(data), "--out", str(out)]) == (
        f"excerptbench: error: {data}: no QASPER split file; looked for qasper/qasper-train-v0.3.json, "
        "qasper/qasper-dev-v0.3.json and qasper/qasper-test-v0.3.json")
    assert no_outputs(out)


@pytest.mark.parametrize("text", ["{", json.dumps({"D0": dict(QASPER_ENTRY, qas=[1])})])
def test_a_malformed_split_file_is_refused_with_the_loader_s_error(data, tmp_path, capsys, text):
    split_file(data, "dev").write_text(text, encoding="utf-8")
    with pytest.raises(InputError) as e:
        ds.load("qasper", data, "dev")
    out = tmp_path / "out"
    assert refusal(capsys, ["annotators", "--data", str(data), "--out", str(out)]) == f"excerptbench: error: {e.value}"
    assert no_outputs(out)


@pytest.mark.parametrize("extra", [["--seed", "0"], ["--limit", "5"]])
def test_seed_and_limit_are_refused(data, tmp_path, capsys, extra):
    out = tmp_path / "out"
    assert refusal(capsys, ["annotators", "--data", str(data), "--out", str(out)] + extra) == (
        "excerptbench: error: annotators refuses --limit and --seed: nothing in it is random or partial")
    assert no_outputs(out)


def test_the_stage_needs_data(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("EXCERPTBENCH_DATA", raising=False)
    with pytest.raises(SystemExit) as e:
        main(["annotators", "--out", str(tmp_path / "out")])
    assert e.value.code == 2 and "this stage needs --data DIR (or EXCERPTBENCH_DATA)" in capsys.readouterr().err
    assert no_outputs(tmp_path / "out")


def test_the_stage_opens_no_file_but_the_qasper_split_files_and_its_outputs(data, tmp_path, monkeypatch):
    out = tmp_path / "out"
    out.mkdir()
    loads = spy_on_loads(monkeypatch)
    seen = opened(monkeypatch)
    annotators.run(data, out)
    assert set(seen) == {str(split_file(data, split)) for split in SPLITS} | {
        str(out / name) for name in (annotators.SUMMARY, annotators.REPORT)}
    assert loads == [("qasper", split) for split in SPLITS]


# ---------------------------------------------------------------- 10. the report and the manifest

def test_the_report_prints_the_summary_and_repeats_and_the_manifest_records_data_and_code(data, tmp_path):
    out = tmp_path / "out"
    s = run(data, out)
    report = (out / annotators.REPORT).read_text(encoding="utf-8")
    title = "# excerptbench annotators per question in the QASPER splits"
    assert [line for line in report.splitlines() if line.startswith("#")] == [title]
    assert next(line for line in report.splitlines() if line.startswith("| Split |")) == (
        "| Split | File | SHA-256 | Papers | Questions | 0 answers | 1 answer | 2 answers | 3 answers "
        "| Mean answers per question | More than one answer |")
    sha = {split: digest(split_file(data, split)) for split in SPLITS}
    assert table_rows(report, title) == [
        ["train", "qasper/qasper-train-v0.3.json", sha["train"], "2", "4", "0", "3", "1", "0", "1.25", "25.0%"],
        ["dev", "qasper/qasper-dev-v0.3.json", sha["dev"], "3", "5", "1", "2", "0", "2", "1.60", "40.0%"],
        ["test", "qasper/qasper-test-v0.3.json", sha["test"], "1", "0", "0", "0", "0", "0", "n/a", "n/a"]]
    for words in ("A strict hit needs every evidence unit of at least one annotator",
                  "the miss rate of one split calibrates a policy that is evaluated on another",
                  "before any exclusion", "unanswerable counts", "No reader ran", "Nothing here has a bar.",
                  "do not say how much of a difference in miss rates they explain"):
        assert words in report
    assert annotators.render(s) == report  # rendered from the summary file alone
    assert chr(0x2013) not in report and chr(0x2014) not in report
    assert not any(p.search(report) for p in FORBIDDEN)

    again = tmp_path / "again"
    run(data, again)
    for name in (annotators.SUMMARY, annotators.REPORT):
        assert (again / name).read_bytes() == (out / name).read_bytes()
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    entry = manifest["stages"]["annotators"]
    assert set(manifest["stages"]) == {"annotators"} and entry["args"] == {"data": str(data)}
    assert set(entry["code"]) == {"commit", "clean"}
    assert entry["code"]["commit"] == _code_state(Path(annotators.__file__).resolve().parent)["commit"]
    assert manifest["outputs"] == {name: digest(out / name) for name in (annotators.SUMMARY, annotators.REPORT)}


# ---------------------------------------------------------------- added by the independent tester

def test_the_numbers_of_answers_are_listed_in_increasing_order_whatever_the_order_of_the_questions(data, tmp_path):
    split_file(data, "train").write_text(json.dumps({
        "T0": paper("t0", [ANSWER, ANSWER, ANSWER], [ANSWER], []), "T1": paper("t1", [ANSWER, ANSWER], [ANSWER])}),
        encoding="utf-8")
    out = tmp_path / "out"
    train = run(data, out)["splits"][0]
    assert train["by_answers"] == [{"answers": k, "questions": n} for k, n in ((0, 1), (1, 2), (2, 1), (3, 1))]
    assert (train["questions"], train["mean_answers"], train["share_more_than_one"]) == (5, 7 / 5, 2 / 5)
    report = (out / annotators.REPORT).read_text(encoding="utf-8")
    assert table_rows(report, "# excerptbench annotators per question in the QASPER splits")[0][5:9] == ["1", "2", "1", "1"]


# ---------------------------------------------------------------- the findings of the independent tester

def test_a_split_path_that_is_not_a_regular_file_is_refused_naming_it(data, tmp_path, capsys):
    path = split_file(data, "dev")
    path.unlink()
    path.mkdir()
    out = tmp_path / "out"
    assert refusal(capsys, ["annotators", "--data", str(data), "--out", str(out)]) == (
        f"excerptbench: error: {path}: not a regular file")
    assert no_outputs(out)


def test_a_split_file_that_changes_while_it_is_read_is_refused(data, tmp_path, capsys, monkeypatch):
    path = split_file(data, "dev")
    before = digest(path)
    real = ds.load

    def load(dataset: str, root: Path, split: str) -> ds.Split:
        """The split as loaded, with its file rewritten after the load: a file that changed while it was read."""
        loaded = real(dataset, root, split)
        if split == "dev":
            path.write_text(json.dumps(CONTENT["train"]), encoding="utf-8")
        return loaded

    monkeypatch.setattr(ds, "load", load)
    out = tmp_path / "out"
    assert refusal(capsys, ["annotators", "--data", str(data), "--out", str(out)]) == (
        f"excerptbench: error: {path}: changed during the run (SHA-256 {before} when checked, {digest(path)} now)")
    assert no_outputs(out)


def test_a_manifest_that_is_not_an_object_is_refused_after_the_stage_has_written_its_files(data, tmp_path, capsys):
    out = tmp_path / "out"
    out.mkdir()
    manifest = out / "manifest.json"
    manifest.write_text("[1, 2]", encoding="utf-8")
    capsys.readouterr()
    assert main(["annotators", "--data", str(data), "--out", str(out)]) == 2
    err = capsys.readouterr().err.strip().splitlines()
    # The stage's timing line, then the one-line error.
    assert len(err) == 2 and err[0].startswith("annotators: ")
    assert err[1] == f"excerptbench: error: {manifest}: expected a JSON object; remove it to start a new manifest"
    assert manifest.read_text(encoding="utf-8") == "[1, 2]"
    assert not no_outputs(out)  # the manifest is read after the stage has run
