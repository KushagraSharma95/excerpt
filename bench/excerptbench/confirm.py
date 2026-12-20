"""Confirm stage: the preregistered confirmatory run on a held-out split.

The pilot's pipeline runs once on a split it has not seen (the QASPER test
split), with every parameter taken from the calibration split, and four
hypotheses are judged against bars fixed in advance in a bars file. The
work comes in a fixed order:

1. `--out` must not exist or must be an empty directory; each run needs a
   new one.
2. The bars file must have the SHA-256 given with `--bars-sha256`; then it
   is validated strictly.
3. The pilot's predict_summary.json and the calibration split's data file
   must have the SHA-256 the bars file gives.
4. The readers run on the calibration split, and the calibration recomputed
   from them must equal the values the pilot published, after the same
   rounding. Until this check has passed, the test split's file is not
   opened, hashed or stat'ed.
5. The test split's file must have the SHA-256 the bars file gives; the
   readers run on it, and its documents, questions and kept questions must
   be those the bars file expects.
6. The results are computed with the pilot's own functions and the
   hypotheses are judged on unrounded values; the told costs of the
   session-length report must equal those of the main blocks. The
   calibration and test files are hashed again and must be unchanged; then
   the outputs are written, the report from the rounded values the summary
   file holds.

Every refusal is an InputError. When the test split is the pilot's own
evaluation split (replay), the results must also equal the pilot's
published blocks. Costs are predictions from the cost model at list prices,
not metered bills.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Sequence, Tuple

from . import costs, predict, retrieval
from . import datasets as ds
from .files import InputError, clean, mean, read_json, sha256, write_json, write_jsonl
from .readers import NAMES
from .report import NAMES_OF, SCENARIO_TEXT, ci, num, pct, table
from .stats import Bootstrap, percentile

ROWS = "confirm_rows.jsonl"
SUMMARY = "confirm_summary.json"
REPORT = "confirm.md"
VERSION = 1
DATASET = "qasper"
DATA_FILE = "qasper-{}-v0.3.json"  # the file of a split, as datasets.load_qasper reads it
KEYS = ("version", "dataset", "calibration_split", "test_split", "seed", "inputs", "expected", "bars",
        "token_scale")
INPUT_KEYS = ("calibration_file_sha256", "test_file_sha256", "pilot_predict_summary_sha256")
EXPECTED_KEYS = ("documents", "questions", "kept")
BAR_KEYS = {"A1": ("policy", "max_excess_at_most"), "A2": ("policies", "max_excess_at_least"),
            "A3": ("reader", "recall_upper_below"), "A4": ("policy", "against", "max_excess_gap_at_most")}
HEX64 = re.compile(r"[0-9a-fA-F]{64}")
SETTING = ("inner", "profile", "C", "T", "a")
# test_questions and test_docs are left out: they describe the pilot's own evaluation split.
CALIBRATION_FIELDS = ("reader", "calibration_questions", "passage_candidates", "miss_rate", "reads",
                      "covered", "share_bins", "size_groups")
SENSITIVITY_FIELDS = ("reader", "calibration_questions", "miss_rate")
REPLAY_FIELDS = ("test_questions", "test_docs")
COMPACT = ("dataset", "inner", "reader", "calibration_questions", "test_questions", "miss_rate")
SHOWN = 5  # differences named in an error
# The session-length report covers these policies. They may assume each number of later calls of the
# main scenario, and their mean, rounded: a session has a whole number of calls, and the ledger needs one.
COVERED = ("break-even, blind", "tuned threshold")
MEAN_T = round(sum(predict.T_VALUES) / len(predict.T_VALUES))
ASSUMED = tuple(sorted(set(predict.T_VALUES) | {MEAN_T}))
TOLD = "told"  # the variant told the true number, as in the main results
VARIANTS = tuple((policy, t) for policy in COVERED for t in (TOLD,) + ASSUMED)
FIXED = tuple((policy, None) for policy in predict.PRICE_BLIND)  # they assume nothing


def data_file(data: Path, split: str) -> Path:
    return Path(data) / DATASET / DATA_FILE.format(split)


def input_files(data: Path, bars: Path, pilot: Path) -> List[Path]:
    """The bars file, the pilot summary and the data files of the two splits the bars file names."""
    content = read_json(bars)
    return [bars, pilot] + [data_file(data, content[k]) for k in ("calibration_split", "test_split")]


# ---------------------------------------------------------------- the bars file

def _need(ok: bool, key: str, problem: str) -> None:
    if not ok:
        raise InputError(f"{key}: {problem}")


def _object(value: object, keys: Sequence[str], key: str) -> dict:
    """`value` as a JSON object with exactly `keys`."""
    _need(isinstance(value, dict), key, "expected an object")
    unknown = sorted(set(value) - set(keys))
    _need(not unknown, key, f"unknown key {', '.join(unknown)}")
    missing = [k for k in keys if k not in value]
    _need(not missing, key, f"missing key {', '.join(missing)}")
    return value  # type: ignore[return-value]


def _number(value: object, key: str, above: Optional[float] = None, at_most: Optional[float] = None,
            at_least: Optional[float] = None) -> None:
    """A finite JSON number, not a boolean, above `above`, at least `at_least`
    and at most `at_most` where given."""
    _need(type(value) in (int, float), key, "expected a number")
    try:
        finite = math.isfinite(value)
    except OverflowError:  # an integer too large for a float
        raise InputError(f"{key}: too large for a floating-point number") from None
    _need(finite, key, "must be finite")
    _need(above is None or value > above, key, f"must be above {above}")
    _need(at_least is None or value >= at_least, key, f"must be at least {at_least}")
    _need(at_most is None or value <= at_most, key, f"must be at most {at_most}")


def _name(value: object, names: Sequence[str], key: str, what: str) -> None:
    _need(isinstance(value, str) and value in names, key, f"unknown {what} {value!r}")


def validate(bars: object) -> dict:
    """The content of a bars file, checked strictly: exactly the keys of the
    format, each of its type and in its range. An error names the key."""
    b = _object(bars, KEYS, "top level")
    _need(type(b["version"]) is int and b["version"] == VERSION, "version", f"must be {VERSION}")
    _need(b["dataset"] == DATASET, "dataset", f"must be {DATASET}")
    # Only the split the pilot calibrated on can pass the calibration check, and any other
    # would be read before that check: the held-out split, for one.
    _need(b["calibration_split"] == ds.CALIBRATION, "calibration_split",
          f"must be {ds.CALIBRATION}, the split the pilot calibrated on")
    splits = ds.LIVE_SPLITS[DATASET]
    _need(b["test_split"] in splits, "test_split", f"must be one of {', '.join(splits)}")
    _need(b["test_split"] != b["calibration_split"], "test_split", "must differ from calibration_split")
    _need(type(b["seed"]) is int and b["seed"] >= 0, "seed", "expected an integer of at least 0")
    for key, value in _object(b["inputs"], INPUT_KEYS, "inputs").items():
        _need(isinstance(value, str) and HEX64.fullmatch(value) is not None, f"inputs.{key}",
              "expected 64 hex digits")
    expected = _object(b["expected"], EXPECTED_KEYS, "expected")
    for key, value in expected.items():
        _need(type(value) is int and value >= 1, f"expected.{key}", "expected an integer of at least 1")
    _need(expected["kept"] <= expected["questions"], "expected.kept", "exceeds expected.questions")
    hyp = _object(b["bars"], tuple(BAR_KEYS), "bars")
    a1, a2, a3, a4 = (_object(hyp[k], keys, f"bars.{k}") for k, keys in BAR_KEYS.items())
    _name(a1["policy"], predict.POLICIES, "bars.A1.policy", "policy")
    _number(a1["max_excess_at_most"], "bars.A1.max_excess_at_most")
    policies = a2["policies"]
    _need(isinstance(policies, list) and len(policies) > 0, "bars.A2.policies", "expected a non-empty list")
    for p in policies:
        _name(p, predict.POLICIES, "bars.A2.policies", "policy")
    _need(len(set(policies)) == len(policies), "bars.A2.policies", "names a policy twice")
    _number(a2["max_excess_at_least"], "bars.A2.max_excess_at_least")
    _name(a3["reader"], NAMES, "bars.A3.reader", "reader")
    _number(a3["recall_upper_below"], "bars.A3.recall_upper_below", above=0, at_most=1)
    _name(a4["policy"], predict.POLICIES, "bars.A4.policy", "policy")
    _name(a4["against"], predict.POLICIES, "bars.A4.against", "policy")
    _need(a4["against"] != a4["policy"], "bars.A4.against", "must differ from bars.A4.policy")
    _number(a4["max_excess_gap_at_most"], "bars.A4.max_excess_gap_at_most")
    # At least 0.5, so that no size of at least one token rounds to 0.
    _number(b["token_scale"], "token_scale", at_least=0.5, at_most=2)
    return b


def _distinct(pairs: List[Tuple[str, object]]) -> dict:
    """A JSON object; a key given twice is refused, since only one of its values would count."""
    keys = [k for k, _ in pairs]
    twice = sorted({k for k in keys if keys.count(k) > 1})
    if twice:
        raise ValueError(f"key {', '.join(twice)} given twice")
    return dict(pairs)


# ---------------------------------------------------------------- frozen inputs

def _read(path: Path) -> Tuple[bytes, str]:
    """A file's bytes and their SHA-256, from one read."""
    if not path.is_file():
        raise InputError(f"{path}: not found")
    raw = path.read_bytes()
    return raw, hashlib.sha256(raw).hexdigest()


def _parse(raw: bytes, path: Path, hook: Optional[Callable[..., dict]] = None) -> object:
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=hook)
    except (ValueError, RecursionError) as e:  # RecursionError: nesting too deep
        raise InputError(f"{path}: not valid JSON ({e})") from None


def _digest(path: Path) -> str:
    if not path.is_file():
        raise InputError(f"{path}: not found")
    return sha256(path)


def _checked(path: Path, digest: str, expected: str, source: str) -> str:
    """`digest`, the SHA-256 of `path`, refused unless it is the one `source` gives (in either case)."""
    if digest != expected.lower():
        raise InputError(f"{path}: SHA-256 is {digest}, but {source} gives {expected.lower()}")
    return digest


def read_bars(path: Path, digest: str) -> Tuple[dict, str]:
    """The validated content of the bars file and its SHA-256, refused unless that is `digest`."""
    if not HEX64.fullmatch(digest):
        raise InputError(f"--bars-sha256 {digest!r}: expected 64 hex digits")
    raw, actual = _read(path)
    _checked(path, actual, digest, "--bars-sha256")
    content = _parse(raw, path, _distinct)
    try:
        return validate(content), actual
    except InputError as e:
        raise InputError(f"{path}: {e}") from None


# ---------------------------------------------------------------- comparisons with the pilot

def _leaves(key: tuple, value: object) -> Iterator[Tuple[tuple, object]]:
    """Every scalar, empty list and empty object inside `value`, under its path."""
    if isinstance(value, dict) and value:
        for k, v in value.items():
            yield from _leaves(key + (k,), v)
    elif isinstance(value, list) and value:
        for i, v in enumerate(value):
            yield from _leaves(key + (i,), v)
    else:
        yield key, value


def _records(value: object, dataset: Optional[str] = None) -> List[dict]:
    """The objects in a JSON list (none when it is not a list), only those of `dataset` when given."""
    if not isinstance(value, list):
        return []
    return [r for r in value if isinstance(r, dict) and (dataset is None or r.get("dataset") == dataset)]


def _fields(record: dict, names: Sequence[str]) -> dict:
    return {k: record[k] for k in names if k in record}


def _setting(block: dict) -> tuple:
    return tuple(block.get(k) for k in SETTING)


def _label(path: tuple) -> str:
    return " / ".join(str(k) for k in path)


def compare(published: Dict[tuple, object], recomputed: Dict[tuple, object], what: str) -> int:
    """How many values were compared. Recomputed values must be cleaned as
    files.write_json cleans them. Any difference is refused, and so is a
    value missing from the pilot file or one there that was not recomputed;
    the error names the first few."""
    problems = []
    for path, value in recomputed.items():
        if path not in published:
            problems.append(f"{_label(path)}: missing from the pilot file")
        elif published[path] != value:
            problems.append(f"{_label(path)}: published {published[path]!r}, recomputed {value!r}")
    problems += [f"{_label(path)}: in the pilot file, not recomputed"
                 for path in published if path not in recomputed]
    if problems:
        more = f"; and {len(problems) - SHOWN} more" if len(problems) > SHOWN else ""
        raise InputError(f"{what} differs from the pilot's published values ({len(problems)} of "
                         f"{len(recomputed)} values): " + "; ".join(problems[:SHOWN]) + more)
    return len(recomputed)


def published_calibration(pilot: dict, dataset: str) -> Dict[tuple, object]:
    """The values of the pilot's summary that the calibration check compares, by path."""
    out: Dict[tuple, object] = {}
    for c in _records(pilot.get("calibration"), dataset):
        out.update(_leaves(("calibration", c.get("inner")), _fields(c, CALIBRATION_FIELDS)))
    for b in _records(pilot.get("blocks"), dataset):
        if "tuned_theta" in b:
            out[("tuned_theta",) + _setting(b)] = b["tuned_theta"]
    for sc in _records(pilot.get("sensitivity")):
        for c in _records(sc.get("calibration"), dataset):
            out.update(_leaves((sc.get("name"), c.get("inner")), _fields(c, SENSITIVITY_FIELDS)))
    return out


def recomputed_calibration(rows: Sequence[dict], dataset: str, split: str) -> Dict[tuple, object]:
    """The same values recomputed from the calibration split's rows, by path:
    each inner reader's calibration record of the main scenario (`reader`
    covers the choice of passage reader), the tuned threshold of every
    setting, and the compact calibration of each sensitivity scenario."""
    passage, cand = predict.best_passages(rows, dataset, split)
    readers = {inner: passage if inner == "best passages" else inner for inner in predict.INNER}
    out: Dict[tuple, object] = {}
    for inner, reader in readers.items():
        cal = predict.Calibration(predict.outcomes(rows, dataset, split, reader), predict.MAIN.follow)
        record = {"reader": reader, "calibration_questions": len(cal.outs),
                  "passage_candidates": cand if inner == "best passages" else None, **cal.record()}
        out.update(_leaves(("calibration", inner), clean(_fields(record, CALIBRATION_FIELDS))))
        for name in costs.CACHED:
            for c, t, a in predict.regimes(predict.MAIN.a_values):
                out[("tuned_theta", inner, name, c, t, a)] = predict.tuned_theta(
                    cal.outs, costs.Regime(c, t, a), costs.PROFILES[name])
    for sc in predict.SENSITIVITY:
        for inner, reader in readers.items():
            cal = predict.Calibration(predict.outcomes(rows, dataset, split, reader, sc), sc.follow)
            out.update(_leaves((sc.name, inner), clean(
                {"reader": reader, "calibration_questions": len(cal.outs), "miss_rate": cal.q})))
    return out


def replay(pilot: dict, dataset: str, split: str, calibration: Sequence[dict],
           blocks: Sequence[dict]) -> dict:
    """On the pilot's own evaluation split: every main-scenario block, and the
    test counts of the calibration records, must equal the pilot's."""
    published: Dict[tuple, object] = {}
    recomputed: Dict[tuple, object] = {}
    for b in _records(pilot.get("blocks"), dataset):
        published.update(_leaves(("block",) + _setting(b), b))
    for b in blocks:
        recomputed.update(_leaves(("block",) + _setting(b), clean(b)))
    for c in _records(pilot.get("calibration"), dataset):
        published.update(_leaves(("calibration", c.get("inner")), _fields(c, REPLAY_FIELDS)))
    for c in calibration:
        recomputed.update(_leaves(("calibration", c["inner"]), _fields(c, REPLAY_FIELDS)))
    compare(published, recomputed, f"the replay on {split}")
    return {"blocks": len(blocks), "equal": True}


# ---------------------------------------------------------------- results

def max_excess(blocks: Sequence[dict]) -> List[dict]:
    """For each policy, in POLICIES order, its largest excess over `blocks`
    and the setting of the first block where it occurs. The excess in a
    block is as in `predict.regret`: the policy's mean cost over the
    cheapest mean cost among the price-blind policies, minus 1, from
    unrounded costs."""
    blind = [predict.POLICIES.index(k) for k in predict.PRICE_BLIND]
    excess = [[x / min(b["cost"][i] for i in blind) - 1 for x in b["cost"]] for b in blocks]
    out = []
    for i, policy in enumerate(predict.POLICIES):
        column = [e[i] for e in excess]
        n = column.index(max(column))
        out.append({"policy": policy, "max_excess": column[n], **{k: blocks[n][k] for k in SETTING}})
    return out


def excess_intervals(cost: Dict[str, Sequence[float]], values: Sequence[Sequence[float]],
                     boot: Bootstrap) -> List[Tuple[float, float]]:
    """For each list of per-question costs in `values`, the 2.5% and 97.5%
    percentiles, over the resamples of `boot`, of its resampled mean over
    the smallest resampled mean cost of the price-blind policies, minus 1.
    `cost` holds per-question costs by policy, the price-blind ones among
    them; their resampled means are drawn once for all of `values`."""
    low = [min(m) for m in zip(*(boot.resampled_means(cost[k]) for k in predict.PRICE_BLIND))]
    out = []
    for v in values:
        excess = [m / b - 1 for m, b in zip(boot.resampled_means(v), low)]
        out.append((percentile(excess, 0.025), percentile(excess, 0.975)))
    return out


def excess_interval(cost: Dict[str, Sequence[float]], policy: str, boot: Bootstrap) -> Tuple[float, float]:
    """The 2.5% and 97.5% percentiles, over the resamples of `boot`, of the
    policy's resampled mean cost over the smallest resampled mean cost of
    the price-blind policies, minus 1. `cost` holds per-question costs by
    policy."""
    return excess_intervals(cost, [cost[policy]], boot)[0]


def _test_split(rows: Sequence[dict], bars: dict, calibration: Sequence[dict]
                ) -> Tuple[Dict[str, List[predict.Outcome]], Dict[str, predict.Calibration], Bootstrap]:
    """Each inner reader's test outcomes and calibration, and the plan that
    resamples the test documents as the main-scenario blocks do."""
    dataset = bars["dataset"]
    readers = {c["inner"]: c["reader"] for c in calibration}
    test = {k: predict.outcomes(rows, dataset, bars["test_split"], v) for k, v in readers.items()}
    cal = {k: predict.Calibration(predict.outcomes(rows, dataset, bars["calibration_split"], v))
           for k, v in readers.items()}
    docs = [o.doc_id for o in test[predict.INNER[0]]]
    return test, cal, Bootstrap(len(docs), docs, predict.RESAMPLES, seed=f"{bars['seed']}|predict|{dataset}")


def _question_costs(outs: Sequence[predict.Outcome], cal: predict.Calibration, g: costs.Regime,
                    p: costs.Profile) -> Dict[str, List[float]]:
    """Each policy's cost of each question in regime g at profile p."""
    per, _, _ = predict.policy_costs(outs, cal, g, p)
    return {k: [x[0] for x in v] for k, v in per.items()}


def intervals(rows: Sequence[dict], bars: dict, calibration: Sequence[dict],
              records: Sequence[dict]) -> List[dict]:
    """The max excess records, each with a 95% bootstrap interval of the
    policy's excess at its worst setting (None for the oracle). Documents
    are resampled with the plan the main-scenario blocks use."""
    test, cal, boot = _test_split(rows, bars, calibration)
    out = []
    for r in records:
        interval = None
        if r["policy"] != predict.ORACLE:
            cost = _question_costs(test[r["inner"]], cal[r["inner"]], costs.Regime(r["C"], r["T"], r["a"]),
                                   costs.PROFILES[r["profile"]])
            interval = list(excess_interval(cost, r["policy"], boot))
        out.append(dict(r, ci=interval, single_doc=boot.k == 1))
    return out


def quantities(bars: dict, blocks: Sequence[dict]) -> Dict[str, dict]:
    """The unrounded values behind A1, A2 and A4: max excesses over `blocks`."""
    worst = {r["policy"]: r["max_excess"] for r in max_excess(blocks)}
    a1, a2, a4 = (bars["bars"][k] for k in ("A1", "A2", "A4"))
    return {
        "A1": {"policy": a1["policy"], "max_excess": worst[a1["policy"]]},
        "A2": {"max_excess": [{"policy": p, "max_excess": worst[p]} for p in a2["policies"]]},
        "A4": {"policy": a4["policy"], "max_excess": worst[a4["policy"]], "against": a4["against"],
               "against_max_excess": worst[a4["against"]],
               "gap": worst[a4["policy"]] - worst[a4["against"]]},
    }


def hypotheses(bars: dict, blocks: Sequence[dict], recall: Sequence[dict]) -> List[dict]:
    """A1 to A4, each with its id, its bar, the observed values and whether it
    passed, judged on unrounded values. `blocks` are the main scenario's and
    `recall` the records of `retrieval.summarize`."""
    b, q = bars["bars"], quantities(bars, blocks)
    want = (bars["dataset"], bars["test_split"], retrieval.PRIMARY, "all", b["A3"]["reader"])
    rec = next(r for r in recall
               if (r["dataset"], r["split"], r["variant"], r["subset"], r["reader"]) == want)
    least = b["A2"]["max_excess_at_least"]
    short = [r["policy"] for r in q["A2"]["max_excess"] if not r["max_excess"] >= least]
    return [
        {"id": "A1", "bar": b["A1"], "observed": q["A1"],
         "passed": q["A1"]["max_excess"] <= b["A1"]["max_excess_at_most"]},
        {"id": "A2", "bar": b["A2"], "observed": dict(q["A2"], short=short), "passed": not short},
        {"id": "A3", "bar": b["A3"], "observed": _fields(rec, ("n", "recall", "recall_lo", "recall_hi")),
         "passed": rec["recall_hi"] < b["A3"]["recall_upper_below"]},
        {"id": "A4", "bar": b["A4"], "observed": q["A4"],
         "passed": q["A4"]["gap"] <= b["A4"]["max_excess_gap_at_most"]},
    ]


def scale_rows(rows: Sequence[dict], scale: float) -> List[dict]:
    """Rows with every recorded size times `scale`, rounded half up: file
    tokens, delivered tokens, covered tokens (None stays None) and each
    call's tokens. The scale counts as the decimal it is written as, so 10
    tokens at 1.15 are 11.5 and become 12."""
    s = Fraction(str(scale))

    def up(n: int) -> int:
        return math.floor(n * s + Fraction(1, 2))

    return [dict(r, file_tokens=up(r["file_tokens"]), tokens=up(r["tokens"]),
                 covered=None if r["covered"] is None else up(r["covered"]),
                 call_tokens=[up(x) for x in r["call_tokens"]]) for r in rows]


def _sensitivity(sc: predict.Scenario, calibration: Sequence[dict], blocks: Sequence[dict]) -> dict:
    """A sensitivity scenario: its name, rule, follow-up and a values, compact
    calibration, regret over the regime sets it covers, and the ledger count.
    These are the fields of the pilot's sensitivity record except `blocks`,
    the scenario's blocks at the reference setting, which are left out."""
    sets = {k: v for k, v in predict.REGIME_SETS.items() if set(v) <= set(sc.a_values)}
    return {"name": sc.name, "rule": sc.rule, "follow": sc.follow, "a_values": list(sc.a_values),
            "calibration": [{k: c[k] for k in COMPACT} for c in calibration],
            "regret": predict.regret(blocks, sets),
            "ledger_questions": sum(b["ledger_questions"] for b in blocks)}


# ---------------------------------------------------------------- session length

def reads_whole(policy: str, outs: Sequence[predict.Outcome], cal: predict.Calibration, ga: costs.Regime,
                p: costs.Profile) -> List[bool]:
    """Whether `policy`, one of COVERED, reads each question whole when it
    decides for regime `ga` with the calibration `cal`."""
    if policy == "tuned threshold":
        theta = predict.tuned_theta(cal.outs, ga, p)
        return [o.f <= theta for o in outs]
    pr = predict.Prices(ga, p)
    # The blind rule sees the file size alone, so one decision serves every question on a file of that size.
    whole = {f: not pr.decide_blind(f, cal) for f in {o.f for o in outs}}
    return [whole[o.f] for o in outs]


def _paid(whole: Sequence[bool], cost: Dict[str, List[float]]) -> List[float]:
    """Each question's cost when it is read whole where `whole` says so and
    with the inner reader elsewhere. `cost` is _question_costs in the true
    regime, where always whole and always inner pay those two costs."""
    return [w if d else i for d, w, i in zip(whole, cost["always whole"], cost["always inner"])]


def assumed_costs(outs: Sequence[predict.Outcome], cal: predict.Calibration, p: costs.Profile
                  ) -> Tuple[Dict[tuple, Dict[str, List[float]]], Dict[object, List[float]]]:
    """One inner reader at the prices of profile p, in each regime (C, T, a)
    of the main scenario: each covered policy's mean cost under each assumed
    value, in ASSUMED order, by regime and policy; and each question's cost
    summed over the regimes, by price-blind policy and by variant. A decision
    depends on the assumed regime alone, so regimes that differ only in T
    share it."""
    decided: Dict[tuple, List[bool]] = {}
    means: Dict[tuple, Dict[str, List[float]]] = {}
    paid: Dict[object, List[List[float]]] = defaultdict(list)
    for c, t, a in predict.regimes():
        cost = _question_costs(outs, cal, costs.Regime(c, t, a), p)
        for k in predict.PRICE_BLIND:
            paid[k].append(cost[k])
        means[(c, t, a)] = {policy: [] for policy in COVERED}
        for policy in COVERED:
            for assumed in ASSUMED:
                key = (policy, c, assumed, a)
                if key not in decided:
                    decided[key] = reads_whole(policy, outs, cal, costs.Regime(c, assumed, a), p)
                v = _paid(decided[key], cost)
                means[(c, t, a)][policy].append(mean(v))
                paid[(policy, assumed)].append(v)
                if assumed == t:
                    paid[(policy, TOLD)].append(v)
    return means, {k: [math.fsum(x) for x in zip(*v)] for k, v in paid.items()}


def _shared(b: dict) -> tuple:
    """A block's inner reader and its profile's prices and tier: blocks that
    agree on them have the same costs, as in predict._blocks."""
    p = costs.PROFILES[b["profile"]]
    return b["inner"], p.w, p.r, p.o, p.tier


def _in_block(b: dict, means: Dict[tuple, Dict[str, List[float]]]) -> Dict[tuple, float]:
    """Mean costs in block b by (policy, assumption), for FIXED and VARIANTS:
    the block's own costs, those of the told variants included, and the
    means of assumed_costs under each assumed value."""
    out = {(k, t): b["cost"][predict.POLICIES.index(k)] for k, t in FIXED + tuple((k, TOLD) for k in COVERED)}
    for policy, values in means[(b["C"], b["T"], b["a"])].items():
        out.update({(policy, t): x for t, x in zip(ASSUMED, values)})
    return out


def told_check(blocks: Sequence[dict], per_block: Sequence[Dict[tuple, float]]) -> int:
    """How many values were compared: in every block, each covered policy's
    mean cost when it assumes the block's own T must equal the block's cost
    of that policy. `per_block` holds _in_block of each block. A difference
    is refused; the error names the first few settings and no cost, since
    costs would show results of the test split."""
    differ = [_label((policy,) + _setting(b)) for b, c in zip(blocks, per_block) for policy in COVERED
              if c[(policy, b["T"])] != c[(policy, TOLD)]]
    n = len(blocks) * len(COVERED)
    if differ:
        more = f"; and {len(differ) - SHOWN} more" if len(differ) > SHOWN else ""
        raise InputError(f"the session-length report's told costs differ from the main-scenario blocks "
                         f"({len(differ)} of {n} values): " + "; ".join(differ[:SHOWN]) + more)
    return n


def _worst_interval(r: dict, test: Dict[str, List[predict.Outcome]], cal: Dict[str, predict.Calibration],
                    boot: Bootstrap) -> List[float]:
    """The 95% bootstrap interval of a variant's excess at the setting of its
    record r, drawn as `intervals` draws it for the main policies."""
    outs, c, p = test[r["inner"]], cal[r["inner"]], costs.PROFILES[r["profile"]]
    cost = _question_costs(outs, c, costs.Regime(r["C"], r["T"], r["a"]), p)
    t = r["T"] if r["assumed"] == TOLD else r["assumed"]
    paid = _paid(reads_whole(r["policy"], outs, c, costs.Regime(r["C"], t, r["a"]), p), cost)
    return list(excess_intervals(cost, [paid], boot)[0])


def _workload(blocks: Sequence[dict], per_block: Sequence[Dict[tuple, float]], low: Sequence[float],
              cis: Dict[tuple, Dict[tuple, Tuple[float, float]]], single: bool
              ) -> Tuple[List[dict], List[dict]]:
    """The mixed workload of each inner reader and profile, which asks every
    test question once in each regime; a workload cost is the sum over the
    regimes of a mean cost. `per_block` holds _in_block of each block and
    `low` its cheapest price-blind cost. One record per inner reader and
    profile with the workload cost of each price-blind policy, the best
    single one (the first on ties) and the cost of the per-regime pick; and
    one per variant with its workload cost, its excess over the best single
    fixed policy and the interval of that excess from `cis`, by _shared key
    and variant."""
    groups: Dict[Tuple[str, str], List[int]] = {}
    for i, b in enumerate(blocks):
        groups.setdefault((b["inner"], b["profile"]), []).append(i)
    fixed_out, variant_out = [], []
    for (inner, profile), idx in groups.items():
        fixed = [math.fsum(per_block[i][k] for i in idx) for k in FIXED]
        best = min(range(len(fixed)), key=fixed.__getitem__)
        fixed_out.append({"inner": inner, "profile": profile, "fixed_cost": fixed,
                          "best_fixed": predict.PRICE_BLIND[best],
                          "per_regime_cost": math.fsum(low[i] for i in idx)})
        for policy, t in VARIANTS:
            cost = math.fsum(per_block[i][(policy, t)] for i in idx)
            variant_out.append({"inner": inner, "profile": profile, "policy": policy, "assumed": t,
                                "cost": cost, "excess": cost / fixed[best] - 1,
                                "ci": list(cis[_shared(blocks[idx[0]])][(policy, t)]), "single_doc": single})
    return fixed_out, variant_out


def session_length(rows: Sequence[dict], bars: dict, calibration: Sequence[dict],
                   blocks: Sequence[dict]) -> dict:
    """The session-length report, which has no bar: the covered policies when
    they must assume the number of later calls T. Each decides as if T were
    each value of ASSUMED, with the true C and a, and every question is
    priced in the true regime. A setting is a main-scenario block of
    `blocks`; there a policy's excess is its mean cost over the cheapest mean
    cost of the price-blind policies, minus 1. The told check comes first.
    Intervals resample the test documents with the plan the blocks use."""
    test, cal, boot = _test_split(rows, bars, calibration)
    shared: Dict[tuple, tuple] = {}
    for b in blocks:
        key = _shared(b)
        if key not in shared:
            shared[key] = assumed_costs(test[b["inner"]], cal[b["inner"]], costs.PROFILES[b["profile"]])
    per_block = [_in_block(b, shared[_shared(b)][0]) for b in blocks]
    told = told_check(blocks, per_block)
    low = [min(c[k] for k in FIXED) for c in per_block]
    excess = {k: [c[k] / m - 1 for c, m in zip(per_block, low)] for k in FIXED + VARIANTS}
    bar = bars["bars"]["A1"]["max_excess_at_most"]
    worst = []
    for policy, t in VARIANTS:
        column = excess[(policy, t)]
        n = column.index(max(column))
        r = {"policy": policy, "assumed": t, "max_excess": column[n], **{k: blocks[n][k] for k in SETTING},
             "mean_excess": mean(column), "above_a1_bar": sum(e > bar for e in column)}
        worst.append(dict(r, ci=_worst_interval(r, test, cal, boot), single_doc=boot.k == 1))
    by_inner = []
    for inner in dict.fromkeys(b["inner"] for b in blocks):
        idx = [i for i, b in enumerate(blocks) if b["inner"] == inner]
        by_inner += [{"inner": inner, "policy": policy, "assumed": t,
                      "max_excess": max(excess[(policy, t)][i] for i in idx)}
                     for policy, t in VARIANTS + FIXED]
    cis = {key: dict(zip(VARIANTS, excess_intervals(sums, [sums[v] for v in VARIANTS], boot)))
           for key, (_, sums) in shared.items()}
    fixed, variants = _workload(blocks, per_block, low, cis, boot.k == 1)
    return {"policies": list(COVERED), "assumed": list(ASSUMED), "mean_T": MEAN_T,
            "told_check": {"values": told, "equal": True},
            "costs": [{**{k: b[k] for k in SETTING}, "policy": policy,
                       "cost": [c[(policy, t)] for t in ASSUMED]}
                      for b, c in zip(blocks, per_block) for policy in COVERED],
            "max_excess": worst, "max_excess_by_inner": by_inner,
            "workload_fixed": fixed, "workload_variants": variants}


def results(rows: List[dict], bars: dict) -> dict:
    """Everything computed from the rows of both splits, with the pilot's own
    functions: the main scenario, the hypotheses, max excess with intervals,
    recall summaries and paired comparisons, the sensitivity scenarios (with
    the main scenario's passage reader), the token-scale check and the
    session-length report."""
    seed, test_split = bars["seed"], bars["test_split"]
    splits = {"datasets": (bars["dataset"],), "calibration_split": bars["calibration_split"],
              "test_split": test_split}
    calibration, blocks, chosen = predict.run_scenario(rows, predict.MAIN, seed, **splits)
    recall = retrieval.summarize(rows, seed)
    sensitivity = []
    for sc in predict.SENSITIVITY:
        cal, bs, _ = predict.run_scenario(rows, sc, seed, chosen, **splits)
        sensitivity.append(_sensitivity(sc, cal, bs))
    # The calibration, the passage choice included, is recomputed from the scaled calibration rows.
    _, scaled, _ = predict.run_scenario(scale_rows(rows, bars["token_scale"]), predict.MAIN, seed, **splits)
    return {
        "hypotheses": hypotheses(bars, blocks, recall),
        "calibration": calibration, "blocks": blocks, "regret": predict.regret(blocks),
        "max_excess": intervals(rows, bars, calibration, max_excess(blocks)),
        "recall": recall, "comparisons": retrieval.comparisons(rows, test_split),
        "sensitivity": sensitivity,
        "token_scale": {"scale": bars["token_scale"], "regret": predict.regret(scaled),
                        "max_excess": max_excess(scaled),
                        "quantities": [{"id": k, "bar": None, "observed": v}
                                       for k, v in quantities(bars, scaled).items()]},
        "session_length": session_length(rows, bars, calibration, blocks),
    }


# ---------------------------------------------------------------- the stage

def run(data: Path, out: Path, bars_path: Path, bars_sha256: str, pilot_path: Path) -> dict:
    """Check the inputs, run both splits, judge the hypotheses and write the
    outputs, in the order of the module docstring."""
    if out.exists() and not (out.is_dir() and not any(out.iterdir())):
        raise InputError(f"{out}: must not exist or must be an empty directory; each run needs a new one")
    bars, bars_digest = read_bars(bars_path, bars_sha256)
    dataset, cal_split, test_split = bars["dataset"], bars["calibration_split"], bars["test_split"]
    frozen = bars["inputs"]
    pilot_raw, pilot_digest = _read(pilot_path)
    _checked(pilot_path, pilot_digest, frozen["pilot_predict_summary_sha256"], "the bars file")
    cal_file = data_file(data, cal_split)
    cal_digest = _checked(cal_file, _digest(cal_file), frozen["calibration_file_sha256"], "the bars file")
    pilot = _parse(pilot_raw, pilot_path)
    if not isinstance(pilot, dict):
        raise InputError(f"{pilot_path}: expected a JSON object")

    cal_rows, exclusions, evidence = retrieval.run_readers(data, datasets=(dataset,), splits=(cal_split,))
    checked = compare(published_calibration(pilot, dataset),
                      recomputed_calibration(cal_rows, dataset, cal_split),
                      f"the calibration recomputed on {cal_split}")

    test_file = data_file(data, test_split)
    test_digest = _checked(test_file, _digest(test_file), frozen["test_file_sha256"], "the bars file")
    test_rows, test_exclusions, test_evidence = retrieval.run_readers(data, datasets=(dataset,),
                                                                      splits=(test_split,))
    counts = test_exclusions[dataset][test_split]
    # run_readers does not count documents, so the split is loaded once more for that count
    loaded = {"documents": len(ds.load(dataset, data, test_split).docs), "questions": counts["total"],
              "kept": counts["included"]}
    wrong = [f"{k} {loaded[k]:,} where the bars file expects {bars['expected'][k]:,}"
             for k in EXPECTED_KEYS if loaded[k] != bars["expected"][k]]
    if wrong:
        raise InputError(f"the {test_split} split does not hold what the bars file expects: "
                         + "; ".join(wrong))

    rows = cal_rows + test_rows
    summary = {
        "bars": bars, "bars_sha256": bars_digest, "seed": bars["seed"],
        "inputs": {"calibration_file_sha256": cal_digest, "test_file_sha256": test_digest,
                   "pilot_predict_summary_sha256": pilot_digest},
        "policies": list(predict.POLICIES), "price_blind": list(predict.PRICE_BLIND),
        "resamples": predict.RESAMPLES,
        "exclusions": {dataset: {**exclusions[dataset], **test_exclusions[dataset]}},
        "evidence_handling": {dataset: {**evidence[dataset], **test_evidence[dataset]}},
        "test_counts": loaded, "calibration_check": {"values": checked, "equal": True},
        **results(rows, bars),
    }
    if test_split == ds.TEST:
        summary["replay"] = replay(pilot, dataset, test_split, summary["calibration"], summary["blocks"])
    for path, digest in ((cal_file, cal_digest), (test_file, test_digest)):
        now = _digest(path)
        if now != digest:
            raise InputError(f"{path}: changed during the run (SHA-256 {digest} when checked, {now} now)")
    out.mkdir(parents=True, exist_ok=True)
    write_jsonl(out / ROWS, rows)
    summary["rows_sha256"] = sha256(out / ROWS)
    write_json(out / SUMMARY, summary)
    # From the rounded values the summary file holds, so that the report can be rendered again from it.
    (out / REPORT).write_text(render(clean(summary)), encoding="utf-8")
    return summary


# ---------------------------------------------------------------- the report

def points(x: float) -> str:
    """A difference of two shares, in percentage points."""
    return f"{num(100 * x, 2)} points"


def _quantity_rows(items: Sequence[dict]) -> List[Tuple[str, str]]:
    """(label, value as printed) of each A1, A2 and A4 quantity of hypothesis or
    quantity records: max excesses in percent, A4's gap in points."""
    out: List[Tuple[str, str]] = []
    for item in items:
        o = item["observed"]
        if item["id"] == "A1":
            out.append((f"A1: max excess of {o['policy']}", pct(o["max_excess"], 2)))
        elif item["id"] == "A2":
            out += [(f"A2: max excess of {r['policy']}", pct(r["max_excess"], 2)) for r in o["max_excess"]]
        elif item["id"] == "A4":
            out.append((f"A4: max excess of {o['policy']} minus that of {o['against']}", points(o["gap"])))
    return out


def _hypothesis_row(h: dict) -> List[str]:
    b, o = h["bar"], h["observed"]
    if h["id"] == "A1":
        bar = f"max excess of {b['policy']} at most {pct(b['max_excess_at_most'], 2)}"
        seen = pct(o["max_excess"], 2)
    elif h["id"] == "A2":
        bar = f"max excess of each of {'; '.join(b['policies'])} at least {pct(b['max_excess_at_least'], 2)}"
        seen = "; ".join(f"{r['policy']} {pct(r['max_excess'], 2)}" for r in o["max_excess"])
        seen += f"; short: {'; '.join(o['short'])}" if o["short"] else "; none falls short"
    elif h["id"] == "A3":
        bar = (f"upper end of the 95% interval of the recall of {b['reader']} below "
               f"{pct(b['recall_upper_below'], 2)}")
        seen = (f"{pct(o['recall_hi'], 2)} (recall {pct(o['recall'], 2)}, interval "
                f"{ci(o['recall_lo'], o['recall_hi'], digits=2)}, {num(o['n'])} questions)")
    else:
        bar = (f"max excess of {b['policy']} minus that of {b['against']} at most "
               f"{points(b['max_excess_gap_at_most'])}")
        seen = f"{pct(o['max_excess'], 2)} minus {pct(o['against_max_excess'], 2)} is {points(o['gap'])}"
    return [h["id"], bar, seen, "PASS" if h["passed"] else "FAIL"]


def _where(r: dict) -> str:
    return f"{r['inner']}, {r['profile']}, C = {num(r['C'])}, T = {r['T']}, a = {r['a']}"


def _head(s: dict) -> List[str]:
    bars, name = s["bars"], NAMES_OF[s["bars"]["dataset"]]
    cal, test = bars["calibration_split"], bars["test_split"]
    if "replay" in s:
        what = (f"This is a replay, not a confirmatory result: the test split, {test}, is the pilot's own "
                "evaluation split, which has already been seen. It checks the confirmatory code path "
                "against the pilot's published results.")
    else:
        what = (f"This is the preregistered confirmatory run: the pilot's pipeline, run once on the {test} "
                f"split of {name} with every parameter taken from the {cal} split, judged against bars "
                "fixed in advance.")
    out = ["# excerptbench confirmatory run", "",
           what + " No model read or answered anything. Costs are predictions from the cost model at list "
           "prices, not metered bills. Evidence recall says whether a reader delivered the text annotators "
           "marked as evidence; it is not answer accuracy.", "",
           "## What was run", "",
           f"{name}, calibration split {cal}, test split {test}, seed {bars['seed']}, bars file version "
           f"{bars['version']}. The readers ran on the {cal} split first; the {test} split's file was opened "
           "only after the calibration check below had passed.", ""]
    counts = s["exclusions"][bars["dataset"]]
    rows = [[split, role] + [num(counts[split][k]) for k in ("total", "included") + ds.REASONS]
            for split, role in ((cal, "calibration"), (test, "test"))]
    out += table(["Split", "Role", "Questions", "Included"] + [r.capitalize() for r in ds.REASONS], rows)
    n = s["test_counts"]
    out += [f"The {test} split has {num(n['documents'])} documents and {num(n['questions'])} questions, "
            f"of which {num(n['kept'])} are kept, as the bars file expects.", "",
            "## Frozen inputs", "", "Each input was checked against its SHA-256 before it was used.", ""]
    rows = [["bars file", s["bars_sha256"]],
            ["pilot predict_summary.json", s["inputs"]["pilot_predict_summary_sha256"]],
            [f"{DATA_FILE.format(cal)} (calibration split)", s["inputs"]["calibration_file_sha256"]],
            [f"{DATA_FILE.format(test)} (test split)", s["inputs"]["test_file_sha256"]]]
    return out + table(["Input", "SHA-256"], rows) + [
        f"The reader rows of both splits are in {ROWS}, SHA-256 {s['rows_sha256']}.", ""]


def _hypothesis_table(s: dict) -> List[str]:
    out = ["## Hypotheses", "",
           "Each bar was fixed in the bars file before the run. The excess of a policy in a block is its "
           "mean predicted cost over the cheapest mean cost among the price-blind policies ("
           + ", ".join(s["price_blind"]) + ") in that block, minus 1. Its max excess is the largest over all "
           f"{num(len(s['blocks']))} main-scenario blocks (inner reader, profile and regime). A3 takes the "
           "95% document bootstrap interval of the reader's recall on the test split, over all questions, "
           "under the main rule. Every comparison uses unrounded values; the table rounds them.", ""]
    rows = [_hypothesis_row(h) for h in s["hypotheses"]]
    return out + table(["Hypothesis", "Bar", "Observed", "Result"], rows)


def _calibration_text(s: dict) -> List[str]:
    out = ["## Calibration check", "",
           f"The calibration recomputed from the {s['bars']['calibration_split']} split equals the values "
           "the pilot published, after the same rounding to six significant digits: "
           f"{num(s['calibration_check']['values'])} values compared. They are, for each inner reader, its "
           "main-scenario calibration record (the reader, and so the passage choice, with the passage "
           "candidates' costs, the question count, the miss rate, the mean reads and covered tokens, the "
           "share bins and the size groups), the tuned threshold of every inner reader, profile and regime, "
           "and the reader, question count and miss rate of each sensitivity scenario's calibration.", ""]
    rows = [[c["inner"], c["reader"], num(c["calibration_questions"]), pct(c["miss_rate"])]
            for c in s["calibration"]]
    return out + table(["Inner reader", "Reader", "Calibration questions", "Calibration miss rate"], rows)


def _max_excess_table(s: dict) -> List[str]:
    out = ["## Max excess per policy", "",
           "For each policy, its max excess over the main-scenario blocks, the setting where it occurs (the "
           "first block in order when several tie), and a 95% bootstrap interval of its excess at that "
           f"setting from {num(s['resamples'])} resamples of the test documents, with the plan the blocks "
           "use. In each resample the excess is the policy's mean cost over the smallest mean cost of the "
           "price-blind policies, minus 1.", ""]
    rows = [[r["policy"], pct(r["max_excess"]), _where(r),
             ci(*r["ci"], single=r["single_doc"]) if r["ci"] else "n/a"] for r in s["max_excess"]]
    return out + table(["Policy", "Max excess", "Worst setting", "95% CI"], rows)


def _recall_tables(s: dict) -> List[str]:
    test = s["bars"]["test_split"]
    by = {(r["subset"], r["reader"]): r for r in s["recall"]
          if r["split"] == test and r["variant"] == retrieval.PRIMARY}

    def cell(r: dict) -> str:
        return f"{pct(r['recall'])} {ci(r['recall_lo'], r['recall_hi'], single=r['single_doc'])}"

    out = ["## Evidence recall on the test split", "",
           "Recall is the share of test questions for which a reader delivered every evidence unit of at "
           "least one annotator, with a 95% bootstrap interval that resamples documents.", ""]
    out += table(["Reader", "Questions", "Recall [95% CI]"],
                 [[n, num(by[("all", n)]["n"]), cell(by[("all", n)])] for n in NAMES])
    bins = [name for name, _, _ in retrieval.BINS if (f"bin: {name}", NAMES[0]) in by]
    out += ["### By file size", "",
            "Recall [95% CI] by the size of the question's file in estimated tokens.", ""]
    head = ["Reader"] + [f"{b} (n={by[('bin: ' + b, NAMES[0])]['n']})" for b in bins]
    return out + table(head, [[n] + [cell(by[("bin: " + b, n)]) for b in bins] for n in NAMES])


def _max_of(regret: Sequence[dict], regimes: str) -> List[float]:
    """Each policy's max excess over the regret records of a regime set."""
    return [max(r["excess_max"][i] for r in regret if r["regimes"] == regimes)
            for i in range(len(predict.POLICIES))]


def _sensitivity_tables(s: dict) -> List[str]:
    out: List[str] = []
    for sc in s["sensitivity"]:
        out += [f"## Sensitivity: {sc['name']}", "",
                SCENARIO_TEXT[sc["name"]] + " A check of one assumption, not a second main result. Only the "
                "regimes with a = 150 were run, and the passage reader is the one the main scenario chose. "
                f"{num(sc['ledger_questions'])} question costings took the ledger path.", ""]
        out += table(["Inner reader", "Reader", "Calibration questions", "Calibration miss rate"],
                     [[c["inner"], c["reader"], num(c["calibration_questions"]), pct(c["miss_rate"])]
                      for c in sc["calibration"]])
    columns = [_max_of(r, "a = 150") for r in [s["regret"]] + [sc["regret"] for sc in s["sensitivity"]]]
    out += ["## Max excess per policy in each scenario", "",
            "Each policy's max excess over the blocks with a = 150, in the main scenario and in each "
            "sensitivity scenario.", ""]
    return out + table(["Policy", "Main"] + [sc["name"] for sc in s["sensitivity"]],
                       [[p] + [pct(c[i]) for c in columns] for i, p in enumerate(predict.POLICIES)])


def _token_scale_tables(s: dict) -> List[str]:
    ts = s["token_scale"]
    out = ["## Token-scale check", "",
           f"Every recorded size (file tokens, delivered tokens, covered tokens and each call's tokens) was "
           f"multiplied by {ts['scale']} and rounded half up, in both splits, and the main scenario was "
           "computed again, with its calibration, the passage choice included, recomputed from the scaled "
           "calibration rows. It shows how far the results lean on the token estimator. Nothing here has "
           "a bar.", ""]
    rows = [[r["policy"], pct(m["max_excess"]), pct(r["max_excess"]), _where(r)]
            for m, r in zip(s["max_excess"], ts["max_excess"])]
    out += table(["Policy", "Max excess", "Max excess, scaled", "Worst setting, scaled"], rows)
    rows = [[label, main, scaled, "none"] for (label, main), (_, scaled)
            in zip(_quantity_rows(s["hypotheses"]), _quantity_rows(ts["quantities"]))]
    return out + table(["Quantity", "Main", "Scaled", "Bar"], rows)


def _assumption(t: object) -> str:
    """A variant's assumption as the report names it."""
    return TOLD if t == TOLD else f"assumes {num(t)}"


def _session_length_tables(s: dict) -> List[str]:
    sl, bar = s["session_length"], s["bars"]["bars"]["A1"]["max_excess_at_most"]
    assumed = [num(t) for t in sl["assumed"]]
    main = [num(t) for t in sorted({b["T"] for b in s["blocks"]})]
    out = ["## Session length unknown", "",
           "The calibrated policies in the main results are told the setting, the number of later calls "
           "T included, and a harness cannot know T when it reads a file. Here "
           + " and ".join(f"`{p}`" for p in sl["policies"])
           + f" decide as if T were {', '.join(assumed[:-1])} or {assumed[-1]} ({num(sl['mean_T'])} is "
           f"the mean of {', '.join(main[:-1])} and {main[-1]}, the values of the main scenario, rounded to "
           "a whole call), with the true context size C and tool-call size a, and every read is priced at "
           f"the true setting. `{TOLD}` is told the true T and repeats the main result: its costs computed "
           "here equal those of the main-scenario blocks in all "
           f"{num(sl['told_check']['values'])} values compared. A policy's excess in a setting is its mean "
           "cost over the cheapest mean cost among the price-blind policies of the true setting, minus 1. "
           "Nothing here has a bar.", "",
           f"For each policy and assumption: its max excess over the {num(len(s['blocks']))} main-scenario "
           "settings (inner reader, profile and regime), the setting where it occurs (the first block in "
           "order when several tie), a 95% bootstrap interval of its excess there from "
           f"{num(s['resamples'])} resamples of the test documents, with the plan the blocks use, its mean "
           f"excess over the settings, and how many settings have an excess above {pct(bar, 2)}, A1's bar, "
           "here only a reference line.", ""]
    rows = [[r["policy"], _assumption(r["assumed"]), pct(r["max_excess"]), _where(r),
             ci(*r["ci"], single=r["single_doc"]), pct(r["mean_excess"]), num(r["above_a1_bar"])]
            for r in sl["max_excess"]]
    out += table(["Policy", "Assumption", "Max excess", "Worst setting", "95% CI", "Mean excess",
                  f"Settings above {pct(bar, 2)}"], rows)
    return out + _by_inner_table(s) + _workload_tables(s)


def _by_inner_table(s: dict) -> List[str]:
    sl, variants = s["session_length"], [TOLD] + s["session_length"]["assumed"]
    by = {(r["inner"], r["policy"], r["assumed"]): r["max_excess"] for r in sl["max_excess_by_inner"]}
    rows = []
    for inner in dict.fromkeys(r["inner"] for r in sl["max_excess_by_inner"]):
        fixed = {k: by[(inner, k, None)] for k in s["price_blind"]}
        best = min(fixed, key=fixed.__getitem__)
        rows += [[inner, p] + [pct(by[(inner, p, t)]) for t in variants] + [f"{best} ({pct(fixed[best])})"]
                 for p in sl["policies"]]
    out = ["### Max excess by inner reader", "",
           "Each policy's max excess over the settings of one inner reader under each assumption, beside "
           "the smallest max excess among the price-blind policies over the same settings, with that "
           "policy's name (the first in order when several are equal in the rounded summary): what the best "
           "fixed default risks with that reader.", ""]
    return out + table(["Inner reader", "Policy"] + [_assumption(t) for t in variants]
                       + ["Best price-blind policy"], rows)


def _workload_tables(s: dict) -> List[str]:
    sl, blind, variants = s["session_length"], s["price_blind"], [TOLD] + s["session_length"]["assumed"]
    regimes = len({(b["C"], b["T"], b["a"]) for b in s["blocks"]})
    out = ["### Mixed workload", "",
           f"A mixed workload asks every test question once in each of the {num(regimes)} regimes, with one "
           "inner reader and profile. A policy's workload cost is the sum over the regimes of its mean cost. "
           "The best single fixed policy is the price-blind policy with the lowest workload cost, the first "
           "in order on ties. This table gives each price-blind policy's workload cost over that of the best "
           "single one, minus 1, and the same for picking the cheapest price-blind policy in each regime, "
           "which needs to know the regime.", ""]
    rows = []
    for r in sl["workload_fixed"]:
        low = r["fixed_cost"][blind.index(r["best_fixed"])]
        rows.append([r["inner"], r["profile"], r["best_fixed"]] + [pct(c / low - 1) for c in r["fixed_cost"]]
                    + [pct(r["per_regime_cost"] / low - 1)])
    out += table(["Inner reader", "Profile", "Best single fixed policy"] + blind + ["Per-regime pick"], rows)
    out += ["Each policy's excess over the best single fixed policy under each assumption: its workload "
            "cost over that of the best single fixed policy, minus 1, with a 95% interval from "
            f"{num(s['resamples'])} resamples of the test documents, in each of which the best single "
            "fixed policy is chosen again.", ""]
    by = {(r["inner"], r["profile"], r["policy"], r["assumed"]): r for r in sl["workload_variants"]}
    rows = []
    for r in sl["workload_fixed"]:
        for p in sl["policies"]:
            cells = [by[(r["inner"], r["profile"], p, t)] for t in variants]
            rows.append([r["inner"], r["profile"], p]
                        + [f"{pct(x['excess'])} {ci(*x['ci'], single=x['single_doc'])}" for x in cells])
    return out + table(["Inner reader", "Profile", "Policy"] + [_assumption(t) for t in variants], rows)


def _replay_text(s: dict) -> List[str]:
    if "replay" not in s:
        return []
    return ["## Replay", "",
            f"The test split is the pilot's own evaluation split. All {num(s['replay']['blocks'])} "
            "main-scenario blocks, with every value they hold, and the test question and document counts of "
            "the calibration records equal the pilot's published values after the same rounding. This "
            "validates the confirmatory code path on data that has already been seen.", ""]


def render(summary: dict) -> str:
    """confirm.md: deterministic text that can be checked without the JSON.
    `summary` is as confirm_summary.json holds it (rounded by files.clean)."""
    parts = (_head(summary) + _hypothesis_table(summary) + _calibration_text(summary)
             + _max_excess_table(summary) + _recall_tables(summary) + _sensitivity_tables(summary)
             + _token_scale_tables(summary) + _session_length_tables(summary) + _replay_text(summary))
    return "\n".join(parts).rstrip("\n") + "\n"
