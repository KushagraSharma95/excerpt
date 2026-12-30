# The plugin as installed: plans and the figures of 17 December

Files of the test that `prereg/addendum-2.md` describes (protocol `cc-2`). Everything here was made on
28 and 29 December 2026, before any session of that test on a train question or a test question. Nothing in this
folder is a result of the test: the plans say which sessions will run, the folder `earlier/` holds what the
study's two arms gave on the same questions on 17 December 2026, computed from the export lines of that day in
`../cc-study/exports/`, and the folder `lists/` holds what a session's first line named when the lists of the
guard were first made on the Mac.

Session records of the test come later, as export lines, in a folder `exports/` beside these, and the analysis
in `analysis/`.

## Plans

All plans were drawn by `cc plan-installed` with the seed 20261228. The plan's hash is the one that `cc run`
asks for with `--plan-sha256`; `cc check-plan` prints it.

| File | Split | Model | Questions | Arms | Sessions | Plan SHA-256 |
| --- | --- | --- | --- | --- | --- | --- |
| `plans/installed-haiku.plan` | test | claude-haiku-5-5 | 150 | whole, nodes, builtin, plugin, plugin-only | 750 | `27843a63ab8709ffbcecc23410608b865a84a6423da54d033a56ea382c14c486` |
| `plans/installed-haiku-960.plan` | test | claude-haiku-5-5 | 960 | whole, nodes, builtin, plugin, plugin-only | 4800 | `ae8c3c857c971407ce26521472afbab270806ef560b859ba933ed7dc099427a0` |
| `plans/sample-sonnet.plan` | test | claude-sonnet-5-5 | 60 | builtin, plugin | 120 | `2cc9b1099d9c92d44519422ecdaaf226a8378baacaf1ed984db20837ec47117b` |
| `plans/sample-opus.plan` | test | claude-opus-5-5 | 60 | builtin, plugin | 120 | `aa0df79a7207520c41e6bd06f052789ce997391793de63a22c4ec59f58ea8a02` |
| `plans/sample-fable.plan` | test | claude-fable-5-2 | 60 | builtin, plugin | 120 | `bc10a9381b0790c6227e54f5d2dd5e5bc110a30a6a5e72b0b580314741c9e43a` |
| `plans/rehearsal-haiku.plan` | train | claude-haiku-5-5 | 6 | whole, nodes, builtin, plugin, plugin-only | 30 | `08e80920c54a2e410680f9b11e461e037bfea324158e9d59eaa971ec3d7767e3` |
| `plans/rehearsal-sonnet.plan` | train | claude-sonnet-5-5 | 3 | builtin, plugin | 6 | `30d51f281f233d93d246da44eb0a18aee1b0d2e8a6acd2e4ba9b3f877c3262b4` |
| `plans/rehearsal-opus.plan` | train | claude-opus-5-5 | 3 | builtin, plugin | 6 | `c5a28fa2c8d9bb51f100d1171be53a9958b3b5d8ee2d24d66a34cfb17d38b804` |
| `plans/rehearsal-fable.plan` | train | claude-fable-5-2 | 3 | builtin, plugin | 6 | `1ebcee417497b1e63c506ae2e6f9f4e9c376d11b227603a3a4169b4eb8e20dd5` |

- **The main part** runs `installed-haiku-960.plan`: all 960 questions of the main run of 17 December, by the
  author's decision that note 10 of the addendum records. No question is drawn, since 320 per size group is all
  there are; the seed only sets the order of the questions and of the arms.
- **The plan as signed,** `installed-haiku.plan`, is not run by itself. Its 150 questions are the 60 questions
  of the study's smaller samples and 90 more, 30 per size group, drawn from the other 900 questions of the
  main run by the rule of the addendum. They are among the 960 and are reported as a subset. The order of the
  arms within a question is the same in both plans.
- **The samples.** The same 60 questions for the three models, in the same order.
- **The rehearsals.** Train questions only. The addendum asks for 5 questions on Haiku and 2 for each further
  model, so a rehearsal runs with `--limit 25` and `--limit 4`: the first 5 of the 6 questions, the first 2
  of the 3.

The commands, from the folder `bench`:

```
python3 -m excerptbench cc plan-installed --base results/cc-study/plans/main.plan --first results/cc-study/plans/secondary-sonnet.plan --per-stratum 50 --seed 20261228 --arms whole nodes builtin plugin plugin-only --model haiku --kind installed --out results/cc-installed/plans/installed-haiku.plan
python3 -m excerptbench cc plan-installed --base results/cc-study/plans/main.plan --per-stratum 320 --seed 20261228 --arms whole nodes builtin plugin plugin-only --model haiku --kind installed --out results/cc-installed/plans/installed-haiku-960.plan
python3 -m excerptbench cc plan-installed --base results/cc-study/plans/main.plan --first results/cc-study/plans/secondary-sonnet.plan --per-stratum 20 --seed 20261228 --arms builtin plugin --model sonnet --kind installed --out results/cc-installed/plans/sample-sonnet.plan
python3 -m excerptbench cc plan-installed --base results/cc-study/plans/calibration.plan --per-stratum 2 --seed 20261228 --arms whole nodes builtin plugin plugin-only --model haiku --kind rehearsal --out results/cc-installed/plans/rehearsal-haiku.plan
python3 -m excerptbench cc plan-installed --base results/cc-study/plans/calibration.plan --per-stratum 1 --seed 20261228 --arms builtin plugin --model sonnet --kind rehearsal --out results/cc-installed/plans/rehearsal-sonnet.plan
```

For Opus and Fable the third and fifth command take `opus` or `fable` in the three places where they say
`sonnet`.

## The figures of 17 December

`cc earlier` reads the export lines of the earlier run and keeps the questions of a plan. A difference is the
sections arm minus the whole-file arm, as a share of the whole-file arm's mean cost; the interval is 95%, from
10,000 draws of the documents with the seed 20261228.

| Folder | Earlier sessions of | Questions | Sections against whole file | Interval |
| --- | --- | --- | --- | --- |
| `earlier/main-960` | claude-haiku-5-5, main run | all 960 of the main part | -25.41% | -27.75% to -23.07% |
| `earlier/main-960-150` | claude-haiku-5-5, main run | the 150 of the plan as signed, as a subset of the 960 | -15.91% | -22.14% to -9.62% |
| `earlier/main-960-60` | claude-haiku-5-5, main run | the 60 of the samples, as a subset of the 960 | -14.27% | -25.27% to -2.58% |
| `earlier/main-150` | claude-haiku-5-5, main run | the 150 of the plan as signed | -15.91% | -22.14% to -9.62% |
| `earlier/main-60` | claude-haiku-5-5, main run | the 60 of the samples, as a subset of the 150 | -14.27% | -25.27% to -2.58% |
| `earlier/sample-sonnet` | claude-sonnet-5-5, its sample | the 60 of the samples | -44.97% | -51.07% to -38.24% |
| `earlier/sample-opus` | claude-opus-5-5, its sample | the 60 of the samples | -34.59% | -43.25% to -24.91% |
| `earlier/sample-fable` | claude-fable-5-2, its sample | the 60 of the samples | -30.21% | -38.47% to -21.16% |

The figure for all 960 questions is also in `../cc-study/review/main/review.md`. The 150 questions of the plan
as signed are a less favourable set for the sections arm than the 960 as a whole; notes 9 and 10 in the last
section of `prereg/addendum-2.md` say what followed from that. The two records of a subset of the 960 hold the
same figures as the records of the plan as signed: they are the same questions of the same run, and differ only
in the plan that they name.

The commands, from the folder `bench`:

```
python3 -m excerptbench cc earlier --plan results/cc-installed/plans/installed-haiku.plan --export results/cc-study/exports/main.jsonl --ran-on 2026-12-17 --out results/cc-installed/earlier/main-150
python3 -m excerptbench cc earlier --plan results/cc-installed/plans/installed-haiku.plan --subset results/cc-installed/plans/sample-sonnet.plan --export results/cc-study/exports/main.jsonl --ran-on 2026-12-17 --out results/cc-installed/earlier/main-60
python3 -m excerptbench cc earlier --plan results/cc-installed/plans/sample-sonnet.plan --export results/cc-study/exports/secondary-sonnet.jsonl --ran-on 2026-12-17 --out results/cc-installed/earlier/sample-sonnet
python3 -m excerptbench cc earlier --plan results/cc-installed/plans/installed-haiku-960.plan --export results/cc-study/exports/main.jsonl --ran-on 2026-12-17 --out results/cc-installed/earlier/main-960
python3 -m excerptbench cc earlier --plan results/cc-installed/plans/installed-haiku-960.plan --subset results/cc-installed/plans/installed-haiku.plan --export results/cc-study/exports/main.jsonl --ran-on 2026-12-17 --out results/cc-installed/earlier/main-960-150
python3 -m excerptbench cc earlier --plan results/cc-installed/plans/installed-haiku-960.plan --subset results/cc-installed/plans/sample-sonnet.plan --export results/cc-study/exports/main.jsonl --ran-on 2026-12-17 --out results/cc-installed/earlier/main-960-60
```

For Opus and Fable the third command takes `opus` or `fable` in the three places where it says `sonnet`.

## The lists first made on the Mac

`lists/mac-first.json` is the file that `cc lists` wrote on the author's Mac on 29 December 2026 at 06:09, Dublin
time, with Claude Code 2.1.358 under the subscription sign-in: the tools, plugins and servers that a session's
first line named in each arm, and how many skills, slash commands and helper agents. The command ran twice and
wrote the same file both times. The copy here was written out from what that step printed; its SHA-256 is the
one that the Mac gave for its own file, `37011b72a885a08f92b34899bd042d4fe76e0dd3a3dc9551708cd397d432fb07`.

No run uses this file, and none could: it names two problems. `builtin` and `plugin` listed the tool
`mcp__claude-code-remote__list_events`, which is neither an arm's own nor built in by its name. Note 11 in the
last section of `prereg/addendum-2.md` says what the tool is taken to be and what was changed: both arms now
pass `--disallowedTools` with that name. The lists that the runs use are made again with the option. They come
with the rehearsal, in a folder `rehearsal/` beside these.

The command, from the folder `bench`, with the configuration of the run and a file to write:

```
python3 -m excerptbench cc lists --config CONFIG --arms whole nodes builtin plugin plugin-only --out FILE
```

## The rehearsals

`rehearsal/` holds what the rehearsals of 29 December 2026 on the author's Mac wrote: the lists that the runs
use, and the export lines of the sessions on train questions. Note 12 in the last section of
`prereg/addendum-2.md` says what they showed. The export lines are no results: `cc compare` marks such a file
as a rehearsal and writes no sentence for it.

| File | What it is | SHA-256 |
| --- | --- | --- |
| `rehearsal/lists-haiku.json` | The lists of the five arms, made at 07:58, Dublin time, with the option of note 11. The main part runs with them | `7b5cd9da22f2c725222a84be1e576327d840e68a907c8cb34b51327a4000f0ee` |
| `rehearsal/haiku.jsonl` | 25 sessions on Haiku: five train questions in the five arms | `7ae510985f62312d65661f33a7a919186fa82f4163b2513eb69965b600f5e609` |
| `rehearsal/lists-sonnet.json` | The lists of arms 3 and 4 for Sonnet, made at 08:08 | `308b9092e714901df821fd917be85595fef268b43e0245dd06cb1334e4d013c1` |
| `rehearsal/sonnet.jsonl` | 4 sessions on Sonnet: two train questions in arms 3 and 4 | `2f077f9ccbeffdf1d5c5aa4828c1739203cafb15e192aa0ee422cee1f393f2dc` |
| `rehearsal/lists-opus.json` | The lists of arms 3 and 4 for Opus, made at 08:09 | `8627bec4c6912da42c12d9279a4f3c6f513601af1d81989d51fb36a8ffd97986` |
| `rehearsal/opus.jsonl` | 4 sessions on Opus: two train questions in arms 3 and 4 | `5ee9d97713b1ec5c5936d4981b68a8b476e4ea47e5d0aa5e68d1c7cad1d0954e` |

Each lists file was written twice in a row and was the same both times. There is no rehearsal on Fable yet:
its run stopped at the weekly ceiling before its first session on a train question (note 12).

The commands of a rehearsal, from the folder `bench`: the lists as above, then the run on the rehearsal plan of
the model and the export. `N` is 25 for Haiku and 4 for the other models, and `USD` is 1 and 3:

```
python3 -m excerptbench cc run --config CONFIG --plan results/cc-installed/plans/rehearsal-MODEL.plan --data DATA --run-dir DIR --lists LISTS --stop-at-utilization 0.40 --stop-at-usd USD --limit N
python3 -m excerptbench cc export --run-dir DIR --out results/cc-installed/rehearsal/MODEL.jsonl
```
