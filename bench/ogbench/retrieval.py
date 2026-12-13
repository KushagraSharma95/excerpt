"""Retrieval stage: every reader on every included question, then summaries.

Writes one JSON line per question, query variant and reader, and a summary
per dataset, split, variant, reader and subset (all questions, the strict
subset, the text-only subset and three file-size bins) with
document-clustered bootstrap intervals for evidence recall under the main
rule (every unit of one annotator) and the lenient rule (one unit of one
annotator).
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from . import datasets as ds
from .files import mean, sha256, write_json, write_jsonl
from .readers import NAMES, ORACLE, READERS, Prepared, oracle
from .stats import Bootstrap, holm, mcnemar_exact

LINES = "retrieval.jsonl"
SUMMARY = "retrieval_summary.json"
RESAMPLES = 2000
PRIMARY = "question"
BASELINE = "bm25-nodes@4"  # the engine's default search, for paired comparisons
# grep-1call delivers the same windows as grep-2call, so its hits are identical;
# only grep-2call enters the paired comparisons, so as not to inflate the Holm family.
SAME_HITS = {"grep-1call": "grep-2call"}
BINS: Tuple[Tuple[str, float, float], ...] = (
    ("up to 1,200", 0, 1200), ("1,200 to 4,000", 1200, 4000), ("above 4,000", 4000, float("inf")))


def size_bin(file_tokens: int) -> str:
    """The bin of a file size: each bin holds its upper edge, and the first also 0."""
    if file_tokens < 0:
        raise ValueError("a file size cannot be negative")
    return next(name for name, _, hi in BINS if file_tokens <= hi)


def run_readers(data: Path, limit: Optional[int] = None, datasets: Sequence[str] = ds.DATASETS,
                splits: Sequence[str] = ds.SPLITS
                ) -> Tuple[List[dict], Dict[str, dict], Dict[str, dict]]:
    """Rows for every included question of `datasets` and `splits`, exclusion
    counts and evidence handling counts per dataset and split. No other split
    is read."""
    rows: List[dict] = []
    exclusions: Dict[str, dict] = {}
    evidence: Dict[str, dict] = {}
    for dataset in datasets:
        prepared: Dict[str, Prepared] = {}
        canons: Dict[str, str] = {}
        exclusions[dataset], evidence[dataset] = {}, {}
        for split in splits:
            sp = ds.load(dataset, data, split)
            questions = sp.questions[:limit] if limit else sp.questions
            reasons, items = [], []
            for q in questions:
                doc = sp.docs[q.doc_id]
                if q.doc_id not in prepared or prepared[q.doc_id].doc != doc:
                    prepared[q.doc_id] = Prepared(doc)
                    canons[q.doc_id] = ds.canon(doc.markdown)
                item, why = ds.prepare(q, canons[q.doc_id])
                reasons.append(why)
                if item is None:
                    continue
                items.append(item)
                f = prepared[q.doc_id].file_tokens
                for variant, query in ds.query_variants(dataset, q).items():
                    for name in NAMES:
                        r = oracle(item) if name == ORACLE else READERS[name](prepared[q.doc_id], query)
                        if name != ORACLE and not 0 <= r.covered <= f:
                            raise AssertionError(f"{name} covers {r.covered} of {f} tokens")
                        j = ds.judge(item, r.text)
                        rows.append({
                            "qid": q.qid, "doc_id": q.doc_id, "dataset": dataset, "split": split,
                            "variant": variant, "reader": name,
                            "file_tokens": f, "tokens": r.tokens, "covered": r.covered,
                            "call_tokens": list(r.calls), "whole": r.whole,
                            "tool_calls": r.tool_calls, "hit": j.hit, "strict": j.strict,
                            "any": j.any, "coverage": j.coverage,
                            "has_strict": item.has_strict, "text_only": item.text_only,
                        })
            exclusions[dataset][split] = ds.exclusion_counts(reasons)
            evidence[dataset][split] = ds.evidence_counts(items)
    return rows, exclusions, evidence


def _stats(rows: List[dict], key: str, boot: Bootstrap) -> dict:
    """Recall under the main rule (`key`) and the lenient rule, coverage, tokens and shares.

    Covered tokens and the overhead share (delivered tokens that are not new
    file text, over delivered tokens, over rows that delivered something)
    are None for the oracle, whose coverage is not defined.
    """
    recall, lo, hi = boot.mean_ci([1.0 if r[key] else 0.0 for r in rows])
    any_recall, any_lo, any_hi = boot.mean_ci([1.0 if r["any"] else 0.0 for r in rows])
    shares = [r["tokens"] / r["file_tokens"] for r in rows]
    covered = [r["covered"] for r in rows if r["covered"] is not None]
    overhead = [(r["tokens"] - r["covered"]) / r["tokens"] for r in rows
                if r["covered"] is not None and r["tokens"] > 0]
    sizes = {r["doc_id"]: r["file_tokens"] for r in rows}
    return {
        "n": len(rows), "docs": boot.k,
        "recall": recall, "recall_lo": lo, "recall_hi": hi,
        "any_recall": any_recall, "any_recall_lo": any_lo, "any_recall_hi": any_hi,
        "coverage_mean": mean([float(r["coverage"]) for r in rows]),
        "share_mean": mean(shares), "share_median": statistics.median(shares),
        "tokens_mean": mean([float(r["tokens"]) for r in rows]),
        "covered_mean": mean([float(x) for x in covered]) if len(covered) == len(rows) else None,
        "overhead_share": mean(overhead) if covered and overhead else None,
        "whole_share": mean([1.0 if r["whole"] else 0.0 for r in rows]),
        "file_tokens_mean": mean([float(r["file_tokens"]) for r in rows]),
        "file_tokens_doc_mean": mean([float(x) for x in sizes.values()]),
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
    annotator, counted as hits only through such an annotator); the
    text-only subset (questions none of whose annotators cited a table or
    figure); and all questions by file-size bin. The lenient recall and the
    coverage use every annotator in every subset. One resampling plan per
    subset is shared by all readers, since they answer the same questions.
    A subset from a single document gets a degenerate interval, which the
    record flags with `single_doc`.
    """
    out = []
    for (dataset, split, variant), by_reader in grouped(rows).items():
        base = by_reader[NAMES[0]]
        subsets = [("all", "hit", [True] * len(base)),
                   ("strict", "strict", [r["has_strict"] for r in base]),
                   ("text only", "hit", [r["text_only"] for r in base])]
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
                            "subset": subset, "reader": reader, "single_doc": boot.k == 1, **stats})
    return out


def comparisons(rows: List[dict], test_split: str = ds.TEST) -> List[dict]:
    """Exact McNemar tests of each reader's hits against bm25-nodes@4 on the test
    split, Holm-adjusted across all of them. Questions are treated as
    independent, which they are not within a document. grep-1call is left
    out: its hits equal grep-2call's, and testing both would count one
    comparison twice in the Holm family."""
    out = []
    for (dataset, split, variant), by_reader in grouped(rows).items():
        if split != test_split or variant != PRIMARY:
            continue
        base = by_reader[BASELINE]
        for reader in NAMES:
            if reader in ("whole", ORACLE, BASELINE) or reader in SAME_HITS:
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
    rows, exclusions, evidence = run_readers(data, limit)
    write_jsonl(out / LINES, rows)
    summary = {"readers": list(NAMES), "resamples": RESAMPLES, "seed": seed,
               "lines_sha256": sha256(out / LINES), "same_hits": SAME_HITS,
               "bins": [name for name, _, _ in BINS], "exclusions": exclusions,
               "evidence_handling": evidence,
               "summary": summarize(rows, seed), "comparisons": comparisons(rows)}
    write_json(out / SUMMARY, summary)
    return summary
