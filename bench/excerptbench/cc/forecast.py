"""Parameters from sessions on the split train, predicted session costs, and the predictions' manifest.

`read_exports` merges export files (`cc export --out`). `parameters` takes
medians and shares (see its docstring for each one) from the usable
sessions of a plan on the split train. `predict` turns them, with the
offline table, into two predicted costs per question and arm (M and C), in
price units of `live.meter.price`; `write_predictions` writes them with a
manifest that ties them to the plan, the table and the parameters, and
`verify_predictions` checks such a directory against a plan.

Parameters of another instruction variant than the plan's are taken only
when asked (`allow_other_instructions`: an exploratory plan, say, predicted
from the parameters of the calibration run). The manifest names both
variants, and a plan of the kinds main and secondary never runs against
predictions made from another variant's parameters.

Arithmetic is exact (fractions) up to the written numbers: parameters are
rounded half up to 6 decimals, predicted token counts half up to integers,
predicted costs half up to 2 decimals. A parameters file is read back with
its decimals as exact fractions.

Every file a person hands in (export files, a parameters file, a predictions
directory) is read with `strictjson`, and a number the study adds up or
divides must be below 10^15 in magnitude (`LIMIT`, as for the integers
`strictjson` reads), so that no sum or difference of them overflows.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import statistics
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from ..files import InputError
from ..live import meter
from ..live import tools as live_tools
from . import plan as plans
from . import stream, strictjson, study
from .runner import FINAL
from .spec import ARMS, INSTRUCTION_VARIANTS, PROTOCOL, PROTOCOL_2, profile

PARAM_KINDS = ("calibration", "trial", "exploratory")  # plans on the split train that parameters come from
COUNT_PARAMS = ("input", "prefix_read", "call1_write", "out_call", "out_answer")
SHARE_PARAMS = ("p_more_whole", "p_back_hit", "p_back_miss")
PARAMS = COUNT_PARAMS + ("ratio", "header_whole", "header_nodes") + SHARE_PARAMS
MANIFEST = "manifest.json"
PREDICTIONS = "predictions.jsonl"
TOOLS = ("read_file", "read_more")
LIMIT = 10 ** strictjson.MAX_DIGITS  # numbers read from a person's files stay below this magnitude
_SHA256 = re.compile(r"[0-9a-f]{64}")

Key = Tuple[str, str]  # (qid, arm)


class ExportError(InputError):
    """An export file cannot be read, or two files disagree about a session."""


class ParamsError(InputError):
    """Parameters cannot be taken from the sessions, or a parameters file is malformed."""


class PredictionsError(InputError):
    """Predictions cannot be made, or a predictions directory does not belong to the plan."""


# ---------------------------------------------------------------- numbers

def half_up(x: Fraction, digits: int = 0) -> Fraction:
    """`x` rounded to `digits` decimals, a tie going up (towards plus infinity): floor(x * 10^d + 1/2) / 10^d."""
    scale = Fraction(10) ** digits
    return Fraction(math.floor(Fraction(x) * scale + Fraction(1, 2))) / scale


def decimals(x: Fraction, digits: int) -> float:
    """`x` rounded half up to `digits` decimals, as a float."""
    return float(half_up(x, digits))


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _number(value: Any) -> bool:
    """A finite number below LIMIT in magnitude; a boolean is not a number."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) \
        and abs(value) < LIMIT


def short(sha: Any) -> str:
    """A SHA-256 shortened to 12 characters for a message, or `none`."""
    return "none" if sha is None else str(sha)[:12]


def share(part: int, whole: int) -> Fraction:
    """part / whole, or 0 for an empty group."""
    return Fraction(part, whole) if whole else Fraction(0)


# ---------------------------------------------------------------- export files

def _export_problem(rec: Dict[str, Any]) -> Optional[str]:
    """What is wrong with an export record for the study, or None.

    Besides qid, arm, status and calls, every key that the parameters and the measures read is checked where
    it is present and not null: `units`, `usd` and `wall_s` numbers not below 0, `total_cost_usd` a number
    (the agent's own figure, which the runner keeps whatever its sign), `f1_final` and `f1_full` from 0 to 1,
    `has_final`, `fallback` and `whole_by_end` booleans, `n`, `reads`, `num_turns` and `side` counts,
    `stratum` an integer, `flags` a list of strings, `first_read` an object whose `whole`, `hit`, `strict` and
    `any` are booleans and whose `coverage` is from 0 to 1, each entry of `tools` a string, of `tool_tokens` a
    count and of `identity` a boolean (or null), and `manifest_sha256` 64 lowercase hexadecimal digits. A
    number is finite and below LIMIT in magnitude; a boolean is never a number."""
    if not isinstance(rec.get("qid"), str) or not rec["qid"]:
        return "qid must be a non-empty string"
    if not isinstance(rec.get("arm"), str) or rec["arm"] not in ARMS:
        return f"arm must be one of {list(ARMS)}"
    if not isinstance(rec.get("status"), str):
        return "status must be a string"
    calls = rec.get("calls")
    if not isinstance(calls, list) or not all(isinstance(c, list) and len(c) == 5 and all(_is_count(x) for x in c)
                                              for c in calls):
        return "calls must be a list of [input, write_5m, write_1h, read, output] counts"
    for key in ("tools", "tool_tokens", "identity"):
        if not isinstance(rec.get(key), list):
            return f"{key} must be a list"
    for key, good, what in (("tools", lambda x: isinstance(x, str), "a string"),
                            ("tool_tokens", _is_count, "a count"),
                            ("identity", lambda x: isinstance(x, bool), "a boolean")):
        if not all(x is None or good(x) for x in rec[key]):
            return f"every entry of {key} must be null or {what}"
    if "flags" in rec and not (isinstance(rec["flags"], list) and all(isinstance(f, str) for f in rec["flags"])):
        return "flags must be a list of strings"
    for key in ("units", "usd", "wall_s"):
        if rec.get(key) is not None and not (_number(rec[key]) and rec[key] >= 0):
            return f"{key} must be null or a finite number not below 0 (and below {LIMIT})"
    if rec.get("total_cost_usd") is not None and not _number(rec["total_cost_usd"]):
        return f"total_cost_usd must be null or a finite number (below {LIMIT} in magnitude)"
    for key in ("f1_final", "f1_full"):
        if rec.get(key) is not None and not (_number(rec[key]) and 0 <= rec[key] <= 1):
            return f"{key} must be null or a number from 0 to 1"
    for key in ("has_final", "fallback", "whole_by_end"):
        if rec.get(key) is not None and not isinstance(rec[key], bool):
            return f"{key} must be null, true or false"
    for key in ("n", "reads", "num_turns", "side"):
        if rec.get(key) is not None and not _is_count(rec[key]):
            return f"{key} must be null or a count"
    stratum = rec.get("stratum")
    if stratum is not None and (not isinstance(stratum, int) or isinstance(stratum, bool)):
        return "stratum must be null or an integer"
    first = rec.get("first_read")
    if first is not None:
        if not isinstance(first, dict):
            return "first_read must be null or an object"
        for key in ("whole", "hit", "strict", "any"):
            if first.get(key) is not None and not isinstance(first[key], bool):
                return f"first_read.{key} must be null, true or false"
        coverage = first.get("coverage")
        if coverage is not None and not (_number(coverage) and 0 <= coverage <= 1):
            return "first_read.coverage must be null or a number from 0 to 1"
    sha = rec.get("manifest_sha256")
    if sha is not None and not (isinstance(sha, str) and _SHA256.fullmatch(sha)):
        return "manifest_sha256 must be null or 64 lowercase hexadecimal digits"
    return None


def read_exports(paths: Sequence[Path], allow_stand_in: bool = False, protocol: str = PROTOCOL,
                 check: Callable[[Dict[str, Any]], Optional[str]] = _export_problem
                 ) -> Tuple[Dict[Key, Dict[str, Any]], List[str]]:
    """The records of export files by (qid, arm), and the SHA-256 of each file in order.

    Every line is read with `strictjson` and checked (see `_export_problem`). The same (qid, arm) with the
    same content in two places counts once; with different content it is an ExportError. A record of an agent
    other than `claude` is refused unless `allow_stand_in`, and one of protocol cc-2 always: a caller that reads
    lines of cc-2 names that `protocol` and its own `check` of a line, and then a line of cc-1 is refused.
    """
    records: Dict[Key, Dict[str, Any]] = {}
    where: Dict[Key, str] = {}
    shas: List[str] = []
    for path in paths:
        path = Path(path)
        try:
            data = path.read_bytes()
            text = data.decode("utf-8")
        except OSError as e:
            raise ExportError(f"cannot read the export file {path}: {e.strerror or e}") from None
        except UnicodeDecodeError:
            raise ExportError(f"{path}: not UTF-8 text") from None
        shas.append(hashlib.sha256(data).hexdigest())
        for n, line in enumerate(text.split("\n"), 1):
            if not line.strip():
                continue
            try:
                rec = strictjson.loads(line)
            except ValueError as e:
                raise ExportError(f"{path}: line {n}: not valid JSON ({e})") from None
            if not isinstance(rec, dict):
                raise ExportError(f"{path}: line {n}: expected a JSON object")
            found = PROTOCOL_2 if rec.get("protocol") == PROTOCOL_2 else PROTOCOL
            if found != protocol:
                raise ExportError(f"{path}: line {n}: a session of protocol {found}; this command reads exports "
                                  f"of protocol {protocol} only")
            problem = check(rec)
            if problem:
                raise ExportError(f"{path}: line {n}: {problem}")
            if rec.get("agent") != "claude" and not allow_stand_in:
                raise ExportError(f"{path}: line {n}: a session of the agent {rec.get('agent')!r}, not claude; "
                                  f"--allow-stand-in takes runs of the stand-in")
            key = (rec["qid"], rec["arm"])
            if key in records and study.compact(records[key]) != study.compact(rec):
                raise ExportError(f"question {key[0]} arm {key[1]} has two different records ({where[key]} and "
                                  f"{path} line {n})")
            records.setdefault(key, rec)
            where.setdefault(key, f"{path} line {n}")
    return records, shas


def usable(rec: Dict[str, Any]) -> bool:
    """Whether a session counts: its status is one of `runner.FINAL`."""
    return rec["status"] in FINAL


def tally(records: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, int]]:
    """Records by status and arm, both sorted."""
    out: Dict[str, Dict[str, int]] = {}
    for rec in records:
        by_arm = out.setdefault(rec["status"], {})
        by_arm[rec["arm"]] = by_arm.get(rec["arm"], 0) + 1
    return {s: dict(sorted(a.items())) for s, a in sorted(out.items())}


def plan_records(records: Dict[Key, Dict[str, Any]], plan: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], int, int]:
    """(the records of the plan's sessions in plan order, how many records are not in the plan, how many
    planned sessions have no record)."""
    keys = [(s["qid"], s["arm"]) for s in plan["sessions"]]
    planned = set(keys)
    return ([records[k] for k in keys if k in records], sum(1 for k in records if k not in planned),
            sum(1 for k in keys if k not in records))


# ---------------------------------------------------------------- parameters

def has_read(rec: Dict[str, Any]) -> bool:
    """Whether a record has the shape the parameters need: two calls or more, and a `tool_tokens` whose first
    entry is a count (a non-negative integer; null does not count)."""
    tokens = rec["tool_tokens"]
    return len(rec["calls"]) >= 2 and bool(tokens) and _is_count(tokens[0])


def _offline_record(table: study.Table, plan: Dict[str, Any], qid: str, doc_id: str,
                    error: type) -> Dict[str, Any]:
    rec = table.get(plan["split"], {}).get(qid)
    if rec is None:
        raise error(f"question {qid} of the plan is not in the offline table's {plan['split']}")
    if rec["doc_id"] != doc_id:
        raise error(f"question {qid}: the plan's document is {doc_id}, the offline table's {rec['doc_id']}")
    return rec


def _median(values: List[Fraction]) -> Fraction:
    return Fraction(statistics.median(values))


def parameters(records: Dict[Key, Dict[str, Any]], plan: Dict[str, Any], table: study.Table) -> Dict[str, Any]:
    """The parameters of the predictions, from the usable records of a plan on the split train.

    Records used: usable, in the plan, with two calls or more and a first tool result (others usable are
    counted `no_read`). With call write = write_5m + write_1h: input, prefix_read and call1_write are the
    medians of call 1's uncached input, cache read and cache write; out_call the median output of every call
    that is not its session's last; out_answer the median output of each session's last call; ratio the
    median of (call 2's write - call 1's output) / tool_tokens[0] over records with tool_tokens[0] > 0;
    header_whole the median over the whole arm of tool_tokens[0] - file_tokens; header_nodes the median over
    the nodes arm of tool_tokens[0] - nodes_tokens; p_more_whole the share of whole-arm records with more than
    one tool call; p_back_hit and p_back_miss the same share in the nodes arm, among questions whose offline
    hit is true and false. A share over an empty group is 0. Medians are `statistics.median` of exact
    values, then everything is rounded half up to 6 decimals.
    """
    if plan["kind"] not in PARAM_KINDS or plan["split"] != "train":
        raise ParamsError(f"parameters come from a plan of the kinds {list(PARAM_KINDS)} on the split train, "
                          f"not from a {plan['kind']} plan on {plan['split']}")
    doc_of = {s["qid"]: s["doc_id"] for s in plan["sessions"]}
    offline = {q: _offline_record(table, plan, q, d, ParamsError) for q, d in doc_of.items()}
    mine, foreign, missing = plan_records(records, plan)
    good = [r for r in mine if usable(r)]
    used = [r for r in good if has_read(r)]
    arm_of = {arm: [r for r in used if r["arm"] == arm] for arm in ARMS}
    for arm in ARMS:
        if len(arm_of[arm]) < 2:
            raise ParamsError(f"the arm {arm} has {len(arm_of[arm])} usable sessions with a read; at least 2 "
                              f"are needed")

    def write(call: List[int]) -> int:
        return call[1] + call[2]

    ratios = [Fraction(write(r["calls"][1]) - r["calls"][0][4], r["tool_tokens"][0]) for r in used
              if r["tool_tokens"][0] > 0]
    if not ratios:
        raise ParamsError("no usable session has a first tool result above 0 tokens, so the ratio is undefined")
    whole, nodes = arm_of["whole"], arm_of["nodes"]
    hits = [r for r in nodes if offline[r["qid"]]["hit"]]
    misses = [r for r in nodes if not offline[r["qid"]]["hit"]]

    def more(group: List[Dict[str, Any]]) -> int:
        return sum(1 for r in group if len(r["tools"]) > 1)
    exact = {
        "input": _median([Fraction(r["calls"][0][0]) for r in used]),
        "prefix_read": _median([Fraction(r["calls"][0][3]) for r in used]),
        "call1_write": _median([Fraction(write(r["calls"][0])) for r in used]),
        "out_call": _median([Fraction(c[4]) for r in used for c in r["calls"][:-1]]),
        "out_answer": _median([Fraction(r["calls"][-1][4]) for r in used]),
        "ratio": _median(ratios),
        "header_whole": _median([Fraction(r["tool_tokens"][0] - offline[r["qid"]]["file_tokens"]) for r in whole]),
        "header_nodes": _median([Fraction(r["tool_tokens"][0] - offline[r["qid"]]["nodes_tokens"]) for r in nodes]),
        "p_more_whole": share(more(whole), len(whole)),
        "p_back_hit": share(more(hits), len(hits)),
        "p_back_miss": share(more(misses), len(misses)),
    }
    out: Dict[str, Any] = {k: decimals(v, 6) for k, v in exact.items()}
    second = {arm: {t: sum(1 for r in arm_of[arm] if len(r["tools"]) > 1 and r["tools"][1] == t) for t in TOOLS}
              for arm in ARMS}
    out.update({
        "model": plan["model"], "profile": profile(plan["model"]).name, "instructions": plans.variant(plan),
        "sessions": len(used), "whole": len(whole), "nodes": len(nodes), "offline_hit": len(hits),
        "offline_miss": len(misses), "no_read": len(good) - len(used),
        "statuses": {s: sum(a.values()) for s, a in tally(good).items()},
        "unusable": tally([r for r in mine if not usable(r)]), "foreign": foreign, "missing": missing,
        "second_tool": second,
    })
    return out


def load_params(path: Path) -> Tuple[Dict[str, Any], str]:
    """A parameters file read with `strictjson`, its decimals as exact fractions, and the file's SHA-256.
    ParamsError unless it names a model and instructions (a variant of `spec.INSTRUCTION_VARIANTS`) and has
    every parameter as a number below LIMIT in magnitude, the counts and shares not below 0 and the shares at
    most 1."""
    path = Path(path)
    try:
        data = path.read_bytes()
        params = strictjson.loads(data.decode("utf-8"), parse_float=Fraction)
    except OSError as e:
        raise ParamsError(f"cannot read the parameters {path}: {e.strerror or e}") from None
    except ValueError as e:  # not UTF-8, not strict JSON (NaN and infinities included)
        raise ParamsError(f"{path}: not a parameters file ({e})") from None
    if not isinstance(params, dict):
        raise ParamsError(f"{path}: expected a JSON object")
    for key in ("model", "instructions"):
        if not isinstance(params.get(key), str):
            raise ParamsError(f"{path}: {key} must be a string")
    if params["instructions"] not in INSTRUCTION_VARIANTS:
        raise ParamsError(f"{path}: instructions must be one of {sorted(INSTRUCTION_VARIANTS)}")
    for key in PARAMS:
        value = params.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, Fraction)):
            raise ParamsError(f"{path}: {key} must be a number")
        if abs(value) >= LIMIT:
            raise ParamsError(f"{path}: {key} must be below {LIMIT} in magnitude")
        if key in COUNT_PARAMS + SHARE_PARAMS and value < 0:
            raise ParamsError(f"{path}: {key} must not be below 0")
        if key in SHARE_PARAMS and value > 1:
            raise ParamsError(f"{path}: {key} must be at most 1")
    return params, hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------- predictions

def predicted_calls(p: Dict[str, Any], results: Sequence[Fraction]) -> List[List[int]]:
    """The calls of a session with one or two tool results, as [input, write_5m, write_1h, read, output].

    With i = input, r0 = prefix_read, w1 = call1_write, oc = out_call, oa = out_answer and E(x) = ratio * x:
    one result T1 gives [i, w1, 0, r0, oc], [i, oc + E(T1), 0, r0 + w1, oa]; two results T1, T2 give
    [i, w1, 0, r0, oc], [i, oc + E(T1), 0, r0 + w1, oc], [i, oc + E(T2), 0, r0 + w1 + oc + E(T1), oa]. Each
    count is computed exactly and then rounded half up to an integer.
    """
    i, r0, w1 = p["input"], p["prefix_read"], p["call1_write"]
    oc, oa, k = p["out_call"], p["out_answer"], p["ratio"]
    exact = [[i, w1, 0, r0, oc]]
    read = r0 + w1
    for j, t in enumerate(results):
        written = oc + k * t
        exact.append([i, written, 0, read, oa if j == len(results) - 1 else oc])
        read += written
    out = [[int(half_up(Fraction(x))) for x in call] for call in exact]
    if any(x < 0 for call in out for x in call):
        raise PredictionsError(f"the parameters give a negative token count ({out})")
    return out


def session_units(calls: List[List[int]], model: str) -> Fraction:
    """The price of a session's calls in units: each call priced by `live.meter.price` with the model's
    profile, as the runner prices them, and added up."""
    prof = profile(model)
    total = Fraction(0)
    for inp, w5, w1h, read, out in calls:
        call = {"input": inp, "write": w5 + w1h, "write_5m": w5, "write_1h": w1h, "read": read, "output": out,
                "flags": []}
        total += meter.price(stream.usage_of(call), prof).units
    return total


def costs(p: Dict[str, Any], file_tokens: int, nodes_tokens: int, model: str) -> Dict[str, Fraction]:
    """The four session costs of a question: whole0 (T1 = F + header_whole), whole1 (and T2 = the tokens of
    `live.tools.NOTHING_LEFT`), nodes0 (T1 = S + header_nodes), nodes1 (and T2 = max(F - S, 0) +
    header_nodes), with F = file_tokens and S = nodes_tokens."""
    f, s, hw, hn = file_tokens, nodes_tokens, p["header_whole"], p["header_nodes"]
    nothing = live_tools.result_tokens(live_tools.NOTHING_LEFT)
    return {"whole0": session_units(predicted_calls(p, [f + hw]), model),
            "whole1": session_units(predicted_calls(p, [f + hw, nothing]), model),
            "nodes0": session_units(predicted_calls(p, [s + hn]), model),
            "nodes1": session_units(predicted_calls(p, [s + hn, max(f - s, 0) + hn]), model)}


def predictions_of(c: Dict[str, Fraction], hit: bool, p: Dict[str, Any]) -> Dict[str, Dict[str, Fraction]]:
    """M: whole = whole0, nodes = nodes0 when the offline hit is true, else nodes1. C: whole = (1 - p_more_whole)
    * whole0 + p_more_whole * whole1, nodes = (1 - q) * nodes0 + q * nodes1 with q = p_back_hit when the
    offline hit is true, else p_back_miss."""
    pw = p["p_more_whole"]
    q = p["p_back_hit"] if hit else p["p_back_miss"]
    return {"M": {"whole": c["whole0"], "nodes": c["nodes0"] if hit else c["nodes1"]},
            "C": {"whole": (1 - pw) * c["whole0"] + pw * c["whole1"], "nodes": (1 - q) * c["nodes0"] + q * c["nodes1"]}}


def predict(plan: Dict[str, Any], table: study.Table, params: Dict[str, Any],
            allow_other_instructions: bool = False) -> List[Dict[str, Any]]:
    """One prediction per plan question, in order of first appearance, costs rounded half up to 2 decimals.
    PredictionsError when the parameters are for another model, or for other instructions (unless
    `allow_other_instructions`), or a question is not in the table's split with the plan's document."""
    if params["model"] != plan["model"]:
        raise PredictionsError(f"the parameters are for {params['model']}, the plan runs {plan['model']}")
    if params["instructions"] != plans.variant(plan) and not allow_other_instructions:
        raise PredictionsError(f"the parameters are for the instructions {params['instructions']}, the plan runs "
                               f"{plans.variant(plan)}; --allow-other-instructions takes the parameters of another "
                               f"variant")
    out = []
    for qid in study.plan_questions(plan):
        s = next(x for x in plan["sessions"] if x["qid"] == qid)
        rec = _offline_record(table, plan, qid, s["doc_id"], PredictionsError)
        exact = predictions_of(costs(params, rec["file_tokens"], rec["nodes_tokens"], plan["model"]), rec["hit"],
                               params)
        out.append({"qid": qid, "stratum": s["stratum"], "file_tokens": rec["file_tokens"],
                    "nodes_tokens": rec["nodes_tokens"], "hit": rec["hit"], "strict": rec["strict"],
                    **{m: {arm: decimals(v, 2) for arm, v in by_arm.items()} for m, by_arm in exact.items()}})
    return out


def write_predictions(plan: Dict[str, Any], table: study.Table, offline_sha: str, params: Dict[str, Any],
                      params_sha: str, out_dir: Path, allow_other_instructions: bool = False
                      ) -> Tuple[Dict[str, Any], str]:
    """Write `predictions.jsonl` and `manifest.json` in `out_dir` (neither may exist); returns the manifest
    and its SHA-256. `nodes_cheaper` counts the questions whose written nodes cost is strictly below the
    whole cost, for M and for C. The manifest names the plan's instruction variant (`instructions`) and the
    parameters' (`params_instructions`); the two differ only with `allow_other_instructions` (see `predict`)."""
    out_dir = Path(out_dir)
    for name in (PREDICTIONS, MANIFEST):
        if (out_dir / name).exists():
            raise PredictionsError(f"{out_dir / name} exists; a file is never overwritten, choose another --out")
    lines = predict(plan, table, params, allow_other_instructions)
    pred_sha = study.write_new(out_dir / PREDICTIONS, "".join(study.compact(x) + "\n" for x in lines))
    manifest = {"protocol": PROTOCOL, "kind": "predictions", "plan_sha256": plans.plan_hash(plan),
                "offline_sha256": offline_sha, "params_sha256": params_sha, "predictions_sha256": pred_sha,
                "questions": len(lines), "model": plan["model"], "profile": profile(plan["model"]).name,
                "instructions": plans.variant(plan), "params_instructions": params["instructions"],
                "nodes_cheaper": {m: sum(1 for x in lines if x[m]["nodes"] < x[m]["whole"]) for m in ("M", "C")}}
    sha = study.write_new(out_dir / MANIFEST, json.dumps(manifest, indent=1, sort_keys=True, ensure_ascii=True)
                          + "\n")
    return manifest, sha


def _prediction_problem(line: Any) -> Optional[str]:
    if not isinstance(line, dict) or not isinstance(line.get("qid"), str):
        return "expected a JSON object with a qid"
    if not isinstance(line.get("hit"), bool):
        return "hit must be true or false"
    for m in ("M", "C"):
        if not isinstance(line.get(m), dict) or not all(_number(line[m].get(arm)) for arm in ARMS):
            return f"{m} must give a number for each arm (finite, below {LIMIT} in magnitude)"
    return None


def verify_predictions(plan: Dict[str, Any], directory: Path, own_variant: bool = False
                       ) -> Tuple[str, Dict[str, Dict[str, Any]], Dict[str, Any]]:
    """The SHA-256 of a predictions directory's manifest, its predictions by qid and the manifest, after
    checking that the manifest names this plan's hash, that `predictions.jsonl` has the manifest's SHA-256, and
    that it holds exactly one prediction for every question of the plan. Both files are read with
    `strictjson`.

    Where the manifest has `instructions` (the plan's variant) and `params_instructions` (the parameters'),
    the first must be the plan's variant and the second a variant's name. Without `own_variant` neither is
    required, so a manifest written without them stays valid. With `own_variant` (for a plan of the kinds main
    and secondary) both are required, and a `params_instructions` other than the plan's variant is refused.
    PredictionsError names the first problem."""
    directory = Path(directory)
    try:
        data = (directory / MANIFEST).read_bytes()
        manifest = strictjson.loads(data.decode("utf-8"))
        lines = (directory / PREDICTIONS).read_bytes()
    except OSError as e:
        raise PredictionsError(f"cannot read the predictions in {directory}: {e.strerror or e}: "
                               f"{Path(e.filename or '').name}") from None
    except ValueError as e:
        raise PredictionsError(f"{directory / MANIFEST}: not a manifest ({e})") from None
    if not isinstance(manifest, dict) or manifest.get("protocol") != PROTOCOL or manifest.get("kind") != "predictions":
        raise PredictionsError(f"{directory / MANIFEST}: not a predictions manifest of the protocol {PROTOCOL}")
    if manifest.get("plan_sha256") != plans.plan_hash(plan):
        raise PredictionsError(f"the predictions in {directory} are for the plan {manifest.get('plan_sha256')}, "
                               f"not this plan {plans.plan_hash(plan)}")
    variant = plans.variant(plan)
    for key in ("instructions", "params_instructions"):
        if own_variant and key not in manifest:
            raise PredictionsError(f"{directory / MANIFEST} has no {key}; a plan of the kinds main and secondary "
                                   f"runs only against predictions whose manifest names both instruction "
                                   f"variants, as `cc predict` writes it")
    if "instructions" in manifest and manifest["instructions"] != variant:
        raise PredictionsError(f"{directory / MANIFEST} names the instructions {manifest['instructions']!r}; the "
                               f"plan runs {variant}")
    source = manifest.get("params_instructions")
    if "params_instructions" in manifest and (not isinstance(source, str) or source not in INSTRUCTION_VARIANTS):
        raise PredictionsError(f"{directory / MANIFEST}: params_instructions must be one of "
                               f"{sorted(INSTRUCTION_VARIANTS)}")
    if own_variant and source != variant:
        raise PredictionsError(f"the predictions in {directory} were made from the parameters of the instructions "
                               f"{source}, and this {plan['kind']} plan runs {variant}; a plan of the kinds main "
                               f"and secondary runs only against predictions from its own variant's parameters")
    if hashlib.sha256(lines).hexdigest() != manifest.get("predictions_sha256"):
        raise PredictionsError(f"{directory / PREDICTIONS} does not have the SHA-256 its manifest names")
    found: Dict[str, Dict[str, Any]] = {}
    try:
        text = lines.decode("utf-8")
    except UnicodeDecodeError:
        raise PredictionsError(f"{directory / PREDICTIONS}: not UTF-8 text") from None
    for n, raw in enumerate(text.split("\n"), 1):
        if not raw.strip():
            continue
        try:
            line = strictjson.loads(raw)
        except ValueError as e:
            raise PredictionsError(f"{directory / PREDICTIONS}: line {n}: not valid JSON ({e})") from None
        problem = _prediction_problem(line)
        if problem:
            raise PredictionsError(f"{directory / PREDICTIONS}: line {n}: {problem}")
        if line["qid"] in found:
            raise PredictionsError(f"{directory / PREDICTIONS}: question {line['qid']} has two predictions")
        found[line["qid"]] = line
    questions = study.plan_questions(plan)
    for qid in questions:
        if qid not in found:
            raise PredictionsError(f"{directory / PREDICTIONS} has no prediction for question {qid} of the plan")
    for qid in found:
        if qid not in questions:
            raise PredictionsError(f"{directory / PREDICTIONS} has a prediction for question {qid}, which is not "
                                   f"in the plan")
    return hashlib.sha256(data).hexdigest(), found, manifest
