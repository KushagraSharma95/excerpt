"""The test of the plugin as installed (protocol cc-2), measured from its export lines and its plan alone.

There is no bar and no verdict in this module: the test was designed after
the study's results were known, and `prereg/addendum-2.md`, signed before its
first session, says what is computed and how it may be put in words.

A session is usable when its status is one of `runner.FINAL`. Its cost is
`cost.cost`: its main loop's calls, and what the totals of its result line
hold beyond them, all in units of the plan's model (a unit is the price
of one uncached input token). A session that used a model without a list
price has no cost: it is counted, stays in the tables, and is in no
comparison of cost. Its calls are those of the main loop and those of a helper on the
session's own model (`side_same`).

A comparison of two arms, X against Y, uses the questions whose two sessions
are both usable; that of their costs needs a cost of both as well. Every difference is X minus Y, and the
relative difference of the costs is `picks.ratio`: the sum over X by the sum
over Y, minus 1, so that a number below 0 says that X cost less. `reading` is
`cheaper` when the whole interval of the relative difference is below 0,
`dearer` when it is wholly above 0, `no_difference_shown` otherwise, and null
without an interval. A measure that a session does not have (the evidence of a
question without any, seconds that were not taken) leaves that pair out of
that measure, which has its own number of pairs.

Every interval is a percentile bootstrap (95%) that draws the plan's documents
(`stats.Bootstrap`) with the same resamples and seed throughout, and is null
when there are fewer than two documents to draw from.

What a tool result held of the file is judged on its text in every arm
(`received`); a session without a read held no evidence, neither at its first
read nor by its end. In the arms `whole` and `nodes` the study's tool server keeps its own
log, and `agreement` says how often the two ways agree. A helper's report to
the main loop is not among the tool results and is not judged.

With a `subset`, another plan, everything is computed on the questions that
this other plan holds, as if the plan had no others (`within`).
"""
from __future__ import annotations

import re
import statistics
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .. import stats
from ..files import InputError
from . import analyse, forecast, picks, review, stream, study
from . import cost as costs
from . import plan as plans
from .received import CALL_FIELDS, UNLISTED_KIND
from .spec import ARMS, ARMS_2, FILE_ARMS, PROTOCOL_2, SUBAGENT_TOOLS, profile

# The named comparisons of the signed text, X against Y. (B is not a comparison: see `choice`.)
NAMED = {"A": ("plugin", "builtin"), "C": ("plugin-only", "whole"), "D": ("plugin-only", "nodes"),
         "E": ("builtin", "whole"), "F": ("nodes", "whole")}
REPRICED = ("A", "C", "F")
CONTENT_TOOLS = ("excerpt_search", "excerpt_read", "excerpt_resolve")  # the plugin's tools that deliver file text
TURNS = 8  # sessions of more turns than this are counted: the turn limit of the study's arms
SEQUENCES = 10  # how many sequences of tool calls are listed per arm
MEASURES = ("calls", "seconds", "first_hit", "end_hit", "whole_by_end", "f1")

_NAME = re.compile(r"[A-Za-z0-9_\[\]-]{1,128}")
_MODEL = re.compile(r"[A-Za-z0-9_.\[\]-]{1,128}")
_VERSION = re.compile(r"[0-9A-Za-z.+-]{1,40}|" + re.escape(stream.WITHHELD))  # as `stream.safe_name` writes one
_COUNTS = ("plugin_calls", "plugin_reads", "tool_search", "skill_plugin", "denied", "pointers", "subagent_calls",
           "side_calls")
_COUNT_KEYS = ("denials", "cycles", "side_same", "side_prompt", "spawned")
_SHA_KEYS = ("plan_sha256", "lists_sha256", "plugin_sha256", "init")

# The keys that must be there, null or not. `answer_cycle`, `spawned` and `side_prompts` came later: a line without
# them is read.
_LINE_KEYS = ("agent", "qid", "arm", "stratum", "status", "flags", "calls", "first_read", "f1_final", "has_final",
              "num_turns", "total_cost_usd", "wall_s", "units", "side", "whole_by_end", "received", "version",
              "models", "log_end_hit", "denials", "cycles", "side_same", "side_prompt") + _SHA_KEYS
# Flags of the parser that say how a session's costs came about (`cost_check`).
COST_FLAGS = ("model_suffix", "totals_order", "cycle_open", "task_open")

Record = Dict[str, Any]


class CompareError(InputError):
    """The export lines do not belong to the plan, or there is nothing to compare."""


# ---------------------------------------------------------------- export lines

def _share(value: Any) -> bool:
    return value is None or (forecast._number(value) and 0 <= value <= 1)


def _bool(value: Any) -> bool:
    return value is None or isinstance(value, bool)


def _judged(value: Any) -> bool:
    return value is None or (isinstance(value, dict) and _bool(value.get("hit")))


def absent(obj: Record, keys: Sequence[str], at: str = "") -> Optional[str]:
    """What to say of the first of `keys` that an object does not have, or None; `at` is the way to the object."""
    return next((f"the key {at}{k} is absent" for k in keys if k not in obj), None)


def _judgement_absent(part: Any, at: str) -> Optional[str]:
    """`absent` for the `hit` of a judgement that is there."""
    judged = part.get("judgement") if isinstance(part, dict) else None
    return absent(judged, ("hit",), f"{at}.judgement.") if isinstance(judged, dict) else None


def _received_problem(got: Any) -> Optional[str]:
    """What is wrong with the field `received` of an export line, or None: every part that is read here."""
    if not isinstance(got, dict):
        return "received must be an object"
    first, end = got.get("first"), got.get("end")
    lacks = absent(got, ("calls", "first", "end") + _COUNTS, "received.") \
        or (absent(first, ("tool", "kind", "share", "judgement"), "received.first.")
            if isinstance(first, dict) else None) \
        or (absent(end, ("share", "whole", "judgement"), "received.end.") if isinstance(end, dict) else None) \
        or _judgement_absent(first, "received.first") or _judgement_absent(end, "received.end")
    if lacks:
        return lacks
    calls = got.get("calls")
    if not isinstance(calls, list) or not all(
            isinstance(c, list) and len(c) == len(CALL_FIELDS) and all(isinstance(t, str) and _NAME.fullmatch(t)
                                                                       for t in c[:2]) for c in calls):
        return f"received.calls must be a list of {list(CALL_FIELDS)} with plain names"
    if first is not None and not (isinstance(first, dict) and all(
            isinstance(first.get(k), str) and _NAME.fullmatch(first[k]) for k in ("tool", "kind"))
            and _share(first.get("share")) and _judged(first.get("judgement"))):
        return "received.first must be null or an object with tool, kind, share and judgement"
    if not (isinstance(end, dict) and _share(end.get("share")) and isinstance(end.get("whole"), bool)
            and _judged(end.get("judgement"))):
        return "received.end must be an object with share, whole and judgement"
    for key in _COUNTS:
        if not forecast._is_count(got.get(key)):
            return f"received.{key} must be a count"
    return None


def _models_problem(rows: Any) -> Optional[str]:
    if rows is None:
        return None
    if not isinstance(rows, list) or not all(
            isinstance(r, list) and len(r) == 2 + len(costs.KINDS) and isinstance(r[0], str)
            and _MODEL.fullmatch(r[0]) and _counts_ok(r[1:-1])
            and (r[-1] is None or forecast._number(r[-1])) for r in rows):
        return f"models must be null or a list of [name, {', '.join(costs.KINDS)}, usd]"
    return None


def _counts_ok(counts: List[Any]) -> bool:
    """Whether the counts of a model are counts; one of the two lifetimes may be null (`costs.totals`)."""
    write = counts[1:3]
    return all(forecast._is_count(n) for i, n in enumerate(counts) if n is not None or i not in (1, 2)) \
        and write != [None, None]


def _side_prompts_ok(rows: Any) -> bool:
    return rows is None or (isinstance(rows, list) and all(
        isinstance(r, list) and len(r) == 2 and forecast._is_count(r[1])
        and (r[0] is None or isinstance(r[0], str) and _MODEL.fullmatch(r[0])) for r in rows))


def line_problem(rec: Record) -> Optional[str]:
    """What is wrong with an export line of protocol cc-2, or None: a key of _LINE_KEYS that is not there, the fields
    it shares with cc-1 as `forecast.read_exports` checks them there, and every new field that is read here."""
    lacks = absent(rec, _LINE_KEYS)
    if lacks:
        return lacks
    if rec.get("arm") not in ARMS_2:
        return f"arm must be one of {list(ARMS_2)}"
    shared = dict(rec, arm=ARMS[0])
    if rec["arm"] in FILE_ARMS:
        for key in ("tools", "tool_tokens"):
            if rec.get(key) is not None:
                return f"{key} must be null in the arm {rec['arm']}"
            shared[key] = []
    problem = forecast._export_problem(shared) or _received_problem(rec.get("received")) \
        or _models_problem(rec.get("models"))
    if problem:
        return problem
    for key in _COUNT_KEYS:
        if rec.get(key) is not None and not forecast._is_count(rec[key]):
            return f"{key} must be null or a count"
    if not _side_prompts_ok(rec.get("side_prompts")):
        return "side_prompts must be null or a list of [model, tokens]"
    for key in _SHA_KEYS:
        if rec.get(key) is not None and not (isinstance(rec[key], str) and forecast._SHA256.fullmatch(rec[key])):
            return f"{key} must be null or a SHA-256"
    if rec.get("answer_cycle") is not None and not (forecast._is_count(rec["answer_cycle"])
                                                    and 1 <= rec["answer_cycle"] <= (rec.get("cycles") or 0)):
        return "answer_cycle must be null or the number of one of the cycles"
    if rec.get("version") is not None and not (isinstance(rec["version"], str)
                                               and _VERSION.fullmatch(rec["version"])):
        return "version must be null or a version"
    return None if _bool(rec.get("log_end_hit")) else "log_end_hit must be null, true or false"


def read(paths: Sequence[Any], allow_stand_in: bool = False) -> Tuple[Dict[forecast.Key, Record], List[str]]:
    """`forecast.read_exports` for lines of protocol cc-2."""
    return forecast.read_exports(paths, allow_stand_in, PROTOCOL_2, line_problem)


def within(plan: Dict[str, Any], subset: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """The plan with the sessions of the subset's questions alone, or the plan itself without a subset. The questions
    stand in the subset's order, which decides the draws, so their intervals are those of a plan of these alone.

    The subset is a plan of either protocol on the same data set and split. CompareError when it is of another one,
    has no question, or has one that the plan does not have.
    """
    if subset is None:
        return plan
    if (subset["dataset"], subset["split"]) != (plan["dataset"], plan["split"]):
        raise CompareError(f"the subset is of {subset['dataset']} {subset['split']}, the plan of {plan['dataset']} "
                           f"{plan['split']}")
    wanted, known = {s["qid"] for s in subset["sessions"]}, {s["qid"] for s in plan["sessions"]}
    if not wanted:
        raise CompareError("the subset holds no question")
    if wanted - known:
        raise CompareError(f"{len(wanted - known)} of the subset's {len(wanted)} questions are not in the plan, so it "
                           "is no subset of it")
    of: Dict[str, List[Record]] = {}
    for s in plan["sessions"]:
        of.setdefault(s["qid"], []).append(s)
    return dict(plan, sessions=[s for q in study.plan_questions(subset) for s in of[q]])


def subset_keys(subset: Optional[Dict[str, Any]]) -> Record:
    """What the outputs say about the subset; nothing without one."""
    return {} if subset is None else {"subset_sha256": plans.plan_hash(subset),
                                      "subset_questions": len({s["qid"] for s in subset["sessions"]})}


def check_records(records: Dict[forecast.Key, Record], plan: Dict[str, Any],
                  subset: Optional[Dict[str, Any]] = None) -> None:
    """CompareError unless every line names the plan by its hash and the export holds a session of the plan, with a
    subset one of its questions."""
    sha = plans.plan_hash(plan)
    for r in records.values():
        if r.get("plan_sha256") != sha:
            raise CompareError(f"question {r['qid']} arm {r['arm']} was run under the plan "
                               f"{forecast.short(r.get('plan_sha256'))}, not {forecast.short(sha)}")
    asked = within(plan, subset)
    if not forecast.plan_records(records, asked)[0]:
        raise CompareError(f"the export files hold no record of the {'plan' if subset is None else 'subset'}'s "
                           f"{len(asked['sessions'])} sessions")


# ---------------------------------------------------------------- a session

@dataclass(frozen=True)
class Session:
    """One session as the measures see it, whatever its protocol."""

    rec: Record
    qid: str
    arm: str
    cost: costs.Cost
    units: Optional[float]  # its cost; None when it used a model without a list price
    calls: int
    seconds: Optional[float]
    f1: float
    whole_by_end: Optional[bool]
    first_hit: Optional[bool] = None
    end_hit: Optional[bool] = None

    def measure(self, name: str) -> Optional[float]:
        """One of MEASURES as a number, a truth value as 1 or 0; None when the session does not have it."""
        value = getattr(self, name)
        return None if value is None else float(value)


def main_units(rec: Record, model: str) -> Fraction:
    """The price of a session's own calls (`forecast.session_units`), which must be exactly the `units` of its
    line. CompareError otherwise: then the line's prices are not those of `model`."""
    units = forecast.session_units(rec["calls"], model)
    if rec.get("units") is not None and float(units) != rec["units"]:
        raise CompareError(f"question {rec['qid']} arm {rec['arm']}: its calls cost {float(units)} units at the "
                           f"prices of {model}, its record says {rec['units']}")
    return units


def session(rec: Record, model: str) -> Session:
    """A session of protocol cc-2."""
    main_units(rec, model)
    paid = costs.cost(rec["calls"], rec.get("models"), model)
    got = rec["received"]
    first, end = got["first"], got["end"]
    end_hit = (end["judgement"] or {}).get("hit")
    first_hit = None if end_hit is None else first is not None and (first["judgement"] or {}).get("hit") is True
    return Session(rec, rec["qid"], rec["arm"], paid, None if paid.unpriced else float(paid.units),
                   len(rec["calls"]) + (rec.get("side_same") or 0), rec.get("wall_s"), analyse.score(rec),
                   end["whole"], first_hit, end_hit)


class Draws:
    """The bootstrap over the documents of a list of questions, one per list."""

    def __init__(self, doc_of: Dict[str, str], resamples: int, seed: int):
        self.doc_of, self.resamples, self.seed = doc_of, resamples, seed
        self._known: Dict[Tuple[str, ...], stats.Bootstrap] = {}

    def of(self, questions: Sequence[str]) -> stats.Bootstrap:
        key = tuple(questions)
        if key not in self._known:
            self._known[key] = stats.Bootstrap(len(key), [self.doc_of[q] for q in key], self.resamples, self.seed)
        return self._known[key]

    def mean(self, values: Sequence[float], questions: Sequence[str]) -> Tuple[Optional[float], Optional[List[float]]]:
        """(mean, interval) of one value per question."""
        if not values:
            return None, None
        boot = self.of(questions)
        mean, low, high = boot.mean_ci(list(values))
        return mean, [low, high] if boot.k > 1 else None

    def ratio(self, x: Sequence[float], y: Sequence[float], questions: Sequence[str]
              ) -> Tuple[Optional[float], Optional[List[float]]]:
        """(sum(x) / sum(y) - 1, interval) of two values per question (`picks.ratio`)."""
        if not x:
            return None, None
        boot = self.of(questions)
        got = picks.ratio(x, y, boot)
        return got["ratio"], got["interval"] if boot.k > 1 else None


# ---------------------------------------------------------------- two arms

def cents(units: Optional[float], model: str) -> Optional[float]:
    return None if units is None else 100 * profile(model).usd(units)


def reading(interval: Optional[Sequence[float]]) -> Optional[str]:
    """What the interval of a relative difference of costs says about X."""
    if interval is None:
        return None
    return "cheaper" if interval[1] < 0 else "dearer" if interval[0] > 0 else "no_difference_shown"


def _mean(values: Sequence[float]) -> Optional[float]:
    return statistics.fmean(values) if values else None


def _relative(x: Sequence[float], y: Sequence[float], questions: Sequence[str], draws: Draws) -> Record:
    relative, interval = draws.ratio(x, y, questions)
    return {"relative": relative, "interval": interval, "reading": reading(interval)}


def paired(x: Dict[str, Session], y: Dict[str, Session], name: str, questions: Sequence[str], draws: Draws) -> Record:
    """One of MEASURES in both arms, over the questions where both sessions have it: the two means and the mean
    difference with its interval."""
    both = [(q, x[q].measure(name), y[q].measure(name)) for q in questions]
    both = [t for t in both if t[1] is not None and t[2] is not None]
    mean, interval = draws.mean([a - b for _, a, b in both], [q for q, _, _ in both])
    return {"pairs": len(both), "x": _mean([a for _, a, _ in both]), "y": _mean([b for _, _, b in both]),
            "difference": mean, "interval": interval}


def _pairs(x: Dict[str, Session], y: Dict[str, Session], questions: Sequence[str]) -> List[str]:
    """The questions with a usable session in both arms."""
    return [q for q in questions if q in x and q in y]


def _paid_pairs(x: Dict[str, Session], y: Dict[str, Session], questions: Sequence[str]) -> List[str]:
    """Those of them whose two sessions have a cost."""
    return [q for q in _pairs(x, y, questions) if x[q].units is not None and y[q].units is not None]


def comparison(x_arm: str, y_arm: str, by_arm: Dict[str, Dict[str, Session]], questions: Sequence[str], model: str,
               draws: Draws, measures: Sequence[str] = MEASURES) -> Record:
    """X against Y over the questions whose two sessions are both there. Its own fields, `pairs` and `documents` among
    them, are those of the costs, over the questions with a cost in both; every measure has its own pairs."""
    x, y = by_arm[x_arm], by_arm[y_arm]
    both, pairs = _pairs(x, y, questions), _paid_pairs(x, y, questions)
    paid_x, paid_y = [x[q].units for q in pairs], [y[q].units for q in pairs]
    units, interval = draws.mean([a - b for a, b in zip(paid_x, paid_y)], pairs)
    return {
        "x": x_arm, "y": y_arm, "pairs": len(pairs), "documents": len({draws.doc_of[q] for q in pairs}),
        "mean": {k: {"units": _mean(v), "cents": cents(_mean(v), model)} for k, v in (("x", paid_x), ("y", paid_y))},
        **_relative(paid_x, paid_y, pairs, draws),
        "difference": {"units": units, "units_interval": interval, "cents": cents(units, model),
                       "cents_interval": interval and [cents(v, model) for v in interval]},
        "x_cheaper": sum(1 for a, b in zip(paid_x, paid_y) if a < b),
        "ties": sum(1 for a, b in zip(paid_x, paid_y) if a == b),
        **{name: paired(x, y, name, both, draws) for name in measures}}


def started_cold(s: Session, model: str) -> Fraction:
    """A session's cost as if its first call had written what it read from the cache (`review.started_cold`)."""
    return forecast.session_units(review.started_cold(s.rec["calls"]), model) + s.cost.rest


def hour_writes(s: Session, model: str) -> Fraction:
    """A session's cost with every cache write at the one-hour price."""
    def moved(counts: Sequence[int]) -> List[int]:
        given, five, hour, read_, output = counts
        return [given, 0, (five or 0) + (hour or 0), read_, output]
    rows = s.rec.get("models")
    return costs.cost([moved(c) for c in s.rec["calls"]],
                      rows and [[r[0], *moved(r[1:-1]), r[-1]] for r in rows], model).units


def repriced(x_arm: str, y_arm: str, by_arm: Dict[str, Dict[str, Session]], questions: Sequence[str], model: str,
             draws: Draws) -> Record:
    """The relative difference of a comparison with every session priced in two other ways."""
    x, y = by_arm[x_arm], by_arm[y_arm]
    pairs = _paid_pairs(x, y, questions)

    def one(price: Callable[[Session, str], Fraction]) -> Record:
        paid_x, paid_y = ([float(price(arm[q], model)) for q in pairs] for arm in (x, y))
        return {"mean": {"x": _mean(paid_x), "y": _mean(paid_y)}, **_relative(paid_x, paid_y, pairs, draws)}
    return {"x": x_arm, "y": y_arm, "pairs": len(pairs), "started_cold": one(started_cold),
            "hour_writes": one(hour_writes)}


# ---------------------------------------------------------------- one arm

def _count(flags: Sequence[Optional[bool]]) -> Record:
    """How many sessions have a property, among those of which it is known."""
    known = [f for f in flags if f is not None]
    k = sum(1 for f in known if f)
    return {"known": len(known), "count": k, "share": k / len(known) if known else None}


def _sum_of(sessions: Sequence[Session], key: str) -> Record:
    values = [s.rec["received"][key] for s in sessions]
    return {"calls": sum(values), "sessions": sum(1 for v in values if v)}


def helped(s: Session) -> bool:
    """Whether a helper agent was started: the stream has a call of its own, or the agent did not refuse the call that
    starts one."""
    got = s.rec["received"]
    refused = sum(1 for c in got["calls"] if c[0] in SUBAGENT_TOOLS and c[1] != UNLISTED_KIND and c[3] is True)
    return bool(s.rec.get("side")) or got["subagent_calls"] > refused


def early_answer(s: Session) -> bool:
    """Whether the answer came from another result line than the last."""
    return s.rec.get("answer_cycle") is not None and s.rec["answer_cycle"] < s.rec["cycles"]


def arm_table(sessions: Sequence[Session], model: str) -> Record:
    """What the usable sessions of one arm did, in means and counts."""
    paid = [s.units for s in sessions if s.units is not None]
    received = [s.rec["received"] for s in sessions]
    firsts = [s.rec["calls"][0] for s in sessions if s.rec["calls"]]
    cached = [c[3] for c in firsts]
    half = analyse._median(cached)
    turns = [s.rec.get("num_turns") for s in sessions]
    unlisted = Counter(c[0] for r in received for c in r["calls"] if c[1] == UNLISTED_KIND)
    return {
        "sessions": len(sessions), "priced": len(paid), "units": _mean(paid), "cents": cents(_mean(paid), model),
        "calls": _mean([s.calls for s in sessions]),
        "seconds": _mean([s.seconds for s in sessions if s.seconds is not None]),
        "f1": _mean([s.f1 for s in sessions]),
        "read": _count([r["first"] is not None for r in received]),
        "first_share": _mean([r["first"]["share"] for r in received if r["first"] and r["first"]["share"] is not None]),
        "end_share": _mean([r["end"]["share"] for r in received if r["end"]["share"] is not None]),
        "whole_by_end": _count([s.whole_by_end for s in sessions]),
        "first_hit": _count([s.first_hit for s in sessions]), "end_hit": _count([s.end_hit for s in sessions]),
        "first_prompt": analyse._median([sum(c[:4]) for c in firsts]),
        "over_8_turns": sum(1 for t in turns if t is not None and t > TURNS),
        "turn_limit": sum(1 for s in sessions if s.rec["status"] == "max_turns"),
        "denied": _sum_of(sessions, "denied"), "pointers": _sum_of(sessions, "pointers"),
        "cold": {"nothing_read": sum(1 for n in cached if n == 0),
                 "under_half": sum(1 for n in cached if n < half / 2) if cached else 0, "median_read": half},
        "helper": sum(1 for s in sessions if helped(s)),
        "cycles": sum(1 for s in sessions if (s.rec.get("cycles") or 0) > 1),
        "early_answer": sum(1 for s in sessions if early_answer(s)),
        "unlisted": [[name, n] for name, n in sorted(unlisted.items())]}


def over_tier(s: Session, model: str) -> bool:
    """Whether a helper's prompt was over the size where the list price of the helper's own model rises. A line
    without `side_prompts` tells only the longest prompt, which is then taken as one of the session's model."""
    prompts = s.rec.get("side_prompts")
    if prompts is None:
        prompts = [[model, s.rec["side_prompt"]]]
    return any(costs.over_tier(n, name) for name, n in prompts)


def cost_check(sessions: Sequence[Session], model: str) -> Record:
    """How the costs of an arm's usable sessions came about: how many have more than their main loop's calls
    (`remainder`), totals below those calls (`usage_short`), no totals at all (`no_totals`), a model without a price,
    a helper's prompt so long that the list price of its own model is higher than the one used (`over_tier`), or one
    of COST_FLAGS; and the largest difference in USD between the agent's own cost and the price of its totals, over
    the sessions that have both."""
    differences = []
    for s in sessions:
        ours, theirs = None if not s.rec["models"] else costs.totals_usd(s.rec["models"]), \
            s.rec.get("total_cost_usd")
        if ours is not None and theirs is not None:
            differences.append(abs(theirs - float(ours)))
    return {"remainder": sum(1 for s in sessions if s.cost.extra),
            "usage_short": sum(1 for s in sessions if s.cost.short),
            "unpriced": sum(1 for s in sessions if s.cost.unpriced),
            "no_totals": sum(1 for s in sessions if not s.rec["models"]),
            "over_tier": sum(1 for s in sessions if over_tier(s, model)),
            **{flag: sum(1 for s in sessions if flag in s.rec["flags"]) for flag in COST_FLAGS},
            "compared": len(differences), "largest_usd_difference": max(differences, default=None)}


def sequences(sessions: Sequence[Session]) -> List[List[Any]]:
    """The most frequent sequences of tool names (the short names in order), each with its count."""
    found = Counter(" > ".join(c[0] for c in s.rec["received"]["calls"]) for s in sessions)
    return [[names, n] for names, n in sorted(found.items(), key=lambda t: (-t[1], t[0]))[:SEQUENCES]]


def through_plugin(s: Session) -> bool:
    """B: the session's first read came from a tool of the plugin that delivers file text."""
    first = s.rec["received"]["first"]
    return first is not None and first["kind"] == "plugin" and first["tool"] in CONTENT_TOOLS


def choice(sessions: Sequence[Session], draws: Draws) -> Record:
    """Which tools the agent picked in the arm `plugin`: counts, shares and their Wilson and bootstrap intervals."""
    questions = [s.qid for s in sessions]

    def share_of(flags: List[bool]) -> Record:
        share, interval = draws.mean([float(f) for f in flags], questions)
        return {"count": sum(flags), "share": share, "wilson": analyse.wilson(sum(flags), len(flags)),
                "interval": interval}

    def of(property_: Callable[[Record], bool]) -> Record:
        return share_of([bool(property_(s.rec["received"])) for s in sessions])
    firsts = Counter(s.rec["received"]["first"]["tool"] for s in sessions if s.rec["received"]["first"])
    return {
        "sessions": len(sessions),
        "first_read_through_plugin": of(lambda r: r["first"] is not None and r["first"]["kind"] == "plugin"
                                        and r["first"]["tool"] in CONTENT_TOOLS),
        "first_read_any_plugin_tool": of(lambda r: r["first"] is not None and r["first"]["kind"] == "plugin"),
        "any_plugin_call": of(lambda r: r["plugin_calls"] > 0), "any_plugin_read": of(lambda r: r["plugin_reads"] > 0),
        "tool_search": of(lambda r: r["tool_search"] > 0), "skill": of(lambda r: r["skill_plugin"] > 0),
        "no_read": of(lambda r: r["first"] is None),
        "no_read_helper": share_of([s.rec["received"]["first"] is None and helped(s) for s in sessions]),
        "first_read_by_tool": [[tool, n] for tool, n in sorted(firsts.items(), key=lambda t: (-t[1], t[0]))]}


def split(by_arm: Dict[str, Dict[str, Session]], questions: Sequence[str], model: str) -> Record:
    """The arm `plugin` by whether the first read went through the plugin, each part beside the `builtin` sessions
    of the same questions. The agent made these groups, not chance."""
    def brief(sessions: Sequence[Session]) -> Record:
        paid = _mean([s.units for s in sessions if s.units is not None])
        return {"sessions": len(sessions), "units": paid, "cents": cents(paid, model),
                "calls": _mean([s.calls for s in sessions]), "f1": _mean([s.f1 for s in sessions])}
    out = {}
    for name, wanted in (("through_plugin", True), ("not_through_plugin", False)):
        mine = [q for q in questions if q in by_arm["plugin"] and through_plugin(by_arm["plugin"][q]) is wanted]
        out[name] = {"plugin": brief([by_arm["plugin"][q] for q in mine]),
                     "builtin": brief([by_arm["builtin"][q] for q in mine if q in by_arm["builtin"]])
                     if "builtin" in by_arm else None}
    return out


def agreement(sessions: Sequence[Session]) -> Record:
    """How often the measures from the text agree with those of the tool server's log, over the sessions that have
    both."""
    def of(pairs: List[Tuple[Optional[bool], Optional[bool]]]) -> Record:
        return _count([None if a is None or b is None else a is b for a, b in pairs])
    return {"first_hit": of([(s.first_hit, None if s.end_hit is None or s.rec.get("log_end_hit") is None else
                              (s.rec.get("first_read") or {}).get("hit") is True) for s in sessions]),
            "end_hit": of([(s.end_hit, s.rec.get("log_end_hit")) for s in sessions]),
            "whole_by_end": of([(s.whole_by_end, s.rec.get("whole_by_end")) for s in sessions])}


# ---------------------------------------------------------------- the whole

def _flags(records: Sequence[Record], arms: Sequence[str]) -> Dict[str, Dict[str, int]]:
    return {arm: dict(sorted(Counter(f for r in records if r["arm"] == arm for f in r["flags"]).items()))
            for arm in arms}


def _then_and_now(before: Record, by_arm: Dict[str, Dict[str, Session]], draws: Draws) -> Record:
    """The arms `whole` and `nodes` today against the earlier sessions of the same questions."""
    out = {}
    for arm in ARMS:
        if arm in by_arm:
            then = {row[0]: row[1 + ARMS.index(arm)] for row in before["per_question"]}
            both = [q for q in then if q in by_arm[arm] and by_arm[arm][q].units is not None]
            now = [by_arm[arm][q].units for q in both]
            old = [then[q] for q in both]
            mean, interval = draws.mean([a - b for a, b in zip(now, old)], both)
            out[arm] = {"questions": len(both), "then": _mean(old), "now": _mean(now), "difference": mean,
                        "interval": interval}
    return out


def _change(before: Record, by_arm: Dict[str, Dict[str, Session]], model: str, draws: Draws) -> Record:
    """How far the paired difference, `nodes` minus `whole`, moved from the earlier run to today, over the questions
    that have a cost in both arms of both runs, and the relative difference of either run on those questions."""
    then = {row[0]: row[1:] for row in before["per_question"]}
    both = [q for q in then if all(q in by_arm[a] and by_arm[a][q].units is not None for a in ARMS)]
    old = {a: [then[q][i] for q in both] for i, a in enumerate(ARMS)}
    now = {a: [by_arm[a][q].units for q in both] for a in ARMS}
    first, last = ([n - w for n, w in zip(x["nodes"], x["whole"])] for x in (old, now))
    mean, interval = draws.mean([b - a for a, b in zip(first, last)], both)
    units = {"then": _mean(first), "now": _mean(last), "difference": mean, "interval": interval}
    return {"questions": len(both), "units": units,
            "cents": {k: [cents(n, model) for n in v] if isinstance(v, list) else cents(v, model)
                      for k, v in units.items()},
            "relative": {k: draws.ratio(x["nodes"], x["whole"], both)[0] for k, x in (("then", old), ("now", now))}}


def compare(records: Dict[forecast.Key, Record], plan: Dict[str, Any], resamples: int, seed: int,
            before: Optional[Record] = None, subset: Optional[Dict[str, Any]] = None) -> Record:
    """Every measure of a plan's sessions, with a `subset` those of its questions (`within`); `before` is the record of
    `cc earlier` for the same plan and subset."""
    whole_plan, plan = plan, within(plan, subset)
    model, arms = plan["model"], [a for a in ARMS_2 if a in plan["arms"]]
    questions = study.plan_questions(plan)
    stratum_of = {s["qid"]: s["stratum"] for s in plan["sessions"]}
    draws = Draws({s["qid"]: s["doc_id"] for s in plan["sessions"]}, resamples, seed)
    mine, _, missing = forecast.plan_records(records, plan)
    in_plan, foreign, _ = forecast.plan_records(records, whole_plan)
    good = {(r["qid"], r["arm"]): session(r, model) for r in mine if forecast.usable(r)}
    by_arm = {a: {q: good[(q, a)] for q in questions if (q, a) in good} for a in arms}
    complete = [q for q in questions if all(q in by_arm[a] for a in arms)]
    named = {k: pair for k, pair in NAMED.items() if all(a in arms for a in pair)}
    others = [(x, y) for i, y in enumerate(arms) for x in arms[i + 1:]
              if (x, y) not in named.values() and (y, x) not in named.values()]

    def pair(x: str, y: str, group: Sequence[str]) -> Record:
        return comparison(x, y, by_arm, group, model, draws)

    def of(group: Sequence[str]) -> Record:
        """The measures over some questions of the plan."""
        tables = {a: arm_table([by_arm[a][q] for q in group if q in by_arm[a]], model) for a in arms}
        found = {"arms": tables, "comparisons": {k: pair(x, y, group) for k, (x, y) in named.items()}}
        if "plugin" in arms:
            found["choice"] = choice([by_arm["plugin"][q] for q in group if q in by_arm["plugin"]], draws)
        return found

    out = {
        "kind": plan["kind"], "dataset": plan["dataset"], "split": plan["split"], "model": model,
        "profile": profile(model).name, "instructions": plans.variant(plan),
        "plan_sha256": plans.plan_hash(whole_plan), **subset_keys(subset),
        "resamples": resamples, "seed": seed, "prices": review.prices(model),
        "agents": sorted({str(r.get("agent")) for r in mine}),
        "versions": sorted({r["version"] for r in mine if r.get("version") is not None}),
        "plugin_sha256": sorted({r["plugin_sha256"] for r in mine if r.get("plugin_sha256") is not None}),
        "lists_sha256": sorted({r["lists_sha256"] for r in mine if r.get("lists_sha256") is not None}),
        "counts": {"questions": len(questions), "planned": len(plan["sessions"]), "found": len(mine),
                   "missing": missing, "foreign": foreign, "by_status": forecast.tally(mine),
                   "usable": {a: len(by_arm[a]) for a in arms}, "flags": _flags(mine, arms),
                   "complete_sets": len(complete),
                   **({} if subset is None else {"outside_subset": len(in_plan) - len(mine)})},
        "cost_check": {a: cost_check(list(by_arm[a].values()), model) for a in arms},
        **of(questions),
        "arms_complete_sets": {a: arm_table([by_arm[a][q] for q in complete], model) for a in arms},
        "other_pairs": [pair(x, y, questions) for x, y in others],
        "by_stratum": {str(k): of([q for q in questions if stratum_of[q] == k])
                       for k in sorted({stratum_of[q] for q in questions})},
        "sequences": {a: sequences(list(by_arm[a].values())) for a in arms},
        "repriced": {k: repriced(*named[k], by_arm, questions, model, draws) for k in REPRICED if k in named}}
    if "plugin" in arms:
        out["split_by_first_read"] = split(by_arm, questions, model)
    if any(a in arms for a in ARMS):
        out["agreement"] = {a: agreement(list(by_arm[a].values())) for a in ARMS if a in arms}
    if before is not None:
        out["earlier"] = {k: before[k] for k in ("all", "questions", "export_sha256", "ran_on", "resamples", "seed")}
        out["earlier"]["then_and_now"] = _then_and_now(before, by_arm, draws)
        if all(a in arms for a in ARMS):
            out["earlier"]["change"] = _change(before, by_arm, model, draws)
    return out
