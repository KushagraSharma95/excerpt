"""The runner: workers over the assignment, warm-ups and keep-alives, retries, the cap, resume.

Every request goes through `Runner.send`: wait out any rate-limit pause,
reserve the worst case against the cap (journaled as a `reserve` record),
send, then settle with the metered usage (`call`) or record the failure
(`call_error`). The SDK's own retries are off; retries happen here, where
each attempt is reserved and journaled.
"""
from __future__ import annotations

import math
import subprocess
import sys
import threading
import time
from collections import Counter, deque
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Deque, Dict, List, Optional, Sequence, Set, Tuple

from .. import __version__, costs, datasets
from ..readers import Prepared
from . import journal as jn
from . import meter, plan, prompts, session
from .client import ApiError, Response
from .meter import BudgetExceeded, Metered, SpendTracker, UsageError
from .prepare import Run, Session
from .session import SessionStop, block_summary, json_bytes
from .spec import CACHE_LIFETIME, Block
from .tools import tools_for

MAX_RETRIES = 4  # in-place retries of a call after connection errors and 5xx responses
TIMEOUT_RETRIES = 1  # in-place retries of a call after a timeout (it may have been billed)
MAX_PAUSES = 8  # rate-limit pauses without a success before the run stops
PAUSE_CAP = 120.0  # longest backoff of a pause, seconds; a longer retry-after is honoured
MAX_CONSECUTIVE_ERRORS = 5
FRAMING_MARGIN = 4096  # tokens the API may add around tools and system (a first warm-up's bound)
PROGRESS_EVERY = 5.0  # seconds between progress lines
SEVERITY = {"deadline": 1, "rate_limit": 2, "budget": 3, "fatal": 4}


class RealClock:
    def time(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            time.sleep(seconds)


class Gate:
    """A pause shared by all workers after a 429 or 529, with exponential backoff."""

    def __init__(self, clock: Any, max_pauses: int = MAX_PAUSES):
        self.clock = clock
        self.max_pauses = max_pauses
        self.pauses = 0
        self.total = 0
        self.resume_at = -math.inf
        self._lock = threading.Lock()

    def wait(self, stopped: Callable[[], bool]) -> None:
        while True:
            with self._lock:
                remaining = self.resume_at - self.clock.time()
            if remaining <= 0 or stopped():
                return
            self.clock.sleep(min(remaining, 1.0))

    def pause(self, retry_after: Optional[float]) -> bool:
        """Start a pause unless one is running. False: too many pauses without a success."""
        with self._lock:
            now = self.clock.time()
            if now < self.resume_at:
                return True
            if self.pauses >= self.max_pauses:
                return False
            self.pauses += 1
            self.total += 1
            delay = max(retry_after or 0.0, min(PAUSE_CAP, 2.0 ** (self.pauses - 1)))
            self.resume_at = now + delay
            return True

    def success(self) -> None:
        with self._lock:
            self.pauses = 0


@dataclass
class PrefixState:
    tokens: Optional[int] = None  # tools + system through the breakpoint, from the last warm-up
    touched: Optional[float] = None  # start of the last request that read or wrote it
    cold: bool = False


def code_info() -> Dict[str, Any]:
    """Package version, and the git commit and whether the code differs from it."""
    import excerpt
    import excerptbench

    here = Path(excerptbench.__file__).resolve().parent
    paths = [str(here), str(Path(excerpt.__file__).resolve().parent)]
    info: Dict[str, Any] = {"version": __version__, "git": None, "dirty": None}
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(here), capture_output=True,
                              text=True, timeout=10)
        if head.returncode == 0:
            info["git"] = head.stdout.strip()
            st = subprocess.run(["git", "status", "--porcelain", "--"] + paths, cwd=str(here),
                                capture_output=True, text=True, timeout=10)
            info["dirty"] = bool(st.stdout.strip()) if st.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        pass
    return info


class Runner:
    """Run or resume the selected sessions of a prepared run."""

    def __init__(self, data: Run, client: Any, cap_usd: float, workers: int = 4,
                 max_seconds: Optional[float] = None, blocks: Optional[Sequence[str]] = None,
                 repeats: Optional[Sequence[int]] = None, clock: Any = None,
                 out: Callable[[str], None] = print, allow_estimates: bool = False,
                 pulse_thread: bool = True, assumptions: Optional[plan.Assumptions] = None):
        self.data = data
        self.spec = data.spec
        self.client = client
        self.cap = cap_usd
        self.workers = workers
        self.max_seconds = max_seconds
        self.blocks = list(blocks) if blocks else None
        self.repeats = list(repeats) if repeats is not None else None
        self.clock = clock or RealClock()
        self.out = out
        self.allow_estimates = allow_estimates
        self.pulse_thread = pulse_thread
        self.assumptions = assumptions or plan.Assumptions(workers=workers)
        if self.blocks:
            names = {b.name for b in self.spec.blocks}
            bad = [b for b in self.blocks if b not in names]
            if bad:
                raise ValueError(f"unknown blocks {bad}; the spec has {sorted(names)}")
        self.lock = threading.Lock()
        self.warm_lock = threading.RLock()
        self.pulse_lock = threading.Lock()
        self.gate = Gate(self.clock)
        self.prefixes: Dict[Tuple[str, int, str], PrefixState] = {}
        self.reason: Optional[str] = None
        self.detail: Optional[str] = None
        self.hard = False
        self.pending: Deque[Session] = deque()
        self.pending_by: Counter = Counter()  # (block, family) -> queued sessions
        self.attempts: Dict[jn.Key, int] = {}
        self.finished: Set[jn.Key] = set()
        self.statuses: Counter = Counter()
        self.durations: List[float] = []
        self.consecutive = 0
        self.active: Optional[Block] = None
        self._rid_n = 0
        self._docs: Dict[Tuple[str, str, str], Prepared] = {}
        self._items: Dict[Tuple[str, str, str], Any] = {}
        self._system: Dict[Tuple[str, int], List[dict]] = {}
        self._tools: Dict[str, List[dict]] = {}
        self._last_progress = 0.0
        self.journal: Optional[jn.Journal] = None
        self.tracker: Optional[SpendTracker] = None
        self.invocation = 0
        self.t_start = 0.0

    # -- what sessions use

    def system(self, model: str, context: int) -> List[dict]:
        k = (model, context)
        if k not in self._system:
            cut = self.data.cut(model, context)
            self._system[k] = prompts.system_blocks(prompts.reference_material(self.data.filler, cut))
        return self._system[k]

    def tools(self, family: str) -> List[dict]:
        if family not in self._tools:
            self._tools[family] = tools_for(family)
        return self._tools[family]

    def document(self, s: Session) -> Tuple[Prepared, Any]:
        with self.lock:
            dk = (s.dataset, s.split, s.doc_id)
            if dk not in self._docs:
                self._docs[dk] = Prepared(self.data.doc(s))
            qk = (s.dataset, s.split, s.qid)
            if qk not in self._items:
                prepared = self._docs[dk]
                self._items[qk] = datasets.prepare(self.data.question(s),
                                                   datasets.canon(prepared.doc.markdown))[0]
            return self._docs[dk], self._items[qk]

    def prefix_tokens(self, model: str, context: int, family: str) -> int:
        ps = self.prefixes.get((model, context, family))
        if ps is not None and ps.tokens is not None:
            return ps.tokens
        return self.data.prefix_tokens(model, context, family)

    def touch(self, model: str, context: int, family: str, t0: float) -> None:
        with self.lock:
            ps = self.prefixes.setdefault((model, context, family), PrefixState())
            if ps.touched is None or t0 > ps.touched:
                ps.touched = t0

    def mark_cold(self, model: str, context: int, family: str) -> None:
        with self.lock:
            self.prefixes.setdefault((model, context, family), PrefixState()).cold = True

    # -- stopping

    def stop(self, reason: str, detail: str, hard: bool = False) -> None:
        with self.lock:
            if self.reason is None or SEVERITY[reason] > SEVERITY[self.reason]:
                self.reason, self.detail = reason, detail
            if hard:
                self.hard = True

    def hard_stop(self) -> Optional[str]:
        with self.lock:
            return self.reason if self.hard else None

    # -- sending

    def _rid(self) -> str:
        with self.lock:
            self._rid_n += 1
            return f"{self.invocation}.{self._rid_n}"

    def send(self, request: Dict[str, Any], profile: str, session: Optional[str], purpose: str,
             index: Optional[int], later_index: Optional[int], prompt_bound: int,
             expected_read: Optional[int], key: Optional[Dict[str, Any]] = None
             ) -> Tuple[Response, Metered, float]:
        """Send one request with the cap, retries and journaling. Raises SessionStop."""
        assert self.journal is not None and self.tracker is not None
        prof = costs.PROFILES[profile]
        retries = timeouts = 0
        while True:
            hard = self.hard_stop()
            if hard:
                raise SessionStop("budget" if hard == "budget" else "error", f"run stopped ({hard})")
            self.gate.wait(lambda: self.hard_stop() is not None)
            if self.hard_stop():
                continue
            if purpose in ("lookup", "later"):
                self.maybe_pulse()
                if self.hard_stop():  # the keep-alive may have met a fatal error
                    continue
            bound_usd = meter.worst_case(prof, prompt_bound, int(request["max_tokens"]))
            try:
                res = self.tracker.reserve(bound_usd, session)
            except BudgetExceeded as e:
                raise SessionStop("budget", str(e)) from None
            rid = self._rid()
            self.journal.write("reserve", rid=rid, session=session, purpose=purpose, index=index,
                               later_index=later_index, model=request["model"], usd=bound_usd,
                               prompt_bound=prompt_bound)
            t0 = self.clock.time()
            try:
                resp = self.client.create(**request)
            except ApiError as e:
                latency = self.clock.time() - t0
                if e.sent and e.kind in ("connection", "timeout"):
                    charged = self.tracker.charge(res, session)
                else:
                    self.tracker.release(res)
                    charged = 0.0
                retry, status = self._decide(e, retries, timeouts)
                self.journal.write("call_error", rid=rid, session=session, purpose=purpose,
                                   index=index, later_index=later_index, model=request["model"],
                                   key=key, kind=e.kind, status=e.status, request_id=e.request_id,
                                   message=e.message, retry_after=e.retry_after, retry=retry,
                                   charged_usd=charged, latency_s=latency)
                if retry:
                    if e.kind in ("server", "connection"):
                        retries += 1
                        self.clock.sleep(min(30.0, 2.0 ** (retries - 1)))
                    elif e.kind == "timeout":
                        timeouts += 1
                    continue
                raise SessionStop(status, f"{e.kind} ({e.status}): {e.message}") from None
            latency = self.clock.time() - t0
            try:
                m = meter.price(resp.usage, prof)
            except UsageError as e:
                charged = self.tracker.charge(res, session)
                self.journal.write("call_error", rid=rid, session=session, purpose=purpose,
                                   index=index, later_index=later_index, model=request["model"],
                                   key=key, kind="server", status=None, request_id=resp.request_id,
                                   message=f"response usage cannot be priced: {e}", retry_after=None,
                                   retry=False, charged_usd=charged, latency_s=latency)
                raise SessionStop("error", f"response usage cannot be priced: {e}") from None
            if not self.tracker.settle(res, m.usd, session):
                self.stop("fatal", f"a call cost ${m.usd:.6f}, over its reservation of "
                                   f"${bound_usd:.6f}; no further requests", hard=True)
            self.gate.success()
            cache_ok = None
            if expected_read is not None:
                cache_ok = m.cache_read >= expected_read - max(16, expected_read / 1000)
            self.journal.write(
                "call", rid=rid, session=session, purpose=purpose, index=index, later_index=later_index,
                model=request["model"], key=key, request_id=resp.request_id,
                stop_reason=resp.stop_reason, usage=resp.usage, prompt_tokens=m.prompt_tokens,
                output_tokens=m.output_tokens, units=float(m.units), usd=m.usd,
                tier_factor=float(m.tier_factor), latency_s=latency, expected_read=expected_read,
                cache_ok=cache_ok, flags=list(m.flags), blocks=block_summary(resp.content),
                content=resp.content)
            return resp, m, t0

    def _decide(self, e: ApiError, retries: int, timeouts: int) -> Tuple[bool, str]:
        """(retry in place, session status if not)."""
        if e.kind == "spend_limit":
            self.stop("budget", f"the API's spend limit was reached: {e.message}", hard=True)
            return False, "budget"
        if e.kind in ("auth", "billing"):
            self.stop("fatal", f"{e.kind} error ({e.status}): {e.message}", hard=True)
            return False, "error"
        if e.kind in ("rate_limit", "overloaded"):
            if self.gate.pause(e.retry_after):
                return True, ""
            self.stop("rate_limit", f"{MAX_PAUSES} pauses without a success", hard=True)
            return False, "error"
        if e.kind in ("server", "connection"):
            return retries < MAX_RETRIES, "error"
        if e.kind == "timeout":
            return timeouts < TIMEOUT_RETRIES, "error"
        return False, "error"

    # -- warm-ups and keep-alives

    def ensure(self, block: Block, family: str) -> int:
        """Warm the prefix (model, context, family) unless it was touched recently. Returns its size."""
        k = (block.model, block.context, family)
        with self.warm_lock:
            with self.lock:
                ps = self.prefixes.setdefault(k, PrefixState())
                now = self.clock.time()
                fresh = (ps.tokens is not None and not ps.cold and ps.touched is not None
                         and now - ps.touched < self.spec.keepalive_seconds)
                if fresh:
                    return ps.tokens  # type: ignore[return-value]
                idle = math.inf if ps.touched is None else now - ps.touched
                purpose = "warmup" if (ps.tokens is None or ps.cold or idle >= CACHE_LIFETIME) \
                    else "keepalive"
            return self._warm(block, family, ps, purpose)

    def _warm(self, block: Block, family: str, ps: PrefixState, purpose: str) -> int:
        system, tools = self.system(block.model, block.context), self.tools(family)
        messages = [{"role": "user", "content": prompts.WARMUP_TEXT}]
        request = {"model": block.model, "max_tokens": self.spec.warmup_max_tokens, "system": system,
                   "tools": tools, "messages": messages,
                   "output_config": {"effort": self.spec.effort}}
        if ps.tokens is not None:
            bound = ps.tokens + json_bytes(messages) + 2 * session.TURN_MARGIN
        else:
            bound = json_bytes(tools) + json_bytes(system) + json_bytes(messages) + FRAMING_MARGIN
        key = {"model": block.model, "context": block.context, "family": family}
        resp, m, t0 = self.send(request, block.profile, None, purpose, None, None, bound,
                                ps.tokens if purpose == "keepalive" else None, key)
        cached = m.cache_write + m.cache_read
        if cached == 0:
            self.stop("fatal", f"the {purpose} of {key} wrote no cache entry", hard=True)
            raise SessionStop("error", "the warm-up wrote no cache entry")
        with self.lock:
            ps.tokens, ps.cold = cached, False
            ps.touched = t0 if ps.touched is None else max(ps.touched, t0)
        if purpose == "warmup":
            assert self.journal is not None
            self.journal.write("prefix", model=block.model, context=block.context, family=family,
                               prefix_tokens=cached, source="warmup")
        return cached

    def _due(self) -> Optional[Tuple[Block, str]]:
        """A prefix of the active block, needed by queued sessions, idle for keepalive_seconds."""
        with self.lock:
            block = self.active
            if block is None or self.reason is not None:
                return None
            now = self.clock.time()
            for f in block.families():
                ps = self.prefixes.get((block.model, block.context, f))
                if (self.pending_by[(block.name, f)] > 0 and ps is not None and ps.tokens is not None
                        and not ps.cold and ps.touched is not None
                        and now - ps.touched >= self.spec.keepalive_seconds):
                    return block, f
            return None

    def maybe_pulse(self) -> None:
        """Send keep-alives until no prefix of the active block is due (one sender at a time)."""
        if not self.pulse_lock.acquire(blocking=False):
            return
        try:
            for _ in range(8):
                due = self._due()
                if due is None:
                    return
                try:
                    self.ensure(*due)
                except SessionStop:
                    return
        finally:
            self.pulse_lock.release()

    # -- the run

    def run(self) -> int:
        if self.data.estimates and not (self.allow_estimates or self.client.name == "fake"):
            self.out("error: this run directory was prepared with --counts estimate; use "
                     "--allow-estimates to run it with a real client anyway")
            return 2
        try:
            self.journal = jn.Journal.open(self.data.run_dir, self.spec.name)
        except jn.JournalLocked as e:
            self.out(f"error: {e}")
            return 2
        try:
            return self._run()
        finally:
            self.journal.close()

    def _queue(self, s: Session, front: bool = False) -> None:
        if front:
            self.pending.appendleft(s)
        else:
            self.pending.append(s)
        self.pending_by[(s.block.name, s.family)] += 1

    def _run(self) -> int:
        assert self.journal is not None
        records = jn.read(self.data.run_dir)
        st = jn.state(records)
        self.invocation = st.invocations + 1
        selected = plan.select(self.data.sessions, self.blocks, self.repeats)
        self.attempts = dict(st.attempts)
        self.finished = {s.key for s in selected if s.key in st.finished}
        exhausted = 0
        for s in selected:
            if s.key in self.finished:
                continue
            if self.attempts.get(s.key, 0) >= self.spec.max_attempts:
                exhausted += 1
                continue
            self._queue(s)
        profiles = sorted({s.block.profile for s in selected})
        self.journal.write(
            "run_start", spec_sha256=self.spec.sha256(), stage=self.spec.stage, client=self.client.name,
            base_url=getattr(self.client, "base_url", None),
            api_version=getattr(self.client, "api_version", None),
            prices={p: asdict(costs.PROFILES[p]) for p in profiles}, cap_usd=self.cap,
            workers=self.workers, code=code_info(), python=sys.version, invocation=self.invocation,
            counts=self.data.counts.get("mode"),
            selection={"blocks": self.blocks, "repeats": self.repeats, "sessions": len(selected),
                       "finished": len(self.finished), "pending": len(self.pending),
                       "exhausted": exhausted},
            max_seconds=self.max_seconds, spent_before=st.spent_usd, repaired=self.journal.repaired)
        source = "count_tokens" if self.data.counts.get("mode") == "api" else "estimate"
        seen = set()
        for s in selected:
            k = (s.block.model, s.block.context, s.family)
            if k not in seen:
                seen.add(k)
                self.journal.write("prefix", model=k[0], context=k[1], family=k[2],
                                   prefix_tokens=self.data.prefix_tokens(*k), source=source)
        self.tracker = SpendTracker(self.cap, st.spent_usd)
        self.out(f"run {self.spec.name}: {len(selected)} sessions selected, {len(self.finished)} "
                 f"finished before, {len(self.pending)} to run; spent before ${st.spent_usd:.4f} of "
                 f"${self.cap:.4f}; client {self.client.name}"
                 + (f" at {self.client.base_url}" if getattr(self.client, "base_url", None) else ""))
        self.t_start = self.clock.time()
        if self.tracker.spent >= self.tracker.cap:
            self.stop("budget", "earlier spend has reached the cap")
        stop_pulse = threading.Event()
        threads = [threading.Thread(target=self._worker, name=f"worker-{i}", daemon=True)
                   for i in range(max(1, self.workers))]
        if self.pulse_thread:
            interval = max(1.0, min(5.0, self.spec.keepalive_seconds / 10.0))
            pulser = threading.Thread(target=self._pulser, args=(stop_pulse, interval), daemon=True)
            pulser.start()
        for t in threads:
            t.start()
        try:
            for t in threads:
                while t.is_alive():
                    t.join(timeout=0.5)
        except KeyboardInterrupt:
            self.stop("fatal", "interrupted", hard=True)
            for t in threads:
                t.join()
        stop_pulse.set()
        reason = self.reason or "done"
        done = sum(1 for s in selected if s.key in self.finished)
        left = len(selected) - done
        spent = self.tracker.spent_usd
        self.journal.write("run_stop", reason=reason, detail=self.detail, spent_usd=spent,
                           spent_this_run=spent - st.spent_usd, sessions_done=done, sessions_left=left)
        statuses = ", ".join(f"{k} {v}" for k, v in sorted(self.statuses.items())) or "none"
        self.out(f"stopped: {reason}" + (f" ({self.detail})" if self.detail else ""))
        self.out(f"sessions done {done}, left {left}; this run: {statuses}")
        self.out(f"spent ${spent:.4f} of ${self.cap:.4f} (this run ${spent - st.spent_usd:.4f})")
        if reason == "done":
            if not left:
                return 0
            retry = sum(1 for s in selected if s.key not in self.finished
                        and self.attempts.get(s.key, 0) < self.spec.max_attempts)
            if retry:
                # sessions that ended with an error (or were cut short) are retried by the next
                # invocation, not by this one
                self.out(f"{retry} unfinished sessions will be retried by the next invocation"
                         + (f"; {left - retry} have used all {self.spec.max_attempts} attempts"
                            if left - retry else ""))
                return 3
            self.out(f"{left} sessions are not finished and have used all "
                     f"{self.spec.max_attempts} attempts")
            return 2
        return 2 if reason == "fatal" else 3

    def _pulser(self, stop: threading.Event, interval: float) -> None:
        while not stop.wait(interval):
            try:
                self.maybe_pulse()
            except Exception as e:  # never let the pulse thread die silently
                self.out(f"keep-alive failed: {type(e).__name__}: {e}")

    def _worker(self) -> None:
        try:
            self._work()
        except Exception as e:  # a bug: stop the run rather than lose a worker silently
            self.stop("fatal", f"internal error in a worker: {type(e).__name__}: {e}", hard=True)

    def _work(self) -> None:
        assert self.tracker is not None
        while True:
            late = None
            with self.lock:
                if self.reason is not None or not self.pending:
                    return
                if self.max_seconds is not None:
                    elapsed = self.clock.time() - self.t_start
                    estimate = sum(self.durations) / len(self.durations) if self.durations else 0.0
                    if elapsed + estimate > self.max_seconds:
                        late = (f"{elapsed:.0f} s used of {self.max_seconds:.0f}; a session takes "
                                f"about {estimate:.0f} s")
                if late is None:
                    s = self.pending.popleft()
                    self.pending_by[(s.block.name, s.family)] -= 1
                    attempt = self.attempts.get(s.key, 0)
                    self.attempts[s.key] = attempt + 1
                    self.active = s.block
            if late is not None:
                self.stop("deadline", late)
                return
            sid = session.session_id(s, attempt)
            expected = plan.session_estimate(self.data, s, self.assumptions).usd
            if not self.tracker.admit(sid, expected):
                self._unstart(s)
                self.stop("budget", f"the next session's expected cost times 1.5 "
                                    f"(${1.5 * expected:.4f}) does not fit under the cap")
                return
            try:
                try:
                    self.maybe_pulse()
                    self.ensure(s.block, s.family)
                except SessionStop as e:
                    self._unstart(s)
                    if e.status == "budget":
                        self.stop("budget", e.message)
                    elif self.hard_stop() is None:
                        self.stop("fatal", f"warming the prefix failed: {e.message}")
                    return
                if self.hard_stop() is not None:  # stopped while warming: do not use an attempt
                    self._unstart(s)
                    return
                t0 = self.clock.time()
                outcome = session.run(self, s, attempt)
                elapsed_s = self.clock.time() - t0
            finally:
                self.tracker.finish(sid)
            self._after(s, outcome, elapsed_s)

    def _unstart(self, s: Session) -> None:
        with self.lock:
            self.attempts[s.key] -= 1
            self._queue(s, front=True)

    def _after(self, s: Session, outcome: session.Outcome, elapsed_s: float) -> None:
        with self.lock:
            self.durations.append(elapsed_s)
            self.statuses[outcome.status] += 1
            if outcome.status in jn.FINISHED:
                self.finished.add(s.key)
            if outcome.status == "cold_start" and self.attempts[s.key] < self.spec.max_attempts:
                self._queue(s, front=True)
            hard = self.hard
        if outcome.status == "error" and not hard:
            with self.lock:
                self.consecutive += 1
                n = self.consecutive
            if n >= MAX_CONSECUTIVE_ERRORS:
                self.stop("fatal", f"{n} consecutive session errors; the last: {outcome.error}")
        elif outcome.status != "error":
            with self.lock:
                self.consecutive = 0
        if outcome.status == "budget":
            self.stop("budget", outcome.error or "spend cap reached")
        self._progress(s, outcome)

    def _progress(self, s: Session, outcome: session.Outcome) -> None:
        now = time.monotonic()
        with self.lock:
            if now - self._last_progress < PROGRESS_EVERY and self.pending:
                return
            self._last_progress = now
            done = len(self.finished)
            queued = len(self.pending)
        spent = self.tracker.spent_usd if self.tracker else 0.0
        self.out(f"[{done} finished, {queued} queued] ${spent:.4f} spent; last {outcome.session} "
                 f"{outcome.status} ${outcome.usd:.4f}")
