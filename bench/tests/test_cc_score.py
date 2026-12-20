"""Final-answer extraction and answer F1 (excerptbench.cc.score)."""
from __future__ import annotations

import pytest

from excerptbench.cc import score


def ann(**answer):
    base = {"unanswerable": False, "extractive_spans": [], "free_form_answer": "", "yes_no": None}
    base.update(answer)
    return {"answer": base}


@pytest.mark.parametrize("text, expected", [
    ("The Cat's  HAT!", "cats hat"),
    ("A-n apple", "apple"),  # punctuation goes before articles: "a-n" becomes "an", then goes
    ("an\tapple, the pear", "apple pear"),
    ("theme anthem", "theme anthem"),  # whole words only
    ("  ", ""),
    ("Hello, (world)!", "hello world"),
])
def test_normalize(text, expected):
    assert score.normalize(text) == expected


def test_normalize_order_matters():
    # Removing articles before punctuation would leave "n apple".
    assert score.normalize("a-n apple") == "apple"
    assert score.normalize("the-end") == "theend"


@pytest.mark.parametrize("pred, truth, f1", [
    ("the cat sat", "cat sat down", 0.8),  # precision 1, recall 2/3
    ("x x y", "x y y", 2 / 3),  # bags: one x and one y shared
    ("red", "blue", 0.0),
    ("", "blue", 0.0),
    ("Blue!", "the blue", 1.0),
    ("a b c d", "d", 0.5),  # "a" is an article: pred is b c d; precision 1/3, recall 1
])
def test_token_f1_by_hand(pred, truth, f1):
    assert score.token_f1(pred, truth) == pytest.approx(f1)


def test_reference_types():
    answers = [ann(unanswerable=True, extractive_spans=["x"]), ann(extractive_spans=["first", "second"]),
               ann(free_form_answer="free text"), ann(yes_no=True), ann(yes_no=False), ann(), {"answer": "odd"},
               "odd", ann(extractive_spans=[], free_form_answer="", yes_no=None)]
    assert score.references(answers) == [("Unanswerable", "none"), ("first, second", "extractive"),
                                         ("free text", "abstractive"), ("Yes", "boolean"), ("No", "boolean")]
    assert score.score("x", answers)["skipped"] == 4
    assert score.references(None) == []


def test_extractive_spans_win_over_free_form():
    assert score.references([ann(extractive_spans=["span"], free_form_answer="free")]) == [("span", "extractive")]


def test_best_takes_the_first_on_ties():
    refs = [("blue sky", "abstractive"), ("blue sea", "extractive"), ("blue sky", "boolean")]
    assert score.best("blue sky", refs) == (1.0, "abstractive")
    assert score.best("blue", refs) == (pytest.approx(2 / 3), "abstractive")
    assert score.best("blue sea", refs) == (1.0, "extractive")
    assert score.best("red", refs) == (0.0, "abstractive")
    assert score.best("anything", []) == (0.0, None)


@pytest.mark.parametrize("text, final", [
    ("Reasoning.\nFinal answer: 42", "42"),
    ("**Final answer:** 42", "42"),
    ("Final answer: **42**", "42"),
    ("final ANSWER: lower case works", "lower case works"),
    ("  _Final answer:_ `yes`  ", "yes"),
    ("Final answer: first\nmore text\nFinal answer: second", "second"),
    ("Final answer: kept\nFinal answer:   ", None),  # the last such line counts, even when empty
    ("The final answer: is not at the start", None),
    ("No answer line here.", None),
    ("Final answer:", None),
    ("Final answer: ** **", None),
    ("", None),
])
def test_final_answer_forms(text, final):
    assert score.final_answer(text) == final


def test_score_dict():
    answers = [ann(extractive_spans=["harbour library"]), ann(free_form_answer="a library by the harbour")]
    out = score.score("It is the harbour library.\nFinal answer: the harbour library", answers)
    assert out == {"final": "the harbour library", "f1_final": 1.0, "f1_full": pytest.approx(out["f1_full"]),
                   "type_final": "extractive", "type_full": out["type_full"], "references": 2, "skipped": 0}
    assert 0 < out["f1_full"] < 1
    none = score.score("No final line.", answers)
    assert (none["final"], none["f1_final"], none["type_final"]) == (None, None, None)
    assert score.score("Final answer: x", [])["references"] == 0
