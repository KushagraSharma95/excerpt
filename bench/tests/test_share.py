"""The share stage: the shared part against a ledger priced by hand, every result of a hand-made summary
worked out by hand, both kinds of input, a run beside a synthetic confirmatory run, its report and its
refusals."""
from __future__ import annotations

import copy
import json
import math
import platform
import shutil
from pathlib import Path
from typing import Callable, List

import pytest

from excerptbench import confirm, costs, session_length, share
from excerptbench.__main__ import main
from excerptbench.files import InputError, clean
from excerptbench.report import NAMES_OF, num, pct
# confirmed and pilot are fixtures: pytest finds them by name in this module.
from test_confirm import NEAR, confirmed, digest, pilot, refusal, table_rows
from test_hygiene import FORBIDDEN

ROUNDED = {"rel": 1e-5, "abs": 1e-12}  # a value of a summary file against one computed from the file's values
SETTING = ("inner", "profile", "C", "T", "a")
AT = ("profile", "C", "T", "a")


def ap(x: object) -> object:
    return pytest.approx(x, **NEAR)


# ---------------------------------------------------------------- 1. the shared part

@pytest.mark.parametrize("profile, c, t, a, calls, read, write, total", [
    # sonnet-5.5 has no tier. The user message (50) and a tool call (out 150); the empty result and the answer
    # (out 200); two later calls of 100 each way. Each call reads the previous prompt from the cache and writes
    # what the previous call put out and what it appends.
    ("sonnet-5.5", 5000, 2, 150,
     [costs.Call(50, 150), costs.Call(0, 200), costs.Call(100, 100), costs.Call(100, 100)],
     [5000, 5050, 5200, 5500], [0 + 50, 150 + 0, 200 + 100, 100 + 100], 4662.5),
    # haiku-5.5 at C = 150,000: every prompt is over its threshold, so every price is times its factor.
    ("haiku-5.5", 150000, 1, 60,
     [costs.Call(50, 60), costs.Call(0, 200), costs.Call(100, 100)],
     [150000, 150050, 150110], [0 + 50, 60 + 0, 200 + 100], 236642.5),
])
def test_the_shared_part_is_the_ledger_total_of_the_session_with_an_empty_read(profile, c, t, a, calls, read,
                                                                                write, total):
    # The prompt grows by what each call writes: the previous call's output and what the call appends.
    assert write == [out + call.append for out, call in zip([0] + [x.out for x in calls], calls)]
    assert read == [c] + [r + w for r, w in zip(read, write)][:-1]
    p = costs.PROFILES[profile]
    if p.tier:
        assert all(r + w > p.tier[0] for r, w in zip(read, write))
    factor = p.tier[1] if p.tier else 1
    by_hand = math.fsum((p.r * r + p.w * w + p.o * call.out) * factor for call, r, w in zip(calls, read, write))
    assert by_hand == ap(total)
    assert share.shared_part({"profile": profile, "C": c, "T": t, "a": a}) == ap(by_hand)


# ---------------------------------------------------------------- a hand-made summary

P = ["whole", "inner", "short", "smart", "oracle"]
BLIND = P[:3]  # the price-blind policies


def block(dataset: str, inner: str, profile: str, c: int, t: int, cost: List[float]) -> dict:
    return {"dataset": dataset, "inner": inner, "profile": profile, "C": c, "T": t, "a": 150, "cost": cost}


# At a = 150 the shared part is 3,637.5 at C = 5,000 and T = 1 (sonnet-5.5 and opus-5.5 have the same price
# ratios), 10,387.5 at C = 50,000 and T = 1, and 40,222.5 at C = 50,000 and T = 10, predict's reference
# setting on sonnet-5.5, as the test above prices them. Every cost is a round multiple of its block's best.
B1 = block("qasper", "bm25-nodes@4", "sonnet-5.5", 5000, 1, [362.5, 725, 435, 543.75, 290])
B2 = block("qasper", "bm25-nodes@4", "sonnet-5.5", 50000, 1, [5535, 4612.5, 6918.75, 6457.5, 4612.5])
B3 = block("qasper", "bm25-nodes@4", "sonnet-5.5", 50000, 10, [9777.5, 19555, 9777.5, 11733, 7822])
B4 = block("qasper", "grep-2call", "sonnet-5.5", 5000, 1, [1362.5, 2725, 1635, 1635, 1090])
B5 = block("qasper", "grep-2call", "sonnet-5.5", 50000, 1, [1612.5, 3225, 1935, 1935, 1290])
B6 = block("qasper", "grep-2call", "opus-5.5", 5000, 1, [2362.5, 4725, 2835, 2835, 1890])
B7 = block("conditionalqa", "bm25-nodes@4", "sonnet-5.5", 5000, 1, [362.5, 3625, 435, 543.75, 290])
BLOCKS = [B1, B2, B3, B4, B5, B6, B7]
# The cost of "smart", the one covered policy, assuming T = 1 and T = 50, in that order, per block.
SMART = [[471.25, 725], [5996.25, 4612.5], [14666.25, 9777.5], [2043.75, 1362.5], [1612.5, 2418.75],
         [2362.5, 3543.75], [362.5, 725]]
# Per inner reader and profile, the workload cost of each price-blind policy, the policy the report names best
# (not the cheapest in the first case), the per-regime pick's cost, and that of "smart" told, assuming 1 and
# assuming 50.
WORKLOAD = [("qasper", "bm25-nodes@4", "sonnet-5.5", [4602, 5752.5, 6903], "inner", 5177.25,
             [6327.75, 7478.25, 8628.75]),
            ("qasper", "grep-2call", "sonnet-5.5", [975, 1950, 1170], "whole", 877.5, [1072.5, 1267.5, 1462.5]),
            ("qasper", "grep-2call", "opus-5.5", [2362.5, 4725, 2835], "whole", 2362.5, [2835, 2362.5, 3543.75]),
            ("conditionalqa", "bm25-nodes@4", "sonnet-5.5", [362.5, 3625, 435], "whole", 362.5,
             [543.75, 362.5, 725])]


def where(b: dict) -> dict:
    return {k: b[k] for k in SETTING}


def report_of(dataset: str) -> dict:
    """A session-length report of the dataset's blocks, with the fields the stage reads."""
    return {"policies": ["smart"], "assumed": [1, 50],
            "costs": [dict(where(b), policy="smart", cost=c) for b, c in zip(BLOCKS, SMART)
                      if b["dataset"] == dataset],
            "workload_fixed": [{"inner": i, "profile": p, "fixed_cost": f, "best_fixed": n, "per_regime_cost": r}
                               for d, i, p, f, n, r, _ in WORKLOAD if d == dataset],
            "workload_variants": [{"inner": i, "profile": p, "policy": "smart", "assumed": t, "cost": x}
                                  for d, i, p, _, _, _, v in WORKLOAD if d == dataset
                                  for t, x in zip(["told", 1, 50], v)]}


def hand_made() -> dict:
    """A session-length summary of the blocks above."""
    return copy.deepcopy({"policies": P, "price_blind": BLIND, "blocks": BLOCKS,
                          "session_length": {d: report_of(d) for d in ("qasper", "conditionalqa")}})


def top(excess: float, b: dict) -> dict:
    """A largest excess with the setting of the block where it occurs."""
    return dict({k: b[k] for k in AT}, excess=ap(excess))


# Result 1 per block: the shared part, the best fixed cost, the read share and each policy's excess on the
# read's cost and on the session's cost, (x - best) / (shared + best), where shared + best is 4,000, 15,000,
# 50,000, 5,000, 12,000, 6,000 and 4,000.
SETTINGS = [(3637.5, 362.5, 0.090625, [0, 1, 0.2, 0.5, -0.2], [0, 0.090625, 0.018125, 0.0453125, -0.018125]),
            (10387.5, 4612.5, 0.3075, [0.2, 0, 0.5, 0.4, 0], [0.0615, 0, 0.15375, 0.123, 0]),
            (40222.5, 9777.5, 0.19555, [0, 1, 0, 0.2, -0.2], [0, 0.19555, 0, 0.03911, -0.03911]),
            (3637.5, 1362.5, 0.2725, [0, 1, 0.2, 0.2, -0.2], [0, 0.2725, 0.0545, 0.0545, -0.0545]),
            (10387.5, 1612.5, 0.134375, [0, 1, 0.2, 0.2, -0.2], [0, 0.134375, 0.026875, 0.026875, -0.026875]),
            (3637.5, 2362.5, 0.39375, [0, 1, 0.2, 0.2, -0.2], [0, 0.39375, 0.07875, 0.07875, -0.07875]),
            (3637.5, 362.5, 0.090625, [0, 9, 0.2, 0.5, -0.2], [0, 0.815625, 0.018125, 0.0453125, -0.018125])]
# Result 3: per inner reader and policy, the largest excess on the read's cost and on the session's cost.
LARGEST = [("qasper", "bm25-nodes@4", [("whole", (0.2, B2), (0.0615, B2)),
                                       ("inner", (1, B1), (0.19555, B3)),  # a tie at 1 with B3 goes to B1
                                       ("short", (0.5, B2), (0.15375, B2)),
                                       ("smart", (0.5, B1), (0.123, B2)),
                                       ("oracle", (0, B2), (0, B2))]),
           ("qasper", "grep-2call", [("whole", (0, B4), (0, B4)),
                                     ("inner", (1, B4), (0.39375, B6)),
                                     ("short", (0.2, B4), (0.07875, B6)),
                                     ("smart", (0.2, B4), (0.07875, B6)),
                                     ("oracle", (-0.2, B4), (-0.026875, B5))]),
           ("conditionalqa", "bm25-nodes@4", [("whole", (0, B7), (0, B7)),
                                              ("inner", (9, B7), (0.815625, B7)),
                                              ("short", (0.2, B7), (0.018125, B7)),
                                              ("smart", (0.5, B7), (0.0453125, B7)),
                                              ("oracle", (-0.2, B7), (-0.018125, B7))])]
# Result 5: per inner reader, "smart" told and assuming 1 and 50, then the price-blind policies of result 3.
SESSION = [("qasper", "bm25-nodes@4", [("smart", "told", (0.5, B1), (0.123, B2)),
                                       ("smart", 1, (0.5, B3), (0.097775, B3)),
                                       ("smart", 50, (1, B1), (0.090625, B1))]),
           ("qasper", "grep-2call", [("smart", "told", (0.2, B4), (0.07875, B6)),
                                     ("smart", 1, (0.5, B4), (0.13625, B4)),
                                     ("smart", 50, (0.5, B5), (0.196875, B6))]),  # B5 and B6 tie at 0.5
           ("conditionalqa", "bm25-nodes@4", [("smart", "told", (0.5, B7), (0.0453125, B7)),
                                              ("smart", 1, (0, B7), (0, B7)),
                                              ("smart", 50, (1, B7), (0.090625, B7))])]
# Result 6: per inner reader and profile, the shared part (the sum over its settings), the best single fixed
# policy, its cost and the read share; then each item's cost and its excess on each yardstick.
MIXED = [("qasper", "bm25-nodes@4", "sonnet-5.5", 54247.5, "inner", 5752.5, 0.095875,
          [("whole", None, 4602, -0.2, -0.019175), ("inner", None, 5752.5, 0, 0),
           ("short", None, 6903, 0.2, 0.019175),
           (share.PICK, None, 5177.25, -0.1, -0.0095875), ("smart", "told", 6327.75, 0.1, 0.0095875),
           ("smart", 1, 7478.25, 0.3, 0.0287625), ("smart", 50, 8628.75, 0.5, 0.0479375)]),
         ("qasper", "grep-2call", "sonnet-5.5", 14025, "whole", 975, 0.065,
          [("whole", None, 975, 0, 0), ("inner", None, 1950, 1, 0.065), ("short", None, 1170, 0.2, 0.013),
           (share.PICK, None, 877.5, -0.1, -0.0065), ("smart", "told", 1072.5, 0.1, 0.0065),
           ("smart", 1, 1267.5, 0.3, 0.0195), ("smart", 50, 1462.5, 0.5, 0.0325)]),
         ("qasper", "grep-2call", "opus-5.5", 3637.5, "whole", 2362.5, 0.39375,
          [("whole", None, 2362.5, 0, 0), ("inner", None, 4725, 1, 0.39375), ("short", None, 2835, 0.2, 0.07875),
           (share.PICK, None, 2362.5, 0, 0), ("smart", "told", 2835, 0.2, 0.07875),
           ("smart", 1, 2362.5, 0, 0), ("smart", 50, 3543.75, 0.5, 0.196875)]),
         ("conditionalqa", "bm25-nodes@4", "sonnet-5.5", 3637.5, "whole", 362.5, 0.090625,
          [("whole", None, 362.5, 0, 0), ("inner", None, 3625, 9, 0.815625), ("short", None, 435, 0.2, 0.018125),
           (share.PICK, None, 362.5, 0, 0), ("smart", "told", 543.75, 0.5, 0.0453125),
           ("smart", 1, 362.5, 0, 0), ("smart", 50, 725, 1, 0.090625)])]


# ---------------------------------------------------------------- 2. results 1 to 4

def test_each_setting_has_its_shared_part_best_fixed_cost_read_share_and_both_excesses():
    got = share.results(hand_made(), session_length.SUMMARY)
    assert got["policies"] == P and got["price_blind"] == BLIND
    assert got["settings"] == [
        dict(where(b), dataset=b["dataset"], shared=ap(shared), best_fixed_cost=ap(best), read_share=ap(ratio),
             on_read=ap(on_read), on_session=ap(on_session))
        for b, (shared, best, ratio, on_read, on_session) in zip(BLOCKS, SETTINGS)]
    for r in got["settings"]:  # the excess on the session's cost is the excess on the read's cost times the share
        assert r["on_session"] == ap([x * r["read_share"] for x in r["on_read"]])


def test_the_read_share_over_the_settings_and_per_context_size():
    got = share.results(hand_made(), session_length.SUMMARY)
    # QASPER's six shares sorted: 0.090625, 0.134375, 0.19555, 0.2725, 0.3075 and 0.39375. The median of an even
    # count is the mean of the two middle values; three settings at each C give an odd count.
    assert got["read_share"] == [
        dict(where(B6), dataset="qasper", settings=6, min=ap(0.090625), median=ap((0.19555 + 0.2725) / 2),
             max=ap(0.39375)),
        dict(where(B7), dataset="conditionalqa", settings=1, min=ap(0.090625), median=ap(0.090625),
             max=ap(0.090625))]
    assert got["read_share_by_C"] == [
        {"dataset": "qasper", "C": 5000, "settings": 3, "min": ap(0.090625), "median": ap(0.2725),
         "max": ap(0.39375)},
        {"dataset": "qasper", "C": 50000, "settings": 3, "min": ap(0.134375), "median": ap(0.19555),
         "max": ap(0.3075)},
        {"dataset": "conditionalqa", "C": 5000, "settings": 1, "min": ap(0.090625), "median": ap(0.090625),
         "max": ap(0.090625)}]


def test_the_largest_excess_of_each_policy_on_each_yardstick_has_its_own_setting():
    got = share.results(hand_made(), session_length.SUMMARY)
    assert got["largest_excess"] == [
        {"dataset": d, "inner": inner, "policy": policy, "on_read": top(*on_read), "on_session": top(*on_session)}
        for d, inner, rows in LARGEST for policy, on_read, on_session in rows]


def test_the_reference_setting_is_given_where_the_blocks_hold_it():
    got = share.results(hand_made(), session_length.SUMMARY)
    shared, best, ratio, on_read, on_session = SETTINGS[2]
    # B3 is the one block at predict.REFERENCE; "whole" and "short" both cost the best there, and whole comes first.
    assert got["reference"] == [
        dict(where(B3), dataset="qasper", shared=ap(shared), best_fixed_cost=ap(best), best_fixed="whole",
             read_share=ap(ratio), cost=B3["cost"], on_read=ap(on_read), on_session=ap(on_session))]
    s = hand_made()
    s["blocks"][2]["cost"] = [11733, 9777.5, 9777.5, 11733, 7822]
    assert share.results(s, session_length.SUMMARY)["reference"][0]["best_fixed"] == "inner"
    s["blocks"][2]["T"] = s["session_length"]["qasper"]["costs"][2]["T"] = 50
    assert share.results(s, session_length.SUMMARY)["reference"] == []


# ---------------------------------------------------------------- 3. results 5 and 6

def test_each_variant_takes_its_costs_from_the_report_in_assumed_order_and_told_from_the_block():
    got = share.results(hand_made(), session_length.SUMMARY)
    want = []
    for d, inner, variants in SESSION:
        want += [{"dataset": d, "inner": inner, "policy": policy, "assumed": t, "on_read": top(*on_read),
                  "on_session": top(*on_session)} for policy, t, on_read, on_session in variants]
        fixed = next(rows for dd, i, rows in LARGEST if (dd, i) == (d, inner))
        want += [{"dataset": d, "inner": inner, "policy": policy, "assumed": None, "on_read": top(*on_read),
                  "on_session": top(*on_session)} for policy, on_read, on_session in fixed if policy in BLIND]
    assert got["session_length"] == want


def test_the_mixed_workload_sums_the_shared_parts_of_its_settings_and_takes_the_named_best_policy():
    got = share.results(hand_made(), session_length.SUMMARY)
    assert got["workload"] == [
        {"dataset": d, "inner": inner, "profile": profile, "shared": ap(shared), "best_fixed": name,
         "best_fixed_cost": ap(best), "read_share": ap(ratio), "policy": policy, "assumed": t, "cost": ap(cost),
         "on_read": ap(on_read), "on_session": ap(on_session)}
        for d, inner, profile, shared, name, best, ratio, items in MIXED
        for policy, t, cost, on_read, on_session in items]


# ---------------------------------------------------------------- 4. both kinds of input

def test_both_kinds_of_input_give_the_same_records(tmp_path):
    s = hand_made()
    qasper = [b for b in s["blocks"] if b["dataset"] == "qasper"]
    common = {"policies": P, "price_blind": BLIND, "blocks": qasper}
    # A replay: a confirmatory summary on the pilot's evaluation split, with the replay's record.
    inputs = {confirm.SUMMARY: dict(common, session_length=s["session_length"]["qasper"], bars_sha256="0" * 64,
                                    bars={"dataset": "qasper", "test_split": "dev"},
                                    replay={"blocks": len(qasper), "equal": True}),
              session_length.SUMMARY: dict(common, session_length={"qasper": s["session_length"]["qasper"]})}
    got = {}
    for name, content in inputs.items():
        out = tmp_path / name.split(".")[0]
        out.mkdir()
        (out / name).write_text(json.dumps(content), encoding="utf-8")
        assert main(["share", "--out", str(out)]) == 0
        got[name] = json.loads((out / share.SUMMARY).read_text(encoding="utf-8"))
        assert got[name].pop("source") == dict({"file": name, "sha256": digest(out / name)}, **(
            {"bars_sha256": "0" * 64, "test_split": "dev", "replay": True} if name == confirm.SUMMARY else {}))
    assert got[confirm.SUMMARY] == got[session_length.SUMMARY]
    full = clean(share.results(s, session_length.SUMMARY))  # rounded as the summary file holds it
    assert got[confirm.SUMMARY]["workload"] == [r for r in full["workload"] if r["dataset"] == "qasper"]
    report = (tmp_path / "confirm_summary" / share.REPORT).read_text(encoding="utf-8")
    assert "That file holds a replay of the confirmatory stage" in report and "preregistered" not in report
    # A confirmatory summary holds the report of its bars file's dataset alone.
    with pytest.raises(InputError, match=r"^bars\.dataset: is 'qasper', but a block is of 'conditionalqa'$"):
        share.results(dict(inputs[confirm.SUMMARY], blocks=s["blocks"]), confirm.SUMMARY)


# ---------------------------------------------------------------- 5. beside a confirmatory run

def test_a_run_beside_a_confirmatory_run_adds_two_files_and_agrees_with_the_rounded_blocks(confirmed, tmp_path):
    out = tmp_path / "run"
    shutil.copytree(confirmed[0], out)
    run_files = {name: (out / name).read_bytes() for name in (confirm.ROWS, confirm.SUMMARY, confirm.REPORT)}
    assert main(["share", "--out", str(out)]) == 0
    assert sorted(p.name for p in out.iterdir()) == sorted(
        [*run_files, share.SUMMARY, share.REPORT, "manifest.json"])
    assert {name: (out / name).read_bytes() for name in run_files} == run_files
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert set(manifest["stages"]) == {"confirm", "share"} and manifest["stages"]["share"]["args"] == {}
    assert manifest["outputs"] == {p.name: digest(p) for p in out.iterdir() if p.name != "manifest.json"}
    outputs = {name: (out / name).read_bytes() for name in (share.SUMMARY, share.REPORT)}
    assert main(["share", "--out", str(out)]) == 0
    assert {name: (out / name).read_bytes() for name in outputs} == outputs

    s = json.loads(run_files[confirm.SUMMARY])
    got = json.loads(outputs[share.SUMMARY])
    assert got["source"] == {"file": confirm.SUMMARY, "sha256": digest(out / confirm.SUMMARY),
                             "bars_sha256": s["bars_sha256"], "test_split": "test", "replay": False}
    # Recomputed here from the blocks as the file prints them: each price-blind policy's excess on the read's
    # cost, and each covered policy's, which is its told variant's.
    blind = [s["policies"].index(k) for k in s["price_blind"]]
    told = [s["policies"].index(k) for k in s["session_length"]["policies"]]
    excess, by_inner = [], {}
    for b in s["blocks"]:
        best = min(b["cost"][i] for i in blind)
        excess.append([x / best - 1 for x in b["cost"]])
        by_inner.setdefault(b["inner"], []).append(excess[-1])
    assert [where(r) for r in got["settings"]] == [where(b) for b in s["blocks"]]
    for r, e in zip(got["settings"], excess):
        assert [r["on_read"][i] for i in blind + told] == pytest.approx([e[i] for i in blind + told], **ROUNDED)
    for r in got["reference"]:
        e = excess[[where(b) for b in s["blocks"]].index(where(r))]
        assert [r["on_read"][i] for i in blind + told] == pytest.approx([e[i] for i in blind + told], **ROUNDED)
    checked = [(r, r["policy"]) for r in got["largest_excess"] if r["policy"] in s["price_blind"]]
    checked += [(r, r["policy"]) for r in got["session_length"] if r["assumed"] in (None, confirm.TOLD)]
    assert len(checked) == len(by_inner) * (2 * len(blind) + len(told))
    for r, policy in checked:
        j = s["policies"].index(policy)
        column = [e[j] for e in by_inner[r["inner"]]]
        assert r["on_read"]["excess"] == pytest.approx(max(column), **ROUNDED)


# ---------------------------------------------------------------- 6. the report

def rows(report: str, section: str, dataset: str, which: int = 0) -> List[List[str]]:
    """The body rows of a table of `dataset` in a section of share.md."""
    return table_rows(report.split(f"## {section}\n", 1)[1], f"### {NAMES_OF[dataset]}", which)


def assert_the_tables_print_the_summary(out: Path) -> str:
    """Check every table of share.md in `out` against share_summary.json there; return the report."""
    s = json.loads((out / share.SUMMARY).read_text(encoding="utf-8"))
    report = (out / share.REPORT).read_text(encoding="utf-8")

    def at(r: dict, inner: str) -> str:
        return f"{inner}, {r['profile']}, C = {num(r['C'])}, T = {r['T']}, a = {r['a']}"

    def label(t: object) -> str:
        return "none" if t is None else "told" if t == "told" else f"assumes {t}"

    def largest(r: dict) -> List[str]:
        return [pct(r["on_read"]["excess"]), at(r["on_read"], r["inner"]),
                pct(r["on_session"]["excess"]), at(r["on_session"], r["inner"])]

    for d in dict.fromkeys(r["dataset"] for r in s["settings"]):
        def of(key: str) -> List[dict]:
            return [r for r in s[key] if r["dataset"] == d]

        whole = of("read_share")[0]
        assert rows(report, "Read share", d) == [
            [name, num(r["settings"]), pct(r["min"]), pct(r["median"]), pct(r["max"])]
            for name, r in [("all", whole)] + [(f"C = {num(r['C'])}", r) for r in of("read_share_by_C")]]
        assert f"The largest read share is at {at(whole, whole['inner'])}." in report
        assert rows(report, "Largest excess per policy", d) == [
            [r["inner"], r["policy"]] + largest(r) for r in of("largest_excess")]
        if of("reference"):
            assert rows(report, "Reference setting", d) == [
                [at(r, r["inner"]), num(r["shared"]), num(r["best_fixed_cost"]), r["best_fixed"],
                 pct(r["read_share"])] for r in of("reference")]
            assert rows(report, "Reference setting", d, 1) == [
                [r["inner"], policy, num(r["cost"][i]), pct(r["on_read"][i]), pct(r["on_session"][i])]
                for r in of("reference") for i, policy in enumerate(s["policies"])]
        else:
            section = report.split("## Reference setting\n", 1)[1]
            assert f"### {NAMES_OF[d]}\n\nNo setting of this dataset is the reference setting.\n" in section
        assert rows(report, "Session length unknown on both yardsticks", d) == [
            [r["inner"], r["policy"], label(r["assumed"])] + largest(r) for r in of("session_length")]
        first: dict = {}
        for r in of("workload"):
            first.setdefault((r["inner"], r["profile"]), r)
        assert rows(report, "Mixed workload on both yardsticks", d) == [
            [r["inner"], r["profile"], num(r["shared"]), r["best_fixed"], num(r["best_fixed_cost"]),
             pct(r["read_share"], 2)] for r in first.values()]
        assert rows(report, "Mixed workload on both yardsticks", d, 1) == [
            [r["inner"], r["profile"], r["policy"], label(r["assumed"]), pct(r["on_read"], 2),
             pct(r["on_session"], 2)] for r in of("workload")]
    # Both yardsticks side by side in every table that shows an excess.
    datasets, references = {r["dataset"] for r in s["settings"]}, {r["dataset"] for r in s["reference"]}
    assert report.count("| Excess on the read's cost | Worst setting on the read's cost | Excess on the session's "
                        "cost | Worst setting on the session's cost |") == 2 * len(datasets)
    assert report.count("| Excess on the read's cost | Excess on the session's cost |") == (
        len(datasets) + len(references))
    assert share.render(s) == report  # rendered from the summary file alone
    assert "PASS" not in report and "FAIL" not in report
    assert chr(0x2013) not in report and chr(0x2014) not in report
    assert not any(p.search(report) for p in FORBIDDEN)
    return report


def test_the_report_prints_the_values_of_the_summary_and_names_its_source(confirmed, tmp_path):
    out = tmp_path / "run"
    shutil.copytree(confirmed[0], out)
    assert main(["share", "--out", str(out)]) == 0
    report = assert_the_tables_print_the_summary(out)
    bars_sha = json.loads((out / confirm.SUMMARY).read_text(encoding="utf-8"))["bars_sha256"]
    assert f"This report reads {confirm.SUMMARY} alone (SHA-256 {digest(out / confirm.SUMMARY)})." in report
    assert (f"That file holds the preregistered confirmatory run, with the bars file of SHA-256 {bars_sha}, on its "
            "test split, test.") in report
    for words in ("not metered bills", "neither is a share of a bill, and a session has many reads",
                  "can differ in the last printed digit", "Nothing here has a bar."):
        assert words in report

    # The kind of result follows the source.
    s = json.loads((out / share.SUMMARY).read_text(encoding="utf-8"))
    replay = share.render(dict(s, source=dict(s["source"], replay=True, test_split="dev")))
    assert "a replay of the confirmatory stage" in replay and "on the dev split" in replay
    assert "has been seen. It is not a confirmatory result." in replay and "preregistered" not in replay
    seen = share.render(dict(s, source={"file": session_length.SUMMARY, "sha256": "ab" * 32}))
    assert f"This report reads {session_length.SUMMARY} alone (SHA-256 {'ab' * 32})." in seen
    assert "have been seen" in seen and "exploratory" in seen and "preregistered" not in seen


def test_the_report_of_two_datasets_prints_the_values_of_the_summary(tmp_path):
    (tmp_path / session_length.SUMMARY).write_text(json.dumps(hand_made()), encoding="utf-8")
    assert main(["share", "--out", str(tmp_path)]) == 0
    report = assert_the_tables_print_the_summary(tmp_path)
    assert "The largest read share is at grep-2call, opus-5.5, C = 5,000, T = 1, a = 150." in report
    assert ("| bm25-nodes@4 | smart | assumes 50 | 100.0% | bm25-nodes@4, sonnet-5.5, C = 5,000, T = 1, a = 150 "
            "| 9.1% |") in report
    assert "| grep-2call | opus-5.5 | 3,638 | whole | 2,362 | 39.38% |" in report


# ---------------------------------------------------------------- 7. refusals

def no_outputs(out: Path) -> bool:
    return not (out / share.SUMMARY).exists() and not (out / share.REPORT).exists()


def test_a_directory_without_exactly_one_summary_is_refused(confirmed, tmp_path, capsys):
    out = tmp_path / "out"
    out.mkdir()
    needs = f"{out}: needs exactly one of {session_length.SUMMARY} and {confirm.SUMMARY}, and it holds"
    assert refusal(capsys, ["share", "--out", str(out)]) == f"excerptbench: error: {needs} neither"
    shutil.copy(confirmed[0] / confirm.SUMMARY, out)
    (out / session_length.SUMMARY).write_text(json.dumps(hand_made()), encoding="utf-8")
    assert refusal(capsys, ["share", "--out", str(out)]) == f"excerptbench: error: {needs} both"
    assert no_outputs(out)


@pytest.mark.parametrize("field, edit, problem", [
    ("blocks.0.profile", lambda s: s["blocks"][0].pop("profile"), "missing"),
    ("blocks.1.C", lambda s: s["blocks"][1].update(C="50000"), "expected an integer a float can hold"),
    ("blocks.6.cost", lambda s: s["blocks"][6]["cost"].pop(),
     "expected a list of 5 items, each a finite number a float can hold"),
    ("price_blind", lambda s: s.update(price_blind=["whole", "cheapest"]),
     "expected a non-empty list of policies that policies lists"),
    ("session_length.conditionalqa", lambda s: s["session_length"].pop("conditionalqa"), "missing"),
    ("session_length.qasper.costs.0.cost", lambda s: s["session_length"]["qasper"]["costs"][0]["cost"].pop(),
     "expected a list of 2 items, each a finite number a float can hold"),
    ("session_length.qasper.costs", lambda s: s["session_length"]["qasper"]["costs"].pop(0),
     "no record of smart at bm25-nodes@4, sonnet-5.5, C = 5,000, T = 1, a = 150"),
    ("session_length.qasper.workload_fixed.0.per_regime_cost",
     lambda s: s["session_length"]["qasper"]["workload_fixed"][0].pop("per_regime_cost"), "missing"),
    ("session_length.qasper.workload_fixed.1.best_fixed",
     lambda s: s["session_length"]["qasper"]["workload_fixed"][1].update(best_fixed="smart"),
     "not a price-blind policy: 'smart'"),
    ("session_length.qasper.workload_variants", lambda s: s["session_length"]["qasper"]["workload_variants"].pop(),
     "no record of smart, assumes 50, at grep-2call, opus-5.5"),
])
def test_a_field_that_is_missing_or_wrong_is_refused_naming_the_file_and_the_field(tmp_path, capsys, field, edit,
                                                                                   problem):
    s = hand_made()
    edit(s)
    path = tmp_path / session_length.SUMMARY
    path.write_text(json.dumps(s), encoding="utf-8")
    assert refusal(capsys, ["share", "--out", str(tmp_path)]) == f"excerptbench: error: {path}: {field}: {problem}"
    assert no_outputs(tmp_path)


@pytest.mark.parametrize("text, problem", [("{", "not valid JSON"), ("[]", "expected a JSON object")])
def test_a_summary_that_is_not_a_json_object_is_refused(tmp_path, capsys, text, problem):
    path = tmp_path / confirm.SUMMARY
    path.write_text(text, encoding="utf-8")
    assert refusal(capsys, ["share", "--out", str(tmp_path)]).startswith(f"excerptbench: error: {path}: {problem}")
    assert no_outputs(tmp_path)


@pytest.mark.parametrize("extra", [["--seed", "0"], ["--limit", "5"]])
def test_seed_and_limit_are_refused(tmp_path, capsys, extra):
    (tmp_path / session_length.SUMMARY).write_text(json.dumps(hand_made()), encoding="utf-8")
    assert refusal(capsys, ["share", "--out", str(tmp_path)] + extra) == (
        "excerptbench: error: share refuses --limit and --seed: nothing in it is random or partial")
    assert no_outputs(tmp_path)


# ---------------------------------------------------------------- 8. tiers, ties, the reference profile, unknown names

def test_a_session_that_crosses_the_haiku_threshold_is_priced_call_by_call():
    # The prompt crosses haiku-5.5's threshold within the session: only the calls whose prompt is above it are
    # multiplied, and the second call's prompt is exactly at the threshold, which is not above it.
    p = costs.PROFILES["haiku-5.5"]
    limit, factor = p.tier
    c, t, a = limit - 200, 2, 150
    prompt, previous, total, above = c, 0, 0.0, []
    # (appended, output) per call: the user message and a tool call, the empty result and the answer, two later
    # calls. Each call reads the previous prompt and writes the previous output and what it appends.
    for append, out in [(50, a), (0, 200), (100, 100), (100, 100)]:
        read, write = prompt, previous + append
        prompt = read + write
        above.append(prompt > limit)
        total += (p.r * read + p.w * write + p.o * out) * (factor if prompt > limit else 1)
        previous = out
    assert above == [False, False, True, True]
    assert share.shared_part({"profile": "haiku-5.5", "C": c, "T": t, "a": a}) == ap(total)


def test_a_tie_for_the_largest_read_share_goes_to_the_first_setting():
    s = hand_made()
    # B4 given B6's costs has B6's read share, 0.39375 (both shared parts are 3,637.5), and comes first.
    s["blocks"][3]["cost"] = list(B6["cost"])
    got = share.results(s, session_length.SUMMARY)["read_share"][0]
    assert got["max"] == ap(0.39375)
    assert {k: got[k] for k in SETTING} == where(B4)


def test_the_reference_setting_is_at_the_reference_profile_alone():
    s = hand_made()
    # A block of B3's inner reader in the reference regime on haiku-5.5, ahead of B3, with the records the stage
    # needs for it.
    other = dict(B3, profile="haiku-5.5", cost=[2 * x for x in B3["cost"]])
    s["blocks"].insert(2, other)
    qasper = s["session_length"]["qasper"]
    qasper["costs"].insert(2, dict(where(other), policy="smart", cost=[1.0, 2.0]))
    qasper["workload_fixed"].append({"inner": other["inner"], "profile": "haiku-5.5", "fixed_cost": [1, 2, 3],
                                     "best_fixed": "whole", "per_regime_cost": 1})
    qasper["workload_variants"] += [{"inner": other["inner"], "profile": "haiku-5.5", "policy": "smart",
                                     "assumed": t, "cost": 1} for t in ("told", 1, 50)]
    shared, best, ratio, on_read, on_session = SETTINGS[2]
    assert share.results(s, session_length.SUMMARY)["reference"] == [
        dict(where(B3), dataset="qasper", shared=ap(shared), best_fixed_cost=ap(best), best_fixed="whole",
             read_share=ap(ratio), cost=B3["cost"], on_read=ap(on_read), on_session=ap(on_session))]


@pytest.mark.parametrize("field, edit, problem", [
    ("blocks.6.dataset", lambda s: s["blocks"][6].update(dataset="quality"), "unknown dataset 'quality'"),
    ("blocks.0.profile", lambda s: s["blocks"][0].update(profile="haiku-9"), "unknown profile 'haiku-9'"),
    ("blocks.1.T", lambda s: s["blocks"][1].update(T=True), "expected an integer a float can hold"),
    ("blocks.2.cost", lambda s: s["blocks"][2]["cost"].__setitem__(0, True),
     "expected a list of 5 items, each a finite number a float can hold"),
    ("session_length.qasper.assumed", lambda s: s["session_length"]["qasper"].update(assumed=[True, 50]),
     "expected a list of items, each an integer a float can hold"),
    ("session_length.qasper.workload_fixed.0.fixed_cost",
     lambda s: s["session_length"]["qasper"]["workload_fixed"][0]["fixed_cost"].__setitem__(1, False),
     "expected a list of 3 items, each a finite number a float can hold"),
    ("session_length.qasper.workload_fixed.0.per_regime_cost",
     lambda s: s["session_length"]["qasper"]["workload_fixed"][0].update(per_regime_cost=True),
     "expected a finite number a float can hold"),
])
def test_an_unknown_name_or_a_boolean_for_a_number_is_refused(tmp_path, capsys, field, edit, problem):
    s = hand_made()
    edit(s)
    path = tmp_path / session_length.SUMMARY
    path.write_text(json.dumps(s), encoding="utf-8")
    assert refusal(capsys, ["share", "--out", str(tmp_path)]) == f"excerptbench: error: {path}: {field}: {problem}"
    assert no_outputs(tmp_path)


# ---------------------------------------------------------------- 9. numbers, repeated settings, headers, versions

def refused(tmp_path: Path, capsys, s: dict) -> str:
    """The one-line error of share on the session-length summary s, after the file's path; no output written."""
    path = tmp_path / session_length.SUMMARY
    path.write_text(json.dumps(s), encoding="utf-8")
    err = refusal(capsys, ["share", "--out", str(tmp_path)])
    assert no_outputs(tmp_path)
    assert err.startswith(f"excerptbench: error: {path}: "), err
    return err[len(f"excerptbench: error: {path}: "):]


def put(*keys: object) -> Callable[[dict, object], None]:
    """An edit that sets the value at the path `keys` of a summary."""
    def edit(s: dict, value: object) -> None:
        for k in keys[:-1]:
            s = s[k]
        s[keys[-1]] = value
    return edit


ITEMS = "expected a list of {} items, each a finite number a float can hold"
NOT_FINITE = {"nan": float("nan"), "inf": float("inf"), "-inf": -float("inf"), "10**400": 10 ** 400,
              "-10**400": -10 ** 400}
TOO_LARGE = {"10**400": 10 ** 400, "-10**400": -10 ** 400}


@pytest.mark.parametrize("value", list(NOT_FINITE.values()), ids=list(NOT_FINITE))
@pytest.mark.parametrize("field, edit, problem", [
    ("blocks.0.cost", put("blocks", 0, "cost", 1), ITEMS.format(5)),
    ("session_length.qasper.costs.0.cost", put("session_length", "qasper", "costs", 0, "cost", 0), ITEMS.format(2)),
    ("session_length.qasper.workload_fixed.0.fixed_cost",
     put("session_length", "qasper", "workload_fixed", 0, "fixed_cost", 2), ITEMS.format(3)),
    ("session_length.qasper.workload_fixed.0.per_regime_cost",
     put("session_length", "qasper", "workload_fixed", 0, "per_regime_cost"),
     "expected a finite number a float can hold"),
    ("session_length.qasper.workload_variants.0.cost", put("session_length", "qasper", "workload_variants", 0, "cost"),
     "expected a finite number a float can hold"),
])
def test_a_number_that_is_not_finite_or_too_large_for_a_float_is_refused(tmp_path, capsys, field, edit, problem,
                                                                         value):
    s = hand_made()
    edit(s, value)
    assert refused(tmp_path, capsys, s) == f"{field}: {problem}"


@pytest.mark.parametrize("field, edit", [
    ("blocks.0.C", put("blocks", 0, "C")), ("blocks.3.T", put("blocks", 3, "T")),
    ("blocks.6.a", put("blocks", 6, "a"))])
@pytest.mark.parametrize("value", list(TOO_LARGE.values()), ids=list(TOO_LARGE))
def test_an_integer_too_large_for_a_float_is_refused(tmp_path, capsys, field, edit, value):
    s = hand_made()
    edit(s, value)
    assert refused(tmp_path, capsys, s) == f"{field}: expected an integer a float can hold"


def test_an_assumed_value_too_large_for_a_float_is_refused(tmp_path, capsys):
    s = hand_made()
    s["session_length"]["qasper"]["assumed"] = [1, 10 ** 400]
    assert refused(tmp_path, capsys, s) == (
        "session_length.qasper.assumed: expected a list of items, each an integer a float can hold")


@pytest.mark.parametrize("field, edit, problem", [
    ("blocks.0.cost", lambda s: s["blocks"][0].update(cost=[0, 725, 435, 543.75, 290]),
     "the best fixed cost, the smallest cost of a price-blind policy, is not above 0"),
    # Minus the block's shared part, 3,637.5: the session's cost on the session's yardstick would be 0.
    ("blocks.0.cost", lambda s: s["blocks"][0].update(cost=[-3637.5, 725, 435, 543.75, 290]),
     "the best fixed cost, the smallest cost of a price-blind policy, is not above 0"),
    ("blocks.0.cost", lambda s: s["blocks"][0].update(cost=[-362.5, 725, 435, 543.75, 290]),
     "the best fixed cost, the smallest cost of a price-blind policy, is not above 0"),
    # The smallest of the price-blind policies' costs, here the third's.
    ("blocks.4.cost", lambda s: s["blocks"][4].update(cost=[1612.5, 3225, 0, 1935, 1290]),
     "the best fixed cost, the smallest cost of a price-blind policy, is not above 0"),
    ("session_length.qasper.workload_fixed.0.fixed_cost",
     lambda s: s["session_length"]["qasper"]["workload_fixed"][0].update(fixed_cost=[0, 0, 0]),
     "the cost of the best single fixed policy, inner, is not above 0"),
    ("session_length.qasper.workload_fixed.0.fixed_cost",
     lambda s: s["session_length"]["qasper"]["workload_fixed"][0].update(fixed_cost=[-10, -10, -10]),
     "the cost of the best single fixed policy, inner, is not above 0"),
    # The named policy's cost counts, not the smallest.
    ("session_length.qasper.workload_fixed.1.fixed_cost",
     lambda s: s["session_length"]["qasper"]["workload_fixed"][1].update(fixed_cost=[0, 1950, 1170]),
     "the cost of the best single fixed policy, whole, is not above 0"),
])
def test_a_best_fixed_cost_that_is_not_above_zero_is_refused(tmp_path, capsys, field, edit, problem):
    s = hand_made()
    edit(s)
    assert refused(tmp_path, capsys, s) == f"{field}: {problem}"


def test_a_negative_cost_beside_a_best_fixed_cost_above_zero_is_kept():
    s = hand_made()
    s["blocks"][0]["cost"][4] = -290.0  # the oracle, not price-blind
    assert share.results(s, session_length.SUMMARY)["settings"][0]["on_read"][4] == ap(-1.8)


def test_a_second_block_of_a_setting_is_refused(tmp_path, capsys):
    s = hand_made()
    s["blocks"].insert(1, dict(s["blocks"][0]))
    assert refused(tmp_path, capsys, s) == (
        "blocks.1: repeats the setting of blocks.0, qasper at bm25-nodes@4, sonnet-5.5, C = 5,000, T = 1, a = 150")
    s = hand_made()
    s["blocks"].append(dict(s["blocks"][3], cost=[1, 2, 3, 4, 5]))  # the costs do not matter, the setting does
    assert refused(tmp_path, capsys, s) == (
        "blocks.7: repeats the setting of blocks.3, qasper at grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 150")
    # The same setting in another dataset is another setting: B7 is B1's in ConditionalQA.
    assert where(B1) == where(B7) and share.results(hand_made(), session_length.SUMMARY)["settings"]


def test_an_empty_list_of_blocks_is_refused(tmp_path, capsys):
    assert refused(tmp_path, capsys, dict(hand_made(), blocks=[])) == "blocks: expected at least one block"


def headers(report: str) -> List[List[str]]:
    """The header cells of every table of a report: the row above each separator row."""
    lines = report.splitlines()
    return [[c.strip() for c in lines[i - 1][2:-2].split(" | ")] for i, line in enumerate(lines)
            if line.startswith("| --- ")]


def test_no_table_repeats_a_header_and_no_section_takes_a_name_of_the_other_reports(confirmed, tmp_path):
    outs = [tmp_path / "confirm", tmp_path / "session_length"]
    shutil.copytree(confirmed[0], outs[0])
    outs[1].mkdir()
    (outs[1] / session_length.SUMMARY).write_text(json.dumps(hand_made()), encoding="utf-8")
    for out in outs:
        assert main(["share", "--out", str(out)]) == 0
        report = (out / share.REPORT).read_text(encoding="utf-8")
        s = json.loads((out / share.SUMMARY).read_text(encoding="utf-8"))
        datasets, references = {r["dataset"] for r in s["settings"]}, {r["dataset"] for r in s["reference"]}
        tables = headers(report)
        # Read share and largest excess per dataset; the two tables of each reference setting; session length;
        # the two tables of each mixed workload.
        assert len(tables) == 5 * len(datasets) + 2 * len(references)
        for head in tables:
            assert len(set(head)) == len(head), head
            # A column that holds an excess says so.
            assert not any(cell.startswith("on the ") for cell in head), head
        assert [line for line in report.splitlines() if line.startswith("## ")] == [
            "## Read share", "## Largest excess per policy", "## Reference setting",
            "## Session length unknown on both yardsticks", "## Mixed workload on both yardsticks"]


VERSIONS = ("python", "platform", "excerptbench", "excerpt")


def test_each_stage_entry_of_the_manifest_keeps_the_versions_of_its_own_run(confirmed, tmp_path, monkeypatch):
    out = tmp_path / "run"
    shutil.copytree(confirmed[0], out)
    before = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    entry = before["stages"]["confirm"]
    assert {k: entry[k] for k in VERSIONS} == {k: before[k] for k in VERSIONS}
    assert entry["python"] == platform.python_version()
    monkeypatch.setattr(platform, "python_version", lambda: "3.99.1")
    assert main(["share", "--out", str(out)]) == 0
    after = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert after["stages"]["confirm"] == entry  # the run's own versions stay with it
    mine = after["stages"]["share"]
    assert mine["python"] == after["python"] == "3.99.1"  # the top level holds the last stage's
    assert {k: mine[k] for k in VERSIONS if k != "python"} == {k: before[k] for k in VERSIONS if k != "python"}
