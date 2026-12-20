"""`python -m excerptbench cc <command>` and the reports behind status, export and calibrate."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict

import pytest

from conftest import write_data, write_live_data
from test_cc_support import IDENTIFIERS, MODEL, make_config, sessions

from excerptbench import datasets, tokens
from excerptbench.readers import Prepared
from excerptbench.cc import cli, journal, report
from excerptbench.cc import plan as plans
from excerptbench.cc.spec import TOLERATED_PLUGINS, TOLERATED_TOOLS, Config

BENCH = Path(__file__).resolve().parents[1]


def config_file(tmp_path: Path, scenario=None, name="config.json", **kw) -> Path:
    path = tmp_path / name
    path.write_text(make_config(tmp_path, scenario, **kw).to_json(), encoding="utf-8")
    return path


def call(capsys, *argv):
    """(exit code, stdout, stderr) of one command."""
    code = cli.main([str(a) for a in argv])
    out, err = capsys.readouterr()
    return code, out, err


@pytest.fixture
def finished(tmp_path, capsys):
    """A finished run of two questions on the synthetic QASPER data, through the command line."""
    data = write_data(tmp_path / "data")
    cfg = config_file(tmp_path, {"sessions": {"1-nodes-a1": {"steps": [
        {"call": "read_file", "args": {"path": "$PATH", "query": "$QUESTION"}},
        {"call": "read_more", "args": {"path": "$PATH"}}, {"answer": "Final answer: yes"}]}}})
    assert call(capsys, "plan-trial", "--data", data, "--seed", 0, "--questions", 2, "--out",
                tmp_path / "plan.json")[0] == 0
    code, out, err = call(capsys, "run", "--config", cfg, "--plan", tmp_path / "plan.json", "--data", data,
                          "--run-dir", tmp_path / "run")
    assert code == 0, err
    return tmp_path / "run"


# ---------------------------------------------------------------- usage errors

@pytest.mark.parametrize("argv", [[], ["bogus"], ["check"], ["status"], ["run", "--config", "x"],
                                  ["init-config", "--claude", "/x", "--session-cwd", "/y", "--model", "gpt"],
                                  ["smoke", "--config", "c", "--run-dir", "r", "--big", "0"],
                                  ["run", "--config", "c", "--plan", "p", "--data", "d", "--run-dir", "r",
                                   "--limit", "x"]])
def test_usage_errors_are_one_line_and_exit_2(capsys, argv):
    code, out, err = call(capsys, *argv)
    assert code == 2 and out == ""
    assert err.startswith("excerptbench cc: error: ") and err.count("\n") == 1


def test_the_package_command_line_dispatches_cc(tmp_path):
    done = subprocess.run([sys.executable, "-m", "excerptbench", "cc", "status", "--run-dir", str(tmp_path / "none")],
                          capture_output=True, text=True, cwd=str(BENCH), timeout=60)
    assert done.returncode == 2
    assert done.stderr == f"excerptbench cc status: error: no journal in {tmp_path / 'none'}\n"


# ---------------------------------------------------------------- check and init-config

def test_check(tmp_path, capsys):
    code, out, err = call(capsys, "check", "--config", config_file(tmp_path, {}))
    assert code == 0, err
    shown = json.loads(out)
    assert shown["version"] == "2.1.326" and shown["auth"]["auth_method"] == "claude.ai"
    assert shown["auth"]["plan_tier"] == "max"
    assert not any(x in out + err for x in IDENTIFIERS)


@pytest.mark.parametrize("auth", [{"loggedIn": True, "authMethod": "api_key", "subscriptionType": "pro"},
                                  {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty"}])
def test_check_refuses_other_logins(tmp_path, capsys, auth):
    code, out, err = call(capsys, "check", "--config", config_file(tmp_path, {"auth": auth}))
    assert code == 3 and out == ""
    assert err.startswith("excerptbench cc check: ") and err.count("\n") == 1


def test_check_config_errors(tmp_path, capsys):
    assert call(capsys, "check", "--config", tmp_path / "missing.json")[0] == 2
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(dict(make_config(tmp_path).to_dict(), surprise=1)), encoding="utf-8")
    code, _, err = call(capsys, "check", "--config", bad)
    assert code == 2 and "unknown keys ['surprise']" in err
    rel = tmp_path / "rel.json"
    rel.write_text(json.dumps(dict(make_config(tmp_path).to_dict(), claude_cmd=["claude"])), encoding="utf-8")
    code, _, err = call(capsys, "check", "--config", rel)
    assert code == 2 and "absolute path" in err


@pytest.mark.parametrize("change, words", [
    (lambda text: b"\xff\xfe" + text.encode("utf-8"), "is not UTF-8 text"),
    (lambda text: ("[" * 100000).encode("ascii"), "nested too deeply"),
    (lambda text: (text[:-1].rstrip() + ', "max_turns": 9}').encode("utf-8"), "the key 'max_turns' occurs twice"),
    (lambda text: text.replace('"max_budget_usd": 0.25', '"max_budget_usd": NaN').encode("utf-8"),
     "NaN is not a number"),
    (lambda text: text.replace('"timeout_s": 300', '"timeout_s": 1e999').encode("utf-8"),
     "1e999 is not a finite number"),
])
def test_a_configuration_is_read_strictly(tmp_path, capsys, change, words):
    path = tmp_path / "config.json"
    text = make_config(tmp_path).to_json()
    data = change(text)
    assert data != text.encode("utf-8")
    path.write_bytes(data)
    for command in (["check", "--config", path], ["smoke", "--config", path, "--run-dir", tmp_path / "run"]):
        code, out, err = call(capsys, *command)
        assert (code, out) == (2, "") and words in err and err.count("\n") == 1, err
    assert not (tmp_path / "run").exists() and not (tmp_path / "cwd").exists()


def test_init_config(tmp_path, capsys):
    out_file = tmp_path / "configs" / "c.json"
    code, out, err = call(capsys, "init-config", "--claude", sys.executable, "--session-cwd", tmp_path / "s",
                          "--model", "sonnet", "--cache-ttl", "1h", "--isolation", "both", "--out", out_file)
    assert code == 0, err
    cfg = Config.from_json(out_file.read_text(encoding="utf-8"))
    assert (cfg.claude_cmd, cfg.model, cfg.cache_ttl, cfg.isolation, cfg.session_cwd) == \
        ((sys.executable,), "claude-sonnet-5-5", "1h", "both", str(tmp_path / "s"))
    assert call(capsys, "init-config", "--claude", sys.executable, "--session-cwd", tmp_path / "s", "--model",
                "haiku", "--out", out_file)[0] == 2  # never overwrites
    assert cfg.tolerated_tools == TOLERATED_TOOLS and cfg.tolerated_plugins == TOLERATED_PLUGINS
    assert json.loads(out_file.read_text(encoding="utf-8"))["tolerated_plugins"] == list(TOLERATED_PLUGINS)
    code, out, _ = call(capsys, "init-config", "--claude", sys.executable, "--session-cwd", "rel", "--model", "haiku")
    assert code == 0 and Config.from_json(out).session_cwd == os.path.abspath("rel")


def test_init_config_tolerates_more_tools(tmp_path, capsys):
    code, out, err = call(capsys, "init-config", "--claude", sys.executable, "--session-cwd", tmp_path / "s",
                          "--model", "haiku", "--tolerate", "ToolA", "ToolB", "--tolerate", "ToolC")
    assert code == 0, err
    assert Config.from_json(out).tolerated_tools == TOLERATED_TOOLS + ("ToolA", "ToolB", "ToolC")
    code, out, err = call(capsys, "init-config", "--claude", sys.executable, "--session-cwd", tmp_path / "s",
                          "--model", "haiku", "--tolerate", "a,b")
    assert code == 2 and out == "" and "tolerated_tools" in err


def test_init_config_budget_and_helper_models(tmp_path, capsys):
    base = ["init-config", "--claude", sys.executable, "--session-cwd", tmp_path / "s", "--model", "haiku"]
    code, out, err = call(capsys, *base)
    assert code == 0 and Config.from_json(out).max_budget_usd == 0.25 and Config.from_json(out).helper_models == ()
    code, out, err = call(capsys, *base, "--max-budget-usd", "0.5", "--helper-model", "sonnet", "fable",
                          "--helper-model", "opus")
    assert code == 0, err
    cfg = Config.from_json(out)
    assert cfg.max_budget_usd == 0.5
    assert cfg.helper_models == ("claude-sonnet-5-5", "claude-fable-5-2", "claude-opus-5-5")
    for bad, words in ((["--max-budget-usd", "0"], "max_budget_usd must be a finite number above 0"),
                       (["--max-budget-usd", "nan"], "max_budget_usd"), (["--max-budget-usd", "x"], "invalid float"),
                       (["--helper-model", "gpt"], "invalid choice")):
        code, out, err = call(capsys, *base, *bad)
        assert code == 2 and out == "" and words in err and err.count("\n") == 1


@pytest.mark.parametrize("claude", ["claude", "./claude", "/nowhere/claude"])
def test_init_config_refuses_a_command_that_is_not_an_absolute_file(tmp_path, capsys, claude):
    code, out, err = call(capsys, "init-config", "--claude", claude, "--session-cwd", tmp_path, "--model", "haiku")
    assert code == 2 and out == "" and err.count("\n") == 1


# ---------------------------------------------------------------- smoke

@pytest.mark.parametrize("arm", ["nodes", "whole"])
def test_smoke(tmp_path, capsys, arm):
    code, out, err = call(capsys, "smoke", "--config", config_file(tmp_path, {}), "--run-dir", tmp_path / "run",
                          "--arm", arm)
    assert code == 0, err
    summary = json.loads(out)
    assert summary["status"] == "ok" and summary["exit_code"] == 0 and summary["run_stop"]["reason"] == "done"
    assert summary["first_read"]["whole"] is (arm == "whole")
    assert summary["first_read"]["judgement"]["hit"] is True
    assert [t["match"] for t in summary["tool_calls"]] == [True]
    assert summary["identity"] == [True] and summary["price"]["usd"] > 0
    assert set(summary) >= {"init", "calls", "result", "flags"}
    assert "session 0 " + arm in err  # progress goes to stderr, the summary alone to stdout


def test_smoke_big(tmp_path, capsys):
    code, out, err = call(capsys, "smoke", "--config", config_file(tmp_path, {}), "--run-dir", tmp_path / "run",
                          "--big", 20000)
    assert code == 0, err
    summary = json.loads(out)
    plan = json.loads((tmp_path / "run" / "plan.json").read_text(encoding="utf-8"))
    assert 20000 <= plan["sessions"][0]["file_tokens"] < 21000
    assert len(summary["tool_calls"][0]["delivered"]) == 4 and summary["first_read"]["whole"] is False
    assert summary["calls"][1]["write"] - summary["calls"][0]["output"] == summary["tool_calls"][0]["tokens"]


def test_smoke_document():
    split = cli.smoke_split()
    doc = split.docs[cli.SMOKE_DOC_ID]
    assert doc.markdown.count("\n## ") == 6 and cli.SMOKE_EVIDENCE in doc.markdown
    assert tokens.count(doc.markdown) < 1000
    big = cli.smoke_split(5000).docs[cli.SMOKE_DOC_ID].markdown
    assert big.startswith(doc.markdown) and 5000 <= tokens.count(big) < 5400


def test_smoke_tolerates_named_tools(tmp_path, capsys):
    cfg = config_file(tmp_path, {"extra_tools": ["EndConversation", "Extra"]})
    code, out, _ = call(capsys, "smoke", "--config", cfg, "--run-dir", tmp_path / "r1")
    assert code == 3 and json.loads(out)["stop"]["reason"] == "foreign_tool"
    code, out, err = call(capsys, "smoke", "--config", cfg, "--run-dir", tmp_path / "r2", "--tolerate", "Extra")
    assert code == 0, err
    assert json.loads(out)["status"] == "ok"
    code, _, err = call(capsys, "smoke", "--config", cfg, "--run-dir", tmp_path / "r2", "--tolerate", "Extra")
    assert code == 2 and "use a new --run-dir" in err
    assert call(capsys, "smoke", "--config", cfg, "--run-dir", tmp_path / "r3", "--tolerate", "a,b")[0] == 2


def test_smoke_preflight_refusal(tmp_path, capsys):
    cfg = config_file(tmp_path, {"auth": {"loggedIn": False}})
    code, out, _ = call(capsys, "smoke", "--config", cfg, "--run-dir", tmp_path / "run")
    assert code == 3
    summary = json.loads(out)
    assert set(summary) == {"exit_code", "run_stop"} and summary["run_stop"]["reason"] == "preflight"


# ---------------------------------------------------------------- plan-trial and run

def test_plan_trial(tmp_path, capsys):
    data = write_data(tmp_path / "data")
    code, out, err = call(capsys, "plan-trial", "--data", data, "--seed", 0, "--questions", 3, "--out",
                          tmp_path / "p" / "plan.json")
    assert code == 0, err
    plan = plans.load(tmp_path / "p" / "plan.json")
    assert (plan["kind"], plan["dataset"], plan["split"], plan["model"], len(plan["sessions"])) == \
        ("trial", "qasper", "train", "claude-haiku-5-5", 6)
    assert out.count("\n") == 1 and plans.plan_hash(plan) in out
    assert call(capsys, "plan-trial", "--data", data, "--seed", 0, "--out", tmp_path / "p" / "plan.json")[0] == 2
    code, _, err = call(capsys, "plan-trial", "--data", data, "--seed", 0, "--questions", 5, "--out",
                        tmp_path / "p5.json")
    assert code == 2 and "cannot supply 5" in err
    assert call(capsys, "plan-trial", "--data", tmp_path / "nothing", "--seed", 0, "--out", tmp_path / "x.json")[0] == 2


def test_run_limit_and_resume(tmp_path, capsys):
    data = write_data(tmp_path / "data")
    cfg = config_file(tmp_path, {})
    assert call(capsys, "plan-trial", "--data", data, "--seed", 0, "--questions", 1, "--out", tmp_path / "p.json")[0] == 0
    args = ["run", "--config", cfg, "--plan", tmp_path / "p.json", "--data", data, "--run-dir", tmp_path / "run"]
    code, out, _ = call(capsys, *args, "--limit", 1)
    assert code == 0 and "stopped: limit" in out
    assert len(sessions(tmp_path / "run")) == 1
    code, out, _ = call(capsys, *args)
    assert code == 0 and "stopped: done" in out and len(sessions(tmp_path / "run")) == 2


def test_run_break_lock(tmp_path, capsys):
    data = write_data(tmp_path / "data")
    cfg = config_file(tmp_path, {})
    assert call(capsys, "plan-trial", "--data", data, "--seed", 0, "--questions", 1, "--out", tmp_path / "p.json")[0] == 0
    args = ["run", "--config", cfg, "--plan", tmp_path / "p.json", "--data", data, "--run-dir", tmp_path / "run"]
    (tmp_path / "run").mkdir()
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    (tmp_path / "run" / journal.LOCK).write_text(f"{dead.pid}\n", encoding="utf-8")
    code, _, err = call(capsys, *args)
    assert code == 2 and "stale lock" in err and "--break-lock" in err
    code, out, err = call(capsys, *args, "--break-lock")
    assert code == 0 and "removed the stale lock" in out
    (tmp_path / "run" / journal.LOCK).write_text(f"{os.getpid()}\n", encoding="utf-8")
    code, _, err = call(capsys, *args, "--break-lock")
    assert code == 2 and "stop it first" in err


@pytest.mark.parametrize("ceiling", ["0", "1.5", "-1", "x"])
def test_run_refuses_a_bad_ceiling(tmp_path, capsys, ceiling):
    code, out, err = call(capsys, "run", "--config", "c", "--plan", "p", "--data", "d", "--run-dir", tmp_path / "r",
                          "--stop-at-utilization", ceiling)
    assert code == 2 and out == "" and "above 0 and at most 1" in err and not (tmp_path / "r").exists()


@pytest.mark.parametrize("ceiling", ["0", "-1", "-0.5", "x", "", "nan", "inf"])
def test_run_refuses_a_bad_spending_ceiling(tmp_path, capsys, ceiling):
    code, out, err = call(capsys, "run", "--config", "c", "--plan", "p", "--data", "d", "--run-dir", tmp_path / "r",
                          "--stop-at-usd", ceiling)
    assert code == 2 and out == "" and "expected a number of USD above 0" in err and err.count("\n") == 1
    assert not (tmp_path / "r").exists()


def test_run_with_both_ceilings_and_its_status(tmp_path, capsys):
    data = write_data(tmp_path / "data")
    cfg = config_file(tmp_path, {"weekly": 0.25})
    code, _, err = call(capsys, "plan-trial", "--data", data, "--seed", 0, "--questions", 2, "--out",
                        tmp_path / "p.json")
    assert code == 0, err
    code, out, err = call(capsys, "run", "--config", cfg, "--plan", tmp_path / "p.json", "--data", data, "--run-dir",
                          tmp_path / "run", "--stop-at-utilization", "0.9", "--stop-at-usd", "0.000001")
    assert (code, err) == (0, "")
    records = journal.read(tmp_path / "run")[0]
    recs = sessions(tmp_path / "run")
    assert len(recs) == 1 and recs[0]["price"]["usd"] > 0.000001  # the first session is over the ceiling
    assert out.splitlines()[-1] == (f"stopped: spend (spend {recs[0]['price']['usd']:.6f} USD is at or over the "
                                    f"ceiling 0.000001 USD); sessions done 1 of 4, this run 1")
    start = [r for r in records if r["type"] == "run_start"][0]
    assert (start["stop_at_utilization"], start["stop_at_usd"]) == (0.9, 0.000001)
    code, out, _ = call(capsys, "status", "--run-dir", tmp_path / "run")
    st = json.loads(out)
    assert code == 0 and st["price"]["usd"] == journal.spend(records) == recs[0]["price"]["usd"]
    assert st["weekly_utilization"] == 0.25 and st["last_stop"]["reason"] == "spend" and st["needs_ack"] is None


def test_a_refused_run_leaves_a_stale_lock_alone(tmp_path, capsys):
    data = write_live_data(tmp_path / "data")
    study_plan_file(tmp_path / "main.json", data, n=1)
    (tmp_path / "run").mkdir()
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    (tmp_path / "run" / journal.LOCK).write_text(f"{dead.pid}\n", encoding="utf-8")
    code, out, err = call(capsys, "run", "--config", config_file(tmp_path, {}), "--plan", tmp_path / "main.json",
                          "--data", data, "--run-dir", tmp_path / "run", "--break-lock")
    assert code == 2 and "runs only with --predictions" in err and out == ""
    assert sorted(p.name for p in (tmp_path / "run").iterdir()) == [journal.LOCK]


def test_run_refuses_a_plan_for_unknown_data(tmp_path, capsys):
    data = write_data(tmp_path / "data")
    plan = {"protocol": "cc-1", "kind": "smoke", "seed": 0, "dataset": "smoke", "split": "synthetic", "model": MODEL,
            "thresholds": [], "sessions": [{"n": 0, "qid": "q", "doc_id": "d", "arm": "whole", "stratum": None,
                                            "file_tokens": 1}]}
    plans.dump(plan, tmp_path / "p.json")
    code, _, err = call(capsys, "run", "--config", config_file(tmp_path, {}), "--plan", tmp_path / "p.json",
                        "--data", data, "--run-dir", tmp_path / "run")
    assert code == 2 and "unknown dataset 'smoke'" in err


# ---------------------------------------------------------------- status, export, calibrate

def test_status(finished, capsys):
    code, out, _ = call(capsys, "status", "--run-dir", finished)
    assert code == 0
    st = json.loads(out)
    assert (st["planned"], st["final"], st["complete"]) == (4, 4, True)
    assert st["by_status"] == {"ok": {"whole": 2, "nodes": 2}} and st["attempts"] == {"ok": 4}
    recs = sessions(finished)
    assert st["tokens"]["read"] == sum(c["read"] for r in recs for c in r["calls"])
    assert st["price"]["usd"] == pytest.approx(sum(r["price"]["usd"] for r in recs))
    assert st["last_rate_limit"]["status"] == "allowed" and st["last_stop"]["reason"] == "done"
    assert st["price"]["usd"] == journal.spend(journal.read(finished)[0])  # exactly what the spending ceiling counts
    assert st["weekly_utilization"] == "none"  # the stand-in reports a five-hour window only


def test_export(finished, capsys):
    code, out, _ = call(capsys, "export", "--run-dir", finished)
    assert code == 0
    lines = out.splitlines()
    assert len(lines) == 4
    for line in lines:
        assert len(line.encode("utf-8")) < 600
        row = json.loads(line)
        assert list(row) == ["n", "agent", "qid", "arm", "stratum", "status", "flags", "calls", "identity",
                             "tools", "first_read", "fallback", "tool_tokens", "f1_final", "f1_full", "has_final",
                             "num_turns", "total_cost_usd", "usd", "wall_s", "units", "side", "whole_by_end", "reads",
                             "manifest_sha256"]
        assert row["agent"] == "stand-in" and row["has_final"] is True and row["manifest_sha256"] is None
        assert all(len(c) == 5 for c in row["calls"])
        assert set(row["first_read"]) == {"whole", "hit", "strict", "any", "coverage"}
    rows = [json.loads(x) for x in lines]
    assert [r["n"] for r in rows] == [0, 1, 2, 3]
    read_more = [r for r in rows if r["n"] == 1][0]
    assert read_more["tools"] == ["read_file", "read_more"] and read_more["fallback"] is True
    assert read_more["reads"] == 2 and read_more["whole_by_end"] is True
    assert "final" not in read_more
    for row, rec in zip(rows, sorted(sessions(finished), key=lambda r: r["n"])):
        assert row["units"] == rec["price"]["units"] and isinstance(row["units"], float)
        assert row["side"] == rec["side_calls"] == 0
        assert row["whole_by_end"] == rec["all_reads"]["whole"]
        assert row["reads"] == sum(1 for t in rec["tool_calls"] if not t["error"])


def test_export_out(finished, capsys, tmp_path):
    out_file = tmp_path / "exports" / "run.jsonl"
    code, printed, err = call(capsys, "export", "--run-dir", finished, "--out", out_file)
    assert (code, err) == (0, "")
    text = out_file.read_text(encoding="ascii")
    assert text == "".join(line + "\n" for line in report.export_lines(finished))
    digest = hashlib.sha256(text.encode("ascii")).hexdigest()
    assert printed == f"{out_file}: 4 sessions, sha256 {digest}\n"
    code, printed, err = call(capsys, "export", "--run-dir", finished, "--out", out_file)
    assert code == 2 and printed == "" and "exists" in err and out_file.read_text(encoding="ascii") == text


def test_calibrate(finished, capsys):
    code, out, err = call(capsys, "calibrate", "--run-dir", finished)
    assert code == 2 and out == "" and "--allow-stand-in" in err and str(finished) not in err
    code, out, _ = call(capsys, "calibrate", "--run-dir", finished, "--allow-stand-in")
    assert code == 0
    cal = json.loads(out)
    assert cal.pop("agent") == ["stand-in"] and set(cal) == {"arms", "all"} and set(cal["arms"]) == {"whole", "nodes"}
    every = cal["all"]
    assert every["sessions"] == 4
    assert every["cache_rule"] == {"calls": 5, "share": 1.0}
    assert every["first_call_cached"] == {"sessions": 4, "share": 1.0}
    assert every["tool_result_ratio"]["median"] == 1.0  # the stand-in writes exactly the estimate
    assert cal["arms"]["nodes"]["calls"]["max"] == 3 and cal["arms"]["whole"]["calls"]["max"] == 2


def test_reports_on_an_empty_run(tmp_path, capsys):
    for command in ("status", "export", "calibrate"):
        code, out, err = call(capsys, command, "--run-dir", tmp_path)
        assert code == 2 and out == "" and "no journal" in err


def test_tool_ratios():
    calls = [{"tools": ["mcp__docstore__read_file"], "output": 10, "write": 0},
             {"tools": ["mcp__docstore__read_file", "mcp__docstore__read_more"], "output": 20, "write": 110},
             {"tools": ["mcp__docstore__read_more"], "output": 5, "write": 400},
             {"tools": [], "output": 3, "write": 105}]
    r = {"calls": calls, "tool_calls": [{"tokens": 50}, {"tokens": 100}, {"tokens": 200}, {"tokens": 100}],
         "flags": []}
    assert report.tool_ratios(r) == [2.0, 1.0]  # (110 - 10) / 50 and (105 - 5) / 100; call 2 asked for two tools
    assert report.tool_ratios(dict(r, flags=["tool_log_mismatch"])) == []


def test_export_keeps_the_first_final_record(tmp_path):
    with journal.Journal.open(tmp_path) as jr:
        for attempt, status, final in ((1, "error", False), (2, "ok", True)):
            jr.write({"type": "session", "n": 0, "key": {"qid": "q", "arm": "whole"}, "status": status,
                      "final": final, "attempt": attempt, "calls": []})
    rows = [json.loads(x) for x in report.export_lines(tmp_path)]
    assert [(r["status"], r["first_read"], r["calls"]) for r in rows] == [("ok", None, [])]
    assert report.status(tmp_path)["planned"] is None and report.status(tmp_path)["complete"] is False
    assert report.calibrate(tmp_path, allow_stand_in=True)["all"]["sessions"] == 0
    with pytest.raises(report.ReportError, match="--allow-stand-in"):
        report.calibrate(tmp_path)


def test_export_names_the_predictions_each_session_ran_with(tmp_path, capsys):
    a, b = "a" * 64, "b" * 64
    with journal.Journal.open(tmp_path) as jr:
        def session(n):
            return {"type": "session", "n": n, "key": {"qid": f"q{n}", "arm": "whole"}, "status": "ok",
                    "final": True, "attempt": 1, "calls": []}
        jr.write(session(0))  # before any run_start
        jr.write({"type": "run_start", "manifest_sha256": a})
        jr.write(session(1))
        jr.write(session(2))
        jr.write({"type": "run_stop", "reason": "limit"})
        jr.write({"type": "run_start"})  # written before the key existed
        jr.write(session(3))
        jr.write({"type": "run_start", "manifest_sha256": None})
        jr.write(session(4))
        jr.write({"type": "run_start", "manifest_sha256": b})
        jr.write(session(5))
    code, out, err = call(capsys, "export", "--run-dir", tmp_path)
    assert (code, err) == (0, "")
    rows = [json.loads(x) for x in out.splitlines()]
    assert [(r["n"], r["manifest_sha256"]) for r in rows] == [(0, None), (1, a), (2, a), (3, None), (4, None), (5, b)]
    assert all(list(r)[-1] == "manifest_sha256" for r in rows)


def test_a_main_run_exports_the_sha256_of_its_manifest(tmp_path, capsys):
    data = write_live_data(tmp_path / "data")
    plan = study_plan_file(tmp_path / "main.plan", data, n=1)
    pred = hand_predictions(tmp_path / "pred", plan)
    code, out, err = call(capsys, "run", "--config", config_file(tmp_path, {}), "--plan", tmp_path / "main.plan",
                          "--data", data, "--run-dir", tmp_path / "run", "--predictions", pred)
    assert code == 0 and "stopped: done" in out, err
    code, out, err = call(capsys, "export", "--run-dir", tmp_path / "run")
    sha = hashlib.sha256((pred / "manifest.json").read_bytes()).hexdigest()
    assert code == 0 and [json.loads(x)["manifest_sha256"] for x in out.splitlines()] == [sha, sha]


def test_export_counts_only_the_reads_that_did_not_fail(tmp_path):
    with journal.Journal.open(tmp_path) as jr:
        jr.write({"type": "session", "n": 0, "key": {"qid": "q", "arm": "nodes"}, "status": "ok", "final": True,
                  "attempt": 1, "calls": [], "tool_calls": [{"error": False}, {"error": True}, {"error": False},
                                                            {"error": True}]})
    assert [json.loads(x)["reads"] for x in report.export_lines(tmp_path)] == [2]


@pytest.mark.parametrize("all_reads, expected", [({"whole": True}, True), ({"whole": False}, False),
                                                 ({"whole": None}, None), (None, None), ("absent", None)])
def test_whole_by_end_keeps_a_missing_judgement_null(tmp_path, all_reads, expected):
    rec = {"type": "session", "n": 0, "key": {"qid": "q", "arm": "nodes"}, "status": "ok", "final": True,
           "attempt": 1, "calls": [], "all_reads": all_reads}
    if all_reads == "absent":
        del rec["all_reads"]
    with journal.Journal.open(tmp_path) as jr:
        jr.write(rec)
    assert [json.loads(x)["whole_by_end"] for x in report.export_lines(tmp_path)] == [expected]


# ---------------------------------------------------------------- identifiers never leave (6.6)

PLANTED = {k: f"{k}-PLANT-{i:02d}" for i, k in enumerate([
    "Email", "EMAIL_deep", "emailAddress_list", "account_id", "organization_id", "org_uuid", "organization_name",
    "user_email", "oauth_token", "token", "session_key", "x-api-key", "password", "accountEmail", "secret",
    "displayName", "organizationName", "api_key", "apiKey", "refresh-token", "orgId", "userName"])}
P_EMAIL = "planted.person@corp-example.com"
P_TOKEN = "sk-ant-oat01-PLANTEDTOKENxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
P_JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.c2lnbmF0dXJlc2lnbmF0dXJl"
P_ORGNAME = "Planted Org Name Ltd"
P_SHORTORG = "org_PL4NT"


def leak_scenario(home: Path) -> dict:
    from test_cc_support import assistant_obj, init_obj, result_obj
    answer = f"Final answer: item 30, see {home}/notes and write to {P_EMAIL}"
    init = init_obj(account={"Email": PLANTED["Email"], "inner": [{"EMAIL": PLANTED["EMAIL_deep"]}],
                             "emailAddress": [PLANTED["emailAddress_list"]]},
                    account_info={k: v for k, v in PLANTED.items() if k not in ("Email", "EMAIL_deep",
                                                                                 "emailAddress_list")},
                    cwd=f"{home}/cwd", note=f"key {P_TOKEN} for {P_EMAIL.upper()} and {P_JWT}")
    lines = [init,
             {"type": "system", "subtype": "api_retry", "attempt": 1, "error_status": 401,
              "error": f"401 invalid bearer {P_TOKEN} for {P_EMAIL}"},
             {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "isUsingOverage": False,
                                                              "overageDisabledReason": f"disabled for {P_SHORTORG}"}},
             assistant_obj([{"type": "text", "text": answer}]),
             result_obj(answer, usage={"input_tokens": 3, "output_tokens": 5, "account_id": PLANTED["account_id"]},
                        modelUsage={MODEL: {"inputTokens": 3, "organization_id": PLANTED["organization_id"]}})]
    auth = {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty", "subscriptionType": "max",
            "email": P_EMAIL, "orgId": P_SHORTORG, "orgName": P_ORGNAME, "accountUuid": "acc-PLANT-UUID",
            "token": P_TOKEN}
    stderr = (f"Logged in as {P_EMAIL.upper()} org {P_ORGNAME} id {P_SHORTORG} key {P_TOKEN} home {home}/x\n"
              f"mail Planted.Person+x@Corp-Example.COM; jwt {P_JWT}; Bearer abc.def")
    return {"lines": lines, "auth": auth, "stderr": stderr}


def found(needles, text):
    return sorted(name for name, needle in needles.items() if needle.lower() in text.lower())


def test_planted_identifiers_never_leave_the_machine(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home-PLANTED-DIR"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    data = write_data(tmp_path / "data")
    cfg = home / "config.json"
    cfg.write_text(make_config(home, leak_scenario(home), session_cwd=str(home / "cwd")).to_json(), encoding="utf-8")
    outputs = {}
    for name, argv in [("check", ["check", "--config", cfg, "--keys"]),
                       ("smoke", ["smoke", "--config", cfg, "--run-dir", home / "smoke"]),
                       ("plan", ["plan-trial", "--data", data, "--seed", 0, "--questions", 1, "--out",
                                 home / "plan.json"]),
                       ("run", ["run", "--config", cfg, "--plan", home / "plan.json", "--data", data, "--run-dir",
                                home / "run"]),
                       ("status", ["status", "--run-dir", home / "run"]),
                       ("export", ["export", "--run-dir", home / "run"]),
                       ("calibrate", ["calibrate", "--run-dir", home / "run", "--allow-stand-in"])]:
        code, out, err = call(capsys, *argv)
        assert code == 0, (name, err)
        outputs[name] = out + err
    assert "~/run" in outputs["status"] or "~/run" in outputs["run"] or "~" in outputs["plan"]
    assert str(home) not in outputs["export"] + outputs["calibrate"] and "~" not in outputs["export"]
    assert json.loads(outputs["check"])["auth_keys"]
    everything = dict(PLANTED, email=P_EMAIL, email_mixed="Planted.Person+x@Corp-Example.COM", token=P_TOKEN,
                      jwt="eyJzdWIiOiIxMjM0In0", orgname=P_ORGNAME, shortorg=P_SHORTORG, uuid="acc-PLANT-UUID",
                      home=str(home))
    for name, text in outputs.items():
        assert found(everything, text) == [], name
    for run_dir in (home / "smoke", home / "run"):
        assert found(everything, (run_dir / journal.JOURNAL).read_text(encoding="utf-8")) == []
    promised = dict(PLANTED, email=P_EMAIL, email_mixed="Planted.Person+x@Corp-Example.COM", token=P_TOKEN,
                    jwt="eyJzdWIiOiIxMjM0In0", home=str(home))
    for run_dir in (home / "smoke", home / "run"):
        for path in run_dir.glob("sessions/*/*"):
            if path.name in ("stream.jsonl", "stderr.txt", "answer.txt"):
                assert found(promised, path.read_text(encoding="utf-8")) == [], path
    answer = next((home / "run").glob("sessions/*/answer.txt")).read_text(encoding="utf-8")
    assert answer.startswith("Final answer: item 30, see ~/notes and write to [scrubbed]")
    assert "answer_scrubbed" in sessions(home / "run")[0]["flags"]


@pytest.mark.parametrize("init_kw", [
    {"tools": ["mcp__docstore__read_file", "mcp__docstore__read_more",
               "mcp__claude_ai_sk-ant-api03-PLANTEDKEYxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx__search"]},
    {"plugins": [{"name": "planted.person@corp-example.com"}]},
    {"mcp_servers": [{"name": "docstore", "status": "connected"},
                     {"name": "org-3f2c9d4e-7a1b-4c5d-9e8f-0a1b2c3d4e5f", "status": "connected"}]},
    {"model": "claude-opus-5-5-PLANTEDTOKENxxxxxxxxxxxxxxxxxxxxxx"},
])
def test_stop_details_name_nothing_from_the_stream(tmp_path, capsys, init_kw):
    from test_cc_support import init_obj
    cfg = config_file(tmp_path, {"lines": [init_obj(**init_kw)], "linger": 5}, timeout_s=10)
    code, out, err = call(capsys, "smoke", "--config", cfg, "--run-dir", tmp_path / "run")
    assert code == 3
    _, status, _ = call(capsys, "status", "--run-dir", tmp_path / "run")
    needles = {"token": "PLANTEDKEY", "email": "planted.person", "uuid": "3f2c9d4e-7a1b", "model": "PLANTEDTOKEN"}
    journal_text = (tmp_path / "run" / journal.JOURNAL).read_text(encoding="utf-8")
    for text in (out, err, status, journal_text):
        assert found(needles, text) == []
    assert "[withheld]" in json.loads(status)["last_stop"]["detail"]


# ---------------------------------------------------------------- smaller items (7)

@pytest.mark.parametrize("auth,code", [(None, 0), ({"loggedIn": False, "authMethod": "claude.ai",
                                                     "email": P_EMAIL, "orgId": P_SHORTORG, "n": 1.5}, 3)])
def test_check_keys_prints_names_and_types_only(tmp_path, capsys, auth, code):
    cfg = config_file(tmp_path, {} if auth is None else {"auth": auth})
    got, out, err = call(capsys, "check", "--config", cfg, "--keys")
    assert got == code
    shown = json.loads(out)
    if auth is None:
        assert shown["agent"] == "stand-in" and ["email", "str"] in shown["auth_keys"]
    else:
        assert shown["auth_keys"] == [["authMethod", "str"], ["email", "str"], ["loggedIn", "bool"],
                                      ["n", "float"], ["orgId", "str"]]
        assert "login" in err or "logged" in err
    assert P_EMAIL not in out + err and P_SHORTORG not in out + err
    got, out, _ = call(capsys, "check", "--config", cfg)
    assert got == code and "auth_keys" not in out


def test_check_keys_shows_long_key_names_made_of_letters(tmp_path, capsys):
    auth = {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty", "subscriptionType": "max",
            "hasExtraUsageEnabled": False, "storedClaudeAiLogin": True, "a1b2c3d4e5f6g7h8i9j0k1l2": True}
    got, out, err = call(capsys, "check", "--config", config_file(tmp_path, {"auth": auth}), "--keys")
    assert got == 0, err
    keys = json.loads(out)["auth_keys"]
    assert ["hasExtraUsageEnabled", "bool"] in keys and ["storedClaudeAiLogin", "bool"] in keys
    assert ["[withheld]", "bool"] in keys and "a1b2c3d4e5f6g7h8i9j0k1l2" not in out


def test_smoke_prints_the_shape(tmp_path, capsys):
    code, out, err = call(capsys, "smoke", "--config", config_file(tmp_path, {}), "--run-dir", tmp_path / "r")
    assert code == 0, err
    shape = json.loads(out)["shape"]
    lines = shape["lines"]  # [type, count] pairs sorted by type, so the type `user` keeps its count
    assert lines == sorted(lines) and all(isinstance(n, int) for _, n in lines)
    assert dict(lines)["system/init"] == 1 and dict(lines)["result/success"] == 1 and dict(lines)["user"] == 1
    assert dict(lines)["assistant"] == 2 and dict(lines)["rate_limit_event"] == 1
    assert shape["init"]["model"] == MODEL and shape["init"]["servers"] == [["docstore", "connected"]]
    assert shape["init"]["plugins"] == len(TOLERATED_PLUGINS) and shape["init"]["version"] == "2.1.326"
    assert "account_info" in shape["init_keys"] and "account_info.email" not in shape["init_keys"]
    assert shape["init_keys"]["tools"] == "list"
    assert shape["result_keys"]["usage"] == "object" and shape["model_usage_models"] == [MODEL]
    assert shape["usage_keys"]["input_tokens"] == "int" and shape["rate_limit_keys"]
    assert shape["assistant_ids_matched"] is True and shape["exact_output_calls"] == 2
    assert shape["cache_writes"] == "5m"


def test_status_and_export_name_the_agent(finished, capsys):
    _, out, _ = call(capsys, "status", "--run-dir", finished)
    assert json.loads(out)["agent"] == "stand-in"
    start = [r for r in journal.read(finished)[0] if r["type"] == "run_start"][0]
    assert start["agent"] == "stand-in" and start["preflight"]["agent"] == "stand-in"


# ---------------------------------------------------------------- check-plan

def study_plan_file(path: Path, data: Path, kind: str = "main", n: int = 3) -> Dict[str, Any]:
    """A plan of the first `n` questions of the synthetic QASPER test split, with the offline sizes."""
    split = datasets.load("qasper", data, "test")
    sessions = []
    for q in split.questions[:n]:
        for arm in ("whole", "nodes"):
            sessions.append({"n": len(sessions), "qid": q.qid, "doc_id": q.doc_id, "arm": arm, "stratum": 0,
                             "file_tokens": Prepared(split.docs[q.doc_id]).file_tokens})
    plan = {"protocol": "cc-1", "kind": kind, "seed": 1, "dataset": "qasper", "split": "test", "model": MODEL,
            "thresholds": [0, 0], "sessions": sessions, "instructions": "neutral", "source": {}}
    plans.dump(plan, path)
    return plan


def hand_predictions(directory: Path, plan: Dict[str, Any], skip: int = 0, variants: bool = True) -> Path:
    """Hand-written predictions for `plan`; their manifest names the plan's variant for both instruction keys
    unless `variants` is false."""
    directory.mkdir()
    qids = list(dict.fromkeys(s["qid"] for s in plan["sessions"]))[skip:]
    lines = "".join(json.dumps({"qid": q, "hit": True, "M": {"whole": 2.0, "nodes": 1.0},
                                "C": {"whole": 2.0, "nodes": 1.5}}) + "\n" for q in qids)
    (directory / "predictions.jsonl").write_text(lines, encoding="ascii")
    manifest = {"protocol": "cc-1", "kind": "predictions", "plan_sha256": plans.plan_hash(plan),
                "predictions_sha256": hashlib.sha256(lines.encode("ascii")).hexdigest()}
    if variants:
        manifest.update(instructions=plans.variant(plan), params_instructions=plans.variant(plan))
    (directory / "manifest.json").write_text(json.dumps(manifest), encoding="ascii")
    return directory


def test_check_plan(tmp_path, capsys):
    data = write_live_data(tmp_path / "data")
    plan = study_plan_file(tmp_path / "main.plan", data)
    documents = len({s["doc_id"] for s in plan["sessions"]})
    before = sorted(str(p) for p in tmp_path.rglob("*"))
    code, out, err = call(capsys, "check-plan", "--plan", tmp_path / "main.plan", "--data", data)
    assert (code, err) == (0, "")
    assert out == (f"{tmp_path / 'main.plan'}: 3 questions, 6 sessions, {documents} documents, plan sha256 "
                   f"{plans.plan_hash(plan)}\n")
    assert sorted(str(p) for p in tmp_path.rglob("*")) == before  # nothing written
    pred = hand_predictions(tmp_path / "pred", plan)
    before = sorted(str(p) for p in tmp_path.rglob("*"))
    code, out, err = call(capsys, "check-plan", "--plan", tmp_path / "main.plan", "--data", data, "--predictions",
                          pred)
    assert (code, err) == (0, "") and out.startswith(f"{tmp_path / 'main.plan'}: 3 questions")
    assert sorted(str(p) for p in tmp_path.rglob("*")) == before  # nothing written


def test_check_plan_refusals(tmp_path, capsys):
    data = write_live_data(tmp_path / "data")
    plan = study_plan_file(tmp_path / "main.plan", data)
    s = plan["sessions"]
    cases = [("doc", dict(plan, sessions=[dict(s[0], doc_id="G2.99")] + s[1:]), None,
              f"question {s[0]['qid']} with document G2.99 is not in the data"),
             ("size", dict(plan, sessions=[dict(s[0], file_tokens=s[0]["file_tokens"] + 1)] + s[1:]), None,
              f"has {s[0]['file_tokens']} tokens as the offline stage counts them; the plan says "
              f"{s[0]['file_tokens'] + 1}"),
             ("other", plan, hand_predictions(tmp_path / "other", dict(plan, seed=2)), "are for the plan"),
             ("short", plan, hand_predictions(tmp_path / "short", plan, skip=1), "has no prediction for question"),
             ("kind", dict(plan, kind="calibration", split="train"), hand_predictions(tmp_path / "kind", plan),
              "--predictions is only for plans of the kinds"),
             ("variants", plan, hand_predictions(tmp_path / "variants", plan, variants=False),
              "manifest.json has no instructions; a plan of the kinds main and secondary runs only against "
              "predictions whose manifest names both instruction variants")]
    for name, bad, pred, words in cases:
        plans.dump(bad, tmp_path / f"{name}.plan")
        argv = ["check-plan", "--plan", tmp_path / f"{name}.plan", "--data", data]
        code, out, err = call(capsys, *argv, *(["--predictions", pred] if pred else []))
        assert code == 2 and out == "" and words in err and err.count("\n") == 1, (name, err)


@pytest.mark.parametrize("kind", ["main", "secondary"])
def test_a_main_plan_refuses_predictions_from_another_variants_parameters(tmp_path, capsys, kind):
    data = write_live_data(tmp_path / "data")
    plan = study_plan_file(tmp_path / "study.plan", data, kind=kind)  # instructions neutral
    cfg = config_file(tmp_path, {})
    own = hand_predictions(tmp_path / "own", plan)  # both variants neutral
    foreign = hand_predictions(tmp_path / "foreign", plan)
    manifest = json.loads((foreign / "manifest.json").read_text(encoding="ascii"))
    (foreign / "manifest.json").write_text(json.dumps(dict(manifest, instructions="neutral",
                                                           params_instructions="urged")), encoding="ascii")
    before = sorted(str(p) for p in tmp_path.rglob("*"))
    words = f"were made from the parameters of the instructions urged, and this {kind} plan runs neutral"
    code, out, err = call(capsys, "check-plan", "--plan", tmp_path / "study.plan", "--data", data, "--predictions",
                          foreign)
    assert code == 2 and out == "" and words in err and err.count("\n") == 1
    code, out, err = call(capsys, "run", "--config", cfg, "--plan", tmp_path / "study.plan", "--data", data,
                          "--run-dir", tmp_path / "run", "--predictions", foreign)
    assert code == 2 and out == "" and words in err and err.count("\n") == 1
    assert sorted(str(p) for p in tmp_path.rglob("*")) == before  # nothing written
    code, out, err = call(capsys, "check-plan", "--plan", tmp_path / "study.plan", "--data", data, "--predictions",
                          own)
    assert (code, err) == (0, "") and out.startswith(f"{tmp_path / 'study.plan'}: 3 questions")
