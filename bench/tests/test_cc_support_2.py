"""Shared helpers of the tests of protocol cc-2, the plugin as installed (this module holds no tests).

Beside the helpers of `test_cc_support`: a small plugin folder of its own (a
manifest, an MCP configuration, a skill and a tool server that reads the
sections of a Markdown file), a configuration with that plugin and a
`files_cwd`, plans over the synthetic library, and lists files written by
hand from what the stand-in shows.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import re
import signal
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

from test_cc_support import MODEL, library_split, make_config, quiet, records

from excerptbench.cc import arms, fake_claude, installed, lists, runner, spec
from excerptbench.cc import plan as plans
from excerptbench.datasets import Split
from excerptbench.live import prompts as live_prompts

ALL = list(spec.ARMS_2)
FILE_ARMS = list(spec.FILE_ARMS)
QUICK = runner.Timing(timeout_s=60, grace_s=1.0)
P = spec.PLUGIN_TOOL_PREFIX
ANSWER = {"answer": "Final answer: item 330"}
READ = {"use": "Read", "input": {"file_path": "$CWD/$PATH"}}
SEARCH = {"use": P + "excerpt_search", "input": {"path": "$PATH", "query": "$QUESTION"}}
FIND = {"use": "ToolSearch", "input": {"query": "excerpt"}}
SMOKE = installed.SMOKE_PATH
SKILL = "Read long documents by their sections: a skill of the tests."

# The plugin's server: one JSON-RPC message per line. It reads files below the directory it was started in.
SERVER = '''
import json, os, sys

NAMES = ("excerpt_search", "excerpt_index", "excerpt_resolve", "excerpt_read")


def sections(path):
    if os.path.isabs(path) or ".." in path.split("/"):
        raise ValueError("path is outside the server root")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    return text, ["## " + part.strip() for part in text.split("\\n## ")[1:]]


def call(name, args):
    text, parts = sections(args["path"])
    if name == "excerpt_read":
        return "[whole file]\\n\\n" + text
    if name == "excerpt_index":
        return "\\n".join(f"{i}|{part.splitlines()[0][3:]}" for i, part in enumerate(parts))
    if name == "excerpt_resolve":
        return "\\n\\n".join(parts[int(i)] for i in args["ids"])
    words = set(args["query"].lower().split())
    best = sorted(parts, key=lambda part: -len(words & set(part.lower().split())))[:int(args.get("k") or 2)]
    return "\\n\\n".join(best)


for line in sys.stdin:
    message = json.loads(line)
    if "id" not in message:
        continue
    method, params = message["method"], message.get("params") or {}
    if method == "initialize":
        result = {"protocolVersion": params["protocolVersion"], "capabilities": {"tools": {}},
                  "serverInfo": {"name": "excerpt", "version": "9.9.9"}}
    elif method == "tools/list":
        result = {"tools": [{"name": name, "inputSchema": {"type": "object"}} for name in NAMES]}
    else:
        try:
            result = {"content": [{"type": "text", "text": call(params["name"], params["arguments"])}],
                      "isError": False}
        except Exception as e:
            result = {"content": [{"type": "text", "text": f"error: {e}"}], "isError": True}
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)
'''


def plugin_folder(root: Path) -> Path:
    """A small plugin named `excerpt` with the parts that the digest covers."""
    parts = {
        ".claude-plugin/plugin.json": json.dumps({"name": "excerpt", "version": "9.9.9"}),
        ".mcp.json": json.dumps({"mcpServers": {"excerpt": {
            "command": "python3", "args": ["-m", "excerpt.mcp_server"],
            "env": {"PYTHONPATH": "${CLAUDE_PLUGIN_ROOT}/src"}}}}),
        "skills/excerpt/SKILL.md": f"---\nname: excerpt\n---\n\n{SKILL}\n",
        "src/excerpt/__init__.py": "",
        "src/excerpt/mcp_server.py": SERVER,
        "README.md": "Not a part of the plugin.\n"}
    for name, text in parts.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def config_2(tmp_path: Path, scenario: Optional[Dict[str, Any]] = None, **kw: Any) -> spec.Config:
    """A configuration that runs the stand-in with the small plugin; `files_cwd` is `<tmp_path>/files` (not created)
    and the stand-in writes what it was given into `<tmp_path>/observed`."""
    folder = tmp_path / "plugin"
    if not folder.exists():
        plugin_folder(folder)
    (tmp_path / "observed").mkdir(exist_ok=True)
    kw.setdefault("files_cwd", str(tmp_path / "files"))
    kw.setdefault("plugin_dir", str(folder))
    kw.setdefault("plugin_sha256", arms.plugin_digest(folder))
    return make_config(tmp_path, dict(scenario or {}, observed=str(tmp_path / "observed")), **kw)


def plan_2(split: Split, names: Sequence[str] = ALL, questions: int = 1, seed: int = 0) -> Dict[str, Any]:
    """A plan of protocol cc-2 on the first questions of a split: a rehearsal on train, the kind installed on test."""
    sessions: List[Dict[str, Any]] = []
    for i, q in enumerate(split.questions[:questions]):
        for arm in plans.arm_order(seed, q.qid, list(names)):
            sessions.append({"n": len(sessions), "qid": q.qid, "doc_id": q.doc_id, "arm": arm, "stratum": i % 3,
                             "file_tokens": runner.offline_size(split.docs[q.doc_id])})
    plan = {"protocol": "cc-2", "kind": "installed" if split.split == "test" else "rehearsal", "seed": seed,
            "dataset": split.dataset, "split": split.split, "model": MODEL, "thresholds": [],
            "arms": sorted(names, key=ALL.index), "sessions": sessions, "instructions": "neutral"}
    plans.validate(plan)
    return plan


def shown_names(name: str) -> Dict[str, List[str]]:
    """The skills, agents and slash commands that the stand-in's init line lists in an arm."""
    if name in ("whole", "nodes", "plugin-only"):
        return {"skills": [], "agents": [], "slash_commands": []}
    own = ["excerpt:excerpt"] if name == "plugin" else []
    return {"skills": list(fake_claude.AGENT_SKILLS) + own, "agents": list(fake_claude.AGENT_AGENTS),
            "slash_commands": list(fake_claude.AGENT_SKILLS) + own}


def names_hash(name: str) -> str:
    """The `names_sha256` of an arm's lists, worked out here from `shown_names`."""
    names = {k: sorted(v) for k, v in shown_names(name).items()}
    return hashlib.sha256(json.dumps(names, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def block(name: str, **change: Any) -> Dict[str, Any]:
    """The lists of one arm, written by hand from what the stand-in shows."""
    study = name in ("whole", "nodes")
    own = [P + t for t in ("excerpt_index", "excerpt_read", "excerpt_resolve", "excerpt_search")]
    builtin = list(fake_claude.AGENT_TOOLS)
    loads = name in ("plugin", "plugin-only")
    skills = 0 if study or name == "plugin-only" else 3 + loads
    out = {
        "tools": {"whole": list(spec.TOOL_NAMES), "nodes": list(spec.TOOL_NAMES), "builtin": builtin,
                  "plugin": builtin + own, "plugin-only": own}[name],
        "plugins": list(fake_claude.BUILT_IN_PLUGINS if study else fake_claude.AGENT_PLUGINS)
        + (["excerpt"] if loads else []),
        "servers": ["docstore"] if study else ["plugin:excerpt:excerpt"] if loads else [],
        "skills": skills, "slash_commands": skills, "agents": 0 if study or name == "plugin-only" else 3,
        "names_sha256": names_hash(name)}
    out.update(change)
    return {k: sorted(v) if isinstance(v, list) else v for k, v in out.items()}


def lists_data(names: Sequence[str] = ALL, **change: Any) -> Dict[str, Any]:
    """The content of a lists file for these arms and the stand-in, written by hand."""
    data = {"protocol": "cc-2", "agent": "stand-in", "version": fake_claude.VERSION, "model": MODEL,
            "arms": {n: block(n) for n in ALL if n in names}, "problems": []}
    data.update(change)
    return data


def lists_file(tmp_path: Path, data: Optional[Dict[str, Any]] = None, name: str = "lists.json") -> Path:
    path = tmp_path / name
    path.write_text(lists.dumps(lists_data() if data is None else data), encoding="utf-8")
    return path


def run_2(tmp_path: Path, scenario: Optional[Dict[str, Any]] = None, names: Sequence[str] = ALL, questions: int = 1,
          split: Optional[Split] = None, config: Optional[spec.Config] = None, timing: runner.Timing = QUICK,
          log: Any = quiet, **kw: Any) -> Tuple[int, Path]:
    """Run (or resume) a plan of these arms in `<tmp_path>/run`; returns the exit code and the run directory."""
    split = split or library_split(max(questions, 1))
    config = config or config_2(tmp_path, scenario)
    if "lists" not in kw:
        kw["lists"] = lists_file(tmp_path)
    kw = dict({"stop_at": 0.99, "stop_at_usd": 1000.0}, **kw)
    code = runner.run(config, plan_2(split, names, questions), split, tmp_path / "run", log=log, _timing=timing, **kw)
    return code, tmp_path / "run"


def starts(run_dir: Path) -> List[Dict[str, Any]]:
    return [r for r in records(run_dir) if r["type"] == "run_start"]


def warmups(run_dir: Path) -> List[Dict[str, Any]]:
    return [r for r in records(run_dir) if r["type"] == "warmup"]


@contextlib.contextmanager
def signal_at(raw: Path, lines: int, signum: int = signal.SIGTERM) -> Iterator[None]:
    """Send a signal to the main thread, where the runner looks for it, once a session's raw file has so many lines."""
    target, stop = threading.main_thread().ident, threading.Event()

    def wait() -> None:
        while not stop.is_set():
            if raw.exists() and raw.read_text(encoding="utf-8").count("\n") >= lines:
                signal.pthread_kill(target, signum)
                return
            time.sleep(0.02)

    thread = threading.Thread(target=wait)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()


def doc_path(i: int = 0) -> str:
    """The path of document i of the library as a session's question names it."""
    return live_prompts.doc_path("synthetic", f"lib-{i}")


def given(tmp_path: Path, arm: str, path: Optional[str] = None, k: int = 1) -> Dict[str, Any]:
    """What the stand-in recorded of the k-th session of an arm of FILE_ARMS on a document."""
    name = f"{arm}-{(path or doc_path()).replace('/', '_')}-{k}.json"
    return json.loads((tmp_path / "observed" / name).read_text(encoding="utf-8"))


def words_of(text: str) -> set:
    """The words of a text that no record may hold: four letters or more, or a number."""
    return set(re.findall(r"[A-Za-z]{4,}|[0-9]+", text))
