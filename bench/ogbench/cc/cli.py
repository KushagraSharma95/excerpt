"""Command line of the sessions with the command-line agent: python -m ogbench cc <command> ...

Commands: check, init-config, smoke, plan-trial, run, status, export,
calibrate. A usage error is one line on stderr with exit code 2. `check`
exits 3 when a preflight check fails (for example, the login is not a
subscription); `smoke` and `run` return the runner's exit code (0 done or
limit reached, 3 guard stop, 4 repeated errors, 5 version change, 6 a
session record that could not be written, 130 Ctrl-C, 143 SIGTERM, 129
SIGHUP). Everything printed is built from whitelisted fields, and the home
directory is printed as `~`.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .. import datasets, tokens
from ..datasets import Doc, Question, Split
from ..files import InputError
from . import guard, journal, report, runner, stream
from . import plan as plans
from .command import CommandError
from .spec import ARMS, CACHE_TTLS, ISOLATIONS, MODELS, PROTOCOL, Config, ConfigError, validate

# The built-in document of `smoke`: plain prose in six sections; the answer is in "History".
SMOKE_DOC_ID = "harbour-library"
SMOKE_TITLE = "The Harbour Library"
SMOKE_SECTIONS = (
    ("Overview", "The Harbour Library is a small public library on the waterfront of a fishing town. It lends books, "
                 "keeps the town records and runs a reading room that is open every day of the week."),
    ("History", "The library began as a shelf of donated books in the back room of the harbour office. "
                "In 1931 the library moved into the old customs house on Quay Street, where it still stands. "
                "The move doubled the space for books and gave the town its first reading room."),
    ("Building", "The customs house is a two storey stone building with tall windows that face the sea. "
                 "The ground floor holds the lending shelves; the upper floor holds the reading room and the archive."),
    ("Collections", "The collections cover local history, fishing and boat building, tide tables, novels and a "
                    "children's corner. The archive keeps letters, photographs and harbour logs donated by families."),
    ("Opening hours", "The lending desk opens at nine in the morning and closes at six in the evening. On Sundays "
                      "only the reading room is open, from ten until four."),
    ("Membership", "Anyone who lives or works in the town can join for free. Visitors may read in the reading room "
                   "without joining, but only members can borrow books or use the archive."),
)
SMOKE_QUESTION = "In which year did the library move into the old customs house?"
SMOKE_EVIDENCE = "In 1931 the library moved into the old customs house on Quay Street, where it still stands."
SMOKE_ANSWERS = [{"answer": {"unanswerable": False, "extractive_spans": ["1931"], "free_form_answer": "",
                             "yes_no": None, "evidence": [SMOKE_EVIDENCE]}}]


class _UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    """An argument parser whose errors become one line and exit code 2 (see `main`)."""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise _UsageError(message)


def _positive(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected a positive integer, not {text!r}") from None
    if value < 1:
        raise argparse.ArgumentTypeError(f"expected a positive integer, not {text!r}")
    return value


def _parser() -> argparse.ArgumentParser:
    p = _Parser(prog="python -m ogbench cc", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="command", required=True, parser_class=_Parser)

    s = sub.add_parser("check", help="preflight only: version, subscription login, session directory")
    s.add_argument("--config", type=Path, required=True)
    s.add_argument("--keys", action="store_true",
                   help="also print the key names and value types of the login check's JSON (never a value)")

    s = sub.add_parser("init-config", help="write a run configuration")
    s.add_argument("--claude", required=True, help="absolute path of the agent's executable")
    s.add_argument("--session-cwd", required=True, help="the empty directory every session runs in")
    s.add_argument("--model", required=True, choices=sorted(MODELS))
    s.add_argument("--cache-ttl", default="5m", choices=CACHE_TTLS)
    s.add_argument("--isolation", default="sources", choices=ISOLATIONS)
    s.add_argument("--tolerate", nargs="+", action="extend", default=[], metavar="NAME",
                   help="tool names to add to tolerated_tools, besides the default ones")
    s.add_argument("--out", type=Path, default=None, help="file to write (default: print it)")

    s = sub.add_parser("smoke", help="one session on a built-in document, then a JSON summary")
    s.add_argument("--config", type=Path, required=True)
    s.add_argument("--run-dir", type=Path, required=True)
    s.add_argument("--arm", default="nodes", choices=ARMS)
    s.add_argument("--big", type=_positive, default=None, help="pad the document to about N tokens")
    s.add_argument("--tolerate", nargs="+", action="extend", default=[], metavar="NAME",
                   help="tool names to tolerate in this smoke run, besides the configured ones")

    s = sub.add_parser("plan-trial", help="write a trial plan from QASPER train")
    s.add_argument("--data", type=Path, required=True)
    s.add_argument("--seed", type=int, required=True)
    s.add_argument("--questions", type=_positive, default=10)
    s.add_argument("--model", default="haiku", choices=sorted(MODELS))
    s.add_argument("--max-file-tokens", type=_positive, default=1000000)
    s.add_argument("--out", type=Path, required=True)

    s = sub.add_parser("run", help="run or resume a plan")
    s.add_argument("--config", type=Path, required=True)
    s.add_argument("--plan", type=Path, required=True)
    s.add_argument("--data", type=Path, required=True)
    s.add_argument("--run-dir", type=Path, required=True)
    s.add_argument("--limit", type=_positive, default=None, help="finish at most N sessions in this invocation")
    s.add_argument("--break-lock", action="store_true", help="remove a stale journal lock first")
    s.add_argument("--ack-stop", default=None, metavar="REASON",
                   help="acknowledge the last run's stop (its reason exactly), once its cause is dealt with")

    for name, text in (("status", "progress, tokens and price of a run"),
                       ("export", "one compact JSON line per final session"),
                       ("calibrate", "a summary for sizing a study")):
        s = sub.add_parser(name, help=text)
        s.add_argument("--run-dir", type=Path, required=True)
    s.add_argument("--allow-stand-in", action="store_true", help="summarise a run made with the stand-in agent")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run one command; returns its exit code."""
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except _UsageError as e:
        _log(f"ogbench cc: error: {e}")
        return 2
    try:
        return COMMANDS[args.command](args)
    except guard.GuardError as e:  # only `check` lets these through; the runner journals its own
        _log(f"ogbench cc {args.command}: {e}")
        return 3
    except (InputError, ConfigError, plans.PlanError, CommandError, journal.JournalError, report.ReportError) as e:
        _log(f"ogbench cc {args.command}: error: {e}")
        return 2
    except OSError as e:
        _log(f"ogbench cc {args.command}: error: {e.strerror or e}: {e.filename or ''}".rstrip(": "))
        return 2


def _show(obj: Any) -> None:
    """Print JSON on stdout, with the home directory as `~` (see `stream.scrub`)."""
    print(stream.scrub(json.dumps(obj, indent=1, ensure_ascii=True)))


def _config(path: Path) -> Config:
    return Config.from_json(Path(path).read_text(encoding="utf-8"))


def _check(args: argparse.Namespace) -> int:
    config = _config(args.config)
    guard.ensure_session_cwd(config.session_cwd)
    keys = guard.auth_keys(config) if args.keys else None
    try:
        out, code = guard.preflight(config), 0
    except guard.GuardError as e:
        if keys is None:
            raise
        _log(f"ogbench cc check: {e}")
        out, code = {}, 3
    if keys is not None:
        out["auth_keys"] = keys
    _show(out)
    return code


def _init_config(args: argparse.Namespace) -> int:
    if not os.path.isabs(args.claude):
        raise ConfigError(f"--claude must be an absolute path, not {args.claude!r}")
    config = Config(claude_cmd=(args.claude,), model=MODELS[args.model],
                    session_cwd=os.path.abspath(args.session_cwd), cache_ttl=args.cache_ttl,
                    isolation=args.isolation)
    if args.tolerate:
        config = dataclasses.replace(config, tolerated_tools=config.tolerated_tools + tuple(args.tolerate))
    validate(config)
    if args.out is None:
        print(stream.scrub(config.to_json()))
        return 0
    if args.out.exists():
        raise ConfigError(f"{args.out} exists; choose another --out")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(config.to_json() + "\n", encoding="utf-8")
    print(stream.scrub(f"{args.out}: model {config.model}, cache {config.cache_ttl}, isolation {config.isolation}"))
    return 0


def smoke_split(big: Optional[int] = None) -> Split:
    """The built-in document and its one question; `big` pads it with filler sections to about that many tokens."""
    parts = [f"# {SMOKE_TITLE}", ""]
    for heading, text in SMOKE_SECTIONS:
        parts += [f"## {heading}", "", text, ""]
    markdown = "\n".join(parts)
    size = tokens.count(markdown)  # the estimate adds up over lines, so sections can be counted one by one
    k = 0
    while big is not None and size < big:
        k += 1
        notes = " ".join(f"Note {k}-{j}: the volunteers counted {k * 7 + j} crates of old newspapers, sorted "
                         f"them by decade and stored them on shelf {k}." for j in range(1, 9))
        section = f"\n## Storage room {k}\n\n{notes}\n"
        markdown += section
        size += tokens.count(section)
    doc = Doc(SMOKE_DOC_ID, SMOKE_TITLE, markdown)
    question = Question("smoke-1", SMOKE_DOC_ID, SMOKE_QUESTION, [[SMOKE_EVIDENCE]], SMOKE_ANSWERS)
    return Split("smoke", "synthetic", {SMOKE_DOC_ID: doc}, [question])


def smoke_plan(split: Split, model: str, arm: str) -> Dict[str, Any]:
    """The one-session plan of a smoke run."""
    doc = split.docs[SMOKE_DOC_ID]
    plan = {"protocol": PROTOCOL, "kind": "smoke", "seed": 0, "dataset": split.dataset, "split": split.split,
            "model": model, "thresholds": [],
            "sessions": [{"n": 0, "qid": "smoke-1", "doc_id": doc.doc_id, "arm": arm, "stratum": None,
                          "file_tokens": tokens.count(doc.markdown)}]}
    plans.validate(plan)
    return plan


def _log(line: str) -> None:
    """One line on stderr, with the home directory as `~`."""
    print(stream.scrub(line), file=sys.stderr)


def _say(line: str) -> None:
    """One line on stdout, with the home directory as `~`."""
    print(stream.scrub(line), flush=True)


def _smoke(args: argparse.Namespace) -> int:
    config = _config(args.config)
    if args.tolerate:
        config = dataclasses.replace(config, tolerated_tools=config.tolerated_tools + tuple(args.tolerate))
        validate(config)
    if (args.run_dir / journal.JOURNAL).exists():
        raise InputError(f"{args.run_dir} already holds a run; use a new --run-dir for a smoke run")
    split = smoke_split(args.big)
    code = runner.run(config, smoke_plan(split, config.model, args.arm), split, args.run_dir, log=_log)
    records, _ = journal.read(args.run_dir)
    sessions = [r for r in records if r.get("type") == "session"]
    stops = [r for r in records if r.get("type") == "run_stop"]
    summary: Dict[str, Any] = {"exit_code": code}
    if sessions:
        r = sessions[-1]
        summary.update({k: r.get(k) for k in ("status", "flags", "stop", "init", "calls", "side", "identity",
                                                "tool_calls", "first_read", "fallback", "result", "price",
                                                "rate_limits", "retries", "shape")})
        summary["answer"] = {k: (r.get("answer") or {}).get(k) for k in ("has_final", "f1_final", "f1_full")}
    if stops:
        summary["run_stop"] = {k: stops[-1].get(k) for k in ("reason", "detail", "needs_ack")}
    _show(summary)
    return code


def _plan_trial(args: argparse.Namespace) -> int:
    if args.out.exists():
        raise InputError(f"{args.out} exists; choose another --out")
    split = datasets.load("qasper", args.data, "train")
    plan = plans.trial(split, args.seed, args.questions, MODELS[args.model], args.max_file_tokens)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    plans.dump(plan, args.out)
    counts: List[int] = [sum(1 for s in plan["sessions"] if s["stratum"] == k) // 2 for k in range(3)]
    print(stream.scrub(f"{args.out}: {len(plan['sessions']) // 2} questions, {len(plan['sessions'])} sessions, "
                       f"questions per stratum {counts}, plan sha256 {plans.plan_hash(plan)}"))
    return 0


def _run(args: argparse.Namespace) -> int:
    config = _config(args.config)
    plan = plans.load(args.plan)
    try:
        split = datasets.load(plan["dataset"], args.data, plan["split"])
    except ValueError as e:
        raise InputError(str(e)) from None
    if args.break_lock:
        _say(journal.break_lock(args.run_dir))
    return runner.run(config, plan, split, args.run_dir, limit=args.limit, log=_say, ack=args.ack_stop)


def _status(args: argparse.Namespace) -> int:
    _show(report.status(args.run_dir))
    return 0


def _export(args: argparse.Namespace) -> int:
    for line in report.export_lines(args.run_dir):
        print(line)
    return 0


def _calibrate(args: argparse.Namespace) -> int:
    _show(report.calibrate(args.run_dir, allow_stand_in=args.allow_stand_in))
    return 0


COMMANDS = {"check": _check, "init-config": _init_config, "smoke": _smoke, "plan-trial": _plan_trial, "run": _run,
            "status": _status, "export": _export, "calibrate": _calibrate}
