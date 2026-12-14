"""`python -m ogbench cc <command>` and the reports behind status, export and calibrate."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import write_data
from test_cc_support import IDENTIFIERS, MODEL, make_config, sessions

from ogbench import tokens
from ogbench.cc import cli, journal, report
from ogbench.cc import plan as plans
from ogbench.cc.spec import TOLERATED_PLUGINS, TOLERATED_TOOLS, Config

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
    assert err.startswith("ogbench cc: error: ") and err.count("\n") == 1


def test_the_package_command_line_dispatches_cc(tmp_path):
    done = subprocess.run([sys.executable, "-m", "ogbench", "cc", "status", "--run-dir", str(tmp_path / "none")],
                          capture_output=True, text=True, cwd=str(BENCH), timeout=60)
    assert done.returncode == 2
    assert done.stderr == f"ogbench cc status: error: no journal in {tmp_path / 'none'}\n"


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
    assert err.startswith("ogbench cc check: ") and err.count("\n") == 1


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
                             "num_turns", "total_cost_usd", "usd", "wall_s"]
        assert row["agent"] == "stand-in" and row["has_final"] is True
        assert all(len(c) == 5 for c in row["calls"])
        assert set(row["first_read"]) == {"whole", "hit", "strict", "any", "coverage"}
    rows = [json.loads(x) for x in lines]
    assert [r["n"] for r in rows] == [0, 1, 2, 3]
    read_more = [r for r in rows if r["n"] == 1][0]
    assert read_more["tools"] == ["read_file", "read_more"] and read_more["fallback"] is True
    assert "final" not in read_more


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
    assert shape["lines"]["system/init"] == 1 and shape["lines"]["result/success"] == 1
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
