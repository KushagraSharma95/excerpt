"""The session protocol: request shape, paired arms, append-only history, nonces, turn texts."""
from __future__ import annotations

import hashlib
import json

from test_live_support import (CQA_TRAIN, QASPER_TRAIN, block, make_run, make_runner, prefix_tokens,
                               records, session_requests, sessions_by_id)

from excerptbench.datasets import Question
from excerptbench.live import prompts
from excerptbench.live.fake import FakeClient, FakeClock
from excerptbench.live.tools import tools_for

SESSION_KEYS = {"model", "max_tokens", "system", "tools", "messages", "cache_control", "output_config"}


def _dump(x: object) -> str:
    return json.dumps(x, sort_keys=False, ensure_ascii=False)


def test_requests_have_the_stated_shape_and_paired_arms_share_tools_and_system(tmp_path):
    run = make_run(tmp_path, [block(corpora=(QASPER_TRAIN, CQA_TRAIN), later=2)])
    r, client, _ = make_runner(run, FakeClient(clock=FakeClock(), follow_up=0.5))
    assert r.run() == 0
    recs = records(run.run_dir)
    sessions = sessions_by_id(recs)
    by_arm = {}
    for s in sessions.values():
        arm = s["start"].key["arm"]
        for req, _ in session_requests(client, s["start"].nonce):
            assert set(req) == SESSION_KEYS
            assert req["model"] == "claude-haiku-5-5" and req["max_tokens"] == 8192
            assert req["cache_control"] == {"type": "ephemeral"}
            assert req["output_config"] == {"effort": "medium"}
            assert [set(b) for b in req["system"]] == [{"type", "text"}, {"type", "text", "cache_control"}]
            assert req["system"][0]["text"] == prompts.INSTRUCTIONS
            assert req["system"][1]["cache_control"] == {"type": "ephemeral"}
            assert req["system"][1]["text"].startswith("<reference_material>\nFile: src/module_0.py\n")
            assert req["system"][1]["text"].endswith("\n</reference_material>")
            by_arm.setdefault(arm, set()).add((_dump(req["tools"]), _dump(req["system"])))
    # one tools+system text per arm, the same for whole and nodes, and one system for all
    assert all(len(v) == 1 for v in by_arm.values())
    assert by_arm["whole"] == by_arm["nodes"]
    assert len({t for v in by_arm.values() for t, _ in v}) == 3
    assert len({s for v in by_arm.values() for _, s in v}) == 1
    assert json.loads(next(iter(by_arm["grep"]))[0]) == tools_for("grep")
    # warm-ups: no top-level cache_control, max_tokens 0, the placeholder message
    warmups = [e["request"] for e in client.log if e["request"]["messages"][0]["content"] == "warm-up"]
    assert len(warmups) == 3
    for w in warmups:
        assert set(w) == SESSION_KEYS - {"cache_control"}
        assert w["max_tokens"] == 0 and w["messages"] == [{"role": "user", "content": "warm-up"}]
    # the warm-ups came first, and each family's warm-up before its first session
    first_session = {}
    for i, e in enumerate(client.log):
        fam = e["request"]["tools"][0]["name"]
        first_session.setdefault((fam, e["request"]["messages"][0]["content"] == "warm-up"), i)
    for fam in ("read_file", "grep", "excerpt_index"):
        assert first_session[(fam, True)] < first_session[(fam, False)]


def test_history_is_append_only_and_replays_content_unchanged(tmp_path):
    run = make_run(tmp_path, [block(arms=("nodes", "index"), later=3)])
    r, client, _ = make_runner(run, FakeClient(clock=FakeClock(), follow_up=1.0))
    assert r.run() == 0
    for s in sessions_by_id(records(run.run_dir)).values():
        pairs = session_requests(client, s["start"].nonce)
        assert len(pairs) == len(s["calls"]) >= 6
        for (req, resp), (nxt, _) in zip(pairs, pairs[1:]):
            n = len(req["messages"])
            assert nxt["messages"][:n] == req["messages"]
            replay = nxt["messages"][n]
            assert replay == {"role": "assistant", "content": resp.content}
            assert replay["content"][0]["type"] == "thinking" and replay["content"][0]["signature"]
            assert _dump(replay["content"]) == _dump(resp.content)
        # the journal keeps the model output in full
        assert [c.content for c in s["calls"]] == [resp.content for _, resp in pairs]


def test_the_nonce_keeps_sessions_apart_after_the_prefix(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole", "nodes"), later=1)])
    r, client, _ = make_runner(run, FakeClient(clock=FakeClock()))
    assert r.run() == 0
    sessions = list(sessions_by_id(records(run.run_dir)).values())
    assert len(sessions) == 2
    nonces = [s["start"].nonce for s in sessions]
    assert nonces[0] != nonces[1]
    firsts = [session_requests(client, n)[0][0] for n in nonces]
    assert firsts[0]["messages"][0]["content"] != firsts[1]["messages"][0]["content"]
    # the same question, but the second session reads only the shared prefix from the cache
    prefix = prefix_tokens(firsts[1])
    for s in sessions:
        assert s["calls"][0].usage["cache_read_input_tokens"] == prefix
    # nonce: first 12 hex digits of sha256(run | key | attempt)
    key = s["start"].key
    text = prompts.key_text(key["block"], key["dataset"], key["qid"], key["arm"], key["repeat"])
    assert s["start"].nonce == hashlib.sha256(f"t|{text}|0".encode()).hexdigest()[:12]


def test_question_turn_forms():
    plain = Question("q1", "doc 1/x", "What  is\nit?", [], None, {})
    assert prompts.question_turn("abc123abc123", prompts.doc_path("qasper", plain.doc_id), plain) == (
        "[request abc123abc123]\nFile: qasper/doc_1_x.md\nQuestion: What is it?")
    scenario = Question("q2", "d", "Can I get it?", [], None, {"scenario": "I live\nin Leeds."})
    assert prompts.question_turn("n", "conditionalqa/d.md", scenario) == (
        "[request n]\nFile: conditionalqa/d.md\nScenario: I live in Leeds.\nQuestion: Can I get it?")
    options = Question("q3", "d", "Which colour?", [], {"options": ["a", "b"], "gold": 1},
                       {"options": ["Red", "Green  apple", "Blue", "None"]})
    assert prompts.question_turn("n", "quality/d.md", options) == (
        "[request n]\nFile: quality/d.md\nQuestion: Which colour?\nOptions:\n"
        "A. Red\nB. Green apple\nC. Blue\nD. None")
    empty_scenario = Question("q4", "d", "Why?", [], None, {"scenario": ""})
    assert "Scenario" not in prompts.question_turn("n", "p.md", empty_scenario)
    assert prompts.doc_path("quality", "52845_75VB1ISR.1") == "quality/52845_75VB1ISR.1.md"
    assert prompts.doc_path("conditionalqa", "https://www.gov.uk/x?y") == \
        "conditionalqa/https___www.gov.uk_x_y.md"


def test_later_turns_and_instructions():
    assert prompts.later_turn("abc", 2) == (
        "[request abc-2] Unrelated quick task, no tools needed. State the main point of this "
        "sentence in at most fifteen words:\n\"" + prompts.LATER_SENTENCES[1] + "\"")
    assert prompts.later_turn("abc", 51) == prompts.later_turn("abc", 1).replace("abc-1]", "abc-51]")
    assert len(prompts.LATER_BANK) == 50 and len(set(prompts.LATER_SENTENCES)) == 50
    assert all(40 <= len(s.split()) <= 60 for s in prompts.LATER_SENTENCES)
    assert [i for i, _ in prompts.LATER_BANK[:6]] == list(prompts.LATER_INSTRUCTIONS) + [
        prompts.LATER_INSTRUCTIONS[0]]
    paragraphs = prompts.INSTRUCTIONS.split("\n\n")
    assert len(paragraphs) == 5
    assert paragraphs[3].split("\n")[1] == "Final answer: <your answer>"
    assert all(line == line.strip() for line in prompts.INSTRUCTIONS.split("\n"))
    # the exact texts are pinned: a change to them changes the protocol
    assert hashlib.sha256(prompts.INSTRUCTIONS.encode()).hexdigest() == \
        "a1e6af07aed66cfe95c5131606670d00fd6a1b7f04e9ac7cdd94775726677e25"
    assert hashlib.sha256("\n".join(s for _, s in prompts.LATER_BANK).encode()).hexdigest() == \
        "d51a1760ab50c364f726ac814bbc24d80fe14b69b7151ebbad1dbc419b97a4f9"
