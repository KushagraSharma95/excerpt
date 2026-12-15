"""The study's offline table, size strata and plans.

The offline stage writes one row per question, reader and query variant
(`confirm_rows.jsonl`). The study uses two readers of the data set qasper
with the variant `question`: `whole` (the whole file) and `bm25-nodes@4`
(what the nodes arm's first read delivers). `offline_rows` reduces a rows
file to those rows; `load_offline` reads either file. Every (split, qid)
must have exactly one row of each of the two readers, with the same
document and the same file size.

The plans of the kinds calibration, exploratory, main and secondary are
drawn from the table by `plan_study`: per size stratum, the questions in the
seeded order of `live.prepare.order_key`, round-robin over the strata.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from ..files import InputError
from ..live import prepare as live_prepare
from . import plan as plans
from . import strictjson
from .plan import SPLIT_OF_KIND
from .spec import ARMS, INSTRUCTION_VARIANTS, MODELS, PROTOCOL

DATASET = "qasper"
VARIANT = "question"
WHOLE = "whole"
NODES = "bm25-nodes@4"
READERS = (WHOLE, NODES)
KEYS = ("split", "qid", "doc_id", "reader", "file_tokens", "tokens", "hit", "strict", "any", "coverage")
URGED_KINDS = ("exploratory", "secondary")  # the only kinds that may run the variant `urged`

Table = Dict[str, Dict[str, Dict[str, Any]]]  # split -> qid -> doc_id, file_tokens, nodes_tokens, hit, strict


class OfflineError(InputError):
    """The offline table cannot be read, or its rows do not fit together."""


class StudyError(InputError):
    """A study plan cannot be made as asked."""


def write_new(path: Path, text: str) -> str:
    """Write `text` as UTF-8 to a file that does not exist yet (its directory is made when missing) and return
    the SHA-256 of the bytes written. A file is never overwritten: InputError when it exists."""
    path = Path(path)
    data = text.encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "xb") as f:
            f.write(data)
    except FileExistsError:
        raise InputError(f"{path} exists; a file is never overwritten, choose another name") from None
    return hashlib.sha256(data).hexdigest()


def compact(obj: Any) -> str:
    """One JSON line: sorted keys, no spaces, ASCII only."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _row_problem(row: Dict[str, Any]) -> Optional[str]:
    """What is wrong with a study row, or None: split, qid and doc_id non-empty strings, file_tokens and tokens
    non-negative integers, hit, strict and any true or false, coverage a number from 0 to 1."""
    for key in ("split", "qid", "doc_id"):
        if not isinstance(row.get(key), str) or not row[key]:
            return f"{key} must be a non-empty string"
    for key in ("file_tokens", "tokens"):
        if not _is_count(row.get(key)):
            return f"{key} must be a non-negative integer"
    for key in ("hit", "strict", "any"):
        if not isinstance(row.get(key), bool):
            return f"{key} must be true or false"
    c = row.get("coverage")
    if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(c) or not 0 <= c <= 1:
        return "coverage must be a number from 0 to 1"
    return None


def _is_study_row(row: Dict[str, Any]) -> bool:
    """A row of the readers `whole` or `bm25-nodes@4` of qasper with the variant `question`. A reduced table has
    no `dataset` and `variant` keys; where a row has them they must say qasper and question."""
    return (row.get("reader") in READERS and row.get("dataset", DATASET) == DATASET
            and row.get("variant", VARIANT) == VARIANT)


def read_rows(path: Path) -> Tuple[Dict[Tuple[str, str], Dict[str, Dict[str, Any]]], str]:
    """The study's rows of a rows file or a reduced table, by (split, qid) and reader, and the SHA-256 of the
    file. Lines are read with `strictjson`. Rows of other readers, data sets and variants, and other keys, are
    left out. OfflineError names the file and the line or question when a line is not strict JSON, when a row
    is malformed, when a (split, qid) lacks a reader or has it twice, or when its two rows differ in doc_id or
    file_tokens."""
    path = Path(path)
    try:
        data = path.read_bytes()
        text = data.decode("utf-8")
    except OSError as e:
        raise OfflineError(f"cannot read the offline table {path}: {e.strerror or e}") from None
    except UnicodeDecodeError:
        raise OfflineError(f"{path}: not UTF-8 text") from None
    pairs: Dict[Tuple[str, str], Dict[str, Dict[str, Any]]] = {}
    for n, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        try:
            row = strictjson.loads(line)
        except ValueError as e:
            raise OfflineError(f"{path}: line {n}: not valid JSON ({e})") from None
        if not isinstance(row, dict):
            raise OfflineError(f"{path}: line {n}: expected a JSON object")
        if not _is_study_row(row):
            continue
        problem = _row_problem(row)
        if problem:
            raise OfflineError(f"{path}: line {n}: {problem}")
        by_reader = pairs.setdefault((row["split"], row["qid"]), {})
        if row["reader"] in by_reader:
            raise OfflineError(f"{path}: question {row['qid']} of {row['split']} has two rows of the reader "
                               f"{row['reader']}")
        by_reader[row["reader"]] = row
    if not pairs:
        raise OfflineError(f"{path}: no rows of the readers {list(READERS)} of {DATASET} with the variant "
                           f"{VARIANT}")
    for (split, qid), by_reader in sorted(pairs.items()):
        missing = [r for r in READERS if r not in by_reader]
        if missing:
            raise OfflineError(f"{path}: question {qid} of {split} has no row of the reader {missing[0]}")
        whole, nodes = by_reader[WHOLE], by_reader[NODES]
        for key in ("doc_id", "file_tokens"):
            if whole[key] != nodes[key]:
                raise OfflineError(f"{path}: question {qid} of {split}: the readers {WHOLE} and {NODES} differ in "
                                   f"{key} ({whole[key]!r} and {nodes[key]!r})")
    return pairs, hashlib.sha256(data).hexdigest()


def reduced_lines(pairs: Dict[Tuple[str, str], Dict[str, Dict[str, Any]]]) -> List[str]:
    """The reduced table: one compact line per study row with exactly the keys KEYS, ordered by
    (split, qid, reader)."""
    return [compact({k: by_reader[reader][k] for k in KEYS})
            for (split, qid), by_reader in sorted(pairs.items()) for reader in sorted(by_reader)]


def questions_per_split(pairs: Iterable[Tuple[str, str]]) -> Dict[str, int]:
    """How many questions each split has, by split name."""
    out: Dict[str, int] = {}
    for split, _ in pairs:
        out[split] = out.get(split, 0) + 1
    return dict(sorted(out.items()))


def offline_rows(rows: Path, out: Path) -> Tuple[Dict[str, int], str]:
    """Write the reduced table of a rows file to `out` (which must not exist); returns the number of questions
    per split and the SHA-256 of the file written."""
    if Path(out).exists():
        raise InputError(f"{out} exists; a file is never overwritten, choose another name")
    pairs, _ = read_rows(rows)
    return questions_per_split(pairs), write_new(out, "".join(line + "\n" for line in reduced_lines(pairs)))


def load_offline(path: Path) -> Tuple[Table, str]:
    """The offline table of a rows file or reduced table: per split, qid -> doc_id, file_tokens, nodes_tokens
    (the tokens of the bm25-nodes@4 row), hit and strict (of the bm25-nodes@4 row); and the file's SHA-256."""
    pairs, sha = read_rows(path)
    table: Table = {}
    for (split, qid), by_reader in sorted(pairs.items()):
        nodes = by_reader[NODES]
        table.setdefault(split, {})[qid] = {"doc_id": nodes["doc_id"], "file_tokens": nodes["file_tokens"],
                                            "nodes_tokens": nodes["tokens"], "hit": nodes["hit"],
                                            "strict": nodes["strict"]}
    return table, sha


def strata(sizes: Dict[str, int]) -> Tuple[Dict[str, int], Tuple[int, int]]:
    """The size stratum of every question and the thresholds (t1, t2), by the rule of `live.prepare.corpus`:
    with the sizes of all the questions sorted, t1 = sizes[len // 3] and t2 = sizes[(2 * len) // 3] (both 0
    when there are none); a question is in stratum 0 when its size is below t1, in 1 when below t2, else in 2."""
    ordered = sorted(sizes.values())
    t1 = ordered[len(ordered) // live_prepare.STRATA] if ordered else 0
    t2 = ordered[(2 * len(ordered)) // live_prepare.STRATA] if ordered else 0
    return {q: 0 if s < t1 else 1 if s < t2 else 2 for q, s in sizes.items()}, (t1, t2)


def split_strata(table: Table, split: str) -> Tuple[Dict[str, int], Tuple[int, int]]:
    """The strata and thresholds of a split, always over all of its questions in the table."""
    return strata({qid: rec["file_tokens"] for qid, rec in table[split].items()})


def plan_questions(plan: Dict[str, Any]) -> List[str]:
    """The questions of a plan in their order of first appearance."""
    out: List[str] = []
    for s in plan["sessions"]:
        if s["qid"] not in out:
            out.append(s["qid"])
    return out


def check_request(split: str, kind: str, instructions: str, per_stratum: int, model: str) -> None:
    """StudyError unless the request is allowed: kind calibration or exploratory on the split train, main or
    secondary on test; the variant `urged` only with exploratory and secondary; a positive number per stratum
    and a known model."""
    if kind not in SPLIT_OF_KIND:
        raise StudyError(f"the kind must be one of {sorted(SPLIT_OF_KIND)}, not {kind!r}")
    if split != SPLIT_OF_KIND[kind]:
        raise StudyError(f"a {kind} plan is drawn from the split {SPLIT_OF_KIND[kind]}, not {split!r}")
    if instructions not in INSTRUCTION_VARIANTS:
        raise StudyError(f"the instructions must be one of {sorted(INSTRUCTION_VARIANTS)}, not {instructions!r}")
    if instructions == "urged" and kind not in URGED_KINDS:
        raise StudyError(f"the instructions urged are only for the kinds {list(URGED_KINDS)}, not {kind}")
    if isinstance(per_stratum, bool) or not isinstance(per_stratum, int) or per_stratum < 1:
        raise StudyError("the number of questions per stratum must be a positive integer")
    if model not in MODELS.values():
        raise StudyError(f"unknown model {model!r}")


def _within_order(table: Table, split: str, seed: int, within: Dict[str, Any]) -> List[str]:
    """The questions of the --within plan in their order of first appearance, after checking that it is a plan
    of the same data set, split and seed whose questions are in the table with the same documents."""
    if within["dataset"] != DATASET or within["split"] != split:
        raise StudyError(f"the --within plan is of {within['dataset']} {within['split']}, not {DATASET} {split}")
    if within["seed"] != seed:
        raise StudyError(f"the --within plan has the seed {within['seed']!r}; --seed must be the same")
    for s in within["sessions"]:
        rec = table[split].get(s["qid"])
        if rec is None:
            raise StudyError(f"question {s['qid']} of the --within plan is not in the offline table's {split}")
        if rec["doc_id"] != s["doc_id"]:
            raise StudyError(f"question {s['qid']} of the --within plan has the document {s['doc_id']}, the "
                             f"offline table {rec['doc_id']}")
    return plan_questions(within)


def plan_study(table: Table, offline_sha: str, split: str, kind: str, seed: int, per_stratum: int, model: str,
               instructions: str = "neutral", exclude: Sequence[Dict[str, Any]] = (),
               within: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """A study plan of `per_stratum` questions from each size stratum of a split, two sessions each.

    Candidates are the split's questions in the order of `live.prepare.order_key(seed, "qasper", qid)` (with
    `within`, that plan's questions in its order of first appearance), less those of the `exclude` plans. Pick
    k (k = 0, 1, ..., 3N - 1) is candidate k // 3 of stratum k mod 3. Each question gives two adjacent
    sessions, `plan.first_arm(seed, qid)` first. Strata and thresholds are always those of the whole split
    in the table. StudyError when a stratum has fewer than N candidates or the request is not allowed.
    """
    check_request(split, kind, instructions, per_stratum, model)
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise StudyError("the seed must be an integer")
    if split not in table:
        raise StudyError(f"the offline table has no questions of the split {split!r}")
    for p in exclude:
        if p["dataset"] != DATASET:
            raise StudyError(f"an --exclude plan is of the data set {p['dataset']}, not {DATASET}")
    stratum, thresholds = split_strata(table, split)
    if within is None:
        order = sorted(table[split], key=lambda q: (live_prepare.order_key(seed, DATASET, q), q))
    else:
        order = _within_order(table, split, seed, within)
    excluded_ids = {s["qid"] for p in exclude for s in p["sessions"]}
    candidates = [q for q in order if q not in excluded_ids]
    by_stratum = [[q for q in candidates if stratum[q] == k] for k in range(3)]
    for k in range(3):
        if len(by_stratum[k]) < per_stratum:
            raise StudyError(f"stratum {k} of {DATASET} {split} has {len(by_stratum[k])} candidates, fewer than "
                             f"{per_stratum}")
    chosen = [by_stratum[k % 3][k // 3] for k in range(3 * per_stratum)]
    sessions: List[Dict[str, Any]] = []
    for qid in chosen:
        first = plans.first_arm(seed, qid)
        for arm in (first, ARMS[1 - ARMS.index(first)]):
            rec = table[split][qid]
            sessions.append({"n": len(sessions), "qid": qid, "doc_id": rec["doc_id"], "arm": arm,
                             "stratum": stratum[qid], "file_tokens": rec["file_tokens"]})
    plan = {"protocol": PROTOCOL, "kind": kind, "seed": seed, "dataset": DATASET, "split": split, "model": model,
            "thresholds": list(thresholds), "sessions": sessions, "instructions": instructions,
            "source": {"offline_sha256": offline_sha, "per_stratum": per_stratum, "kept": len(table[split]),
                       "excluded": len(order) - len(candidates),
                       "within": None if within is None else plans.plan_hash(within)}}
    plans.validate(plan)
    return plan
