# Contributing

## Set up

```sh
git clone https://github.com/KushagraSharma95/excerpt
cd excerpt
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pre-commit install
```

After this, `git commit` runs the hooks on the files you changed, and `git push`
runs them again together with the tests. Keep the virtual environment active when
you push. The first run is slow, because it downloads and builds the tools.
The hooks need Python 3.11 or newer. The library itself supports 3.9.

This command runs every check on all files, the tests included:

```sh
pre-commit run --all-files --hook-stage pre-push
```

## What the hooks check

The hooks are common open-source tools. `.pre-commit-config.yaml` lists them.

| Hook | What it finds |
| --- | --- |
| `trailing-whitespace`, `end-of-file-fixer`, `mixed-line-ending` | Spaces at the end of a line, a missing last newline, line endings other than LF. These hooks correct the file. Add it again and commit. |
| `check-yaml`, `check-toml`, `check-json` | Files that cannot be parsed. |
| `check-merge-conflict`, `check-case-conflict` | Conflict markers, and names that differ only in case. |
| `check-added-large-files` | Files over 500 KB. |
| `check-executables-have-shebangs` | Executable files without a `#!` line. |
| `debug-statements` | Debugger imports and `breakpoint()`. |
| `detect-private-key`, `gitleaks` | Private keys, passwords and tokens. Before a push, `gitleaks` reads every commit of the branch. |
| `ruff-check` | Likely bugs, unused code, import order, long lines and missing docstrings. |
| `codespell` | Common spelling mistakes. |
| `actionlint`, `zizmor` | Errors and security problems in the workflows. `actionlint` checks the shell code of `run:` steps only when `shellcheck` is installed. CI has it. |
| `pytest` | Failing tests. It runs before a push only. |

If `gitleaks` reports something that is not a secret, add the fingerprint that it
prints to `.gitleaksignore`, but without the commit id at the start: `file:rule:line`.
A squash or rebase merge changes commit ids. If it is a real secret, revoke it. Deleting
it in a later commit is not enough, because it stays in the history.

`zizmor` runs offline, so it cannot tell whether a pinned action is the version that its
comment names. When a pin changes, the reviewer compares it with the output of
`git ls-remote --tags https://github.com/<owner>/<repo>`.

## Style

The project follows
[Google's Python style guide](https://google.github.io/styleguide/pyguide.html).
Ruff checks a part of it, with the settings in `pyproject.toml`. The reviewer
checks the rest. The project differs from the guide in these points:

- A line may have 100 characters. The guide allows 80.
- There is no automatic formatter. Saved benchmark results depend on several
  modules byte for byte, so do not reformat existing files.
- Modules import names, as in `from .model import Document`, and in each group of
  imports the `import x` lines come before the `from x import y` lines. The guide
  imports modules only, and sorts both kinds of line together.
- Files that are older than these checks have exceptions, listed for each file in
  `pyproject.toml`. A new file has none. Tests need no docstrings.

## Pull requests

Every change to `main` comes through a pull request.

- Give it one purpose and keep it small. About 100 changed lines are easy to
  review. 1,000 are usually too many.
- The first line says what changes, as an instruction: "Add a limit to the index".
  The text below it says why.
- Add or change tests in the same pull request. If behaviour changes, update
  `CHANGELOG.md` and the documentation.
- Do not change the frozen benchmark files in `bench/prereg/` and `bench/results/`.

Reviews follow
[Google's published code review guide](https://google.github.io/eng-practices/review/).
A change is ready when it clearly improves the code, even if it is not perfect.
The reviewer reads every line and asks:

- **Design:** Does the change belong here, and do its parts fit together?
- **Function:** Does it do what it should, also in unusual cases?
- **Complexity:** Is there a simpler way? Does it solve only today's problem?
- **Tests:** Would they fail if the code were wrong?
- **Naming:** Does each name say what the thing is or does?
- **Comments:** Do they explain why the code is as it is?
- **Style:** Does the code follow the rules above?
- **Documentation:** Do the README, `docs/` and the changelog still hold?

A remark that starts with "Nit:" is optional. The author may resolve it without a
change.

## What has to pass before a merge

For each pull request, `test.yml` runs the tests on every supported Python version,
runs the hooks on all files, and builds and installs the package. The job
`all-checks` succeeds only if all of these succeed. CodeQL also looks for security
problems, but its result is not required.

`.github/rulesets/main.json` holds the rule for `main`: a pull request, a passed
`all-checks`, every conversation resolved, no force push and no deletion. It asks for
no approval, because there is one maintainer and GitHub does not let authors approve
their own pull requests. The rule applies once the owner has imported the file in the
repository's settings, under Rules.

## Release

1. In a pull request, set the version in `src/excerpt/__init__.py`,
   `.claude-plugin/plugin.json` and `docs/api.md`, and write the date in
   `CHANGELOG.md`: `## [X.Y.Z] - YYYY-MM-DD`. The tests fail if the versions differ.
2. After the merge, tag that commit on `main` with `vX.Y.Z`, by a pushed tag or on
   GitHub's release page.

The tag starts `publish.yml`. It runs `test.yml` again, checks that the tagged commit is on
`main`, compares the tag with the version and the changelog, and builds the package. Then
it publishes to PyPI by trusted publishing, which needs no stored token, and adds the built
files to the GitHub Release. If the tag has no release yet, it creates one with this
version's section of the changelog. PyPI knows the workflow by the file name `publish.yml`
and the environment `pypi`, so do not rename them.

If a run fails after the upload to PyPI, use "Re-run failed jobs", never "Re-run all jobs".
The second one builds the files again. They differ, and PyPI refuses them.
