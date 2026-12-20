"""Prepare a run directory: sample questions, order sessions, cut the filler, count tokens.

The run directory is self-contained afterwards: the spec, the assignment
(every session in run order), the sampled questions and their documents, the
filler, and the token counts, with their SHA-256 in `prepared.json` so that
`run` can check that nothing changed since.
"""
from __future__ import annotations

import functools
import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from .. import datasets, tokens
from ..datasets import DataError, Doc, Question, Split
from ..files import InputError
from . import prompts
from .client import ApiError
from .fake import render
from .spec import FAMILIES, Block, RunSpec
from .tools import tools_for

COUNT_MODES = ("api", "estimate")
FILES = ("spec.json", "assignment.json", "questions.jsonl", "docs.jsonl", "filler.txt", "counts.json")
MARKER = "prepared.json"
STRATA = 3
MAX_PER_DOC = 2  # questions per document per block
API_TOLERANCE = (50, 0.005)  # the read prefix must be within max(50, 0.5%) of the context


class PrepareError(InputError):
    """The run cannot be prepared as specified."""


CorpusKey = Tuple[str, str]  # (dataset, split)
QKey = Tuple[str, str, str]  # (dataset, split, qid)


@dataclass
class Corpus:
    dataset: str
    split: str
    docs: Dict[str, Doc]
    questions: Dict[str, Question]
    eligible: List[str]  # qids in sampling order
    size: Dict[str, int]  # doc tokens per eligible qid
    stratum: Dict[str, int]
    thresholds: Tuple[int, int]
    excluded: Dict[str, int] = field(default_factory=dict)
    has_evidence: bool = True


def order_key(seed: int, dataset: str, qid: str) -> str:
    return hashlib.sha256(f"{seed}|{dataset}|{qid}".encode("utf-8")).hexdigest()


def corpus(split: Split, seed: int, max_file_tokens: int) -> Corpus:
    """Eligible questions of one corpus, in sampling order, with their size strata."""
    has_evidence = any(q.evidence for q in split.questions)
    excluded: Dict[str, int] = {}
    size: Dict[str, int] = {}
    doc_tokens: Dict[str, int] = {}
    canon: Dict[str, str] = {}
    keep: List[str] = []
    for q in split.questions:
        doc = split.docs.get(q.doc_id)
        if doc is None:
            excluded["no document"] = excluded.get("no document", 0) + 1
            continue
        if q.doc_id not in doc_tokens:
            doc_tokens[q.doc_id] = tokens.count(doc.markdown)
        n = doc_tokens[q.doc_id]
        if n == 0 or n > max_file_tokens:
            reason = "empty document" if n == 0 else "document too large"
            excluded[reason] = excluded.get(reason, 0) + 1
            continue
        if has_evidence:
            if q.doc_id not in canon:
                canon[q.doc_id] = datasets.canon(doc.markdown)
            item, why = datasets.prepare(q, canon[q.doc_id])
            if item is None:
                excluded[why or "excluded"] = excluded.get(why or "excluded", 0) + 1
                continue
        keep.append(q.qid)
        size[q.qid] = n
    if len(set(keep)) != len(keep):
        raise PrepareError(f"{split.dataset} {split.split}: question ids are not unique")
    keep.sort(key=lambda qid: order_key(seed, split.dataset, qid))
    sizes = sorted(size[q] for q in keep)
    t1 = sizes[len(sizes) // STRATA] if sizes else 0
    t2 = sizes[(2 * len(sizes)) // STRATA] if sizes else 0
    stratum = {q: (0 if size[q] < t1 else 1 if size[q] < t2 else 2) for q in keep}
    return Corpus(split.dataset, split.split, split.docs, {q.qid: q for q in split.questions},
                  keep, size, stratum, (t1, t2), excluded, has_evidence)


def sample(spec: RunSpec, corpora: Dict[CorpusKey, Corpus]) -> Dict[str, Dict[CorpusKey, List[str]]]:
    """Questions per block and corpus, in sampled order (see the module of the brief's rules).

    Blocks are walked in spec order. For each block and corpus, pick k goes to
    stratum k mod 3: the next question in order that this model has not used
    and whose document has fewer than MAX_PER_DOC questions in the block,
    preferring a question no model has used; when the stratum has none, the
    next strata are tried in turn.
    """
    used_by: Dict[str, Set[QKey]] = {}
    used_any: Set[QKey] = set()
    out: Dict[str, Dict[CorpusKey, List[str]]] = {}
    for b in spec.blocks:
        mine = used_by.setdefault(b.model, set())
        out[b.name] = {}
        for ck in b.corpora:
            c = corpora[ck]
            by_stratum = [[q for q in c.eligible if c.stratum[q] == s] for s in range(STRATA)]
            per_doc: Dict[str, int] = {}
            picked: List[str] = []
            for k in range(b.questions):
                choice = None
                for s in [(k + j) % STRATA for j in range(STRATA)]:
                    ok = [q for q in by_stratum[s] if (ck[0], ck[1], q) not in mine
                          and per_doc.get(c.questions[q].doc_id, 0) < MAX_PER_DOC]
                    fresh = [q for q in ok if (ck[0], ck[1], q) not in used_any]
                    if fresh or ok:
                        choice = (fresh or ok)[0]
                        break
                if choice is None:
                    raise PrepareError(
                        f"block {b.name}: corpus {ck[0]} {ck[1]} has only {len(picked)} usable "
                        f"questions of the {b.questions} needed ({len(c.eligible)} eligible; at most "
                        f"{MAX_PER_DOC} per document per block, none reused by the same model)")
                picked.append(choice)
                qk = (ck[0], ck[1], choice)
                mine.add(qk)
                used_any.add(qk)
                doc_id = c.questions[choice].doc_id
                per_doc[doc_id] = per_doc.get(doc_id, 0) + 1
            out[b.name][ck] = picked
    return out


def sessions(spec: RunSpec, sampled: Dict[str, Dict[CorpusKey, List[str]]],
             corpora: Dict[CorpusKey, Corpus]) -> List[Dict[str, Any]]:
    """Every session in run order.

    In a block, the corpora's sampled questions interleave (first of each
    corpus, then second of each, ...); question i runs the block's arms
    rotated by i. Repeats of a question come in later passes over the block,
    continuing the count i.
    """
    out: List[Dict[str, Any]] = []
    for b in spec.blocks:
        order: List[Tuple[CorpusKey, int, str]] = []
        lists = [(ck, sampled[b.name][ck]) for ck in b.corpora]
        for rank in range(max((len(x) for _, x in lists), default=0)):
            for ck, qids in lists:
                if rank < len(qids):
                    order.append((ck, rank, qids[rank]))
        passes = max(b.repeats_for(r) for _, r, _ in order) if order else 1
        i = 0
        for repeat in range(passes):
            for ck, rank, qid in order:
                if repeat >= b.repeats_for(rank):
                    continue
                c = corpora[ck]
                n = len(b.arms)
                arms = b.arms[i % n:] + b.arms[:i % n]
                for arm in arms:
                    out.append({"block": b.name, "dataset": ck[0], "split": ck[1], "qid": qid,
                                "doc_id": c.questions[qid].doc_id, "arm": arm, "repeat": repeat,
                                "later": b.later_for(rank), "i": i, "rank": rank,
                                "stratum": c.stratum[qid]})
                i += 1
    return out


# ---------------------------------------------------------------- token counts

def _system(lines: Sequence[str], cut: int) -> List[dict]:
    return prompts.system_blocks(prompts.reference_material(lines, cut))


def estimate_prefix(family: str, lines: Sequence[str], cut: int) -> int:
    """tools + system tokens as the estimate (and the fake client) counts them."""
    request = {"tools": tools_for(family), "system": _system(lines, cut), "messages": []}
    return sum(tokens.count(b.text) for b in render(request))


class Counter:
    """Token counts from the count_tokens endpoint, as differences that isolate one part."""

    def __init__(self, client: Any, effort: str, sleep: Callable[[float], None] = time.sleep):
        self.client = client
        self.output_config = {"effort": effort}
        self.sleep = sleep
        self.calls = 0
        self._base: Dict[str, int] = {}

    def _count(self, **request: Any) -> int:
        for attempt in range(8):
            try:
                self.calls += 1
                return self.client.count_tokens(output_config=self.output_config, **request)
            except ApiError as e:
                if e.kind not in ("rate_limit", "overloaded", "server", "connection", "timeout"):
                    raise
                self.sleep(max(e.retry_after or 0.0, min(60.0, 2.0 ** attempt)))
        raise PrepareError("count_tokens kept failing; try again later")

    def _baseline(self, model: str, text: str) -> int:
        key = f"{model}|{text}"
        if key not in self._base:
            self._base[key] = self._count(model=model, messages=[{"role": "user", "content": text}])
        return self._base[key]

    def prefix(self, model: str, family: str, lines: Sequence[str], cut: int) -> int:
        warm = [{"role": "user", "content": prompts.WARMUP_TEXT}]
        whole = self._count(model=model, tools=tools_for(family), system=_system(lines, cut),
                            messages=warm)
        return whole - self._baseline(model, prompts.WARMUP_TEXT)

    def text(self, model: str, text: str) -> int:
        return self._count(model=model, messages=[{"role": "user", "content": text}]) \
            - self._baseline(model, "x")


def find_cut(prefix: Callable[[int], int], n_lines: int, context: int) -> Tuple[int, int]:
    """The largest cut whose prefix is at most `context`, and that prefix."""
    lo_tokens = prefix(0)
    if lo_tokens > context:
        raise PrepareError(f"tools and instructions alone take {lo_tokens} tokens, over the "
                           f"context of {context}")
    hi_tokens = prefix(n_lines)
    if hi_tokens <= context:
        return n_lines, hi_tokens
    lo, hi = 0, n_lines  # prefix(lo) <= context < prefix(hi)
    known = {0: lo_tokens}
    while hi - lo > 1:
        mid = (lo + hi) // 2
        t = prefix(mid)
        if t <= context:
            lo, known[mid] = mid, t
        else:
            hi = mid
    return lo, known[lo]


def whole_result(path: str, markdown: str) -> str:
    return f"[whole file: {path}]\n{markdown}"


# ---------------------------------------------------------------- the run directory

def _dumps(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False)


def _write(path: Path, text: str) -> str:
    path.write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def prepare(spec: RunSpec, data: Path, run_dir: Path, filler: Sequence[Tuple[str, str]],
            counts: str = "estimate", client: Any = None,
            load: Callable[[str, Path, str], Split] = datasets.load,
            sleep: Callable[[float], None] = time.sleep, log: Callable[[str], None] = lambda s: None
            ) -> Dict[str, Any]:
    """Write a prepared run directory. Returns a summary.

    `counts` is "api" (needs `client` with count_tokens) or "estimate"
    (`tokens.count`; `run` then refuses the directory unless told otherwise).
    """
    if counts not in COUNT_MODES:
        raise PrepareError(f"counts must be one of {COUNT_MODES}")
    if counts == "api" and client is None:
        raise PrepareError("--counts api needs a client")
    run_dir = Path(run_dir)
    if (run_dir / "journal.jsonl").exists():
        raise PrepareError(f"{run_dir} already has a journal; prepare a new run directory")
    lines = prompts.filler_lines(filler)
    if not lines:
        raise PrepareError("the filler is empty")

    corpora: Dict[CorpusKey, Corpus] = {}
    for b in spec.blocks:
        for ck in b.corpora:
            if ck not in corpora:
                try:
                    split = load(ck[0], Path(data), ck[1])
                except (DataError, ValueError) as e:
                    raise PrepareError(f"cannot load {ck[0]} {ck[1]}: {e}") from None
                corpora[ck] = corpus(split, spec.seed, spec.max_file_tokens)
                log(f"{ck[0]} {ck[1]}: {len(corpora[ck].eligible)} eligible questions")
    sampled = sample(spec, corpora)
    order = sessions(spec, sampled, corpora)

    # documents and questions used
    used_q: Dict[QKey, Question] = {}
    used_d: Dict[Tuple[str, str, str], Doc] = {}
    for b in spec.blocks:
        for ck, qids in sampled[b.name].items():
            for qid in qids:
                q = corpora[ck].questions[qid]
                used_q[(ck[0], ck[1], qid)] = q
                used_d[(ck[0], ck[1], q.doc_id)] = corpora[ck].docs[q.doc_id]

    # filler cuts, prefixes and whole-file results
    counter = Counter(client, spec.effort, sleep) if counts == "api" else None
    cuts: Dict[str, Dict[str, int]] = {}
    prefix: Dict[str, Dict[str, Dict[str, int]]] = {}
    checks: List[Dict[str, Any]] = []
    for model, context, families in _prefixes(spec.blocks):
        if counter is None:
            cut, read_tokens = find_cut(lambda k: estimate_prefix("read", lines, k), len(lines), context)
        else:
            measure = _memoised(functools.partial(counter.prefix, model, "read", lines))
            cut, read_tokens = find_cut(measure, len(lines), context)
            if cut < len(lines) and abs(measure(cut + 1) - context) < abs(read_tokens - context):
                cut, read_tokens = cut + 1, measure(cut + 1)
        tol = max(API_TOLERANCE[0], API_TOLERANCE[1] * context)
        within = abs(read_tokens - context) <= tol
        if counts == "api" and not within:
            raise PrepareError(f"{model} context {context}: the read prefix is {read_tokens} tokens, "
                               f"not within {tol:g} of the context; the filler is too short or "
                               "its lines too long")
        if not within and cut == len(lines):
            raise PrepareError(f"context {context}: the whole filler gives only {read_tokens} tokens")
        cuts.setdefault(model, {})[str(context)] = cut
        fam: Dict[str, int] = {}
        for f in families:
            fam[f] = read_tokens if f == "read" else (
                estimate_prefix(f, lines, cut) if counter is None else counter.prefix(model, f, lines, cut))
        prefix.setdefault(model, {})[str(context)] = fam
        checks.append({"model": model, "context": context, "cut": cut, "read_prefix": read_tokens,
                       "within": within})
        log(f"{model} context {context}: filler cut at line {cut}, prefixes {fam}")

    results: Dict[str, Dict[str, Dict[str, int]]] = {}
    models = sorted({b.model for b in spec.blocks})
    for model in models:
        for (dataset, split, doc_id), doc in sorted(used_d.items()):
            if not any(b.model == model and (dataset, split) in b.corpora for b in spec.blocks):
                continue
            text = whole_result(prompts.doc_path(dataset, doc_id), doc.markdown)
            n = tokens.count(text) if counter is None else counter.text(model, text)
            results.setdefault(model, {}).setdefault(dataset, {})[doc_id] = n

    run_dir.mkdir(parents=True, exist_ok=True)
    corpora_info = {f"{k[0]}|{k[1]}": {"questions": len(c.questions), "eligible": len(c.eligible),
                                       "excluded": c.excluded, "has_evidence": c.has_evidence,
                                       "terciles": list(c.thresholds)} for k, c in corpora.items()}
    assignment = {
        "spec_sha256": spec.sha256(),
        "corpora": corpora_info,
        "blocks": {name: {f"{k[0]}|{k[1]}": v for k, v in per.items()} for name, per in sampled.items()},
        "sessions": order,
    }
    hashes = {
        "spec.json": _write(run_dir / "spec.json", spec.to_json() + "\n"),
        "assignment.json": _write(run_dir / "assignment.json", _dumps(assignment) + "\n"),
        "questions.jsonl": _write(run_dir / "questions.jsonl", "".join(
            _dumps({"dataset": k[0], "split": k[1], "qid": q.qid, "doc_id": q.doc_id,
                    "query": q.query, "evidence": q.evidence, "answers": q.answers,
                    "meta": q.meta}) + "\n" for k, q in sorted(used_q.items()))),
        "docs.jsonl": _write(run_dir / "docs.jsonl", "".join(
            _dumps({"dataset": k[0], "split": k[1], "doc_id": d.doc_id, "title": d.title,
                    "markdown": d.markdown, "file_tokens_est": tokens.count(d.markdown)}) + "\n"
            for k, d in sorted(used_d.items()))),
        "filler.txt": _write(run_dir / "filler.txt", "\n".join(lines)),
        "counts.json": _write(run_dir / "counts.json", _dumps(
            {"mode": counts, "cuts": cuts, "prefix": prefix, "results": results,
             "checks": checks}) + "\n"),
    }
    marker = {"counts": counts, "spec_sha256": spec.sha256(), "sessions": len(order),
              "files": hashes, "count_calls": counter.calls if counter else 0}
    _write(run_dir / MARKER, _dumps(marker) + "\n")
    return marker


def _memoised(f: Callable[[int], int]) -> Callable[[int], int]:
    memo: Dict[int, int] = {}

    def g(k: int) -> int:
        if k not in memo:
            memo[k] = f(k)
        return memo[k]
    return g


def _prefixes(blocks: Iterable[Block]) -> List[Tuple[str, int, Tuple[str, ...]]]:
    """(model, context, families) for every distinct (model, context), in spec order."""
    out: Dict[Tuple[str, int], List[str]] = {}
    for b in blocks:
        fams = out.setdefault((b.model, b.context), [])
        for f in b.families():
            if f not in fams:
                fams.append(f)
    return [(m, c, tuple(f for f in ("read", "grep", "index") if f in fams)) for (m, c), fams in out.items()]


# ---------------------------------------------------------------- loading a prepared run

@dataclass
class Session:
    """One session of the assignment, with what it needs to run."""

    block: Block
    dataset: str
    split: str
    qid: str
    doc_id: str
    arm: str
    repeat: int
    later: int
    i: int
    stratum: int

    @property
    def family(self) -> str:
        return FAMILIES[self.arm]

    @property
    def key(self) -> Tuple[str, str, str, str, int]:
        return (self.block.name, self.dataset, self.qid, self.arm, self.repeat)

    @property
    def path(self) -> str:
        return prompts.doc_path(self.dataset, self.doc_id)


@dataclass
class Run:
    """A prepared run directory, loaded and checked."""

    run_dir: Path
    spec: RunSpec
    sessions: List[Session]
    questions: Dict[QKey, Question]
    docs: Dict[Tuple[str, str, str], Doc]
    filler: List[str]
    counts: Dict[str, Any]
    marker: Dict[str, Any]

    @property
    def estimates(self) -> bool:
        return self.counts.get("mode") != "api"

    def cut(self, model: str, context: int) -> int:
        return int(self.counts["cuts"][model][str(context)])

    def prefix_tokens(self, model: str, context: int, family: str) -> int:
        return int(self.counts["prefix"][model][str(context)][family])

    def result_tokens(self, model: str, dataset: str, doc_id: str) -> Optional[int]:
        return self.counts.get("results", {}).get(model, {}).get(dataset, {}).get(doc_id)

    def question(self, s: Session) -> Question:
        return self.questions[(s.dataset, s.split, s.qid)]

    def doc(self, s: Session) -> Doc:
        return self.docs[(s.dataset, s.split, s.doc_id)]


def load(run_dir: Path) -> Run:
    """Load a prepared run directory; any change since `prepare` raises PrepareError."""
    run_dir = Path(run_dir)
    marker_path = run_dir / MARKER
    if not marker_path.is_file():
        raise PrepareError(f"{run_dir} is not a prepared run directory (no {MARKER})")
    marker = json.loads(marker_path.read_text(encoding="utf-8"))
    texts: Dict[str, str] = {}
    for name in FILES:
        p = run_dir / name
        if not p.is_file():
            raise PrepareError(f"{run_dir}: {name} is missing")
        texts[name] = p.read_text(encoding="utf-8")
        digest = hashlib.sha256(texts[name].encode("utf-8")).hexdigest()
        if digest != marker.get("files", {}).get(name):
            raise PrepareError(f"{run_dir}: {name} changed after prepare")
    spec = RunSpec.from_json(texts["spec.json"])
    if spec.sha256() != marker.get("spec_sha256"):
        raise PrepareError(f"{run_dir}: spec.json does not match the prepared spec")
    assignment = json.loads(texts["assignment.json"])
    questions: Dict[QKey, Question] = {}
    for line in texts["questions.jsonl"].splitlines():
        if line.strip():
            o = json.loads(line)
            questions[(o["dataset"], o["split"], o["qid"])] = Question(
                o["qid"], o["doc_id"], o["query"], o["evidence"], o["answers"], o["meta"])
    docs: Dict[Tuple[str, str, str], Doc] = {}
    for line in texts["docs.jsonl"].splitlines():
        if line.strip():
            o = json.loads(line)
            docs[(o["dataset"], o["split"], o["doc_id"])] = Doc(o["doc_id"], o["title"], o["markdown"])
    blocks = {b.name: b for b in spec.blocks}
    out = [Session(blocks[s["block"]], s["dataset"], s["split"], s["qid"], s["doc_id"], s["arm"],
                   int(s["repeat"]), int(s["later"]), int(s["i"]), int(s["stratum"]))
           for s in assignment["sessions"]]
    filler = texts["filler.txt"].split("\n")
    return Run(run_dir, spec, out, questions, docs, filler, json.loads(texts["counts.json"]), marker)
