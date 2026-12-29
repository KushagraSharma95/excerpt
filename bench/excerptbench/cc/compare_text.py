"""`compare.json` as tables and sentences (`compare.md`), written for the author.

The sentences follow the forms that `prereg/addendum-2.md` fixed before the
first session: what a comparison of costs may be called depends on its
interval alone, and every such sentence names its setting. A plan without all
five arms is a sample and is called one; a rehearsal is put in no words. No sentence says
that anything is saved, confirmed or replicated, and there is no verdict.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import analyse, earlier, picks
from .compare import SEQUENCES, CompareError, Record
from .received import READ_WORDS
from .spec import ARMS_2, PLUGIN_SHA256, PLUGIN_VERSION

COMPARE_JSON = "compare.json"
COMPARE_MD = "compare.md"
FILES = (COMPARE_JSON, COMPARE_MD)

ARM = {"whole": "study, whole file", "nodes": "study, sections", "builtin": "Claude Code alone",
       "plugin": "plugin installed", "plugin-only": "plugin tools only"}
HEAD = {arm: name[0].upper() + name[1:] for arm, name in ARM.items()}  # at the start of a cell or a heading
# An arm as the subject of a sentence about its cost, and as what it is compared with.
SUBJECT = {"whole": "a session with the study's tool giving the whole file",
           "nodes": "a session with the study's tool giving sections", "builtin": "a session of Claude Code alone",
           "plugin": "a session with the plugin installed", "plugin-only": "a session with the plugin's tools alone"}
OBJECT = dict(SUBJECT, builtin="Claude Code alone")
QUESTION = {"A": "Does installing the plugin make a session cheaper?",
            "C": "The study's own question, asked of the plugin's tools.",
            "D": "The plugin's tools against the study's tool, in the same setting.",
            "E": "Claude Code's own reading against the study's baseline.",
            "F": "The study's own result, measured again today."}
FILES_OF = {"qasper": "scientific papers as the files"}
MEASURES = (("calls", "Model calls", 1), ("seconds", "Seconds", 1),
            ("first_hit", "First read held the evidence, %", 100),
            ("end_hit", "Evidence held by the end, %", 100), ("whole_by_end", "Whole file by the end, %", 100),
            ("f1", "Answer score (F1 x 100)", 100))
CHOICE = (("first_read_through_plugin", "First read by excerpt_search, excerpt_read or excerpt_resolve"),
          ("first_read_any_plugin_tool", "First read by any tool of the plugin"),
          ("any_plugin_call", "Any call of a plugin tool"), ("any_plugin_read", "Any read by a plugin tool"),
          ("tool_search", "ToolSearch called"), ("skill", "The plugin's skill used"),
          ("no_read", "No read at all"),
          ("no_read_helper", "No read in the main loop, and a helper agent was started (such a session may have read "
                             "through its helper)"))
REHEARSAL = "This is a rehearsal on train questions: it checks that the run works, and its numbers are no results."
SAMPLE = "A sample shows a direction and is no test."

fmt = analyse.fmt


# ---------------------------------------------------------------- numbers and sentences

def _percent(value: float) -> str:
    return f"{abs(100 * value):.1f}%"


def _side(value: float) -> str:
    """One end of an interval in words: how much less or more X cost."""
    return f"{_percent(value)} {'less' if value < 0 else 'more'}"


def _plus(value: Optional[float], digits: int) -> str:
    return "n/a" if value is None else f"{value:+.{digits}f}"


def _span(interval: Optional[Sequence[float]], digits: int, factor: float = 1) -> str:
    return "n/a" if interval is None else \
        f"{_plus(factor * interval[0], digits)} to {_plus(factor * interval[1], digits)}"


def model_name(model: str) -> str:
    """`claude-haiku-5-5` as "Claude Haiku 5.5"."""
    words = model.split("-")
    return " ".join([w.capitalize() for w in words if not w.isdigit()] + [".".join(w for w in words if w.isdigit())])


def setting(d: Record, arms: Sequence[str]) -> str:
    """What every sentence about a cost names."""
    parts = [model_name(d["model"]), "Claude Code " + (" and ".join(d["versions"]) or "of unknown version")]
    if any(a in ("plugin", "plugin-only") for a in arms):
        parts.append(f"plugin excerpt {PLUGIN_VERSION}" if d["plugin_sha256"] == [PLUGIN_SHA256] else
                     "a plugin that is not the release under test")
    return ", ".join(parts + [FILES_OF.get(d["dataset"], f"the files of {d['dataset']}"),
                              "one question per session"])


def is_rehearsal(d: Record) -> bool:
    return d["kind"] == "rehearsal"


def is_sample(d: Record) -> bool:
    """Whether the plan is a sample in the sense of the signed text: it does not have all five arms."""
    return not is_rehearsal(d) and len(d["arms"]) < len(ARMS_2)


def _where(d: Record, n: int) -> str:
    """How a sentence begins whose figure rests on `n` questions: with what was run, and with the questions behind
    the figure when they are not all of it."""
    asked, what = d["counts"]["questions"], "sample" if is_sample(d) else "test"
    if n != asked:
        return f"In this {what}, on {n} of " + (f"the {asked} questions of the subset," if "subset_sha256" in d else
                                                f"its {asked} questions,")
    if is_sample(d):
        return f"In this sample of {n} questions"
    return f"In this test, on the {n} questions of the subset," if "subset_sha256" in d else "In this test"


def _no_difference(d: Record, n: int) -> str:
    if n == d["counts"]["questions"] and (is_sample(d) or "subset_sha256" not in d):
        return f"The {'sample' if is_sample(d) else 'test'} showed no difference in cost"
    return f"{_where(d, n)} no difference in cost was shown"


def partial(d: Record) -> Optional[str]:
    """What stands before the sentences when the export does not hold every session of the plan, with a subset every
    one on its questions; else None."""
    c = d["counts"]
    if c["found"] == c["planned"]:
        return None
    return f"The export holds {c['found']} of the plan's {c['planned']} sessions" \
           f"{' on the questions of the subset' if 'subset_sha256' in d else ''}. The sentences below describe those " \
           "sessions only and are no result of the test as planned."


def sentence(c: Record, d: Record) -> str:
    """What the signed text allows to be said of a comparison of costs, with its setting."""
    if not c["pairs"]:
        return "No question has a usable session with a known cost in both arms."
    if c["reading"] is None:
        return "There are too few documents for an interval, so nothing is said about the cost."
    if c["reading"] == "no_difference_shown":
        said = f"{_no_difference(d, c['pairs'])}; the interval was {_side(c['interval'][0])} to " \
               f"{_side(c['interval'][1])}"
    else:
        low, high = sorted(map(abs, c["interval"]))
        said = f"{_where(d, c['pairs'])} {SUBJECT[c['x']]} cost {_percent(c['relative'])} " \
               f"{'less' if c['reading'] == 'cheaper' else 'more'} than {OBJECT[c['y']]} (interval {_percent(low)} " \
               f"to {_percent(high)})"
    return f"{said}. Setting: {setting(d, (c['x'], c['y']))}."


# ---------------------------------------------------------------- tables

def _table(head: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    return ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"] + \
        ["| " + " | ".join(str(c) for c in row) + " |" for row in rows] + [""]


def _counted(c: Record) -> str:
    """A count among the sessions of which it is known, with its share."""
    return "n/a" if not c["known"] else f"{c['count']} of {c['known']} ({picks._pct(c['share'])})"


def _arm_rows(tables: Dict[str, Record]) -> List[List[str]]:
    """The table of the arms, a column per arm."""
    def row(name: str, of: Any) -> List[str]:
        return [name] + [of(t) for t in tables.values()]

    def both(key: str) -> Any:
        return lambda t: f"{t[key]['calls']} in {t[key]['sessions']} sessions"
    return [
        row("Usable sessions", lambda t: t["sessions"]), row("with a known cost", lambda t: t["priced"]),
        row("Mean cost, units", lambda t: fmt(t["units"], 1)), row("Mean cost, cents", lambda t: fmt(t["cents"], 4)),
        row("Mean model calls", lambda t: fmt(t["calls"], 2)), row("Mean seconds", lambda t: fmt(t["seconds"], 2)),
        row("Mean answer score (F1 x 100)", lambda t: fmt(None if t["f1"] is None else 100 * t["f1"], 1)),
        row("Sessions with a read", lambda t: _counted(t["read"])),
        row("Mean share of the file, first read, of sessions with a read", lambda t: picks._pct(t["first_share"])),
        row("Mean share of the file, by the end", lambda t: picks._pct(t["end_share"])),
        row("Whole file by the end", lambda t: _counted(t["whole_by_end"])),
        row("First read held the evidence", lambda t: _counted(t["first_hit"])),
        row("Evidence held by the end", lambda t: _counted(t["end_hit"])),
        row("Median prompt of the first call, tokens", lambda t: fmt(t["first_prompt"], 0)),
        row("Sessions over 8 turns", lambda t: t["over_8_turns"]),
        row("Sessions at the turn limit", lambda t: t["turn_limit"]),
        row("Denied calls", both("denied")), row("Results that point to a file on disk", both("pointers")),
        row("Cold start: nothing read from the cache", lambda t: t["cold"]["nothing_read"]),
        row("Cold start: under half of the arm's median", lambda t: t["cold"]["under_half"]),
        row("Sessions with a helper agent", lambda t: t["helper"]),
        row("Sessions of more than one cycle", lambda t: t["cycles"]),
        row("Sessions whose answer is not from the last result line", lambda t: t["early_answer"]),
        row("Calls of tools that were not listed",
            lambda t: ", ".join(f"{name} {n}" for name, n in t["unlisted"]) or "none")]


def _pair_rows(c: Record) -> List[List[str]]:
    x, y, diff = c["mean"]["x"], c["mean"]["y"], c["difference"]
    out = [["Cost, relative", c["pairs"], "", "", picks._pct(c["relative"], True),
            picks._pct_interval(c["interval"], True)],
           ["Cost, units", c["pairs"], fmt(x["units"], 1), fmt(y["units"], 1), _plus(diff["units"], 1),
            _span(diff["units_interval"], 1)],
           ["Cost, cents", c["pairs"], fmt(x["cents"], 4), fmt(y["cents"], 4), _plus(diff["cents"], 4),
            _span(diff["cents_interval"], 4)]]
    for key, name, factor in MEASURES:
        m = c[key]
        mean = [None if v is None else factor * v for v in (m["x"], m["y"], m["difference"])]
        out.append([name, m["pairs"], fmt(mean[0], 2), fmt(mean[1], 2), _plus(mean[2], 2),
                    _span(m["interval"], 2, factor)])
    return out


def _pair(c: Record) -> List[str]:
    return _table(["Measure", "Pairs", HEAD[c["x"]], HEAD[c["y"]], "Difference", "Interval"],
                  _pair_rows(c)) + \
        [f"In {c['x_cheaper']} of {c['pairs']} pairs {SUBJECT[c['x']]} cost less"
         + (f"; in {c['ties']} both cost the same." if c["ties"] else "."), ""]


def _choice_rows(b: Record) -> List[List[str]]:
    return [[name, b[key]["count"], picks._pct(b[key]["share"]), picks._pct_interval(b[key]["wilson"]),
             picks._pct_interval(b[key]["interval"])] for key, name in CHOICE]


def _by_tool(b: Record) -> str:
    return ", ".join(f"{tool} {n}" for tool, n in b["first_read_by_tool"]) or "none"


def _said_choice(b: Record, where: str = "") -> str:
    """The signed sentence of B; `where` is what stands before it."""
    said = f"agent's first read went through the plugin in {b['first_read_through_plugin']['count']} of " \
           f"{b['sessions']} sessions."
    return f"{where} the {said}" if where else f"The {said}"


# ---------------------------------------------------------------- the report

def _opening(d: Record) -> List[str]:
    what = "Rehearsal. " if is_rehearsal(d) else "Sample. " if is_sample(d) else ""
    lines = [f"# {what}The plugin as installed: {model_name(d['model'])}", "", *earlier.subset_line(d),
             "This analysis was added after the study's results were known. It has no bar and gives no verdict. What "
             "it computes and how its results may be put in words was fixed in prereg/addendum-2.md, signed before "
             "the first session.", ""]
    if d["agents"] != ["claude"]:
        lines += ["**These are sessions of the stand-in agent. No model was called, and no number below says "
                  "anything about the plugin.**", ""]
    versions = ", ".join(d["versions"]) or "unknown"
    lines += [f"Plan {d['plan_sha256']} ({d['kind']}), data set {d['dataset']}, split {d['split']}, model "
              f"{d['model']}, instructions {d['instructions']}, Claude Code {versions}. Plugin digest: "
              f"{', '.join(d['plugin_sha256']) or 'none'}.", ""]
    if len(d["versions"]) > 1:
        lines += ["**The sessions ran on more than one version of Claude Code.**", ""]
    return lines + [
        "A cost is that of a whole session at list prices, helpers included, in units: a unit is the price of one "
        f"uncached input token, and a million units are {d['prices']['usd_per_million_units']} USD. It is no "
        "invoice: the sessions were part of a subscription. A difference is always the first arm minus the second, "
        "so below zero the first cost less. Intervals are 95%, from "
        f"{d['resamples']} draws of the documents with the seed {d['seed']}.", ""]


def _counts(d: Record) -> List[str]:
    c, arms = d["counts"], list(d["arms"])
    statuses = [[s] + [by.get(a, 0) for a in arms] for s, by in c["by_status"].items()]
    flags = sorted({f for by in c["flags"].values() for f in by})
    check = d["cost_check"]
    return ["## Sessions", "",
            f"The {'subset' if 'outside_subset' in c else 'plan'} has {c['planned']} sessions on {c['questions']} "
            f"questions; the export holds {c['found']} of "
            f"them, {c['missing']} are missing, and {c['foreign']} lines belong to no session of the plan. "
            + (f"{c['outside_subset']} lines belong to questions of the plan outside the subset and are not used. "
               if "outside_subset" in c else "") +
            f"{c['complete_sets']} questions have a usable session in every arm. Warm-up sessions are in no export "
            "line. A session that a guard stop ended is run again and only its last attempt is exported; the stops "
            "are in the run's journal.", ""] + \
        _table(["Status"] + [HEAD[a] for a in arms], statuses + [["usable"] + [c["usable"][a]
                                                                                          for a in arms]]) + \
        (_table(["Flag"] + [HEAD[a] for a in arms],
                [[f] + [c["flags"][a].get(f, 0) for a in arms] for f in flags]) if flags else []) + \
        ["How the costs came about:", ""] + \
        _table(["Usable sessions"] + [HEAD[a] for a in arms],
               [[name] + [check[a][key] for a in arms] for key, name in (
                   ("remainder", "whose totals hold more than the main loop's calls"),
                   ("usage_short", "whose totals hold less (flag usage_short)"),
                   ("no_totals", "priced from the main loop's calls alone: the result line had no totals"),
                   ("unpriced", "with a model without a list price: no cost"),
                   ("over_tier", "with a helper's prompt above the size where the list price of its model rises"),
                   ("model_suffix", "whose totals name the model with a suffix (flag model_suffix)"),
                   ("totals_order", "whose largest totals were not in the last result line (flag totals_order)"),
                   ("cycle_open", "that ended with a cycle still open (flag cycle_open)"),
                   ("task_open", "that ended with a background task still open (flag task_open)"))]
               + [["Largest gap to the agent's own cost, USD"] + [fmt(check[a]["largest_usd_difference"], 6)
                                                                  for a in arms]]) + \
        ["A helper's calls that only the totals show can be priced but not counted, so they are missing from the "
         "numbers of model calls.", ""]


def _groups(d: Record) -> List[str]:
    lines = ["## By size of the file", "",
             "Size group 0 has the smallest files. Each group has only a part of the questions, so its intervals are "
             "wider than those above.", ""]
    for k, group in d["by_stratum"].items():
        lines += [f"### Size group {k}", ""] + _table([""] + [HEAD[a] for a in group["arms"]],
                                                      _arm_rows(group["arms"]))
        rows = [[f"{name}: {ARM[c['x']]} against {ARM[c['y']]}", c["pairs"], picks._pct(c["relative"], True),
                 picks._pct_interval(c["interval"], True), _plus(c["difference"]["units"], 1),
                 _plus(c["calls"]["difference"], 2), _plus(c["seconds"]["difference"], 2),
                 picks._points(c["f1"]["difference"])] for name, c in group["comparisons"].items()]
        if rows:
            lines += _table(["Comparison", "Pairs", "Cost, relative", "Interval", "Units", "Calls", "Seconds",
                             "F1 x 100"], rows)
        if "choice" in group:
            b = group["choice"]
            lines += [f"{_said_choice(b)} First reads by tool: {_by_tool(b)}.", ""]
    return lines


def _split(d: Record) -> List[str]:
    rows = []
    for key, name in (("through_plugin", "First read through the plugin"),
                      ("not_through_plugin", "First read another way, or none")):
        for arm in ("plugin", "builtin"):
            s = d["split_by_first_read"][key][arm]
            if s is not None:
                rows.append([name if arm == "plugin" else "the same questions, Claude Code alone", s["sessions"],
                             fmt(s["units"], 1), fmt(s["cents"], 4), fmt(s["calls"], 2),
                             fmt(None if s["f1"] is None else 100 * s["f1"], 1)])
    return ["## The arm with the plugin, by its first read", "",
            "These are not random groups: the agent chose how to read, and it may choose differently on easy and on "
            "hard questions. A difference between the groups does not show what the plugin does.", ""] + \
        _table(["Sessions", "Number", "Mean units", "Mean cents", "Mean calls", "F1 x 100"], rows)


def _repriced(d: Record) -> List[str]:
    rows = []
    for name, r in d["repriced"].items():
        for key, how in (("started_cold", "every session started cold"),
                         ("hour_writes", "cache writes at the one-hour price")):
            rows.append([f"{name}: {ARM[r['x']]} against {ARM[r['y']]}", how, r["pairs"], fmt(r[key]["mean"]["x"], 1),
                         fmt(r[key]["mean"]["y"], 1), picks._pct(r[key]["relative"], True),
                         picks._pct_interval(r[key]["interval"], True)])
    return ["## The same token counts at other prices", "",
            "No session ran this way. The recorded token counts are priced as if every session had written its first "
            f"prompt into the cache, and with cache writes at {d['prices']['write_1h']} instead of "
            f"{d['prices']['write_5m']} times the input price.", ""] + \
        _table(["Comparison", "Priced as if", "Pairs", "First, units", "Second, units", "Relative", "Interval"], rows)


def _agreement(d: Record) -> List[str]:
    return ["## Do the two ways of judging a read agree?", "",
            "In the study's two arms the tool server's own log says what was sent. In every arm the text of the "
            "tool results is judged. This is how often the two say the same.", ""] + \
        _table(["Measure"] + [HEAD[a] for a in d["agreement"]],
               [[name] + [_counted(g[key]) for g in d["agreement"].values()] for key, name in (
                   ("first_hit", "First read held the evidence"), ("end_hit", "Evidence held by the end"),
                   ("whole_by_end", "Whole file by the end"))])


def _change(c: Record) -> List[str]:
    """The difference between the study's two arms in both runs, side by side."""
    def row(name: str, m: Record, digits: int) -> List[Any]:
        return [name, c["questions"], _plus(m["then"], digits), _plus(m["now"], digits),
                _plus(m["difference"], digits), _span(m["interval"], digits)]
    return ["Sections minus whole file, on the questions with a cost in both arms of both runs:", ""] + \
        _table(["Sections minus whole file", "Questions", "Then", "Today", "Today minus then", "Interval"],
               [row("Cost, units", c["units"], 1), row("Cost, cents", c["cents"], 4),
                ["Cost, relative", c["questions"], picks._pct(c["relative"]["then"], True),
                 picks._pct(c["relative"]["now"], True), "", ""]])


def _earlier(d: Record) -> List[str]:
    e, now, asked = d["earlier"], d["comparisons"].get("F"), "subset" if "subset_sha256" in d else "plan"
    then = e["all"]
    lines = ["## The earlier run on the same questions", "",
             f"{e['questions']['compared']} of the {asked}'s questions have both sessions of the study's two arms in "
             "the earlier run. Those sessions ran before this test was designed. Whether a session had the whole "
             "file by its end is taken from the tool server's log there and from the text of the results today.", "",
             earlier.stated(e), "", "Sections against whole file, then:", ""] + earlier.table(then) + [""]
    if now is not None:
        lines += ["Sections against whole file, today:", ""] + earlier.table(now) + [""]
        rows = [[HEAD[a], t["questions"], fmt(t["then"], 1), fmt(t["now"], 1), _plus(t["difference"], 1),
                 _span(t["interval"], 1)] for a, t in e["then_and_now"].items()]
        lines += _table(["Arm", "Questions", "Then, units", "Today, units", "Today minus then", "Interval"], rows)
    if "change" in e:
        lines += _change(e["change"])
    return lines


def _words(d: Record) -> List[str]:
    """The section "In words": a sentence per named comparison, and B's count."""
    b, less = [], partial(d)
    if "choice" in d:
        where = _where(d, d["choice"]["sessions"]) if "subset_sha256" in d else ""
        b = [f"- **B. How often does the agent read through the plugin?** {_said_choice(d['choice'], where)}"]
    lines = ["## In words", ""] + ([] if less is None else [f"**{less}**", ""])
    for name, c in d["comparisons"].items():
        lines += [f"- **{name}. {QUESTION[name]}** {sentence(c, d)}"] + (b if name == "A" else [])
    lines += [] if "A" in d["comparisons"] else b
    return lines + ["", *([SAMPLE, ""] if is_sample(d) else []),
                    "The plan makes no claim about the quality of answers, whatever the scores show. They are in the "
                    "tables, their differences with intervals.", ""]


def markdown(d: Record) -> str:
    """The report, from the rounded data of `compare.json` alone."""
    lines = _opening(d) + ([REHEARSAL, ""] if is_rehearsal(d) else _words(d)) + _counts(d)
    lines += ["## The arms", "", "Over each arm's own usable sessions:", ""] + \
        _table([""] + [HEAD[a] for a in d["arms"]], _arm_rows(d["arms"])) + \
        [f"A read is a result, no error, with a line of the file of {READ_WORDS} words or more. A session without a "
         "read holds no evidence, neither at its first read nor by the end.", ""]
    if len(d["arms"]) > 1:
        lines += [f"Over the {d['counts']['complete_sets']} questions with a usable session in every arm:", ""] + \
            _table([""] + [HEAD[a] for a in d["arms"]], _arm_rows(d["arms_complete_sets"]))
    if d["comparisons"]:
        lines += ["## The named comparisons", ""]
        for name, c in d["comparisons"].items():
            lines += [f"### {name}: {ARM[c['x']]} against {ARM[c['y']]}", "", QUESTION[name], ""] + _pair(c)
    if "choice" in d:
        lines += ["## B: which tool the agent picked", "", _said_choice(d["choice"]), ""] + \
            _table(["In the arm with the plugin", "Sessions", "Share", "Wilson interval", "Interval over documents"],
                   _choice_rows(d["choice"])) + [
                "A helper may also read in a session whose main loop reads later; those sessions are in \"Sessions "
                "with a helper agent\" above.", "", f"First reads by tool: {_by_tool(d['choice'])}.", ""]
    lines += _groups(d)
    if "split_by_first_read" in d:
        lines += _split(d)
    lines += ["## The most frequent sequences of tool calls", "", f"At most {SEQUENCES} per arm.", ""]
    for arm, found in d["sequences"].items():
        lines += _table([HEAD[arm], "Sessions"], [[names or "no call", n] for names, n in found])
    if d["repriced"]:
        lines += _repriced(d)
    if "agreement" in d:
        lines += _agreement(d)
    if "earlier" in d:
        lines += _earlier(d)
    if d["other_pairs"]:
        lines += ["## The other pairs of arms", "", "Without comment.", ""]
        for c in d["other_pairs"]:
            lines += [f"### {HEAD[c['x']]} against {ARM[c['y']]}", ""] + _pair(c)
    lines += ["Export files, by SHA-256:", ""] + [f"- {sha}" for sha in d.get("export_sha256", [])] + [""]
    return "\n".join(lines)


def refuse_existing(out_dir: Path) -> None:
    earlier.refuse_existing(out_dir, FILES, CompareError)


def write(result: Record, out_dir: Path) -> Tuple[str, str]:
    """Write `compare.json` (sorted keys, floats rounded to 6 decimals) and `compare.md`; neither may exist.
    Returns their SHA-256."""
    data = analyse.rounded(result)
    return earlier.write_record(data, markdown(data), out_dir, FILES, CompareError)
