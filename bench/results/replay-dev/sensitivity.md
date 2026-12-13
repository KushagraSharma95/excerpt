# ogbench sensitivity scenarios over all regimes

This report reads confirm_summary.json (SHA-256 fcc6332c22657a2c5be88763838bb39dfd199a5429a46ffa90bcf9cff2d1f832). That file holds a replay of the confirmatory stage, with the bars file of SHA-256 1b0709c04cd23fbcda13c7b0eec8b8e1a8af26d87a6218856a96342799009acb, on the dev split, the pilot's own evaluation split, which has been seen. It is not a confirmatory result. It also reads the reader rows that file was computed from, confirm_rows.jsonl (SHA-256 660c303b7783fff93e12f3cf32b3812baa09f24facda9b31fcfa7551c8f99521). The data is not read again, and no model read or answered anything. Costs are predictions from the cost model at list prices, not metered bills.

The confirmatory stage runs each sensitivity scenario only on the regimes with a = 150. Here each runs on every regime of the main scenario, with a = 150, 60 or 400, so on 324 settings (inner reader, profile and regime), with the passage reader the main scenario chose and with the scenario's own calibration: what counts as a hit and what a miss reads follow the scenario in the calibration, in the decisions of the policies and in the test outcomes. Each scenario changes one assumption of the main scenario and is a check of that assumption, not a second main result. This stage was added to ogbench after the preregistered confirmatory run had been made, so for that run this report is an analysis added afterwards. Nothing here has a bar, and nothing here judges a hypothesis.

Before running the scenarios over all regimes, the stage checked that the rows and this code reproduce what the run reported, after the same rounding. The calibration records, the main-scenario blocks with every value they hold, and each policy's max excess with its worst setting and interval, recomputed from the rows, with the intervals drawn by the function that draws those of the scenarios below, equal those of confirm_summary.json: 20,470 values compared. Each sensitivity scenario run on its own regimes, as the confirmatory stage runs it, gives that file's record of the scenario (its name, rule, follow-up, a values, calibration, regret and ledger count): 1,366 values compared.

In every scenario, as in the main results, a policy's excess in a setting is its mean cost over the cheapest mean cost among the price-blind policies (always whole, always inner, whole up to 1,200, whole up to 4,000, share rule 0.8), minus 1. The section of each scenario gives, for each policy, its max excess over the settings, the setting where it occurs (the first in order when several tie), a 95% bootstrap interval of its excess there from 2,000 resamples of the test documents, with the plan the blocks use and the scenario's outcomes and calibration, its mean excess over the settings, and how many settings have an excess above 5.00%, A1's bar, here only a reference line. The profiles sonnet-5.5 and opus-5.5 have the same price ratios and no price tier, so they give the same excess in every setting, and their settings count twice in each count of settings and in each mean excess.

## Max excess per policy in each scenario over all regimes

Each policy's max excess over all 324 settings, in the main scenario and in each sensitivity scenario. The table with these columns in confirm.md, the report of the confirmatory stage, covers the regimes with a = 150 only, so its figures, those of the main scenario included, can differ from these.

| Policy | Main | lenient hits | whole-file follow-up |
| --- | --- | --- | --- |
| always whole | 59.1% | 84.8% | 33.7% |
| always inner | 243.4% | 212.2% | 255.2% |
| whole up to 1,200 | 243.4% | 212.2% | 255.2% |
| whole up to 4,000 | 210.9% | 182.6% | 221.9% |
| share rule 0.8 | 198.9% | 173.1% | 208.7% |
| tuned threshold | 3.0% | 3.0% | 3.4% |
| break-even | 1.8% | 1.7% | 2.1% |
| break-even, binned q | 1.6% | 1.5% | 1.0% |
| break-even, blind | 1.7% | 2.0% | 3.2% |
| hindsight oracle | -0.6% | -0.8% | -0.6% |

## Sensitivity: lenient hits

A hit needs only one evidence unit of one annotator (any-unit recall), and a miss reads the file text not covered, as in the main scenario. A check of one assumption, not a second main result. Every regime of the main scenario was run, and the passage reader is the one the main scenario chose. 0 question costings took the ledger path.

| Inner reader | Reader | Calibration questions | Calibration miss rate |
| --- | --- | --- | --- |
| bm25-nodes@4 | bm25-nodes@4 | 2,101 | 30.3% |
| best passages | bm25-passages@4x3 | 2,101 | 36.7% |
| grep-2call | grep-2call | 2,101 | 32.5% |

Each policy's max excess over the 324 settings, where it occurs, the interval of its excess there, its mean excess and how many settings are above 5.00%, the reference line.

| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% |
| --- | --- | --- | --- | --- | --- |
| always whole | 84.8% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | [74.3, 95.6] | 38.6% | 248 |
| always inner | 212.2% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [195.1, 229.3] | 9.9% | 73 |
| whole up to 1,200 | 212.2% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [195.1, 229.3] | 9.9% | 73 |
| whole up to 4,000 | 182.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [167.6, 198.1] | 9.3% | 57 |
| share rule 0.8 | 173.1% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [159.8, 186.9] | 7.0% | 57 |
| tuned threshold | 3.0% | best passages, haiku-5.5, C = 150,000, T = 10, a = 60 | [-1.0, 7.9] | -0.4% | 0 |
| break-even | 1.7% | best passages, sonnet-5.5, C = 50,000, T = 1, a = 400 | [0.6, 3.0] | -0.3% | 0 |
| break-even, binned q | 1.5% | best passages, haiku-5.5, C = 150,000, T = 10, a = 400 | [-2.3, 5.7] | -0.5% | 0 |
| break-even, blind | 2.0% | best passages, haiku-5.5, C = 150,000, T = 10, a = 150 | [-1.4, 5.9] | -0.4% | 0 |
| hindsight oracle | -0.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | n/a | -14.4% | 0 |

Each policy's max excess over the settings with each value of a. The report of the confirmatory stage gives this scenario at a = 150 only.

| Policy | a = 150 | a = 60 | a = 400 |
| --- | --- | --- | --- |
| always whole | 82.4% | 84.8% | 75.8% |
| always inner | 190.5% | 182.7% | 212.2% |
| whole up to 1,200 | 190.5% | 182.7% | 212.2% |
| whole up to 4,000 | 163.6% | 156.8% | 182.6% |
| share rule 0.8 | 154.9% | 148.3% | 173.1% |
| tuned threshold | 2.2% | 3.0% | 2.1% |
| break-even | 1.7% | 1.6% | 1.7% |
| break-even, binned q | 1.0% | 0.9% | 1.5% |
| break-even, blind | 2.0% | 1.6% | 1.5% |
| hindsight oracle | -0.9% | -0.9% | -0.8% |

## Sensitivity: whole-file follow-up

A hit needs every unit of one annotator, as in the main scenario, but a miss reads the whole file again instead of the text not covered. A check of one assumption, not a second main result. Every regime of the main scenario was run, and the passage reader is the one the main scenario chose. 12 question costings took the ledger path.

| Inner reader | Reader | Calibration questions | Calibration miss rate |
| --- | --- | --- | --- |
| bm25-nodes@4 | bm25-nodes@4 | 2,101 | 39.1% |
| best passages | bm25-passages@4x3 | 2,101 | 51.8% |
| grep-2call | grep-2call | 2,101 | 46.6% |

Each policy's max excess over the 324 settings, where it occurs, the interval of its excess there, its mean excess and how many settings are above 5.00%, the reference line.

| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% |
| --- | --- | --- | --- | --- | --- |
| always whole | 33.7% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | [26.6, 41.6] | 10.1% | 169 |
| always inner | 255.2% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [236.7, 274.0] | 18.4% | 124 |
| whole up to 1,200 | 255.2% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [236.7, 274.0] | 18.4% | 124 |
| whole up to 4,000 | 221.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [205.5, 238.4] | 15.5% | 118 |
| share rule 0.8 | 208.7% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [193.5, 223.3] | 14.4% | 115 |
| tuned threshold | 3.4% | best passages, fable-5.2, C = 5,000, T = 10, a = 400 | [0.5, 6.7] | -0.1% | 0 |
| break-even | 2.1% | bm25-nodes@4, sonnet-5.5, C = 50,000, T = 1, a = 150 | [0.1, 4.5] | -0.1% | 0 |
| break-even, binned q | 1.0% | best passages, fable-5.2, C = 150,000, T = 10, a = 60 | [-1.7, 4.2] | -0.4% | 0 |
| break-even, blind | 3.2% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 1, a = 60 | [-0.9, 8.0] | 0.0% | 0 |
| hindsight oracle | -0.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | n/a | -23.0% | 0 |

Each policy's max excess over the settings with each value of a. The report of the confirmatory stage gives this scenario at a = 150 only.

| Policy | a = 150 | a = 60 | a = 400 |
| --- | --- | --- | --- |
| always whole | 32.3% | 33.7% | 28.5% |
| always inner | 231.4% | 222.8% | 255.2% |
| whole up to 1,200 | 231.4% | 222.8% | 255.2% |
| whole up to 4,000 | 201.0% | 193.5% | 221.9% |
| share rule 0.8 | 188.9% | 181.7% | 208.7% |
| tuned threshold | 3.0% | 2.3% | 3.4% |
| break-even | 2.1% | 2.0% | 2.0% |
| break-even, binned q | 1.0% | 1.0% | 0.8% |
| break-even, blind | 1.6% | 3.2% | 3.0% |
| hindsight oracle | -0.7% | -0.8% | -0.6% |
