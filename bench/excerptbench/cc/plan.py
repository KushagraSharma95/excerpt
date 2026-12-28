"""The plan: a sample of questions, each asked once per arm, in a fixed running order.

A trial plan's questions come from the live study's corpus
(`live.prepare.corpus`): the eligible questions in their seeded order, with
size strata and thresholds. They are drawn round-robin over the three
strata, one document per question. Each question gives two adjacent
sessions, one per arm, in an order fixed by a hash of the seed and the
question id. The study's plans (kinds calibration, exploratory, main and
secondary) are drawn from the offline table by `cc.study` and have the same
shape, with two more keys: `instructions` (the variant of
`spec.INSTRUCTION_VARIANTS`; a plan without it runs `neutral`) and `source`
(where the sample came from). A plan's kind is tied to its split: the kinds
of `SPLIT_OF_KIND` to theirs, and only the kinds main and secondary run on
the split test.

A plan of protocol cc-2 (the test of the plugin as installed) has the same
shape and the key `arms`, the arms it runs. Its kinds are those of
`SPLIT_OF_KIND_2`, it always runs the instructions `neutral`, and each of its
questions has one session per arm, side by side in the order of `arm_order`.
`installed` draws one from the questions of a cc-1 plan. `load` reads such a
plan only for a caller that names the protocol, so that the commands of cc-1
never take one.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from ..datasets import Split
from ..live import prepare as live_prepare
from . import strictjson
from .spec import (ARMS, ARMS_2, DEFAULT_VARIANT, INSTRUCTION_VARIANTS, KINDS_2, MODELS, PROTOCOL, PROTOCOL_2,
                   canonical)

KINDS = ("trial", "smoke", "calibration", "exploratory", "main", "secondary")
MAIN_KINDS = ("main", "secondary")  # kinds that run only against predictions made before (`cc run --predictions`)
SPLIT_OF_KIND = {"calibration": "train", "exploratory": "train", "main": "test", "secondary": "test"}
TEST_SPLIT = "test"  # the split that only the kinds of MAIN_KINDS may name
STRATA = (0, 1, 2)
SESSION_KEYS = ("n", "qid", "doc_id", "arm", "stratum", "file_tokens")
PLAN_KEYS = ("protocol", "kind", "seed", "dataset", "split", "model", "thresholds", "sessions")
PROTOCOLS = (PROTOCOL, PROTOCOL_2)
SPLIT_OF_KIND_2 = {"rehearsal": "train", "installed": "test"}  # the kinds of cc-2 (KINDS_2), each with its split
QUESTION_KEYS = ("doc_id", "stratum", "file_tokens")  # what every session of one question has in common
INSTALLED_RULE = "installed-1"  # the name of the sampling rule of `installed`, kept in the plan's `source`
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


def _hash(*parts: object) -> str:
    """SHA-256 of the parts joined by `|`; every order in a cc-2 plan is ascending in such a hash."""
    return hashlib.sha256("|".join(map(str, parts)).encode("utf-8", "surrogatepass")).hexdigest()


def arm_order(seed: int, qid: str, arms: Sequence[str]) -> List[str]:
    """The order in which the sessions of a question of a cc-2 plan run: ascending SHA-256 of `<seed>|<qid>|<arm>`."""
    return sorted(arms, key=lambda arm: _hash(seed, qid, arm))


def _questions(plan: Dict[str, Any], what: str) -> Dict[str, Dict[str, Any]]:
    """The questions of a cc-1 plan in their order of first appearance, each with its QUESTION_KEYS. PlanError, with
    `what` as the name of the plan, for another protocol, when the sessions of a question differ in them, and for a
    question without a stratum."""
    if plan["protocol"] != PROTOCOL:
        raise PlanError(f"{what} must be of protocol {PROTOCOL}, not {plan['protocol']}")
    out: Dict[str, Dict[str, Any]] = {}
    for s in plan["sessions"]:
        record = {k: s[k] for k in QUESTION_KEYS}
        if out.setdefault(s["qid"], record) != record:
            raise PlanError(f"{what}: the sessions of question {s['qid']} differ in document, stratum or file size")
        if s["stratum"] is None:
            raise PlanError(f"{what}: question {s['qid']} has no stratum")
    return out


def installed(base: Dict[str, Any], seed: int, per_stratum: int, arms: Sequence[str], model: str, kind: str,
              first: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """A plan of protocol cc-2: `per_stratum` questions of a cc-1 plan from each size stratum, one session per arm.

    The questions of `base` are the population; dataset, split, thresholds,
    strata and sizes are taken from it. The questions of `first`, a cc-1 plan
    of questions of the base plan, are all in the sample. Each stratum is
    filled up with other base questions, by ascending SHA-256 of
    `<seed>|<qid>|draw`. The questions run by ascending SHA-256 of
    `<seed>|<qid>|run` within a stratum, and the strata take turns (0, 1, 2,
    0, ...). The sessions of a question follow `arm_order`. PlanError when a
    stratum has more than `per_stratum` questions in `first` or too few in
    `base`, when `first` does not fit the base plan, and when the plan would
    not be valid (`validate`), for example a kind that does not fit the
    split.
    """
    arms = _arms(list(arms))
    if not _integer(per_stratum) or per_stratum < 1:
        raise PlanError("the number of questions per stratum must be a positive integer")
    questions = _questions(base, "the base plan")
    given = {} if first is None else _questions(first, "the first plan")
    if first is not None and (first["dataset"], first["split"]) != (base["dataset"], base["split"]):
        raise PlanError(f"the first plan is of {first['dataset']} {first['split']}, the base plan of "
                        f"{base['dataset']} {base['split']}")
    for qid, record in given.items():
        if qid not in questions:
            raise PlanError(f"question {qid} of the first plan is not in the base plan")
        if record != questions[qid]:
            raise PlanError(f"question {qid} has another document, stratum or file size in the first plan than in the "
                            "base plan")
    order: List[List[str]] = []
    for k in STRATA:
        mine = [q for q in given if questions[q]["stratum"] == k]
        rest = [q for q in questions if questions[q]["stratum"] == k and q not in given]
        if len(mine) > per_stratum:
            raise PlanError(f"stratum {k}: the first plan has {len(mine)} questions, more than {per_stratum}")
        if len(mine) + len(rest) < per_stratum:
            raise PlanError(f"stratum {k}: the base plan has {len(mine) + len(rest)} questions, fewer than "
                            f"{per_stratum}")
        rest.sort(key=lambda q: _hash(seed, q, "draw"))
        order.append(sorted(mine + rest[:per_stratum - len(mine)], key=lambda q: _hash(seed, q, "run")))
    sessions: List[Dict[str, Any]] = []
    for qid in (order[k][i] for i in range(per_stratum) for k in STRATA):
        for arm in arm_order(seed, qid, arms):
            sessions.append({"n": len(sessions), "qid": qid, "arm": arm, **questions[qid]})
    plan = {"protocol": PROTOCOL_2, "kind": kind, "seed": seed, "dataset": base["dataset"], "split": base["split"],
            "model": model, "thresholds": list(base["thresholds"]), "arms": arms, "sessions": sessions,
            "instructions": DEFAULT_VARIANT,
            "source": {"rule": INSTALLED_RULE, "base_sha256": plan_hash(base),
                       "first_sha256": None if first is None else plan_hash(first), "per_stratum": per_stratum,
                       "first": len(given), "drawn": len(STRATA) * per_stratum - len(given)}}
    validate(plan)
    return plan


def _integer(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _arms(value: object) -> List[str]:
    """The arms of a cc-2 plan in the order of ARMS_2; PlanError unless `value` is a non-empty list of distinct
    names of ARMS_2."""
    if not isinstance(value, list) or not value or any(a not in ARMS_2 for a in value) \
            or len(set(value)) != len(value):
        raise PlanError(f"plan: arms must be a non-empty list of distinct names of {list(ARMS_2)}")
    return sorted(value, key=ARMS_2.index)


def _check_groups(plan: Dict[str, Any]) -> None:
    """PlanError unless the sessions of a cc-2 plan, well formed one by one, come question by question: one session
    per arm of the plan, in the order of `arm_order`, with the same QUESTION_KEYS."""
    sessions, size = plan["sessions"], len(plan["arms"])
    for at in range(0, len(sessions), size):
        group, qid = sessions[at:at + size], sessions[at]["qid"]
        order = arm_order(plan["seed"], qid, plan["arms"])
        if [(s["qid"], s["arm"]) for s in group] != [(qid, arm) for arm in order]:
            raise PlanError(f"plan: from session {at} on, question {qid} must have one session in each of the arms "
                            f"{order}, in this order")
        if any(s[k] != group[0][k] for s in group for k in QUESTION_KEYS):
            raise PlanError(f"plan: the sessions of question {qid} differ in document, stratum or file size")


def validate(plan: object) -> None:
    """Raise PlanError unless the plan is well formed.

    Known protocol and kind, a known model, dataset and split names that are
    one plain path part, a kind that fits the split (a kind of
    `SPLIT_OF_KIND` names its own split, and only the kinds of `MAIN_KINDS`
    name the split test), an integer `seed` of at most 15 digits (as
    `strictjson` reads them), `thresholds` a list of non-negative integers,
    every session with its keys, known arms, `stratum` null or 0, 1 or 2,
    `file_tokens` null or a non-negative integer, unique (qid, arm) pairs,
    and `n` running 0, 1, 2, ... in order. Booleans are not integers here.
    The optional `instructions` must name a variant of
    `spec.INSTRUCTION_VARIANTS` and the optional `source` must be an object.

    A plan of protocol cc-2 also needs `arms`, a non-empty list of distinct
    names of `spec.ARMS_2`. Its kinds and their splits are those of
    `SPLIT_OF_KIND_2`, its instructions are `neutral`, and its sessions come
    question by question: one per arm, in the order of `arm_order`, with the
    same document, stratum and size.
    """
    if not isinstance(plan, dict):
        raise PlanError("a plan must be a JSON object")
    missing = [k for k in PLAN_KEYS if k not in plan]
    if missing:
        raise PlanError(f"plan: missing keys {missing}")
    if plan["protocol"] not in PROTOCOLS:
        raise PlanError(f"plan: protocol must be one of {PROTOCOLS}")
    second = plan["protocol"] == PROTOCOL_2
    kinds, arms = (KINDS_2, _arms(plan.get("arms"))) if second else (KINDS, ARMS)
    if plan["kind"] not in kinds:
        raise PlanError(f"plan: kind must be one of {kinds}")
    if plan["model"] not in MODELS.values():
        raise PlanError(f"plan: unknown model {plan['model']!r}")
    if "instructions" in plan and (not isinstance(plan["instructions"], str)
                                   or plan["instructions"] not in INSTRUCTION_VARIANTS):
        raise PlanError(f"plan: instructions must be one of {sorted(INSTRUCTION_VARIANTS)}")
    if second and variant(plan) != DEFAULT_VARIANT:
        raise PlanError(f"plan: a plan of protocol {PROTOCOL_2} runs the instructions {DEFAULT_VARIANT}, not "
                        f"{variant(plan)}")
    if "source" in plan and not isinstance(plan["source"], dict):
        raise PlanError("plan: source must be an object")
    for key in ("dataset", "split"):
        if not isinstance(plan[key], str) or not _NAME.match(plan[key]):
            raise PlanError(f"plan: {key} must be a plain name (letters, digits, '.', '_', '-')")
    kind, split = plan["kind"], plan["split"]
    if kind in SPLIT_OF_KIND and split != SPLIT_OF_KIND[kind]:
        raise PlanError(f"plan: a {kind} plan is of the split {SPLIT_OF_KIND[kind]}, not {split}")
    if second and split != SPLIT_OF_KIND_2[kind]:
        raise PlanError(f"plan: a plan of the kind {kind} is of the split {SPLIT_OF_KIND_2[kind]}, not {split}")
    if not second and split == TEST_SPLIT and kind not in MAIN_KINDS:
        raise PlanError(f"plan: only plans of the kinds {list(MAIN_KINDS)} are of the split {TEST_SPLIT}, not a "
                        f"{kind} plan")
    if not _integer(plan["seed"]) or len(str(abs(plan["seed"]))) > strictjson.MAX_DIGITS:
        raise PlanError(f"plan: seed must be an integer of at most {strictjson.MAX_DIGITS} digits")
    if not isinstance(plan["thresholds"], list) or not all(_integer(t) and t >= 0 for t in plan["thresholds"]):
        raise PlanError("plan: thresholds must be a list of non-negative integers")
    sessions = plan["sessions"]
    if not isinstance(sessions, list) or not sessions:
        raise PlanError("plan: sessions must be a non-empty list")
    seen = set()
    for i, s in enumerate(sessions):
        if not isinstance(s, dict) or any(k not in s for k in SESSION_KEYS):
            raise PlanError(f"plan: session {i} must have the keys {list(SESSION_KEYS)}")
        if s["n"] != i or isinstance(s["n"], bool):
            raise PlanError(f"plan: session {i} has n {s['n']!r}; n must run 0, 1, 2, ... in order")
        if s["arm"] not in arms:
            raise PlanError(f"plan: session {i} has unknown arm {s['arm']!r}")
        if not isinstance(s["qid"], str) or not isinstance(s["doc_id"], str):
            raise PlanError(f"plan: session {i}: qid and doc_id must be strings")
        if s["stratum"] is not None and not (_integer(s["stratum"]) and s["stratum"] in STRATA):
            raise PlanError(f"plan: session {i}: stratum must be null or one of {list(STRATA)}")
        if s["file_tokens"] is not None and not (_integer(s["file_tokens"]) and s["file_tokens"] >= 0):
            raise PlanError(f"plan: session {i}: file_tokens must be null or a non-negative integer")
        if (s["qid"], s["arm"]) in seen:
            raise PlanError(f"plan: question {s['qid']} has two sessions in arm {s['arm']}")
        seen.add((s["qid"], s["arm"]))
    if second:
        _check_groups(plan)


def variant(plan: Dict[str, Any]) -> str:
    """The name of the instruction variant a plan runs: its `instructions`, or `neutral` without that key."""
    return plan.get("instructions", DEFAULT_VARIANT)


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


def load(path: Path, protocols: Sequence[str] = (PROTOCOL,)) -> Dict[str, Any]:
    """Read (with `strictjson`) and validate a plan file; PlanError names the problem. A plan of a protocol that is
    not in `protocols` is refused: a caller that does not name cc-2 never gets a plan of it."""
    try:
        plan = strictjson.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PlanError(f"cannot read the plan {path}: {e}") from None
    validate(plan)
    if plan["protocol"] not in protocols:
        raise PlanError(f"plan: protocol must be {' or '.join(protocols)} here, not {plan['protocol']}")
    return plan
