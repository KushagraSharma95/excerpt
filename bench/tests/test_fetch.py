"""Fetching without a network: a fake opener serves bytes, archives are built here."""
from __future__ import annotations

import hashlib
import io
import tarfile
from pathlib import Path
from typing import Dict, List, Tuple

import pytest

from conftest import write_data
from ogbench import datasets as ds
from ogbench import fetch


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


def test_run_creates_the_layout_the_loaders_read(tmp_path: Path, monkeypatch):
    src = write_data(tmp_path / "src")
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
    calls: List[str] = []
    root = tmp_path / "fetched"
    fetch.run(root, opener_for(served, calls), log=lambda _: None)
    assert len(calls) == 4
    for dataset in ds.DATASETS:
        for split in ds.SPLITS:
            assert ds.load(dataset, root, split).questions
    fetch.run(root, opener_for(served, calls), log=lambda _: None)
    assert len(calls) == 4  # everything was already there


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
