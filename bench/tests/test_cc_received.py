"""What a session received of its file, measured on the texts of its tool results (excerptbench.cc.received)."""
from __future__ import annotations

import json

import pytest

from test_cc_stream import assistant, full_stream, init, tool_result, tool_use, usage
from test_cc_support import MODEL, library_doc, library_question

from excerptbench import datasets
from excerptbench.cc import received, stream
from excerptbench.cc.received import Call, Line, measure
from excerptbench.datasets import Doc, Question
from excerptbench.live.tools import Workspace
from excerptbench.readers import Prepared

SEARCH, INDEX = "mcp__plugin_excerpt_excerpt__excerpt_search", "mcp__plugin_excerpt_excerpt__excerpt_index"
READ_FILE, READ_MORE = "mcp__docstore__read_file", "mcp__docstore__read_more"
# A file whose every word and mark is one token, so that a line's tokens can be counted by eye: 40 in all.
A = "The mill on the hill was shut in May."  # 9 words, 10 tokens
B = "It has two big cats."  # 5 words, 6 tokens
C = "The men of the town made corn into fine meal here."  # 11 words, 12 tokens
D = "One two and six and ten men ran."  # 8 words, 9 tokens
E = "So it is"  # 3 words, 3 tokens
FILE = "\n".join(["# The Old Mill", "", A, B, "", "## What it did", "", C, "   ", "***", D, "### End", E, ""])
# One annotator cites C; the other cites A and D.
ITEM, _ = datasets.prepare(Question("q", "d", "Who made corn?", [[C], [A, D]], []), datasets.canon(FILE))
MISS = {"hit": False, "strict": False, "any": False, "coverage": 0.0}
HALF = {"hit": False, "strict": False, "any": True, "coverage": 0.5}
HIT = {"hit": True, "strict": True, "any": True, "coverage": 1.0}


def numbered(text, first=1, mark="\t", width=0):
    """A text as the agent's `Read` shows it: a number and a tab (or an arrow) before every line."""
    return "\n".join(f"{i:>{width}}{mark}{line}" for i, line in enumerate(text.split("\n"), first))


def test_fields_of_a_row():
    assert received.CALL_FIELDS == ("tool", "kind", "detail", "error", "denied", "pointer", "chars", "tokens", "read",
                                    "share")
    assert (received.READ_WORDS, received.WHOLE_SHARE) == (8, 0.99)


# ---------------------------------------------------------------- lines

def test_the_lines_that_count():
    assert received.lines_of(FILE) == [
        Line("the mill on the hill was shut in may", 9, 10), Line("it has two big cats", 5, 6),
        Line("the men of the town made corn into fine meal here", 11, 12),
        Line("one two and six and ten men ran", 8, 9), Line("so it is", 3, 3)]


@pytest.mark.parametrize("text, n", [("", 0), ("\n\n  \n", 0), ("# A\n## B\n#no space", 0), ("* * *\n---\n|", 0),
                                     ("word", 1), ("  # not at the start", 1), ("a\r\nb\r\n", 2),
                                     ("the same\nthe same", 2)])
def test_how_many_lines_count(text, n):
    assert len(received.lines_of(text)) == n


@pytest.mark.parametrize("text, positions", [
    (FILE, {0, 1, 2, 3, 4}),
    ("", set()),
    ("# The Old Mill\n## What it did", set()),  # headings alone
    (A, {0}),
    ("THE MILL, on the hill:\nwas shut   in (May)", {0}),  # case, marks and white space make no difference
    ("7:" + A + "\n--\n" + "12-" + B, {0, 1}),  # a search tool's numbers and marks
    ("The mill on the hill was shut in", set()),  # cut before its last word
    ("mill on the hill was shut in May.", set()),  # cut after its first word
    ("The mill on the hill was shut in Ma", set()),  # cut in a word
    ("The mill on the hill was shut in Mays", set()),  # another word
    ("The mill on the hill ... was shut in 1 May.", set()),  # a word between
    ("Was it so? So it is, he said.", {4}),
])
def test_the_lines_that_a_text_holds(text, positions):
    assert received.found(received.lines_of(FILE), text) == positions


def test_share_of_the_file():
    lines = received.lines_of(FILE)
    assert received.share(lines, set()) == 0.0
    assert received.share(lines, {0}) == 0.25 and received.share(lines, {2}) == 0.3
    assert received.share(lines, {0, 1, 2, 3, 4}) == 1.0
    assert received.share([], set()) is None


# ---------------------------------------------------------------- one call

@pytest.mark.parametrize("name, kind, short", [
    (READ_FILE, "study", "mcp__docstore__read_file"), (READ_MORE, "study", "mcp__docstore__read_more"),
    (SEARCH, "plugin", "excerpt_search"), (INDEX, "plugin", "excerpt_index"),
    ("mcp__plugin_excerpt_excerpt__other", "plugin", "other"),
    ("mcp__plugin_excerpt_excerpt__", "plugin", "[withheld]"),
    ("Read", "builtin", "Read"), ("excerpt_search", "builtin", "excerpt_search"),
    ("mcp__other__read_file", "builtin", "mcp__other__read_file"),
    ("planted.person@corp-example.com", "builtin", "[withheld]"), ("", "builtin", "[withheld]"),
    (None, "builtin", "[withheld]"),
])
def test_kind_and_short_name(name, kind, short):
    assert (received.kind(name), received.short_name(name)) == (kind, short)


@pytest.mark.parametrize("name, shown, listed", [
    ("ListMcpResourcesTool", "[unlisted]", "ListMcpResourcesTool"),  # the model's own word when no list has it
    ("Read", "Read", "Read"), (SEARCH, "excerpt_search", "excerpt_search"), (READ_FILE, READ_FILE, READ_FILE),
    ("mcp__github__" + "x" * 20, "[unlisted]", "[withheld]"), ("Grep", "Grep", "Grep"),
])
def test_the_name_of_a_listed_tool_is_shown_in_full(name, shown, listed):
    assert (received.short_name(name, False), received.short_name(name)) == (shown, listed)
    row = measure(FILE, ITEM, [Call(name, {}, "x")])["calls"][0]
    assert row[0] == listed
    row = measure(FILE, ITEM, [Call(name, {"command": "cat x", "file_path": "x"}, "x", listed=False)])["calls"][0]
    assert row[:3] == [shown, "unlisted", None]


@pytest.mark.parametrize("command, word", [
    ("cat qasper/x.md", "cat"), ("  grep -n 'corn' x.md", "grep"), ("/usr/bin/head -5 x.md", "head"),
    ("./tail x", "tail"), ("cat<x.md", "cat"), ("ls;cat x", "ls"), ("LC_ALL=C A= sort x", "sort"),
    ("# look first\ncat x", "cat"), ("\n\nwc x", "wc"), ("'cat' x", "cat"), ("ca\"t\" x", "cat"),
    ("cat x | grep y", "cat"), ("if true; then cat x; fi", "if"),
    ("", None), ("   ", None), ("# only a comment", None), ("A=1", None), ("cat 'x", "cat"), ("'cat x", None),
    (None, None), (5, None), (["cat", "x"], None),
])
def test_the_first_command_word(command, word):
    assert received.command_word(command) == word


@pytest.mark.parametrize("name, arguments, detail", [
    ("Bash", {"command": "cat x.md"}, "cat"), ("Bash", {"command": "/bin/grep corn x.md"}, "grep"),
    ("Bash", {"command": "rm -r /secret/place"}, "other"), ("Bash", {"command": "planted_word x"}, "other"),
    ("Bash", {"command": "CAT x"}, "other"), ("Bash", {"command": "(cat x)"}, "other"),
    ("Bash", {"command": "$(cat x)"}, "other"), ("Bash", {"command": ""}, "other"), ("Bash", {}, "other"),
    ("Bash", None, "other"), ("Bash", {"command": ["cat"]}, "other"),
    ("Read", {"file_path": "x.md"}, "full"), ("Read", {"file_path": "x.md", "offset": 10}, "part"),
    ("Read", {"file_path": "x.md", "limit": 5}, "part"), ("Read", {"file_path": "x.md", "pages": "1-2"}, "part"),
    ("Read", {"file_path": "x.md", "offset": 0}, "part"), ("Read", {"offset": None, "pages": ""}, "full"),
    ("Read", None, "full"),
    ("Skill", {"skill": "excerpt:excerpt"}, "plugin"), ("Skill", {"skill": "excerpt"}, "plugin"),
    ("Skill", {"skill": "other:excerpt"}, "other"), ("Skill", {"skill": "Excerpt"}, "other"), ("Skill", {}, "other"),
    ("ToolSearch", {"query": "select:mcp__plugin_excerpt_excerpt__excerpt_search"}, "plugin"),
    ("ToolSearch", {"query": "EXCERPT tools"}, "plugin"), ("ToolSearch", {"query": "read a file"}, "other"),
    ("ToolSearch", {"query": 7}, "other"), ("ToolSearch", [], "other"),
    (SEARCH, {"path": "x.md", "query": "excerpt"}, None), (READ_FILE, {"path": "x.md"}, None),
    ("Write", {"file_path": "x.md"}, None), (None, {"command": "cat"}, None), ("bash", {"command": "cat"}, None),
])
def test_the_detail_of_a_call(name, arguments, detail):
    assert received.detail(name, arguments) == detail


def test_the_closed_vocabulary():
    assert received.COMMANDS == {
        "cat", "head", "tail", "grep", "egrep", "fgrep", "rg", "sed", "awk", "wc", "ls", "find", "less", "more", "nl",
        "cut", "sort", "uniq", "tr", "file", "stat", "python", "python3", "echo", "pwd", "cd", "test"}
    assert received.POINTER_MARKS == ("<persisted-output>", "Output too large", "exceeds maximum allowed tokens",
                                      "has been saved to")


@pytest.mark.parametrize("shown, text", [
    ("1\tone\n2\ttwo", "one\ntwo"), ("     9\u2192one\n    10\u2192two", "one\ntwo"), ("1\t\n2\t", "\n"),
    ("5\t12\tapples", "12\tapples"),  # only the number that the tool put there
    ("12 apples\n1.\tone", "12 apples\n1.\tone"), ("a 1\tb", "a 1\tb"), ("\t1\tx", "\t1\tx"), ("", ""),
])
def test_the_numbers_of_read_are_removed(shown, text):
    assert received.cleaned("Read", shown) == text
    for other in ("Bash", SEARCH, READ_FILE, None):
        assert received.cleaned(other, shown) == shown


@pytest.mark.parametrize("call, is_denied", [
    (Call("Bash", {}, "Permission to use Bash has been denied because of the mode.", True), True),
    (Call(SEARCH, {}, "Permission to use " + SEARCH + " has been denied.", True), True),
    (Call("Bash", {}, "Permission to use Bash has been denied.", False), False),  # not an error
    (Call("Bash", {}, "Error: Permission to use Bash has been denied.", True), False),  # not at the start
    (Call("Bash", {}, "Permission to use Bash was granted.", True), False),
    (Call("Bash", {}, "cat: x.md: Permission denied", True), False),
    (Call("Bash", {}, "", True), False), (Call("Bash", {}, None), False),
])
def test_a_denial(call, is_denied):
    assert received.denied(call) is is_denied


@pytest.mark.parametrize("text, is_pointer", [
    ("<persisted-output>\nOutput too large (58KB).", True), ("Output too large", True),
    ("File content (31000 tokens) exceeds maximum allowed tokens (25000).", True),
    ("The result has been saved to /x/y.txt", True), ("output too large", False), (FILE, False), ("", False),
    (None, False),
])
def test_a_pointer(text, is_pointer):
    assert received.pointer(Call("Bash", {}, text)) is is_pointer
    assert received.pointer(Call("Bash", {}, text, True)) is is_pointer  # `Read` reports it as an error


# ---------------------------------------------------------------- a session

def test_the_whole_file_through_read():
    text = numbered(FILE)
    counted = 40 + (4 + 5 + 4) + 3 + 14  # the lines, the three headings, the three stars, a number per line
    assert measure(FILE, ITEM, [Call("Read", {"file_path": "/w/qasper/x.md"}, text)]) == {
        "calls": [["Read", "builtin", "full", False, False, False, len(text), counted, True, 1.0]],
        "first": {"index": 0, "tool": "Read", "kind": "builtin", "share": 1.0, "judgement": HIT},
        "end": {"share": 1.0, "whole": True, "judgement": HIT, "reads": 1},
        "plugin_calls": 0, "plugin_reads": 0, "tool_search": 0, "skill_plugin": 0, "denied": 0, "pointers": 0,
        "subagent_calls": 0, "side_calls": 0}


def test_evidence_over_two_lines_is_judged_without_the_numbers_of_read():
    both, _ = datasets.prepare(Question("q", "d", "?", [[A + "\n" + B]], []), datasets.canon(FILE))
    for text in (numbered(FILE), numbered(FILE, mark="\u2192", width=6)):
        for name, judged in (("Read", HIT), ("Bash", MISS)):  # `cat -n` is judged as it stands
            m = measure(FILE, both, [Call(name, {}, text)])
            assert m["first"]["judgement"] == m["end"]["judgement"] == judged and m["end"]["share"] == 1.0


def test_a_line_that_was_cut_is_not_received():
    cut = "\n".join(line[:20] for line in FILE.split("\n"))
    m = measure(FILE, ITEM, [Call("Bash", {"command": "cut -c1-20 x.md"}, cut)])
    assert m["calls"][0][2:6] == ["cut", False, False, False]
    assert m["calls"][0][8:] == [False, (6 + 3) / 40]  # only the two short lines came whole, and neither is a read
    assert m["first"] is None and m["end"] == {"share": (6 + 3) / 40, "whole": False, "judgement": MISS, "reads": 0}


def test_headings_alone_are_no_read():
    m = measure(FILE, ITEM, [Call("Bash", {"command": "grep -n '^#' x.md"}, "1:# The Old Mill\n6:## What it did")])
    assert m["calls"] == [["Bash", "builtin", "grep", False, False, False, 33, 6 + 7, False, 0.0]]
    assert m["first"] is None and m["end"] == {"share": 0.0, "whole": False, "judgement": MISS, "reads": 0}


def test_the_output_of_a_search_tool():
    out = "3:" + A + "\n--\n11:" + D
    m = measure(FILE, ITEM, [Call("Bash", {"command": "grep -n -e mill -e ten x.md"}, out)])
    assert m["calls"][0][2] == "grep" and m["calls"][0][8:] == [True, (10 + 9) / 40]
    assert m["first"]["judgement"] == HIT  # the second annotator's two passages
    only = measure(FILE, ITEM, [Call("Bash", {"command": "grep -h mill x.md"}, A)])
    assert only["first"] == {"index": 0, "tool": "Bash", "kind": "builtin", "share": 0.25, "judgement": HALF}


@pytest.mark.parametrize("line, words, read", [
    ("One two and six and ten men ran.", 8, True), ("One two and six and ten men.", 7, False),
    ("One two, and six: and ten (men).", 7, False), ("One-two and six and ten men ran", 8, True),
])
def test_a_read_holds_a_line_of_eight_words(line, words, read):
    text = "# T\n\n" + line + "\n"
    assert received.lines_of(text)[0].words == words
    m = measure(text, None, [Call("Bash", {"command": "cat x"}, text)])
    assert m["calls"][0][8:] == [read, 1.0] and m["end"]["reads"] == int(read) and (m["first"] is not None) == read


def test_two_results_that_overlap_count_each_line_once():
    m = measure(FILE, ITEM, [Call("Read", {"limit": 5}, numbered("\n".join([A, B]))),
                             Call("Read", {"offset": 4, "limit": 5}, numbered("\n".join([B, C]), 4))])
    assert [r[2] for r in m["calls"]] == ["part", "part"]
    assert [r[9] for r in m["calls"]] == [(10 + 6) / 40, (6 + 12) / 40]
    assert m["first"]["share"] == 16 / 40 and m["first"]["judgement"] == HALF
    assert m["end"] == {"share": (10 + 6 + 12) / 40, "whole": False, "judgement": HIT, "reads": 2}


def test_evidence_in_two_results_counts_by_the_end():
    m = measure(FILE, ITEM, [Call(SEARCH, {}, A), Call("Read", {}, numbered(D))])
    assert m["first"]["judgement"] == HALF and m["end"]["judgement"] == HIT


def test_evidence_by_the_end_is_that_of_the_reads():
    """A result that is no read holds no evidence, though its lines count for the share of the file."""
    short, _ = datasets.prepare(Question("q", "d", "?", [[B]], []), datasets.canon(FILE))
    m = measure(FILE, short, [Call("Bash", {"command": "grep cats x.md"}, B)])
    assert m["first"] is None and m["end"] == {"share": 6 / 40, "whole": False, "judgement": MISS, "reads": 0}
    m = measure(FILE, short, [Call("Bash", {"command": "grep cats x.md"}, B), Call("Read", {}, numbered(A))])
    assert m["end"] == {"share": 16 / 40, "whole": False, "judgement": MISS, "reads": 1}
    m = measure(FILE, short, [Call("Read", {}, numbered(A)), Call("Read", {}, numbered(A + "\n" + B))])
    assert m["first"]["judgement"] == MISS and m["end"]["judgement"]["hit"] is True


def test_only_the_plugins_own_skill_is_counted():
    def uses(*names):
        return measure(FILE, ITEM, [Call("Skill", {"skill": n}, "ok") for n in names])["skill_plugin"]
    assert [uses("other"), uses("excerpt"), uses("other", "pdf", received.PLUGIN_SKILL)] == [0, 1, 1]
    assert uses("excerpt", "excerpt", "other") == 2


def test_a_line_that_two_results_hold_in_two_halves_is_not_received():
    m = measure(FILE, ITEM, [Call("Bash", {}, "The mill on the hill"), Call("Bash", {}, "was shut in May.")])
    assert m["end"]["share"] == 0.0
    assert [r[9] for r in m["calls"]] == [0.0, 0.0]


def test_a_pointer_to_a_saved_file():
    text = "<persisted-output>\nOutput too large (58KB). Full output saved to: /x/y.txt\n</persisted-output>"
    m = measure(FILE, ITEM, [Call(SEARCH, {"path": "x.md"}, text)])
    assert m["calls"][0][3:6] == [False, False, True] and m["calls"][0][8:] == [False, 0.0]
    assert (m["pointers"], m["plugin_calls"], m["plugin_reads"], m["end"]["reads"]) == (1, 1, 0, 0)
    preview = measure(FILE, ITEM, [Call(SEARCH, {}, text + "\nPreview:\n" + A)])  # a preview can hold a line
    assert preview["calls"][0][5] is True and preview["calls"][0][8:] == [True, 0.25]
    assert preview["pointers"] == preview["plugin_reads"] == 1


def test_a_denied_call():
    m = measure(FILE, ITEM, [Call("Write", {"content": A}, "Permission to use Write has been denied.", True),
                             Call("Bash", {"command": "cat x.md"}, FILE)])
    assert m["calls"][0] == ["Write", "builtin", None, True, True, False, 40, 12, False, 0.0]
    assert m["denied"] == 1 and m["first"]["index"] == 1 and m["end"]["reads"] == 1


def test_the_text_of_an_error_is_not_received():
    m = measure(FILE, ITEM, [Call("Bash", {"command": "cat x.md nowhere"}, FILE + "\ncat: nowhere", True)])
    assert m["calls"][0][3:6] == [True, False, False] and m["calls"][0][8:] == [False, 1.0]
    assert m["first"] is None and m["end"] == {"share": 0.0, "whole": False, "judgement": MISS, "reads": 0}


def test_a_call_without_a_result():
    m = measure(FILE, ITEM, [Call(SEARCH, {"path": "x.md"}, None)])
    assert m["calls"] == [["excerpt_search", "plugin", None, None, False, False, None, None, False, None]]
    assert m["plugin_calls"] == 1 and m["plugin_reads"] == 0 and m["end"]["share"] == 0.0


def test_a_session_without_a_call():
    assert measure(FILE, ITEM, []) == {
        "calls": [], "first": None, "end": {"share": 0.0, "whole": False, "judgement": MISS, "reads": 0},
        "plugin_calls": 0, "plugin_reads": 0, "tool_search": 0, "skill_plugin": 0, "denied": 0, "pointers": 0,
        "subagent_calls": 0, "side_calls": 0}


@pytest.mark.parametrize("markdown", ["", "# Only\n\n## Headings\n", "\n***\n"])
def test_a_file_without_lines(markdown):
    m = measure(markdown, None, [Call("Read", {}, numbered(markdown))])
    assert m["calls"][0][8:] == [False, None] and m["first"] is None
    assert m["end"] == {"share": None, "whole": False, "judgement": None, "reads": 0}


def test_a_question_without_evidence_has_no_judgement():
    m = measure(FILE, None, [Call("Read", {}, numbered(FILE))])
    assert m["first"]["judgement"] is None and m["end"]["judgement"] is None
    assert m["first"]["share"] == m["end"]["share"] == 1.0


@pytest.mark.parametrize("missing, whole", [(0, True), (1, True), (2, False)])
def test_whole_is_a_share_of_99_in_100(missing, whole):
    text = " ".join(["so"] * (100 - missing)) + ("\n" + " ".join(["it"] * missing) if missing else "")
    m = measure(text, None, [Call("Read", {}, numbered(text.split("\n")[0]))])
    assert m["end"]["share"] == (100 - missing) / 100 and m["end"]["whole"] is whole


def test_the_counts_and_the_first_read_of_a_plugin_session():
    names = "mcp__plugin_excerpt_excerpt__excerpt_search, mcp__plugin_excerpt_excerpt__excerpt_read"
    m = measure(FILE, ITEM, [
        Call("Skill", {"skill": "excerpt:excerpt"}, "Launching skill: excerpt:excerpt"),
        Call("ToolSearch", {"query": "excerpt"}, names),
        Call("ToolSearch", {"query": "web"}, "nothing"),
        Call(INDEX, {"path": "x.md"}, "s1|section|the old mill|1.0|corn"),
        Call(SEARCH, {"path": "x.md", "query": "corn"}, "## What it did\n\n" + C + "\n" + D),
        Call("Read", {"file_path": "x.md"}, numbered(FILE)),
        Call("Skill", {"skill": "other"}, "Launching skill: other")])
    assert [r[:3] for r in m["calls"]] == [
        ["Skill", "builtin", "plugin"], ["ToolSearch", "builtin", "plugin"], ["ToolSearch", "builtin", "other"],
        ["excerpt_index", "plugin", None], ["excerpt_search", "plugin", None], ["Read", "builtin", "full"],
        ["Skill", "builtin", "other"]]
    assert [r[8] for r in m["calls"]] == [False, False, False, False, True, True, False]
    assert m["first"] == {"index": 4, "tool": "excerpt_search", "kind": "plugin", "share": (12 + 9) / 40,
                          "judgement": HIT}
    assert m["end"] == {"share": 1.0, "whole": True, "judgement": HIT, "reads": 2}
    assert {k: m[k] for k in ("plugin_calls", "plugin_reads", "tool_search", "skill_plugin", "denied", "pointers")} \
        == {"plugin_calls": 2, "plugin_reads": 1, "tool_search": 2, "skill_plugin": 1, "denied": 0, "pointers": 0}


def test_calls_of_a_subagent():
    calls = [Call("Task", {"prompt": "read x.md"}, A, listed=True), Call("Agent", {}, "x", listed=True),
             Call("Agent", {}, "No such tool", True, listed=False),
             Call("Task", {}, "No such tool", True, listed=False),
             Call("TaskStop", {}, "x", listed=True)]
    m = measure(FILE, ITEM, calls, side_calls=3)
    assert (m["subagent_calls"], m["side_calls"]) == (2, 3)  # only a tool that the session lists can start one
    assert m["first"] == {"index": 0, "tool": "Task", "kind": "builtin", "share": 0.25, "judgement": HALF}


def test_the_studys_own_texts():
    # the texts of the study's tool server, measured like any other tool's
    doc, question = library_doc(2), library_question(2)
    item, _ = datasets.prepare(question, datasets.canon(doc.markdown))
    path = "synthetic/lib-2.md"

    def texts(arm):
        ws = Workspace(arm, path, Prepared(doc))
        return [Call(READ_FILE, {"path": path}, ws.call("read_file", {"path": path, "query": question.query}).text),
                Call(READ_MORE, {"path": path}, ws.call("read_more", {"path": path}).text)]
    whole = measure(doc.markdown, item, texts("whole"))
    assert whole["first"] == {"index": 0, "tool": READ_FILE, "kind": "study", "share": 1.0, "judgement": HIT}
    nodes = measure(doc.markdown, item, texts("nodes"))
    assert nodes["first"]["kind"] == "study" and 0.3 < nodes["first"]["share"] < 0.8
    assert nodes["first"]["judgement"] == HIT and nodes["end"] == dict(whole["end"], reads=2)


# ---------------------------------------------------------------- from the parser's record

def test_calls_and_results_are_joined_by_their_ids():
    p = stream.Parser(MODEL, expected=stream.Expected())
    lines = [init(),
             assistant("m1", [tool_use("t1", path="x.md"), tool_use("t2", READ_MORE), tool_use("t3")], usage()),
             tool_result("t2", "second"), tool_result("t1", "first", True), tool_result("t1", "again"),
             tool_result("t9", "of no call"), tool_result(None, "of nobody"),
             assistant("m2", [tool_use(None)], usage())]
    assert [p.feed(x) for x in lines] == [None] * len(lines)
    assert received.calls_of(p.finish()) == [
        Call(READ_FILE, {"path": "x.md"}, "first", True, True), Call(READ_MORE, {}, "second", False, True),
        Call(READ_FILE, {}, None, False, True), Call(READ_FILE, {}, None, False, True)]


def test_a_call_has_the_name_of_the_listed_tool():
    tools = ["Bash", "Read", "Task"]
    want = stream.Expected(tools=tuple(tools), own_tools=("Read", "Bash"), servers=(), own_server=None, plugins=(),
                           from_lists=True, flag_other_calls=False, stop_unlisted=False)
    p = stream.Parser(MODEL, expected=want)
    names = ["Agent", "Task", "Read", "Grep", "mcp__github__search", ""]
    lines = [init(tools=tools, mcp_servers=[]),
             assistant("m1", [tool_use(f"t{i}", name) for i, name in enumerate(names)], usage()),
             tool_result("t0", A), tool_result("t3", "No such tool", True)]
    assert [p.feed(x) for x in lines] == [None] * len(lines)
    assert received.calls_of(p.finish()) == [
        Call("Task", {}, A, False, True), Call("Task", {}, None, False, True), Call("Read", {}, None, False, True),
        Call("Grep", {}, "No such tool", True, False), Call("mcp__github__search", {}, None, False, False),
        Call("", {}, None, False, False)]
    assert received.calls_of(p.finish())[0].name == p.finish().calls[0]["tools"][0]


def test_a_full_stream_is_measured():
    p = stream.Parser(MODEL)
    for x in full_stream():
        p.feed(x)
    calls = received.calls_of(p.finish())
    assert calls == [Call(READ_FILE, {"path": "qasper/x.md", "query": "why"}, "part one\npart two", False, True)]
    m = measure("part one\n\npart three", None, calls)
    assert m["calls"] == [[READ_FILE, "study", None, False, False, False, 17, 4, False, 2 / 5]]


# ---------------------------------------------------------------- what leaves the module

def test_no_text_of_the_session_leaves():
    secret = "Zanzibar"
    doc = Doc("d", "t", f"# {secret} heading\n\n{secret} was the first word of this rather long line of text.\n")
    texts = [Call("Bash", {"command": f"{secret} /home/{secret}/x.md"}, doc.markdown),
             Call("Read", {"file_path": f"/w/{secret}.md", "pages": secret}, numbered(doc.markdown)),
             Call("Skill", {"skill": secret}, f"Launching skill: {secret}"),
             Call("ToolSearch", {"query": f"excerpt {secret}"}, secret),
             Call(SEARCH, {"path": f"{secret}.md", "query": secret}, doc.markdown),
             Call(f"{secret} {secret}", {secret: secret}, secret, True),
             Call("Bash", {"command": f"cat {secret}"}, f"Permission to use Bash has been denied: {secret}", True),
             Call("Bash", {"command": f"cat {secret}"}, f"<persisted-output>{secret}")]
    item, _ = datasets.prepare(Question("q", "d", secret, [[doc.markdown.split("\n")[2]]], []),
                               datasets.canon(doc.markdown))
    block = measure(doc.markdown, item, texts)
    assert secret.lower() not in json.dumps(block).lower()
    assert block["first"]["judgement"]["hit"] is True and block["denied"] == block["pointers"] == 1
    assert [r[0] for r in block["calls"]] == ["Bash", "Read", "Skill", "ToolSearch", "excerpt_search", "[withheld]",
                                              "Bash", "Bash"]


def test_the_block_can_be_written_as_a_record():
    block = measure(FILE, ITEM, [Call(SEARCH, {}, A), Call("Bash", {"command": "cat x"}, None), Call(None, None, "")])
    assert stream.redact(block) == block  # no key or value that the journal would withhold
    assert json.loads(json.dumps(block, allow_nan=False)) == block
