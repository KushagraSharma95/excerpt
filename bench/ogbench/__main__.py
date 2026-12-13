"""Command line: python -m ogbench <stage> [--data DIR] [--out DIR] [--limit N] [--seed S].

Stages: fetch, retrieval, predict, simulate, report, and pilot (all but fetch).
Result files are deterministic; run timestamps go only to manifest.json. A
missing or malformed input ends the run with a one-line error and status 2.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from . import __version__
from .fetch import FetchError
from .files import InputError, sha256

STAGES = ("fetch", "retrieval", "predict", "simulate", "report", "pilot")
PILOT = ("retrieval", "predict", "simulate", "report")
NEEDS_DATA = ("fetch", "retrieval", "pilot")
MANIFEST = "manifest.json"


def _inputs(data: Path) -> dict:
    from .datasets import cqa_dir
    files = [data / "qasper" / f"qasper-{s}-v0.3.json" for s in ("train", "dev")]
    files += [cqa_dir(data) / f"{n}.json" for n in ("documents", "train", "dev")]
    return {str(f): sha256(f) for f in files}


def _args(stage: str, args: argparse.Namespace, data: Optional[Path]) -> dict:
    """The arguments a stage uses: the data and limit for retrieval, the seed
    for the stages that resample."""
    if stage == "retrieval":
        return {"data": str(data), "limit": args.limit, "seed": args.seed}
    if stage == "predict":
        return {"seed": args.seed}
    return {}


def _record(out: Path, stage: str, started: str, seconds: float, args: argparse.Namespace,
            data: Optional[Path]) -> None:
    """Add a stage's timing, arguments and file digests to manifest.json."""
    from objectgraph import __version__ as og_version
    path = out / MANIFEST
    manifest = {}
    if path.exists():
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            raise InputError(f"{path}: not valid JSON; remove it to start a new manifest") from None
    manifest.update({"ogbench": __version__, "objectgraph": og_version,
                     "python": platform.python_version(), "platform": platform.platform()})
    manifest.setdefault("stages", {})[stage] = {
        "started_utc": started, "seconds": round(seconds, 2), "args": _args(stage, args, data)}
    if stage == "retrieval" and data is not None:
        manifest["inputs"] = _inputs(data)
    manifest["outputs"] = {p.name: sha256(p) for p in sorted(out.iterdir())
                           if p.is_file() and p.name != MANIFEST}
    path.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def run_stage(stage: str, data: Optional[Path], out: Path, limit: Optional[int], seed: int) -> None:
    if stage == "fetch":
        from . import fetch
        fetch.run(data)
    elif stage == "retrieval":
        from . import retrieval
        retrieval.run(data, out, limit, seed)
    elif stage == "predict":
        from . import predict
        predict.run(out, seed)
    elif stage == "simulate":
        from . import simulate
        simulate.run(out)
    elif stage == "report":
        from . import report
        report.run(out)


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
    parser = argparse.ArgumentParser(prog="python -m ogbench", description=__doc__.split("\n")[0])
    parser.add_argument("stage", choices=STAGES)
    parser.add_argument("--data", type=Path, default=None,
                        help="dataset directory (default: $OGBENCH_DATA)")
    parser.add_argument("--out", type=Path, default=Path("ogbench-out"), help="output directory")
    parser.add_argument("--limit", type=int, default=None, help="first N questions per split")
    parser.add_argument("--seed", type=int, default=0, help="seed for every random step")
    args = parser.parse_args(argv)
    data = args.data or (Path(os.environ["OGBENCH_DATA"]) if os.environ.get("OGBENCH_DATA") else None)
    if args.stage in NEEDS_DATA and data is None:
        parser.error("this stage needs --data DIR (or OGBENCH_DATA)")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1")
    stages = PILOT if args.stage == "pilot" else (args.stage,)
    try:
        problem = _check_data(args.stage, data) if args.stage in NEEDS_DATA else None
        if problem:
            raise InputError(problem)
        if args.stage != "fetch":
            args.out.mkdir(parents=True, exist_ok=True)
        for stage in stages:
            started = datetime.now(timezone.utc).isoformat(timespec="seconds")
            t0 = time.perf_counter()
            run_stage(stage, data, args.out, args.limit, args.seed)
            seconds = time.perf_counter() - t0
            print(f"{stage}: {seconds:.1f} s", file=sys.stderr)
            if stage != "fetch":
                _record(args.out, stage, started, seconds, args, data)
    except InputError as e:
        print(f"ogbench: error: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"ogbench: error: {e.strerror or e}: {e.filename or ''}".rstrip(": "), file=sys.stderr)
        return 2
    except FetchError as e:
        print(f"ogbench: error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
