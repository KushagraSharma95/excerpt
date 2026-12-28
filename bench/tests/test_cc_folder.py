"""The folder that holds a session's document as a real file: `files_cwd` (excerptbench.cc.folder)."""
from __future__ import annotations

import os
import re
import resource
from pathlib import Path

import pytest

from test_cc_support import tree

from excerptbench.cc import folder
from excerptbench.cc.folder import Folder
from excerptbench.cc.guard import GuardError

A, B = "library/lib-a.md", "library/lib-b.md"
TEXTS = {A: "# A\n\nThe harbour library opens at nine.\n", B: "# B\n\nCaf\u00e9 \u2013 open late.\n"}


@pytest.fixture
def home(tmp_path):
    """A folder that `start` has made ready for the documents TEXTS."""
    out = Folder(str(tmp_path / "files"), str(tmp_path / "cwd"))
    assert out.start(TEXTS) is None
    return out


def files(home):
    return tree(Path(home.path))


# ---------------------------------------------------------------- the start of a run

def ready(tmp_path, documents=None):
    return Folder(str(tmp_path / "files"), str(tmp_path / "cwd")).start(TEXTS if documents is None else documents)


def test_a_missing_folder_is_made(tmp_path):
    out = Folder(str(tmp_path / "new" / "files"), str(tmp_path / "cwd"))
    assert out.start(TEXTS) is None and out.strays() == ""
    assert tree(tmp_path) == {"new", "new/files"}


def test_what_counts_as_empty(tmp_path):
    (tmp_path / "files" / "library").mkdir(parents=True)  # the data set's own folder
    (tmp_path / "files" / ".DS_Store").write_text("x")
    (tmp_path / "files" / "library" / ".DS_Store").write_text("x")
    assert ready(tmp_path) is None
    assert tree(tmp_path / "files") == {"library", ".DS_Store", "library/.DS_Store"}  # and it stays


def leave(root, name):
    """Put one thing that must not be there into a folder."""
    make = {
        "a file": lambda: (root / "notes.txt").write_text("x"),
        "a hidden file": lambda: (root / ".notes").write_text("x"),
        "a file below": lambda: ((root / "library").mkdir(), (root / "library" / "x.md").write_text("x")),
        "an empty folder": lambda: (root / "other").mkdir(),
        "a folder in the data set's": lambda: (root / "library" / "deep").mkdir(parents=True),
        "a link": lambda: (root / "l").symlink_to("/etc/hosts"),
        "a link in place of the data set's folder": lambda: (root / "library").symlink_to("/etc"),
        "a dead link": lambda: (root / "l").symlink_to("nowhere"),
        "a pipe": lambda: os.mkfifo(root / "p"),
        "a .DS_Store that is a folder": lambda: (root / ".DS_Store").mkdir(),
        "a .DS_Store that is a link": lambda: (root / ".DS_Store").symlink_to("nowhere"),
        "a planned document with other bytes": lambda: ((root / "library").mkdir(),
                                                        (root / A).write_text(TEXTS[A] + "x")),
        "a planned document cut short": lambda: ((root / "library").mkdir(), (root / A).write_text(TEXTS[A][:-1])),
        "a link at a planned path": lambda: ((root / "library").mkdir(), (root.parent / "copy").write_text(TEXTS[A]),
                                             (root / A).symlink_to(root.parent / "copy")),
        "a folder at a planned path": lambda: (root / A).mkdir(parents=True),
        "two planned documents": lambda: ((root / "library").mkdir(), (root / A).write_text(TEXTS[A]),
                                          (root / B).write_text(TEXTS[B])),
        "a planned document's bytes elsewhere": lambda: (root / "lib-a.md").write_text(TEXTS[A]),
        "a planned document beside a file": lambda: ((root / "library").mkdir(), (root / A).write_text(TEXTS[A]),
                                                     (root / "notes.txt").write_text("x")),
    }
    if name is None:
        return list(make)
    make[name]()


FOUND = {"an empty folder": "1 folder", "a folder in the data set's": "1 folder", "a link": "1 link",
         "a dead link": "1 link", "a link in place of the data set's folder": "1 link", "a pipe": "1 other entry",
         "a .DS_Store that is a folder": "1 folder", "a .DS_Store that is a link": "1 link",
         "a link at a planned path": "1 link", "a folder at a planned path": "1 folder"}


@pytest.mark.parametrize("name", leave(None, None))
def test_a_folder_that_is_not_empty_is_refused_and_left_alone(tmp_path, name):
    (tmp_path / "files").mkdir()
    leave(tmp_path / "files", name)
    before = tree(tmp_path)
    with pytest.raises(GuardError) as e:
        ready(tmp_path)
    assert f"files_cwd {tmp_path / 'files'} is not empty ({FOUND.get(name, '1 file')}); it must hold nothing" \
        in str(e.value)
    assert tree(tmp_path) == before


@pytest.mark.parametrize("path", [A, B])
def test_the_document_that_a_killed_run_left_is_removed(tmp_path, path):
    (tmp_path / "files" / "library").mkdir(parents=True)
    (tmp_path / "files" / path).write_text(TEXTS[path], encoding="utf-8")
    assert ready(tmp_path) == path
    assert tree(tmp_path / "files") == set()


def test_a_leftover_that_cannot_be_removed(tmp_path, monkeypatch):
    (tmp_path / "files" / "library").mkdir(parents=True)
    (tmp_path / "files" / A).write_text(TEXTS[A], encoding="utf-8")

    def refused(_path):
        raise PermissionError("no")

    monkeypatch.setattr(os, "unlink", refused)
    with pytest.raises(GuardError, match="cannot remove library/lib-a.md, which an earlier run left in files_cwd"):
        ready(tmp_path)


def test_a_folder_inside_a_git_checkout_is_refused(tmp_path):
    (tmp_path / ".git").write_text("gitdir: elsewhere")
    with pytest.raises(GuardError, match=re.escape(f"{tmp_path.resolve()} holds a .git entry; files_cwd must be")):
        ready(tmp_path)
    assert not (tmp_path / "files").exists()


@pytest.mark.parametrize("mine, theirs", [("x", "x"), ("x/y", "x"), ("x", "x/y"), ("x/y/z", "x"), ("link", "x"),
                                          ("x", "link"), ("link/y", "x"), ("x/y", "link"), ("x", "link/y")])
def test_a_folder_that_touches_session_cwd_is_refused(tmp_path, mine, theirs):
    (tmp_path / "x").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "x")
    with pytest.raises(GuardError, match="files_cwd must not be session_cwd, inside it or around it"):
        Folder(str(tmp_path / mine), str(tmp_path / theirs)).start(TEXTS)
    assert not folder.apart(str(tmp_path / mine), str(tmp_path / theirs))


def test_folders_side_by_side_are_apart(tmp_path):
    for name in ("x", "xy", "z"):
        (tmp_path / name).mkdir()
    for a, b in (("x", "xy"), ("xy", "x"), ("x", "new"), ("new", "x"), ("x/new", "z"), ("new/a", "new/b")):
        assert folder.apart(str(tmp_path / a), str(tmp_path / b))


@pytest.mark.parametrize("path", ["file", "file/files"])
def test_a_path_that_can_be_no_folder(tmp_path, path):
    (tmp_path / "file").write_text("x")
    with pytest.raises(GuardError, match="cannot use files_cwd"):
        Folder(str(tmp_path / path), str(tmp_path / "cwd")).start(TEXTS)


# ---------------------------------------------------------------- around a session

def test_a_document_comes_and_goes(home):
    for path, text in TEXTS.items():
        home.place(path, text)
        assert files(home) == {"library", path}
        with open(os.path.join(home.path, path), "rb") as f:
            assert f.read() == text.encode("utf-8")
        assert not os.path.islink(os.path.join(home.path, path))
        assert home.check() == () and files(home) == set() and home.strays() == ""
    assert home.check() == ()  # no session, nothing to check


def test_the_same_bytes_are_no_change(home, tmp_path):
    home.place(A, TEXTS[A])
    (tmp_path / "files" / A).write_text(TEXTS[A], encoding="utf-8")
    (tmp_path / "files" / ".DS_Store").write_text("x")
    (tmp_path / "files" / "library" / ".DS_Store").write_text("x")
    assert home.check() == ()
    assert files(home) == {".DS_Store", "library", "library/.DS_Store"}  # the folder is not empty, so it stays
    assert home.strays() == ""
    home.place(B, TEXTS[B])  # and serves the next session
    assert home.check() == ()


def alter(root, name):
    """Something that a session could do to the folder; without a name: all of them with what `check` says."""
    doc = root / A

    def moved():
        (root / "library").rename(root.parent / "gone")
        (root / "library").mkdir()
        doc.write_text(TEXTS[A], encoding="utf-8")

    more = "the folder holds more than the document: "
    cases = {
        "appended": (lambda: doc.write_text(TEXTS[A] + "x"), ("the document was changed",), set()),
        "emptied": (lambda: doc.write_text(""), ("the document was changed",), set()),
        "removed": (doc.unlink, ("the document was removed",), set()),
        "renamed": (lambda: doc.rename(root / "library" / "x.md"), ("the document was removed", more + "1 file"),
                    {"library", "library/x.md"}),
        "a link to a copy": (lambda: (doc.rename(root.parent / "copy"), doc.symlink_to(root.parent / "copy")),
                             ("the document was replaced",), {"library", A}),
        "a folder": (lambda: (doc.unlink(), doc.mkdir()), ("the document was replaced",), {"library", A}),
        "a pipe": (lambda: (doc.unlink(), os.mkfifo(doc)), ("the document was replaced",), {"library", A}),
        "a note": (lambda: (root / "notes.txt").write_text("x"), (more + "1 file",), {"notes.txt"}),
        "a note beside it": (lambda: (root / "library" / ".n").write_text("x"), (more + "1 file",),
                             {"library", "library/.n"}),
        "many things": (lambda: ((root / "a" / "b").mkdir(parents=True), (root / "a" / "b" / "c").write_text("x"),
                                 (root / "a" / "d").write_text("x"), (root / "l").symlink_to("/"),
                                 os.mkfifo(root / "p")),
                        (more + "2 files, 2 folders, 1 link, 1 other entry",),
                        {"a", "a/b", "a/b/c", "a/d", "l", "p"}),
        "changed and a note": (lambda: (doc.write_text("y"), (root / "n").write_text("x")),
                               ("the document was changed", more + "1 file"), {"n"}),
        "another folder of that name": (moved, ("the document could not be removed",), {"library", A}),
        "the data set's folder is a link": (lambda: ((root / "library").rename(root.parent / "gone"),
                                                     (root / "library").symlink_to(root.parent / "gone")),
                                            ("the document was removed", more + "1 link"), {"library"}),
    }
    if name is None:
        return list(cases)
    act, says, left = cases[name]
    act()
    return says, left


@pytest.mark.parametrize("name", alter(Path("unused"), None))
def test_what_a_session_changed(home, tmp_path, name):
    home.place(A, TEXTS[A])
    says, left = alter(tmp_path / "files", name)
    assert home.check() == says
    assert files(home) == left  # the document goes where it can; whatever else lies there stays
    if name in ("a link to a copy", "the data set's folder is a link", "another folder of that name"):
        outside = tmp_path / "copy" if name == "a link to a copy" else tmp_path / "gone" / "lib-a.md"
        assert outside.read_text(encoding="utf-8") == TEXTS[A]  # nothing is removed through a link
    assert bool(home.strays()) is bool(left)


@pytest.mark.parametrize("by", ["nothing", "a folder", "a link"])
def test_a_folder_that_was_replaced(home, tmp_path, by):
    home.place(A, TEXTS[A])
    (tmp_path / "files").rename(tmp_path / "elsewhere")
    if by == "a folder":
        (tmp_path / "files" / "library").mkdir(parents=True)
        (tmp_path / "files" / A).write_text(TEXTS[A], encoding="utf-8")
    elif by == "a link":
        (tmp_path / "files").symlink_to("/etc")
    assert home.check() == (folder.REPLACED,) and home.strays() == folder.REPLACED
    if by == "a folder":
        assert files(home) == {"library", A}
    assert (tmp_path / "elsewhere" / A).exists()


def test_a_folder_that_cannot_be_read(home, monkeypatch):
    home.place(A, TEXTS[A])

    def unreadable(_folder):
        raise PermissionError("no")

    monkeypatch.setattr(folder, "listing", unreadable)
    assert home.check() == (folder.UNREADABLE,) and home.strays() == folder.UNREADABLE
    assert files(home) == set()  # its own document is taken away all the same


def test_nothing_is_written_over_or_through_what_lies_there(home, tmp_path):
    (tmp_path / "files" / "library").mkdir()
    (tmp_path / "files" / A).write_text("mine")
    with pytest.raises(FileExistsError):
        home.place(A, TEXTS[A])
    assert home.check() == () and (tmp_path / "files" / A).read_text() == "mine"
    (tmp_path / "files" / A).unlink()
    (tmp_path / "files" / "library").rmdir()
    (tmp_path / "away").mkdir()
    (tmp_path / "files" / "library").symlink_to(tmp_path / "away")
    with pytest.raises(NotADirectoryError):
        home.place(A, TEXTS[A])
    assert home.check() == () and tree(tmp_path / "away") == set()


def test_a_document_that_could_not_be_written_to_the_end(home):
    """As on a full disk: `place` fails, and `check` takes away what there is of the file."""
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (10, hard))
    try:
        with pytest.raises(OSError):
            home.place(A, TEXTS[A])
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
    assert files(home) == {"library", A}
    assert home.check() == ("the document was changed",) and files(home) == set()
    with pytest.raises(UnicodeEncodeError):
        home.place(A, "\ud800")
    assert home.check() == () and files(home) == set()


def test_the_words_for_a_count():
    assert folder.counted([]) == ""
    assert folder.counted(["link", "file", "file", "other entry", "other entry", "folder"]) == \
        "2 files, 1 folder, 1 link, 2 other entries"
