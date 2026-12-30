"""The folder in which a session of protocol cc-2 finds its document as a real file (`files_cwd`).

It holds one thing at a time: the document of the current question, at the
path that the question names (the data set's folder and a file in it).
`Folder.start` wants it empty at the start of a run, `place` writes a
document before a session, and `check` looks at the folder after the session,
however it ended, and takes the document away again. A session that changed
the document or left anything else behind shows in what `check` returns, and
that stops the run.

Only what this module made is ever removed: the document, while it is a
regular file, and its folder, while it is the folder that was made or used
and is empty. No link is followed on the way to either, and whatever else
lies there stays for the user to look at. A regular file named `.DS_Store`,
which the Mac's file browser leaves in a folder, is no change, and a data
set's folder with nothing else in it counts as nothing.

What is said about a change names no file, since the names in the folder
could be the model's.
"""
from __future__ import annotations

import contextlib
import errno
import hashlib
import os
import stat
from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from .guard import IGNORED_IN_SESSION_CWD, GuardError, git_holder

# What can lie in a folder, with the plural.
KINDS = {"file": "files", "folder": "folders", "link": "links", "other entry": "other entries"}
UNREADABLE = "the folder cannot be read"
REPLACED = "the folder was replaced or removed"
Identity = Tuple[int, int]  # device and inode


@dataclass(frozen=True)
class Placed:
    """The document that lies in the folder during a session."""

    path: str  # below the folder: the data set's folder, `/` and the file's name
    sha256: str
    home: Identity  # of the data set's folder


def _raise(e: OSError) -> None:
    raise e


def _mode(path: str) -> int:
    """The mode of what lies at a path, a link not followed; 0 when nothing does."""
    try:
        return os.lstat(path).st_mode
    except OSError:
        return 0


def _identity(path: str) -> Optional[Identity]:
    """Device and inode of a folder, links resolved; None when there is no folder."""
    try:
        info = os.stat(path)
    except OSError:
        return None
    return (info.st_dev, info.st_ino) if stat.S_ISDIR(info.st_mode) else None


def listing(folder: str) -> Dict[str, str]:
    """Everything in a folder, at any depth: the path below it with `/` between the parts, and the kind (a key of
    KINDS). Links are not followed; a regular file of IGNORED_IN_SESSION_CWD is left out. OSError when the folder,
    or a folder in it, cannot be read."""
    out: Dict[str, str] = {}
    for where, folders, files in os.walk(folder, onerror=_raise):
        for name in folders + files:
            path = os.path.join(where, name)
            mode = os.lstat(path).st_mode
            kind = "link" if stat.S_ISLNK(mode) else "folder" if stat.S_ISDIR(mode) else \
                "file" if stat.S_ISREG(mode) else "other entry"
            if kind != "file" or name not in IGNORED_IN_SESSION_CWD:
                out[os.path.relpath(path, folder).replace(os.sep, "/")] = kind
    return out


def counted(kinds: Sequence[str]) -> str:
    """Kinds as text, for example `1 file, 2 links`."""
    count = Counter(kinds)
    return ", ".join(f"{count[k]} {k if count[k] == 1 else many}" for k, many in KINDS.items() if count[k])


def apart(a: str, b: str) -> bool:
    """Whether neither of two folders is the other or lies inside it, links resolved.

    Folders are compared by identity, so that two spellings of a name on a
    disk that ignores case are one folder. A folder that does not exist yet
    is judged by its parents.
    """
    def chain(path: str) -> List[Optional[Identity]]:
        here = os.path.realpath(path)
        out = [_identity(here)]
        while os.path.dirname(here) != here:
            here = os.path.dirname(here)
            out.append(_identity(here))
        return out

    return not any(x is not None and x in chain(y) for x, y in ((_identity(a), b), (_identity(b), a)))


class Folder:
    """`files_cwd` during one run."""

    def __init__(self, path: str, session_cwd: str):
        self.path = path
        self.session_cwd = session_cwd
        self._identity: Optional[Identity] = None  # of the folder itself, from `start` on
        self._homes: List[str] = []  # the names of the data sets' folders
        self._placed: Optional[Placed] = None

    def _at(self, path: str) -> str:
        return os.path.join(self.path, *path.split("/"))

    def _sha256(self, path: str) -> Optional[str]:
        """The SHA-256 of a file's bytes; None when it cannot be read."""
        try:
            with open(self._at(path), "rb") as f:
                return hashlib.sha256(f.read()).hexdigest()
        except OSError:
            return None

    def _entries(self) -> Dict[str, str]:
        """What lies in the folder (`listing`), without the data sets' own folders."""
        return {path: kind for path, kind in listing(self.path).items() if kind != "folder" or path not in self._homes}

    def _remove(self, path: str, home: Optional[Identity]) -> bool:
        """Remove a document and its folder, as far as the module's rule lets them go; whether the document is gone."""
        folder, file = os.path.dirname(self._at(path)), self._at(path)
        if home is None or not stat.S_ISDIR(_mode(folder)) or _identity(folder) != home:
            return False
        with contextlib.suppress(OSError):
            if stat.S_ISREG(_mode(file)):
                os.unlink(file)
        with contextlib.suppress(OSError):
            os.rmdir(folder)  # refused by the system while anything lies in it
        return not _mode(file)

    # -- before a run, and between its sessions

    def start(self, documents: Mapping[str, str]) -> Optional[str]:
        """Make the folder ready for sessions on these documents (path: text).

        GuardError unless it is a folder (made here when it is missing)
        outside every git checkout and apart from `session_cwd` that holds
        nothing. One thing may lie in it, which a killed run leaves: a
        document of these, at its own path and with its exact bytes. It is
        removed, and its path returned.
        """
        self._homes = sorted({path.split("/")[0] for path in documents})
        holder = git_holder(self.path)
        if holder is not None:
            raise GuardError(f"{holder} holds a .git entry; files_cwd must be outside every git checkout")
        if not apart(self.path, self.session_cwd):
            raise GuardError("files_cwd must not be session_cwd, inside it or around it")
        try:
            os.makedirs(self.path, exist_ok=True)
            entries = self._entries()
        except OSError as e:
            raise GuardError(f"cannot use files_cwd {self.path}: {e.strerror or e}") from None
        self._identity = _identity(self.path)
        left = next((path for path, kind in entries.items() if kind == "file" and path in documents
                     and self._sha256(path) == hashlib.sha256(documents[path].encode("utf-8")).hexdigest()), None)
        others = [kind for path, kind in entries.items() if path != left]
        if others:
            raise GuardError(f"files_cwd {self.path} is not empty ({counted(others)}); it must hold nothing when a run "
                             "starts")
        if left is not None and not self._remove(left, _identity(os.path.dirname(self._at(left)))):
            raise GuardError(f"cannot remove {left}, which an earlier run left in files_cwd {self.path}")
        return left

    def strays(self) -> str:
        """What lies in the folder while no session runs, as text; "" when nothing does."""
        if _identity(self.path) != self._identity:
            return REPLACED
        try:
            return counted(list(self._entries().values()))
        except OSError:
            return UNREADABLE

    # -- around a session

    def place(self, path: str, text: str) -> None:
        """Write a document as a new regular file at `path`, in a folder that is made when it is missing. OSError when
        that fails; `check` then takes away what was written."""
        folder, data = os.path.dirname(self._at(path)), text.encode("utf-8")
        with contextlib.suppress(FileExistsError):
            os.mkdir(folder)
        home = _identity(folder)
        if home is None or not stat.S_ISDIR(_mode(folder)):
            raise NotADirectoryError(errno.ENOTDIR, os.strerror(errno.ENOTDIR), folder)
        with open(self._at(path), "xb") as f:
            self._placed = Placed(path, hashlib.sha256(data).hexdigest(), home)
            f.write(data)

    def check(self) -> Tuple[str, ...]:
        """What the session that has just ended left changed, as short phrases; none when the folder holds the
        document alone, byte for byte as `place` wrote it. Then the document is taken away."""
        placed, self._placed = self._placed, None
        if placed is None:
            return ()
        if _identity(self.path) != self._identity:
            return (REPLACED,)
        try:
            entries = self._entries()
        except OSError:
            changes = [UNREADABLE]
        else:
            kind = entries.pop(placed.path, None)
            changes = [] if kind == "file" and self._sha256(placed.path) == placed.sha256 else \
                ["the document was changed" if kind == "file" else "the document was replaced" if kind else
                 "the document was removed"]
            if entries:
                changes.append(f"the folder holds more than the document: {counted(list(entries.values()))}")
        if not self._remove(placed.path, placed.home) and not changes:
            changes.append("the document could not be removed")
        return tuple(changes)
