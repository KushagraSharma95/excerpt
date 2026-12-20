"""Optional check against the real datasets. Runs only when EXCERPTBENCH_DATA is set.

The checks of the live study's sets also skip when their files are not there.
The QASPER test split and the QuALITY dev split are held out: they get
structural checks only (counts, eligibility, rendering), never a reader.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from excerpt.parser import parse
from excerptbench import datasets as ds
from excerptbench import fetch, tokens
from excerptbench.files import sha256

DATA = os.environ.get("EXCERPTBENCH_DATA")
pytestmark = pytest.mark.skipif(not DATA, reason="set EXCERPTBENCH_DATA to a fetched data directory")


def _need(path: Path) -> None:
    if not path.is_file():
        pytest.skip(f"no {path}")


def test_dev_splits_load_and_a_whole_read_finds_all_kept_evidence():
    root = Path(DATA or "")
    qasper = ds.load("qasper", root, "dev")
    cqa = ds.load("conditionalqa", root, "dev")
    assert (len(qasper.docs), len(qasper.questions)) == (281, 1005)
    assert (len(cqa.docs), len(cqa.questions)) == (652, 285)
    for split in (qasper, cqa):
        canons = {}
        kept = 0
        for q in split.questions:
            markdown = split.docs[q.doc_id].markdown
            canons.setdefault(q.doc_id, ds.canon(markdown))
            item, _ = ds.prepare(q, canons[q.doc_id])
            if item:
                kept += 1
                assert ds.judge(item, markdown).hit
        assert kept > 0.8 * len(split.questions)


def test_qasper_test_split_structure():
    root = Path(DATA or "")
    _need(root / "qasper" / "qasper-test-v0.3.json")
    split = ds.load("qasper", root, "test")
    assert (len(split.docs), len(split.questions)) == (416, 1451)
    assert sum(tokens.count(d.markdown) for d in split.docs.values()) == 2866231
    canons = {d: ds.canon(doc.markdown) for d, doc in split.docs.items()}
    reasons = [ds.prepare(q, canons[q.doc_id])[1] for q in split.questions]
    assert ds.exclusion_counts(reasons) == {
        "unanswerable": 79, "tables or figures only": 42, "no evidence": 20, "evidence not found": 0,
        "included": 1310, "total": 1451}


@pytest.mark.parametrize("split, docs, questions, total_tokens", [
    ("train", 150, 2523, 1081012), ("dev", 115, 2086, 822345)])
def test_quality_structure(split: str, docs: int, questions: int, total_tokens: int):
    root = Path(DATA or "")
    _need(root / "quality" / ds.QUALITY_FILE.format(split))
    sp = ds.load("quality", root, split)
    assert (len(sp.docs), len(sp.questions), sp.skipped) == (docs, questions, {ds.NO_GOLD: 0})
    assert sum(tokens.count(d.markdown) for d in sp.docs.values()) == total_tokens
    for doc in sp.docs.values():  # the article text adds no structure: one node, the title
        parsed = parse(doc.markdown)
        assert len(parsed.nodes) == 1 and not parsed.diagnostics and doc.markdown.startswith("# ")
    for q in sp.questions:
        assert q.evidence == [] and len(q.meta["options"]) == 4 and 0 <= q.answers["gold"] <= 3
        assert ds.prepare(q, "")[1] == "no evidence"


def test_filler_files_are_the_pinned_ones():
    root = Path(DATA or "")
    for name in ds.FILLER:
        _need(ds.filler_dir(root) / name)
    filler = ds.load_filler(root)
    assert [name for name, _ in filler] == list(fetch.FILLER_FILES)
    assert [sha256(ds.filler_dir(root) / name) for name, _ in filler] == list(fetch.FILLER_FILES.values())
    assert sum(tokens.count(text) for _, text in filler) == 423546  # at least 350,000
