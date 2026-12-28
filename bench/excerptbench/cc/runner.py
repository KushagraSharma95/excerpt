"""Runs a plan: one agent process per session, guarded, journaled and resumable.

For each planned session that the journal does not show as finished, the
runner writes the session's files, starts the agent with the locked-down
command line and the clean environment, reads its output stream line by
line (keeping every line, redacted, in a raw file), and stops the whole run
at once when the parser reports a guard decision. However a session ends,
the agent's whole process group is reaped. The runner then reads the tool
server's log, checks that the agent showed the model exactly what the
server returned, judges what was delivered against the question's
evidence, scores the answer, prices the calls, and journals one `session`
record.

A run that ends on a guard decision during a session, on a version change
or on a record that could not be written needs an answer: the next run
refuses to start until `ack` names that stop.

A plan of the kinds main and secondary runs only with the predictions made
for it before (`predictions`, a directory of `cc predict`) from parameters
of its own instruction variant, and no other plan takes them; a plan with a
`source` (a study plan) must have the document sizes the offline stage
counts. Both are checked before anything is written. A run is resumed only
with the predictions it started with: every `run_start` of the journal must
carry this invocation's manifest SHA-256 (or none, without predictions),
which is checked before this invocation writes a record. With `stop_at`, the
run stops like at its limit once the last weekly rate-limit reading of a
session is at or over that ceiling; with `stop_at_usd`, once the run's
spend (`journal.spend`, every session record of the run directory) is at or
over that many USD. Both are checked before every attempt, the weekly
ceiling first.

A plan of protocol cc-2 runs in the same way, with what `installed` adds: a
lists file, the hash of the plan, arms whose document is a real file, and
warm-up sessions.

Exit codes: 0 when the plan is complete, the limit was reached or a
ceiling (weekly or spending) was met, 3 on a guard stop (preflight and, in
cc-2, a changed folder included), 4 on two final errors in a row (in cc-2
also on a warm-up that failed twice), 5 when the agent's version changed, 6
when a session record could not be written, 130 on Ctrl-C, 143 on SIGTERM,
129 on SIGHUP.
"""
from __future__ import annotations

import contextlib
import json
import math
import os
import platform
import re
import select
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

from .. import datasets
from ..datasets import Doc, Question, Split
from ..files import InputError
from ..live import meter
from ..live import prompts as live_prompts
from ..live.tools import Workspace
from ..readers import Prepared
from . import command, guard, journal, score, stream
from . import plan as plans
from .folder import Folder
from .spec import (INSTRUCTION_VARIANTS, PROTOCOL_2, TOOL_NAMES, Config, PriceError, canonical, config_hash, profile,
                   validate)

SERVE = Path(__file__).resolve().parent / "serve.py"
FINAL = ("ok", "no_final_line", "max_turns", "budget")  # never run again
CWD_CHANGED = "cwd_changed"  # the flag and the stop of a session that changed `files_cwd` (cc-2)
RETRIED = ("error", "timeout")  # run again up to `retries` more times, then final as they are
GRACE_S = 5.0
EMPTY_WAIT_S = 0.5
KILL_WAIT_S = 2.0
DRAIN_S = 1.0
POLL_S = 0.05
STDERR_CHARS = 4000
STDERR_BUFFER = 65536
STOP_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
# run_stop reason and exit code of each signal.
SIGNAL_STOPS = {signal.SIGINT: ("interrupted", 130), signal.SIGTERM: ("signal:TERM", 143),
                signal.SIGHUP: ("signal:HUP", 129)}
_VERSION = re.compile(r"^\s*(\d+(?:\.\d+)+)")


class PrepareError(InputError):
    """The run directory or the inputs do not fit the plan."""


class StopNotAcknowledged(InputError):
    """The last run ended on a stop that needs an answer, and `ack` does not name it."""


class Interrupted(KeyboardInterrupt):
    """SIGINT, SIGTERM or SIGHUP reached the runner."""

    def __init__(self, signum: int):
        super().__init__(signum)
        self.signum = signum


@dataclass(frozen=True)
class Timing:
    """The time limit of one session, and the wait between escalating signals."""

    timeout_s: float
    grace_s: float = GRACE_S


@dataclass
class Inputs:
    """What the sessions of a plan need: questions, documents, prepared documents, evidence items."""

    questions: Dict[str, Question]
    docs: Dict[str, Doc]
    prepared: Dict[str, Prepared]
    items: Dict[str, Optional[datasets.Item]]


@dataclass
class AgentRun:
    """How one agent process ended."""

    exit_code: Optional[int]
    timed_out: bool
    interrupted: bool
    stderr: str
    lingered: bool = False  # the result came, then the agent did not exit in time
    survivors: bool = False  # a process of the agent's group outlived the reaping
    signum: Optional[int] = None  # the signal that interrupted the session
    changed: Tuple[str, ...] = ()  # cc-2: what the session left changed in `files_cwd` (`folder.Folder.check`)


@dataclass
class Launch:
    """One session that is ready to start."""

    argv: List[str]
    env: Dict[str, str]
    cwd: str
    parser: stream.Parser
    sdir: Path  # the session's own directory
    folder: Optional[Folder] = None  # cc-2: the folder that holds the document as a real file while the agent runs
    document: Tuple[str, str] = ("", "")  # the document's path in that folder, and its text


# ---------------------------------------------------------------- preparing the run directory

def _put(path: Path, text: str) -> None:
    """Write a file once; on later invocations its content must be the same (PrepareError otherwise)."""
    data = text.encode("utf-8")
    if path.exists():
        if path.read_bytes() != data:
            raise PrepareError(f"{path} differs from this invocation's; use a new run directory")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def offline_size(doc: Doc) -> int:
    """A document's size as the offline stage counts it: `readers.Prepared(doc).file_tokens`."""
    return Prepared(doc).file_tokens


def check_data(plan: Dict[str, Any], split: Split, sizes: bool = False) -> int:
    """Check a plan against the data and return the number of its documents. PrepareError names the first
    mismatch: a plan for another data set or split, or a question that is not in the data with the plan's
    document. With `sizes`, every session's integer file_tokens must also be the size of its document as the
    offline stage counts it (`offline_size`)."""
    if (split.dataset, split.split) != (plan["dataset"], plan["split"]):
        raise PrepareError(f"the plan is for {plan['dataset']} {plan['split']}, the data is {split.dataset} "
                           f"{split.split}")
    questions = {q.qid: q for q in split.questions}
    size: Dict[str, int] = {}
    for s in plan["sessions"]:
        q = questions.get(s["qid"])
        if q is None or q.doc_id != s["doc_id"] or s["doc_id"] not in split.docs:
            raise PrepareError(f"question {s['qid']} with document {s['doc_id']} is not in the data")
        planned = s["file_tokens"]
        if sizes and isinstance(planned, int) and not isinstance(planned, bool):
            if s["doc_id"] not in size:
                size[s["doc_id"]] = offline_size(split.docs[s["doc_id"]])
            if planned != size[s["doc_id"]]:
                raise PrepareError(f"session {s['n']}: document {s['doc_id']} has {size[s['doc_id']]} tokens as "
                                   f"the offline stage counts them; the plan says {planned}")
    return len({s["doc_id"] for s in plan["sessions"]})


def prepare_run(run_dir: Path, config: Config, plan: Dict[str, Any], split: Split) -> Inputs:
    """Write (or check) `config.json`, `plan.json` and `docs/<path>`; build what judging and scoring need.

    Idempotent and content-checked: a file written by an earlier invocation
    must be byte for byte what this one would write.
    """
    check_data(plan, split)
    if plan["model"] != config.model:
        raise PrepareError(f"the plan is for {plan['model']}, the config runs {config.model}")
    questions = {q.qid: q for q in split.questions}
    for s in plan["sessions"]:
        if isinstance(s["file_tokens"], int) and s["file_tokens"] > config.max_file_tokens:
            raise PrepareError(f"document {s['doc_id']} has {s['file_tokens']} tokens, over max_file_tokens")
    _put(run_dir / "config.json", config.to_json() + "\n")
    _put(run_dir / "plan.json", plans.dumps(plan))
    docs: Dict[str, Doc] = {}
    prepared: Dict[str, Prepared] = {}
    items: Dict[str, Optional[datasets.Item]] = {}
    for s in plan["sessions"]:
        doc = split.docs[s["doc_id"]]
        if doc.doc_id not in docs:
            docs[doc.doc_id] = doc
            _put(run_dir / "docs" / live_prompts.doc_path(plan["dataset"], doc.doc_id), doc.markdown)
            prepared[doc.doc_id] = Prepared(doc)
        if s["qid"] not in items:
            items[s["qid"]] = datasets.prepare(questions[s["qid"]], datasets.canon(doc.markdown))[0]
    return Inputs({s["qid"]: questions[s["qid"]] for s in plan["sessions"]}, docs, prepared, items)


def server_files(config: Config, sdir: Path, arm: str, path: str, doc: Doc, markdown_file: str) -> str:
    """Write what the study's tool server needs for one session into its directory, `session.json` and `mcp.json`;
    returns the path of the MCP configuration."""
    (sdir / "session.json").write_text(json.dumps({
        "arm": arm, "path": path, "doc_id": doc.doc_id, "title": doc.title,
        "markdown_file": markdown_file, "log": str(sdir / "tool-log.jsonl")},
        indent=1, ensure_ascii=True) + "\n", encoding="utf-8")
    (sdir / "mcp.json").write_text(json.dumps(command.mcp_config(config, str(SERVE), str(sdir / "session.json")),
                                              indent=1, ensure_ascii=True) + "\n", encoding="utf-8")
    return str(sdir / "mcp.json")


# ---------------------------------------------------------------- one agent process

def _group_empty(pgid: int) -> bool:
    """Whether no process is left in a process group (a group we may not signal counts as empty)."""
    try:
        os.killpg(pgid, 0)
    except (ProcessLookupError, PermissionError):
        return True
    return False


def _signal_group(pgid: int, sig: int) -> None:
    try:
        os.killpg(pgid, sig)
    except (ProcessLookupError, PermissionError):
        pass


def _wait_empty(proc: subprocess.Popen, seconds: float) -> bool:
    """Wait up to `seconds` for the agent's group to empty, collecting the agent's exit status on the way."""
    deadline = time.monotonic() + seconds
    while True:
        proc.poll()
        if _group_empty(proc.pid):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.02)


def reap(proc: subprocess.Popen, grace_s: float, first: Optional[int] = None) -> bool:
    """Leave no process of the agent's group alive; True when the group is empty at the end.

    Without `first`: wait up to EMPTY_WAIT_S for the group to empty on its
    own. With `first` SIGINT (the time limit): send it and wait `grace_s`.
    Then SIGTERM to the group, wait `grace_s`, SIGKILL, wait KILL_WAIT_S.
    Each step is skipped once the group is empty, and the steps go on
    whether or not the group's leader has exited. SIGINT, SIGTERM and SIGHUP
    are blocked meanwhile, so an interrupt cannot cut it short.
    """
    old = signal.pthread_sigmask(signal.SIG_BLOCK, STOP_SIGNALS)
    try:
        steps: List[Tuple[Optional[int], float]] = [(None, EMPTY_WAIT_S)] if first is None else []
        if first == signal.SIGINT:
            steps.append((signal.SIGINT, grace_s))
        steps += [(signal.SIGTERM, grace_s), (signal.SIGKILL, KILL_WAIT_S)]
        for sig, wait in steps:
            if _wait_empty(proc, 0):
                return True
            if sig is not None:
                _signal_group(proc.pid, sig)
            if _wait_empty(proc, wait):
                return True
        return False
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old)


def pending_signal() -> Optional[int]:
    """A blocked SIGINT, SIGTERM or SIGHUP that is waiting, taken off the queue; None when there is none."""
    waiting = signal.sigpending() & set(STOP_SIGNALS)
    return int(signal.sigwait(waiting)) if waiting else None


def _unblock() -> None:
    """In the agent's process, before it starts: the runner's blocked signals reach the agent normally."""
    signal.pthread_sigmask(signal.SIG_UNBLOCK, STOP_SIGNALS)


class _Pipes:
    """The agent's stdout, split into lines, and its stderr (the last STDERR_BUFFER bytes), read without blocking."""

    def __init__(self, proc: subprocess.Popen):
        self.out = proc.stdout.fileno()
        self.err_fd = proc.stderr.fileno()
        self.open = [self.out, self.err_fd]
        self.buf = b""
        self.err = bytearray()

    def lines(self, wait: float) -> List[bytes]:
        """The complete stdout lines that arrive within `wait` seconds (at the end, the rest of the last one)."""
        if not self.open:
            time.sleep(wait)
            return []
        out: List[bytes] = []
        for fd in select.select(self.open, [], [], wait)[0]:
            chunk = os.read(fd, 65536)
            if not chunk:
                self.open.remove(fd)
                if fd == self.out and self.buf:
                    out.append(self.buf)
                    self.buf = b""
            elif fd == self.err_fd:
                self.err += chunk
                del self.err[:-STDERR_BUFFER]
            else:
                parts = (self.buf + chunk).split(b"\n")
                self.buf = parts.pop()
                out += parts
        return out


def _line(data: bytes, parser: stream.Parser, raw: Any) -> bool:
    """Keep one line in the raw file and feed it to the parser; True on a guard decision."""
    line = data.decode("utf-8", errors="replace").rstrip("\r")
    if not line.strip():
        return False
    raw.write(stream.raw_line(line) + "\n")
    raw.flush()
    return parser.feed(line) is not None


def _follow(proc: subprocess.Popen, pipes: _Pipes, parser: stream.Parser, raw: Any, timing: Timing,
            exit_grace_s: float) -> Tuple[str, Optional[int]]:
    """Read the agent's output until something ends the session; returns (how, signal number).

    `stop`: a guard decision. `signal`: SIGINT, SIGTERM or SIGHUP reached the
    runner. `exited`: the agent exited and its output ended (or a straggler
    kept it open for `grace_s` more). `lingered`: a result line was read and
    the agent did not exit within `exit_grace_s`. `timeout`: no result line
    within the time limit.

    A stream that can hold several cycles (`stream.Expected.cycles`) is over
    later: the wait for the exit starts again at every line, and it does not
    run while a cycle or a background task is open
    (`stream.Parser.unfinished`). The time limit then holds after a result
    line too: it is a `timeout` while something is open, else `lingered`.
    """
    cycles = parser.expected.cycles
    start = time.monotonic()
    result_at: Optional[float] = None
    exited_at: Optional[float] = None
    while True:
        signum = pending_signal()
        if signum is not None:
            return "signal", signum
        now = time.monotonic()
        if exited_at is None and proc.poll() is not None:
            exited_at = now
        if exited_at is not None and (pipes.out not in pipes.open or now - exited_at >= timing.grace_s):
            return "exited", None
        over = result_at is not None and not parser.unfinished()
        if over and (now - result_at >= exit_grace_s or cycles and now - start >= timing.timeout_s):
            return "lingered", None
        if not over and now - start >= timing.timeout_s:
            return "timeout", None
        for data in pipes.lines(POLL_S):
            if _line(data, parser, raw):
                return "stop", None
            if parser.result is not None and (result_at is None or cycles):
                result_at = time.monotonic()


def run_agent(argv: List[str], env: Dict[str, str], cwd: str, parser: stream.Parser, raw_path: Path,
              timing: Timing, exit_grace_s: float = 10.0, pgid_path: Optional[Path] = None) -> AgentRun:
    """Start the agent, read its stream into the parser and the raw file, and leave none of its processes alive.

    The agent runs in a new session (its own process group) with stdin from
    /dev/null. SIGINT, SIGTERM and SIGHUP are blocked in the runner from here
    on and looked for between reads; the caller restores them. Every way the
    session can end goes through `reap`: at once with SIGTERM on a guard
    decision or a signal, with SIGINT first at the time limit, after a short
    wait otherwise. While the agent runs, `pgid_path` holds its group id; the
    file is removed once the group is empty.
    """
    signal.pthread_sigmask(signal.SIG_BLOCK, STOP_SIGNALS)
    proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, start_new_session=True, preexec_fn=_unblock)
    pipes = _Pipes(proc)
    empty = False
    try:
        if pgid_path is not None:
            pgid_path.write_text(f"{proc.pid}\n", encoding="ascii")
        with open(raw_path, "w", encoding="utf-8") as raw:
            how, signum = _follow(proc, pipes, parser, raw, timing, exit_grace_s)
            first = {"stop": signal.SIGTERM, "signal": signal.SIGTERM, "timeout": signal.SIGINT}.get(how)
            empty = reap(proc, timing.grace_s, first)
            deadline = time.monotonic() + DRAIN_S
            while pipes.open and time.monotonic() < deadline:  # what was written before the end
                for data in pipes.lines(POLL_S):
                    if how not in ("stop", "signal"):
                        _line(data, parser, raw)
    except BaseException:
        empty = reap(proc, timing.grace_s, signal.SIGTERM)
        raise
    finally:
        proc.stdout.close()
        proc.stderr.close()
        if pgid_path is not None and empty:
            pgid_path.unlink(missing_ok=True)
    return AgentRun(proc.returncode, how == "timeout", how == "signal",
                    bytes(pipes.err).decode("utf-8", errors="replace"), lingered=how == "lingered",
                    survivors=not empty, signum=signum)


def run_session(launch: Launch, raw_path: Path, timing: Timing, exit_grace_s: float = 10.0,
                pgid_path: Optional[Path] = None) -> AgentRun:
    """`run_agent` for a session that is ready to start. With a folder, the document is placed there first and taken
    away again however the agent ended; what the session left changed there is in `AgentRun.changed`. The signals stay
    blocked for the caller to restore, as after `run_agent`."""
    def agent() -> AgentRun:
        return run_agent(launch.argv, launch.env, launch.cwd, launch.parser, raw_path, timing, exit_grace_s, pgid_path)

    if launch.folder is None:
        return agent()
    signal.pthread_sigmask(signal.SIG_BLOCK, STOP_SIGNALS)
    try:
        launch.folder.place(*launch.document)
        out = agent()
    finally:
        changed = launch.folder.check()
    out.changed = changed
    return out


def stderr_text(text: str) -> str:
    """What is kept of the agent's stderr: scrubbed (see `stream.scrub`), then the last STDERR_CHARS characters."""
    return stream.scrub(text)[-STDERR_CHARS:]


# ---------------------------------------------------------------- reading what happened

def read_tool_log(path: Path, flags: set) -> List[Dict[str, Any]]:
    """The tool server's log entries in order; unreadable lines are skipped with the flag `tool_log_unreadable`."""
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            entry = None
        if isinstance(entry, dict):
            out.append(entry)
        elif line.strip():
            flags.add("tool_log_unreadable")
    return out


def _judgement(item: Optional[datasets.Item], text: str) -> Optional[Dict[str, Any]]:
    if item is None:
        return None
    j = datasets.judge(item, text)
    return {"hit": j.hit, "strict": j.strict, "any": j.any, "coverage": j.coverage}


def deliveries(entries: List[Dict[str, Any]], parsed: stream.Parsed, arm: str, path: str, prepared: Prepared,
               item: Optional[datasets.Item], flags: set) -> Dict[str, Any]:
    """Tool calls, first and all reads with their judgements, and the fallback, from the server's log.

    The tool calls keep numbers, booleans and node ids only (the query stays
    in the tool log).

    The texts the server delivered are recomputed by replaying the logged
    successful calls on a fresh workspace (the tools are deterministic); a
    replayed text whose SHA-256 differs from the log sets `replay_mismatch`.
    The i-th workspace tool result in the stream must have the server's
    chars and SHA-256 (`tool_result_altered` otherwise; `tool_log_mismatch`
    when the counts differ).
    """
    workspace_ids = {u["id"] for u in parsed.tool_uses if u["name"] in TOOL_NAMES}
    shown = [r for r in parsed.tool_results if r["tool_use_id"] in workspace_ids]
    if len(shown) != len(entries):
        flags.add("tool_log_mismatch")
    ws = Workspace(arm, path, prepared)
    calls, texts = [], []
    for i, e in enumerate(entries):
        text = None
        if e.get("error") is False:
            args = {"path": path, "query": e.get("query")} if e.get("tool") == "read_file" else {"path": path}
            text = ws.call(e.get("tool"), args).text
            if stream.digest(text) != e.get("sha256"):
                flags.add("replay_mismatch")
        texts.append(text)
        match = None
        if i < len(shown):
            match = shown[i]["chars"] == e.get("chars") and shown[i]["sha256"] == e.get("sha256")
            if not match:
                flags.add("tool_result_altered")
        meta = e.get("meta") if isinstance(e.get("meta"), dict) else {}
        calls.append({"tool": stream.safe_name(e.get("tool")), "chars": _int_or_none(e.get("chars")),
                      "tokens": _int_or_none(e.get("tokens")), "error": e.get("error") is True, "match": match,
                      "whole": meta.get("whole") if isinstance(meta.get("whole"), bool) else None,
                      "delivered": _ids(meta.get("delivered"))})
    delivered = [t for t in texts if t is not None]
    whole_by_end = ws.whole_delivered if arm == "whole" else all(n.id in ws.known for n in ws.parsed.view(None))
    all_reads = {"whole": whole_by_end, "judgement": _judgement(item, "\n".join(delivered))} if delivered else None
    first = next((i for i, e in enumerate(entries) if e.get("tool") == "read_file" and texts[i] is not None), None)
    if first is None:
        return {"tool_calls": calls, "first_read": None, "all_reads": all_reads, "fallback": None}
    later = entries[first + 1:]
    if arm == "nodes":
        fallback = any(e.get("tool") in ("read_more", "read_file") for e in later)
    else:
        fallback = bool(later)
    return {"tool_calls": calls,
            "first_read": {"whole": calls[first]["whole"] is True, "judgement": _judgement(item, texts[first])},
            "all_reads": all_reads, "fallback": fallback}


def _int_or_none(value: object) -> Optional[int]:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _ids(value: object) -> Optional[List[Any]]:
    """Node ids the server reported as delivered: numbers kept, names through `stream.safe_name`."""
    if not isinstance(value, list):
        return None
    return [v if isinstance(v, int) and not isinstance(v, bool) else stream.safe_name(v) for v in value]


def stop_of(parsed: stream.Parsed, agent: AgentRun) -> Optional[Dict[str, str]]:
    """The guard decision that a session's record holds: that of its stream, else CWD_CHANGED when the session left
    `files_cwd` changed (cc-2), else None."""
    if parsed.stop is not None:
        return {"reason": parsed.stop.reason, "detail": parsed.stop.detail}
    return {"reason": CWD_CHANGED, "detail": "; ".join(agent.changed)} if agent.changed else None


def status_of(parsed: stream.Parsed, agent: AgentRun) -> str:
    """The session's status, in this order: guard (a folder that the session changed included), interrupted,
    timeout, error without an init line, max_turns, budget, error, no_final_line, ok. After a result line, a
    lingering agent's exit code does not count."""
    if stop_of(parsed, agent) is not None:
        return "guard"
    if agent.interrupted:
        return "interrupted"
    if agent.timed_out:
        return "timeout"
    r = parsed.result
    if parsed.init is None or r is None:
        return "error"
    if r["subtype"] == "error_max_turns":
        return "max_turns"
    if r["subtype"] == "error_max_budget_usd":
        return "budget"
    if r["is_error"] is True or r["subtype"] != "success" or (agent.exit_code != 0 and not agent.lingered) \
            or "server_not_connected" in parsed.flags:
        return "error"
    if score.final_answer(parsed.answer_text) is None:
        return "no_final_line"
    return "ok"


def flags_of(parsed: stream.Parsed, agent: AgentRun) -> set:
    """The flags of a session that come from its stream and from the way its agent ended."""
    flags = set(parsed.flags)
    for flag in ("lingered", "survivors"):
        if getattr(agent, flag):
            flags.add(flag)
    if agent.changed:
        flags.add(CWD_CHANGED)
    if parsed.init is not None and version_number(parsed.init.get("version")) is None:
        flags.add("no_version_in_init")
    return flags


def price(calls: List[Dict[str, Any]], side: List[Dict[str, Any]], model: str, flags: set) -> Dict[str, Any]:
    """Every call priced by `live.meter.price`: main-loop calls with the configured model's profile, side
    calls with their own model's. A call without a profile gets none and sets `unpriced_call`.

    `units` adds up the main-loop calls (units of different profiles do not
    add up); `usd` adds up every priced call.
    """
    def one(call: Dict[str, Any], name: Optional[str]) -> Tuple[Optional[Any], Optional[meter.Metered]]:
        try:
            prof = profile(name)
        except PriceError:
            flags.add("unpriced_call")
            return None, None
        return prof, meter.price(stream.usage_of(call), prof)

    main = [one(c, model) for c in calls]
    units = sum((m.units for _, m in main if m is not None), Fraction(0))
    prof = profile(model) if main and main[0][0] is not None else None
    usd = prof.usd(units) if prof is not None else 0.0
    side_out = []
    for c in side:
        p, m = one(c, c.get("model"))
        side_out.append({"model": c.get("model"), "profile": p.name if p else None,
                         "units": float(m.units) if m else None, "usd": p.usd(m.units) if p and m else None})
        usd += p.usd(m.units) if p and m else 0.0
    return {"profile": prof.name if prof else None, "units": float(units), "usd": usd,
            "calls": [{"units": float(m.units), "usd": m.usd, "flags": list(m.flags)} if m else None
                      for _, m in main], "side": side_out}


def version_number(text: object) -> Optional[str]:
    """The leading version number of a version string, or None."""
    m = _VERSION.match(text) if isinstance(text, str) else None
    return m.group(1) if m else None


def needs_ack(reason: str) -> bool:
    """Whether a run_stop reason needs an answer before the next run: a guard decision during a session,
    a version change, a record that could not be written, or a changed folder (cc-2)."""
    return (reason.startswith("stop:") and reason != "stop:login") or \
        reason in ("version_changed", "record_error", "cwd_changed")


# ---------------------------------------------------------------- the run

@contextlib.contextmanager
def _signals() -> Iterator[None]:
    """SIGTERM and SIGHUP raise Interrupted like Ctrl-C while the run lasts (main thread only).

    On the way out, signals that came in while blocked are dropped and the
    handlers and the signal mask are put back as they were.
    """
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def handler(signum: int, _frame: object) -> None:
        raise Interrupted(signum)

    mask = signal.pthread_sigmask(signal.SIG_BLOCK, [])
    old = {s: signal.signal(s, handler) for s in STOP_SIGNALS}
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_BLOCK, STOP_SIGNALS)
        for s in STOP_SIGNALS:
            signal.signal(s, signal.SIG_IGN)  # drops a signal that is waiting
            signal.signal(s, old[s] if old[s] is not None else signal.SIG_DFL)
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)


def check_predictions(plan: Dict[str, Any], predictions: Optional[Path]) -> Optional[str]:
    """The SHA-256 of the predictions' manifest, or None without predictions. PrepareError when a plan of the
    kinds main and secondary comes without predictions or another plan with them; the predictions
    themselves are checked by `forecast.verify_predictions`, which also refuses predictions made from the
    parameters of another instruction variant than the plan's."""
    from . import forecast  # forecast imports this module
    if plan["kind"] in plans.MAIN_KINDS and predictions is None:
        raise PrepareError(f"a {plan['kind']} plan runs only with --predictions, the predictions made for it "
                           f"before it runs")
    if plan["kind"] not in plans.MAIN_KINDS and predictions is not None:
        raise PrepareError(f"--predictions is only for plans of the kinds {list(plans.MAIN_KINDS)}, not for a "
                           f"{plan['kind']} plan")
    return None if predictions is None else forecast.verify_predictions(plan, predictions, own_variant=True)[0]


def _short(sha: Any) -> str:
    """A SHA-256 shortened to 12 characters for a message, or `none`."""
    return "none" if sha is None else str(sha)[:12]


def resume_problem(records: List[Dict[str, Any]], manifest: Optional[str]) -> Optional[str]:
    """Why a run cannot go on with this invocation's predictions, or None.

    `manifest` is the SHA-256 of this invocation's predictions' manifest, or
    None without predictions. Every earlier `run_start` of the journal must
    carry the same `manifest_sha256` (a `run_start` without the key counts
    as None); a journal without a `run_start` has nothing to compare.
    """
    for r in records:
        if r.get("type") == "run_start" and r.get("manifest_sha256") != manifest:
            return (f"the run started with the predictions whose manifest has the SHA-256 "
                    f"{_short(r.get('manifest_sha256'))}, and this invocation gives {_short(manifest)}; a run is "
                    f"resumed only with the predictions it started with")
    return None


def run(config: Config, plan: Dict[str, Any], split: Split, run_dir: Path, limit: Optional[int] = None,
        log: Callable[[str], None] = print, *, ack: Optional[str] = None, predictions: Optional[Path] = None,
        stop_at: Optional[float] = None, stop_at_usd: Optional[float] = None, break_lock: bool = False,
        lists: Optional[Path] = None, plan_sha256: Optional[str] = None, _timing: Optional[Timing] = None) -> int:
    """Run (or resume) a plan in `run_dir`; returns the exit code (see the module).

    When an earlier `run_start` of the journal names other predictions
    (`resume_problem`), PrepareError, and nothing is written. When the
    journal's last stop needs an answer, `ack` must name its reason
    (StopNotAcknowledged otherwise, and nothing is written); `ack` without
    such a stop is refused too. `predictions` (required for the
    kinds main and secondary, refused for others) and, for a plan with a
    `source`, the document sizes are checked before anything is written;
    `break_lock` then removes a stale journal lock. `stop_at` (0 < U <= 1)
    is the weekly utilization ceiling, `stop_at_usd` (a finite number above
    0) the spending ceiling in USD; a plan of protocol cc-2 needs both. `lists` (a lists file) and `plan_sha256`
    are for plans of protocol cc-2 alone; `installed.check_run` says what such
    a plan needs, before anything is written, and `installed.resume_problem`
    what a resumed one does. `_timing` is for tests only: it replaces the
    session time limit, which the configuration keeps at 10 s or more, and
    the grace between signals.
    """
    from . import installed  # installed imports this module
    validate(config)
    plans.validate(plan)
    if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or limit < 1):
        raise ValueError("the limit must be a positive integer")
    if stop_at is not None and (isinstance(stop_at, bool) or not isinstance(stop_at, (int, float))
                                or not 0 < stop_at <= 1):
        raise ValueError("the utilization ceiling must be a number above 0 and at most 1")
    if stop_at_usd is not None and (isinstance(stop_at_usd, bool) or not isinstance(stop_at_usd, (int, float))
                                    or not math.isfinite(stop_at_usd) or not stop_at_usd > 0):
        raise ValueError("the spending ceiling must be a finite number of USD above 0")
    manifest = check_predictions(plan, predictions)
    setup = None
    if plan["protocol"] == PROTOCOL_2:
        setup = installed.check_run(config, plan, lists, plan_sha256, stop_at, stop_at_usd)
    elif lists is not None or plan_sha256 is not None:
        raise PrepareError(f"--lists and --plan-sha256 are only for plans of protocol {PROTOCOL_2}")
    if "source" in plan or setup is not None:
        check_data(plan, split, sizes=True)
    run_dir = Path(run_dir).resolve()
    if break_lock:
        log(journal.break_lock(run_dir))
    run_dir.mkdir(parents=True, exist_ok=True)
    with _signals():
        jr = journal.Journal.open(run_dir)
        try:
            records = journal.read(run_dir)[0]
            problem = resume_problem(records, manifest)
            if problem is None and setup is not None:
                problem = installed.resume_problem(records, setup)
            if problem is not None:
                raise PrepareError(problem)
            pending = journal.pending_stop(records)
            if pending is not None and ack != pending["reason"]:
                raise StopNotAcknowledged(
                    f"the last run stopped on {pending['reason']} at {pending['ts']}; once the cause is dealt with, "
                    f"repeat the command with --ack-stop {pending['reason']}")
            if pending is None and ack is not None:
                raise StopNotAcknowledged(f"there is no stop to acknowledge in {run_dir}; leave out --ack-stop")
            given = (config, plan, split, run_dir, limit, log, _timing or Timing(config.timeout_s), jr,
                     ack, stop_at, manifest, stop_at_usd)
            return (_Run(*given) if setup is None else installed.Run(setup, *given)).main()
        finally:
            jr.close()


class _Run:
    """One invocation of `run`: its state, its journal, its sessions."""

    def __init__(self, config: Config, plan: Dict[str, Any], split: Split, run_dir: Path, limit: Optional[int],
                 log: Callable[[str], None], timing: Timing, jr: journal.Journal, ack: Optional[str],
                 stop_at: Optional[float] = None, manifest: Optional[str] = None,
                 stop_at_usd: Optional[float] = None):
        self.config = config
        self.plan = plan
        self.split = split
        self.run_dir = run_dir
        self.limit = limit
        self.log = log
        self.timing = timing
        self.jr = jr
        self.ack = ack
        self.stop_at = stop_at
        self.manifest = manifest
        self.stop_at_usd = stop_at_usd
        self.reading: Optional[float] = None  # the weekly utilization of the last session's last rate-limit record
        self.spent = 0.0  # the run's spend in USD (`journal.spend`): read at the start, then added to per attempt
        self.started_one = False  # whether this invocation has started a session
        self.this_run = 0
        self.version: Optional[str] = None
        self.env: Dict[str, str] = {}
        self.inputs: Optional[Inputs] = None

    def stop(self, reason: str, detail: str = "", code: int = 0) -> int:
        """Write `run_stop` with the counts, print one line, and return `code`."""
        st = journal.state(journal.read(self.run_dir)[0])
        keys = [(s["qid"], s["arm"]) for s in self.plan["sessions"]]
        done = sum(1 for k in keys if st.get(k, {}).get("final"))
        record = {"type": "run_stop", "reason": reason, "detail": detail, "needs_ack": needs_ack(reason),
                  "counts": {"this_run": self.this_run, "done": done, "left": len(keys) - done}}
        if self.ack is not None:
            record["acked"] = self.ack
        self.jr.write(record)
        self.log(stream.scrub(f"stopped: {reason}" + (f" ({detail})" if detail else "")
                              + f"; sessions done {done} of {len(keys)}, this run {self.this_run}"))
        return code

    def main(self) -> int:
        try:
            try:
                pre = self._preflight()
            except guard.GuardError as e:
                return self.stop("preflight", str(e), 3)
            try:
                self.inputs = self._prepare()
            except InputError as e:  # PrepareError, or a document the readers refuse
                return self.stop("prepare", str(e), 2)
            self.version = pre["version"]
            start = {"type": "run_start", "protocol": self.plan["protocol"], "agent": pre["agent"],
                     "config": self.config.to_dict(), "config_hash": config_hash(self.config),
                     "plan_hash": plans.plan_hash(self.plan), "instructions": plans.variant(self.plan),
                     "manifest_sha256": self.manifest, "stop_at_utilization": self.stop_at,
                     "stop_at_usd": self.stop_at_usd, "preflight": pre, "python": platform.python_version(),
                     "platform": platform.platform(), "started": journal.now()}
            start.update(self._more_of_start())
            if self.ack is not None:
                start["acked"] = self.ack
            self.jr.write(start)
            self.log(f"preflight: agent {pre['agent']} {pre['version']}, login {pre['auth']['auth_method']}, "
                     f"plan {pre['auth']['subscription_type']}")
            return self._sessions()
        except Interrupted as e:
            return self.stop(SIGNAL_STOPS[e.signum][0], "", SIGNAL_STOPS[e.signum][1])
        except KeyboardInterrupt:
            return self.stop("interrupted", "", 130)
        except Exception as e:
            with contextlib.suppress(Exception):
                self.stop("crash", type(e).__name__, 1)
            raise

    # The methods that `installed.Run` extends for protocol cc-2: `_preflight`, `_prepare`, `_more_of_start`,
    # `_sessions`, `_before_attempt`, `_launch`, `_reads` and `_record`.

    def _preflight(self) -> Dict[str, Any]:
        """The checks before a run (`guard.preflight`) and the agent's environment; GuardError when one fails."""
        guard.ensure_session_cwd(self.config.session_cwd)
        pre = guard.preflight(self.config)
        self.env = command.clean_env(self.config, *guard.host_env())
        return pre

    def _prepare(self) -> Inputs:
        """The run directory's files and what the sessions need (`prepare_run`); InputError when they do not fit."""
        return prepare_run(self.run_dir, self.config, self.plan, self.split)

    def _more_of_start(self) -> Dict[str, Any]:
        """Further fields of the `run_start` record."""
        return {}

    def _sessions(self) -> int:
        """Run every planned session that has no final record yet."""
        records = journal.read(self.run_dir)[0]
        st = journal.state(records)
        self.spent = journal.spend(records)
        errors_in_a_row = 0
        for s in self.plan["sessions"]:
            info = st.get((s["qid"], s["arm"]), {})
            if info.get("final"):
                continue
            if self.limit is not None and self.this_run >= self.limit:
                return self.stop("limit")
            failures = info.get("failures", 0)
            attempt = self._next_attempt(f"{s['n']}-{s['arm']}", info.get("last_attempt", 0))
            while True:
                code = self._before_attempt()
                if code is not None:
                    return code
                rec = self._session(s, attempt, failures)
                code = self._after_attempt(rec)
                if code is not None:
                    return code
                if rec["final"]:
                    break
                failures += rec["status"] in RETRIED
                attempt += 1
            self.this_run += 1
            errors_in_a_row = errors_in_a_row + 1 if rec["status"] in RETRIED else 0
            if errors_in_a_row >= 2:
                return self.stop("errors", "two sessions in a row ended as error or timeout", 4)
        return self.stop("done")

    def _before_attempt(self) -> Optional[int]:
        """What comes before every attempt: the ceilings and the pause between two sessions. The exit code when the
        run stops here, else None."""
        if self.stop_at is not None and self.reading is not None and self.reading >= self.stop_at:
            return self.stop("utilization", f"weekly utilization {self.reading} is at or over the ceiling "
                                            f"{self.stop_at}")
        if self.stop_at_usd is not None and self.spent >= self.stop_at_usd:
            return self.stop("spend", f"spend {self.spent:.6f} USD is at or over the ceiling "
                                      f"{self.stop_at_usd:.6f} USD")
        if self.started_one:
            time.sleep(self.config.sleep_s)
        self.started_one = True
        return None

    def _after_attempt(self, rec: Dict[str, Any]) -> Optional[int]:
        """What follows every attempt: its spend and its weekly reading are kept, and the run stops when the record
        says so or, after an error or a timeout, when the login is no longer the subscription's. The exit code of a
        stop, else None."""
        self.spent += journal.session_usd(rec)
        limits = rec.get("rate_limits") or []
        self.reading = stream.weekly_utilization(limits[-1]) if limits else None
        changed = "; ".join(rec.get("cwd_changes") or [])
        if rec["status"] == "guard" and rec["stop"]["reason"] != CWD_CHANGED:
            detail = rec["stop"]["detail"] + (f"; files_cwd: {changed}" if changed else "")
            return self.stop(f"stop:{rec['stop']['reason']}", detail, 3)
        if changed:
            return self.stop(CWD_CHANGED, changed, 3)
        if rec["status"] == "interrupted":
            reason, code = SIGNAL_STOPS.get(rec.get("signal"), SIGNAL_STOPS[signal.SIGINT])
            return self.stop(reason, "", code)
        if rec["status"] == "record_error":
            return self.stop("record_error", rec["error"], 6)
        seen = version_number((rec["init"] or {}).get("version"))
        if seen is not None and seen != self.version:
            return self.stop("version_changed", f"preflight {self.version}, session {seen}", 5)
        if rec["status"] in RETRIED:
            try:
                guard.require_subscription(guard.read_auth(self.config, self.env))
            except guard.GuardError as e:
                return self.stop("stop:login", str(e), 3)
        return None

    def _next_attempt(self, stem: str, last: int) -> int:
        """One more than the highest attempt in the journal (`last`) or among the session directories
        `<stem>-a<attempt>`."""
        pattern = re.compile(rf"^{re.escape(stem)}-a(\d+)$")
        sessions = self.run_dir / "sessions"
        on_disk = [int(m.group(1)) for m in (pattern.match(p.name) for p in sessions.iterdir()) if m] \
            if sessions.is_dir() else []
        return max([last] + on_disk) + 1

    def _session(self, s: Dict[str, Any], attempt: int, failures: int) -> Dict[str, Any]:
        """Run one attempt of a planned session, write its files and its journal record, and return the record."""
        config, plan, inputs = self.config, self.plan, self.inputs
        qid, arm, n = s["qid"], s["arm"], s["n"]
        path = live_prompts.doc_path(plan["dataset"], s["doc_id"])
        key = {"model": config.model, "dataset": plan["dataset"], "split": plan["split"], "qid": qid, "arm": arm}
        nonce = live_prompts.nonce(self.run_dir.name, canonical([config.model, plan["dataset"], plan["split"],
                                                                 qid, arm]), attempt)
        prompt = live_prompts.question_turn(nonce, path, inputs.questions[qid])
        sdir = self.run_dir / "sessions" / f"{n}-{arm}-a{attempt}"
        sdir.mkdir(parents=True)
        doc = inputs.docs[s["doc_id"]]

        def record(parsed: stream.Parsed, agent: AgentRun, started: str, wall: float) -> Dict[str, Any]:
            return self._record(s, attempt, failures, key, nonce, sdir, parsed, agent, started, wall)

        known = {"type": "session", "n": n, "key": key, "doc_id": doc.doc_id, "stratum": s["stratum"],
                 "attempt": attempt, "nonce": nonce}
        return self._journaled(self._launch(arm, doc, path, prompt, sdir), record, known,
                               f"session {n} {arm} attempt {attempt}")

    def _launch(self, arm: str, doc: Doc, path: str, prompt: str, sdir: Path) -> Launch:
        """How a session starts, once the files of its tool server are written."""
        config = self.config
        mcp = server_files(config, sdir, arm, path, doc, str(self.run_dir / "docs" / path))
        argv = command.argv(config, prompt, mcp, INSTRUCTION_VARIANTS[plans.variant(self.plan)])
        parser = stream.Parser(config.model, config.tolerated_tools, config.helper_models, config.tolerated_plugins)
        return Launch(argv, self.env, config.session_cwd, parser, sdir)

    def _journaled(self, launch: Launch, build: Callable[..., Dict[str, Any]], known: Dict[str, Any],
                   what: str) -> Dict[str, Any]:
        """Run the agent, journal the record that `build` makes of the session, print one line (`what` names the
        session in it), and return the record.

        SIGINT, SIGTERM and SIGHUP stay blocked from the start of the agent
        until the record is written, and for the rest of the run when one of
        them ended the session. If the record cannot be built or written, a
        minimal one with status `record_error` is written instead: `known`,
        the error's type and the times.
        """
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, STOP_SIGNALS)
        started, t0 = journal.now(), time.monotonic()
        agent = run_session(launch, launch.sdir / "stream.jsonl", self.timing, self.config.exit_grace_s,
                            self.run_dir / journal.PGID)
        wall = time.monotonic() - t0
        try:
            record = build(launch.parser.finish(), agent, started, wall)
            self.jr.write(record)
        except Exception as e:
            record = dict(known, status="record_error", final=False, error=type(e).__name__, started=started,
                          ended=journal.now())
            if agent.changed:
                record.update(flags=["cwd_changed"], cwd_changes=list(agent.changed))
            self.jr.write(record)
        finally:
            if not agent.interrupted:
                signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        self.log(f"{what}: {record['status']}, {len(record.get('calls') or [])} calls, "
                 f"{record.get('tokens_in', 0)} tokens in, {record.get('tokens_out', 0)} out, {wall:.1f} s")
        return record

    def _reads(self, arm: str, sdir: Path, parsed: stream.Parsed, path: str, prepared: Prepared,
               item: Optional[datasets.Item], flags: set) -> Dict[str, Any]:
        """What the tool server's log says the session read (`deliveries`)."""
        return deliveries(read_tool_log(sdir / "tool-log.jsonl", flags), parsed, arm, path, prepared, item, flags)

    def _record(self, s: Dict[str, Any], attempt: int, failures: int, key: Dict[str, Any], nonce: str, sdir: Path,
                 parsed: stream.Parsed, agent: AgentRun, started: str, wall: float) -> Dict[str, Any]:
        """The session record, after writing `stderr.txt` and `answer.txt` (scrubbed)."""
        config, inputs, qid, arm = self.config, self.inputs, s["qid"], s["arm"]
        path = live_prompts.doc_path(self.plan["dataset"], s["doc_id"])
        doc = inputs.docs[s["doc_id"]]
        flags = flags_of(parsed, agent)
        _text_file(sdir / "stderr.txt", stderr_text(agent.stderr))
        answer_text = stream.scrub(parsed.answer_text)
        _text_file(sdir / "answer.txt", answer_text)
        if answer_text != parsed.answer_text:
            flags.add("answer_scrubbed")
        reads = self._reads(arm, sdir, parsed, path, inputs.prepared[doc.doc_id], inputs.items[qid], flags)
        status = status_of(parsed, agent)
        scored = score.score(parsed.answer_text, inputs.questions[qid].answers)
        answer = {k: v for k, v in scored.items() if k != "final"}
        answer.update(has_final=scored["final"] is not None, chars=len(parsed.answer_text))
        cost = price(parsed.calls, parsed.side, config.model, flags)
        record = {
            "type": "session", "n": s["n"], "key": key, "doc_id": doc.doc_id, "stratum": s["stratum"],
            "attempt": attempt, "nonce": nonce, "status": status,
            "final": status in FINAL or (status in RETRIED and failures + 1 > config.retries),
            "flags": sorted(flags), "started": started, "ended": journal.now(), "wall_s": round(wall, 3),
            "exit_code": agent.exit_code, "signal": agent.signum,
            "stop": stop_of(parsed, agent),
            "init": parsed.init, "calls": parsed.calls, "side": parsed.side, "identity": parsed.identity, **reads,
            "answer": answer, "result": parsed.result, "price": cost,
            "rate_limits": parsed.rate_limits, "retries": parsed.retries, "other": parsed.other,
            "events": parsed.events, "unparsed": parsed.unparsed, "side_calls": parsed.side_calls,
            "tokens_in": sum(c["input"] + c["write"] + c["read"] for c in parsed.calls),
            "tokens_out": sum(c["output"] for c in parsed.calls), "shape": parsed.shape,
        }
        return record


def _text_file(path: Path, text: str) -> None:
    """Write a plain-text file; characters UTF-8 cannot hold (a lone surrogate) are written as escapes."""
    with open(path, "w", encoding="utf-8", errors="backslashreplace") as f:
        f.write(text)
