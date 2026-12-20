"""The trial plan (excerptbench.cc.plan)."""
from __future__ import annotations

import hashlib
import json
import re

import pytest

from test_cc_support import MODEL, library_plan, library_split, make_config

from excerptbench.cc import plan as plans
from excerptbench.cc.plan import PlanError
from excerptbench.cc.spec import ARMS, canonical
from excerptbench.live import prepare as live_prepare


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
    yield "instructions must be one of", dict(plan, instructions="loud")
    yield "instructions must be one of", dict(plan, instructions=["urged"])
    yield "instructions must be one of", dict(plan, instructions=None)
    yield "source must be an object", dict(plan, source=[])
    yield "source must be an object", dict(plan, source=None)
    for seed in (True, None, 1.0, "1", 10 ** 15):
        yield "seed must be an integer", dict(plan, seed=seed)
    for thresholds in (None, (1, 2), [1, -1], [True, 2], [1.0, 2], ["1"]):
        yield "thresholds must be a list of non-negative integers", dict(plan, thresholds=thresholds)
    for stratum in (3, -1, True, False, 1.0, float("nan"), "0"):
        yield "stratum must be null or one of", dict(plan, sessions=[dict(s[0], stratum=stratum)] + s[1:])
    for size in (-1, True, 2.0, float("inf"), "5"):
        yield "file_tokens must be null or a non-negative integer", \
            dict(plan, sessions=[dict(s[0], file_tokens=size)] + s[1:])


def test_validation(split):
    plan = library_plan(split, 2)
    plans.validate(plan)
    for words, bad in bad_plans(plan):
        with pytest.raises(PlanError, match=words):
            plans.validate(bad)


def test_study_kinds_and_keys(split):
    plan = library_plan(split, 2)
    assert plans.KINDS == ("trial", "smoke", "calibration", "exploratory", "main", "secondary")
    assert plans.MAIN_KINDS == ("main", "secondary")
    for kind in plans.KINDS:
        for variant in ("neutral", "urged"):
            study_plan = dict(plan, kind=kind, split=plans.SPLIT_OF_KIND.get(kind, "train"), instructions=variant,
                              source={"per_stratum": 1})
            plans.validate(study_plan)
            assert plans.variant(study_plan) == variant
    assert plans.variant(plan) == "neutral"


def test_a_kind_is_tied_to_its_split(split):
    plan = library_plan(split, 2)
    assert plans.SPLIT_OF_KIND == {"calibration": "train", "exploratory": "train", "main": "test",
                                   "secondary": "test"}
    from excerptbench.cc import study
    assert study.SPLIT_OF_KIND is plans.SPLIT_OF_KIND
    for kind, words in (("calibration", "a calibration plan is of the split train, not test"),
                        ("exploratory", "a exploratory plan is of the split train, not test"),
                        ("trial", "only plans of the kinds ['main', 'secondary'] are of the split test, not a trial"),
                        ("smoke", "not a smoke plan")):
        with pytest.raises(PlanError, match=re.escape(words)):
            plans.validate(dict(plan, kind=kind, split="test"))
    for kind in plans.MAIN_KINDS:
        with pytest.raises(PlanError, match=f"a {kind} plan is of the split test, not train"):
            plans.validate(dict(plan, kind=kind))
        with pytest.raises(PlanError, match=f"a {kind} plan is of the split test, not dev"):
            plans.validate(dict(plan, kind=kind, split="dev"))
        plans.validate(dict(plan, kind=kind, split="test"))
    for kind in ("trial", "smoke"):  # any split but test
        plans.validate(dict(plan, kind=kind, split="dev"))
    smoke = {"protocol": "cc-1", "kind": "smoke", "seed": 0, "dataset": "smoke", "split": "synthetic", "model": MODEL,
             "thresholds": [], "sessions": [{"n": 0, "qid": "smoke-1", "doc_id": "d", "arm": "nodes", "stratum": None,
                                             "file_tokens": 12}]}
    plans.validate(smoke)
    plans.validate(dict(smoke, sessions=[dict(smoke["sessions"][0], file_tokens=None)]))


def test_the_command_refuses_a_plan_whose_kind_does_not_fit_its_split(tmp_path, capsys):
    from conftest import write_live_data
    from excerptbench.cc import cli
    data = write_live_data(tmp_path / "data")
    config = tmp_path / "config.json"
    config.write_text(make_config(tmp_path, {}).to_json(), encoding="utf-8")
    plan = dict(OLD, kind="calibration", split="test", sessions=[dict(s, qid="g2-0-0", doc_id="G2.0")
                                                                 for s in OLD["sessions"]])
    for name, bad, words in (("relabelled", plan, "a calibration plan is of the split train, not test"),
                             ("trial", dict(plan, kind="trial"), "are of the split test, not a trial plan")):
        path = tmp_path / f"{name}.plan"
        path.write_text(json.dumps(bad), encoding="utf-8")
        code = cli.main(["check-plan", "--plan", str(path), "--data", str(data)])
        out, err = capsys.readouterr()
        assert code == 2 and out == "" and err.count("\n") == 1 and words in err, err
        code = cli.main(["run", "--config", str(config), "--plan", str(path), "--data", str(data), "--run-dir",
                         str(tmp_path / "run")])
        out, err = capsys.readouterr()
        assert code == 2 and out == "" and err.count("\n") == 1 and words in err and not (tmp_path / "run").exists()


OLD = {"protocol": "cc-1", "kind": "trial", "seed": 7, "dataset": "qasper", "split": "train",
       "model": "claude-haiku-5-5", "thresholds": [10, 20],
       "sessions": [{"n": 0, "qid": "q1", "doc_id": "doc-a", "arm": "nodes", "stratum": 0, "file_tokens": 5},
                    {"n": 1, "qid": "q1", "doc_id": "doc-a", "arm": "whole", "stratum": 0, "file_tokens": 5}]}
OLD_TEXT = ('{"dataset":"qasper","kind":"trial","model":"claude-haiku-5-5","protocol":"cc-1","seed":7,'
            '"sessions":[{"arm":"nodes","doc_id":"doc-a","file_tokens":5,"n":0,"qid":"q1","stratum":0},'
            '{"arm":"whole","doc_id":"doc-a","file_tokens":5,"n":1,"qid":"q1","stratum":0}],'
            '"split":"train","thresholds":[10,20]}')


def test_an_old_plan_stays_valid_and_keeps_its_hash(tmp_path):
    plans.validate(OLD)
    assert canonical(OLD) == OLD_TEXT
    assert plans.plan_hash(OLD) == hashlib.sha256(OLD_TEXT.encode("utf-8")).hexdigest()
    path = tmp_path / "old.plan"
    path.write_text(json.dumps(OLD), encoding="utf-8")
    assert plans.load(path) == OLD and plans.variant(plans.load(path)) == "neutral"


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


@pytest.mark.parametrize("old, new, words", [
    ('"stratum":0}', '"stratum":NaN}', "NaN is not a number"),
    ('"stratum":0}', '"stratum":Infinity}', "Infinity is not a number"),
    ('"file_tokens":5,', '"file_tokens":1e999,', "1e999 is not a finite number"),
    ('"seed":7', '"seed":1234567890123456', "an integer of 16 digits"),
    ('"seed":7', '"seed":7,"seed":8', "the key 'seed' occurs twice"),
    ('"file_tokens":5,', '"file_tokens":' + "9" * 400 + ",", "an integer of 400 digits"),
])
def test_a_plan_file_is_read_strictly(tmp_path, capsys, old, new, words):
    from excerptbench.cc import cli
    assert OLD_TEXT.count(old) >= 1
    path = tmp_path / "plan.json"
    path.write_text(OLD_TEXT.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(PlanError, match=f"cannot read the plan {re.escape(str(path))}: .*{re.escape(words)}"):
        plans.load(path)
    code = cli.main(["check-plan", "--plan", str(path), "--data", str(tmp_path / "data")])
    out, err = capsys.readouterr()
    assert code == 2 and out == "" and err.count("\n") == 1 and words in err and "Traceback" not in err


def test_a_deeply_nested_plan_is_refused(tmp_path):
    path = tmp_path / "plan.json"
    path.write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
    with pytest.raises(PlanError, match="nested too deeply"):
        plans.load(path)
