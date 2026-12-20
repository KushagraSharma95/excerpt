"""Sensitivity stage: the sensitivity scenarios of a confirmatory run over every regime of the main scenario.

The confirmatory stage runs each scenario of predict.SENSITIVITY only on its
own regimes, those with a = 150, and gives each policy's max excess there
without an interval. This stage runs each on every regime of the main
scenario, with the passage reader the main scenario chose and with the
scenario's own outcomes and calibration, and gives for each policy its max
excess, the setting where it occurs, a 95% bootstrap interval of its excess
there, its mean excess, the number of settings above A1's bar as a
reference line, and its max excess at each a. It reads confirm_summary.json
and confirm_rows.jsonl in the directory of a finished confirm run, the
preregistered run or a replay, and nothing else. Before it computes anything
new it proves, in order, that the two files and this code reproduce what the
run reported:

1. confirm_summary.json passes step 1 of the token-scale stage for the
   fields this stage reads: bars, policies, price_blind, resamples, the
   replay record and those of FIELDS. It does not read session_length or
   token_scale.
2. confirm_rows.jsonl passes step 2 of the token-scale stage.
3. The calibration records and the main-scenario blocks recomputed from the
   rows, and each policy's max excess with its interval, drawn by
   _max_excess as for any scenario, equal those of the summary, after the
   same rounding, each value of the same type; a run whose blocks are
   empty, with no test question of the bars' dataset and test split, is
   refused once they are compared, as the token-scale stage refuses it.
4. Each sensitivity scenario run on its own regimes with the main scenario's
   passage reader, as confirm.results runs it, gives the summary's
   sensitivity record, all of them in order.

Then it runs each scenario over all regimes. Every refusal of the stage is an
InputError raised before it writes any output file; the command line reads
manifest.json afterwards. The stage was added after the preregistered
confirmatory run had been made, so for that run its report is an analysis
added afterwards. A scenario changes one assumption and checks it; it is not
a second main result. Nothing in the stage has a bar and nothing judges a
hypothesis. Costs are predictions from the cost model at list prices, not
metered bills.
"""
from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

from . import confirm, costs, predict, token_scale
from .files import clean, mean, write_json
from .report import SCENARIO_TEXT, ci, num, pct, table
from .stats import Bootstrap

SUMMARY = "sensitivity_summary.json"
REPORT = "sensitivity.md"
# The fields of the summary this stage reads besides bars, policies, price_blind, resamples and replay, each with
# its kind as share._field names it.
FIELDS = (("bars_sha256", "a string"), ("rows_sha256", "a string"), ("calibration", "a list"), ("blocks", "a list"),
          ("max_excess", "a list"), ("sensitivity", "a list"))
# The fields of this stage's max excess records that those of confirm_summary.json do not have.
ADDED = ("mean_excess", "above_a1_bar")


# ---------------------------------------------------------------- a scenario

def _test_split(rows: List[dict], bars: dict, calibration: List[dict], scenario: predict.Scenario
                ) -> Tuple[Dict[str, List[predict.Outcome]], Dict[str, predict.Calibration], Bootstrap]:
    """confirm._test_split under `scenario`: each inner reader's test outcomes
    and calibration as predict.run_scenario builds them for the scenario, and
    the plan that resamples the test documents as the blocks do."""
    dataset = bars["dataset"]
    readers = {c["inner"]: c["reader"] for c in calibration}
    test = {k: predict.outcomes(rows, dataset, bars["test_split"], v, scenario) for k, v in readers.items()}
    cal = {k: predict.Calibration(predict.outcomes(rows, dataset, bars["calibration_split"], v, scenario),
                                  scenario.follow) for k, v in readers.items()}
    docs = [o.doc_id for o in test[predict.INNER[0]]]
    return test, cal, Bootstrap(len(docs), docs, predict.RESAMPLES, seed=f"{bars['seed']}|predict|{dataset}")


def _max_excess(rows: List[dict], bars: dict, scenario: predict.Scenario, calibration: List[dict],
                blocks: List[dict]) -> List[dict]:
    """For each policy, the record of confirm.max_excess over `blocks`, those
    of `scenario`, with the mean of its excess over them, how many have an
    excess above A1's bar, counted as confirm.session_length counts them, and
    the 95% interval of its excess at its worst setting (None for the
    oracle), drawn as confirm.intervals draws it from the scenario's outcomes
    and calibration."""
    test, cal, boot = _test_split(rows, bars, calibration, scenario)
    bar = bars["bars"]["A1"]["max_excess_at_most"]
    # A policy's excess in a block is its max excess over that block alone.
    each = [confirm.max_excess([b]) for b in blocks]
    out = []
    for i, r in enumerate(confirm.max_excess(blocks)):
        column = [e[i]["max_excess"] for e in each]
        interval = None
        if r["policy"] != predict.ORACLE:
            cost = confirm._question_costs(test[r["inner"]], cal[r["inner"]], costs.Regime(r["C"], r["T"], r["a"]),
                                           costs.PROFILES[r["profile"]])
            interval = list(confirm.excess_interval(cost, r["policy"], boot))
        out.append(dict(r, mean_excess=mean(column), above_a1_bar=sum(e > bar for e in column), ci=interval,
                        single_doc=boot.k == 1))
    return out


def _by_a(a_values: Sequence[int], blocks: List[dict]) -> List[dict]:
    """For each a, in order, each policy's max excess over the blocks with that a."""
    return [{"a": a, "max_excess": [r["max_excess"] for r in confirm.max_excess([b for b in blocks if b["a"] == a])]}
            for a in a_values]


def _over_all(rows: List[dict], bars: dict, sc: predict.Scenario, chosen: dict) -> dict:
    """Sensitivity scenario `sc` on every regime of the main scenario, with
    the passage reader of `chosen`: confirm._sensitivity's record, with each
    policy's max excess record, its max excess at each a and each block's
    dataset, setting and costs."""
    full = dataclasses.replace(sc, a_values=predict.MAIN.a_values)
    calibration, blocks, _ = token_scale._scenario(rows, bars, full, chosen)
    return dict(confirm._sensitivity(full, calibration, blocks),
                max_excess=_max_excess(rows, bars, full, calibration, blocks),
                max_excess_by_a=_by_a(full.a_values, blocks),
                blocks=[{k: b[k] for k in token_scale.BLOCK_FIELDS} for b in blocks])


# ---------------------------------------------------------------- the stage

def run(out: Path) -> dict:
    """Read and check the run's summary and rows, reproduce its main results
    and its sensitivity records, then run each scenario over all regimes and
    write the outputs, in the order of the module docstring."""
    path = out / confirm.SUMMARY
    summary, bars, rows, source = token_scale._inputs(out, FIELDS)

    calibration, blocks, chosen = token_scale._scenario(rows, bars)
    main = (token_scale._compare(summary, path, "calibration", calibration)
            + token_scale._compare(summary, path, "blocks", blocks))
    token_scale._settings(path, blocks)
    records = _max_excess(rows, bars, predict.MAIN, calibration, blocks)
    main += token_scale._compare(summary, path, "max_excess",
                                 [{k: v for k, v in r.items() if k not in ADDED} for r in records])
    own = []
    for sc in predict.SENSITIVITY:
        cal, bs, _ = token_scale._scenario(rows, bars, sc, chosen)
        own.append(confirm._sensitivity(sc, cal, bs))
    checked = token_scale._compare(summary, path, "sensitivity", own)

    result = {
        "seed": bars["seed"], "resamples": summary["resamples"], "policies": summary["policies"],
        "price_blind": summary["price_blind"], "bars": bars, "bars_sha256": summary["bars_sha256"],
        "source": source,
        "checks": {"main": {"values": main, "equal": True}, "sensitivity": {"values": checked, "equal": True}},
        "a_values": list(predict.MAIN.a_values), "settings": len(blocks),
        "main": {"max_excess": records, "max_excess_by_a": _by_a(predict.MAIN.a_values, blocks)},
        "scenarios": [_over_all(rows, bars, sc, chosen) for sc in predict.SENSITIVITY],
    }
    write_json(out / SUMMARY, result)
    # From the rounded values the summary file holds, so that the report can be rendered again from it.
    (out / REPORT).write_text(render(clean(result)), encoding="utf-8")
    return result


# ---------------------------------------------------------------- the report

def _head(s: dict) -> List[str]:
    src, checks = s["source"], s["checks"]
    a = [num(x) for x in s["a_values"]]
    bar = pct(s["bars"]["bars"]["A1"]["max_excess_at_most"], 2)
    return token_scale._opening(s, "# excerptbench sensitivity scenarios over all regimes") + [
        "The confirmatory stage runs each sensitivity scenario only on the regimes with a = 150. Here each runs "
        f"on every regime of the main scenario, with a = {', '.join(a[:-1])} or {a[-1]}, so on "
        f"{num(s['settings'])} settings (inner reader, profile and regime), with the passage reader the main "
        "scenario chose and with the scenario's own calibration: what counts as a hit and what a miss reads "
        "follow the scenario in the calibration, in the decisions of the policies and in the test outcomes. Each "
        "scenario changes one assumption of the main scenario and is a check of that assumption, not a second "
        "main result. This stage was added to excerptbench after the preregistered confirmatory run had been made, so "
        "for that run this report is an analysis added afterwards. Nothing here has a bar, and nothing here "
        "judges a hypothesis.", "",
        "Before running the scenarios over all regimes, the stage checked that the rows and this code reproduce "
        "what the run reported, after the same rounding. The calibration records, the main-scenario blocks with "
        "every value they hold, and each policy's max excess with its worst setting and interval, recomputed "
        "from the rows, with the intervals drawn by the function that draws those of the scenarios below, equal "
        f"those of {src['file']}: {num(checks['main']['values'])} values compared. Each sensitivity scenario run "
        "on its own regimes, as the confirmatory stage runs it, gives that file's record of the scenario (its "
        "name, rule, follow-up, a values, calibration, regret and ledger count): "
        f"{num(checks['sensitivity']['values'])} values compared.", "",
        "In every scenario, as in the main results, a policy's excess in a setting is its mean cost over the "
        f"cheapest mean cost among the price-blind policies ({', '.join(s['price_blind'])}), minus 1. The "
        "section of each scenario gives, for each policy, its max excess over the settings, the setting where it "
        "occurs (the first in order when several tie), a 95% bootstrap interval of its excess there from "
        f"{num(s['resamples'])} resamples of the test documents, with the plan the blocks use and the scenario's "
        f"outcomes and calibration, its mean excess over the settings, and how many settings have an excess above "
        f"{bar}, A1's bar, here only a reference line. The profiles {token_scale.SAME_PRICES[0]} and "
        f"{token_scale.SAME_PRICES[1]} have the same price ratios and no price tier, so they give the same excess "
        "in every setting, and their settings count twice in each count of settings and in each mean excess.", ""]


def _overview(s: dict) -> List[str]:
    columns = [s["main"]["max_excess"]] + [sc["max_excess"] for sc in s["scenarios"]]
    out = ["## Max excess per policy in each scenario over all regimes", "",
           f"Each policy's max excess over all {num(s['settings'])} settings, in the main scenario and in each "
           "sensitivity scenario. The table with these columns in confirm.md, the report of the confirmatory "
           "stage, covers the regimes with a = 150 only, so its figures, those of the main scenario included, can "
           "differ from these.", ""]
    return out + table(["Policy", "Main"] + [sc["name"] for sc in s["scenarios"]],
                       [[p] + [pct(c[i]["max_excess"]) for c in columns] for i, p in enumerate(s["policies"])])


def _scenario_tables(s: dict, sc: dict) -> List[str]:
    bar = pct(s["bars"]["bars"]["A1"]["max_excess_at_most"], 2)
    out = [f"## Sensitivity: {sc['name']}", "",
           SCENARIO_TEXT[sc["name"]] + " A check of one assumption, not a second main result. Every regime of the "
           "main scenario was run, and the passage reader is the one the main scenario chose. "
           f"{num(sc['ledger_questions'])} question costings took the ledger path.", ""]
    out += table(["Inner reader", "Reader", "Calibration questions", "Calibration miss rate"],
                 [[c["inner"], c["reader"], num(c["calibration_questions"]), pct(c["miss_rate"])]
                  for c in sc["calibration"]])
    out += [f"Each policy's max excess over the {num(s['settings'])} settings, where it occurs, the interval of "
            f"its excess there, its mean excess and how many settings are above {bar}, the reference line.", ""]
    out += table(["Policy", "Max excess", "Worst setting", "95% CI", "Mean excess", f"Settings above {bar}"],
                 [[r["policy"], pct(r["max_excess"]), confirm._where(r),
                   ci(*r["ci"], single=r["single_doc"]) if r["ci"] else "n/a", pct(r["mean_excess"]),
                   num(r["above_a1_bar"])] for r in sc["max_excess"]])
    out += ["Each policy's max excess over the settings with each value of a. The report of the confirmatory "
            "stage gives this scenario at a = 150 only.", ""]
    by_a = sc["max_excess_by_a"]
    return out + table(["Policy"] + [f"a = {num(r['a'])}" for r in by_a],
                       [[p] + [pct(r["max_excess"][i]) for r in by_a] for i, p in enumerate(s["policies"])])


def render(s: dict) -> str:
    """sensitivity.md: an opening, each policy's max excess in the main
    scenario and in each sensitivity scenario, then each sensitivity scenario
    over all regimes. `s` is as sensitivity_summary.json holds it (rounded by
    files.clean)."""
    parts = _head(s) + _overview(s)
    for sc in s["scenarios"]:
        parts += _scenario_tables(s, sc)
    return "\n".join(parts).rstrip("\n") + "\n"
