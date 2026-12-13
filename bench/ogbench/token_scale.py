"""Token-scale stage: the session-length report and the share of the session at a confirmatory run's token scale.

The confirmatory stage's token-scale check multiplies every recorded size by
the bars file's token_scale and recomputes the main scenario, for each
policy's max excess and the quantities of A1, A2 and A4 alone. This stage
computes, at the same scale, the confirmatory stage's session-length report
and the results of the share stage, with those stages' own functions. It
reads confirm_summary.json and confirm_rows.jsonl in the directory of a
finished confirm run, the preregistered run or a replay, and nothing else.
Before it computes anything new it proves, in order, that the two files and
this code reproduce what the run reported:

1. confirm_summary.json is a JSON object; its bars pass confirm.validate,
   its policies, price-blind policies and resamples are this package's,
   every other field the stage reads is there and of its type, and it holds
   a replay record exactly when the bars' test split is the pilot's
   evaluation split, as confirm.run writes it.
2. confirm_rows.jsonl is the file the summary was computed from: its
   SHA-256 is the summary's rows_sha256. Each row has the fields predict
   reads, and the four sizes confirm.scale_rows multiplies are integers.
3. The calibration records, the main-scenario blocks and the session-length
   report recomputed from the rows equal those of the summary, after the
   same rounding, each value of the same type.
4. The main scenario recomputed from the scaled rows, as confirm.results
   computes its token-scale check, gives the summary's token_scale record:
   its scale, regret, max excess and quantities.

Then it computes the session-length report from the scaled rows and the
share results from the scaled blocks and that report, rounded as a summary
file holds them. Every refusal of the stage is an InputError raised before it
writes any output file. The command line reads manifest.json afterwards, so
a manifest that cannot be read is reported when the stage's files are
already written. The stage was added after the preregistered confirmatory run had
been made, so for that run its reports are analyses added afterwards.
Nothing in it has a bar and nothing judges a hypothesis. Costs are
predictions from the cost model at list prices, not metered bills.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

from . import confirm, predict, share
from .datasets import TEST
from .files import InputError, clean, write_json
from .report import num

SUMMARY = "token_scale_summary.json"
REPORT = "token_scale.md"
# The lists share.results returns, kept at the top level of the summary under PREFIX and their own names:
# both stages call a list session_length.
SHARE = ("settings", "read_share", "read_share_by_C", "largest_excess", "reference", "session_length", "workload")
PREFIX = "share_"
BLOCK_FIELDS = ("dataset",) + confirm.SETTING + ("cost",)
# confirm.compare words a difference for the pilot's file; here the values it compares are confirm_summary.json's.
PILOT_WORDS = ("the pilot's published values", "the pilot file")
# The name of each type a JSON value can have, for an error that says which types differ.
TYPES = {bool: "boolean", int: "integer", float: "float", str: "string", type(None): "null", list: "list",
         dict: "object"}
NOTE = ("The values are compared after rounding to six significant digits, and if confirm ran under a Python on "
        "the other side of 3.12 a last digit can differ: run this stage with the Python that ran confirm, which "
        "manifest.json records")


# ---------------------------------------------------------------- reading the run

def _same(summary: dict, key: str, value: object) -> None:
    """The summary's `key` must be `value`, this package's."""
    confirm._need(key in summary, key, "missing")
    confirm._need(summary[key] == value, key, "the summary was written with other values than this package holds")


def _check(summary: dict) -> dict:
    """Check every field of the summary that this stage reads, in the order of
    step 1, and return the bars, validated as a bars file is; an error names
    the field."""
    confirm._need("bars" in summary, "bars", "missing")
    try:
        bars = confirm.validate(summary["bars"])
    except InputError as e:
        raise InputError(f"bars: {e}") from None
    _same(summary, "policies", list(predict.POLICIES))
    _same(summary, "price_blind", list(predict.PRICE_BLIND))
    _same(summary, "resamples", predict.RESAMPLES)
    for key, kind in (("bars_sha256", "a string"), ("rows_sha256", "a string"), ("calibration", "a list"),
                      ("blocks", "a list"), ("session_length", "an object"), ("token_scale", "an object")):
        share._field(summary, key, kind)
    _replay(summary, bars)
    return bars


def _replay(summary: dict, bars: dict) -> None:
    """confirm.run writes a replay record exactly when the bars' test split is
    the pilot's evaluation split; the summary must hold one exactly then."""
    if "replay" in summary:
        confirm._need(bars["test_split"] == TEST, "replay", f"present, but confirm writes it only when the "
                      f"bars' test split is the pilot's evaluation split, {TEST}, and theirs is {bars['test_split']}")
    else:
        confirm._need(bars["test_split"] != TEST, "replay", f"missing, but confirm writes it whenever the bars' "
                      f"test split is the pilot's evaluation split, {TEST}, as theirs is")


def _integer(value: object) -> bool:
    """An integer, not a boolean."""
    return type(value) is int


def _size_problem(row: dict) -> str:
    """The first of the sizes confirm.scale_rows multiplies that is missing
    or not an integer (covered may be null), as `field: problem`; empty when
    there is none. predict.load_rows has checked that the others are there."""
    if "tokens" not in row:
        return "tokens: missing"
    if not _integer(row["file_tokens"]):
        return "file_tokens: expected an integer"
    if not _integer(row["tokens"]):
        return "tokens: expected an integer"
    if not (row["covered"] is None or _integer(row["covered"])):
        return "covered: expected an integer or null"
    if not (isinstance(row["call_tokens"], list) and all(_integer(x) for x in row["call_tokens"])):
        return "call_tokens: expected a list of integers"
    return ""


def _rows(lines: Path) -> List[dict]:
    """The rows of confirm_rows.jsonl, each with the fields predict reads and
    the sizes confirm.scale_rows multiplies; an error names the line."""
    try:
        rows = predict.load_rows(lines)
    except UnicodeDecodeError:
        raise InputError(f"{lines}: not UTF-8 text") from None
    for n, row in enumerate(rows, 1):
        problem = _size_problem(row)
        if problem:
            raise InputError(f"{lines}: line {n}: {problem}")
    return rows


def _types(path: Path, key: str, published: Dict[tuple, object], recomputed: Dict[tuple, object]) -> None:
    """Each of the summary's values, equal to its recomputed value, must also
    be of its type; a difference names the first few with both types."""
    problems = [f"{confirm._label(k)}: published {TYPES[type(published[k])]}, recomputed {TYPES[type(v)]}"
                for k, v in recomputed.items() if type(published[k]) is not type(v)]
    if problems:
        more = f"; and {len(problems) - confirm.SHOWN} more" if len(problems) > confirm.SHOWN else ""
        raise InputError(f"{key}: the value recomputed from {confirm.ROWS} differs in type from {path} "
                         f"({len(problems)} of {len(recomputed)} values): "
                         + "; ".join(problems[:confirm.SHOWN]) + more)


def _compare(summary: dict, path: Path, key: str, recomputed: object) -> int:
    """How many values were compared: `recomputed`, cleaned as files.write_json
    cleans it, must equal the summary's `key` in every value, and be of its
    type. A difference names the first few with confirm.compare and says why
    a run of confirm under another Python can differ; `path` is the
    summary's file."""
    try:
        published = dict(confirm._leaves((key,), summary[key]))
    except RecursionError:
        raise InputError(f"{path}: {key}: nested too deeply to compare") from None
    values = dict(confirm._leaves((key,), clean(recomputed)))
    try:
        compared = confirm.compare(published, values, f"{key}: the value recomputed from {confirm.ROWS}")
    except InputError as e:
        text = str(e)
        for words in PILOT_WORDS:
            text = text.replace(words, str(path))
        raise InputError(f"{text}. {NOTE}") from None
    _types(path, key, published, values)
    return compared


# ---------------------------------------------------------------- the stage

def _scenario(rows: List[dict], bars: dict) -> Tuple[List[dict], List[dict]]:
    """The calibration records and blocks of the main scenario on the bars'
    dataset and splits, with their seed, as confirm.results computes them."""
    calibration, blocks, _ = predict.run_scenario(rows, predict.MAIN, bars["seed"], datasets=(bars["dataset"],),
                                                  calibration_split=bars["calibration_split"],
                                                  test_split=bars["test_split"])
    return calibration, blocks


def _token_scale(bars: dict, blocks: List[dict]) -> dict:
    """The token-scale record of blocks computed from scaled rows, in the shape confirm.results gives it."""
    return {"scale": bars["token_scale"], "regret": predict.regret(blocks), "max_excess": confirm.max_excess(blocks),
            "quantities": [{"id": k, "bar": None, "observed": v} for k, v in confirm.quantities(bars, blocks).items()]}


def run(out: Path) -> dict:
    """Read and check the run's summary and rows, reproduce its main results
    and its token-scale check, then compute both reports at the scale and
    write the outputs, in the order of the module docstring."""
    path, lines = out / confirm.SUMMARY, out / confirm.ROWS
    raw, digest = confirm._read(path)
    summary = confirm._parse(raw, path)
    if not isinstance(summary, dict):
        raise InputError(f"{path}: expected a JSON object")
    try:
        bars = _check(summary)
    except InputError as e:
        raise InputError(f"{path}: {e}") from None
    rows_digest = confirm._digest(lines)
    if rows_digest != summary["rows_sha256"]:
        raise InputError(f"{out}: {confirm.SUMMARY} was not computed from the {confirm.ROWS} beside it; the stage "
                         "needs the rows file its run wrote")
    rows = _rows(lines)

    calibration, blocks = _scenario(rows, bars)
    main = _compare(summary, path, "calibration", calibration) + _compare(summary, path, "blocks", blocks)
    main += _compare(summary, path, "session_length", confirm.session_length(rows, bars, calibration, blocks))
    # The calibration, the passage choice included, comes from the scaled calibration rows.
    scaled = confirm.scale_rows(rows, bars["token_scale"])
    scaled_calibration, scaled_blocks = _scenario(scaled, bars)
    checked = _compare(summary, path, "token_scale", _token_scale(bars, scaled_blocks))

    report = confirm.session_length(scaled, bars, scaled_calibration, scaled_blocks)
    cost_blocks = [{k: b[k] for k in BLOCK_FIELDS} for b in scaled_blocks]
    # share takes every value as a summary file holds it.
    shared = share.results(clean({"policies": summary["policies"], "price_blind": summary["price_blind"],
                                  "bars": bars, "blocks": cost_blocks, "session_length": report}), confirm.SUMMARY)
    result = {
        "scale": bars["token_scale"], "seed": bars["seed"], "resamples": summary["resamples"],
        "policies": summary["policies"], "price_blind": summary["price_blind"], "bars": bars,
        "bars_sha256": summary["bars_sha256"],
        "source": {"file": confirm.SUMMARY, "sha256": digest, "rows": confirm.ROWS, "rows_sha256": rows_digest,
                   "test_split": bars["test_split"], "replay": "replay" in summary},
        "checks": {"main": {"values": main, "equal": True}, "token_scale": {"values": checked, "equal": True}},
        "calibration": scaled_calibration, "blocks": cost_blocks, "session_length": report,
        **{PREFIX + k: shared[k] for k in SHARE},
    }
    write_json(out / SUMMARY, result)
    # From the rounded values the summary file holds, so that the report can be rendered again from it.
    (out / REPORT).write_text(render(clean(result)), encoding="utf-8")
    return result


# ---------------------------------------------------------------- the report

def _lower(lines: List[str]) -> List[str]:
    """Every heading of a section one level lower."""
    return ["#" + x if x.startswith("#") else x for x in lines]


def _share_view(s: dict) -> dict:
    """The keys of a share summary that share's tables read."""
    return dict({k: s[PREFIX + k] for k in SHARE}, policies=s["policies"])


def _head(s: dict) -> List[str]:
    src, checks = s["source"], s["checks"]
    return ["# ogbench session length and share of the session at the token scale", "",
            f"This report reads {src['file']} (SHA-256 {src['sha256']}). "
            + share._what(dict(src, bars_sha256=s["bars_sha256"]))
            + f" It also reads the reader rows that file was computed from, {src['rows']} (SHA-256 "
            f"{src['rows_sha256']}). The data is not read again, and no model read or answered anything. Costs "
            "are predictions from the cost model at list prices, not metered bills.", "",
            "Every recorded size (file tokens, delivered tokens, covered tokens and each call's tokens) was "
            f"multiplied by {s['scale']}, the token scale of the bars file, and rounded half up, in both splits, "
            "and the main scenario was computed again, with its calibration, the passage choice included, "
            "recomputed from the scaled calibration rows. The confirmatory stage computes its token-scale check "
            "for the main results only: each policy's max excess and the quantities of A1, A2 and A4. This report "
            "adds, at the same scale, the session-length report of the confirmatory stage and the share of the "
            "session, each computed by its stage's own functions. This stage was added to ogbench after the "
            "preregistered confirmatory run had been made, so for that run both reports are analyses added "
            "afterwards. Nothing here has a bar, and nothing here judges a hypothesis.", "",
            "Before computing the two reports, the stage checked that the rows and this code reproduce what "
            "the run reported, after the same rounding. The calibration records, the main-scenario blocks with "
            "every value they hold and the session-length report recomputed from the rows equal those of "
            f"{src['file']}: {num(checks['main']['values'])} values compared. The main scenario recomputed from "
            "the scaled rows gives the scale, the regret, each policy's max excess and the quantities of A1, A2 "
            f"and A4 of that file's token-scale check: {num(checks['token_scale']['values'])} values compared.", ""]


def _scaled(s: dict) -> List[str]:
    """The opening of each part: what its figures are computed from."""
    return [f"Every cost, excess and setting count in this part is computed from the sizes multiplied by "
            f"{s['scale']}, the token scale, and where the text or a table below speaks of the main scenario, the "
            "main results or the main-scenario blocks, it means the main scenario recomputed from the scaled rows, "
            "not the results of confirm.md or share.md at the recorded sizes.", ""]


def _share_head(s: dict) -> List[str]:
    return ["## Share of the session at the token scale", ""] + _scaled(s) + [
            "The results of the share stage at the scale, computed by its own functions from the scaled blocks and "
            "the session-length report above, each value rounded as a summary file holds it, so a figure can "
            "differ in its last printed digit from one computed from unrounded costs. In a setting (inner "
            "reader, profile and regime), the shared part is the ledger cost of the session with an empty read, "
            "which depends on no recorded size; the best fixed cost is the smallest cost among the "
            f"price-blind policies ({', '.join(s['price_blind'])}); and the read share is the best fixed cost over "
            "the shared part plus the best fixed cost. The excess on the read's cost of a cost is that cost over "
            "the best fixed cost, minus 1, the excess of the rest of ogbench; its excess on the session's cost is "
            "that cost minus the best fixed cost, over the shared part plus the best fixed cost, which is the "
            "excess on the read's cost times the read share. Both describe one read with the rest of the session "
            "held fixed, so neither is a share of a bill, and a session has many reads.", ""]


def render(s: dict) -> str:
    """token_scale.md: an opening, then the session-length report at the scale,
    as the section "Session length unknown" of confirm.md, and the share of
    the session at the scale, as the tables of share.md, each rendered by its
    stage's own functions with every heading one level lower. `s` is as
    token_scale_summary.json holds it (rounded by files.clean)."""
    view = _share_view(s)
    tables = (share._read_share_tables(view) + share._largest_tables(view) + share._reference_tables(view)
              + share._session_length_tables(view) + share._workload_tables(view))
    parts = (_head(s) + ["## Session length at the token scale", ""] + _scaled(s)
             + _lower(confirm._session_length_tables(s))
             + _share_head(s) + _lower(tables))
    return "\n".join(parts).rstrip("\n") + "\n"
