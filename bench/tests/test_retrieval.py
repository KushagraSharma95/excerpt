"""Retrieval summaries and paired comparisons on rows built by hand."""
from __future__ import annotations

import pytest

from excerptbench import files, retrieval
from excerptbench.readers import NAMES


def test_size_bins_hold_their_upper_edge():
    assert retrieval.size_bin(0) == "up to 1,200"
    assert retrieval.size_bin(1) == retrieval.size_bin(1200) == "up to 1,200"
    assert retrieval.size_bin(1201) == retrieval.size_bin(4000) == "1,200 to 4,000"
    assert retrieval.size_bin(4001) == "above 4,000"
    with pytest.raises(ValueError):
        retrieval.size_bin(-1)


def row(qid, doc, reader, hit, *, f=1000, tokens=100, covered=80, any_=None, coverage=None,
        split="dev", strict=False, has_strict=False, text_only=True):
    return {"qid": qid, "doc_id": doc, "dataset": "qasper", "split": split, "variant": "question",
            "reader": reader, "file_tokens": f, "tokens": tokens, "covered": covered,
            "call_tokens": [tokens], "whole": reader == "whole", "tool_calls": 1, "hit": hit,
            "strict": strict, "any": hit if any_ is None else any_,
            "coverage": (1.0 if hit else 0.0) if coverage is None else coverage,
            "has_strict": has_strict, "text_only": text_only}


def test_comparisons_count_the_discordant_pairs():
    # bm25-nodes@1 against bm25-nodes@4 on six questions:
    #   q:     1  2  3  4  5  6
    #   @1:    1  1  0  0  1  0
    #   @4:    0  1  1  1  1  0   -> only @1 hit: 1 (q1); only @4 hit: 2 (q3, q4)
    hits1 = [1, 1, 0, 0, 1, 0]
    hits4 = [0, 1, 1, 1, 1, 0]
    rows = []
    for i in range(6):
        for name in NAMES:
            hit = bool(hits1[i] if name == "bm25-nodes@1" else hits4[i] if name == "bm25-nodes@4" else 1)
            rows.append(row(f"q{i}", f"d{i}", name, hit))
    comps = {c["reader"]: c for c in retrieval.comparisons(rows)}
    assert "grep-1call" not in comps and "grep-2call" in comps
    assert set(comps) == set(NAMES) - {"whole", "oracle-evidence", "bm25-nodes@4", "grep-1call"}
    c = comps["bm25-nodes@1"]
    assert (c["n"], c["reader_only"], c["baseline_only"]) == (6, 1, 2)
    assert c["p"] == 1.0  # 2 * (1 + 3) / 8 = 1
    # Every other reader hit everywhere: it alone hit on q0 and q5.
    assert (comps["bm25-nodes@8"]["reader_only"], comps["bm25-nodes@8"]["baseline_only"]) == (2, 0)
    assert comps["bm25-nodes@8"]["p"] == 0.5
    # Holm over the 9 rows: the smallest p-values are 0.5 (8 rows), so all adjust to 1.
    assert all(x["p_holm"] == 1.0 for x in comps.values())


def test_summary_records_recall_coverage_and_covered_tokens():
    rows = []
    # Four questions over three documents. Reader bm25-nodes@1: hits q0, any on q1 with
    # coverage 0.5, misses q2 and q3; delivered 200 tokens of which 150 are file text.
    spec = [("q0", "d0", True, True, 1.0), ("q1", "d0", False, True, 0.5),
            ("q2", "d1", False, False, 0.0), ("q3", "d2", False, False, 0.0)]
    for qid, doc, hit, any_, cov in spec:
        for name in NAMES:
            if name == "bm25-nodes@1":
                rows.append(row(qid, doc, name, hit, any_=any_, coverage=cov, tokens=200, covered=150,
                                f=1000 if doc != "d2" else 5000))
            elif name == "oracle-evidence":
                rows.append(row(qid, doc, name, True, covered=None, f=1000 if doc != "d2" else 5000))
            else:
                rows.append(row(qid, doc, name, True, tokens=0 if name == "grep-2call" else 100,
                                covered=0 if name == "grep-2call" else 100,
                                f=1000 if doc != "d2" else 5000))
    recs = {(r["subset"], r["reader"]): r for r in retrieval.summarize(rows, seed=1)}
    r = recs[("all", "bm25-nodes@1")]
    assert (r["n"], r["docs"], r["recall"], r["any_recall"], r["coverage_mean"]) == (4, 3, 0.25, 0.5, 0.375)
    assert r["covered_mean"] == 150 and r["overhead_share"] == 0.25 and r["tokens_mean"] == 200
    # File tokens: 1,000, 1,000, 1,000 and 5,000 over questions (2,000); over documents 7,000 / 3.
    assert r["file_tokens_mean"] == 2000 and r["file_tokens_doc_mean"] == pytest.approx(7000 / 3)
    assert recs[("all", "oracle-evidence")]["covered_mean"] is None
    assert recs[("all", "oracle-evidence")]["overhead_share"] is None
    assert recs[("all", "grep-2call")]["overhead_share"] is None  # nothing delivered
    # The bin above 4,000 holds only q3, from one document: its interval is flagged.
    one = recs[("bin: above 4,000", "bm25-nodes@1")]
    assert one["n"] == 1 and one["single_doc"] is True and recs[("all", "whole")]["single_doc"] is False
    assert ("text only", "whole") in recs and ("strict", "whole") not in recs


def test_clean_rounds_to_six_significant_digits():
    assert files.clean(1.23456789) == 1.23457
    assert files.clean([float("inf"), float("nan"), 2]) == [None, None, 2]
