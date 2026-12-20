"""Run specs, sampling, session order, and run selection (--blocks, --repeats, --max-seconds)."""
from __future__ import annotations

import json
from collections import Counter

import pytest
from test_live_support import CQA_TRAIN, QASPER_TRAIN, block, filler, make_run, make_runner, of, records

from excerptbench import tokens
from excerptbench.datasets import Doc, Question, Split
from excerptbench.live import plan
from excerptbench.live import prepare as prep
from excerptbench.live import spec as specs
from excerptbench.live.fake import FakeClient, FakeClock
from excerptbench.live.spec import Block, RunSpec, SpecError

HAIKU, SONNET = "claude-haiku-5-5", "claude-sonnet-5-5"


# ---------------------------------------------------------------- specs

def test_presets_are_the_stated_numbers():
    conf = specs.preset("confirmatory")
    rows = [(b.name, b.model, b.context, b.questions, b.later, b.long_questions, b.long_later,
             b.repeat_questions, b.repeats, b.corpora, b.arms) for b in conf.blocks]
    test = (("qasper", "test"), ("quality", "dev"), ("conditionalqa", "dev"))
    arms = ("whole", "nodes", "grep", "index")
    assert rows == [
        ("haiku-5k", HAIKU, 5000, 60, 10, 10, 50, 0, 1, test, arms),
        ("haiku-50k", HAIKU, 50000, 60, 10, 10, 50, 20, 3, test, arms),
        ("haiku-150k", HAIKU, 150000, 60, 10, 10, 50, 0, 1, test, arms),
        ("sonnet-5k", SONNET, 5000, 40, 10, 0, 50, 0, 1, test, arms),
        ("sonnet-50k", SONNET, 50000, 40, 10, 10, 50, 0, 1, test, arms),
        ("sonnet-150k", SONNET, 150000, 20, 10, 0, 50, 0, 1, test, arms),
        ("fable-50k", "claude-fable-5-2", 50000, 20, 10, 5, 50, 0, 1, test, arms),
        ("haiku-95k", HAIKU, 95000, 40, 10, 0, 0, 0, 1, (("qasper", "test"),), ("whole", "nodes")),
    ]
    assert (conf.effort, conf.max_tokens, conf.tool_cap, conf.warmup_max_tokens, conf.keepalive_seconds,
            conf.max_attempts, conf.max_file_tokens, conf.protocol) == \
        ("medium", 8192, 8, 0, 200, 3, 30000, "live-1")
    train = (("qasper", "train"), ("quality", "train"), ("conditionalqa", "train"))
    cal = specs.preset("calibration")
    assert [(b.name, b.context, b.questions, b.later, b.corpora) for b in cal.blocks] == [
        ("haiku-50k", 50000, 200, 1, train), ("sonnet-50k", 50000, 100, 1, train),
        ("fable-50k", 50000, 40, 1, train)]
    smoke = specs.preset("smoke", ["sonnet"], run_name="s1", seed=4)
    assert (smoke.name, smoke.stage, smoke.seed) == ("s1", "smoke", 4)
    assert [(b.name, b.questions, b.later, b.arms) for b in smoke.blocks] == [("sonnet-50k", 2, 1, arms)]
    assert [b.name for b in specs.preset("confirmatory", ["haiku"]).blocks] == \
        ["haiku-5k", "haiku-50k", "haiku-150k", "haiku-95k"]
    with pytest.raises(SpecError):
        specs.preset("nope")
    with pytest.raises(SpecError):
        specs.preset("smoke", ["opus"])


@pytest.mark.parametrize("name", sorted(specs.PRESETS))
def test_spec_json_round_trip_is_exact(name):
    spec = specs.preset(name)
    text = spec.to_json()
    back = RunSpec.from_json(text)
    assert back == spec and back.sha256() == spec.sha256() and back.to_json() == text
    assert RunSpec.from_json(json.loads(text)) == spec
    assert spec.canonical() == json.dumps(json.loads(text), sort_keys=True, separators=(",", ":"))
    other = specs.preset(name, seed=1)
    assert other.sha256() != spec.sha256()


def _spec_obj():
    return json.loads(specs.preset("smoke").to_json())


@pytest.mark.parametrize("change,message", [
    (lambda o: o.update(extra=1), "unknown keys ['extra']"),
    (lambda o: o["blocks"][0].update(temperature=0.5), "unknown keys ['temperature']"),
    (lambda o: o.pop("stage"), "missing keys ['stage']"),
    (lambda o: o["blocks"][0].pop("later"), "missing keys ['later']"),
    (lambda o: o.update(blocks=[]), "blocks must be a non-empty list"),
    (lambda o: o.update(name="a b"), "may only use"),
    (lambda o: o.update(protocol="live-2"), "protocol"),
    (lambda o: o.update(effort="extreme"), "effort"),
    (lambda o: o.update(keepalive_seconds=300), "keepalive_seconds"),
    (lambda o: o.update(keepalive_seconds=0), "keepalive_seconds"),
    (lambda o: o.update(max_tokens=True), "max_tokens"),
    (lambda o: o.update(warmup_max_tokens=-1), "warmup_max_tokens"),
    (lambda o: o["blocks"][0].update(model="claude-unknown"), "unknown model"),
    (lambda o: o["blocks"][0].update(profile="sonnet-5.5"), "priced by profile"),
    (lambda o: o["blocks"][0].update(arms=["whole", "whole"]), "arms"),
    (lambda o: o["blocks"][0].update(arms=["vector"]), "arms"),
    (lambda o: o["blocks"][0].update(corpora=[["qasper"]]), "corpora"),
    (lambda o: o["blocks"][0].update(questions=0), "questions"),
    (lambda o: o["blocks"][0].update(long_questions=3), "long_questions"),
    (lambda o: o["blocks"][1].update(name=o["blocks"][0]["name"]), "unique"),
])
def test_bad_specs_are_refused(change, message):
    obj = _spec_obj()
    change(obj)
    with pytest.raises(SpecError, match=message.replace("[", r"\[").replace("]", r"\]")):
        RunSpec.from_json(json.dumps(obj))
    with pytest.raises(SpecError):
        RunSpec.from_json("{not json")


# ---------------------------------------------------------------- sampling

def _split(dataset, sizes, per_doc=1):
    """A corpus without evidence (every question is eligible) with documents of the given sizes."""
    docs, questions = {}, []
    for d, n in enumerate(sizes):
        doc_id = f"{dataset}-d{d}"
        docs[doc_id] = Doc(doc_id, f"Doc {d}", " ".join(["word"] * n))
        for k in range(per_doc):
            questions.append(Question(f"{doc_id}-q{k}", doc_id, f"What is {d} {k}?", [], None, {}))
    return Split(dataset, "train", docs, questions)


def _spec(*blocks, seed=0):
    return RunSpec("t", "test", tuple(blocks), seed=seed)


def _b(name, model=HAIKU, questions=3, corpora=(("syn", "train"),), arms=("whole", "grep"), **kw):
    return Block(name, model, specs.MODELS[model], 3000, tuple(corpora), tuple(arms), questions, 1, **kw)


def test_corpus_order_strata_and_exclusions():
    split = _split("syn", [10, 20, 30, 40, 50, 60, 70, 80, 90, 0, 500])
    c = prep.corpus(split, seed=7, max_file_tokens=100)
    assert c.excluded == {"empty document": 1, "document too large": 1}
    assert c.eligible == sorted(c.eligible, key=lambda q: prep.order_key(7, "syn", q))
    assert len(c.eligible) == 9 and not c.has_evidence
    assert c.thresholds == (40, 70) and tokens.count(" ".join(["word"] * 40)) == 40
    assert {q: c.stratum[q] for q in c.eligible} == {
        f"syn-d{d}-q0": (0 if d < 3 else 1 if d < 6 else 2) for d in range(9)}
    assert prep.corpus(split, seed=8, max_file_tokens=100).eligible != c.eligible


def test_sampling_goes_round_robin_over_strata_and_falls_back():
    split = _split("syn", [10, 20, 30, 40, 50, 60, 70, 80, 90, 95])  # strata of 3, 3 and 4
    c = prep.corpus(split, 0, 1000)
    by = [[q for q in c.eligible if c.stratum[q] == s] for s in range(3)]
    picked = prep.sample(_spec(_b("a", questions=10)), {("syn", "train"): c})["a"][("syn", "train")]
    assert [c.stratum[q] for q in picked] == [0, 1, 2, 0, 1, 2, 0, 1, 2, 2]
    assert picked == [by[k % 3][k // 3] for k in range(9)] + [by[2][3]]


def test_sampling_respects_documents_models_and_prefers_fresh_questions():
    c = prep.corpus(_split("syn", [10, 20, 30, 40, 50, 60]), 0, 1000)
    corpora = {("syn", "train"): c}
    spec = _spec(_b("a", HAIKU), _b("b", SONNET), _b("c", HAIKU), _b("d", SONNET))
    got = {k: set(v[("syn", "train")]) for k, v in prep.sample(spec, corpora).items()}
    assert len(got["a"]) == 3 and got["a"].isdisjoint(got["b"])  # fresh questions first
    assert got["c"] == got["b"] and got["d"] == got["a"]  # then another model's, never its own
    with pytest.raises(prep.PrepareError, match="has only 0 usable questions of the 3 needed"):
        prep.sample(_spec(_b("a", HAIKU), _b("c", HAIKU), _b("e", HAIKU)), corpora)
    # at most two questions per document in a block
    c3 = prep.corpus(_split("syn", [10, 20, 30], per_doc=3), 0, 1000)
    picked = prep.sample(_spec(_b("a", questions=6)), {("syn", "train"): c3})["a"][("syn", "train")]
    assert Counter(c3.questions[q].doc_id for q in picked) == {f"syn-d{d}": 2 for d in range(3)}
    with pytest.raises(prep.PrepareError, match="has only 6 usable questions of the 7 needed"):
        prep.sample(_spec(_b("a", questions=7)), {("syn", "train"): c3})


def test_sessions_are_paired_and_arm_order_is_balanced():
    c = prep.corpus(_split("syn", list(range(10, 90, 10))), 0, 1000)
    arms = ("whole", "nodes", "grep", "index")
    spec = _spec(_b("a", questions=8, arms=arms))
    order = prep.sessions(spec, prep.sample(spec, {("syn", "train"): c}), {("syn", "train"): c})
    assert len(order) == 32
    for i in range(8):
        group = order[4 * i:4 * i + 4]
        assert len({s["qid"] for s in group}) == 1 and {s["i"] for s in group} == {i}
        assert tuple(s["arm"] for s in group) == arms[i % 4:] + arms[:i % 4]
    for pos in range(4):
        assert Counter(order[4 * i + pos]["arm"] for i in range(8)) == {a: 2 for a in arms}


def test_corpora_interleave_and_long_and_repeated_questions():
    corpora = {("syn", "train"): prep.corpus(_split("syn", [10, 20, 30, 40]), 0, 1000),
               ("alt", "train"): prep.corpus(_split("alt", [10, 20, 30, 40]), 0, 1000)}
    b = Block("a", HAIKU, "haiku-5.5", 3000, (("syn", "train"), ("alt", "train")), ("whole", "grep"),
              3, 2, long_questions=1, long_later=5, repeat_questions=2, repeats=3)
    spec = _spec(b)
    sampled = prep.sample(spec, corpora)
    order = prep.sessions(spec, sampled, corpora)
    rows = [(s["dataset"], s["rank"], s["arm"], s["repeat"], s["later"], s["i"]) for s in order]
    expected = []
    i = 0
    for repeat, ranks in ((0, (0, 1, 2)), (1, (0, 1)), (2, (0, 1))):
        for rank in ranks:
            for ds in ("syn", "alt"):
                arms = ("whole", "grep") if i % 2 == 0 else ("grep", "whole")
                expected += [(ds, rank, a, repeat, 5 if rank == 0 else 2, i) for a in arms]
                i += 1
    assert rows == expected
    qids = {(s["dataset"], s["rank"]): s["qid"] for s in order}
    assert [qids[("syn", r)] for r in range(3)] == sampled["a"][("syn", "train")]


def test_prepare_is_deterministic_and_checked(tmp_path):
    blocks = [block("h", corpora=(QASPER_TRAIN, CQA_TRAIN), questions=3),
              block("s", model=SONNET, corpora=(QASPER_TRAIN,), questions=2)]
    a = make_run(tmp_path, blocks, run_dir="a")
    b = make_run(tmp_path, blocks, run_dir="b")
    for name in prep.FILES + (prep.MARKER,):
        assert (a.run_dir / name).read_bytes() == (b.run_dir / name).read_bytes(), name
    c = make_run(tmp_path, blocks, run_dir="c", seed=3)
    assert (c.run_dir / "assignment.json").read_bytes() != (a.run_dir / "assignment.json").read_bytes()
    assignment = json.loads((a.run_dir / "assignment.json").read_text(encoding="utf-8"))
    assert len(assignment["sessions"]) == len(a.sessions) == (3 * 2 + 2) * 4
    # the same model never reuses a question; the other model prefers fresh ones
    h = {q for v in assignment["blocks"]["h"].values() for q in v}
    s = {q for v in assignment["blocks"]["s"].values() for q in v}
    assert len(h) == 6 and len(s) == 2 and h.isdisjoint(s)
    # any change after prepare is refused
    with open(a.run_dir / "docs.jsonl", "a", encoding="utf-8") as f:
        f.write("\n")
    with pytest.raises(prep.PrepareError, match="docs.jsonl changed after prepare"):
        prep.load(a.run_dir)
    r, _, _ = make_runner(b)
    assert r.run() == 0
    with pytest.raises(prep.PrepareError, match="already has a journal"):
        prep.prepare(b.spec, tmp_path / "data", b.run_dir, filler(), "estimate")


def test_the_filler_cut_meets_the_context(tmp_path):
    run = make_run(tmp_path, [block("h3", context=3000), block("h5", context=5000, questions=1)])
    counts = run.counts
    for ctx in (3000, 5000):
        read = counts["prefix"][HAIKU][str(ctx)]["read"]
        assert read <= ctx and ctx - read < 120  # one more filler line would pass the context
        cut = run.cut(HAIKU, ctx)
        assert prep.estimate_prefix("read", run.filler, cut) == read
        assert prep.estimate_prefix("read", run.filler, cut + 1) > ctx
    with pytest.raises(prep.PrepareError, match="the whole filler gives only"):
        make_run(tmp_path, [block("big", context=10 ** 6)], run_dir="big")


# ---------------------------------------------------------------- selection and the deadline

def test_blocks_and_repeats_select_sessions(tmp_path):
    run = make_run(tmp_path, [block("b1", arms=("whole", "nodes")),
                              block("b2", arms=("whole", "nodes"), questions=2, repeat_questions=1,
                                    repeats=2)])
    assert [s.block.name for s in plan.select(run.sessions, ["b2"], None)] == ["b2"] * 6
    assert [s.repeat for s in plan.select(run.sessions, None, [1])] == [1, 1]
    r, client, _ = make_runner(run, blocks=["b2"], repeats=[0])
    assert r.run() == 0
    recs = records(run.run_dir)
    assert sorted({x.key["block"] for x in of(recs, "session_start")}) == ["b2"]
    assert {x.key["repeat"] for x in of(recs, "session_start")} == {0}
    assert of(recs, "run_start")[0].selection["sessions"] == 4
    r2, _, _ = make_runner(run)
    assert r2.run() == 0
    recs = records(run.run_dir)
    assert len(of(recs, "session_start")) == len(run.sessions) == 8
    assert of(recs, "run_start")[1].selection["finished"] == 4
    with pytest.raises(ValueError, match="unknown blocks"):
        make_runner(run, blocks=["b9"])


def test_max_seconds_stops_launching_and_lets_the_running_session_finish(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole",), corpora=(QASPER_TRAIN, CQA_TRAIN), questions=3,
                                    later=1)])
    assert len(run.sessions) == 6
    client = FakeClient(clock=FakeClock(), latency=5.0)  # every call takes 5 s
    lines = []
    r, client, clock = make_runner(run, client, max_seconds=40, out=lines)
    assert r.run() == 3
    recs = records(run.run_dir)
    stop = of(recs, "run_stop")[0]
    # warm-up 5 s, then sessions of three calls (15 s): after two, 35 + 15 > 40
    assert stop.reason == "deadline" and stop.sessions_done == 2 and stop.sessions_left == 4
    assert stop.detail == "35 s used of 40; a session takes about 15 s"
    assert [e.status for e in of(recs, "session_end")] == ["ok", "ok"]
    # a deadline shorter than one session: the running session still finishes
    run2 = make_run(tmp_path, [block(arms=("whole",), later=1)], run_dir="run2")
    r2, _, _ = make_runner(run2, FakeClient(clock=FakeClock(), latency=5.0), max_seconds=1)
    assert r2.run() == 0  # its only session finished
    r3, _, _ = make_runner(run, FakeClient(clock=FakeClock(), latency=5.0))
    assert r3.run() == 0
