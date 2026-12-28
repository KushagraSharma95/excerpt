"""The run journal: append-only JSON lines, one writer at a time, and a tolerant reader.

`<run_dir>/journal.jsonl` holds the record types `run_start`, `session` and
`run_stop`, and in protocol cc-2 also `warmup`, a session that no plan
counts. Every line goes through the key rule and the value scrub of
`stream.redact`, is written whole as ASCII JSON, flushed and fsynced. A lock
file, `<run_dir>/journal.lock`, created exclusively and holding the writer's
pid and that process's start time, keeps a second writer out; it is removed
on close. A lock whose process is gone (or whose pid now belongs to another
process) is stale: it is reported and never removed automatically (`cc run
--break-lock` removes it). While a session runs, `<run_dir>/agent.pgid` holds
the agent's process group id. A crash can leave a torn last line: the reader
drops it and says so, and the next writer moves it to `journal.tail.N`
before appending.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .stream import redact

JOURNAL = "journal.jsonl"
LOCK = "journal.lock"
PGID = "agent.pgid"
TYPES = ("run_start", "session", "run_stop", "warmup")
SESSION_TYPES = ("session", "warmup")  # the records of sessions that ran, and were spent
PS = "/bin/ps"


class JournalError(Exception):
    """The journal is unreadable or locked."""


class JournalLocked(JournalError):
    pass


def now() -> str:
    """The current UTC time as an ISO string with seconds, for example `2026-12-14T09:30:00Z`."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def process_start(pid: int) -> str:
    """The start time of a process as `ps -o lstart=` prints it; "" when that fails."""
    try:
        done = subprocess.run([PS, "-o", "lstart=", "-p", str(pid)], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""
    return " ".join(done.stdout.split()) if done.returncode == 0 else ""


def lock_info(run_dir: Path) -> Optional[Tuple[Optional[int], str]]:
    """(pid, start time) written in the lock file; None when there is no lock. Unreadable parts are None and ""."""
    try:
        lines = (Path(run_dir) / LOCK).read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return None
    pid = int(lines[0].strip()) if lines and lines[0].strip().isdigit() else None
    return pid, lines[1].strip() if len(lines) > 1 else ""


def lock_holder(run_dir: Path) -> Optional[int]:
    """The pid written in the lock file; None when there is no lock or it holds no pid."""
    info = lock_info(run_dir)
    return info[0] if info else None


def _exists(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _live(info: Tuple[Optional[int], str]) -> bool:
    """Whether a lock's process is running: the pid exists and its start time is the recorded one
    (or one of the two is unknown)."""
    pid, started = info
    if pid is None or not _exists(pid):
        return False
    current = process_start(pid)
    return not started or not current or current == started


def agent_group(run_dir: Path) -> Optional[Dict[str, Any]]:
    """The agent's process group named in `agent.pgid`: its id, whether a process of it is alive, and
    the command that stops it; None without the file. Nothing is signalled but the check."""
    try:
        text = (Path(run_dir) / PGID).read_text(encoding="ascii", errors="replace").strip()
    except FileNotFoundError:
        return None
    if not text.isdigit() or int(text) <= 1:
        return {"pgid": None, "alive": None, "stop_command": None}
    pgid = int(text)
    try:
        os.killpg(pgid, 0)
        alive = True
    except ProcessLookupError:
        alive = False
    except PermissionError:
        alive = True
    return {"pgid": pgid, "alive": alive, "stop_command": f"kill -TERM -- -{pgid}"}


def describe_group(run_dir: Path) -> str:
    """A sentence about the agent's process group left in `agent.pgid`, or "" when there is none."""
    group = agent_group(run_dir)
    if group is None:
        return ""
    if group["pgid"] is None:
        return f" {Path(run_dir) / PGID} holds no process group id."
    if group["alive"]:
        return (f" The agent's process group {group['pgid']} still has a live process; stop it with "
                f"`{group['stop_command']}`.")
    return f" The agent's process group {group['pgid']} has no live process."


def _last_resort(run_dir: Path) -> str:
    return f" As the last resort, remove {Path(run_dir) / LOCK} by hand."


def describe_lock(run_dir: Path) -> str:
    """One line about an existing lock: held by a running process, or stale; ends naming the lock file."""
    info = lock_info(run_dir) or (None, "")
    lock = Path(run_dir) / LOCK
    who = f"process {info[0]}" if info[0] is not None else "an unknown process"
    if _live(info):
        text = f"{lock} is held by {who}, which is running."
    else:
        text = (f"{lock} is a stale lock left by {who}, which is not running (or its pid now belongs to another "
                f"process); remove it with `cc run --break-lock`.")
    return text + describe_group(run_dir) + _last_resort(run_dir)


def break_lock(run_dir: Path) -> str:
    """Remove a stale lock and say what was removed; refuses while its process is running."""
    lock = Path(run_dir) / LOCK
    info = lock_info(run_dir)
    if info is None:
        return f"no lock in {run_dir}"
    who = f"process {info[0]}" if info[0] is not None else "an unknown process"
    if _live(info):
        raise JournalError(f"{lock} is held by {who}, which is running; stop it first."
                           + describe_group(run_dir) + _last_resort(run_dir))
    lock.unlink()
    group = describe_group(run_dir)
    return f"removed the stale lock of {who}" + ("." + group if group else "")


def pending_stop(records: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The stop that needs an answer before the next run, as {"reason", "ts"}, or None.

    A `run_stop` with `needs_ack`, or a record of a session (a warm-up
    included) with status `guard` or `record_error` or with the flag
    `cwd_changed` whose run_stop is missing, is pending until a `run_start`,
    or a `run_stop` that carries `acked`, follows it.
    """
    pending: Optional[Dict[str, Any]] = None
    for r in records:
        kind = r.get("type")
        if kind == "run_start" or (kind == "run_stop" and r.get("acked") is not None and not r.get("needs_ack")):
            pending = None
        if kind == "run_stop" and r.get("needs_ack") is True:
            pending = {"reason": str(r.get("reason")), "ts": r.get("ts")}
        elif kind in SESSION_TYPES:
            stop = r.get("stop") if isinstance(r.get("stop"), dict) else {}
            reason = f"stop:{stop.get('reason')}" \
                if r.get("status") == "guard" and stop.get("reason") != "cwd_changed" else \
                "cwd_changed" if "cwd_changed" in (r.get("flags") or []) else \
                "record_error" if r.get("status") == "record_error" else None
            if reason is not None:
                pending = {"reason": reason, "ts": r.get("ts")}
    return pending


def _repair(path: Path) -> Optional[Dict[str, Any]]:
    """Make the journal end on a whole line before appending; returns what was done, or None."""
    if not path.exists():
        return None
    data = path.read_bytes()
    if not data or data.endswith(b"\n"):
        return None
    cut = data.rfind(b"\n") + 1
    tail = data[cut:]
    if _record(tail) is not None:
        with open(path, "ab") as f:
            f.write(b"\n")
            f.flush()
            os.fsync(f.fileno())
        return {"newline_added": True}
    n = 0
    while (path.parent / f"journal.tail.{n}").exists():
        n += 1
    (path.parent / f"journal.tail.{n}").write_bytes(tail)
    with open(path, "r+b") as f:
        f.truncate(cut)
        f.flush()
        os.fsync(f.fileno())
    return {"dropped_bytes": len(tail), "saved_to": f"journal.tail.{n}"}


def _record(raw: bytes) -> Optional[Dict[str, Any]]:
    """A journal record from one line's bytes, or None when the line is not one."""
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    return obj if isinstance(obj, dict) and obj.get("type") in TYPES else None


class Journal:
    """The writer: `Journal.open(run_dir)`, then `write(record)` per record, then `close()`."""

    def __init__(self, run_dir: Path, repaired: Optional[Dict[str, Any]]):
        self.run_dir = Path(run_dir)
        self.path = self.run_dir / JOURNAL
        self.repaired = repaired
        self._f = open(self.path, "ab")
        self.closed = False

    @classmethod
    def open(cls, run_dir: Path) -> "Journal":
        """Take the lock (JournalLocked if another process holds it, or left it) and open for appending."""
        run_dir = Path(run_dir)
        try:
            fd = os.open(str(run_dir / LOCK), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            raise JournalLocked(describe_lock(run_dir)) from None
        try:
            os.write(fd, f"{os.getpid()}\n{process_start(os.getpid())}\n".encode("ascii", errors="replace"))
            os.fsync(fd)
        finally:
            os.close(fd)
        try:
            return cls(run_dir, _repair(run_dir / JOURNAL))
        except BaseException:
            (run_dir / LOCK).unlink()
            raise

    def write(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """Append one record (with `ts` added, through `stream.redact`) as a whole, fsynced ASCII line;
        returns what was written."""
        if self.closed:
            raise JournalError("the journal is closed")
        if record.get("type") not in TYPES:
            raise ValueError(f"unknown record type {record.get('type')!r}")
        rec = redact(dict(record, ts=now()))
        data = (json.dumps(rec, ensure_ascii=True, allow_nan=False, separators=(",", ":")) + "\n").encode("ascii")
        self._f.write(data)
        self._f.flush()
        os.fsync(self._f.fileno())
        return rec

    def close(self) -> None:
        """Close the file and remove the lock if it is still this process's."""
        if self.closed:
            return
        self.closed = True
        self._f.close()
        if lock_holder(self.run_dir) == os.getpid():
            (self.run_dir / LOCK).unlink()

    def __enter__(self) -> "Journal":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def read(run_dir: Path) -> Tuple[List[Dict[str, Any]], List[str]]:
    """(records, notes) of a run's journal; no journal gives ([], []).

    A torn last line (one that does not end in a newline and is not a
    record) is dropped with a note. Any other line that is not a record
    raises JournalError naming its line number.
    """
    path = Path(run_dir) / JOURNAL
    if not path.exists():
        return [], []
    data = path.read_bytes()
    lines = data.split(b"\n")
    records: List[Dict[str, Any]] = []
    notes: List[str] = []
    for n, raw in enumerate(lines, 1):
        if not raw.strip():
            continue
        rec = _record(raw)
        if rec is None:
            if n == len(lines):  # no newline after it: a write cut short
                notes.append(f"dropped a torn last line ({len(raw)} bytes) at line {n}")
                break
            raise JournalError(f"{path}: line {n} is not a journal record")
        records.append(rec)
    return records, notes


def state(records: List[Dict[str, Any]]) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """Per (qid, arm): attempts made, the highest attempt number, error or timeout attempts, final status.

    `final` is the status of the first session record marked final, or None.
    """
    out: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for r in records:
        if r.get("type") != "session" or not isinstance(r.get("key"), dict):
            continue
        k = (r["key"].get("qid"), r["key"].get("arm"))
        s = out.setdefault(k, {"attempts": 0, "last_attempt": 0, "failures": 0, "final": None})
        s["attempts"] += 1
        if isinstance(r.get("attempt"), int):
            s["last_attempt"] = max(s["last_attempt"], r["attempt"])
        if r.get("status") in ("error", "timeout"):
            s["failures"] += 1
        if r.get("final") is True and s["final"] is None:
            s["final"] = r.get("status")
    return out


def session_usd(record: Dict[str, Any]) -> float:
    """What one session (a warm-up included) spent in USD: its record's `price.usd` (the bench's list prices of the
    main-loop calls and of the priced side calls), or 0 for a record without a priced `usd`."""
    price = record.get("price")
    usd = price.get("usd") if isinstance(price, dict) else None
    if isinstance(usd, (int, float)) and not isinstance(usd, bool) and math.isfinite(usd):
        return float(usd)
    return 0.0


def spend(records: List[Dict[str, Any]]) -> float:
    """A run's spend in USD: `session_usd` of every session record (every attempt, final or not, of every
    invocation) and of every warm-up, added up one by one in the journal's order. The runner adds each new record's to
    the spend it read at its start in the same way, so both give the same number."""
    total = 0.0
    for r in records:
        if r.get("type") in SESSION_TYPES:
            total += session_usd(r)
    return total
