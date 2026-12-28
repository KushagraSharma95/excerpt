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


def call(arm, name, where="assistant", kind="tool_use", **kw):
    """The parser of an arm after its init line, and what it says to a call of the tool `name`."""
    p = parser(arm)
    assert p.feed(init_of(arm, **kw)) is None
    assert p.feed(start("m1", usage())) is None
    return p, p.feed(TOOL_LINES[where](block(kind, name)))


# ---------------------------------------------------------------- what is expected of each arm

def test_what_is_expected_of_each_arm():
    study = Expected(tools=("EndConversation",) + tuple(STUDY), own_tools=tuple(STUDY), servers=("docstore",),
                     own_server="docstore", plugins=("cc-plugin-flag",), from_lists=True, flag_other_calls=True)
    assert arms.expected("whole", LISTS["whole"]) == arms.expected("nodes", LISTS["nodes"]) == study
    assert arms.expected("builtin", LISTS["builtin"]) == Expected(
        tools=tuple(BUILT_IN), own_tools=("Read", "Bash"), servers=(), own_server=None, plugins=("cc-plugin-flag",),
        from_lists=True, flag_other_calls=False)
    plugin = arms.expected("plugin", LISTS["plugin"])
    assert dataclasses.replace(plugin, own_tools=tuple(sorted(plugin.own_tools))) == Expected(
        tools=tuple(BUILT_IN + PLUGIN), own_tools=tuple(["Bash", "Read"] + PLUGIN), servers=(SERVER,),
        own_server=SERVER, plugins=("cc-plugin-flag", "excerpt"), from_lists=True, flag_other_calls=False)
    alone = arms.expected("plugin-only", LISTS["plugin-only"])
    assert dataclasses.replace(alone, own_tools=tuple(sorted(alone.own_tools))) == Expected(
        tools=tuple(["EndConversation"] + PLUGIN), own_tools=tuple(PLUGIN), servers=(SERVER,), own_server=SERVER,
        plugins=("excerpt",), from_lists=True, flag_other_calls=True)


@pytest.mark.parametrize("arm", ALL)
def test_a_session_that_shows_what_the_lists_name_passes(arm):
    p = parser(arm)
    assert p.feed(init_of(arm)) is None
    assert p.finish().flags == [] and p.finish().stop is None
    assert p.finish().init["tools"] == LISTS[arm]["tools"]


@pytest.mark.parametrize("arm", ALL)
def test_a_session_may_show_less_than_the_lists_but_not_less_than_the_arms_own_tools(arm):
    p = parser(arm)
    assert p.feed(init_of(arm, tools=list(reversed(OWN[arm])), plugins=[])) is None
    assert p.finish().flags == []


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
    assert p.feed(init_of(arm, mcp_servers=shown)) is None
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
@pytest.mark.parametrize("arm", ALL)
def test_a_call_of_any_other_tool_stops(arm, where):
    _, stop = call(arm, "Grep", where)
    assert (stop.reason, stop.detail) == ("foreign_tool_call",
                                          "the model called a tool that the init line does not list: Grep")
    for name in ("ListMcpResourcesTool", "", None, 7, DROP):  # the first: tolerated in cc-1, but not listed here
        assert call(arm, name, where)[1].reason == "foreign_tool_call"
    assert call(arm, "Grep", where, "server_tool_use")[1].reason == "foreign_tool_call"


def test_a_tool_that_the_lists_name_but_this_session_does_not_is_foreign_to_it():
    fewer = [t for t in LISTS["plugin"]["tools"] if t != "WebFetch"]
    _, stop = call("plugin", "WebFetch", tools=fewer)
    assert stop.reason == "foreign_tool_call"
    assert call("plugin", "WebFetch")[1] is None


def test_the_last_init_line_says_what_may_be_called():
    p = parser("builtin")
    assert p.feed(init_of("builtin")) is None
    assert p.feed(init_of("builtin", tools=["Bash", "Read"])) is None
    assert p.feed(TOOL_LINES["assistant"](block("tool_use", "WebFetch"))).reason == "foreign_tool_call"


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
                                  flag_other_calls=True)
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

def user_line(blocks, parent=None) -> str:
    return line({"type": "user", "message": {"role": "user", "content": blocks}, "parent_tool_use_id": parent,
                 "session_id": "s"})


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
