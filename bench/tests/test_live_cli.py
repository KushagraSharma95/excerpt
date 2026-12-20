"""The live command line end to end with the fake client on the synthetic fixtures."""
from __future__ import annotations

import json
import sys

import pytest
from test_live_support import CQA_TRAIN, QASPER_TRAIN, block, filler, of, records

from excerptbench import __main__ as benchmain
from excerptbench import datasets
from excerptbench.live import cli
from excerptbench.live import journal as jn
from excerptbench.live import spec as specs


@pytest.fixture
def setup(tmp_path, data_dir, monkeypatch):
    monkeypatch.setattr(datasets, "load_filler", lambda root: filler(), raising=False)
    spec = specs.RunSpec("cli", "test", (block("h3", corpora=(QASPER_TRAIN, CQA_TRAIN), questions=2, later=1),))
    path = tmp_path / "spec.json"
    path.write_text(spec.to_json() + "\n", encoding="utf-8")
    return tmp_path, data_dir, path


def _main(args, out=None):
    lines = [] if out is None else out
    return cli.main([str(a) for a in args], out=lines.append), lines


def test_spec_writes_a_preset(tmp_path):
    out = tmp_path / "s" / "smoke.json"
    code, lines = _main(["spec", "--preset", "smoke", "--models", "haiku,fable", "--name", "first", "--out", out])
    assert code == 0
    spec = specs.RunSpec.from_json(out.read_text(encoding="utf-8"))
    assert spec == specs.preset("smoke", ["haiku", "fable"], "first")
    assert [b.name for b in spec.blocks] == ["haiku-50k", "fable-50k"]
    assert lines == [f"{out}: 2 blocks, spec sha256 {spec.sha256()}"]
    # through `python -m excerptbench live`
    out2 = tmp_path / "s2.json"
    assert benchmain.main(["live", "spec", "--preset", "smoke", "--models", "haiku,fable", "--name", "first",
                        "--out", str(out2)]) == 0
    assert out2.read_bytes() == out.read_bytes()


def test_spec_errors(tmp_path, capsys):
    code, _ = _main(["spec", "--preset", "smoke", "--models", "opus", "--out", tmp_path / "x.json"])
    assert code == 2 and "unknown models ['opus']" in capsys.readouterr().err
    with pytest.raises(SystemExit) as e:
        _main(["spec", "--preset", "nope", "--out", tmp_path / "x.json"])
    assert e.value.code == 2


def test_prepare_plan_run_resume_status(setup, capsys):
    tmp, data, spec_path = setup
    run = tmp / "run"
    code, lines = _main(["prepare", "--spec", spec_path, "--data", data, "--run", run, "--counts", "estimate"])
    assert code == 0 and lines[-1] == f"{run}: 16 sessions prepared, token counts: estimate"
    assert any("filler cut at line" in x for x in lines)

    code, lines = _main(["plan", "--run", run, "--follow-up", "nodes=0.5", "--workers", "2"])
    assert code == 0
    md = (run / "plan.md").read_text(encoding="utf-8")
    p = json.loads((run / "plan.json").read_text(encoding="utf-8"))
    assert lines == [md]
    assert p["sessions"] == 16 and p["counts"] == "estimate"
    assert p["assumptions"]["follow_up"]["nodes"] == 0.5 and p["assumptions"]["workers"] == 2
    assert set(p["blocks"]["h3"]["arms"]) == {"whole", "nodes", "grep", "index"}
    assert p["total_usd"] == pytest.approx(p["sessions_usd"] + p["warmup_usd"] + p["keepalive_usd_max"])
    assert p["total_usd_x1_5"] == pytest.approx(1.5 * p["total_usd"])
    for arm in ("whole", "nodes", "grep", "index"):
        assert f"| h3 | {arm} | 4 |" in md

    # a cap that stops the run part of the way
    cap = 0.5 * p["total_usd_x1_5"]
    code, lines = _main(["run", "--run", run, "--max-usd", cap, "--client", "fake", "--workers", "2"])
    assert code == 3
    assert any(x.startswith("stopped: budget") for x in lines)
    stop = of(records(run), "run_stop")[0]
    assert stop.reason == "budget" and 0 < stop.sessions_done < 16 and stop.spent_usd <= cap

    code, lines = _main(["run", "--run", run, "--max-usd", 1.0, "--client", "fake", "--workers", "2"])
    assert code == 0 and "stopped: done" in lines
    recs = records(run)
    st = jn.state(recs)
    assert len(st.finished) == 16 and st.invocations == 2
    assert of(recs, "run_start")[1].spent_before == pytest.approx(stop.spent_usd)

    code, lines = _main(["status", "--run", run])
    assert code == 0
    text = lines[0]
    for arm in ("whole", "nodes", "grep", "index"):
        assert f"| h3 | {arm} | 4 | 4 |" in text
    assert "Sessions finished 16 of 16." in text and "Invocations: 2." in text and "Last stop: done." in text
    assert f"Spent ${st.spent_usd:.4f}" in text

    # a third run has nothing to do
    code, lines = _main(["run", "--run", run, "--max-usd", 1.0, "--client", "fake"])
    assert code == 0 and "sessions done 16, left 0; this run: none" in lines


def test_run_refusals(setup, capsys, monkeypatch):
    tmp, data, spec_path = setup
    run = tmp / "run"
    assert _main(["prepare", "--spec", spec_path, "--data", data, "--run", run, "--counts", "estimate"])[0] == 0
    with pytest.raises(SystemExit) as e:  # the cap is mandatory
        _main(["run", "--run", run, "--client", "fake"])
    assert e.value.code == 2
    capsys.readouterr()
    assert _main(["run", "--run", run, "--max-usd", 0, "--client", "fake"])[0] == 2
    assert "--max-usd must be positive" in capsys.readouterr().err
    # estimated counts with the real client: refused before any client is built
    monkeypatch.setitem(sys.modules, "anthropic", None)
    assert _main(["run", "--run", run, "--max-usd", 1])[0] == 2
    assert "prepared with --counts estimate" in capsys.readouterr().err
    # --allow-estimates gets as far as building the client
    assert _main(["run", "--run", run, "--max-usd", 1, "--allow-estimates"])[0] == 2
    assert "the anthropic SDK is not installed" in capsys.readouterr().err
    assert not (run / "journal.jsonl").exists()
    assert _main(["run", "--run", tmp / "nothing", "--max-usd", 1, "--client", "fake"])[0] == 2
    assert "not a prepared run directory" in capsys.readouterr().err
    assert _main(["run", "--run", run, "--max-usd", 1, "--client", "fake", "--blocks", "zz"])[0] == 2
    assert "unknown blocks ['zz']" in capsys.readouterr().err


def test_prepare_refusals(setup, capsys, monkeypatch):
    tmp, data, spec_path = setup
    monkeypatch.setitem(sys.modules, "anthropic", None)
    code, _ = _main(["prepare", "--spec", spec_path, "--data", data, "--run", tmp / "r1"])
    assert code == 2 and "the anthropic SDK is not installed" in capsys.readouterr().err
    monkeypatch.delattr(datasets, "load_filler")
    code, _ = _main(["prepare", "--spec", spec_path, "--data", data, "--run", tmp / "r2", "--counts", "estimate"])
    assert code == 2 and "no datasets.load_filler" in capsys.readouterr().err
    bad = tmp / "bad.json"
    bad.write_text(json.dumps({**json.loads(spec_path.read_text(encoding="utf-8")), "extra": 1}), encoding="utf-8")
    monkeypatch.setattr(datasets, "load_filler", lambda root: filler(), raising=False)
    code, _ = _main(["prepare", "--spec", bad, "--data", data, "--run", tmp / "r3", "--counts", "estimate"])
    assert code == 2 and "unknown keys ['extra']" in capsys.readouterr().err
    code, _ = _main(["prepare", "--spec", spec_path, "--data", tmp / "nodata", "--run", tmp / "r4",
                     "--counts", "estimate"])
    assert code == 2 and "cannot load qasper train" in capsys.readouterr().err


def test_a_missing_key_is_a_one_line_error(setup, capsys, monkeypatch):
    pytest.importorskip("anthropic")
    tmp, data, spec_path = setup
    monkeypatch.delenv("EXCERPTBENCH_ANTHROPIC_API_KEY", raising=False)
    code, _ = _main(["prepare", "--spec", spec_path, "--data", data, "--run", tmp / "r"])
    err = capsys.readouterr().err
    assert code == 2 and err == ("excerptbench live: error: no API key: the environment variable "
                                 "EXCERPTBENCH_ANTHROPIC_API_KEY is not set\n")
