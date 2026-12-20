"""Command line: python -m excerptbench <stage> [--data DIR] [--out DIR] [--limit N] [--seed S].

Stages: fetch, retrieval, predict, simulate, report, pilot (retrieval,
predict, simulate and report), confirm, the preregistered confirmatory run,
which takes --bars FILE --bars-sha256 HEX --pilot FILE, session-length, the
confirmatory stage's session-length report on a pilot run's evaluation
splits, share, each excess also as a share of the session's cost,
token-scale, each policy's max excess with its interval and those two
reports at a confirmatory run's token scale, sensitivity, the sensitivity
scenarios of a confirmatory run over every regime, reread, the main results
of a confirmatory run recomputed with the rates of reading again of the
session study in --study DIR, and annotators, the number of annotators per
question of each QASPER split in --data. session-length, share, token-scale
and sensitivity read only files in --out, and reread only files in --out
and --study. confirm and the six stages after it refuse --limit and --seed.
Result files are deterministic; run timestamps go only to manifest.json. A
missing or malformed input ends the run with a one-line error and status 2.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from . import __version__
from .fetch import FetchError
from .files import InputError, sha256

STAGES = ("fetch", "retrieval", "predict", "simulate", "report", "pilot", "confirm", "session-length", "share",
          "token-scale", "sensitivity", "reread", "annotators")
PILOT = ("retrieval", "predict", "simulate", "report")
NEEDS_DATA = ("fetch", "retrieval", "pilot", "confirm", "annotators")
# The stages that refuse --limit and --seed, and why.
NO_LIMIT_OR_SEED = {
    "confirm": "the bars file fixes the seed, and a limit would make a partial run",
    "session-length": ("the seed is the one predict_summary.json records, whose blocks it must reproduce, "
                       "and a limit would make a partial run"),
    "share": "nothing in it is random or partial",
    "token-scale": "the seed is the one the bars in confirm_summary.json fix, and a limit would make a partial run",
    "sensitivity": "the seed is the one the bars in confirm_summary.json fix, and a limit would make a partial run",
    "reread": "the seed is the one the bars in confirm_summary.json fix, and a limit would make a partial run",
    "annotators": "nothing in it is random or partial",
}
# The stages whose entries record the code state, so that their outputs on real data name the commit they
# were computed at.
CODE_STATE = ("confirm", "token-scale", "sensitivity", "reread", "annotators")
MANIFEST = "manifest.json"
LEGACY_VERSION_KEYS = ("ogbench", "objectgraph")  # names used in records made before the rename


def _inputs(data: Path) -> dict:
    from .datasets import cqa_dir
    files = [data / "qasper" / f"qasper-{s}-v0.3.json" for s in ("train", "dev")]
    files += [cqa_dir(data) / f"{n}.json" for n in ("documents", "train", "dev")]
    return {str(f): sha256(f) for f in files}


def _args(stage: str, args: argparse.Namespace, data: Optional[Path]) -> dict:
    """The arguments a stage uses beyond --out: the data and limit for
    retrieval, the seed for retrieval and predict, the data and frozen inputs
    for confirm, the study for reread, the data for annotators, and none for
    the others (session-length takes its seed from predict_summary.json,
    token-scale, sensitivity and reread from the bars in
    confirm_summary.json)."""
    if stage == "retrieval":
        return {"data": str(data), "limit": args.limit, "seed": args.seed}
    if stage == "predict":
        return {"seed": args.seed}
    if stage == "confirm":
        return {"data": str(data), "bars": str(args.bars), "bars_sha256": args.bars_sha256,
                "pilot": str(args.pilot)}
    if stage == "reread":
        return {"study": str(args.study)}
    if stage == "annotators":
        return {"data": str(data)}
    return {}


def _git(where: Path, *argv: str) -> Optional[str]:
    """The output of a git command run in `where`, or None if it cannot run or fails."""
    try:
        done = subprocess.run(["git", *argv], cwd=str(where), capture_output=True, text=True,
                              errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def _code_state(where: Path) -> dict:
    """The commit of the git checkout that holds `where` and whether its work
    tree is clean; None for each when git or a checkout is not available."""
    head = _git(where, "rev-parse", "HEAD")
    status = _git(where, "status", "--porcelain") if head is not None else None
    return {"commit": None if head is None else head.strip(),
            "clean": None if status is None else not status.strip()}


def _versions() -> dict:
    """The versions and platform of this run."""
    from excerpt import __version__ as excerpt_version
    return {"excerptbench": __version__, "excerpt": excerpt_version, "python": platform.python_version(),
            "platform": platform.platform()}


def _record(out: Path, stage: str, started: str, seconds: float, args: argparse.Namespace,
            data: Optional[Path]) -> None:
    """Add a stage's timing, arguments, versions and file digests to manifest.json.

    The stage's entry keeps the versions and platform of its own run; the
    top-level ones are those of the last stage run in the directory. For
    confirm it adds the digests of the frozen inputs, and for the stages of
    CODE_STATE the code state, which differs between checkouts and so goes
    nowhere else."""
    path = out / MANIFEST
    manifest = {}
    if path.exists():
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            raise InputError(f"{path}: not valid JSON; remove it to start a new manifest") from None
        if not isinstance(manifest, dict):
            raise InputError(f"{path}: expected a JSON object; remove it to start a new manifest")
    versions = _versions()
    for key in LEGACY_VERSION_KEYS:  # the top level keeps only the versions of the last stage run
        manifest.pop(key, None)
    manifest.update(versions)
    entry = {"started_utc": started, "seconds": round(seconds, 2), "args": _args(stage, args, data), **versions}
    if stage == "confirm":
        from .confirm import input_files
        entry["inputs"] = {str(f): sha256(f) for f in input_files(data, args.bars, args.pilot)}
    if stage in CODE_STATE:
        entry["code"] = _code_state(Path(__file__).resolve().parent)
    manifest.setdefault("stages", {})[stage] = entry
    if stage == "retrieval" and data is not None:
        manifest["inputs"] = _inputs(data)
    manifest["outputs"] = {p.name: sha256(p) for p in sorted(out.iterdir())
                           if p.is_file() and p.name != MANIFEST}
    path.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def run_stage(stage: str, data: Optional[Path], args: argparse.Namespace) -> None:
    if stage == "fetch":
        from . import fetch
        fetch.run(data)
    elif stage == "retrieval":
        from . import retrieval
        retrieval.run(data, args.out, args.limit, args.seed)
    elif stage == "predict":
        from . import predict
        predict.run(args.out, args.seed)
    elif stage == "simulate":
        from . import simulate
        simulate.run(args.out)
    elif stage == "report":
        from . import report
        report.run(args.out)
    elif stage == "confirm":
        from . import confirm
        confirm.run(data, args.out, args.bars, args.bars_sha256, args.pilot)
    elif stage == "session-length":
        from . import session_length
        session_length.run(args.out)
    elif stage == "share":
        from . import share
        share.run(args.out)
    elif stage == "token-scale":
        from . import token_scale
        token_scale.run(args.out)
    elif stage == "sensitivity":
        from . import sensitivity
        sensitivity.run(args.out)
    elif stage == "reread":
        from . import reread
        reread.run(args.out, args.study)
    elif stage == "annotators":
        from . import annotators
        annotators.run(data, args.out)


def _check_data(stage: str, data: Path) -> Optional[str]:
    """Why `data` cannot serve the stage, or None."""
    if stage == "fetch":
        return f"--data {data} is not a directory" if data.exists() and not data.is_dir() else None
    if not data.exists():
        return f"no data directory {data}"
    if not data.is_dir():
        return f"--data {data} is not a directory"
    return None


def main(argv: Optional[List[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0] == "live":  # the live study runner has its own command line
        from .live.cli import main as live_main
        return live_main(argv[1:])
    if argv and argv[0] == "cc":  # sessions with the command-line agent have their own command line
        from .cc.cli import main as cc_main
        return cc_main(argv[1:])
    parser = argparse.ArgumentParser(prog="python -m excerptbench", description=__doc__.split("\n")[0])
    parser.add_argument("stage", choices=STAGES)
    parser.add_argument("--data", type=Path, default=None,
                        help="dataset directory (default: $EXCERPTBENCH_DATA)")
    parser.add_argument("--out", type=Path, default=Path("excerptbench-out"), help="output directory")
    parser.add_argument("--limit", type=int, default=None, help="first N questions per split")
    parser.add_argument("--seed", type=int, default=None, help="seed for every random step (default 0)")
    parser.add_argument("--bars", type=Path, default=None, help="confirm: the bars file")
    parser.add_argument("--bars-sha256", default=None, help="confirm: the SHA-256 of the bars file")
    parser.add_argument("--pilot", type=Path, default=None, help="confirm: the pilot's predict_summary.json")
    parser.add_argument("--study", type=Path, default=None, help="reread: the directory of the session study")
    args = parser.parse_args(argv)
    data = args.data or (Path(os.environ["EXCERPTBENCH_DATA"]) if os.environ.get("EXCERPTBENCH_DATA") else None)
    if args.stage in NEEDS_DATA and data is None:
        parser.error("this stage needs --data DIR (or EXCERPTBENCH_DATA)")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1")
    frozen = (args.bars, args.bars_sha256, args.pilot)
    if args.stage == "confirm" and None in frozen:
        parser.error("this stage needs --bars FILE, --bars-sha256 HEX and --pilot FILE")
    if args.stage != "confirm" and frozen != (None, None, None):
        parser.error("--bars, --bars-sha256 and --pilot are for the confirm stage only")
    if args.stage == "reread" and args.study is None:
        parser.error("this stage needs --study DIR")
    if args.stage != "reread" and args.study is not None:
        parser.error("--study is for the reread stage only")
    if args.stage not in NO_LIMIT_OR_SEED and args.seed is None:
        args.seed = 0
    stages = PILOT if args.stage == "pilot" else (args.stage,)
    try:
        if args.stage in NO_LIMIT_OR_SEED and (args.limit is not None or args.seed is not None):
            raise InputError(f"{args.stage} refuses --limit and --seed: {NO_LIMIT_OR_SEED[args.stage]}")
        problem = _check_data(args.stage, data) if args.stage in NEEDS_DATA else None
        if problem:
            raise InputError(problem)
        if args.stage == "reread" and not args.study.is_dir():
            raise InputError(f"no study directory {args.study}" if not args.study.exists()
                             else f"--study {args.study} is not a directory")
        if args.stage != "fetch":
            args.out.mkdir(parents=True, exist_ok=True)
        for stage in stages:
            started = datetime.now(timezone.utc).isoformat(timespec="seconds")
            t0 = time.perf_counter()
            run_stage(stage, data, args)
            seconds = time.perf_counter() - t0
            print(f"{stage}: {seconds:.1f} s", file=sys.stderr)
            if stage != "fetch":
                _record(args.out, stage, started, seconds, args, data)
    except InputError as e:
        print(f"excerptbench: error: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"excerptbench: error: {e.strerror or e}: {e.filename or ''}".rstrip(": "), file=sys.stderr)
        return 2
    except FetchError as e:
        print(f"excerptbench: error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
