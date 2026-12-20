"""Bootstrap of the workspace tool server: `python -I serve.py --session FILE`.

The agent starts this file in isolated mode, where nothing but the standard
library is importable. It puts `<repo>/bench` and `<repo>/src`, found from
its own location (`bench/excerptbench/cc/serve.py`), at the front of `sys.path`
and runs `excerptbench.cc.server.main`. It works from a plain checkout without
installation. It is the only module of the package that touches `sys.path`
(the agent stand-in, `fake_claude.py`, does the same for itself).
"""
from __future__ import annotations

import os
import sys


def bench_paths() -> list:
    """`<repo>/bench` and `<repo>/src`, from this file's location."""
    bench = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return [bench, os.path.join(os.path.dirname(bench), "src")]


def main() -> int:
    sys.path[:0] = bench_paths()
    from excerptbench.cc import server
    return server.main(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
