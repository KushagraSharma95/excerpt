"""Sessions of protocol cc-2 in which the agent starts a helper in the background: the lines the stand-in writes, what
the parser and the runner make of several cycles in one stream, when such a session is over, and what it cost
(excerptbench.cc.cost)."""
from __future__ import annotations

import json
from fractions import Fraction

import pytest

from test_cc_support import MODEL, assistant_obj, init_obj, library_split, records, sessions, stops
from test_cc_support_2 import ANSWER, FILE_ARMS, READ, config_2, doc_path, lists_data, lists_file, plan_2, run_2

from excerptbench.cc import arms, cost, journal, report, runner, stream
from excerptbench.cc.stream import Expected, Parser

SONNET, OPUS = "claude-sonnet-5-5", "claude-opus-5-5"
LAST = "The report agrees.\nFinal answer: item 30"  # what the file says; the answer of the main loop is half right


def helper(**more):
    return {"use": "Agent", "input": {"prompt": "read the zanzibar file"}, "helper": more}


def played(tmp_path, *steps, arm="builtin", scenario=None, **kw):
    """One session of an arm that plays these steps and answers: (its record, its raw stream, the exit code)."""
    scenario = {"sessions": {f"{arm} {doc_path()}": dict(scenario or {}, steps=[*steps, ANSWER])}}
    code, run_dir = run_2(tmp_path, scenario, [arm], **kw)
    r = sessions(run_dir)[-1]
    raw = run_dir / "sessions" / f"{r['n']}-{arm}-a1" / "stream.jsonl"
    return r, [json.loads(line) for line in raw.read_text(encoding="utf-8").splitlines()], code


def shape(lines):
    """The lines of a stream that make or end a cycle, or open or close a task, in order; calls by whose they are."""
    out = []
    for x in lines:
        kind = x["type"]
        if kind == "system" and x["subtype"] == "background_tasks_changed":
            out.append(f"tasks {len(x['tasks'])}")
        elif kind == "system" and x["subtype"] == "init" or kind == "result":
            out.append("init" if kind == "system" else "result")
        elif kind == "assistant":
            out.append("helper" if x["parent_tool_use_id"] else "main")
    return out


# ---------------------------------------------------------------- the stand-in's lines

SHAPES = {
    "early": ["init", "main", "tasks 1", "helper", "helper", "tasks 0", "main", "main", "result", "init", "result",
              "init", "main", "result"],
    "bunch": ["init", "main", "tasks 1", "main", "main", "helper", "helper", "tasks 0", "init", "main", "result",
              "result"],
    "open": ["init", "main", "tasks 1", "main", "main", "result", "helper", "helper", "tasks 0", "init", "main",
             "result"],
}


@pytest.mark.parametrize("name", sorted(SHAPES))
def test_the_lines_of_a_session_with_a_helper(tmp_path, name):
    r, lines, code = played(tmp_path, helper(shape=name, answer=LAST), READ)
    assert code == 0 and shape(lines) == SHAPES[name]
    assert not [x for x in lines if x["type"] == "stream_event" and x["parent_tool_use_id"]]
    side = [x["message"] for x in lines if x["type"] == "assistant" and x["parent_tool_use_id"]]
    assert [m["usage"]["output_tokens"] for m in side] == [1, 1]  # the real counts are only in the totals
    results = [x for x in lines if x["type"] == "result"]
    assert [x["num_turns"] for x in results] == ([3, 0, 1] if name == "early" else [3, 1])
    assert ["origin" in x for x in results] == [False] + [True] * (len(results) - 1)
    spent = [x["total_cost_usd"] for x in results]
    assert spent == sorted(spent) and (spent[0] == spent[-1]) is (name == "bunch")  # totals up to the line
    usage = results[-1]["modelUsage"][MODEL]
    main = sum(x["usage"]["output_tokens"] for x in results)
    assert usage["outputTokens"] == main + 40 + 25
    assert usage["cacheCreationEphemeral1hInputTokens"] == 0  # the runs of the tests use the five-minute cache
    assert usage["cacheCreationEphemeral5mInputTokens"] == usage["cacheCreationInputTokens"] > 5300


# ---------------------------------------------------------------- the record of several cycles

@pytest.mark.parametrize("name", sorted(SHAPES))
@pytest.mark.parametrize("arm", ["builtin", "plugin"])
def test_the_record_of_a_session_with_a_helper(tmp_path, arm, name):
    denied = {"use": "Write", "input": {"file_path": "$CWD/x.md", "content": "x"}}
    r, lines, code = played(tmp_path, helper(shape=name, answer=LAST), denied, READ, arm=arm)
    cycles = 3 if name == "early" else 2
    assert code == 0 and (r["status"], r["cycles"], r["side_same"], r["side_calls"]) == ("ok", cycles, 2, 2)
    assert r["flags"] == ["init_repeated", "result_repeated"]
    assert (r["result"]["num_turns"], r["denials"], r["result"]["subtype"]) == (5, 1, "success")
    assert r["answer"]["f1_final"] == 1.0 and len(r["calls"]) == 5
    assert r["result"]["total_cost_usd"] == lines[-1]["total_cost_usd"]
    assert [c[0] for c in r["received"]["calls"]] == ["Task", "Write", "Read"]
    assert (r["received"]["subagent_calls"], r["received"]["side_calls"]) == (1, 2)
    # the cost: the helper's two calls, at the prices of the session's model
    whole = cost.cost([[c[k] for k in cost.KINDS] for c in r["calls"]], r["totals"], MODEL)
    assert whole.rest == 2 * 3 + Fraction(5, 4) * 5300 + Fraction(5000, 10) + 5 * 65 and whole.extra and not whole.short
    assert float(whole.main) == r["price"]["units"]
    assert r["price"]["usd"] == pytest.approx(float(whole.units) * 0.10 / 1e6, rel=1e-12)


def test_a_model_whose_id_only_begins_alike_is_another():
    row = [0, 0, 0, 0, None]
    for name, there in ((MODEL + "0", False), (MODEL + "[1m]", True), (MODEL + "-20261001", True)):
        got = cost.cost([[10, 0, 0, 0, 0]], [[MODEL, 10, *row], [name, 7, *row]], MODEL)
        assert got == cost.Cost(Fraction(10), Fraction(7 if there else 0), True, False, not there)
        assert (cost.totals_usd([[name, 7, *row]]) is not None) is there is cost.over_tier(100001, name)


def test_a_session_whose_model_has_a_suffix_has_a_price(tmp_path):
    """The tester's case: the totals name the model as `claude-haiku-5-5[1m]`."""
    r, _, code = played(tmp_path, READ, scenario={"model_override": MODEL + "[1m]"})
    (row,) = map(json.loads, report.export_lines(tmp_path / "run"))
    assert code == 0 and row["flags"] == ["model_suffix"] and [m[0] for m in row["models"]] == [MODEL]
    whole = cost.cost(row["calls"], row["models"], MODEL)
    assert not (whole.unpriced or whole.short or whole.extra) and float(whole.units) == row["units"] > 0


def test_no_text_of_a_helper_reaches_a_record_or_an_export(tmp_path):
    said = []
    for i, name in enumerate(sorted(SHAPES)):
        (tmp_path / str(i)).mkdir()
        played(tmp_path / str(i), helper(shape=name, answer="It is the quokka.\nFinal answer: wombat"), log=said.append)
        run_dir = tmp_path / str(i) / "run"
        kept = [json.dumps(r) for r in records(run_dir) if r["type"] != "run_start"] + report.export_lines(run_dir)
        for text in kept + said:
            assert not [w for w in ("zanzibar", "quokka", "wombat", "helper's report", "launched",
                                    "from its first line")
                        if w in text.lower()]


def test_a_later_error_is_the_sessions_error():
    p = Parser(MODEL, expected=Expected(tools=("Read",), own_tools=("Read",), servers=(), own_server=None, plugins=(),
                                        from_lists=True, stop_unlisted=False, cycles=True))

    def result(subtype, turns, text, denials=0, **more):
        line = {"type": "result", "subtype": subtype, "is_error": subtype != "success", "num_turns": turns,
                "total_cost_usd": 0.1 * turns, "usage": {}, "permission_denials": [{}] * denials,
                "modelUsage": {MODEL: {"inputTokens": 10 * turns, "outputTokens": 1, "cacheReadInputTokens": 0,
                                       "cacheCreationInputTokens": 0, "costUSD": 0.1}}}
        line.update({"result": text} if text is not None else {}, **more)
        return json.dumps(line)

    init = json.dumps(init_obj(tools=["Read"], mcp_servers=[], plugins=[]))
    for line in (init, result("success", 3, "first", 1), init, result("error_max_turns", 2, None, 2), init,
                 result("error_during_execution", 1, None), init, result("success", 4, "")):
        assert p.feed(line) is None
    got = p.finish()
    assert (got.cycles, got.result["num_turns"], got.result["permission_denials"]) == (4, 10, 3)
    assert (got.result["subtype"], got.result["is_error"]) == ("error_max_turns", True)
    assert got.answer_text == "first" and got.result["total_cost_usd"] == 0.4
    assert got.result["model_usage"][MODEL]["inputTokens"] == 40


def answered(*texts, cycles=True):
    """(the answer, its result line) of a stream whose result lines hold these texts; None: a line without one."""
    p = Parser(MODEL, expected=Expected(tools=("Read",), own_tools=("Read",), servers=(), own_server=None, plugins=(),
                                        from_lists=True, stop_unlisted=False, cycles=cycles))
    p.feed(json.dumps(init_obj(tools=["Read"], mcp_servers=[], plugins=[])))
    p.feed(json.dumps(assistant_obj([{"type": "text", "text": "Final answer: of the call"}], mid="m")))
    for text in texts:
        line = {"type": "result", "subtype": "success", "is_error": False, "num_turns": 1, "total_cost_usd": 0.1,
                "usage": {}, "modelUsage": {}, "permission_denials": []}
        p.feed(json.dumps(line if text is None else dict(line, result=text)))
    got = p.finish()
    return got.answer_text, got.answer_cycle


def test_what_a_session_of_several_cycles_adds_up():
    """An error in an earlier cycle is the session's; every number of `usage` is of one cycle, nested ones too."""
    p = Parser(MODEL, expected=Expected(tools=("Read",), own_tools=("Read",), servers=(), own_server=None, plugins=(),
                                        from_lists=True, stop_unlisted=False, cycles=True))
    p.feed(json.dumps(init_obj(tools=["Read"], mcp_servers=[], plugins=[])))
    usages = ({"input_tokens": 3, "output_tokens": 50, "cache_creation": {"ephemeral_5m_input_tokens": 7}},
              {"input_tokens": 4, "cache_read_input_tokens": 900,
               "cache_creation": {"ephemeral_5m_input_tokens": 20, "ephemeral_1h_input_tokens": 1}},
              {"output_tokens": 600, "cache_creation": {"ephemeral_1h_input_tokens": 5}})
    ends = (("success", False, "end_turn"), ("error_during_execution", True, None), ("success", False, "end_turn"))
    for used, (subtype, bad, reason) in zip(usages, ends):
        assert p.feed(json.dumps({"type": "result", "subtype": subtype, "is_error": bad, "stop_reason": reason,
                                  "num_turns": 1, "total_cost_usd": 0.1, "usage": used, "modelUsage": {MODEL: {}},
                                  "permission_denials": [], "errors": ["x"] if bad else []})) is None
    got = p.finish().result
    assert got["usage"] == {"input_tokens": 7, "output_tokens": 650, "cache_read_input_tokens": 900,
                            "cache_creation": {"ephemeral_5m_input_tokens": 27, "ephemeral_1h_input_tokens": 6}}
    assert (got["subtype"], got["is_error"], got["stop_reason"], got["errors"], got["num_turns"]) == \
        ("error_during_execution", True, None, 1, 3)


def test_the_answer_is_the_last_one_with_a_final_line():
    one, two = "So it is.\n**Final answer:** 41", "Final answer: 42"
    assert answered(one, "The helper agrees.") == (one, 1)  # what the real agent did
    assert answered("The helper has started.", two) == (two, 2)
    assert answered(one, two) == (two, 2) and answered(two, one) == (one, 2)
    assert answered(one, "", "Noted.", None) == (one, 1) and answered(one, two, "Noted.") == (two, 2)
    assert answered("A", "B") == ("B", 2) and answered("A", "B", " \n") == ("B", 2) == answered("A", "B", None)
    assert answered(one, "Final answer:") == (one, 1)  # a final line with nothing in it is none (score.final_answer)
    assert answered("A", "Final answer:") == ("Final answer:", 2)
    assert answered("", "") == ("", None) and answered(None, "A") == ("A", 2)
    assert answered(None, None) == ("Final answer: of the call", None) == answered()


def test_the_answer_of_a_stream_with_one_cycle_is_as_in_cc_1():
    assert answered("Final answer: 1", "B", cycles=False) == ("B", 2)
    assert answered("Final answer: 1", "", cycles=False) == ("", None) and answered("A", cycles=False) == ("A", 1)


@pytest.mark.parametrize("name", sorted(SHAPES))
def test_a_session_that_answered_before_its_helper_reported(tmp_path, name):
    r, _, _ = played(tmp_path, helper(shape=name, answer="Noted, the quokka agrees."), READ)
    (row,) = map(json.loads, report.export_lines(tmp_path / "run"))
    last = 3 if name == "early" else 2
    assert (r["status"], r["cycles"], r["answer_cycle"], r["answer"]["has_final"]) == ("ok", last, 1, True)
    assert (row["status"], row["answer_cycle"], row["has_final"], row["f1_final"]) == \
        ("ok", 1, True, r["answer"]["f1_final"]) and row["f1_final"] > 0
    said = (tmp_path / "run" / "sessions" / f"{r['n']}-builtin-a1" / "answer.txt").read_text(encoding="utf-8")
    assert "Final answer:" in said and "quokka" not in said
    (tmp_path / "later").mkdir()
    r, _, _ = played(tmp_path / "later", helper(shape=name, answer=LAST), READ)
    assert r["answer_cycle"] == r["cycles"] == last and r["answer"]["f1_final"] == 1.0


def test_every_init_line_is_guarded_like_the_first(tmp_path):
    expected = Expected(tools=("Read",), own_tools=("Read",), servers=(), own_server=None, plugins=(), from_lists=True,
                        stop_unlisted=False, cycles=True)
    good = init_obj(tools=["Read"], mcp_servers=[], plugins=[])
    for change, reason in (({"tools": ["Read", "Other"]}, "foreign_tool"), ({"apiKeySource": "env"}, "api_key"),
                           ({"model": OPUS}, "wrong_model"),
                           ({"mcp_servers": [{"name": "x", "status": "connected"}]}, "foreign_server")):
        p = Parser(MODEL, expected=expected)
        assert p.feed(json.dumps(good)) is None and p.feed(json.dumps(good)) is None
        assert p.feed(json.dumps(dict(good, **change))).reason == reason


# ---------------------------------------------------------------- when a session is over

def test_an_open_task_keeps_a_session_open_after_its_result(tmp_path):
    """The first result line comes while the helper works, for longer than the agent has to exit after a result."""
    r, lines, code = played(tmp_path, helper(shape="open", pause=2.5, answer=LAST),
                            config=config_2(tmp_path, {"sessions": {f"builtin {doc_path()}": {
                                "steps": [helper(shape="open", pause=2.5, answer=LAST), ANSWER]}}}, exit_grace_s=0.5))
    assert code == 0 and shape(lines)[-1] == "result" and "lingered" not in " ".join(r["flags"])
    assert (r["status"], r["cycles"], r["exit_code"]) == ("ok", 2, 0) and r["wall_s"] > 2.5


def test_a_helper_that_never_ends_meets_the_time_limit(tmp_path):
    for i, name in enumerate(("open", "bunch")):
        (tmp_path / name).mkdir()
        r, lines, code = played(tmp_path / name, helper(shape=name, pause=3600), timing=runner.Timing(4, 0.5),
                                config=config_2(tmp_path / name, {"sessions": {f"builtin {doc_path()}": {
                                    "steps": [helper(shape=name, pause=3600), ANSWER]}}}, exit_grace_s=0.5, retries=0))
        assert r["status"] == "timeout" and r["final"] and r["cycles"] == (1 if name == "open" else 0)
        assert 4 <= r["wall_s"] < 8 and (r["totals"] is None) is (name == "bunch")


def fed(*lines, cycles=True):
    p = Parser(MODEL, expected=Expected(tools=("Read",), own_tools=("Read",), servers=(), own_server=None, plugins=(),
                                        from_lists=True, stop_unlisted=False, cycles=cycles))
    for line in lines:
        p.feed(json.dumps(line))
    return p.unfinished()


def test_what_keeps_a_session_open():
    init = init_obj(tools=["Read"], mcp_servers=[], plugins=[])
    end = {"type": "result", "subtype": "success", "is_error": False, "num_turns": 1, "total_cost_usd": 0.1,
           "usage": {}, "modelUsage": {}, "permission_denials": [], "result": "x"}
    tasks = {"type": "system", "subtype": "background_tasks_changed", "tasks": [{"task_id": "t"}]}
    none = dict(tasks, tasks=[])
    assert not fed(init, end) and fed(init, end, init) and not fed(init, end, init, end)
    assert fed(init, tasks, end) and not fed(init, tasks, end, none) and fed(init, tasks, end, none, init)
    assert not fed(init, tasks, end, init, cycles=False)  # a stream of cc-1 is over at its first result line


def test_the_arms_that_can_have_several_cycles():
    listed = lists_data()["arms"]
    assert [n for n in listed if arms.expected(n, listed[n]).cycles] == FILE_ARMS


# ---------------------------------------------------------------- the cost rule, by hand

CALLS = [[3, 0, 1000, 5000, 100], [3, 0, 200, 6000, 50]]  # input, 5-minute write, 1-hour write, read, output
MAIN = 6 + 2 * 1200 + Fraction(11000, 20) + 5 * 150  # sonnet: a read costs 0.05, an hour write 2, an output token 5


def test_a_session_without_a_helper_costs_its_calls():
    rows = [[SONNET, 6, 0, 1200, 11000, 150, 0.0123]]
    got = cost.cost(CALLS, rows, SONNET)
    assert got == cost.Cost(MAIN, Fraction(0), False, False, False) and got.units == MAIN == 3706
    assert cost.cost(CALLS, None, SONNET) == cost.Cost(MAIN, Fraction(0), False, False, False)
    assert cost.totals_usd(rows) == MAIN * 2 / 10 ** 6


def test_a_remainder_on_the_sessions_own_model():
    rows = [[SONNET + "-20261101", 6 + 10, 400, 1200 + 40, 11000 + 2000, 150 + 30, None]]
    got = cost.cost(CALLS, rows, SONNET)
    assert got.rest == 10 + Fraction(5, 4) * 400 + 2 * 40 + Fraction(2000, 20) + 5 * 30 == 840
    assert (got.extra, got.short, got.unpriced) == (True, False, False)


def test_the_totals_of_another_model_are_a_remainder():
    haiku = "claude-haiku-5-5-20261001"
    rows = [[haiku, 1000, 0, 2000, 30000, 100, None], [SONNET, 6, 0, 1200, 11000, 150, None]]
    got = cost.cost(CALLS, rows, SONNET)
    in_haiku = 1000 + 2 * 2000 + Fraction(30000, 10) + 5 * 100  # 8,500 tokens' worth at 0.10 USD per million
    assert in_haiku == 8500 and got.rest == in_haiku / 20  # one sonnet token costs 20 of them
    assert cost.totals_usd(rows) == (in_haiku * Fraction(1, 10) + MAIN * 2) / 10 ** 6


def test_totals_below_the_calls_count_as_nothing_and_are_noted():
    rows = [[SONNET, 6, 0, 1100, 11000, 160, None]]  # 100 writes too few, 10 output tokens more
    got = cost.cost(CALLS, rows, SONNET)
    assert got.rest == 50 and got.short and got.extra
    # without totals of any model there is nothing to hold less: the calls alone, as with no result line
    assert cost.cost(CALLS, [], SONNET) == cost.cost(CALLS, None, SONNET) == \
        cost.Cost(MAIN, Fraction(0), False, False, False)


def test_a_model_without_a_price():
    rows = [[SONNET, 6, 0, 1200, 11000, 150, None], ["claude-mystery-9", 1, 0, 0, 0, 0, None]]
    got = cost.cost(CALLS, rows, SONNET)
    assert got.unpriced and got.rest == 0 and cost.totals_usd(rows) is None
    rows[1][1] = 0  # it is named and used nothing
    assert not cost.cost(CALLS, rows, SONNET).unpriced and cost.totals_usd(rows) == MAIN * 2 / 10 ** 6


def test_the_lifetime_of_a_write():
    usage = {"b": {"inputTokens": 1, "outputTokens": 2, "cacheReadInputTokens": 3, "cacheCreationInputTokens": 10,
                   "costUSD": 0.5},
             "a": {"cacheCreationInputTokens": 10, "cacheCreationEphemeral5mInputTokens": 4,
                   "cacheCreationEphemeral1hInputTokens": 5, "inputTokens": -1, "outputTokens": True}}
    # a: one of ten writes has no lifetime, b: none has one; then all ten are one number, the other lifetime null
    assert cost.totals(usage, "1h") == [["a", 0, None, 10, 0, 0, None], ["b", 1, None, 10, 3, 2, 0.5]]
    assert cost.totals(usage, "5m") == cost.totals(usage, "default") == \
        [["a", 0, 10, None, 0, 0, None], ["b", 1, 10, None, 3, 2, 0.5]]
    usage["a"]["cacheCreationEphemeral5mInputTokens"] = 5
    assert cost.totals(usage, "5m")[0] == ["a", 0, 5, 5, 0, 0, None]


def test_writes_without_a_split_are_paid_once():
    """The main loop wrote 1200 tokens for an hour; the totals hold 1500 writes and do not say for how long."""
    usage = {SONNET: {"inputTokens": 6, "outputTokens": 150, "cacheReadInputTokens": 11000,
                      "cacheCreationInputTokens": 1500}}
    w5, w1 = Fraction(5, 4), 2
    for ttl, price in (("5m", w5), ("default", w5), ("1h", w1)):
        got = cost.cost(CALLS, cost.totals(usage, ttl), SONNET)
        assert got.main == MAIN and got.rest == 300 * price and not got.short and got.extra
        assert cost.totals_usd(cost.totals(usage, ttl)) == \
            (6 + 1500 * price + Fraction(1, 20) * 11000 + 5 * 150) * 2 / 10 ** 6
    usage[SONNET]["cacheCreationInputTokens"] = 1200  # nothing was written but by the main loop
    for ttl in ("5m", "1h"):
        assert cost.cost(CALLS, cost.totals(usage, ttl), SONNET) == cost.Cost(MAIN, Fraction(0), False, False, False)
    usage[SONNET]["cacheCreationInputTokens"] = 1100
    got = cost.cost(CALLS, cost.totals(usage, "5m"), SONNET)
    assert got.rest == 0 and got.short
    # and priced at the one-hour price throughout, the remainder is still the same 300 writes
    rows = [[SONNET, 6, 1500, None, 11000, 150, None]]
    assert cost.remainders(CALLS, rows, SONNET) == ({SONNET: [0, 300, 0, 0, 0]}, False)


def test_a_remainder_is_not_priced_by_haikus_tier():
    """The totals add up many prompts, so their size says nothing about one of them."""
    rows = [[MODEL, 0, 0, 0, 10 ** 6, 0, None]]
    assert cost.cost([], rows, MODEL).rest == 10 ** 5
    assert [cost.over_tier(n, MODEL) for n in (None, 100000, 100001)] == [False, False, True]
    assert not cost.over_tier(10 ** 6, SONNET) and not cost.over_tier(10 ** 6, "claude-mystery-9")


def test_the_spending_ceiling_counts_what_a_helper_really_used(tmp_path):
    r, _, _ = played(tmp_path, helper())
    by_calls = sum(c["usd"] for c in r["price"]["calls"] + r["price"]["side"])
    assert r["price"]["usd"] > by_calls  # the lines of a helper's calls hold one output token each
    spent = journal.spend(records(tmp_path / "run"))
    assert spent == pytest.approx(sum(x["price"]["usd"] for x in records(tmp_path / "run") if "price" in x))


def test_the_export_of_a_session_with_a_helper(tmp_path):
    r, lines, _ = played(tmp_path, helper(model=MODEL + "-20261001"))
    (row,) = map(json.loads, report.export_lines(tmp_path / "run"))
    assert (row["cycles"], row["side_same"], row["side"], row["side_prompt"], row["spawned"]) == (3, 2, 2, 5303, 1)
    assert row["side_prompts"] == [[MODEL + "-20261001", 5303]] and "model_suffix" in row["flags"]
    given = lines[-1]["modelUsage"]  # the helper's id has a date: its counts are stored with the session's own
    assert row["models"] == r["totals"] and [m[0] for m in row["models"]] == [MODEL] and len(given) == 2
    assert row["models"][0][1:6] == [sum(m[k] for m in given.values()) for k in (
        "inputTokens", "cacheCreationEphemeral5mInputTokens", "cacheCreationEphemeral1hInputTokens",
        "cacheReadInputTokens", "outputTokens")]
    assert given[MODEL + "-20261001"]["outputTokens"] == 65
    assert row["units"] == r["price"]["units"] and row["usd"] == round(r["price"]["usd"], 8)


def test_a_helper_on_another_model_is_no_call_of_the_sessions(tmp_path):
    split = library_split(1)
    config = config_2(tmp_path, {"sessions": {f"builtin {doc_path()}": {"steps": [helper(model=MODEL), ANSWER]}}},
                      model=SONNET, helper_models=(MODEL,))
    code = runner.run(config, dict(plan_2(split, ["builtin"]), model=SONNET), split, tmp_path / "run",
                      log=lambda line: None, lists=lists_file(tmp_path, lists_data(model=SONNET)), stop_at=0.9,
                      stop_at_usd=9.0)
    (r,) = sessions(tmp_path / "run")
    assert code == 0 and stops(tmp_path / "run")[-1]["reason"] == "done"
    assert (r["side_same"], r["side_calls"]) == (0, 2) and [m[0] for m in r["totals"]] == [MODEL, SONNET]
    whole = cost.cost([[c[k] for k in cost.KINDS] for c in r["calls"]], r["totals"], SONNET)
    assert whole.rest == Fraction(6 + Fraction(5, 4) * 5300 + 500 + 5 * 65, 20)


def test_a_call_of_a_helper_is_known_by_its_message(tmp_path):
    p = Parser(MODEL, expected=Expected(tools=("Task",), own_tools=(), servers=(), own_server=None, plugins=(),
                                        from_lists=True, cycles=True), helper_models=(SONNET,))
    p.feed(json.dumps(init_obj(tools=["Task"], mcp_servers=[], plugins=[])))
    for mid, model in (("a", MODEL), ("a", MODEL), ("b", MODEL + "-20261001"), ("c", SONNET)):
        p.feed(json.dumps(assistant_obj([{"type": "text", "text": "x"}], parent_tool_use_id="p", mid=mid, model=model)))
    assert p.finish().side_same == 2 and stream.UNLISTED == "[unlisted]"
