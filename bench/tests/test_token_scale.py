"""The token-scale stage on a synthetic confirmatory run: its outputs, manifest entry and determinism, a scale
of 1, an independent recomputation at the scale, what the scale moves and what it must not, the report, the
refusals, and the share stage beside the stage's files."""
from __future__ import annotations

import builtins
import copy
import io
import json
import math
import os
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from typing import Callable, Dict, List

import pytest

from ogbench import confirm, costs, predict, share, token_scale
from ogbench.__main__ import _code_state, main
from ogbench.files import read_jsonl, write_json, write_jsonl
from ogbench.report import NAMES_OF, ci, num, pct
# confirmed, pilot and few_resamples are fixtures: pytest finds them by name in this module.
from test_confirm import (HYPOTHESES, NEAR, RESAMPLES, SPLITS, Setup, assert_near, avg, bars_for, confirmed, digest,
                          few_resamples, leaves, ledger_report, pilot, refusal, rich_rows, table_rows)
from test_hygiene import BENCH, FORBIDDEN
from test_session_length import recomputed_report

OUTPUTS = (token_scale.SUMMARY, token_scale.REPORT)
# The note of a refused comparison, written out here rather than taken from the module.
NOTE = ("The values are compared after rounding to six significant digits, and if confirm ran under a Python on "
        "the other side of 3.12 a last digit can differ: run this stage with the Python that ran confirm, which "
        "manifest.json records")
SHARE_SECTIONS = ("Read share", "Largest excess per policy", "Reference setting",
                  "Session length unknown on both yardsticks", "Mixed workload on both yardsticks")


def copy_of(run: Path, out: Path) -> Path:
    """A copy of the directory `run` at `out`, so that no test writes into a module fixture's directory."""
    shutil.copytree(run, out)
    return out


@pytest.fixture(scope="module")
def scaled(confirmed, tmp_path_factory):
    """A copy of the confirmed run's directory with the stage's outputs, and the results the stage returned,
    unrounded."""
    out = copy_of(confirmed[0], tmp_path_factory.mktemp("scaled") / "run")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(predict, "RESAMPLES", RESAMPLES)
        return out, token_scale.run(out)


def opened(monkeypatch) -> List[str]:
    """Record the absolute path of every file opened through builtins, io and os."""
    seen: List[str] = []

    def spy(real):
        def call(path, *args, **kwargs):
            if isinstance(path, (str, os.PathLike)):
                seen.append(os.path.abspath(os.fspath(path)))
            return real(path, *args, **kwargs)
        return call

    for module, name in ((builtins, "open"), (io, "open"), (os, "open")):
        monkeypatch.setattr(module, name, spy(getattr(module, name)))
    return seen


# ---------------------------------------------------------------- 1. a run, its entry and its determinism

def test_a_run_adds_its_two_files_and_its_entry_and_repeats_byte_for_byte(confirmed, tmp_path):
    out = copy_of(confirmed[0], tmp_path / "run")
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    assert main(["token-scale", "--out", str(out)]) == 0
    assert sorted(p.name for p in out.iterdir()) == sorted([*before, *OUTPUTS])
    assert {name: (out / name).read_bytes() for name in before if name != "manifest.json"} == {
        name: content for name, content in before.items() if name != "manifest.json"}
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    entry = manifest["stages"].pop("token-scale")
    assert manifest["stages"] == json.loads(before["manifest.json"])["stages"]  # confirm's entry as it was
    assert entry["args"] == {} and set(entry["code"]) == {"commit", "clean"}
    assert entry["code"]["commit"] == _code_state(Path(token_scale.__file__).resolve().parent)["commit"]
    assert manifest["outputs"] == {p.name: digest(p) for p in out.iterdir() if p.name != "manifest.json"}

    first = {name: (out / name).read_bytes() for name in OUTPUTS}
    assert main(["token-scale", "--out", str(out)]) == 0
    assert {name: (out / name).read_bytes() for name in OUTPUTS} == first
    code = ("import sys\nfrom pathlib import Path\nfrom ogbench import predict, token_scale\n"
            f"predict.RESAMPLES = {RESAMPLES}\ntoken_scale.run(Path(sys.argv[1]))\n")
    for seed in (1, 2):
        again = copy_of(confirmed[0], tmp_path / f"hash{seed}")
        subprocess.run([sys.executable, "-c", code, str(again)], env=dict(os.environ, PYTHONHASHSEED=str(seed)),
                       cwd=BENCH, capture_output=True, text=True, check=True)
        assert {name: (again / name).read_bytes() for name in OUTPUTS} == first


def test_the_summary_holds_the_run_s_fields_its_source_and_how_many_values_each_check_compared(confirmed, scaled):
    out = scaled[0]
    s = json.loads((out / confirm.SUMMARY).read_text(encoding="utf-8"))
    got = json.loads((out / token_scale.SUMMARY).read_text(encoding="utf-8"))
    results = ("settings", "read_share", "read_share_by_C", "largest_excess", "reference", "session_length",
               "workload")
    assert set(got) == {"scale", "seed", "resamples", "policies", "price_blind", "bars", "bars_sha256", "source",
                        "checks", "calibration", "blocks", "session_length"} | {"share_" + k for k in results}
    for key in ("seed", "resamples", "policies", "price_blind", "bars", "bars_sha256"):
        assert got[key] == s[key], key
    assert got["scale"] == s["token_scale"]["scale"] == confirmed[1]["token_scale"] == 1.15
    assert got["source"] == {"file": confirm.SUMMARY, "sha256": digest(out / confirm.SUMMARY),
                             "rows": confirm.ROWS, "rows_sha256": digest(out / confirm.ROWS), "test_split": "test",
                             "replay": False}
    # Every value of the three main results, and every value of the token-scale record.
    assert got["checks"] == {
        "main": {"values": sum(leaves(s[k]) for k in ("calibration", "blocks", "session_length")), "equal": True},
        "token_scale": {"values": leaves(s["token_scale"]), "equal": True}}
    assert [{k: b[k] for k in ("dataset",) + confirm.SETTING} for b in got["blocks"]] == [
        {k: b[k] for k in ("dataset",) + confirm.SETTING} for b in s["blocks"]]
    assert all(set(b) == {"dataset", "cost"} | set(confirm.SETTING) for b in got["blocks"])


def test_the_stage_opens_only_the_run_s_summary_and_rows_and_its_own_outputs(confirmed, tmp_path, monkeypatch):
    out = copy_of(confirmed[0], tmp_path / "run")
    seen = opened(monkeypatch)
    token_scale.run(out)
    assert set(seen) == {str(out / name) for name in (confirm.SUMMARY, confirm.ROWS) + OUTPUTS}


# ---------------------------------------------------------------- 2. a scale of 1

def lowered(text: str) -> str:
    """`text` with every heading one level lower."""
    return "\n".join("#" + line if line.startswith("#") else line for line in text.split("\n"))


def test_a_scale_of_one_reproduces_the_run_s_report_blocks_and_share(pilot, tmp_path):
    setup = Setup(*pilot, tmp_path)
    assert main(setup.argv(setup.bars_file(bars_for(setup.data, setup.pilot, token_scale=1)))) == 0
    for stage in ("share", "token-scale"):
        assert main([stage, "--out", str(setup.out)]) == 0
    s, shared, got = (json.loads((setup.out / name).read_text(encoding="utf-8"))
                      for name in (confirm.SUMMARY, share.SUMMARY, token_scale.SUMMARY))
    assert got["scale"] == 1
    assert got["session_length"] == s["session_length"] and got["calibration"] == s["calibration"]
    assert got["blocks"] == [{k: b[k] for k in ("dataset",) + confirm.SETTING + ("cost",)} for b in s["blocks"]]
    results = set(shared) - {"source", "policies", "price_blind"}
    assert {k for k in got if k.startswith("share_")} == {"share_" + k for k in results}
    for key in results:
        assert got["share_" + key] == shared[key], key

    # The two parts are the section of confirm.md and the tables of share.md, one heading level lower.
    report = (setup.out / token_scale.REPORT).read_text(encoding="utf-8")
    confirm_md = (setup.out / confirm.REPORT).read_text(encoding="utf-8")
    share_md = (setup.out / share.REPORT).read_text(encoding="utf-8")
    section = "## Session length unknown\n" + confirm_md.split("\n## Session length unknown\n", 1)[1]
    assert "\n## " not in section[3:]  # the last section of confirm.md
    assert "\n" + lowered(section) in report
    assert "\n" + lowered("## Read share\n" + share_md.split("\n## Read share\n", 1)[1]) in report


# ---------------------------------------------------------------- 3. an independent recomputation at the scale

def times_the_scale(n: int) -> int:
    """n times 1.15, the confirmed run's token scale, rounded half up: (23 n + 10) // 20, in integers."""
    return (23 * n + 10) // 20


def scaled_here(rows: List[dict]) -> List[dict]:
    return [dict(r, file_tokens=times_the_scale(r["file_tokens"]), tokens=times_the_scale(r["tokens"]),
                 covered=None if r["covered"] is None else times_the_scale(r["covered"]),
                 call_tokens=[times_the_scale(x) for x in r["call_tokens"]]) for r in rows]


def as_dev(rows: List[dict]) -> List[dict]:
    """The rows with the test split named dev, the evaluation split recomputed_report reads."""
    return [dict(r, split="dev") if r["split"] == "test" else r for r in rows]


def test_the_report_and_blocks_at_the_scale_equal_a_recomputation_from_rows_scaled_here(confirmed, scaled):
    out, result = scaled
    bars = confirmed[1]
    assert bars["token_scale"] == 1.15
    rows = list(read_jsonl(out / confirm.ROWS))
    hand = scaled_here(rows)
    # Sizes of 10 modulo 20 times 1.15 end in exactly .5, which half up takes up and floats can take down.
    sizes = [n for r in rows for n in [r["file_tokens"], r["tokens"], r["covered"] or 0] + r["call_tokens"]]
    assert any(n % 20 == 10 for n in sizes)

    # The report without its intervals and every policy's cost in every block, from the ledger alone.
    want, settings = recomputed_report(as_dev(hand), "qasper")
    got = dict(result["session_length"])
    for key in ("max_excess", "workload_variants"):
        got[key] = [{k: v for k, v in r.items() if k not in ("ci", "single_doc")} for r in got[key]]
    assert assert_near(got, want) > 7000
    assert assert_near(result["blocks"], [dict(w, dataset="qasper", cost=[m[k] for k in predict.POLICIES])
                                          for w, m in settings]) == len(settings) * (6 + len(predict.POLICIES))
    # The intervals too, drawn with the bars' seed and the resamples of the run.
    full, _ = ledger_report(hand, bars["bars"]["A1"]["max_excess_at_most"], RESAMPLES, bars["seed"])
    assert assert_near(result["session_length"], full) > 7000

    # The calibration comes from the scaled calibration rows: the passage reader is chosen on them, and
    # calibrated on the unscaled ones the same policies cost otherwise.
    def at_reference(r: dict) -> float:
        """The inner cost of a question at the reference setting, at which the passage reader is chosen."""
        reads = r["call_tokens"] + ([] if r["hit"] else [r["file_tokens"] - r["covered"]])
        return costs.read_cost(reads, costs.Regime(50000, 10, 150), costs.PROFILES["sonnet-5.5"])

    record = next(c for c in result["calibration"] if c["inner"] == "best passages")
    assert record["passage_candidates"] == {
        k: pytest.approx(avg([at_reference(r) for r in hand
                              if (r["split"], r["reader"], r["variant"]) == ("train", k, "question")]), **NEAR)
        for k in predict.PASSAGE_READERS}
    unscaled_calibration, _ = recomputed_report(
        as_dev([r for r in rows if r["split"] == "train"] + [r for r in hand if r["split"] == "test"]), "qasper")
    assert any(x != pytest.approx(y, **NEAR) for a, b in zip(unscaled_calibration["costs"], want["costs"])
               for x, y in zip(a["cost"], b["cost"]))


# ---------------------------------------------------------------- 4. what the scale moves

def test_the_scale_moves_every_best_fixed_cost_but_no_shared_part(confirmed, scaled, tmp_path):
    out = copy_of(confirmed[0], tmp_path / "run")
    assert main(["share", "--out", str(out)]) == 0
    unscaled = json.loads((out / share.SUMMARY).read_text(encoding="utf-8"))["settings"]
    at_scale = json.loads((scaled[0] / token_scale.SUMMARY).read_text(encoding="utf-8"))["share_settings"]
    setting = ("dataset",) + confirm.SETTING
    assert [{k: r[k] for k in setting} for r in at_scale] == [{k: r[k] for k in setting} for r in unscaled]
    assert [r["shared"] for r in at_scale] == [r["shared"] for r in unscaled]  # it depends on no size
    assert all(r["best_fixed_cost"] != u["best_fixed_cost"] for r, u in zip(at_scale, unscaled))
    # Three values, each rounded to six significant digits.
    for r in at_scale:
        assert r["on_session"] == [pytest.approx(x * r["read_share"], rel=2e-5, abs=1e-12) for x in r["on_read"]]


# ---------------------------------------------------------------- 5. the report

def where(r: dict, inner: str = "") -> str:
    return f"{inner or r['inner']}, {r['profile']}, C = {num(r['C'])}, T = {r['T']}, a = {r['a']}"


def label(t: object) -> str:
    return "none" if t is None else "told" if t == "told" else f"assumes {t}"


def share_rows(report: str, section: str, which: int = 0) -> List[List[str]]:
    """The body rows of a table of a section of the share part, under its dataset's heading."""
    return table_rows(report.split(f"\n### {section}\n", 1)[1], f"#### {NAMES_OF['qasper']}", which)


def assert_the_session_length_tables_print_the_summary(report: str, s: dict) -> None:
    sl = s["session_length"]
    variants = ["told"] + sl["assumed"]
    assert table_rows(report, "### Session length unknown") == [
        [r["policy"], label(r["assumed"]), pct(r["max_excess"]), where(r), ci(*r["ci"], single=r["single_doc"]),
         pct(r["mean_excess"]), num(r["above_a1_bar"])] for r in sl["max_excess"]]
    by = {(r["inner"], r["policy"], r["assumed"]): r["max_excess"] for r in sl["max_excess_by_inner"]}
    rows = []
    for inner in predict.INNER:
        low, name = min(((by[(inner, k, None)], k) for k in s["price_blind"]), key=lambda x: x[0])
        rows += [[inner, p] + [pct(by[(inner, p, t)]) for t in variants] + [f"{name} ({pct(low)})"]
                 for p in sl["policies"]]
    assert table_rows(report, "#### Max excess by inner reader") == rows
    rows = []
    for r in sl["workload_fixed"]:
        best = r["fixed_cost"][s["price_blind"].index(r["best_fixed"])]
        rows.append([r["inner"], r["profile"], r["best_fixed"]] + [pct(c / best - 1) for c in r["fixed_cost"]]
                    + [pct(r["per_regime_cost"] / best - 1)])
    assert table_rows(report, "#### Mixed workload") == rows
    cells: Dict[tuple, dict] = {}
    for r in sl["workload_variants"]:
        cells.setdefault((r["inner"], r["profile"], r["policy"]), {})[r["assumed"]] = (
            f"{pct(r['excess'])} {ci(*r['ci'], single=r['single_doc'])}")
    assert table_rows(report, "#### Mixed workload", 1) == [list(k) + [v[t] for t in variants]
                                                             for k, v in cells.items()]


def assert_the_share_tables_print_the_summary(report: str, s: dict) -> None:
    def largest(r: dict) -> List[str]:
        return [pct(r["on_read"]["excess"]), where(r["on_read"], r["inner"]),
                pct(r["on_session"]["excess"]), where(r["on_session"], r["inner"])]

    whole = s["share_read_share"][0]
    assert share_rows(report, "Read share") == [
        [name, num(r["settings"]), pct(r["min"]), pct(r["median"]), pct(r["max"])]
        for name, r in [("all", whole)] + [(f"C = {num(r['C'])}", r) for r in s["share_read_share_by_C"]]]
    assert f"The largest read share is at {where(whole)}." in report
    assert share_rows(report, "Largest excess per policy") == [
        [r["inner"], r["policy"]] + largest(r) for r in s["share_largest_excess"]]
    assert share_rows(report, "Reference setting") == [
        [where(r), num(r["shared"]), num(r["best_fixed_cost"]), r["best_fixed"], pct(r["read_share"])]
        for r in s["share_reference"]]
    assert share_rows(report, "Reference setting", 1) == [
        [r["inner"], policy, num(r["cost"][i]), pct(r["on_read"][i]), pct(r["on_session"][i])]
        for r in s["share_reference"] for i, policy in enumerate(s["policies"])]
    assert share_rows(report, "Session length unknown on both yardsticks") == [
        [r["inner"], r["policy"], label(r["assumed"])] + largest(r) for r in s["share_session_length"]]
    first: Dict[tuple, dict] = {}
    for r in s["share_workload"]:
        first.setdefault((r["inner"], r["profile"]), r)
    assert share_rows(report, "Mixed workload on both yardsticks") == [
        [r["inner"], r["profile"], num(r["shared"]), r["best_fixed"], num(r["best_fixed_cost"]),
         pct(r["read_share"], 2)] for r in first.values()]
    assert share_rows(report, "Mixed workload on both yardsticks", 1) == [
        [r["inner"], r["profile"], r["policy"], label(r["assumed"]), pct(r["on_read"], 2), pct(r["on_session"], 2)]
        for r in s["share_workload"]]


def assert_clean_text(report: str) -> None:
    assert "PASS" not in report and "FAIL" not in report
    assert chr(0x2013) not in report and chr(0x2014) not in report
    assert not any(p.search(report) for p in FORBIDDEN)


def test_the_report_has_its_two_parts_prints_the_summary_and_names_what_it_read(scaled):
    out = scaled[0]
    s = json.loads((out / token_scale.SUMMARY).read_text(encoding="utf-8"))
    report = (out / token_scale.REPORT).read_text(encoding="utf-8")
    assert [line for line in report.splitlines() if line.startswith("#")] == [
        "# ogbench session length and share of the session at the token scale",
        "## Session length at the token scale", "### Session length unknown", "#### Max excess by inner reader",
        "#### Mixed workload", "## Share of the session at the token scale"] + [
        h for section in SHARE_SECTIONS for h in (f"### {section}", f"#### {NAMES_OF['qasper']}")]
    assert_the_session_length_tables_print_the_summary(report, s)
    assert_the_share_tables_print_the_summary(report, s)

    head = report.split("\n## ", 1)[0]
    for words in (f"This report reads {confirm.SUMMARY} (SHA-256 {digest(out / confirm.SUMMARY)}).",
                  f"That file holds the preregistered confirmatory run, with the bars file of SHA-256 "
                  f"{s['bars_sha256']}, on its test split, test.",
                  f"{confirm.ROWS} (SHA-256 {digest(out / confirm.ROWS)})",
                  f"multiplied by {s['scale']}, the token scale of the bars file, and rounded half up",
                  "recomputed from the scaled calibration rows",
                  f"{num(s['checks']['main']['values'])} values compared",
                  f"{num(s['checks']['token_scale']['values'])} values compared",
                  "The confirmatory stage computes its token-scale check for the main results only",
                  "added to ogbench after the preregistered confirmatory run had been made",
                  "analyses added afterwards", "Nothing here has a bar, and nothing here judges a hypothesis.",
                  "The data is not read again, and no model read or answered anything.", "not metered bills",
                  "Before computing the two reports, the stage checked that the rows and this code reproduce"):
        assert words in head
    assert "Before computing anything at the scale" not in report
    assert "neither is a share of a bill, and a session has many reads" in report
    assert token_scale.render(s) == report  # rendered from the summary file alone
    assert_clean_text(report)

    # Every number of the opening is read from the summary.
    text = token_scale.render(dict(s, scale=1.3, checks={"main": {"values": 12345, "equal": True},
                                                         "token_scale": {"values": 678, "equal": True}}))
    assert "multiplied by 1.3, the token scale" in text
    assert "12,345 values compared" in text and "678 values compared" in text


def test_on_a_replay_the_report_says_that_its_source_is_a_replay(pilot, tmp_path):
    setup = Setup(*pilot, tmp_path)
    assert main(setup.argv(setup.bars_file(bars_for(setup.data, setup.pilot, test_split="dev")))) == 0
    assert main(["token-scale", "--out", str(setup.out)]) == 0
    s = json.loads((setup.out / token_scale.SUMMARY).read_text(encoding="utf-8"))
    assert s["source"]["replay"] is True and s["source"]["test_split"] == "dev"
    report = (setup.out / token_scale.REPORT).read_text(encoding="utf-8")
    assert "That file holds a replay of the confirmatory stage" in report and "on the dev split" in report
    assert "has been seen. It is not a confirmatory result." in report
    assert "That file holds the preregistered confirmatory run" not in report
    assert_clean_text(report)


# ---------------------------------------------------------------- 6. refusals

def refused(capsys, out: Path, *extra: str) -> str:
    """The one-line error of a refused run in `out`, which must leave every file there as it was."""
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    err = refusal(capsys, ["token-scale", "--out", str(out), *extra])
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before
    return err


def edited(out: Path, edit: Callable[[dict], object]) -> Path:
    """Apply `edit` to the summary of `out`; return the summary's path."""
    path = out / confirm.SUMMARY
    s = json.loads(path.read_text(encoding="utf-8"))
    edit(s)
    path.write_text(json.dumps(s), encoding="utf-8")
    return path


def test_a_summary_that_is_missing_malformed_or_not_an_object_is_refused(confirmed, tmp_path, capsys):
    out = copy_of(confirmed[0], tmp_path / "run")
    path = out / confirm.SUMMARY
    path.write_text("[]", encoding="utf-8")
    assert refused(capsys, out) == f"ogbench: error: {path}: expected a JSON object"
    path.write_text("{", encoding="utf-8")
    assert refused(capsys, out).startswith(f"ogbench: error: {path}: not valid JSON (")
    path.unlink()
    assert refused(capsys, out) == f"ogbench: error: {path}: not found"


def test_rows_that_are_missing_or_not_those_of_the_summary_are_refused(confirmed, tmp_path, capsys):
    out = copy_of(confirmed[0], tmp_path / "run")
    lines = out / confirm.ROWS
    raw = lines.read_bytes()
    at = raw.index(b'"file_tokens": ') + len(b'"file_tokens": ')
    lines.write_bytes(raw[:at] + bytes([raw[at] ^ 1]) + raw[at + 1:])  # one digit, another digit
    assert refused(capsys, out) == (
        f"ogbench: error: {out}: {confirm.SUMMARY} was not computed from the {confirm.ROWS} beside it; the stage "
        "needs the rows file its run wrote")
    lines.unlink()
    err = refused(capsys, out)
    assert err == f"ogbench: error: {lines}: not found" and "retrieval" not in err


@pytest.mark.parametrize("line, problem", [("not JSON", "not valid JSON ("), ("{}", "missing doc_id, dataset, split")])
def test_malformed_rows_are_refused_naming_the_line(confirmed, tmp_path, capsys, line, problem):
    out = copy_of(confirmed[0], tmp_path / "run")
    lines = out / confirm.ROWS
    lines.write_text(line + "\n", encoding="utf-8")
    edited(out, lambda s: s.update(rows_sha256=digest(lines)))  # so that only the rows themselves are wrong
    assert refused(capsys, out).startswith(f"ogbench: error: {lines}: line 1: {problem}")


@pytest.mark.parametrize("key, at", [
    ("calibration", (1, "miss_rate")),
    ("blocks", (7, "cost", 2)),
    ("session_length", ("costs", 3, "cost", 1)),
    ("token_scale", ("max_excess", 8, "max_excess")),
    ("token_scale", ("regret", 0, "excess_max", 1)),
    ("token_scale", ("quantities", 0, "observed", "max_excess")),
    ("token_scale", ("scale",)),
])
def test_a_value_that_differs_from_its_recomputation_is_refused_naming_it(confirmed, tmp_path, capsys, key, at):
    out = copy_of(confirmed[0], tmp_path / "run")
    s = json.loads((out / confirm.SUMMARY).read_text(encoding="utf-8"))
    values = leaves(s[key])
    found: Dict[str, object] = {}

    def edit(content: dict) -> None:
        parent = content[key]
        for k in at[:-1]:
            parent = parent[k]
        found["old"], found["new"] = parent[at[-1]], parent[at[-1]] + 1
        parent[at[-1]] = found["new"]

    path = edited(out, edit)
    name = " / ".join(str(k) for k in (key,) + at)
    assert refused(capsys, out) == (
        f"ogbench: error: {key}: the value recomputed from {confirm.ROWS} differs from {path} (1 of {values} "
        f"values): {name}: published {found['new']!r}, recomputed {found['old']!r}. {NOTE}")


def test_a_difference_in_the_main_results_stops_the_run_before_anything_is_scaled(confirmed, tmp_path, capsys,
                                                                                   monkeypatch):
    out = copy_of(confirmed[0], tmp_path / "run")

    def edit(s: dict) -> None:
        s["blocks"][0]["cost"][0] += 1
        s["token_scale"]["max_excess"][0]["max_excess"] += 1

    edited(out, edit)
    calls: List[tuple] = []
    monkeypatch.setattr(confirm, "scale_rows", lambda *args: calls.append(args))
    assert refused(capsys, out).startswith(f"ogbench: error: blocks: the value recomputed from {confirm.ROWS} "
                                           "differs from ")
    assert calls == []


@pytest.mark.parametrize("edit, problem", [
    (lambda s: s.pop("bars"), "bars: missing"),
    (lambda s: s["bars"].update(version=2), "bars: version: must be 1"),
    (lambda s: s["bars"].update(token_scale=3), "bars: token_scale: must be at most 2"),
    (lambda s: s.update(policies=s["policies"][::-1]),
     "policies: the summary was written with other values than this package holds"),
    (lambda s: s.update(price_blind=s["price_blind"][1:]),
     "price_blind: the summary was written with other values than this package holds"),
    (lambda s: s.update(resamples=RESAMPLES + 1),
     "resamples: the summary was written with other values than this package holds"),
    (lambda s: s.pop("resamples"), "resamples: missing"),
    (lambda s: s.pop("rows_sha256"), "rows_sha256: missing"),
    (lambda s: s.update(bars_sha256=None), "bars_sha256: expected a string"),
    (lambda s: s.update(blocks={}), "blocks: expected a list"),
    (lambda s: s.pop("calibration"), "calibration: missing"),
    (lambda s: s.update(session_length=[]), "session_length: expected an object"),
    (lambda s: s.pop("token_scale"), "token_scale: missing"),
])
def test_a_field_that_is_missing_wrong_or_not_this_package_s_is_refused_naming_file_and_field(
        confirmed, tmp_path, capsys, edit, problem):
    out = copy_of(confirmed[0], tmp_path / "run")
    path = edited(out, edit)
    assert refused(capsys, out) == f"ogbench: error: {path}: {problem}"


@pytest.mark.parametrize("extra", [["--seed", "0"], ["--limit", "5"]])
def test_seed_and_limit_are_refused(confirmed, tmp_path, capsys, extra):
    out = copy_of(confirmed[0], tmp_path / "run")
    assert refused(capsys, out, *extra) == (
        "ogbench: error: token-scale refuses --limit and --seed: the seed is the one the bars in "
        "confirm_summary.json fix, and a limit would make a partial run")


# ---------------------------------------------------------------- 7. share beside the stage's files

def test_share_beside_the_stage_s_files_gives_what_it_gave_before_them(confirmed, scaled, tmp_path):
    plain = copy_of(confirmed[0], tmp_path / "plain")
    beside = copy_of(scaled[0], tmp_path / "beside")
    assert (beside / token_scale.SUMMARY).is_file()
    for out in (plain, beside):
        assert main(["share", "--out", str(out)]) == 0
    for name in (share.SUMMARY, share.REPORT):
        assert (beside / name).read_bytes() == (plain / name).read_bytes()


# ---------------------------------------------------------------- added by the independent tester

def test_the_summary_s_fields_are_checked_before_the_rows_and_its_bars_before_its_other_fields(
        confirmed, tmp_path, capsys):
    out = copy_of(confirmed[0], tmp_path / "run")
    path = edited(out, lambda s: s.update(resamples=RESAMPLES + 1))
    (out / confirm.ROWS).unlink()
    assert refused(capsys, out) == (
        f"ogbench: error: {path}: resamples: the summary was written with other values than this package holds")
    edited(out, lambda s: s["bars"].update(seed=-1))
    assert refused(capsys, out) == f"ogbench: error: {path}: bars: seed: expected an integer of at least 0"


@pytest.mark.parametrize("edit, problem", [
    (lambda b: b.pop("tuned_theta"), "blocks / 0 / tuned_theta: missing from {path}"),
    (lambda b: b.update(extra=1), "blocks / 0 / extra: in {path}, not recomputed"),
])
def test_a_value_missing_from_the_summary_or_not_recomputed_is_refused_naming_the_summary(
        confirmed, tmp_path, capsys, edit, problem):
    out = copy_of(confirmed[0], tmp_path / "run")
    values = leaves(json.loads((out / confirm.SUMMARY).read_text(encoding="utf-8"))["blocks"])
    path = edited(out, lambda s: edit(s["blocks"][0]))
    err = refused(capsys, out)
    assert err == (f"ogbench: error: blocks: the value recomputed from {confirm.ROWS} differs from {path} (1 of "
                   f"{values} values): {problem.format(path=path)}. {NOTE}")
    assert "pilot" not in err


# Cache-read price of each profile, as the README's cost model gives it; a write costs 1.25 and an output 5.
READ_PRICE = {"haiku-5.5": Fraction(1, 10), "sonnet-5.5": Fraction(1, 20), "opus-5.5": Fraction(1, 20),
              "fable-5.2": Fraction(1, 40)}


def empty_read_by_hand(profile: str, c: int, t: int, a: int) -> float:
    """The README's ledger, in fractions, of the session with an empty read: the user message (50 tokens) with
    a tool call of a tokens out, the empty result with the answer (200) out, then t later calls that each add
    100 and output 100. A call reads the previous prompt from the cache, writes what is new (the previous
    output and its own text) and pays for its output; haiku-5.5 pays five times over 100,000 prompt tokens."""
    prompt, carried, total = Fraction(c), 0, Fraction(0)
    for append, out in [(50, a), (0, 200)] + [(100, 100)] * t:
        new = carried + append
        factor = 5 if profile == "haiku-5.5" and prompt + new > 100000 else 1
        total += (READ_PRICE[profile] * prompt + Fraction(5, 4) * new + 5 * out) * factor
        prompt, carried = prompt + new, out
    return float(total)


def first_largest(rows: List[dict], values: List[float]) -> dict:
    n = values.index(max(values))
    return {"excess": values[n], **{k: rows[n][k] for k in ("profile", "C", "T", "a")}}


def median_by_hand(values: List[float]) -> float:
    xs, n = sorted(values), len(values)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def share_by_hand(blocks: List[dict], report: dict, policies: List[str], blind: List[str]) -> Dict[str, list]:
    """The seven share lists of one dataset's blocks and session-length report, from the README's definitions."""
    settings = []
    for b in blocks:
        shared = empty_read_by_hand(b["profile"], b["C"], b["T"], b["a"])
        best = min(b["cost"][policies.index(k)] for k in blind)
        settings.append({**{k: b[k] for k in ("dataset",) + confirm.SETTING}, "shared": shared,
                         "best_fixed_cost": best, "read_share": best / (shared + best),
                         "on_read": [x / best - 1 for x in b["cost"]],
                         "on_session": [(x - best) / (shared + best) for x in b["cost"]]})

    def spread(rows: List[dict]) -> dict:
        v = [r["read_share"] for r in rows]
        return {"settings": len(v), "min": min(v), "median": median_by_hand(v), "max": max(v)}

    shares = [r["read_share"] for r in settings]
    top = settings[shares.index(max(shares))]
    out: Dict[str, list] = {
        "settings": settings,
        "read_share": [{"dataset": "qasper", **spread(settings), **{k: top[k] for k in confirm.SETTING}}],
        "read_share_by_C": [{"dataset": "qasper", "C": c, **spread([r for r in settings if r["C"] == c])}
                            for c in dict.fromkeys(r["C"] for r in settings)],
        "largest_excess": [], "reference": [], "session_length": [], "workload": []}
    assumed = report["assumed"]
    variants = [(p, t) for p in report["policies"] for t in ["told"] + assumed]
    assumed_cost = {tuple(c[k] for k in confirm.SETTING) + (c["policy"],): c["cost"] for c in report["costs"]}
    for inner in dict.fromkeys(r["inner"] for r in settings):
        idx = [i for i, r in enumerate(settings) if r["inner"] == inner]
        rows = [settings[i] for i in idx]
        largest = [{"dataset": "qasper", "inner": inner, "policy": p,
                    "on_read": first_largest(rows, [r["on_read"][j] for r in rows]),
                    "on_session": first_largest(rows, [r["on_session"][j] for r in rows])}
                   for j, p in enumerate(policies)]
        out["largest_excess"] += largest
        for i in idx:
            r, b = settings[i], blocks[i]
            if (r["profile"], r["C"], r["T"], r["a"]) == ("sonnet-5.5", 50000, 10, 150):
                name = next(k for k in blind if b["cost"][policies.index(k)] == r["best_fixed_cost"])
                out["reference"].append(dict(r, best_fixed=name, cost=b["cost"]))
        for p, t in variants:
            xs = [blocks[i]["cost"][policies.index(p)] if t == "told" else
                  assumed_cost[tuple(blocks[i][k] for k in confirm.SETTING) + (p,)][assumed.index(t)] for i in idx]
            best = [r["best_fixed_cost"] for r in rows]
            out["session_length"].append({
                "dataset": "qasper", "inner": inner, "policy": p, "assumed": t,
                "on_read": first_largest(rows, [x / m - 1 for x, m in zip(xs, best)]),
                "on_session": first_largest(rows, [(x - m) / (r["shared"] + m) for x, m, r in zip(xs, best, rows)])})
        out["session_length"] += [dict(r, assumed=None) for r in largest if r["policy"] in blind]
    fixed = {(r["inner"], r["profile"]): r for r in report["workload_fixed"]}
    varied = {(r["inner"], r["profile"], r["policy"], r["assumed"]): r["cost"] for r in report["workload_variants"]}
    for inner, profile in dict.fromkeys((r["inner"], r["profile"]) for r in settings):
        shared = math.fsum(r["shared"] for r in settings if (r["inner"], r["profile"]) == (inner, profile))
        f = fixed[(inner, profile)]
        best = f["fixed_cost"][blind.index(f["best_fixed"])]
        items = [(k, None, x) for k, x in zip(blind, f["fixed_cost"])] + [("per-regime pick", None,
                                                                         f["per_regime_cost"])]
        items += [(p, t, varied[(inner, profile, p, t)]) for p, t in variants]
        out["workload"] += [{"dataset": "qasper", "inner": inner, "profile": profile, "shared": shared,
                             "best_fixed": f["best_fixed"], "best_fixed_cost": best,
                             "read_share": best / (shared + best), "policy": p, "assumed": t, "cost": x,
                             "on_read": x / best - 1, "on_session": (x - best) / (shared + best)}
                            for p, t, x in items]
    return out


def three_halves(n: int) -> int:
    """n times 1.5 rounded half up, in integers: half of 3 n + 1, rounded down."""
    return (3 * n + 1) // 2


def run_of_rows(rows: List[dict], out: Path, seed: int, scale: float) -> None:
    """Write to `out` what a confirm run on these rows, with this seed and token scale, leaves for the stage:
    the rows file, and a summary whose main results and token-scale record the package's own functions
    compute as confirm.results computes them, with bars that pass confirm.validate."""
    bars = confirm.validate({
        "version": 1, "dataset": "qasper", "calibration_split": "train", "test_split": "test", "seed": seed,
        "inputs": {k: "0" * 64 for k in confirm.INPUT_KEYS}, "expected": {"documents": 1, "questions": 1, "kept": 1},
        "bars": copy.deepcopy(HYPOTHESES), "token_scale": scale})
    calibration, blocks, _ = predict.run_scenario(rows, predict.MAIN, seed, **SPLITS)
    _, at_scale, _ = predict.run_scenario(confirm.scale_rows(rows, scale), predict.MAIN, seed, **SPLITS)
    out.mkdir(parents=True)
    write_jsonl(out / confirm.ROWS, rows)
    write_json(out / confirm.SUMMARY, {
        "bars": bars, "bars_sha256": "0" * 64, "seed": seed, "policies": list(predict.POLICIES),
        "price_blind": list(predict.PRICE_BLIND), "resamples": predict.RESAMPLES, "calibration": calibration,
        "blocks": blocks, "session_length": confirm.session_length(rows, bars, calibration, blocks),
        "token_scale": {"scale": scale, "regret": predict.regret(at_scale), "max_excess": confirm.max_excess(at_scale),
                        "quantities": [{"id": k, "bar": None, "observed": v}
                                       for k, v in confirm.quantities(bars, at_scale).items()]},
        "rows_sha256": digest(out / confirm.ROWS)})


@pytest.fixture(scope="module")
def flipped(tmp_path_factory):
    """A run whose bars have seed 7 and token scale 1.5, on rows (those of test_confirm's rich_rows with seed 48)
    whose cheapest passage reader on the calibration split changes with that scale; the stage's results."""
    rows = [dict(r, tokens=sum(r["call_tokens"])) for r in rich_rows(48, cal_docs=40, test_docs=20)]
    out = tmp_path_factory.mktemp("flipped") / "run"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(predict, "RESAMPLES", RESAMPLES)
        run_of_rows(rows, out, 7, 1.5)
        return out, rows, token_scale.run(out)


def test_at_seed_7_with_a_passage_choice_the_scale_changes_the_report_equals_the_ledger_on_rows_scaled_here(
        flipped):
    out, rows, result = flipped
    s = json.loads((out / token_scale.SUMMARY).read_text(encoding="utf-8"))
    assert s["seed"] == s["bars"]["seed"] == 7 and s["scale"] == 1.5
    hand = [dict(r, file_tokens=three_halves(r["file_tokens"]), tokens=three_halves(r["tokens"]),
                 covered=three_halves(r["covered"]), call_tokens=[three_halves(x) for x in r["call_tokens"]])
            for r in rows]
    assert any(n % 2 for r in rows for n in r["call_tokens"])  # products that end in .5

    def chosen(rs: List[dict]) -> str:
        ref, sonnet = costs.Regime(50000, 10, 150), costs.PROFILES["sonnet-5.5"]
        return min(predict.PASSAGE_READERS, key=lambda k: (avg([costs.read_cost(
            r["call_tokens"] + ([] if r["hit"] else [r["file_tokens"] - r["covered"]]), ref, sonnet)
            for r in rs if (r["split"], r["reader"]) == ("train", k)]), k))

    # The scale changes the passage reader, and the stage uses the one chosen on the scaled calibration rows.
    assert chosen(hand) != chosen(rows)
    assert [c["reader"] for c in result["calibration"]] == ["bm25-nodes@4", chosen(hand), "grep-2call"]
    # The report, intervals included, drawn with the bars' seed: the ledger's, on the rows scaled here.
    full, _ = ledger_report(hand, HYPOTHESES["A1"]["max_excess_at_most"], RESAMPLES, 7)
    assert assert_near(result["session_length"], full) > 7000


def test_the_share_lists_at_the_scale_equal_the_definitions_applied_to_the_stage_s_rounded_blocks_and_report(
        flipped):
    out, _, result = flipped
    s = json.loads((out / token_scale.SUMMARY).read_text(encoding="utf-8"))
    want = share_by_hand(s["blocks"], s["session_length"], s["policies"], s["price_blind"])
    for key in token_scale.SHARE:
        assert assert_near(result[token_scale.PREFIX + key], want[key], key) > 0


# ---------------------------------------------------------------- the seven findings of the independent tester

def test_a_replay_record_is_refused_unless_the_test_split_is_the_pilot_s_evaluation_split(confirmed, tmp_path,
                                                                                         capsys):
    out = copy_of(confirmed[0], tmp_path / "run")
    path = edited(out, lambda s: s.update(replay={"blocks": 1, "equal": True}))
    assert refused(capsys, out) == (
        f"ogbench: error: {path}: replay: present, but confirm writes it only when the bars' test split is the "
        "pilot's evaluation split, dev, and theirs is test")
    assert not any((out / name).exists() for name in OUTPUTS)


def test_a_replay_without_its_replay_record_is_refused_and_the_genuine_replay_runs(pilot, tmp_path, capsys):
    setup = Setup(*pilot, tmp_path)
    assert main(setup.argv(setup.bars_file(bars_for(setup.data, setup.pilot, test_split="dev")))) == 0
    genuine = copy_of(setup.out, tmp_path / "genuine")
    assert "replay" in json.loads((setup.out / confirm.SUMMARY).read_text(encoding="utf-8"))
    path = edited(setup.out, lambda s: s.pop("replay"))
    assert refused(capsys, setup.out) == (
        f"ogbench: error: {path}: replay: missing, but confirm writes it whenever the bars' test split is the "
        "pilot's evaluation split, dev, as theirs is")
    assert not any((setup.out / name).exists() for name in OUTPUTS)
    assert main(["token-scale", "--out", str(genuine)]) == 0


def bool_like(value: object) -> tuple:
    """The path of the first integer 1 in `value`, or of the first 0 where it holds no 1 (the calibration records
    hold none): the integers a boolean equals."""
    found = [(k, v) for k, v in confirm._leaves((), value) if type(v) is int and v in (0, 1)]
    return next((k for k, v in found if v == 1), found[0][0])


@pytest.mark.parametrize("key", ["calibration", "blocks", "token_scale"])
@pytest.mark.parametrize("kind", [bool, float])
def test_a_value_equal_to_its_recomputation_but_of_another_type_is_refused(confirmed, tmp_path, capsys, key, kind):
    out = copy_of(confirmed[0], tmp_path / "run")
    s = json.loads((out / confirm.SUMMARY).read_text(encoding="utf-8"))
    at = bool_like(s[key])
    old = dict(confirm._leaves((), s[key]))[at]
    assert old == 1 or key == "calibration"

    def edit(content: dict) -> None:
        parent = content[key]
        for k in at[:-1]:
            parent = parent[k]
        parent[at[-1]] = kind(old)

    path = edited(out, edit)
    published = {bool: "boolean", float: "float"}[kind]
    name = " / ".join(str(k) for k in (key,) + at)
    assert refused(capsys, out) == (
        f"ogbench: error: {key}: the value recomputed from {confirm.ROWS} differs in type from {path} (1 of "
        f"{leaves(s[key])} values): {name}: published {published}, recomputed integer")
    assert not any((out / name).exists() for name in OUTPUTS)


@pytest.mark.parametrize("edit, problem", [
    (lambda r: r.pop("tokens"), "tokens: missing"),
    (lambda r: r.update(call_tokens=None), "call_tokens: expected a list of integers"),
    (lambda r: r.update(call_tokens=[r["call_tokens"][0], 2.5]), "call_tokens: expected a list of integers"),
    (lambda r: r.update(call_tokens=[True]), "call_tokens: expected a list of integers"),
    (lambda r: r.update(file_tokens=r["file_tokens"] + 0.5), "file_tokens: expected an integer"),
    (lambda r: r.update(tokens=str(r["tokens"])), "tokens: expected an integer"),
    (lambda r: r.update(covered=1.5), "covered: expected an integer or null"),
    (lambda r: r.update(covered=False), "covered: expected an integer or null"),
])
def test_a_row_whose_sizes_are_not_integers_is_refused_naming_the_file_the_line_and_the_field(
        confirmed, tmp_path, capsys, edit, problem):
    out = copy_of(confirmed[0], tmp_path / "run")
    lines = out / confirm.ROWS
    rows = list(read_jsonl(lines))
    edit(rows[2])
    write_jsonl(lines, rows)
    edited(out, lambda s: s.update(rows_sha256=digest(lines)))  # so that only the rows themselves are wrong
    assert refused(capsys, out) == f"ogbench: error: {lines}: line 3: {problem}"
    assert not any((out / name).exists() for name in OUTPUTS)


def test_rows_that_are_not_utf_8_are_refused_naming_the_file(confirmed, tmp_path, capsys):
    out = copy_of(confirmed[0], tmp_path / "run")
    lines = out / confirm.ROWS
    raw = lines.read_bytes()
    at = raw.index(b'"doc_id": "') + len(b'"doc_id": "')
    lines.write_bytes(raw[:at] + b"\xff" + raw[at:])
    edited(out, lambda s: s.update(rows_sha256=digest(lines)))
    assert refused(capsys, out) == f"ogbench: error: {lines}: not UTF-8 text"
    assert not any((out / name).exists() for name in OUTPUTS)


def test_a_manifest_that_is_not_an_object_is_refused_after_the_stage_has_written_its_files(confirmed, tmp_path,
                                                                                           capsys):
    out = copy_of(confirmed[0], tmp_path / "run")
    manifest = out / "manifest.json"
    manifest.write_text("[]", encoding="utf-8")
    capsys.readouterr()
    assert main(["token-scale", "--out", str(out)]) == 2
    err = capsys.readouterr().err.strip().splitlines()
    # The stage's timing line, then the one-line error.
    assert len(err) == 2 and err[0].startswith("token-scale: ")
    assert err[1] == f"ogbench: error: {manifest}: expected a JSON object; remove it to start a new manifest"
    assert manifest.read_text(encoding="utf-8") == "[]"
    assert all((out / name).is_file() for name in OUTPUTS)  # the manifest is read after the stage has run


def test_each_part_of_the_report_opens_with_the_scale_its_figures_are_computed_at(scaled):
    s = json.loads((scaled[0] / token_scale.SUMMARY).read_text(encoding="utf-8"))
    report = (scaled[0] / token_scale.REPORT).read_text(encoding="utf-8")
    opening = (f"Every cost, excess and setting count in this part is computed from the sizes multiplied by "
               f"{s['scale']}, the token scale, and where the text or a table below speaks of the main scenario, "
               "the main results or the main-scenario blocks, it means the main scenario recomputed from the scaled "
               "rows, not the results of confirm.md or share.md at the recorded sizes.")
    for part in ("## Session length at the token scale", "## Share of the session at the token scale"):
        assert report.split(f"\n{part}\n\n", 1)[1].startswith(opening + "\n"), part
    assert report.count(opening) == 2 and "multiplied by 1.15, the token scale, and where" in report
    assert "multiplied by 1.3, the token scale, and where" in token_scale.render(dict(s, scale=1.3))
    assert_clean_text(report)


def test_a_summary_nested_too_deeply_to_compare_is_refused_naming_the_file(confirmed, tmp_path, capsys,
                                                                            monkeypatch):
    out = copy_of(confirmed[0], tmp_path / "run")
    path = out / confirm.SUMMARY
    deep: list = []
    for _ in range(2 * sys.getrecursionlimit()):
        deep = [deep]
    real = confirm._parse

    def parse(raw: bytes, at: Path, hook=None) -> object:
        """The summary as parsed, with a cost of a block nested deeper than the parser of every Python reads."""
        content = real(raw, at, hook)
        if at == path:
            content["blocks"][0]["cost"][0] = deep
        return content

    monkeypatch.setattr(confirm, "_parse", parse)
    assert refused(capsys, out) == f"ogbench: error: {path}: blocks: nested too deeply to compare"
    assert not any((out / name).exists() for name in OUTPUTS)
