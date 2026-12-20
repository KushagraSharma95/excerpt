"""The study's offline table, size strata and plans (excerptbench.cc.study, `cc offline-rows`, `cc plan-study`)."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

from test_cc_support import MODEL, library_split

from excerptbench.cc import cli, study
from excerptbench.cc import plan as plans
from excerptbench.cc.spec import ARMS
from excerptbench.cc.study import OfflineError, StudyError
from excerptbench.files import InputError
from excerptbench.live import prepare as live_prepare


def row(split, qid, doc_id, reader, file_tokens, tokens, hit=True, strict=True, any_=True, coverage=1.0, **kw):
    """A row as the offline stage writes it, with keys the study does not use."""
    out = {"dataset": "qasper", "variant": "question", "split": split, "qid": qid, "doc_id": doc_id,
           "reader": reader, "file_tokens": file_tokens, "tokens": tokens, "hit": hit, "strict": strict,
           "any": any_, "coverage": coverage, "covered": tokens, "call_tokens": [tokens], "whole": False,
           "tool_calls": 1, "has_strict": True, "text_only": True}
    out.update(kw)
    return out


def write_rows(path: Path, rows) -> Path:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


FULL = [
    row("train", "q2", "doc-b", "whole", 40, 40),
    row("train", "q2", "doc-b", "bm25-nodes@4", 40, 12, hit=False, strict=False, coverage=0.5),
    row("train", "q1", "doc-a", "bm25@4", 30, 7),  # another reader
    row("train", "q1", "doc-a", "whole", 30, 30),
    row("hotpotqa", "q9", "doc-z", "whole", 5, 5, dataset="hotpotqa"),  # another data set
    row("train", "q1", "doc-a", "whole", 30, 30, variant="keywords"),  # another variant
    row("train", "q1", "doc-a", "bm25-nodes@4", 30, 9, strict=False, coverage=0.75),
    row("test", "q3", "doc-c", "bm25-nodes@4", 50, 20),
    row("test", "q3", "doc-c", "whole", 50, 50),
    row("train", "q4", "doc-a", "oracle", "no size", None),  # rows of other readers are not checked
]
REDUCED = (
    '{"any":true,"coverage":1.0,"doc_id":"doc-c","file_tokens":50,"hit":true,"qid":"q3","reader":"bm25-nodes@4",'
    '"split":"test","strict":true,"tokens":20}\n'
    '{"any":true,"coverage":1.0,"doc_id":"doc-c","file_tokens":50,"hit":true,"qid":"q3","reader":"whole",'
    '"split":"test","strict":true,"tokens":50}\n'
    '{"any":true,"coverage":0.75,"doc_id":"doc-a","file_tokens":30,"hit":true,"qid":"q1","reader":"bm25-nodes@4",'
    '"split":"train","strict":false,"tokens":9}\n'
    '{"any":true,"coverage":1.0,"doc_id":"doc-a","file_tokens":30,"hit":true,"qid":"q1","reader":"whole",'
    '"split":"train","strict":true,"tokens":30}\n'
    '{"any":true,"coverage":0.5,"doc_id":"doc-b","file_tokens":40,"hit":false,"qid":"q2","reader":"bm25-nodes@4",'
    '"split":"train","strict":false,"tokens":12}\n'
    '{"any":true,"coverage":1.0,"doc_id":"doc-b","file_tokens":40,"hit":true,"qid":"q2","reader":"whole",'
    '"split":"train","strict":true,"tokens":40}\n')
TABLE = {"test": {"q3": {"doc_id": "doc-c", "file_tokens": 50, "nodes_tokens": 20, "hit": True, "strict": True}},
         "train": {"q1": {"doc_id": "doc-a", "file_tokens": 30, "nodes_tokens": 9, "hit": True, "strict": False},
                   "q2": {"doc_id": "doc-b", "file_tokens": 40, "nodes_tokens": 12, "hit": False,
                          "strict": False}}}


def call(capsys, *argv):
    code = cli.main([str(a) for a in argv])
    out, err = capsys.readouterr()
    return code, out, err


# ---------------------------------------------------------------- the offline table

def test_offline_rows_keep_the_two_readers_sorted(tmp_path):
    rows = write_rows(tmp_path / "confirm_rows.jsonl", FULL)
    counts, sha = study.offline_rows(rows, tmp_path / "out" / "offline.jsonl")
    text = (tmp_path / "out" / "offline.jsonl").read_text(encoding="ascii")
    assert text == REDUCED
    assert counts == {"test": 1, "train": 2}
    assert sha == hashlib.sha256(REDUCED.encode("ascii")).hexdigest()


def test_load_offline_reads_the_rows_file_and_the_reduced_table_alike(tmp_path):
    rows = write_rows(tmp_path / "confirm_rows.jsonl", FULL)
    reduced = tmp_path / "offline.jsonl"
    reduced.write_text(REDUCED, encoding="ascii")
    for path in (rows, reduced):
        table, sha = study.load_offline(path)
        assert table == TABLE
        assert sha == hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_offline_command(tmp_path, capsys):
    rows = write_rows(tmp_path / "confirm_rows.jsonl", FULL)
    out = tmp_path / "offline.jsonl"
    code, printed, err = call(capsys, "offline-rows", "--rows", rows, "--out", out)
    assert (code, err) == (0, "")
    sha = hashlib.sha256(REDUCED.encode("ascii")).hexdigest()
    assert printed == f"{out}: questions per split test 1, train 2; sha256 {sha}\n"
    code, printed, err = call(capsys, "offline-rows", "--rows", rows, "--out", out)
    assert code == 2 and "exists" in err and out.read_text(encoding="ascii") == REDUCED


def bad_tables():
    """(rows, words of the error) for every refusal of the table."""
    good = [row("train", "q1", "doc-a", "whole", 30, 30), row("train", "q1", "doc-a", "bm25-nodes@4", 30, 9)]
    yield good[:1], "question q1 of train has no row of the reader bm25-nodes@4"
    yield good[1:], "question q1 of train has no row of the reader whole"
    yield good + good[:1], "question q1 of train has two rows of the reader whole"
    yield [good[0], dict(good[1], doc_id="doc-b")], "question q1 of train: the readers whole and bm25-nodes@4 " \
                                                    "differ in doc_id"
    yield [good[0], dict(good[1], file_tokens=31)], "differ in file_tokens"
    yield [row("train", "q1", "doc-a", "bm25@4", 30, 9)], "no rows of the readers"
    for key, value, words in (("file_tokens", "30", "file_tokens must be a non-negative integer"),
                              ("file_tokens", True, "file_tokens must be"), ("file_tokens", 30.0, "file_tokens"),
                              ("tokens", -1, "tokens must be a non-negative integer"),
                              ("hit", 1, "hit must be true or false"), ("strict", None, "strict must be"),
                              ("any", "true", "any must be"), ("coverage", 1.5, "coverage must be a number"),
                              ("coverage", True, "coverage"), ("coverage", None, "coverage"),
                              ("qid", "", "qid must be a non-empty string"), ("doc_id", 7, "doc_id must be"),
                              ("split", None, "split must be")):
        yield [good[0], dict(good[1], **{key: value})], f"line 2: {words}"


@pytest.mark.parametrize("rows, words", list(bad_tables()))
def test_each_refusal_of_the_table(tmp_path, rows, words):
    path = write_rows(tmp_path / "rows.jsonl", rows)
    for read in (study.load_offline, lambda p: study.offline_rows(p, tmp_path / "out.jsonl")):
        with pytest.raises(OfflineError, match=words) as e:
            read(path)
        assert str(path) in str(e.value)
    assert not (tmp_path / "out.jsonl").exists()


def test_unreadable_tables(tmp_path):
    good = json.dumps(row("train", "q1", "doc-a", "whole", 30, 30))
    for text, words in ((good + "\n{not json\n", "line 2: not valid JSON"), ("[1, 2]\n", "line 1: expected a JSON"),
                        ('{"coverage": NaN, "reader": "whole", "split": "a", "qid": "b", "doc_id": "c", '
                         '"file_tokens": 1, "tokens": 1, "hit": true, "strict": true, "any": true}',
                         "line 1: not valid JSON \\(NaN is not a number\\)")):
        path = tmp_path / "rows.jsonl"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(OfflineError, match=words):
            study.load_offline(path)
    path.write_bytes(b"\xff\xfe")
    with pytest.raises(OfflineError, match="not UTF-8"):
        study.load_offline(path)
    with pytest.raises(OfflineError, match="cannot read the offline table"):
        study.load_offline(tmp_path / "missing.jsonl")
    assert issubclass(OfflineError, InputError) and issubclass(StudyError, InputError)


def strict_cases():
    """(text replaced in the first row, its replacement, words of the error): inputs the strict reader refuses."""
    yield '"tokens": 30,', '"tokens": 1234567890123456,', "an integer of 16 digits"
    yield '"tokens": 30,', '"tokens": ' + "7" * 400 + ",", "an integer of 400 digits"
    yield '"coverage": 1.0,', '"coverage": ' + "1" * 400 + ",", "an integer of 400 digits"
    yield '"coverage": 1.0,', '"coverage": 1e400,', "1e400 is not a finite number"
    yield '"coverage": 1.0,', '"coverage": Infinity,', "Infinity is not a number"
    yield '"coverage": 1.0,', '"coverage": -Infinity,', "-Infinity is not a number"
    yield '"hit": true,', '"hit": true, "hit": false,', "the key 'hit' occurs twice in one object"


@pytest.mark.parametrize("old, new, words", list(strict_cases()))
def test_the_offline_commands_read_rows_strictly(tmp_path, capsys, old, new, words):
    good = [row("train", "q1", "doc-a", "whole", 30, 30), row("train", "q1", "doc-a", "bm25-nodes@4", 30, 9)]
    text = "".join(json.dumps(r) + "\n" for r in good)
    assert text.count(old) >= 1
    path = tmp_path / "rows.jsonl"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(OfflineError, match=f"line 1: not valid JSON \\(.*{re.escape(words)}"):
        study.load_offline(path)
    for argv in (["offline-rows", "--rows", path, "--out", tmp_path / "out.jsonl"],
                 ["plan-study", "--offline", path, "--split", "train", "--kind", "calibration", "--seed", 1,
                  "--per-stratum", 1, "--out", tmp_path / "out.plan"]):
        code, printed, err = call(capsys, *argv)
        assert code == 2 and printed == "" and err.count("\n") == 1 and words in err and str(path) in err
    assert sorted(p.name for p in tmp_path.iterdir()) == ["rows.jsonl"]


def test_write_new_never_overwrites(tmp_path):
    path = tmp_path / "a" / "b.txt"
    assert study.write_new(path, "x\n") == hashlib.sha256(b"x\n").hexdigest()
    with pytest.raises(InputError, match="exists"):
        study.write_new(path, "y\n")
    assert path.read_text(encoding="utf-8") == "x\n"


# ---------------------------------------------------------------- strata

def test_strata_by_hand():
    # sorted sizes 1 3 3 3 5 7 9: t1 = sizes[7 // 3] = sizes[2] = 3, t2 = sizes[14 // 3] = sizes[4] = 5
    stratum, thresholds = study.strata({"a": 5, "b": 1, "c": 3, "d": 3, "e": 9, "f": 7, "g": 3})
    assert thresholds == (3, 5)
    assert stratum == {"b": 0, "c": 1, "d": 1, "g": 1, "a": 2, "e": 2, "f": 2}
    assert study.strata({}) == ({}, (0, 0))
    assert study.strata({"a": 4}) == ({"a": 2}, (4, 4))  # sizes[0] for both thresholds


def test_strata_thresholds_where_the_length_is_a_multiple_of_three():
    # sorted sizes 10 20 30 40 50 60: t1 = sizes[6 // 3] = sizes[2] = 30, t2 = sizes[12 // 3] = sizes[4] = 50
    stratum, thresholds = study.strata({f"q{i}": 10 * i for i in range(1, 7)})
    assert thresholds == (30, 50)
    assert stratum == {"q1": 0, "q2": 0, "q3": 1, "q4": 1, "q5": 2, "q6": 2}
    # nine sizes 1..9: t1 = sizes[3] = 4, t2 = sizes[18 // 3] = sizes[6] = 7; three questions per stratum
    stratum, thresholds = study.strata({f"q{i}": i for i in range(1, 10)})
    assert thresholds == (4, 7) and sorted(stratum.values()) == [0, 0, 0, 1, 1, 1, 2, 2, 2]


def test_strata_follow_the_live_corpus_rule():
    split = library_split(7, ("maps", "garden"))  # 14 questions, two per document, sizes grow with the document
    corpus = live_prepare.corpus(split, 3, 10 ** 6)
    assert len(corpus.eligible) == 14
    stratum, thresholds = study.strata(dict(corpus.size))
    assert stratum == corpus.stratum and thresholds == corpus.thresholds
    assert sorted(set(stratum.values())) == [0, 1, 2]


# ---------------------------------------------------------------- plans

SIZES = {"q1": 10, "q10": 10, "q2": 20, "q3": 30, "q4": 40, "q5": 50, "q6": 60, "q7": 70, "q8": 80, "q9": 90}
DOCS = dict({q: "doc-" + q[1:] for q in SIZES}, q10="doc-1")  # q1 and q10 share a document


def table(split="train"):
    return {split: {q: {"doc_id": DOCS[q], "file_tokens": n, "nodes_tokens": n // 2, "hit": True, "strict": True}
                    for q, n in SIZES.items()}}


def seeded(seed, qids):
    """Questions in the order of sha256(f"{seed}|qasper|{qid}")."""
    return sorted(qids, key=lambda q: hashlib.sha256(f"{seed}|qasper|{q}".encode("utf-8")).hexdigest())


def first(seed, qid):
    return ARMS[int(hashlib.sha256(f"{seed}|{qid}|order".encode("utf-8")).hexdigest(), 16) % 2]


def sessions_of(seed, chosen, stratum_of):
    out = []
    for qid in chosen:
        a = first(seed, qid)
        for arm in (a, "nodes" if a == "whole" else "whole"):
            out.append({"n": len(out), "qid": qid, "doc_id": DOCS[qid], "arm": arm, "stratum": stratum_of[qid],
                        "file_tokens": SIZES[qid]})
    return out


# sorted sizes 10 10 20 30 40 50 60 70 80 90: t1 = sizes[10 // 3] = sizes[3] = 30, t2 = sizes[20 // 3] = sizes[6] = 60
STRATUM = {"q1": 0, "q10": 0, "q2": 0, "q3": 1, "q4": 1, "q5": 1, "q6": 2, "q7": 2, "q8": 2, "q9": 2}


def by_stratum(order):
    return [[q for q in order if STRATUM[q] == k] for k in range(3)]


def test_a_plan_by_hand():
    plan = study.plan_study(table(), "f" * 64, "train", "calibration", 5, 2, MODEL)
    s = by_stratum(seeded(5, SIZES))
    chosen = [s[0][0], s[1][0], s[2][0], s[0][1], s[1][1], s[2][1]]  # pick k: candidate k // 3 of stratum k % 3
    assert plan == {"protocol": "cc-1", "kind": "calibration", "seed": 5, "dataset": "qasper", "split": "train",
                    "model": MODEL, "thresholds": [30, 60], "sessions": sessions_of(5, chosen, STRATUM),
                    "instructions": "neutral",
                    "source": {"offline_sha256": "f" * 64, "per_stratum": 2, "kept": 10, "excluded": 0,
                               "within": None}}
    assert plans.variant(plan) == "neutral"


def test_questions_may_share_a_document():
    plan = study.plan_study(table(), "0" * 64, "train", "calibration", 5, 3, MODEL)
    assert {s["qid"] for s in plan["sessions"] if s["stratum"] == 0} == {"q1", "q10", "q2"}
    assert sum(1 for s in plan["sessions"] if s["doc_id"] == "doc-1") == 4


def test_exclusions_leave_the_strata_alone():
    other = study.plan_study(table(), "0" * 64, "train", "calibration", 5, 1, MODEL)
    gone = [s["qid"] for s in other["sessions"][::2]]
    plan = study.plan_study(table(), "0" * 64, "train", "exploratory", 5, 2, MODEL, "urged", [other])
    s = by_stratum([q for q in seeded(5, SIZES) if q not in gone])
    assert [x["qid"] for x in plan["sessions"][::2]] == [s[0][0], s[1][0], s[2][0], s[0][1], s[1][1], s[2][1]]
    assert plan["thresholds"] == [30, 60] and plan["source"]["excluded"] == 3 and plan["source"]["kept"] == 10
    assert plan["instructions"] == "urged" and not set(gone) & {x["qid"] for x in plan["sessions"]}
    hand = dict(other, sessions=[dict(x, qid="elsewhere") for x in other["sessions"]])
    unrelated = study.plan_study(table(), "0" * 64, "train", "exploratory", 5, 2, MODEL, exclude=[hand])
    assert unrelated["source"]["excluded"] == 0


def test_within_takes_that_plans_order_of_first_appearance():
    outer = {"protocol": "cc-1", "kind": "calibration", "seed": 5, "dataset": "qasper", "split": "train",
             "model": MODEL, "thresholds": [30, 60], "sessions": []}
    for qid in ("q9", "q2", "q5", "q1", "q4", "q7"):  # not the seeded order
        for arm in ARMS:
            outer["sessions"].append({"n": len(outer["sessions"]), "qid": qid, "doc_id": DOCS[qid], "arm": arm,
                                      "stratum": 2, "file_tokens": 1})
    plans.validate(outer)
    plan = study.plan_study(table(), "0" * 64, "train", "exploratory", 5, 2, MODEL, within=outer)
    assert [x["qid"] for x in plan["sessions"][::2]] == ["q2", "q5", "q9", "q1", "q4", "q7"]
    assert [x["stratum"] for x in plan["sessions"][::2]] == [0, 1, 2, 0, 1, 2]  # strata of the table
    assert plan["source"]["within"] == plans.plan_hash(outer) and plan["source"]["excluded"] == 0
    drop = dict(outer, sessions=outer["sessions"][:2])  # q9
    plan = study.plan_study(table(), "0" * 64, "train", "exploratory", 5, 1, MODEL, exclude=[drop], within=outer)
    assert [x["qid"] for x in plan["sessions"][::2]] == ["q2", "q5", "q7"] and plan["source"]["excluded"] == 1
    with pytest.raises(StudyError, match="stratum 2 of qasper train has 1 candidates, fewer than 2"):
        study.plan_study(table(), "0" * 64, "train", "exploratory", 5, 2, MODEL, exclude=[drop], within=outer)


def test_a_main_plan_nested_in_a_main_plan():
    big = study.plan_study(table("test"), "0" * 64, "test", "main", 8, 3, MODEL)
    small = study.plan_study(table("test"), "0" * 64, "test", "secondary", 8, 2, MODEL, "urged", within=big)
    assert small["sessions"] == big["sessions"][:12]  # the first two picks of each stratum, in the same order
    assert small["kind"] == "secondary" and small["source"]["within"] == plans.plan_hash(big)


@pytest.mark.parametrize("split, kind, instructions, n, words", [
    ("train", "trial", "neutral", 1, "kind must be one of"),
    ("train", "smoke", "neutral", 1, "kind must be one of"),
    ("test", "calibration", "neutral", 1, "drawn from the split train"),
    ("test", "exploratory", "neutral", 1, "drawn from the split train"),
    ("train", "main", "neutral", 1, "drawn from the split test"),
    ("train", "secondary", "neutral", 1, "drawn from the split test"),
    ("train", "calibration", "urged", 1, "only for the kinds"),
    ("test", "main", "urged", 1, "only for the kinds"),
    ("train", "calibration", "loud", 1, "instructions must be one of"),
    ("train", "calibration", "neutral", 0, "positive integer"),
    ("train", "calibration", "neutral", True, "positive integer"),
    ("train", "calibration", "neutral", 4, "stratum 0 of qasper train has 3 candidates, fewer than 4"),
])
def test_refusals(split, kind, instructions, n, words):
    with pytest.raises(StudyError, match=words):
        study.plan_study(dict(table("train"), test=table("test")["test"]), "0" * 64, split, kind, 5, n, MODEL,
                         instructions)


def test_more_refusals():
    with pytest.raises(StudyError, match="no questions of the split 'test'"):
        study.plan_study(table(), "0" * 64, "test", "main", 5, 1, MODEL)
    with pytest.raises(StudyError, match="unknown model"):
        study.plan_study(table(), "0" * 64, "train", "calibration", 5, 1, "claude-other")
    other = study.plan_study(table(), "0" * 64, "train", "calibration", 5, 1, MODEL)
    with pytest.raises(StudyError, match="--seed must be the same"):
        study.plan_study(table(), "0" * 64, "train", "exploratory", 6, 1, MODEL, within=other)
    test_plan = study.plan_study(table("test"), "0" * 64, "test", "main", 5, 1, MODEL)
    with pytest.raises(StudyError, match="is of qasper test, not qasper train"):
        study.plan_study(table(), "0" * 64, "train", "exploratory", 5, 1, MODEL, within=test_plan)
    stranger = dict(other, sessions=[dict(s, qid="q99") for s in other["sessions"][:1]])
    with pytest.raises(StudyError, match="question q99 of the --within plan is not in the offline table"):
        study.plan_study(table(), "0" * 64, "train", "exploratory", 5, 1, MODEL, within=stranger)
    moved = dict(other, sessions=[dict(s, doc_id="doc-x") for s in other["sessions"]])
    with pytest.raises(StudyError, match="has the document doc-x"):
        study.plan_study(table(), "0" * 64, "train", "exploratory", 5, 1, MODEL, within=moved)
    with pytest.raises(StudyError, match="data set synthetic"):
        study.plan_study(table(), "0" * 64, "train", "exploratory", 5, 1, MODEL, exclude=[dict(other,
                                                                                            dataset="synthetic")])


# ---------------------------------------------------------------- the command

def reduced_file(tmp_path: Path) -> Path:
    rows = []
    for split in ("train", "test"):
        for q, n in SIZES.items():
            rows.append(row(split, q, DOCS[q], "whole", n, n))
            rows.append(row(split, q, DOCS[q], "bm25-nodes@4", n, n // 2))
    return write_rows(tmp_path / "offline.jsonl", rows)


def test_plan_study_command(tmp_path, capsys):
    offline = reduced_file(tmp_path)
    out = tmp_path / "plans" / "calibration.plan"
    code, printed, err = call(capsys, "plan-study", "--offline", offline, "--split", "train", "--kind",
                              "calibration", "--seed", 5, "--per-stratum", 2, "--out", out)
    assert (code, err) == (0, "")
    plan = plans.load(out)
    table_, sha = study.load_offline(offline)
    assert plan == study.plan_study(table_, sha, "train", "calibration", 5, 2, MODEL)
    assert out.read_text(encoding="utf-8") == plans.dumps(plan)
    assert printed == (f"{out}: 6 questions, 12 sessions, questions per stratum [2, 2, 2], thresholds [30, 60], "
                       f"plan sha256 {plans.plan_hash(plan)}\n")
    second = tmp_path / "plans" / "exploratory.plan"
    code, printed, err = call(capsys, "plan-study", "--offline", offline, "--split", "train", "--kind",
                              "exploratory", "--seed", 5, "--per-stratum", 1, "--instructions", "urged",
                              "--exclude", out, "--model", "sonnet", "--out", second)
    assert code == 0, err
    explored = plans.load(second)
    assert explored["model"] == "claude-sonnet-5-5" and explored["source"]["excluded"] == 6
    assert explored["instructions"] == "urged"
    nested = tmp_path / "plans" / "nested.plan"
    code, printed, err = call(capsys, "plan-study", "--offline", offline, "--split", "train", "--kind",
                              "exploratory", "--seed", 5, "--per-stratum", 1, "--within", out, "--out", nested)
    assert code == 0, err
    assert plans.load(nested)["source"]["within"] == plans.plan_hash(plan)


@pytest.mark.parametrize("change, words", [
    ({"--split": "test"}, "drawn from the split train"),
    ({"--kind": "trial"}, "invalid choice"),
    ({"--split": "dev"}, "invalid choice"),
    ({"--instructions": "urged"}, "only for the kinds"),
    ({"--instructions": "loud"}, "invalid choice"),
    ({"--per-stratum": 0}, "positive integer"),
    ({"--per-stratum": 4}, "fewer than 4"),
])
def test_plan_study_refusals(tmp_path, capsys, change, words):
    offline = reduced_file(tmp_path)
    args = {"--offline": offline, "--split": "train", "--kind": "calibration", "--seed": 5, "--per-stratum": 1,
            "--out": tmp_path / "x.plan"}
    args.update(change)
    code, printed, err = call(capsys, "plan-study", *[str(v) for kv in args.items() for v in kv])
    assert code == 2 and printed == "" and words in err and len(err.splitlines()) == 1
    assert not (tmp_path / "x.plan").exists()


def test_plan_study_never_overwrites(tmp_path, capsys):
    offline = reduced_file(tmp_path)
    out = tmp_path / "x.plan"
    out.write_text("keep\n", encoding="utf-8")
    code, printed, err = call(capsys, "plan-study", "--offline", offline, "--split", "train", "--kind",
                              "calibration", "--seed", 5, "--per-stratum", 1, "--out", out)
    assert code == 2 and "exists" in err and out.read_text(encoding="utf-8") == "keep\n"
