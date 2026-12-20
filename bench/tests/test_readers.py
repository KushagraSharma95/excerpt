"""Readers on a small hand-written document."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from excerpt import resolver

from excerptbench import readers as rd
from excerptbench import tokens
from excerptbench.datasets import Doc, Item, Question, Unit, canon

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
            "from excerptbench import readers as rd\n"
            "from excerptbench.datasets import Doc\n"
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
    assert one.text == resolver.search(d.parsed, "rollback approval", k=1).text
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
    assert r.text == resolver.search(d.parsed, "setup wizard", k=4, passages=1).text


def test_share_rule_follows_the_engine():
    d = doc()
    r = rd.READERS["share-rule@0.8"](d, "region")
    whole = resolver.predicted_share(d.parsed)[0] >= 0.8
    assert r.whole == whole
    assert r.text == (resolver.whole(d.parsed) if whole else resolver.read(d.parsed, "region").text)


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
    # The delivery is both calls' text: the hit lines, then the windows.
    assert two.text == found + "\n" + one.text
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


# ---------------------------------------------------------------- covered tokens

def test_token_estimate_is_additive_over_lines():
    # Covered counts rely on this: no counted piece spans a newline.
    samples = [HANDBOOK, NEAR_TIE, "a\nb", "ab\ncd", "--\n--", "x  \n  y\n\n", "café\nnaïve ünïcode",
               "word.\n.word", "1234567\n89", "\n\n\n", ""]
    for text in samples:
        assert tokens.count(text) == sum(tokens.count(line) for line in text.split("\n"))
        assert all(tokens.count(line) == tokens.count(line.strip()) for line in text.split("\n"))


def test_covered_by_hand_on_the_handbook():
    d = doc()
    # File lines and their tokens: "# Handbook" 3, "## Install" 4, "Install the widget with pip.
    # The widget needs Python three." 18, "Then run the setup wizard once." 9, "## Configure" 5,
    # "Set the region ..." 18, "Choose the log level." 7, "## Deploy" 4, "Deploy to production
    # after review. A rollback needs approval." 19, "## Troubleshoot" 5, "If the widget fails, ..." 18.
    assert d.file_tokens == 3 + 4 + 18 + 9 + 5 + 18 + 7 + 4 + 19 + 5 + 18 == 110
    # Whole: the raw file, all 110 tokens covered.
    r = rd.READERS["whole"](d, "anything")
    assert r.covered == 110
    # One node: a header line (not file text), "## Deploy" (4) and the paragraph (19).
    r = rd.READERS["bm25-nodes@1"](d, "rollback approval")
    assert r.text.splitlines()[0].startswith("--- node:") and r.covered == 4 + 19
    assert r.tokens - r.covered == tokens.count(r.text.splitlines()[0])
    # Passages: the header, "## Install" (4), the omitted marker, the kept paragraph (9), the hint.
    r = rd.READERS["bm25-passages@4x1"](d, "setup wizard")
    assert "passage(s) omitted" in r.text and "(partial:" in r.text and r.covered == 4 + 9
    # The share rule's whole read is the engine's rendering: headers plus every file line.
    r = rd.READERS["share-rule@0.8"](d, "region")
    assert r.whole and r.covered == 110 and r.tokens > 110
    # No match: the engine's message is not file text.
    assert rd.READERS["bm25-nodes@4"](d, "quokka").covered == 0


REPEATED = "# Notes\n\nkappa one\n\nshared line\n\nx1 filler\n\nx2 filler\n\nx3 filler\n\nshared line\n\nkappa two\n"


def test_covered_counts_a_repeated_line_at_most_as_often_as_the_file_has_it():
    d = doc(REPEATED)
    # Tokens by hand: "# Notes" 3 (#, Notes), "kappa one" 3, "shared line" 3, "x1 filler" 3,
    # "kappa two" 3; "--" 2.
    assert d.file_tokens == 3 * 8 == 24
    assert d.covered("shared line\nshared line\nshared line") == 6  # the file has it twice
    assert d.covered("  shared line  \n--- node: x ---\nkappa one") == 6
    assert d.covered("") == 0


def test_grep_two_calls_cover_the_windows_once():
    d = doc(REPEATED)
    # Hits are lines 1 and 7 (kappa); windows [0, 2] and [6, 7]: "# Notes", "kappa one",
    # "shared line", then "shared line", "kappa two". Covered: 5 lines of 3 tokens = 15.
    # Call 1 repeats the two hit lines (6 tokens); call 2 adds the "--" separator (2 tokens).
    r = rd.READERS["grep-2call"](d, "kappa")
    assert rd.grep_windows(d, rd.grep_hits(d, ["kappa"])) == [(0, 2), (6, 7)]
    assert r.calls == (6, 17) and r.covered == 15
    one = rd.READERS["grep-1call"](d, "kappa")
    assert one.calls == (17,) and one.covered == 15
    # With no hits nothing is read or covered.
    assert rd.READERS["grep-2call"](d, "quokka").covered == 0
    assert rd.READERS["grep-1call"](d, "quokka").covered == 0


def test_the_oracle_has_no_coverage():
    item = Item(Question("q", "d", "x", [], None), [[Unit("Choose the log level.", "choose the log level")]],
                [False])
    assert rd.oracle(item).covered is None


def test_covered_is_bounded_for_every_reader_on_the_fixtures():
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from conftest import CQA_DOC, QASPER_ENTRY, make_cqa, make_qasper
    from excerptbench.datasets import cqa_markdown, qasper_markdown
    texts = [HANDBOOK, NEAR_TIE, REPEATED, qasper_markdown(QASPER_ENTRY),
             cqa_markdown(CQA_DOC["title"], CQA_DOC["contents"])]
    texts += [qasper_markdown(e) for e in make_qasper(1, 3).values()]
    docs, _ = make_cqa(3, 3, "train")
    texts += [cqa_markdown(x["title"], x["contents"]) for x in docs]
    queries = ["region widget", "What is the z1d0s0p0 entry?", "allowance aged", "quokka", "the",
               "model data photographs"]
    for text in texts:
        d = doc(text)
        for name, read in rd.READERS.items():
            for q in queries:
                r = read(d, q)
                assert 0 <= r.covered <= d.file_tokens, (name, q)
                assert r.covered <= r.tokens, (name, q)


def test_empty_documents_are_refused():
    import pytest
    from excerptbench.datasets import DataError
    with pytest.raises(DataError, match="empty"):
        rd.Prepared(Doc("e", "", "  \n\n"))
