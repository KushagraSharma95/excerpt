"""The trial plan (ogbench.cc.plan)."""
from __future__ import annotations

import hashlib
import json

import pytest

from test_cc_support import MODEL, library_plan, library_split

from ogbench.cc import plan as plans
from ogbench.cc.plan import PlanError
from ogbench.cc.spec import ARMS, canonical
from ogbench.live import prepare as live_prepare


@pytest.fixture(scope="module")
def split():
    return library_split(6, ("maps", "garden"))  # 12 questions on 6 documents, two documents per stratum


def questions(plan):
    return [s["qid"] for s in plan["sessions"][::2]]


def test_plan_shape(split):
    plan = library_plan(split, 3)
    assert set(plan) == set(plans.PLAN_KEYS)
    assert (plan["protocol"], plan["kind"], plan["seed"], plan["dataset"], plan["split"], plan["model"]) == \
        ("cc-1", "trial", 0, "synthetic", "train", MODEL)
    corpus = live_prepare.corpus(split, 0, 10 ** 6)
    assert plan["thresholds"] == list(corpus.thresholds)
    for s in plan["sessions"]:
        assert set(s) == set(plans.SESSION_KEYS)
        assert s["stratum"] == corpus.stratum[s["qid"]] and s["file_tokens"] == corpus.size[s["qid"]]
        assert s["doc_id"] == corpus.questions[s["qid"]].doc_id


def test_deterministic_for_a_seed(split):
    assert library_plan(split, 4, seed=3) == library_plan(split, 4, seed=3)


def test_seeds_differ(split):
    plans_by_seed = [library_plan(split, 4, seed=s) for s in range(4)]
    assert len({json.dumps(p["sessions"]) for p in plans_by_seed}) > 1


def test_round_robin_over_strata(split):
    for seed in range(5):
        plan = library_plan(split, 6, seed=seed)
        assert [s["stratum"] for s in plan["sessions"][::2]] == [0, 1, 2, 0, 1, 2]
    four = library_plan(split, 4)
    assert [s["stratum"] for s in four["sessions"][::2]] == [0, 1, 2, 0]


def test_questions_follow_the_seeded_order_within_a_stratum(split):
    corpus = live_prepare.corpus(split, 5, 10 ** 6)
    plan = library_plan(split, 3, seed=5)
    for qid in questions(plan):
        k = corpus.stratum[qid]
        assert qid == next(q for q in corpus.eligible if corpus.stratum[q] == k)


def test_distinct_documents(split):
    plan = library_plan(split, 6)
    docs = [s["doc_id"] for s in plan["sessions"][::2]]
    assert len(docs) == len(set(docs)) == 6


def test_arm_order_rule_and_adjacent_arms(split):
    for seed in range(4):
        plan = library_plan(split, 6, seed=seed)
        sessions = plan["sessions"]
        assert [s["n"] for s in sessions] == list(range(len(sessions)))
        for a, b in zip(sessions[::2], sessions[1::2]):
            assert a["qid"] == b["qid"] and {a["arm"], b["arm"]} == set(ARMS)
            digest = hashlib.sha256(f"{seed}|{a['qid']}|order".encode("utf-8")).hexdigest()
            assert a["arm"] == ARMS[int(digest, 16) % 2] == plans.first_arm(seed, a["qid"])
    firsts = {plans.first_arm(0, f"q{i}") for i in range(20)}
    assert firsts == set(ARMS)


def test_too_few_questions(split):
    with pytest.raises(PlanError, match="cannot supply 7"):
        library_plan(split, 7)
    with pytest.raises(PlanError):
        library_plan(library_split(2), 1)  # with two documents, stratum 0 is empty
    for bad in (0, -1, True, "3"):
        with pytest.raises(PlanError):
            plans.trial(split, 0, bad, MODEL, 10 ** 6)
    with pytest.raises(PlanError, match="unknown model"):
        plans.trial(split, 0, 1, "claude-other", 10 ** 6)


def test_hash_is_stable(split, tmp_path):
    plan = library_plan(split, 3)
    assert plans.plan_hash(plan) == hashlib.sha256(canonical(plan).encode("utf-8")).hexdigest()
    path = tmp_path / "plan.json"
    plans.dump(plan, path)
    assert path.read_text(encoding="utf-8") == plans.dumps(plan)
    assert plans.plan_hash(plans.load(path)) == plans.plan_hash(plan)
    assert plans.plan_hash(library_plan(split, 3)) == plans.plan_hash(plan)


def bad_plans(plan):
    yield "missing keys", {k: v for k, v in plan.items() if k != "sessions"}
    yield "protocol", dict(plan, protocol="cc-0")
    yield "kind", dict(plan, kind="other")
    yield "unknown model", dict(plan, model="gpt")
    yield "plain name", dict(plan, dataset="../escape")
    yield "plain name", dict(plan, split="a/b")
    yield "plain name", dict(plan, dataset="")
    yield "non-empty list", dict(plan, sessions=[])
    s = plan["sessions"]
    yield "keys", dict(plan, sessions=[{k: v for k, v in s[0].items() if k != "stratum"}] + s[1:])
    yield "n must run", dict(plan, sessions=[s[1], s[0]] + s[2:])
    yield "n must run", dict(plan, sessions=[dict(s[0], n=True)] + s[1:])
    yield "unknown arm", dict(plan, sessions=[dict(s[0], arm="grep")] + s[1:])
    yield "two sessions", dict(plan, sessions=[s[0], dict(s[0], n=1)] + [dict(x, n=x["n"]) for x in s[2:]])
    yield "must be strings", dict(plan, sessions=[dict(s[0], qid=1)] + s[1:])
    yield "JSON object", [plan]


def test_validation(split):
    plan = library_plan(split, 2)
    plans.validate(plan)
    for words, bad in bad_plans(plan):
        with pytest.raises(PlanError, match=words):
            plans.validate(bad)


def test_load_errors(tmp_path):
    path = tmp_path / "plan.json"
    with pytest.raises(PlanError, match="cannot read"):
        plans.load(path)
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(PlanError, match="cannot read"):
        plans.load(path)
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(PlanError, match="missing keys"):
        plans.load(path)
