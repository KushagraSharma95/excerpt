"""House rules: Python 3.9 syntax, no long dashes, no citations, no network at import."""
from __future__ import annotations

import ast
import importlib.util
import re
import subprocess
import sys
import sysconfig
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
    for path in (BENCH / "ogbench").rglob("*.py"):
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
    # every module and subpackage (ogbench.live included), with the anthropic SDK importable
    # (if installed) and with it made unimportable; neither needs nor loads the SDK
    code = (
        "import socket, sys\n"
        "if len(sys.argv) > 1: sys.modules['anthropic'] = None\n"
        "def deny(*a, **k): raise SystemExit('network at import')\n"
        "socket.socket.connect = deny\n"
        "socket.create_connection = deny\n"
        "import importlib, pkgutil, ogbench\n"
        "names = [m.name for m in pkgutil.walk_packages(ogbench.__path__, 'ogbench.')]\n"
        "for name in names: importlib.import_module(name)\n"
        "assert 'ogbench.live.client' in names and 'ogbench.live.runner' in names, names\n"
        "assert 'ogbench.cc.runner' in names and 'ogbench.cc.fake_claude' in names, names\n"
        "assert sys.modules.get('anthropic') is None, 'anthropic was imported'\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True, cwd=BENCH)
    subprocess.run([sys.executable, "-c", code, "without-sdk"], check=True, cwd=BENCH)


def test_only_the_live_client_builder_imports_the_sdk():
    def sdk_imports(tree):
        for node in ast.walk(tree):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            if any(n.split(".")[0] == "anthropic" for n in names):
                yield node

    everywhere, in_functions = [], {}
    for path in (BENCH / "ogbench").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        everywhere += list(sdk_imports(tree))
        for fn in ast.walk(tree):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for node in sdk_imports(fn):
                    in_functions[id(node)] = (path.name, fn.name)
    assert everywhere and all(id(n) in in_functions for n in everywhere)
    assert set(in_functions.values()) == {("client.py", "build")}


CC = BENCH / "ogbench" / "cc"


def test_importing_the_cc_modules_starts_no_process():
    # every module of ogbench.cc, each in a fresh interpreter in which a connection or a new
    # process (subprocess, fork, spawn, exec, os.system) ends the run
    code = (
        "import os, socket, subprocess, sys, importlib\n"
        "def deny(*a, **k): raise SystemExit('network or process at import')\n"
        "socket.socket.connect = deny\n"
        "socket.create_connection = deny\n"
        "subprocess.Popen.__init__ = deny\n"
        "for name in ('fork', 'forkpty', 'posix_spawn', 'posix_spawnp', 'system', 'popen', 'execv', 'execve',\n"
        "             'execvp', 'execvpe', 'spawnv', 'spawnve'):\n"
        "    if hasattr(os, name): setattr(os, name, deny)\n"
        "importlib.import_module(sys.argv[1])\n"
    )
    modules = sorted(p.stem for p in CC.glob("*.py"))
    assert {"runner", "server", "serve", "fake_claude", "cli", "guard", "study", "forecast", "analyse"} <= set(modules)
    for stem in modules:
        name = "ogbench.cc" if stem == "__init__" else f"ogbench.cc.{stem}"
        subprocess.run([sys.executable, "-c", code, name], check=True, cwd=BENCH)


def test_only_the_bootstraps_touch_sys_path():
    # serve.py (started by the agent in isolated mode) and the stand-in for the agent
    touching = set()
    for path in (BENCH / "ogbench").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute) and node.attr == "path" and \
                    isinstance(node.value, ast.Name) and node.value.id == "sys":
                touching.add(str(path.relative_to(BENCH / "ogbench")))
    assert touching == {str(Path("cc") / "serve.py"), str(Path("cc") / "fake_claude.py")}


def test_cc_never_uses_a_shell():
    for path in CC.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for word in ("shell=True", "os.system", "os.popen", "os.exec"):
            assert word not in text, (path.name, word)


def test_cc_imports_only_the_standard_library():
    stdlib = {sysconfig.get_paths()[k] for k in ("stdlib", "platstdlib")}
    roots = set()
    for path in CC.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                roots.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                roots.add((node.module or "").split(".")[0])
    roots -= {"__future__", "ogbench"}
    for root in sorted(roots):
        spec = importlib.util.find_spec(root)
        origin = spec.origin or ""
        assert origin in ("built-in", "frozen") or any(origin.startswith(d) for d in stdlib), (root, origin)
        assert "site-packages" not in origin, (root, origin)
