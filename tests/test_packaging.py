"""What pyproject.toml promises to pip."""
import re
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def pyproject():
    tomllib = pytest.importorskip("tomllib")  # new in Python 3.11
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_name(pyproject):
    # PyPI refuses the name `excerpt`. The import, the commands and the plugin have it.
    assert pyproject["project"]["name"] == "excerpt-md"
    for file in ("README.md", "docs/api.md"):
        text = (ROOT / file).read_text(encoding="utf-8")
        assert "pip install excerpt-md" in text and "pip install excerpt\n" not in text


def test_commands(pyproject):
    scripts = pyproject["project"]["scripts"]
    assert scripts == {"excerpt": "excerpt.cli:main", "excerpt-mcp": "excerpt.mcp_server:main"}
    for target in scripts.values():
        module, function = target.split(":")
        assert callable(getattr(import_module(module), function))


def test_python_and_license(pyproject):
    assert pyproject["project"]["requires-python"] == ">=3.9"
    assert pyproject["project"]["license"] == "Apache-2.0"


def test_typing_marker_is_shipped(pyproject):
    assert "py.typed" in pyproject["tool"]["setuptools"]["package-data"]["excerpt"]
    assert (ROOT / "src" / "excerpt" / "py.typed").is_file()


def test_setuptools_floor(pyproject):
    # The first setuptools that takes the license as an SPDX expression is 77.
    floor, = [re.fullmatch(r"setuptools>=(\d+)[\d.]*", requirement)
              for requirement in pyproject["build-system"]["requires"]]
    assert int(floor.group(1)) >= 77
