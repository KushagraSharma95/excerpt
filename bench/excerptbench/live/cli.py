"""Command line of the live study: python -m excerptbench live <stage> ...

Stages: spec, prepare, plan, run, status. Errors are one line on stderr with
exit status 2; `run` exits 0 when every selected session is finished and 3
when it stopped early (budget, deadline, rate limit).
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from .. import datasets
from ..files import InputError
from . import journal as jn
from . import plan as planner
from . import prepare as prep
from . import spec as specs
from .client import KEY_ENV, ApiError, ClientError

STAGES = ("spec", "prepare", "plan", "run", "status")


def _err(msg: str) -> int:
    print(f"excerptbench live: error: {msg}", file=sys.stderr)
    return 2


def _csv(text: Optional[str]) -> Optional[List[str]]:
    if text is None:
        return None
    parts = [p.strip() for p in text.split(",") if p.strip()]
    if not parts:
        raise ValueError("expected a comma-separated list")
    return parts


def _ints(text: Optional[str]) -> Optional[List[int]]:
    parts = _csv(text)
    return None if parts is None else [int(p) for p in parts]


def _client(kind: str, key_env: str, base_url: Optional[str], out: Callable[[str], None]) -> Any:
    if kind == "fake":
        from .fake import FakeClient
        from .runner import RealClock
        return FakeClient(clock=RealClock())
    from .client import build
    client = build(key_env, base_url)
    out(f"client {client.name} (API version {client.api_version}) at {client.base_url}, "
        f"key from ${key_env}")
    return client


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m excerptbench live", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="stage", required=True)

    s = sub.add_parser("spec", help="write a preset run specification")
    s.add_argument("--preset", required=True, choices=sorted(specs.PRESETS))
    s.add_argument("--models", default="haiku,sonnet,fable", help="short names, comma-separated")
    s.add_argument("--name", default=None, help="run name (default: the preset name)")
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--out", type=Path, required=True)

    s = sub.add_parser("prepare", help="sample questions, cut the filler, count tokens")
    s.add_argument("--spec", type=Path, required=True)
    s.add_argument("--data", type=Path, required=True)
    s.add_argument("--run", type=Path, required=True)
    s.add_argument("--counts", choices=prep.COUNT_MODES, default="api")
    s.add_argument("--key-env", default=KEY_ENV)
    s.add_argument("--base-url", default=None)
    s.add_argument("--client", choices=("anthropic", "fake"), default="anthropic",
                   help="the client for --counts api (fake: for tests)")

    s = sub.add_parser("plan", help="dry run from the cost model (no network)")
    s.add_argument("--run", type=Path, required=True)
    d = planner.Assumptions()
    s.add_argument("--out-tool", type=int, default=d.out_tool)
    s.add_argument("--out-answer", type=int, default=d.out_answer)
    s.add_argument("--out-later", type=int, default=d.out_later)
    s.add_argument("--listing", type=int, default=d.listing)
    s.add_argument("--follow-up", default=None, help="arm=probability pairs, e.g. nodes=0.4,grep=0.5")
    s.add_argument("--share", default=None, help="arm=share pairs, e.g. nodes=0.41")
    s.add_argument("--call-seconds", type=float, default=d.call_seconds)
    s.add_argument("--workers", type=int, default=4)
    s.add_argument("--rpm", type=float, default=None)
    s.add_argument("--blocks", default=None)
    s.add_argument("--repeats", default=None)

    s = sub.add_parser("run", help="run or resume the sessions (spends money with --client anthropic)")
    s.add_argument("--run", type=Path, required=True)
    s.add_argument("--max-usd", type=float, required=True, help="hard spend cap, USD (required)")
    s.add_argument("--workers", type=int, default=4)
    s.add_argument("--max-seconds", type=float, default=None)
    s.add_argument("--blocks", default=None)
    s.add_argument("--repeats", default=None)
    s.add_argument("--client", choices=("anthropic", "fake"), default="anthropic")
    s.add_argument("--key-env", default=KEY_ENV)
    s.add_argument("--base-url", default=None)
    s.add_argument("--allow-estimates", action="store_true")

    s = sub.add_parser("status", help="progress and spend from the journal")
    s.add_argument("--run", type=Path, required=True)
    return p


def main(argv: Optional[Sequence[str]] = None, out: Callable[[str], None] = print) -> int:
    args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    try:
        if args.stage == "spec":
            return _spec(args, out)
        if args.stage == "prepare":
            return _prepare(args, out)
        if args.stage == "plan":
            return _plan(args, out)
        if args.stage == "run":
            return _run(args, out)
        return _status(args, out)
    except (InputError, ValueError, ClientError, jn.JournalError) as e:
        return _err(str(e))
    except ApiError as e:
        return _err(f"API error {e.kind} ({e.status}): {e.message}")
    except OSError as e:
        return _err(f"{e.strerror or e}: {e.filename or ''}".rstrip(": "))


def _spec(args: argparse.Namespace, out: Callable[[str], None]) -> int:
    spec = specs.preset(args.preset, _csv(args.models) or [], args.name, args.seed)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(spec.to_json() + "\n", encoding="utf-8")
    out(f"{args.out}: {len(spec.blocks)} blocks, spec sha256 {spec.sha256()}")
    return 0


def _prepare(args: argparse.Namespace, out: Callable[[str], None]) -> int:
    spec = specs.RunSpec.from_json(args.spec.read_text(encoding="utf-8"))
    load_filler = getattr(datasets, "load_filler", None)
    if load_filler is None:
        return _err("this excerptbench has no datasets.load_filler yet; the filler files cannot be loaded")
    filler = load_filler(args.data)
    client = _client(args.client, args.key_env, args.base_url, out) if args.counts == "api" else None
    marker = prep.prepare(spec, args.data, args.run, filler, args.counts, client, log=out)
    out(f"{args.run}: {marker['sessions']} sessions prepared, token counts: {marker['counts']}"
        + (f" ({marker['count_calls']} count_tokens calls)" if marker["count_calls"] else ""))
    return 0


def _plan(args: argparse.Namespace, out: Callable[[str], None]) -> int:
    data = prep.load(args.run)
    a = planner.Assumptions(
        out_tool=args.out_tool, out_answer=args.out_answer, out_later=args.out_later, listing=args.listing,
        follow_up=planner.parse_arm_values(args.follow_up, planner.FOLLOW_UP, "--follow-up"),
        share=planner.parse_arm_values(args.share, planner.SHARE, "--share"),
        call_seconds=args.call_seconds, workers=args.workers, rpm=args.rpm)
    sessions = planner.select(data.sessions, _csv(args.blocks), _ints(args.repeats))
    p = planner.plan(data, sessions, a)
    md = planner.markdown(p)
    (args.run / "plan.md").write_text(md, encoding="utf-8")
    (args.run / "plan.json").write_text(planner.to_json(p) + "\n", encoding="utf-8")
    out(md)
    return 0


def _run(args: argparse.Namespace, out: Callable[[str], None]) -> int:
    from .runner import Runner
    if not args.max_usd > 0:
        return _err("--max-usd must be positive")
    if args.workers < 1:
        return _err("--workers must be at least 1")
    data = prep.load(args.run)
    if data.estimates and args.client != "fake" and not args.allow_estimates:
        return _err("this run directory was prepared with --counts estimate; prepare it with "
                    "--counts api, or pass --allow-estimates")
    client = _client(args.client, args.key_env, args.base_url, out)
    runner = Runner(data, client, args.max_usd, args.workers, args.max_seconds, _csv(args.blocks),
                    _ints(args.repeats), out=out, allow_estimates=args.allow_estimates)
    return runner.run()


def _status(args: argparse.Namespace, out: Callable[[str], None]) -> int:
    data = prep.load(args.run)
    records = jn.read(args.run)
    st = jn.state(records)
    keys: Dict[str, jn.Key] = {}
    usd_by_key: Dict[jn.Key, float] = defaultdict(float)
    overhead = 0.0
    last_stop = None
    for r in records:
        if isinstance(r, jn.SessionStart) and r.key:
            keys[r.session or ""] = jn.key_of(r.key)
        elif isinstance(r, jn.Call):
            if r.session is None:
                overhead += r.usd or 0.0
            elif r.session in keys:
                usd_by_key[keys[r.session]] += r.usd or 0.0
        elif isinstance(r, jn.RunStop):
            last_stop = r
    rows: Dict[tuple, Dict[str, Any]] = {}
    for s in data.sessions:
        row = rows.setdefault((s.block.name, s.arm), {"sessions": 0, "finished": 0, "usd": 0.0,
                                                      "statuses": Counter()})
        row["sessions"] += 1
        row["usd"] += usd_by_key.get(s.key, 0.0)
        if s.key in st.finished:
            row["finished"] += 1
            row["statuses"][st.finished[s.key].status] += 1
        elif st.attempts.get(s.key):
            row["statuses"]["unfinished, attempts %d" % st.attempts[s.key]] += 1
    lines = ["| block | arm | sessions | finished | USD | statuses |", "|---|---|---:|---:|---:|---|"]
    for (block, arm), row in rows.items():
        statuses = ", ".join(f"{k} {v}" for k, v in sorted(row["statuses"].items()))
        lines.append(f"| {block} | {arm} | {row['sessions']} | {row['finished']} | {row['usd']:.4f} | "
                     f"{statuses} |")
    total = sum(r["sessions"] for r in rows.values())
    done = sum(r["finished"] for r in rows.values())
    lines += ["", f"Sessions finished {done} of {total}. Spent ${st.spent_usd:.4f}: metered calls "
                  f"${st.metered_usd:.4f} (warm-ups and keep-alives ${overhead:.4f}), charged "
                  f"failures ${st.charged_usd:.4f}, unsettled reservations ${st.unsettled_usd:.4f}. "
                  f"Invocations: {st.invocations}."]
    if last_stop is not None:
        lines.append(f"Last stop: {last_stop.reason}" + (f" ({last_stop.detail})" if last_stop.detail else "")
                     + ".")
    out("\n".join(lines))
    return 0
