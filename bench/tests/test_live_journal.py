"""The journal: format, durability, locking, and resume after a crash at any point."""
from __future__ import annotations

import json
import re
import shutil
from collections import Counter
from pathlib import Path

import pytest
from test_live_support import CQA_TRAIN, QASPER_TRAIN, block, make_run, make_runner, of, records

from excerptbench.live import cli
from excerptbench.live import journal as jn
from excerptbench.live import prepare as prep
from excerptbench.live.fake import FakeClient, FakeClock, Fault

TS = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")


def test_records_are_compact_typed_lines(tmp_path):
    with jn.Journal.open(tmp_path, "r1") as j:
        j.write("prefix", model="m", context=5, family="read", prefix_tokens=12, source="warmup")
        j.write("run_stop", reason="done", detail=None, spent_usd=0.5)
        with pytest.raises(ValueError, match="unknown fields"):
            j.write("prefix", model="m", api_key="x")
        with pytest.raises(ValueError, match="unknown record type"):
            j.write("headers", model="m")
    raw = (tmp_path / "journal.jsonl").read_text(encoding="utf-8")
    lines = raw.split("\n")
    assert lines[-1] == "" and len(lines) == 3
    first = json.loads(lines[0])
    assert list(first)[:3] == ["type", "ts", "run"] and TS.match(first["ts"]) and first["run"] == "r1"
    assert ": " not in lines[0] and ", " not in lines[0]
    recs = jn.read(tmp_path)
    assert [type(r) for r in recs] == [jn.Prefix, jn.RunStop]
    assert recs[0].prefix_tokens == 12 and recs[1].reason == "done" and recs[1].spent_usd == 0.5
    # unknown keys of a newer writer are kept, not lost
    with open(tmp_path / "journal.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"type": "prefix", "ts": "t", "run": "r1", "model": "m", "new": 1}) + "\n")
        f.write(json.dumps({"type": "future_type", "ts": "t", "run": "r1", "x": 2}) + "\n")
    recs = jn.read(tmp_path)
    assert recs[2].extra == {"new": 1} and recs[3].type == "future_type" and recs[3].extra == {"x": 2}


def test_fsync_at_session_end_and_run_stop(tmp_path, monkeypatch):
    synced = []
    real = jn.os.fsync
    monkeypatch.setattr(jn.os, "fsync", lambda fd: (synced.append(fd), real(fd)))
    j = jn.Journal.open(tmp_path, "r")
    for rtype in ("run_start", "prefix", "reserve", "session_start", "call", "tool", "call_error"):
        j.write(rtype)
    assert synced == []
    j.write("session_end", status="ok")
    assert len(synced) == 1
    j.write("call")
    j.write("run_stop", reason="done")
    assert len(synced) == 2
    j.close()
    assert len(synced) == 3  # and on close
    with pytest.raises(jn.JournalError):
        j.write("call")


def test_read_tolerates_a_truncated_last_line_only(tmp_path):
    good = [json.dumps({"type": "prefix", "ts": "t", "run": "r", "prefix_tokens": i}) for i in range(3)]
    path = tmp_path / "journal.jsonl"
    path.write_text("\n".join(good) + "\n" + good[0][:17], encoding="utf-8")
    assert [r.prefix_tokens for r in jn.read(path)] == [0, 1, 2]
    path.write_text("\n".join(good) + "\n", encoding="utf-8")
    assert len(jn.read(tmp_path)) == 3
    path.write_text("\n".join(good[:1] + [good[1][:20]] + good[2:]) + "\n", encoding="utf-8")
    with pytest.raises(jn.JournalError, match="line 2"):
        jn.read(path)
    path.write_text(good[0] + "\n[1, 2]\n" + good[1] + "\n", encoding="utf-8")
    with pytest.raises(jn.JournalError, match="line 2"):
        jn.read(path)
    assert jn.read(tmp_path / "missing") == []


def test_open_repairs_the_tail_before_appending(tmp_path):
    path = tmp_path / "journal.jsonl"
    whole = json.dumps({"type": "prefix", "ts": "t", "run": "r", "prefix_tokens": 1})
    path.write_text(whole + "\n" + whole[:-9], encoding="utf-8")
    with jn.Journal.open(tmp_path, "r") as j:
        assert j.repaired == {"dropped_bytes": len(whole) - 9, "saved_to": "journal.tail.0"}
        j.write("prefix", prefix_tokens=2)
    assert (tmp_path / "journal.tail.0").read_text(encoding="utf-8") == whole[:-9]
    assert [r.prefix_tokens for r in jn.read(path)] == [1, 2]
    # a whole record that only misses its newline is kept
    with open(path, "a", encoding="utf-8") as f:
        f.write(whole)
    with jn.Journal.open(tmp_path, "r") as j:
        assert j.repaired == {"newline_added": True}
        j.write("prefix", prefix_tokens=3)
    assert [r.prefix_tokens for r in jn.read(path)] == [1, 2, 1, 3]
    with jn.Journal.open(tmp_path, "r") as j:
        assert j.repaired is None


def test_a_second_writer_is_refused(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole",), later=0)])
    lines = []
    with jn.Journal.open(run.run_dir, run.spec.name):
        with pytest.raises(jn.JournalLocked, match="another process"):
            jn.Journal.open(run.run_dir, run.spec.name)
        r, client, _ = make_runner(run, out=lines)
        assert r.run() == 2
        assert not client.requests and "another process is writing" in lines[-1]
        assert records(run.run_dir) == []
    r, client, _ = make_runner(run)
    assert r.run() == 0  # the lock is released on close


def test_a_corrupt_journal_stops_the_cli(tmp_path, capsys):
    run = make_run(tmp_path, [block(arms=("whole",), later=0)])
    r, _, _ = make_runner(run)
    assert r.run() == 0
    path = run.run_dir / "journal.jsonl"
    lines = path.read_text(encoding="utf-8").split("\n")
    lines[2] = lines[2][:10]
    path.write_text("\n".join(lines), encoding="utf-8")
    before = path.read_bytes()
    assert cli.main(["run", "--run", str(run.run_dir), "--max-usd", "1", "--client", "fake"]) == 2
    assert "line 3: not a journal record" in capsys.readouterr().err
    assert path.read_bytes() == before


def _finished(recs):
    return Counter(jn.key_of(e.key) for e in of(recs, "session_end") if e.status in jn.FINISHED)


def _resume_and_check(run_dir: Path, all_keys, cut: bytes):
    (run_dir / "journal.jsonl").write_bytes(cut)
    before = jn.read(run_dir)
    st = jn.state(before)
    data = prep.load(run_dir)
    r, client, _ = make_runner(data)
    assert r.run() == 0
    after = jn.read(run_dir)
    assert [x.__dict__ for x in after[:len(before)]] == [x.__dict__ for x in before]
    new = after[len(before):]
    start = new[0]
    assert start.type == "run_start" and start.invocation == st.invocations + 1
    assert start.spent_before == st.spent_usd
    # exactly the unfinished sessions are run, each finished once over the whole journal
    started = [jn.key_of(x.key) for x in of(new, "session_start")]
    assert sorted(started) == sorted(set(all_keys) - set(st.finished))
    assert _finished(after) == Counter(all_keys)
    for x in of(new, "session_start"):
        assert x.session.endswith("/" + str(st.attempts.get(jn.key_of(x.key), 0)))
    stop = new[-1]
    assert stop.type == "run_stop" and stop.reason == "done" and stop.sessions_left == 0
    assert stop.spent_usd == pytest.approx(jn.state(after).spent_usd, rel=1e-12)
    return st, start


def test_resume_after_a_crash_at_every_record_boundary(tmp_path):
    run = make_run(tmp_path, [block(corpora=(QASPER_TRAIN, CQA_TRAIN), arms=("whole", "grep"), later=1)])
    r, _, _ = make_runner(run)
    assert r.run() == 0
    full = (run.run_dir / "journal.jsonl").read_bytes()
    lines = full.split(b"\n")[:-1]
    all_keys = [s.key for s in run.sessions]
    assert len(all_keys) == 4 and _finished(records(run.run_dir)) == Counter(all_keys)
    pristine = tmp_path / "pristine"
    shutil.copytree(run.run_dir, pristine)
    (pristine / "journal.jsonl").unlink()
    saw_unsettled = 0
    for k in range(len(lines) + 1):
        d = tmp_path / f"crash{k}"
        shutil.copytree(pristine, d)
        st, start = _resume_and_check(d, all_keys, b"".join(x + b"\n" for x in lines[:k]))
        assert start.repaired is None
        if k and json.loads(lines[k - 1])["type"] == "reserve":
            # a request was reserved and the process died: it counts as spent
            assert st.unsettled_usd == json.loads(lines[k - 1])["usd"] > 0
            saw_unsettled += 1
    assert saw_unsettled >= 10


def test_resume_after_a_crash_in_the_middle_of_a_line(tmp_path):
    run = make_run(tmp_path, [block(corpora=(QASPER_TRAIN,), arms=("whole", "nodes"), later=1)])
    r, _, _ = make_runner(run)
    assert r.run() == 0
    full = (run.run_dir / "journal.jsonl").read_bytes()
    lines = full.split(b"\n")[:-1]
    all_keys = [s.key for s in run.sessions]
    pristine = tmp_path / "pristine"
    shutil.copytree(run.run_dir, pristine)
    (pristine / "journal.jsonl").unlink()
    for k in range(1, len(lines)):
        half = lines[k][:len(lines[k]) // 2]
        d = tmp_path / f"cut{k}"
        shutil.copytree(pristine, d)
        _, start = _resume_and_check(d, all_keys, b"".join(x + b"\n" for x in lines[:k]) + half)
        assert start.repaired == {"dropped_bytes": len(half), "saved_to": "journal.tail.0"}
        assert (d / "journal.tail.0").read_bytes() == half
    # a whole last record without its newline is kept
    d = tmp_path / "nonewline"
    shutil.copytree(pristine, d)
    k = len(lines) // 2
    _, start = _resume_and_check(d, all_keys, b"".join(x + b"\n" for x in lines[:k]) + lines[k])
    assert start.repaired == {"newline_added": True}


def test_resume_state_counts(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole", "nodes"), later=1)])
    first, second = (s.key for s in run.sessions)
    # the first session starts cold, is requeued, and its second attempt fails at the later call
    client = FakeClient(clock=FakeClock(), faults=[
        Fault("cold", lambda i: i.purpose == "lookup" and i.call == 0, times=1),
        Fault("bad_request", lambda i: i.purpose == "later", times=1)])
    lines = []
    r, client, _ = make_runner(run, client, out=lines)
    assert r.run() == 3  # not everything finished, and a later invocation can retry it
    assert "1 unfinished sessions will be retried by the next invocation" in lines
    recs = records(run.run_dir)
    st = jn.state(recs)
    assert st.invocations == 1
    assert st.attempts == {first: 2, second: 1}
    assert st.ends == {first: ["cold_start", "error"], second: ["ok"]}
    assert set(st.finished) == {second}
    assert st.calls == len(of(recs, "call"))
    assert st.metered_usd == pytest.approx(sum(c.usd for c in of(recs, "call")), rel=1e-12)
    assert st.charged_usd == 0 and st.unsettled_usd == 0 and st.spent_usd == st.metered_usd
    assert of(recs, "run_stop")[0].reason == "done" and of(recs, "run_stop")[0].sessions_left == 1
    r2, client2, _ = make_runner(run)
    assert r2.run() == 0
    recs2 = records(run.run_dir)
    st2 = jn.state(recs2)
    assert st2.invocations == 2 and st2.attempts == {first: 3, second: 1}
    assert st2.ends[first] == ["cold_start", "error", "ok"] and set(st2.finished) == {first, second}
    assert [x.session.rsplit("/", 1)[1] for x in of(recs2, "session_start")] == ["0", "1", "0", "2"]
    # a session that used all its attempts is reported, and the run exits 2
    run3 = make_run(tmp_path, [block(arms=("whole",), later=1)], run_dir="run3")
    for _ in range(3):
        bad = FakeClient(clock=FakeClock(), faults=[Fault("bad_request", lambda i: i.purpose == "later")])
        r3, _, _ = make_runner(run3, bad)
        code = r3.run()
    assert code == 2
    r4, client4, _ = make_runner(run3)
    assert r4.run() == 2 and not client4.requests
    assert jn.state(records(run3.run_dir)).ends[run3.sessions[0].key] == ["error"] * 3
