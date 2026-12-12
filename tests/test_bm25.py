"""BM25 scores and rankings do not depend on the per-process string hash seed."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"

# The first two texts hold the same four query terms, each found in these two
# texts only, at swapped counts, and have equal lengths, so their scores are
# equal in exact arithmetic. In floating point the sum depends on the order in
# which the terms are added, and so does which of the two ranks first.
TEXTS = ["apple basil basil cedar dill dill", "apple apple basil cedar cedar dill",
         "elder fig grape", "hazel ivy juniper"]
QUERY = "apple basil cedar dill"
CODE = (
    "import json, sys\n"
    "from objectgraph.text import BM25\n"
    "bm = BM25(json.loads(sys.argv[1]))\n"
    "print(json.dumps([bm.scores(sys.argv[2]), bm.top(sys.argv[2], bm.n)]))\n"
)


def test_scores_and_ranking_repeat_across_hash_seeds():
    outputs = set()
    for seed in range(1, 9):
        env = dict(os.environ, PYTHONHASHSEED=str(seed), PYTHONPATH=str(SRC))
        outputs.add(subprocess.run([sys.executable, "-c", CODE, json.dumps(TEXTS), QUERY],
                                   env=env, capture_output=True, text=True, check=True).stdout)
    assert len(outputs) == 1
    scores, top = json.loads(outputs.pop())
    assert abs(scores[0] - scores[1]) <= 1e-12 * scores[0] and sorted(top) == [0, 1]
