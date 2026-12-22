"""Every place that holds the version agrees with `excerpt.__version__`."""
import re
from pathlib import Path

from excerpt import __version__

ROOT = Path(__file__).resolve().parent.parent


def written(path, pattern):
    return re.findall(pattern, path.read_text(encoding="utf-8"), re.M)


def test_versions_agree():
    # The package metadata takes the version from the module.
    pyproject = ROOT / "pyproject.toml"
    assert written(pyproject, r"^version = (.*)$") == ['{ attr = "excerpt.__version__" }']
    # The plugin manifests: plugin.json, and marketplace.json if it ever has one.
    manifests = [v for path in ROOT.glob(".*-plugin/*.json")
                 for v in written(path, r'"version"\s*:\s*"(.*?)"')]
    assert manifests and set(manifests) == {__version__}
    # The newest entry of the changelog.
    assert written(ROOT / "CHANGELOG.md", r"^## \[(.*?)\]")[0] == __version__
