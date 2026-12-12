"""Optional check against the real datasets. Runs only when OGBENCH_DATA is set."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from ogbench import datasets as ds

DATA = os.environ.get("OGBENCH_DATA")
pytestmark = pytest.mark.skipif(not DATA, reason="set OGBENCH_DATA to a fetched data directory")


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
                assert ds.judge(item, markdown)[0]
        assert kept > 0.8 * len(split.questions)
