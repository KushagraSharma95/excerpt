"""The append-only journal with its lock and tolerant reader (excerptbench.cc.journal)."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

import pytest

from excerptbench.cc import journal
from excerptbench.cc.journal import Journal, JournalError, JournalLocked


def session(qid="q1", arm="whole", status="ok", final=True, attempt=1):
    return {"type": "session", "key": {"qid": qid, "arm": arm}, "status": status, "final": final, "attempt": attempt}


def dead_pid() -> int:
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def test_append_and_read_back(tmp_path):
    with Journal.open(tmp_path) as jr:
        lines = (tmp_path / journal.LOCK).read_text(encoding="utf-8").splitlines()
        assert lines == [str(os.getpid()), journal.process_start(os.getpid())] and lines[1]
        jr.write({"type": "run_start", "protocol": "cc-1"})
        written = jr.write(dict(session(), email="someone@example.org", nested={"orgName": "x"}))
        jr.write({"type": "run_stop", "reason": "done"})
    assert not (tmp_path / journal.LOCK).exists()
    records, notes = journal.read(tmp_path)
    assert notes == []
    assert [r["type"] for r in records] == ["run_start", "session", "run_stop"]
    assert records[1] == written
    assert records[1]["email"] == "[redacted]" and records[1]["nested"] == {"orgName": "[redacted]"}
    assert all(re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$", r["ts"]) for r in records)
    assert "someone@example.org" not in (tmp_path / journal.JOURNAL).read_text(encoding="utf-8")


def test_unknown_record_types_and_closed_journals(tmp_path):
    jr = Journal.open(tmp_path)
    with pytest.raises(ValueError):
        jr.write({"type": "note"})
    jr.close()
    with pytest.raises(JournalError):
        jr.write({"type": "run_stop"})
    jr.close()  # twice is fine


def test_no_journal_reads_as_empty(tmp_path):
    assert journal.read(tmp_path) == ([], [])


def test_torn_last_line(tmp_path):
    with Journal.open(tmp_path) as jr:
        jr.write({"type": "run_start"})
    with open(tmp_path / journal.JOURNAL, "ab") as f:
        f.write(b'{"type":"session","key":{"qi')
    records, notes = journal.read(tmp_path)
    assert [r["type"] for r in records] == ["run_start"]
    assert len(notes) == 1 and "torn last line" in notes[0]
    with Journal.open(tmp_path) as jr:  # the next writer moves the torn tail aside
        assert jr.repaired == {"dropped_bytes": 28, "saved_to": "journal.tail.0"}
        jr.write({"type": "run_stop", "reason": "done"})
    assert (tmp_path / "journal.tail.0").read_bytes() == b'{"type":"session","key":{"qi'
    records, notes = journal.read(tmp_path)
    assert [r["type"] for r in records] == ["run_start", "run_stop"] and notes == []


def test_a_whole_record_without_its_newline_is_kept(tmp_path):
    (tmp_path / journal.JOURNAL).write_bytes(b'{"type":"run_start"}\n{"type":"run_stop"}')
    assert [r["type"] for r in journal.read(tmp_path)[0]] == ["run_start", "run_stop"]
    with Journal.open(tmp_path) as jr:
        assert jr.repaired == {"newline_added": True}
        jr.write({"type": "run_start"})
    assert [r["type"] for r in journal.read(tmp_path)[0]] == ["run_start", "run_stop", "run_start"]


def test_malformed_middle_line(tmp_path):
    (tmp_path / journal.JOURNAL).write_bytes(b'{"type":"run_start"}\nnot json\n{"type":"run_stop"}\n')
    with pytest.raises(JournalError, match="line 2"):
        journal.read(tmp_path)
    (tmp_path / journal.JOURNAL).write_bytes(b'{"type":"run_start"}\n{"type":"other"}\n')
    with pytest.raises(JournalError, match="line 2"):
        journal.read(tmp_path)


def test_lock_held(tmp_path):
    jr = Journal.open(tmp_path)
    try:
        with pytest.raises(JournalLocked, match=f"held by process {os.getpid()}, which is running"):
            Journal.open(tmp_path)
        with pytest.raises(JournalError, match="stop it first"):
            journal.break_lock(tmp_path)
    finally:
        jr.close()


def test_stale_lock_is_reported_and_broken_only_on_request(tmp_path):
    pid = dead_pid()
    (tmp_path / journal.LOCK).write_text(f"{pid}\n", encoding="utf-8")
    with pytest.raises(JournalLocked) as e:
        Journal.open(tmp_path)
    assert f"stale lock left by process {pid}" in str(e.value) and "--break-lock" in str(e.value)
    assert (tmp_path / journal.LOCK).exists()  # never removed automatically
    assert journal.break_lock(tmp_path) == f"removed the stale lock of process {pid}"
    assert journal.break_lock(tmp_path) == f"no lock in {tmp_path}"
    Journal.open(tmp_path).close()


def test_lock_without_a_pid(tmp_path):
    (tmp_path / journal.LOCK).write_text("", encoding="utf-8")
    with pytest.raises(JournalLocked, match="unknown process"):
        Journal.open(tmp_path)
    assert journal.break_lock(tmp_path) == "removed the stale lock of an unknown process"


def test_close_leaves_a_lock_that_is_not_its_own(tmp_path):
    jr = Journal.open(tmp_path)
    (tmp_path / journal.LOCK).write_text("1\n", encoding="utf-8")
    jr.close()
    assert (tmp_path / journal.LOCK).exists()


def test_state():
    records = [{"type": "run_start"},
               session("q1", "whole", "error", False, 1), session("q1", "whole", "ok", True, 2),
               session("q1", "nodes", "timeout", False, 1), session("q1", "nodes", "guard", False, 2),
               session("q2", "whole", "error", True, 3), session("q2", "whole", "ok", True, 4),
               {"type": "session", "key": "odd"}, {"type": "run_stop"}]
    assert journal.state(records) == {
        ("q1", "whole"): {"attempts": 2, "last_attempt": 2, "failures": 1, "final": "ok"},
        ("q1", "nodes"): {"attempts": 2, "last_attempt": 2, "failures": 1, "final": None},
        ("q2", "whole"): {"attempts": 2, "last_attempt": 4, "failures": 1, "final": "error"},
    }


def test_spend():
    records = [{"type": "run_start"},
               dict(session("q1", "whole", "error", False, 1), price={"usd": 0.25}),
               dict(session("q1", "whole", "ok", True, 2), price={"usd": 0.5}),
               dict(session("q1", "nodes", "record_error", False, 1)),
               dict(session("q1", "nodes", "ok", True, 2), price={"profile": None, "usd": None}),
               dict(session("q2", "whole"), price={"usd": True}), dict(session("q2", "nodes"), price=[0.125]),
               {"type": "run_stop", "price": {"usd": 8.0}}]
    assert [journal.session_usd(r) for r in records[1:7]] == [0.25, 0.5, 0.0, 0.0, 0.0, 0.0]
    assert journal.spend(records) == 0.75 and journal.spend([]) == 0.0
    # added up one by one in the journal's order, as the runner adds them: ten records of 0.1 make
    # 0.9999999999999999, where a compensated sum would make 1.0
    assert journal.spend([dict(session(), price={"usd": 0.1})] * 10) == 0.9999999999999999


def test_records_are_single_compact_lines(tmp_path):
    with Journal.open(tmp_path) as jr:
        jr.write({"type": "session", "text": "two\nlines \u00e9"})
    raw = (tmp_path / journal.JOURNAL).read_bytes()
    assert raw.count(b"\n") == 1 and raw.endswith(b"\n")
    assert json.loads(raw)["text"] == "two\nlines \u00e9"
    with Journal.open(tmp_path) as jr:
        with pytest.raises(ValueError):
            jr.write({"type": "session", "value": float("nan")})


def test_a_lock_whose_pid_was_reused_is_stale(tmp_path):
    (tmp_path / journal.LOCK).write_text(f"{os.getpid()}\nMon Jan  1 00:00:00 2001\n", encoding="utf-8")
    with pytest.raises(JournalLocked) as e:
        Journal.open(tmp_path)
    assert "stale lock" in str(e.value) and str(e.value).endswith(f"remove {tmp_path / journal.LOCK} by hand.")
    assert journal.break_lock(tmp_path) == f"removed the stale lock of process {os.getpid()}"
    Journal.open(tmp_path).close()


def test_a_running_lock_names_the_file_to_remove_by_hand(tmp_path):
    jr = Journal.open(tmp_path)
    try:
        with pytest.raises(JournalLocked) as e:
            Journal.open(tmp_path)
        assert "which is running" in str(e.value) and str(tmp_path / journal.LOCK) + " by hand" in str(e.value)
    finally:
        jr.close()


def test_the_agent_group_is_reported_never_signalled(tmp_path):
    assert journal.agent_group(tmp_path) is None
    (tmp_path / journal.PGID).write_text("junk\n", encoding="ascii")
    assert journal.agent_group(tmp_path) == {"pgid": None, "alive": None, "stop_command": None}
    p = subprocess.Popen([sys.executable, "-c", "pass"], start_new_session=True)
    p.wait(timeout=30)
    (tmp_path / journal.PGID).write_text(f"{p.pid}\n", encoding="ascii")
    assert journal.agent_group(tmp_path) == {"pgid": p.pid, "alive": False, "stop_command": f"kill -TERM -- -{p.pid}"}
    assert "has no live process" in journal.describe_group(tmp_path)
