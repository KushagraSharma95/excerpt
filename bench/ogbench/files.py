"""Deterministic JSON output: sorted keys, rounded floats, no timestamps."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Iterable, Iterator, List


def clean(obj: object) -> object:
    """Round floats to six significant digits; infinite values become None."""
    if isinstance(obj, float):
        return None if math.isinf(obj) or math.isnan(obj) else float(f"{obj:.6g}")
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    return obj


def dumps(obj: object, indent: int = 1) -> str:
    return json.dumps(clean(obj), indent=indent, sort_keys=True, ensure_ascii=False)


def _compact(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False)


def write_json(path: Path, obj: dict) -> None:
    """A JSON object, with each list of records written one record per line."""
    parts = []
    for key in sorted(obj):
        value = clean(obj[key])
        if isinstance(value, list) and value and all(isinstance(x, dict) for x in value):
            body = ",\n".join("  " + _compact(x) for x in value)
            parts.append(f" {_compact(key)}: [\n{body}\n ]")
        else:
            parts.append(f" {_compact(key)}: " + dumps(value).replace("\n", "\n "))
    Path(path).write_text("{\n" + ",\n".join(parts) + "\n}\n", encoding="utf-8")


def read_json(path: Path) -> object:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_jsonl(path: Path, rows: Iterable[dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(clean(row), sort_keys=True, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> Iterator[dict]:
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def mean(xs: List[float]) -> float:
    return math.fsum(xs) / len(xs) if xs else float("nan")
