"""Fetch stage: download the datasets, check pinned SHA-256 digests, extract safely.

This is the only module that uses the network, and only when `run` is called.
Layout written under the data directory:

  qasper/qasper-train-dev-v0.3.tgz and, extracted from it,
  qasper/qasper-train-v0.3.json, qasper/qasper-dev-v0.3.json, qasper/README.md
  conditionalqa/v1_0/documents.json, train.json, dev.json
"""
from __future__ import annotations

import hashlib
import tarfile
import urllib.request
from pathlib import Path, PurePosixPath
from typing import Callable, Dict, Tuple

QASPER_URL = "https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-train-dev-v0.3.tgz"
CQA_URL = "https://raw.githubusercontent.com/haitian-sun/ConditionalQA/master/v1_0/{}"

# Digests of the files as downloaded on 2026-12-12.
QASPER_TGZ: Tuple[str, str] = (
    "qasper-train-dev-v0.3.tgz", "a28fdf966db827bcee3d873107d6b6669864fb7ca8fbf73a192f5e39191bdb5a")
QASPER_FILES: Dict[str, str] = {
    "qasper-train-v0.3.json": "9458bfe76074a8fa8d1685af02bcc73537aa6d338ad20591dfaff1946bc88bf4",
    "qasper-dev-v0.3.json": "2ae7ee62a65b1c4225791c70de80c2aad4e8998cf1fd4f09a53103db4f21af93",
    "README.md": "199ab78533b6155efd0af39614e61fb24c1d5ef6d907a5990dede570fd629b75",
}
CQA_FILES: Dict[str, str] = {
    "documents.json": "1c977c1b14738b9ce1e53336c5abf3b3de34b72ee24985e7de6d8fae30856c59",
    "train.json": "2976f448bad58efd747c5b7b4127fb3ad7a4834f760e9022c06a86536618bc2d",
    "dev.json": "a06cfe3e8b3ffe04f2652a2dbd912b647eb4448b724585c891539344b02fb7c7",
}
MAX_BYTES = 256 * 2 ** 20  # no expected file comes close

Opener = Callable[..., object]


class FetchError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _has(path: Path, digest: str) -> bool:
    return path.is_file() and not path.is_symlink() and sha256(path) == digest


def _write_checked(stream, dest: Path, digest: str, what: str) -> None:
    """Copy a stream to dest through a temporary file, keeping it only if the digest matches."""
    tmp = dest.with_name(dest.name + ".part")
    total = 0
    with open(tmp, "wb") as f:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            total += len(chunk)
            if total > MAX_BYTES:
                f.close()
                tmp.unlink()
                raise FetchError(f"{what} is larger than expected")
            f.write(chunk)
    if sha256(tmp) != digest:
        tmp.unlink()
        raise FetchError(f"{what} does not match its pinned SHA-256 digest")
    tmp.replace(dest)


def download(url: str, dest: Path, digest: str, opener: Opener = urllib.request.urlopen) -> bool:
    """Download url to dest unless dest already has the digest. True if it downloaded."""
    if _has(dest, digest):
        return False
    with opener(url, timeout=120) as resp:
        _write_checked(resp, dest, digest, url)
    return True


def extract(tgz: Path, dest: Path, expected: Dict[str, str]) -> None:
    """Extract exactly the expected regular files, checking each digest.

    The archive is refused if any member is not one of the expected names,
    is not a regular file (links, directories, devices), has an absolute
    path or `..`, or appears twice.
    """
    with tarfile.open(tgz, "r:gz") as tar:
        members = tar.getmembers()
        names = [m.name for m in members]
        for m in members:
            parts = PurePosixPath(m.name).parts
            if m.name.startswith(("/", "\\")) or ".." in parts or "\\" in m.name:
                raise FetchError(f"unsafe path in archive: {m.name!r}")
            if not m.isreg():
                raise FetchError(f"not a regular file in archive: {m.name!r}")
            if m.name not in expected or names.count(m.name) > 1:
                raise FetchError(f"unexpected member in archive: {m.name!r}")
            if m.size > MAX_BYTES:
                raise FetchError(f"member too large: {m.name!r}")
        missing = sorted(set(expected) - set(names))
        if missing:
            raise FetchError(f"archive lacks {missing}")
        for m in members:
            stream = tar.extractfile(m)
            if stream is None:
                raise FetchError(f"cannot read {m.name!r}")
            with stream:
                _write_checked(stream, dest / m.name, expected[m.name], m.name)


def run(data: Path, opener: Opener = urllib.request.urlopen, log: Callable[[str], None] = print) -> None:
    qasper = Path(data) / "qasper"
    cqa = Path(data) / "conditionalqa" / "v1_0"
    qasper.mkdir(parents=True, exist_ok=True)
    cqa.mkdir(parents=True, exist_ok=True)
    tgz = qasper / QASPER_TGZ[0]
    log(("downloaded " if download(QASPER_URL, tgz, QASPER_TGZ[1], opener) else "have ") + str(tgz))
    if all(_has(qasper / n, d) for n, d in QASPER_FILES.items()):
        log(f"have {len(QASPER_FILES)} extracted files in {qasper}")
    else:
        extract(tgz, qasper, QASPER_FILES)
        log(f"extracted {len(QASPER_FILES)} files into {qasper}")
    for name, digest in CQA_FILES.items():
        dest = cqa / name
        log(("downloaded " if download(CQA_URL.format(name), dest, digest, opener) else "have ") + str(dest))
