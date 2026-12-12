"""Report stage: summary.md from the JSON summaries of the other stages."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from . import costs, predict, retrieval, simulate
from .datasets import CALIBRATION, DATASETS, REASONS, TEST
from .files import read_json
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


def ci(lo: Optional[float], hi: Optional[float], scale: float = 100, digits: int = 1) -> str:
    if lo is None or hi is None:
        return "n/a"
    return f"[{num(lo * scale, digits)}, {num(hi * scale, digits)}]"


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
    return (["## Questions included", "",
             "This table counts the questions of each split and why some were left out. "
             "Train is the calibration split and dev the test split.", ""]
            + table(["Dataset", "Split", "Questions", "Included"] + [r.capitalize() for r in REASONS], rows))


def recall_tables(ret: dict) -> List[str]:
    out = ["## Evidence recall on the test split", "",
           "Recall is the share of questions for which a reader delivered every evidence unit of at "
           "least one annotator. The interval is a 95% bootstrap interval that resamples documents. "
           "Strict recall counts only questions with an annotator whose units all have 8 or more "
           "words and occur once in the document, and counts a hit only through such an annotator. "
           "Share is delivered tokens over file tokens. None of this shows whether a model would "
           "answer correctly from the delivered text.", ""]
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
                rows.append([name, num(a["n"]), f"{pct(a['recall'])} {ci(a['recall_lo'], a['recall_hi'])}",
                             (f"{pct(s['recall'])} {ci(s['recall_lo'], s['recall_hi'])} (n={s['n']})"
                              if s else "n/a"),
                             pct(a["share_mean"]), pct(a["share_median"]), num(a["tokens_mean"]),
                             pct(a["whole_share"], 0)])
            label = "" if variant == "question" else ", queries with the scenario before the question"
            w = allq.get("whole")
            about = (f"{w['n']:,} test questions over {w['docs']:,} documents; a whole file averages "
                     f"{num(w['tokens_mean'])} tokens." if w else "Test questions.")
            if variant != "question":
                about = "The same questions, with the scenario placed before the question in the query."
            out += [f"### {NAMES_OF[dataset]}{label}", "", about, ""]
            out += table(["Reader", "Questions", "Recall [95% CI]", "Strict recall [95% CI]",
                          "Mean share", "Median share", "Mean tokens", "Read whole"], rows)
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
        out += ["### Paired comparisons with bm25-nodes@4, test split", "",
                "Exact McNemar tests on the questions where exactly one of the two readers hit, with "
                "Holm adjustment across every row. They treat questions as independent, which they are "
                "not within a document, so the p-values are optimistic.", ""]
        rows = [[NAMES_OF[c["dataset"]], c["reader"], num(c["reader_only"]), num(c["baseline_only"]),
                 f"{c['p']:.2g}", f"{c['p_holm']:.2g}"] for c in comps]
        out += table(["Dataset", "Reader", "Only reader hit", "Only bm25-nodes@4 hit", "p", "p (Holm)"], rows)
    return out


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
    "break-even, blind": ("the same from the file size alone, with the miss rate and the mean "
                          "tokens per call of the calibration questions in the file's size decile"),
    "hindsight oracle": "the cheaper of whole and inner, knowing the outcome",
}


def policy_list(pred: dict) -> List[str]:
    policies = pred["policies"]
    number = {k: str(i + 1) for i, k in enumerate(policies)}
    added = [number[k] for k in pred["added"]]
    out = ["## Reading policies", "",
           "Each policy chooses, per question, between reading the whole file and reading with an "
           "inner reader, and pays the actual cost of its choice: the whole read, or the inner read "
           "with the question's actual outcome, where a miss costs one more call that reads the rest "
           "of the file.", ""]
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
           "call that reads the rest of the file.", ""]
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
    for b in pred["blocks"]:
        if b["profile"] == "sonnet-5.5" and all(b[k] == v for k, v in MIDDLE.items()):
            for i, k in enumerate(others):
                d, lo, hi = b["be_minus"][k]
                rows.append([NAMES_OF[b["dataset"]] if i == 0 else "", b["inner"] if i == 0 else "",
                             k, num(d, 1), ci(lo, hi, 1, 1)])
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
            "per row), where the interval lies.", ""]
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
    others = [k for k in policies if k != "hindsight oracle"]
    rows = [[NAMES_OF[r["dataset"]], r["inner"], r["profile"]]
            + [pct(r["excess_max"][policies.index(k)]) for k in others]
            for r in pred["regret"] if r["regimes"] == "a = 150"]
    out += ["### Max excess at every cached profile", "",
            "This table gives each policy's max excess over the nine regimes with a = 150.", ""]
    return out + table(["Dataset", "Inner reader", "Profile"] + others, rows)


def simulate_tables(sim: dict) -> List[str]:
    lc = sim["ledger_check"]
    out = ["## Cost model checks", "",
           f"The ledger and the closed forms were compared on {lc['cases']:,} cases in exact "
           f"arithmetic (every profile, C, T and a below, three file sizes, two partial sizes, both "
           f"modes, hit and miss, and a three-call read): {lc['mismatches']} differed.", "",
           "### Break-even file size", "",
           "F* is the file size in tokens above which a partial read of P = 800 tokens is expected to "
           "cost less than reading the whole file, for a miss rate q, at a = 150. R is the price of "
           "one extra call; the simplified R leaves out holding the tool call itself, and the last "
           "column says how far that changes F* in mode repeat at q = 0.3. In mode remainder with "
           "q = 1 a partial read never wins.", ""]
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
           "reads P tokens at every lookup, each after the first in one extra call. Deferral at lookup j "
           "reads P tokens at lookups 1 to j - 1 and the unread rest at lookup j. The hindsight optimum "
           "is the cheapest of these for the actual K. Costs are on the ledger, net of shared costs. "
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
    out += [f"The online rule reads P tokens per lookup until the extra-call cost it has spent on the "
            f"file reaches the cost of holding the unread remainder for the calls left in the session, "
            f"then reads the remainder once. It always starts partial, so its ratio is at least rp(K). "
            f"Against the hindsight optimum its worst ratio is {w['ratio']:.2f}, at {w['profile']}, "
            f"C = {w['C']:,}, a = {w['a']}, K = {w['K']}, {_at(w)}, where {_optimal(w)} is optimal. "
            f"The ratio exceeds 2 at {on['above_2']:,} of {on['points']:,} combinations of point and K.",
            "",
            f"A deferral is strictly cheaper than both reading whole and partial throughout at "
            f"{fr['deferred_strictly_cheapest']:,} of the {fr['pairs']:,} combinations of point and K.", ""]
    return out


def run(out: Path) -> str:
    parts = ["# ogbench pilot summary", "",
             "No model read or answered anything here. Evidence recall says whether a reader delivered "
             "the text annotators marked as evidence; it is not answer accuracy. Costs are predictions "
             "from list prices recorded 2026-11-03 and a cost model, not metered bills. Token counts "
             "come from a heuristic estimator, and the grep readers are scripted stand-ins for an agent.",
             ""]
    ret_path, pred_path, sim_path = (out / retrieval.SUMMARY, out / predict.SUMMARY,
                                     out / simulate.SUMMARY)
    if ret_path.exists():
        ret = read_json(ret_path)
        parts += exclusions(ret) + recall_tables(ret)
    if pred_path.exists():
        pred = read_json(pred_path)
        parts += (policy_list(pred) + calibration_table(pred) + cost_tables(pred)
                  + break_even_tables(pred) + regret_tables(pred))
    if sim_path.exists():
        sim = read_json(sim_path)
        parts += simulate_tables(sim) + lookup_tables(sim)
    text = "\n".join(parts).rstrip("\n") + "\n"
    (out / REPORT).write_text(text, encoding="utf-8")
    return text
