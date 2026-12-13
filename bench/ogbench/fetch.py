"""Fetch stage: download the datasets, check pinned SHA-256 digests, extract safely.

This is the only module that uses the network, and only when `run` is called.
Layout written under the data directory:

  qasper/qasper-train-dev-v0.3.tgz and, extracted from it,
  qasper/qasper-train-v0.3.json, qasper/qasper-dev-v0.3.json, qasper/README.md
  conditionalqa/v1_0/documents.json, train.json, dev.json
  qasper/qasper-test-and-evaluator-v0.3.tgz and, extracted from it,
  qasper/qasper-test-v0.3.json only (the evaluator script and README-test.md stay in the archive)
  quality/QuALITY.v1.0.1.htmlstripped.train, quality/QuALITY.v1.0.1.htmlstripped.dev
  filler/cpython-3.12.0/Lib/... (the files of FILLER_FILES, as text, never imported or run)

The files of the offline pilot come first, so a failure later leaves them in place.
"""
from __future__ import annotations

import os
import tarfile
import urllib.request
from pathlib import Path, PurePosixPath
from typing import Callable, Dict, Sequence, Tuple

from .files import sha256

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

# The live study's sets. Digests of the files as downloaded on 2026-12-13.
QASPER_TEST_URL = "https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-test-and-evaluator-v0.3.tgz"
QUALITY_URL = "https://raw.githubusercontent.com/nyu-mll/quality/main/data/v1.0.1/{}"
FILLER_URL = "https://raw.githubusercontent.com/python/cpython/v3.12.0/{}"
QASPER_TEST_TGZ: Tuple[str, str] = (  # 3,865,061 bytes
    "qasper-test-and-evaluator-v0.3.tgz", "72a52a41193e2838b8074f80ac074b94f956b84886c36a61c58a7df4171bdd72")
QASPER_TEST_FILES: Dict[str, str] = {
    "qasper-test-v0.3.json": "6e29ad410e6e39aa1936017fb965b30a20eb2e7751997f55b97c9d281aa884e5",
}
# Members of the test archive that may be present but are never extracted.
QASPER_TEST_SKIP: Tuple[str, ...] = ("qasper_evaluator.py", "README-test.md")
QUALITY_FILES: Dict[str, str] = {
    "QuALITY.v1.0.1.htmlstripped.train": "4011e9952d5395beb8ff7637b963481a400630c1bbe2f40dc0d83f5d59f926ed",
    "QuALITY.v1.0.1.htmlstripped.dev": "99852d874994078e4b4112b71ceca4dd35aa3a24ff6d3a35c051be25295b4fef",
}
# CPython source files used as fixed background text, in the order of datasets.FILLER.
FILLER_FILES: Dict[str, str] = {
    "Lib/argparse.py": "97e4748d9dd71994c979ddd3245bc84a209cf18e683a6c5a663886224f01d752",
    "Lib/dataclasses.py": "35f052e9b71a18e9189e61d3453587d2d0b210bcf7f6be36bc3b134650a92f40",
    "Lib/difflib.py": "0c6afc23568d55b3e9ac914f9c5361e3033e778aa5b58d3cc82835fc5c638679",
    "Lib/enum.py": "9e9f85eb4e80c1ce36725e246d045dd3944582636220294135a67436077f993d",
    "Lib/inspect.py": "2cc3b3e41032cd523110607a7d7cad966106e58d0a4dc5869b20185a097213ad",
    "Lib/statistics.py": "b9ef01a757de37e9fbf13d32beeb9530c8271582cabec4998226dcb7e0613cd0",
    "Lib/textwrap.py": "62867e40cdea6669b361f72af4d7daf0359f207c92cbeddfc7c7506397c1f31c",
    "Lib/typing.py": "652cc3084eb22100e1152e99a071bcf73d46b0443f9c81652ce0ec6181212975",
    "Lib/pathlib.py": "b48c9afd06eaf5b60ed3a0be4232fd3e3a72564e10c84d03b7ba388e0b703199",
    "Lib/shutil.py": "bd74ca8ed9605633975e0c7f9570575619f3c97dc6c8be956a8ee5e77c970b89",
    "Lib/subprocess.py": "2ff641d58f8696496e8718538cd96cd7afcd503ae271fb23da22422b3aee9fc7",
    "Lib/tarfile.py": "b29d6a0b0e9d9554db1eca916752c4eb34121dba9b852f39a77da8909144a576",
    "Lib/logging/__init__.py": "c246c90b76621840a71d59360039b713544d351fde5c9ac4994dbf42d304fe55",
    "Lib/collections/__init__.py": "d298975e5069d5944316e45d80fa68b495baccba504eb877a5ca3b0200c2b4a8",
    "Lib/_pydecimal.py": "c7108f0dc0beedb245daede78c9be602a64d47d3fb988e166e0474aa5bf317ea",
    "Lib/unittest/mock.py": "95ff8bcee28a785f84ab7df968cafe0bc630023e8b17d24b98a7ec1b9176a747",
}
MAX_BYTES = 256 * 2 ** 20  # no expected file comes close: the largest is 31,969,387 bytes

Opener = Callable[..., object]


class FetchError(RuntimeError):
    pass


def _has(path: Path, digest: str) -> bool:
    return path.is_file() and not path.is_symlink() and sha256(path) == digest


def _write_checked(stream, dest: Path, digest: str, what: str) -> None:
    """Copy a stream to dest through a temporary file, keeping it only if the digest matches.

    The temporary `.part` file is created afresh: a leftover file or link of
    that name is removed first (a link is removed, never followed), and the
    new file is opened exclusively, without following links. It is removed
    on any failure.
    """
    tmp = dest.with_name(dest.name + ".part")
    if tmp.is_symlink() or tmp.exists():
        tmp.unlink()
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(tmp, flags, 0o644)
    try:
        total = 0
        with os.fdopen(fd, "wb") as f:
            for chunk in iter(lambda: stream.read(1 << 20), b""):
                total += len(chunk)
                if total > MAX_BYTES:
                    raise FetchError(f"{what} is larger than expected")
                f.write(chunk)
        if sha256(tmp) != digest:
            raise FetchError(f"{what} does not match its pinned SHA-256 digest")
        tmp.replace(dest)
    except BaseException:
        if tmp.is_symlink() or tmp.exists():
            tmp.unlink()
        raise


def download(url: str, dest: Path, digest: str, opener: Opener = urllib.request.urlopen) -> bool:
    """Download url to dest unless dest already has the digest. True if it downloaded."""
    if _has(dest, digest):
        return False
    with opener(url, timeout=120) as resp:
        _write_checked(resp, dest, digest, url)
    return True


def extract(tgz: Path, dest: Path, expected: Dict[str, str], skip: Sequence[str] = ()) -> None:
    """Extract exactly the expected regular files, checking each digest.

    The archive is refused if any member is not one of the expected names
    or of the names in `skip`, is not a regular file (links, directories,
    devices), has an absolute path or `..`, or appears twice. Members named
    in `skip` pass the same checks and are never extracted.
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
            if (m.name not in expected and m.name not in skip) or names.count(m.name) > 1:
                raise FetchError(f"unexpected member in archive: {m.name!r}")
            if m.size > MAX_BYTES:
                raise FetchError(f"member too large: {m.name!r}")
        missing = sorted(set(expected) - set(names))
        if missing:
            raise FetchError(f"archive lacks {missing}")
        for m in members:
            if m.name not in expected:
                continue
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
    _run_live(Path(data), opener, log)


def _run_live(data: Path, opener: Opener, log: Callable[[str], None]) -> None:
    """The live study's sets: the QASPER test split, QuALITY and the filler files."""
    qasper = data / "qasper"
    qasper.mkdir(parents=True, exist_ok=True)
    tgz = qasper / QASPER_TEST_TGZ[0]
    log(("downloaded " if download(QASPER_TEST_URL, tgz, QASPER_TEST_TGZ[1], opener) else "have ") + str(tgz))
    names = ", ".join(QASPER_TEST_FILES)
    if all(_has(qasper / n, d) for n, d in QASPER_TEST_FILES.items()):
        log(f"have {names} in {qasper}")
    else:
        extract(tgz, qasper, QASPER_TEST_FILES, QASPER_TEST_SKIP)
        log(f"extracted {names} into {qasper}")
    quality = data / "quality"
    quality.mkdir(parents=True, exist_ok=True)
    for name, digest in QUALITY_FILES.items():
        dest = quality / name
        got = download(QUALITY_URL.format(name), dest, digest, opener)
        log(("downloaded " if got else "have ") + str(dest))
    filler = data / "filler" / "cpython-3.12.0"
    for name, digest in FILLER_FILES.items():
        dest = filler / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        got = download(FILLER_URL.format(name), dest, digest, opener)
        log(("downloaded " if got else "have ") + str(dest))
