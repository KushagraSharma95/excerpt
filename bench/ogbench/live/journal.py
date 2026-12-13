"""The run journal: one append-only JSON Lines file per run directory.

The journal is the contract with the analysis stage. Every record has
`type`, `ts` (UTC, ISO 8601) and `run`; the fields of each type are the
dataclasses below. One process writes a journal at a time (a lock file); lines
are written whole and flushed, and the file is fsynced at every `session_end`
and `run_stop`. `read` tolerates a truncated last line, which a crash in the
middle of a write leaves behind; opening a journal for writing cuts such a
line off (keeping its bytes in a side file) before anything is appended.
"""
from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, field, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple, Type

try:  # POSIX advisory locks; elsewhere an exclusive lock file
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None  # type: ignore[assignment]

JOURNAL = "journal.jsonl"
LOCK = "journal.lock"
FINISHED = ("ok", "refusal", "truncated", "tool_cap", "unexpected_stop")
RETRIED = ("cold_start", "error", "budget")
STATUSES = FINISHED + RETRIED
STOP_REASONS = ("done", "budget", "deadline", "rate_limit", "fatal")
PURPOSES = ("lookup", "later", "warmup", "keepalive")


class JournalError(Exception):
    """The journal is unreadable, or locked by another writer."""


class JournalLocked(JournalError):
    pass


@dataclass
class Record:
    type: str
    ts: str
    run: str
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RunStart(Record):
    spec_sha256: Optional[str] = None
    stage: Optional[str] = None
    client: Optional[str] = None
    base_url: Optional[str] = None
    api_version: Optional[str] = None
    prices: Optional[Dict[str, Any]] = None
    cap_usd: Optional[float] = None
    workers: Optional[int] = None
    code: Optional[Dict[str, Any]] = None
    python: Optional[str] = None
    invocation: Optional[int] = None
    counts: Optional[str] = None
    selection: Optional[Dict[str, Any]] = None
    max_seconds: Optional[float] = None
    spent_before: Optional[float] = None
    repaired: Optional[Dict[str, Any]] = None


@dataclass
class Prefix(Record):
    model: Optional[str] = None
    context: Optional[int] = None
    family: Optional[str] = None
    prefix_tokens: Optional[int] = None
    source: Optional[str] = None  # warmup, count_tokens or estimate


@dataclass
class Reserve(Record):
    rid: Optional[str] = None
    session: Optional[str] = None
    purpose: Optional[str] = None
    index: Optional[int] = None
    later_index: Optional[int] = None
    model: Optional[str] = None
    usd: Optional[float] = None
    prompt_bound: Optional[int] = None  # the prompt tokens the worst case allowed for


@dataclass
class SessionStart(Record):
    session: Optional[str] = None
    key: Optional[Dict[str, Any]] = None
    nonce: Optional[str] = None
    path: Optional[str] = None
    file_tokens_est: Optional[int] = None


@dataclass
class Call(Record):
    rid: Optional[str] = None
    session: Optional[str] = None
    purpose: Optional[str] = None
    index: Optional[int] = None
    later_index: Optional[int] = None
    model: Optional[str] = None
    key: Optional[Dict[str, Any]] = None
    request_id: Optional[str] = None
    stop_reason: Optional[str] = None
    usage: Optional[Dict[str, Any]] = None
    prompt_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    units: Optional[float] = None
    usd: Optional[float] = None
    tier_factor: Optional[float] = None
    latency_s: Optional[float] = None
    expected_read: Optional[int] = None
    cache_ok: Optional[bool] = None
    flags: Optional[List[str]] = None
    blocks: Optional[List[Dict[str, Any]]] = None
    content: Optional[List[Dict[str, Any]]] = None


@dataclass
class CallError(Record):
    rid: Optional[str] = None
    session: Optional[str] = None
    purpose: Optional[str] = None
    index: Optional[int] = None
    later_index: Optional[int] = None
    model: Optional[str] = None
    key: Optional[Dict[str, Any]] = None
    kind: Optional[str] = None
    status: Optional[int] = None
    request_id: Optional[str] = None
    message: Optional[str] = None
    retry_after: Optional[float] = None
    retry: Optional[bool] = None
    charged_usd: Optional[float] = None
    latency_s: Optional[float] = None


@dataclass
class Tool(Record):
    session: Optional[str] = None
    call_index: Optional[int] = None
    message_index: Optional[int] = None
    phase: Optional[str] = None
    later_index: Optional[int] = None
    tool_use_id: Optional[str] = None
    name: Optional[str] = None
    input: Any = None
    error: Optional[bool] = None
    result_tokens_est: Optional[int] = None
    result_chars: Optional[int] = None
    result_sha256: Optional[str] = None
    meta: Optional[Dict[str, Any]] = None


@dataclass
class SessionEnd(Record):
    session: Optional[str] = None
    key: Optional[Dict[str, Any]] = None
    status: Optional[str] = None
    answer: Optional[str] = None
    calls: Optional[int] = None
    lookup_calls: Optional[int] = None
    tool_messages: Optional[int] = None
    later_done: Optional[int] = None
    later_tool_calls: Optional[int] = None
    usd: Optional[float] = None
    usd_lookup: Optional[float] = None
    evidence: Optional[Dict[str, Any]] = None
    first_tokens_est: Optional[int] = None
    delivered_tokens_est: Optional[int] = None
    error: Optional[str] = None


@dataclass
class RunStop(Record):
    reason: Optional[str] = None
    detail: Optional[str] = None
    spent_usd: Optional[float] = None
    spent_this_run: Optional[float] = None
    sessions_done: Optional[int] = None
    sessions_left: Optional[int] = None


TYPES: Dict[str, Type[Record]] = {
    "run_start": RunStart, "prefix": Prefix, "reserve": Reserve, "session_start": SessionStart,
    "call": Call, "call_error": CallError, "tool": Tool, "session_end": SessionEnd,
    "run_stop": RunStop,
}
_BASE = {"type", "ts", "run", "extra"}
FIELDS: Dict[str, Tuple[str, ...]] = {
    t: tuple(f.name for f in fields(c) if f.name not in _BASE) for t, c in TYPES.items()}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def to_record(obj: dict) -> Record:
    """A parsed journal line as its typed record; unknown keys go to `extra`."""
    rtype = obj.get("type")
    cls = TYPES.get(rtype, Record) if isinstance(rtype, str) else Record
    known = set(FIELDS.get(rtype, ())) if cls is not Record else set()
    kwargs = {k: v for k, v in obj.items() if k in known}
    extra = {k: v for k, v in obj.items() if k not in known and k not in _BASE}
    return cls(type=str(rtype), ts=str(obj.get("ts")), run=str(obj.get("run")), extra=extra, **kwargs)


def read(path: Path) -> List[Record]:
    """Every record of a journal, in order. A truncated last line is ignored."""
    path = Path(path)
    if path.is_dir():
        path = path / JOURNAL
    if not path.exists():
        return []
    data = path.read_bytes()
    lines = data.split(b"\n")
    out: List[Record] = []
    for n, raw in enumerate(lines, 1):
        if not raw.strip():
            continue
        last = n == len(lines)  # no newline after it
        try:
            obj = json.loads(raw.decode("utf-8"))
            if not isinstance(obj, dict):
                raise ValueError("not an object")
        except (ValueError, UnicodeDecodeError) as e:
            if last:
                break  # a crash in the middle of the last write
            raise JournalError(f"{path}: line {n}: not a journal record ({e})") from None
        out.append(to_record(obj))
    return out


def _repair(path: Path) -> Optional[Dict[str, Any]]:
    """Make the file end on a whole line before appending. Returns what was done, or None."""
    if not path.exists():
        return None
    data = path.read_bytes()
    if not data or data.endswith(b"\n"):
        return None
    cut = data.rfind(b"\n") + 1
    tail = data[cut:]
    try:
        complete = isinstance(json.loads(tail.decode("utf-8")), dict)
    except (ValueError, UnicodeDecodeError):
        complete = False
    if complete:
        with open(path, "ab") as f:
            f.write(b"\n")
            f.flush()
            os.fsync(f.fileno())
        return {"newline_added": True}
    n = 0
    while (path.parent / f"journal.tail.{n}").exists():
        n += 1
    side = path.parent / f"journal.tail.{n}"
    side.write_bytes(tail)
    with open(path, "r+b") as f:
        f.truncate(cut)
        f.flush()
        os.fsync(f.fileno())
    return {"dropped_bytes": len(tail), "saved_to": side.name}


class Journal:
    """The writer. Open it with `Journal.open(run_dir, run)`; close it when done."""

    def __init__(self, run_dir: Path, run: str, lock_fd: int, repaired: Optional[Dict[str, Any]]):
        self.run_dir = Path(run_dir)
        self.path = self.run_dir / JOURNAL
        self.run = run
        self.repaired = repaired
        self._lock_fd = lock_fd
        self._lock = threading.Lock()
        self._f = open(self.path, "ab")
        self.closed = False

    @classmethod
    def open(cls, run_dir: Path, run: str) -> "Journal":
        run_dir = Path(run_dir)
        lock_path = run_dir / LOCK
        fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o644)
        try:
            if fcntl is not None:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    raise JournalLocked(f"{run_dir}: another process is writing this journal "
                                        f"({LOCK} is locked)") from None
            else:  # pragma: no cover
                os.close(fd)
                try:
                    fd = os.open(str(lock_path) + ".excl", os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o644)
                except FileExistsError:
                    raise JournalLocked(f"{run_dir}: another process is writing this journal") from None
            repaired = _repair(run_dir / JOURNAL)
            return cls(run_dir, run, fd, repaired)
        except BaseException:
            try:
                os.close(fd)
            except OSError:
                pass
            raise

    def write(self, rtype: str, **values: Any) -> dict:
        """Append one record. Field names are checked against the record type."""
        allowed = FIELDS.get(rtype)
        if allowed is None:
            raise ValueError(f"unknown record type {rtype!r}")
        unknown = sorted(set(values) - set(allowed))
        if unknown:
            raise ValueError(f"{rtype}: unknown fields {unknown}")
        rec: Dict[str, Any] = {"type": rtype, "ts": now_iso(), "run": self.run}
        rec.update(values)
        line = json.dumps(rec, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"
        data = line.encode("utf-8")
        with self._lock:
            if self.closed:
                raise JournalError("journal is closed")
            self._f.write(data)
            self._f.flush()
            if rtype in ("session_end", "run_stop"):
                os.fsync(self._f.fileno())
        return rec

    def close(self) -> None:
        with self._lock:
            if self.closed:
                return
            self.closed = True
            self._f.flush()
            os.fsync(self._f.fileno())
            self._f.close()
            if fcntl is None:  # pragma: no cover
                os.close(self._lock_fd)
                os.unlink(str(self.run_dir / LOCK) + ".excl")
            else:
                fcntl.flock(self._lock_fd, fcntl.LOCK_UN)
                os.close(self._lock_fd)

    def __enter__(self) -> "Journal":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


# ---------------------------------------------------------------- resume state

Key = Tuple[str, str, str, str, int]  # (block, dataset, qid, arm, repeat)


def key_of(key: Dict[str, Any]) -> Key:
    return (key["block"], key["dataset"], key["qid"], key["arm"], int(key["repeat"]))


@dataclass
class State:
    """What earlier invocations left: finished sessions, attempts and spend."""

    finished: Dict[Key, SessionEnd] = field(default_factory=dict)
    attempts: Dict[Key, int] = field(default_factory=dict)
    ends: Dict[Key, List[str]] = field(default_factory=dict)  # statuses of every ended attempt
    spent_usd: float = 0.0
    metered_usd: float = 0.0
    charged_usd: float = 0.0
    unsettled_usd: float = 0.0
    invocations: int = 0
    calls: int = 0

    @property
    def spent(self) -> float:
        return self.spent_usd


def state(records: Iterable[Record]) -> State:
    """Resume state. Spend is metered calls, charged errors, and reservations never settled."""
    from fractions import Fraction

    st = State()
    keys: Dict[str, Key] = {}
    reserved: Dict[str, Fraction] = {}
    settled = set()
    metered = charged = Fraction(0)
    for r in records:
        if isinstance(r, RunStart):
            st.invocations += 1
        elif isinstance(r, SessionStart) and r.key:
            k = key_of(r.key)
            keys[r.session or ""] = k
            st.attempts[k] = st.attempts.get(k, 0) + 1
        elif isinstance(r, SessionEnd):
            k = key_of(r.key) if r.key else keys.get(r.session or "")
            if k is None:
                continue
            st.ends.setdefault(k, []).append(r.status or "")
            if r.status in FINISHED and k not in st.finished:
                st.finished[k] = r
        elif isinstance(r, Reserve) and r.rid:
            reserved[r.rid] = Fraction(r.usd or 0)
        elif isinstance(r, Call):
            st.calls += 1
            metered += Fraction(r.usd or 0)
            if r.rid:
                settled.add(r.rid)
        elif isinstance(r, CallError):
            charged += Fraction(r.charged_usd or 0)
            if r.rid:
                settled.add(r.rid)
    unsettled = sum((v for rid, v in reserved.items() if rid not in settled), Fraction(0))
    st.metered_usd, st.charged_usd, st.unsettled_usd = float(metered), float(charged), float(unsettled)
    st.spent_usd = float(metered + charged + unsettled)
    return st
