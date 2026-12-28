"""Do the study's search and the plugin's search deliver the same text? (`cc same-search`)

For every question of a plan, the text of the study's `nodes` arm at its first
read (`live.tools.Workspace`, the question as the query) without the line that
the study's tool puts first, against the result of `excerpt_search` of the
plugin's folder with the same path and query.

The plugin's code runs in a process of its own: its tool server, started from
the folder's `src` in a temporary directory that holds the documents, and
asked over standard input as an agent would ask it. The `excerpt` package of
this checkout and that of the plugin so never meet in one interpreter. Every
question has its document in a directory of its own, because the server
remembers for each file what it has already delivered. No agent is started and
no model is called.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..datasets import Split
from ..files import InputError
from ..live import prompts as live_prompts
from ..live import tools as live_tools
from ..readers import Prepared
from . import arms, study
from . import plan as plans
from .spec import Config

TIMEOUT_S = 600
PROTOCOL_VERSION = "2025-06-18"
# Runs the module `excerpt.mcp_server` of the folder given as the argument, and no other `excerpt`.
CHILD = ("import runpy, sys\n"
         "sys.path.insert(0, sys.argv.pop(1))\n"
         "runpy.run_module('excerpt.mcp_server', run_name='__main__', alter_sys=True)\n")


class SearchError(InputError):
    """The plugin's server did not answer."""


def study_text(split: Split, qid: str) -> str:
    """What the study's tool delivers for a question at its first read, without its first line."""
    q = next(q for q in split.questions if q.qid == qid)
    path = live_prompts.doc_path(split.dataset, q.doc_id)
    given = live_tools.Workspace("nodes", path, Prepared(split.docs[q.doc_id])).call(
        "read_file", {"path": path, "query": q.query})
    return given.text.partition("\n")[2]


def _requests(split: Split, asked: List[Any]) -> str:
    """The messages of one conversation with the server, one per line: the k-th question has the id k + 1 and its
    document in the directory k."""
    messages: List[Dict[str, Any]] = [
        {"id": 0, "method": "initialize", "params": {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                                                     "clientInfo": {"name": "same-search", "version": "1"}}},
        {"method": "notifications/initialized"}]
    for k, q in enumerate(asked):
        path = f"{k}/{live_prompts.doc_path(split.dataset, q.doc_id)}"
        messages.append({"id": k + 1, "method": "tools/call", "params": {
            "name": "excerpt_search", "arguments": {"path": path, "query": q.query}}})
    return "".join(json.dumps({"jsonrpc": "2.0", **m}) + "\n" for m in messages)


def plugin_texts(folder: str, split: Split, asked: List[Any]) -> List[Optional[str]]:
    """The text of `excerpt_search` for every question, None where the plugin gave an error. SearchError when its
    server fails or leaves a question without an answer."""
    with tempfile.TemporaryDirectory(prefix="cc-same-search-") as tmp:
        for k, q in enumerate(asked):
            file = Path(tmp) / str(k) / live_prompts.doc_path(split.dataset, q.doc_id)
            file.parent.mkdir(parents=True)
            file.write_bytes(split.docs[q.doc_id].markdown.encode("utf-8"))
        argv = [sys.executable, "-I", "-B", "-X", "utf8", "-c", CHILD, os.path.join(folder, "src")]
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR")}
        try:
            done = subprocess.run(argv, input=_requests(split, asked).encode("utf-8"), stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, cwd=tmp, env=env, timeout=TIMEOUT_S)
        except subprocess.TimeoutExpired:
            raise SearchError(f"the plugin's server did not finish within {TIMEOUT_S} s") from None
    if done.returncode:
        raise SearchError(f"the plugin's server ended with the exit code {done.returncode}")
    answers: Dict[Any, Any] = {}
    for line in done.stdout.decode("utf-8", errors="replace").split("\n"):
        try:
            message = json.loads(line) if line.strip() else {}
        except ValueError:
            raise SearchError("the plugin's server wrote a line that is not JSON") from None
        if isinstance(message, dict) and isinstance(message.get("result"), dict):
            answers[message.get("id")] = message["result"]
    out: List[Optional[str]] = []
    for k in range(len(asked)):
        content = answers.get(k + 1, {}).get("content")
        if not isinstance(content, list) or not all(isinstance(p, dict) and isinstance(p.get("text"), str)
                                                    for p in content):
            raise SearchError(f"the plugin's server gave no answer to {len(asked) - k} of {len(asked)} questions")
        out.append(None if answers[k + 1].get("isError") is True else "\n".join(p["text"] for p in content))
    return out


def same_search(config: Config, plan: Dict[str, Any], split: Split) -> Dict[str, Any]:
    """How many questions of the plan get the same text from both, and the ids of the others. The plugin's folder is
    checked first (`arms.check_plugin`). An error of the plugin counts as a difference."""
    digest = arms.check_plugin(config)
    questions = {q.qid: q for q in split.questions}
    asked = [questions[qid] for qid in study.plan_questions(plan)]
    differ = [q.qid for q, text in zip(asked, plugin_texts(str(config.plugin_dir), split, asked))
              if text != study_text(split, q.qid)]
    return {"record": "same-search", "plan_sha256": plans.plan_hash(plan), "plugin_sha256": digest,
            "dataset": plan["dataset"], "split": plan["split"], "questions": len(asked),
            "same": len(asked) - len(differ), "different": len(differ), "differ": differ}
