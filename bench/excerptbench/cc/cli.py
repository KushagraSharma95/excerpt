"""Command line of the sessions with the command-line agent: python -m excerptbench cc <command> ...

Commands: check, init-config, smoke, plan-trial, offline-rows, plan-study,
plan-installed, check-plan, lists, run, status, export, calibrate, params,
predict, analyse, picks, review, compare, earlier, same-search.
A usage error is one line on stderr with exit code 2, and so is a refused
input. `check` and `lists` exit 3 when a preflight check fails (for example,
the login is not a subscription), and `lists` also when an arm does not show
what it must; `smoke` and `run` return the runner's exit code (0
done, limit reached, or the weekly or the spending ceiling met, 3 guard
stop, 4 repeated errors, 5 version change, 6 a session record that could
not be written, 130 Ctrl-C, 143 SIGTERM, 129 SIGHUP). Everything printed is
built from whitelisted fields, and the home directory is printed as `~`. No
command overwrites a file.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .. import datasets, tokens
from ..datasets import Split
from ..files import InputError
from . import (analyse, compare, compare_text, earlier, forecast, guard, installed, journal, lists, picks, report,
               review, runner, same_search, stream, study)
from . import plan as plans
from .command import CommandError
from .smoke import SMOKE_DOC_ID, SMOKE_EVIDENCE, smoke_split  # noqa: F401 (the tests read them all here)
from .spec import (ARMS, ARMS_2, CACHE_TTLS, DEFAULT_VARIANT, INSTRUCTION_VARIANTS, ISOLATIONS, KINDS_2, MODELS,
                   PROTOCOL, PROTOCOL_2, Config, ConfigError, validate)

SEED_2 = 20261228  # the seed that prereg/addendum-2.md fixes for the draws of cc compare and cc earlier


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


def _ceiling(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected a number above 0 and at most 1, not {text!r}") from None
    if not 0 < value <= 1:
        raise argparse.ArgumentTypeError(f"expected a number above 0 and at most 1, not {text!r}")
    return value


def _usd(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected a number of USD above 0, not {text!r}") from None
    if not (math.isfinite(value) and value > 0):
        raise argparse.ArgumentTypeError(f"expected a number of USD above 0, not {text!r}")
    return value


def _context(text: str) -> int:
    if not re.fullmatch(r"[0-9]{1,15}", text):
        raise argparse.ArgumentTypeError(f"expected a non-negative integer of at most 15 digits, not {text!r}")
    return int(text)


def _parser() -> argparse.ArgumentParser:
    p = _Parser(prog="python -m excerptbench cc", description=__doc__.split("\n")[0])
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
    s.add_argument("--max-budget-usd", type=float, default=None, metavar="X",
                   help="the agent's budget per session (default 0.25)")
    s.add_argument("--helper-model", nargs="+", action="extend", default=[], choices=sorted(MODELS),
                   metavar="NAME", help="models besides --model that a result may name (haiku, sonnet, ...)")
    s.add_argument("--files-cwd", default=None, metavar="DIR",
                   help="for plans of protocol cc-2: the empty directory of the arms whose document is a real file; "
                        "not --session-cwd, inside it or around it")
    s.add_argument("--plugin-dir", default=None, metavar="DIR", help="for plans of protocol cc-2: the plugin's folder")
    s.add_argument("--plugin-sha256", default=None, metavar="HEX",
                   help="the digest that the plugin's folder must have (default: that of the release under test)")
    s.add_argument("--max-turns-files", type=_positive, default=None, metavar="N",
                   help="turn limit of the arms whose document is a real file (default 16)")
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

    s = sub.add_parser("offline-rows", help="reduce the offline rows to the study's table")
    s.add_argument("--rows", type=Path, required=True, help="the offline stage's rows (confirm_rows.jsonl)")
    s.add_argument("--out", type=Path, required=True)

    s = sub.add_parser("plan-study", help="write a study plan from the offline table")
    s.add_argument("--offline", type=Path, required=True, help="the offline table or rows file")
    s.add_argument("--split", required=True, choices=("train", "test"))
    s.add_argument("--kind", required=True, choices=sorted(study.SPLIT_OF_KIND))
    s.add_argument("--seed", type=int, required=True)
    s.add_argument("--per-stratum", type=_positive, required=True)
    s.add_argument("--model", default="haiku", choices=sorted(MODELS))
    s.add_argument("--instructions", default=DEFAULT_VARIANT, choices=sorted(INSTRUCTION_VARIANTS))
    s.add_argument("--exclude", nargs="+", action="extend", default=[], type=Path, metavar="PLAN",
                   help="leave out the questions of these plans")
    s.add_argument("--within", type=Path, default=None, metavar="PLAN",
                   help="draw only from this plan's questions, in its order")
    s.add_argument("--out", type=Path, required=True)

    s = sub.add_parser("plan-installed", help="write a plan of protocol cc-2 (the plugin as installed) on questions "
                                              "of a cc-1 plan")
    s.add_argument("--base", type=Path, required=True, metavar="PLAN",
                   help="the cc-1 plan whose questions are drawn from; its split must fit --kind")
    s.add_argument("--first", type=Path, default=None, metavar="PLAN",
                   help="a cc-1 plan on some of those questions: all of them are taken before any is drawn")
    s.add_argument("--per-stratum", type=_positive, required=True, metavar="N", help="questions per size stratum")
    s.add_argument("--seed", type=int, required=True)
    s.add_argument("--arms", nargs="+", action="extend", required=True, choices=ARMS_2, metavar="ARM",
                   help=f"one session per question in each of these arms ({', '.join(ARMS_2)})")
    s.add_argument("--model", required=True, choices=sorted(MODELS))
    s.add_argument("--kind", required=True, choices=KINDS_2,
                   help="rehearsal: the split train; installed: the split test")
    s.add_argument("--out", type=Path, required=True)

    s = sub.add_parser("check-plan", help="check a plan against the data (and its predictions) without running")
    s.add_argument("--plan", type=Path, required=True)
    s.add_argument("--data", type=Path, required=True)
    s.add_argument("--predictions", type=Path, default=None, metavar="DIR")

    s = sub.add_parser("lists", help="write the lists file of protocol cc-2: the tools, plugins and servers that the "
                                     "agent shows at the start of a session in each arm")
    s.add_argument("--config", type=Path, required=True)
    s.add_argument("--arms", nargs="+", action="extend", required=True, choices=ARMS_2, metavar="ARM",
                   help=f"one session is started, and ended at once, in each of these arms ({', '.join(ARMS_2)})")
    s.add_argument("--show-names", action="store_true",
                   help="also print the skills, agents and slash commands of every arm; the file holds only their hash")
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
    s.add_argument("--predictions", type=Path, default=None, metavar="DIR",
                   help="the predictions made for a main or secondary plan (cc predict)")
    s.add_argument("--stop-at-utilization", type=_ceiling, default=None, metavar="U",
                   help="stop once a session's last weekly utilization reading is at least U (0 < U <= 1)")
    s.add_argument("--stop-at-usd", type=_usd, default=None, metavar="X",
                   help="stop once the run's spend at list prices, every attempt counted, is at least X USD")
    s.add_argument("--lists", type=Path, default=None, metavar="FILE",
                   help="the lists file of cc lists (required for a plan of protocol cc-2, refused for another)")
    s.add_argument("--plan-sha256", default=None, metavar="HEX",
                   help="the plan's SHA-256 as cc check-plan prints it (required for a plan of the kind installed)")

    for name, text in (("status", "progress, tokens and price of a run"),
                       ("export", "one compact JSON line per final session"),
                       ("calibrate", "a summary for sizing a study")):
        s = sub.add_parser(name, help=text)
        s.add_argument("--run-dir", type=Path, required=True)
        if name == "export":
            s.add_argument("--out", type=Path, default=None, help="file to write (default: print the lines)")
    s.add_argument("--allow-stand-in", action="store_true", help="summarise a run made with the stand-in agent")

    s = sub.add_parser("compare", help="the arms of a cc-2 run side by side, without bars: costs, calls, seconds, "
                                       "reads, which tools the agent picked, as compare.json and compare.md")
    s.add_argument("--export", type=Path, nargs="+", required=True, metavar="FILE")
    s.add_argument("--plan", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True, metavar="DIR")
    s.add_argument("--earlier", type=Path, default=None, metavar="FILE",
                   help="the earlier.json that cc earlier wrote for the same plan")
    s.add_argument("--subset", type=Path, default=None, metavar="PLAN",
                   help="only the questions that this plan holds too; a plan of either protocol")
    s.add_argument("--resamples", type=_positive, default=10000)
    s.add_argument("--seed", type=int, default=SEED_2)
    s.add_argument("--allow-stand-in", action="store_true", help="take sessions of the stand-in agent")

    s = sub.add_parser("earlier", help="what an earlier cc-1 run gave on the questions of a cc-2 plan, as earlier.json "
                                       "and earlier.md")
    s.add_argument("--plan", type=Path, required=True, help="the cc-2 plan")
    s.add_argument("--export", type=Path, nargs="+", required=True, metavar="FILE", help="exports of the cc-1 run")
    s.add_argument("--ran-on", required=True, metavar="YYYY-MM-DD",
                   help="the day of the earlier run, which no export line tells; the record states it")
    s.add_argument("--out", type=Path, required=True, metavar="DIR")
    s.add_argument("--subset", type=Path, default=None, metavar="PLAN",
                   help="only the questions that this plan holds too; a plan of either protocol")
    s.add_argument("--resamples", type=_positive, default=10000)
    s.add_argument("--seed", type=int, default=SEED_2)
    s.add_argument("--allow-stand-in", action="store_true", help="take sessions of the stand-in agent")

    s = sub.add_parser("same-search", help="compare the text that the study's search and the plugin's search deliver, "
                                           "for every question of a plan; no agent, no model")
    s.add_argument("--plan", type=Path, required=True)
    s.add_argument("--data", type=Path, required=True)
    s.add_argument("--config", type=Path, required=True, help="the configuration with plugin_dir and plugin_sha256")
    s.add_argument("--out", type=Path, required=True)

    s = sub.add_parser("params", help="the parameters of the predictions, from sessions on the split train")
    s.add_argument("--export", type=Path, nargs="+", required=True, metavar="FILE")
    s.add_argument("--plan", type=Path, required=True)
    s.add_argument("--offline", type=Path, required=True)
    s.add_argument("--out", type=Path, default=None, help="also write the parameters to this file")
    s.add_argument("--allow-stand-in", action="store_true", help="take sessions of the stand-in agent")

    s = sub.add_parser("predict", help="predicted costs of a plan's sessions, with their manifest")
    s.add_argument("--plan", type=Path, required=True)
    s.add_argument("--offline", type=Path, required=True)
    s.add_argument("--params", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True, metavar="DIR")
    s.add_argument("--allow-other-instructions", action="store_true",
                   help="take parameters of another instruction variant than the plan's (the model must match)")

    s = sub.add_parser("analyse", help="the study's measures from export files, the plan and its predictions")
    s.add_argument("--export", type=Path, nargs="+", required=True, metavar="FILE")
    s.add_argument("--plan", type=Path, required=True)
    s.add_argument("--predictions", type=Path, required=True, metavar="DIR")
    s.add_argument("--out", type=Path, required=True, metavar="DIR")
    s.add_argument("--resamples", type=_positive, default=10000)
    s.add_argument("--seed", type=int, default=20261215)
    s.add_argument("--allow-stand-in", action="store_true", help="take sessions of the stand-in agent")

    s = sub.add_parser("picks", help="after the sessions, without bars: constant guesses, picks of one arm per "
                                     "question, the offline size rule replayed, the cost formulas with more context")
    s.add_argument("--export", type=Path, nargs="+", required=True, metavar="FILE")
    s.add_argument("--plan", type=Path, required=True)
    s.add_argument("--predictions", type=Path, required=True, metavar="DIR")
    s.add_argument("--params", type=Path, required=True, metavar="FILE",
                   help="the parameters the predictions were made from")
    s.add_argument("--calibration", type=Path, required=True, metavar="FILE",
                   help="the summary of an offline run (confirm_summary.json)")
    s.add_argument("--out", type=Path, required=True, metavar="DIR")
    s.add_argument("--context", type=_context, nargs="+", default=list(picks.CONTEXTS), metavar="N",
                   help="extra tokens of context for the forecast (default: "
                        f"{' '.join(str(x) for x in picks.CONTEXTS)})")
    s.add_argument("--resamples", type=_positive, default=10000)
    s.add_argument("--seed", type=int, default=20261215)
    s.add_argument("--allow-stand-in", action="store_true", help="take sessions of the stand-in agent")

    s = sub.add_parser("review", help="after the sessions, without bars, added after a review of the write-up: the "
                                      "costs in cents, calls and seconds and from a cold cache, answers by first "
                                      "read, second searches, more context, the order of the plan")
    s.add_argument("--export", type=Path, nargs="+", required=True, metavar="FILE")
    s.add_argument("--plan", type=Path, required=True)
    s.add_argument("--predictions", type=Path, default=None, metavar="DIR",
                   help="the plan's predictions (required for a main or secondary plan)")
    s.add_argument("--out", type=Path, required=True, metavar="DIR")
    s.add_argument("--context", type=_context, nargs="+", default=list(picks.CONTEXTS), metavar="N",
                   help="extra tokens of context the recorded calls are priced again with (default: "
                        f"{' '.join(str(x) for x in picks.CONTEXTS)})")
    s.add_argument("--first", type=_positive, default=None, metavar="N",
                   help="compare the pairs among the first N questions of the plan with the others")
    s.add_argument("--samples", type=Path, nargs="+", default=[], metavar="PLAN",
                   help="plans whose questions should be the first of this plan; without --first, N is their number")
    s.add_argument("--parts", type=_positive, default=review.PARTS, metavar="N",
                   help=f"cut the pairs in the plan's order into N parts (default: {review.PARTS})")
    s.add_argument("--resamples", type=_positive, default=10000)
    s.add_argument("--seed", type=int, default=20261215)
    s.add_argument("--allow-stand-in", action="store_true", help="take sessions of the stand-in agent")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run one command; returns its exit code."""
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except _UsageError as e:
        _log(f"excerptbench cc: error: {e}")
        return 2
    try:
        return COMMANDS[args.command](args)
    except guard.GuardError as e:  # from `check`, `lists` and the checks before a cc-2 run; a run journals its own
        _log(f"excerptbench cc {args.command}: {e}")
        return 3
    except (InputError, ConfigError, plans.PlanError, CommandError, journal.JournalError, report.ReportError) as e:
        _log(f"excerptbench cc {args.command}: error: {e}")
        return 2
    except OSError as e:
        _log(f"excerptbench cc {args.command}: error: {e.strerror or e}: {e.filename or ''}".rstrip(": "))
        return 2


def _show(obj: Any) -> None:
    """Print JSON on stdout, with the home directory as `~` (see `stream.scrub`)."""
    print(stream.scrub(json.dumps(obj, indent=1, ensure_ascii=True)))


def _config(path: Path) -> Config:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError as e:
        raise ConfigError(f"{path} is not UTF-8 text ({e.reason})") from None
    return Config.from_json(text)


def _check(args: argparse.Namespace) -> int:
    config = _config(args.config)
    guard.ensure_session_cwd(config.session_cwd)
    keys = guard.auth_keys(config) if args.keys else None
    try:
        out, code = guard.preflight(config), 0
    except guard.GuardError as e:
        if keys is None:
            raise
        _log(f"excerptbench cc check: {e}")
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
                    isolation=args.isolation, helper_models=tuple(MODELS[m] for m in args.helper_model))
    if args.max_budget_usd is not None:
        config = dataclasses.replace(config, max_budget_usd=args.max_budget_usd)
    if args.tolerate:
        config = dataclasses.replace(config, tolerated_tools=config.tolerated_tools + tuple(args.tolerate))
    second = {"files_cwd": args.files_cwd and os.path.abspath(args.files_cwd),
              "plugin_dir": args.plugin_dir and os.path.abspath(args.plugin_dir),
              "plugin_sha256": args.plugin_sha256, "max_turns_files": args.max_turns_files}
    config = dataclasses.replace(config, **{k: v for k, v in second.items() if v is not None})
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


def _offline_rows(args: argparse.Namespace) -> int:
    counts, sha = study.offline_rows(args.rows, args.out)
    per_split = ", ".join(f"{split} {n}" for split, n in counts.items())
    _say(f"{args.out}: questions per split {per_split}; sha256 {sha}")
    return 0


def _plan_study(args: argparse.Namespace) -> int:
    if args.out.exists():
        raise InputError(f"{args.out} exists; a file is never overwritten, choose another name")
    table, offline_sha = study.load_offline(args.offline)
    exclude = [plans.load(path) for path in args.exclude]
    within = None if args.within is None else plans.load(args.within)
    plan = study.plan_study(table, offline_sha, args.split, args.kind, args.seed, args.per_stratum,
                            MODELS[args.model], args.instructions, exclude, within)
    study.write_new(args.out, plans.dumps(plan))
    counts = [sum(1 for s in plan["sessions"] if s["stratum"] == k) // 2 for k in range(3)]
    _say(f"{args.out}: {len(plan['sessions']) // 2} questions, {len(plan['sessions'])} sessions, questions per "
         f"stratum {counts}, thresholds {plan['thresholds']}, plan sha256 {plans.plan_hash(plan)}")
    return 0


def _plan_installed(args: argparse.Namespace) -> int:
    if args.out.exists():
        raise InputError(f"{args.out} exists; a file is never overwritten, choose another name")
    base = _sample(args.base, "--base")
    first = None if args.first is None else _sample(args.first, "--first")
    plan = plans.installed(base, args.seed, args.per_stratum, args.arms, MODELS[args.model], args.kind, first)
    study.write_new(args.out, plans.dumps(plan))
    source, sessions = plan["source"], plan["sessions"]
    counts = [sum(1 for s in sessions if s["stratum"] == k) // len(plan["arms"]) for k in range(3)]
    _say(f"{args.out}: {sum(counts)} questions ({source['first']} from the first plan, {source['drawn']} drawn), "
         f"{len(sessions)} sessions in the arms {', '.join(plan['arms'])}, questions per stratum {counts}, "
         f"plan sha256 {plans.plan_hash(plan)}")
    return 0


def _load_split(plan: Dict[str, Any], data: Path) -> Split:
    try:
        return datasets.load(plan["dataset"], data, plan["split"])
    except ValueError as e:
        raise InputError(str(e)) from None


def _check_plan(args: argparse.Namespace) -> int:
    plan = plans.load(args.plan, plans.PROTOCOLS)
    if args.predictions is not None and plan["kind"] not in plans.MAIN_KINDS:
        raise InputError(f"--predictions is only for plans of the kinds {list(plans.MAIN_KINDS)}, not for a "
                         f"{plan['kind']} plan")
    documents = runner.check_data(plan, _load_split(plan, args.data), sizes=True)
    if args.predictions is not None:
        forecast.verify_predictions(plan, args.predictions, own_variant=True)
    _say(f"{args.plan}: {len(study.plan_questions(plan))} questions, {len(plan['sessions'])} sessions, "
         f"{documents} documents, plan sha256 {plans.plan_hash(plan)}")
    return 0


def _lists(args: argparse.Namespace) -> int:
    if os.path.lexists(args.out):
        raise InputError(f"{args.out} exists; a file is never overwritten, choose another name")
    try:
        data = installed.make_lists(_config(args.config), args.arms, log=_say, show_names=args.show_names)
    except runner.Interrupted as e:
        reason, code = runner.SIGNAL_STOPS[e.signum]
        _log(f"excerptbench cc lists: stopped: {reason}; nothing was written")
        return code
    sha = study.write_new(args.out, lists.dumps(data))
    _say(f"{args.out}: {len(data['arms'])} arms, agent {data['agent']} {data['version']}, model {data['model']}, "
         f"problems {len(data['problems'])}; sha256 {sha}")
    for problem in data["problems"]:
        _log(f"problem: {problem}")
    return 3 if data["problems"] else 0


def _run(args: argparse.Namespace) -> int:
    config = _config(args.config)
    plan = plans.load(args.plan, plans.PROTOCOLS)
    split = _load_split(plan, args.data)
    return runner.run(config, plan, split, args.run_dir, limit=args.limit, log=_say, ack=args.ack_stop,
                      predictions=args.predictions, stop_at=args.stop_at_utilization, stop_at_usd=args.stop_at_usd,
                      break_lock=args.break_lock, lists=args.lists, plan_sha256=args.plan_sha256)


def _status(args: argparse.Namespace) -> int:
    _show(report.status(args.run_dir))
    return 0


def _export(args: argparse.Namespace) -> int:
    if args.out is not None and args.out.exists():
        raise InputError(f"{args.out} exists; a file is never overwritten, choose another name")
    lines = report.export_lines(args.run_dir)
    if args.out is None:
        for line in lines:
            print(line)
        return 0
    sha = study.write_new(args.out, "".join(line + "\n" for line in lines))
    _say(f"{args.out}: {len(lines)} sessions, sha256 {sha}")
    return 0


def _calibrate(args: argparse.Namespace) -> int:
    _show(report.calibrate(args.run_dir, allow_stand_in=args.allow_stand_in))
    return 0


def _params(args: argparse.Namespace) -> int:
    if args.out is not None and args.out.exists():
        raise InputError(f"{args.out} exists; a file is never overwritten, choose another name")
    plan = plans.load(args.plan)
    table, offline_sha = study.load_offline(args.offline)
    records, shas = forecast.read_exports(args.export, args.allow_stand_in)
    out = forecast.parameters(records, plan, table)
    out.update(export_sha256=shas, plan_sha256=plans.plan_hash(plan), offline_sha256=offline_sha)
    text = json.dumps(out, indent=1, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n"
    if args.out is not None:
        study.write_new(args.out, text)
    print(stream.scrub(text), end="")
    return 0


def _predict(args: argparse.Namespace) -> int:
    plan = plans.load(args.plan)
    table, offline_sha = study.load_offline(args.offline)
    params, params_sha = forecast.load_params(args.params)
    manifest, sha = forecast.write_predictions(plan, table, offline_sha, params, params_sha, args.out,
                                               allow_other_instructions=args.allow_other_instructions)
    cheaper = manifest["nodes_cheaper"]
    _say(f"{args.out}: {manifest['questions']} questions, nodes predicted cheaper M {cheaper['M']}, C "
         f"{cheaper['C']}; predictions sha256 {manifest['predictions_sha256']}, manifest sha256 {sha}")
    return 0


def _analyse(args: argparse.Namespace) -> int:
    for name in (analyse.ANALYSIS_JSON, analyse.ANALYSIS_MD):
        if (args.out / name).exists():
            raise InputError(f"{args.out / name} exists; a file is never overwritten, choose another --out")
    plan = plans.load(args.plan)
    records, shas = forecast.read_exports(args.export, args.allow_stand_in)
    manifest_sha, predictions, manifest = forecast.verify_predictions(
        plan, args.predictions, own_variant=plan["kind"] in plans.MAIN_KINDS)
    analyse.check_records(records, plan, manifest_sha)
    result = analyse.analyse(records, plan, predictions, args.resamples, args.seed,
                             params_instructions=manifest.get("params_instructions"))
    result.update(export_sha256=shas, manifest_sha256=manifest_sha)
    json_sha, md_sha = analyse.write(result, args.out)
    b2, b3, b4 = result["B2"], result["B3"]["whole_by_end"], result["B4"]
    _say(f"{args.out / analyse.ANALYSIS_JSON}: sha256 {json_sha}; {args.out / analyse.ANALYSIS_MD}: sha256 {md_sha}")
    _say(f"complete pairs {result['description']['complete_pairs']} of {result['description']['planned_pairs']}; "
         f"B2 M {analyse.bar_text(b2['M']['pass'])}, B2 C {analyse.bar_text(b2['C']['pass'])}, "
         f"B3 {analyse.bar_text(b3['pass'], b3['evaluable'])}")
    _say(f"B4 nodes - whole {analyse.fmt(b4['difference'], 2)} (interval {analyse.fmt_interval(b4['interval'], 2)}) "
         f"over {b4['pairs']} pairs")
    return 0


def _picks(args: argparse.Namespace) -> int:
    if os.path.lexists(args.out) and not os.path.isdir(args.out):  # a file, or a link that points nowhere
        raise InputError(f"--out must be a directory; {args.out} exists and is not one")
    picks.existing_output(args.out)
    contexts = picks.contexts(args.context)
    plan = plans.load(args.plan)
    records, shas = forecast.read_exports(args.export, args.allow_stand_in)
    manifest_sha, predictions, manifest = forecast.verify_predictions(
        plan, args.predictions, own_variant=plan["kind"] in plans.MAIN_KINDS)
    analyse.check_records(records, plan, manifest_sha)
    params, params_sha = forecast.load_params(args.params)
    summary, calibration_sha = picks.load_calibration(args.calibration)
    result = picks.picks(records, plan, predictions, manifest, params, params_sha, summary, calibration_sha,
                         contexts, args.resamples, args.seed)
    result.update(export_sha256=shas, manifest_sha256=manifest_sha)
    json_sha, md_sha = picks.write(result, args.out)
    pairs, guess = result["pairs"], result["guess"]
    mean = {x["name"]: x["mean"] for x in result["picks"]}
    _say(f"{args.out / picks.PICKS_JSON}: sha256 {json_sha}; {args.out / picks.PICKS_MD}: sha256 {md_sha}")
    _say(f"complete pairs {pairs['complete']} of {pairs['planned']}, ties {pairs['ties']}; right in pairs: the "
         f"constant guess {guess['best']} {guess['arms'][guess['best']]['right']}, M "
         f"{guess['predictions']['M']['right']}, C {guess['predictions']['C']['right']}")
    _say("mean measured cost per pair: " + ", ".join(f"{name} {analyse.fmt(mean[name], 2)}" for name in (
        "always whole", "always nodes", picks.SIZE_RULE, "hindsight")))
    return 0


def _sample(path: Path, option: str = "--samples") -> Dict[str, Any]:
    """A plan of `--samples` (or of another `option` of a command that takes several plans); a refusal names the
    option and the file. That of a file that cannot be read begins by naming it (`plans.load`), so the path is not
    put in front of it once more."""
    try:
        return plans.load(path)
    except plans.PlanError as e:
        named = str(e).startswith(f"cannot read the plan {path}: ")
        raise plans.PlanError(f"{option}: {e}" if named else f"{option} {path}: {e}") from None


def _review(args: argparse.Namespace) -> int:
    if os.path.lexists(args.out) and not os.path.isdir(args.out):  # a file, or a link that points nowhere
        raise InputError(f"--out must be a directory; {args.out} exists and is not one")
    review.existing_output(args.out)
    contexts = picks.contexts(args.context)
    plan = plans.load(args.plan)
    samples = [_sample(path) for path in args.samples]
    records, shas = forecast.read_exports(args.export, args.allow_stand_in)
    manifest_sha, predictions = None, None
    if args.predictions is not None:
        manifest_sha, predictions, _ = forecast.verify_predictions(
            plan, args.predictions, own_variant=plan["kind"] in plans.MAIN_KINDS)
    review.check_records(records, plan, manifest_sha)
    result = review.review(records, plan, predictions, contexts, args.first, samples, args.parts, args.resamples,
                           args.seed)
    result.update(export_sha256=shas, manifest_sha256=manifest_sha)
    json_sha, md_sha = review.write(result, args.out)
    pairs, cost, score = result["pairs"], result["cost"], result["answers"]["all"]
    _say(f"{args.out / review.REVIEW_JSON}: sha256 {json_sha}; {args.out / review.REVIEW_MD}: sha256 {md_sha}")
    _say(f"complete pairs {pairs['complete']} of {pairs['planned']}; mean measured cost per pair: whole "
         f"{analyse.fmt(cost['mean_whole'], 2)}, nodes {analyse.fmt(cost['mean_nodes'], 2)}; nodes cost more in "
         f"{cost['dearer']['pairs']}")
    _say(f"answers, nodes - whole {analyse.fmt(score['difference'], 2)} (interval "
         f"{analyse.fmt_interval(score['interval'], 2)}) over {score['pairs']} pairs")
    return 0


def _subset(path: Optional[Path], plan: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The plan of `--subset`, which must be one of this plan (`compare.within`); None without the option."""
    if path is None:
        return None
    subset = plans.load(path, plans.PROTOCOLS)
    compare.within(plan, subset)
    return subset


def _compare(args: argparse.Namespace) -> int:
    compare_text.refuse_existing(args.out)
    plan = plans.load(args.plan, (PROTOCOL_2,))
    subset = _subset(args.subset, plan)
    before = None if args.earlier is None else earlier.load(args.earlier, plan, subset)
    records, shas = compare.read(args.export, args.allow_stand_in)
    compare.check_records(records, plan, subset)
    result = compare.compare(records, plan, args.resamples, args.seed, before, subset)
    result["export_sha256"] = shas
    json_sha, md_sha = compare_text.write(result, args.out)
    counts = result["counts"]
    _say(f"{args.out / compare_text.COMPARE_JSON}: sha256 {json_sha}; {args.out / compare_text.COMPARE_MD}: sha256 "
         f"{md_sha}")
    _say(f"sessions {counts['found']} of {counts['planned']}, questions with a usable session in every arm "
         f"{counts['complete_sets']} of {counts['questions']}")
    if result["agents"] != ["claude"]:
        _say("sessions of the stand-in agent: no model was called, and nothing below says anything about the plugin")
    if compare_text.is_rehearsal(result):
        _say(compare_text.REHEARSAL)
        return 0
    less = compare_text.partial(result)
    if less is not None:
        _say(less)
    for name, c in analyse.rounded(result["comparisons"]).items():
        _say(f"{name}: {compare_text.sentence(c, result)}")
    if compare_text.is_sample(result):
        _say(compare_text.SAMPLE)
    return 0


def _earlier(args: argparse.Namespace) -> int:
    earlier.refuse_existing(args.out)
    plan = plans.load(args.plan, (PROTOCOL_2,))
    subset = _subset(args.subset, plan)
    records, shas = earlier.read(args.export, args.allow_stand_in)
    result = dict(earlier.earlier(records, plan, args.ran_on, args.resamples, args.seed, subset),
                  export_sha256=shas)
    json_sha, md_sha = earlier.write(result, args.out)
    asked, block = result["questions"], result["all"]
    _say(f"{args.out / earlier.EARLIER_JSON}: sha256 {json_sha}; {args.out / earlier.EARLIER_MD}: sha256 {md_sha}")
    _say(f"questions {asked['compared']} of {asked['planned']}; mean cost whole "
         f"{analyse.fmt(block['mean']['y']['units'], 1)}, nodes {analyse.fmt(block['mean']['x']['units'], 1)} units; "
         f"nodes against whole {picks._pct(block['relative'], True)} (interval "
         f"{picks._pct_interval(block['interval'], True)})")
    return 0


def _same_search(args: argparse.Namespace) -> int:
    if os.path.lexists(args.out):
        raise InputError(f"{args.out} exists; a file is never overwritten, choose another name")
    config, plan = _config(args.config), plans.load(args.plan, plans.PROTOCOLS)
    split = _load_split(plan, args.data)
    runner.check_data(plan, split, sizes=True)
    found = same_search.same_search(config, plan, split)
    sha = study.write_new(args.out, json.dumps(found, indent=1, sort_keys=True, ensure_ascii=True) + "\n")
    _say(f"{args.out}: {found['same']} of {found['questions']} questions with the same text, {found['different']} "
         f"different; plugin {found['plugin_sha256']}; sha256 {sha}")
    return 0


COMMANDS = {"check": _check, "init-config": _init_config, "smoke": _smoke, "plan-trial": _plan_trial,
            "offline-rows": _offline_rows, "plan-study": _plan_study, "plan-installed": _plan_installed,
            "check-plan": _check_plan, "lists": _lists, "run": _run, "status": _status, "export": _export,
            "calibrate": _calibrate, "params": _params, "predict": _predict, "analyse": _analyse, "picks": _picks,
            "review": _review, "compare": _compare, "earlier": _earlier, "same-search": _same_search}
