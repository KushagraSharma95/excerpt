# ogbench confirmatory run

This is a replay, not a confirmatory result: the test split, dev, is the pilot's own evaluation split, which has already been seen. It checks the confirmatory code path against the pilot's published results. No model read or answered anything. Costs are predictions from the cost model at list prices, not metered bills. Evidence recall says whether a reader delivered the text annotators marked as evidence; it is not answer accuracy.

## What was run

QASPER, calibration split train, test split dev, seed 0, bars file version 1. The readers ran on the train split first; the dev split's file was opened only after the calibration check below had passed.

| Split | Role | Questions | Included | Unanswerable | Tables or figures only | No evidence | Evidence not found |
| --- | --- | --- | --- | --- | --- | --- | --- |
| train | calibration | 2,593 | 2,101 | 271 | 139 | 82 | 0 |
| dev | test | 1,005 | 892 | 60 | 35 | 18 | 0 |

The dev split has 281 documents and 1,005 questions, of which 892 are kept, as the bars file expects.

## Frozen inputs

Each input was checked against its SHA-256 before it was used.

| Input | SHA-256 |
| --- | --- |
| bars file | 1b0709c04cd23fbcda13c7b0eec8b8e1a8af26d87a6218856a96342799009acb |
| pilot predict_summary.json | f18c3404181a3767604c71bef0c17bde34b32489caa3b4d3f756fd7e2b3b620a |
| qasper-train-v0.3.json (calibration split) | 9458bfe76074a8fa8d1685af02bcc73537aa6d338ad20591dfaff1946bc88bf4 |
| qasper-dev-v0.3.json (test split) | 2ae7ee62a65b1c4225791c70de80c2aad4e8998cf1fd4f09a53103db4f21af93 |

The reader rows of both splits are in confirm_rows.jsonl, SHA-256 660c303b7783fff93e12f3cf32b3812baa09f24facda9b31fcfa7551c8f99521.

## Hypotheses

Each bar was fixed in the bars file before the run. The excess of a policy in a block is its mean predicted cost over the cheapest mean cost among the price-blind policies (always whole, always inner, whole up to 1,200, whole up to 4,000, share rule 0.8) in that block, minus 1. Its max excess is the largest over all 324 main-scenario blocks (inner reader, profile and regime). A3 takes the 95% document bootstrap interval of the reader's recall on the test split, over all questions, under the main rule. Every comparison uses unrounded values; the table rounds them.

| Hypothesis | Bar | Observed | Result |
| --- | --- | --- | --- |
| A1 | max excess of break-even, blind at most 5.00% | 1.68% | PASS |
| A2 | max excess of each of always whole; always inner; whole up to 1,200; whole up to 4,000; share rule 0.8 at least 25.00% | always whole 59.12%; always inner 243.38%; whole up to 1,200 243.38%; whole up to 4,000 210.95%; share rule 0.8 198.88%; none falls short | PASS |
| A3 | upper end of the 95% interval of the recall of bm25-nodes@4 below 80.00% | 69.08% (recall 65.70%, interval [62.14, 69.08], 892 questions) | PASS |
| A4 | max excess of break-even, blind minus that of tuned threshold at most 1.00 points | 1.68% minus 3.03% is -1.35 points | PASS |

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
| always whole | 59.1% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | [52.0, 66.7] |
| always inner | 243.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [225.5, 261.4] |
| whole up to 1,200 | 243.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [225.5, 261.4] |
| whole up to 4,000 | 210.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [195.3, 227.0] |
| share rule 0.8 | 198.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [184.5, 212.9] |
| tuned threshold | 3.0% | best passages, haiku-5.5, C = 50,000, T = 10, a = 400 | [0.1, 6.2] |
| break-even | 1.8% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 1, a = 60 | [0.7, 3.5] |
| break-even, binned q | 1.6% | best passages, fable-5.2, C = 150,000, T = 1, a = 400 | [-1.9, 5.5] |
| break-even, blind | 1.7% | grep-2call, sonnet-5.5, C = 5,000, T = 50, a = 60 | [0.9, 2.6] |
| hindsight oracle | -0.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | n/a |

## Evidence recall on the test split

Recall is the share of test questions for which a reader delivered every evidence unit of at least one annotator, with a 95% bootstrap interval that resamples documents.

| Reader | Questions | Recall [95% CI] |
| --- | --- | --- |
| whole | 892 | 100.0% [100.0, 100.0] |
| bm25-nodes@1 | 892 | 23.8% [20.9, 26.8] |
| bm25-nodes@2 | 892 | 40.5% [36.9, 44.0] |
| bm25-nodes@4 | 892 | 65.7% [62.1, 69.1] |
| bm25-nodes@8 | 892 | 88.5% [86.2, 90.6] |
| bm25-passages@4x1 | 892 | 34.0% [30.8, 37.4] |
| bm25-passages@4x2 | 892 | 48.1% [44.5, 51.7] |
| bm25-passages@4x3 | 892 | 53.8% [50.2, 57.4] |
| share-rule@0.8 | 892 | 67.0% [63.4, 70.5] |
| grep-1call | 892 | 60.1% [57.2, 63.2] |
| grep-2call | 892 | 60.1% [57.2, 63.2] |
| oracle-evidence | 892 | 100.0% [100.0, 100.0] |

### By file size

Recall [95% CI] by the size of the question's file in estimated tokens.

| Reader | 1,200 to 4,000 (n=115) | above 4,000 (n=777) |
| --- | --- | --- |
| whole | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] |
| bm25-nodes@1 | 28.7% [21.2, 35.8] | 23.0% [19.9, 26.2] |
| bm25-nodes@2 | 47.8% [39.4, 56.7] | 39.4% [35.6, 43.3] |
| bm25-nodes@4 | 75.7% [67.3, 83.8] | 64.2% [60.6, 67.9] |
| bm25-nodes@8 | 96.5% [92.9, 99.2] | 87.3% [84.7, 89.5] |
| bm25-passages@4x1 | 41.7% [33.3, 50.5] | 32.8% [29.0, 36.4] |
| bm25-passages@4x2 | 54.8% [45.6, 64.4] | 47.1% [42.9, 50.9] |
| bm25-passages@4x3 | 61.7% [52.8, 71.1] | 52.6% [48.4, 56.5] |
| share-rule@0.8 | 80.0% [70.8, 88.4] | 65.1% [61.2, 68.9] |
| grep-1call | 63.5% [55.1, 71.4] | 59.6% [56.3, 62.9] |
| grep-2call | 63.5% [55.1, 71.4] | 59.6% [56.3, 62.9] |
| oracle-evidence | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] |

## Sensitivity: lenient hits

A hit needs only one evidence unit of one annotator (any-unit recall), and a miss reads the file text not covered, as in the main scenario. A check of one assumption, not a second main result. Only the regimes with a = 150 were run, and the passage reader is the one the main scenario chose. 0 question costings took the ledger path.

| Inner reader | Reader | Calibration questions | Calibration miss rate |
| --- | --- | --- | --- |
| bm25-nodes@4 | bm25-nodes@4 | 2,101 | 30.3% |
| best passages | bm25-passages@4x3 | 2,101 | 36.7% |
| grep-2call | grep-2call | 2,101 | 32.5% |

## Sensitivity: whole-file follow-up

A hit needs every unit of one annotator, as in the main scenario, but a miss reads the whole file again instead of the text not covered. A check of one assumption, not a second main result. Only the regimes with a = 150 were run, and the passage reader is the one the main scenario chose. 4 question costings took the ledger path.

| Inner reader | Reader | Calibration questions | Calibration miss rate |
| --- | --- | --- | --- |
| bm25-nodes@4 | bm25-nodes@4 | 2,101 | 39.1% |
| best passages | bm25-passages@4x3 | 2,101 | 51.8% |
| grep-2call | grep-2call | 2,101 | 46.6% |

## Max excess per policy in each scenario

Each policy's max excess over the blocks with a = 150, in the main scenario and in each sensitivity scenario.

| Policy | Main | lenient hits | whole-file follow-up |
| --- | --- | --- | --- |
| always whole | 57.1% | 82.4% | 32.3% |
| always inner | 219.6% | 190.5% | 231.4% |
| whole up to 1,200 | 219.6% | 190.5% | 231.4% |
| whole up to 4,000 | 190.1% | 163.6% | 201.0% |
| share rule 0.8 | 179.0% | 154.9% | 188.9% |
| tuned threshold | 2.6% | 2.2% | 3.0% |
| break-even | 1.7% | 1.7% | 2.1% |
| break-even, binned q | 1.3% | 1.0% | 1.0% |
| break-even, blind | 1.5% | 2.0% | 1.6% |
| hindsight oracle | -0.7% | -0.9% | -0.7% |

## Token-scale check

Every recorded size (file tokens, delivered tokens, covered tokens and each call's tokens) was multiplied by 1.15 and rounded half up, in both splits, and the main scenario was computed again, with its calibration, the passage choice included, recomputed from the scaled calibration rows. It shows how far the results lean on the token estimator. Nothing here has a bar.

| Policy | Max excess | Max excess, scaled | Worst setting, scaled |
| --- | --- | --- | --- |
| always whole | 59.1% | 59.4% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 |
| always inner | 243.4% | 209.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| whole up to 1,200 | 243.4% | 209.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| whole up to 4,000 | 210.9% | 195.0% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| share rule 0.8 | 198.9% | 170.7% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| tuned threshold | 3.0% | 2.7% | best passages, haiku-5.5, C = 50,000, T = 1, a = 60 |
| break-even | 1.8% | 1.9% | bm25-nodes@4, fable-5.2, C = 150,000, T = 1, a = 400 |
| break-even, binned q | 1.6% | 0.7% | best passages, fable-5.2, C = 150,000, T = 1, a = 400 |
| break-even, blind | 1.7% | 1.9% | grep-2call, fable-5.2, C = 5,000, T = 10, a = 60 |
| hindsight oracle | -0.6% | -0.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |

| Quantity | Main | Scaled | Bar |
| --- | --- | --- | --- |
| A1: max excess of break-even, blind | 1.68% | 1.87% | none |
| A2: max excess of always whole | 59.12% | 59.43% | none |
| A2: max excess of always inner | 243.38% | 209.64% | none |
| A2: max excess of whole up to 1,200 | 243.38% | 209.64% | none |
| A2: max excess of whole up to 4,000 | 210.95% | 195.03% | none |
| A2: max excess of share rule 0.8 | 198.88% | 170.73% | none |
| A4: max excess of break-even, blind minus that of tuned threshold | -1.35 points | -0.78 points | none |

## Session length unknown

The calibrated policies in the main results are told the setting, the number of later calls T included, and a harness cannot know T when it reads a file. Here `break-even, blind` and `tuned threshold` decide as if T were 1, 10, 20 or 50 (20 is the mean of 1, 10 and 50, the values of the main scenario, rounded to a whole call), with the true context size C and tool-call size a, and every read is priced at the true setting. `told` is told the true T and repeats the main result: its costs computed here equal those of the main-scenario blocks in all 648 values compared. A policy's excess in a setting is its mean cost over the cheapest mean cost among the price-blind policies of the true setting, minus 1. Nothing here has a bar.

For each policy and assumption: its max excess over the 324 main-scenario settings (inner reader, profile and regime), the setting where it occurs (the first block in order when several tie), a 95% bootstrap interval of its excess there from 2,000 resamples of the test documents, with the plan the blocks use, its mean excess over the settings, and how many settings have an excess above 5.00%, A1's bar, here only a reference line.

| Policy | Assumption | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% |
| --- | --- | --- | --- | --- | --- | --- |
| break-even, blind | told | 1.7% | grep-2call, sonnet-5.5, C = 5,000, T = 50, a = 60 | [0.9, 2.6] | -0.2% | 0 |
| break-even, blind | assumes 1 | 31.0% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 | [24.5, 38.0] | 1.8% | 34 |
| break-even, blind | assumes 10 | 20.7% | best passages, haiku-5.5, C = 150,000, T = 50, a = 60 | [14.7, 27.6] | 0.6% | 16 |
| break-even, blind | assumes 20 | 13.0% | best passages, haiku-5.5, C = 150,000, T = 50, a = 400 | [7.6, 18.6] | 0.4% | 13 |
| break-even, blind | assumes 50 | 43.7% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | [34.3, 53.6] | 1.2% | 19 |
| tuned threshold | told | 3.0% | best passages, haiku-5.5, C = 50,000, T = 10, a = 400 | [0.1, 6.2] | -0.3% | 0 |
| tuned threshold | assumes 1 | 33.2% | best passages, haiku-5.5, C = 50,000, T = 50, a = 400 | [26.6, 40.6] | 1.9% | 36 |
| tuned threshold | assumes 10 | 20.8% | best passages, haiku-5.5, C = 150,000, T = 50, a = 60 | [14.8, 27.7] | 0.6% | 19 |
| tuned threshold | assumes 20 | 18.1% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | [10.4, 26.0] | 0.5% | 17 |
| tuned threshold | assumes 50 | 41.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | [32.2, 51.0] | 1.1% | 20 |

### Max excess by inner reader

Each policy's max excess over the settings of one inner reader under each assumption, beside the smallest max excess among the price-blind policies over the same settings, with that policy's name (the first in order when several are equal in the rounded summary): what the best fixed default risks with that reader.

| Inner reader | Policy | told | assumes 1 | assumes 10 | assumes 20 | assumes 50 | Best price-blind policy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | break-even, blind | 0.1% | 31.0% | 18.5% | 10.4% | 25.8% | whole up to 4,000 (22.5%) |
| bm25-nodes@4 | tuned threshold | 0.6% | 31.7% | 11.4% | 13.2% | 25.8% | whole up to 4,000 (22.5%) |
| best passages | break-even, blind | 1.0% | 25.8% | 20.7% | 13.0% | 43.7% | whole up to 4,000 (44.3%) |
| best passages | tuned threshold | 3.0% | 33.2% | 20.8% | 18.1% | 41.4% | whole up to 4,000 (44.3%) |
| grep-2call | break-even, blind | 1.7% | 10.3% | 4.2% | 2.9% | 16.2% | always whole (18.6%) |
| grep-2call | tuned threshold | 1.7% | 11.2% | 4.8% | 3.9% | 20.4% | always whole (18.6%) |

### Mixed workload

A mixed workload asks every test question once in each of the 27 regimes, with one inner reader and profile. A policy's workload cost is the sum over the regimes of its mean cost. The best single fixed policy is the price-blind policy with the lowest workload cost, the first in order on ties. This table gives each price-blind policy's workload cost over that of the best single one, minus 1, and the same for picking the cheapest price-blind policy in each regime, which needs to know the regime.

| Inner reader | Profile | Best single fixed policy | always whole | always inner | whole up to 1,200 | whole up to 4,000 | share rule 0.8 | Per-regime pick |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | haiku-5.5 | always inner | 22.2% | 0.0% | 0.0% | 0.1% | 0.1% | -2.9% |
| bm25-nodes@4 | sonnet-5.5 | always inner | 37.7% | 0.0% | 0.0% | 1.2% | 0.2% | -0.2% |
| bm25-nodes@4 | opus-5.5 | always inner | 37.7% | 0.0% | 0.0% | 1.2% | 0.2% | -0.2% |
| bm25-nodes@4 | fable-5.2 | always inner | 41.8% | 0.0% | 0.0% | 1.5% | 0.2% | 0.0% |
| best passages | haiku-5.5 | whole up to 4,000 | 10.3% | 1.2% | 1.2% | 0.0% | 1.2% | -6.3% |
| best passages | sonnet-5.5 | always inner | 26.0% | 0.0% | 0.0% | 0.3% | 0.0% | -1.1% |
| best passages | opus-5.5 | always inner | 26.0% | 0.0% | 0.0% | 0.3% | 0.0% | -1.1% |
| best passages | fable-5.2 | always inner | 30.6% | 0.0% | 0.0% | 0.7% | 0.0% | -0.2% |
| grep-2call | haiku-5.5 | always whole | 0.0% | 62.8% | 62.8% | 52.8% | 48.3% | -1.4% |
| grep-2call | sonnet-5.5 | always whole | 0.0% | 25.6% | 25.6% | 20.2% | 17.2% | -3.1% |
| grep-2call | opus-5.5 | always whole | 0.0% | 25.6% | 25.6% | 20.2% | 17.2% | -3.1% |
| grep-2call | fable-5.2 | always whole | 0.0% | 17.2% | 17.2% | 12.8% | 10.2% | -3.0% |

Each policy's excess over the best single fixed policy under each assumption: its workload cost over that of the best single fixed policy, minus 1, with a 95% interval from 2,000 resamples of the test documents, in each of which the best single fixed policy is chosen again.

| Inner reader | Profile | Policy | told | assumes 1 | assumes 10 | assumes 20 | assumes 50 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | -3.3% [-4.7, -1.4] | 9.7% [5.2, 14.9] | 4.5% [1.4, 8.3] | -0.7% [-2.1, 0.9] | -0.1% [-0.4, 0.9] |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | -3.7% [-4.8, -2.0] | 10.0% [5.6, 15.3] | 1.4% [-0.8, 4.2] | -0.4% [-1.7, 1.4] | -0.1% [-0.3, 0.9] |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | -0.3% [-0.8, 0.2] | 2.7% [1.4, 4.1] | 0.3% [-0.4, 1.0] | -0.1% [-0.5, 0.2] | 0.0% [-0.2, 0.1] |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | -0.3% [-0.9, 0.3] | 2.3% [1.0, 3.7] | 0.6% [-0.2, 1.4] | 0.0% [-0.5, 0.5] | 0.0% [-0.2, 0.1] |
| bm25-nodes@4 | opus-5.5 | break-even, blind | -0.3% [-0.8, 0.2] | 2.7% [1.4, 4.1] | 0.3% [-0.4, 1.0] | -0.1% [-0.5, 0.2] | 0.0% [-0.2, 0.1] |
| bm25-nodes@4 | opus-5.5 | tuned threshold | -0.3% [-0.9, 0.3] | 2.3% [1.0, 3.7] | 0.6% [-0.2, 1.4] | 0.0% [-0.5, 0.5] | 0.0% [-0.2, 0.1] |
| bm25-nodes@4 | fable-5.2 | break-even, blind | 0.0% [-0.2, 0.1] | 0.2% [-0.1, 0.5] | 0.0% [-0.2, 0.2] | 0.0% [-0.2, 0.2] | 0.0% [-0.1, 0.1] |
| bm25-nodes@4 | fable-5.2 | tuned threshold | 0.0% [-0.2, 0.3] | 0.7% [0.2, 1.2] | 0.1% [-0.1, 0.4] | 0.1% [-0.2, 0.3] | 0.0% [-0.1, 0.0] |
| best passages | haiku-5.5 | break-even, blind | -6.4% [-8.3, -4.4] | 3.3% [-1.3, 8.3] | 1.4% [-2.9, 5.9] | -0.4% [-3.1, 2.3] | 0.5% [-0.6, 1.7] |
| best passages | haiku-5.5 | tuned threshold | -6.5% [-8.3, -4.4] | 4.0% [-0.7, 9.3] | 1.6% [-2.7, 6.2] | -1.8% [-4.1, 0.6] | 0.0% [-0.5, 0.6] |
| best passages | sonnet-5.5 | break-even, blind | -1.2% [-2.0, -0.2] | 3.7% [1.4, 6.2] | 1.0% [-0.3, 2.5] | -0.4% [-1.2, 0.6] | -0.2% [-0.3, 0.3] |
| best passages | sonnet-5.5 | tuned threshold | -1.2% [-2.0, -0.2] | 4.1% [1.8, 6.7] | 0.9% [-0.3, 2.4] | 0.2% [-0.9, 1.5] | -0.3% [-0.5, 0.1] |
| best passages | opus-5.5 | break-even, blind | -1.2% [-2.0, -0.2] | 3.7% [1.4, 6.2] | 1.0% [-0.3, 2.5] | -0.4% [-1.2, 0.6] | -0.2% [-0.3, 0.3] |
| best passages | opus-5.5 | tuned threshold | -1.2% [-2.0, -0.2] | 4.1% [1.8, 6.7] | 0.9% [-0.3, 2.4] | 0.2% [-0.9, 1.5] | -0.3% [-0.5, 0.1] |
| best passages | fable-5.2 | break-even, blind | -0.2% [-0.6, 0.2] | 1.0% [0.2, 1.8] | 0.1% [-0.4, 0.6] | -0.1% [-0.4, 0.3] | -0.1% [-0.2, 0.1] |
| best passages | fable-5.2 | tuned threshold | -0.2% [-0.6, 0.3] | 1.1% [0.2, 2.1] | 0.2% [-0.3, 0.8] | 0.2% [-0.2, 0.7] | -0.1% [-0.3, 0.0] |
| grep-2call | haiku-5.5 | break-even, blind | -1.8% [-3.0, -0.8] | -0.8% [-1.2, -0.4] | -1.2% [-1.7, -0.7] | -0.8% [-1.9, 0.6] | -0.9% [-2.5, 0.6] |
| grep-2call | haiku-5.5 | tuned threshold | -1.6% [-2.4, -0.9] | -0.7% [-1.0, -0.4] | -1.1% [-1.4, -0.7] | -1.1% [-1.4, -0.8] | -1.0% [-2.0, 0.1] |
| grep-2call | sonnet-5.5 | break-even, blind | -3.4% [-5.1, -2.0] | -2.2% [-3.4, -1.2] | -2.7% [-4.1, -1.4] | -3.1% [-4.8, -1.6] | -2.9% [-4.8, -1.1] |
| grep-2call | sonnet-5.5 | tuned threshold | -3.8% [-5.4, -2.3] | -2.4% [-3.4, -1.5] | -2.9% [-4.1, -2.0] | -3.0% [-4.4, -1.9] | -3.0% [-5.0, -1.1] |
| grep-2call | opus-5.5 | break-even, blind | -3.4% [-5.1, -2.0] | -2.2% [-3.4, -1.2] | -2.7% [-4.1, -1.4] | -3.1% [-4.8, -1.6] | -2.9% [-4.8, -1.1] |
| grep-2call | opus-5.5 | tuned threshold | -3.8% [-5.4, -2.3] | -2.4% [-3.4, -1.5] | -2.9% [-4.1, -2.0] | -3.0% [-4.4, -1.9] | -3.0% [-5.0, -1.1] |
| grep-2call | fable-5.2 | break-even, blind | -3.7% [-5.5, -2.2] | -3.0% [-4.7, -1.7] | -3.2% [-5.0, -1.7] | -3.4% [-5.2, -1.9] | -3.7% [-5.6, -2.0] |
| grep-2call | fable-5.2 | tuned threshold | -3.8% [-5.5, -2.3] | -3.0% [-4.3, -1.9] | -3.1% [-4.5, -1.9] | -3.6% [-5.3, -2.1] | -3.8% [-5.8, -2.1] |

## Replay

The test split is the pilot's own evaluation split. All 324 main-scenario blocks, with every value they hold, and the test question and document counts of the calibration records equal the pilot's published values after the same rounding. This validates the confirmatory code path on data that has already been seen.
