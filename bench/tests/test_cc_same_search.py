"""`cc same-search` (excerptbench.cc.same_search): the study's search against that of a plugin's folder, whose code
runs in a process of its own."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import excerpt
from conftest import write_live_data
from test_cc_pipeline_2 import base_plan
from test_cc_support import TOPICS, library_split
from test_cc_support_2 import config_2, plan_2, plugin_folder

from excerptbench.cc import arms, cli, same_search


def with_the_search_of_this_checkout(folder: Path) -> Path:
    """A plugin's folder that holds the `excerpt` package under test, so that both searches are the same."""
    plugin_folder(folder)
    shutil.rmtree(folder / "src" / "excerpt")
    shutil.copytree(Path(excerpt.__file__).parent, folder / "src" / "excerpt",
                    ignore=shutil.ignore_patterns("__pycache__"))
    return folder


def setup(tmp_path, folder):
    return config_2(tmp_path, plugin_dir=str(folder), plugin_sha256=arms.plugin_digest(folder))


def test_the_same_search_gives_the_same_text(tmp_path):
    split = library_split(4)
    folder = with_the_search_of_this_checkout(tmp_path / "copy")
    found = same_search.same_search(setup(tmp_path, folder), plan_2(split, ["whole", "plugin"], 4), split)
    assert (found["questions"], found["same"], found["different"], found["differ"]) == (4, 4, 0, [])
    assert found["plugin_sha256"] == arms.plugin_digest(folder)
    assert not list(folder.rglob("__pycache__"))  # nothing is written into the plugin's folder


def test_another_search_is_found(tmp_path):
    split = library_split(4)
    folder = with_the_search_of_this_checkout(tmp_path / "copy")
    server = folder / "src" / "excerpt" / "mcp_server.py"
    text = server.read_text(encoding="utf-8")
    end = 'return d.text or "(nothing to deliver)"'
    assert text.count(end) == 1
    server.write_text(text.replace(end, 'return d.text.replace("record 2", "record  2") or ""'), encoding="utf-8")
    found = same_search.same_search(setup(tmp_path, folder), plan_2(split, ["plugin"], 4), split)
    assert found["different"] >= 1 and found["same"] + found["different"] == 4
    assert found["differ"] == [q.qid for q in split.questions
                               if "record 2" in same_search.study_text(split, q.qid)]


def test_a_document_of_two_questions_is_searched_afresh(tmp_path):
    """The server remembers what it delivered of a file; the study's first read never does."""
    split = library_split(2, topics=TOPICS[:2])
    folder = with_the_search_of_this_checkout(tmp_path / "copy")
    found = same_search.same_search(setup(tmp_path, folder), plan_2(split, ["plugin"], 4), split)
    assert (found["questions"], found["same"]) == (4, 4)


def test_an_error_of_the_plugin_is_a_difference(tmp_path):
    split = library_split(1)
    folder = plugin_folder(tmp_path / "small")
    server = folder / "src" / "excerpt" / "mcp_server.py"
    server.write_text(server.read_text(encoding="utf-8").replace("    words = set(", '    raise ValueError("no")\n'
                                                                                     "    words = set("),
                      encoding="utf-8")
    assert same_search.plugin_texts(str(folder), split, split.questions[:1]) == [None]
    assert same_search.same_search(setup(tmp_path, folder), plan_2(split, ["plugin"]), split)["different"] == 1


@pytest.mark.parametrize("code, words", [
    ("raise SystemExit(3)\n", "ended with the exit code 3"), ("", "gave no answer to 1 of 1 questions"),
    ("print('hello')\n", "a line that is not JSON")])
def test_a_server_that_does_not_work(tmp_path, code, words):
    folder = plugin_folder(tmp_path / "small")
    (folder / "src" / "excerpt" / "mcp_server.py").write_text(code, encoding="utf-8")
    split = library_split(1)
    with pytest.raises(same_search.SearchError, match=words):
        same_search.plugin_texts(str(folder), split, split.questions[:1])


def test_the_command(tmp_path, capsys):
    data = write_live_data(tmp_path / "data")
    folder = with_the_search_of_this_checkout(tmp_path / "copy")
    (tmp_path / "cc.json").write_text(setup(tmp_path, folder).to_json(), encoding="utf-8")
    argv = ["same-search", "--plan", base_plan(data, tmp_path / "base.plan"), "--data", data, "--config",
            tmp_path / "cc.json", "--out", tmp_path / "same.json"]
    assert cli.main([str(a) for a in argv]) == 0
    out, err = capsys.readouterr()
    found = json.loads((tmp_path / "same.json").read_text(encoding="ascii"))
    assert err == "" and "9 of 9 questions with the same text, 0 different" in out and found["same"] == 9
    assert cli.main([str(a) for a in argv]) == 2
    assert "a file is never overwritten" in capsys.readouterr().err
    (folder / "skills" / "excerpt" / "SKILL.md").write_text("changed")
    argv[-1] = tmp_path / "other.json"
    assert cli.main([str(a) for a in argv]) == 2
    assert "has the digest" in capsys.readouterr().err and not (tmp_path / "other.json").exists()
