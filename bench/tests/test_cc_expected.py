"""What the parser expects of a session in each arm of protocol cc-2, and the texts of the tool results that it keeps
in memory (excerptbench.cc.stream.Expected, excerptbench.cc.arms.expected)."""
from __future__ import annotations

import dataclasses

import pytest

from test_cc_stream import (DROP, MODEL, TOOL_LINES, assistant, block, event, full_stream, init, line, result, start,
                            tool_result, tool_use, usage)

from excerptbench.cc import arms, stream
from excerptbench.cc.spec import TOLERATED_PLUGINS, TOLERATED_TOOLS, TOOL_NAMES
from excerptbench.cc.stream import Expected, Parser

# Written out here on purpose, not imported from the modules under test.
STUDY = ["mcp__docstore__read_file", "mcp__docstore__read_more"]
PLUGIN = ["mcp__plugin_excerpt_excerpt__excerpt_index", "mcp__plugin_excerpt_excerpt__excerpt_read",
          "mcp__plugin_excerpt_excerpt__excerpt_resolve", "mcp__plugin_excerpt_excerpt__excerpt_search"]
BUILT_IN = ["Bash", "CronCreate", "Edit", "Read", "Skill", "Task", "ToolSearch", "WebFetch", "Write"]
SERVER = "plugin:excerpt:excerpt"
# A lists file's block of each arm: names of the agent's own beside those that belong to the arm.
LISTS = {
    "whole": {"tools": ["EndConversation"] + STUDY, "servers": ["docstore"], "plugins": ["cc-plugin-flag"]},
    "nodes": {"tools": ["EndConversation"] + STUDY, "servers": ["docstore"], "plugins": ["cc-plugin-flag"]},
    "builtin": {"tools": BUILT_IN, "servers": [], "plugins": ["cc-plugin-flag"]},
    "plugin": {"tools": BUILT_IN + PLUGIN, "servers": [SERVER], "plugins": ["cc-plugin-flag", "excerpt"]},
    "plugin-only": {"tools": ["EndConversation"] + PLUGIN, "servers": [SERVER], "plugins": ["excerpt"]},
}
OWN = {"whole": STUDY, "nodes": STUDY, "builtin": ["Bash", "Read"], "plugin": ["Bash", "Read"] + PLUGIN,
       "plugin-only": PLUGIN}
ALL = sorted(LISTS)


def parser(arm, **listed) -> Parser:
    """A parser for a session of an arm with its lists, or with some of them changed."""
    return Parser(MODEL, expected=arms.expected(arm, dict(LISTS[arm], **listed)))


def init_of(arm, **kw) -> str:
    """The init line of a session that shows all that the arm's lists name, or with some fields changed."""
    listed = LISTS[arm]
    shown = {"tools": list(listed["tools"]), "plugins": [{"name": n, "source": "x"} for n in listed["plugins"]],
             "mcp_servers": [{"name": n, "status": "connected"} for n in listed["servers"]]}
    return init(**dict(shown, **kw))


def user_line(blocks, parent=None) -> str:
    return line({"type": "user", "message": {"role": "user", "content": blocks}, "parent_tool_use_id": parent,
                 "session_id": "s"})


def call(arm, name, where="assistant", kind="tool_use", **kw):
    """The parser of an arm after its init line, and what it says to a call of the tool `name`."""
    p = parser(arm)
    assert p.feed(init_of(arm, **kw)) is None
    assert p.feed(start("m1", usage())) is None
    return p, p.feed(TOOL_LINES[where](block(kind, name)))


# ---------------------------------------------------------------- what is expected of each arm

def test_what_is_expected_of_each_arm():
    study = Expected(tools=("EndConversation",) + tuple(STUDY), own_tools=tuple(STUDY), servers=("docstore",),
                     own_server="docstore", plugins=("cc-plugin-flag",), from_lists=True, flag_other_calls=True,
                     stop_unlisted=True)
    assert arms.expected("whole", LISTS["whole"]) == arms.expected("nodes", LISTS["nodes"]) == study
    assert arms.expected("builtin", LISTS["builtin"]) == Expected(
        tools=tuple(BUILT_IN), own_tools=("Read", "Bash"), servers=(), own_server=None, plugins=("cc-plugin-flag",),
        from_lists=True, flag_other_calls=False, stop_unlisted=False, cycles=True)
    plugin = arms.expected("plugin", LISTS["plugin"])
    assert dataclasses.replace(plugin, own_tools=tuple(sorted(plugin.own_tools))) == Expected(
        tools=tuple(BUILT_IN + PLUGIN), own_tools=tuple(["Bash", "Read"] + PLUGIN), servers=(SERVER,),
        own_server=SERVER, plugins=("cc-plugin-flag", "excerpt"), from_lists=True, flag_other_calls=False,
        stop_unlisted=False, cycles=True)
    alone = arms.expected("plugin-only", LISTS["plugin-only"])
    assert dataclasses.replace(alone, own_tools=tuple(sorted(alone.own_tools))) == Expected(
        tools=tuple(["EndConversation"] + PLUGIN), own_tools=tuple(PLUGIN), servers=(SERVER,), own_server=SERVER,
        plugins=("excerpt",), from_lists=True, flag_other_calls=True, stop_unlisted=False, cycles=True)


@pytest.mark.parametrize("arm", ALL)
def test_a_session_that_shows_what_the_lists_name_passes(arm):
    p = parser(arm)
    assert p.feed(init_of(arm)) is None
    assert p.finish().flags == [] and p.finish().stop is None
    assert p.finish().init["tools"] == LISTS[arm]["tools"]


@pytest.mark.parametrize("arm", ALL)
def test_a_session_shows_all_that_the_lists_name(arm):
    """In any order; what is missing is named, its own tools by a reason of their own."""
    listed = LISTS[arm]
    assert parser(arm).feed(init_of(arm, tools=list(reversed(listed["tools"])))) is None
    start = "in the lists of this arm and not in the init line: "
    stop = parser(arm).feed(init_of(arm, tools=list(reversed(OWN[arm])), plugins=[]))
    others = sorted(set(listed["tools"]) - set(OWN[arm]))
    tools = f"tools: {', '.join(others)}; " if others else ""
    assert (stop.reason, stop.detail) == ("init_missing", f"{start}{tools}plugins: {', '.join(listed['plugins'])}")
    for tool in others:
        stop = parser(arm).feed(init_of(arm, tools=[t for t in listed["tools"] if t != tool]))
        assert (stop.reason, stop.detail) == ("init_missing", f"{start}tools: {tool}")
    for name in listed["servers"]:
        stop = parser(arm).feed(init_of(arm, mcp_servers=[]))
        assert (stop.reason, stop.detail) == ("init_missing", f"{start}servers: {name}")
    first = parser(arm)
    assert first.feed(init_of(arm)) is None  # the init line of a further cycle is held to the lists as well
    assert first.feed(init_of(arm, plugins=[])).reason == "init_missing"


def test_a_missing_name_goes_through_the_name_test():
    stop = parser("builtin", plugins=["cc-plugin-flag", "me@example.com"]).feed(init_of("builtin"))
    assert stop.detail.endswith("not in the init line: plugins: [withheld]")


def test_what_is_missing_comes_after_every_other_check():
    less = {"plugins": []}
    for change, reason in (({"model": OTHER}, "wrong_model"), ({"mcp_servers": ["x"]}, "foreign_server"),
                           ({"tools": ["Read"]}, "missing_tool"), ({"apiKeySource": "env"}, "api_key")):
        assert parser("builtin").feed(init_of("builtin", **dict(less, **change))).reason == reason


def test_the_new_reason_is_not_one_of_cc_1():
    assert stream.LIST_STOP == "init_missing" and stream.LIST_STOP not in stream.STOP_REASONS
    assert Parser(MODEL, tolerated=("EndConversation",)).feed(init(tools=STUDY)) is None


# ---------------------------------------------------------------- stops

@pytest.mark.parametrize("arm", ALL)
def test_a_tool_that_the_lists_do_not_name(arm):
    stop = parser(arm).feed(init_of(arm, tools=LISTS[arm]["tools"] + ["WebSearch", "Glob"]))
    assert (stop.reason, stop.detail) == ("foreign_tool", "tools outside the lists of this arm: Glob, WebSearch")


@pytest.mark.parametrize("arm, tool", [(arm, tool) for arm in ALL for tool in OWN[arm]])
def test_each_tool_of_the_arm_must_be_there(arm, tool):
    stop = parser(arm).feed(init_of(arm, tools=[t for t in LISTS[arm]["tools"] if t != tool]))
    assert (stop.reason, stop.detail) == ("missing_tool", "tools of this arm not listed: " + tool)


@pytest.mark.parametrize("arm", ALL)
def test_a_server_that_the_lists_do_not_name(arm):
    servers = [{"name": n, "status": "connected"} for n in LISTS[arm]["servers"]]
    stop = parser(arm).feed(init_of(arm, mcp_servers=servers + [{"name": "github", "status": "connected"}]))
    assert (stop.reason, stop.detail) == ("foreign_server", "MCP servers outside the lists of this arm: github")
    stop = parser(arm).feed(init_of(arm, mcp_servers=servers + ["github", {"name": "drive", "status": "failed"}]))
    assert (stop.reason, stop.detail) == ("foreign_server", "MCP servers outside the lists of this arm: drive, github")


@pytest.mark.parametrize("arm", ALL)
def test_a_plugin_that_the_lists_do_not_name(arm):
    named = [{"name": n} for n in LISTS[arm]["plugins"]]
    for other in ({"name": "helper", "path": "/p"}, "helper"):
        stop = parser(arm).feed(init_of(arm, plugins=named + [other]))
        assert (stop.reason, stop.detail) == ("plugins_loaded", "plugins: helper")


@pytest.mark.parametrize("arm", ["whole", "nodes", "builtin"])
def test_the_plugin_under_test_is_foreign_to_the_arms_without_it(arm):
    assert parser(arm).feed(init_of(arm, plugins=[{"name": "excerpt"}])).reason == "plugins_loaded"
    assert parser(arm).feed(init_of(arm, mcp_servers=[SERVER])).reason == "foreign_server"
    assert parser(arm).feed(init_of(arm, tools=LISTS[arm]["tools"] + PLUGIN[:1])).reason == "foreign_tool"


@pytest.mark.parametrize("kw, reason", [
    ({"apiKeySource": "user"}, "api_key"), ({"apiKeySource": DROP}, "api_key"),
    ({"model": "claude-sonnet-5-5"}, "wrong_model"), ({"model": DROP}, "wrong_model"),
    ({"tools": "Read"}, "shape"), ({"tools": DROP}, "shape"), ({"plugins": DROP}, "shape"),
    ({"mcp_servers": DROP}, "shape"), ({"mcp_servers": 3}, "shape"),
])
@pytest.mark.parametrize("arm", ALL)
def test_the_other_checks_of_the_init_line_hold_in_every_arm(arm, kw, reason):
    assert parser(arm).feed(init_of(arm, **kw)).reason == reason


@pytest.mark.parametrize("later, reason", [
    (start("m1", usage(), model="claude-opus-5-5"), "model_changed"),
    (result(modelUsage={MODEL: {}, "claude-opus-5-5": {}}), "model_changed"),
    (line({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "isUsingOverage": True}}), "overage"),
    (line({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "overageStatus": "allowed"}}),
     "overage_enabled"),
    (line({"type": "rate_limit_event", "rate_limit_info": {"status": "rejected"}}), "limit_reached"),
])
@pytest.mark.parametrize("arm", ALL)
def test_the_later_checks_hold_in_every_arm(arm, later, reason):
    p = parser(arm)
    assert p.feed(init_of(arm)) is None
    assert p.feed(later).reason == reason
    assert parser(arm).feed(start("m1", usage())).reason == "no_init"


# ---------------------------------------------------------------- the arm's own server

@pytest.mark.parametrize("arm", ALL)
@pytest.mark.parametrize("servers", ["absent", "failed", "pending", None])
def test_a_server_of_the_arm_that_is_not_connected_is_a_flag(arm, servers):
    named = LISTS[arm]["servers"]
    shown = [] if servers == "absent" else [{"name": n, "status": servers} for n in named]
    p = parser(arm)
    stop = p.feed(init_of(arm, mcp_servers=shown))
    assert (stop and stop.reason) == ("init_missing" if named and servers == "absent" else None)
    assert p.finish().flags == (["server_not_connected"] if named else [])


@pytest.mark.parametrize("arm", ALL)
def test_a_server_of_the_arm_that_the_agent_refused(arm):
    own = {"whole": "docstore", "nodes": "docstore", "plugin": SERVER, "plugin-only": SERVER}
    for name in ("docstore", SERVER, "github"):
        stop = parser(arm).feed(init_of(arm, mcp_server_errors=[{"name": name, "type": "reserved_name"}]))
        if name == own.get(arm):
            assert (stop.reason, stop.detail) == ("server_refused", "the agent refused the tool server: reserved_name")
        else:
            assert stop is None
    nameless = [{"type": "reserved_name"}, {"name": None, "type": "reserved_name"}]
    assert parser(arm).feed(init_of(arm, mcp_server_errors=nameless)) is None  # not even in the arm without a server


# ---------------------------------------------------------------- calls

@pytest.mark.parametrize("arm, tool", [(arm, tool) for arm in ALL for tool in LISTS[arm]["tools"]])
def test_a_call_of_a_listed_tool(arm, tool):
    p, stop = call(arm, tool)
    assert stop is None
    # In the arms with the agent's own tools, a call of one of them is no event worth a flag.
    assert p.finish().flags == (["tolerated_tool_called"] if tool == "EndConversation" else [])


@pytest.mark.parametrize("where", sorted(TOOL_LINES))
@pytest.mark.parametrize("arm", ["whole", "nodes"])
def test_a_call_of_any_other_tool_stops_in_the_arms_of_the_study(arm, where):
    _, stop = call(arm, "Grep", where)
    assert (stop.reason, stop.detail) == ("foreign_tool_call",
                                          "the model called a tool that the init line does not list: Grep")
    # The first is tolerated in cc-1, but not listed here; no name stands for another in these arms.
    for name in ("ListMcpResourcesTool", "Agent", "Task", "", None, 7, DROP):
        assert call(arm, name, where)[1].reason == "foreign_tool_call"
    assert call(arm, "Agent", where, tools=LISTS[arm]["tools"])[1].reason == "foreign_tool_call"
    assert call(arm, "Grep", where, "server_tool_use")[1].reason == "foreign_tool_call"


def test_no_name_stands_for_another_in_the_arms_of_the_study():
    p = parser("whole", tools=STUDY + ["Task"])
    assert p.feed(init_of("whole", tools=STUDY + ["Task"])) is None
    assert p.feed(TOOL_LINES["assistant"](block("tool_use", "Task"))) is None
    assert p.feed(TOOL_LINES["later_block"](block("tool_use", "Agent"))).reason == "foreign_tool_call"


# ---------------------------------------------------------------- calls in the arms whose document is a real file

FILES = ["builtin", "plugin", "plugin-only"]


def answer(tid="t9", is_error=DROP, parent=None, kind="tool_result"):
    """The user line with the result of one call (of `block` when its id is left out); `is_error` as given or not
    there."""
    b = {"type": kind, "tool_use_id": tid, "content": "some text"}
    b.update({} if is_error is DROP else {"is_error": is_error})
    return user_line([{k: v for k, v in b.items() if v is not DROP}], parent)


@pytest.mark.parametrize("where", sorted(TOOL_LINES))
@pytest.mark.parametrize("arm", FILES)
def test_a_call_of_a_tool_that_does_not_exist_is_a_flag(arm, where):
    for name in ("Grep", "ListMcpResourcesTool", "", "mcp_docstore", "MCP__docstore__read_file", "task", "agent"):
        p, stop = call(arm, name, where)
        assert stop is None
        for is_error in (DROP, False, True):  # whatever comes back
            assert p.feed(answer(is_error=is_error)) is None
        assert p.finish().flags == ["unlisted_tool_call"] and p.finish().stop is None


@pytest.mark.parametrize("where", sorted(TOOL_LINES))
@pytest.mark.parametrize("arm", ALL)
def test_a_tool_that_runs_at_the_vendors_side_stops_in_every_arm(arm, where):
    for kind in ("server_tool_use", "mcp_tool_use"):
        for name, shown in (("WebSearch", "WebSearch"), ("Read", "Read"), ("web_search", "[unlisted]")):
            _, stop = call(arm, name, where, kind)
            assert stop.reason == "foreign_tool_call"
            assert arm in ("whole", "nodes") or stop.detail.endswith(f"a block of the type {kind}: {shown}")


@pytest.mark.parametrize("name", [None, 7, DROP, ["Read"], {"name": "Read"}])
@pytest.mark.parametrize("arm", FILES)
def test_a_call_whose_name_cannot_be_read_stops(arm, name):
    for where in TOOL_LINES:
        _, stop = call(arm, name, where)
        assert (stop.reason, stop.detail) == (
            "foreign_tool_call", "the model called a tool that the init line does not list: a tool without a name")


FOREIGN = "mcp__github__search"
WORKED = ("foreign_tool_call", "a tool that the init line does not list has worked: [unlisted]")


@pytest.mark.parametrize("where", sorted(TOOL_LINES))
@pytest.mark.parametrize("arm", FILES)
def test_a_tool_of_a_server_that_the_session_did_not_show_stops_once_it_has_worked(arm, where):
    parent = "p1" if where.startswith("side") else None
    p, stop = call(arm, FOREIGN, where)
    assert stop is None and p.finish().flags == ["unlisted_tool_call"]
    assert p.feed(answer("other", False, parent)) is None  # a result of another call
    assert p.feed(answer("t9", True, parent)) is None  # refused, or no such tool
    for is_error in (DROP, False, None, "true", 1):  # no error, or nothing that can be read as one
        p, _ = call(arm, FOREIGN, where)
        found = p.feed(answer("t9", is_error, parent))
        assert (found.reason, found.detail) == WORKED and p.finish().stop == found


@pytest.mark.parametrize("arm", FILES)
def test_no_result_no_stop(arm):
    p, stop = call(arm, FOREIGN)
    assert stop is None and p.feed(result()) is None
    assert p.finish().flags == ["unlisted_tool_call"]


def test_every_place_where_a_result_can_come():
    b = {"type": "mcp_tool_result", "tool_use_id": "t9", "content": "x"}
    for later in (answer(parent="p9"), answer(kind="web_search_tool_result"), assistant("m1", [b], usage()),
                  event({"type": "content_block_start", "index": 3, "content_block": b})):
        p, _ = call("plugin", FOREIGN)
        assert p.feed(later).reason == "foreign_tool_call"


def test_a_call_that_cannot_be_followed_is_a_stop():
    for tid in (None, 5, DROP):
        b = {k: v for k, v in dict(block("tool_use", FOREIGN), id=tid).items() if v is not DROP}
        p = parser("builtin")
        p.feed(init_of("builtin"))
        assert p.feed(assistant("m1", [b], usage())).reason == "shape"
    p, _ = call("builtin", FOREIGN)
    assert p.feed(answer(DROP, True)) is None  # an error, whichever call it answers
    assert p.feed(answer(DROP)).reason == "shape"
    p, _ = call("builtin", "Grep")
    assert p.feed(answer(DROP)) is None  # nothing to follow: no matter


def test_a_listed_tool_of_a_server_may_work():
    p, stop = call("plugin", PLUGIN[0])
    assert stop is None and p.feed(answer()) is None and p.finish().flags == []


def test_a_foreign_name_is_never_shown():
    p, _ = call("plugin", "mcp__planted.person@corp-example.com__send")
    assert p.feed(answer()).detail == "a tool that the init line does not list has worked: [unlisted]"


@pytest.mark.parametrize("arm", ["builtin", "plugin"])
@pytest.mark.parametrize("where", sorted(TOOL_LINES))
def test_agent_is_the_name_by_which_the_model_calls_the_listed_task(arm, where):
    p, stop = call(arm, "Agent", where)
    parsed = p.finish()
    assert stop is None and parsed.flags == []
    named = [c["tools"] for c in parsed.calls + parsed.side if c["tools"]]
    assert named == ([] if where == "side_event" else [["Task"]])  # that event belongs to no call that was opened


def test_an_alias_of_a_tool_that_is_not_listed_is_no_alias():
    p, stop = call("plugin-only", "Agent")
    assert stop is None and p.finish().flags == ["unlisted_tool_call"]
    assert p.finish().calls[0]["tools"] == ["Agent"]
    both = BUILT_IN + ["Agent"]  # a version that lists both names: each is itself
    p = parser("builtin", tools=both)
    p.feed(init_of("builtin", tools=both))
    p.feed(assistant("m1", [tool_use("t1", "Agent"), tool_use("t2", "Task")], usage()))
    assert p.finish().calls[0]["tools"] == ["Agent", "Task"] and p.finish().flags == []


def test_a_tool_that_the_lists_name_but_this_session_does_not_is_unlisted():
    p = parser("plugin")  # the session is over at its init line; what is read after it is still told apart
    assert p.feed(init_of("plugin", tools=[t for t in LISTS["plugin"]["tools"] if t != "WebFetch"])) is not None
    assert p.feed(start("m1", usage())) is None
    assert p.feed(TOOL_LINES["assistant"](block("tool_use", "WebFetch"))) is None
    assert p.finish().flags == ["unlisted_tool_call"]
    p, stop = call("plugin", "WebFetch")
    assert stop is None and p.finish().flags == []


def test_the_last_init_line_says_what_is_listed():
    p = parser("builtin")
    assert p.feed(init_of("builtin")) is None
    assert p.feed(init_of("builtin", tools=["Bash", "Read"])).reason == "init_missing"
    assert p.feed(TOOL_LINES["assistant"](block("tool_use", "WebFetch"))) is None
    assert p.finish().flags == ["init_repeated", "unlisted_tool_call"] and p.finish().listed == ("Bash", "Read")


# ---------------------------------------------------------------- names as cc-2 writes them

LONG = "ListMcpResourcesAndTasksTool"  # `safe_name` withholds it: a run of more than 20 letters


@pytest.mark.parametrize("name, own, shown", [
    ("Read", (), "Read"), (LONG, (), LONG), ("DeferredToolPlaceholder", (), "DeferredToolPlaceholder"),
    ("AccountTool", (), "AccountTool"), ("a" * 64, (), "a" * 64), ("a" * 65, (), "[withheld]"),
    ("mcp_x", (), "mcp_x"), ("mcp__x__y", (), "mcp__x__y"), ("mcp__" + "x" * 20, (), "[withheld]"),
    ("mcp__" + "x" * 20, ("mcp__" + "x" * 20,), "mcp__" + "x" * 20), ("mcp__user__y", (), "[withheld]"),
    ("7up", (), "7up"), ("7" + "u" * 20, (), "[withheld]"), ("Read\n", (), "[withheld]"), ("", (), "[withheld]"),
    ("planted.person@corp-example.com", (), "[withheld]"), (None, (), "[withheld]"), (7, (7,), "[withheld]"),
])
def test_the_name_of_a_listed_tool(name, own, shown):
    assert stream.tool_name(name, own) == shown


@pytest.mark.parametrize("name, shown", [
    ("excerpt", "excerpt"), ("cc-plugin-flag", "cc-plugin-flag"), ("cc-plugin-user-account", "cc-plugin-user-account"),
    ("cc-plugin-" + "x" * 48, "cc-plugin-" + "x" * 48), ("cc-plugin-" + "x" * 49, "[withheld]"),
    ("cc-plugin-", "cc-plugin-"), ("cc-plugin-User-tools", "[withheld]"), ("helper", "helper"),
    ("planted.person@corp-example.com", "[withheld]"), (None, "[withheld]"),
])
def test_the_name_of_a_listed_plugin(name, shown):
    assert stream.plugin_name(name) == shown


def test_the_names_of_the_agents_own_parts_are_recorded_in_full():
    tools, plugins = BUILT_IN + [LONG], ["cc-plugin-user-account"]
    p = parser("builtin", tools=tools, plugins=plugins)
    assert p.feed(init_of("builtin", tools=tools, plugins=[{"name": n} for n in plugins])) is None
    p.feed(assistant("m1", [tool_use("t1", LONG), tool_use("t2", "AnotherLongMadeUpToolName")], usage()))
    parsed = p.finish()
    assert parsed.init["tools"] == tools == parsed.shape["init"]["tools"] and parsed.init["plugins"] == plugins
    assert parsed.calls[0]["tools"] == [LONG, "[unlisted]"]  # the second name is the model's own
    assert parser("builtin").feed(init_of("builtin", tools=tools)).detail.endswith(": " + LONG)
    assert parser("builtin").feed(init_of("builtin", plugins=plugins)).detail == "plugins: cc-plugin-user-account"
    old = Parser(MODEL)  # cc-1 shows them as it did
    assert old.feed(init(tools=STUDY + [LONG])).detail == "tools outside the workspace: [withheld]"
    assert old.finish().init["tools"][-1] == "[withheld]"


# ---------------------------------------------------------------- other models

DATED, OTHER = "claude-sonnet-5-5-20261101", "claude-opus-5-5"


def side(model):
    """One line of a subagent: an assistant line with a parent."""
    return assistant("s1", [{"type": "text", "text": "x"}], usage(), model=model, parent="p1")


@pytest.mark.parametrize("arm", ALL)
def test_a_helper_model_matches_by_the_start_of_its_id(arm):
    p = Parser(MODEL, helper_models=("claude-sonnet-5-5",), expected=arms.expected(arm, LISTS[arm]))
    assert p.feed(init_of(arm)) is None and p.feed(side(DATED)) is None
    assert p.feed(result(modelUsage={MODEL: {}, DATED: {}})) is None
    assert p.feed(result(modelUsage={MODEL: {}, OTHER: {}})).reason == "model_changed"


@pytest.mark.parametrize("arm", ALL)
def test_a_subagents_call_on_another_model_stops_at_once(arm):
    for model in (OTHER, "x", None, 7):
        p = Parser(MODEL, helper_models=("claude-sonnet-5-5",), expected=arms.expected(arm, LISTS[arm]))
        p.feed(init_of(arm))
        assert p.feed(side(model)).reason == "model_changed"
        p = Parser(MODEL, expected=arms.expected(arm, LISTS[arm]))
        p.feed(init_of(arm))
        assert p.feed(start("s1", usage(), model=model, parent="p1")).reason == "model_changed"
    p = Parser(MODEL, expected=arms.expected(arm, LISTS[arm]))
    p.feed(init_of(arm))
    assert p.feed(side(MODEL)) is None and p.feed(side(stream.SYNTHETIC)) is None
    assert p.feed(side(DATED)).detail == ("a subagent's call ran on model 'claude-sonnet-5-5-20261101', which is "
                                          "neither claude-haiku-5-5 nor a helper model of the configuration")


# ---------------------------------------------------------------- the names in the totals

def told(models, helpers=("claude-sonnet-5-5",), arm="builtin", **kw):
    """(the parser, what it says to a result line with these totals)."""
    p = Parser(MODEL, helper_models=helpers, expected=arms.expected(arm, LISTS[arm]))
    assert p.feed(init_of(arm)) is None
    return p, p.feed(result(modelUsage=models, **kw))


@pytest.mark.parametrize("arm", ALL)
def test_the_sessions_model_with_a_suffix_is_its_model(arm):
    p, stop = told({MODEL + "[1m]": {"inputTokens": 7, "costUSD": 0.25, "contextWindow": 1000000}}, arm=arm)
    got = p.finish()
    assert stop is None and got.flags == ["model_suffix"]
    assert got.result["model_usage"] == {MODEL: {"inputTokens": 7, "costUSD": 0.25, "contextWindow": 1000000}}
    p, stop = told({MODEL: {"inputTokens": 7}}, arm=arm)
    assert stop is None and p.finish().flags == []


def test_several_names_of_one_model_are_added_up():
    p, stop = told({MODEL: {"inputTokens": 7, "outputTokens": 1, "contextWindow": 200000, "maxOutputTokens": 5},
                    MODEL + "[1m]": {"inputTokens": 30, "contextWindow": 1000000, "costUSD": 0.5, "maxOutputTokens": 4},
                    MODEL + " me@example.com": {"inputTokens": 100, "cacheCreationEphemeral1hInputTokens": 9},
                    DATED: {"inputTokens": 2}, "claude-sonnet-5-5[1m]": {"inputTokens": 3}})
    got = p.finish()
    assert stop is None and got.flags == ["model_suffix"]
    assert got.result["model_usage"] == {
        MODEL: {"inputTokens": 137, "outputTokens": 1, "contextWindow": 1000000, "maxOutputTokens": 5, "costUSD": 0.5,
                "cacheCreationEphemeral1hInputTokens": 9},
        "claude-sonnet-5-5": {"inputTokens": 5}}


def test_a_helper_model_with_a_suffix_is_stored_under_its_entry():
    p, stop = told({MODEL: {}, DATED + "[1m]": {"inputTokens": 1}}, ("claude-sonnet-5-5", DATED))
    assert stop is None and p.finish().result["model_usage"] == {MODEL: {}, DATED: {"inputTokens": 1}}
    assert p.finish().flags == []  # the flag is about the session's own model


def test_any_other_name_in_the_totals_stops_the_run():
    for name in (OTHER, "x", "claude-haiku", " " + MODEL, "me@example.com"):
        p, stop = told({MODEL: {"inputTokens": 1}, name: {"inputTokens": 1}})
        assert stop.reason == "model_changed" and "@" not in stop.detail
        assert p.finish().result["model_usage"] == {MODEL: {"inputTokens": 1}}
    p, stop = told({MODEL: {"inputTokens": 1}, stream.SYNTHETIC: {"inputTokens": 0, "costUSD": 0}})
    assert stop is None and list(p.finish().result["model_usage"]) == [MODEL]
    assert told({MODEL: {}, stream.SYNTHETIC: {"inputTokens": 1}})[1].reason == "model_changed"


def test_a_helpers_call_on_a_model_with_a_suffix_keeps_its_model():
    p, _ = told({MODEL: {}})
    for mid, model in (("s1", MODEL + "[1m]"), ("s2", "claude-sonnet-5-5[1m]"), ("s3", DATED)):
        assert p.feed(assistant(mid, [], usage(), model=model, parent="p1")) is None
    assert [c["model"] for c in p.finish().side] == [MODEL, "claude-sonnet-5-5", DATED]


COUNTED = ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens", "webSearchRequests",
           "webFetchRequests", "costUSD", "cacheCreationEphemeral5mInputTokens", "cacheCreationEphemeral1hInputTokens")


@pytest.mark.parametrize("field", COUNTED)
def test_a_synthetic_entry_is_passed_over_when_it_counts_nothing(field):
    zero = dict(dict.fromkeys(COUNTED, 0), contextWindow=200000, maxOutputTokens=32000)
    for size in ({}, {"contextWindow": 0}, {"maxOutputTokens": 0}):
        p, stop = told({MODEL: {"inputTokens": 1}, stream.SYNTHETIC: dict(zero, **size)})
        assert stop is None and p.finish().result["model_usage"] == {MODEL: {"inputTokens": 1}}
    for entry in (dict(zero, **{field: 1}), {field: 1}):
        assert told({MODEL: {"inputTokens": 1}, stream.SYNTHETIC: entry})[1].reason == "model_changed"


@pytest.mark.parametrize("more, same", [("[1m]", True), ("-20261001", True), (" x", True), ("", True), ("0", False),
                                        ("0-20261001", False), ("x", False), ("\u0665", False)])
def test_a_suffix_starts_with_neither_a_letter_nor_a_digit(more, same):
    def reason(stop):
        return None if stop is None else stop.reason
    helper = "claude-sonnet-5-5"
    for name in (MODEL + more, helper + more):
        p, stop = told({name: {"inputTokens": 1}})
        assert reason(stop) == (None if same else "model_changed")
        assert list(p.finish().result["model_usage"]) == ([name[:len(name) - len(more)]] if same else [])
        p, _ = told({})  # a helper's call
        assert reason(p.feed(assistant("s1", [], usage(), model=name, parent="p1"))) == \
            (None if same else "model_changed")
        if same:
            assert p.finish().side_same == int(name.startswith(MODEL))
    p = parser("builtin")
    assert reason(p.feed(init_of("builtin", model=MODEL + more))) == (None if same else "wrong_model")
    for call_line in (start("m1", usage(), model=MODEL + more), assistant("m1", [], usage(), model=MODEL + more)):
        p = parser("builtin")
        assert p.feed(init_of("builtin")) is None and reason(p.feed(call_line)) == (None if same else "model_changed")
    p = Parser(MODEL)  # cc-1 looks at the beginning alone, as it did in the study
    assert p.feed(init(model=MODEL + more)) is None and p.feed(result(modelUsage={MODEL + more: {}})) is None


# ---------------------------------------------------------------- the ends of a stream, and ids

def test_the_totals_are_those_of_the_line_with_the_largest_cost():
    def lines(*costs):
        p = parser("builtin")
        p.feed(init_of("builtin"))
        for i, cost in enumerate(costs, 1):
            assert p.feed(result(total_cost_usd=cost, usage={"input_tokens": i}, subagent_stats={"spawned": i},
                                 modelUsage={MODEL: {"inputTokens": 10 * i}})) is None
        got = p.finish()
        return got.result, "totals_order" in got.flags
    for costs, best in (((0.1, 0.3, 0.2), 2), ((0.1, 0.2, 0.3), 3), ((0.3, 0.3, 0.1), 2), ((0.2, 0.2), 2),
                        ((0.3, None, 0.1), 3), ((0.3, None), 2), ((0.5,), 1)):
        got, flagged = lines(*costs)
        assert (got["total_cost_usd"], got["spawned"]) == (costs[best - 1], best)
        assert got["model_usage"][MODEL]["inputTokens"] == 10 * best and flagged is (best != len(costs))
        assert got["usage"]["input_tokens"] == sum(range(1, len(costs) + 1))  # a cycle's own, so added up


@pytest.mark.parametrize("arm", ["whole", "nodes"])
def test_the_largest_totals_count_in_the_arms_of_one_cycle_too(arm):
    p = parser(arm)
    p.feed(init_of(arm))
    for cost, turns in ((0.3, 2), (0.1, 1)):
        p.feed(result(total_cost_usd=cost, num_turns=turns, modelUsage={MODEL: {"inputTokens": turns}}))
    got = p.finish()
    assert got.flags == ["result_repeated", "totals_order"] and got.result["num_turns"] == 1  # the last line's own
    assert (got.result["total_cost_usd"], got.result["model_usage"]) == (0.3, {MODEL: {"inputTokens": 2}})


def test_the_agents_own_count_of_helpers():
    for stats, count in (({"spawned": 3, "requested": {"unset": 3}}, 3), ({"spawned": 0}, 0), ({"spawned": True}, None),
                         ({"spawned": "3"}, None), ({}, None), (None, None), ([1], None)):
        assert told({}, subagent_stats=stats)[0].finish().result["spawned"] == count
    p = Parser(MODEL)
    p.feed(init())
    p.feed(result(subagent_stats={"spawned": 1}))
    assert "spawned" not in p.finish().result


def test_a_stream_that_ends_unfinished_has_a_flag():
    def flags(*fed, arm="builtin"):
        p = parser(arm)
        for text in (init_of(arm), *fed):
            p.feed(text)
        return set(p.finish().flags) - {"init_repeated", "result_repeated"}

    def tasks(*names):
        return line({"type": "system", "subtype": "background_tasks_changed", "tasks": [{"task_id": n} for n in names]})
    again = init_of("builtin")
    assert flags(result()) == set() == flags(result(), again, result()) == flags(again, result(), result())
    assert flags(result(), again) == {"cycle_open"} == flags(result(), result(), again)
    assert flags(tasks("a"), result()) == {"task_open"} and flags(tasks("a"), tasks(), result()) == set()
    assert flags(tasks("a"), tasks(), result(), tasks("a", "b"), again) == {"cycle_open", "task_open"}
    assert flags() == set() == flags(again)  # no result line: the session's status says that
    p = Parser(MODEL)
    for text in (init(), result(), init(), tasks("a")):
        p.feed(text)
    assert p.finish().flags == ["init_repeated"]  # cc-1 has no such flags


def test_a_helpers_tool_id_is_not_the_main_loops():
    def used(p, first):
        p.feed(first)
        p.feed(assistant("s1", [tool_use("t1", "Read")], usage(), parent="p1"))
        p.feed(assistant("s2", [tool_use("t1", "Read")], usage(), parent="p2"))
        for uuid in ("a", "b"):  # the same block sent again
            p.feed(assistant("m1", [tool_use("t1", "Bash")], usage(), uuid=uuid))
        got = p.finish()
        return [u["name"] for u in got.tool_uses], [c["tools"] for c in got.calls + got.side]
    assert used(parser("builtin"), init_of("builtin")) == (["Bash"], [["Bash"], ["Read"], ["Read"]])
    own = Parser(MODEL, tolerated=("Read", "Bash"))
    assert used(own, init()) == ([], [[], ["Read"], []])  # as cc-1 reads it


def test_helper_models_in_cc_1_are_as_they_were():
    p = Parser(MODEL, helper_models=("claude-sonnet-5-5",))
    p.feed(init())
    assert p.feed(side(OTHER)) is None and p.feed(side(None)) is None
    assert p.feed(result(modelUsage={MODEL: {}, DATED: {}})).reason == "model_changed"


# ---------------------------------------------------------------- servers and withheld names

def test_the_lists_say_which_servers_pass():
    p = parser("builtin", servers=["github"])
    assert p.feed(init_of("builtin", mcp_servers=["github"])) is None
    assert p.finish().flags == []
    p = parser("plugin", servers=[SERVER, "github"])
    assert p.feed(init_of("plugin", mcp_servers={SERVER: "connected", "github": "failed"})) is None
    assert p.finish().flags == []  # only the arm's own server must be connected


def test_a_name_that_the_lists_can_only_withhold_never_passes():
    secret = "planted.person@corp-example.com"
    p = parser("builtin", tools=BUILT_IN + ["[withheld]"], plugins=["[withheld]"], servers=["[withheld]"])
    stop = p.feed(init_of("builtin", tools=BUILT_IN + [secret]))
    assert (stop.reason, stop.detail) == ("foreign_tool", "tools outside the lists of this arm: [withheld]")
    p = parser("builtin", tools=BUILT_IN, plugins=["[withheld]"], servers=["[withheld]"])
    assert p.feed(init_of("builtin", plugins=[secret])).detail == "plugins: [withheld]"
    p = parser("builtin", tools=BUILT_IN, plugins=[], servers=["[withheld]"])
    assert p.feed(init_of("builtin", mcp_servers=[secret])).reason == "foreign_server"


# ---------------------------------------------------------------- without expectations: protocol cc-1

def test_the_default_is_what_cc_1_expects():
    assert Expected() == Expected(tools=TOOL_NAMES + TOLERATED_TOOLS, own_tools=TOOL_NAMES, servers=("docstore",),
                                  own_server="docstore", plugins=TOLERATED_PLUGINS, from_lists=False,
                                  flag_other_calls=True, stop_unlisted=True)
    assert Parser(MODEL).expected == Expected()
    given = Parser(MODEL, ("A", "B"), (), ("p",)).expected
    assert given == dataclasses.replace(Expected(), tools=TOOL_NAMES + ("A", "B"), plugins=("p",))


SESSIONS = [full_stream(), full_stream()[1:], [init(tools=STUDY + ["Bash"])], [init(tools=STUDY[:1])],
            [init(mcp_servers=["docstore", "github"])], [init(mcp_servers=[])], [init(plugins=["helper"])],
            [init(), assistant("m1", [tool_use("t1", "EndConversation")], usage()), tool_result("t1", "x"), result()],
            [init(), assistant("m1", [tool_use("t1", "Bash")], usage())]]


@pytest.mark.parametrize("lines", SESSIONS)
def test_the_default_given_or_not_reads_a_session_alike(lines):
    a, b = Parser(MODEL), Parser(MODEL, expected=Expected())
    assert [a.feed(x) for x in lines] == [b.feed(x) for x in lines]
    assert a.finish() == b.finish()


def test_the_words_of_the_stops_of_cc_1():
    def detail(*lines):
        p = Parser(MODEL)
        return [s.detail for s in map(p.feed, lines) if s is not None]
    assert detail(init(tools=STUDY + ["Bash"])) == ["tools outside the workspace: Bash"]
    assert detail(init(tools=[])) == ["workspace tools not listed: mcp__docstore__read_file, mcp__docstore__read_more"]
    assert detail(init(mcp_servers=["docstore", "github"])) == ["MCP servers other than the workspace: github"]
    assert detail(init(), assistant("m1", [tool_use("t1", "Bash")], usage())) == \
        ["the model called a tool outside the workspace: Bash"]


def test_expectations_take_the_place_of_the_tolerated_names():
    p = Parser(MODEL, ("Bash",), (), ("helper",), expected=Expected())
    assert p.feed(init(tools=STUDY + ["Bash"])).reason == "foreign_tool"
    p = Parser(MODEL, ("Bash",), (), ("helper",), expected=Expected())
    assert p.feed(init(plugins=["helper"])).reason == "plugins_loaded"
    p = Parser(MODEL, helper_models=("claude-sonnet-5-5",), expected=Expected())  # helper models are used as before
    p.feed(init())
    assert p.feed(result(modelUsage={MODEL: {}, "claude-sonnet-5-5": {}})) is None


# ---------------------------------------------------------------- the texts of the tool results

def test_the_text_of_each_result_is_kept_beside_its_record():
    parts = [{"type": "text", "text": "one"}, {"type": "image", "source": {}}, {"type": "text", "text": "two"}]
    lines = [init(), tool_result("t1", "  1\talpha\n  2\tbeta\n"), tool_result("t2", "denied", True),
             tool_result("t3", parts), tool_result(None, ""),
             user_line([{"type": "tool_result", "tool_use_id": "t4", "content": "x \ud800"},
                        {"type": "text", "text": "no result"},
                        {"type": "tool_result", "tool_use_id": "t5"}])]
    p = Parser(MODEL)
    assert [p.feed(x) for x in lines] == [None] * len(lines)
    parsed = p.finish()
    assert parsed.result_texts == ["  1\talpha\n  2\tbeta\n", "denied", "one\ntwo", "", "x \ud800", ""]
    assert [r["tool_use_id"] for r in parsed.tool_results] == ["t1", "t2", "t3", None, "t4", "t5"]
    assert [r["is_error"] for r in parsed.tool_results] == [False, True, False, False, False, False]
    assert [(r["chars"], r["sha256"]) for r in parsed.tool_results] == \
        [(len(t), stream.digest(t)) for t in parsed.result_texts]


def test_results_of_a_subagent_are_not_kept():
    p = Parser(MODEL)
    p.feed(init())
    p.feed(user_line([{"type": "tool_result", "tool_use_id": "s1", "content": "inside"}], parent="t1"))
    p.feed(tool_result("t1", "outside"))
    parsed = p.finish()
    assert parsed.result_texts == ["outside"] and len(parsed.tool_results) == 1


def test_a_users_text_is_no_result():
    p = Parser(MODEL)
    p.feed(init())
    p.feed(user_line([{"type": "text", "text": "the text of a skill"}]))
    p.feed(user_line("a plain message"))
    assert p.finish().result_texts == [] == p.finish().tool_results


def test_the_texts_stay_in_one_field_that_repr_does_not_show():
    p = Parser(MODEL)
    for x in (init(), assistant("m1", [tool_use("t1")], usage()), tool_result("t1", "word of the file")):
        p.feed(x)
    parsed = p.finish()
    assert "word of the file" not in repr(parsed)
    others = {f.name: getattr(parsed, f.name) for f in dataclasses.fields(parsed) if f.name != "result_texts"}
    assert "word of the file" not in repr(others)
    parsed.result_texts.append("more")
    assert p.finish().result_texts == ["word of the file"]  # a copy, like the other lists


def test_the_text_of_a_delta_is_not_a_result():
    p = Parser(MODEL)
    for x in (init(), start("m1", usage()),
              event({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "answer"}})):
        p.feed(x)
    assert p.finish().result_texts == []
