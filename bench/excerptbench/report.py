"""Report stage: summary.md from the JSON summaries of the other stages.

It needs all three summaries and refuses to mix runs: the digest of
retrieval.jsonl that the retrieval summary records must equal the one the
predict summary records as its input.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from . import costs, predict, retrieval, simulate
from .datasets import CALIBRATION, DATASETS, REASONS, TEST
from .files import InputError, read_json
from .readers import NAMES

REPORT = "summary.md"
MIDDLE = {"C": 50000, "T": 10, "a": 150}
NAMES_OF = {"qasper": "QASPER", "conditionalqa": "ConditionalQA"}


def unsigned_zero(s: str) -> str:
    """Drop the minus sign of a formatted value that rounds to zero."""
    return s[1:] if s.startswith("-") and not s.strip("-0.,%") else s


def pct(x: Optional[float], digits: int = 1) -> str:
    return "n/a" if x is None else unsigned_zero(f"{100 * x:.{digits}f}%")


def num(x: Optional[float], digits: int = 0) -> str:
    if x is None:
        return "never"
    return unsigned_zero(f"{x:,.{digits}f}")


def ci(lo: Optional[float], hi: Optional[float], scale: float = 100, digits: int = 1,
       single: bool = False) -> str:
    """An interval; `single` flags one from a single document, which is degenerate."""
    if lo is None or hi is None:
        return "n/a"
    return f"[{num(lo * scale, digits)}, {num(hi * scale, digits)}]" + (" (one document)" if single else "")


def table(head: Sequence[str], rows: List[Sequence[str]]) -> List[str]:
    out = ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return out + [""]


def _records(summary: List[dict], **match) -> List[dict]:
    return [r for r in summary if all(r.get(k) == v for k, v in match.items())]


def exclusions(ret: dict) -> List[str]:
    rows = []
    for dataset in DATASETS:
        for split in (CALIBRATION, TEST):
            e = ret["exclusions"].get(dataset, {}).get(split)
            if e:
                rows.append([NAMES_OF[dataset], split, num(e["total"]), num(e["included"])]
                            + [num(e[r]) for r in REASONS])
    out = (["## Questions included", "",
            "This table counts the questions of each split and why some were left out. "
            "Train is the calibration split and dev the test split.", ""]
           + table(["Dataset", "Split", "Questions", "Included"] + [r.capitalize() for r in REASONS], rows))
    rows = []
    for dataset in DATASETS:
        for split in (CALIBRATION, TEST):
            e = ret.get("evidence_handling", {}).get(dataset, {}).get(split)
            if e:
                rows.append([NAMES_OF[dataset], split, num(e["cite_floats"]), num(e["kept_set_lost_floats"]),
                             num(e["every_kept_set_lost_floats"]), num(e["sets_dropped"]),
                             num(e["questions_with_sets_dropped"]), num(e["text_only"])])
    out += ["### Table and figure evidence", "",
            "QASPER annotators can cite a table or figure. Such evidence is dropped from the annotator's set, "
            "so a question can count as a hit on its text alone even when the table or figure part was not "
            "delivered. An annotator set is dropped entirely when no text evidence is left or its text is not "
            "found. This table counts, over the included questions: those where some annotator cited a table "
            "or figure; those where some kept set lost such a part; those where every kept set lost one; the "
            "annotator sets dropped, and the questions that lost at least one; and the text-only questions, "
            "none of whose annotators cited a table or figure, which form the text-only subset below.", ""]
    return out + table(["Dataset", "Split", "Cite a table or figure", "Some kept set lost one",
                        "Every kept set lost one", "Sets dropped", "Questions with a set dropped",
                        "Text only"], rows)


def recall_tables(ret: dict) -> List[str]:
    out = ["## Evidence recall on the test split", "",
           "Recall is the share of questions for which a reader delivered every evidence unit of at "
           "least one annotator. The interval is a 95% bootstrap interval that resamples documents. "
           "Strict recall counts only questions with an annotator whose units all have 8 or more "
           "words and occur once in the document, and counts a hit only through such an annotator. "
           "Any-unit recall is the lenient rule, a sensitivity check: at least one evidence unit of at "
           "least one annotator. Coverage is, per question, the largest share of one annotator's units "
           "that was delivered, averaged. Share is delivered tokens over file tokens. None of this shows "
           "whether a model would answer correctly from the delivered text.", ""]
    for dataset in DATASETS:
        for variant in ("question", "scenario+question"):
            recs = _records(ret["summary"], dataset=dataset, split=TEST, variant=variant)
            if not recs:
                continue
            allq = {r["reader"]: r for r in recs if r["subset"] == "all"}
            strict = {r["reader"]: r for r in recs if r["subset"] == "strict"}
            rows = []
            for name in NAMES:
                a, s = allq.get(name), strict.get(name)
                if not a:
                    continue
                one = a.get("single_doc", False)
                rows.append([name, num(a["n"]), f"{pct(a['recall'])} {ci(a['recall_lo'], a['recall_hi'], single=one)}",
                             (f"{pct(s['recall'])} {ci(s['recall_lo'], s['recall_hi'], single=s.get('single_doc', False))}"
                              f" (n={s['n']})" if s else "n/a"),
                             f"{pct(a['any_recall'])} {ci(a['any_recall_lo'], a['any_recall_hi'], single=one)}",
                             pct(a["coverage_mean"]),
                             pct(a["share_mean"]), pct(a["share_median"]), num(a["tokens_mean"]),
                             pct(a["whole_share"], 0)])
            label = "" if variant == "question" else ", queries with the scenario before the question"
            w = allq.get("whole")
            about = (f"{w['n']:,} test questions over {w['docs']:,} documents. A question's file averages "
                     f"{num(w['file_tokens_mean'])} tokens over the questions and "
                     f"{num(w['file_tokens_doc_mean'])} over the documents." if w else "Test questions.")
            if variant != "question":
                about = "The same questions, with the scenario placed before the question in the query."
            out += [f"### {NAMES_OF[dataset]}{label}", "", about, ""]
            out += table(["Reader", "Questions", "Recall [95% CI]", "Strict recall [95% CI]",
                          "Any-unit recall [95% CI]", "Mean coverage",
                          "Mean share", "Median share", "Mean tokens", "Read whole"], rows)
    out += text_only_table(ret) + covered_table(ret)
    out += ["### By file size, test split", "",
            "These tables split recall and mean delivered share by file size in estimated tokens. "
            "The question counts are in the header row; a bin with few questions is noisy, and its "
            "interval is in retrieval_summary.json.", ""]
    for dataset in DATASETS:
        recs = _records(ret["summary"], dataset=dataset, split=TEST, variant="question")
        bins = [b for b in ret["bins"] if any(r["subset"] == f"bin: {b}" for r in recs)]
        if not bins:
            continue
        by = {(r["reader"], r["subset"]): r for r in recs}
        head = ["Reader"] + [f"{b} (n={by[(NAMES[0], 'bin: ' + b)]['n']}): recall, share" for b in bins]
        rows = [[name] + [f"{pct(by[(name, 'bin: ' + b)]['recall'])}, {pct(by[(name, 'bin: ' + b)]['share_mean'])}"
                          for b in bins] for name in NAMES]
        about = f"{NAMES_OF[dataset]} test questions by the size of their file."
        missing = [b for b in ret["bins"] if b not in bins]
        if missing:
            about += f" No test file falls in the bin {', '.join(missing)}."
        out += [f"#### {NAMES_OF[dataset]}", "", about, ""] + table(head, rows)
    comps = ret.get("comparisons") or []
    if comps:
        same = ret.get("same_hits") or {}
        note = "".join(f" {k} is left out: it delivers the same windows as {v}, so its hits are identical "
                       f"and testing both would count one comparison twice in the Holm family."
                       for k, v in sorted(same.items()))
        out += ["### Paired comparisons with bm25-nodes@4, test split", "",
                "Exact McNemar tests on the questions where exactly one of the two readers hit, with "
                "Holm adjustment across every row. They treat questions as independent, which they are "
                "not within a document, so the p-values are optimistic." + note, ""]
        rows = [[NAMES_OF[c["dataset"]], c["reader"], num(c["reader_only"]), num(c["baseline_only"]),
                 f"{c['p']:.2g}", f"{c['p_holm']:.2g}"] for c in comps]
        out += table(["Dataset", "Reader", "Only reader hit", "Only bm25-nodes@4 hit", "p", "p (Holm)"], rows)
    return out


def text_only_table(ret: dict) -> List[str]:
    rows = []
    for dataset in DATASETS:
        recs = {r["reader"]: r for r in _records(ret["summary"], dataset=dataset, split=TEST,
                                                   variant="question", subset="text only")}
        allq = {r["reader"]: r for r in _records(ret["summary"], dataset=dataset, split=TEST,
                                                   variant="question", subset="all")}
        for i, name in enumerate(n for n in NAMES if n in recs):
            r = recs[name]
            one = r.get("single_doc", False)
            rows.append([NAMES_OF[dataset] if i == 0 else "", name, num(r["n"]),
                         f"{pct(r['recall'])} {ci(r['recall_lo'], r['recall_hi'], single=one)}",
                         f"{pct(r['any_recall'])} {ci(r['any_recall_lo'], r['any_recall_hi'], single=one)}",
                         pct(allq[name]["recall"]) if name in allq else "n/a"])
    if not rows:
        return []
    return (["### Text-only questions, test split", "",
             "Recall on the questions none of whose annotators cited a table or figure, beside recall on "
             "all questions. ConditionalQA has no table or figure evidence, so there the subset is every "
             "question.", ""]
            + table(["Dataset", "Reader", "Questions", "Recall [95% CI]", "Any-unit recall [95% CI]",
                     "Recall, all questions"], rows))


def covered_table(ret: dict) -> List[str]:
    rows = []
    for dataset in DATASETS:
        recs = [r for r in _records(ret["summary"], dataset=dataset, split=TEST, variant="question",
                                    subset="all") if r.get("covered_mean") is not None]
        for i, r in enumerate(recs):
            rows.append([NAMES_OF[dataset] if i == 0 else "", r["reader"], num(r["tokens_mean"]),
                         num(r["covered_mean"]), pct(r["overhead_share"])])
    if not rows:
        return []
    return (["### Delivered and covered tokens, test split", "",
             "Covered tokens are the tokens of the file's own text a delivery contains, counted by line: "
             "a delivered line counts when it equals a line of the file, at most as often as that line "
             "occurs there. Engine markup (node headers, omitted-passage markers, the partial-node hint) and "
             "the hit lines that grep-2call repeats in its windows are not covered text. Overhead is the "
             "mean share of a delivery that is not new file text, over the questions with a delivery. "
             "After a miss, the follow-up call reads the file tokens not covered.", ""]
            + table(["Dataset", "Reader", "Mean delivered", "Mean covered", "Mean overhead"], rows))


POLICY_TEXT = {
    "always whole": "read the whole file",
    "always inner": "read with the inner reader",
    "whole up to 1,200": "whole when the file has at most 1,200 tokens, inner above",
    "whole up to 4,000": "whole when the file has at most 4,000 tokens, inner above",
    "share rule 0.8": ("whole when the inner reader delivers at least 0.8 of the file's tokens, "
                       "inner below: the engine's `read` default applied to this reader's delivery"),
    "tuned threshold": ("whole up to a file size theta, inner above, where theta gives the lowest "
                        "mean cost on the calibration split for the same reader, profile and regime "
                        "(candidates 0 and every calibration file size; ties go to the smallest)"),
    "break-even": ("inner when its expected cost, at the reader's calibration miss rate and with "
                   "the tokens it delivers on the question, is below the cost of reading whole"),
    "break-even, binned q": ("the same, with the miss rate of the calibration questions in the "
                             "question's quintile of delivered share (delivered over file tokens)"),
    "break-even, blind": ("the same from the file size alone, with the miss rate, the mean "
                          "tokens per call and the mean covered tokens of the calibration questions "
                          "in the file's size decile"),
    "hindsight oracle": "the cheaper of whole and inner, knowing the outcome",
}


def policy_list(pred: dict) -> List[str]:
    policies = pred["policies"]
    number = {k: str(i + 1) for i, k in enumerate(policies)}
    added = [number[k] for k in pred["added"]]
    out = ["## Reading policies", "",
           "Each policy chooses, per question, between reading the whole file and reading with an "
           "inner reader, and pays the actual cost of its choice: the whole read, or the inner read "
           "with the question's actual outcome, where a miss costs one more call that reads the file "
           "text the inner reader did not cover.", ""]
    out += [f"{number[k]}. {k}: {POLICY_TEXT[k]}." for k in policies]
    return out + ["", f"A bin or group with fewer than {pred['min_group']} calibration questions uses the "
                  f"reader's overall values. Policies 1 to {len(pred['price_blind'])} ignore prices. "
                  "Policies 5, 7 and 8 use the tokens the inner reader delivers on the question, which "
                  "an agent knows only after reading; 3, 4, 6 and 9 use only the file size. Policies "
                  f"{', '.join(added[:-1])} and {added[-1]} were added after the results of the first "
                  "run had been seen, so their results are exploratory.", ""]


def calibration_table(pred: dict) -> List[str]:
    rows = []
    for c in pred["calibration"]:
        cand = c.get("passage_candidates")
        note = ("chosen from " + ", ".join(f"{k} {num(v)}" for k, v in sorted(cand.items()))
                if cand else "")
        rows.append([NAMES_OF[c["dataset"]], c["inner"], c["reader"], num(c["calibration_questions"]),
                     pct(c["miss_rate"]), note])
    ref = pred["reference"]
    out = (["## Calibration", "",
            "This table shows each inner reader's miss rate on the calibration split. The split also "
            "sets the bins and groups of the binned and blind break-even rules and the tuned "
            "thresholds, and it chooses the passage reader: the one with the lowest mean predicted "
            "cost per question (always inner) on the calibration split at "
            f"{ref['profile']}, C = {ref['C']:,}, T = {ref['T']}, a = {ref['a']}; those costs are listed.", ""]
           + table(["Dataset", "Inner reader", "Reader", "Calibration questions", "Calibration miss rate",
                    "Passage choice"], rows))
    rows = []
    for c in pred["calibration"]:
        for i, b in enumerate(c["share_bins"]):
            span = (f"{pct(b['lo'])} to {pct(b['hi'])}" if b["hi"] is not None
                    else f"{pct(b['lo'])} and above")
            rate = pct(b["miss_rate"]) + (" (overall rate used)" if b["count"] < pred["min_group"] else "")
            rows.append([NAMES_OF[c["dataset"]] if i == 0 else "", c["inner"] if i == 0 else "",
                         span, num(b["count"]), rate])
    out += ["### Miss rate by delivered share", "",
            "The binned break-even rule takes its miss rate from these bins: quintiles of the delivered "
            "share (tokens delivered over file tokens) on the calibration split, each including its "
            "lower edge. A test question falls in a bin by its own delivered share.", ""]
    return out + table(["Dataset", "Inner reader", "Delivered share", "Calibration questions",
                        "Miss rate"], rows)


def ledger_note(questions: int, blocks: int) -> str:
    return (f"haiku-5.5 prices a call whose prompt is over 100,000 tokens at five times its base prices; a "
            f"session wholly on one side of that threshold is priced by the closed form, one that straddles "
            f"it by the per-call ledger. Over the {blocks:,} blocks of this scenario (dataset, inner reader, "
            f"profile and regime), {questions:,} question costings took the ledger path.")


def cost_tables(pred: dict) -> List[str]:
    policies = pred["policies"]
    out = ["## Predicted cost per question, middle regime", "",
           f"C = {MIDDLE['C']:,} cached tokens before the read, T = {MIDDLE['T']} later calls, "
           f"a = {MIDDLE['a']} tokens per tool call, mode remainder. Cost is in fresh-input-token "
           "units, net of every term the policies share; USD is per 1,000 questions at list prices. "
           "Read whole is the share of questions the policy read whole; missed is the share where it "
           "relied on a partial read that missed and paid for a follow-up call. Above oracle is the "
           "mean cost above the hindsight oracle's. The tuned threshold's theta is in parentheses. These are "
           "model predictions, not metered bills, and they assume a miss costs exactly one follow-up "
           "call that reads the file text the inner reader did not cover. "
           + ledger_note(pred.get("ledger_questions", 0), len(pred["blocks"])), ""]
    reader_of = {(c["dataset"], c["inner"]): c["reader"] for c in pred["calibration"]}
    oracle = policies.index("hindsight oracle")
    for dataset in DATASETS:
        for name in costs.CACHED:
            blocks = [b for b in pred["blocks"] if b["dataset"] == dataset and b["profile"] == name
                      and all(b[k] == v for k, v in MIDDLE.items())]
            if not blocks:
                continue
            price = pred["usd_per_mtok"][name]
            about = f"{NAMES_OF[dataset]} at {name}, priced at ${price:.2f} per million fresh input tokens."
            p = costs.PROFILES[name]
            same = [n for n in costs.CACHED[:costs.CACHED.index(name)]
                    if (costs.PROFILES[n].w, costs.PROFILES[n].r, costs.PROFILES[n].o) == (p.w, p.r, p.o)]
            if same:
                about += f" Its price ratios equal those of {same[0]}, so only the USD column differs."
            rows = []
            for b in blocks:
                reader = reader_of[(dataset, b["inner"])]
                label = b["inner"] if reader == b["inner"] else f"{b['inner']} ({reader})"
                for i, pol in enumerate(policies):
                    shown = f"{pol} ({num(b['tuned_theta'])})" if pol == "tuned threshold" else pol
                    rows.append([label if i == 0 else "", shown, num(b["cost"][i]),
                                 num(b["cost"][i] * price / 1000, 2),
                                 pct(b["whole_share"][i], 0), pct(b["missed_share"][i], 0),
                                 num(b["cost"][i] - b["cost"][oracle])])
            out += [f"### {NAMES_OF[dataset]}, {name}", "", about, ""]
            out += table(["Inner reader", "Policy", "Cost", "USD per 1,000", "Read whole", "Missed",
                          "Above oracle"], rows)
    return out


def break_even_tables(pred: dict) -> List[str]:
    others = [k for k in pred["policies"] if k not in ("break-even", "hindsight oracle")]
    out = ["## Break-even against each other policy", "",
           "The difference is break-even minus the other policy, per question, with a 95% interval "
           "that resamples documents. A negative difference means the break-even rule is cheaper. "
           "This table is the middle regime at sonnet-5.5; opus-5.5 has the same price ratios and "
           "the same numbers.", ""]
    rows = []
    docs = {c["dataset"]: c["test_docs"] for c in pred["calibration"]}
    for b in pred["blocks"]:
        if b["profile"] == "sonnet-5.5" and all(b[k] == v for k, v in MIDDLE.items()):
            for i, k in enumerate(others):
                d, lo, hi = b["be_minus"][k]
                rows.append([NAMES_OF[b["dataset"]] if i == 0 else "", b["inner"] if i == 0 else "",
                             k, num(d, 1), ci(lo, hi, 1, 1, single=docs.get(b["dataset"]) == 1)])
    out += table(["Dataset", "Inner reader", "Policy", "Difference", "95% CI"], rows)
    count: Dict[tuple, List[int]] = defaultdict(lambda: [0, 0, 0])
    for b in pred["blocks"]:
        for k in others:
            _, lo, hi = b["be_minus"][k]
            count[(b["dataset"], b["inner"], k)][0 if hi < 0 else 2 if lo > 0 else 1] += 1
    rows, last = [], None
    for (d, i, k), v in count.items():
        first = (d, i) != last
        rows.append([NAMES_OF[d] if first else "", i if first else "", k] + [str(x) for x in v])
        last = (d, i)
    n, m = len(predict.regimes()), len(costs.CACHED)
    out += [f"This table counts, over all {n} regimes and the {m} cached profiles ({n * m} cases "
            "per row), where the interval lies. It is descriptive: the intervals are not adjusted for "
            "the many comparisons, and the cases are not independent (opus-5.5 repeats sonnet-5.5, and "
            "neighbouring regimes share questions). Rerunning with another bootstrap seed moved about 1 to "
            "1.5% of the classifications from one column to the next, so small counts are not evidence.",
            ""]
    return out + table(["Dataset", "Inner reader", "Policy", "Break-even cheaper", "Interval covers 0",
                        "Break-even dearer"], rows)


def regret_tables(pred: dict) -> List[str]:
    policies = pred["policies"]
    blind = len(pred["price_blind"])
    out = ["## Regret across regimes", "",
           "Regret is a policy's mean cost over that of the hindsight oracle, minus 1. Excess is its "
           f"mean cost over that of the cheapest price-blind policy (1 to {blind}) in the same regime, "
           "minus 1, so a negative excess beats every price-blind policy. Both are taken per regime, "
           "then averaged and maximised over the regimes. Best counts the regimes in which the policy "
           "is the cheapest one other than the oracle, every tied policy counting. These tables are "
           "sonnet-5.5 over the nine regimes with a = 150.", ""]
    for r in pred["regret"]:
        if r["profile"] != "sonnet-5.5" or r["regimes"] != "a = 150":
            continue
        rows = [[k, pct(r["regret_mean"][i]), pct(r["regret_max"][i]), pct(r["excess_mean"][i]),
                 pct(r["excess_max"][i]), "n/a" if r["best_count"][i] is None else str(r["best_count"][i])]
                for i, k in enumerate(policies)]
        out += [f"### {NAMES_OF[r['dataset']]}, {r['inner']}", ""]
        out += table(["Policy", "Mean regret", "Max regret", "Mean excess", "Max excess",
                      "Regimes where best"], rows)
    out += ["### Max excess at every cached profile", "",
            "This table gives each policy's max excess over the nine regimes with a = 150.", ""]
    return out + max_excess_table(policies, pred["regret"])


def max_excess_table(policies: Sequence[str], regret: List[dict]) -> List[str]:
    others = [k for k in policies if k != "hindsight oracle"]
    rows = [[NAMES_OF[r["dataset"]], r["inner"], r["profile"]]
            + [pct(r["excess_max"][policies.index(k)]) for k in others]
            for r in regret if r["regimes"] == "a = 150"]
    return table(["Dataset", "Inner reader", "Profile"] + others, rows)


SCENARIO_TEXT = {
    "lenient hits": ("A hit needs only one evidence unit of one annotator (any-unit recall), and a miss "
                     "reads the file text not covered, as in the main scenario."),
    "whole-file follow-up": ("A hit needs every unit of one annotator, as in the main scenario, but a miss "
                             "reads the whole file again instead of the text not covered."),
}


def sensitivity_tables(pred: dict) -> List[str]:
    policies = pred["policies"]
    out: List[str] = []
    for sc in pred.get("sensitivity") or []:
        name = sc["name"]
        out += [f"## Sensitivity: {name}", "",
                SCENARIO_TEXT.get(name, "") + " This is a sensitivity check of one assumption, not a "
                "second main result. Calibration miss rates, bins, groups, tuned thresholds, the break-even "
                "decisions and the test outcomes all follow this scenario; the passage reader is the one "
                "the main scenario chose. Only the regimes with a = 150 were run. "
                + f"{sc.get('ledger_questions', 0):,} question costings took the ledger path because their "
                "session straddles the haiku-5.5 price tier threshold.", ""]
        rows = [[NAMES_OF[c["dataset"]], c["inner"], c["reader"], num(c["calibration_questions"]),
                 pct(c["miss_rate"])] for c in sc["calibration"]]
        out += [f"### Calibration miss rate, {name}", ""]
        out += table(["Dataset", "Inner reader", "Reader", "Calibration questions", "Miss rate"], rows)
        out += [f"### Max excess at every cached profile, {name}", "",
                "Each policy's max excess over the nine regimes with a = 150.", ""]
        out += max_excess_table(policies, sc["regret"])
        ref = pred["reference"]
        out += [f"### Predicted cost at {ref['profile']}, {name}", "",
                f"C = {ref['C']:,}, T = {ref['T']}, a = {ref['a']}; columns as in the main cost tables.", ""]
        oracle = policies.index("hindsight oracle")
        price = pred["usd_per_mtok"][ref["profile"]]
        rows = []
        for b in sc["blocks"]:
            for i, pol in enumerate(policies):
                shown = f"{pol} ({num(b['tuned_theta'])})" if pol == "tuned threshold" else pol
                rows.append([NAMES_OF[b["dataset"]] if i == 0 else "", b["inner"] if i == 0 else "", shown,
                             num(b["cost"][i]), num(b["cost"][i] * price / 1000, 2),
                             pct(b["whole_share"][i], 0), pct(b["missed_share"][i], 0),
                             num(b["cost"][i] - b["cost"][oracle])])
        out += table(["Dataset", "Inner reader", "Policy", "Cost", "USD per 1,000", "Read whole", "Missed",
                      "Above oracle"], rows)
    return out


def simulate_tables(sim: dict) -> List[str]:
    lc = sim["ledger_check"]
    out = ["## Cost model checks", "",
           f"The ledger and the closed forms were compared in exact arithmetic on {lc['cases']:,} cases "
           f"(every profile, C as below and 95,000, T and a as below, three file sizes, two partial sizes, "
           f"both modes, hit and "
           f"miss, and a three-call read). The closed forms assume one set of prices for the whole "
           f"session, so a case is checked when all its calls are at or below the haiku-5.5 tier threshold "
           f"of 100,000 prompt tokens ({lc['below']:,} cases, every case of the other profiles among them), "
           f"or all are above it ({lc['above']:,}, where the closed form is multiplied by the factor 5); "
           f"{lc['straddling']:,} cases straddle the threshold and are not checked. Of the "
           f"{lc['checked']:,} checked, {lc['mismatches']} differed.", "",
           "### Break-even file size", "",
           "F* is the file size in tokens above which a partial read of P = 800 tokens is expected to "
           "cost less than reading the whole file, for a miss rate q, at a = 150. R is the price of "
           "one extra call; the simplified R leaves out holding the tool call itself, and the last "
           "column says how far that changes F* in mode repeat at q = 0.3. In mode remainder with "
           "q = 1 a partial read never wins. At haiku-5.5 and C = 150,000 every call is over the price "
           "tier threshold, so R is five times its base value there; F*, which depends only on price "
           "ratios, is the same as it would be without the tier.", ""]
    rows = []
    for r in sim["break_even"]:
        if r["a"] != 150:
            continue
        rep, sim_rep = r["F*_repeat_q0.3"], r["F*_simple_repeat_q0.3"]
        rows.append([r["profile"], num(r["C"]), str(r["T"]), num(r["R"]),
                     pct(r["R_simple_error"]), num(rep), num(r["F*_repeat_q1.0"]),
                     num(r["F*_remainder_q0.3"]), num(r["F*_remainder_q1.0"]),
                     pct((sim_rep - rep) / rep)])
    return out + table(["Profile", "C", "T", "R", "Simplified R error", "F* repeat q=0.3",
                        "F* repeat q=1", "F* remainder q=0.3", "F* remainder q=1",
                        "F* error with simplified R"], rows)


def _at(r: dict) -> str:
    return f"F = {r['F']:,}, P = {r['P']}, s = {r['s']}, T_end = {r['T_end']}"


def _ks(ks: Sequence[int]) -> str:
    return " and ".join(str(k) for k in ks)


def _optimal(r: dict) -> str:
    if r["optimal"] == "deferred":
        return f"deferral at lookup {r['deferred_j']}"
    return {"whole": "reading whole at the first lookup", "partial": "partial throughout"}[r["optimal"]]


def lookup_tables(sim: dict) -> List[str]:
    fr, on, grid = sim["first_read"], sim["online"], sim["online_grid"]
    out = ["## Repeated lookups in one file", "",
           "K lookups hit one file in a session, s calls apart, with T_end calls after the last. A file "
           "read whole at the first lookup answers every later lookup from context. Partial throughout "
           "reads P tokens at every lookup, or what is left of the file when that is less, each after the first in one extra call. Deferral at lookup j "
           "reads P tokens at lookups 1 to j - 1 and the unread rest at lookup j. The hindsight optimum "
           "is the cheapest of these for the actual K. Costs are on the ledger, net of shared costs, with "
           "each call priced at its own haiku-5.5 tier. "
           "Grid: " + "; ".join(f"{k} in {', '.join(f'{x:,}' for x in v)}" for k, v in grid.items())
           + f", four cached profiles: {fr['points']:,} points without K.", "",
           "A rule that does not know K must choose its first read before K is known. At each point and "
           "K, rw(K) is the cost of reading whole first over the optimum, and rp(K) the cheapest cost of "
           "any strategy that starts partial over the optimum. A rule that starts whole has the worst "
           "ratio max rw(K) over K, and one that starts partial at least max rp(K), so no deterministic "
           "rule does better than the smaller of the two: the deterministic bound. Every strategy holds "
           "the tokens of the first lookup to the end, so with P below F reading whole first never costs "
           "more than F/P times the optimum, and at K = 1 it costs exactly that, so the deterministic "
           "bound is the smaller of F/P and max rp(K). A rule that starts whole with probability pi has "
           "an expected ratio of at least pi rw(K) + (1 - pi) rp(K) at each K; the randomised bound is "
           "the smallest worst case of that over pi, and no rule, randomised or not, does better on "
           "that family of sessions. This table gives the largest bounds over the points with a = 150 "
           "and where the randomised one occurs, with its pi and the K values whose lines meet there.",
           ""]
    rows = [[r["profile"], num(r["C"]), f"{r['deterministic']['deterministic']:.2f}",
             f"{r['randomised']['randomised']:.2f}", _at(r["randomised"]),
             f"{r['randomised']['pi']:.2f}", _ks(r["randomised"]["binding_K"])]
            for r in fr["worst_by_profile_and_C_at_a_150"]]
    out += table(["Profile", "C", "Deterministic bound", "Randomised bound", "Randomised bound at",
                  "pi", "K that bind"], rows)
    d, x = fr["worst_deterministic"], fr["worst_randomised"]
    out += [f"Over all points the largest deterministic bound is {d['deterministic']:.2f} (first at "
            f"{d['profile']}, C = {d['C']:,}, a = {d['a']}, {_at(d)}) and the largest randomised bound "
            f"is {x['randomised']:.2f} (at {x['profile']}, C = {x['C']:,}, a = {x['a']}, {_at(x)}, "
            f"pi = {x['pi']:.2f}, K = {_ks(x['binding_K'])}); the deterministic bound exceeds 2 at "
            f"{fr['deterministic_above_2']:,} points and the randomised bound at "
            f"{fr['randomised_above_2']:,}.", ""]
    w = on["worst"]
    straddling = on.get("straddling_by_profile") or {}
    out += [f"Sessions that straddle the haiku-5.5 tier threshold occur at "
            f"{sum(straddling.values()):,} combinations of point and K "
            f"({', '.join(f'{k} {v:,}' for k, v in straddling.items())}); the ledger prices them exactly.",
            ""]
    out += [f"The online rule reads P tokens per lookup until the extra-call cost it has spent on the "
            f"file reaches the cost of holding the unread remainder for the calls left in the session, "
            f"then reads the remainder once. It is given the true number of calls left in the session, "
            f"which no agent knows (it is not told how many lookups will follow), so it is not a rule that "
            f"works without knowledge of the future. It always starts partial, so its ratio is at least rp(K). "
            f"Against the hindsight optimum its worst ratio is {w['ratio']:.2f}, at {w['profile']}, "
            f"C = {w['C']:,}, a = {w['a']}, K = {w['K']}, {_at(w)}, where {_optimal(w)} is optimal. "
            f"The ratio exceeds 2 at {on['above_2']:,} of {on['points']:,} combinations of point and K.",
            "",
            f"A deferral is strictly cheaper than both reading whole and partial throughout at "
            f"{fr['deferred_strictly_cheapest']:,} of the {fr['pairs']:,} combinations of point and K.", ""]
    return out


def run(out: Path) -> str:
    parts = ["# excerptbench pilot summary", "",
             "No model read or answered anything here. Evidence recall says whether a reader delivered "
             "the text annotators marked as evidence; it is not answer accuracy. Costs are predictions "
             "from list prices recorded 2026-11-03 and checked against the vendor's price page as read on "
             "2026-12-12, and a cost model, not metered bills. Token counts come from a heuristic "
             "estimator, and the grep readers are scripted stand-ins for an agent.",
             ""]
    paths = [out / retrieval.SUMMARY, out / predict.SUMMARY, out / simulate.SUMMARY]
    missing = [p.name for p in paths if not p.is_file()]
    if missing:
        raise InputError(f"{out}: missing {', '.join(missing)}; run the stages that write them first")
    ret, pred, sim = (read_json(p) for p in paths)
    if ret.get("lines_sha256") is None or ret.get("lines_sha256") != pred.get("input_sha256"):
        raise InputError(f"{out}: {predict.SUMMARY} was not computed from the {retrieval.LINES} that "
                         f"{retrieval.SUMMARY} describes; rerun predict")
    parts += exclusions(ret) + recall_tables(ret)
    parts += (policy_list(pred) + calibration_table(pred) + cost_tables(pred)
              + break_even_tables(pred) + regret_tables(pred) + sensitivity_tables(pred))
    parts += simulate_tables(sim) + lookup_tables(sim)
    text = "\n".join(parts).rstrip("\n") + "\n"
    (out / REPORT).write_text(text, encoding="utf-8")
    return text
