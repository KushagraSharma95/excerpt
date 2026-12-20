"""Reread stage: a confirmatory run's main results recomputed with the measured rates of reading again.

The cost model prices a passage read of a question as the reader's calls,
plus one follow-up call that reads the rest of the file after a miss and
none after a hit (predict.Prices.inner). The sessions of the session study
measure how often the agent reads again. A pair of rates (r_hit, r_miss) is
the probability of the one follow-up call after an offline hit and after an
offline miss; the main scenario is the pair (0, 1). For an outcome in a
setting, w is the cost of the whole read, c0 that of the reader's calls and
c1 that of the same calls and the follow-up call (Priced). A charged pair
charges a passage read (1 - r) * c0 + r * c1, with r its rate for the
outcome's offline judgement (charged), and a whole read w. A decision pair is
what the rules are told (decisions): the price-blind policies do not change,
each break-even rule takes follow_up(q, pair) as the probability of a
follow-up call, where q is the miss rate it uses, and the tuned threshold is
tuned on the calibration outcomes charged under the pair (tuned_theta). The
hindsight oracle pays the smaller of w and the charged cost under the charged
pair (question_costs). Under (0, 1) every decision is the one
predict.policy_costs makes. Three decision pairs and four charged pairs
(DECISION, CHARGED) make twelve combinations, each over every setting of the
main scenario: each policy's max excess with its interval, mean excess and
count of settings above A1's bar, its max excess per a and per inner reader,
the quantities of A1, A2 and A4 and, for the measured charged pairs, the
smallest and the largest max excess at the corners. The corners are the four
pairs made of the ends of the charged pair's two 95% Wilson intervals, with
the decisions kept. With the decisions kept, the mean cost of every policy
but the hindsight oracle is linear in the two rates, so its excess in a
setting, that cost over the smallest of the price-blind mean costs, is
quasi-convex in them and largest at a corner of the box of the two intervals.
For those policies the largest of the max excess over the four corners is
therefore an upper bound of the max excess over the whole box; the smallest
of the four is not a lower bound; and the box of two separate 95% intervals
is not a joint 95% region.

It reads confirm_summary.json and confirm_rows.jsonl in the directory of a
finished confirm run, and the files of STUDY_FILES in the directory of the
session study. Before it computes the combinations it checks, in order:

1. The confirm run, as the sensitivity stage checks it first: steps 1 and 2
   of the token-scale stage for the fields of FIELDS, then the calibration
   records and the main-scenario blocks recomputed from the rows equal those
   of the summary; a run without settings is refused.
2. In every distinct setting, its own decisions under (0, 1) equal those of
   predict.policy_costs for every policy and question; then its own blocks
   for the decision pair as frozen and the charged pair of the main scenario
   equal the summary's.
3. The study files, read with the functions of the cc commands and their
   checks; then forecast.parameters on the calibration sessions gives the
   parameters file's p_back_hit, p_back_miss, offline_hit and offline_miss;
   measure B3 recomputed from the main sessions has the counts of the
   analysis; the analysis names the hash of the main plan and of the main
   export read; the two plans and the parameters name one model; the
   calibration plan's dataset is the main plan's; the parameters file names
   the hash of the calibration plan read and, if it records one, the SHA-256
   of the offline table read; and the predictions' manifest names the SHA-256
   of the offline table and of the parameters file read, each hash as the cc
   commands compute it.
4. The main plan's dataset and split are the bars' dataset and test split.

A group of a counted pair without sessions is refused too. An error of a
reader or check of the cc commands that names none of the files it is about
is raised again with them in front (_naming). Every refusal of the stage
itself is an InputError raised before it writes an output file. The command
line, as for every stage, reads manifest.json afterwards, so a manifest it
cannot read is reported after the stage's two files are written, with exit
status 2.

The frozen test plan says that measure B3 measures how far real behaviour is
from the main scenario and that the write-up recomputes the offline results
with the measured rates. The combination of the decision pair as frozen with
the charged pair whole file by the end, live judgement is that
recomputation: the two rates of B3, with the rules as they were frozen. The
plan did not say how a rate grouped by the live judgement enters a model
whose hits and misses are offline ones; here the rate of B3 after a live hit
is charged after an offline hit, and its rate after a live miss after an
offline miss. Every other pair and every other combination was chosen after
the sessions had been seen. This stage was added to excerptbench after the
preregistered confirmatory run had been made, so for that run this report is
an analysis added afterwards. Nothing here has a bar, and nothing here
judges a hypothesis. Costs are predictions from the cost model at list
prices, not metered bills.
"""
from __future__ import annotations

from fractions import Fraction
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Sequence, Tuple, TypeVar

from . import confirm, costs, predict, sensitivity, token_scale
from .cc import analyse, forecast, strictjson, study
from .cc import plan as plans
from .cc.spec import ARMS
from .files import InputError, clean, mean, sha256, write_json
from .report import ci, num, pct, table
from .stats import Bootstrap

SUMMARY = "reread_summary.json"
REPORT = "reread.md"
# The fields of confirm_summary.json this stage reads besides bars, policies, price_blind, resamples and replay.
FIELDS = (("bars_sha256", "a string"), ("rows_sha256", "a string"), ("calibration", "a list"), ("blocks", "a list"))
# The files of the session study the stage reads, relative to its directory.
MAIN_PLAN, CALIBRATION_PLAN = "plans/main.plan", "plans/calibration.plan"
MAIN_EXPORT, CALIBRATION_EXPORT = "exports/main.jsonl", "exports/calibration.jsonl"
PREDICTIONS = "predictions/main"
PARAMS = "params/haiku.json"
OFFLINE = "offline.jsonl"
ANALYSIS = "analysis/main/" + analyse.ANALYSIS_JSON
STUDY_FILES = (MAIN_PLAN, CALIBRATION_PLAN, MAIN_EXPORT, CALIBRATION_EXPORT, f"{PREDICTIONS}/{forecast.MANIFEST}",
               f"{PREDICTIONS}/{forecast.PREDICTIONS}", PARAMS, OFFLINE, ANALYSIS)

T = TypeVar("T")
Pair = Tuple[float, float]  # (r_hit, r_miss)
FROZEN: Pair = (0.0, 1.0)  # the main scenario: a follow-up call after every miss and after no hit
AS_FROZEN = "as frozen"
TOLD_SHARES = "told the calibrated shares"
TOLD_RATES = "told the whole-file rates of the calibration run"
MAIN_SCENARIO = "main scenario"
WHOLE_OFFLINE = "whole file by the end, offline judgement"
WHOLE_LIVE = "whole file by the end, live judgement"
FURTHER_OFFLINE = "any further read, offline judgement"
DECISION = (AS_FROZEN, TOLD_SHARES, TOLD_RATES)
# The main scenario, then first among the measured pairs the one of the recomputation the plan announced.
CHARGED = (MAIN_SCENARIO, WHOLE_LIVE, WHOLE_OFFLINE, FURTHER_OFFLINE)
# The events, judgements and sessions of the counted pairs, as the summary and the report name them.
WHOLE_BY_END = "whole file by the end"
FURTHER_READ = "any further read"
SECOND_CALL = "a second tool call"
BY_PREDICTIONS = "offline, the hit of the question's line in predictions.jsonl"
BY_TABLE = "offline, the hit of the question in offline.jsonl"
BY_SESSION = "live, the session's first_read.hit"
PAIRED = "passage sessions of the complete pairs"
OF_B3 = "passage sessions of the complete pairs that measure B3 counts"
WITH_A_READ = "usable passage sessions with a read, as forecast.parameters takes them"
# The counts and rates of a counted pair, as analyse._rates names them.
RATES = ("hits", "hit_events", "rate_hit", "rate_hit_interval", "misses", "miss_events", "rate_miss",
         "rate_miss_interval")
# The counts of measure B3 compared with analysis.json.
B3_COUNTS = tuple((k,) for k in ("sessions", "no_first_read", "first_read_whole", "no_judgement")) + tuple(
    (event, k) for event in ("whole_by_end", "further_read") for k in ("misses", "miss_events", "hits", "hit_events"))


# ---------------------------------------------------------------- the definitions

def follow_up(q: float, pair: Pair) -> float:
    """The probability of a follow-up call that a break-even rule with miss rate q takes when told the pair:
    q * r_miss + (1 - q) * r_hit, which is q itself under (0, 1)."""
    r_hit, r_miss = pair
    return q * r_miss + (1 - q) * r_hit


def charged(o: predict.Outcome, c0: float, c1: float, pair: Pair) -> float:
    """The passage cost of outcome o under the pair: (1 - r) * c0 + r * c1, with r the pair's rate for o's
    offline judgement; under (0, 1) it is predict.Prices.inner, c0 after a hit and c1 after a miss."""
    r = pair[0] if o.hit else pair[1]
    return (1 - r) * c0 + r * c1


def cheaper(c0: float, c1: float, w: float, q: float) -> bool:
    """Whether a passage read whose follow-up call comes with probability q is expected to cost less than the
    whole read w, as predict.Prices.expected and predict.Prices.decide compute it."""
    return (1 - q) * c0 + q * c1 < w


class Priced:
    """One inner reader's test and calibration outcomes priced in one regime and profile: per outcome w, c0 and
    c1 (`test`, `calibration`), and per test outcome the costs without and with its follow-up call of the
    typical session of its calibration size group that the blind rule reads (`blind`)."""

    def __init__(self, outs: Sequence[predict.Outcome], cal: predict.Calibration, g: costs.Regime,
                 p: costs.Profile):
        pr = predict.Prices(g, p)
        self.outs, self.cal, self.g, self.p = list(outs), cal, g, p

        def priced(o: predict.Outcome) -> Tuple[float, float, float]:
            return pr.cost([o.f]), pr.cost(list(o.calls)), pr.cost(list(o.calls) + [o.rest])

        self.test = [priced(o) for o in self.outs]
        self.calibration = [priced(o) for o in cal.outs]
        typical: Dict[int, Tuple[float, float]] = {}
        for o in self.outs:
            if o.f not in typical:  # as predict.Prices.decide_blind
                reads, covered, _ = cal.blind(o.f)
                rest = o.f if cal.follow == predict.WHOLE_FILE else max(o.f - covered, 0)
                typical[o.f] = pr.cost(reads), pr.cost(list(reads) + [rest])
        self.blind = [typical[o.f] for o in self.outs]


def tuned_theta(outs: Sequence[predict.Outcome], priced: Sequence[Tuple[float, float, float]], pair: Pair) -> int:
    """predict.tuned_theta with each outcome's passage cost charged under the pair: the theta for which `whole
    up to theta` has the lowest mean cost on the outcomes, from the candidates 0 and every file size, ties to
    the smallest. `priced` holds each outcome's w, c0 and c1."""
    order = sorted(range(len(outs)), key=lambda i: outs[i].f)
    best, low, run = 0, 0, 0
    for n, i in enumerate(order):
        o, (w, c0, c1) = outs[i], priced[i]
        run += w - charged(o, c0, c1, pair)
        if (n + 1 == len(order) or outs[order[n + 1]].f > o.f) and run < low:
            best, low = o.f, run
    return best


def decisions(s: Priced, pair: Pair) -> Dict[str, List[bool]]:
    """For each policy but the oracle, whether it reads the whole file on each test question when its rules are
    told the pair, as predict.policy_costs decides: the price-blind policies as there, each break-even rule
    with the probability of a follow-up call that follow_up gives, and the tuned threshold of tuned_theta."""
    theta = tuned_theta(s.cal.outs, s.calibration, pair)
    out: Dict[str, List[bool]] = {name: [] for name in predict.POLICIES if name != predict.ORACLE}
    for o, (w, c0, c1), (b0, b1) in zip(s.outs, s.test, s.blind):
        reads_whole = {
            "always whole": True,
            "always inner": False,
            "whole up to 1,200": o.f <= predict.THRESHOLDS[0],
            "whole up to 4,000": o.f <= predict.THRESHOLDS[1],
            "share rule 0.8": sum(o.calls) >= predict.SHARE * o.f,
            "tuned threshold": o.f <= theta,
            "break-even": not cheaper(c0, c1, w, follow_up(s.cal.q, pair)),
            "break-even, binned q": not cheaper(c0, c1, w, follow_up(s.cal.binned_q(o), pair)),
            "break-even, blind": not cheaper(b0, b1, w, follow_up(s.cal.blind(o.f)[2], pair)),
        }
        for name, whole in reads_whole.items():
            out[name].append(whole)
    return out


def question_costs(s: Priced, whole: Dict[str, List[bool]], pair: Pair) -> Dict[str, List[float]]:
    """Each policy's cost of each test question, in POLICIES order, with the passage reads charged under the
    pair: w where `whole` says the policy reads the whole file, the charged cost otherwise, and for the
    hindsight oracle the smaller of the two."""
    w = [x[0] for x in s.test]
    passage = [charged(o, c0, c1, pair) for o, (_, c0, c1) in zip(s.outs, s.test)]
    out = {name: [a if x else b for a, b, x in zip(w, passage, flags)] for name, flags in whole.items()}
    out[predict.ORACLE] = [b if b < a else a for a, b in zip(w, passage)]
    return {name: out[name] for name in predict.POLICIES}


# ---------------------------------------------------------------- the blocks

def _each_setting(inners: Sequence[str]) -> Iterator[Tuple[str, str, int, int, int, tuple]]:
    """Every setting in the order of the main-scenario blocks (inner reader, profile, regime), with the key that
    profiles of the same prices and tier share, as predict._blocks shares their computation."""
    for inner in inners:
        for name in costs.CACHED:
            p = costs.PROFILES[name]
            for c, t, a in predict.regimes():
                yield inner, name, c, t, a, (inner, p.w, p.r, p.o, p.tier, c, t, a)


def _same_decisions(s: Priced, where: str) -> int:
    """Step 2: in one setting, the decisions under (0, 1) equal those of predict.policy_costs, for every policy
    and test question; how many were compared."""
    per, _, _ = predict.policy_costs(s.outs, s.cal, s.g, s.p)
    own = decisions(s, FROZEN)
    own[predict.ORACLE] = [not charged(o, c0, c1, FROZEN) < w for o, (w, c0, c1) in zip(s.outs, s.test)]
    for name in predict.POLICIES:
        for i, (mine, theirs) in enumerate(zip(own[name], [x[1] for x in per[name]])):
            if mine != theirs:
                raise InputError(f"{where}: under the pair (0, 1) the policy {name} reads question {i + 1} of "
                                 f"{len(s.outs)} (document {s.outs[i].doc_id}) {'whole' if mine else 'in part'}, "
                                 f"and predict.policy_costs reads it {'whole' if theirs else 'in part'}; the "
                                 "definitions of this stage do not reproduce the main scenario")
    return len(predict.POLICIES) * len(s.outs)


def _blocks(dataset: str, test: Dict[str, List[predict.Outcome]], cal: Dict[str, predict.Calibration],
            decide: Dict[str, Pair], charge: Dict[tuple, Pair], check: bool = False
            ) -> Tuple[Dict[tuple, List[dict]], int]:
    """For each decision pair of `decide` and charged pair of `charge`, the blocks of every setting, in the
    order of the main-scenario blocks, each with its dataset, setting and mean cost per policy; with `check`,
    step 2's comparison of the decisions in every distinct setting first, and how many were compared."""
    out: Dict[tuple, List[dict]] = {(d, c): [] for d in decide for c in charge}
    done: Dict[tuple, Dict[tuple, List[float]]] = {}
    compared = 0
    for inner, name, c, t, a, key in _each_setting(list(test)):
        if key not in done:
            s = Priced(test[inner], cal[inner], costs.Regime(c, t, a), costs.PROFILES[name])
            if check:
                compared += _same_decisions(s, confirm._where({"inner": inner, "profile": name, "C": c, "T": t,
                                                               "a": a}))
            done[key] = {}
            for d, told in decide.items():
                whole = decisions(s, told)
                for k, pair in charge.items():
                    cost = question_costs(s, whole, pair)
                    done[key][(d, k)] = [mean(cost[policy]) for policy in predict.POLICIES]
        for combo, cost in done[key].items():
            out[combo].append({"dataset": dataset, "inner": inner, "profile": name, "C": c, "T": t, "a": a,
                               "cost": cost})
    return out, compared


# ---------------------------------------------------------------- the study

def _naming(paths: Sequence[Path], read: Callable[[], T]) -> T:
    """read(), a reader or check of the cc commands; its InputError, or the plan reader's PlanError, raised again
    as an InputError with `paths` in front when its message names none of them. `paths` is the file the error
    is about, or every file the call reads when that cannot be told."""
    try:
        return read()
    except (InputError, plans.PlanError) as e:
        named = any(str(p) in str(e) for p in paths)
        raise InputError(str(e) if named else f"{', '.join(str(p) for p in paths)}: {e}") from None


def _plan(path: Path) -> dict:
    """A plan read and validated by the plan reader of the cc commands; its error names the file."""
    return _naming([path], lambda: plans.load(path))


def _analysis(path: Path) -> dict:
    """analysis.json, read with strictjson as the cc commands read their files: a JSON object."""
    try:
        value = strictjson.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise InputError(f"cannot read the analysis {path}: {e.strerror or e}") from None
    except ValueError as e:  # not UTF-8 or not strict JSON
        raise InputError(f"{path}: not an analysis file ({e})") from None
    if not isinstance(value, dict):
        raise InputError(f"{path}: expected a JSON object")
    return value


def _held(path: Path, record: dict, keys: Sequence[str]) -> object:
    """The value of a file's record under `keys`; refused when it is missing."""
    value: object = record
    for k in keys:
        if not isinstance(value, dict) or k not in value:
            raise InputError(f"{path}: {' / '.join(keys)}: missing")
        value = value[k]
    return value


def _agree(path: Path, key: str, held: object, given: object, source: str) -> int:
    """1 when the value a file holds under `key` is `given`, of its type; otherwise refused, naming the file,
    the key and where `given` comes from."""
    if type(held) is not type(given) or held != given:
        raise InputError(f"{path}: {key} is {held!r}, not {given!r} ({source})")
    return 1


def _paired(records: Dict[forecast.Key, dict], plan: dict) -> List[dict]:
    """The passage-arm sessions of the plan's complete pairs, in plan order, as cc analyse forms them: the
    questions whose sessions in both arms are usable."""
    good = [r for r in forecast.plan_records(records, plan)[0] if forecast.usable(r)]
    by_arm = {arm: {r["qid"]: r for r in good if r["arm"] == arm} for arm in ARMS}
    return [by_arm["nodes"][q] for q in study.plan_questions(plan) if all(q in by_arm[arm] for arm in ARMS)]


def _counted(sessions: Sequence[dict], hit: Callable[[dict], bool], event: Callable[[dict], bool]) -> dict:
    """The counts, rates and Wilson intervals of `event` in the hit and the miss group of `sessions`."""
    hits = [r for r in sessions if hit(r)]
    misses = [r for r in sessions if not hit(r)]
    return analyse._rates(sessions, misses, hits, event, None)


def _rate(name: str, role: str, plan: Optional[str], counted: Optional[str], event: Optional[str],
          judgement: Optional[str], values: dict) -> dict:
    """A pair's record; a counted pair whose hit or miss group has no session is refused."""
    if plan is not None:
        for group, size in (("hit", "hits"), ("miss", "misses")):
            if not values[size]:
                raise InputError(f"{name}: the {group} group has no session among the {counted} of {plan}; a rate "
                                 "over nothing is not a rate")
    return {"name": name, "role": role, "plan": plan, "counted": counted, "event": event, "judgement": judgement,
            **{k: values.get(k) for k in RATES}}


def _fixed(name: str, role: str) -> dict:
    return _rate(name, role, None, None, None, None, {"rate_hit": FROZEN[0], "rate_miss": FROZEN[1]})


def _study(root: Path, bars: dict) -> Tuple[dict, List[dict], int]:
    """Steps 3 and 4 on the study in `root`: the study record (each file read with its SHA-256, the model and
    the two plans' hashes), the record of every pair, and how many values were compared."""
    main_plan, cal_plan = _plan(root / MAIN_PLAN), _plan(root / CALIBRATION_PLAN)
    offline, offline_sha = _naming([root / OFFLINE], lambda: study.load_offline(root / OFFLINE))
    main_records, main_shas = _naming([root / MAIN_EXPORT], lambda: forecast.read_exports([root / MAIN_EXPORT]))
    cal_records, _ = _naming([root / CALIBRATION_EXPORT], lambda: forecast.read_exports([root / CALIBRATION_EXPORT]))
    manifest_path = root / PREDICTIONS / forecast.MANIFEST
    manifest_sha, predictions, manifest = _naming(
        [manifest_path, root / PREDICTIONS / forecast.PREDICTIONS], lambda: forecast.verify_predictions(
            main_plan, root / PREDICTIONS, own_variant=main_plan["kind"] in plans.MAIN_KINDS))
    _naming([root / MAIN_EXPORT], lambda: analyse.check_records(main_records, main_plan, manifest_sha))
    params, params_sha = _naming([root / PARAMS], lambda: forecast.load_params(root / PARAMS))
    analysis = _analysis(root / ANALYSIS)

    compared = 0
    given = _naming([root / CALIBRATION_EXPORT, root / CALIBRATION_PLAN, root / OFFLINE],
                    lambda: forecast.parameters(cal_records, cal_plan, offline))
    for key in ("p_back_hit", "p_back_miss", "offline_hit", "offline_miss"):
        held = _held(root / PARAMS, params, (key,))
        if key in forecast.SHARE_PARAMS or isinstance(held, Fraction):  # load_params reads decimals as fractions
            held = float(held)
        compared += _agree(root / PARAMS, key, held, given[key], f"forecast.parameters on {root / CALIBRATION_EXPORT}")
    main_nodes = _paired(main_records, main_plan)
    b3 = analyse.b3(main_nodes, {s["qid"]: s["doc_id"] for s in main_plan["sessions"]}, 0, 0)  # no resample: counts
    for keys in B3_COUNTS:
        own: object = b3
        for k in keys:
            own = own[k]
        at = ("B3",) + keys
        compared += _agree(root / ANALYSIS, " / ".join(at), _held(root / ANALYSIS, analysis, at), own,
                           f"measure B3 recomputed from {root / MAIN_EXPORT}")
    for key, own, source in (("plan_sha256", plans.plan_hash(main_plan), f"the hash of {root / MAIN_PLAN}"),
                             ("export_sha256", main_shas, f"the SHA-256 of {root / MAIN_EXPORT}")):
        compared += _agree(root / ANALYSIS, key, _held(root / ANALYSIS, analysis, (key,)), own, source)
    model = main_plan["model"]
    for path, held in ((root / CALIBRATION_PLAN, cal_plan["model"]), (root / PARAMS, params["model"])):
        compared += _agree(path, "model", held, model, f"the model of {root / MAIN_PLAN}")
    compared += _agree(root / CALIBRATION_PLAN, "dataset", cal_plan["dataset"], main_plan["dataset"],
                       f"the dataset of {root / MAIN_PLAN}")
    # The hashes cc params records of its inputs, then those cc predict records of its own, each as those commands
    # compute it: the SHA-256 of the file's bytes, and plan.plan_hash for a plan.
    of_offline = (offline_sha, f"the SHA-256 of {root / OFFLINE}")
    of_plan = (plans.plan_hash(cal_plan), f"the hash of {root / CALIBRATION_PLAN}")
    hashes = [(root / PARAMS, params, "offline_sha256", of_offline)] if "offline_sha256" in params else []
    hashes += [(root / PARAMS, params, "plan_sha256", of_plan),
               (manifest_path, manifest, "offline_sha256", of_offline),
               (manifest_path, manifest, "params_sha256", (params_sha, f"the SHA-256 of {root / PARAMS}"))]
    for path, holder, key, (own, source) in hashes:
        compared += _agree(path, key, _held(path, holder, (key,)), own, source)
    for key, own, what in (("dataset", bars["dataset"], "dataset"), ("split", bars["test_split"], "test split")):
        compared += _agree(root / MAIN_PLAN, key, main_plan[key], own, f"the {what} of the confirmatory run's bars: "
                           "the rates must come from the questions its offline results are on")

    cal_doc = {s["qid"]: s["doc_id"] for s in cal_plan["sessions"]}

    def offline_hit(r: dict) -> bool:  # as forecast.parameters judges a calibration session
        return forecast._offline_record(offline, cal_plan, r["qid"], cal_doc[r["qid"]], InputError)["hit"]

    used = [r for r in forecast.plan_records(cal_records, cal_plan)[0]
            if r["arm"] == "nodes" and forecast.usable(r) and forecast.has_read(r)]
    shares = dict(_counted(used, offline_hit, lambda r: len(r["tools"]) > 1),
                  rate_hit=float(params["p_back_hit"]), rate_miss=float(params["p_back_miss"]))
    hit_of = {q: p["hit"] for q, p in predictions.items()}

    def predicted(r: dict) -> bool:
        return hit_of[r["qid"]]

    rates = [
        _fixed(AS_FROZEN, "decision"),
        _rate(TOLD_SHARES, "decision", CALIBRATION_PLAN, WITH_A_READ, SECOND_CALL, BY_TABLE, shares),
        _rate(TOLD_RATES, "decision", CALIBRATION_PLAN, PAIRED, WHOLE_BY_END, BY_TABLE,
              _counted(_paired(cal_records, cal_plan), offline_hit, analyse.whole_by_end)),
        _fixed(MAIN_SCENARIO, "charged"),
        _rate(WHOLE_LIVE, "charged", MAIN_PLAN, OF_B3, WHOLE_BY_END, BY_SESSION, b3["whole_by_end"]),
        _rate(WHOLE_OFFLINE, "charged", MAIN_PLAN, PAIRED, WHOLE_BY_END, BY_PREDICTIONS,
              _counted(main_nodes, predicted, analyse.whole_by_end)),
        _rate(FURTHER_OFFLINE, "charged", MAIN_PLAN, PAIRED, FURTHER_READ, BY_PREDICTIONS,
              _counted(main_nodes, predicted, analyse.further_read)),
    ]
    record = {"files": {name: sha256(root / name) for name in STUDY_FILES}, "model": model,
              "plan_sha256": {"main": plans.plan_hash(main_plan), "calibration": plans.plan_hash(cal_plan)}}
    return record, rates, compared


# ---------------------------------------------------------------- a combination

def corner_pairs(rate: dict) -> List[Pair]:
    """The four pairs made of the ends of a counted pair's two Wilson intervals, the rate after a hit first."""
    return [(h, m) for h in rate["rate_hit_interval"] for m in rate["rate_miss_interval"]]


def _max_excess(blocks: List[dict], bar: float, costs_at: Callable[[dict], Dict[str, List[float]]],
                boot: Bootstrap) -> List[dict]:
    """For each policy, the record of confirm.max_excess over `blocks` with its mean excess and how many blocks
    have an excess above A1's bar, as sensitivity._max_excess counts them, and the 95% interval of its excess
    at its worst setting from confirm.excess_interval on the per-question costs costs_at gives there (None for
    the oracle)."""
    each = [confirm.max_excess([b]) for b in blocks]
    out = []
    for i, r in enumerate(confirm.max_excess(blocks)):
        column = [e[i]["max_excess"] for e in each]
        interval = None if r["policy"] == predict.ORACLE else list(
            confirm.excess_interval(costs_at(r), r["policy"], boot))
        out.append(dict(r, mean_excess=mean(column), above_a1_bar=sum(e > bar for e in column), ci=interval,
                        single_doc=boot.k == 1))
    return out


def _by_inner(blocks: List[dict], bar: float) -> List[dict]:
    """For each inner reader, in order, each policy's max excess over its blocks and how many of them have an
    excess above A1's bar."""
    out = []
    for inner in dict.fromkeys(b["inner"] for b in blocks):
        mine = [b for b in blocks if b["inner"] == inner]
        each = [confirm.max_excess([b]) for b in mine]
        out.append({"inner": inner, "max_excess": [r["max_excess"] for r in confirm.max_excess(mine)],
                    "above_a1_bar": [sum(e[i]["max_excess"] > bar for e in each)
                                     for i in range(len(predict.POLICIES))]})
    return out


def _corners(corner_blocks: List[List[dict]], pairs: List[Pair]) -> dict:
    """For each policy, the smallest and the largest of its max excess over the blocks of the four corners."""
    worst = [[r["max_excess"] for r in confirm.max_excess(bs)] for bs in corner_blocks]
    return {"pairs": [list(p) for p in pairs], "smallest": [min(v) for v in zip(*worst)],
            "largest": [max(v) for v in zip(*worst)]}


# ---------------------------------------------------------------- the stage

def run(out: Path, study_dir: Path) -> dict:
    """Read and check the confirm run in `out` and the session study in `study_dir`, then compute every
    combination and write the outputs, in the order of the module docstring."""
    path = out / confirm.SUMMARY
    summary, bars, rows, source = token_scale._inputs(out, FIELDS)
    calibration, blocks, _ = token_scale._scenario(rows, bars)
    main = (token_scale._compare(summary, path, "calibration", calibration)
            + token_scale._compare(summary, path, "blocks", blocks))
    token_scale._settings(path, blocks)

    test, cal, boot = confirm._test_split(rows, bars, calibration)
    own, decided = _blocks(bars["dataset"], test, cal, {AS_FROZEN: FROZEN}, {(MAIN_SCENARIO, None): FROZEN},
                           check=True)
    published = {"blocks": [{k: b[k] for k in token_scale.BLOCK_FIELDS} for b in summary["blocks"]]}
    try:
        frozen = token_scale._compare(published, path, "blocks", own[(AS_FROZEN, (MAIN_SCENARIO, None))])
    except InputError as e:
        raise InputError(f"the blocks of the pairs (0, 1) as this stage computes them: {e}") from None

    record, rates, compared = _study(study_dir, bars)
    decide = {r["name"]: (r["rate_hit"], r["rate_miss"]) for r in rates if r["role"] == "decision"}
    charge: Dict[tuple, Pair] = {}
    for r in rates:
        if r["role"] == "charged":
            charge[(r["name"], None)] = (r["rate_hit"], r["rate_miss"])
            if r["plan"] is not None:
                charge.update({(r["name"], k): pair for k, pair in enumerate(corner_pairs(r))})
    every, _ = _blocks(bars["dataset"], test, cal, decide, charge)

    priced: Dict[tuple, Priced] = {}

    def setting(r: dict) -> Priced:
        key = tuple(r[k] for k in confirm.SETTING)
        if key not in priced:
            priced[key] = Priced(test[r["inner"]], cal[r["inner"]], costs.Regime(r["C"], r["T"], r["a"]),
                                 costs.PROFILES[r["profile"]])
        return priced[key]

    bar = bars["bars"]["A1"]["max_excess_at_most"]
    combinations = []
    for d in DECISION:
        for c in CHARGED:
            bs = every[(d, (c, None))]

            def costs_at(r: dict, d: str = d, c: str = c) -> Dict[str, List[float]]:
                s = setting(r)
                return question_costs(s, decisions(s, decide[d]), charge[(c, None)])

            measured = next(r for r in rates if r["name"] == c)["plan"] is not None
            corners = _corners([every[(d, (c, k))] for k in range(4)], [charge[(c, k)] for k in range(4)]) \
                if measured else None
            combinations.append({
                "decision": d, "charged": c, "max_excess": _max_excess(bs, bar, costs_at, boot),
                "max_excess_by_a": sensitivity._by_a(predict.MAIN.a_values, bs),
                "max_excess_by_inner": _by_inner(bs, bar),
                "quantities": [{"id": k, "bar": None, "observed": v}
                               for k, v in confirm.quantities(bars, bs).items()],
                "corners": corners, "blocks": bs})

    result = {
        "seed": bars["seed"], "resamples": summary["resamples"], "policies": summary["policies"],
        "price_blind": summary["price_blind"], "bars": bars, "bars_sha256": summary["bars_sha256"],
        "source": source, "study": record,
        "checks": {"main": {"values": main, "equal": True}, "decisions": {"values": decided, "equal": True},
                   "as_frozen": {"values": frozen, "equal": True}, "study": {"values": compared, "equal": True}},
        "rates": rates, "a_values": list(predict.MAIN.a_values), "settings": len(blocks),
        "combinations": combinations,
    }
    write_json(out / SUMMARY, result)
    # From the rounded values the summary file holds, so that the report can be rendered again from it.
    (out / REPORT).write_text(render(clean(result)), encoding="utf-8")
    return result


# ---------------------------------------------------------------- the report

# What the corners are and what they bound, wherever the report describes them.
CORNERS = ("The corners are the four pairs made of the ends of the charged pair's two 95% Wilson intervals, with "
           "the decisions kept. With the decisions kept, the mean cost of every policy but the hindsight oracle is "
           "linear in the two rates, so its excess in a setting, that cost over the smallest of the price-blind mean "
           "costs, is quasi-convex in them and largest at a corner of the box of the two intervals. For those "
           "policies the largest of the max excess over the four corners is therefore an upper bound of the max "
           "excess over the whole box; the smallest of the four is not a lower bound; and the box of two separate "
           "95% intervals is not a joint 95% region.")


def _pair(r: dict) -> str:
    return f"({r['rate_hit']:.3f}, {r['rate_miss']:.3f})"


def _cell(r: dict, side: str) -> str:
    """A rate with its counts and its Wilson interval, or the fixed rate of the main scenario."""
    rate = r[f"rate_{side}"]
    if r["plan"] is None:
        return f"{rate:g} (fixed)"
    lo, hi = r[f"rate_{side}_interval"]
    size = {"hit": "hits", "miss": "misses"}[side]
    return f"{rate:.3f} ({num(r[f'{side}_events'])} of {num(r[size])}) {ci(lo, hi, scale=1, digits=3)}"


def _head(s: dict) -> List[str]:
    src, st, checks = s["source"], s["study"], s["checks"]
    bars = s["bars"]
    out = token_scale._opening(s, "# excerptbench main results with the measured rates of reading again")
    out += [f"It also reads the records of the session study, sessions run before this stage with the model "
            f"{st['model']}; this stage runs no session. These files of the study's directory, each with its "
            "SHA-256:", ""]
    out += table(["File", "SHA-256"], [[name, st["files"][name]] for name in STUDY_FILES])
    out += [f"The main plan's hash, as the predictions' manifest and the analysis name it, is "
            f"{st['plan_sha256']['main']}, and the calibration plan's hash, as the parameters file names it, is "
            f"{st['plan_sha256']['calibration']}.", "",
            "The cost model prices a passage read as the reader's calls, plus one follow-up call that reads the rest "
            "of the file after a miss and none after a hit. The sessions measure how far real behaviour is from "
            "that: how often the agent goes back and reads again after an offline hit and after an offline miss. "
            "This report recomputes the main results with those rates of reading again. A pair of rates (r_hit, "
            "r_miss) is the probability of the one follow-up call after an offline hit and after an offline miss; "
            "the main scenario is the pair (0, 1). With w the cost of the whole read, c0 that of the reader's calls "
            "and c1 that of the same calls and the follow-up call, a question charged at a pair pays (1 - r) c0 + "
            "r c1 for a passage read, with r the pair's rate for its offline judgement, and w for a whole read. "
            "The rules are told a decision pair: the price-blind policies do not change; each break-even rule takes "
            "q r_miss + (1 - q) r_hit as the probability of a follow-up call, q the miss rate it uses; the tuned "
            "threshold is the one with the lowest mean cost on the calibration questions charged at the decision "
            "pair; and the hindsight oracle pays the smaller of w and the passage cost at the charged pair. Told "
            "the pair (0, 1), every rule decides as in the main results. The three decision pairs and the four "
            f"charged pairs of the table below make {num(len(s['combinations']))} combinations, each over the "
            f"{num(s['settings'])} settings (inner reader, profile and regime) of the main scenario.", "",
            "Before computing them, the stage checked, in order, that the rows and this code reproduce the "
            f"calibration records and the main-scenario blocks of {src['file']}, after the same rounding "
            f"({num(checks['main']['values'])} values compared); that the stage's own decisions under the pair "
            "(0, 1) are those of the predict stage for every policy and question in every distinct setting "
            f"({num(checks['decisions']['values'])} decisions compared), and its own blocks for the decision pair "
            "as frozen and the charged pair of the main scenario are that file's "
            f"({num(checks['as_frozen']['values'])} values compared); and that the files of the study belong "
            f"together ({num(checks['study']['values'])} values compared). The study's files were read and "
            "checked by the functions of the cc commands; the parameters recomputed from the calibration sessions "
            f"give the calibrated shares and group sizes of {PARAMS}; the counts of measure B3 recomputed from the "
            f"main sessions are those of {ANALYSIS}, which names the hashes of the main plan and the main export read; "
            "the two plans and the parameters name the same model; the calibration plan is of the main plan's "
            f"dataset; {PARAMS} names the hash of the calibration plan read and, where it records one, the SHA-256 "
            f"of the {OFFLINE} read, and the predictions' manifest names the SHA-256 of the {OFFLINE} and the "
            f"{PARAMS} read; and the main plan's dataset and split are {bars['dataset']} and {bars['test_split']}, "
            "those of the bars, on which the offline results are.", "",
            "The frozen test plan says that measure B3 measures how far real behaviour is from the main scenario "
            "and that the write-up recomputes the offline results with the measured rates. The combination of the "
            f"decision pair {AS_FROZEN} with the charged pair {WHOLE_LIVE} is that recomputation: the two rates of "
            "B3, with the rules as they were frozen. The plan did not say how a rate grouped by the live judgement "
            "enters a model whose hits and misses are offline ones; here the rate of B3 after a live hit is charged "
            "after an offline hit, and its rate after a live miss after an offline miss. Every other pair and every "
            "other combination was chosen after the sessions had been seen. This stage was added to excerptbench after "
            "the preregistered confirmatory run had been made, so for that run this report is an analysis added "
            "afterwards. Nothing here has a bar, and nothing here judges a hypothesis.", "",
            "Three limits. The rates were measured with one reader, bm25-nodes@4 with its top 4 sections, one model "
            "and one question per session, and they are applied here to every inner reader, profile and regime: "
            "for the two other inner readers that is an assumption. The cost model still has only two shapes of "
            "passage session, the reader's calls alone or followed by one call that reads the rest of the file, so "
            "a further read that is not the rest of the file is either ignored or priced as the rest. The "
            "intervals resample the test documents and do not include the uncertainty of the rates; the corners "
            f"give a rough view of it. {CORNERS}", "",
            "As in the other reports of excerptbench, a policy's excess in a setting is its mean cost over the cheapest "
            f"mean cost among the price-blind policies ({', '.join(s['price_blind'])}), minus 1, so every percentage "
            "of this report is a share of the read's cost. The profiles "
            f"{token_scale.SAME_PRICES[0]} and {token_scale.SAME_PRICES[1]} have the same price ratios and no price "
            "tier, so they give the same excess in every setting, and their settings count twice in each count of "
            "settings and in each mean excess.", ""]
    return out


def _rates_table(s: dict) -> List[str]:
    out = ["## Rates of reading again", "",
           "A counted pair is counted over the passage sessions of a plan, grouped by the judgement of the "
           "question: its rate after a hit is the share of the hit group's sessions with the event, its rate after "
           "a miss that of the miss group's, each with its 95% Wilson interval. The events: whole file by the end, "
           "the session had the whole file by its end (whole_by_end, or fallback in an older record); any further "
           "read, it read again after its first read (reads above 1, or more than one tool in an older record); a "
           "second tool call, it goes back for a second tool call, as the calibrated shares p_back_hit and "
           "p_back_miss of the parameters count it. The offline judgement is the hit of the question's "
           "bm25-nodes@4 row in the offline table, as the predictions record it for the main plan; the live "
           "judgement is the session's first_read.hit, over the sessions measure B3 counts, whose first read was "
           "not the whole file and was judged. The calibrated shares are the parameters file's, which the "
           "predictions used. Each cell gives the rate, the sessions with the event of those in the group, and "
           "the interval.", ""]
    rows = [[r["name"], r["role"], r["plan"] or "none", r["counted"] or "none", r["event"] or "none",
             r["judgement"] or "none", _cell(r, "hit"), _cell(r, "miss")] for r in s["rates"]]
    return out + table(["Pair", "Used as", "Plan", "Sessions", "Event", "Judgement", "After a hit", "After a miss"],
                       rows)


def _overview(s: dict) -> List[str]:
    policy = s["bars"]["bars"]["A1"]["policy"]
    bar = pct(s["bars"]["bars"]["A1"]["max_excess_at_most"], 2)
    i = s["policies"].index(policy)
    inners = [r["inner"] for r in s["combinations"][0]["max_excess_by_inner"]]
    out = [f"## Overview: {policy}", "",
           f"For the policy of bar A1, {policy}, in each combination: its max excess over the "
           f"{num(s['settings'])} settings, the setting where it occurs (the first in order when several tie), a "
           f"95% bootstrap interval of its excess there from {num(s['resamples'])} resamples of the test documents, "
           f"with the plan the blocks use, its mean excess over the settings, how many settings are above {bar}, "
           "A1's bar, here only a reference line, and its max excess over the settings of each inner reader. The "
           "first row is the main result of the confirmatory run. The second row is the recomputation the plan "
           "announced.", ""]
    rows = []
    for c in s["combinations"]:
        r = c["max_excess"][i]
        rows.append([c["decision"], c["charged"], pct(r["max_excess"]), confirm._where(r),
                     ci(*r["ci"], single=r["single_doc"]) if r["ci"] else "n/a", pct(r["mean_excess"]),
                     num(r["above_a1_bar"])] + [pct(x["max_excess"][i]) for x in c["max_excess_by_inner"]])
    return out + table(["Decision pair", "Charged pair", "Max excess", "Worst setting", "95% CI", "Mean excess",
                        f"Settings above {bar}"] + [f"Max excess, {x}" for x in inners], rows)


def _combination_tables(s: dict, c: dict) -> List[str]:
    bar = pct(s["bars"]["bars"]["A1"]["max_excess_at_most"], 2)
    pairs = {r["name"]: r for r in s["rates"]}
    corners = c["corners"]
    out = [f"## Decision pair: {c['decision']}. Charged pair: {c['charged']}", "",
           f"The rules are told the decision pair {c['decision']}, {_pair(pairs[c['decision']])}, and the passage "
           f"reads are charged at the pair {c['charged']}, {_pair(pairs[c['charged']])}. Each policy's max excess "
           "over the "
           f"{num(s['settings'])} settings, where it occurs, the interval of its excess there, its mean excess, how "
           f"many settings are above {bar}, the reference line, and "
           + (f"the smallest and the largest of its max excess at the four corners. {CORNERS}" if corners else
              "no corners, since the charged pair is fixed."), ""]
    rows = []
    for i, r in enumerate(c["max_excess"]):
        span = f"{pct(corners['smallest'][i])} to {pct(corners['largest'][i])}" if corners else "n/a"
        rows.append([r["policy"], pct(r["max_excess"]), confirm._where(r),
                     ci(*r["ci"], single=r["single_doc"]) if r["ci"] else "n/a", pct(r["mean_excess"]),
                     num(r["above_a1_bar"]), span])
    out += table(["Policy", "Max excess", "Worst setting", "95% CI", "Mean excess", f"Settings above {bar}",
                  "Corners"], rows)
    out += ["Each policy's max excess over the settings with each value of a.", ""]
    by_a = c["max_excess_by_a"]
    return out + table(["Policy"] + [f"a = {num(r['a'])}" for r in by_a],
                       [[p] + [pct(r["max_excess"][i]) for r in by_a] for i, p in enumerate(s["policies"])])


def render(s: dict) -> str:
    """reread.md: what was read and checked, what is computed and its limits, the rates, an overview for the
    policy of A1, then each combination's tables. `s` is as reread_summary.json holds it (rounded by
    files.clean)."""
    parts = _head(s) + _rates_table(s) + _overview(s)
    for c in s["combinations"]:
        parts += _combination_tables(s, c)
    return "\n".join(parts).rstrip("\n") + "\n"
