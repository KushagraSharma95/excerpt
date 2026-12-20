"""Shared helpers of the tests of excerptbench.cc (this module holds no tests).

The agent is always the stand-in, `excerptbench/cc/fake_claude.py`, started
through sys.executable with a scenario file in the command prefix. The
documents are synthetic: a small library described in eight sections, so
that the `nodes` arm's first read (four sections) is a strict part of the
file.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from excerptbench.cc import fake_claude, journal, spec
from excerptbench.cc import plan as plans
from excerptbench.datasets import Doc, Question, Split

FAKE = Path(fake_claude.__file__).resolve()
EMAIL, ORG_ID, ORG_NAME = fake_claude.EMAIL, fake_claude.ORG_ID, fake_claude.ORG_NAME
IDENTIFIERS = (EMAIL, ORG_ID, ORG_NAME)
MODEL = "claude-haiku-5-5"
TOPICS = ("founding", "building", "reading room", "maps", "staff", "lending", "garden", "future")
READ_MORE_STEPS = [{"call": "read_file", "args": {"path": "$PATH", "query": "$QUESTION"}},
                   {"call": "read_more", "args": {"path": "$PATH"}},
                   {"answer": "Final answer: item 330"}]


def scenario_file(tmp_path: Path, scenario: Dict[str, Any], name: str = "scenario.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(scenario), encoding="utf-8")
    return path


def fake_cmd(tmp_path: Path, scenario: Optional[Dict[str, Any]] = None, name: str = "scenario.json") -> tuple:
    """The five-element command prefix of the stand-in; no scenario means the empty (default) one."""
    if scenario is None:
        scenario, name = {}, "empty-" + name
    path = scenario_file(tmp_path, scenario, name)
    return (sys.executable, "-I", str(FAKE), "--fake-scenario", str(path))


def make_config(tmp_path: Path, scenario: Optional[Dict[str, Any]] = None, **kw: Any) -> spec.Config:
    """A configuration that runs the stand-in; the session directory is `<tmp_path>/cwd` (not created)."""
    kw.setdefault("session_cwd", str(tmp_path / "cwd"))
    kw.setdefault("model", MODEL)
    return spec.Config(claude_cmd=fake_cmd(tmp_path, scenario), **kw)


def library_doc(i: int) -> Doc:
    """Document i: a title, a note and eight sections; section facts grow with i, so sizes differ."""
    parts = [f"# Harbour Library {i}", "", f"A short note about harbour library {i}.", ""]
    for s, topic in enumerate(TOPICS):
        facts = [f"Fact {s}-{r}: the {topic} record {r} of library {i} lists item {i * 100 + s * 10 + r}."
                 for r in range(1 + i)]
        parts += [f"## {topic.title()}", "", f"The {topic} part of library {i} is described here in plain words. "
                  + " ".join(facts), ""]
    return Doc(f"lib-{i}", f"Harbour Library {i}", "\n".join(parts))


def library_question(i: int, topic: str = "maps") -> Question:
    """A question whose evidence is one fact sentence of document i and whose answer is that fact's item."""
    s = TOPICS.index(topic)
    item = f"item {i * 100 + s * 10}"
    evidence = f"Fact {s}-0: the {topic} record 0 of library {i} lists {item}."
    answers = [{"answer": {"unanswerable": False, "extractive_spans": [item], "free_form_answer": "",
                           "yes_no": None, "evidence": [evidence]}}]
    return Question(f"q{i}-{topic.replace(' ', '-')}", f"lib-{i}",
                    f"What item does the {topic} record 0 of library {i} list?", [[evidence]], answers)


def library_split(n_docs: int = 6, topics: tuple = ("maps",), name: str = "train") -> Split:
    docs = {f"lib-{i}": library_doc(i) for i in range(n_docs)}
    return Split("synthetic", name, docs, [library_question(i, t) for i in range(n_docs) for t in topics])


def library_plan(split: Split, n_questions: int = 3, seed: int = 0) -> Dict[str, Any]:
    return plans.trial(split, seed, n_questions, MODEL, 10 ** 6)


def main_plan(n_questions: int = 1, kind: str = "main", **extra: Any) -> tuple:
    """A plan of the kind main or secondary of `n_questions` library questions, and the split it runs on: the
    library's documents and questions under the split name test (the name that plan.validate ties to those
    kinds)."""
    plan = dict(library_plan(library_split(6), n_questions), kind=kind, split="test", **extra)
    plans.validate(plan)
    return plan, library_split(6, name="test")


def single_plan(split: Split, i: int = 0, arm: str = "nodes") -> Dict[str, Any]:
    """A plan of one session on document i."""
    q = split.questions[i]
    plan = {"protocol": spec.PROTOCOL, "kind": "smoke", "seed": 0, "dataset": split.dataset, "split": split.split,
            "model": MODEL, "thresholds": [], "sessions": [{"n": 0, "qid": q.qid, "doc_id": q.doc_id, "arm": arm,
                                                             "stratum": 0, "file_tokens": 100}]}
    plans.validate(plan)
    return plan


def records(run_dir: Path) -> List[Dict[str, Any]]:
    return journal.read(run_dir)[0]


def sessions(run_dir: Path) -> List[Dict[str, Any]]:
    return [r for r in records(run_dir) if r["type"] == "session"]


def stops(run_dir: Path) -> List[Dict[str, Any]]:
    return [r for r in records(run_dir) if r["type"] == "run_stop"]


def observed(run_dir: Path, name: str) -> Dict[str, Any]:
    """What the stand-in recorded for the session directory `name` (for example `0-nodes-a1`)."""
    return json.loads((run_dir / "sessions" / name / "observed.json").read_text(encoding="utf-8"))


def alive(pid: int) -> bool:
    """Whether a process exists and is not a zombie (an exited child that nobody reaped counts as gone)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
            state = f.read().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return True
    return state not in ("Z", "X")


def gone(pid: int, seconds: float = 3.0) -> bool:
    """True once the process is gone, waiting up to `seconds`."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if not alive(pid):
            return True
        time.sleep(0.02)
    return not alive(pid)


def tree(root: Path) -> Set[str]:
    """Every path under root, relative, as strings."""
    return {str(p.relative_to(root)) for p in root.rglob("*")} if root.exists() else set()


def quiet(_line: str) -> None:
    """A runner log that prints nothing."""


def group_alive(pgid: int) -> bool:
    """Whether any process of the group is alive, zombies not counted (read from /proc where there is one)."""
    if not os.path.isdir("/proc/self"):
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/stat", encoding="utf-8") as f:
                fields = f.read().rsplit(")", 1)[1].split()
        except (OSError, IndexError):
            continue
        if len(fields) > 2 and fields[2] == str(pgid) and fields[0] not in ("Z", "X"):
            return True
    return False


def own_pids(run_dir: Path) -> List[int]:
    """Every pid the stand-in recorded in the run's session directories: agents, tool servers, children."""
    pids: List[int] = []
    for obs in Path(run_dir).glob("sessions/*/observed.json"):
        data = json.loads(obs.read_text(encoding="utf-8"))
        pids += [data["pid"]] + data["server_pids"] + ([data["child_pid"]] if data.get("child_pid") else [])
    return pids


# Stream lines for scenarios with `lines`: an init line, an answer and a result, shaped like the agent's.
def init_obj(**kw: Any) -> Dict[str, Any]:
    obj = {"type": "system", "subtype": "init", "session_id": "s", "model": MODEL,
           "tools": list(spec.TOOL_NAMES), "mcp_servers": [{"name": spec.SERVER, "status": "connected"}],
           "permissionMode": "dontAsk", "apiKeySource": "none", "claude_code_version": fake_claude.VERSION,
           "plugins": [], "slash_commands": [], "skills": [], "agents": []}
    obj.update(kw)
    return obj


def assistant_obj(blocks: List[Dict[str, Any]], mid: str = "msg_1", model: str = MODEL, **kw: Any) -> Dict[str, Any]:
    usage = {"input_tokens": 3, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "output_tokens": 5}
    obj = {"type": "assistant", "parent_tool_use_id": None, "session_id": "s",
           "message": {"id": mid, "model": model, "role": "assistant", "content": blocks, "usage": usage}}
    obj.update(kw)
    return obj


def result_obj(text: str = "Final answer: as the file says", **kw: Any) -> Dict[str, Any]:
    obj = {"type": "result", "subtype": "success", "is_error": False, "num_turns": 1, "session_id": "s",
           "total_cost_usd": 0.0001, "usage": {"input_tokens": 3, "output_tokens": 5}, "result": text,
           "modelUsage": {MODEL: {"inputTokens": 3, "outputTokens": 5}}}
    obj.update(kw)
    return obj


def answer_lines(text: str = "Final answer: as the file says") -> List[Dict[str, Any]]:
    """An init line, one answer and a success result."""
    return [init_obj(), assistant_obj([{"type": "text", "text": text}]), result_obj(text)]
