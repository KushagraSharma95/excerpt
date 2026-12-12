"""Retrieval stage: every reader on every included question, then summaries.

Writes one JSON line per question, query variant and reader, and a summary
per dataset, split, variant, reader and subset (all questions, the strict
subset, and three file-size bins) with document-clustered bootstrap
intervals for evidence recall.
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import datasets as ds
from .files import mean, write_json, write_jsonl
from .readers import NAMES, ORACLE, READERS, Prepared, oracle
from .stats import Bootstrap, holm, mcnemar_exact

LINES = "retrieval.jsonl"
SUMMARY = "retrieval_summary.json"
RESAMPLES = 2000
PRIMARY = "question"
BASELINE = "bm25-nodes@4"  # the engine's default search, for paired comparisons
BINS: Tuple[Tuple[str, float, float], ...] = (
    ("up to 1,200", 0, 1200), ("1,200 to 4,000", 1200, 4000), ("above 4,000", 4000, float("inf")))


def size_bin(file_tokens: int) -> str:
    return next(name for name, lo, hi in BINS if lo < file_tokens <= hi)


def run_readers(data: Path, limit: Optional[int] = None) -> Tuple[List[dict], Dict[str, dict]]:
    """Rows for every included question, and exclusion counts per dataset and split."""
    rows: List[dict] = []
    exclusions: Dict[str, dict] = {}
    for dataset in ds.DATASETS:
        prepared: Dict[str, Prepared] = {}
        canons: Dict[str, str] = {}
        exclusions[dataset] = {}
        for split in ds.SPLITS:
            sp = ds.load(dataset, data, split)
            questions = sp.questions[:limit] if limit else sp.questions
            reasons = []
            for q in questions:
                doc = sp.docs[q.doc_id]
                if q.doc_id not in prepared or prepared[q.doc_id].doc != doc:
                    prepared[q.doc_id] = Prepared(doc)
                    canons[q.doc_id] = ds.canon(doc.markdown)
                item, why = ds.prepare(q, canons[q.doc_id])
                reasons.append(why)
                if item is None:
                    continue
                for variant, query in ds.query_variants(dataset, q).items():
                    for name in NAMES:
                        r = oracle(item) if name == ORACLE else READERS[name](prepared[q.doc_id], query)
                        hit, strict = ds.judge(item, r.text)
                        rows.append({
                            "qid": q.qid, "doc_id": q.doc_id, "dataset": dataset, "split": split,
                            "variant": variant, "reader": name,
                            "file_tokens": prepared[q.doc_id].file_tokens, "tokens": r.tokens,
                            "call_tokens": list(r.calls), "whole": r.whole,
                            "tool_calls": r.tool_calls, "hit": hit, "strict": strict,
                            "has_strict": item.has_strict,
                        })
            exclusions[dataset][split] = ds.exclusion_counts(reasons)
    return rows, exclusions


def _stats(rows: List[dict], key: str, boot: Bootstrap) -> dict:
    hits = [1.0 if r[key] else 0.0 for r in rows]
    recall, lo, hi = boot.mean_ci(hits)
    shares = [r["tokens"] / r["file_tokens"] for r in rows]
    return {
        "n": len(rows), "docs": len({r["doc_id"] for r in rows}),
        "recall": recall, "recall_lo": lo, "recall_hi": hi,
        "share_mean": mean(shares), "share_median": statistics.median(shares),
        "tokens_mean": mean([float(r["tokens"]) for r in rows]),
        "whole_share": mean([1.0 if r["whole"] else 0.0 for r in rows]),
    }


def grouped(rows: List[dict]) -> Dict[Tuple[str, str, str], Dict[str, List[dict]]]:
    """Rows by (dataset, split, variant), then by reader, in question order."""
    out: Dict[Tuple[str, str, str], Dict[str, List[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        out[(r["dataset"], r["split"], r["variant"])][r["reader"]].append(r)
    return out


def summarize(rows: List[dict], seed: int) -> List[dict]:
    """One record per dataset, split, variant, subset and reader.

    Subsets: all questions; the strict subset (questions with a strict
    annotator, counted as hits only through such an annotator); and all
    questions by file-size bin. One resampling plan per subset is shared by
    all readers, since they answer the same questions.
    """
    out = []
    for (dataset, split, variant), by_reader in grouped(rows).items():
        base = by_reader[NAMES[0]]
        subsets = [("all", "hit", [True] * len(base)),
                   ("strict", "strict", [r["has_strict"] for r in base])]
        subsets += [(f"bin: {name}", "hit", [size_bin(r["file_tokens"]) == name for r in base])
                    for name, _, _ in BINS]
        for subset, key, mask in subsets:
            idx = [i for i, m in enumerate(mask) if m]
            if not idx:
                continue
            boot = Bootstrap(len(idx), [base[i]["doc_id"] for i in idx], RESAMPLES,
                             seed=f"{seed}|{dataset}|{split}|{variant}|{subset}")
            for reader in NAMES:
                stats = _stats([by_reader[reader][i] for i in idx], key, boot)
                out.append({"dataset": dataset, "split": split, "variant": variant,
                            "subset": subset, "reader": reader, **stats})
    return out


def comparisons(rows: List[dict]) -> List[dict]:
    """Exact McNemar tests of each reader's hits against bm25-nodes@4 on the test
    split, Holm-adjusted across all of them. Questions are treated as
    independent, which they are not within a document."""
    out = []
    for (dataset, split, variant), by_reader in grouped(rows).items():
        if split != ds.TEST or variant != PRIMARY:
            continue
        base = by_reader[BASELINE]
        for reader in NAMES:
            if reader in ("whole", ORACLE, BASELINE):
                continue
            pairs = list(zip(by_reader[reader], base))
            b = sum(1 for x, y in pairs if x["hit"] and not y["hit"])
            c = sum(1 for x, y in pairs if y["hit"] and not x["hit"])
            out.append({"dataset": dataset, "reader": reader, "baseline": BASELINE,
                        "n": len(pairs), "reader_only": b, "baseline_only": c,
                        "p": mcnemar_exact(b, c)})
    for rec, p in zip(out, holm([r["p"] for r in out])):
        rec["p_holm"] = p
    return out


def run(data: Path, out: Path, limit: Optional[int] = None, seed: int = 0) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    rows, exclusions = run_readers(data, limit)
    write_jsonl(out / LINES, rows)
    summary = {"readers": list(NAMES), "resamples": RESAMPLES, "seed": seed,
               "bins": [name for name, _, _ in BINS], "exclusions": exclusions,
               "summary": summarize(rows, seed), "comparisons": comparisons(rows)}
    write_json(out / SUMMARY, summary)
    return summary
