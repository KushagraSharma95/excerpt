"""Readers on a small hand-written document."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from objectgraph import resolver

from ogbench import readers as rd
from ogbench import tokens
from ogbench.datasets import Doc, Item, Question, Unit, canon

HANDBOOK = """# Handbook

## Install

Install the widget with pip. The widget needs Python three.

Then run the setup wizard once.

## Configure

Set the region in config.toml. The region decides latency.

Choose the log level.

## Deploy

Deploy to production after review. A rollback needs approval.

## Troubleshoot

If the widget fails, check the region and the log level.
"""


# Two paragraphs whose in-node scores are equal up to float rounding, so the
# order in which the query terms are added decides which one is kept.
NEAR_TIE = ("# Notes\n\n## Garden\n\napple basil basil cedar cedar\n\n"
            "apple apple basil cedar cedar\n\nfiller text here pad pad\n\nanother filler line\n")
BENCH = Path(__file__).resolve().parent.parent


def doc(text: str = HANDBOOK) -> rd.Prepared:
    return rd.Prepared(Doc("d", "Handbook", text))


def test_readings_repeat_across_hash_seeds():
    # The engine's BM25 adds the query terms in sorted order. When it added
    # them in set order, which follows the hash seed, CPython 3.13 kept a
    # different paragraph of NEAR_TIE under seeds 1 to 4 than under 5 to 8.
    code = ("import json, sys\n"
            "from ogbench import readers as rd\n"
            "from ogbench.datasets import Doc\n"
            "d = rd.Prepared(Doc('d', 'Notes', sys.argv[1]))\n"
            "print(json.dumps({n: [r.text, list(r.calls)] for n, f in rd.READERS.items()\n"
            "                  for r in [f(d, 'apple basil cedar')]}, sort_keys=True))\n")
    outputs = set()
    for seed in range(1, 9):
        env = dict(os.environ, PYTHONHASHSEED=str(seed))
        outputs.add(subprocess.run([sys.executable, "-c", code, NEAR_TIE], env=env, cwd=BENCH,
                                   capture_output=True, text=True, check=True).stdout)
    assert len(outputs) == 1


def test_reader_names():
    assert rd.NAMES == (
        "whole", "bm25-nodes@1", "bm25-nodes@2", "bm25-nodes@4", "bm25-nodes@8",
        "bm25-passages@4x1", "bm25-passages@4x2", "bm25-passages@4x3", "share-rule@0.8",
        "grep-1call", "grep-2call", "oracle-evidence")


def test_whole_reads_the_raw_file():
    d = doc()
    r = rd.READERS["whole"](d, "anything")
    assert r.text == HANDBOOK and r.whole and r.calls == (tokens.count(HANDBOOK),)
    assert d.file_tokens == r.tokens and r.tool_calls == 1


def test_bm25_nodes_deliver_at_most_k_nodes():
    d = doc()
    one = rd.READERS["bm25-nodes@1"](d, "rollback approval")
    assert one.text.count("--- node:") == 1 and "A rollback needs approval." in one.text
    assert one.text == resolver.search(d.og, "rollback approval", k=1).text
    assert not one.whole and one.tool_calls == 1
    eight = rd.READERS["bm25-nodes@8"](d, "the region widget level rollback install")
    assert eight.text.count("--- node:") <= 8
    nothing = rd.READERS["bm25-nodes@4"](d, "quokka")
    assert "no node matches" in nothing.text  # the engine's message counts as delivered text


def test_passages_keep_the_best_paragraph_of_a_node():
    d = doc()
    r = rd.READERS["bm25-passages@4x1"](d, "setup wizard")
    assert "Then run the setup wizard once." in r.text
    assert "Install the widget with pip." not in r.text and "passage(s) omitted" in r.text
    assert r.text == resolver.search(d.og, "setup wizard", k=4, passages=1).text


def test_share_rule_follows_the_engine():
    d = doc()
    r = rd.READERS["share-rule@0.8"](d, "region")
    whole = resolver.predicted_share(d.og)[0] >= 0.8
    assert r.whole == whole
    assert r.text == (resolver.whole(d.og) if whole else resolver.read(d.og, "region").text)


def test_grep_term_choice():
    d = doc()
    # how, do, i, the, for: stop or question words. set: 1 line; region and widget: 2 lines each.
    assert rd.grep_terms(d, "How do I set the region for the widget?") == ["set", "region", "widget"]
    # Rarest first, at most three; plural forms fold like the engine's terms.
    assert rd.grep_terms(d, "widgets regions latency production level") == ["latency", "production", "widget"]
    assert rd.grep_terms(d, "what is a quokka") == []


def test_grep_windows_merge_and_two_calls():
    d = doc()
    chosen = ["set", "region", "widget"]
    hits = rd.grep_hits(d, chosen)
    assert [d.lines[i][:12] for i in hits] == ["Install the ", "Set the regi", "If the widge"]
    assert rd.grep_windows(d, hits) == [(1, 6), (9, 10)]  # [1,3] and [4,6] touch, so merge
    one = rd.READERS["grep-1call"](d, "How do I set the region for the widget?")
    assert one.text.split("\n--\n")[1] == "## Troubleshoot\nIf the widget fails, check the region and the log level."
    two = rd.READERS["grep-2call"](d, "How do I set the region for the widget?")
    found = "\n".join(d.lines[i] for i in hits)
    assert two.calls == (tokens.count(found), one.tokens) and two.tool_calls == 2
    empty = rd.READERS["grep-2call"](d, "quokka")
    assert empty.text == "" and empty.calls == (0,)
    assert rd.READERS["grep-1call"](d, "quokka").calls == (0,)


def test_grep_keeps_the_best_then_earliest_eight_hits():
    lines = [f"alpha filler {i}" for i in range(10)] + [f"alpha beta {i}" for i in range(3)]
    text = "\n\n".join(lines) + "\n"
    d = doc(text)
    assert rd.grep_terms(d, "alpha beta") == ["beta", "alpha"]
    hits = rd.grep_hits(d, ["beta", "alpha"])
    assert hits == [0, 1, 2, 3, 4, 10, 11, 12]


def test_oracle_delivers_the_shortest_evidence_set():
    short = [Unit("Choose the log level.", canon("Choose the log level."))]
    long = [Unit("Set the region in config.toml. The region decides latency.",
                 canon("Set the region in config.toml. The region decides latency.")),
            Unit("Choose the log level.", canon("Choose the log level."))]
    item = Item(Question("q", "d", "x", [], None), [long, short], [False, False])
    r = rd.oracle(item)
    assert r.text == "Choose the log level." and r.tokens == tokens.count("Choose the log level.")
