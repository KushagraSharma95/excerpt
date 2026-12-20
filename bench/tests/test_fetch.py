"""Fetching without a network: a fake opener serves bytes, archives are built here."""
from __future__ import annotations

import hashlib
import io
import tarfile
from pathlib import Path
from typing import Dict, List, Tuple

import pytest

from conftest import write_live_data
from excerptbench import datasets as ds
from excerptbench import fetch


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def tgz(path: Path, members: List[Tuple[str, str, bytes]]) -> Path:
    """Members are (name, kind, data) with kind file, dir, symlink or hardlink."""
    with tarfile.open(path, "w:gz") as tar:
        for name, kind, data in members:
            info = tarfile.TarInfo(name)
            if kind == "file":
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
                continue
            info.type = {"dir": tarfile.DIRTYPE, "symlink": tarfile.SYMTYPE,
                         "hardlink": tarfile.LNKTYPE}[kind]
            info.linkname = "a.json"
            tar.addfile(info)
    return path


GOOD = [("a.json", "file", b"[1]"), ("README.md", "file", b"read me")]
EXPECTED = {"a.json": sha(b"[1]"), "README.md": sha(b"read me")}


def test_extract_writes_exactly_the_expected_files(tmp_path: Path):
    out = tmp_path / "out"
    out.mkdir()
    fetch.extract(tgz(tmp_path / "x.tgz", GOOD), out, EXPECTED)
    assert sorted(p.name for p in out.iterdir()) == ["README.md", "a.json"]
    assert (out / "a.json").read_bytes() == b"[1]"


@pytest.mark.parametrize("bad", [
    [("/abs.json", "file", b"x")],
    [("../a.json", "file", b"[1]")],
    [("sub/../../a.json", "file", b"[1]")],
    [("a.json", "symlink", b"")],
    [("a.json", "hardlink", b"")],
    [("a.json", "dir", b"")],
    [("extra.json", "file", b"x")],
    [("a.json", "file", b"[1]")],  # duplicate of the good member
])
def test_extract_refuses_unsafe_or_unexpected_members(tmp_path: Path, bad):
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(fetch.FetchError):
        fetch.extract(tgz(tmp_path / "x.tgz", GOOD + bad), out, EXPECTED)
    assert list(out.iterdir()) == []


def test_extract_refuses_missing_members_and_wrong_digests(tmp_path: Path):
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(fetch.FetchError):
        fetch.extract(tgz(tmp_path / "x.tgz", GOOD[:1]), out, EXPECTED)
    with pytest.raises(fetch.FetchError):
        fetch.extract(tgz(tmp_path / "y.tgz", GOOD), out, dict(EXPECTED, **{"a.json": sha(b"[2]")}))
    assert not (out / "a.json").exists() and not (out / "a.json.part").exists()


def opener_for(files: Dict[str, bytes], calls: List[str]):
    def opener(url: str, timeout: float = 0):
        calls.append(url)
        return io.BytesIO(files[url])
    return opener


def test_download_verifies_and_skips_what_it_has(tmp_path: Path):
    calls: List[str] = []
    opener = opener_for({"https://h/f": b"data"}, calls)
    dest = tmp_path / "f"
    assert fetch.download("https://h/f", dest, sha(b"data"), opener) is True
    assert fetch.download("https://h/f", dest, sha(b"data"), opener) is False
    assert calls == ["https://h/f"] and dest.read_bytes() == b"data"
    with pytest.raises(fetch.FetchError):
        fetch.download("https://h/f", tmp_path / "g", sha(b"other"), opener)
    assert not (tmp_path / "g").exists() and not (tmp_path / "g.part").exists()


def serve_everything(tmp_path: Path, monkeypatch) -> Dict[str, bytes]:
    """Synthetic bytes for every URL `run` fetches, with the pins set to their digests."""
    src = write_live_data(tmp_path / "src")
    qfiles = {n: (src / "qasper" / n).read_bytes() for n in ("qasper-train-v0.3.json", "qasper-dev-v0.3.json")}
    qfiles["README.md"] = b"synthetic"
    archive = tgz(tmp_path / "q.tgz", [(n, "file", b) for n, b in qfiles.items()]).read_bytes()
    cfiles = {n: (src / "conditionalqa" / "v1_0" / n).read_bytes()
              for n in ("documents.json", "train.json", "dev.json")}
    monkeypatch.setattr(fetch, "QASPER_TGZ", ("qasper-train-dev-v0.3.tgz", sha(archive)))
    monkeypatch.setattr(fetch, "QASPER_FILES", {n: sha(b) for n, b in qfiles.items()})
    monkeypatch.setattr(fetch, "CQA_FILES", {n: sha(b) for n, b in cfiles.items()})
    served = {fetch.QASPER_URL: archive}
    served.update({fetch.CQA_URL.format(n): b for n, b in cfiles.items()})
    test_json = (src / "qasper" / "qasper-test-v0.3.json").read_bytes()
    test_archive = tgz(tmp_path / "t.tgz", [
        ("qasper-test-v0.3.json", "file", test_json),
        ("qasper_evaluator.py", "file", b"raise SystemExit(1)\n"),
        ("README-test.md", "file", b"synthetic")]).read_bytes()
    monkeypatch.setattr(fetch, "QASPER_TEST_TGZ", ("qasper-test-and-evaluator-v0.3.tgz", sha(test_archive)))
    monkeypatch.setattr(fetch, "QASPER_TEST_FILES", {"qasper-test-v0.3.json": sha(test_json)})
    served[fetch.QASPER_TEST_URL] = test_archive
    quality = {n: (src / "quality" / n).read_bytes() for n in fetch.QUALITY_FILES}
    monkeypatch.setattr(fetch, "QUALITY_FILES", {n: sha(b) for n, b in quality.items()})
    served.update({fetch.QUALITY_URL.format(n): b for n, b in quality.items()})
    filler = {n: (src / "filler" / "cpython-3.12.0" / n).read_bytes() for n in fetch.FILLER_FILES}
    monkeypatch.setattr(fetch, "FILLER_FILES", {n: sha(b) for n, b in filler.items()})
    served.update({fetch.FILLER_URL.format(n): b for n, b in filler.items()})
    return served


def test_run_creates_the_layout_the_loaders_read(tmp_path: Path, monkeypatch):
    served = serve_everything(tmp_path, monkeypatch)
    calls: List[str] = []
    root = tmp_path / "fetched"
    fetch.run(root, opener_for(served, calls), log=lambda _: None)
    assert calls[:4] == [fetch.QASPER_URL] + [fetch.CQA_URL.format(n) for n in fetch.CQA_FILES]
    assert len(calls) == 4 + 1 + 2 + 16 and sorted(calls) == sorted(served)
    for dataset in ds.DATASETS:
        for split in ds.SPLITS:
            assert ds.load(dataset, root, split).questions
    for dataset, splits in ds.LIVE_SPLITS.items():
        for split in splits:
            assert ds.load(dataset, root, split).questions
    assert [name for name, _ in ds.load_filler(root)] == list(ds.FILLER)
    # Only the test JSON comes out of the test archive: not the evaluator, not its README.
    assert sorted(p.name for p in (root / "qasper").iterdir()) == [
        "README.md", "qasper-dev-v0.3.json", "qasper-test-and-evaluator-v0.3.tgz", "qasper-test-v0.3.json",
        "qasper-train-dev-v0.3.tgz", "qasper-train-v0.3.json"]
    assert sorted(p.name for p in (root / "quality").iterdir()) == sorted(fetch.QUALITY_FILES)
    fetch.run(root, opener_for(served, calls), log=lambda _: None)
    assert len(calls) == 23  # everything was already there


def test_pinned_digests_cover_every_file():
    assert set(fetch.QASPER_FILES) == {"qasper-train-v0.3.json", "qasper-dev-v0.3.json", "README.md"}
    assert set(fetch.CQA_FILES) == {"documents.json", "train.json", "dev.json"}
    digests = [fetch.QASPER_TGZ[1]] + list(fetch.QASPER_FILES.values()) + list(fetch.CQA_FILES.values())
    assert all(len(d) == 64 and int(d, 16) >= 0 for d in digests)


def test_download_refuses_oversized_files_and_leaves_no_part(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(fetch, "MAX_BYTES", 3)
    calls: List[str] = []
    with pytest.raises(fetch.FetchError, match="larger than expected"):
        fetch.download("https://h/f", tmp_path / "f", sha(b"data"), opener_for({"https://h/f": b"data"}, calls))
    assert list(tmp_path.iterdir()) == []


def test_a_leftover_part_link_is_replaced_not_followed(tmp_path: Path):
    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"keep me")
    data = tmp_path / "data"
    data.mkdir()
    (data / "f.part").symlink_to(outside)
    calls: List[str] = []
    assert fetch.download("https://h/f", data / "f", sha(b"data"), opener_for({"https://h/f": b"data"}, calls))
    assert outside.read_bytes() == b"keep me"
    assert (data / "f").read_bytes() == b"data" and not (data / "f").is_symlink()
    assert sorted(p.name for p in data.iterdir()) == ["f"]


def test_a_failing_stream_leaves_no_part(tmp_path: Path):
    class Broken(io.BytesIO):
        def read(self, n=-1):
            if self.tell():
                raise ConnectionResetError("cut off")
            return super().read(2)

    def opener(url, timeout=0):
        return Broken(b"data")

    with pytest.raises(ConnectionResetError):
        fetch.download("https://h/f", tmp_path / "f", sha(b"data"), opener)
    assert list(tmp_path.iterdir()) == []


def test_a_linked_destination_does_not_count_as_present(tmp_path: Path):
    real = tmp_path / "real"
    real.write_bytes(b"data")
    (tmp_path / "link").symlink_to(real)
    assert fetch._has(real, sha(b"data")) and not fetch._has(tmp_path / "link", sha(b"data"))
    assert not fetch._has(real, sha(b"other")) and not fetch._has(tmp_path / "none", sha(b"data"))


@pytest.mark.parametrize("members", [
    [("a.json", "symlink", b""), ("README.md", "file", b"read me")],  # a link as the only a.json
    [("a.json", "hardlink", b""), ("README.md", "file", b"read me")],
    [("a.json", "file", b"[1]"), ("sub\\README.md", "file", b"read me")],
])
def test_extract_refuses_links_and_backslashes_even_with_expected_names(tmp_path: Path, members):
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(fetch.FetchError):
        fetch.extract(tgz(tmp_path / "x.tgz", members), out, EXPECTED)
    assert list(out.iterdir()) == []


def test_extract_refuses_oversized_members(tmp_path: Path, monkeypatch):
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(fetch, "MAX_BYTES", 5)
    with pytest.raises(fetch.FetchError, match="too large"):
        fetch.extract(tgz(tmp_path / "x.tgz", GOOD), out, EXPECTED)
    assert list(out.iterdir()) == []


# ---------------------------------------------------------------- the live study's sets

TEST_MEMBERS = [("t.json", "file", b"{}"), ("evaluator.py", "file", b"raise SystemExit(1)\n"),
                ("README-test.md", "file", b"read me")]
SKIP = ("evaluator.py", "README-test.md")


def test_extract_takes_only_the_expected_member_and_leaves_the_skipped_ones(tmp_path: Path):
    out = tmp_path / "out"
    out.mkdir()
    fetch.extract(tgz(tmp_path / "x.tgz", TEST_MEMBERS), out, {"t.json": sha(b"{}")}, SKIP)
    assert sorted(p.name for p in out.iterdir()) == ["t.json"]
    # A skipped member may also be absent.
    fetch.extract(tgz(tmp_path / "y.tgz", TEST_MEMBERS[:1]), out, {"t.json": sha(b"{}")}, SKIP)
    assert sorted(p.name for p in out.iterdir()) == ["t.json"]


@pytest.mark.parametrize("bad", [
    [("other.py", "file", b"x")],  # neither expected nor skipped
    [("evaluator.py", "file", b"again")],  # a skipped member twice
    [("../evaluator.py", "file", b"x")],
    [("sub/evaluator.py", "file", b"x")],
])
def test_extract_with_a_skip_list_still_refuses_other_members(tmp_path: Path, bad):
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(fetch.FetchError):
        fetch.extract(tgz(tmp_path / "x.tgz", TEST_MEMBERS + bad), out, {"t.json": sha(b"{}")}, SKIP)
    assert list(out.iterdir()) == []


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "dir"])
def test_skipped_members_must_be_regular_files_too(tmp_path: Path, kind: str):
    out = tmp_path / "out"
    out.mkdir()
    members = TEST_MEMBERS[:2] + [("README-test.md", kind, b"")]
    with pytest.raises(fetch.FetchError, match="not a regular file"):
        fetch.extract(tgz(tmp_path / "x.tgz", members), out, {"t.json": sha(b"{}")}, SKIP)
    assert list(out.iterdir()) == []


def test_extract_refuses_an_oversized_skipped_member(tmp_path: Path, monkeypatch):
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(fetch, "MAX_BYTES", 10)  # t.json fits, the evaluator does not
    with pytest.raises(fetch.FetchError, match="too large: 'evaluator.py'"):
        fetch.extract(tgz(tmp_path / "x.tgz", TEST_MEMBERS), out, {"t.json": sha(b"{}")}, SKIP)
    assert list(out.iterdir()) == []


@pytest.mark.parametrize("target", ["test archive", "test member", "quality", "filler"])
def test_run_keeps_no_live_file_that_does_not_match_its_pin(tmp_path: Path, monkeypatch, target: str):
    served = serve_everything(tmp_path, monkeypatch)
    root = tmp_path / "fetched"
    if target == "test archive":
        served[fetch.QASPER_TEST_URL] += b"\0"
        gone = [root / "qasper" / n for n in ("qasper-test-and-evaluator-v0.3.tgz", "qasper-test-v0.3.json")]
    elif target == "test member":
        monkeypatch.setattr(fetch, "QASPER_TEST_FILES", {"qasper-test-v0.3.json": sha(b"other")})
        gone = [root / "qasper" / "qasper-test-v0.3.json"]
    elif target == "quality":
        served[fetch.QUALITY_URL.format("QuALITY.v1.0.1.htmlstripped.dev")] = b"{}\n"
        gone = [root / "quality" / "QuALITY.v1.0.1.htmlstripped.dev"]
    else:
        served[fetch.FILLER_URL.format("Lib/enum.py")] = b"changed = True\n"
        gone = [root / "filler" / "cpython-3.12.0" / "Lib" / "enum.py"]
    with pytest.raises(fetch.FetchError, match="does not match its pinned SHA-256 digest"):
        fetch.run(root, opener_for(served, []), log=lambda _: None)
    for path in gone:
        assert not path.exists() and not path.with_name(path.name + ".part").exists()
    assert not list(root.rglob("*.part"))
    for dataset in ds.DATASETS:  # what the pilot reads was fetched first and stays
        for split in ds.SPLITS:
            assert ds.load(dataset, root, split).questions


def test_run_refuses_an_oversized_live_file(tmp_path: Path, monkeypatch):
    served = serve_everything(tmp_path, monkeypatch)
    root = tmp_path / "fetched"
    fetch.run(root, opener_for(served, []), log=lambda _: None)
    dev = root / "quality" / "QuALITY.v1.0.1.htmlstripped.dev"
    dev.unlink()
    monkeypatch.setattr(fetch, "MAX_BYTES", 10)  # only the missing file is downloaded again
    calls: List[str] = []
    with pytest.raises(fetch.FetchError, match="larger than expected"):
        fetch.run(root, opener_for(served, calls), log=lambda _: None)
    assert calls == [fetch.QUALITY_URL.format(dev.name)]
    assert not dev.exists() and not list(root.rglob("*.part"))


def test_pinned_names_order_and_urls_of_the_live_files():
    assert fetch.QASPER_TEST_URL == (
        "https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-test-and-evaluator-v0.3.tgz")
    assert fetch.QASPER_TEST_TGZ[0] == "qasper-test-and-evaluator-v0.3.tgz"
    assert set(fetch.QASPER_TEST_FILES) == {"qasper-test-v0.3.json"}
    assert fetch.QASPER_TEST_SKIP == ("qasper_evaluator.py", "README-test.md")
    assert [fetch.QUALITY_URL.format(n) for n in fetch.QUALITY_FILES] == [
        "https://raw.githubusercontent.com/nyu-mll/quality/main/data/v1.0.1/QuALITY.v1.0.1.htmlstripped.train",
        "https://raw.githubusercontent.com/nyu-mll/quality/main/data/v1.0.1/QuALITY.v1.0.1.htmlstripped.dev"]
    assert [ds.QUALITY_FILE.format(s) for s in ds.LIVE_SPLITS["quality"]] == list(fetch.QUALITY_FILES)
    assert list(fetch.FILLER_FILES) == list(ds.FILLER) == [
        "Lib/argparse.py", "Lib/dataclasses.py", "Lib/difflib.py", "Lib/enum.py", "Lib/inspect.py",
        "Lib/statistics.py", "Lib/textwrap.py", "Lib/typing.py", "Lib/pathlib.py", "Lib/shutil.py",
        "Lib/subprocess.py", "Lib/tarfile.py", "Lib/logging/__init__.py", "Lib/collections/__init__.py",
        "Lib/_pydecimal.py", "Lib/unittest/mock.py"]
    assert fetch.FILLER_URL.format("Lib/enum.py") == (
        "https://raw.githubusercontent.com/python/cpython/v3.12.0/Lib/enum.py")
    digests = ([fetch.QASPER_TEST_TGZ[1]] + list(fetch.QASPER_TEST_FILES.values())
               + list(fetch.QUALITY_FILES.values()) + list(fetch.FILLER_FILES.values()))
    assert all(len(d) == 64 and int(d, 16) >= 0 for d in digests)
    assert len(set(digests)) == len(digests)
