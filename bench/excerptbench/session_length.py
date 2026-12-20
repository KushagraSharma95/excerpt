"""Session-length stage: the confirmatory stage's session-length report on the pilot's evaluation splits.

The confirmatory stage reports how the calibrated policies fare when they
must assume the number of later calls T, for the one dataset it runs on.
This stage computes the same report, with the confirmatory stage's own
function, for the pilot's evaluation split of each dataset that has test
questions, in the pilot's order. It first recomputes every dataset's
main-scenario blocks from retrieval.jsonl with the seed predict_summary.json
records, and refuses to go on unless they, and the test counts of the
calibration records, equal what that file holds, as confirm.replay checks a
replay. These splits have been seen and the policies were designed on them,
so the report is exploratory and has no bar. Costs are predictions from the
cost model at list prices, not metered bills.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

from . import confirm, predict, retrieval
from . import datasets as ds
from .files import InputError, clean, sha256, write_json
from .report import NAMES_OF, num, pct

SUMMARY = "session_length_summary.json"
REPORT = "session_length.md"
LINE = 0.05  # the confirmatory run's A1 bar value; here only the reference line of a count


def spec(dataset: str, seed: int) -> dict:
    """The fields of a bars file that confirm.session_length and confirm._test_split
    read: the dataset, the pilot's calibration and test splits, the seed, and
    LINE as A1's bar, which there only counts the settings above it."""
    return {"dataset": dataset, "calibration_split": ds.CALIBRATION, "test_split": ds.TEST, "seed": seed,
            "bars": {"A1": {"max_excess_at_most": LINE}}}


def _replay(pilot: dict, path: Path, dataset: str, calibration: List[dict], blocks: List[dict]) -> dict:
    """confirm.replay's record of one dataset: the recomputed blocks and test
    counts equal those of `pilot`, the predict summary at `path`. The
    refusal says why a pilot from another interpreter can differ: the
    built-in sum of floats is more accurate from Python 3.12 on, so a cost
    can differ in its last bits, and a value on a rounding boundary then
    differs after rounding."""
    try:
        return confirm.replay(pilot, dataset, ds.TEST, calibration, blocks)
    except InputError as e:
        raise InputError(f"the main-scenario blocks recomputed for {dataset} differ from {path}: {e}. "
                         "The values are compared after rounding to six significant digits, and if predict "
                         "ran under a Python on the other side of 3.12 a last digit can differ: run this stage "
                         "with the Python that ran predict, which manifest.json records") from None


def run(out: Path) -> dict:
    """Check the inputs, recompute and compare the blocks of every dataset,
    refuse rows in which no dataset has test questions, then compute each
    dataset's report and write the outputs."""
    lines, path = out / retrieval.LINES, out / predict.SUMMARY
    rows = predict.load_rows(lines)
    raw, pilot_digest = confirm._read(path)
    pilot = confirm._parse(raw, path)
    if not isinstance(pilot, dict):
        raise InputError(f"{path}: expected a JSON object")
    rows_digest = sha256(lines)
    if pilot.get("input_sha256") != rows_digest:
        raise InputError(f"{out}: {predict.SUMMARY} was not computed from the {retrieval.LINES} beside it; "
                         "rerun predict")
    seed = pilot.get("seed")  # the blocks hold bootstrap intervals, so only the pilot's seed reproduces them
    if type(seed) is not int:
        raise InputError(f"{path}: seed: expected an integer")
    checked: Dict[str, Tuple[List[dict], List[dict], dict]] = {}
    for dataset in predict.DATASETS:
        calibration, blocks, _ = predict.run_scenario(rows, predict.MAIN, seed, datasets=(dataset,))
        if blocks:  # a dataset without test questions has none
            checked[dataset] = calibration, blocks, _replay(pilot, path, dataset, calibration, blocks)
    if not checked:
        raise InputError(f"{lines}: no dataset has a question of the evaluation split, {ds.TEST}")
    summary = {
        "seed": seed, "resamples": predict.RESAMPLES, "policies": list(predict.POLICIES),
        "price_blind": list(predict.PRICE_BLIND), "calibration_split": ds.CALIBRATION, "test_split": ds.TEST,
        "line": LINE, "input_sha256": rows_digest, "predict_summary_sha256": pilot_digest,
        "replay": {dataset: record for dataset, (_, _, record) in checked.items()},
        "blocks": [{k: b[k] for k in ("dataset",) + confirm.SETTING + ("cost",)}
                   for _, blocks, _ in checked.values() for b in blocks],
        "session_length": {dataset: confirm.session_length(rows, spec(dataset, seed), calibration, blocks)
                           for dataset, (calibration, blocks, _) in checked.items()},
    }
    write_json(out / SUMMARY, summary)
    # From the rounded values the summary file holds, as confirm.md is.
    (out / REPORT).write_text(render(clean(summary)), encoding="utf-8")
    return summary


# ---------------------------------------------------------------- the report

def _datasets(s: dict) -> List[str]:
    """The datasets in the order of the blocks: the objects keyed by dataset come
    back from the summary file with their keys sorted."""
    return list(dict.fromkeys(b["dataset"] for b in s["blocks"]))


def _view(s: dict, dataset: str) -> dict:
    """The keys of a confirm summary that confirm's session-length tables read, for one dataset."""
    return {"session_length": s["session_length"][dataset], "price_blind": s["price_blind"],
            "resamples": s["resamples"], "blocks": [b for b in s["blocks"] if b["dataset"] == dataset],
            "bars": {"bars": {"A1": {"max_excess_at_most": s["line"]}}}}


def _head(s: dict) -> List[str]:
    compared = " and ".join(f"{num(s['replay'][d]['blocks'])} blocks of {NAMES_OF[d]}"
                            for d in _datasets(s))
    return ["# excerptbench session length on the pilot's evaluation splits", "",
            "This is the session-length report of the confirmatory stage, computed for the pilot's "
            f"evaluation split of each dataset, {s['test_split']}, with every parameter taken from the "
            f"{s['calibration_split']} split, and seed {s['seed']}. These splits have been seen and the "
            "policies were designed on them, so this is exploratory, and nothing here has a bar. The count "
            f"of settings above A1's bar takes the confirmatory run's A1 bar value, {pct(s['line'], 2)}, as "
            "a reference line and nothing else. No model read or answered anything. Costs are predictions "
            "from the cost model at list prices, not metered bills.", "",
            "Before computing it, the stage recomputed the main-scenario blocks from "
            f"{retrieval.LINES} (SHA-256 {s['input_sha256']}) with the seed of {predict.SUMMARY} (SHA-256 "
            f"{s['predict_summary_sha256']}). They equal the blocks that file holds, with every value they "
            "hold, and so do the test question and document counts of the calibration records, after the "
            f"same rounding: {compared} compared.", ""]


def render(s: dict) -> str:
    """session_length.md: an opening, then for each dataset the confirmatory
    report's section "Session length unknown", rendered by confirm's own
    functions with each heading one level lower. `s` is as
    session_length_summary.json holds it (rounded by files.clean)."""
    parts = _head(s)
    for dataset in _datasets(s):
        section = confirm._session_length_tables(_view(s, dataset))
        parts += [f"## {NAMES_OF[dataset]}", ""] + ["#" + x if x.startswith("#") else x for x in section]
    return "\n".join(parts).rstrip("\n") + "\n"
