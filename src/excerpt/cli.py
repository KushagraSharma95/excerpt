"""The `excerpt` command-line tool."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .parser import parse, serialize
from .resolver import (
    DEFAULT_DEPTH, DEFAULT_K, DEFAULT_THETA, load, predicted_share, read,
    resolve_context, search, search_index,
)
from .text import estimate_tokens
from .transpile import fidelity, render, transpile
from .validate import validate


def _write(text: str, out) -> None:
    if out:
        Path(out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text if text.endswith("\n") else text + "\n")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="excerpt", description=__doc__)
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, help_, query=False, role=True):
        s = sub.add_parser(name, help=help_)
        s.add_argument("file")
        if role:
            s.add_argument("--role", help="reader role; default sees only scope=all")
        if query:
            s.add_argument("-q", "--query")
        return s

    s = add("index", "print the index (call 1 of the protocol)", query=True)
    s.add_argument("--form", choices=["plain", "compact", "hinted"])

    s = add("resolve", "print nodes and what they require (call 2)", query=True)
    s.add_argument("ids", nargs="+")
    s.add_argument("--depth", type=int, default=DEFAULT_DEPTH)
    s.add_argument("--level", choices=["full", "dense"], default="full")
    s.add_argument("--passages", type=int, default=0)

    s = add("search", "select nodes by BM25 and print them")
    s.add_argument("query")
    s.add_argument("-k", type=int, default=DEFAULT_K)
    s.add_argument("--passages", type=int, default=0)

    s = add("read", "whole file or a selective reading, by predicted share", query=True)
    s.add_argument("-k", type=int, default=DEFAULT_K)
    s.add_argument("--theta", type=float, default=DEFAULT_THETA)

    s = add("transpile", "convert Markdown to .exc, checking fidelity", role=False)
    s.add_argument("-o", "--output")

    s = add("render", "write an .exc file as plain Markdown", role=False)
    s.add_argument("-o", "--output")

    s = add("fmt", "rewrite an .exc file with a regenerated index", role=False)
    s.add_argument("-o", "--output")

    add("validate", "report errors and warnings", role=False)
    add("stats", "node sizes and the predicted read share")

    sub.add_parser("mcp", help="run the MCP server (same as excerpt-mcp)", add_help=False)

    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] == "mcp":
        from .mcp_server import main as mcp_main
        return mcp_main(argv[1:])
    a = p.parse_args(argv)

    if a.cmd == "transpile":
        src = Path(a.file).read_text(encoding="utf-8-sig")
        doc = transpile(src)
        text = serialize(doc, regenerate_index=True)
        fid = fidelity(src, parse(text))
        if fid.phi < 0.95:
            sys.stderr.write(f"refusing to write: fidelity {fid.phi:.3f} < 0.95\n")
            for l in fid.lost[:20]:
                sys.stderr.write(f"  lost:  {l}\n")
            for l in fid.added[:20]:
                sys.stderr.write(f"  added: {l}\n")
            return 1
        _write(text, a.output)
        sys.stderr.write(f"{len(doc.nodes)} nodes, fidelity {fid.phi:.3f}, "
                         f"{'exact' if fid.exact else 'not exact'}\n")
        return 0
    if a.cmd == "render":
        _write(render(parse(Path(a.file).read_text(encoding="utf-8-sig"))), a.output)
        return 0
    if a.cmd == "fmt":
        doc = parse(Path(a.file).read_text(encoding="utf-8-sig"))
        _write(serialize(doc, regenerate_index=True), a.output or a.file)
        return 0
    if a.cmd == "validate":
        diags = validate(parse(Path(a.file).read_text(encoding="utf-8-sig")))
        for sev, code, msg in diags:
            print(f"{sev} {code}: {msg}")
        errors = sum(1 for d in diags if d[0] == "error")
        print(f"{errors} error(s), {len(diags) - errors} warning(s)")
        return 1 if errors else 0

    doc = load(a.file)
    if a.cmd == "index":
        _write(search_index(doc, a.query, a.role, a.form), None)
    elif a.cmd == "resolve":
        d = resolve_context(doc, a.ids, a.role, a.depth, a.query, level=a.level,
                            passages=a.passages)
        _write(d.text, None)
        return 1 if d.missing and not d.delivered else 0
    elif a.cmd == "search":
        _write(search(doc, a.query, a.role, a.k, passages=a.passages).text, None)
    elif a.cmd == "read":
        d = read(doc, a.query, a.role, a.k, a.theta)
        sys.stderr.write(d.reason + "\n")
        _write(d.text, None)
    elif a.cmd == "stats":
        rho, s = predicted_share(doc, a.role)
        view = doc.view(a.role)
        print(f"nodes in view: {len(view)}")
        print(f"tokens (estimated): {s.get('T', 0)}; index: {s.get('index', 0)}")
        print(f"effective nodes (1/eta): {1 / s['eta']:.1f}" if s else "")
        print(f"predicted read share at k={DEFAULT_K}: {rho:.2f} "
              f"({'read whole' if rho >= DEFAULT_THETA else 'read selectively'})")
        for n in view:
            size = estimate_tokens("\n".join(b.text() for b in n.blocks))
            print(f"  {size:6d}  {n.id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
