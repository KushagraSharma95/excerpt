# ogbench session length on the pilot's evaluation splits

This is the session-length report of the confirmatory stage, computed for the pilot's evaluation split of each dataset, dev, with every parameter taken from the train split, and seed 0. These splits have been seen and the policies were designed on them, so this is exploratory, and nothing here has a bar. The count of settings above A1's bar takes the confirmatory run's A1 bar value, 5.00%, as a reference line and nothing else. No model read or answered anything. Costs are predictions from the cost model at list prices, not metered bills.

Before computing it, the stage recomputed the main-scenario blocks from retrieval.jsonl (SHA-256 be711921d1875e6525e9d967e78e2f0d21c94aba3dbf3c2187480067f040ce70) with the seed of predict_summary.json (SHA-256 f18c3404181a3767604c71bef0c17bde34b32489caa3b4d3f756fd7e2b3b620a). They equal the blocks that file holds, with every value they hold, and so do the test question and document counts of the calibration records, after the same rounding: 324 blocks of QASPER and 324 blocks of ConditionalQA compared.

## QASPER

### Session length unknown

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

#### Max excess by inner reader

Each policy's max excess over the settings of one inner reader under each assumption, beside the smallest max excess among the price-blind policies over the same settings, with that policy's name (the first in order when several are equal in the rounded summary): what the best fixed default risks with that reader.

| Inner reader | Policy | told | assumes 1 | assumes 10 | assumes 20 | assumes 50 | Best price-blind policy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | break-even, blind | 0.1% | 31.0% | 18.5% | 10.4% | 25.8% | whole up to 4,000 (22.5%) |
| bm25-nodes@4 | tuned threshold | 0.6% | 31.7% | 11.4% | 13.2% | 25.8% | whole up to 4,000 (22.5%) |
| best passages | break-even, blind | 1.0% | 25.8% | 20.7% | 13.0% | 43.7% | whole up to 4,000 (44.3%) |
| best passages | tuned threshold | 3.0% | 33.2% | 20.8% | 18.1% | 41.4% | whole up to 4,000 (44.3%) |
| grep-2call | break-even, blind | 1.7% | 10.3% | 4.2% | 2.9% | 16.2% | always whole (18.6%) |
| grep-2call | tuned threshold | 1.7% | 11.2% | 4.8% | 3.9% | 20.4% | always whole (18.6%) |

#### Mixed workload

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

## ConditionalQA

### Session length unknown

The calibrated policies in the main results are told the setting, the number of later calls T included, and a harness cannot know T when it reads a file. Here `break-even, blind` and `tuned threshold` decide as if T were 1, 10, 20 or 50 (20 is the mean of 1, 10 and 50, the values of the main scenario, rounded to a whole call), with the true context size C and tool-call size a, and every read is priced at the true setting. `told` is told the true T and repeats the main result: its costs computed here equal those of the main-scenario blocks in all 648 values compared. A policy's excess in a setting is its mean cost over the cheapest mean cost among the price-blind policies of the true setting, minus 1. Nothing here has a bar.

For each policy and assumption: its max excess over the 324 main-scenario settings (inner reader, profile and regime), the setting where it occurs (the first block in order when several tie), a 95% bootstrap interval of its excess there from 2,000 resamples of the test documents, with the plan the blocks use, its mean excess over the settings, and how many settings have an excess above 5.00%, A1's bar, here only a reference line.

| Policy | Assumption | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% |
| --- | --- | --- | --- | --- | --- | --- |
| break-even, blind | told | 3.4% | best passages, haiku-5.5, C = 50,000, T = 50, a = 60 | [0.0, 8.6] | 0.3% | 0 |
| break-even, blind | assumes 1 | 17.4% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 50, a = 400 | [5.6, 31.5] | 1.3% | 28 |
| break-even, blind | assumes 10 | 10.0% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 | [0.6, 26.0] | 0.9% | 16 |
| break-even, blind | assumes 20 | 10.9% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 60 | [0.0, 29.8] | 0.7% | 10 |
| break-even, blind | assumes 50 | 29.9% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 60 | [4.6, 56.1] | 1.2% | 20 |
| tuned threshold | told | 4.1% | best passages, sonnet-5.5, C = 50,000, T = 50, a = 60 | [0.0, 9.4] | 0.2% | 0 |
| tuned threshold | assumes 1 | 17.4% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 50, a = 400 | [5.6, 31.5] | 1.1% | 23 |
| tuned threshold | assumes 10 | 10.0% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 | [0.6, 26.0] | 0.6% | 8 |
| tuned threshold | assumes 20 | 22.3% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 150 | [0.0, 49.1] | 0.6% | 9 |
| tuned threshold | assumes 50 | 30.6% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | [1.8, 60.9] | 1.2% | 22 |

#### Max excess by inner reader

Each policy's max excess over the settings of one inner reader under each assumption, beside the smallest max excess among the price-blind policies over the same settings, with that policy's name (the first in order when several are equal in the rounded summary): what the best fixed default risks with that reader.

| Inner reader | Policy | told | assumes 1 | assumes 10 | assumes 20 | assumes 50 | Best price-blind policy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | break-even, blind | 3.2% | 17.4% | 10.0% | 10.9% | 29.9% | whole up to 4,000 (26.3%) |
| bm25-nodes@4 | tuned threshold | 0.9% | 17.4% | 10.0% | 22.3% | 30.6% | whole up to 4,000 (26.3%) |
| best passages | break-even, blind | 3.4% | 7.1% | 5.1% | 4.9% | 3.4% | always whole (8.2%) |
| best passages | tuned threshold | 4.1% | 7.1% | 4.9% | 4.9% | 4.1% | always whole (8.2%) |
| grep-2call | break-even, blind | 2.4% | 7.8% | 5.1% | 4.3% | 7.8% | always whole (7.8%) |
| grep-2call | tuned threshold | 1.8% | 7.8% | 5.1% | 4.5% | 7.8% | always whole (7.8%) |

#### Mixed workload

A mixed workload asks every test question once in each of the 27 regimes, with one inner reader and profile. A policy's workload cost is the sum over the regimes of its mean cost. The best single fixed policy is the price-blind policy with the lowest workload cost, the first in order on ties. This table gives each price-blind policy's workload cost over that of the best single one, minus 1, and the same for picking the cheapest price-blind policy in each regime, which needs to know the regime.

| Inner reader | Profile | Best single fixed policy | always whole | always inner | whole up to 1,200 | whole up to 4,000 | share rule 0.8 | Per-regime pick |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | haiku-5.5 | whole up to 4,000 | 4.1% | 11.0% | 9.2% | 0.0% | 7.8% | -5.6% |
| bm25-nodes@4 | sonnet-5.5 | share rule 0.8 | 13.4% | 2.1% | 0.8% | 1.9% | 0.0% | -3.6% |
| bm25-nodes@4 | opus-5.5 | share rule 0.8 | 13.4% | 2.1% | 0.8% | 1.9% | 0.0% | -3.6% |
| bm25-nodes@4 | fable-5.2 | share rule 0.8 | 18.1% | 1.8% | 0.7% | 4.4% | 0.0% | -1.3% |
| best passages | haiku-5.5 | always whole | 0.0% | 117.9% | 81.6% | 15.1% | 98.0% | -0.9% |
| best passages | sonnet-5.5 | always whole | 0.0% | 60.0% | 39.5% | 4.1% | 48.8% | -1.9% |
| best passages | opus-5.5 | always whole | 0.0% | 60.0% | 39.5% | 4.1% | 48.8% | -1.9% |
| best passages | fable-5.2 | always whole | 0.0% | 47.1% | 30.1% | 1.7% | 37.8% | -1.9% |
| grep-2call | haiku-5.5 | always whole | 0.0% | 282.5% | 210.0% | 49.0% | 280.0% | -0.4% |
| grep-2call | sonnet-5.5 | always whole | 0.0% | 145.4% | 106.6% | 21.7% | 144.0% | -0.8% |
| grep-2call | opus-5.5 | always whole | 0.0% | 145.4% | 106.6% | 21.7% | 144.0% | -0.8% |
| grep-2call | fable-5.2 | always whole | 0.0% | 115.1% | 83.8% | 15.7% | 114.0% | -0.8% |

Each policy's excess over the best single fixed policy under each assumption: its workload cost over that of the best single fixed policy, minus 1, with a 95% interval from 2,000 resamples of the test documents, in each of which the best single fixed policy is chosen again.

| Inner reader | Profile | Policy | told | assumes 1 | assumes 10 | assumes 20 | assumes 50 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | -5.9% [-8.4, 0.6] | -0.4% [-4.1, 12.4] | -1.2% [-4.7, 10.6] | -1.8% [-5.8, 9.2] | -1.2% [-4.2, 6.3] |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | -5.9% [-8.5, 0.8] | -0.5% [-4.2, 11.9] | -1.2% [-4.7, 10.6] | -2.3% [-3.7, 2.7] | -1.3% [-4.6, 6.4] |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | -3.2% [-5.4, 1.1] | 0.0% [-4.2, 7.3] | -1.0% [-4.5, 5.2] | -2.2% [-4.2, 1.7] | -2.0% [-3.7, 1.1] |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | -3.6% [-5.3, 0.1] | -0.2% [-4.2, 6.9] | -2.2% [-4.1, 2.1] | -2.7% [-4.6, 0.8] | -2.2% [-3.6, 1.0] |
| bm25-nodes@4 | opus-5.5 | break-even, blind | -3.2% [-5.4, 1.1] | 0.0% [-4.2, 7.3] | -1.0% [-4.5, 5.2] | -2.2% [-4.2, 1.7] | -2.0% [-3.7, 1.1] |
| bm25-nodes@4 | opus-5.5 | tuned threshold | -3.6% [-5.3, 0.1] | -0.2% [-4.2, 6.9] | -2.2% [-4.1, 2.1] | -2.7% [-4.6, 0.8] | -2.2% [-3.6, 1.0] |
| bm25-nodes@4 | fable-5.2 | break-even, blind | -1.2% [-3.2, 1.4] | 0.1% [-2.9, 4.4] | -0.5% [-3.2, 2.9] | -0.8% [-3.1, 1.9] | -0.6% [-1.7, 1.0] |
| bm25-nodes@4 | fable-5.2 | tuned threshold | -1.2% [-3.3, 1.2] | -0.6% [-3.2, 2.8] | -0.8% [-3.3, 2.5] | -1.0% [-3.3, 1.6] | -0.7% [-2.0, 1.0] |
| best passages | haiku-5.5 | break-even, blind | -0.5% [-1.0, -0.1] | -0.1% [-0.3, 0.0] | -0.4% [-0.7, 0.0] | -0.5% [-1.0, -0.1] | -0.6% [-1.2, 0.0] |
| best passages | haiku-5.5 | tuned threshold | -0.5% [-1.0, -0.1] | -0.3% [-0.5, 0.0] | -0.6% [-1.0, -0.1] | -0.6% [-1.0, -0.1] | -0.5% [-1.0, 0.0] |
| best passages | sonnet-5.5 | break-even, blind | -1.2% [-2.1, 0.3] | -0.6% [-1.1, 0.8] | -0.9% [-1.7, 0.6] | -0.9% [-1.7, 0.6] | -1.3% [-2.5, 0.4] |
| best passages | sonnet-5.5 | tuned threshold | -1.2% [-2.1, 0.2] | -0.8% [-1.2, 0.7] | -1.3% [-2.2, 0.2] | -1.3% [-2.2, 0.2] | -1.3% [-2.2, 0.2] |
| best passages | opus-5.5 | break-even, blind | -1.2% [-2.1, 0.3] | -0.6% [-1.1, 0.8] | -0.9% [-1.7, 0.6] | -0.9% [-1.7, 0.6] | -1.3% [-2.5, 0.4] |
| best passages | opus-5.5 | tuned threshold | -1.2% [-2.1, 0.2] | -0.8% [-1.2, 0.7] | -1.3% [-2.2, 0.2] | -1.3% [-2.2, 0.2] | -1.3% [-2.2, 0.2] |
| best passages | fable-5.2 | break-even, blind | -1.2% [-1.8, 1.8] | -0.9% [-1.5, 2.2] | -0.9% [-1.5, 2.2] | -0.9% [-1.5, 2.2] | -1.3% [-2.1, 1.4] |
| best passages | fable-5.2 | tuned threshold | -1.4% [-2.1, 1.4] | -0.7% [-1.1, 2.5] | -1.2% [-1.9, 1.7] | -1.2% [-1.9, 1.7] | -1.7% [-2.6, 0.9] |
| grep-2call | haiku-5.5 | break-even, blind | -0.4% [-0.6, -0.1] | 0.0% [0.0, 0.0] | -0.1% [-0.3, 0.0] | -0.3% [-0.5, -0.1] | -0.2% [-0.6, 0.2] |
| grep-2call | haiku-5.5 | tuned threshold | -0.4% [-0.6, -0.1] | 0.0% [0.0, 0.0] | -0.2% [-0.3, 0.0] | -0.3% [-0.5, -0.1] | -0.2% [-0.6, 0.2] |
| grep-2call | sonnet-5.5 | break-even, blind | -0.7% [-1.1, -0.1] | -0.1% [-0.3, 0.0] | -0.7% [-1.0, -0.2] | -0.7% [-1.0, -0.2] | -0.4% [-1.0, 0.3] |
| grep-2call | sonnet-5.5 | tuned threshold | -0.6% [-1.1, -0.1] | -0.4% [-0.7, -0.1] | -0.4% [-0.7, -0.1] | -0.7% [-1.0, -0.2] | -0.4% [-1.0, 0.3] |
| grep-2call | opus-5.5 | break-even, blind | -0.7% [-1.1, -0.1] | -0.1% [-0.3, 0.0] | -0.7% [-1.0, -0.2] | -0.7% [-1.0, -0.2] | -0.4% [-1.0, 0.3] |
| grep-2call | opus-5.5 | tuned threshold | -0.6% [-1.1, -0.1] | -0.4% [-0.7, -0.1] | -0.4% [-0.7, -0.1] | -0.7% [-1.0, -0.2] | -0.4% [-1.0, 0.3] |
| grep-2call | fable-5.2 | break-even, blind | -0.5% [-0.9, 0.0] | -0.5% [-0.8, -0.1] | -0.7% [-1.1, -0.2] | -0.7% [-1.1, -0.2] | -0.4% [-0.9, 0.3] |
| grep-2call | fable-5.2 | tuned threshold | -0.6% [-1.0, -0.1] | -0.4% [-0.7, -0.1] | -0.7% [-1.1, -0.2] | -0.7% [-1.1, -0.2] | -0.4% [-0.9, 0.3] |
