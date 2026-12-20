"""Annotators stage: how many annotators answered each question of each QASPER split.

A strict hit needs every evidence unit of at least one annotator, so a
question that more annotators answered gives a reader more ways to hit. The
QASPER splits differ in how many annotators answered each question, which
matters when the miss rate of one split calibrates a policy that is
evaluated on another. For each QASPER split whose file is in the data
directory, train, dev and test in that order, this stage counts the answers
the file gives for each question, as datasets.load returns the questions:
before any exclusion, an answer that says the question is unanswerable
included. It opens no other file and runs no reader, and nothing in it has a
bar. It opens the test split's file when that file is in the data
directory, so before a confirmatory run the file must not be there. A split
path that exists and is not a regular file is refused, and so is a file
that changes while it is read. Every refusal of the stage comes before it
writes any output file; the command line reads manifest.json afterwards, so
a manifest that cannot be read is reported when the stage's files are
already written.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import List

from . import confirm
from . import datasets as ds
from .files import InputError, clean, sha256, write_json
from .report import num, pct, table

SUMMARY = "annotators.json"
REPORT = "annotators.md"
# confirm.data_file gives the file of a QASPER split as datasets.load_qasper reads it.
DATASET = confirm.DATASET
SPLITS = ds.LIVE_SPLITS[DATASET]


def _name(split: str) -> str:
    """The file of a split, relative to the data directory."""
    return f"{DATASET}/{confirm.DATA_FILE.format(split)}"


def count(split: ds.Split, digest: str) -> dict:
    """The record of one split whose file has the SHA-256 `digest`: its papers
    and questions, the questions with each number of answers that occurs, the
    mean number of answers per question and the share of questions with more
    than one; those two are None for a split without questions."""
    answers = [q.meta["annotators"] for q in split.questions]
    n = len(answers)
    return {"split": split.split, "file": _name(split.split), "sha256": digest, "papers": len(split.docs),
            "questions": n,
            "by_answers": [{"answers": k, "questions": v} for k, v in sorted(Counter(answers).items())],
            "mean_answers": sum(answers) / n if n else None,
            "share_more_than_one": sum(a > 1 for a in answers) / n if n else None}


def _present(data: Path, split: str) -> bool:
    """Whether the file of a split is in `data`; a path there that is not a regular file is refused."""
    path = confirm.data_file(data, split)
    if path.exists() and not path.is_file():
        raise InputError(f"{path}: not a regular file")
    return path.exists()


def _counted(data: Path, split: str) -> dict:
    """The record of one split, refused when its file changes while it is read."""
    path = confirm.data_file(data, split)
    digest = sha256(path)
    record = count(ds.load(DATASET, data, split), digest)
    now = sha256(path)
    if now != digest:
        raise InputError(f"{path}: changed during the run (SHA-256 {digest} when checked, {now} now)")
    return record


def run(data: Path, out: Path) -> dict:
    """Count the answers in every QASPER split file of `data` and write the outputs."""
    found = [split for split in SPLITS if _present(data, split)]
    if not found:
        names = [_name(split) for split in SPLITS]
        raise InputError(f"{data}: no QASPER split file; looked for {', '.join(names[:-1])} and {names[-1]}")
    summary = {"dataset": DATASET, "splits": [_counted(data, split) for split in found]}
    write_json(out / SUMMARY, summary)
    # From the rounded values the summary file holds, so that the report can be rendered again from it.
    (out / REPORT).write_text(render(clean(summary)), encoding="utf-8")
    return summary


# ---------------------------------------------------------------- the report

def _answers(k: int) -> str:
    return f"{k} answer" + ("" if k == 1 else "s")


def render(s: dict) -> str:
    """annotators.md: an opening and one table with a row per split. `s` is as
    annotators.json holds it (rounded by files.clean)."""
    seen = sorted({r["answers"] for split in s["splits"] for r in split["by_answers"]})
    rows: List[List[str]] = []
    for split in s["splits"]:
        by = {r["answers"]: r["questions"] for r in split["by_answers"]}
        mean = split["mean_answers"]
        rows.append([split["split"], split["file"], split["sha256"], num(split["papers"]), num(split["questions"])]
                    + [num(by.get(k, 0)) for k in seen]
                    + ["n/a" if mean is None else num(mean, 2), pct(split["share_more_than_one"])])
    parts = ["# excerptbench annotators per question in the QASPER splits", "",
             "For each QASPER split whose file is in the data directory, this report counts how many "
             "annotators answered each question: the number of answers the file gives for it. A strict hit "
             "needs every evidence unit of at least one annotator, so a question that more annotators answered "
             "gives a reader more ways to hit. The splits differ in how many annotators answered each "
             "question, and that matters when the miss rate of one split calibrates a policy that is evaluated "
             "on another, as train calibrates the policies evaluated on dev in the pilot and on test in the "
             "confirmatory run. The counts do not say how much of a difference in miss rates they explain.", "",
             "The counts are of the files as they are: every question the loader returns, before any "
             "exclusion. An answer that says the question is unanswerable counts, and so do questions the "
             "readers later leave out. No reader ran, and no model read or answered anything. Nothing here has "
             "a bar.", "",
             "For each split: its file and the file's SHA-256, the papers and questions in it, the number of "
             "questions with each number of answers, the mean number of answers per question and the share of "
             "questions with more than one answer. A split without questions has no mean and no share.", ""]
    parts += table(["Split", "File", "SHA-256", "Papers", "Questions"] + [_answers(k) for k in seen]
                   + ["Mean answers per question", "More than one answer"], rows)
    return "\n".join(parts).rstrip("\n") + "\n"
