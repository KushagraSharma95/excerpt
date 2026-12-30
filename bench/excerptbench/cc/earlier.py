"""An earlier run of the study's two arms, on the questions of a plan of protocol cc-2 (`cc earlier`).

The arms `whole` and `nodes` are measured again beside the plugin. What the
same questions gave in the earlier run is computed from that run's export
lines before the new sessions start, and written down with the hashes of the
plan and of the files it came from. `cc compare --earlier` puts it beside the
new figures.

The measures are those of `compare.comparison`, `nodes` against `whole`, over
the questions with a usable session in both arms: cost, calls, seconds, the
answer's score, and whether the session had the whole file by its end, here by
the tool server's log. Every difference is `nodes` minus `whole`. An export
line of protocol cc-1 does not name its model, so its prices do: the `units`
and the `usd` of every line that is used must be those of the plan's model.

An export line has no date, so the day of the earlier run is what the author
states when the record is made (`ran_on`).

With a `subset`, another plan, only the questions that it holds are looked up
(`compare.within`), and the record names that plan by its hash.
"""
from __future__ import annotations

import datetime
import json
import math
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..files import InputError
from . import analyse, compare, forecast, picks, strictjson, study
from . import cost as costs
from . import plan as plans
from .compare import Draws, Record, Session
from .spec import ARMS, profile

EARLIER_JSON = "earlier.json"
EARLIER_MD = "earlier.md"
MEASURES = ("calls", "seconds", "f1", "whole_by_end")
ROUNDED = 1e-8  # an export line's usd is rounded to eight decimals
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
LINE_KEYS = ("wall_s", "f1_final", "whole_by_end", "num_turns", "has_final")  # of a cc-1 line, null or not
KEYS = ("record", "ran_on", "plan_sha256", "model", "profile", "resamples", "seed", "questions", "all",
        "by_stratum", "per_question", "export_sha256")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
KEYS_SUBSET = ("subset_sha256", "subset_questions")  # more keys of a record made with a subset


class EarlierError(InputError):
    """The earlier run is not one of the plan's model, or a record of it cannot be read."""


def date_of(text: object) -> Optional[datetime.date]:
    """The calendar date that a text YYYY-MM-DD names, or None."""
    if not isinstance(text, str) or not _DATE.fullmatch(text):
        return None
    try:
        return datetime.date(*map(int, text.split("-")))
    except ValueError:
        return None


def stated(d: Record) -> str:
    """The sentence on the day of the earlier run and on its intervals, from a record or the part of it that
    `compare.json` keeps."""
    day = date_of(d["ran_on"])
    return f"The earlier run ran on {day.day} {MONTHS[day.month - 1]} {day.year}, as stated when the record was " \
           f"made. Its intervals are 95%, from {d['resamples']} draws of the documents with the seed {d['seed']}."


def line_problem(rec: Record) -> Optional[str]:
    """What is wrong with an export line of protocol cc-1, or None: a key of LINE_KEYS that is not there, null or not,
    and what `forecast.read_exports` checks."""
    return compare.absent(rec, LINE_KEYS) or forecast._export_problem(rec)


def read(paths: Sequence[Any], allow_stand_in: bool = False) -> Tuple[Dict[forecast.Key, Record], List[str]]:
    """`forecast.read_exports` with the check of this module, so that nothing absent counts as 0 or as false."""
    return forecast.read_exports(paths, allow_stand_in, check=line_problem)


def session(rec: Record, model: str) -> Session:
    """A session of protocol cc-1. EarlierError unless its line's prices are those of `model`."""
    where = f"question {rec['qid']} arm {rec['arm']}"
    if rec.get("units") is None or rec.get("usd") is None:
        raise EarlierError(f"{where}: its line has no units or no usd, so its model cannot be told")
    units = forecast.session_units(rec["calls"], model)
    if float(units) != rec["units"] or abs(profile(model).usd(units) - rec["usd"]) > ROUNDED:
        raise EarlierError(f"{where}: its line was not priced as a session of {model}, the plan's model")
    return Session(rec, rec["qid"], rec["arm"], costs.cost(rec["calls"], None, model), float(units),
                   len(rec["calls"]), rec.get("wall_s"), analyse.score(rec), analyse.whole_by_end(rec))


def earlier(records: Dict[forecast.Key, Record], plan: Dict[str, Any], ran_on: str, resamples: int,
            seed: int, subset: Optional[Dict[str, Any]] = None) -> Record:
    """The record of the earlier run, which ran on the day `ran_on` (YYYY-MM-DD). EarlierError for no such date, and
    when no question of the plan, or of the subset, has both sessions."""
    if date_of(ran_on) is None:
        raise EarlierError(f"{ran_on!r} is no calendar date of the form YYYY-MM-DD")
    whole_plan, plan = plan, compare.within(plan, subset)
    model, questions = plan["model"], study.plan_questions(plan)
    found = {q: [records[(q, a)] for a in ARMS if (q, a) in records] for q in questions}
    pairs = [q for q in questions if len(found[q]) == len(ARMS) and all(map(forecast.usable, found[q]))]
    if not pairs:
        raise EarlierError(f"the export files hold no question of the {'plan' if subset is None else 'subset'} with a "
                           "usable session in both arms")
    outside = {s["qid"] for s in whole_plan["sessions"]} - set(questions)
    by_arm = {a: {q: session(records[(q, a)], model) for q in pairs} for a in ARMS}
    stratum_of = {s["qid"]: s["stratum"] for s in plan["sessions"]}
    draws = Draws({s["qid"]: s["doc_id"] for s in plan["sessions"]}, resamples, seed)

    def of(group: List[str]) -> Record:
        return compare.comparison("nodes", "whole", by_arm, group, model, draws, MEASURES)
    return {
        "record": "earlier", "ran_on": ran_on, "plan_sha256": plans.plan_hash(whole_plan),
        **compare.subset_keys(subset),
        "model": model, "profile": profile(model).name, "resamples": resamples, "seed": seed,
        "questions": {"planned": len(questions), "compared": len(pairs),
                      "not_found": sum(1 for q in questions if not found[q]),
                      "not_complete": sum(1 for q in questions if found[q] and q not in by_arm["whole"]),
                      **({} if subset is None else {"outside_subset": sum(1 for q, _ in records if q in outside)})},
        "all": of(pairs),
        "by_stratum": {str(k): of([q for q in pairs if stratum_of[q] == k])
                       for k in sorted({stratum_of[q] for q in questions})},
        "per_question": [[q] + [by_arm[a][q].units for a in ARMS] for q in pairs]}


# ---------------------------------------------------------------- the record read back

def _interval(value: Any) -> bool:
    return value is None or (isinstance(value, list) and len(value) == 2 and all(map(forecast._number, value)))


def _whole_number(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _maybe(value: Any) -> bool:
    return value is None or forecast._number(value)


def _block_absent(b: Any, at: str) -> Optional[str]:
    """What to say of a key that a value in the place of a `compare.comparison` with MEASURES does not have."""
    if not isinstance(b, dict):
        return None
    inner = (("mean", ("x", "y")), ("mean.x", ("units", "cents")), ("mean.y", ("units", "cents")),
             ("difference", ("units", "units_interval", "cents", "cents_interval"))) \
        + tuple((m, ("pairs", "x", "y", "difference", "interval")) for m in MEASURES)
    found = compare.absent(b, ("x", "y", "pairs", "mean", "relative", "interval", "difference", "x_cheaper", "ties")
                           + MEASURES, at)
    for way, keys in inner:
        part: Any = b
        for key in way.split("."):
            part = part.get(key) if isinstance(part, dict) else None
        found = found or (compare.absent(part, keys, f"{at}{way}.") if isinstance(part, dict) else None)
    return found


def _absent(data: Record, keys: Sequence[str], counts: Sequence[str]) -> Optional[str]:
    """What to say of the first key that a record does not have: of `keys`, of a block of figures, of `counts`."""
    lacks = compare.absent(data, keys)
    if lacks:
        return lacks
    groups, asked = data["by_stratum"], data["questions"]
    blocks = [("all.", data["all"])] + [(f"by_stratum.{k}.", groups[k]) for k in map(str, plans.STRATA + (None,))
                                        if isinstance(groups, dict) and k in groups]
    return next(filter(None, (_block_absent(b, at) for at, b in blocks)), None) \
        or (compare.absent(asked, counts, "questions.") if isinstance(asked, dict) else None)


def _is_block(b: Any) -> bool:
    """Whether a value has the shape of `compare.comparison` with MEASURES, `nodes` against `whole`."""
    if not isinstance(b, dict) or (b.get("x"), b.get("y")) != ("nodes", "whole") \
            or not all(forecast._is_count(b.get(k)) for k in ("pairs", "x_cheaper", "ties")):
        return False
    means, difference = b.get("mean"), b.get("difference")
    if not (isinstance(means, dict) and all(isinstance(means.get(k), dict) and _maybe(means[k].get("units"))
                                            and _maybe(means[k].get("cents")) for k in "xy")):
        return False
    if not (isinstance(difference, dict) and all(_maybe(difference.get(k)) for k in ("units", "cents"))
            and all(_interval(difference.get(k)) for k in ("units_interval", "cents_interval"))):
        return False
    return _maybe(b.get("relative")) and _interval(b.get("interval")) and all(
        isinstance(b.get(m), dict) and forecast._is_count(b[m].get("pairs"))
        and all(_maybe(b[m].get(k)) for k in ("x", "y", "difference")) and _interval(b[m].get("interval"))
        for m in MEASURES)


def _near(a: Optional[float], b: Optional[float]) -> bool:
    """Whether two numbers are one after rounding to six decimals, or both missing."""
    return a is b if a is None or b is None else math.isclose(a, b, rel_tol=1e-9, abs_tol=3e-6)


def _block_differs(b: Record, rows: List[List[Any]], doc_of: Dict[str, str], model: str) -> bool:
    """Whether the figures of a block are not those of its rows of `per_question`; the intervals are not drawn
    again."""
    whole, nodes = [r[1] for r in rows], [r[2] for r in rows]
    n = len(rows)
    means = {"x": math.fsum(nodes) / n if n else None, "y": math.fsum(whole) / n if n else None}
    gap = means["x"] - means["y"] if n else None
    return (b["pairs"], b.get("documents")) != (n, len({doc_of[r[0]] for r in rows})) \
        or b["x_cheaper"] != sum(1 for w, x in zip(whole, nodes) if x < w) \
        or b["ties"] != sum(1 for w, x in zip(whole, nodes) if x == w) \
        or any(b[m]["pairs"] > n for m in MEASURES) \
        or not all(_near(b["mean"][k]["units"], v) and _near(b["mean"][k]["cents"], compare.cents(v, model))
                   for k, v in means.items()) \
        or not (_near(b["difference"]["units"], gap) and _near(b["difference"]["cents"], compare.cents(gap, model))) \
        or not (means["y"] == 0 or _near(b["relative"], means["x"] / means["y"] - 1 if n else None))


def _disagreement(d: Record, plan: Dict[str, Any], everything: int) -> Optional[str]:
    """Which part of a record of the right shape does not fit the others or the plan, or None. `plan` is the plan of
    the questions asked (`compare.within`), `everything` how many questions the whole plan has."""
    asked, rows, questions = d["questions"], d["per_question"], study.plan_questions(plan)
    if "outside_subset" in asked and "subset_sha256" not in d:
        return "it counts lines outside a subset and names no subset"
    if asked["planned"] != len(questions):
        return f"it has {asked['planned']} questions, not the {len(questions)} that were asked for"
    if not asked["compared"] or asked["compared"] + asked["not_found"] + asked["not_complete"] != asked["planned"]:
        return "its counts of questions do not add up"
    if asked.get("outside_subset", 0) > len(ARMS) * (everything - len(questions)):
        return "it counts more lines outside the subset than the plan has there"
    if len(rows) != asked["compared"]:
        return f"per_question has {len(rows)} entries for {asked['compared']} compared questions"
    named = {r[0] for r in rows}
    if [r[0] for r in rows] != [q for q in questions if q in named]:
        return "per_question names a question twice, one that was not asked for, or not in the plan's order"
    stratum_of, doc_of = ({s["qid"]: s[k] for s in plan["sessions"]} for k in ("stratum", "doc_id"))
    groups = {str(k): [r for r in rows if stratum_of[r[0]] == k] for k in sorted(set(stratum_of.values()))}
    if set(d["by_stratum"]) != set(groups) or _block_differs(d["all"], rows, doc_of, d["model"]) or any(
            _block_differs(d["by_stratum"][k], mine, doc_of, d["model"]) for k, mine in groups.items()):
        return "its figures are not those of per_question"
    return None


def load(path: Path, plan: Dict[str, Any], subset: Optional[Dict[str, Any]] = None) -> Record:
    """The record that `cc earlier` wrote for this plan and this subset, or without one. EarlierError for another
    plan, another subset, another shape, and parts that do not agree with each other or with the plan."""
    try:
        data = strictjson.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        raise EarlierError(f"cannot read {path}: {e.strerror or e}") from None
    except ValueError as e:  # not UTF-8 or not strict JSON
        raise EarlierError(f"{path}: not a record of cc earlier ({e})") from None
    keys = KEYS + (KEYS_SUBSET if isinstance(data, dict) and KEYS_SUBSET[0] in data else ())
    if not isinstance(data, dict) or data.get("record") != "earlier" or set(data) - set(keys):
        raise EarlierError(f"{path}: not a record of cc earlier")
    counts = ("planned", "compared", "not_found", "not_complete") \
        + (("outside_subset",) if KEYS_SUBSET[0] in data else ())
    lacks = _absent(data, keys, counts)
    if lacks:
        raise EarlierError(f"{path}: not a record of cc earlier: {lacks}")
    sha = plans.plan_hash(plan)
    if data["plan_sha256"] != sha or data["model"] != plan["model"]:
        raise EarlierError(f"{path}: made for the plan {forecast.short(data['plan_sha256'])}, not "
                           f"{forecast.short(sha)}")
    mine = compare.subset_keys(subset)
    if {k: data[k] for k in KEYS_SUBSET if k in data} != mine:
        raise EarlierError(f"{path}: made for {_subset_named(data)}, not for {_subset_named(mine)}")
    rows, asked = data["per_question"], data["questions"]
    if not (date_of(data["ran_on"]) and forecast._is_count(data["resamples"]) and _whole_number(data["seed"])
            and _is_block(data["all"]) and isinstance(data["by_stratum"], dict)
            and all(map(_is_block, data["by_stratum"].values())) and data["profile"] == profile(plan["model"]).name
            and isinstance(asked, dict) and not set(asked) - set(counts) - {"outside_subset"}
            and all(forecast._is_count(asked.get(k)) for k in counts)
            and isinstance(rows, list) and all(isinstance(r, list) and len(r) == 1 + len(ARMS)
                                               and isinstance(r[0], str)
                                               and all(map(forecast._number, r[1:])) for r in rows)
            and isinstance(data["export_sha256"], list)
            and all(isinstance(s, str) and forecast._SHA256.fullmatch(s) for s in data["export_sha256"])):
        raise EarlierError(f"{path}: not a record of cc earlier")
    wrong = _disagreement(data, compare.within(plan, subset), len(study.plan_questions(plan)))
    if wrong:
        raise EarlierError(f"{path}: not a record of cc earlier for this plan: {wrong}")
    return data


def _subset_named(keys: Record) -> str:
    return f"the subset {forecast.short(keys['subset_sha256'])}" if "subset_sha256" in keys else "the whole plan"


# ---------------------------------------------------------------- output

def subset_line(d: Record) -> List[str]:
    """The sentence under a title that names the subset; nothing without one."""
    if "subset_sha256" not in d:
        return []
    return [f"Only the {d['subset_questions']} questions of the plan {d['subset_sha256']} are analysed here, a subset "
            "of the questions of the plan below.", ""]


def rows(block: Record) -> List[Tuple[str, str, str, str, str]]:
    """The lines of a table of `nodes` against `whole`: a name, the two means, the difference, its interval."""
    fmt, cell = analyse.fmt, picks._signed
    units, f1, ended = block["difference"], block["f1"], block["whole_by_end"]

    def plus(value: Optional[float], digits: int) -> str:
        return "n/a" if value is None else f"{value:+.{digits}f}"

    def span(interval: Optional[List[float]], digits: int) -> str:
        return "n/a" if interval is None else f"{plus(interval[0], digits)} to {plus(interval[1], digits)}"

    def points(m: Record) -> Tuple[str, str, str, str]:
        between = "n/a" if m["interval"] is None else f"{cell(m['interval'][0])} to {cell(m['interval'][1])}"
        return (fmt(None if m["x"] is None else 100 * m["x"], 1), fmt(None if m["y"] is None else 100 * m["y"], 1),
                "n/a" if m["difference"] is None else cell(m["difference"]), between)
    out = [("Cost, relative", "", "", picks._pct(block["relative"], True),
            picks._pct_interval(block["interval"], True)),
           ("Cost, units", fmt(block["mean"]["x"]["units"], 1), fmt(block["mean"]["y"]["units"], 1),
            plus(units["units"], 1), span(units["units_interval"], 1)),
           ("Cost, cents", fmt(block["mean"]["x"]["cents"], 4), fmt(block["mean"]["y"]["cents"], 4),
            plus(units["cents"], 4), span(units["cents_interval"], 4))]
    for name, key in (("Model calls", "calls"), ("Seconds", "seconds")):
        m = block[key]
        out.append((name, fmt(m["x"], 2), fmt(m["y"], 2), plus(m["difference"], 2), span(m["interval"], 2)))
    out.append(("Whole file by the end, %", *points(ended)))
    out.append(("Answer score (F1 x 100)", *points(f1)))
    return out


def table(block: Record) -> List[str]:
    return ["| Measure | Sections | Whole file | Difference | Interval |", "| --- | --- | --- | --- | --- |"] + \
        ["| " + " | ".join(row) + " |" for row in rows(block)]


def markdown(d: Record) -> str:
    """The record as tables, from its rounded data alone."""
    asked, within = d["questions"], "subset" if "subset_sha256" in d else "plan"
    lines = ["# The earlier run on the questions of this plan", "", *subset_line(d),
             f"Plan {d['plan_sha256']}, model {d['model']}. These sessions ran before the test of the plugin was "
             "designed. They are the study's two arms: its own tool giving the whole file, and its own tool giving "
             "the sections that fit the question. No session of the plugin is in this file, and nothing in it is a "
             "verdict.", "", stated(d), "",
             f"Of the {within}'s {asked['planned']} questions, {asked['compared']} have a usable session in both arms; "
             f"{asked['not_found']} were not found and {asked['not_complete']} are not complete. "
             + (f"{asked['outside_subset']} lines belong to questions of the plan outside the subset. "
                if "outside_subset" in asked else "") + "A difference is "
             "sections minus whole file: below zero, the sections cost less. A unit is the price of one uncached input "
             "token.", "",
             f"## All questions{' of the subset' if within == 'subset' else ''}", ""] + table(d["all"]) + [""]
    for k, block in d["by_stratum"].items():
        lines += [f"## Size group {k}: {block['pairs']} questions", ""] + table(block) + [""]
    lines += ["Export files, by SHA-256:", ""] + [f"- {sha}" for sha in d["export_sha256"]] + [""]
    return "\n".join(lines)


def refuse_existing(out_dir: Path, names: Tuple[str, ...] = (EARLIER_JSON, EARLIER_MD),
                    error: type = EarlierError) -> None:
    """`error` when `out_dir` is there and no directory, or holds one of these names, be it a link to nowhere."""
    if os.path.lexists(out_dir) and not os.path.isdir(out_dir):
        raise error(f"--out must be a directory; {out_dir} exists and is not one")
    for name in names:
        if os.path.lexists(Path(out_dir) / name):
            raise error(f"{Path(out_dir) / name} exists; a file is never overwritten, choose another directory")


def write_record(data: Record, text: str, out_dir: Path, names: Tuple[str, str], error: type) -> Tuple[str, str]:
    """Write a rounded record as JSON (sorted keys) and its text; returns the SHA-256 of both files."""
    refuse_existing(out_dir, names, error)
    try:
        dumped = json.dumps(data, indent=1, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n"
    except ValueError:
        raise error("a value is not a finite number; nothing was written") from None
    return study.write_new(Path(out_dir) / names[0], dumped), study.write_new(Path(out_dir) / names[1], text)


def write(record: Record, out_dir: Path) -> Tuple[str, str]:
    """Write `earlier.json` and `earlier.md`; neither may exist."""
    data = analyse.rounded(record)
    return write_record(data, markdown(data), out_dir, (EARLIER_JSON, EARLIER_MD), EarlierError)
