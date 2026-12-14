"""The trial plan: a sample of questions, each asked once per arm, in a fixed running order.

Questions come from the live study's corpus (`live.prepare.corpus`): the
eligible questions in their seeded order, with size strata and thresholds.
They are drawn round-robin over the three strata, one document per
question. Each question gives two adjacent sessions, one per arm, in an
order fixed by a hash of the seed and the question id.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List

from ..datasets import Split
from ..live import prepare as live_prepare
from .spec import ARMS, MODELS, PROTOCOL, canonical

KINDS = ("trial", "smoke")
SESSION_KEYS = ("n", "qid", "doc_id", "arm", "stratum", "file_tokens")
PLAN_KEYS = ("protocol", "kind", "seed", "dataset", "split", "model", "thresholds", "sessions")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")  # dataset and split names: one plain path part


class PlanError(ValueError):
    """A plan cannot be made from the split, or a plan file is malformed."""


def strata(corpus: live_prepare.Corpus) -> Dict[str, int]:
    """The size stratum (0, 1, 2) of every eligible question."""
    return dict(corpus.stratum)


def first_arm(seed: int, qid: str) -> str:
    """The arm that runs first for a question: ARMS[sha256(f"{seed}|{qid}|order") mod 2]."""
    return ARMS[int(hashlib.sha256(f"{seed}|{qid}|order".encode("utf-8")).hexdigest(), 16) % 2]


def trial(split: Split, seed: int, n_questions: int, model: str, max_file_tokens: int) -> Dict[str, Any]:
    """A trial plan of `n_questions` questions, two sessions each.

    Pick k comes from stratum k mod 3 (0, 1, 2, 0, ...): the next question,
    in the corpus's seeded order, of that stratum whose document no earlier
    pick used. PlanError when a stratum runs out before `n_questions`
    questions are chosen.
    """
    if isinstance(n_questions, bool) or not isinstance(n_questions, int) or n_questions < 1:
        raise PlanError("the number of questions must be a positive integer")
    if model not in MODELS.values():
        raise PlanError(f"unknown model {model!r}")
    corpus = live_prepare.corpus(split, seed, max_file_tokens)
    stratum = strata(corpus)
    by_stratum = [[q for q in corpus.eligible if stratum[q] == s] for s in range(3)]
    used_docs = set()
    chosen: List[str] = []
    for k in range(n_questions):
        pick = next((q for q in by_stratum[k % 3] if corpus.questions[q].doc_id not in used_docs), None)
        if pick is None:
            raise PlanError(f"{split.dataset} {split.split} cannot supply {n_questions} questions on distinct "
                            f"documents round-robin over the strata (stratum {k % 3} ran out after "
                            f"{len(chosen)} picks)")
        chosen.append(pick)
        used_docs.add(corpus.questions[pick].doc_id)
    sessions = []
    for qid in chosen:
        first = first_arm(seed, qid)
        for arm in (first, ARMS[1 - ARMS.index(first)]):
            sessions.append({"n": len(sessions), "qid": qid, "doc_id": corpus.questions[qid].doc_id, "arm": arm,
                             "stratum": stratum[qid], "file_tokens": corpus.size[qid]})
    plan = {"protocol": PROTOCOL, "kind": "trial", "seed": seed, "dataset": split.dataset, "split": split.split,
            "model": model, "thresholds": list(corpus.thresholds), "sessions": sessions}
    validate(plan)
    return plan


def validate(plan: object) -> None:
    """Raise PlanError unless the plan is well formed.

    Known protocol and kind, a known model, dataset and split names that are
    one plain path part, every session with its keys, known arms, unique
    (qid, arm) pairs, and `n` running 0, 1, 2, ... in order.
    """
    if not isinstance(plan, dict):
        raise PlanError("a plan must be a JSON object")
    missing = [k for k in PLAN_KEYS if k not in plan]
    if missing:
        raise PlanError(f"plan: missing keys {missing}")
    if plan["protocol"] != PROTOCOL:
        raise PlanError(f"plan: protocol must be {PROTOCOL!r}")
    if plan["kind"] not in KINDS:
        raise PlanError(f"plan: kind must be one of {KINDS}")
    if plan["model"] not in MODELS.values():
        raise PlanError(f"plan: unknown model {plan['model']!r}")
    for key in ("dataset", "split"):
        if not isinstance(plan[key], str) or not _NAME.match(plan[key]):
            raise PlanError(f"plan: {key} must be a plain name (letters, digits, '.', '_', '-')")
    sessions = plan["sessions"]
    if not isinstance(sessions, list) or not sessions:
        raise PlanError("plan: sessions must be a non-empty list")
    seen = set()
    for i, s in enumerate(sessions):
        if not isinstance(s, dict) or any(k not in s for k in SESSION_KEYS):
            raise PlanError(f"plan: session {i} must have the keys {list(SESSION_KEYS)}")
        if s["n"] != i or isinstance(s["n"], bool):
            raise PlanError(f"plan: session {i} has n {s['n']!r}; n must run 0, 1, 2, ... in order")
        if s["arm"] not in ARMS:
            raise PlanError(f"plan: session {i} has unknown arm {s['arm']!r}")
        if not isinstance(s["qid"], str) or not isinstance(s["doc_id"], str):
            raise PlanError(f"plan: session {i}: qid and doc_id must be strings")
        if (s["qid"], s["arm"]) in seen:
            raise PlanError(f"plan: question {s['qid']} has two sessions in arm {s['arm']}")
        seen.add((s["qid"], s["arm"]))


def plan_hash(plan: Dict[str, Any]) -> str:
    """SHA-256 of the canonical JSON of a plan."""
    return hashlib.sha256(canonical(plan).encode("utf-8")).hexdigest()


def dumps(plan: Dict[str, Any]) -> str:
    """The plan file's text: indented JSON with sorted keys and a final newline."""
    return json.dumps(plan, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def dump(plan: Dict[str, Any], path: Path) -> None:
    """Validate and write a plan file."""
    validate(plan)
    Path(path).write_text(dumps(plan), encoding="utf-8")


def load(path: Path) -> Dict[str, Any]:
    """Read and validate a plan file; PlanError names the problem."""
    try:
        plan = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PlanError(f"cannot read the plan {path}: {e}") from None
    validate(plan)
    return plan
