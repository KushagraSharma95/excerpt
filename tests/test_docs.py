"""The examples in the documentation run and print what they say they print."""
import doctest
import re
from pathlib import Path

import pytest

import excerpt
from excerpt import api

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")
SECTIONS = {
    "README.md": re.search(r"^## Use from Python\n(.*?)^## ", README, re.M | re.S).group(1),
    "docs/api.md": (ROOT / "docs" / "api.md").read_text(encoding="utf-8"),
}
EXAMPLES = [pytest.param(code, id=f"{name}-{i}") for name, text in SECTIONS.items()
            for i, code in enumerate(re.findall(r"^```python\n(.*?)^```$", text, re.M | re.S), 1)]


@pytest.mark.parametrize("code", EXAMPLES)
def test_example(code, monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    exec(compile(code, "example", "exec"), {"__name__": "__main__"})
    # A comment on a line of its own is what the code above it prints.
    assert capsys.readouterr().out.splitlines() == re.findall(r"^# (.*)$", code, re.M)


def test_docstring_examples(monkeypatch):
    monkeypatch.chdir(ROOT)
    result = doctest.testmod(api, extraglobs={"excerpt": excerpt})
    assert result.attempted and not result.failed


def test_every_public_name_is_described():
    for file, text in SECTIONS.items():
        for name in excerpt.__all__:
            assert f"`{name}" in text, (file, name)
