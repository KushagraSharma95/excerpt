# The plugin as installed: plans and the figures of 17 December

Files of the test that `prereg/addendum-2.md` describes (protocol `cc-2`). Everything here was made on
28 and 29 December 2026, before any session of that test. Nothing in this folder is a result of the test: the plans
say which sessions will run, and the folder `earlier/` holds what the study's two arms gave on the same
questions on 17 December 2026, computed from the export lines of that day in `../cc-study/exports/`.

Session records of the test come later, as export lines, in a folder `exports/` beside these, and the analysis
in `analysis/`.

## Plans

All plans were drawn by `cc plan-installed` with the seed 20261228. The plan's hash is the one that `cc run`
asks for with `--plan-sha256`; `cc check-plan` prints it.

| File | Split | Model | Questions | Arms | Sessions | Plan SHA-256 |
| --- | --- | --- | --- | --- | --- | --- |
| `plans/installed-haiku.plan` | test | claude-haiku-5-5 | 150 | whole, nodes, builtin, plugin, plugin-only | 750 | `27843a63ab8709ffbcecc23410608b865a84a6423da54d033a56ea382c14c486` |
| `plans/sample-sonnet.plan` | test | claude-sonnet-5-5 | 60 | builtin, plugin | 120 | `2cc9b1099d9c92d44519422ecdaaf226a8378baacaf1ed984db20837ec47117b` |
| `plans/sample-opus.plan` | test | claude-opus-5-5 | 60 | builtin, plugin | 120 | `aa0df79a7207520c41e6bd06f052789ce997391793de63a22c4ec59f58ea8a02` |
| `plans/sample-fable.plan` | test | claude-fable-5-2 | 60 | builtin, plugin | 120 | `bc10a9381b0790c6227e54f5d2dd5e5bc110a30a6a5e72b0b580314741c9e43a` |
| `plans/rehearsal-haiku.plan` | train | claude-haiku-5-5 | 6 | whole, nodes, builtin, plugin, plugin-only | 30 | `08e80920c54a2e410680f9b11e461e037bfea324158e9d59eaa971ec3d7767e3` |
| `plans/rehearsal-sonnet.plan` | train | claude-sonnet-5-5 | 3 | builtin, plugin | 6 | `30d51f281f233d93d246da44eb0a18aee1b0d2e8a6acd2e4ba9b3f877c3262b4` |
| `plans/rehearsal-opus.plan` | train | claude-opus-5-5 | 3 | builtin, plugin | 6 | `c5a28fa2c8d9bb51f100d1171be53a9958b3b5d8ee2d24d66a34cfb17d38b804` |
| `plans/rehearsal-fable.plan` | train | claude-fable-5-2 | 3 | builtin, plugin | 6 | `1ebcee417497b1e63c506ae2e6f9f4e9c376d11b227603a3a4169b4eb8e20dd5` |

- **The main part.** The 150 questions are the 60 questions of the study's smaller samples and 90 more,
  30 per size group, drawn from the other 900 questions of the main run by the rule of the addendum.
- **The samples.** The same 60 questions for the three models, in the same order.
- **The rehearsals.** Train questions only. The addendum asks for 5 questions on Haiku and 2 for each further
  model, so a rehearsal runs with `--limit 25` and `--limit 4`: the first 5 of the 6 questions, the first 2
  of the 3.

The commands, from the folder `bench`:

```
python3 -m excerptbench cc plan-installed --base results/cc-study/plans/main.plan --first results/cc-study/plans/secondary-sonnet.plan --per-stratum 50 --seed 20261228 --arms whole nodes builtin plugin plugin-only --model haiku --kind installed --out results/cc-installed/plans/installed-haiku.plan
python3 -m excerptbench cc plan-installed --base results/cc-study/plans/main.plan --first results/cc-study/plans/secondary-sonnet.plan --per-stratum 20 --seed 20261228 --arms builtin plugin --model sonnet --kind installed --out results/cc-installed/plans/sample-sonnet.plan
python3 -m excerptbench cc plan-installed --base results/cc-study/plans/calibration.plan --per-stratum 2 --seed 20261228 --arms whole nodes builtin plugin plugin-only --model haiku --kind rehearsal --out results/cc-installed/plans/rehearsal-haiku.plan
python3 -m excerptbench cc plan-installed --base results/cc-study/plans/calibration.plan --per-stratum 1 --seed 20261228 --arms builtin plugin --model sonnet --kind rehearsal --out results/cc-installed/plans/rehearsal-sonnet.plan
```

For Opus and Fable the second and fourth command take `opus` or `fable` in the three places where they say
`sonnet`.

## The figures of 17 December

`cc earlier` reads the export lines of the earlier run and keeps the questions of a plan. A difference is the
sections arm minus the whole-file arm, as a share of the whole-file arm's mean cost; the interval is 95%, from
10,000 draws of the documents with the seed 20261228.

| Folder | Earlier sessions of | Questions | Sections against whole file | Interval |
| --- | --- | --- | --- | --- |
| `earlier/main-150` | claude-haiku-5-5, main run | the 150 of the main part | -15.91% | -22.14% to -9.62% |
| `earlier/main-60` | claude-haiku-5-5, main run | the 60 of the samples | -14.27% | -25.27% to -2.58% |
| `earlier/sample-sonnet` | claude-sonnet-5-5, its sample | the 60 of the samples | -44.97% | -51.07% to -38.24% |
| `earlier/sample-opus` | claude-opus-5-5, its sample | the 60 of the samples | -34.59% | -43.25% to -24.91% |
| `earlier/sample-fable` | claude-fable-5-2, its sample | the 60 of the samples | -30.21% | -38.47% to -21.16% |

On all 960 questions of the main run the same figure is -25.41% (`../cc-study/review/main/review.md`). The
150 questions of the main part are a less favourable set for the sections arm than the 960 as a whole; the
last section of `prereg/addendum-2.md` says what follows from that.

The commands, from the folder `bench`:

```
python3 -m excerptbench cc earlier --plan results/cc-installed/plans/installed-haiku.plan --export results/cc-study/exports/main.jsonl --ran-on 2026-12-17 --out results/cc-installed/earlier/main-150
python3 -m excerptbench cc earlier --plan results/cc-installed/plans/installed-haiku.plan --subset results/cc-installed/plans/sample-sonnet.plan --export results/cc-study/exports/main.jsonl --ran-on 2026-12-17 --out results/cc-installed/earlier/main-60
python3 -m excerptbench cc earlier --plan results/cc-installed/plans/sample-sonnet.plan --export results/cc-study/exports/secondary-sonnet.jsonl --ran-on 2026-12-17 --out results/cc-installed/earlier/sample-sonnet
```

For Opus and Fable the third command takes `opus` or `fable` in the three places where it says `sonnet`.
