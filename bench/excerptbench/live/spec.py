"""The run specification: blocks of paired sessions, with an exact JSON round trip.

A spec is data: frozen dataclasses that serialise to canonical JSON and back
without loss, unknown keys rejected, and a SHA-256 of the canonical JSON that
the journal records. The preset numbers live in `PRESETS`, in one place.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import MISSING, dataclass, fields
from typing import Dict, List, Optional, Sequence, Tuple

from ..costs import CACHED, PROFILES

PROTOCOL = "live-1"
ARMS = ("whole", "nodes", "grep", "index")
FAMILIES = {"whole": "read", "nodes": "read", "grep": "grep", "index": "index"}
FAMILY_ORDER = ("read", "grep", "index")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
# Model ids, exactly as sent, and their price profiles in `costs.PROFILES`.
MODELS = {
    "claude-haiku-5-5": "haiku-5.5",
    "claude-sonnet-5-5": "sonnet-5.5",
    "claude-fable-5-2": "fable-5.2",
}
SHORT = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-5", "fable": "claude-fable-5-2"}
CACHE_LIFETIME = 300  # seconds, the default cache entry lifetime
_NAME = re.compile(r"^[A-Za-z0-9._-]+$")


class SpecError(ValueError):
    """A run specification is malformed."""


@dataclass(frozen=True)
class Block:
    """Sessions of one model at one context size, paired over arms."""

    name: str
    model: str
    profile: str
    context: int  # nominal tokens of the cached prefix (tools + system)
    corpora: Tuple[Tuple[str, str], ...]  # (dataset, split)
    arms: Tuple[str, ...]
    questions: int  # per corpus
    later: int  # later calls after the answer
    long_questions: int = 0  # per corpus: the first n sampled questions run long_later later calls
    long_later: int = 0
    repeat_questions: int = 0  # per corpus: the first n sampled questions run `repeats` times
    repeats: int = 1

    def families(self) -> Tuple[str, ...]:
        """The tool families of the block's arms, in a fixed order."""
        used = {FAMILIES[a] for a in self.arms}
        return tuple(f for f in FAMILY_ORDER if f in used)

    def later_for(self, rank: int) -> int:
        """Later calls of the question sampled `rank`-th (0-based) in its corpus."""
        return self.long_later if rank < self.long_questions else self.later

    def repeats_for(self, rank: int) -> int:
        return self.repeats if rank < self.repeat_questions else 1


@dataclass(frozen=True)
class RunSpec:
    name: str
    stage: str
    blocks: Tuple[Block, ...]
    protocol: str = PROTOCOL
    seed: int = 0
    effort: str = "medium"
    max_tokens: int = 8192
    tool_cap: int = 8
    warmup_max_tokens: int = 0
    keepalive_seconds: int = 200
    max_attempts: int = 3
    max_file_tokens: int = 30000

    def block(self, name: str) -> Block:
        for b in self.blocks:
            if b.name == name:
                return b
        raise SpecError(f"no block named {name!r}")

    # -- JSON

    def to_dict(self) -> dict:
        out = {f.name: getattr(self, f.name) for f in fields(self) if f.name != "blocks"}
        out["blocks"] = [_block_dict(b) for b in self.blocks]
        return out

    def to_json(self, indent: Optional[int] = 1) -> str:
        return json.dumps(self.to_dict(), indent=indent, sort_keys=True, ensure_ascii=False)

    def canonical(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    def sha256(self) -> str:
        return hashlib.sha256(self.canonical().encode("utf-8")).hexdigest()

    @classmethod
    def from_json(cls, data: object) -> "RunSpec":
        """Parse a spec from JSON text or a parsed object; unknown keys and bad values raise SpecError."""
        if isinstance(data, (str, bytes)):
            try:
                data = json.loads(data)
            except ValueError as e:
                raise SpecError(f"spec is not valid JSON ({e})") from None
        obj = _keys(data, cls, "spec")
        blocks = obj.pop("blocks", None)
        if not isinstance(blocks, list) or not blocks:
            raise SpecError("spec: blocks must be a non-empty list")
        _required(cls, obj, "spec", skip=("blocks",))
        spec = cls(blocks=tuple(_block_from(b, i) for i, b in enumerate(blocks)), **obj)
        validate(spec)
        return spec


def _block_dict(b: Block) -> dict:
    out = {f.name: getattr(b, f.name) for f in fields(b)}
    out["corpora"] = [list(c) for c in b.corpora]
    out["arms"] = list(b.arms)
    return out


def _keys(data: object, cls: type, what: str) -> dict:
    if not isinstance(data, dict):
        raise SpecError(f"{what}: expected a JSON object")
    known = {f.name for f in fields(cls)}
    unknown = sorted(set(data) - known)
    if unknown:
        raise SpecError(f"{what}: unknown keys {unknown}")
    return dict(data)


def _block_from(data: object, i: int) -> Block:
    obj = _keys(data, Block, f"block {i}")
    corpora = obj.get("corpora")
    if not isinstance(corpora, list) or not all(
            isinstance(c, list) and len(c) == 2 and all(isinstance(x, str) for x in c) for c in corpora):
        raise SpecError(f"block {i}: corpora must be a list of [dataset, split] pairs")
    arms = obj.get("arms")
    if not isinstance(arms, list) or not all(isinstance(a, str) for a in arms):
        raise SpecError(f"block {i}: arms must be a list of strings")
    obj["corpora"] = tuple(tuple(c) for c in corpora)
    obj["arms"] = tuple(arms)
    _required(Block, obj, f"block {i}")
    return Block(**obj)


def _required(cls: type, obj: dict, what: str, skip: Tuple[str, ...] = ()) -> None:
    missing = sorted(f.name for f in fields(cls) if f.name not in obj and f.name not in skip
                     and f.default is MISSING and f.default_factory is MISSING)
    if missing:
        raise SpecError(f"{what}: missing keys {missing}")


def _int(value: object, what: str, low: int, high: Optional[int] = None) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SpecError(f"{what} must be an integer")
    if value < low or (high is not None and value > high):
        raise SpecError(f"{what} must be in [{low}, {high if high is not None else 'inf'}]")


def _str(value: object, what: str, pattern: bool = False) -> None:
    if not isinstance(value, str) or not value:
        raise SpecError(f"{what} must be a non-empty string")
    if pattern and not _NAME.match(value):
        raise SpecError(f"{what} {value!r} may only use letters, digits, '.', '_' and '-'")


def validate(spec: RunSpec) -> None:
    """Check every field; raise SpecError naming the first problem."""
    _str(spec.name, "name", pattern=True)
    _str(spec.stage, "stage", pattern=True)
    if spec.protocol != PROTOCOL:
        raise SpecError(f"protocol must be {PROTOCOL!r}")
    _int(spec.seed, "seed", 0)
    if spec.effort not in EFFORTS:
        raise SpecError(f"effort must be one of {EFFORTS}")
    _int(spec.max_tokens, "max_tokens", 1, 128000)
    _int(spec.tool_cap, "tool_cap", 1)
    _int(spec.warmup_max_tokens, "warmup_max_tokens", 0, 128000)
    _int(spec.keepalive_seconds, "keepalive_seconds", 1, CACHE_LIFETIME - 1)
    _int(spec.max_attempts, "max_attempts", 1)
    _int(spec.max_file_tokens, "max_file_tokens", 1)
    if not isinstance(spec.blocks, tuple) or not spec.blocks:
        raise SpecError("blocks must be a non-empty tuple")
    names = [b.name for b in spec.blocks]
    if len(set(names)) != len(names):
        raise SpecError("block names must be unique")
    for b in spec.blocks:
        what = f"block {b.name!r}"
        _str(b.name, "block name", pattern=True)
        if b.model not in MODELS:
            raise SpecError(f"{what}: unknown model {b.model!r}; known: {sorted(MODELS)}")
        if b.profile != MODELS[b.model] or b.profile not in CACHED or b.profile not in PROFILES:
            raise SpecError(f"{what}: model {b.model} is priced by profile {MODELS[b.model]!r}")
        _int(b.context, f"{what}: context", 1)
        if not b.corpora or len(set(b.corpora)) != len(b.corpora):
            raise SpecError(f"{what}: corpora must be non-empty and unique")
        for c in b.corpora:
            _str(c[0], f"{what}: dataset", pattern=True)
            _str(c[1], f"{what}: split", pattern=True)
        if not b.arms or len(set(b.arms)) != len(b.arms) or not set(b.arms) <= set(ARMS):
            raise SpecError(f"{what}: arms must be unique and from {ARMS}")
        _int(b.questions, f"{what}: questions", 1)
        _int(b.later, f"{what}: later", 0)
        _int(b.long_questions, f"{what}: long_questions", 0, b.questions)
        _int(b.long_later, f"{what}: long_later", 0)
        _int(b.repeat_questions, f"{what}: repeat_questions", 0, b.questions)
        _int(b.repeats, f"{what}: repeats", 1)


# ---------------------------------------------------------------- presets
#
# Every number of the presets is here. Each entry: (model short name, context,
# questions per corpus, later, long_questions, long_later, repeat_questions, repeats).

TRAIN = (("qasper", "train"), ("quality", "train"), ("conditionalqa", "train"))
TEST = (("qasper", "test"), ("quality", "dev"), ("conditionalqa", "dev"))
PRESETS: Dict[str, dict] = {
    "smoke": {
        "corpora": TRAIN, "arms": ARMS,
        "blocks": [("haiku", 50000, 2, 1, 0, 0, 0, 1),
                   ("sonnet", 50000, 2, 1, 0, 0, 0, 1),
                   ("fable", 50000, 2, 1, 0, 0, 0, 1)],
    },
    "calibration": {
        "corpora": TRAIN, "arms": ARMS,
        "blocks": [("haiku", 50000, 200, 1, 0, 0, 0, 1),
                   ("sonnet", 50000, 100, 1, 0, 0, 0, 1),
                   ("fable", 50000, 40, 1, 0, 0, 0, 1)],
    },
    "confirmatory": {
        "corpora": TEST, "arms": ARMS,
        "blocks": [("haiku", 5000, 60, 10, 10, 50, 0, 1),
                   ("haiku", 50000, 60, 10, 10, 50, 20, 3),
                   ("haiku", 150000, 60, 10, 10, 50, 0, 1),
                   ("sonnet", 5000, 40, 10, 0, 50, 0, 1),
                   ("sonnet", 50000, 40, 10, 10, 50, 0, 1),
                   ("sonnet", 150000, 20, 10, 0, 50, 0, 1),
                   ("fable", 50000, 20, 10, 5, 50, 0, 1)],
        # One extra block with its own corpora and arms.
        "extra": [{"name": "haiku-95k", "short": "haiku", "context": 95000,
                   "corpora": (("qasper", "test"),), "arms": ("whole", "nodes"),
                   "questions": 40, "later": 10}],
    },
}


def block_name(short: str, context: int) -> str:
    return f"{short}-{context // 1000}k" if context % 1000 == 0 else f"{short}-{context}"


def preset(name: str, models: Sequence[str] = ("haiku", "sonnet", "fable"),
           run_name: Optional[str] = None, seed: int = 0) -> RunSpec:
    """The named preset, keeping only the blocks of the given models (short names)."""
    if name not in PRESETS:
        raise SpecError(f"unknown preset {name!r}; known: {sorted(PRESETS)}")
    bad = [m for m in models if m not in SHORT]
    if bad or not models:
        raise SpecError(f"unknown models {bad}; known: {sorted(SHORT)}")
    p = PRESETS[name]
    blocks: List[Block] = []
    for short, context, questions, later, long_q, long_later, rep_q, reps in p["blocks"]:
        if short in models:
            model = SHORT[short]
            blocks.append(Block(block_name(short, context), model, MODELS[model], context,
                                tuple(p["corpora"]), tuple(p["arms"]), questions, later,
                                long_q, long_later, rep_q, reps))
    for x in p.get("extra", []):
        if x["short"] in models:
            model = SHORT[x["short"]]
            blocks.append(Block(x["name"], model, MODELS[model], x["context"], tuple(x["corpora"]),
                                tuple(x["arms"]), x["questions"], x["later"]))
    spec = RunSpec(name=run_name or name, stage=name, blocks=tuple(blocks), seed=seed)
    validate(spec)
    return spec
