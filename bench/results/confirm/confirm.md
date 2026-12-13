# ogbench confirmatory run

This is the preregistered confirmatory run: the pilot's pipeline, run once on the test split of QASPER with every parameter taken from the train split, judged against bars fixed in advance. No model read or answered anything. Costs are predictions from the cost model at list prices, not metered bills. Evidence recall says whether a reader delivered the text annotators marked as evidence; it is not answer accuracy.

## What was run

QASPER, calibration split train, test split test, seed 0, bars file version 1. The readers ran on the train split first; the test split's file was opened only after the calibration check below had passed.

| Split | Role | Questions | Included | Unanswerable | Tables or figures only | No evidence | Evidence not found |
| --- | --- | --- | --- | --- | --- | --- | --- |
| train | calibration | 2,593 | 2,101 | 271 | 139 | 82 | 0 |
| test | test | 1,451 | 1,310 | 79 | 42 | 20 | 0 |

The test split has 416 documents and 1,451 questions, of which 1,310 are kept, as the bars file expects.

## Frozen inputs

Each input was checked against its SHA-256 before it was used.

| Input | SHA-256 |
| --- | --- |
| bars file | 648581601c3eb6b9a3f2333c338cd51c913bee18989a7b4a62f4973c371838ea |
| pilot predict_summary.json | f18c3404181a3767604c71bef0c17bde34b32489caa3b4d3f756fd7e2b3b620a |
| qasper-train-v0.3.json (calibration split) | 9458bfe76074a8fa8d1685af02bcc73537aa6d338ad20591dfaff1946bc88bf4 |
| qasper-test-v0.3.json (test split) | 6e29ad410e6e39aa1936017fb965b30a20eb2e7751997f55b97c9d281aa884e5 |

The reader rows of both splits are in confirm_rows.jsonl, SHA-256 09d322bff65cc059b2924505ef6930e447347ed7220debf16425b315b8eab14e.

## Hypotheses

Each bar was fixed in the bars file before the run. The excess of a policy in a block is its mean predicted cost over the cheapest mean cost among the price-blind policies (always whole, always inner, whole up to 1,200, whole up to 4,000, share rule 0.8) in that block, minus 1. Its max excess is the largest over all 324 main-scenario blocks (inner reader, profile and regime). A3 takes the 95% document bootstrap interval of the reader's recall on the test split, over all questions, under the main rule. Every comparison uses unrounded values; the table rounds them.

| Hypothesis | Bar | Observed | Result |
| --- | --- | --- | --- |
| A1 | max excess of break-even, blind at most 5.00% | 4.10% | PASS |
| A2 | max excess of each of always whole; always inner; whole up to 1,200; whole up to 4,000; share rule 0.8 at least 25.00% | always whole 62.60%; always inner 233.91%; whole up to 1,200 233.91%; whole up to 4,000 201.89%; share rule 0.8 199.64%; none falls short | PASS |
| A3 | upper end of the 95% interval of the recall of bm25-nodes@4 below 80.00% | 70.78% (recall 67.94%, interval [65.25, 70.78], 1,310 questions) | PASS |
| A4 | max excess of break-even, blind minus that of tuned threshold at most 1.00 points | 4.10% minus 5.99% is -1.89 points | PASS |

## Calibration check

The calibration recomputed from the train split equals the values the pilot published, after the same rounding to six significant digits: 613 values compared. They are, for each inner reader, its main-scenario calibration record (the reader, and so the passage choice, with the passage candidates' costs, the question count, the miss rate, the mean reads and covered tokens, the share bins and the size groups), the tuned threshold of every inner reader, profile and regime, and the reader, question count and miss rate of each sensitivity scenario's calibration.

| Inner reader | Reader | Calibration questions | Calibration miss rate |
| --- | --- | --- | --- |
| bm25-nodes@4 | bm25-nodes@4 | 2,101 | 39.1% |
| best passages | bm25-passages@4x3 | 2,101 | 51.8% |
| grep-2call | grep-2call | 2,101 | 46.6% |

## Max excess per policy

For each policy, its max excess over the main-scenario blocks, the setting where it occurs (the first block in order when several tie), and a 95% bootstrap interval of its excess at that setting from 2,000 resamples of the test documents, with the plan the blocks use. In each resample the excess is the policy's mean cost over the smallest mean cost of the price-blind policies, minus 1.

| Policy | Max excess | Worst setting | 95% CI |
| --- | --- | --- | --- |
| always whole | 62.6% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | [57.3, 68.0] |
| always inner | 233.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [220.8, 246.6] |
| whole up to 1,200 | 233.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [220.8, 246.6] |
| whole up to 4,000 | 201.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [190.5, 214.0] |
| share rule 0.8 | 199.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [188.6, 210.7] |
| tuned threshold | 6.0% | best passages, haiku-5.5, C = 50,000, T = 10, a = 400 | [3.4, 9.2] |
| break-even | 4.1% | best passages, fable-5.2, C = 150,000, T = 1, a = 60 | [2.2, 6.3] |
| break-even, binned q | 5.1% | best passages, sonnet-5.5, C = 150,000, T = 10, a = 150 | [1.7, 8.7] |
| break-even, blind | 4.1% | best passages, haiku-5.5, C = 50,000, T = 1, a = 60 | [1.4, 7.0] |
| hindsight oracle | -0.2% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | n/a |

## Evidence recall on the test split

Recall is the share of test questions for which a reader delivered every evidence unit of at least one annotator, with a 95% bootstrap interval that resamples documents.

| Reader | Questions | Recall [95% CI] |
| --- | --- | --- |
| whole | 1,310 | 100.0% [100.0, 100.0] |
| bm25-nodes@1 | 1,310 | 28.1% [25.6, 30.7] |
| bm25-nodes@2 | 1,310 | 46.3% [43.4, 49.4] |
| bm25-nodes@4 | 1,310 | 67.9% [65.2, 70.8] |
| bm25-nodes@8 | 1,310 | 87.8% [85.8, 89.7] |
| bm25-passages@4x1 | 1,310 | 38.5% [35.7, 41.6] |
| bm25-passages@4x2 | 1,310 | 52.4% [49.6, 55.1] |
| bm25-passages@4x3 | 1,310 | 58.5% [55.8, 61.1] |
| share-rule@0.8 | 1,310 | 69.5% [66.7, 72.2] |
| grep-1call | 1,310 | 64.2% [61.7, 66.8] |
| grep-2call | 1,310 | 64.2% [61.7, 66.8] |
| oracle-evidence | 1,310 | 100.0% [100.0, 100.0] |

### By file size

Recall [95% CI] by the size of the question's file in estimated tokens.

| Reader | 1,200 to 4,000 (n=178) | above 4,000 (n=1132) |
| --- | --- | --- |
| whole | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] |
| bm25-nodes@1 | 32.0% [25.4, 39.2] | 27.5% [24.8, 30.3] |
| bm25-nodes@2 | 52.2% [45.5, 59.1] | 45.4% [42.3, 48.6] |
| bm25-nodes@4 | 77.5% [70.6, 84.1] | 66.4% [63.5, 69.2] |
| bm25-nodes@8 | 94.9% [91.3, 97.9] | 86.7% [84.5, 88.7] |
| bm25-passages@4x1 | 47.2% [39.5, 54.2] | 37.2% [34.1, 40.3] |
| bm25-passages@4x2 | 60.1% [52.9, 67.0] | 51.1% [48.1, 53.9] |
| bm25-passages@4x3 | 67.4% [60.5, 74.4] | 57.1% [54.1, 59.9] |
| share-rule@0.8 | 82.6% [75.9, 88.6] | 67.4% [64.5, 70.4] |
| grep-1call | 71.9% [64.7, 78.5] | 63.0% [60.2, 65.7] |
| grep-2call | 71.9% [64.7, 78.5] | 63.0% [60.2, 65.7] |
| oracle-evidence | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] |

## Sensitivity: lenient hits

A hit needs only one evidence unit of one annotator (any-unit recall), and a miss reads the file text not covered, as in the main scenario. A check of one assumption, not a second main result. Only the regimes with a = 150 were run, and the passage reader is the one the main scenario chose. 4 question costings took the ledger path.

| Inner reader | Reader | Calibration questions | Calibration miss rate |
| --- | --- | --- | --- |
| bm25-nodes@4 | bm25-nodes@4 | 2,101 | 30.3% |
| best passages | bm25-passages@4x3 | 2,101 | 36.7% |
| grep-2call | grep-2call | 2,101 | 32.5% |

## Sensitivity: whole-file follow-up

A hit needs every unit of one annotator, as in the main scenario, but a miss reads the whole file again instead of the text not covered. A check of one assumption, not a second main result. Only the regimes with a = 150 were run, and the passage reader is the one the main scenario chose. 8 question costings took the ledger path.

| Inner reader | Reader | Calibration questions | Calibration miss rate |
| --- | --- | --- | --- |
| bm25-nodes@4 | bm25-nodes@4 | 2,101 | 39.1% |
| best passages | bm25-passages@4x3 | 2,101 | 51.8% |
| grep-2call | grep-2call | 2,101 | 46.6% |

## Max excess per policy in each scenario

Each policy's max excess over the blocks with a = 150, in the main scenario and in each sensitivity scenario.

| Policy | Main | lenient hits | whole-file follow-up |
| --- | --- | --- | --- |
| always whole | 60.6% | 96.0% | 36.6% |
| always inner | 210.6% | 179.3% | 221.1% |
| whole up to 1,200 | 210.6% | 179.3% | 221.1% |
| whole up to 4,000 | 181.6% | 152.4% | 191.4% |
| share rule 0.8 | 179.4% | 150.5% | 188.9% |
| tuned threshold | 5.5% | 6.0% | 6.6% |
| break-even | 4.1% | 3.5% | 5.3% |
| break-even, binned q | 5.1% | 3.5% | 6.0% |
| break-even, blind | 3.9% | 5.0% | 5.3% |
| hindsight oracle | -0.3% | -0.3% | -0.3% |

## Token-scale check

Every recorded size (file tokens, delivered tokens, covered tokens and each call's tokens) was multiplied by 1.15 and rounded half up, in both splits, and the main scenario was computed again, with its calibration, the passage choice included, recomputed from the scaled calibration rows. It shows how far the results lean on the token estimator. Nothing here has a bar.

| Policy | Max excess | Max excess, scaled | Worst setting, scaled |
| --- | --- | --- | --- |
| always whole | 62.6% | 62.9% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 |
| always inner | 233.9% | 200.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| whole up to 1,200 | 233.9% | 200.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| whole up to 4,000 | 201.9% | 187.5% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| share rule 0.8 | 199.6% | 171.0% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| tuned threshold | 6.0% | 6.0% | best passages, haiku-5.5, C = 50,000, T = 1, a = 60 |
| break-even | 4.1% | 4.3% | best passages, fable-5.2, C = 150,000, T = 1, a = 150 |
| break-even, binned q | 5.1% | 3.9% | best passages, haiku-5.5, C = 50,000, T = 1, a = 400 |
| break-even, blind | 4.1% | 3.9% | best passages, haiku-5.5, C = 50,000, T = 1, a = 150 |
| hindsight oracle | -0.2% | -0.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |

| Quantity | Main | Scaled | Bar |
| --- | --- | --- | --- |
| A1: max excess of break-even, blind | 4.10% | 3.90% | none |
| A2: max excess of always whole | 62.60% | 62.90% | none |
| A2: max excess of always inner | 233.91% | 200.88% | none |
| A2: max excess of whole up to 1,200 | 233.91% | 200.88% | none |
| A2: max excess of whole up to 4,000 | 201.89% | 187.54% | none |
| A2: max excess of share rule 0.8 | 199.64% | 170.97% | none |
| A4: max excess of break-even, blind minus that of tuned threshold | -1.89 points | -2.12 points | none |

## Session length unknown

The calibrated policies in the main results are told the setting, the number of later calls T included, and a harness cannot know T when it reads a file. Here `break-even, blind` and `tuned threshold` decide as if T were 1, 10, 20 or 50 (20 is the mean of 1, 10 and 50, the values of the main scenario, rounded to a whole call), with the true context size C and tool-call size a, and every read is priced at the true setting. `told` is told the true T and repeats the main result: its costs computed here equal those of the main-scenario blocks in all 648 values compared. A policy's excess in a setting is its mean cost over the cheapest mean cost among the price-blind policies of the true setting, minus 1. Nothing here has a bar.

For each policy and assumption: its max excess over the 324 main-scenario settings (inner reader, profile and regime), the setting where it occurs (the first block in order when several tie), a 95% bootstrap interval of its excess there from 2,000 resamples of the test documents, with the plan the blocks use, its mean excess over the settings, and how many settings have an excess above 5.00%, A1's bar, here only a reference line.

| Policy | Assumption | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% |
| --- | --- | --- | --- | --- | --- | --- |
| break-even, blind | told | 4.1% | best passages, haiku-5.5, C = 50,000, T = 1, a = 60 | [1.4, 7.0] | 0.1% | 0 |
| break-even, blind | assumes 1 | 36.4% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 | [31.0, 41.7] | 2.8% | 54 |
| break-even, blind | assumes 10 | 29.2% | best passages, haiku-5.5, C = 150,000, T = 50, a = 60 | [24.1, 34.3] | 1.1% | 23 |
| break-even, blind | assumes 20 | 16.0% | best passages, haiku-5.5, C = 150,000, T = 50, a = 400 | [11.9, 20.4] | 0.5% | 20 |
| break-even, blind | assumes 50 | 32.5% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | [25.9, 39.4] | 0.6% | 11 |
| tuned threshold | told | 6.0% | best passages, haiku-5.5, C = 50,000, T = 10, a = 400 | [3.4, 9.2] | 0.2% | 3 |
| tuned threshold | assumes 1 | 42.2% | best passages, haiku-5.5, C = 50,000, T = 50, a = 400 | [36.6, 48.2] | 3.1% | 55 |
| tuned threshold | assumes 10 | 29.8% | best passages, haiku-5.5, C = 150,000, T = 50, a = 60 | [24.7, 35.0] | 1.2% | 25 |
| tuned threshold | assumes 20 | 13.2% | best passages, sonnet-5.5, C = 150,000, T = 50, a = 60 | [10.1, 16.7] | 0.6% | 22 |
| tuned threshold | assumes 50 | 30.8% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | [24.4, 37.7] | 0.6% | 10 |

### Max excess by inner reader

Each policy's max excess over the settings of one inner reader under each assumption, beside the smallest max excess among the price-blind policies over the same settings, with that policy's name (the first in order when several are equal in the rounded summary): what the best fixed default risks with that reader.

| Inner reader | Policy | told | assumes 1 | assumes 10 | assumes 20 | assumes 50 | Best price-blind policy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | break-even, blind | 1.5% | 36.4% | 19.4% | 7.1% | 20.8% | whole up to 4,000 (18.0%) |
| bm25-nodes@4 | tuned threshold | 2.5% | 36.9% | 13.6% | 8.5% | 20.7% | whole up to 4,000 (18.0%) |
| best passages | break-even, blind | 4.1% | 31.3% | 29.2% | 16.0% | 32.5% | whole up to 4,000 (34.1%) |
| best passages | tuned threshold | 6.0% | 42.2% | 29.8% | 13.2% | 30.8% | whole up to 4,000 (34.1%) |
| grep-2call | break-even, blind | 2.0% | 14.8% | 7.5% | 6.6% | 14.1% | always whole (23.0%) |
| grep-2call | tuned threshold | 3.0% | 14.7% | 7.5% | 5.9% | 17.8% | always whole (23.0%) |

### Mixed workload

A mixed workload asks every test question once in each of the 27 regimes, with one inner reader and profile. A policy's workload cost is the sum over the regimes of its mean cost. The best single fixed policy is the price-blind policy with the lowest workload cost, the first in order on ties. This table gives each price-blind policy's workload cost over that of the best single one, minus 1, and the same for picking the cheapest price-blind policy in each regime, which needs to know the regime.

| Inner reader | Profile | Best single fixed policy | always whole | always inner | whole up to 1,200 | whole up to 4,000 | share rule 0.8 | Per-regime pick |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | haiku-5.5 | always inner | 25.9% | 0.0% | 0.0% | 0.5% | 0.1% | -2.4% |
| bm25-nodes@4 | sonnet-5.5 | always inner | 41.4% | 0.0% | 0.0% | 1.7% | 0.2% | -0.1% |
| bm25-nodes@4 | opus-5.5 | always inner | 41.4% | 0.0% | 0.0% | 1.7% | 0.2% | -0.1% |
| bm25-nodes@4 | fable-5.2 | always inner | 45.5% | 0.0% | 0.0% | 2.0% | 0.2% | 0.0% |
| best passages | haiku-5.5 | whole up to 4,000 | 17.1% | 0.4% | 0.4% | 0.0% | 0.3% | -4.7% |
| best passages | sonnet-5.5 | share rule 0.8 | 34.3% | 0.0% | 0.0% | 1.2% | 0.0% | -0.4% |
| best passages | opus-5.5 | share rule 0.8 | 34.3% | 0.0% | 0.0% | 1.2% | 0.0% | -0.4% |
| best passages | fable-5.2 | share rule 0.8 | 39.0% | 0.0% | 0.0% | 1.6% | 0.0% | 0.0% |
| grep-2call | haiku-5.5 | always whole | 0.0% | 57.3% | 57.3% | 47.8% | 46.5% | -1.9% |
| grep-2call | sonnet-5.5 | always whole | 0.0% | 20.8% | 20.8% | 15.9% | 14.8% | -4.3% |
| grep-2call | opus-5.5 | always whole | 0.0% | 20.8% | 20.8% | 15.9% | 14.8% | -4.3% |
| grep-2call | fable-5.2 | always whole | 0.0% | 12.6% | 12.6% | 8.7% | 7.6% | -4.1% |

Each policy's excess over the best single fixed policy under each assumption: its workload cost over that of the best single fixed policy, minus 1, with a 95% interval from 2,000 resamples of the test documents, in each of which the best single fixed policy is chosen again.

| Inner reader | Profile | Policy | told | assumes 1 | assumes 10 | assumes 20 | assumes 50 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | -2.4% [-3.7, -0.9] | 13.5% [9.5, 17.5] | 5.7% [3.0, 8.6] | 0.2% [-1.2, 1.8] | -0.1% [-0.5, 0.4] |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | -2.8% [-4.0, -1.4] | 14.2% [10.2, 18.2] | 2.7% [0.5, 5.1] | 0.9% [-0.5, 2.4] | -0.1% [-0.4, 0.3] |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | 0.0% [-0.5, 0.5] | 3.6% [2.5, 4.9] | 0.8% [0.2, 1.5] | 0.1% [-0.3, 0.5] | 0.0% [-0.3, 0.2] |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | 0.0% [-0.5, 0.5] | 3.2% [2.0, 4.5] | 1.3% [0.6, 2.0] | 0.3% [-0.2, 0.8] | 0.0% [-0.2, 0.1] |
| bm25-nodes@4 | opus-5.5 | break-even, blind | 0.0% [-0.5, 0.5] | 3.6% [2.5, 4.9] | 0.8% [0.2, 1.5] | 0.1% [-0.3, 0.5] | 0.0% [-0.3, 0.2] |
| bm25-nodes@4 | opus-5.5 | tuned threshold | 0.0% [-0.5, 0.5] | 3.2% [2.0, 4.5] | 1.3% [0.6, 2.0] | 0.3% [-0.2, 0.8] | 0.0% [-0.2, 0.1] |
| bm25-nodes@4 | fable-5.2 | break-even, blind | 0.1% [-0.2, 0.3] | 0.5% [0.2, 0.9] | 0.2% [-0.1, 0.4] | 0.1% [-0.2, 0.4] | 0.0% [-0.3, 0.2] |
| bm25-nodes@4 | fable-5.2 | tuned threshold | 0.2% [-0.1, 0.4] | 1.1% [0.6, 1.6] | 0.2% [-0.1, 0.5] | 0.2% [-0.1, 0.4] | 0.0% [-0.2, 0.1] |
| best passages | haiku-5.5 | break-even, blind | -4.6% [-6.2, -2.9] | 8.4% [4.6, 12.4] | 6.4% [2.9, 10.0] | 1.5% [-1.0, 4.1] | -0.2% [-0.7, 0.8] |
| best passages | haiku-5.5 | tuned threshold | -4.5% [-6.1, -2.8] | 9.5% [5.5, 13.7] | 6.9% [3.3, 10.5] | 0.1% [-1.9, 2.4] | -0.4% [-0.7, 0.2] |
| best passages | sonnet-5.5 | break-even, blind | 0.0% [-0.8, 0.8] | 6.8% [4.9, 8.8] | 2.8% [1.5, 4.2] | 1.1% [0.3, 2.1] | -0.1% [-0.4, 0.1] |
| best passages | sonnet-5.5 | tuned threshold | 0.1% [-0.7, 1.0] | 7.6% [5.5, 9.7] | 3.0% [1.7, 4.3] | 1.6% [0.5, 2.8] | -0.2% [-0.4, 0.1] |
| best passages | opus-5.5 | break-even, blind | 0.0% [-0.8, 0.8] | 6.8% [4.9, 8.8] | 2.8% [1.5, 4.2] | 1.1% [0.3, 2.1] | -0.1% [-0.4, 0.1] |
| best passages | opus-5.5 | tuned threshold | 0.1% [-0.7, 1.0] | 7.6% [5.5, 9.7] | 3.0% [1.7, 4.3] | 1.6% [0.5, 2.8] | -0.2% [-0.4, 0.1] |
| best passages | fable-5.2 | break-even, blind | 0.4% [0.0, 0.8] | 2.3% [1.5, 3.2] | 1.0% [0.4, 1.5] | 0.5% [0.1, 0.9] | -0.1% [-0.3, 0.1] |
| best passages | fable-5.2 | tuned threshold | 0.5% [0.0, 0.9] | 2.5% [1.6, 3.4] | 1.1% [0.6, 1.7] | 0.8% [0.3, 1.2] | 0.0% [-0.1, 0.1] |
| grep-2call | haiku-5.5 | break-even, blind | -2.3% [-3.1, -1.5] | -0.7% [-1.0, -0.3] | -1.3% [-2.1, -0.6] | -1.5% [-2.2, -0.7] | -1.8% [-2.8, -0.8] |
| grep-2call | haiku-5.5 | tuned threshold | -2.0% [-2.6, -1.4] | -0.8% [-1.0, -0.6] | -1.2% [-1.4, -0.9] | -1.3% [-1.6, -1.0] | -1.7% [-2.5, -1.0] |
| grep-2call | sonnet-5.5 | break-even, blind | -4.6% [-5.8, -3.4] | -2.8% [-3.7, -2.0] | -3.3% [-4.3, -2.4] | -3.6% [-4.7, -2.6] | -4.5% [-5.9, -3.0] |
| grep-2call | sonnet-5.5 | tuned threshold | -4.6% [-5.8, -3.4] | -2.8% [-3.5, -2.0] | -3.2% [-4.0, -2.4] | -3.6% [-4.6, -2.6] | -4.3% [-5.9, -2.7] |
| grep-2call | opus-5.5 | break-even, blind | -4.6% [-5.8, -3.4] | -2.8% [-3.7, -2.0] | -3.3% [-4.3, -2.4] | -3.6% [-4.7, -2.6] | -4.5% [-5.9, -3.0] |
| grep-2call | opus-5.5 | tuned threshold | -4.6% [-5.8, -3.4] | -2.8% [-3.5, -2.0] | -3.2% [-4.0, -2.4] | -3.6% [-4.6, -2.6] | -4.3% [-5.9, -2.7] |
| grep-2call | fable-5.2 | break-even, blind | -4.5% [-5.8, -3.3] | -3.5% [-4.5, -2.5] | -3.8% [-4.9, -2.8] | -4.3% [-5.5, -3.1] | -4.8% [-6.2, -3.4] |
| grep-2call | fable-5.2 | tuned threshold | -4.5% [-5.7, -3.3] | -3.4% [-4.4, -2.5] | -3.8% [-4.9, -2.7] | -4.4% [-5.7, -3.2] | -4.8% [-6.3, -3.3] |
