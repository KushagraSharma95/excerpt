"""The test of the plugin as installed (protocol cc-2) from its plan to its analysis, through the command line, with the
stand-in agent: a guard stop, an acknowledged restart and a resume on the way; and a runner that was killed."""
from __future__ import annotations

import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import pytest

from conftest import write_live_data
from test_cc_compare import old_lines
from test_cc_support import MODEL, group_alive, records, sessions, stops
from test_cc_support_2 import ALL, FILE_ARMS, config_2, starts, warmups

from excerptbench import datasets
from excerptbench.cc import cli, installed, journal, runner
from excerptbench.cc import plan as plans
from excerptbench.live import prompts as live_prompts

BENCH = Path(__file__).resolve().parents[1]
CEILINGS = ["--stop-at-utilization", 0.99, "--stop-at-usd", 1000]


def call(capsys, *argv):
    """(exit code, stdout, stderr) of one command."""
    code = cli.main([str(a) for a in argv])
    out, err = capsys.readouterr()
    return code, out, err


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def base_plan(data, path):
    """A cc-1 plan of the kind main on nine questions of the QASPER test split, three of each stratum."""
    split = datasets.load("qasper", data, "test")
    found = [{"qid": q.qid, "doc_id": q.doc_id, "arm": arm, "stratum": i % 3,
              "file_tokens": runner.offline_size(split.docs[q.doc_id])}
             for i, q in enumerate(split.questions[:9]) for arm in ("whole", "nodes")]
    plan = {"protocol": "cc-1", "kind": "main", "seed": 7, "dataset": "qasper", "split": "test", "model": MODEL,
            "thresholds": [90, 190], "sessions": [dict(s, n=n) for n, s in enumerate(found)], "source": {}}
    plans.validate(plan)
    plans.dump(plan, path)
    return path


def config_file(tmp_path, scenario):
    path = tmp_path / "cc.json"
    path.write_text(config_2(tmp_path, scenario).to_json(), encoding="utf-8")
    return path


def test_the_plugin_as_installed_end_to_end(tmp_path, capsys):
    data = write_live_data(tmp_path / "data")
    plan_path, lists_path, run_dir = tmp_path / "installed.plan", tmp_path / "lists.json", tmp_path / "run"
    code, out, err = call(capsys, "plan-installed", "--base", base_plan(data, tmp_path / "base.plan"), "--per-stratum",
                          1, "--seed", 5, "--arms", *ALL, "--model", "haiku", "--kind", "installed", "--out", plan_path)
    assert code == 0, err
    plan = plans.load(plan_path, plans.PROTOCOLS)
    assert len(plan["sessions"]) == 15
    code, out, err = call(capsys, "check-plan", "--plan", plan_path, "--data", data)
    own = out.rsplit("plan sha256 ", 1)[1].strip()
    assert code == 0 and own == plans.plan_hash(plan)

    # the fourth session on, in an arm that loads the plugin: a server that the lists do not name, the first time only
    bad = next(s for s in plan["sessions"][4:] if s["arm"] == "plugin")
    path = live_prompts.doc_path("qasper", bad["doc_id"])
    config = config_file(tmp_path, {"sessions": {f"plugin {path} 1": {"extra_servers": ["gmail"]}}})
    code, out, err = call(capsys, "lists", "--config", config, "--arms", *ALL, "--out", lists_path)
    assert (code, err) == (0, "") and out.endswith(f"problems 0; sha256 {sha(lists_path)}\n")

    run = ["run", "--config", config, "--plan", plan_path, "--data", data, "--run-dir", run_dir]
    for more, words in (([], "runs only with --plan-sha256; this one has " + own),
                        (["--plan-sha256", own], "with both ceilings, --stop-at-utilization and --stop-at-usd"),
                        (["--plan-sha256", own, "--stop-at-usd", 9], "runs only with both ceilings"),
                        (["--plan-sha256", own] + CEILINGS, "runs only with --lists"),
                        (["--lists", lists_path, "--plan-sha256", "0" * 64], "names another plan")):
        code, out, err = call(capsys, *run, *more)
        assert (code, out) == (2, "") and words in err and err.count("\n") == 1 and not run_dir.exists()
    run += ["--lists", lists_path, "--plan-sha256", own] + CEILINGS

    code, out, err = call(capsys, *run)
    assert (code, err) == (3, "") and out.splitlines()[-1].startswith("stopped: stop:foreign_server (")
    assert [r["n"] for r in sessions(run_dir)] == list(range(bad["n"] + 1))
    status = json.loads(call(capsys, "status", "--run-dir", run_dir)[1])
    assert (status["needs_ack"], status["final"], status["warmups"]) == ("stop:foreign_server", bad["n"], {"ok": 3})
    code, out, err = call(capsys, *run)
    assert (code, out) == (2, "") and "--ack-stop stop:foreign_server" in err

    code, out, err = call(capsys, *run, "--ack-stop", "stop:foreign_server", "--limit", 2)
    assert (code, err) == (0, "") and "stopped: limit" in out
    code, out, err = call(capsys, *run)
    assert (code, err) == (0, "") and out.splitlines()[-1] == "stopped: done; sessions done 15 of 15, this run " \
                                                              f"{15 - bad['n'] - 2}"
    assert [r["reason"] for r in stops(run_dir)] == ["stop:foreign_server", "limit", "done"]
    assert [(r.get("acked"), r["lists_sha256"], r["plan_hash"]) for r in starts(run_dir)] == \
        [(None, sha(lists_path), own), ("stop:foreign_server", sha(lists_path), own), (None, sha(lists_path), own)]
    left = {installed.arms.get(s["arm"]).family for s in plan["sessions"][bad["n"] + 2:]}
    assert Counter(w["family"] for w in warmups(run_dir)) == \
        {f: 2 + (f in left) for f in ("study", "default", "plugin-only")}
    assert [(r["attempt"], r["status"]) for r in sessions(run_dir) if r["n"] == bad["n"]] == [(1, "guard"), (2, "ok")]

    export = tmp_path / "exports" / "installed.jsonl"
    code, out, err = call(capsys, "export", "--run-dir", run_dir, "--out", export)
    assert (code, out, err) == (0, f"{export}: 15 sessions, sha256 {sha(export)}\n", "")
    rows = [json.loads(line) for line in export.read_text(encoding="ascii").splitlines()]
    assert [(r["n"], r["qid"], r["arm"], r["stratum"]) for r in rows] == \
        [(s["n"], s["qid"], s["arm"], s["stratum"]) for s in plan["sessions"]]
    assert {(r["protocol"], r["status"], r["plan_sha256"], r["lists_sha256"]) for r in rows} == \
        {("cc-2", "ok", own, sha(lists_path))}
    assert len({(r["arm"], r["init"]) for r in rows}) == 5  # every session of an arm showed the same
    for r in rows:
        assert (r["reads"] is None) == (r["arm"] in FILE_ARMS)
        assert r["received"]["end"]["whole"] is (r["arm"] in ("whole", "builtin"))
    kinds = {arm: {(r["received"]["first"] or {}).get("kind") for r in rows if r["arm"] == arm} for arm in ALL}
    assert kinds == {"whole": {"study"}, "nodes": {"study", None}, "builtin": {"builtin"}, "plugin": {"plugin"},
                     "plugin-only": {"plugin"}}  # None: a question whose words the search of nodes does not find
    status = json.loads(call(capsys, "status", "--run-dir", run_dir)[1])
    assert (status["complete"], status["attempts"], status["needs_ack"]) == (True, {"ok": 15, "guard": 1}, None)
    assert os.listdir(tmp_path / "files") == [] == os.listdir(tmp_path / "cwd")

    code, out, err = call(capsys, "export", "--run-dir", run_dir, "--out", export)
    assert (code, out) == (2, "") and "exists" in err
    code, out, err = call(capsys, "calibrate", "--run-dir", run_dir, "--allow-stand-in")
    assert (code, out) == (2, "") and "this run is of protocol cc-2" in err
    code, out, err = call(capsys, "review", "--export", export, "--plan", tmp_path / "base.plan", "--out",
                          tmp_path / "review", "--allow-stand-in")
    assert (code, out) == (2, "") and "a session of protocol cc-2" in err and not (tmp_path / "review").exists()

    # the analysis: an earlier run on the same questions, whose sections cost half of the whole files, then this one
    questions = [s for s in plan["sessions"] if s["arm"] == "whole"]
    before = tmp_path / "before.jsonl"
    before.write_text("".join(json.dumps(dict(r, n=2 * i + k, qid=s["qid"], stratum=s["stratum"])) + "\n"
                              for i, s in enumerate(questions) for k, r in enumerate(old_lines()[:2])),
                      encoding="utf-8")
    code, out, err = call(capsys, "earlier", "--plan", plan_path, "--export", before, "--out", tmp_path / "earlier",
                          "--resamples", 200, "--ran-on", "2026-12-17")
    assert (code, err) == (0, "") and json.loads((tmp_path / "earlier" / "earlier.json").read_text(
        encoding="ascii"))["all"]["relative"] == -0.5
    analyse = ["compare", "--export", export, "--plan", plan_path, "--earlier", tmp_path / "earlier" / "earlier.json",
               "--resamples", 200]
    code, out, err = call(capsys, *analyse, "--out", tmp_path / "refused")
    assert (code, out) == (2, "") and "stand-in" in err and not (tmp_path / "refused").exists()
    for name in ("one", "two"):
        code, out, err = call(capsys, *analyse, "--allow-stand-in", "--out", tmp_path / name)
        assert (code, err) == (0, "")
    for name in ("compare.json", "compare.md"):
        assert (tmp_path / "one" / name).read_bytes() == (tmp_path / "two" / name).read_bytes()
    found = json.loads((tmp_path / "one" / "compare.json").read_text(encoding="ascii"))
    assert found["counts"]["complete_sets"] == 3 and found["counts"]["usable"] == {a: 3 for a in ALL}
    assert found["choice"]["first_read_through_plugin"]["count"] == 3 and len(found["comparisons"]) == 5
    text = (tmp_path / "one" / "compare.md").read_text(encoding="utf-8")
    assert "The agent's first read went through the plugin in 3 of 3 sessions." in text
    assert "These are sessions of the stand-in agent." in text and "## The earlier run on the same questions" in text


def killed(argv, ready):
    """Start `cc` as a process, kill it with SIGKILL as soon as `ready()` is true, and reap it."""
    proc = subprocess.Popen(argv, cwd=str(BENCH), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 60
        while not ready():
            assert proc.poll() is None and time.monotonic() < deadline, "the run did not reach its session"
            time.sleep(0.02)
    finally:
        proc.kill()
        proc.communicate(timeout=30)


def test_a_killed_runner_leaves_the_document_and_the_next_start_takes_it_away(tmp_path, capsys):
    data = write_live_data(tmp_path / "data")
    plan_path, lists_path, run_dir = tmp_path / "installed.plan", tmp_path / "lists.json", tmp_path / "run"
    assert call(capsys, "plan-installed", "--base", base_plan(data, tmp_path / "base.plan"), "--per-stratum", 1,
                "--seed", 5, "--arms", "builtin", "--model", "haiku", "--kind", "installed", "--out",
                plan_path)[0] == 0
    first = plans.load(plan_path, plans.PROTOCOLS)["sessions"][0]
    path = live_prompts.doc_path("qasper", first["doc_id"])
    config = config_file(tmp_path, {"sessions": {f"builtin {path} 1": {"hang_after": 3}}})
    assert call(capsys, "lists", "--config", config, "--arms", "builtin", "--out", lists_path)[0] == 0
    run = ["run", "--config", config, "--plan", plan_path, "--data", data, "--run-dir", run_dir, "--lists", lists_path,
           "--plan-sha256", plans.plan_hash(plans.load(plan_path, plans.PROTOCOLS))] + CEILINGS
    raw = run_dir / "sessions" / "0-builtin-a1" / "stream.jsonl"
    killed([sys.executable, "-B", "-m", "excerptbench", "cc"] + [str(a) for a in run],
           lambda: raw.exists() and raw.read_text(encoding="utf-8").count("\n") >= 3)
    group = int((run_dir / journal.PGID).read_text(encoding="ascii"))
    try:
        assert (tmp_path / "files" / path).is_file() and group_alive(group)
        assert [r["type"] for r in records(run_dir)] == ["run_start", "warmup"]
    finally:
        os.killpg(group, signal.SIGKILL)  # the agent that outlived its runner; `cc status` names the command
    deadline = time.monotonic() + 10
    while group_alive(group) and time.monotonic() < deadline:
        time.sleep(0.02)
    code, out, err = call(capsys, *run)
    assert (code, out) == (2, "") and "--break-lock" in err and (tmp_path / "files" / path).is_file()
    code, out, err = call(capsys, *run, "--break-lock")
    lines = out.splitlines()
    assert (code, err) == (0, "") and lines[0].startswith("removed the stale lock of process ")
    assert lines[1] == f"removed {path}, which an earlier run left in files_cwd"
    assert lines[-1].startswith("stopped: done")
    assert [(r["n"], r["attempt"], r["status"]) for r in sessions(run_dir)] == [(0, 2, "ok"), (1, 1, "ok"),
                                                                                (2, 1, "ok")]
    assert [w["attempt"] for w in warmups(run_dir)] == [1, 2] and os.listdir(tmp_path / "files") == []


@pytest.mark.parametrize("option", ["--lists", "--plan-sha256"])
def test_the_options_of_cc_2_need_a_value(capsys, option):
    code, out, err = call(capsys, "run", "--config", "c", "--plan", "p", "--data", "d", "--run-dir", "r", option)
    assert (code, out) == (2, "") and f"argument {option}: expected one argument" in err
