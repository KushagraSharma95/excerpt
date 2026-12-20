"""The sensitivity stage on synthetic confirmatory runs: its outputs, manifest entry and determinism, the
scenarios over all regimes against a recomputation, continuity with the run's own sensitivity records, the
intervals of a scenario, the main scenario's records, the report, the refusals, and the stages that read a
confirm run beside each other."""
from __future__ import annotations

import copy
import itertools
import json
import math
import os
import random
import subprocess
import sys
from pathlib import Path
from typing import List

import pytest

from excerptbench import confirm, costs, predict, sensitivity, share, token_scale
from excerptbench.__main__ import _code_state, main
from excerptbench.files import clean, read_jsonl
from excerptbench.report import SCENARIO_TEXT, ci, num, pct
from excerptbench.stats import Bootstrap
# confirmed, pilot and few_resamples are fixtures: pytest finds them by name in this module.
from test_confirm import (NEAR, RESAMPLES, SPLITS, Setup, avg, bars_for, changed, confirmed, digest, few_resamples,
                          leaves, pilot, rich_rows, table_rows)
from test_hygiene import BENCH
from test_token_scale import (NOTE, assert_clean_text, bool_like, copy_of, edited, interval_by_hand, ledger_costs,
                              miss_rate_by_hand, opened, passage_by_hand, questions, refused, run_of_rows,
                              scenario_questions, ten_policies_by_hand, where)

STAGE = "sensitivity"
OUTPUTS = (sensitivity.SUMMARY, sensitivity.REPORT)
ALL = (150, 60, 400)  # the values of a of the main scenario, written out here
BLOCK = ("dataset", "inner", "profile", "C", "T", "a", "cost")


@pytest.fixture(scope="module")
def swept(confirmed, tmp_path_factory):
    """A copy of the confirmed run's directory with the stage's outputs, and the results the stage returned,
    unrounded."""
    out = copy_of(confirmed[0], tmp_path_factory.mktemp("swept") / "run")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(predict, "RESAMPLES", RESAMPLES)
        return out, sensitivity.run(out)


@pytest.fixture(scope="module")
def lenient(tmp_path_factory):
    """A run with seed 3 on rows (those of test_confirm's rich_rows with seed 7) where half the strict misses
    still deliver one unit of an annotator, so that lenient hits differ from strict ones in both splits and for
    every reader; its directory and the stage's results, unrounded."""
    draw = random.Random(7)
    rows = [dict(r, tokens=sum(r["call_tokens"]), any=r["any"] or draw.random() < 0.5)
            for r in rich_rows(7, cal_docs=40, test_docs=20)]
    out = tmp_path_factory.mktemp("lenient") / "run"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(predict, "RESAMPLES", RESAMPLES)
        run_of_rows(rows, out, 3, 1.15)
        return out, sensitivity.run(out)


def loaded(out: Path, name: str) -> dict:
    return json.loads((out / name).read_text(encoding="utf-8"))


def columns(blocks: List[dict]) -> List[List[float]]:
    """Each policy's excess in each block, worked out here from the block's costs: its mean cost over the
    cheapest mean cost among the price-blind policies, minus 1."""
    blind = [predict.POLICIES.index(k) for k in predict.PRICE_BLIND]
    return [[b["cost"][i] / min(b["cost"][j] for j in blind) - 1 for b in blocks]
            for i in range(len(predict.POLICIES))]


def worst_of(blocks: List[dict], bar: float) -> List[dict]:
    """For each policy, its largest excess over the blocks with the setting of the first block where it occurs,
    its mean excess and how many blocks have an excess above `bar`."""
    out = []
    for policy, column in zip(predict.POLICIES, columns(blocks)):
        n = column.index(max(column))
        out.append({"policy": policy, "max_excess": column[n], **{k: blocks[n][k] for k in confirm.SETTING},
                    "mean_excess": math.fsum(column) / len(column), "above_a1_bar": sum(e > bar for e in column)})
    return out


def by_a(blocks: List[dict]) -> List[dict]:
    """For each a of the main scenario, each policy's largest excess over the blocks with that a."""
    return [{"a": a, "max_excess": [max(c) for c in columns([b for b in blocks if b["a"] == a])]} for a in ALL]


# ---------------------------------------------------------------- 1. a run, its entry and its determinism

def test_a_run_adds_its_two_files_and_its_entry_and_repeats_byte_for_byte(confirmed, tmp_path):
    out = copy_of(confirmed[0], tmp_path / "run")
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    assert main([STAGE, "--out", str(out)]) == 0
    assert sorted(p.name for p in out.iterdir()) == sorted([*before, *OUTPUTS])
    assert {name: (out / name).read_bytes() for name in before if name != "manifest.json"} == {
        name: content for name, content in before.items() if name != "manifest.json"}
    manifest = loaded(out, "manifest.json")
    entry = manifest["stages"].pop(STAGE)
    assert manifest["stages"] == json.loads(before["manifest.json"])["stages"]  # confirm's entry as it was
    assert entry["args"] == {} and set(entry["code"]) == {"commit", "clean"}
    assert entry["code"]["commit"] == _code_state(Path(sensitivity.__file__).resolve().parent)["commit"]
    assert manifest["outputs"] == {p.name: digest(p) for p in out.iterdir() if p.name != "manifest.json"}

    # Again, with a --data that names nothing: the stage ignores it.
    first = {name: (out / name).read_bytes() for name in OUTPUTS}
    assert main([STAGE, "--out", str(out), "--data", str(tmp_path / "no-data")]) == 0
    assert {name: (out / name).read_bytes() for name in OUTPUTS} == first
    assert loaded(out, "manifest.json")["stages"][STAGE]["args"] == {}
    code = ("import sys\nfrom pathlib import Path\nfrom excerptbench import predict, sensitivity\n"
            f"predict.RESAMPLES = {RESAMPLES}\nsensitivity.run(Path(sys.argv[1]))\n")
    for seed in (1, 2):
        again = copy_of(confirmed[0], tmp_path / f"hash{seed}")
        subprocess.run([sys.executable, "-c", code, str(again)], env=dict(os.environ, PYTHONHASHSEED=str(seed)),
                       cwd=BENCH, capture_output=True, text=True, check=True)
        assert {name: (again / name).read_bytes() for name in OUTPUTS} == first


def test_the_stage_opens_only_the_run_s_summary_and_rows_and_its_own_outputs(confirmed, tmp_path, monkeypatch):
    out = copy_of(confirmed[0], tmp_path / "run")
    seen = opened(monkeypatch)
    sensitivity.run(out)
    assert set(seen) == {str(out / name) for name in (confirm.SUMMARY, confirm.ROWS) + OUTPUTS}


def test_the_summary_holds_the_run_s_fields_its_source_and_how_many_values_each_check_compared(swept):
    out = swept[0]
    s, got = loaded(out, confirm.SUMMARY), loaded(out, sensitivity.SUMMARY)
    assert set(got) == {"seed", "resamples", "policies", "price_blind", "bars", "bars_sha256", "source", "checks",
                        "a_values", "settings", "main", "scenarios"}
    for key in ("resamples", "policies", "price_blind", "bars", "bars_sha256"):
        assert got[key] == s[key], key
    assert got["seed"] == s["bars"]["seed"] == 0
    assert got["source"] == {"file": confirm.SUMMARY, "sha256": digest(out / confirm.SUMMARY),
                             "rows": confirm.ROWS, "rows_sha256": digest(out / confirm.ROWS), "test_split": "test",
                             "replay": False}
    # Every value of the three main results, and every value of the sensitivity records.
    assert got["checks"] == {
        "main": {"values": sum(leaves(s[k]) for k in ("calibration", "blocks", "max_excess")), "equal": True},
        "sensitivity": {"values": leaves(s["sensitivity"]), "equal": True}}
    assert got["a_values"] == list(ALL) and got["settings"] == len(s["blocks"]) == 324
    assert set(got["main"]) == {"max_excess", "max_excess_by_a"}
    assert [sc["name"] for sc in got["scenarios"]] == [sc.name for sc in predict.SENSITIVITY]
    for sc in got["scenarios"]:
        assert set(sc) == {"name", "rule", "follow", "a_values", "calibration", "regret", "ledger_questions",
                           "max_excess", "max_excess_by_a", "blocks"}
        assert sc["a_values"] == list(ALL) and [set(b) for b in sc["blocks"]] == [set(BLOCK)] * 324
        assert {r["regimes"] for r in sc["regret"]} == {"a = 150", "all"}
        for records in (sc["max_excess"], got["main"]["max_excess"]):
            assert [r["policy"] for r in records] == list(predict.POLICIES)
            assert all(set(r) == {"policy", "max_excess", "mean_excess", "above_a1_bar", "ci", "single_doc",
                                  *confirm.SETTING} for r in records)


# ---------------------------------------------------------------- 2. the scenarios over all regimes

@pytest.mark.parametrize("run", ["swept", "lenient"])
def test_each_scenario_over_all_regimes_equals_a_recomputation_from_blocks_computed_here(request, run):
    out, result = request.getfixturevalue(run)
    rows, bars = list(read_jsonl(out / confirm.ROWS)), result["bars"]
    _, _, chosen = predict.run_scenario(rows, predict.MAIN, bars["seed"], **SPLITS)
    for sc, got in zip(predict.SENSITIVITY, result["scenarios"]):
        full = predict.Scenario(sc.name, sc.rule, sc.follow, ALL)
        calibration, blocks, _ = predict.run_scenario(rows, full, bars["seed"], chosen, **SPLITS)
        assert got["blocks"] == [{k: b[k] for k in BLOCK} for b in blocks]
        records = [{k: v for k, v in r.items() if k not in ("ci", "single_doc")} for r in got["max_excess"]]
        assert records == worst_of(blocks, bars["bars"]["A1"]["max_excess_at_most"])
        assert got["max_excess_by_a"] == by_a(blocks)
        assert {k: v for k, v in got.items() if k not in ("max_excess", "max_excess_by_a", "blocks")} == (
            confirm._sensitivity(full, calibration, blocks))
    # In the confirmed run's rows every lenient hit is a strict one, so there only the follow-up moves the results.
    moved = [sc["max_excess_by_a"] != result["main"]["max_excess_by_a"] for sc in result["scenarios"]]
    assert moved == {"swept": [False, True], "lenient": [True, True]}[run]


@pytest.mark.parametrize("run", ["swept", "lenient"])
def test_at_its_own_a_each_scenario_gives_the_run_s_own_max_excess_and_block_costs(request, run):
    out, result = request.getfixturevalue(run)
    s, got = loaded(out, confirm.SUMMARY), loaded(out, sensitivity.SUMMARY)
    rows = list(read_jsonl(out / confirm.ROWS))
    _, _, chosen = predict.run_scenario(rows, predict.MAIN, s["bars"]["seed"], **SPLITS)
    for sc, record, mine, unrounded in zip(predict.SENSITIVITY, s["sensitivity"], got["scenarios"],
                                           result["scenarios"]):
        assert record["name"] == mine["name"] == sc.name and sc.a_values == (150,)
        at = {r["a"]: r["max_excess"] for r in mine["max_excess_by_a"]}
        assert at[150] == confirm._max_of(record["regret"], "a = 150")
        _, own, _ = predict.run_scenario(rows, sc, s["bars"]["seed"], chosen, **SPLITS)
        assert [b for b in unrounded["blocks"] if b["a"] == 150] == [{k: b[k] for k in BLOCK} for b in own]


def test_one_interval_of_lenient_hits_is_an_independent_bootstrap_with_the_scenario_s_hits_and_miss_rate(
        lenient):
    out, result = lenient
    rows = list(read_jsonl(out / confirm.ROWS))
    sc = result["scenarios"][0]
    assert sc["name"] == "lenient hits" and sc["rule"] == "any"
    r = next(r for r in sc["max_excess"] if r["policy"] == "break-even")
    reader = {c["inner"]: c["reader"] for c in sc["calibration"]}[r["inner"]]
    q = miss_rate_by_hand(rows, reader, "any")
    assert next(c for c in sc["calibration"] if c["inner"] == r["inner"])["miss_rate"] == pytest.approx(q, **NEAR)
    docs = [x["doc_id"] for x in questions(rows, "test", "bm25-nodes@4")]
    cost = ledger_costs(rows, reader, r, q, "any")
    want = interval_by_hand(cost, "break-even", docs, result["seed"])
    assert r["ci"] == pytest.approx(want, **NEAR) and want[0] < want[1] and r["single_doc"] is False
    # The costs behind it have the mean cost of break-even in the scenario's block at the worst setting.
    block = next(b for b in sc["blocks"] if all(b[k] == r[k] for k in confirm.SETTING))
    assert avg(cost["break-even"]) == pytest.approx(block["cost"][predict.POLICIES.index("break-even")], **NEAR)
    # With the main scenario's hits, its miss rate or both, the interval would be another.
    strict = miss_rate_by_hand(rows, reader)
    for other in (ledger_costs(rows, reader, r, q), ledger_costs(rows, reader, r, strict, "any"),
                  ledger_costs(rows, reader, r, strict)):
        assert interval_by_hand(other, "break-even", docs, result["seed"]) != pytest.approx(want, **NEAR)


@pytest.mark.parametrize("run", ["swept", "lenient"])
def test_every_interval_of_a_scenario_is_drawn_from_question_costs_whose_mean_is_its_block_s_cost(request, run):
    out, result = request.getfixturevalue(run)
    rows = list(read_jsonl(out / confirm.ROWS))
    docs = [x["doc_id"] for x in questions(rows, "test", "bm25-nodes@4")]
    boot = Bootstrap(len(docs), docs, RESAMPLES, seed=f"{result['seed']}|predict|qasper")
    for sc, got in zip(predict.SENSITIVITY, result["scenarios"]):
        readers = {c["inner"]: c["reader"] for c in got["calibration"]}
        for i, r in enumerate(got["max_excess"]):
            if r["policy"] == predict.ORACLE:
                assert r["ci"] is None
                continue
            # The scenario's outcomes and calibration, built here as predict.run_scenario builds them.
            outs = predict.outcomes(rows, "qasper", "test", readers[r["inner"]], sc)
            cal = predict.Calibration(predict.outcomes(rows, "qasper", "train", readers[r["inner"]], sc), sc.follow)
            cost = confirm._question_costs(outs, cal, costs.Regime(r["C"], r["T"], r["a"]),
                                           costs.PROFILES[r["profile"]])
            block = next(b for b in got["blocks"] if all(b[k] == r[k] for k in confirm.SETTING))
            assert avg(cost[r["policy"]]) == pytest.approx(block["cost"][i], **NEAR), (sc.name, r["policy"])
            assert r["ci"] == list(confirm.excess_interval(cost, r["policy"], boot)), (sc.name, r["policy"])


def test_in_the_whole_file_follow_up_the_blind_rule_decides_with_what_a_miss_reads_there(lenient):
    out, result = lenient
    rows = list(read_jsonl(out / confirm.ROWS))
    sc, got = predict.SENSITIVITY[1], result["scenarios"][1]
    assert got["name"] == sc.name and sc.follow == predict.WHOLE_FILE
    r = next(r for r in got["max_excess"] if r["policy"] == "break-even, blind")
    reader = {c["inner"]: c["reader"] for c in got["calibration"]}[r["inner"]]
    outs = predict.outcomes(rows, "qasper", "test", reader, sc)
    calibration = predict.outcomes(rows, "qasper", "train", reader, sc)
    docs = [x["doc_id"] for x in questions(rows, "test", "bm25-nodes@4")]
    boot = Bootstrap(len(docs), docs, RESAMPLES, seed=f"{result['seed']}|predict|qasper")
    drawn = [list(confirm.excess_interval(confirm._question_costs(
        outs, predict.Calibration(calibration, follow), costs.Regime(r["C"], r["T"], r["a"]),
        costs.PROFILES[r["profile"]]), r["policy"], boot)) for follow in (predict.WHOLE_FILE, predict.REMAINDER)]
    # With a calibration whose misses read only the text not covered, as in the main scenario, it is another.
    assert r["ci"] == drawn[0] != drawn[1]


# ---------------------------------------------------------------- 3. the main scenario

def test_the_main_scenario_s_records_are_the_run_s_with_the_mean_excess_and_counts_of_its_blocks(swept):
    out, result = swept
    s = loaded(out, confirm.SUMMARY)
    main = loaded(out, sensitivity.SUMMARY)["main"]
    assert [{k: v for k, v in r.items() if k not in ("mean_excess", "above_a1_bar")}
            for r in main["max_excess"]] == s["max_excess"]
    # The run's blocks, recomputed unrounded from its rows.
    _, blocks, _ = predict.run_scenario(list(read_jsonl(out / confirm.ROWS)), predict.MAIN, 0, **SPLITS)
    assert clean(blocks) == s["blocks"]
    want = worst_of(blocks, s["bars"]["bars"]["A1"]["max_excess_at_most"])
    assert [(r["mean_excess"], r["above_a1_bar"]) for r in result["main"]["max_excess"]] == [
        (w["mean_excess"], w["above_a1_bar"]) for w in want]
    assert result["main"]["max_excess_by_a"] == by_a(blocks)
    assert any(0 < w["above_a1_bar"] < len(blocks) for w in want)


# ---------------------------------------------------------------- 4. the report

def test_the_report_has_its_parts_prints_the_summary_and_names_what_it_read(swept):
    out = swept[0]
    s = loaded(out, sensitivity.SUMMARY)
    report = (out / sensitivity.REPORT).read_text(encoding="utf-8")
    assert [line for line in report.splitlines() if line.startswith("#")] == [
        "# excerptbench sensitivity scenarios over all regimes",
        "## Max excess per policy in each scenario over all regimes",
        "## Sensitivity: lenient hits", "## Sensitivity: whole-file follow-up"]
    overview = "## Max excess per policy in each scenario over all regimes"
    assert (f"\n{overview}\n\nEach policy's max excess over all {num(s['settings'])} settings, in the main scenario "
            "and in each sensitivity scenario. The table with these columns in confirm.md, the report of the "
            "confirmatory stage, covers the regimes with a = 150 only, so its figures, those of the main scenario "
            "included, can differ from these.\n") in report
    assert table_rows(report, overview) == [
        [p, pct(m["max_excess"])] + [pct(sc["max_excess"][i]["max_excess"]) for sc in s["scenarios"]]
        for i, (p, m) in enumerate(zip(s["policies"], s["main"]["max_excess"]))]
    bar = pct(s["bars"]["bars"]["A1"]["max_excess_at_most"], 2)
    for sc in s["scenarios"]:
        heading = f"## Sensitivity: {sc['name']}"
        section = report.split(f"\n{heading}\n\n", 1)[1].split("\n## ", 1)[0]
        assert section.startswith(SCENARIO_TEXT[sc["name"]] + " A check of one assumption, not a second main "
                                  "result. Every regime of the main scenario was run, and the passage reader is "
                                  "the one the main scenario chose. "
                                  f"{num(sc['ledger_questions'])} question costings took the ledger path.\n")
        assert table_rows(report, heading) == [
            [c["inner"], c["reader"], num(c["calibration_questions"]), pct(c["miss_rate"])]
            for c in sc["calibration"]]
        assert f"| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above {bar} |" in section
        assert table_rows(report, heading, 1) == [
            [r["policy"], pct(r["max_excess"]), where(r), ci(*r["ci"], single=r["single_doc"]) if r["ci"] else "n/a",
             pct(r["mean_excess"]), num(r["above_a1_bar"])] for r in sc["max_excess"]]
        assert f"how many settings are above {bar}, the reference line." in section
        assert "| Policy | a = 150 | a = 60 | a = 400 |" in section
        assert table_rows(report, heading, 2) == [[p] + [pct(r["max_excess"][i]) for r in sc["max_excess_by_a"]]
                                                  for i, p in enumerate(s["policies"])]
        assert "The report of the confirmatory stage gives this scenario at a = 150 only." in section

    head = report.split("\n## ", 1)[0]
    for words in (f"This report reads {confirm.SUMMARY} (SHA-256 {digest(out / confirm.SUMMARY)}).",
                  f"That file holds the preregistered confirmatory run, with the bars file of SHA-256 "
                  f"{s['bars_sha256']}, on its test split, test.",
                  f"{confirm.ROWS} (SHA-256 {digest(out / confirm.ROWS)})",
                  "The data is not read again, and no model read or answered anything.", "not metered bills",
                  "The confirmatory stage runs each sensitivity scenario only on the regimes with a = 150.",
                  "on every regime of the main scenario, with a = 150, 60 or 400, so on 324 settings",
                  "with the passage reader the main scenario chose and with the scenario's own calibration",
                  "is a check of that assumption, not a second main result",
                  "added to excerptbench after the preregistered confirmatory run had been made",
                  "this report is an analysis added afterwards",
                  "Nothing here has a bar, and nothing here judges a hypothesis.",
                  f"{num(s['checks']['main']['values'])} values compared",
                  f"{num(s['checks']['sensitivity']['values'])} values compared",
                  f"from {num(s['resamples'])} resamples of the test documents",
                  f"above {bar}, A1's bar, here only a reference line"):
        assert words in head, words
    assert sensitivity.render(s) == report  # rendered from the summary file alone
    assert_clean_text(report)

    # Every number of the opening is read from the summary.
    text = sensitivity.render(dict(s, settings=999, resamples=77, checks={
        "main": {"values": 12345, "equal": True}, "sensitivity": {"values": 678, "equal": True}}))
    assert "so on 999 settings" in text and "from 77 resamples" in text
    assert "12,345 values compared" in text and "678 values compared" in text


def test_the_settings_that_count_twice_are_those_of_the_profiles_with_the_same_prices_in_the_code(swept):
    out, result = swept

    def prices(name: str) -> tuple:
        p = costs.PROFILES[name]
        return p.w, p.r, p.o, p.tier

    twins = [(a, b) for a, b in itertools.combinations(costs.CACHED, 2) if prices(a) == prices(b)]
    assert twins == [("sonnet-5.5", "opus-5.5")] and prices("sonnet-5.5")[3] is None
    assert [token_scale.SAME_PRICES] == twins  # the names both reports take
    report = (out / sensitivity.REPORT).read_text(encoding="utf-8")
    assert report.count("count twice") == 1 and (
        "The profiles sonnet-5.5 and opus-5.5 have the same price ratios and no price tier, so they give the same "
        "excess in every setting, and their settings count twice") in report.split("\n## ", 1)[0]
    for sc in result["scenarios"]:
        cost = {tuple(b[k] for k in confirm.SETTING): b["cost"] for b in sc["blocks"]}
        for (inner, profile, c, t, a), x in cost.items():
            if profile == "sonnet-5.5":
                assert cost[(inner, "opus-5.5", c, t, a)] == x


def test_on_a_replay_the_report_says_that_its_source_is_a_replay(pilot, tmp_path):
    setup = Setup(*pilot, tmp_path)
    assert main(setup.argv(setup.bars_file(bars_for(setup.data, setup.pilot, test_split="dev")))) == 0
    assert main([STAGE, "--out", str(setup.out)]) == 0
    s = loaded(setup.out, sensitivity.SUMMARY)
    assert s["source"]["replay"] is True and s["source"]["test_split"] == "dev"
    report = (setup.out / sensitivity.REPORT).read_text(encoding="utf-8")
    assert "That file holds a replay of the confirmatory stage" in report and "on the dev split" in report
    assert "has been seen. It is not a confirmatory result." in report
    assert "That file holds the preregistered confirmatory run" not in report
    assert_clean_text(report)


# ---------------------------------------------------------------- 5. refusals

def test_a_summary_or_rows_that_are_missing_not_an_object_or_not_the_run_s_are_refused(confirmed, tmp_path, capsys):
    out = copy_of(confirmed[0], tmp_path / "run")
    path, lines = out / confirm.SUMMARY, out / confirm.ROWS
    raw = lines.read_bytes()
    at = raw.index(b'"file_tokens": ') + len(b'"file_tokens": ')
    lines.write_bytes(raw[:at] + bytes([raw[at] ^ 1]) + raw[at + 1:])  # one digit, another digit
    assert refused(capsys, out, stage=STAGE) == (
        f"excerptbench: error: {out}: {confirm.SUMMARY} was not computed from the {confirm.ROWS} beside it; the stage "
        "needs the rows file its run wrote")
    lines.unlink()
    assert refused(capsys, out, stage=STAGE) == f"excerptbench: error: {lines}: not found"
    path.write_text("[]", encoding="utf-8")
    assert refused(capsys, out, stage=STAGE) == f"excerptbench: error: {path}: expected a JSON object"
    path.unlink()
    assert refused(capsys, out, stage=STAGE) == f"excerptbench: error: {path}: not found"


@pytest.mark.parametrize("key, at", [
    ("calibration", (1, "miss_rate")),
    ("blocks", (7, "cost", 2)),
    ("max_excess", (8, "max_excess")),
    ("max_excess", (2, "ci", 0)),
] + [("sensitivity", (n,) + at) for n in (0, 1)
     for at in [("calibration", 1, "miss_rate"), ("regret", 3, "excess_max", 6), ("ledger_questions",), ("name",)]])
def test_a_value_that_differs_from_its_recomputation_is_refused_naming_it(confirmed, tmp_path, capsys, key, at):
    out = copy_of(confirmed[0], tmp_path / "run")
    values = leaves(loaded(out, confirm.SUMMARY)[key])
    found: dict = {}

    def edit(content: dict) -> None:
        parent = content[key]
        for k in at[:-1]:
            parent = parent[k]
        found["old"] = parent[at[-1]]
        parent[at[-1]] = found["new"] = changed(found["old"])

    path = edited(out, edit)
    name = " / ".join(str(k) for k in (key,) + at)
    assert refused(capsys, out, stage=STAGE) == (
        f"excerptbench: error: {key}: the value recomputed from {confirm.ROWS} differs from {path} (1 of {values} "
        f"values): {name}: published {found['new']!r}, recomputed {found['old']!r}. {NOTE}")


@pytest.mark.parametrize("edit, which, problem", [
    (lambda records: records.pop(), 1, "missing from {path}"),
    (lambda records: records.append(copy.deepcopy(records[0])), 2, "in {path}, not recomputed"),
])
def test_a_sensitivity_record_removed_or_added_is_refused(confirmed, tmp_path, capsys, edit, which, problem):
    out = copy_of(confirmed[0], tmp_path / "run")
    records = loaded(out, confirm.SUMMARY)["sensitivity"]
    path = edited(out, lambda s: edit(s["sensitivity"]))
    err = refused(capsys, out, stage=STAGE)
    assert err.startswith(f"excerptbench: error: sensitivity: the value recomputed from {confirm.ROWS} differs from {path} "
                          f"({leaves(records[which % 2])} of {leaves(records)} values): sensitivity / {which} / ")
    assert problem.format(path=path) in err and err.endswith(NOTE)


@pytest.mark.parametrize("key", ["calibration", "blocks", "max_excess", "sensitivity"])
@pytest.mark.parametrize("kind", [bool, float])
def test_a_value_equal_to_its_recomputation_but_of_another_type_is_refused(confirmed, tmp_path, capsys, key, kind):
    out = copy_of(confirmed[0], tmp_path / "run")
    s = loaded(out, confirm.SUMMARY)
    at = bool_like(s[key])
    old = dict(confirm._leaves((), s[key]))[at]

    def edit(content: dict) -> None:
        parent = content[key]
        for k in at[:-1]:
            parent = parent[k]
        parent[at[-1]] = kind(old)

    path = edited(out, edit)
    published = {bool: "boolean", float: "float"}[kind]
    name = " / ".join(str(k) for k in (key,) + at)
    assert refused(capsys, out, stage=STAGE) == (
        f"excerptbench: error: {key}: the value recomputed from {confirm.ROWS} differs in type from {path} (1 of "
        f"{leaves(s[key])} values): {name}: published {published}, recomputed integer")


@pytest.mark.parametrize("edit, problem", [
    (lambda s: s.pop("bars"), "bars: missing"),
    (lambda s: s["bars"].update(version=2), "bars: version: must be 1"),
    (lambda s: s.update(policies=s["policies"][::-1]),
     "policies: the summary was written with other values than this package holds"),
    (lambda s: s.update(price_blind=s["price_blind"][1:]),
     "price_blind: the summary was written with other values than this package holds"),
    (lambda s: s.update(resamples=RESAMPLES + 1),
     "resamples: the summary was written with other values than this package holds"),
    (lambda s: s.pop("rows_sha256"), "rows_sha256: missing"),
    (lambda s: s.update(bars_sha256=None), "bars_sha256: expected a string"),
    (lambda s: s.pop("calibration"), "calibration: missing"),
    (lambda s: s.update(blocks={}), "blocks: expected a list"),
    (lambda s: s.pop("max_excess"), "max_excess: missing"),
    (lambda s: s.pop("sensitivity"), "sensitivity: missing"),
    (lambda s: s.update(sensitivity={}), "sensitivity: expected a list"),
    (lambda s: s.update(replay={"blocks": 1, "equal": True}),
     "replay: present, but confirm writes it only when the bars' test split is the pilot's evaluation split, dev, "
     "and theirs is test"),
])
def test_a_field_that_is_missing_wrong_or_not_this_package_s_is_refused_naming_file_and_field(
        confirmed, tmp_path, capsys, edit, problem):
    out = copy_of(confirmed[0], tmp_path / "run")
    path = edited(out, edit)
    assert refused(capsys, out, stage=STAGE) == f"excerptbench: error: {path}: {problem}"


def test_a_replay_without_its_replay_record_is_refused(pilot, tmp_path, capsys):
    setup = Setup(*pilot, tmp_path)
    assert main(setup.argv(setup.bars_file(bars_for(setup.data, setup.pilot, test_split="dev")))) == 0
    path = edited(setup.out, lambda s: s.pop("replay"))
    assert refused(capsys, setup.out, stage=STAGE) == (
        f"excerptbench: error: {path}: replay: missing, but confirm writes it whenever the bars' test split is the "
        "pilot's evaluation split, dev, as theirs is")


@pytest.mark.parametrize("extra", [["--seed", "0"], ["--limit", "5"]])
def test_seed_and_limit_are_refused(confirmed, tmp_path, capsys, extra):
    out = copy_of(confirmed[0], tmp_path / "run")
    assert refused(capsys, out, *extra, stage=STAGE) == (
        "excerptbench: error: sensitivity refuses --limit and --seed: the seed is the one the bars in "
        "confirm_summary.json fix, and a limit would make a partial run")


def test_the_stage_reads_neither_the_session_length_report_nor_the_token_scale_check(confirmed, swept, tmp_path):
    out = copy_of(confirmed[0], tmp_path / "run")
    edited(out, lambda s: [s.pop(k) for k in ("session_length", "token_scale")])
    result = sensitivity.run(out)
    assert {k: v for k, v in result.items() if k != "source"} == {k: v for k, v in swept[1].items() if k != "source"}


# ---------------------------------------------------------------- 6. the stages beside each other

def test_the_stages_that_read_a_confirm_run_give_in_any_order_what_each_gives_alone(confirmed, tmp_path):
    files = {"token-scale": (token_scale.SUMMARY, token_scale.REPORT), "share": (share.SUMMARY, share.REPORT),
             STAGE: OUTPUTS}
    alone = {}
    for stage, names in files.items():
        out = copy_of(confirmed[0], tmp_path / stage)
        assert main([stage, "--out", str(out)]) == 0
        alone.update({name: (out / name).read_bytes() for name in names})
    for n, order in enumerate(itertools.permutations(files)):
        out = copy_of(confirmed[0], tmp_path / f"order{n}")
        for stage in order:
            assert main([stage, "--out", str(out)]) == 0
        assert {name: (out / name).read_bytes() for name in alone} == alone, order


# ---------------------------------------------------------------- 7. added by the independent tester

@pytest.mark.parametrize("which, rule, whole_file", [(0, "hit", False), (1, "any", False), (2, "hit", True)])
def test_at_each_worst_setting_the_ten_policies_and_the_interval_equal_a_recomputation_on_the_ledger(
        lenient, which, rule, whole_file):
    """The main scenario (0) and each sensitivity scenario over all regimes, against the README's definitions
    worked out here: the scenario's outcomes and calibration, the ten policies' decisions priced on the ledger,
    the block's mean costs, the max excess and its interval from resampled means of the test documents."""
    out, result = lenient
    rows = list(read_jsonl(out / confirm.ROWS))
    readers = {"bm25-nodes@4": "bm25-nodes@4", "best passages": passage_by_hand(rows), "grep-2call": "grep-2call"}
    if which == 0:  # the main scenario's blocks are the run's, rounded as a summary file holds them
        records, blocks, near = result["main"]["max_excess"], loaded(out, confirm.SUMMARY)["blocks"], {"rel": 1e-5}
    else:
        sc = result["scenarios"][which - 1]
        assert (sc["rule"], sc["follow"] == predict.WHOLE_FILE) == (rule, whole_file)
        assert [c["reader"] for c in sc["calibration"]] == list(readers.values())
        records, blocks, near = sc["max_excess"], sc["blocks"], NEAR
    docs = [q["doc"] for q in scenario_questions(rows, "test", "bm25-nodes@4", rule, whole_file)]
    assert len(set(docs)) > 1 and {r["a"] for r in records} != {150}
    for i, r in enumerate(records):
        reader = readers[r["inner"]]
        cost = ten_policies_by_hand(scenario_questions(rows, "train", reader, rule, whole_file),
                                    scenario_questions(rows, "test", reader, rule, whole_file), r, whole_file)
        means = [avg(cost[k]) for k in predict.POLICIES]
        block = next(b for b in blocks if all(b[k] == r[k] for k in confirm.SETTING))
        assert block["cost"] == pytest.approx(means, **near), (which, r["policy"])
        best = min(avg(cost[k]) for k in predict.PRICE_BLIND)
        assert r["max_excess"] == pytest.approx(means[i] / best - 1, **NEAR), (which, r["policy"])
        if r["policy"] == predict.ORACLE:
            assert r["ci"] is None
        else:
            want = interval_by_hand(cost, r["policy"], docs, result["seed"])
            assert r["ci"] == pytest.approx(want, **NEAR), (which, r["policy"])
        assert r["single_doc"] is False


def test_the_count_above_a1_s_bar_follows_the_bar_of_the_run_s_bars_and_counts_only_settings_above_it(
        lenient, tmp_path):
    """With A1's bar set, in a copy of the run, to an excess that settings of the two profiles with the same
    prices share, each count is of the settings strictly above that bar, not of those at it nor of those above
    5%, and the report prints that bar."""
    out = copy_of(lenient[0], tmp_path / "run")
    rows = list(read_jsonl(out / confirm.ROWS))
    whole_file = lenient[1]["scenarios"][1]["blocks"]
    i = predict.POLICIES.index("always inner")
    twins = sorted(e for b, e in zip(whole_file, columns(whole_file)[i]) if b["profile"] == "sonnet-5.5")
    bar = twins[len(twins) // 2]
    assert columns(whole_file)[i].count(bar) >= 2 and abs(bar - 0.05) > 0.005
    edited(out, lambda s: s["bars"]["bars"]["A1"].update(max_excess_at_most=bar))
    result = sensitivity.run(out)
    _, blocks, _ = predict.run_scenario(rows, predict.MAIN, result["seed"], **SPLITS)
    for records, of in [(result["main"]["max_excess"], blocks)] + [(sc["max_excess"], sc["blocks"])
                                                                    for sc in result["scenarios"]]:
        assert [r["above_a1_bar"] for r in records] == [w["above_a1_bar"] for w in worst_of(of, bar)]
    counts = [r["above_a1_bar"] for r in result["scenarios"][1]["max_excess"]]
    assert counts != [w["above_a1_bar"] for w in worst_of(whole_file, 0.05)]
    assert counts != [sum(e >= bar for e in column) for column in columns(whole_file)]
    report = (out / sensitivity.REPORT).read_text(encoding="utf-8")
    printed = pct(bar, 2)
    assert printed != pct(0.05, 2) and pct(0.05, 2) not in report
    assert f"how many settings have an excess above {printed}, A1's bar, here only a reference line." in report
    for sc in result["scenarios"]:
        section = report.split(f"\n## Sensitivity: {sc['name']}\n", 1)[1]
        assert f"| Settings above {printed} |" in section and f"are above {printed}, the reference line." in section


def test_with_one_test_document_every_interval_is_flagged_as_drawn_from_one_document_and_printed_so(tmp_path):
    rows = [dict(r, tokens=sum(r["call_tokens"])) for r in rich_rows(7, cal_docs=40, test_docs=1)]
    out = tmp_path / "run"
    run_of_rows(rows, out, 3, 1.15)
    sensitivity.run(out)
    s = loaded(out, sensitivity.SUMMARY)
    report = (out / sensitivity.REPORT).read_text(encoding="utf-8")
    assert [r["single_doc"] for r in s["main"]["max_excess"]] == [True] * len(predict.POLICIES)
    for sc in s["scenarios"]:
        assert [r["single_doc"] for r in sc["max_excess"]] == [True] * len(predict.POLICIES)
        cells = [row[3] for row in table_rows(report, f"## Sensitivity: {sc['name']}", 1)]
        assert cells == [ci(*r["ci"], single=True) if r["ci"] else "n/a" for r in sc["max_excess"]]
        assert sum(c.endswith(" (one document)") for c in cells) == len(predict.POLICIES) - 1


@pytest.mark.parametrize("first, second", [
    (("blocks", 7, "cost", 2), ("max_excess", 8, "max_excess")),
    (("max_excess", 2, "ci", 0), ("sensitivity", 0, "ledger_questions")),
])
def test_with_two_values_changed_the_refusal_names_the_one_an_earlier_check_compares(confirmed, tmp_path, capsys,
                                                                                    first, second):
    """The checks run in the order of the module docstring: the blocks, then each policy's max excess with its
    interval, then the sensitivity records."""
    out = copy_of(confirmed[0], tmp_path / "run")

    def edit(content: dict) -> None:
        for at in (first, second):
            parent = content
            for k in at[:-1]:
                parent = parent[k]
            parent[at[-1]] = changed(parent[at[-1]])

    edited(out, edit)
    name = " / ".join(str(k) for k in first)
    err = refused(capsys, out, stage=STAGE)
    assert err.startswith(f"excerptbench: error: {first[0]}: the value recomputed from {confirm.ROWS} differs") and (
        f"(1 of {leaves(loaded(out, confirm.SUMMARY)[first[0]])} values): {name}: published" in err)


def test_the_command_line_lists_the_stage_after_token_scale(capsys):
    with pytest.raises(SystemExit) as done:
        main(["--help"])
    assert done.value.code == 0
    assert ",share,token-scale,sensitivity,reread,annotators}" in capsys.readouterr().out
