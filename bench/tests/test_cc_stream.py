"""The output-stream parser, redaction and the live guard decisions (excerptbench.cc.stream)."""
from __future__ import annotations

import copy
import hashlib
import json

import pytest

from excerptbench.cc import stream
from excerptbench.cc.spec import SERVER, TOLERATED_PLUGINS, TOLERATED_TOOLS, TOOL_NAMES
from excerptbench.cc.stream import Parser

MODEL = "claude-haiku-5-5"
READ, MORE = TOOL_NAMES


def line(obj) -> str:
    return json.dumps(obj)


def init(**kw) -> str:
    obj = {"type": "system", "subtype": "init", "session_id": "s", "cwd": "/w", "model": MODEL,
           "tools": list(TOOL_NAMES), "mcp_servers": [{"name": "docstore", "status": "connected"}],
           "permissionMode": "dontAsk", "apiKeySource": "none", "claude_code_version": "2.1.326", "plugins": [],
           "slash_commands": [], "skills": ["a"], "agents": [], "output_style": "default", "uuid": "u0"}
    obj.update(kw)
    return line({k: v for k, v in obj.items() if v is not DROP})


DROP = object()


def usage(write=0, read=0, output=1, split=True, w1=0, inp=3):
    u = {"input_tokens": inp, "cache_creation_input_tokens": write, "cache_read_input_tokens": read,
         "output_tokens": output}
    if split:
        u["cache_creation"] = {"ephemeral_5m_input_tokens": write - w1, "ephemeral_1h_input_tokens": w1}
    return u


def event(ev, parent=None) -> str:
    return line({"type": "stream_event", "event": ev, "parent_tool_use_id": parent, "session_id": "s"})


def start(mid, u, parent=None, model=MODEL) -> str:
    return event({"type": "message_start", "message": {"id": mid, "model": model, "usage": u}}, parent)


def delta(output, stop="end_turn", parent=None, **repeat) -> str:
    return event({"type": "message_delta", "delta": {"stop_reason": stop},
                  "usage": dict(output_tokens=output, **repeat)}, parent)


def assistant(mid, blocks, u, uuid=None, parent=None, model=MODEL) -> str:
    obj = {"type": "assistant", "message": {"id": mid, "model": model, "role": "assistant", "content": blocks,
                                            "usage": u}, "parent_tool_use_id": parent, "session_id": "s"}
    if uuid:
        obj["uuid"] = uuid
    return line(obj)


def tool_use(tid, name=READ, **inp) -> dict:
    return {"type": "tool_use", "id": tid, "name": name, "input": inp}


def tool_result(tid, content, is_error=False) -> str:
    return line({"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": tid, "content": content, "is_error": is_error}]},
        "parent_tool_use_id": None, "session_id": "s"})


def result(text="Final answer: 42", subtype="success", **kw) -> str:
    obj = {"type": "result", "subtype": subtype, "is_error": subtype != "success", "duration_ms": 900,
           "duration_api_ms": 700, "num_turns": 2, "stop_reason": "end_turn", "session_id": "s",
           "total_cost_usd": 0.01, "usage": {"input_tokens": 6}, "modelUsage": {MODEL: {"inputTokens": 6}},
           "permission_denials": [{"tool_name": "Bash"}], "uuid": "u9"}
    if text is not None:
        obj["result"] = text
    obj.update(kw)
    return line(obj)


def full_stream():
    u1, u2 = usage(write=100, read=4000), usage(write=650, read=4100)
    return [
        init(),
        line({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "isUsingOverage": False,
                                                              "utilization": 0.5, "secret": "dropped"}}),
        start("m1", u1),
        event({"type": "content_block_start", "index": 0, "content_block": {"type": "tool_use", "name": READ}}),
        event({"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta"}}),
        event({"type": "content_block_stop", "index": 0}),
        assistant("m1", [tool_use("t1", path="qasper/x.md", query="why")], u1, uuid="a1"),
        delta(57, "tool_use"),
        event({"type": "message_stop"}),
        tool_result("t1", [{"type": "text", "text": "part one"}, {"type": "text", "text": "part two"}]),
        start("m2", u2),
        event({"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
        event({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Final answer: 42"}}),
        assistant("m2", [{"type": "text", "text": "Final answer: 42"}], u2, uuid="a2"),
        delta(12),
        event({"type": "message_stop"}),
        result(),
    ]


def parse(lines, model=MODEL, tolerated=("EndConversation",)):
    p = Parser(model, tolerated)
    stops = [s for s in (p.feed(x) for x in lines) if s is not None]
    return p.finish(), stops


# ---------------------------------------------------------------- parsing

def test_full_stream():
    parsed, stops = parse(full_stream())
    assert stops == [] and parsed.stop is None
    assert parsed.calls == [
        {"input": 3, "write_5m": 100, "write_1h": 0, "write": 100, "read": 4000, "output": 57, "output_exact": True,
         "stop_reason": "tool_use", "model": MODEL, "tools": [READ], "text_chars": 0, "thinking_blocks": 0,
         "flags": []},
        {"input": 3, "write_5m": 650, "write_1h": 0, "write": 650, "read": 4100, "output": 12, "output_exact": True,
         "stop_reason": "end_turn", "model": MODEL, "tools": [], "text_chars": 16, "thinking_blocks": 0,
         "flags": []}]
    assert parsed.identity == [True]
    assert parsed.tool_uses == [{"id": "t1", "name": READ, "input": {"path": "qasper/x.md", "query": "why"}}]
    text = "part one\npart two"
    assert parsed.tool_results == [{"tool_use_id": "t1", "is_error": False, "chars": len(text),
                                    "sha256": hashlib.sha256(text.encode()).hexdigest()}]
    assert parsed.answer_text == "Final answer: 42"
    assert parsed.result == {"subtype": "success", "is_error": False, "num_turns": 2, "duration_ms": 900,
                             "duration_api_ms": 700, "total_cost_usd": 0.01, "stop_reason": "end_turn",
                             "usage": {"input_tokens": 6}, "model_usage": {MODEL: {"inputTokens": 6}},
                             "permission_denials": 1, "errors": 0, "usage_keys_dropped": 0}
    assert parsed.init == {"model": MODEL, "tools": list(TOOL_NAMES), "mcp_servers": [
        {"name": "docstore", "status": "connected"}], "plugins": [], "plugin_errors": 0, "mcp_server_errors": [],
        "permission_mode": "dontAsk", "api_key_source": "none", "version": "2.1.326",
        "slash_commands": 0, "skills": 1, "agents": 0}
    assert parsed.rate_limits == [{"status": "allowed", "utilization": 0.5, "isUsingOverage": False}]
    assert parsed.events == {"message_start": 2, "content_block_start": 2, "content_block_delta": 2,
                             "content_block_stop": 1, "message_delta": 2, "message_stop": 2}
    assert parsed.flags == [] and parsed.unparsed == 0 and parsed.side_calls == 0
    assert parsed.other == {"rate_limit_event": 1}


def test_identity_list_compares_each_call_with_the_one_before():
    lines = full_stream()
    lines[10] = start("m2", usage(write=650, read=4107))
    lines[13] = assistant("m2", [{"type": "text", "text": "Final answer: 42"}], usage(write=650, read=4107))
    parsed, _ = parse(lines)
    assert parsed.identity == [False]


def test_assistant_lines_of_one_message_count_once():
    u = usage(write=10, read=20)
    lines = [init(), start("m1", u),
             assistant("m1", [{"type": "text", "text": "Let me look."}], u, uuid="a1"),
             assistant("m1", [tool_use("t1", path="p", query="q")], u, uuid="a2"),
             assistant("m1", [tool_use("t1", path="p", query="q")], u, uuid="a2"),  # the same line again
             assistant("m1", [tool_use("t1", path="p", query="q")], u, uuid="a3"),  # the same block again
             delta(30, "tool_use")]
    parsed, _ = parse(lines)
    assert len(parsed.calls) == 1
    assert parsed.calls[0]["tools"] == [READ]
    assert parsed.calls[0]["output"] == 30 and parsed.calls[0]["text_chars"] == len("Let me look.")
    assert parsed.tool_uses == [{"id": "t1", "name": READ, "input": {"path": "p", "query": "q"}}]


def test_without_stream_events_calls_come_from_assistant_lines():
    u1, u2 = usage(write=100, read=4000), usage(write=300, read=4100)
    lines = [init(), assistant("m1", [{"type": "thinking", "thinking": "..."}], u1, uuid="a0"),
             assistant("m1", [tool_use("t1", path="p", query="q")], u1, uuid="a1"),
             tool_result("t1", "plain string result"),
             assistant("m2", [{"type": "text", "text": "Answer.\nFinal answer: yes"}], u2, uuid="a2")]
    parsed, _ = parse(lines)
    assert [c["output_exact"] for c in parsed.calls] == [False, False]
    assert [c["output"] for c in parsed.calls] == [1, 1]
    assert [c["read"] for c in parsed.calls] == [4000, 4100]
    assert parsed.calls[0]["thinking_blocks"] == 1
    assert parsed.answer_text == "Answer.\nFinal answer: yes"  # no result line: the last call's text
    assert parsed.result is None
    assert parsed.tool_results[0]["chars"] == len("plain string result")
    assert parsed.tool_results[0]["sha256"] == hashlib.sha256(b"plain string result").hexdigest()


def test_usage_mismatch_keeps_the_stream_numbers():
    lines = [init(), start("m1", usage(write=100, read=4000)),
             assistant("m1", [{"type": "text", "text": "x"}], usage(write=100, read=3999)), delta(5)]
    parsed, _ = parse(lines)
    assert parsed.calls[0]["read"] == 4000
    assert parsed.calls[0]["flags"] == ["usage_mismatch"] and "usage_mismatch" in parsed.flags


def test_delta_repeating_input_counts_keeps_the_larger():
    lines = [init(), start("m1", usage(write=100, read=4000)),
             delta(5, cache_read_input_tokens=4010, cache_creation_input_tokens=100, input_tokens=3)]
    parsed, _ = parse(lines)
    assert parsed.calls[0]["read"] == 4010 and parsed.calls[0]["write"] == 100
    assert "delta_input_differs" in parsed.flags
    same, _ = parse([init(), start("m1", usage(write=100, read=4000)),
                     delta(5, cache_read_input_tokens=4000, cache_creation_input_tokens=100)])
    assert same.flags == []


def test_missing_split_counts_every_write_as_five_minutes():
    parsed, _ = parse([init(), start("m1", usage(write=100, read=0, split=False)), delta(5)])
    c = parsed.calls[0]
    assert (c["write_5m"], c["write_1h"], c["flags"]) == (100, 0, ["no_breakdown"])
    assert "cache_creation" not in stream.usage_of(c)
    hour, _ = parse([init(), start("m1", usage(write=100, w1=100)), delta(5)])
    assert (hour.calls[0]["write_5m"], hour.calls[0]["write_1h"]) == (0, 100)
    assert stream.usage_of(hour.calls[0])["cache_creation"] == {"ephemeral_5m_input_tokens": 0,
                                                                "ephemeral_1h_input_tokens": 100}


def test_a_split_that_does_not_add_up_is_flagged():
    u = usage(write=100)
    u["cache_creation"] = {"ephemeral_5m_input_tokens": 10, "ephemeral_1h_input_tokens": 20}
    parsed, _ = parse([init(), start("m1", u), delta(5)])
    assert (parsed.calls[0]["write_5m"], parsed.calls[0]["write_1h"]) == (80, 20)
    assert "creation_breakdown_mismatch" in parsed.flags


def test_unreadable_counts_are_flagged_not_raised():
    u = usage(write=100)
    u["cache_read_input_tokens"] = "lots"
    parsed, _ = parse([init(), start("m1", u), delta(-1)])
    assert parsed.calls[0]["read"] == 0 and "usage_unreadable" in parsed.flags
    assert parsed.calls[0]["output_exact"] is False


def test_unknown_types_are_counted_and_retries_kept():
    lines = [init(), line({"type": "mystery"}), line({"type": "system", "subtype": "hook_started"}),
             line({"type": "system", "subtype": "hook_started"}),
             line({"type": "system", "subtype": "api_retry", "attempt": 1, "max_retries": 10, "error_status": 529,
                   "error": "overloaded", "retry_delay_ms": 500}),
             line({"type": "stream_event", "event": "odd"}), line({"no_type": True})]
    parsed, _ = parse(lines)
    assert parsed.other == {"mystery": 1, "system/hook_started": 2, "system/api_retry": 1, "stream_event/?": 1,
                            "None": 1}
    assert parsed.retries == [{"attempt": 1, "error": "overloaded", "error_status": 529}]


def test_garbage_lines_are_counted():
    p = Parser(MODEL)
    for bad in ["not json", "[1, 2]", "42", '"text"', "{" * 3, "", "   ", '{"x": NaN}',
                '{"a":' * 150 + "1" + "}" * 150]:
        assert p.feed(bad) is None
    parsed = p.finish()
    assert parsed.unparsed == 6  # blank lines are not counted; NaN is read as null
    assert parsed.other == {"None": 1}


def test_side_calls_are_counted_apart():
    u = usage(write=10, read=20)
    lines = [init(), start("m1", u), assistant("m1", [tool_use("t1", path="p", query="q")], u), delta(5, "tool_use"),
             event({"type": "message_stop"}),
             start("side1", usage(write=50), parent="t1"), delta(3, parent="t1"),
             assistant("side1", [{"type": "text", "text": "helper"}], usage(write=50), parent="t1"),
             tool_result("t1", "r")]
    parsed, _ = parse(lines)
    assert len(parsed.calls) == 1 and parsed.side_calls == 1
    assert parsed.calls[0]["output"] == 5


def test_a_main_call_on_another_model_stops():
    parsed, stops = parse([init(), start("m1", usage(), model="claude-sonnet-5-5"), delta(5)])
    assert [s.reason for s in stops] == ["model_changed"]


def test_result_errors_and_repeats():
    parsed, _ = parse([init(), result(None, "error_max_turns", errors=["a", "b"]), result()])
    assert parsed.result["subtype"] == "success" and "result_repeated" in parsed.flags
    first, _ = parse([init(), result(None, "error_max_turns", errors=["a", "b"])])
    assert first.result["errors"] == 2 and first.result["is_error"] is True and first.answer_text == ""


def test_result_usage_keeps_known_numeric_fields_only():
    parsed, _ = parse([init(), result(usage={"input_tokens": 1, "account": {"email": "x@y.z"}, "service_tier": "x",
                                             "cache_creation": {"ephemeral_5m_input_tokens": 2, "who": "x@y.z"}},
                                      modelUsage={MODEL: {"inputTokens": 1, "organization_id": "o", "costUSD": 0.5}})])
    assert parsed.result["usage"] == {"input_tokens": 1, "cache_creation": {"ephemeral_5m_input_tokens": 2}}
    assert parsed.result["model_usage"] == {MODEL: {"inputTokens": 1, "costUSD": 0.5}}
    assert parsed.result["usage_keys_dropped"] == 4
    assert "x@y.z" not in json.dumps(parsed.result)


# ---------------------------------------------------------------- guard decisions

@pytest.mark.parametrize("kw, reason", [
    ({"apiKeySource": "user"}, "api_key"),
    ({"apiKeySource": "ANTHROPIC_API_KEY"}, "api_key"),
    ({"apiKeySource": DROP}, "api_key"),
    ({"apiKeySource": None}, "api_key"),
    ({"tools": list(TOOL_NAMES) + ["Bash"]}, "foreign_tool"),
    ({"tools": list(TOOL_NAMES) + [{"name": "x"}]}, "shape"),
    ({"tools": [READ]}, "missing_tool"),
    ({"tools": DROP}, "shape"),
    ({"mcp_servers": [{"name": "docstore", "status": "connected"}, {"name": "github", "status": "connected"}]},
     "foreign_server"),
    ({"plugins": [{"name": "helper", "path": "/p"}]}, "plugins_loaded"),
    ({"plugins": ["helper"]}, "plugins_loaded"),
    ({"plugins": {"helper": True}}, "shape"),
    ({"model": "claude-sonnet-5-5"}, "wrong_model"),
    ({"model": "claude-haiku-5"}, "wrong_model"),
    ({"model": DROP}, "wrong_model"),
])
def test_init_guards(kw, reason):
    p = Parser(MODEL)
    stop = p.feed(init(**kw))
    assert stop is not None and stop.reason == reason
    assert p.finish().stop == stop
    assert p.feed(init(**kw)) is None  # a Stop is returned once


def test_a_refused_server_stops_after_the_api_key_check_and_before_the_tool_checks():
    errors = [{"name": SERVER, "type": "reserved_name"}]
    stop = Parser(MODEL).feed(init(tools=[], mcp_servers=[], mcp_server_errors=errors))
    assert (stop.reason, stop.detail) == ("server_refused", "the agent refused the tool server: reserved_name")
    assert Parser(MODEL).feed(init(apiKeySource="user", mcp_server_errors=errors)).reason == "api_key"
    odd = Parser(MODEL).feed(init(mcp_server_errors=[{"name": SERVER, "type": "planted.person@corp-example.com"}]))
    assert odd.detail == "the agent refused the tool server: [withheld]"
    other = [{"name": "workspace", "type": "reserved_name"}]
    assert Parser(MODEL).feed(init(mcp_server_errors=other)) is None


def test_the_agents_own_plugins_are_tolerated():
    built_in = [{"name": n, "path": "/b"} for n in TOLERATED_PLUGINS]
    assert len(TOLERATED_PLUGINS) == 5 and "cc-plugin-telemetry" in TOLERATED_PLUGINS
    p = Parser(MODEL)
    assert p.feed(init(plugins=built_in)) is None
    assert p.finish().init["plugins"] == list(TOLERATED_PLUGINS)
    stop = Parser(MODEL).feed(init(plugins=built_in + [{"name": "helper"}, "planted.person@corp-example.com"]))
    assert (stop.reason, stop.detail) == ("plugins_loaded", "plugins: [withheld], helper")
    none = Parser(MODEL, TOLERATED_TOOLS, (), ()).feed(init(plugins=built_in[:2]))
    assert none.reason == "plugins_loaded" and none.detail == "plugins: " + ", ".join(sorted(TOLERATED_PLUGINS[:2]))


def test_the_agents_mcp_helper_tools_are_tolerated():
    assert TOLERATED_TOOLS == ("EndConversation", "ListMcpResourcesTool", "ReadMcpResourceTool",
                               "ReadMcpResourceDirTool", "McpTaskCheck", "McpTaskResumePolling")
    assert Parser(MODEL).feed(init(tools=list(TOOL_NAMES) + list(TOLERATED_TOOLS))) is None
    assert Parser(MODEL).feed(init(tools=list(TOOL_NAMES) + ["ToolSearch"])).reason == "foreign_tool"
    for name in TOLERATED_TOOLS:
        p = Parser(MODEL)
        p.feed(init())
        assert p.feed(assistant("m1", [{"type": "tool_use", "id": "t", "name": name, "input": {}}], usage())) is None
        assert "tolerated_tool_called" in p.finish().flags


def test_foreign_tool_names_are_listed_sorted():
    stop = Parser(MODEL).feed(init(tools=list(TOOL_NAMES) + ["Write", "Bash"]))
    assert stop.detail.endswith("Bash, Write")


def test_tolerated_tools_and_dated_models_pass():
    p = Parser(MODEL, ("EndConversation", "Extra"))
    assert p.feed(init(tools=list(TOOL_NAMES) + ["EndConversation", "Extra"], model=MODEL + "-20261201")) is None
    assert Parser(MODEL, ()).feed(init(tools=list(TOOL_NAMES) + ["EndConversation"])).reason == "foreign_tool"


def test_a_server_that_is_not_connected_is_a_flag_not_a_stop():
    for servers in ([{"name": "docstore", "status": "failed"}], [], ["docstore"], {"docstore": "pending"},
                    {"docstore": {}}, [{"name": "docstore", "status": None}]):
        p = Parser(MODEL)
        assert p.feed(init(mcp_servers=servers)) is None
        assert "server_not_connected" in p.finish().flags


def test_another_permission_mode_is_a_flag_not_a_stop():
    p = Parser(MODEL)
    assert p.feed(init(permissionMode="default")) is None
    assert p.finish().flags == ["permission_mode_differs"]


@pytest.mark.parametrize("info, reason", [
    ({"status": "allowed", "isUsingOverage": True}, "overage"),
    ({"status": "rejected", "isUsingOverage": False}, "limit_reached"),
    ({"status": "allowed", "unifiedWindows": {"seven_day": {"status": "rejected"}}}, "limit_reached"),
])
def test_rate_limit_guards(info, reason):
    for wrapped in ({"type": "rate_limit_event", "rate_limit_info": info},
                    {"type": "rate_limit_event", "event": {"rate_limit_info": info}}):
        p = Parser(MODEL)
        assert p.feed(init()) is None
        stop = p.feed(line(wrapped))
        assert stop is not None and stop.reason == reason


def test_overage_switched_on_is_a_stop():
    p = Parser(MODEL)
    p.feed(init())
    assert p.feed(line({"type": "rate_limit_event", "rate_limit_info": {
        "status": "allowed", "isUsingOverage": False, "overageStatus": "allowed"}})).reason == "overage_enabled"


@pytest.mark.parametrize("first", [assistant("m1", [{"type": "text", "text": "x"}], usage()),
                                   start("m1", usage())])
def test_no_init(first):
    p = Parser(MODEL)
    stop = p.feed(first)
    assert stop.reason == "no_init"
    assert p.feed(init()) is None


def test_every_stop_reason_is_tested():
    tested = {"api_key", "server_refused", "foreign_tool", "missing_tool", "foreign_server", "plugins_loaded",
              "wrong_model",
              "foreign_tool_call", "model_changed", "overage", "overage_enabled", "limit_reached", "no_init", "shape"}
    assert set(stream.STOP_REASONS) == tested


def test_withheld_values_in_messages():
    assert Parser(MODEL).feed(init(apiKeySource="sk-" + "x" * 40)).detail == \
        "apiKeySource is '[withheld]', not 'none'"
    assert Parser(MODEL).feed(init(apiKeySource=DROP)).detail == "apiKeySource is missing, not 'none'"
    assert Parser(MODEL).feed(init(apiKeySource=7)).detail == "apiKeySource is a withheld value, not 'none'"
    assert "'helper'" in Parser(MODEL).feed(init(apiKeySource="helper")).detail


# ---------------------------------------------------------------- fail closed: init shapes

def stop_of(lines, **kw):
    """The reason of the first stop, or None."""
    _, stops = parse(lines, **kw)
    return stops[0].reason if stops else None


@pytest.mark.parametrize("kw", [
    {"tools": "mcp__docstore__read_file"}, {"tools": {"mcp__docstore__read_file": True}},
    {"tools": list(TOOL_NAMES) + [None]}, {"tools": None},
    {"mcp_servers": "docstore"}, {"mcp_servers": DROP}, {"mcp_servers": None}, {"mcp_servers": 3},
    {"mcp_servers": [{"name": "docstore", "status": 1}]}, {"mcp_servers": [{"status": "connected"}]},
    {"mcp_servers": [{"name": 5, "status": "connected"}]}, {"mcp_servers": [["docstore", "connected"]]},
    {"mcp_servers": [None]}, {"mcp_servers": {"docstore": 1}}, {"mcp_servers": {"docstore": {"status": 1}}},
    {"mcp_servers": {"docstore": ["connected"]}},
    {"plugins": {"helper": True}}, {"plugins": "helper"}, {"plugins": DROP}, {"plugins": None},
])
def test_init_fields_in_an_unknown_shape_stop(kw):
    p = Parser(MODEL)
    stop = p.feed(init(**kw))
    assert stop is not None and stop.reason == "shape", kw


@pytest.mark.parametrize("servers", [
    [{"name": "docstore", "status": "connected"}, "github"],
    ["docstore", "github"],
    {"docstore": {"status": "connected"}, "github": {"status": "connected"}},
    {"docstore": "connected", "github": "connected"},
    {"docstore": "connected", "github": 7},
    {"github": None},
    [{"name": "docstore", "status": "failed"}, {"name": "github", "status": 1}],
    [{"name": "docstore", "status": "connected"}, {"name": "github", "status": "connected"}, {"oops": 1}],
])
def test_a_foreign_server_stops_whatever_the_shape(servers):
    p = Parser(MODEL)
    stop = p.feed(init(mcp_servers=servers))
    assert stop is not None and stop.reason == "foreign_server"


@pytest.mark.parametrize("servers", [[{"name": "docstore", "status": "connected"}], ["docstore"],
                                     {"docstore": "connected"}, {"docstore": {"status": "connected"}}])
def test_accepted_server_shapes(servers):
    p = Parser(MODEL)
    assert p.feed(init(mcp_servers=servers)) is None
    flags = p.finish().flags
    assert ("server_not_connected" in flags) == (servers == ["docstore"])


def test_a_second_init_line_is_guarded_too():
    p = Parser(MODEL)
    assert p.feed(init()) is None
    stop = p.feed(init(mcp_servers=[{"name": "docstore", "status": "connected"}, "github"]))
    assert stop.reason == "foreign_server"
    assert "init_repeated" in p.finish().flags
    assert stop_of([init(), init(tools=list(TOOL_NAMES) + ["Bash"])]) == "foreign_tool"
    assert stop_of([init(), init(model="claude-opus-5-5")]) == "wrong_model"
    assert stop_of([init(), init(plugins=["p"])]) == "plugins_loaded"


def test_a_repeated_key_is_a_stop():
    text = init()
    dup = text[:-1] + ', "apiKeySource": "none"}'
    first = text.replace('"apiKeySource": "none"', '"apiKeySource": "ANTHROPIC_API_KEY"')[:-1] + \
        ', "apiKeySource": "none"}'
    for line_ in (dup, first):
        assert stop_of([line_]) == "shape"
    assert stop_of([init(), '{"type": "result", "subtype": "success", "subtype": "error"}']) == "shape"


# ---------------------------------------------------------------- fail closed: tool calls

def block(kind, name):
    b = {"type": kind, "id": "t9", "input": {}}
    if name is not DROP:
        b["name"] = name
    return b


TOOL_LINES = {
    "event": lambda b: event({"type": "content_block_start", "index": 0, "content_block": b}),
    "assistant": lambda b: assistant("m1", [b], usage()),
    "side_event": lambda b: event({"type": "content_block_start", "index": 0, "content_block": b}, parent="t1"),
    "side_assistant": lambda b: assistant("s1", [b], usage(), parent="t1"),
    "later_block": lambda b: assistant("m1", [{"type": "text", "text": "x"}, b], usage()),
}


@pytest.mark.parametrize("where", sorted(TOOL_LINES))
@pytest.mark.parametrize("kind", ["tool_use", "server_tool_use", "mcp_tool_use"])
@pytest.mark.parametrize("name", ["mcp__claude_ai_Gmail__send_message", "Bash", "", 7, None, DROP])
def test_a_foreign_tool_call_stops_on_the_first_line(where, kind, name):
    p = Parser(MODEL)
    assert p.feed(init()) is None
    assert p.feed(start("m1", usage())) is None
    stop = p.feed(TOOL_LINES[where](block(kind, name)))
    assert stop is not None and stop.reason == "foreign_tool_call"


@pytest.mark.parametrize("where", sorted(TOOL_LINES))
def test_workspace_and_tolerated_tool_calls(where):
    p = Parser(MODEL, ("EndConversation",))
    p.feed(init())
    p.feed(start("m1", usage()))
    assert p.feed(TOOL_LINES[where](block("tool_use", READ))) is None
    assert "tolerated_tool_called" not in p.finish().flags
    assert p.feed(TOOL_LINES[where](block("tool_use", "EndConversation"))) is None
    assert "tolerated_tool_called" in p.finish().flags
    strict = Parser(MODEL, ())
    strict.feed(init())
    assert strict.feed(TOOL_LINES["assistant"](block("tool_use", "EndConversation"))).reason == "foreign_tool_call"


def test_a_connector_tool_call_stops_at_the_stream_event():
    name = "mcp__claude_ai_Gmail__send_message"
    lines = [init(), start("msg_1", usage(write=100, read=4000)),
             event({"type": "content_block_start", "index": 0,
                    "content_block": {"type": "tool_use", "id": "toolu_1", "name": name, "input": {}}}),
             assistant("msg_1", [{"type": "tool_use", "id": "toolu_1", "name": name, "input": {"to": "x"}}], usage())]
    p = Parser(MODEL)
    found = [p.feed(x) for x in lines]
    assert found[:2] == [None, None] and found[2].reason == "foreign_tool_call"
    assert found[2].detail == f"the model called a tool outside the workspace: {name}"


# ---------------------------------------------------------------- fail closed: model

def test_model_changes_in_the_main_loop():
    assert stop_of([init(), start("m1", usage(), model="claude-opus-5-5")]) == "model_changed"
    assert stop_of([init(), assistant("m1", [{"type": "text", "text": "x"}], usage(), model="claude-opus-5-5")]) \
        == "model_changed"
    assert stop_of([init(), event({"type": "message_start", "message": {"id": "m1", "usage": usage()}})]) \
        == "model_changed"
    assert stop_of([init(), assistant("m1", [{"type": "text", "text": "x"}], usage(), model=None)]) == "model_changed"
    assert stop_of([init(), start("m1", usage(), model=MODEL + "-20261201"), delta(3)]) is None
    fallback = [init(), start("msg_1", usage(write=100, read=4000), model="claude-opus-5-5"),
                assistant("msg_1", [{"type": "text", "text": "Final answer: item 30"}], usage(),
                          model="claude-opus-5-5"), delta(9), event({"type": "message_stop"}), result()]
    assert stop_of(fallback) == "model_changed"


def test_side_calls_may_use_another_model():
    lines = [init(), start("m1", usage()), delta(5, "tool_use"), event({"type": "message_stop"}),
             start("s1", usage(write=50), parent="t1", model="claude-sonnet-5-5"), delta(3, parent="t1"),
             assistant("s1", [{"type": "text", "text": "helper"}], usage(write=50), parent="t1",
                       model="claude-sonnet-5-5")]
    parsed, stops = parse(lines)
    assert stops == []
    assert parsed.side_calls == 1 and [c["model"] for c in parsed.side] == ["claude-sonnet-5-5"]
    assert parsed.side[0]["write"] == 50 and parsed.side[0]["output"] == 3


def test_a_synthetic_message_is_not_a_call():
    lines = [init(), start("m1", usage()), assistant("m1", [{"type": "text", "text": "Final answer: 1"}], usage()),
             delta(5), event({"type": "message_stop"}),
             assistant("syn", [{"type": "text", "text": "API Error: overloaded"}], usage(), model="<synthetic>")]
    parsed, stops = parse(lines)
    assert stops == [] and len(parsed.calls) == 1
    assert "synthetic_message" in parsed.flags
    assert parsed.answer_text == "Final answer: 1"


@pytest.mark.parametrize("usage_models, helpers, reason", [
    ({MODEL: {"inputTokens": 1}}, (), None),
    ({MODEL + "-20261201": {"inputTokens": 1}}, (), None),
    ({MODEL: {}, "<synthetic>": {}}, (), None),
    ({MODEL: {}, "claude-sonnet-5-5": {}}, ("claude-sonnet-5-5",), None),
    ({MODEL: {}, "claude-opus-5-5": {}}, (), "model_changed"),
    ({MODEL: {}, "claude-opus-5-5": {}}, ("claude-sonnet-5-5",), "model_changed"),
    ({"claude-haiku": {}}, (), "model_changed"),
])
def test_model_usage_names_are_checked(usage_models, helpers, reason):
    p = Parser(MODEL, (), helpers)
    p.feed(init())
    stop = p.feed(result(modelUsage=usage_models))
    assert (stop.reason if stop else None) == reason


# ---------------------------------------------------------------- fail closed: rate limits

REAL = {"type": "rate_limit_event", "rate_limit_info": {
    "isUsingOverage": False, "overageDisabledReason": "org_level_disabled", "overageStatus": "rejected",
    "rateLimitType": "seven_day", "resetsAt": 1797296400, "status": "allowed_warning", "surpassedThreshold": 0.75,
    "unifiedWindows": {"seven_day": {"resetsAt": 1797296400, "status": "allowed_warning", "surpassedThreshold": 0.75,
                                     "utilization": 0.77}},
    "usageScopes": {"claimed": {"at_limit": False, "resets_at": 1797296400, "usage_scope": "0123456789ab",
                                "utilization": 0.77}, "others": {}},
    "utilization": 0.77}}


def test_the_real_rate_limit_line_passes():
    p = Parser(MODEL)
    p.feed(init())
    assert p.feed(line(REAL)) is None
    parsed = p.finish()
    assert parsed.stop is None
    assert parsed.rate_limits == [{
        "isUsingOverage": False, "overageDisabledReason": "org_level_disabled", "overageStatus": "rejected",
        "rateLimitType": "seven_day", "resetsAt": 1797296400, "status": "allowed_warning", "surpassedThreshold": 0.75,
        "utilization": 0.77, "unifiedWindows": {"seven_day": {"resetsAt": 1797296400, "status": "allowed_warning",
                                                              "surpassedThreshold": 0.75, "utilization": 0.77}}}]
    assert "0123456789ab" not in json.dumps(parsed.rate_limits) + json.dumps(parsed.shape)
    assert "0123456789ab" not in stream.raw_line(line(REAL))


def test_the_weekly_reading():
    p = Parser(MODEL)
    p.feed(init())
    p.feed(line(REAL))
    assert stream.weekly_utilization(p.finish().rate_limits[-1]) == 0.77
    windows = {"five_hour": {"utilization": 0.99}, "seven_day": {"utilization": 0.4},
               "seven_day_opus": {"utilization": 0.6}, "seven_day_x": {"utilization": "high"},
               "seven_day_y": {"status": "allowed"}}
    # the largest number among the seven_day windows, whatever the record's own type and reading
    assert stream.weekly_utilization({"rateLimitType": "five_hour", "utilization": 0.99, "unifiedWindows": windows}) \
        == 0.6
    assert stream.weekly_utilization({"rateLimitType": "seven_day", "utilization": 0.9,
                                      "unifiedWindows": {"seven_day": {"utilization": 0}}}) == 0
    # without such a window, the record's own reading when its type is weekly
    assert stream.weekly_utilization({"rateLimitType": "seven_day", "utilization": 0.5,
                                      "unifiedWindows": {"five_hour": {"utilization": 0.9}}}) == 0.5
    assert stream.weekly_utilization({"rateLimitType": "seven_day_sonnet", "utilization": 0.5}) == 0.5
    for record in ({"rateLimitType": "five_hour", "utilization": 0.9}, {"rateLimitType": "seven_day"},
                   {"rateLimitType": "seven_day", "utilization": True}, {"utilization": 0.9}, None, [],
                   {"rateLimitType": "seven_day", "utilization": float("nan")}):
        assert stream.weekly_utilization(record) is None


def test_the_weekly_reading_comes_from_whitelisted_fields():
    p = Parser(MODEL)
    p.feed(init())
    info = {"status": "allowed", "rateLimitType": "seven_day", "utilization": 0.5, "unifiedWindows": {
        "seven_day": {"status": "allowed", "utilization": "0.97", "usage_scope": "0123456789ab"}}}
    p.feed(limit_line(info))
    record = p.finish().rate_limits[-1]
    assert record["unifiedWindows"]["seven_day"] == {"status": "allowed", "utilization": "0.97"}  # no scope
    assert stream.weekly_utilization(record) == 0.5  # a utilization written as text is not a reading


def limit_line(info, key="rate_limit_info", kind="rate_limit_event"):
    return line({"type": kind, key: info})


@pytest.mark.parametrize("text, reason", [
    (limit_line({"status": "allowed", "isUsingOverage": True}), "overage"),
    (limit_line({"status": "allowed", "isUsingOverage": True}, key="rateLimitInfo"), "overage"),
    (limit_line({"isUsingOverage": True}, key="RATE-LIMIT"), "overage"),
    (line({"type": "rate_limit_event", "event": {"data": {"rate_limit_info": {"status": "rejected",
                                                                             "isUsingOverage": True}}}}), "overage"),
    (limit_line({"status": "allowed", "isUsingOverage": "true"}), "overage"),
    (limit_line({"isUsingOverage": "YES"}), "overage"),
    (limit_line({"isUsingOverage": "1"}), "overage"),
    (limit_line({"isUsingOverage": 1}), "overage"),
    (limit_line({"isUsingOverage": 0.5}), "overage"),
    (limit_line({"is_using_overage": True}), "overage"),
    (limit_line(json.dumps({"isUsingOverage": True})), "overage"),
    (limit_line([{"status": "allowed"}, {"isUsingOverage": True}], key="rateLimits"), "overage"),
    (line({"type": "system", "subtype": "status", "meta": {"IsUsingOverage": True}}), "overage"),
    (line({"type": "assistant", "x": [{"overage": {"isusingoverage": True}}]}), "overage"),
    (limit_line({"overageStatus": "allowed"}), "overage_enabled"),
    (limit_line({"overageStatus": "Allowed_Warning"}), "overage_enabled"),
    (limit_line({"overage_status": "enabled"}), "overage_enabled"),
    (line({"type": "result", "subtype": "success", "usage": {"overageStatus": "allowed"}}), "overage_enabled"),
    (limit_line({"status": "rejected"}), "limit_reached"),
    (limit_line({"status": "Rejected"}), "limit_reached"),
    (limit_line({"status": "blocked"}), "limit_reached"),
    (limit_line({"status": "allowed", "unifiedWindows": {"seven_day": {"status": "rejected"}}}), "limit_reached"),
    (limit_line({"status": "allowed", "usageScopes": {"claimed": {"at_limit": True}}}), "limit_reached"),
    (limit_line({"status": "allowed", "atLimit": "yes"}), "limit_reached"),
    (limit_line(json.dumps({"status": "rejected"}), key="rateLimitInfo"), "limit_reached"),
    (line({"type": "system", "subtype": "status", "rateLimits": [{"status": "rejected"}]}), "limit_reached"),
    (line({"type": "user", "rate_limit": {"inner": {"status": "exceeded"}}}), "limit_reached"),
    (limit_line("rejected"), "shape"),
    (limit_line(5), "shape"),
    (limit_line(["rejected"]), "shape"),
    (limit_line({"isUsingOverage": "maybe"}), "shape"),
    (limit_line({"isUsingOverage": None}), "shape"),
    (limit_line({"overageStatus": 1}), "shape"),
    (limit_line({"overageStatus": None}), "shape"),
    (limit_line({"status": None}), "shape"),
    (limit_line({"status": 5}), "shape"),
    (limit_line({"status": "allowed", "unifiedWindows": {"seven_day": {"status": None}}}), "shape"),
    (limit_line({"at_limit": "unknown"}), "shape"),
    (line({"type": "x", "rateLimitType": "seven_day"}), "shape"),
    (limit_line({"isUsingOverage": True, "status": "rejected", "overageStatus": "allowed"}), "overage"),
    (limit_line({"status": "rejected", "overageStatus": "allowed"}), "overage_enabled"),
    (limit_line({"status": "rejected", "isUsingOverage": "maybe"}), "limit_reached"),
])
def test_rate_limit_rules(text, reason):
    p = Parser(MODEL)
    p.feed(init())
    stop = p.feed(text)
    assert stop is not None and stop.reason == reason


@pytest.mark.parametrize("text", [
    limit_line({"status": "allowed", "isUsingOverage": False, "overageStatus": "rejected"}),
    limit_line({"status": "allowed", "isUsingOverage": "false"}),
    limit_line({"status": "ALLOWED", "isUsingOverage": 0}),
    limit_line({"status": "allowed", "at_limit": "no"}),
    limit_line(None),
    line({"type": "x", "isUsing": True, "overage": "words only"}),
])
def test_rate_limit_lines_that_pass(text):
    p = Parser(MODEL)
    p.feed(init())
    assert p.feed(text) is None


def test_rate_limit_lines_before_the_init_line_are_read_too():
    p = Parser(MODEL)
    assert p.feed(limit_line({"isUsingOverage": True})).reason == "overage"


@pytest.mark.parametrize("text", [
    '{"type": "rate_limit_event", "rate_limit_info": {"isUsingOverage": tru',
    '["overage"]',
    "OVERAGE warning in plain text",
    '{"type": "rate_limit_event", "pad": ' + "[" * 101 + "0" + "]" * 101 + ', "isUsingOverage": true}',
    '{"isUsingOverage": true, "x": 1e5' + "0" * 5,
])
def test_an_unreadable_line_that_mentions_overage_stops(text):
    p = Parser(MODEL)
    p.feed(init())
    stop = p.feed(text)
    assert stop is not None and stop.reason == "shape"
    assert Parser(MODEL).feed(text.replace("verage", "ther").replace("VERAGE", "THER")) is None


# ---------------------------------------------------------------- fail closed: no init

@pytest.mark.parametrize("first", [result(), tool_result("t1", "x"), assistant("m1", [], usage()),
                                   start("m1", usage()), event({"type": "message_stop"}),
                                   line({"type": "user", "message": {"role": "user", "content": []}})])
def test_lines_before_the_init_line_stop(first):
    p = Parser(MODEL)
    assert p.feed(first).reason == "no_init"


def test_harmless_lines_before_the_init_line():
    p = Parser(MODEL)
    for x in (line({"type": "system", "subtype": "hook_started"}), limit_line({"status": "allowed"}), "not json"):
        assert p.feed(x) is None
    assert p.feed(init()) is None


# ---------------------------------------------------------------- identifiers: key rule, names, scrub

def test_words():
    assert stream.words("organizationUuid") == ["organization", "uuid"]
    assert stream.words("x-api-key") == ["x", "api", "key"]
    assert stream.words("APIKey") == ["api", "key"]
    assert stream.words("ACCESS_TOKEN") == ["access", "token"]
    assert stream.words("orgId") == ["org", "id"]
    assert stream.words("display name.v2") == ["display", "name", "v", "2"]


# Key spellings that an exact list of keys would miss.
REDACTED_KEYS = ["Email", "EMAIL", "emailAddress", "email_address", "account", "account_id", "accountUuid",
                 "organization_id", "organizationId", "org_uuid", "orgId", "ORG", "organization_name",
                 "organizationName", "organisation", "user", "user_email", "userId", "username", "UserName", "login",
                 "oauth_token", "token", "ACCESS_TOKEN", "accessToken", "refresh-token", "jwt", "session_key",
                 "sessionKey", "x-api-key", "api_key", "APIKey", "apikey", "password", "passwd", "accountEmail",
                 "secret", "client.secret", "authorization", "Cookie", "set-cookie", "credential", "credentials",
                 "scope", "usage_scope", "displayName", "display_name", "fullName", "full name", "configDirectory",
                 "config_dir", "CONFIG-DIRECTORY", "emailaddress", "displayname", "fullname", "accesstoken",
                 "refreshtoken", "sessionkey", "configdirectory"]
KEPT_KEYS = ["apiKeySource", "api_key_source", "ApiKeySource", "APIKEYSOURCE", "input_tokens", "output_tokens",
             "cache_read_input_tokens", "inputTokens", "cacheCreationInputTokens", "ephemeral_5m_input_tokens",
             "tokens", "model", "status", "type", "session_id", "uuid", "isUsingOverage", "overageStatus", "name",
             "display", "key", "api", "keys", "rateLimitType", "permissionMode"]


@pytest.mark.parametrize("key", REDACTED_KEYS)
def test_the_key_rule_redacts(key):
    assert stream.sensitive(key)
    for value in ("v", 5, None, True, ["a"], {"a": "b"}):
        assert stream.redact({key: value}) == {key: "[redacted]"}


@pytest.mark.parametrize("key", KEPT_KEYS)
def test_the_key_rule_keeps(key):
    assert not stream.sensitive(key)
    assert stream.redact({key: 5}) == {key: 5}


def test_redaction_at_any_depth_and_in_lists():
    obj = {"nested": {"orgId": "o", "list": [{"ACCESS_TOKEN": "t"}, {"keep": 1}]},
           "usage": {"input_tokens": 5, "cache_read_input_tokens": 7}, "account": {"anything": "inside"},
           "tuple_like": ("a", {"api_key": "k"}), "note": "write to pat@example.com"}
    original = copy.deepcopy(obj)
    assert stream.redact(obj) == {
        "nested": {"orgId": "[redacted]", "list": [{"ACCESS_TOKEN": "[redacted]"}, {"keep": 1}]},
        "usage": {"input_tokens": 5, "cache_read_input_tokens": 7}, "account": "[redacted]",
        "tuple_like": ["a", {"api_key": "[redacted]"}], "note": "write to [scrubbed]"}
    assert obj == original  # a copy; the input is untouched


@pytest.mark.parametrize("name", ["mcp__docstore__read_file", "claude-haiku-5-5", "claude-haiku-5-5-20261201",
                                  "EndConversation", "seven_day", "2.1.326", "a", "x" * 19 + "-" + "y" * 19,
                                  "allowed_warning", "apiKeySource", "input_tokens", "none", "a:b.c"])
def test_safe_names(name):
    assert stream.safe_name(name) == name


@pytest.mark.parametrize("name", ["", None, 5, ["a"], "a" * 81, "x" * 20, "planted.person@corp-example.com",
                                  "org-3f2c9d4e-7a1b-4c5d-9e8f-0a1b2c3d4e5f", "3f2c9d4e-7a1b-4c5d-9e8f-0a1b2c3d4e5f",
                                  "has space", "slash/name", "user_tool", "my-org", "secretTool", "api-key",
                                  "x-session-key", "été", "name\n",
                                  "mcp__claude_ai_sk-ant-api03-PLANTEDKEY" + "x" * 40 + "__search"])
def test_withheld_names(name):
    assert stream.safe_name(name) == "[withheld]"


@pytest.mark.parametrize("name, shown", [
    ("hasExtraUsageEnabled", "hasExtraUsageEnabled"), ("storedClaudeAiLogin", "storedClaudeAiLogin"),
    ("a_very_long_key_made_only_of_letters_and_separators", "a_very_long_key_made_only_of_letters_and_separators"),
    ("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz", None),
    ("a1b2c3d4e5f6g7h8i9j0k1l2", "[withheld]"), ("hasExtraUsageEnabled2", "[withheld]"),
    ("x" * 81, "[withheld]"), ("planted.person@corp-example.com", "[withheld]"),
    ("3f2c9d4e-7a1b-4c5d-9e8f-0a1b2c3d4e5f", "[withheld]"), ("orgName", "orgName"),
])
def test_key_names(name, shown):
    assert stream.safe_name(name, key=True) == (name if shown is None else shown)
    if len(name) >= 20 and name.isalpha():
        assert stream.safe_name(name) == "[withheld]"  # not as a key: the long-run rule applies


@pytest.mark.parametrize("text, expected", [
    ("mail Planted.Person+x@Corp-Example.COM; ok", "mail [scrubbed]; ok"),
    ("jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.c2lnbmF0dXJl end", "jwt [scrubbed] end"),
    ("key sk-ant-oat01-PLANTEDTOKENxxxx, done", "key [scrubbed], done"),
    ("sk-short and sk-abcd", "[scrubbed] and sk-abcd"),
    ("Authorization: Bearer abc.def ghi", "Authorization: [scrubbed] ghi"),
    ("bearer\txyz", "[scrubbed]"),
    ("task-manager risk-assessment", "task-manager risk-assessment"),
    ("eyJabcd short", "eyJabcd short"),
])
def test_scrub(text, expected):
    assert stream.scrub(text) == expected


def test_scrub_replaces_the_home_directory(monkeypatch):
    monkeypatch.setenv("HOME", "/home/pat")
    assert stream.scrub("/home/pat/x and /home/pat, not /home/patrick") == "~/x and ~, not /home/patrick"
    monkeypatch.setenv("HOME", "/")
    assert stream.scrub("/etc") == "/etc"


def test_raw_line():
    assert json.loads(stream.raw_line('{"type":"x","email":"a@b.c"}')) == {"type": "x", "email": "[redacted]"}
    assert json.loads(stream.raw_line("secret text a@b.c")) == {"type": "_unparsed", "chars": 17}
    assert json.loads(stream.raw_line("[1]")) == {"type": "_unparsed", "chars": 3}


# ---------------------------------------------------------------- accounting (5.4)

def parse_all(lines):
    p = Parser(MODEL)
    for x in lines:
        p.feed(x)
    return p.finish()


@pytest.mark.parametrize("later", [{"input_tokens": 3}, {}, None])
def test_a_delta_without_an_output_count_keeps_the_exact_one(later):
    ev = {"type": "message_delta", "delta": {"stop_reason": "end_turn"}}
    if later is not None:
        ev["usage"] = later
    parsed = parse_all([init(), start("m1", usage(write=100, read=4000)), delta(50), event(ev),
                        event({"type": "message_stop"})])
    assert [(c["output"], c["output_exact"]) for c in parsed.calls] == [(50, True)]


@pytest.mark.parametrize("mid", ["m1", "msg_other"])
def test_an_assistant_line_joins_the_open_call_of_an_anonymous_message_start(mid):
    u = usage(write=100, read=4000)
    parsed = parse_all([init(), event({"type": "message_start", "message": {"model": MODEL, "usage": u}}),
                        assistant(mid, [{"type": "text", "text": "Final answer: z"}], u), delta(5),
                        event({"type": "message_stop"})])
    assert len(parsed.calls) == 1 and parsed.calls[0]["output"] == 5
    assert "message_without_id" in parsed.flags and parsed.answer_text == "Final answer: z"


@pytest.mark.parametrize("uuids", [("a", "b"), (None, None)])
def test_a_repeated_block_replaces_and_does_not_append(uuids):
    u = usage(write=100, read=4000)
    block = [{"type": "text", "text": "Final answer: w"}]
    parsed = parse_all([init(), assistant("m1", block, u, uuid=uuids[0]), assistant("m1", block, u, uuid=uuids[1])])
    assert parsed.answer_text == "Final answer: w" and len(parsed.calls) == 1
