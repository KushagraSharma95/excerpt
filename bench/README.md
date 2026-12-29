# excerpt-bench

Renamed in December 2026: [Earlier name](../README.md#earlier-name) lists the old names, which the frozen records keep.

`excerptbench` is an offline benchmark for one question: when an agent needs something
from a file, is it cheaper under prompt caching to read the whole file or only part
of it, and how much of the needed text does each way deliver? It calls the
excerpt engine for parsing, search and rendering. It makes no model calls.

## What it measures

- **Evidence recall** of deterministic readers on two question answering datasets
  whose annotators marked the evidence: QASPER (papers) and ConditionalQA (public
  service pages). A reader hits when its output contains every evidence unit of at
  least one annotator. As a sensitivity check, a lenient rule counts a hit when at
  least one unit of one annotator was delivered. Tokens delivered, the tokens of the
  file's own text the delivery covers, and the share of the file are recorded too.
- **Predicted cost** of ten reading policies under prompt caching, from a per-call
  billing ledger and closed forms. The tests prove the two equal in exact arithmetic
  wherever a session has one set of prices. The break-even rule is compared with
  every other policy per question, with document bootstrap intervals, and every
  policy's regret is summarised across regimes. Two sensitivity scenarios change one
  assumption each: the lenient hit rule, and a follow-up that rereads the whole file.
- **Repeated lookups** in one file: lower bounds on the worst cost ratio, against
  the hindsight optimum, of any rule that chooses its first read without knowing
  how many lookups will follow, and the ratio of one online rule, over a grid of
  sessions. The online rule is given the true number of calls left in the session,
  which no agent knows, so its ratio is not that of a rule that works without
  knowledge of the future.
- **Two further analyses of the predicted costs**, neither with a bar. Every cost
  is net of what the policies share, so an excess is a share of the cost that
  depends on the read, not of what the session costs: `share` gives each excess on
  the session's cost as well. `session-length` reports how the calibrated policies
  fare when they must assume the number of later calls instead of being told it.

## What it does not measure

- No model reads or answers anything. Recall says whether the marked evidence was
  delivered. It is not answer accuracy.
- Costs are predictions from list prices and a cost model, not metered bills. The
  prices in `excerptbench/costs.py` were recorded on 2026-11-03 for five-minute cache
  entries and checked against the vendor's price page as read on 2026-12-12, which
  lists the haiku-5.5 cache read at 0.1 times input and its long-prompt tier. Prices
  change: re-check them before any spend.
- The closed forms, and so the break-even file sizes, assume one set of prices for
  the whole session. haiku-5.5 has two: see the cost model below.
- Token counts come only from `excerptbench/tokens.py`, which wraps the engine's
  estimator. It is a heuristic, not a provider tokenizer.
- `grep-1call` and `grep-2call` are scripted stand-ins for an agent using grep.
  No agent chose the patterns.
- A miss is assumed to cause exactly one follow-up call that reads the file text the
  reader did not deliver. A real agent might answer wrongly, give up, take several
  calls, or read the whole file again; the last is a sensitivity scenario.
- Policies 5, 6, 8 and 9 remain exploratory (see Policies).

## Install

The engine and the benchmark are separate distributions. Install both, engine first:

```
python -m venv ~/venvs/excerptbench
~/venvs/excerptbench/bin/pip install -e .              # from the repository root
~/venvs/excerptbench/bin/pip install -e 'bench[test]'
```

The code runs on Python 3.9 or later and uses only the standard library.

## Fetch the data

```
python -I -m excerptbench fetch --data /path/to/benchdata
```

This downloads QASPER v0.3 (train and dev) from
`https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-train-dev-v0.3.tgz` and
ConditionalQA v1_0 (`documents.json`, `train.json`, `dev.json`) from
`https://raw.githubusercontent.com/haitian-sun/ConditionalQA/master/v1_0/`. Every
file is checked against a pinned SHA-256 and kept only if it matches. The archive
must hold exactly the three expected regular files (`qasper-train-v0.3.json`,
`qasper-dev-v0.3.json` and `README.md`), each once: if any member is something else
(another name, a link, a directory, an absolute path or one with `..` or a
backslash) fetch refuses the whole archive and extracts nothing. A download or an
extracted file goes to a fresh `.part` file first (a leftover file or link of that
name is removed, never followed), which is removed if anything fails. A second run
skips files it has. The files land in `qasper/` and `conditionalqa/v1_0/` under the
data directory.

After these, with the same checks, fetch downloads the sets of the live study (pinned
on 2026-12-13), so a failure there leaves the files above in place. The offline pilot
never reads them.

| Set | Source | Bytes | Lands in |
| --- | --- | --- | --- |
| QASPER v0.3 test split | `https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-test-and-evaluator-v0.3.tgz` | 3,865,061; extracted `qasper-test-v0.3.json` 18,078,957 | `qasper/` |
| QuALITY v1.0.1, HTML-stripped, train and dev | `https://raw.githubusercontent.com/nyu-mll/quality/main/data/v1.0.1/` + `QuALITY.v1.0.1.htmlstripped.train` and `.dev` | 10,881,962 and 8,804,985 | `quality/` |
| Filler: 16 source files of CPython 3.12.0 | `https://raw.githubusercontent.com/python/cpython/v3.12.0/` + `Lib/...` | 1,409,861 in all | `filler/cpython-3.12.0/` |

From the test archive only `qasper-test-v0.3.json` is extracted. The archive also
holds the official evaluator script (`qasper_evaluator.py`) and `README-test.md`;
these two names are allowed, pass the same checks as every member and are never
extracted, so the script is never run. Any other member makes fetch refuse the
archive. The QuALITY URLs follow a branch, not a tag: if the files there change, they
fail their pinned digests and fetch stops instead of using them. The filler files are
text to be shown to a model; nothing imports or runs them.

Downloaded data is untrusted. Keep it outside the repository, run every stage that
reads it with `python -I` from a directory that is not the data directory, and
never commit it. The loaders parse it only as JSON and check every field.

## Run

```
cd /some/work/dir
python -I -m excerptbench pilot --data /path/to/benchdata --out /path/to/out --seed 0
```

`pilot` runs the first four stages below in order. Each can also run alone with the
same options. `confirm`, the preregistered confirmatory run, runs only alone and has
options of its own: see Confirmatory run. `session-length`, `share`, `token-scale` and
`sensitivity` also run only alone, in the directory of a finished run, and read only
files in `--out`; they refuse `--limit` and `--seed` and ignore `--data`, as the other
stages that read no data do: see Session length and share of the session, and Token
scale, sensitivity and annotators. `reread` also runs only alone, in the directory of a
finished `confirm` run, and reads only files in `--out` and in the directory of a
session study, which it takes with `--study`; it refuses `--limit` and `--seed` and
ignores `--data`: see Rates of reading again. `annotators` also runs only alone; it
reads the QASPER split files in `--data` and refuses `--limit` and `--seed`: see Token
scale, sensitivity and annotators.

| Stage | Reads | Writes |
| --- | --- | --- |
| `retrieval` | the data | `retrieval.jsonl` (one line per question, query and reader), `retrieval_summary.json` |
| `predict` | `retrieval.jsonl` | `predict_summary.json` |
| `simulate` | nothing | `simulate_summary.json` |
| `report` | the three summaries | `summary.md` |
| `confirm` | the bars file, the pilot's `predict_summary.json`, then two QASPER splits | `confirm_rows.jsonl`, `confirm_summary.json`, `confirm.md` |
| `session-length` | `retrieval.jsonl`, `predict_summary.json` | `session_length_summary.json`, `session_length.md` |
| `share` | `session_length_summary.json` or `confirm_summary.json` | `share_summary.json`, `share.md` |
| `token-scale` | `confirm_rows.jsonl`, `confirm_summary.json` | `token_scale_summary.json`, `token_scale.md` |
| `sensitivity` | `confirm_rows.jsonl`, `confirm_summary.json` | `sensitivity_summary.json`, `sensitivity.md` |
| `reread` | `confirm_rows.jsonl`, `confirm_summary.json`, and in `--study` the plans, exports, predictions, parameters, offline table and analysis of the session study | `reread_summary.json`, `reread.md` |
| `annotators` | the QASPER split files in the data | `annotators.json`, `annotators.md` |

The retrieval summary records the SHA-256 of `retrieval.jsonl`, and the predict
summary the SHA-256 of the `retrieval.jsonl` it read. `report` refuses to run when
the two differ or a summary is missing, so it never mixes the outputs of different
runs. A missing or malformed input (no data directory, `--data` naming a file,
predict without `retrieval.jsonl`, truncated or invalid JSON) ends the run with a
one-line error that names the file, and the record or line where it can, and exit
status 2.

`--limit N` keeps the first N questions of each split, before exclusions. `--seed`
seeds every bootstrap. `--data` defaults to `$EXCERPTBENCH_DATA`. The full pilot took
about 4 minutes in one process, most of it in `retrieval`.

Every stage also updates `manifest.json`, which holds versions, input and output
digests, timings and the arguments the stage uses (the data directory and limit for
`retrieval`, the seed for `retrieval` and `predict`, the data directory and frozen
inputs for `confirm`, the study directory for `reread`, which takes its seed from the
bars in `confirm_summary.json`, the data directory for `annotators`; none for
`session-length`, which takes its seed from `predict_summary.json`, for `token-scale`
and `sensitivity`, which take it from the bars in `confirm_summary.json`, or for
`share`). The entries of `confirm`, `token-scale`, `sensitivity`, `reread` and
`annotators` also record the code state: the git commit and whether the work tree was
clean. Each stage's entry also records the versions (`excerptbench`, `excerpt`,
`python`) and the platform of its own run; the top-level ones are those of the last
stage run in the directory. Entries written before this was added, such as those of the
four pilot stages in `results/pilot/`, do not have them. The manifest is the only file
with timestamps. The same inputs and seed give byte-identical result files whatever
`PYTHONHASHSEED` is: the engine's BM25 adds query terms in sorted order, so near-equal
scores rank the same way in every run.

`results/pilot/` holds the compact files of one full run: `summary.md`, the three
JSON summaries, the files of `session-length` and `share` run on it
(`session_length_summary.json`, `session_length.md`, `share_summary.json`,
`share.md`) and the manifest. Per-question lines (about 36 MB) are not committed.

`results/confirm/` holds the files of the confirmatory run: `confirm.md`,
`confirm_summary.json`, the files of `share` run on it (`share_summary.json`,
`share.md`), the files of `token-scale` and `sensitivity`, two stages added after the
run and run on its saved files (`token_scale_summary.json`, `token_scale.md`,
`sensitivity_summary.json`, `sensitivity.md`), and the manifest. Its reader rows
(`confirm_rows.jsonl`, about 15 MB) are not committed; the manifest holds their
SHA-256. `results/replay-dev/` holds the report and the manifest of the dev replay
made at the same commit before the run, and the report of `sensitivity` run on that
replay after the run (`sensitivity.md`); the manifest holds the SHA-256 of that
stage's summary, which is not committed. `results/annotators/` holds the files of
`annotators` (`annotators.json`, `annotators.md`) and its manifest.

## Confirmatory run

`confirm` is the preregistered confirmatory run. It runs the pilot's pipeline once
on a split the pilot has not seen, the QASPER test split, with every parameter taken
from the train split, and judges four hypotheses against bars fixed in advance in a
bars file. Its value depends on the held-out split staying unseen until then, so the
stage reads that split only after every other check has passed. It must run before
any other use of the held-out split, the live study's `confirmatory` preset included,
since that preset samples the same split.

The confirmatory run was made once, on 13 December 2026, on the QASPER test split, at
commit `79ab8f0`, the commit that froze the preregistration, with `prereg/bars.json`
and seed 0. All four hypotheses of the bars file passed, and so did A5 (see Results of
the confirmatory run, below). Before the run, at the same commit, a replay on the
QASPER dev split reproduced the pilot's published results, as replays at earlier
commits had. Apart from these replays the stage had run on synthetic data only.

The preregistration was signed off and frozen on 13 December 2026. Its frozen copy is
`prereg/preregistration.md`, beside the bars file of the confirmatory run,
`prereg/bars.json`, and the bars file of the dev replay, `prereg/replay-dev.json`. The
frozen copy states a fifth hypothesis, A5, that the bars file does not hold: the stage
reports its numbers in the session-length report and prints no verdict on it.

```
cd /some/work/dir
python -I -m excerptbench confirm --data /path/to/benchdata --out /path/to/confirm-out \
    --bars bars.json --bars-sha256 HEX --pilot /path/to/pilot-out/predict_summary.json
```

`HEX` is the SHA-256 of the bars file, recorded when the bars were fixed, in either
case. `--pilot` names the pilot's `predict_summary.json`. `--limit` and `--seed` are
refused: the bars file fixes the seed, and a limit would make a partial run. `--data`
defaults to `$EXCERPTBENCH_DATA`, as for the other stages. Of the data directory the stage
reads only the two QASPER files the bars file names.

**Bars file.** A JSON object with exactly these keys, where HEX is a SHA-256, N an
integer, P a policy, R a reader and X a number:

```
{"version": 1, "dataset": "qasper", "calibration_split": "train", "test_split": "test",
 "seed": 0,
 "inputs": {"calibration_file_sha256": HEX, "test_file_sha256": HEX,
            "pilot_predict_summary_sha256": HEX},
 "expected": {"documents": N, "questions": N, "kept": N},
 "bars": {"A1": {"policy": P, "max_excess_at_most": X},
          "A2": {"policies": [P, ...], "max_excess_at_least": X},
          "A3": {"reader": R, "recall_upper_below": X},
          "A4": {"policy": P, "against": P, "max_excess_gap_at_most": X}},
 "token_scale": 1.15}
```

- `version` is 1 and `dataset` is `qasper`. `calibration_split` must be `train`, the
  split the pilot calibrated on: no other split could pass the calibration check, and
  it would be read before that check could stop the run. `test_split` is `test`, or
  `dev` for a replay (below).
- `seed`, an integer of at least 0, seeds every bootstrap, as `--seed` does for the
  other stages.
- `inputs` holds the SHA-256 (64 hex digits, either case) of the calibration split's
  file, the test split's file and the pilot's `predict_summary.json`.
- `expected` holds the test split's documents, questions and kept questions (those
  not excluded), each an integer of at least 1, with kept at most questions.
- P is one of the ten policies (see Policies) and R one of the readers (see Readers).
  A2 names at least one policy, each once, and A4's two policies differ. Each X is a
  finite number; A3's is above 0 and at most 1. An integer too large for a
  floating-point number is refused.
- `token_scale`, a number of at least 0.5 and at most 2, is the factor of the
  token-scale check (below). From 0.5 up, no size of at least one token rounds to 0.

A missing or unknown key, a key given twice, a value of the wrong type (a boolean is
not a number) or out of range is refused, and the error names the key.

**Hypotheses.** The excess of a policy in a block (an inner reader, profile and regime
of the main scenario) is its mean predicted cost over the cheapest mean cost among
the price-blind policies 1 to 5, minus 1. Its max excess is the largest over all
blocks. Every comparison uses unrounded values.

| Hypothesis | Passes when |
| --- | --- |
| A1 | the max excess of P is at most X |
| A2 | the max excess of every listed policy is at least X |
| A3 | the upper end of the 95% document bootstrap interval of R's recall on the test split, over all questions, is below X |
| A4 | the max excess of `policy` minus that of `against` is at most X |

**Order of checks.** The stage works in a fixed order. The first refusal ends the
run with a one-line error and exit status 2, before any output file is written.

1. `--out` must not exist or must be an empty directory: any file or subdirectory
   in it, or `--out` being a file, is refused before the bars file is read. Each run
   needs a new directory.
2. The bars file must have the SHA-256 given with `--bars-sha256`. Then it is
   validated as above.
3. The pilot's `predict_summary.json` and the calibration split's file must have the
   SHA-256 the bars file gives.
4. The readers run on the calibration split alone, and the calibration recomputed
   from their rows must equal the values the pilot published, after the same
   rounding: each inner reader's main-scenario calibration record (the reader, and
   so the passage choice, the passage candidates, the question count, the miss rate,
   the mean reads and covered tokens, the share bins and the size groups), the tuned
   threshold of every inner reader, profile and regime, and the reader, question
   count and miss rate of each sensitivity scenario's calibration. A difference, or a
   value missing from the pilot file, is refused; the error names the first five.
   Until this check has passed, the test split's file is not opened, hashed or
   stat'ed.
5. The test split's file must have the SHA-256 the bars file gives. The readers run
   on it, and its documents, questions and kept questions must be those the bars
   file expects.
6. The results are computed with the pilot's own functions and the hypotheses are
   judged; the told costs of the session-length report (below) must equal those of
   the main blocks. The calibration and test files are hashed again; if either
   differs from the digest checked in its step, the run stops. Then the outputs are
   written.

**Outputs.**

| File | Holds |
| --- | --- |
| `confirm_rows.jsonl` | the reader rows of both splits, as in `retrieval.jsonl` |
| `confirm_summary.json` | `bars` and `bars_sha256` (the bars file's content and digest), `inputs` (the input digests), `seed`, `policies`, `price_blind`, `resamples`, `exclusions` and `evidence_handling` per split, `test_counts` (the test split's documents, questions and kept questions), `calibration_check` (how many values were compared), `hypotheses` (id, bar, observed, passed), `calibration` (the calibration records), `blocks` (the main-scenario blocks), `regret`, `max_excess` (each policy's max excess with its worst setting and interval), `recall` (recall summaries for both splits), `comparisons` (paired comparisons for the test split), `sensitivity` (the sensitivity scenarios), `token_scale` (the token-scale check), `session_length` (the session-length report: the policies it covers, the assumed values and their rounded mean `mean_T`, the told check, `costs` of each setting and covered policy under each assumed value, `max_excess` per policy and assumption with its worst setting, interval, mean and count above A1's bar, `max_excess_by_inner` per inner reader, policy and assumption, null for a price-blind policy, and the mixed workload: `workload_fixed` per inner reader and profile, `workload_variants` per inner reader, profile, policy and assumption), `replay` (the replay record, on a replay only) and `rows_sha256` (the digest of the rows) |
| `confirm.md` | what was run, the frozen inputs with their digests, the hypotheses (bar, observed, PASS or FAIL), the calibration check, max excess with its worst setting and interval, recall with intervals over all questions and by file size, the sensitivity scenarios, the token-scale check and the session-length report |

The three files are byte-identical across runs on the same inputs. On the synthetic
fixtures and on the dev replay, Python 3.9 and 3.13 also gave byte-identical files.
That is not guaranteed for every input: the ledger adds floats with the built-in
`sum`, which is more accurate from Python 3.12 on, so a cost priced on the ledger can
differ in its last bits between versions, and a rounded value that sits on a rounding
boundary can then differ. The report is
rendered from the rounded values `confirm_summary.json` holds, so it can be rendered
again from that file alone; the hypotheses are judged on unrounded values. A4's bar
and gap are printed in percentage points. `manifest.json`
also records, for this stage, the arguments (data directory, bars file, its digest,
pilot file), the SHA-256 of the four frozen inputs, and the code state: the git
commit and whether the work tree was clean, each null when git or a checkout is not
available. The code state goes nowhere else.

`python -I -m excerptbench share --out` on the run's directory adds the share report
(see Session length and share of the session) beside the run's files and reads
`confirm_summary.json` alone. It leaves the three result files as they are;
`manifest.json` gains the stage's entry.

The worst setting of a policy is the first block, in the pilot's block order, where
its max excess occurs. Its interval is the 2.5% and 97.5% percentiles of the excess
at that setting over resamples of the test documents, drawn with the plan the blocks
use. As everywhere in `excerptbench`, costs are predictions from the cost model at list
prices, not metered bills.

**Token-scale check.** Every recorded size (file tokens, delivered tokens, covered
tokens and each call's tokens) in both splits is multiplied by `token_scale`, taken
as the decimal it is written as, and rounded half up. The main scenario is computed
again, with its calibration and passage choice recomputed from the scaled rows. The
report shows its max excess and the A1, A2 and A4 quantities beside the main ones.
Nothing in this check has a bar. A scale of 1 reproduces the main results.
`token-scale --out` on the run's directory adds, at that scale, the interval of each
policy's max excess, the session-length report and the share of the session (see
Token scale, sensitivity and annotators), from a stage that was added after the
confirmatory run had been made.

**Session length.** The calibrated policies of the main results decide with the
true regime, the number of later calls T included, which a harness does not know
when it reads a file. This report, which has no bar, covers `break-even, blind` and
`tuned threshold` when they must assume T. A setting is a main-scenario block (inner
reader, profile and regime C, T, a). A variant is a covered policy with one
assumption: `told` (the true T) or an assumed value T' of 1, 10, 20 or 50, each value
of the main scenario and their mean rounded to a whole call, since a session has a
whole number of calls. A variant decides with the inner reader's calibration and the
regime (C, T', a): the blind rule reads whole unless its expected inner cost there is
below the whole cost, and the tuned threshold reads whole up to the threshold tuned
for (C, T', a). Whatever was assumed, each test question is priced in the true
regime, at its whole cost when the variant reads whole and its inner cost otherwise.
A variant's cost in a setting is the mean over the test questions, and its excess
there is that cost over the cheapest mean cost among the price-blind policies of the
block, minus 1, unrounded. In every setting the `told` cost must equal the block's
cost of the same policy exactly; otherwise the run stops before any output is
written, with an error that names the first settings that differ and no cost. For
each variant the summary gives the max excess over all settings, its worst setting
(the first block where it occurs) with a 95% interval there drawn as for the main
policies, the mean excess and the number of settings whose excess is above A1's bar
value, a reference line only; and, per inner reader, each variant's and each
price-blind policy's max excess over that reader's settings. A mixed workload, per
inner reader and profile, asks every test question once in each of the 27 regimes,
and a workload cost is the sum over the regimes of a mean cost. The best single fixed
policy is the price-blind policy with the lowest workload cost, the first in order on
ties; picking the cheapest price-blind policy in each regime, which needs to know the
regime, is reported beside it. Each variant's workload excess is its workload cost
over that of the best single fixed policy, minus 1, with a 95% interval that
resamples documents with the plan of the blocks and chooses the best single fixed
policy again in each resample.

**Replay.** With `"test_split": "dev"` the stage runs on the pilot's own evaluation
split, which has been seen, to check the code path. Every value of every
main-scenario block, and the test question and document counts of the calibration
records, must then equal the pilot's published values; a difference stops the run.
The summary records the replay (blocks compared, equal) and the report says that it
is a replay, not a confirmatory result. Equality needs the bars file's seed to be the
pilot's, since the blocks hold bootstrap intervals.

**Results of the confirmatory run.** The run of 13 December 2026 kept 1,310 of the
1,451 questions of the QASPER test split, in 408 of its 416 documents. The calibration
recomputed from the train split equalled the pilot's in all 613 values. The files are
in `results/confirm/`.

| Hypothesis | Bar | Observed | Result |
| --- | --- | --- | --- |
| A1 | max excess of `break-even, blind` at most 5.00% | 4.10% | pass |
| A2 | max excess of each price-blind policy at least 25.00% | 62.60% to 233.91% | pass |
| A3 | upper end of the 95% interval of the recall of `bm25-nodes@4` below 80.00% | 70.78% (recall 67.94%, interval 65.25 to 70.78) | pass |
| A4 | max excess of `break-even, blind` minus that of `tuned threshold` at most 1.00 points | -1.89 points (4.10% minus 5.99%) | pass |
| A5 | for each inner reader, max excess of `break-even, blind` assuming 20 later calls below that of each price-blind policy | 7.13% against 18.00% or more, 16.04% against 34.13% or more, 6.62% against 23.05% or more | pass |

A1 to A4 are judged by the stage. A5 is read from `session_length`,
`max_excess_by_inner` in `confirm_summary.json`, as the frozen copy of the
preregistration states. The table Max excess by inner reader in `confirm.md` shows the
same values, rounded.

- A1 passed by 0.90 points. The 95% interval of the rule's excess at its worst setting
  runs from 1.44% to 7.04%, so it reaches above the bar. The interval has no bar. On
  the dev split the same max excess was 1.68%.
- `tuned threshold` reached 5.99% and `break-even, binned q` 5.12%. Neither had a bar.
- When it assumes a number of later calls, `break-even, blind` has a max excess of
  36.38% (assuming 1), 29.21% (10), 16.04% (20) and 32.52% (50). Only the comparison of
  A5 had a bar.
- Every excess above is a share of the read's cost. On the session's cost
  (`results/confirm/share.md`) the largest excess of `break-even, blind` is 1.50% when
  it is told the session and 1.64% when it assumes 20 later calls, and that of each
  price-blind policy is between 31.69% and 40.32%.
- With every size multiplied by 1.15 the max excess of `break-even, blind` is 3.90%,
  that of the price-blind policies is 62.90% to 200.88%, and the difference of A4 is
  -2.12 points.
- Costs are predictions from the cost model at list prices, not metered bills. No
  model read or answered anything.

**Sensitivity scenarios.** They had no bar. `confirm` runs the two scenarios (see
Policies) on the regimes with a = 150 only, 108 of the 324 settings. There the max
excess of `break-even, blind` is 4.95% with lenient hits and 5.25% with the whole-file
follow-up, against 3.86% in the main scenario on the same regimes. Over all 324
settings (`results/confirm/sensitivity.md`, from the stage `sensitivity`, added after
the run) it is 5.46% with lenient hits, with a 95% interval from 1.25% to 9.75%, and
5.25% with the whole-file follow-up, with an interval from 2.64% to 8.35%. It is above
5.00% in 2 and in 4 of the 324 settings: one setting and two settings, each counted
for the two profiles with the same prices. So the rule stays within 5.00% in every
setting of the main scenario, for which A1 was written, and goes above it somewhere
under either changed assumption. In the two scenarios `tuned threshold` reaches 6.78%
and 8.44%, and every price-blind policy reaches at least 98.55% and at least 38.04%.
On the dev split, which the pilot had seen, the same stage run on the replay
(`results/replay-dev/sensitivity.md`) gives 1.97% and 3.23% for `break-even, blind`
over all 324 settings.

**Deviation from the preregistration.** There is one. The frozen plan says that the
run also reports every result with all sizes multiplied by 1.15. At that scale the run
reports each policy's max excess and the quantities of A1, A2 and A4; the recall of A3
does not depend on sizes. It does not report, at that scale, the interval of each max
excess, the session-length report, which holds the comparison of A5, or the share of
the session. The cause is an omission: the check at that scale was never extended
beyond the main results. The stage `token-scale`, added after the run, computes the
three missing reports from the reader rows the run saved. `confirm` was not run on the
test split again. Of the modules it uses only the command line was changed, to add the
new stages, and a replay of `confirm` on the dev split at the commit of those stages
gives the same report, summary and rows, byte for byte, as the replay made before the
run. The command line was changed again later, to add `reread` (see Rates of reading
again).

**Added after the run.** These analyses were made after the test split had been
opened. None has a bar, and none changes a verdict. `token-scale` and `sensitivity`
read only the files the run saved. `annotators` reads the split files, that of the
test split included, counts the answers each question has and runs no reader (see
Token scale, sensitivity and annotators). `reread`, added after the sessions of the
study with the command-line agent, reads the files the run saved and those of the
study, and recomputes the main results with the rates of reading again the sessions
measured (see Rates of reading again).

- With every size multiplied by 1.15 (`results/confirm/token_scale.md`) the 95%
  interval of the max excess of `break-even, blind` runs from 1.37% to 6.82%, so it
  reaches above 5.00% at that scale as well.
- At that scale `break-even, blind` assuming 20 later calls has a max excess of 5.51%,
  13.30% and 6.80% with the three inner readers, against 12.29%, 27.94% and 23.69% or
  more for each price-blind policy, so the comparison of A5 holds there too. Assuming
  1, 10 and 50 later calls its max excess is 36.79%, 28.57% and 28.41%.
- At that scale, on the session's cost, the largest excess of `break-even, blind` is
  1.57% when it is told the session and 1.70% when it assumes 20 later calls, and that
  of each price-blind policy is between 30.49% and 42.51%.
- The splits differ in how many annotators answered each question
  (`results/annotators/annotators.md`): more than one answered 3.2% of the 2,593 train
  questions, 74.0% of the 1,005 dev questions and 98.3% of the 1,451 test questions. A
  strict hit needs every evidence unit of at least one annotator, so a question that
  more annotators answered gives a reader more ways to hit, and the train split
  calibrates every policy. How much of the difference between the dev and the test
  results this explains has not been measured.
- With the passage reads charged at the two rates of going back that the sessions
  with the command-line agent measured (measure B3 of the study of December 2026) and
  the rules as they were frozen, the max excess of `break-even, blind` is 17.24%, with
  a 95% interval from 14.58% to 19.69% (`results/confirm/reread.md`). It is above 5.00%
  in 24 of the 324 settings, all of them with the inner reader `best passages`. The
  frozen plan announced this recomputation; The study of December 2026 gives it in
  full, with its limits.
- The profiles sonnet-5.5 and opus-5.5 have the same price ratios and no price tier,
  so they give the same excess in every setting. Every count of settings above, the
  324 included, counts their settings twice.

## Session length and share of the session

Two stages compute, from the files of a finished run, two further analyses: the
session-length report for the pilot's evaluation split of every dataset, and each
excess as a share of the session's cost as well as of the read's. Both run alone and
read only files in `--out`. `--limit` and `--seed` are refused; `--data` is ignored,
as by the other stages that read no data. A refusal ends the run with a one-line
error and exit status 2 before any output file is written.

```
cd /some/work/dir
python -I -m excerptbench session-length --out /path/to/pilot-out
python -I -m excerptbench share --out /path/to/pilot-out
python -I -m excerptbench share --out /path/to/confirm-out
```

**Session length.** `session-length` reads `retrieval.jsonl` and
`predict_summary.json` in `--out`, nothing else, and writes
`session_length_summary.json` and `session_length.md` there. For each dataset with
test questions, in the pilot's order, it computes the session-length report of the
confirmatory run (see Session length above) on the pilot's evaluation split, dev, with
every parameter taken from the train split, by calling `confirm`'s own function. The
count of settings above A1's bar takes the confirmatory run's A1 bar value, 5%, as a
reference line and nothing else. Before it computes any report it checks, in order:

1. `retrieval.jsonl` and `predict_summary.json` exist and parse.
2. `predict_summary.json` was computed from this `retrieval.jsonl`: its
   `input_sha256` is the file's SHA-256.
3. The seed `predict_summary.json` records, its `seed`, is an integer.
4. For every dataset, the main-scenario blocks recomputed from `retrieval.jsonl` with
   that seed, and the test question and document counts of the calibration records,
   equal the values that file holds, after the same rounding, as a replay of
   `confirm` checks them. The seed must be the pilot's, since the blocks hold
   bootstrap intervals, so the stage takes it from the file. A difference names the
   first five values that differ. The values are compared after rounding to six
   significant digits, and the built-in `sum` of floats is more accurate from Python
   3.12 on, so a cost can differ in its last bits between interpreters and a value
   on a rounding boundary then differs in its last digit: if `predict` ran under a
   Python on the other side of 3.12, the check can fail on the same data. The error
   says so. Run the stage with the Python that ran `predict`, which `manifest.json`
   records.
5. At least one dataset has questions of the evaluation split, dev; rows without
   any are refused, with an error that names `retrieval.jsonl` and the split.

On the full pilot it recomputes every block with 2,000 resamples, which may take a
few minutes. On the same data and seed, its QASPER report is the one a `confirm`
replay on the dev split computes with A1's bar at 5%.

**Share of the session.** `share` reads one file in `--out`,
`session_length_summary.json` or `confirm_summary.json`, and no data; a directory that
holds neither or both is refused. It writes `share_summary.json` and `share.md` there.
It takes every value as that file holds it, rounded to six significant digits. In the
directory of a finished confirmatory run it leaves the run's three result files as
they are; `manifest.json` gains the stage's entry.

Every cost in `excerptbench` is net of what the policies share: `costs.read_cost` is the
ledger cost of the session with the read minus that of the same session with an empty
read. So every excess elsewhere is a share of the cost that depends on the read, not
of what the session costs. `share` sets a second yardstick beside it. For a block
(inner reader, profile and regime C, T, a):

- The **shared part** is the ledger cost of the same session with an empty read,
  `costs.bill(costs.read_calls([0], g), p, g.c0).total` with
  `g = costs.Regime(C, T, a)` and `p` the profile: the term `read_cost` subtracts. It
  holds the user message, one tool call, the answer and the T later calls, with the
  context read from the cache on every call. What the context cost to build is not in
  it.
- The **best fixed cost** is the smallest cost in the block among the price-blind
  policies 1 to 5.
- The **read share** is the best fixed cost / (shared part + best fixed cost).
- The **excess on the read's cost** of a cost x is x / best fixed cost - 1, the excess
  of the rest of `excerptbench`.
- The **excess on the session's cost** of x is (x - best fixed cost) / (shared part +
  best fixed cost). It equals the excess on the read's cost times the read share.

The largest of a value over blocks is the maximum, with the setting of the first block
where it occurs; a policy's largest excesses on the two yardsticks can sit in
different settings. Per dataset, in the order of the blocks, `share` gives:

1. each setting's shared part, best fixed cost, read share and both excesses of every
   policy;
2. the read share over the settings, and over those of each C: how many, the
   smallest, the median and the largest, with the setting of the largest;
3. for each inner reader and policy, the largest excess on each yardstick;
4. for each inner reader, its block at the reference setting of `predict` (profile
   sonnet-5.5, C = 50,000, T = 10, a = 150) when the blocks hold it: the shared part,
   the best fixed cost and the first price-blind policy that has it, the read share,
   and each policy's cost and two excesses;
5. from the session-length report, for each inner reader, the largest excess on each
   yardstick of every variant (a covered policy told T or assuming a value of it,
   whose cost is the block's when told and the report's otherwise) and, beside them,
   of every price-blind policy;
6. the mixed workload of each inner reader and profile: its shared part is the sum of
   those of its settings, its best fixed cost the workload cost of the best single
   fixed policy the report names, its read share follows as for a block, and each
   price-blind policy, the per-regime pick and every variant has both excesses.

A missing field or one of the wrong type, a number that is not finite or that a
float cannot hold (`NaN`, `Infinity`, an integer such as `10**400`), an empty list of
blocks, a second block of a dataset and setting (inner reader, profile, C, T, a), a
block whose best fixed cost is not above 0, a workload whose best single fixed
policy's cost is not above 0, a setting without its costs in the session-length
report, or a cost list of the wrong length is refused, and the error names the file
and the field.

**Outputs.**

| File | Holds |
| --- | --- |
| `session_length_summary.json` | `seed`, `resamples`, `policies`, `price_blind`, `calibration_split`, `test_split`, `line` (the reference line), `input_sha256` (of `retrieval.jsonl`), `predict_summary_sha256`, `replay` per dataset (blocks compared, equal), `blocks` (each main-scenario block's dataset, setting and costs, in order) and `session_length` (per dataset, the report as `confirm_summary.json` holds it) |
| `session_length.md` | what was computed and checked, then per dataset the section "Session length unknown" of `confirm.md` |
| `share_summary.json` | `source` (the file read and its SHA-256; for `confirm_summary.json` also the bars file's SHA-256, the test split and whether it is a replay), `policies`, `price_blind`, and one flat list of records per result, each record with its dataset: `settings`, `read_share` and `read_share_by_C`, `largest_excess`, `reference`, `session_length`, `workload` |
| `share.md` | the source and the kind of result, the definitions, then a table per dataset for results 2 to 6, each excess on both yardsticks side by side |

Each stage's files are byte-identical across runs on the same inputs, and each report
is rendered from the rounded values of its summary file, so it can be rendered again
from that file alone.

**Limits.** The session-length report of the pilot's splits is exploratory: those
splits have been seen and the policies were designed on them. Both yardsticks of
`share` describe one read with the rest of the session held fixed, so neither is a
share of a bill, and a session has many reads. Costs are predictions at list prices,
not metered bills, and the cost of building the context is not in the shared part.
The values come from the rounded costs of the summary file, so a figure can differ in
its last printed digit from one computed from unrounded costs. Nothing in either
report has a bar, and `share` judges no hypothesis.

## Token scale, sensitivity and annotators

Three stages bring analyses made after the confirmatory run into the package:
`token-scale` computes the interval of each policy's max excess, the session-length
report and the share of the session at the token scale of a confirmatory run,
`sensitivity` runs the sensitivity scenarios of a confirmatory run over every regime of
the main scenario, and `annotators` counts how many annotators answered each question
of each QASPER split. All three run alone and refuse `--limit` and `--seed`. A refusal
by the stage itself ends the run with a one-line error and exit status 2 before the
stage writes any output file. `manifest.json` is read afterwards, as for every stage,
so a manifest that cannot be read is reported when the stage's files are already
written. A fourth stage, `reread`, was added after the sessions of the study with the
command-line agent and is described in the next section, Rates of reading again.

```
cd /some/work/dir
python -I -m excerptbench token-scale --out /path/to/confirm-out
python -I -m excerptbench sensitivity --out /path/to/confirm-out
python -I -m excerptbench annotators --data /path/to/benchdata --out /path/to/annotators-out
```

**Token scale.** `token-scale` reads `confirm_summary.json` and `confirm_rows.jsonl`
in the directory of a finished `confirm` run, the preregistered run or a replay,
nothing else and no data, and writes `token_scale_summary.json` and `token_scale.md`
there. It leaves the run's other files as they are; `manifest.json` gains the stage's
entry. The token-scale check of `confirm` (see Confirmatory run) covers the main
results only, and gives each policy's max excess without an interval. This stage
computes, with every recorded size of both splits multiplied by the bars file's
`token_scale` and rounded half up, the 95% bootstrap interval of each policy's excess
at its worst setting, the session-length report of `confirm` and the results of
`share`, by calling those stages' own functions. Before computing them, it checks, in
order:

1. `confirm_summary.json` exists and is a JSON object; its `bars` pass the validation
   of a bars file; its `policies`, `price_blind` and `resamples` are those of this
   package; every other field the stage reads is there and of its type; it holds a
   `replay` record exactly when the bars' test split is the pilot's evaluation split,
   dev, as `confirm` writes it.
2. `confirm_rows.jsonl` exists and its SHA-256 is the summary's `rows_sha256`, so the
   summary was computed from it; each row has the fields `predict` reads and is one
   the `retrieval` stage can write: `doc_id` is a string, the four sizes the scale
   multiplies (`file_tokens`, `tokens`, `covered` and each of `call_tokens`) are
   integers, `file_tokens` is at least 1, `tokens` is at least 0, `call_tokens` holds
   at least one value and none below 0, and `covered` is from 0 to `file_tokens`, or
   null on a row of the reader `oracle-evidence` alone.
3. The calibration records, the main-scenario blocks with every value they hold, each
   policy's max excess with its worst setting and interval, and the session-length
   report, recomputed from the rows with the dataset, splits and seed of the bars,
   equal those of the summary, after the same rounding, each value of the same type
   (`1`, `1.0` and `true` differ); a run whose blocks are empty, with no test
   question of the bars' dataset and test split, is refused once they are compared.
4. The main scenario recomputed from the scaled rows, as `confirm` computes its
   token-scale check, gives the summary's `token_scale` record in the same way: the
   scale, the regret, each policy's max excess and the quantities of A1, A2 and A4.

A difference in step 3 or 4 says what differs from `confirm_summary.json` and names
the first five values that differ. The values are compared after rounding to six
significant digits, so, as for `session-length`, a run of `confirm` under a Python on
the other side of 3.12 can fail the check on the same rows; the error says so. Run
the stage with the Python that ran `confirm`, which `manifest.json` records.

Then it computes from the scaled rows, with the calibration and the passage choice
recomputed from the scaled calibration rows, each policy's max excess with its worst
setting and interval, as `confirm` computes them at the recorded sizes, and the
session-length report with its told check, and then the results of `share` from the
scaled blocks and that report, each value rounded to six significant digits first, as
`share` takes it from a summary file. On the real run that is two scenarios, each with
its intervals and session-length report, with 2,000 resamples, a few minutes. The
profiles sonnet-5.5 and opus-5.5 have the same price ratios and no price tier, so they
give the same excess and the same read share in every setting: their settings count
twice in every count, mean and median over settings, and the two profiles count twice
in every count over profiles.

**Sensitivity.** `sensitivity` reads `confirm_summary.json` and `confirm_rows.jsonl`
in the directory of a finished `confirm` run, the preregistered run or a replay,
nothing else and no data, and writes `sensitivity_summary.json` and `sensitivity.md`
there. It leaves the run's other files as they are; `manifest.json` gains the stage's
entry. `confirm` runs each sensitivity scenario (see Policies) only on the nine
regimes with a = 150. This stage runs each on all 27 regimes of the main scenario, with
the passage reader the main scenario chose and with the scenario's own calibration
and test outcomes. Before running them, it checks, in order:

1. `confirm_summary.json` passes step 1 of `token-scale` for the fields this stage
   reads: `bars`, `policies`, `price_blind`, `resamples`, `bars_sha256`,
   `rows_sha256`, `calibration`, `blocks`, `max_excess`, `sensitivity` and the
   `replay` record. It does not read `session_length` or `token_scale`.
2. `confirm_rows.jsonl` passes step 2 of `token-scale`.
3. The calibration records and the main-scenario blocks recomputed from the rows, and
   each policy's max excess with its worst setting and interval, drawn by the
   function that draws those of each scenario below, equal those of the summary,
   after the same rounding, each value of the same type; a run whose blocks are
   empty is refused once they are compared, as `token-scale` refuses it.
4. Each sensitivity scenario, run on its own regimes with the main scenario's passage
   reader as `confirm` runs it, gives the summary's `sensitivity` record, all of them
   in order.

A difference in step 3 or 4 is reported as `token-scale` reports one. Then, for the
main scenario and for each sensitivity scenario over all regimes, it computes each
policy's max excess over the 324 settings (inner reader, profile and regime), the
first setting where it occurs, a 95% bootstrap interval of its excess there, drawn as
`confirm` draws those of the main results but from the scenario's outcomes and
calibration, its mean excess over the settings, and how many settings have an excess
above A1's bar, a reference line and not a verdict; and each policy's max excess over
the settings of each value of a. The profiles sonnet-5.5 and opus-5.5 have the same
price ratios and no price tier, so they give the same excess in every setting and their
settings count twice in each count and mean.

**Annotators.** `annotators` reads each QASPER split whose file is in `--data`
(`qasper/qasper-<split>-v0.3.json` for train, dev and test, in that order) with the
loader of the other stages, and writes `annotators.json` and `annotators.md` to
`--out`. For each question it counts the answers the file gives: every question the
loader returns, before any exclusion, with an answer that says the question is
unanswerable counted too. A strict hit needs every evidence unit of at least one
annotator, so a question that more annotators answered gives a reader more ways to
hit; the splits differ in how many annotators answered each question, which matters
when the miss rate of one split calibrates a policy that is evaluated on another. A
split whose file is absent is left out, and a split without questions has no mean and
no share. A data directory with none of the three files is refused, and so is a
malformed file, with the loader's error. The stage opens the test split's file when it
is in the data directory, so before a confirmatory run that file must not be there,
as for every other use of a held-out split.

**Outputs.**

| File | Holds |
| --- | --- |
| `token_scale_summary.json` | `scale` and `seed`, those of the bars in `confirm_summary.json`; `resamples`, `policies`, `price_blind`, `bars` and `bars_sha256` as that file holds them; `source` (the file read and its SHA-256, the rows file and its SHA-256, the test split and whether the run is a replay); `checks` (for the check of the main results, `main`, and of the token-scale check, `token_scale`: how many values were compared and that they are equal); at the scale, `calibration` (the calibration records), `blocks` (each main-scenario block's dataset, setting and costs, in order), `max_excess` (each policy's max excess with its worst setting and interval) and `session_length` (the report at the scale), each in the shape `confirm_summary.json` holds its own; and the results of `share` at the scale, one flat list of records each: `share_settings`, `share_read_share`, `share_read_share_by_C`, `share_largest_excess`, `share_reference`, `share_session_length`, `share_workload` |
| `token_scale.md` | the source and the kind of result, the scale and the two checks, then the sections "Max excess per policy" and "Session length unknown" of `confirm.md` and the tables of `share.md`, all at the scale |
| `sensitivity_summary.json` | `seed`, that of the bars in `confirm_summary.json`; `resamples`, `policies`, `price_blind`, `bars` and `bars_sha256` as that file holds them; `source` (as in `token_scale_summary.json`); `checks` (for the check of the main results, `main`, and of the sensitivity records, `sensitivity`: how many values were compared and that they are equal); `a_values` (those of the main scenario) and `settings` (the number of its blocks); `main` (the main scenario's `max_excess` records, each with its worst setting, interval, `mean_excess` and `above_a1_bar`, and `max_excess_by_a`, each policy's max excess over the settings of each a); `scenarios`, one record per sensitivity scenario over all regimes: the fields of its record in `confirm_summary.json` (name, rule, follow-up, a values, compact calibration, regret over both regime sets, ledger count), `max_excess` and `max_excess_by_a` as in `main`, and `blocks` (each block's dataset, setting and costs, in order) |
| `sensitivity.md` | the source and the kind of result, what the stage runs and why, and the two checks; each policy's max excess in the main scenario and in each sensitivity scenario; then for each scenario its calibration, each policy's max excess with its worst setting, interval, mean excess and count of settings above A1's bar, and its max excess at each a |
| `annotators.json` | `dataset`, and in `splits` a record per split found: `split`, `file`, `sha256`, `papers`, `questions`, `by_answers` (how many questions have each number of answers that occurs), `mean_answers` and `share_more_than_one` (null for a split without questions) |
| `annotators.md` | what is counted and why, and a table with a row per split |

Each stage's files are byte-identical across runs on the same inputs, and each report
is rendered from the rounded values of its summary file, so it can be rendered again
from that file alone.

**Limits.** The three stages were added after the preregistered confirmatory run had
been made, so for that run the reports of `token-scale` and `sensitivity` and the count
of `annotators` are analyses added afterwards.
Nothing in any of them has a bar, and none judges a hypothesis, A5 included. The count
of settings above A1's bar in `sensitivity` is a reference line, not a verdict, and
each sensitivity scenario checks one assumption; it is not a second main result.
Costs are predictions from the cost model at list prices, not metered bills, and both
yardsticks of the share describe one read with the rest of the session held fixed, so
neither is a share of a bill. The share figures come from rounded costs, so a figure
can differ in its last printed digit from one computed from unrounded costs.
`annotators` counts answers; it says nothing about how much of a difference in miss
rates they explain.

## Rates of reading again

The cost model prices a passage read as the reader's calls, plus one follow-up call
that reads the rest of the file after an offline miss and none after an offline hit.
The sessions of the study with the command-line agent (see Sessions with the
command-line agent) measure how often the agent goes back and reads again after each.
The stage `reread` recomputes the main results of a confirmatory run with those rates
of reading again. It runs alone, needs `--study`, which every other stage refuses,
refuses `--limit` and `--seed`, and ignores `--data`. Every refusal of the stage itself
comes before it writes an output file and ends the run with a one-line error and exit
status 2. The command line, as for every stage, reads `manifest.json` afterwards, so a
manifest it cannot read is reported after the stage's two files are written, with exit
status 2.

```
cd /some/work/dir
python -I -m excerptbench reread --out /path/to/confirm-out --study /path/to/cc-study
```

It reads `confirm_summary.json` and `confirm_rows.jsonl` in the directory of a
finished `confirm` run, and in the study's directory `plans/main.plan`,
`plans/calibration.plan`, `exports/main.jsonl`, `exports/calibration.jsonl`,
`predictions/main/manifest.json`, `predictions/main/predictions.jsonl`,
`params/haiku.json`, `offline.jsonl` and `analysis/main/analysis.json`: nothing else
and no data. It runs no session. It writes `reread_summary.json` and `reread.md` to
`--out` and leaves the run's other files as they are; `manifest.json` gains the
stage's entry, which records the study directory and, as for `sensitivity`, the code
state.

**Definitions.** A pair of rates (r_hit, r_miss) is the probability of the one
follow-up call after an offline hit and after an offline miss; the main scenario is the
pair (0, 1). For a question in a setting, w is the cost of the whole read, c0 that of
the reader's calls and c1 that of the same calls and the follow-up call. A charged pair
charges a passage read (1 - r) c0 + r c1, with r the pair's rate for the question's
offline judgement, and a whole read w. A decision pair is what the rules are told: the
price-blind policies do not change; each break-even rule takes q r_miss + (1 - q) r_hit
as the probability of a follow-up call, with q the miss rate it uses (the reader's, its
share bin's or its size group's); the tuned threshold is the one with the lowest mean
cost on the calibration questions charged at the decision pair, with the candidates and
the tie rule of `predict`; and the hindsight oracle pays the smaller of w and the
passage cost at the charged pair. Told the pair (0, 1) and charged at it, every policy
decides and pays as in the main results.

Each counted pair is counted over passage sessions of a plan, grouped by a judgement of
the question; its rate after a hit is the share of the hit group's sessions with the
event, its rate after a miss that of the miss group's, each with its 95% Wilson
interval:

| Pair | Used as | Sessions | Event | Judgement |
| --- | --- | --- | --- | --- |
| as frozen | decision | none: the pair (0, 1) | none | none |
| told the calibrated shares | decision | the calibration plan's usable passage sessions with a read, as `cc params` takes them | a second tool call | the hit in `offline.jsonl`; the rates are `p_back_hit` and `p_back_miss` of the parameters file |
| told the whole-file rates of the calibration run | decision | the passage sessions of the calibration plan's complete pairs | whole file by the end | the hit in `offline.jsonl` |
| main scenario | charged | none: the pair (0, 1) | none | none |
| whole file by the end, live judgement | charged | those that measure B3 counts | whole file by the end | the session's `first_read.hit` |
| whole file by the end, offline judgement | charged | the passage sessions of the main plan's complete pairs | whole file by the end | the hit in `predictions.jsonl` |
| any further read, offline judgement | charged | the passage sessions of the main plan's complete pairs | any further read | the hit in `predictions.jsonl` |

The complete pairs are those of `cc analyse`: the questions whose sessions in both arms
are usable. Whole file by the end is `whole_by_end` (`fallback` in an older record), and
any further read is `reads` above 1 (more than one tool in an older record), as
`cc analyse` reads them. A counted pair whose hit or miss group has no session is
refused. The three decision pairs and the four charged pairs make 12 combinations,
each over the 324 settings of the main scenario (inner reader, profile and regime).
Before computing them, the stage checks, in order:

1. The confirm run, as `sensitivity` checks it first: `confirm_summary.json` and
   `confirm_rows.jsonl` pass steps 1 and 2 of `token-scale` for the fields this stage
   reads (`bars`, `policies`, `price_blind`, `resamples`, `bars_sha256`, `rows_sha256`,
   `calibration`, `blocks` and the `replay` record), and the calibration records and
   the main-scenario blocks recomputed from the rows equal those of the summary, after
   the same rounding, each value of the same type; a run whose blocks are empty is
   refused once they are compared.
2. In every distinct setting, the stage's own decisions under the pair (0, 1) are those
   of `predict` for every policy and question; then its own blocks for the decision pair
   as frozen and the charged pair of the main scenario equal the summary's blocks.
3. The study's files are read with the functions of the `cc` commands and pass their
   checks: the two plans, the offline table, the two exports, the predictions, which
   must be for the main plan, with every main session run against them, and the
   parameters. The parameters recomputed from the calibration export give the parameters
   file's `p_back_hit`, `p_back_miss`, `offline_hit` and `offline_miss`; measure B3
   recomputed from the main export has the counts of `analysis.json`; `analysis.json`
   names the hash of the main plan and the SHA-256 of the main export read; the two
   plans and the parameters name the same model; the calibration plan's dataset is the
   main plan's; the parameters file names the hash of the calibration plan read and, if
   it records one, the SHA-256 of `offline.jsonl` read; and the predictions' manifest
   names, as `offline_sha256` and `params_sha256`, the SHA-256 of `offline.jsonl` and of
   `params/haiku.json` read, each hash as `cc params` and `cc predict` compute it.
4. The main plan's dataset and split are the dataset and the test split of the bars, on
   which the offline results are.

A difference in step 1 or 2 is reported as `token-scale` reports one; any other
refusal of the study names the file and what differs: an error of a reader or check of
the `cc` commands that names none of the files it is about gets them in front. Then,
for each combination, the stage computes each policy's max excess over the settings,
the first setting where it occurs, a 95% bootstrap interval of its excess there, drawn
as `confirm` draws those of the main results, its mean excess over the settings, how
many settings have an excess above A1's bar, a reference line and not a verdict, its
max excess over the settings of each value of a and of each inner reader, and the
quantities of A1, A2 and A4 without their bars. For each measured charged pair it also
computes each policy's smallest and largest max excess at the corners. The corners are
the four pairs made of the ends of the charged pair's two 95% Wilson intervals, with
the decisions kept. With the decisions kept, the mean cost of every policy but the
hindsight oracle is linear in the two rates, so its excess in a setting, that cost over
the smallest of the price-blind mean costs, is quasi-convex in them and largest at a
corner of the box of the two intervals. For those policies the largest of the max
excess over the four corners is therefore an upper bound of the max excess over the
whole box; the smallest of the four is not a lower bound; and the box of two separate
95% intervals is not a joint 95% region. Every percentage of the report is a share of
the read's cost, as in the other reports. The profiles sonnet-5.5 and opus-5.5 have the
same price ratios and no price tier, so their settings count twice in each count and
mean, and the stage computes their costs once.

**Outputs.**

| File | Holds |
| --- | --- |
| `reread_summary.json` | `seed`, that of the bars in `confirm_summary.json`; `resamples`, `policies`, `price_blind`, `bars` and `bars_sha256` as that file holds them; `source` (as in `token_scale_summary.json`); `study` (each study file read with its SHA-256, the model, and the hashes of the main plan and the calibration plan); `checks` (`main`, `decisions`, `as_frozen` and `study`: how many values or decisions each step compared and that they are equal); `rates`, one record per pair in the order of the table above (name, role, plan, sessions counted, event and judgement, and the counts, rates and Wilson intervals with the names `cc analyse` gives them; for a fixed pair, the pair (0, 1), the rates are 0 and 1 and only the plan, sessions counted, event, judgement, counts and intervals are null); `a_values` and `settings`; and `combinations`, the 12 combinations in order, decision pair by decision pair, each with `decision`, `charged`, `max_excess` (each policy's record with its worst setting, interval, `mean_excess` and `above_a1_bar`), `max_excess_by_a`, `max_excess_by_inner` (per inner reader, each policy's max excess and count of settings above A1's bar), `quantities` (A1, A2 and A4, with `bar` null), `corners` (the four pairs, and each policy's smallest and largest max excess over them; null for the main scenario) and `blocks` (each setting's dataset and costs, in order) |
| `reread.md` | the source and the kind of result, the study's files with their SHA-256, what the stage computes, the four checks and the limits; the rates; an overview of the policy of A1 in each combination, its max excess with its worst setting, interval, mean excess and count of settings above A1's bar, and its max excess per inner reader; then for each combination each policy's max excess with its worst setting, interval, mean excess, count of settings above A1's bar and corners, and its max excess at each a |

Both files are byte-identical across runs on the same inputs with one Python. That is
not guaranteed between a Python before 3.12 and one from 3.12 on: the ledger adds
floats with the built-in `sum`, which is more accurate from Python 3.12 on, so a cost
priced on the ledger can differ in its last bits between versions, and a value of the
summary that sits on a rounding boundary can then differ in its last printed digit.
The report is rendered from the rounded values of the summary file, so it can be
rendered again from that file alone.

**Limits.** The frozen test plan says that measure B3 measures how far real behaviour
is from the main scenario and that the write-up recomputes the offline results with
the measured rates. The combination of the decision pair as frozen with the charged
pair whole file by the end, live judgement is that recomputation: the two rates of B3,
with the rules as they were frozen. The plan did not say how a rate grouped by the
live judgement enters a model whose hits and misses are offline ones; here the rate of
B3 after a live hit is charged after an offline hit, and its rate after a live miss
after an offline miss. Every other pair and every other combination was chosen after
the sessions had been seen. This stage was added to excerptbench after the preregistered
confirmatory run had been made, so for that run its report is an analysis added
afterwards. Nothing here has a bar, and nothing here judges a hypothesis. The rates
were measured with one reader, bm25-nodes@4, one model and one question per session,
and the stage applies them to every inner reader, profile and regime; for the two
other inner readers that is an assumption. The cost model still has two shapes of
passage session, the reader's calls alone or followed by one call that reads the rest
of the file, so a further read that is not the rest of the file is either ignored or
priced as the rest. The intervals resample the test documents and do not include the
uncertainty of the rates; the corners give a rough view of it. Costs are predictions
from the cost model at list prices, not metered bills.

## Test

```
cd bench
python -m pytest -q
EXCERPTBENCH_DATA=/path/to/benchdata python -I -m pytest -q tests/test_real_data.py
```

The tests build small synthetic fixtures and refuse network connections. The
real-data tests skip unless `EXCERPTBENCH_DATA` is set.

## Datasets

- QASPER papers become Markdown: the title, the abstract, then each section as a
  heading at its nesting depth, then its paragraphs. Evidence that names a nested
  section is matched to that section's heading.
- QASPER evidence that points at a table or figure (`FLOAT SELECTED: ...`) is
  dropped from the annotator's set, since tables and figures are not in the
  rendering. An annotator set whose text evidence is all gone, or whose text is not
  found, is dropped entirely. So a question can count as a hit on its text alone
  although every annotator set that survived lost a table or figure part
  (66 of the 892 included dev questions). The retrieval summary counts,
  beside the exclusions, the questions that cite a table or figure, those where some
  or every kept set lost one, and the annotator sets dropped; and it reports recall
  on a `text only` subset, the questions none of whose annotators cited a table or
  figure.
- ConditionalQA pages become Markdown from their HTML elements: headings,
  paragraphs, list items and tables. The scenario-plus-question query is also
  scored in `retrieval`, as a second query variant.
- Lines that Markdown would read as headings, code fences or quotes are escaped.
- A question is excluded when it is unanswerable (every annotator said so), when
  its evidence is only tables or figures, when it has no evidence, or when its
  evidence is not found in the rendering. The summary counts each reason.
- Evidence is matched on canonical text: lowercase words of letters and digits, on
  word boundaries. Strict recall counts only annotators whose units have at least 8
  words and occur once in the document, so a match cannot be a coincidence elsewhere
  in the file. Any-unit recall (the lenient rule) counts a question when at least one
  unit of one annotator was delivered, and coverage is the largest share of one
  annotator's units that was delivered.
- Train is the calibration split and dev the test split. Calibration supplies the
  miss rates, share bins and size groups of the break-even policies, the tuned
  thresholds and the choice of passage setting. Nothing is fitted on the test split.

The live study reads three more sets through `load`, which accepts the splits listed
in `datasets.LIVE_SPLITS` and refuses any other with a clear error. The pilot's
`DATASETS` and `SPLITS` are unchanged.

- The QASPER v0.3 test split (`load("qasper", root, "test")`) is rendered and
  matched like train and dev: 416 papers and 1,451 questions, of which `prepare`
  keeps 1,310 (79 unanswerable, 42 with only table or figure evidence, 20 without
  evidence). The evaluator script in its archive is not extracted. The README files
  in the two archives state no license; the maintainer's dataset card states CC BY 4.0.
- QuALITY v1.0.1, HTML-stripped, train and dev: multiple-choice questions with four
  options on long articles (Project Gutenberg fiction, Slate magazine pieces from the
  Open American National Corpus, and a few other non-fiction articles). Each line of
  a file is one article with the questions of one writer. Lines with the same article
  id, title and text become one document with their questions merged: every article
  is on two lines, so train has 150 documents and 2,523 questions, dev 115 and 2,086.
  A line whose title or text differed would become a document of its own, `<id>.2`.
  A document is a `# title` heading, then the article's paragraphs. A paragraph ends
  at a blank line or before a line that does not start with whitespace: some articles
  have one paragraph per line, others wrap paragraphs over indented lines. Each
  paragraph is collapsed to one line and escaped as above, so article text cannot
  become a heading, fence, quote or tag line. The first paragraph usually repeats the
  title. Where the HTML stripping put an emphasised word on a line of its own, that
  word becomes a short paragraph. Questions and options are collapsed to one line each,
  and the gold label becomes a 0-based index. A question without a gold label is
  skipped and counted (none in train or dev). The questions have no evidence, so
  `prepare` excludes them all as `no evidence`. Not fetched or not used: the HTML
  files, the QuALITY test split, the writer label, the validation records and the
  article metadata. The repository's README states no license for the data as
  a whole; each record names its article's license in `license`: the Project Gutenberg
  License, the Open American National Corpus license
  (`https://www.anc.org/OANC/license.txt`) or CC BY 4.0.
- The filler is 16 source files of CPython 3.12.0, listed in `datasets.FILLER`.
  `load_filler` returns them as (name, text) in that order, decoded as UTF-8: 423,546
  tokens by `excerptbench.tokens`. They are read as text only. The LICENSE file at that tag
  states that Python is licensed under the Python Software Foundation License Version
  2; `logging/__init__.py` and `tarfile.py` also carry their own permissive notices in
  their text.
- **Held out:** the QASPER test split and the QuALITY dev split are the test sets of
  the live study. Do not use them for retrieval or policy experiments, and do not run
  any reader on them, before the study's predictions are committed. So far only their
  structure (counts, eligibility, document sizes) has been looked at.

## Readers

| Reader | What it delivers |
| --- | --- |
| `whole` | the raw Markdown file in one call |
| `bm25-nodes@k`, k = 1, 2, 4, 8 | the engine's search: the k best nodes by BM25 |
| `bm25-passages@4xp`, p = 1, 2, 3 | the 4 best nodes, keeping the p best passages of each |
| `share-rule@0.8` | the engine's `read` with defaults: whole when the predicted share is at least 0.8 |
| `grep-1call` | up to 3 query terms (stop words and question words removed), rarest first; up to 8 matching lines, each with one line of context, in one call, without line numbers |
| `grep-2call` | the matching lines in one call, then the same windows as `grep-1call` in a second |
| `oracle-evidence` | the shortest annotator's evidence only: a lower bound, not a reader |

Node renderings include node headers, so a node reader can deliver more tokens
than the raw file. Share is delivered tokens over file tokens and can pass 100%.

Covered tokens are the tokens of the file's own text that a delivery contains. The
token estimator is additive over lines (no counted piece spans a newline; the tests
check this), so coverage is counted by lines. The grep readers know which file lines
their windows hold; for `grep-2call` the hit lines of the first call recur in the
windows and add nothing. For the engine-rendered readers, each non-empty delivered
line that equals a non-empty file line, both stripped of surrounding whitespace,
counts, at most as many times as that line occurs in the file. Node headers,
omitted-passage markers and the partial-node hint are therefore not covered. `whole`
covers the file; for `oracle-evidence` coverage is not defined. Always
0 <= covered <= file tokens. The report gives mean delivered and covered tokens and
the overhead share (delivered tokens that are not new file text, over delivered
tokens) per reader.

## Cost model

Costs are in units of one fresh input token. A profile prices a cache write at
`w`, a cache read at `r` and an output token at `o`.

| Profile | USD per million input | w | r | o |
| --- | --- | --- | --- | --- |
| haiku-5.5 | 0.10 (0.50 over 100,000 prompt tokens) | 1.25 | 0.10 | 5 |
| sonnet-5.5 | 2.00 | 1.25 | 0.05 | 5 |
| opus-5.5 | 4.00 | 1.25 | 0.05 | 5 |
| fable-5.2 | 8.00 | 1.25 | 0.025 | 5 |
| uncached | not priced | 1 | 1 | 5 |

The ledger bills call by call. A warm call reads the previous call's prompt from
the cache at `r`, writes the previous output plus the new text at `w`, and pays `o`
for its own output. A cold call writes its whole prompt at `w`.

haiku-5.5 is priced by prompt length, as its price page states: a request whose
prompt (all of its input tokens, cache reads and writes included) is over 100,000
tokens pays five times every price (input, cache writes, cache hits and output, in
the same ratios), and each request is priced on its own. The ledger applies this per
call. Costs stay in units of one fresh input token at the base price, so USD is
always units times the base USD price. The closed forms below assume one set of
prices for the whole session: they hold when every call of a session is at or below
the threshold, and, times 5, when every call is above it. A session that straddles
the threshold is priced on the ledger. `simulate` classifies every case of its
ledger check as below, above or straddling, checks the closed forms exactly on the
first two and counts the third; `predict` uses the ledger for straddling sessions
and records how many question costings needed it; the repeated-lookup grid is priced
on the ledger throughout.

A read sits in a session: C0 cached tokens, a user turn of u = 50 tokens, a tool
call of a tokens, the tool results, an answer of 200 tokens, then T later calls that
each add 100 tokens and output 100. Costs are net of everything the policies
share. With h(T) = w + r*T and R = r*C + o*a + a*h(T), the price of one extra call
when its prompt is C tokens:

- whole: F*h
- partial: P*h + q*(R + P2*h), where q is the miss rate and P2 what a miss reads next
- break-even file size, a miss repeats a read of P: F* = (1 + q)*P + q*R/h
- break-even file size, a miss reads the rest: F* = P + q*R/((1 - q)*h), never when q = 1

F* depends only on price ratios, so it is the same below and above the haiku-5.5
threshold, but it does not hold for a session that straddles it.

The simplified R = r*C + o*a leaves out holding the tool call itself. It
understates R by a*h(T); `simulate` reports by how much.

## Policies

`predict` scores ten policies per question on the test split, for each inner
reader, cached profile and regime: C0 in 5,000, 50,000 and 150,000; T in 1, 10
and 50; a = 150, with 60 and 400 as sensitivity. The inner readers are
`bm25-nodes@4`, `grep-2call`, and the passage setting with the lowest always-inner
cost on the calibration split at sonnet-5.5, C0 = 50,000, T = 10, a = 150. Each
policy chooses whole or inner per question and pays the actual cost of its choice;
a miss of the inner reader then reads the file text it did not cover: the file's
tokens minus its covered tokens.

1. always whole;
2. always inner;
3. whole up to 1,200 file tokens, inner above;
4. whole up to 4,000 file tokens, inner above;
5. share rule 0.8: whole when the inner reader delivers at least 0.8 of the file,
   the engine's `read` default applied to this reader's delivery;
6. tuned threshold: whole up to theta, where theta gives the lowest mean cost on
   the calibration split for the same reader, profile and regime (candidates 0 and
   every calibration file size, ties to the smallest);
7. break-even: inner when its expected cost, at the calibration miss rate and with
   the question's own delivered tokens, is below the cost of reading whole;
8. break-even, binned q: the same, with the calibration miss rate of the question's
   quintile of delivered share (delivered over file tokens);
9. break-even, blind: the same from the file size alone, with the miss rate, the
   mean tokens per call and the mean covered tokens of the question's calibration
   size decile (over the questions with the most common number of calls);
10. hindsight oracle: the cheaper of whole and inner, knowing the outcome.

A bin or group with fewer than 30 calibration questions uses the reader's overall
values. Policies 1 to 5 ignore prices. Policies 5, 7 and 8 use tokens an agent
knows only after reading. Policies 5, 6, 8 and 9 were added after the results of
the first run had been seen, so their results are exploratory.

Every cost here is a prediction.

The main scenario counts strict hits (every unit of one annotator) and reads the
uncovered text after a miss. Two sensitivity scenarios, run over the nine regimes
with a = 150 only, change one assumption each: `lenient hits` (a miss is no unit of
any annotator delivered) and `whole-file follow-up` (a miss reads the whole file
again). In each, the calibration miss rates, bins, groups, tuned thresholds, the
expected costs behind the break-even decisions and the test outcomes all follow the
scenario; the passage reader is the one the main scenario chose. They store their
calibration, regret and excess records and the reference-regime blocks, and the
report gives each its calibration miss rates, max-excess table and reference-regime
cost table. They are checks of how much the conclusions lean on an assumption, not
alternative results. `sensitivity --out` on a confirmatory run's directory runs both
over all 27 regimes, from a stage that was added after that run (see Token scale,
sensitivity and annotators).

Break-even is compared with every other policy except the oracle, per question,
with a 95% interval that resamples documents. The table that counts the regimes
whose interval excludes zero is descriptive: there is no adjustment for the many
comparisons, the cases overlap (opus-5.5 repeats sonnet-5.5), and in a check with
other bootstrap seeds about 1 to 1.5% of the classifications changed. Regret is a
policy's mean cost over the oracle's, minus 1, and excess its mean cost over that
of the cheapest of policies 1 to 5 in the same regime, minus 1; both are
summarised as a mean and a max over the nine regimes with a = 150 and over all 27.

## Repeated lookups

`simulate` takes K lookups into one file, s regular calls apart, with T_end calls
after the last. A lookup that needs more than has been delivered adds an extra
call. The strategies are: whole at the first lookup; partial throughout, min(P,
what is left of the file) at every lookup; deferral at lookup j, the same until
lookup j, which reads the rest; and an online rule that reads P tokens per lookup
until the extra-call cost it has spent reaches the cost of holding the unread
remainder for the calls left, then reads the rest. The online rule is given the true
number of calls left in the session, which no agent knows (it is not told how many
lookups will follow), so it is a reference point with that knowledge of the future,
not a rule an agent could run as it stands. Every session is priced on the ledger
with each call at its own haiku-5.5 tier; `simulate` counts the grid points whose
sessions straddle the threshold. The hindsight optimum is the cheapest of whole,
partial throughout and every deferral, for the actual K.

A rule that does not know K must choose its first read before K is known. For each
grid point other than K and each K in the grid, rw(K) is the cost of starting
whole and rp(K) the cheapest cost of starting partial, each over the optimum. No
deterministic rule has a worst ratio below min(max rw, max rp), and no rule at all,
randomised or not, below the minimum over pi in [0, 1] of the max over K of
pi rw(K) + (1 - pi) rp(K). `simulate` computes that minimum exactly: as a function
of pi it is convex and piecewise linear, so it is evaluated at 0, at 1 and where
two lines cross. It also reports the online rule's ratio to the optimum, checks
the ledger against the closed forms on a grid, and tabulates F*.

## Live study runner

`python -m excerptbench live` runs the paid part of the study: agent sessions against the
Anthropic Messages API with exact metering, a hard spend cap and a journal that a
run can resume from. It is the only part of `excerptbench` that can make model calls,
and only with `--client anthropic` (the default of `prepare --counts api` and
`run`). Everything else in this section also works with `--client fake`, a
deterministic stand-in that simulates prompt-cache accounting and a scripted agent.

Status: the runner has been exercised only with the fake client and with the real
SDK against a local stub server. It has never been run against the real API, and
no paid call has been made with it. Treat a first real run as a test of the runner
itself: use the `smoke` preset and a small `--max-usd`.

The real client needs the SDK (Python 3.10 or later):
`pip install -e 'bench[live]'`. It reads the key from `$EXCERPTBENCH_ANTHROPIC_API_KEY`
(or the variable named by `--key-env`) and talks to `https://api.anthropic.com`
unless `--base-url` says otherwise. Before it builds the SDK client it removes every
`ANTHROPIC_*` variable from its own environment and passes the key and the base URL
explicitly, so no credential or setting of another tool's session can reach a
request. It prints the base URL and the variable's name, never the key, and the key
is never written anywhere. The SDK's own retries are off; the runner retries, so
that every attempt is reserved against the cap and journaled.

```
python -I -m excerptbench live spec --preset smoke --models haiku --out smoke.json
python -I -m excerptbench live prepare --spec smoke.json --data /path/to/benchdata --run runs/smoke
python -I -m excerptbench live plan --run runs/smoke
python -I -m excerptbench live run --run runs/smoke --max-usd 5
python -I -m excerptbench live status --run runs/smoke
```

| Stage | Does |
| --- | --- |
| `spec` | writes a preset run specification (`smoke`, `calibration`, `confirmatory`); the numbers live in `excerptbench/live/spec.py` |
| `prepare` | samples the questions, orders the sessions, cuts the filler for every model and context, and counts tokens: with the token counting endpoint (`--counts api`, free, needs the key) or the estimator (`--counts estimate`, for tests and dry runs; `run` then refuses the directory with a real client unless `--allow-estimates`) |
| `plan` | a dry run from the cost model with stated assumptions: sessions, calls, tokens and USD per block and arm, warm-up and keep-alive overhead, the total and the total times 1.5, wall clock; writes `plan.md` and `plan.json` |
| `run` | runs or resumes the sessions; `--max-usd` is required; `--workers`, `--max-seconds`, `--blocks`, `--repeats` |
| `status` | progress and spend per block and arm, from the journal |

A run directory is self-contained: `spec.json`, `assignment.json` (every session in
run order), the sampled questions and their documents, the filler, the token counts
and `prepared.json` with the SHA-256 of each; `run` refuses a directory whose files
changed after `prepare`.

**Sampling.** Questions are ordered by the SHA-256 of seed, dataset and question id,
and drawn per block and corpus round-robin over the terciles of document size: the
next question this model has not used, from a document with fewer than two
questions in the block, preferring questions no model has used. Every arm of a
block gets the same questions; question i runs the arms rotated by i.

**Sessions.** Every request of a block and tool family has the same model, tools,
system (instructions, then the reference material with the one explicit cache
breakpoint), top-level `cache_control` and `output_config` (`effort`), and nothing
else: no thinking setting, sampling parameters, tool choice, betas or streaming.
History is append-only and the assistant content, thinking blocks included, is sent
back exactly as received. Each session starts with a unique nonce, so sessions share
nothing after the cached prefix. The arms are `whole` and `nodes` (tools
`read_file`, `read_more`), `grep` (`grep`, `read_lines`) and `index` (the engine's
`excerpt_index`, `excerpt_resolve`). After `tool_cap` tool-result messages a tool
call gets an error that asks for an answer, and two more tool-calling turns end the
session (`tool_cap`). After the answer come the later turns, short unrelated tasks that
measure what holding the file in context costs.

**Cache.** Before the first session on a prefix (model, context, family) the runner
sends a warm-up (`max_tokens` 0, no top-level `cache_control`) whose usage gives the
exact prefix size, and it sends the same request as a keep-alive when a prefix the
active block still needs has been idle for `keepalive_seconds` (200 of the 300
second lifetime). A first call that reads less than half the prefix from the cache
ends the session as `cold_start`; the prefix is warmed again and the session runs
again as a new attempt, at most `max_attempts` times. Every later call records the
cache read it should get and whether it got it (`cache_ok`).

**Spend.** Each call is priced from its raw usage with `costs.PROFILES` (five-minute
and one-hour writes, reads, fresh input and output, at the tier of its own prompt),
in exact arithmetic. Before each request the runner reserves the worst case (every
prompt token at the dearest input price, `max_tokens` of output, at the tier of
that bound) and sends nothing if spent plus reserved plus that would pass the cap; a
session starts only if 1.5 times its expected cost fits too. A request that failed
after it may have reached the server (a dropped connection, a timeout) is charged
its whole reservation. Spend journaled by earlier invocations, and reservations a
crash left open, count toward the cap.

**Errors and exit status.** Authentication, permission and billing errors stop the
run at once (exit 2), and so does the API's spend limit (reason `budget`, exit 3).
Other 429 and 529 responses pause every worker with exponential backoff that honours
`retry-after`; after 8 pauses without a success the run stops (`rate_limit`, exit
3). A 400 ends the session as `error` (a later invocation retries it), and 5
consecutive session errors stop the run (exit 2). 5xx responses and connection errors
are retried 4 times in place, a timeout once. `run` exits 0 when every selected
session is finished, 3 when it stopped early or left sessions that a later
invocation will retry, and 2 on fatal errors or when sessions used all their
attempts.

**Journal.** `journal.jsonl` in the run directory is the contract with the analysis:
one JSON record per line, written by one process at a time (`journal.lock`),
flushed per line and synced at every `session_end` and `run_stop`. The record types
are `run_start`, `prefix`, `reserve`, `session_start`, `call`, `call_error`,
`tool`, `session_end` and `run_stop`; `excerptbench/live/journal.py` lists their fields.
Model output and tool inputs are written in full; the key, request headers and full
prompts never are. A crash can leave a cut last line: readers ignore it, and the
next writer moves it to `journal.tail.N` before appending. On resume a session is
finished when it ended `ok`, `refusal`, `truncated`, `tool_cap` or
`unexpected_stop`; other attempts, and sessions a crash cut off, run again as new
attempts. The cost of a session truncated after t later calls is the sum of `usd`
over its lookup calls and its first t later calls (`later_index`).

The tests run everything against the fake client, and drive the real SDK against a
stub server on the loopback interface; those tests skip when the SDK is not
installed.

## Sessions with the command-line agent

`python -m excerptbench cc` runs real sessions of a command-line coding agent (Claude
Code, `claude -p`) on a subscription login and records what every session cost in
tokens. Each question is asked twice, in two fresh sessions, once per arm. Both arms
give the agent the same instructions, the same question turn and the same two
tools, `read_file` and `read_more`, served by a small MCP server named `docstore`
(`mcp__docstore__read_file`, `mcp__docstore__read_more`) in this package
(`excerptbench/cc/server.py`) through the live study's workspace
(`excerptbench/live/tools.py`). Only the server behaves differently: in `whole` the first
read delivers the whole file; in `nodes` it delivers the four sections that best
match the agent's query, and `read_more` delivers the rest.

Status: the runner has been tested against a stand-in for the agent
(`excerptbench/cc/fake_claude.py`) and with the real agent, version 2.1.326: three smoke
sessions and twenty trial sessions on train questions ran to the end, all with
status `ok` and two model calls each, and in every session the price computed here
equals the agent's own figure. Run `check` and `smoke` first, and compare what they
print with the assumptions at the end of this section.

It needs Python 3.9 or later and nothing else: no package has to be installed. From
the repository root:

```
PYTHONPATH=bench:src python3 -m excerptbench cc <command> ...
```

**What it measures.** For every model call of a session: fresh input tokens, cache
writes (5-minute and 1-hour), cache reads and output tokens, as the agent reports
them in its output stream. Which tools the agent called and with which queries. What
the server delivered, judged against the question's evidence as in the live study.
Whether the agent fell back to `read_more` or to a second read. The final answer and
its F1 against the QASPER references.

**What it cannot measure.** Prices are estimates: the bench's list prices
(`costs.PROFILES` through `live.meter.price`) times the recorded tokens. A
subscription is not billed per token, and the agent's `total_cost_usd` is its own
estimate. The agent's built-in system prompt and tool definitions are not visible;
only their size shows, as the cache read or write of the first call. Calls the agent
makes on its own (a helper model, for example) show up in `modelUsage` and in the
agent's cost, not in the per-call records; model calls the stream shows on behalf
of a tool call (side calls) are priced with their own model's profile. Every model of
`init-config` has a price profile (`PROFILE_OF` in `excerptbench/cc/spec.py`, matched by
prefix, so a dated model id matches too); a call whose model has none keeps its
tokens, gets no price and sets the flag `unpriced_call`.

**Safety rules.** The person who runs the study must never be billed.

- Subscription login only. Before any session, `claude auth status` must report a
  login with `authMethod` `claude.ai`, the vendor's own API (`apiProvider` missing or
  `firstParty`) and a plan (`subscriptionType`). The check runs again after every
  session that ended as `error` or `timeout`. The identifying fields of that output
  are never kept, printed or written.
- A clean environment. The agent gets exactly `HOME`, `USER`, `LOGNAME`, `SHELL`,
  `TERM`, `TMPDIR`, `LANG`, `PATH` (the agent's own directory and the system
  directories) and the study variables `CLAUDE_CODE_DISABLE_CLAUDE_MDS`,
  `CLAUDE_CODE_DISABLE_AUTO_MEMORY`, `ENABLE_TOOL_SEARCH`,
  `ENABLE_CLAUDEAI_MCP_SERVERS`, `MAX_MCP_OUTPUT_TOKENS`, `DISABLE_AUTOUPDATER` and,
  unless the configuration says `default`, `CLAUDE_CODE_PROMPT_CACHE_TTL`. Nothing
  else is inherited. Names that start with `ANTHROPIC_`, `CLAUDE_CODE_USE_`,
  `CLAUDE_CODE_OAUTH`, `AWS_`, `GOOGLE_`, `VERTEX` or `AZURE_`, and a few more, are
  refused even if they get in.
- A locked command line. The agent's path must be absolute, so a bare `claude` is
  never looked up, and the configured command is either that path alone (`claude`)
  or the stand-in (`<python> -I <abs>/fake_claude.py --fake-scenario <file>`). Every
  session runs with `--tools ""`, our server only (`--mcp-config` with
  `--strict-mcp-config`), the two tools allowed, `--permission-mode dontAsk`,
  `--max-turns`, `--max-budget-usd`, `--no-session-persistence`,
  `--disable-slash-commands` and `--setting-sources ""` (or `--safe-mode`, or both).
  The command line is checked against a closed list of flags before every start: an
  unknown argument, a repeated flag, a flag without its value or with a bad value is
  refused, and so are `--bare`, `--dangerously-skip-permissions`,
  `--allow-dangerously-skip-permissions`, `--fallback-model`, `--settings`,
  `--add-dir`, `--plugin-dir`, `--agents`, `--continue`, `--resume`, `-c`, `-r`,
  `--system-prompt` and `--betas`, in any spelling (`--flag=value` included). No shell
  is involved anywhere.
- Stops. The run stops at once, and the agent's whole process group is killed, when
  its stream shows an API key (`apiKeySource` other than `none`), a tool other than
  the two and the configured `tolerated_tools` (in the init line, or as a tool call of
  any kind, main loop or side call: `foreign_tool_call`), a refusal of the tool server
  (an `mcp_server_errors` entry that names it: `server_refused`), a missing tool,
  another MCP server, a plugin other than the configured `tolerated_plugins`, another
  model (in the init line, a main-loop message, or
  `modelUsage` beyond `<synthetic>` and the configured `helper_models`), usage beyond
  the plan (`overage`), extra usage switched on for the account (`overage_enabled`), a
  reached usage limit, a line of the agent's output before its init line (`no_init`),
  or something a guard needs in a shape the runner does not understand (`shape`: for
  example an init line whose tools are not a list, a repeated JSON key, or an
  unreadable line that mentions overage). Rate-limit information is looked for on
  every line, whatever its type. A guard stop needs an answer before the run goes on
  (see below); the stopped session then runs again with the next attempt number.
  Every session runs in `session_cwd`, an empty directory outside any git checkout
  (a `.DS_Store` file does not count; the preflight notes it). `check`, `smoke` and
  `run` create that directory when it is missing.

**Commands.**

| Command | Does |
| --- | --- |
| `init-config` | writes a configuration: the agent's absolute path, the session directory, the model (`haiku`, `sonnet`, `opus`, `fable`), the cache lifetime (`5m`, `1h`, `default`) and the isolation (`sources`, `safe`, `both`); `--tolerate NAME ...` adds tool names to its `tolerated_tools`; `--max-budget-usd X` sets `max_budget_usd` (default 0.25); `--helper-model NAME ...` (the same model names) sets `helper_models`; `--files-cwd DIR`, `--plugin-dir DIR`, `--plugin-sha256 HEX` and `--max-turns-files N` set the fields that only plans of protocol cc-2 use |
| `check` | the preflight alone: the kind of agent (`claude` or `stand-in`), version, login (with `plan_tier`, the login's `planTier`, for information only), environment names, the command line of a session; exit 3 when it fails; `--keys` adds the key names of the login check's JSON with the type of each value, never a value, even when the login check refuses |
| `smoke` | one session on a built-in document of six short sections (`--big N` pads it to about N tokens), then a JSON summary with a `shape` object; `--tolerate NAME ...` adds tool names to `tolerated_tools` for this session only |
| `plan-trial` | a trial plan from QASPER train: questions round-robin over three size strata, one document each, both arms adjacent in an order fixed by the seed; `--max-file-tokens N` (default 1000000) leaves out documents above N tokens |
| `offline-rows` | the study's offline table from the offline stage's rows (see "The study" below) |
| `plan-study` | a study plan (`calibration`, `exploratory`, `main`, `secondary`) from the offline table (see below) |
| `plan-installed` | a plan of protocol cc-2, the test of the plugin as installed, on questions of a cc-1 plan (`--base PLAN`): `--per-stratum N` from each size stratum, all those of `--first PLAN` before any is drawn, and one session per question in each of `--arms ARM ...` (`whole`, `nodes`, `builtin`, `plugin`, `plugin-only`); `--kind rehearsal` is for the split train, `--kind installed` for the split test |
| `check-plan` | checks a plan against the data and, with `--predictions DIR`, its predictions (see "Checks before a run" below); no preflight, no session, nothing written |
| `lists` | for protocol cc-2: starts one session in each of `--arms ARM ...` exactly as `run` would, reads its first line, ends it there, and writes the tools, plugins and servers that the agent shows to `--out FILE`; exit 3, with a line for each problem, when an arm does not show what it must |
| `run` | runs or resumes a plan; `--limit N` finishes at most N sessions; `--break-lock` removes a stale lock; `--ack-stop REASON` answers a stop that needs one; `--predictions DIR` gives a `main` or `secondary` plan its predictions (required for those kinds, refused for the others); `--stop-at-utilization U` stops at a weekly utilization of U or more; `--stop-at-usd X` stops once the run's spend is X USD or more (see below for both); `--lists FILE` gives a plan of protocol cc-2 its lists file and `--plan-sha256 HEX` names a plan of the kind `installed` by its hash (required there, both refused for plans of cc-1) |
| `status` | the kind of agent, counts by status and arm, tokens by kind, price (its `usd` is the run's spend as `--stop-at-usd` counts it), the last rate-limit reading and its weekly utilization (`weekly_utilization`, or `none`), the last stop, a stop waiting for `--ack-stop`, the agent's process group if one was left behind, whether the plan is complete |
| `export` | one compact JSON line per final session; `--out FILE` writes the lines to FILE, which must not exist, and prints `<file>: N sessions, sha256 <hex>` |
| `calibrate` | medians and ranges per arm for sizing a study (see below); refuses (exit 2) a run made with the stand-in unless `--allow-stand-in` is given |
| `compare` | for protocol cc-2: the arms side by side, without bars: costs, calls, seconds, reads, which tools the agent picked (see "The plugin as installed" below) |
| `earlier` | for protocol cc-2: what an earlier cc-1 run gave on the questions of a plan (see there) |
| `same-search` | for protocol cc-2: whether the study's search and the plugin's search deliver the same text for every question of a plan (see there); no agent, no model |
| `params` | the parameters of the predictions from export files of a plan on the split train (see below) |
| `predict` | the predicted session costs of a plan and their manifest; `--allow-other-instructions` takes parameters of another instruction variant than the plan's (see below) |
| `analyse` | the study's measures from export files, the plan and its predictions (see below) |
| `picks` | what the same records say beyond the measures, all of it chosen after the sessions ran and without bars: a constant guess against the predictions, picks of one arm per question, the offline size rule replayed with the session costs, the cost formulas with more context (see below) |
| `review` | further numbers from the same records, without bars: what the two starts cost in cents, in calls, in seconds and from a cold cache, the answers by what the first read held, second searches, the recorded calls priced again with more context, the order of the plan; a review of the draft write-up first computed numbers of this kind on 25 December 2026, and the command was added on 26 December 2026 (see below) |

```
PYTHONPATH=bench:src python3 -m excerptbench cc init-config --claude /opt/homebrew/bin/claude --session-cwd ~/cc-sessions --model haiku --out cc.json
PYTHONPATH=bench:src python3 -m excerptbench cc check --config cc.json
PYTHONPATH=bench:src python3 -m excerptbench cc smoke --config cc.json --run-dir runs/smoke-nodes --arm nodes
PYTHONPATH=bench:src python3 -m excerptbench cc plan-trial --data /path/to/data --seed 1 --questions 10 --out trial.json
PYTHONPATH=bench:src python3 -m excerptbench cc run --config cc.json --plan trial.json --data /path/to/data --run-dir runs/trial --limit 4
PYTHONPATH=bench:src python3 -m excerptbench cc status --run-dir runs/trial
PYTHONPATH=bench:src python3 -m excerptbench cc export --run-dir runs/trial > trial.jsonl
PYTHONPATH=bench:src python3 -m excerptbench cc calibrate --run-dir runs/trial
```

Every command exits 2 with one line on stderr on a usage error or a refusal: an
input file that cannot be read or is not accepted (not UTF-8, not valid JSON, a
number that is not finite or has more than 15 digits, a key repeated in one object,
a value of the wrong type or out of range, a plan and predictions that do not belong
together), a locked run directory, a stop that needs an answer. The journal is the
exception: it is read as the runner writes it, a line that is not a journal record
is refused, and a record edited by hand into another shape can end in a traceback.
`run` and `smoke` exit 0 when
the plan is complete, the limit is reached, or the weekly ceiling of
`--stop-at-utilization` or the spending ceiling of `--stop-at-usd` is met, 3 on a
stop (the preflight included), 4 when two sessions in a row ended as `error` or
`timeout` after their retries, 5
when the agent's version changed during the run, 6 when a session record could not
be built or written, 130 on Ctrl-C, 143 on SIGTERM and 129 on SIGHUP. An unexpected
exception writes a `run_stop` with reason `crash` and the exception's class name
before the traceback. The configuration also sets `max_turns` (8), `max_budget_usd`
(0.25), `timeout_s` (300, the limit for a session without a result line),
`exit_grace_s` (10, how long the agent may stay after its result line), `retries`
(1 more attempt after an `error` or `timeout`), `sleep_s` between sessions,
`max_file_tokens`, `tolerated_tools`, `tolerated_plugins`, `helper_models` (model ids
that may appear in `modelUsage` besides the configured one) and `python_cmd`, the interpreter that
starts the server (`python -I -B excerptbench/cc/serve.py`, which finds the checkout from
its own path and writes no bytecode into it).

**Processes and signals.** The agent runs in its own process group with its
standard input at end of file. However a session ends (exit, error, guard stop,
time limit, signal, exception), one helper reaps the whole group: it waits up to
0.5 s for the group to empty, then sends SIGTERM to the group, waits up to 5 s,
sends SIGKILL and waits up to 2 s more; at the time limit SIGINT comes first, and on
a guard stop or a signal SIGTERM is sent at once. A group that is still not empty
sets the flag `survivors`. SIGINT, SIGTERM and SIGHUP are blocked while a session
runs and while the helper works, so a second Ctrl-C cannot cut the cleanup short;
`run` and `smoke` treat SIGTERM and SIGHUP like Ctrl-C (run_stop reason
`signal:TERM`, `signal:HUP` or `interrupted`), close the journal and remove the
lock, so the run resumes without `--break-lock`. Once the result line has been read
the result settles the session: an agent that does not exit within `exit_grace_s`
is reaped and gets the flag `lingered`, and its status is what the result says.

**A stop that needs an answer.** A run that ended on a guard stop during a session,
on a change of the agent's version, or on a session record that could not be written
(`record_error`) writes `"needs_ack": true` in its `run_stop`. The next `run` refuses
to start (exit 2, one line naming the reason and its time) until it is repeated with
`--ack-stop <reason>` naming exactly that reason, for example
`--ack-stop stop:foreign_tool_call`; the new `run_start` records it as `acked`. Deal
with the cause first. Stops before any session (preflight, login check, prepare)
and signals need no answer.

**Session status.** `ok`; `no_final_line` (the answer has no `Final answer:` line);
`max_turns`; `budget` (the agent's `--max-budget-usd`); `error` (no result line, an
error result, a non-zero exit, or the server not connected); `timeout`; `guard` (a
stop); `interrupted`; `record_error` (the record could not be built; a minimal one
is written instead). The first four are final. `error` and `timeout` run again up
to `retries` more times, each attempt with its own nonce, directory and record.
`interrupted` sessions run again when the run is resumed, and `guard` and
`record_error` sessions once the stop has been answered with `--ack-stop`.

**Run directory.**

- `config.json`, `plan.json`: written by the first invocation; a later invocation
  must bring the same ones, and the same predictions: the SHA-256 of its
  `--predictions` manifest (none without the option) must equal the
  `manifest_sha256` of every earlier `run_start` (a `run_start` without that key
  counts as none). Otherwise `run` exits 2 with one line that names both values,
  cut to 12 characters, and writes nothing.
- `docs/<dataset>/<document>.md`: the files the server reads.
- `journal.jsonl`: `run_start` (kind of agent, configuration, hashes, the instruction
  variant `instructions`, `manifest_sha256` (the SHA-256 of the predictions'
  manifest, or null), the ceilings `stop_at_utilization` and `stop_at_usd` (each
  null when not given), preflight, and `acked` after an answered stop), one `session`
  record per attempt, `run_stop`
  (reason, detail, counts, `needs_ack`). Every line is ASCII JSON, redacted and
  synced. `journal.lock` keeps a second runner out: it holds the runner's pid and
  that process's start time (from `/bin/ps -o lstart=`), so a lock whose pid now
  belongs to another process counts as stale and `--break-lock` removes it. Every
  lock message ends by naming the lock file, which can be removed by hand as the
  last resort. If the journal ends in a torn line, the next runner moves that tail
  to `journal.tail.<N>` (the first free N) before it appends.
- `agent.pgid`: the agent's process group id while a session runs; removed once the
  group has been reaped. A runner killed with SIGKILL cannot clean up: it leaves
  `journal.lock`, `agent.pgid`, the agent and its server running, and the session
  without a record. `status` and the stale-lock message then say whether that group
  still has a live process and print the command that stops it,
  `kill -TERM -- -<pgid>`; they never send it themselves. After that, `run
  --break-lock` resumes and the session runs again with the next attempt number.
- `sessions/<n>-<arm>-a<attempt>/`: `session.json` (what the server serves),
  `mcp.json` (how the agent starts the server), `tool-log.jsonl` (one line per tool
  call, written by the server), `stream.jsonl` (every line of the agent's output,
  redacted; a line that is not JSON is kept as its length only), `stderr.txt` (the
  last 4000 characters) and `answer.txt` (the answer, scored before it was
  scrubbed; the flag `answer_scrubbed` says that the stored text differs). The
  stand-in also writes `observed.json`.

**Identifiers, in three layers.** First, what can leave the machine: the console
output of every command and what `status`, `export` and `calibrate` print. It is
built from whitelists only (numbers, booleans, the runner's own words, document and
question ids, and names that pass the name test below); the home directory at the
start of a path is printed as `~`, and `export` and `calibrate` print no path at all
(except the file that `export --out` wrote).
Second, the journal: records are built field by field from known fields, then every
value whose key is identifying is replaced by `[redacted]` and every string is
scrubbed. A key is identifying when, split into words at `_`, `-`, `.`, spaces and
case changes, it holds one of `email`, `account`, `organization`, `organisation`,
`org`, `user`, `username`, `login`, `password`, `passwd`, `secret`, `authorization`,
`cookie`, `credential`, `credentials`, `token`, `jwt` or `scope`, or both words of
(api, key), (session, key), (display, name), (full, name), (config, directory) or
(config, dir); `apiKeySource` and keys with the plural `tokens` are kept. A tool,
server, plugin or model name is shown only when it is 1 to 80 characters of
`[A-Za-z0-9_.:-]` with no e-mail address, no UUID, no run of 20 letters and digits
and none of those words; otherwise it is shown as `[withheld]`. A key name (in
`check --keys` and the `shape` object) follows the same rule, except that the words
do not count and a run of 20 or more is withheld only when it holds a digit, so
`hasExtraUsageEnabled` is shown. Unknown keys of
`usage` and `modelUsage` are dropped and counted. Third, the raw files (`stream.jsonl`,
`stderr.txt`, `answer.txt`): the same key rule, and a scrub of free text that
replaces e-mail addresses, `sk-` and `eyJ` tokens and `Bearer ...` with `[scrubbed]`
and the home directory with `~`. That third layer is best effort: other identifiers,
such as a name in an error message, can pass. These files stay on the machine; do
not share a run directory, only what the commands print.

The runner checks that the agent showed the model exactly what the server returned:
the i-th tool result in the stream must have the length and SHA-256 of the i-th line
of the tool log (flags `tool_result_altered`, `tool_log_mismatch`).

**Export fields.** `n`, `agent` (`claude` or `stand-in`), `qid`, `arm`, `stratum`, `status`, `flags`; `calls`, one
array per model call of fresh input, 5-minute writes, 1-hour writes, cache reads and
output; `identity`, for calls 2 onwards whether the call read what the calls before
it read and wrote; `tools`, the tool names in order; `first_read` (`whole`, `hit`,
`strict`, `any`, `coverage`); `fallback`; `tool_tokens`, the server's estimate per
tool result; `f1_final`, `f1_full`, `has_final` (whether the answer had a
`Final answer:` line; the text itself stays in `answer.txt`); `num_turns` and `total_cost_usd` from
the agent; `usd`, the bench's price; `wall_s`; `units`, the bench's price in the
profile's units (`live.meter.price`, not rounded); `side`, the number of side calls;
`whole_by_end`, whether the session had the whole file by its end (in `whole`, the
file was delivered; in `nodes`, every section was; null when no read delivered
anything); `reads`, the number of tool calls without an error; `manifest_sha256`,
the SHA-256 of the predictions' manifest of the invocation that ran the session (the
`run_start` before the session in the journal), null when that invocation had no
predictions, wrote no such key, or when no `run_start` comes before the session.

**Calibration.** Only for a run made with the real agent throughout (the stand-in's
numbers are made up; `--allow-stand-in` overrides this for testing). Per arm and
over the final sessions that made at least one model call: the median and range of the
number of calls, of call 1's prompt tokens, and of the tokens written, read and
output per session; the ratio of real tool-result tokens to the server's estimate;
the share of calls that satisfy the cache rule; how often call 1 read the prefix
from the cache. The ratio is approximate: the real count is the next call's cache
write minus the output of the call that asked for the tool, and that write also
holds the tool call's own framing.

**Assumptions to confirm with a smoke run.** These details of the agent are not
documented or could not be checked here. The code reads them leniently and guards
strictly, and each one is marked UNVERIFIED in the code.

- The output stream: assistant lines arrive one per completed content block,
  several per model call with one `message.id`; `message_start` carries the
  input-side usage and the last `message_delta` the final output count.
- Confirmed on a subscription login with version 2.1.326: `apiKeySource` is `none`;
  `claude auth status` has `loggedIn`, `authMethod`, `apiProvider`,
  `subscriptionType` and `planTier`, and it finds the login with the clean
  environment alone. Since then three smoke sessions and twenty trial sessions on
  train questions ran to the end with that version, all with status `ok` and two
  model calls each, and in every session the price computed here equals the agent's
  own figure. In the smoke sessions the init line listed the server `docstore` with
  the status `connected` and exactly the two tools.
- `workspace` is a reserved MCP server name in the agent: a server of that name is
  refused, and the init line shows an `mcp_server_errors` entry of type
  `reserved_name`, with no tools and no servers. That is why the server is called
  `docstore`.
- The agent lists built-in plugins of its own even with no setting source
  (`--setting-sources ""`): `cc-plugin-agents-md`, `cc-plugin-telemetry`,
  `cc-plugin-privacy`, `cc-plugin-plugin-authoring` and `cc-plugin-easel`. The
  configuration's `tolerated_plugins` names the plugins accepted (by default these
  five); any other plugin is a `plugins_loaded` stop.
- The rate-limit line has the shape seen once on a subscription account
  (`rate_limit_info` with `status`, `isUsingOverage`, `overageStatus` `rejected`,
  `unifiedWindows` and `usageScopes`); the runner reads any object under a key that
  contains `ratelimit`, or that has `isUsingOverage` or `overageStatus`, on any line.
  The `shape` object of `smoke` shows what the real agent prints: line counts by
  type (a list of `[type, count]` pairs sorted by type, so that no count sits under
  an identifying key such as `user`), key names and value types of the init line,
  the result, `usage` and each rate-limit object, and the values the guards look at.
- `ENABLE_TOOL_SEARCH=false` loads the MCP tools up front;
  `ENABLE_CLAUDEAI_MCP_SERVERS=false` keeps account connectors away;
  `MAX_MCP_OUTPUT_TOKENS=1000000` lets a whole file through in one tool result
  (otherwise `tool_result_altered` shows it); the `_meta` hint
  `anthropic/maxResultSizeChars` is harmless if ignored.
- With `--tools ""` the agent lists no built-in tool other than, perhaps,
  `EndConversation` and, beside a connected MCP server, its own MCP helper tools.
  The default `tolerated_tools` is `EndConversation`, `ListMcpResourcesTool`,
  `ReadMcpResourceTool`, `ReadMcpResourceDirTool`, `McpTaskCheck` and
  `McpTaskResumePolling`: with one server that has neither resources nor tasks the
  helpers can do nothing (a call of any of them sets the flag
  `tolerated_tool_called`). `ToolSearch` is deliberately not in the list: it would
  mean the server's tools are deferred, which changes the sessions.
- `--safe-mode` may also disable the MCP server given on the command line, which
  would end every session with a `missing_tool` stop; the default isolation is
  `sources` for that reason.
- The agent's directory on `PATH` is enough for it to start (for example, `node`
  sits next to `claude`).

### The study: plans, predictions and measures

The study runs both arms on questions drawn from an offline table, with the cost
of every session predicted before the sessions run. Its commands run in this
order. Each writes new files only and refuses (exit 2) when an output file exists,
so nothing is ever overwritten. The JSON they read (the offline stage's rows, the
offline table, plans, export files, parameters, predictions and their manifest, the
calibration summary that `picks` reads, and the configuration file) goes through
`excerptbench/cc/strictjson.py`, which refuses `NaN`, `Infinity` and `-Infinity`, a number
too large for a float (`1e999`), an integer of more than 15 digits, a key repeated in
one object and nesting too deep; the message names the file, and the line in a file
of JSON lines.

```
PYTHONPATH=bench:src python3 -m excerptbench cc offline-rows --rows confirm_rows.jsonl --out study/offline.jsonl
PYTHONPATH=bench:src python3 -m excerptbench cc plan-study --offline study/offline.jsonl --split train --kind calibration --seed 11 --per-stratum 4 --out study/calibration.plan
PYTHONPATH=bench:src python3 -m excerptbench cc check-plan --plan study/calibration.plan --data /path/to/data
PYTHONPATH=bench:src python3 -m excerptbench cc run --config cc.json --plan study/calibration.plan --data /path/to/data --run-dir runs/calibration --stop-at-utilization 0.8
PYTHONPATH=bench:src python3 -m excerptbench cc export --run-dir runs/calibration --out study/calibration.jsonl
PYTHONPATH=bench:src python3 -m excerptbench cc params --export study/calibration.jsonl --plan study/calibration.plan --offline study/offline.jsonl --out study/params.json
PYTHONPATH=bench:src python3 -m excerptbench cc plan-study --offline study/offline.jsonl --split test --kind main --seed 12 --per-stratum 100 --out study/main.plan
PYTHONPATH=bench:src python3 -m excerptbench cc predict --plan study/main.plan --offline study/offline.jsonl --params study/params.json --out study/predictions
PYTHONPATH=bench:src python3 -m excerptbench cc check-plan --plan study/main.plan --data /path/to/data --predictions study/predictions
PYTHONPATH=bench:src python3 -m excerptbench cc run --config cc.json --plan study/main.plan --data /path/to/data --run-dir runs/main --predictions study/predictions --stop-at-utilization 0.8
PYTHONPATH=bench:src python3 -m excerptbench cc export --run-dir runs/main --out study/main.jsonl
PYTHONPATH=bench:src python3 -m excerptbench cc analyse --export study/main.jsonl --plan study/main.plan --predictions study/predictions --out study/analysis
PYTHONPATH=bench:src python3 -m excerptbench cc picks --export study/main.jsonl --plan study/main.plan --predictions study/predictions --params study/params.json --calibration confirm_summary.json --out study/picks
PYTHONPATH=bench:src python3 -m excerptbench cc review --export study/main.jsonl --plan study/main.plan --predictions study/predictions --out study/review
```

An exploratory plan with the instructions `urged` gets its predictions before it
runs, from the parameters of the calibration run (instructions `neutral`); it runs
without `--predictions`, and `analyse` takes them afterwards:

```
PYTHONPATH=bench:src python3 -m excerptbench cc plan-study --offline study/offline.jsonl --split train --kind exploratory --instructions urged --seed 13 --per-stratum 20 --exclude study/calibration.plan --out study/exploratory.plan
PYTHONPATH=bench:src python3 -m excerptbench cc predict --plan study/exploratory.plan --offline study/offline.jsonl --params study/params.json --allow-other-instructions --out study/exploratory-predictions
PYTHONPATH=bench:src python3 -m excerptbench cc run --config cc.json --plan study/exploratory.plan --data /path/to/data --run-dir runs/exploratory --stop-at-usd 5
PYTHONPATH=bench:src python3 -m excerptbench cc export --run-dir runs/exploratory --out study/exploratory.jsonl
PYTHONPATH=bench:src python3 -m excerptbench cc analyse --export study/exploratory.jsonl --plan study/exploratory.plan --predictions study/exploratory-predictions --out study/exploratory-analysis
```

The seeds, sizes and ceilings above are examples. `params`, `analyse`, `picks` and
`review` refuse a record whose `agent` is not `claude` unless `--allow-stand-in` is
given (for tests).

**The offline table.** `offline-rows --rows FILE --out FILE` reads the offline
stage's rows (`confirm_rows.jsonl`, one row per question, reader and query variant)
and keeps the rows of the readers `whole` and `bm25-nodes@4` of qasper with the
variant `question`, of every split, with exactly the keys `split`, `qid`, `doc_id`,
`reader`, `file_tokens`, `tokens`, `hit`, `strict`, `any` and `coverage`: one compact
ASCII JSON line each, keys sorted, lines sorted by (split, qid, reader). Every
(split, qid) must have exactly one row of each of the two readers, with the same
`doc_id` and `file_tokens`; otherwise the error names the question. It prints the
number of questions per split and the file's SHA-256. The other commands read
either file (other readers, data sets, variants and keys are ignored, with the same
checks). Per question they use `doc_id`, `file_tokens` and, of the `bm25-nodes@4`
row, `nodes_tokens` (its `tokens`), `hit` and `strict`.

**Plans.** `plan-study --offline FILE --split train|test --kind KIND --seed S
--per-stratum N [--model haiku] [--instructions neutral|urged] [--exclude PLAN ...]
[--within PLAN] --out FILE`.

- The kinds `calibration` and `exploratory` are drawn from the split `train`, the
  kinds `main` and `secondary` from `test`. A `secondary` plan is a main plan for a
  condition added later: what this section says of `main` holds for it too. The
  instructions `urged` are allowed only with `exploratory` and `secondary`.
- Every plan file holds to this (`plan.validate`, so `run`, `check-plan` and every
  command that reads a plan refuse it otherwise): a plan of one of these four kinds
  names its kind's split, and a plan of another kind (`trial`, `smoke`) does not
  name the split `test`. The seed is an integer of at most 15 digits, `thresholds` a
  list of non-negative integers, and each session's `stratum` null or 0, 1 or 2 and
  its `file_tokens` null or a non-negative integer (`true` and `false` are not
  numbers).
- Size strata come from all of the split's questions in the table, by the rule of
  `live.prepare.corpus`: with `sizes` the sorted `file_tokens`,
  `t1 = sizes[len(sizes) // 3]` and `t2 = sizes[(2 * len(sizes)) // 3]`; a question
  is in stratum 0 when its size is below `t1`, in 1 when it is below `t2`, else in 2.
- The candidates are the split's questions in the order of
  `live.prepare.order_key(seed, "qasper", qid)`, less the questions that appear in
  the `--exclude` plans (exclusions never move the strata or the thresholds). With
  `--within PLAN` the candidates are that plan's questions in its order of first
  appearance; that plan must be of the same data set and split, with the same seed.
  This gives a nested subsample (for another model, say) with the same arm order.
- Pick k (k = 0, 1, ..., 3N - 1) is candidate k // 3 of stratum k % 3; a stratum
  with fewer than N candidates is an error. Several questions may share a document.
  Each question gives two adjacent sessions, the arm `plan.first_arm(seed, qid)`
  first.
- The plan is the usual plan object (sessions numbered from 0) with two more keys:
  `instructions`, the variant's name, and `source`, which holds `offline_sha256`,
  `per_stratum`, `kept` (the questions of the split in the table), `excluded` (the
  candidates that the `--exclude` plans removed) and `within` (the hash of the
  `--within` plan, or null). Plans without these keys stay valid and keep their
  hash; a plan without `instructions` runs `neutral`.
- It prints the file, the questions, the sessions, the questions per stratum, the
  thresholds and the plan's SHA-256. Study plans are saved as `.plan` files (JSON
  inside); nothing depends on the extension.

Plan files hold the data set's own document ids and question ids, exactly as the
data has them. So does the offline table.

**Instruction variants.** `spec.INSTRUCTION_VARIANTS` holds `neutral`, the
instructions of every session so far, byte for byte, and `urged`, the same text
with the paragraph that starts "When the user asks a question about a file"
replaced by one that ends: "If you got selected sections and they do not clearly
contain the answer, read the rest of the file with read_more before you answer. Say
that the file does not contain the answer only after you have read the whole file."
The runner gives both arms the plan's variant; `command.argv` refuses any other
text; the preflight's command line shows `<instructions>` for either; `run_start`
records the variant's name.

**Checks before a run.** `check-plan --plan PLAN --data DIR [--predictions DIR]`
checks, without writing anything: the plan file (`plan.validate`, above); the plan's
data set and split; every question with its document in the data; and, for every
session with an integer `file_tokens`, that this number equals the document's size
as the offline stage counts it (`readers.Prepared(doc).file_tokens`). With
`--predictions` it also checks the predictions as `run` does (below), and it refuses
that option for a plan that is neither `main` nor `secondary`. It does not run the
preflight (no configuration, no agent, no login check), does not check predictions
unless `--predictions` is given (so it does not refuse a main plan without them, as
`run` does), does not look at a run directory (a locked one, a stop that needs an
answer, the predictions an earlier invocation used) and runs no session. On success
it prints one line (questions, sessions, documents, the plan's SHA-256); otherwise
it exits 2 with a message that names the first mismatch. `run` makes the same size
check, before anything is written, for every plan with a `source` key.

**Which sessions count.** A session is usable when its status is one of
`runner.FINAL`: `ok`, `no_final_line`, `max_turns` or `budget`. Sessions of any other
status (`error`, `timeout`, `guard`, `interrupted`, `record_error`) are counted by
status and arm, never dropped silently. `params`, `analyse`, `picks` and `review` merge
their export files by (qid, arm): the same record twice counts once, and two different
records of one (qid, arm) are an error. Every record must have the shape of an export
line, the keys it lacks aside: `calls`, `n`, `reads`, `num_turns`, `side` and the entries of
`tool_tokens` are counts (non-negative integers); `units`, `usd` and `wall_s` are
not below 0; `f1_final`, `f1_full` and `first_read.coverage` are from 0 to 1;
`has_final`, `fallback`, `whole_by_end`, the entries of `identity` and the four
judgements of `first_read` are true, false or null; every number is finite and below
10^15 in magnitude, and a boolean never stands for a number. Otherwise the command
names the file, the line and the key, and writes nothing.

**Parameters.** `params --export FILE [FILE ...] --plan PLAN --offline FILE [--out
FILE] [--allow-stand-in]`, for a plan of the kind `calibration`, `trial` or
`exploratory` on the split `train`. A call is `[input, write_5m, write_1h, read,
output]`, and its write is `write_5m + write_1h`. The records used are the usable
records of the plan's sessions with at least two entries in `calls` and a
`tool_tokens` list whose first entry is a count (a non-negative integer; a first
entry that is null does not count, `forecast.has_read`); the plan's other usable
records are counted as `no_read`. Medians are `statistics.median` of exact values.

| Parameter | Definition |
| --- | --- |
| `input` | median of call 1's input |
| `prefix_read` | median of call 1's cache read |
| `call1_write` | median of call 1's write |
| `out_call` | median output of every call that is not its session's last call |
| `out_answer` | median output of each session's last call |
| `ratio` | median of (call 2's write - call 1's output) / `tool_tokens[0]`, over the records with `tool_tokens[0]` > 0 |
| `header_whole` | median over the `whole` records of `tool_tokens[0]` - the question's `file_tokens` |
| `header_nodes` | median over the `nodes` records of `tool_tokens[0]` - the question's `nodes_tokens` |
| `p_more_whole` | share of the `whole` records with more than one entry in `tools` |
| `p_back_hit` | share of the `nodes` records with more than one entry in `tools`, among the questions whose offline `hit` is true |
| `p_back_miss` | the same, among the questions whose offline `hit` is false |

A share over an empty group is 0. Fewer than 2 records in either arm, or no record
with `tool_tokens[0]` > 0, is an error. Each parameter is rounded half up to 6
decimals. The output also has `model`, `profile`, `instructions` (the plan's
variant), the counts `sessions`, `whole`, `nodes`, `offline_hit` and `offline_miss`
(records of the `nodes` arm in each group) and `no_read`, `statuses` (the usable
records by status), `unusable` (the plan's other records by status and arm),
`foreign` (records of sessions the plan does not have), `missing` (planned sessions
without a record), `second_tool` (for each arm, how many records have `read_file`
and how many have `read_more` as the second entry of `tools`; a description that no
prediction uses), `export_sha256` (one per file, in the order given),
`plan_sha256` and `offline_sha256`. It is always printed (JSON with sorted keys);
`--out` also writes it.

**Predicted cost.** With `i = input`, `r0 = prefix_read`, `w1 = call1_write`,
`oc = out_call`, `oa = out_answer`, `k = ratio` and `E(x) = k * x`, a session is a
list of predicted calls `[input, write_5m, write_1h, read, output]`:

- with one tool result, estimated at T1 tokens: call 1 `[i, w1, 0, r0, oc]` and call
  2 `[i, oc + E(T1), 0, r0 + w1, oa]`;
- with a second tool result, estimated at T2 tokens: call 1 as above, call 2
  `[i, oc + E(T1), 0, r0 + w1, oc]` and call 3
  `[i, oc + E(T2), 0, r0 + w1 + oc + E(T1), oa]`.

Each count is computed exactly and then rounded half up to an integer. Each call is
priced by `live.meter.price` with the model's profile, as the runner prices measured
calls, and the session's cost is the sum of its calls' units. For a question with
`F = file_tokens` and `S = nodes_tokens`:

- `whole0`: T1 = F + `header_whole`;
- `whole1`: T1 = F + `header_whole` and T2 =
  `live.tools.result_tokens(live.tools.NOTHING_LEFT)` (in `whole`, a `read_more`
  after the file returns that one line);
- `nodes0`: T1 = S + `header_nodes`;
- `nodes1`: T1 = S + `header_nodes` and T2 = max(F - S, 0) + `header_nodes` (a
  further read is priced as `read_more`, which returns the rest of the file).

The two predictions:

- `M`, the cost model's main scenario: `whole = whole0`; `nodes = nodes0` when the
  offline `hit` is true, else `nodes1`. It assumes that the agent goes back for the
  rest of the file after a first read that missed and never after one that hit,
  that the live first read hits exactly when the offline reader's does, and that
  the agent never reads again in `whole`.
- `C`, calibrated behaviour: `whole = (1 - p_more_whole) * whole0 + p_more_whole *
  whole1`; `nodes = (1 - p) * nodes0 + p * nodes1`, with `p = p_back_hit` when the
  offline `hit` is true, else `p_back_miss`. It assumes that the agent reads again
  as often as it did in the calibration sessions, separately after offline hits and
  after offline misses.

Both assume at most two tool results per session, and the token counts of every
call at the medians of the calibration sessions.

`predict --plan PLAN --offline FILE --params FILE --out DIR` writes
`DIR/predictions.jsonl`, one compact ASCII line with sorted keys per question of the
plan, in order of first appearance: `qid`, `stratum`, `file_tokens`,
`nodes_tokens`, `hit`, `strict`, and `M` and `C`, each `{"whole", "nodes"}` in units
rounded half up to 2 decimals. It also writes `DIR/manifest.json`: `protocol`
(`cc-1`), `kind` (`predictions`), `plan_sha256`, `offline_sha256`, `params_sha256`,
`predictions_sha256`, `questions`, `model`, `profile`, `instructions` (the plan's
instruction variant), `params_instructions` (the variant named in the parameters
file) and `nodes_cheaper` (for `M` and for `C`, how many questions have a written
`nodes` cost strictly below the `whole` cost). It reads the decimals of the
parameters file as exact fractions, and refuses a parameter of 10^15 or more in
magnitude. It refuses when either output file exists, when
the parameters are for another model, or for another instruction variant than the
plan's (unless `--allow-other-instructions` is given, below), or when a question of
the plan is not in the table's split with the plan's document. Any plan kind is
accepted. It prints one line.

With `--allow-other-instructions`, `predict` takes parameters whose `instructions`
differ from the plan's variant; the model must still be the plan's, and the
manifest's two variants then differ. Without the option the refusal names it. The
variant does not enter the computation. The option is for a plan on the split
`train`, such as the exploratory plan above, whose predictions come from the
calibration run's parameters; a `main` or `secondary` plan never runs against such
predictions (below). A parameters file whose `instructions` is neither `neutral` nor
`urged` is refused, with the option or without it.

**A main plan runs only with its predictions.** `run` refuses (exit 2) a plan of
the kind `main` or `secondary` without `--predictions DIR`, and refuses
`--predictions` for every other kind. It also refuses unless `DIR/manifest.json`
names the plan's hash, `DIR/predictions.jsonl` has the manifest's
`predictions_sha256`, and that file holds exactly one prediction for every question
of the plan and none for any other question. The manifest must have both
`instructions`, the plan's variant, and `params_instructions`, the same variant, as
`predict` writes them; so `run` refuses predictions made with
`--allow-other-instructions`, and a manifest without either key. These checks run
before the preflight and before anything is written, and `run_start` records the
SHA-256 of the manifest file. A run is resumed only with the predictions it started
with (the same manifest SHA-256, see "Run directory"), and every exported session
carries that SHA-256 as `manifest_sha256`. `analyse`, `picks` and `review` measure a
main or secondary plan only from export records that carry the SHA-256 of the manifest
they are given (below). `check-plan --predictions` makes the same checks of the
predictions as `run`.

**The utilization ceiling.** `run --stop-at-utilization U`, with 0 < U <= 1. After
every session (every attempt counts), the last rate-limit record of that session
gives the weekly reading: the largest numeric `utilization` among the entries of
`unifiedWindows` whose key starts with `seven_day`, else the record's own
`utilization` when its `rateLimitType` starts with `seven_day`. When the reading is
a number at or over U, the run stops before the next session like a `--limit` stop:
reason `utilization`, a detail with the reading and the ceiling (on the console line
too), `needs_ack` false, exit code 0. No reading means no stop. The reading is not
kept from one invocation to the next, so a resumed run starts one session before it
can stop on the ceiling again.

**The spending ceiling.** `run --stop-at-usd X`, with X a number above 0 (`inf` and
`nan` are refused). It depends only on the runner's own prices, not on a reading
from the agent. The run's spend is the sum of `price.usd` over every `session`
record in the run directory's journal: every attempt, final or not, of this
invocation and of the earlier ones, with the main-loop calls and the side calls at
the bench's list prices. A record without a priced `usd` (a `record_error`, say)
adds 0, and so does a call whose model has no price profile (flag `unpriced_call`).
The runner reads the spend from the journal when it starts and adds each attempt's
price once the attempt is written. Before every attempt, retries included, it stops
when the spend is at or over X, like a `--limit` stop: reason `spend`, a detail with
the spend and the ceiling in USD to 6 decimals, for example `spend 0.002000 USD is
at or over the ceiling 0.001500 USD` (on the console line too), `needs_ack` false,
exit code 0. So a resumed run whose journal is already at or over the ceiling starts
no session. Both ceilings may be given; the weekly one is checked first. `run_start`
records `stop_at_utilization` and `stop_at_usd`, each null when not given. `status`
prints exactly this spend as `price.usd` (`journal.spend`, which adds the records up
one by one in the journal's order, as the runner does), and `weekly_utilization`, the
weekly reading of the last rate-limit record as above, or `"none"` when there is
none.

**Measures.** `analyse --export FILE [FILE ...] --plan PLAN --predictions DIR --out
DIR [--resamples 10000] [--seed 20261215] [--allow-stand-in]` works from export
files alone, never from a run directory, so it gives the same result on another
machine. It checks the predictions as `run` does for a plan of the kind `main` or
`secondary`; for a plan of another kind it also takes predictions made from the
parameters of another instruction variant (an exploratory plan's, say) and a
manifest without the two variant keys. Records whose (qid, arm) is not in the plan
are counted (`foreign`) and left out. Export files that hold no record of the plan's
sessions are refused. For a `main` or `secondary` plan, every record of the plan's
sessions must have a `manifest_sha256` equal to the SHA-256 of `DIR/manifest.json`;
otherwise the command names the first such (qid, arm) and both values, cut to 12
characters, and exits 2. Either refusal is one line, and nothing is written. A pair
(a question) is complete
when both of its sessions are usable. A session's measured cost is its `units`; a
record without that number (an older export) is priced from its `calls` with the
plan model's profile by `live.meter.price` (counted as `priced_from_calls`). Every
interval of a mean is a 95% percentile bootstrap over the plan's documents
(`stats.Bootstrap(n, clusters, resamples, seed)`), with the same resamples and seed
throughout. Every bar compares its numbers rounded to 12 decimals
(`analyse.BAR_DECIMALS`), so that floating-point noise such as 0.15000000000000002
against the bar 0.15 does not decide it; the numbers reported are not changed.

- B1, cache accounting, over all usable sessions: the number of `identity` entries,
  the share that is true, the (qid, arm) of every session with a false entry, and the
  same counts by arm.
- B2, predicted against measured cost, for `M` and for `C` separately, over the
  complete pairs. A pair is right when the predicted `whole - nodes` and the measured
  `whole - nodes` are both non-zero and have the same sign; a zero on either side
  counts as wrong and is also counted as `zero`. `sign_right` is the share of right
  pairs, with its interval; `right`, `wrong` and `zero` are the counts.
  `median_abs_error` is the median of `|predicted - measured| / measured` over the
  two sessions of every pair (a session measured at 0 is left out and counted as
  `measured_zero`), also by arm, by stratum and, for `nodes`, by offline `hit`. The
  bar passes when `sign_right >= 0.80` and `median_abs_error <= 0.15`.
- B3, going back for the whole file, over the `nodes` sessions of the complete pairs
  whose `first_read.whole` is exactly false (sessions whose first read was already
  the whole file are counted as `first_read_whole`, those without a first read as
  `no_first_read`, and those whose `first_read.whole` is null, or false with no
  `hit`, as `no_judgement`; none of these enters a rate). A miss
  is `first_read.hit` false, a hit is `first_read.hit` true, and the event is
  `whole_by_end` true (`fallback` true in an older record without that key). It
  reports both rates with their counts and Wilson 95% intervals,
  `(p + z^2 / 2n -/+ z * sqrt(p (1 - p) / n + z^2 / 4n^2)) / (1 + z^2 / n)` with z the
  97.5% normal quantile, kept within 0 and 1; the difference rate(miss) - rate(hit);
  and `lower_97_5`, the 2.5th percentile (`stats.percentile`) of the bootstrap
  difference. One `Bootstrap` gives, per resample, the events among misses over the
  misses and the events among hits over the hits (`Bootstrap.resampled_ratios`); the
  difference is taken per resample, and resamples without a miss or without a hit
  are left out and counted (`left_out`). The bar passes when `lower_97_5 > 0`; with no
  miss or no hit it is not evaluable (`evaluable` false) and fails. The same is
  reported, as a description, for any further read (`reads > 1`, or more than one
  entry in `tools` in an older record).
- B4, answer quality. A session's score is `f1_final`, or 0 when it is null or
  `has_final` is false. Over the complete pairs: the mean score of each arm times
  100, and the mean paired difference `nodes - whole` times 100 with its interval
  and the number of pairs. `claim_allowed` needs 870 pairs or more; `equal_within_3`
  needs the claim allowed and the interval strictly inside -3 to 3. The same
  difference by offline `hit`, by the `nodes` session's live `first_read.hit` and by
  stratum, without a claim; and, labelled secondary, the same difference with
  `f1_full` (null counts as 0).
- Description: planned and complete pairs, sessions by status and arm (all, and
  usable), usable sessions without a first read, the share of complete pairs in
  which `nodes` cost less (a tie is not less), the median of measured `nodes` /
  measured `whole`, the mean measured cost by arm and by stratum, the number of calls
  per session and the sequences of tool names joined with a comma (for example
  `read_file,read_more`), by arm and each with its count, the share of sessions
  whose call 1 read from the cache, the 2 x 2 count of the live `first_read.hit` of
  `nodes` against the offline `hit`, and the total units and USD (at the profile's
  list price) of the plan's sessions.

`DIR/analysis.json` holds everything, with sorted keys and floats rounded to 6
decimals, and adds `export_sha256` and `manifest_sha256`; its `params_instructions`
is the manifest's (null when the manifest has none). `DIR/analysis.md` has short
tables and says which bar passed and which failed; when `params_instructions` is
present and not the plan's variant, one sentence under the model line says so, for
example "The predictions were made from the parameters of the instruction variant
neutral, not of this plan's variant urged." Neither file may exist. A measure that
is not a finite number (a measured cost close to 0 can give an infinite relative
error) is refused, and nothing is written. The command
prints three lines: both files with their SHA-256, the complete pairs with
how each bar came out, and B4's difference with its interval. No measure says which
prediction counts: each has its own bar.

**Picks.** `picks --export FILE [FILE ...] --plan PLAN --predictions DIR --params
FILE --calibration FILE --out DIR [--context N [N ...]] [--resamples 10000] [--seed
20261215] [--allow-stand-in]`. `analyse` holds the measures that were set before the
sessions ran. Both arms ran for every question, so the same records say more: how a
constant guess of the cheaper arm compares with the predictions, what each way of
picking one arm per question would have cost, what the size-conditioned break-even
rule of the offline test would have picked, and what the cost formulas say for a
larger context. `picks` computes these. Nothing in it has a bar or a verdict, and
all of it was chosen after the sessions ran; its report says so in its opening.

`--export`, `--plan`, `--predictions`, `--resamples`, `--seed` and
`--allow-stand-in` are those of `analyse`, read and checked the same way. `--params`
is the parameters file the predictions were made from. `--calibration` is the
summary of an offline run (`confirm_summary.json`), read with `strictjson` and its
decimals as exact fractions; only its list `calibration` is used. `--context` gives
extra tokens of context for the forecast below: non-negative integers of at most 15
digits, none twice, taken in increasing order (default `0 20000 50000 100000
150000`).

Besides the refusals of `analyse`, the command refuses (exit 2, one line, nothing
written) when `--out` exists and is not a directory (a file, or a link that points
nowhere), and when `picks.json` or `picks.md` exists in `--out`, a link included, even
one that points nowhere (both checked before anything is read, with a test that does
not follow links); when a context is given twice, or raises `prefix_read` to 10^15 or
more; when the parameters are for another model than the plan's; when the predictions'
manifest has no `params_sha256`, or names another file's SHA-256 than that of
`--params`; when a prediction lacks `file_tokens` or `nodes_tokens` as a count, or the
cost formulas (`forecast.costs` and `forecast.predictions_of`) on the parameters do
not give one of its M and C values as the predictions file stores them, rounded half
up to 2 decimals (`checks.predicted_values` counts the values compared); when the
calibration is not as follows; and when no pair is complete. The list `calibration`
holds exactly one record whose `reader` is `bm25-nodes@4`, with `miss_rate` from 0 to
1, `reads` a list of one positive number (the reader makes one call) and `size_groups`
a non-empty list of records, each with the five keys `lo`, `hi`, `count`, `miss_rate`
and `reads`. Every group has `lo` and `hi` as numbers, the last `hi` aside, and
`count` as a count. The groups are contiguous and increasing: the first
`lo` is 0, each `lo` is the `hi` before it, each `hi` is above its `lo`, and only the
last `hi` is null (no upper end). A group of at least 30 calibration questions
(`predict.MIN_GROUP`) also has `miss_rate` from 0 to 1 and `reads` a list of one
positive number; a smaller group uses the record's overall values (`size_rule` below),
so its own `miss_rate` and `reads` are not checked, and the offline run writes an
empty group with a null miss rate and an empty list of reads. Every number of the
calibration is below 10^15 in magnitude, and a message about `lo`, `hi` or `reads`
names that limit. The message names the first thing that is wrong.

The pairs are the complete pairs of `analyse`, in the plan's order of questions; a
session's cost is its measured cost, as in `analyse`. Of a question's prediction,
`hit` is the offline judgement, `file_tokens` the file size F and `nodes_tokens` its
own read size S. "Cheaper" always means strictly cheaper in measured cost. One
resampling plan serves every interval: `stats.Bootstrap` over the documents of the
pairs, with the pairs in the plan's order, which decides the documents a resample
draws. An interval of a share or of a mean difference is `Bootstrap.mean_ci`. Every
ratio is the sum of one cost series over the sum of another, minus 1; its interval is
the 2.5th and 97.5th percentile (`stats.percentile`) of
`Bootstrap.resampled_ratios`, minus 1, and null when a resample's denominator sum is
0.

- `pairs`: the planned and the complete pairs, the documents among the complete
  pairs, and `ties`, the pairs whose two sessions cost the same.
- `guess`: for each arm, the constant guess that it is the cheaper one, with the
  pairs in which it is right (a tie is wrong for both), the share and its interval.
  `best` is the arm right in more pairs (`whole` on equal counts); it is chosen on the
  same pairs it is judged on. For `M` and for `C`: the pairs it calls for `nodes`, for
  `whole` and for neither (a predicted difference of zero); `right`, counted exactly
  as B2 counts it, with its share and interval; `minus_best`, the mean over the pairs
  of (prediction right) minus (best guess right), each 1 or 0, with its interval; and
  `differs`, the pairs in which the prediction does not call for the best guess's
  arm, with how many of them the prediction gets right and how many the best guess.
- `picks`: a pick names one arm for every question, and its cost for a question is
  the measured cost of that arm's session. In order: `always whole`; `always nodes`;
  `hindsight`, the cheaper arm of each pair (`whole` on a tie); `follows M` and
  `follows C`, `nodes` where that prediction is strictly cheaper for `nodes`, else
  `whole`; `size rule` and `size rule, told the shares` (below); `whole up to 1,200`
  and `whole up to 4,000`, `whole` where F is at most the threshold
  (`predict.THRESHOLDS`); and `best threshold in hindsight`, the same with the
  threshold t, among 0 and the file sizes of the pairs, whose total measured cost is
  the lowest (the smallest such t on a tie; the record holds it as `threshold`). For
  each: `whole` (the questions it starts from the whole file), `mean` (measured cost
  per pair), `cheaper_arm` (the pairs in which the picked arm is the cheaper one), and
  its total over the total of `always nodes` (`against_nodes`), of `always whole`
  (`against_whole`) and of `hindsight` (`over_hindsight`), each minus 1 with its
  interval.
- `size_rule`: the offline test's blind break-even rule knows only the file size. For
  a file of F tokens it takes the read size and the miss rate of the calibration size
  group of F, the group with `lo` <= F < `hi` (as `predict.Calibration.blind`); a
  group of fewer than 30 calibration questions (`predict.MIN_GROUP`) uses the
  record's overall `reads` and `miss_rate` instead and is marked `fallback`. The
  replay keeps the rule and replaces the offline prices by the predicted session
  costs of this study: with `c = forecast.costs(params, F, S_g)`, S_g the group's read
  size, it starts from `nodes` exactly when `(1 - p) * nodes0 + p * nodes1 < whole0`,
  in exact arithmetic (a tie starts `whole`). For `size rule`, p is the group's miss
  rate q (a miss is followed by the rest of the file, a hit by nothing, as the
  offline test assumes); for `size rule, told the shares`, p = q * `p_back_miss` +
  (1 - q) * `p_back_hit` with the parameters' two shares. The section holds the
  calibration's SHA-256, its overall miss rate and read size, and per group `lo`,
  `hi`, `count`, the `miss_rate` and `read` the rule uses, `fallback`, the questions
  of the pairs in the group and how many of them each rule starts from the whole
  file; per rule, the largest file it starts whole and the smallest it starts from
  `nodes` (null when there is none).
- `break_even`: for each question, with its own read size S and `c =
  forecast.costs(params, F, S)`, `q* = (whole0 - nodes0) / (nodes1 - nodes0)`, the
  probability of the follow-up read up to which starting from `nodes` stays cheaper in
  expectation (a question with `nodes1 <= nodes0` has none and is counted as
  `undefined`). The smallest and largest value, the percentiles 1, 5, 25, 50, 75, 95
  and 99, and for each x of 0.3, 0.4, ..., 0.9 the number of questions with q* above
  x; beside them, the calibration's overall miss rate and the smallest and largest
  miss rate the groups use (after the fallback).
- `endings`: the pairs split by whether the `nodes` session had the whole file by its
  end (`analyse.whole_by_end`). For each part: the pairs, the pairs in which `nodes`
  is the cheaper arm, the mean measured cost of the `nodes` and of the `whole`
  sessions, and the ratio of their totals minus 1. The offline judgement (hit, miss)
  by ending, and `rates`: the share of `nodes` sessions with the whole file by the end
  among the offline hits and among the offline misses, each with its two counts and
  its Wilson 95% interval (null over no session).
- `totals`: for `M`, `C` and each arm, the sum of the predicted costs of the pairs
  over the sum of the measured ones, minus 1; and the sum of `nodes` over the sum of
  `whole`, minus 1, predicted (`M`, `C`) and measured.
- `forecast`: no sessions are involved here. For each context X, the parameters are
  the given ones with `prefix_read` (the tokens every call reads from the cache)
  raised by X. For every question of the pairs, the whole start costs `whole0` of its
  own `forecast.costs(params_X, F, S)`, and the `nodes` start is charged under two
  scenarios: `main`, `nodes0` after an offline hit and `nodes1` after an offline miss,
  and `measured`, `(1 - r) * nodes0 + r * nodes1` with r the rate of `endings` for the
  question's offline judgement (the scenario is null when either rate is null). Both
  rules decide again at X. Per X and scenario: the mean cost of always `whole` and of
  always `nodes`, the ratio `nodes` over `whole` minus 1, `better` (the arm with the
  lower mean, `whole` on a tie), and for each rule and for the best start per
  question (the cheaper of the two starts) its mean cost and that mean over the
  better arm's minus 1; per X, how many questions each rule starts from the whole
  file. At X = 0 in the scenario `main`, the means of always `nodes` and of always
  `whole` must be those of the `M` predictions, each question's cost rounded as the
  predictions file stores it; `checks.forecast_at_0` records the comparison, and the
  command refuses to write when it fails.

`DIR/picks.json` holds every section, with sorted keys and floats rounded to 6
decimals, and `kind`, `model`, `profile`, `instructions`, `plan_sha256`,
`export_sha256`, `manifest_sha256`, `params_sha256`, `calibration_sha256`,
`resamples`, `seed`, `contexts` and `checks`. Predicted costs are exact fractions,
converted to floats once, and sums of floats use `math.fsum`, so the file has the same
bytes on every run and on Python 3.9 and 3.13. A value that is not a finite number is
refused, and nothing is written. `DIR/picks.md` is made from the rounded data alone.
Its opening says that every analysis in it was chosen after the sessions ran and their
results were known and every number computed afterwards, none with a bar or a verdict;
that the predictions M and C had been made before the sessions ran; that the best
constant guess is chosen on the same pairs it is judged on; that a pick decides only
how a session starts, the agent being free to read more in both arms; that every cost
is that of a whole session, every call included; and that a percentage with a sign
compares two totals of such costs (the first over the second, minus 1), while a
percentage without a sign is a share, a rate or a probability. Then come one table per
section in the order above, with percentages to two decimals and intervals as
`low to high`. `minus_best` and its interval, differences of two shares, are shown in
percentage points: 100 times the value with its sign and two decimals, no percent
sign; nothing else is shown in points. A value with a sign that rounds to zero is
shown as -0.00 when it is negative and as +0.00 otherwise. Under the table of the
forecast, one sentence gives the measured mean cost per pair of `always whole` and
`always nodes` (the table of picks), the sessions having run at the context 0. The
command prints three lines: both files with their SHA-256, the complete pairs with
how many pairs the best constant guess, M and C get right, and the mean measured cost
per pair of always `whole`, always `nodes`, the size rule and hindsight.

**Review.** `review --export FILE [FILE ...] --plan PLAN [--predictions DIR] --out
DIR [--context N [N ...]] [--first N] [--samples PLAN [PLAN ...]] [--parts N]
[--resamples 10000] [--seed 20261215] [--allow-stand-in]`. On 25 December 2026 a
review of the draft write-up first computed further descriptive numbers from the same
records; the command `review`, added on 26 December 2026, computes numbers of this
kind: what the two starts cost in cents, in calls, in seconds and from a cold cache,
the answers by what the first read held, what a second search sends again, what the
recorded calls would cost with more context, and how the sessions ended in the order
of the plan. Nothing in it has a bar or a verdict, and all of it was chosen after the
sessions ran and their results were known; its report says so in its opening.

`--export`, `--plan`, `--resamples`, `--seed` and `--allow-stand-in` are those of
`analyse`. `--context` takes the same numbers as that of `picks`, by default 0, 20000,
50000, 100000 and 150000: each must be a non-negative integer of at most 15 digits,
and none may be given twice. (`picks` also checks them against its parameters file,
which `review` does not have.) `--predictions` is that of `analyse` too, but only a
main or secondary plan needs it; with a plan of another kind the predictions are used
when they are given. Without them, the numbers that rest on the offline judgement of a
question (`hit` of its prediction) are null, and the report leaves them out:
`offline_misses`, `rates` and `expected` of `order.first`, and `main` of
`order.calls_priced`. `--first N` compares the complete pairs among the first N
questions of the plan with the other complete pairs. `--samples` names plans whose
questions should be the first ones of this plan; without `--first`, N is their number
of questions. `--parts` is the number of parts the plan's order is cut into (default
10). `--first` and `--parts` take positive integers.

Besides the refusals of `analyse`, the command refuses (exit 2, one line, nothing
written) when `--out` exists and is not a directory, and when `review.json` or
`review.md` exists in it (both checked as `picks` does); when a main or secondary plan
comes without `--predictions`, because such a plan is measured only against the
predictions its sessions ran with; when a context is given twice; when a plan of
`--samples` cannot be read or is not a valid plan (the line names its file); when the
plans of `--samples` have different numbers of questions, or another number than
`--first`; when N is above the number of the plan's questions; when no pair is
complete; and when the calls of a session of the complete pairs, priced again with the
profile of the plan's model, do not give its measured cost: the exact price, converted
to a float, must be equal to it, without a tolerance. `checks.repriced_sessions` is
the number of these sessions, two for each complete pair (a session without `units` is
one of them, though its measured cost is the price of its calls).

The pairs are the complete pairs of `analyse`, in the plan's order of questions; a
session's cost is its measured cost, and its score is that of B4, times 100. In units,
w is the price of a token written to the cache for five minutes, and r that of a token
read from it. `nodes_over_whole` is always the sum of the costs of the `nodes`
sessions over the sum of those of the `whole` sessions, minus 1 (`ratio`), with the
`interval` that `picks` gives a ratio (both null when the `whole` costs sum to 0). The
`interval` of a mean or of a share is `Bootstrap.mean_ci`. Every set of pairs has its
own resampling plan, `stats.Bootstrap` over the documents of its pairs in the plan's
order, as the subsets of B4 have.

- `pairs`: `planned`, the number of the plan's questions, the `complete` pairs, and
  the `documents` among the complete pairs.
- `cost`: `mean_whole` and `mean_nodes`, the mean cost of a session of each arm, and
  `nodes_over_whole`. `difference`: the mean of `whole` minus that of `nodes`, in
  `units` and in US `cents` at the profile's list price, taken before any rounding.
  `dearer`: the `pairs` whose `nodes` session cost strictly more than the `whole`
  session, their `share` of all pairs with its `interval`, the `ties` (two equal
  costs), and `median_ratio`, the median of `nodes` cost over `whole` cost among the
  dearer pairs; a dearer pair whose `whole` session cost 0 has no such ratio and is
  counted as `left_out`, and without any ratio the median is null. `calls` and
  `seconds`: the mean number of calls and the mean `wall_s` of a session of each arm
  (`whole`, `nodes`), and `difference`, `nodes` minus `whole`; `seconds` is null when a
  session of the pairs has no `wall_s`. `cold_start`: almost every session of the study
  found its fixed prompt in the cache. Its `nodes_over_whole` prices every session as if
  its first call had written the tokens that it read from the cache: the calls are
  priced again with the cache reads of the first call moved to its five-minute cache
  writes. The prompt of that call keeps its size and so its price tier; a session whose
  first call read nothing, or that made no call, costs what it cost. The other three
  numbers describe the usual case, over the sessions of both arms (one without calls
  does not count): `prefix` is the number of tokens that the first call of a session
  most often read from the cache (the larger number on a tie), `sessions` how many
  sessions read exactly that many, and `extra` = (w - r) * `prefix` what a session that
  writes them instead pays more, in units at the base prices; it is added to nothing.
  `cold_start` is null when no session made a call.
- `answers`: for a set of pairs, its size (`pairs`), `mean_whole` and `mean_nodes`,
  the mean score of each arm, and `difference`, the mean of `nodes` minus `whole`,
  with its `interval`, as in B4; an empty set has the size 0 and null for the rest.
  The sets are `all` pairs; the pairs of each size stratum that occurs among them
  (`by_stratum`, the stratum as text, "None" for a null one); and the pairs by the
  `nodes` session's own first read (`by_first_read`), judged as in B3: it held the
  evidence (`held`), it missed it (`missed`), it missed it and the session had the
  whole file by the end (`missed_whole_by_end`), and it missed it and the session had
  not (`missed_not_whole_by_end`). `by_first_read.no_judgement` counts the pairs that
  enter neither rate of B3.
- `repeats`: `second_search` counts the `nodes` `sessions` with two or more
  `read_file`, and how many of them had the whole file by the end (`whole_by_end`) and
  how many had not (`not_whole_by_end`). A further `read_file` searches the file again
  and can send a section a second time. The surplus of a session is the sum of its
  `tool_tokens` minus the first of the `tool_tokens` of the `whole` session of the
  same question. That first result is not the bare file: it is the whole file under
  one line that names it. A session has no surplus when one of these numbers is
  missing: when it has fewer `tool_tokens` than `tools` or a null among them, or when
  the `whole` session has no first entry or a null one (its later entries do not
  matter). `surplus` describes the sessions with a second search that had the whole
  file by the end, and `comparison` those whose tools are exactly
  `read_file,read_more`, which send every section once. In each, `sessions` counts
  every session of the group and `left_out` those of them without a surplus;
  `minimum`, `median`, `maximum` and `total` are the smallest surplus, the median, the
  largest and the sum over the others (of no session the total is 0 and the other
  three are null). `priced` is w times (the total of `surplus` minus the median of
  `comparison` for each session in that total), in `units` and as a `share` of the
  summed cost of all `nodes` sessions (null when that sum is 0); `priced_all` is the
  same for the whole total. Both are null when either group has no surplus.
  `tool_tokens` are the tool server's estimates, so these are estimates too.
- `context`: no session ran with more context. In `repriced`, for each X of
  `--context` (`context`), every recorded call is priced again with X more tokens read
  from the cache, each call at its own price tier. `nodes_over_whole` at these prices;
  `without_tier`, the same ratio at the base prices, a number alone without an
  interval (null when the `whole` sessions cost 0); and `tier_sessions`, how many of
  the `sessions` (both arms) have a call whose prompt is over the tier's threshold,
  not exactly at it (0 for a model without a tier). `tie_without_tier` is the X at
  which both arms cost the same at the base prices: (the summed `whole` costs minus
  the summed `nodes` costs) / (r * (the calls of all `nodes` sessions minus the calls
  of all `whole` sessions)), the costs at the base prices without more context. It is
  null when `nodes` made as many calls as `whole` or fewer, and below 0 when `nodes`
  already cost more at these prices: then no added context brings the two together,
  and the report says so.
- `order`: `parts` cuts the n pairs into P parts in the plan's order, part k = 0, 1,
  ... holding `pairs[k * n // P : (k + 1) * n // P]`, and gives for each its `pairs`,
  how many of their `nodes` sessions had the whole file by the end (`whole_by_end`),
  and their `share` (null for an empty part). `first` (null without `--first` and
  `--samples`) gives the same for the complete pairs among the first N questions of
  the plan (`first_pairs`, fewer than N when one of these pairs is not complete) and
  for the other complete pairs (`other_pairs`), with the first reads that missed the
  evidence (`first_read_missed`) and the offline misses among these pairs
  (`offline_misses`); `rates`, the same three numbers over all complete pairs after an
  offline hit (`offline_hit`) and after an offline miss (`offline_miss`); and
  `expected`, how many of the `nodes` sessions of `first_pairs` would have had the
  whole file by the end at these two shares: the offline hits among `first_pairs`
  times the share after a hit, plus the offline misses among them times the share
  after a miss (a kind that does not occur among them adds 0). `samples` (null without
  the option): for each plan of `--samples`, in the order given, its `plan_sha256`,
  `kind` and `model`, its number of `questions`, and `same_questions`, whether they
  are the first that many of this plan, complete or not, in the same order.
  `calls_priced`, the extra calls per question: `main`, the offline misses over the
  pairs, which the cost formulas charge in their scenario `main`; `measured`, the
  `nodes` sessions that had the whole file by the end over the pairs, which they
  charge at the measured rates; and `recorded`, the difference in `cost.calls`.

`DIR/review.json` holds every section, with sorted keys and floats rounded to 6
decimals, and `kind`, `model`, `profile`, `dataset`, `split`, `instructions`,
`plan_sha256`, `export_sha256` (a list, one for each export file in the order given),
`manifest_sha256` (null without predictions), `resamples`, `seed`, `contexts`
(sorted), `first` (the N that was used, from `--first` or from `--samples`, or null),
`parts`, `prices` and `checks`. `prices` are those of the profile, in units for one
token: `input`, `write_5m`, `write_1h`, `read` and `output`; its `tier` with
`threshold` and `factor`, null for a model without one; and `usd_per_million_units`.
The module docstring of `excerptbench/cc/review.py` ends with the layout of the file,
key by key. Like `picks.json`, it has the same bytes on every run and on Python 3.9
and 3.13, and a value that is not a finite number is refused. `DIR/review.md` is made
from the rounded data alone, with the sections in the order above, and rounds as
`picks.md` does. Its opening says that everything in it was chosen after the sessions
ran and their results were known, that a review of the draft write-up first computed
numbers of this kind on 25 December 2026, that the command was added on 26 December
2026, and that nothing in it has a bar or carries a verdict. The command prints three
lines: both files with their SHA-256, the complete pairs with the mean measured cost
per pair of each arm and the pairs in which `nodes` cost more, and the difference of
the answers with its interval.

### The study of December 2026

The live part of the preregistration (its Part B) is fixed by an addendum that the
author signed off on 14 December 2026. Its frozen copy is `prereg/addendum-1.md`:
the sample sizes, the two predictions, how each measure is computed, the fixed
settings and the stop rules, with the notes added before the first run. It changes
no bar of `prereg/preregistration.md`.

The study's files are in `results/cc-study/`:

- `trial/trial.plan`, the plan of ten QASPER train questions (seed 20261214), and
  `trial/export.jsonl`, the export lines of its twenty sessions with Claude Haiku
  5.5 (agent version 2.1.326, 14 December 2026). The addendum reports this trial; it
  enters no measure.
- `offline.jsonl`, the reduced offline table that `cc offline-rows` makes from the
  saved rows of the confirmatory run: 2,101 kept train questions and 1,310 kept test
  questions, each with its document, its size, the size of the top 4 sections and
  whether they held the evidence. SHA-256
  `3dfb74cb00add51d3fca6881384138609a09594613c76b7d910576cc70c3113c`.
- `plans/`, the plans that `cc plan-study` drew from that table with the seed
  20261215, before any of them ran:

| Plan | Kind | Split | Model | Questions | Sessions | SHA-256 of the plan |
| --- | --- | --- | --- | --- | --- | --- |
| `calibration.plan` | calibration | train | Haiku 5.5 | 150 | 300 | `e6d9ebc0dae29bc2bc082904d8fcf4491d1d3ab06b78d941fc029a3ecd2222a2` |
| `exploratory.plan` | exploratory, instructions `urged` | train | Haiku 5.5 | 150 | 300 | `4be809dc2b5fd86cc665b657ff0d3ccceb78206c141571b0f72b2bcaba8d59d5` |
| `main.plan` | main | test | Haiku 5.5 | 960 | 1,920 | `e864bc54d47ff7e969e51744698c4ee8e2380fb3985088d1103a21c59fb485f6` |
| `calibration-sonnet.plan` | calibration | train | Sonnet 5.5 | 15 | 30 | `071cf185976b72bbc89910520ed493bc48d6c6507aa55b50baa84f64d52aaa7d` |
| `secondary-sonnet.plan` | secondary | test | Sonnet 5.5 | 60 | 120 | `8f64047a3ac1f03c033db0bbc6211e05ef16a88803371fd3e27b8a2f7ddf66aa` |
| `calibration-opus.plan` | calibration | train | Opus 5.5 | 15 | 30 | `2c32dc118aa2dcb49a1fa9236f19c6039262108180bf844c6bdc9f3d007c1d52` |
| `secondary-opus.plan` | secondary | test | Opus 5.5 | 60 | 120 | `c645b464187ca2a4cb93c971501d02b7dd33c1d43580640468d7bd1a163831b5` |
| `calibration-fable.plan` | calibration | train | Fable 5.2 | 15 | 30 | `83d46cb913c7ae9890ec0802a20a1f344dbbaf07f16db851f2025096a245b77c` |
| `secondary-fable.plan` | secondary | test | Fable 5.2 | 60 | 120 | `9ea10986e55dec4666c4e174da933040292d49c874de3c90f38831bce9de7d8e` |

The calibration plan leaves out the ten trial questions. The exploratory plan has
the calibration plan's questions. The plans of the other models are the first
questions of the two Haiku plans (5 and 20 per size stratum), so every model answers
the same questions. The main plan takes 960 of the 1,310 kept test questions, 320
per size stratum (thresholds 5,107 and 7,835 tokens); the other 350 stay unused. In
the offline table the top 4 sections held the evidence for 653 of the 960 (68.0%).

The calibration run (15 December 2026, agent version 2.1.326): 300 sessions, all with
the status `ok`, worth 0.37 USD at the list price. Its export lines are
`exports/calibration.jsonl` (SHA-256
`6dab6827a675cb428e93ab76202d6fe228800058a63b0d555ef447ff75a1ffe7`); the constants
that `cc params` reads from them are `params/haiku.json` (SHA-256
`93dfd1797ae745da7a7600667ae766a0ddb96b85da14a3bf67536a4c03355c77`). Of the 150
sessions of the `nodes` arm, 113 made one read, 26 went on with `read_more` and 11
with a second `read_file`. By the end the whole file had been delivered in 16 of the
49 sessions whose first read missed the evidence and in 13 of the 101 whose first
read held it.

The predictions that `cc predict` made from those constants and the offline table,
each pushed before its plan ran:

| Plan | Questions | `nodes` predicted cheaper (M, C) | SHA-256 of `predictions.jsonl` | SHA-256 of `manifest.json` |
| --- | --- | --- | --- | --- |
| `exploratory.plan` | 150 | 101, 148 | `def415ce6d60678b9bee77be4a4dbce2c08a55b4fe74dc2fdcf25f91a49d4555` | `27c8a167f73faa641ed9f511e39470b3dc5353fc856e87edef585fa0ba169879` |
| `main.plan` | 960 | 653, 952 | `ba75a8250c3ca4d51da788f47e66bcff558951a19d684749c024a306f0f07b12` | `ccf3babd301c96839aa7fda6fb0f10fe8bdf484ff897390468df00d596f752b4` |
| `secondary-sonnet.plan` | 60 | 32, 60 | `35c2d871910ac669d547b15a4c2e32761f7927a5905b6ea176c39381f99a008f` | `383898b218410aa9109e5cabf8c780b4c1410c238c4dd83e3dfdd63097c0209c` |
| `secondary-opus.plan` | 60 | 32, 60 | `d7e27c2e52fdb0a71b3aea1f12d59664a74e183d061ac38201856cfc5e391439` | `017b29ff7505cfbf187ad83f4c2293b29ff87b11da0e272321ae5c2d81609ff8` |
| `secondary-fable.plan` | 60 | 32, 60 | `167fb74f2c1a2c81bfb00b87f6056f486454c80d93619d30587f9c3868eeb6f0` | `691b6895b0b8d3649a49023079372421992d1f7edaa9f8dad3ef493d132afd01` |

The predictions of the exploratory plan use the constants of the neutral
instructions (note 4 of the addendum). When the first two were pushed, no session had
run on a test question. Those of the three secondary plans use each model's own
constants (see The samples of the other models) and were pushed on 17 December
2026, each before the first session of its plan.

The exploratory run (17 December 2026, agent version 2.1.326): the 150 calibration
questions again, with the instructions `urged`, 300 sessions, all with the status
`ok`, worth 0.38 USD at the list price. Its export lines are
`exports/exploratory.jsonl` (SHA-256
`a11efa2695ef7e04f0f8765bc08fe765635d2f09d3e0f0b019be267419627b45`) and its measures
are in `analysis/exploratory/`. It enters no bar. By the end the whole file had been
delivered in 27 of the 51 sessions whose first read missed the evidence and in 14 of
the 99 whose first read held it.

The main run (17 December 2026, agent version 2.1.326): the 1,920 sessions of
`main.plan` in one start of `cc run`, never stopped and resumed, all with the status
`ok`, none with a flag or a call to a second model, worth 2.21 USD at the list price.
Two sessions did not read the whole shared prefix from the cache on their first call:
the first of the run, which started cold, and the 613th, which read 1,263 of its
3,268 tokens. Its export lines are
`exports/main.jsonl` (SHA-256
`b3abd088ccff0d359aabe896f17b5a60e84170d9d20fd0514aed13adf9bc40c9`), and each line
names the manifest of the predictions pushed before the run. `cc analyse` computed the
measures in `analysis/main/` from them (`analysis.json`, SHA-256
`321dbee1f5abd9f68d2cbc3488031ac8f69f6c2c127355a18dc2383c5e5a40d5`), the same byte for
byte on Python 3.9 and 3.13. All 960 pairs are complete.

| Measure | Bar | Observed | Result |
| --- | --- | --- | --- |
| B1 | none | 2,340 cache identity entries in 1,920 sessions, all true | description |
| B2 | with prediction M, the cheaper arm named right in at least 80% of the pairs, and a median error of the predicted session cost of at most 15% | right in 633 of 960 pairs, 65.9% (95% interval 62.9% to 68.9%); median error 7.1% | fail |
| B3 | 2.5th percentile of the bootstrap difference of the two rates above 0 | whole file by the end in 125 of the 245 sessions whose first read missed the evidence (51.0%) and in 151 of the 715 whose first read held it (21.1%); difference 29.9 points, 2.5th percentile 22.9 points | pass |
| B4 | equal answers may be claimed with at least 870 complete pairs and the 95% interval of the difference inside -3 to 3 points | F1 x 100 of the final line: `whole` 54.91, `nodes` 55.93, difference 1.02 points (interval -0.29 to 2.37) over 960 pairs | equal within 3 points |

- B2 failed on the sign and met its bar on the error. Prediction C, on which the
  verdict is not read, named the cheaper arm right in 670 pairs (69.8%), with a median
  error of 8.8%, and would have failed in the same way. The median error of prediction
  M is 4.2% for the sessions of `whole` and 17.1% for those of `nodes`.
- Prediction M names `nodes` as the cheaper arm exactly for the 653 questions whose
  top 4 sections held the evidence in the offline table, because it assumes that the
  agent goes back for the rest of the file after an offline miss and never after an
  offline hit. The sessions departed from that: by the end the whole file had been
  delivered after 146 of the 653 offline hits, and it had not been after 177 of the
  307 offline misses, together 323 of the 960 sessions of `nodes` (the counts are in
  `results/confirm/reread_summary.json`). The offline judgement and the judgement of
  the session's own first read agree for 768 of the 960 questions.
- `nodes` was the cheaper arm in 668 of the 960 pairs (69.6%), and the median of the
  cost of `nodes` over that of `whole` is 0.657. A session of `nodes` cost 9,819 units
  on average and one of `whole` 13,164, so the sessions that started from the top 4
  sections cost 25.4% less on average, on the session's cost, with the agent free to
  read more. By size stratum the mean costs are 7,789 against 9,027 units, 9,758
  against 12,898 and 11,912 against 17,568. This is a description; it has no bar.
- Of the 960 sessions of `nodes`, 630 made one tool call, 252 two, 71 three, 5 four
  and 2 five. A further read followed 165 of the 245 first reads that missed the
  evidence and 165 of the 715 that held it. In `whole`, 3 sessions asked for more
  after the whole file.
- By B4's secondary score, the F1 of the full answer, the difference is -0.01 points
  (interval -0.45 to 0.42). By size stratum the difference of the final line is 2.47,
  1.30 and -0.72 points; it is 1.56 points after a first read that held the evidence
  and -0.57 after one that missed it. Each of these intervals includes 0, and none
  carries a claim.
- These are sessions with one model, one question per session and the instructions
  `neutral`, priced at list prices from the token counts the agent reports. No bill
  was involved, and none of this says what a longer session or another model costs.

**What the same records say beyond the measures.** `cc picks` computed
`picks/main/` from the export lines of the main run, its predictions,
`params/haiku.json` and the calibration in `results/confirm/confirm_summary.json`
(`picks.json`, SHA-256
`88c903fc5bf31b005a37b7a0cdc09361df7ca79c1c125634da96523fee68ca11`; `picks.md`,
SHA-256 `747462fa81e83536d5e5dc3adb64c563f697b65faf34d9066b88236ea254b427`), the same
byte for byte on Python 3.9 and 3.13. Every analysis in it was chosen after the
sessions ran and their results were known. Nothing in it has a bar, and it changes no
verdict. Its intervals resample the 389 documents of the 960 pairs. A cost percentage
below compares two totals of session costs.

- The constant guess that `nodes` is the cheaper arm is right in 668 of the 960 pairs
  (69.6%, 95% interval 66.5% to 72.6%), and prediction M in 633 (65.9%). M minus the
  guess is -3.65 points (interval -7.23 to 0.00): prediction M names the cheaper arm
  no more often than the constant guess does. In the 307 pairs for which M calls for
  `whole`, M is right in 136 and the guess in 171. Prediction C calls for `nodes` in
  952 pairs and is right in 670. The guess is chosen on the pairs it is judged on. The
  two runs on train questions had pointed the same way: in their export lines `nodes`
  is the cheaper arm in 118 of the 150 pairs of the calibration run and in 108 of the
  150 of the exploratory run.
- `always nodes` cost 9,819 units per pair and `always whole` 13,164, so `always nodes`
  cost 25.4% less (interval 23.0% to 27.8%). The cheaper arm of each pair, which is
  known only afterwards, cost 8,986 units, 8.5% below `always nodes` (interval 7.6% to
  9.4%). Following prediction M cost 10,611 units, 8.1% above `always nodes` (interval
  5.8% to 10.4%), and following prediction C 9,818.
- The size rule of the offline test, replayed with the predicted session costs,
  starts 11 of the 960 questions from the whole file, each with a file of at most
  1,984 tokens, and costs 9,821 units per pair, 0.01% above `always nodes` (interval
  -0.06% to 0.09%). Told the calibrated shares of reading again, it starts 8 questions
  from the whole file and costs 9,819. In these sessions the rule cannot be told from
  `always nodes`, so they do not test its switch to the whole file.
- The predicted costs say why. Starting from `nodes` stays cheaper in expectation up to
  a probability of the follow-up read that is above 0.5 for 915 of the 960 questions
  (median 0.80), and the miss rates that the rule takes from the offline calibration
  lie between 29.0% and 48.1%.
- A threshold on the file size gains nothing either. Whole up to 1,200 tokens starts
  no question from the whole file, whole up to 4,000 costs 0.63% more than `always
  nodes`, and the best threshold in hindsight, 1,664 tokens, costs 0.03% less.
- `nodes` was the cheaper arm in 668 of the 684 pairs whose session of `nodes` did not
  have the whole file by its end, and in none of the 276 whose session had it. In the
  first group a session of `nodes` cost 7,347 units against 13,181 for `whole` (44.3%
  less), and in the second 15,946 against 13,122 (21.5% more).
- The cost formulas with more context have no session behind them. With 100,000 more
  tokens of context the size rule starts 739 of the 960 questions from the whole file,
  and with 150,000 more 948. At these two contexts and in both scenarios the two
  starts differ by 0.7% to 3.2%, and the rule ends between 0.5% below and 0.8% above
  the better of the two. At the context 0 the same formulas put `always nodes` at
  9,676 units per pair in the scenario `main` and at 9,238 in the scenario `measured`,
  where the sessions measured 9,819. Nothing was measured at a larger context.

**Further numbers from the same records.** A review of the draft write-up first
computed numbers of this kind on 25 December 2026, with the results known. `cc review`
was added on 26 December 2026, and on that day it computed `review/main/` from the main
run and its predictions, with its first 60 questions against the others and the three
secondary plans as `--samples`; `review/calibration/` from the calibration run, which
has no predictions; and `review/exploratory/` from the exploratory run and its
predictions. These are the commands, run in `bench/`; the order of the sample plans is
that of the record. They write the same bytes on Python 3.9 and 3.13. To make the
records again, give another `--out`: a directory that holds one of the two files is
refused.

```
PYTHONPATH=.:../src python3 -m excerptbench cc review --export results/cc-study/exports/main.jsonl --plan results/cc-study/plans/main.plan --predictions results/cc-study/predictions/main --first 60 --samples results/cc-study/plans/secondary-sonnet.plan results/cc-study/plans/secondary-opus.plan results/cc-study/plans/secondary-fable.plan --out results/cc-study/review/main
PYTHONPATH=.:../src python3 -m excerptbench cc review --export results/cc-study/exports/calibration.jsonl --plan results/cc-study/plans/calibration.plan --out results/cc-study/review/calibration
PYTHONPATH=.:../src python3 -m excerptbench cc review --export results/cc-study/exports/exploratory.jsonl --plan results/cc-study/plans/exploratory.plan --predictions results/cc-study/predictions/exploratory --out results/cc-study/review/exploratory
```

| Record | SHA-256 of `review.json` | SHA-256 of `review.md` |
| --- | --- | --- |
| `review/main/` | `490a2a3071ec08eedab232969b9cb3708b9035f467f63f68f73b50653915dd7a` | `9f3f38ee2cdf068e47f12cea6aff9308e902276db5833b98ad27a7c4d32501be` |
| `review/calibration/` | `bcbf73a553f1e361dcb479f084cf4cf73d3d0ec0266fbc22d095c413e0247bce` | `146b1e8bc5e3334cb42756c31b3d2ad30f8d9ebc4492cbc233965e26133020e6` |
| `review/exploratory/` | `ebe9142366a90454cad90cc0472c89e906f912ce7008f1eb7a59e48851d9ba18` | `fe774b7148ac17d370b98c3988e0718c41f23d25d940104aad83b7be5f1ae98b` |

Everything in them was chosen after the sessions ran and their results were known.
Nothing in them has a bar, and they change no verdict. An interval resamples the
documents of the pairs it is over. The numbers below are those of the main run where
no other run is named.

- A question cost 3,345 units less with `nodes` than with `whole` on average, 0.033 US
  cents at the list price. A session of `nodes` made 2.43 calls and took 4.12 seconds,
  one of `whole` 2.00 calls and 3.68 seconds. `nodes` cost more in 292 of the 960
  pairs (30.4%, 95% interval 27.4% to 33.5%), and in the median of these pairs 18.7%
  more.
- In 1,918 of the 1,920 sessions the first call read all 3,268 tokens of the shared
  prefix from the cache; writing them instead costs 3,758 units more. With every
  session priced as if its first call had written the tokens that it read from the
  cache, `nodes` cost 19.8% less than `whole` (interval 17.9% to 21.7%), not 25.4%.
- Where the first read missed the evidence and the session ended without the whole
  file, `nodes` scored 2.45 points below `whole` over 120 pairs (interval -5.21 to
  0.13); where it ended with the whole file, 1.22 points above over 125 pairs
  (interval -1.74 to 4.31). The first of these differences is -5.81 points over 33
  pairs in the calibration run (interval -11.98 to -0.67) and -5.03 over 24 pairs in
  the exploratory run (interval -13.24 to 1.79). The answer tables of the three
  records hold 24 intervals, eight sets of pairs in each, and that of the calibration
  run, -11.98 to -0.67, is the only one that excludes 0. What the sessions did decides
  which pairs are in the four sets by the first read, so their differences describe the
  sessions and test nothing.
- 83 sessions of `nodes` searched the file a second time, and 29 of them had the whole
  file by the end. By the tool server's estimate these 29 were sent 61,613 tokens more
  than the one result with which the other arm's session got the whole file (median
  1,867), because a second search sends sections again; the 199 sessions with one
  `read_file` and then one `read_more` were sent a median of 337 more than that one
  result. What the 29 were sent beyond that median is worth 64,800 units at the price
  of a cache write, 0.69% of what all sessions of `nodes` cost.
- No session ran with more context. With more tokens read from the cache by every
  recorded call, `nodes` costs 14.5% less than `whole` at 20,000 tokens more (interval
  12.1% to 16.8%) and 6.3% less at 50,000 (3.2% to 9.9%), but 2.9% more at 100,000
  (0.7% to 5.1%) and 7.2% more at 150,000 (5.1% to 9.4%). Without the price tier both
  arms cost the same at 77,563 tokens more; in the two runs on train questions, where
  `nodes` saved more and made fewer extra calls, at 183,729 (calibration) and at
  144,775 (exploratory).
- The cost formulas are kinder to `nodes`: at 100,000 tokens more they put it 0.7%
  (`main`) and 3.0% (`measured`) below `whole`, not above. They charge 0.3198 and
  0.2875 extra calls per question, the sessions made 0.4313, and every extra call
  reads the added context once more.
- In the first tenth of the plan's order 39.6% of the sessions of `nodes` had the
  whole file by the end, in the other tenths 22.9% to 32.3%. The three secondary plans
  hold exactly the first 60 questions of the main plan, in the same order. On these,
  28 of 60 sessions of `nodes` had the whole file by the end (46.7%), on the others
  248 of 900 (27.6%). The first 60 are 32 offline hits and 28 offline misses. At the
  shares after an offline hit (22.4%) and after an offline miss (42.3%) over all
  pairs, 19.0 of the 60 would have had it.

**The samples of the other models.** The addendum gives Claude Sonnet 5.5, Claude
Opus 5.5 and Claude Fable 5.2 a smaller sample each, reported with intervals and
without a verdict: the bars are read on Haiku. On 17 December 2026 one chain of
commands ran the three in rising order of price, in 36 minutes. For each model it
checked that the agent's version was 2.1.326, ran one smoke session, which enters
nothing, and the 30 sessions of the calibration plan, made the constants and the
predictions, pushed them, and only then ran the 120 sessions of the secondary plan.
Every run had the ceiling of 40% of the weekly allowance and its own spending
ceiling, and none reached either. All 450 sessions have the status `ok`, and none
has a flag or a call to a second model. Together they are worth 21.31 USD at the
list prices.

| Plan | Sessions | Worth at the list price | SHA-256 of the export lines in `exports/` |
| --- | --- | --- | --- |
| `calibration-sonnet.plan` | 30 | 0.66 USD | `6fd2d7796cad9f4a3deec5531d2019b6d93c5c3a7346a626c49ff11123bb0293` |
| `secondary-sonnet.plan` | 120 | 2.19 USD | `ea7e1d187c01e70d9ccf6695c108ce2983daaae4a3b910d615218325db2d606b` |
| `calibration-opus.plan` | 30 | 1.33 USD | `25addfa420a8bece30bb5625a16ffc31d72c22a61eac6750b7093cbfb5634709` |
| `secondary-opus.plan` | 120 | 4.83 USD | `eac5e1704a85220d3515118ede97789854c986f2b05ae31d21c66afc9dddd80d` |
| `calibration-fable.plan` | 30 | 2.65 USD | `de9a6d58813b078115d5dc98304ca1144db54aa457d15858014c4cf036eb7bfd` |
| `secondary-fable.plan` | 120 | 9.65 USD | `86ed79eb3a45d8c51b367a8bbdc46635ddc55e4d40b4f77dfcd8690cbfdf33e7` |

The constants are `params/sonnet.json` (SHA-256
`4accde3490b6fea9fd638f2b4da63aa5acc2881a05929062d160b18bd70e002a`), `params/opus.json`
(`93cb874c21a46a0129dd31f26936099205d04a3b203db523a7d1f5ed87b7ce16`) and
`params/fable.json`
(`277250f52a275f81b1c1e6aa3cc90484d2dc1b86a336b49bb211660600c9875c`). Each rests on 15
pairs, of which the offline table counts 11 as hits and 4 as misses, so the two
shares of reading again come from very few sessions (after a hit and after a miss:
0.0% and 50.0% for Sonnet, 9.1% and 25.0% for Opus, 18.2% and 50.0% for Fable).
`cc params` and `cc predict`, run again from the commit that was public before the
chain started, give the same constants and predictions byte for byte on Python 3.9
and 3.13.

`cc analyse` computed `analysis/secondary-sonnet/`, `analysis/secondary-opus/` and
`analysis/secondary-fable/` (`analysis.json`, SHA-256
`2c59be70d7720a1c8f37a469eeab75f587136539b65ba11416c5490ab2e722f3`,
`3645010ecb70f3196bb9283e54a3622628e78670988b3c48aa9843c4446f8edd` and
`601e236d961e5690e86366d64e519f1aaa66884ee666f84b0556df99a7b45892`), the same byte for
byte on Python 3.9 and 3.13. All 60 pairs of each sample are complete. The analysis
files print `passed` or `failed` against the bars of the main run; for these samples
those words are no verdict. The intervals resample the 54 documents of the 60 pairs.

| Measure | Sonnet 5.5 | Opus 5.5 | Fable 5.2 |
| --- | --- | --- | --- |
| B1: cache identity entries in the 120 sessions | 131, all true | 144, all true | 147, all true |
| B2, prediction M: cheaper arm named right | 37 of 60 pairs, 61.7% (95% interval 50.0% to 73.2%) | 38, 63.3% (50.8% to 75.4%) | 40, 66.7% (54.1% to 78.3%) |
| B2, prediction M: median error of the predicted session cost | 6.9% | 8.4% | 7.3% |
| B2, prediction C: cheaper arm named right | 51 of 60 pairs, 85.0% (76.3% to 93.2%) | 42, 70.0% (57.4% to 82.1%) | 40, 66.7% (54.2% to 78.9%) |
| B2, prediction C: median error | 7.6% | 10.6% | 12.7% |
| B3: whole file by the end after a first read that missed the evidence | 4 of 12, 33.3% | 2 of 11, 18.2% | 13 of 21, 61.9% |
| B3: after a first read that held it | 5 of 48, 10.4% | 12 of 49, 24.5% | 8 of 39, 20.5% |
| B3: difference, with the 2.5th percentile of the bootstrap | 22.9 points, -5.1 | -6.3 points, -29.8 | 41.4 points, 14.1 |
| B4: F1 x 100 of the final line, `whole` and `nodes` | 53.05 and 54.40 | 57.48 and 58.21 | 60.26 and 61.55 |
| B4: difference | 1.35 points (-2.88 to 6.52) | 0.74 points (-2.60 to 3.59) | 1.28 points (-0.42 to 3.29) |

- With 60 pairs no sample can carry the claim of equal answers, which needs 870. By
  B4's secondary score, the F1 of the full answer, the differences are 0.51 points
  (interval -1.49 to 2.48), 0.81 (-0.47 to 2.07) and 0.15 (-1.18 to 1.41).
- A further read of any kind followed 33.3% of the first reads that missed the
  evidence and 14.6% of those that held it for Sonnet, 54.5% and 30.6% for Opus and
  76.2% and 23.1% for Fable. In every session the first call read the whole shared
  prefix from the cache.

`cc picks` computed `picks/secondary-sonnet/`, `picks/secondary-opus/` and
`picks/secondary-fable/` from the same export lines, predictions and constants
(`picks.json`, SHA-256
`2051da8f29145f6b209adbd61d7e3c34e49989ac52d8b1a0fc9d4cdfcb39eb96`,
`2ec37dfa6026178779429a0946fb2b2b5b73bfc170885db5f07945e0d31e48c8` and
`4423a074d47fc80b9c6beb1f8d106e0204408f02e54cab826ec80c1e8202bd02`), the same byte for
byte on both Python versions. As for the main run, every analysis in these files was
chosen after sessions had been seen, nothing in them has a bar, and a cost
percentage compares two totals of session costs. In the order Sonnet, Opus, Fable:

- `nodes` was the cheaper arm in 51, 42 and 40 of the 60 pairs. `always nodes` cost
  6,485, 7,959 and 8,263 units per pair and `always whole` 11,785, 12,168 and 11,839,
  so the sessions that started from the top 4 sections cost 45.0% less on average
  (interval 38.2% to 51.0%), 34.6% less (25.1% to 43.3%) and 30.2% less (21.4% to
  38.5%), on the session's cost, with the agent free to read more. A unit is priced
  by each model's own list price.
- Prediction C calls for `nodes` in all 60 pairs of every sample, so it is the
  constant guess that `nodes` is the cheaper arm. Prediction M calls for `nodes` in
  the 32 pairs that the offline table counts as hits. M minus the guess is -23.33
  points (interval -38.33 to -8.47), -6.67 (-25.00 to 10.53) and 0.00 (-18.03 to
  17.46): in no sample does M name the cheaper arm more often than the guess, and in
  the sample of Sonnet it does so less often. Following M cost 31.2% more than `always
  nodes` (interval 16.4% to 49.0%), 18.9% more (5.5% to 36.3%) and 10.9% more (0.9% to
  23.3%).
- The size rule of the offline test starts no question of any sample from the whole
  file, so here it is `always nodes`, and these sessions do not test its switch
  either. The smallest file of the 60 questions has 2,947 tokens.
- The session of `nodes` had the whole file by its end in 9, 14 and 21 of the 60
  pairs, and it was the cheaper one in 0, 0 and 1 of those and in 51 of 51, 42 of 46
  and 39 of 39 of the others.
- The totals that prediction M gives for the sessions of `whole` are 1.6%, 1.7% and
  0.7% above the measured ones, and those for `nodes` 37.5%, 17.1% and 8.8% above: M
  charges the rest of the file after each of the 28 offline misses, and by the end
  the whole file had been delivered after 7, 9 and 15 of them.
- The same 60 questions are the first of the main plan. Counted from
  `exports/main.jsonl`, the sessions of Claude Haiku 5.5 on them had `nodes` as the
  cheaper arm in 31 pairs and cost 11,043 units per pair against 12,881 for `whole`,
  14.3% less; the session of `nodes` had the whole file by its end in 28 of the 60.
  Over the four models the order of the cost differences is the order of these
  counts (9, 14, 21 and 28).
- Each sample is one run of 60 pairs with one model, and its intervals are wide. The
  samples show the direction of the main run on three more models; they are not a
  test of it.

**The offline results with the measured rates.** The frozen plan says that B3
measures how far real behaviour is from the main scenario of the cost model, in which
the agent reads the rest of the file after every miss and after no hit, and that the
write-up recomputes the offline results with the measured rates. The stage `reread`
does it from the rows the confirmatory run saved (see Rates of reading again). Its
files are `results/confirm/reread.md` and `results/confirm/reread_summary.json`, from
a run at the commit that `results/confirm/manifest.json` names. Nothing in it has a
bar, and it changes no verdict. Every percentage below is a share of the read's cost.

- With the two rates of B3 (21.1% after a hit, 51.0% after a miss) and the rules as
  they were frozen, the max excess of `break-even, blind` over the 324 settings is
  17.24%, against 4.10% in the main scenario. The 95% interval at its worst setting
  runs from 14.58% to 19.69%, its mean excess over the settings is 1.17%, and it is
  above 5.00%, the bar of A1, in 24 settings. So the rule does not stay within 5.00%
  of the best price-blind policy once the passage reads are charged at the measured
  rates. This is the recomputation the plan announced.
- All 24 settings are those of the inner reader `best passages`, where the max excess
  is 17.24%. It is 2.92% with `bm25-nodes@4`, the reader of the sessions, and 4.53%
  with `grep-2call`. The rates were measured with `bm25-nodes@4` only; for the two
  other readers they are an assumption.
- At the four corners of the 95% intervals of the two rates, the max excess of
  `break-even, blind` is between 9.17% and 27.00%.
- At the same rates `break-even` reaches 9.73%, `break-even, binned q` 16.06%,
  `tuned threshold` 24.82% and each price-blind policy between 83.98% and 221.80%. The
  max excess of `break-even, blind` stays 7.59 points below that of `tuned threshold`
  and far below that of each price-blind policy, the comparisons of A4 and A2.
- At the rule's worst setting (`best passages`, sonnet-5.5, C = 150,000, T = 1,
  a = 150) the mean cost per question of `always inner` falls from 9.06 thousand units
  in the main scenario to 7.66 thousand at the rates of B3, and that of the best
  price-blind policy from 8.88 thousand to 7.52 thousand. `break-even, blind`, which
  still expects the rest of the file after every miss, pays 8.81 thousand, close to
  the 8.99 thousand of `always whole`. There the frozen rule reads the whole file too
  often: the sessions went back for it after about half of their misses, not after
  all of them.
- Counted by the offline judgement, which is the judgement the cost model charges by,
  the rates give a max excess of 24.10% for the whole file by the end (22.4% and
  42.3%; 30 settings above 5.00%) and of 11.09% for any further read (26.2% and 51.8%;
  20 settings). These two countings were chosen after the sessions had been seen.
- A rule that is told a pair of rates takes q r_miss + (1 - q) r_hit as the
  probability of a follow-up call. Told the shares `p_back_hit` and `p_back_miss`
  (12.9% and 49.0%), which were calibrated on the 150 train questions and pushed
  before any session on a test question, `break-even, blind` has a max excess of
  1.96% at the rates of B3 and of 2.09% and 2.20% at the two other countings, with no
  setting above 5.00%; in the main scenario itself, where the agent goes back after
  every miss, the rule told those shares has 10.57%, with 3 settings above. Told the
  whole-file rates of the calibration run by the offline judgement (10.9% and 36.7%,
  11 of 101 and 18 of 49 sessions; the counts given above for that run, 13 of 101 and
  16 of 49, are by the judgement of the session's first read) it has 2.75%, 2.17% and
  8.50%, the last with 4 settings above. A rule that is told rates was defined after
  the sessions had been seen. It is a hypothesis for a new preregistered test, not a
  result of this one.
- Limits: the rates come from one reader, one model and one question per session; the
  cost model still has only a passage read with or without one read of the rest of
  the file; and the intervals do not include the uncertainty of the rates.

### The plugin as installed (protocol `cc-2`)

The study above measured its own tool server, not the plugin that people install. The
second protocol, `cc-2`, measures the plugin in the agent as it comes, beside the agent
alone and beside the study's two arms. What it asks, how many sessions it has, what is
computed from them and how a result may be put in words was fixed before its first
session in [`prereg/addendum-2.md`](prereg/addendum-2.md). It was designed after the
study's results were known. It has no bar and gives no verdict. Plans, runs and exports
of `cc-1` stay as they are described above, and a command of the one protocol refuses
the exports of the other.

**The arms.** Every question runs once in each arm of the plan, with the same question
turn, the same `neutral` instruction and the same model.

| Arm | Tools the agent has | Where the file is | Turn limit |
| --- | --- | --- | --- |
| `whole` | the study's `read_file` and `read_more`; the first read gives the whole file | the study's tool server | `max_turns` (8) |
| `nodes` | the same two; the first read gives the best sections | the study's tool server | `max_turns` (8) |
| `builtin` | the agent's built-in tools, as they come | a real file in `files_cwd` | `max_turns_files` (16) |
| `plugin` | the built-in tools and the plugin: its server's four tools and its skill | a real file in `files_cwd` | `max_turns_files` (16) |
| `plugin-only` | the plugin's four tools alone | a real file in `files_cwd` | `max_turns_files` (16) |

- `whole` and `nodes` have the command line and the environment of `cc-1`.
- `builtin` and `plugin` leave tool search and the limit of a tool result at the agent's
  defaults (`ENABLE_TOOL_SEARCH` and `MAX_MCP_OUTPUT_TOKENS` are not set). The two differ
  by `--plugin-dir` and by `--allowedTools`, which approves the plugin's four tools and
  nothing else. `plugin-only` has the study's settings, `--tools ""` and
  `--disable-slash-commands`.
- `builtin` and `plugin` both pass
  `--disallowedTools mcp__claude-code-remote__list_events`. Under a subscription sign-in,
  version 2.1.358 of the agent lists this tool, which reads the events of the account's
  cloud sessions, with no server for it. The lists file (see below) allows no tool with a
  server's prefix beside an arm's own. The option is the agent's own way of leaving a
  tool out. In the checks it kept a named tool off the session's first line, and it
  changed nothing where the agent did not have the tool. If a session shows it all the
  same, `cc lists` still reports it as a problem. See note 11 of
  [`prereg/addendum-2.md`](prereg/addendum-2.md).
- In all of them `--setting-sources ""` keeps the user's own settings out and
  `--permission-mode dontAsk` denies what would need an approval.
- `files_cwd` is a directory of its own, empty at the start. Before a session the runner
  puts the question's document there, at the path that the question names, and takes it
  away afterwards. A session that changed the document or left anything else behind gets
  the status `guard`, and the run stops with the reason `cwd_changed`. **Two runs must
  never share a `files_cwd`**: each would take the other's document for a change. A
  regular file `.DS_Store`, which the Mac's Finder leaves behind, is ignored there as in
  `session_cwd`.
- The plugin is loaded from the folder `plugin_dir` for the session only. Its digest (over
  its manifest, its `.mcp.json`, its skills and the Python files of `src/excerpt`) must be
  `plugin_sha256`, by default that of release 0.2.0. A folder with a further part that the
  agent would load (commands, agents, hooks and the like), with a link among those files,
  or with any entry in `src` beside `excerpt` is refused.

**The commands**, in the order of a study. The paths are examples.

```
PYTHONPATH=bench:src python3 -m excerptbench cc init-config --claude /opt/homebrew/bin/claude --session-cwd ~/cc-sessions --files-cwd ~/cc-files --plugin-dir ~/excerpt-0.2.0 --model haiku --out cc2.json
PYTHONPATH=bench:src python3 -m excerptbench cc plan-installed --base main.plan --first sample.plan --per-stratum 50 --seed 20261228 --arms whole nodes builtin plugin plugin-only --model haiku --kind installed --out installed.plan
PYTHONPATH=bench:src python3 -m excerptbench cc check-plan --plan installed.plan --data /path/to/data
PYTHONPATH=bench:src python3 -m excerptbench cc earlier --plan installed.plan --export main.jsonl --ran-on 2026-12-17 --out earlier
PYTHONPATH=bench:src python3 -m excerptbench cc same-search --plan installed.plan --data /path/to/data --config cc2.json --out same-search.json
PYTHONPATH=bench:src python3 -m excerptbench cc lists --config cc2.json --arms whole nodes builtin plugin plugin-only --out lists.json
PYTHONPATH=bench:src python3 -m excerptbench cc run --config cc2.json --plan installed.plan --data /path/to/data --run-dir runs/installed --lists lists.json --plan-sha256 HEX --stop-at-utilization 0.40 --stop-at-usd 5
PYTHONPATH=bench:src python3 -m excerptbench cc export --run-dir runs/installed --out installed.jsonl
PYTHONPATH=bench:src python3 -m excerptbench cc compare --export installed.jsonl --plan installed.plan --earlier earlier/earlier.json --out analysis
```

`run` of a `cc-2` plan refuses to start without `--lists` and without both ceilings, and
for a plan of the kind `installed` without `--plan-sha256`, the hash that `check-plan`
prints. `smoke` and `calibrate` are of `cc-1` only. Every entry of `helper_models` in a
configuration of `cc-2` must have a list price, so that no session which passes the guard
is without a cost.

**The lists file.** The guard of `cc-1` knows its tools by name. Here the agent brings
its own, so `lists` starts one session in each arm exactly as `run` would, reads its
first line and ends it there. Per arm the file holds the names of the tools, plugins and
servers, the numbers of skills, slash commands and agents, and `names_sha256`, a hash
over the names of those three. The names themselves can be the user's own; `--show-names`
prints them to the console, through the name test above, and to no file. The file also
names the protocol, the agent, its version, the model and the `problems`: a missing tool
of the arm's own, a tool, server or plugin that is neither the arm's nor built in, a
built-in tool in an arm that switches them off. A file with a problem ends `lists` with
exit 3, and `run` refuses it. In a run, a session or a warm-up that shows a tool, plugin
or server that the lists do not name stops the run, and so does one that lacks a tool,
plugin or server that they do name for its arm (`init_missing`, with the names; for the
arm's own tools `missing_tool`); one whose `names_sha256` differs gets the flag
`names_changed` and goes on. **The sessions of `lists` are real sessions:** each is ended
at its first line, but a first model request may already be out by then. Nothing of it is
read or counted, and no ceiling holds it.

**The warm-up.** At every start of `run`, before the first session, one session runs on
the built-in document for each kind of fixed prompt that is still to come: `study`
(`whole`, `nodes`), `default` (`builtin`, `plugin`, whose fixed prompts were the same byte
for byte) and `plugin-only`. It gets a journal record of the type `warmup`. Its cost
counts towards `--stop-at-usd`, the guard holds for it, and it is in no export line and
in no measure.

**A session with a helper agent.** In `builtin` and `plugin` the agent can start another
agent in the background. The stream then holds several cycles, each with its own init
line and result line, and this is how it is read (in the three arms with a real file;
`whole` and `nodes` keep the rules above):

- Every init line passes the guard. Turns and denials are the sums over the result
  lines. The cost and the tokens per model count from the start of the session and only
  grow, so they are those of the result line with the largest cost (in every arm). When
  that is not the last line, the session has the flag `totals_order`.
- A name in the tokens per model that is the plan's model with a suffix (a date, `[1m]`)
  is that model: the counts stand under the plan's name, and the session has the flag
  `model_suffix`. A suffix starts with neither a letter nor a digit, so
  `claude-haiku-5-50` is not `claude-haiku-5-5`. A helper model of the configuration with
  a suffix counts as that one. Any other name stops the run (`model_changed`), but for an
  entry `<synthetic>` that counts no token and no cost. The same rule holds for the model
  of the init line and of every call.
- The answer is the text of the last result line that holds a `Final answer:` line: the
  agent can answer first and then only take note of what its helper reported. When no
  result line holds one, it is the last text that is not empty. `answer_cycle` says which
  result line it was. A `Final answer:` line is what the study's scoring takes for one
  (`score.final_answer`), so a cycle whose last line has another form
  (`Final answer : x`) is passed over when another cycle has the plain form.
- The session is over `exit_grace_s` after its last line, but not while a cycle is open
  or a background task is running. `timeout_s` holds in any case. When the agent ends
  before that, the status stays what the result lines say, and the session has the flag
  `cycle_open` (an init line came after the last result line) or `task_open` (the last
  list of background tasks was not empty).
- The helper's own model calls show only a placeholder for their output. They are
  therefore priced from the totals: what these hold beyond the main loop's calls, kind by
  kind and at the list price of each model. `side_same` counts the helper's calls that
  the stream shows. Calls that only the totals show have a price but are in no count.
- What the helper reads, and its report, are not in the measures of what the session
  received. The prompt and the report of a helper reach no record; they are in the raw
  stream, on the machine.

**The session record** has these further fields. `received` is measured on the text of
the tool results, the same way in every arm: the running text of the file is cut into
lines, and a line counts as received when a result holds it, whatever stands around it.

- `calls`: per tool call a list of the short tool name; its kind (`builtin`, `plugin`,
  `study`, `unlisted`); one word of detail (for `Read` `full` or `part`, for `Bash` the
  first command word if it is a known one, for `Skill` and `ToolSearch` whether they were
  about the plugin, else `other`); whether the result was an error, a denial, a pointer to
  a file on disk; its characters and estimated tokens; whether it was a read (no error,
  and it holds a line of eight words or more); and the share of the file in it. A
  called tool that the session does not list is written by name only if it is a known
  tool of the agent, the study or the plugin, else as `[unlisted]`.
- `first`: the first read: its place, tool, kind and share, and whether it held the
  evidence. `end`: the share of the file in all results together, `whole` (a share of at
  least 99%), the number of `reads`, and whether all reads together held the evidence. A
  session without a read holds no evidence, neither at its first read nor by the end.
- `plugin_calls`, `plugin_reads`, `tool_search`, `skill_plugin`, `denied`, `pointers`,
  `subagent_calls` and `side_calls`: counts.
- Beside `received`: `denials` (as the agent counts them), `cwd_changes`, `cycles`,
  `answer_cycle`, `side_same` and `totals` (per model the five kinds of tokens and the
  agent's own cost), and in `result` the agent's own count of helpers, `spawned`.

A tool result whose text arrives as escaped JSON is matched on its first line only, since
the `\n` of the escaping sticks to the word after it. No tool of the five arms answers that
way.

**Export fields** of a `cc-2` line: all those of `cc-1` above, of which `tools`,
`first_read`, `fallback`, `tool_tokens`, `whole_by_end` and `reads` are null in the arms
with a real file, since they come from the study's tool server; and

| Field | Holds |
| --- | --- |
| `protocol` | `cc-2` |
| `received` | the block above |
| `denials` | permission denials that the agent counted |
| `init` | a hash over the tools, plugins and servers that the session showed |
| `version` | the version of the agent |
| `lists_sha256`, `plugin_sha256`, `plan_sha256` | the lists file, the plugin's folder and the plan of the run |
| `cycles` | result lines in the stream |
| `answer_cycle` | the result line that the answer is from, counted from 1; null when none has a text |
| `side_same` | the helpers' model calls on the session's own model |
| `side_prompt` | the longest prompt of a helper's call in tokens, null without one |
| `side_prompts` | the same per model of the helpers' calls, as [model, tokens] |
| `spawned` | how many helpers the agent says it started, helpers of helpers included; null when it does not say |
| `side_usd` | per helper's call its model and a price from the placeholder count: too low, and not used by the analysis |
| `models` | per model its name, fresh input, 5-minute writes, 1-hour writes, cache reads, output, and the agent's own cost; when the agent does not split the writes by lifetime, all of them stand under the configured one and the other is null |
| `log_end_hit` | in `whole` and `nodes`, whether all reads together held the evidence by the tool server's log |

`usd` of an arm with a real file is the price of the totals, so that `--stop-at-usd`
counts the helpers; `units` is the main loop alone in every arm. `wall_s` runs from the
start of the agent to its end, so its start-up and its shutdown are in it.

**The analysis.** Each of these commands reads export lines and a plan, or files on the
disk, and starts no session. None overwrites a file, and the same input gives the same
bytes.

| Command | Does |
| --- | --- |
| `earlier` | what an earlier `cc-1` run gave on the questions of a `cc-2` plan, `nodes` against `whole`: questions found, not found and not complete, cost, calls, seconds, answer score, whole file by the end, also by size group; writes `earlier.json` and `earlier.md` with the hashes of the plan and of the exports and with the day of the earlier run, which no export line tells and `--ran-on YYYY-MM-DD` must state; refuses exports of another model than the plan's |
| `same-search` | for every question of a plan, whether the text of the study's search equals that of the plugin's `excerpt_search`, apart from the line that the study's tool puts first; the file holds the counts and the ids of the questions that differ; starts the plugin's own tool server, no agent; a difference is a finding and no error, so the exit is 0 |
| `compare` | the arms side by side; writes `compare.json` and `compare.md`; works on a plan with only some of the arms and leaves out what needs the others; `--earlier FILE` puts an `earlier.json` of the same plan and subset beside today's figures |

`compare` and `earlier` take `--resamples` (10000) and `--seed` (20261228), and refuse
sessions of the stand-in without `--allow-stand-in`. Both also take `--subset PLAN`:
everything is then computed on the questions of `--plan` that `PLAN` holds too, as if
there were no others. `PLAN` is a plan of `cc-1` or `cc-2` on the same data set and split;
one with a question that `--plan` does not have is refused. The questions stand in the
order of `PLAN`, so the draws are those of a run of `PLAN` itself. The outputs name it
(`subset_sha256`, `subset_questions`) and count the lines left out (`outside_subset`),
and an `earlier.json` of another plan or subset is refused, as is one whose counts,
questions or figures do not agree with each other or with the plan. `earlier` refuses a
line of the earlier run without the key `wall_s`, `f1_final`, `whole_by_end`, `num_turns`
or `has_final`; null is accepted.

```
PYTHONPATH=bench:src python3 -m excerptbench cc earlier --plan installed.plan --subset sample.plan --export main.jsonl --ran-on 2026-12-17 --out earlier-sample
PYTHONPATH=bench:src python3 -m excerptbench cc compare --plan installed.plan --subset sample.plan --export installed.jsonl --earlier earlier-sample/earlier.json --out analysis-sample
```

What `compare` holds:

- **Costs** are those of whole sessions, helpers included, in units (the list price of
  one uncached input token of the plan's model) and in cents. A session whose totals hold
  less than its main loop's calls is counted as `usage_short`. One whose result line has no
  totals is priced from its main loop's calls alone and counted as `no_totals`. One with a
  model that has no list price is counted and left out of the comparisons of cost only.
  Writes that the totals do not split by lifetime are compared with those of the calls as
  one number, and what is left has the configured lifetime. The sessions with
  `model_suffix`, `totals_order`, `cycle_open` or `task_open` are counted per arm too.
- **The named comparisons** on the questions with a usable session in both arms: A
  `plugin` against `builtin`, C `plugin-only` against `whole`, D `plugin-only` against
  `nodes`, E `builtin` against `whole`, F `nodes` against `whole`. Each has the relative
  difference of the mean costs and the paired differences in units, cents, calls, seconds,
  evidence held at the first read and by the end, whole file by the end, and F1 of the
  answer. A difference is always the first arm minus the second, so below zero the first
  cost less. Every measure has its own number of pairs: cost needs a cost of both sessions,
  the others do not. Intervals are 95%, from draws of the documents. One sentence per
  comparison says what the signed text allows, with its setting.
- **What kind of plan it is.** A plan without all five arms is a sample: the title and the
  sentences say so, and one more sentence says that a sample shows a direction and is no
  test. A plan of the kind `rehearsal` gets no sentences about costs at all, since its
  numbers are no results. With `--subset` on a plan of five arms the sentences name the
  subset.
- **How a sentence about a cost begins.** Its number of questions is that of the questions
  behind the figure, the pairs with a cost in both arms:

  | Plan | All M questions | N of them |
  | --- | --- | --- |
  | five arms | "In this test a session ..." | "In this test, on N of its M questions, a session ..." |
  | five arms, `--subset` | "In this test, on the M questions of the subset, a session ..." | "In this test, on N of the M questions of the subset, a session ..." |
  | sample | "In this sample of M questions a session ..." | "In this sample, on N of its M questions, a session ..." |
  | sample, `--subset` | "In this sample of M questions a session ..." | "In this sample, on N of the M questions of the subset, a session ..." |

  When no difference was shown, "no difference in cost was shown; the interval was a to b"
  takes the place of "a session ..."; without `--subset` and with all questions, and for a
  sample with all of a subset's, it is "The test showed no difference in cost; the interval
  was a to b" or "The sample showed ...". The sentence of B has the same beginning with
  `--subset`, and none without it.
- **An export that is not complete.** The sentences then come after one in bold: "The
  export holds N of the plan's M sessions. The sentences below describe those sessions only
  and are no result of the test as planned." With `--subset` it counts the sessions "on the
  questions of the subset", and says so.
- **B**, in the arm `plugin`: in how many sessions the first read came from
  `excerpt_search`, `excerpt_read` or `excerpt_resolve`; beside it, any tool of the
  plugin, any call and any read of it, `ToolSearch`, the skill, sessions without a read,
  and those of them in which a helper agent was started, which may have read the file for
  the main loop. A helper may also read in a session whose main loop reads later.
- **Beside them:** a table of the arms, every measure by size group, the arm `plugin`
  split by its first read (these are not random groups), the most frequent sequences of
  tool calls, cold starts, the sessions whose answer is not from the last result line, how
  often the two ways of judging a read agree in `whole` and `nodes`, the other pairs of
  arms, and the same token counts priced as if every session had started cold and with
  cache writes at the one-hour price.
- **With `--earlier`:** the figures of the earlier run beside today's, each arm then and
  now, and the paired difference `nodes` minus `whole` in both runs with its change and
  the interval of that change, the day of the earlier run as it was stated, and the draws
  and the seed of its intervals. A later figure on the same questions also moves by chance.
- **Counts** of the sessions planned, found, missing and not of the plan, by status, arm
  and flag. A session that a guard stop ended runs again, and only its last attempt is
  exported; the stops are in the run's journal.

**What was checked about the agent, and how.** The rules above rest on sessions of Claude
Code 2.1.358 on Linux against a local stand-in for the model service. Scripted replies
took the place of a model: no model was called and nothing was spent. These checks showed:

- The plugin loads from its folder, its server connects, and its tools arrive by name
  only, so that `ToolSearch` has to load them. Its tools are denied without the approval.
- Reads and read-only shell commands work inside the session's directory. Writing,
  deleting, running a script and fetching a page were denied.
- A tool result over the agent's limit comes back as a pointer to a file on disk.
- A helper agent's calls, cycles and totals have the shape described above. The totals of
  the last result line were the main loop's calls and the helper's together, and at list
  prices they were the agent's own cost.
- Marked files were planted in the home directory and in a parent of the session's
  directory: `CLAUDE.md`, `AGENTS.md`, skills, agents, commands and MCP servers. With
  `--setting-sources ""` none of them was loaded; without it all were, except
  `AGENTS.md`. Another version of the agent, or another system, can differ; the lists
  file and the flag `names_changed` are there to show it.
- A tool named after `--disallowedTools` is left off the session's first line. This was
  tried with a built-in tool and with a tool of the plugin's server, named in full. A
  name that the session does not have changes nothing: the same tools are listed and the
  session starts as before. The tool that `builtin` and `plugin` keep out was never
  listed in these sessions on Linux, which have no sign-in. It was seen on the author's
  Mac under the subscription, when the lists were first made there on 29 December 2026
  (`results/cc-installed/lists/mac-first.json`). Whether the option keeps it out there is
  what the lists file made on the Mac with the option shows.

The stand-in agent of this package (`fake_claude.py`) writes sessions of these shapes for
the tests. It says nothing about what a model would choose to do.

**What it does not measure.** One question per session, on scientific papers, with one
version of the agent and one of the plugin. Long sessions, other kinds of files, the
user's own wording and other settings are not tested. The answers are scored, and the
scores are reported with their intervals, but the plan makes no claim about their
quality. A cost is a list price, no invoice. What a helper read is not judged, and a price
that depends on the length of a single prompt is not applied to a helper's calls, whose
lengths the totals do not show; the sessions with such a prompt, by the prices of the
helper's own model, are counted. A line of the file that a tool cut in the
middle does not count as received.
