"""House rules: Python 3.9 syntax, no long dashes, no citations, no network at import."""
from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parent.parent
TEXT = (".py", ".md", ".toml", ".json")
# Built from pieces so that this file does not match itself.
FORBIDDEN = [re.compile(p, re.I) for p in (
    "ar" + "xiv", r"\bet " + r"al\b", r"\bthe pa" + r"per\b", r"\b\d{4}\.\d{4,5}(v\d+)?\b")]


def _files():
    for path in sorted(BENCH.rglob("*")):
        parts = set(path.relative_to(BENCH).parts)
        if path.is_file() and path.suffix in TEXT and not parts & {"__pycache__", ".pytest_cache"} \
                and not any(p.endswith(".egg-info") for p in parts):
            yield path


def test_sources_parse_as_python_3_9():
    for path in _files():
        if path.suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8"), str(path), feature_version=(3, 9))


def test_every_module_postpones_annotations():
    for path in (BENCH / "ogbench").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "def " in text:
            assert "from __future__ import annotations" in text, path.name


def test_no_long_dashes_or_citations():
    for path in _files():
        text = path.read_text(encoding="utf-8")
        assert "\u2014" not in text and "\u2013" not in text, path.name
        for pattern in FORBIDDEN:
            assert not pattern.search(text), (path.name, pattern.pattern)


def test_importing_every_module_opens_no_connection():
    code = (
        "import socket\n"
        "def deny(*a, **k): raise SystemExit('network at import')\n"
        "socket.socket.connect = deny\n"
        "socket.create_connection = deny\n"
        "import importlib, pkgutil, ogbench\n"
        "for m in pkgutil.iter_modules(ogbench.__path__):\n"
        "    importlib.import_module('ogbench.' + m.name)\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True, cwd=BENCH)
