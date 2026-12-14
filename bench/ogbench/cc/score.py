"""Answer scoring: the final-answer line and token F1 against a question's references.

The rules follow the published QASPER evaluation (written here from the
rules, not copied): answers are normalised (lower case, punctuation removed,
articles removed, whitespace collapsed), compared as bags of tokens, and a
prediction is scored against its best-matching reference.
"""
from __future__ import annotations

import re
import string
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple

PUNCTUATION = frozenset(string.punctuation)
_ARTICLES = re.compile(r"\b(a|an|the)\b")
_FINAL = re.compile(r"^[ \t*_`]*final answer:(.*)$", re.IGNORECASE)
_MARKS = " \t*_`"


def normalize(s: str) -> str:
    """Lower case, then punctuation deleted, then the words a, an, the replaced by a space, then whitespace collapsed."""
    s = s.lower()
    s = "".join(ch for ch in s if ch not in PUNCTUATION)
    s = _ARTICLES.sub(" ", s)
    return " ".join(s.split())


def token_f1(prediction: str, truth: str) -> float:
    """Harmonic mean of token precision and recall of the normalised strings; 0 when nothing is shared."""
    pred = normalize(prediction).split()
    gold = normalize(truth).split()
    shared = sum((Counter(pred) & Counter(gold)).values())
    if shared == 0:
        return 0.0
    precision, recall = shared / len(pred), shared / len(gold)
    return 2 * precision * recall / (precision + recall)


def _references(answers: object) -> Tuple[List[Tuple[str, str]], int]:
    """(references, annotations skipped) of a QASPER question's raw answers."""
    refs: List[Tuple[str, str]] = []
    skipped = 0
    for entry in answers if isinstance(answers, list) else []:
        a = entry.get("answer") if isinstance(entry, dict) else None
        if not isinstance(a, dict):
            skipped += 1
            continue
        spans = [s for s in a.get("extractive_spans") or [] if isinstance(s, str)] \
            if isinstance(a.get("extractive_spans"), list) else []
        free = a.get("free_form_answer")
        if a.get("unanswerable"):
            refs.append(("Unanswerable", "none"))
        elif spans:
            refs.append((", ".join(spans), "extractive"))
        elif isinstance(free, str) and free:
            refs.append((free, "abstractive"))
        elif a.get("yes_no") is True:
            refs.append(("Yes", "boolean"))
        elif a.get("yes_no") is False:
            refs.append(("No", "boolean"))
        else:
            skipped += 1
    return refs, skipped


def references(answers: object) -> List[Tuple[str, str]]:
    """(text, type) per usable annotation, in annotation order.

    Unanswerable gives ("Unanswerable", "none"); else extractive spans give
    their comma-joined text ("extractive"); else a free-form answer
    ("abstractive"); else yes_no true or false gives "Yes" or "No"
    ("boolean"). An annotation with none of these is skipped.
    """
    return _references(answers)[0]


def best(prediction: str, refs: Sequence[Tuple[str, str]]) -> Tuple[float, Optional[str]]:
    """The largest F1 over the references and the type of the first reference reaching it; (0.0, None) without references."""
    top, kind = 0.0, None
    for text, ref_type in refs:
        f1 = token_f1(prediction, text)
        if kind is None or f1 > top:
            top, kind = f1, ref_type
    return top, kind


def final_answer(text: str) -> Optional[str]:
    """The answer on the last line that starts with `Final answer:` (any case).

    The line may start with spaces and markdown marks (`*`, `_`, a
    backtick). The text after the colon is returned with surrounding spaces
    and marks removed, so `**Final answer:** 42` and `Final answer: **42**`
    both give `42`. None when there is no such line or nothing after it.
    """
    found = None
    for line in str(text).splitlines():
        m = _FINAL.match(line)
        if m is not None:
            found = m.group(1)
    if found is None:
        return None
    found = found.strip(_MARKS)
    return found or None


def score(text: str, answers: object) -> Dict[str, Any]:
    """The final answer and its F1, and the F1 of the whole text, against the references of `answers`."""
    refs, skipped = _references(answers)
    final = final_answer(text)
    f1_full, type_full = best(text, refs)
    f1_final, type_final = best(final, refs) if final is not None else (None, None)
    return {"final": final, "f1_final": f1_final, "f1_full": f1_full, "type_final": type_final,
            "type_full": type_full, "references": len(refs), "skipped": skipped}
