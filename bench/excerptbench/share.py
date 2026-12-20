"""Share stage: each excess of the package beside the same difference as a share of the session's cost.

Every cost of the package is net of what the policies share:
costs.read_cost is the ledger cost of the session with the read minus that
of the same session with an empty read. So every excess there is a share of
the cost that depends on the read, not of what the session costs. This
stage sets a second yardstick beside it. For a block, with
g = costs.Regime(C, T, a) and p its profile:

  shared part: costs.bill(costs.read_calls([0], g), p, g.c0).total, the
    term costs.read_cost subtracts: the user message, one tool call, the
    answer and the T later calls, with the context read from the cache on
    every call; what the context cost to build is not in it;
  best fixed cost: the smallest cost in the block among the price-blind
    policies;
  read share: best / (shared + best);
  excess on the read's cost of a cost x: x / best - 1, the excess of the
    rest of the package;
  excess on the session's cost of x: (x - best) / (shared + best), which is
    the excess on the read's cost times the read share.

The stage reads one file of its directory, session_length_summary.json or
confirm_summary.json, and takes every value as that file holds it, rounded
to six significant digits; it reads no data. Per dataset, in the order of
the blocks, it gives the values of each setting, the read share over the
settings, the largest excess of each policy per inner reader, the reference
setting, and both yardsticks for the session-length report and its mixed
workload. Nothing in it is random, and nothing has a bar.
"""
from __future__ import annotations

import math
import statistics
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from . import confirm, costs, predict, session_length
from .files import InputError, clean, write_json
from .report import NAMES_OF, num, pct, table

SUMMARY = "share_summary.json"
REPORT = "share.md"
SOURCES = (session_length.SUMMARY, confirm.SUMMARY)  # a directory must hold exactly one
PICK = "per-regime pick"  # in the mixed workload, the cheapest price-blind policy of each regime
AT = ("profile", "C", "T", "a")  # with the inner reader, a setting
INTEGER = "an integer a float can hold"
NUMBER = "a finite number a float can hold"
TOLD_OR_INTEGER = f"told or {INTEGER}"
KINDS: Dict[str, Callable[[object], bool]] = {
    "a string": lambda v: isinstance(v, str),
    INTEGER: lambda v: type(v) is int and _finite(v),  # a boolean is not one
    NUMBER: lambda v: type(v) in (int, float) and _finite(v),
    "an object": lambda v: isinstance(v, dict),
    "a list": lambda v: isinstance(v, list),
    TOLD_OR_INTEGER: lambda v: v == confirm.TOLD or KINDS[INTEGER](v),
}
SETTING_KINDS = (("inner", "a string"), ("profile", "a string"), ("C", INTEGER), ("T", INTEGER), ("a", INTEGER))


# ---------------------------------------------------------------- the definitions

def shared_part(b: dict) -> float:
    """The ledger cost of the session of block b with an empty read: the term costs.read_cost subtracts."""
    g = costs.Regime(b["C"], b["T"], b["a"])
    return float(costs.bill(costs.read_calls([0], g), costs.PROFILES[b["profile"]], g.c0).total)


def excesses(x: float, best: float, shared: float) -> Tuple[float, float]:
    """The excess of a cost x on the read's cost and on the session's cost, where
    `best` is the best fixed cost and `shared` the shared part."""
    return x / best - 1, (x - best) / (shared + best)


# ---------------------------------------------------------------- reading the summary

def _finite(v: object) -> bool:
    """Whether v, an int or a float, is finite and a float can hold it: json
    reads NaN, Infinity and integers of any size."""
    try:
        return math.isfinite(v)  # type: ignore[arg-type]
    except OverflowError:  # an integer too large for a float
        return False


def _join(where: str, key: object) -> str:
    return f"{where}.{key}" if where else str(key)


def _field(record: dict, key: str, kind: str, where: str = "") -> Any:
    """record[key], refused when it is missing or not `kind`; the error names the field."""
    confirm._need(key in record, _join(where, key), "missing")
    confirm._need(KINDS[kind](record[key]), _join(where, key), f"expected {kind}")
    return record[key]


def _list(record: dict, key: str, kind: str, where: str = "", n: Optional[int] = None) -> list:
    """record[key] as a list whose items are each `kind`, n of them when n is given."""
    values = _field(record, key, "a list", where)
    ok = all(KINDS[kind](v) for v in values) and n in (None, len(values))
    count = "" if n is None else f"{n} "
    confirm._need(ok, _join(where, key), f"expected a list of {count}items, each {kind}")
    return values


def _index(record: dict, key: str, kinds: Sequence[Tuple[str, str]], where: str
           ) -> Dict[tuple, Tuple[dict, str]]:
    """The objects of the list record[key] by their values of the fields `kinds`
    names, each with the field that holds it; the first of equal values counts."""
    out: Dict[tuple, Tuple[dict, str]] = {}
    for i, item in enumerate(_list(record, key, "an object", where)):
        field = f"{_join(where, key)}.{i}"
        out.setdefault(tuple(_field(item, k, kind, field) for k, kind in kinds), (item, field))
    return out


def _find(index: Dict[tuple, Tuple[dict, str]], key: tuple, field: str, what: str) -> Tuple[dict, str]:
    """The object of `key` in an index made by _index, and the field that holds it."""
    confirm._need(key in index, field, f"no record of {what}")
    return index[key]


def _blocks(s: dict, policies: Sequence[str], blind: Sequence[str]) -> List[dict]:
    """The summary's blocks, at least one, each checked for the fields this
    stage reads, for a setting no earlier block of its dataset has, and for a
    best fixed cost above 0, which every excess divides by."""
    blocks = _list(s, "blocks", "an object")
    confirm._need(bool(blocks), "blocks", "expected at least one block")
    seen: Dict[tuple, str] = {}
    for i, b in enumerate(blocks):
        where = f"blocks.{i}"
        for key, kind in (("dataset", "a string"),) + SETTING_KINDS:
            _field(b, key, kind, where)
        confirm._need(b["dataset"] in NAMES_OF, f"{where}.dataset", f"unknown dataset {b['dataset']!r}")
        confirm._need(b["profile"] in costs.PROFILES, f"{where}.profile", f"unknown profile {b['profile']!r}")
        setting = tuple(b[k] for k in ("dataset",) + confirm.SETTING)
        confirm._need(setting not in seen, where,
                      f"repeats the setting of {seen.get(setting)}, {b['dataset']} at {confirm._where(b)}")
        seen[setting] = where
        cost = _list(b, "cost", NUMBER, where, len(policies))
        confirm._need(min(cost[policies.index(k)] for k in blind) > 0, f"{where}.cost",
                      "the best fixed cost, the smallest cost of a price-blind policy, is not above 0")
    return blocks


def _report(s: dict, name: str, dataset: str) -> Tuple[dict, str]:
    """The session-length report of `dataset` and the field that holds it: a
    session-length summary holds one per dataset, a confirm summary that of
    its bars file's dataset."""
    if name == session_length.SUMMARY:
        reports = _field(s, "session_length", "an object")
        return _field(reports, dataset, "an object", "session_length"), f"session_length.{dataset}"
    named = _field(_field(s, "bars", "an object"), "dataset", "a string", "bars")
    confirm._need(named == dataset, "bars.dataset", f"is {named!r}, but a block is of {dataset!r}")
    return _field(s, "session_length", "an object"), "session_length"


def source(s: dict, name: str, digest: str) -> dict:
    """The file read and its SHA-256; for a confirm summary also the SHA-256 of
    its bars file, its test split and whether it is a replay."""
    out = {"file": name, "sha256": digest}
    if name == confirm.SUMMARY:
        bars = _field(s, "bars", "an object")
        out.update(bars_sha256=_field(s, "bars_sha256", "a string"),
                   test_split=_field(bars, "test_split", "a string", "bars"), replay="replay" in s)
    return out


# ---------------------------------------------------------------- the results

def _groups(records: Sequence[dict], *keys: str) -> Dict[tuple, List[int]]:
    """The positions of `records` by their values of `keys`, in the order those values first occur."""
    out: Dict[tuple, List[int]] = {}
    for i, r in enumerate(records):
        out.setdefault(tuple(r[k] for k in keys), []).append(i)
    return out


def _setting(b: dict, policies: Sequence[str], blind: Sequence[str]) -> dict:
    """Result 1 of block b: its setting, shared part, best fixed cost and read
    share, and each policy's excess on the read's cost and on the session's
    cost, in `policies` order."""
    shared = shared_part(b)
    best = min(b["cost"][policies.index(k)] for k in blind)
    on_read, on_session = zip(*(excesses(x, best, shared) for x in b["cost"]))
    return {**{k: b[k] for k in ("dataset",) + confirm.SETTING}, "shared": shared, "best_fixed_cost": best,
            "read_share": best / (shared + best), "on_read": list(on_read), "on_session": list(on_session)}


def _spread(rows: Sequence[dict]) -> dict:
    """How many settings `rows` holds, and the smallest, median and largest of their read shares."""
    shares = [r["read_share"] for r in rows]
    return {"settings": len(shares), "min": min(shares), "median": statistics.median(shares),
            "max": max(shares)}


def _read_share(rows: List[dict]) -> Tuple[dict, List[dict]]:
    """Result 2 over one dataset's settings: _spread with the setting of the
    largest, the first where it occurs; and _spread for each value of C."""
    shares = [r["read_share"] for r in rows]
    top, dataset = rows[shares.index(max(shares))], rows[0]["dataset"]
    by_c = [{"dataset": dataset, "C": c, **_spread([rows[i] for i in idx])}
            for (c,), idx in _groups(rows, "C").items()]
    return {"dataset": dataset, **_spread(rows), **{k: top[k] for k in confirm.SETTING}}, by_c


def _largest(rows: Sequence[dict], on_read: Sequence[float], on_session: Sequence[float]) -> dict:
    """The largest of each excess over `rows`, settings of one inner reader,
    each with the setting of the first where it occurs, as confirm.max_excess finds it."""
    out = {}
    for key, column in (("on_read", on_read), ("on_session", on_session)):
        n = column.index(max(column))
        out[key] = {"excess": column[n], **{k: rows[n][k] for k in AT}}
    return out


def _largest_excess(rows: List[dict], policies: Sequence[str]) -> List[dict]:
    """Result 3: for each inner reader and policy, the largest excess on each yardstick."""
    out = []
    for (inner,), idx in _groups(rows, "inner").items():
        group = [rows[i] for i in idx]
        out += [{"dataset": group[0]["dataset"], "inner": inner, "policy": policy,
                 **_largest(group, [r["on_read"][j] for r in group], [r["on_session"][j] for r in group])}
                for j, policy in enumerate(policies)]
    return out


def _reference(rows: List[dict], blocks: List[dict], policies: Sequence[str], blind: Sequence[str]
               ) -> List[dict]:
    """Result 4: for each inner reader with a setting at predict.REFERENCE, the
    result 1 of its block there, with the block's costs and the first
    price-blind policy that has the best fixed cost."""
    out = []
    for idx in _groups(rows, "inner").values():
        at = [i for i in idx if all(rows[i][k] == predict.REFERENCE[k] for k in AT)]
        if at:
            r, b = rows[at[0]], blocks[at[0]]
            name = next(k for k in blind if b["cost"][policies.index(k)] == r["best_fixed_cost"])
            out.append(dict(r, best_fixed=name, cost=b["cost"]))
    return out


def _covered(report: dict, where: str, policies: Sequence[str]) -> Tuple[List[str], List[int]]:
    """The policies a session-length report covers and the values of T they may assume."""
    covered = _list(report, "policies", "a string", where)
    confirm._need(set(covered) <= set(policies), f"{where}.policies",
                  "names a policy that policies does not list")
    return covered, _list(report, "assumed", INTEGER, where)


def _variant_costs(b: dict, policies: Sequence[str], covered: Sequence[str], assumed: Sequence[int],
                   index: Dict[tuple, Tuple[dict, str]], where: str) -> Dict[tuple, float]:
    """Each variant's cost in the setting of block b, by (policy, assumption):
    the block's cost of the policy when told, otherwise the entry of the
    report's costs for that setting and policy, whose list is in `assumed` order."""
    out = {}
    for policy in covered:
        r, field = _find(index, tuple(b[k] for k in confirm.SETTING) + (policy,), f"{where}.costs",
                         f"{policy} at {confirm._where(b)}")
        out.update(zip([(policy, t) for t in assumed], _list(r, "cost", NUMBER, field, len(assumed))))
        out[(policy, confirm.TOLD)] = b["cost"][policies.index(policy)]
    return out


def _session_length(rows: List[dict], cost: List[Dict[tuple, float]], variants: Sequence[tuple],
                    blind: Sequence[str], largest: List[dict]) -> List[dict]:
    """Result 5: for each inner reader, the largest excess on each yardstick of
    every variant, from its cost in each setting (`cost`, by row), and beside
    them that of every price-blind policy, which `largest` (result 3) holds,
    with no assumption."""
    fixed = {(r["inner"], r["policy"]): r for r in largest}
    out = []
    for (inner,), idx in _groups(rows, "inner").items():
        group = [rows[i] for i in idx]
        for policy, t in variants:
            pairs = [excesses(cost[i][(policy, t)], rows[i]["best_fixed_cost"], rows[i]["shared"])
                     for i in idx]
            out.append({"dataset": group[0]["dataset"], "inner": inner, "policy": policy, "assumed": t,
                        **_largest(group, [x for x, _ in pairs], [y for _, y in pairs])})
        out += [dict(fixed[(inner, k)], assumed=None) for k in blind]
    return out


def _workload(rows: List[dict], report: dict, where: str, blind: Sequence[str], variants: Sequence[tuple]
              ) -> List[dict]:
    """Result 6: for each inner reader and profile, the mixed workload's shared
    part (the sum of those of its settings), the best single fixed policy the
    report names, its workload cost, which must be above 0, and the read
    share, and the workload cost and the excess on each yardstick of each
    price-blind policy, the per-regime pick and each variant, one record
    each."""
    fixed = _index(report, "workload_fixed", SETTING_KINDS[:2], where)
    varied = _index(report, "workload_variants",
                    SETTING_KINDS[:2] + (("policy", "a string"), ("assumed", TOLD_OR_INTEGER)), where)
    out = []
    for (inner, profile), idx in _groups(rows, "inner", "profile").items():
        shared = math.fsum(rows[i]["shared"] for i in idx)
        r, field = _find(fixed, (inner, profile), f"{where}.workload_fixed", f"{inner}, {profile}")
        fixed_cost = _list(r, "fixed_cost", NUMBER, field, len(blind))
        name = _field(r, "best_fixed", "a string", field)
        confirm._need(name in blind, f"{field}.best_fixed", f"not a price-blind policy: {name!r}")
        best = fixed_cost[blind.index(name)]
        confirm._need(best > 0, f"{field}.fixed_cost",
                      f"the cost of the best single fixed policy, {name}, is not above 0")
        items = [(k, None, x) for k, x in zip(blind, fixed_cost)]
        items.append((PICK, None, _field(r, "per_regime_cost", NUMBER, field)))
        for policy, t in variants:
            v, at = _find(varied, (inner, profile, policy, t), f"{where}.workload_variants",
                          f"{policy}, {confirm._assumption(t)}, at {inner}, {profile}")
            items.append((policy, t, _field(v, "cost", NUMBER, at)))
        group = {"dataset": rows[idx[0]]["dataset"], "inner": inner, "profile": profile, "shared": shared,
                 "best_fixed": name, "best_fixed_cost": best, "read_share": best / (shared + best)}
        for policy, t, x in items:
            on_read, on_session = excesses(x, best, shared)
            out.append(dict(group, policy=policy, assumed=t, cost=x, on_read=on_read, on_session=on_session))
    return out


def results(s: dict, name: str) -> dict:
    """The policies, the price-blind policies and the six results, from a
    summary as the file `name`, one of SOURCES, holds it, per dataset in the
    order of its blocks. A field this reads that is missing or of the wrong
    type, a repeated setting and a best fixed cost not above 0 are each an
    InputError that names the field."""
    policies = _list(s, "policies", "a string")
    blind = _list(s, "price_blind", "a string")
    confirm._need(bool(blind) and set(blind) <= set(policies), "price_blind",
                  "expected a non-empty list of policies that policies lists")
    blocks = _blocks(s, policies, blind)
    settings = [_setting(b, policies, blind) for b in blocks]
    out: Dict[str, list] = {"settings": settings, "read_share": [], "read_share_by_C": [],
                            "largest_excess": [], "reference": [], "session_length": [], "workload": []}
    for (dataset,), idx in _groups(settings, "dataset").items():
        rows, bs = [settings[i] for i in idx], [blocks[i] for i in idx]
        report, where = _report(s, name, dataset)
        covered, assumed = _covered(report, where, policies)
        variants = [(policy, t) for policy in covered for t in [confirm.TOLD] + assumed]
        index = _index(report, "costs", SETTING_KINDS + (("policy", "a string"),), where)
        cost = [_variant_costs(b, policies, covered, assumed, index, where) for b in bs]
        overall, by_c = _read_share(rows)
        largest = _largest_excess(rows, policies)
        out["read_share"].append(overall)
        out["read_share_by_C"] += by_c
        out["largest_excess"] += largest
        out["reference"] += _reference(rows, bs, policies, blind)
        out["session_length"] += _session_length(rows, cost, variants, blind, largest)
        out["workload"] += _workload(rows, report, where, blind, variants)
    return {"policies": policies, "price_blind": blind, **out}


# ---------------------------------------------------------------- the stage

def run(out: Path) -> dict:
    """Read the one summary of `out`, compute the results and write the outputs."""
    found = [name for name in SOURCES if (out / name).is_file()]
    if len(found) != 1:
        raise InputError(f"{out}: needs exactly one of {SOURCES[0]} and {SOURCES[1]}, and it holds "
                         + ("both" if found else "neither"))
    path = out / found[0]
    raw, digest = confirm._read(path)
    content = confirm._parse(raw, path)
    if not isinstance(content, dict):
        raise InputError(f"{path}: expected a JSON object")
    try:
        summary = dict(results(content, found[0]), source=source(content, found[0], digest))
    except InputError as e:
        raise InputError(f"{path}: {e}") from None
    write_json(out / SUMMARY, summary)
    # From the rounded values the summary file holds, so that the report can be rendered again from it.
    (out / REPORT).write_text(render(clean(summary)), encoding="utf-8")
    return summary


# ---------------------------------------------------------------- the report

ON_READ, ON_SESSION = "Excess on the read's cost", "Excess on the session's cost"
YARDSTICKS = [ON_READ, "Worst setting on the read's cost", ON_SESSION, "Worst setting on the session's cost"]


def _datasets(s: dict) -> List[str]:
    return list(dict.fromkeys(r["dataset"] for r in s["settings"]))


def _assumption(t: object) -> str:
    """An assumption as confirm's report names it; none for a price-blind policy or the per-regime pick."""
    return "none" if t is None else confirm._assumption(t)


def _largest_cells(r: dict) -> List[str]:
    """Each largest excess of record r, of one inner reader, and the setting where it occurs."""
    return [cell for key in ("on_read", "on_session")
            for cell in (pct(r[key]["excess"]), confirm._where(dict(r[key], inner=r["inner"])))]


def _what(src: dict) -> str:
    """What kind of result the source file describes."""
    if src["file"] == session_length.SUMMARY:
        return ("That file holds the session-length reports of the pilot's evaluation splits, which have "
                "been seen and on which the policies were designed, so this is exploratory.")
    bars = f"with the bars file of SHA-256 {src['bars_sha256']}"
    if src["replay"]:
        return (f"That file holds a replay of the confirmatory stage, {bars}, on the {src['test_split']} "
                "split, the pilot's own evaluation split, which has been seen. It is not a confirmatory "
                "result.")
    return (f"That file holds the preregistered confirmatory run, {bars}, on its test split, "
            f"{src['test_split']}.")


def _head(s: dict) -> List[str]:
    src = s["source"]
    blind = ", ".join(s["price_blind"])
    return ["# excerptbench excess on the read's cost and on the session's cost", "",
            f"This report reads {src['file']} alone (SHA-256 {src['sha256']}). {_what(src)} The data is "
            "not read again, and no model read or answered anything.", "",
            "Every cost in excerptbench is net of what the policies share: the ledger cost of the session with "
            "the read minus that of the same session with an empty read. So every excess elsewhere in "
            "excerptbench is a share of the cost that depends on the read, not of what the session costs. This "
            "report sets a second yardstick beside it, the same difference as a share of the session's "
            "cost. In a setting (inner reader, profile and regime):", "",
            "- The shared part is the ledger cost of the session with an empty read: the user message, one "
            "tool call, the answer and the T later calls, with the context read from the cache on every "
            "call. What the context cost to build is not in it.",
            f"- The best fixed cost is the smallest cost among the price-blind policies ({blind}).",
            "- The read share is the best fixed cost over the shared part plus the best fixed cost.",
            "- The excess on the read's cost of a cost is that cost over the best fixed cost, minus 1. It "
            "is the excess of the rest of excerptbench.",
            "- The excess on the session's cost of a cost is that cost minus the best fixed cost, over the "
            "shared part plus the best fixed cost. It equals the excess on the read's cost times the read "
            "share.", "",
            "Costs are predictions from the cost model at list prices, not metered bills. Both yardsticks "
            "describe one read with the rest of the session held fixed, so neither is a share of a bill, "
            f"and a session has many reads. The values are computed from the costs as {src['file']} prints "
            "them, so a figure can differ in the last printed digit from one computed from the unrounded "
            "costs. Nothing here has a bar.", ""]


def _read_share_tables(s: dict) -> List[str]:
    out = ["## Read share", "",
           "Over all settings of a dataset and over those with each context size C: how many there are, "
           "and the smallest, the median and the largest read share. The setting of the largest of all is "
           "the first in order where it occurs.", ""]
    for r in s["read_share"]:
        rows = [["all", num(r["settings"]), pct(r["min"]), pct(r["median"]), pct(r["max"])]]
        rows += [[f"C = {num(c['C'])}", num(c["settings"]), pct(c["min"]), pct(c["median"]), pct(c["max"])]
                 for c in s["read_share_by_C"] if c["dataset"] == r["dataset"]]
        out += [f"### {NAMES_OF[r['dataset']]}", "", f"The largest read share is at {confirm._where(r)}.", ""]
        out += table(["Settings", "Count", "Smallest", "Median", "Largest"], rows)
    return out


def _largest_tables(s: dict) -> List[str]:
    out = ["## Largest excess per policy", "",
           "For each inner reader and policy, the largest excess over the inner reader's settings on each "
           "yardstick, and the setting where it occurs, the first in order when several tie. The two "
           "largest values of a policy can occur in different settings.", ""]
    for d in _datasets(s):
        out += [f"### {NAMES_OF[d]}", ""]
        out += table(["Inner reader", "Policy"] + YARDSTICKS,
                     [[r["inner"], r["policy"]] + _largest_cells(r)
                      for r in s["largest_excess"] if r["dataset"] == d])
    return out


def _reference_tables(s: dict) -> List[str]:
    out = ["## Reference setting", "",
           "Each inner reader in the reference regime and profile of predict, at which the passage reader "
           "is chosen, when the blocks hold it: the shared part, the best fixed cost and the first "
           "price-blind policy that has it, the read share, and each policy's cost with its excess on each "
           "yardstick.", ""]
    for d in _datasets(s):
        records = [r for r in s["reference"] if r["dataset"] == d]
        out += [f"### {NAMES_OF[d]}", ""]
        if not records:
            out += ["No setting of this dataset is the reference setting.", ""]
            continue
        out += table(["Setting", "Shared part", "Best fixed cost", "Best fixed policy", "Read share"],
                     [[confirm._where(r), num(r["shared"]), num(r["best_fixed_cost"]), r["best_fixed"],
                       pct(r["read_share"])] for r in records])
        out += table(["Inner reader", "Policy", "Cost", ON_READ, ON_SESSION],
                     [[r["inner"], p, num(r["cost"][i]), pct(r["on_read"][i]), pct(r["on_session"][i])]
                      for r in records for i, p in enumerate(s["policies"])])
    return out


def _session_length_tables(s: dict) -> List[str]:
    out = ["## Session length unknown on both yardsticks", "",
           "From the session-length report: a variant is a policy the report covers, told the true number "
           f"of later calls T (`{confirm.TOLD}`) or assuming a value of T. Its cost in a setting is the "
           "block's cost of the policy when told, and the report's cost under the assumption otherwise. "
           "For each inner reader: the largest excess of each variant over the inner reader's settings on "
           "each yardstick, and the setting where it occurs, the first in order when several tie; and "
           "beside them those of each price-blind policy, which assumes nothing, as in the largest excess "
           "per policy.", ""]
    for d in _datasets(s):
        out += [f"### {NAMES_OF[d]}", ""]
        out += table(["Inner reader", "Policy", "Assumption"] + YARDSTICKS,
                     [[r["inner"], r["policy"], _assumption(r["assumed"])] + _largest_cells(r)
                      for r in s["session_length"] if r["dataset"] == d])
    return out


def _workload_tables(s: dict) -> List[str]:
    out = ["## Mixed workload on both yardsticks", "",
           "The session-length report's mixed workload asks every test question once in each regime, with "
           "one inner reader and profile, and a workload cost is a sum over the regimes of mean costs. The "
           "shared part of a workload is the sum of the shared parts of its settings, its best fixed cost "
           "is the workload cost of the best single fixed policy the report names, and its read share is "
           "the best fixed cost over the shared part plus the best fixed cost. The excess on each "
           "yardstick of each price-blind policy, of the per-regime pick (the cheapest price-blind policy "
           "of each regime, which needs to know the regime) and of each variant follows from its workload "
           "cost as in a setting.", ""]
    for d in _datasets(s):
        records = [r for r in s["workload"] if r["dataset"] == d]
        first: Dict[tuple, dict] = {}
        for r in records:
            first.setdefault((r["inner"], r["profile"]), r)
        out += [f"### {NAMES_OF[d]}", ""]
        out += table(["Inner reader", "Profile", "Shared part", "Best single fixed policy", "Best fixed cost",
                      "Read share"],
                     [[r["inner"], r["profile"], num(r["shared"]), r["best_fixed"], num(r["best_fixed_cost"]),
                       pct(r["read_share"], 2)] for r in first.values()])
        out += table(["Inner reader", "Profile", "Policy", "Assumption", ON_READ, ON_SESSION],
                     [[r["inner"], r["profile"], r["policy"], _assumption(r["assumed"]), pct(r["on_read"], 2),
                       pct(r["on_session"], 2)] for r in records])
    return out


def render(summary: dict) -> str:
    """share.md, deterministic text from the summary as share_summary.json holds it (rounded by
    files.clean)."""
    parts = (_head(summary) + _read_share_tables(summary) + _largest_tables(summary)
             + _reference_tables(summary) + _session_length_tables(summary) + _workload_tables(summary))
    return "\n".join(parts).rstrip("\n") + "\n"
