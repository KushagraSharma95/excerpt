"""What protocol cc-2, the test of the plugin as installed, adds to the runner.

`check_run` holds against each other what a run is given, before anything is
written: the configuration, the plan and its hash, the lists file, the
plugin's folder and the agent's version. `Run` is the runner's own loop
(`runner._Run`) for the five arms: each has its command line, environment and
directory, the arms of `FILE_ARMS` find the question's document as a real
file (`folder.Folder`), every record gets the block `received`, and warm-up
sessions come first.

`make_lists` is `cc lists`: it starts one session per arm just as a run does,
reads the init line and ends the session there.
"""
from __future__ import annotations

import os
import signal
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from .. import datasets
from ..datasets import Doc
from ..live import prompts as live_prompts
from ..readers import Prepared
from . import arms, cost, folder, guard, journal, lists, received, runner, stream
from . import plan as plans
from .smoke import SMOKE_DOC_ID, smoke_split
from .spec import ARMS_2, PROTOCOL_2, Config, canonical, profile, validate

SMOKE_PATH = live_prompts.doc_path("smoke", SMOKE_DOC_ID)  # the built-in document's, for the warm-ups and the lists
WARMUP_TRIES = 2  # how often a warm-up that ends as error or timeout is started before the run stops
LISTED = stream.Stop("listed", "the init line has been read")  # ends a session of `make_lists`; no guard decision


@dataclass(frozen=True)
class Setup:
    """What `check_run` found."""

    lists: Dict[str, Any]  # the content of the lists file
    lists_sha256: str
    plugin_sha256: Optional[str]  # the digest of the plugin's folder; None when no arm of the plan loads it


def _in_order(names: Sequence[str]) -> List[str]:
    return [n for n in ARMS_2 if n in names]


def _open_folder(config: Config, names: Sequence[str], documents: Mapping[str, str],
                 log: Callable[[str], None]) -> Optional[folder.Folder]:
    """`files_cwd` made ready for sessions on these documents (`Folder.start`, whose GuardError passes); None when no
    arm needs it."""
    if not any(arms.get(n).real_file for n in names):
        return None
    out = folder.Folder(str(config.files_cwd), config.session_cwd)
    left = out.start(documents)
    if left is not None:
        log(f"removed {left}, which an earlier run left in files_cwd")
    return out


def _launch(config: Config, name: str, doc: Doc, path: str, prompt: str, sdir: Path, markdown_file: Path,
            env: Dict[str, str], parser: stream.Parser, holder: Optional[folder.Folder]) -> runner.Launch:
    """How one session of an arm starts. An arm of the study gets the files of its tool server, written into `sdir`;
    any other finds the document in the folder it runs in, where `runner.run_session` places it."""
    if arms.get(name).real_file:
        return runner.Launch(arms.argv(config, name, prompt), env, arms.cwd(config, name), parser, sdir, holder,
                             (path, doc.markdown))
    mcp = runner.server_files(config, sdir, name, path, doc, str(markdown_file))
    return runner.Launch(arms.argv(config, name, prompt, mcp), env, arms.cwd(config, name), parser, sdir)


# ---------------------------------------------------------------- before a run

def check_run(config: Config, plan: Dict[str, Any], lists_path: Optional[Path], plan_sha256: Optional[str],
              stop_at: Optional[float], stop_at_usd: Optional[float]) -> Setup:
    """What a run of a cc-2 plan needs, checked before anything is written.

    The configuration has the fields that the plan's arms need
    (`arms.check_config`). `plan_sha256` is the plan's hash; only a plan of
    the kind `installed` must be given it. Both ceilings are given, since
    every run must stop by itself. The lists fit the run
    (`lists.check`) and were made with the version that the agent reports
    now. The plugin's folder holds the plugin (`arms.check_plugin`), if an
    arm loads it. An InputError, a ConfigError or, when the agent does not
    say its version, a GuardError otherwise.
    """
    names, sha = _in_order(plan["arms"]), plans.plan_hash(plan)
    arms.check_config(config, names)
    if plan_sha256 is None and plan["kind"] == "installed":
        raise runner.PrepareError(f"a plan of the kind installed runs only with --plan-sha256; this one has {sha}")
    if plan_sha256 not in (None, sha):
        raise runner.PrepareError(f"--plan-sha256 names another plan; this one has {sha}")
    if stop_at is None or stop_at_usd is None:
        raise runner.PrepareError(f"a plan of protocol {PROTOCOL_2} runs only with both ceilings, "
                                  "--stop-at-utilization and --stop-at-usd")
    if lists_path is None:
        raise runner.PrepareError(f"a plan of protocol {PROTOCOL_2} runs only with --lists, the file of cc lists")
    data, lists_sha256 = lists.load(lists_path)
    lists.check(data, config, names, runner.command.agent_kind(config.claude_cmd))
    plugin = arms.check_plugin(config) if any(arms.get(n).plugins for n in names) else None
    guard.ensure_session_cwd(config.session_cwd)
    problem = lists.version_problem(data, guard.read_version(config, guard._env(config)))
    if problem is not None:
        raise lists.ListsError(problem)
    return Setup(data, lists_sha256, plugin)


def resume_problem(records: List[Dict[str, Any]], setup: Setup) -> Optional[str]:
    """Why a run cannot go on with this invocation's lists, or None: every earlier `run_start` of the journal must
    name the same lists file by its SHA-256."""
    for r in records:
        if r.get("type") == "run_start" and r.get("lists_sha256") != setup.lists_sha256:
            return ("the run started with the lists whose file has the SHA-256 "
                    f"{runner._short(r.get('lists_sha256'))}, and this invocation gives "
                    f"{runner._short(setup.lists_sha256)}; a run is resumed only with the lists it started with")
    return None


# ---------------------------------------------------------------- the run

def _priced(price: Dict[str, Any], parsed: stream.Parsed, config: Config,
            name: str) -> Tuple[Dict[str, Any], Optional[List[List[Any]]]]:
    """(the runner's price of a session, its totals per model). In the arms whose agent can start a helper, `usd`
    becomes the whole session's cost by the totals (`cost.cost`), so that the spending ceiling counts what a helper
    really used; what the runner makes of a helper's calls alone (`side`) rests on placeholder counts."""
    if parsed.result is None:
        return price, None
    rows = cost.totals(parsed.result["model_usage"], config.cache_ttl)
    if arms.get(name).real_file:
        whole = cost.cost([[c[k] for k in cost.KINDS] for c in parsed.calls], rows, config.model)
        if whole.extra and not whole.unpriced:
            price = dict(price, usd=profile(config.model).usd(whole.units))
    return price, rows


class Run(runner._Run):
    """One invocation of `runner.run` for a plan of protocol cc-2."""

    def __init__(self, setup: Setup, *given: Any):
        super().__init__(*given)
        self.setup = setup
        self.names = _in_order(self.plan["arms"])
        self.envs: Dict[str, Dict[str, str]] = {}
        self.folder: Optional[folder.Folder] = None
        self.smoke = smoke_split()

    # -- before the sessions

    def _preflight(self) -> Dict[str, Any]:
        """The runner's checks, then the agent's version against the lists once more, each arm's environment, and
        `files_cwd`, which must be empty."""
        pre = super()._preflight()
        problem = lists.version_problem(self.setup.lists, pre["version"])
        if problem is not None:
            raise guard.GuardError(problem)
        self.envs = {n: arms.clean_env(self.config, n, *guard.host_env()) for n in self.names}
        documents = {live_prompts.doc_path(self.plan["dataset"], s["doc_id"]): self.split.docs[s["doc_id"]].markdown
                     for s in self.plan["sessions"]}
        documents[SMOKE_PATH] = self.smoke.docs[SMOKE_DOC_ID].markdown
        self.folder = _open_folder(self.config, self.names, documents, self.log)
        return pre

    def _prepare(self) -> runner.Inputs:
        """The runner's files, and the built-in document of the warm-ups beside the plan's."""
        inputs = super()._prepare()
        runner._put(self.run_dir / "docs" / SMOKE_PATH, self.smoke.docs[SMOKE_DOC_ID].markdown)
        return inputs

    def _more_of_start(self) -> Dict[str, Any]:
        return {"lists_sha256": self.setup.lists_sha256, "plugin_sha256": self.setup.plugin_sha256,
                "arms": {n: {"argv": arms.argv_template(self.config, n), "env_names": sorted(self.envs[n]),
                             "cwd": "files_cwd" if arms.get(n).real_file else "session_cwd"} for n in self.names}}

    # -- the sessions

    def _sessions(self) -> int:
        """One warm-up per family that still has an unfinished session, then the planned sessions."""
        records = journal.read(self.run_dir)[0]
        self.spent = journal.spend(records)
        state = journal.state(records)
        unfinished = {arms.get(s["arm"]).family for s in self.plan["sessions"]
                      if not state.get((s["qid"], s["arm"]), {}).get("final")}
        first: Dict[str, str] = {}
        for name in self.names:
            first.setdefault(arms.get(name).family, name)
        for family, name in first.items():
            if family in unfinished:
                last = max((r["attempt"] for r in records if r["type"] == "warmup" and r["family"] == family),
                           default=0)
                code = self._warm(family, name, last)
                if code is not None:
                    return code
        return super()._sessions()

    def _warm(self, family: str, name: str, last: int) -> Optional[int]:
        """The warm-up of a family in one of its arms, started again when it ends as error or timeout. The exit code
        when the run stops here, else None."""
        for _ in range(WARMUP_TRIES):
            code = self._before_attempt()
            if code is not None:
                return code
            rec = self._warmup(family, name, self._next_attempt(f"warmup-{family}", last))
            code = self._after_attempt(rec)
            if code is not None:
                return code
            if rec["status"] not in runner.RETRIED:
                return None
        return self.stop("errors", f"the warm-up of the family {family} ended {WARMUP_TRIES} times as error or "
                                   "timeout", 4)

    def _before_attempt(self) -> Optional[int]:
        """The runner's checks, then `files_cwd` once more: nothing may have come into it since the last session."""
        code = super()._before_attempt()
        if code is None and self.folder is not None:
            strays = self.folder.strays()
            if strays:
                return self.stop(runner.CWD_CHANGED, f"before a session: {strays}", 3)
        return code

    def _launch(self, arm: str, doc: Doc, path: str, prompt: str, sdir: Path) -> runner.Launch:
        parser = stream.Parser(self.config.model, helper_models=self.config.helper_models,
                               expected=arms.expected(arm, self.setup.lists["arms"][arm]))
        return _launch(self.config, arm, doc, path, prompt, sdir, self.run_dir / "docs" / path, self.envs[arm], parser,
                       self.folder)

    def _warmup(self, family: str, name: str, attempt: int) -> Dict[str, Any]:
        """Run one warm-up on the built-in document and question, journal its record (type `warmup`), and return it.
        Its cost and its weekly reading count; nothing else is made of it."""
        config = self.config
        nonce = live_prompts.nonce(self.run_dir.name, canonical([config.model, "warmup", family, name]), attempt)
        known = {"type": "warmup", "family": family, "arm": name, "attempt": attempt, "nonce": nonce}
        sdir = self.run_dir / "sessions" / f"warmup-{family}-a{attempt}"
        sdir.mkdir(parents=True)

        def record(parsed: stream.Parsed, agent: runner.AgentRun, started: str, wall: float) -> Dict[str, Any]:
            flags = runner.flags_of(parsed, agent)
            runner._text_file(sdir / "stderr.txt", runner.stderr_text(agent.stderr))
            priced, rows = _priced(runner.price(parsed.calls, parsed.side, config.model, flags), parsed, config, name)
            return dict(
                known, status=runner.status_of(parsed, agent), flags=sorted(flags), started=started,
                ended=journal.now(), wall_s=round(wall, 3), exit_code=agent.exit_code, signal=agent.signum,
                stop=runner.stop_of(parsed, agent),
                init=parsed.init, calls=parsed.calls, side=parsed.side, result=parsed.result, price=priced, totals=rows,
                rate_limits=parsed.rate_limits, retries=parsed.retries,
                tokens_in=sum(c["input"] + c["write"] + c["read"] for c in parsed.calls),
                tokens_out=sum(c["output"] for c in parsed.calls), cwd_changes=list(agent.changed))

        prompt = live_prompts.question_turn(nonce, SMOKE_PATH, self.smoke.questions[0])
        launch = self._launch(name, self.smoke.docs[SMOKE_DOC_ID], SMOKE_PATH, prompt, sdir)
        return self._journaled(launch, record, known, f"warm-up {family} {name} attempt {attempt}")

    # -- the record of a session

    def _reads(self, arm: str, sdir: Path, parsed: stream.Parsed, path: str, prepared: Prepared,
               item: Optional[datasets.Item], flags: set) -> Dict[str, Any]:
        """The runner's fields from the tool server's log; all null in the arms that have no such server."""
        if arms.get(arm).real_file:
            return {"tool_calls": None, "first_read": None, "all_reads": None, "fallback": None}
        return super()._reads(arm, sdir, parsed, path, prepared, item, flags)

    def _record(self, s: Dict[str, Any], attempt: int, failures: int, key: Dict[str, Any], nonce: str, sdir: Path,
                parsed: stream.Parsed, agent: runner.AgentRun, started: str, wall: float) -> Dict[str, Any]:
        """The runner's record with more fields: `received` (`received.measure`), `denials` (the permission denials
        that the result lines count, null without one), `cwd_changes` (what the session left changed in `files_cwd`),
        `cycles` (the number of result lines), `answer_cycle` (the one the answer is from, counted from 1, null when
        no result line has a text), `side_same` (the helpers' model calls on the session's model) and
        `totals` (`cost.totals`, null without a result line). Its price is that of `_priced`."""
        record = super()._record(s, attempt, failures, key, nonce, sdir, parsed, agent, started, wall)
        record["received"] = received.measure(self.inputs.docs[s["doc_id"]].markdown, self.inputs.items[s["qid"]],
                                              received.calls_of(parsed), parsed.side_calls)
        record["denials"] = None if parsed.result is None else parsed.result["permission_denials"]
        record["cwd_changes"] = list(agent.changed)
        record.update(cycles=parsed.cycles, answer_cycle=parsed.answer_cycle, side_same=parsed.side_same)
        record["price"], record["totals"] = _priced(record["price"], parsed, self.config, s["arm"])
        return record


# ---------------------------------------------------------------- cc lists

class _InitLine(stream.Parser):
    """Reads a session's stream up to its init line and ends the session there (LISTED). The line's names are taken
    as they are; what else the guard says about it, and about any line before it, is a stop as in a run."""

    names: Dict[str, Optional[List[str]]] = {}  # `stream.init_names` of the line: for the console only

    def _init(self, obj: dict) -> Optional[stream.Stop]:
        self.expected = stream.shown(obj)
        self.names = stream.init_names(obj)
        return super()._init(obj) or LISTED


def _first_line(launch: runner.Launch, name: str, timing: runner.Timing,
                exit_grace_s: float) -> Tuple[Optional[Dict[str, Any]], str]:
    """(the parser's record of the init line, "") of one session, which is ended as soon as the line is read, or
    (None, why there is no such line). GuardError for a stop as in a run and for a changed folder; Interrupted when a
    signal ended the session."""
    mask = signal.pthread_sigmask(signal.SIG_BLOCK, [])
    try:
        agent = runner.run_session(launch, Path(os.devnull), timing, exit_grace_s)
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)
    if agent.interrupted:
        raise runner.Interrupted(agent.signum or signal.SIGINT)
    stop = launch.parser.stop
    if stop is not None and stop is not LISTED:
        raise guard.GuardError(f"{name}: {stop.reason}: {stop.detail}")
    if agent.changed:
        raise guard.GuardError(f"{name}: the session changed files_cwd: {'; '.join(agent.changed)}")
    if stop is None:
        return None, f"no init line within {timing.timeout_s:g} s" if agent.timed_out else \
            "the agent ended without an init line"
    return launch.parser.init, ""


def make_lists(config: Config, names: Sequence[str], log: Callable[[str], None] = print,
               show_names: bool = False, _timing: Optional[runner.Timing] = None) -> Dict[str, Any]:
    """The content of a lists file (`lists`) for these arms, from the agent itself.

    One session per arm starts exactly as in a run, on the built-in document
    and question. Its init line is read, its process group is ended at once,
    and nothing after that line is read or kept. By then the agent may have
    sent a first model request, which nothing counts (`log` says so). With
    `show_names` the skills, agents and slash commands of every arm go to
    `log` too, through `stream.safe_name`; the lists hold their hash. The
    checks before a run come first (configuration, plugin, preflight,
    `files_cwd`). What an arm must show and does not is in `problems`, and so
    is an arm without an init line, which has no lists. GuardError when a check fails, when the init
    line names an API key source other than `none` or another model, and when
    a session changed `files_cwd`; then there are no lists at all.
    """
    validate(config)
    names = _in_order(names)
    arms.check_config(config, names)
    if any(arms.get(n).plugins for n in names):
        arms.check_plugin(config)
    guard.ensure_session_cwd(config.session_cwd)
    pre = guard.preflight(config)
    split = smoke_split()
    doc, question = split.docs[SMOKE_DOC_ID], split.questions[0]
    holder = _open_folder(config, names, {SMOKE_PATH: doc.markdown}, log)
    out: Dict[str, Any] = {"protocol": PROTOCOL_2, "agent": pre["agent"], "version": pre["version"],
                           "model": config.model, "arms": {}, "problems": []}
    with tempfile.TemporaryDirectory(prefix="cc-lists-") as tmp, runner._signals():
        markdown_file = Path(tmp) / "document.md"
        markdown_file.write_bytes(doc.markdown.encode("utf-8"))
        log("one session per arm is started and ended at its first line; a first model request may already be out, and "
            "nothing of it is read or counted")
        for name in names:
            sdir = Path(tmp) / name
            sdir.mkdir()
            nonce = live_prompts.nonce("lists", canonical([config.model, name]), 1)
            launch = _launch(config, name, doc, SMOKE_PATH, live_prompts.question_turn(nonce, SMOKE_PATH, question),
                             sdir, markdown_file, arms.clean_env(config, name, *guard.host_env()),
                             _InitLine(config.model), holder)
            init, why = _first_line(launch, name, _timing or runner.Timing(config.timeout_s), config.exit_grace_s)
            if init is None:
                out["problems"].append(f"{name}: {why}")
                continue
            block = lists.block(init)
            out["arms"][name] = block
            found = lists.problems(config, name, block) + lists.server_problems(name, init)
            version = runner.version_number(init["version"])
            if version != pre["version"]:
                found.append(f"{name}: the init line gives the version {version or 'none'}, the preflight "
                             f"{pre['version']}")
            out["problems"] += found
            log(f"{name}: tools {len(block['tools'])}, plugins {len(block['plugins'])}, servers "
                f"{len(block['servers'])}, problems {len(found)}")
            for kind, shown in launch.parser.names.items() if show_names else ():
                log(f"{name}: {kind}: " + ("none listed" if not shown else ", ".join(map(stream.safe_name, shown))))
    return out
