"""What leaves a run of protocol cc-2: `cc export`, `cc status`, the refusals of the commands that know cc-1 only, the
options of `cc init-config`, and that no text of a file, a question, an input, a result or an answer gets out."""
from __future__ import annotations

import hashlib
import json
import os
import re

import pytest

from test_cc_support import MODEL, library_plan, library_split, make_config, quiet, records, sessions, stops, tree
from test_cc_support_2 import (ALL, ANSWER, FILE_ARMS, P, QUICK, READ, block, config_2, doc_path, lists_file, plan_2,
                               run_2, warmups)

from excerptbench.cc import cli, forecast, journal, report, runner
from excerptbench.cc import plan as plans
from excerptbench.cc.spec import Config
from excerptbench.datasets import Doc, Question, Split

FIELDS_1 = ["n", "agent", "qid", "arm", "stratum", "status", "flags", "calls", "identity", "tools", "first_read",
            "fallback", "tool_tokens", "f1_final", "f1_full", "has_final", "num_turns", "total_cost_usd", "usd",
            "wall_s", "units", "side", "whole_by_end", "reads", "manifest_sha256"]
FIELDS_2 = ["protocol", "received", "denials", "init", "version", "lists_sha256", "plugin_sha256", "plan_sha256",
            "cycles", "answer_cycle", "side_same", "side_prompt", "side_prompts", "spawned", "side_usd",
            "models", "log_end_hit"]
SIDE = "claude-haiku-5-5-20261001"
AGENT = {"use": "Agent", "input": {"prompt": "look"}, "result": "nothing", "side": SIDE}
DENIED = {"use": "Write", "input": {"file_path": "$CWD/notes.md", "content": "x"}}


def call(capsys, *argv):
    """(exit code, stdout, stderr) of one command."""
    code = cli.main([str(a) for a in argv])
    out, err = capsys.readouterr()
    return code, out, err


@pytest.fixture(scope="module")
def five(tmp_path_factory):
    """A finished run of the five arms, in which the arm builtin also starts a subagent and asks to write: (its folder,
    the run directory, its export by arm, its records by arm)."""
    tmp_path = tmp_path_factory.mktemp("five")
    code, run_dir = run_2(tmp_path, {"weekly": 0.25, "sessions": {
        f"builtin {doc_path()}": {"weekly": 0.25, "steps": [AGENT, READ, DENIED, ANSWER]}}})
    assert code == 0
    rows = {row["arm"]: row for row in map(json.loads, report.export_lines(run_dir))}
    return tmp_path, run_dir, rows, {r["key"]["arm"]: r for r in sessions(run_dir)}


# ---------------------------------------------------------------- export

def test_the_fields_of_an_export_line(five):
    _, run_dir, rows, _ = five
    plan = plan_2(library_split(1))
    assert [json.loads(x)["n"] for x in report.export_lines(run_dir)] == list(range(5))  # the warm-ups are not there
    assert [row["arm"] for row in rows.values()] == [s["arm"] for s in plan["sessions"]]
    for row in rows.values():
        assert list(row) == FIELDS_1 + FIELDS_2
        assert [row[k] for k in ("protocol", "agent", "manifest_sha256", "status")] == ["cc-2", "stand-in", None, "ok"]


def test_the_fields_of_cc_1_are_null_where_an_arm_has_no_such_thing(five):
    for arm, row in five[2].items():
        null = [k for k in FIELDS_1 if row[k] is None and k != "manifest_sha256"]
        assert null == (["tools", "first_read", "fallback", "tool_tokens", "whole_by_end", "reads"]
                        if arm in FILE_ARMS else [])


def test_the_new_fields_say_what_the_record_says(five):
    tmp_path, run_dir, rows, recs = five
    lists_sha = hashlib.sha256((tmp_path / "lists.json").read_bytes()).hexdigest()
    for arm, row in rows.items():
        r = recs[arm]
        assert row["denials"] == r["denials"] == (1 if arm == "builtin" else 0)
        assert row["lists_sha256"] == lists_sha and row["version"] == "2.1.326"
        assert row["plugin_sha256"] == config_2(tmp_path).plugin_sha256
        assert (row["cycles"], row["answer_cycle"], row["side_same"]) == (1, 1, int(arm == "builtin"))
        assert (row["side_prompt"] is not None) == (arm == "builtin")
        assert row["side_prompts"] == ([[SIDE, row["side_prompt"]]] if arm == "builtin" else [])
        assert row["spawned"] == (0 if arm in FILE_ARMS else None)  # the helper here is one of an older shape
        assert (row["log_end_hit"] is None) == (arm in FILE_ARMS)
        assert row["plan_sha256"] == plans.plan_hash(plan_2(library_split(1)))
        assert list(row["received"]) == list(r["received"])
        for k, value in r["received"].items():  # shares to six digits, everything else as it is
            if k == "end":
                assert row["received"][k] == dict(value, share=round(value["share"], 6), judgement=dict(
                    value["judgement"], coverage=round(value["judgement"]["coverage"], 6)))
            elif k == "calls":
                assert row["received"][k] == [c[:-1] + [None if c[-1] is None else round(c[-1], 6)] for c in value]
            elif k != "first":
                assert row["received"][k] == value
        assert row["received"]["first"]["share"] == round(r["received"]["first"]["share"], 6)


def names_hash(names):
    """Worked out here again: the SHA-256 of the sorted names as JSON with sorted keys and without spaces."""
    text = json.dumps({k: sorted(names[k]) for k in ("tools", "plugins", "servers")}, sort_keys=True,
                      separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_what_a_session_showed_is_the_hash_of_its_names(five, tmp_path):
    for arm, row in five[2].items():
        assert row["init"] == names_hash(block(arm))  # exactly what the lists say
    scenario = {"sessions": {f"builtin {doc_path()}": {"missing_tools": ["Monitor"]}}}
    code, run_dir = run_2(tmp_path, scenario, ["builtin"])
    assert code == 3 and stops(run_dir)[-1]["reason"] == "stop:init_missing"  # a tool less is a stop
    (r,) = sessions(run_dir)
    row = report.export_record_2(r, None, {})
    fewer = [t for t in block("builtin")["tools"] if t != "Monitor"]
    assert row["init"] == names_hash(block("builtin", tools=fewer)) != five[2]["builtin"]["init"]


def test_the_longest_prompts_of_the_helpers_calls():
    def side(model, *tokens):
        return dict(zip(("input", "write", "read"), tokens), model=model)
    small, large = "claude-haiku-5-5", "claude-sonnet-5-5"
    r = {"key": {"qid": "q", "arm": "builtin"}, "status": "ok", "side": [
        side(large, 30, 5, 5), side(small, 100, 0, 200), side(small, 1, 2, 697), side(small, 200, 0, 0),
        side(None, 90, 0, 0)]}
    row = report.export_record_2(r, "claude", {})
    assert row["side_prompts"] == [[None, 90], [small, 700], [large, 40]] and row["side_prompt"] == 700
    row = report.export_record_2(dict(r, side=[]), "claude", {})
    assert row["side_prompts"] == [] and row["side_prompt"] is None


def test_side_calls_and_the_models_of_the_result_line(five):
    _, _, rows, recs = five
    price = recs["builtin"]["price"]
    assert rows["builtin"]["side_usd"] == [[SIDE, price["side"][0]["usd"]]] and price["side"][0]["usd"] > 0
    assert rows["builtin"]["side"] == 1 and rows["builtin"]["usd"] == round(price["usd"], 8)
    usage = recs["builtin"]["result"]["model_usage"]
    assert [m[0] for m in rows["builtin"]["models"]] == [MODEL] == list(usage)  # the dated id is the same model
    assert rows["builtin"]["flags"] == ["model_suffix"]
    for name, given, w5, w1, read, out, usd in rows["builtin"]["models"]:
        assert (given, w5, w1, read, out, usd) == tuple(usage[name].get(k, 0) for k in (
            "inputTokens", "cacheCreationEphemeral5mInputTokens", "cacheCreationEphemeral1hInputTokens",
            "cacheReadInputTokens", "outputTokens", "costUSD"))
    for arm in set(ALL) - {"builtin"}:
        assert rows[arm]["side_usd"] == [] and [m[0] for m in rows[arm]["models"]] == [MODEL]


def test_a_session_without_a_result_line(tmp_path):
    code, run_dir = run_2(tmp_path, names=["builtin"],
                          config=config_2(tmp_path, {"sessions": {f"builtin {doc_path()}": {"crash_after": 1}}},
                                          retries=0))
    (row,) = map(json.loads, report.export_lines(run_dir))
    assert code == 0 and (row["status"], row["denials"], row["models"], row["side_usd"]) == ("error", None, None, [])
    assert (row["received"]["calls"], row["received"]["first"], row["received"]["end"]["reads"]) == ([], None, 0)
    config = config_2(tmp_path, {"sessions": {f"plugin {doc_path()}": {"crash_after": 0, "lines": []}}}, retries=0)
    (tmp_path / "again").mkdir()
    code = runner.run(config, plan_2(library_split(1), ["plugin"]), library_split(1), tmp_path / "again" / "run",
                      log=quiet, lists=lists_file(tmp_path), _timing=QUICK, stop_at=0.9, stop_at_usd=9.0)
    (row,) = map(json.loads, report.export_lines(tmp_path / "again" / "run"))
    assert code == 0 and (row["status"], row["init"]) == ("error", None)  # not even an init line


def test_an_acknowledged_restart_exports_the_plan_and_the_lists_of_its_own_start(tmp_path):
    code, run_dir = run_2(tmp_path, {}, ["builtin"], questions=2, limit=1)
    assert code == 0 == run_2(tmp_path, {}, ["builtin"], questions=2)[0]
    rows = [json.loads(x) for x in report.export_lines(run_dir)]
    assert [r["n"] for r in rows] == [0, 1] and len({(r["plan_sha256"], r["lists_sha256"]) for r in rows}) == 1


# ---------------------------------------------------------------- status

def test_the_status_counts_the_warm_ups(five):
    _, run_dir, _, recs = five
    st = report.status(run_dir)
    spent = warmups(run_dir) + list(recs.values())
    assert (st["planned"], st["final"], st["complete"], st["attempts"], st["warmups"]) == (5, 5, True, {"ok": 5},
                                                                                         {"ok": 3})
    assert st["by_status"] == {"ok": {arm: 1 for arm in recs}}
    assert st["tokens"] == {k: sum(c[k] for r in spent for c in r["calls"])
                            for k in ("input", "write_5m", "write_1h", "read", "output")}
    assert st["price"]["usd"] == journal.spend(records(run_dir)) == pytest.approx(sum(r["price"]["usd"] for r in spent))
    assert st["price"]["attempts_without_price"] == 0 and st["weekly_utilization"] == 0.25
    assert st["last_stop"]["reason"] == "done" and st["needs_ack"] is None


def test_the_status_after_a_stop_in_a_warm_up(tmp_path):
    code, run_dir = run_2(tmp_path, {"overage": True, "weekly": 0.5}, ["builtin"])
    st = report.status(run_dir)
    assert code == 3 and (st["final"], st["complete"], st["attempts"], st["warmups"]) == (0, False, {}, {"guard": 1})
    assert st["needs_ack"] == "stop:overage" and st["last_rate_limit"]["isUsingOverage"] is True


def test_a_run_of_cc_1_has_no_word_of_warm_ups(tmp_path):
    split = library_split(6)
    assert runner.run(make_config(tmp_path, {}), library_plan(split, 1), split, tmp_path / "run", log=quiet) == 0
    assert "warmups" not in report.status(tmp_path / "run")
    assert list(json.loads(report.export_lines(tmp_path / "run")[0])) == FIELDS_1


# ---------------------------------------------------------------- the commands that know cc-1 only

def test_calibrate_refuses_a_run_of_cc_2(five, capsys):
    for more in ([], ["--allow-stand-in"]):
        code, out, err = call(capsys, "calibrate", "--run-dir", five[1], *more)
        assert (code, out) == (2, "") and err == (
            "excerptbench cc calibrate: error: this run is of protocol cc-2; calibrate summarises runs of protocol "
            "cc-1 only\n")


def test_the_readers_of_exports_refuse_one_of_cc_2(five, tmp_path):
    path = tmp_path / "two.jsonl"
    path.write_text("".join(line + "\n" for line in report.export_lines(five[1])), encoding="utf-8")
    for allow in (False, True):
        with pytest.raises(forecast.ExportError) as e:
            forecast.read_exports([path], allow)
        assert str(e.value) == (f"{path}: line 1: a session of protocol cc-2; this command reads exports of protocol "
                                "cc-1 only")


# ---------------------------------------------------------------- nothing that a session read or wrote gets out

FILE_WORDS = ("quokka", "wombat", "numbat", "bilby", "dunnart", "potoroo")
OTHER_WORDS = {"question": "axolotl", "answer": "salamander", "command": "gecko", "query": "iguana", "skill": "newt",
               "prompt": "chameleon", "result": "tuatara", "write": "caiman", "search": "monitor-lizard"}


def zoo():
    """A split of one document and one question whose words are nowhere else."""
    lines = [" ".join(FILE_WORDS[i:] + FILE_WORDS[:i]) + f" sleeps in burrow {i} and eats {9000 + i} ants" for i in
             range(6)]
    doc = Doc("doc-1", "The Quokka", "# The Quokka\n\n" + "\n\n".join(
        f"## {FILE_WORDS[i].title()}\n\n{line}" for i, line in enumerate(lines)) + "\n")
    answers = [{"answer": {"unanswerable": False, "extractive_spans": ["9002 ants"], "free_form_answer": "",
                           "yes_no": None, "evidence": [lines[2]]}}]
    question = Question("q-1", "doc-1", "What does the axolotl of the numbat eat?", [[lines[2]]], answers)
    return Split("synthetic", "train", {"doc-1": doc}, [question])


def every_kind_of_call():
    """Steps that carry the words into every place that a stream has for them."""
    def use(name, more=None, **given):
        return dict({"use": name, "input": given}, **(more or {}))

    return [use("Read", file_path="$CWD/$PATH", offset=3), use("Bash", command="grep gecko $CWD/$PATH"),
            use("Bash", command="gecko --quokka"), use("ToolSearch", query="iguana excerpt"),
            use(P + "excerpt_search", path="$PATH", query="iguana $QUESTION"),
            use(P + "excerpt_read", path="wombat/../../escape.md"), use("Skill", skill="newt:quokka"),
            use("Agent", {"result": "tuatara said so", "side": MODEL}, prompt="ask the chameleon"),
            use("Write", file_path="$CWD/caiman.md", content="caiman"),
            use("Read", {"pointer": True}, file_path="$CWD/$PATH"),
            use("Read", file_path="/etc/tuatara"), use("no such tool of quokka", why="newt"),
            {"answer": "The salamander of the numbat.\nFinal answer: 9002 ants of the salamander"}]


def test_no_text_of_a_session_reaches_a_record_an_export_or_the_console(tmp_path):
    split, lines = zoo(), []
    config = config_2(tmp_path, {"steps": every_kind_of_call()})
    code, run_dir = run_2(tmp_path, names=FILE_ARMS, split=split, config=config, log=lines.append)
    assert code == 0 and [r["status"] for r in sessions(run_dir)] == ["ok"] * 3
    exported = report.export_lines(run_dir)
    inside = {r["key"]["arm"]: r["received"] for r in sessions(run_dir)}
    assert inside["builtin"]["end"]["whole"] and inside["plugin"]["plugin_reads"] == 1  # the texts were there
    assert [c[0] for c in inside["builtin"]["calls"]][-1] == "[unlisted]"
    kept = [json.dumps(r) for r in records(run_dir) if r["type"] != "run_start"]
    for text in kept + exported + lines + [json.dumps(report.status(run_dir))]:
        low = text.lower()
        assert not [w for w in FILE_WORDS + tuple(OTHER_WORDS.values()) if w in low]
        assert not re.search(r"\b900[0-9] ants\b|burrow|escape", low) and str(tmp_path) not in text
    for row in map(json.loads, exported):
        assert "/" not in json.dumps({k: row[k] for k in FIELDS_2})
    raw = "".join(p.read_text(encoding="utf-8") for p in run_dir.glob("sessions/*/stream.jsonl"))
    assert "quokka" in raw and "salamander" in raw  # the raw files keep the stream, as in cc-1


def test_the_words_of_the_records_are_a_closed_vocabulary(five):
    """Every text in the new fields is a listed tool, a word of `received`'s vocabulary, a hash or a model."""
    allowed = {"mcp__docstore__read_file", "excerpt_search", "Read", "Write", "ToolSearch", "Task", "study", "plugin",
               "builtin", "full", "part", "other", "cc-2", "2.1.326", MODEL, SIDE}

    def texts(value):
        if isinstance(value, dict):
            return [t for v in value.values() for t in texts(v)]
        if isinstance(value, list):
            return [t for v in value for t in texts(v)]
        return [value] if isinstance(value, str) else []

    for row in five[2].values():
        for text in texts({k: row[k] for k in FIELDS_2}):
            assert text in allowed or re.fullmatch(r"[0-9a-f]{64}", text)


# ---------------------------------------------------------------- init-config

def init_config(folder, *more):
    executable = folder / "claude"
    executable.write_text("", encoding="utf-8")
    return ["init-config", "--claude", executable, "--session-cwd", folder / "cwd", "--model", "haiku", *more]


def test_init_config_sets_the_fields_of_cc_2(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    out_file, digest = tmp_path / "cc.json", "ab" * 32
    code, out, err = call(capsys, *init_config(tmp_path, "--files-cwd", "files", "--plugin-dir", "checkout/excerpt",
                                               "--plugin-sha256", digest, "--max-turns-files", 20, "--out", out_file))
    assert (code, err) == (0, "") and out.startswith(f"{out_file}: model {MODEL}")
    config = Config.from_json(out_file.read_text(encoding="utf-8"))
    here = os.path.realpath(tmp_path)
    assert (os.path.realpath(config.files_cwd), os.path.realpath(config.plugin_dir)) == \
        (f"{here}/files", f"{here}/checkout/excerpt") and os.path.isabs(config.files_cwd)
    assert (config.plugin_sha256, config.max_turns_files) == (digest, 20)


def test_init_config_without_them_writes_what_it_wrote(tmp_path, capsys):
    code, out, _ = call(capsys, *init_config(tmp_path))
    assert code == 0
    assert not {"files_cwd", "plugin_dir", "plugin_sha256", "max_turns_files"} & set(json.loads(out))


@pytest.mark.parametrize("more, words", [
    (["--files-cwd", "{}/cwd"], "files_cwd must not be session_cwd, inside it or around it"),
    (["--files-cwd", "{}/cwd/files"], "files_cwd must not be session_cwd, inside it or around it"),
    (["--plugin-sha256", "abc"], "plugin_sha256 must be a SHA-256 of 64 lower-case hexadecimal digits"),
    (["--max-turns-files", "51"], "max_turns_files must be an integer from 1 to 50"),
    (["--max-turns-files", "0"], "expected a positive integer, not '0'"),
])
def test_init_config_refuses_bad_values(tmp_path, capsys, more, words):
    argv = init_config(tmp_path, *[m.format(tmp_path) for m in more], "--out", tmp_path / "cc.json")
    before = tree(tmp_path)
    code, out, err = call(capsys, *argv)
    assert (code, out) == (2, "") and words in err and err.count("\n") == 1 and tree(tmp_path) == before
