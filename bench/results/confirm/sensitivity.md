# ogbench sensitivity scenarios over all regimes

This report reads confirm_summary.json (SHA-256 c4a731f613836a8a82951d5b102eef003b735143335468eb252f6933eca64fe1). That file holds the preregistered confirmatory run, with the bars file of SHA-256 648581601c3eb6b9a3f2333c338cd51c913bee18989a7b4a62f4973c371838ea, on its test split, test. It also reads the reader rows that file was computed from, confirm_rows.jsonl (SHA-256 09d322bff65cc059b2924505ef6930e447347ed7220debf16425b315b8eab14e). The data is not read again, and no model read or answered anything. Costs are predictions from the cost model at list prices, not metered bills.

The confirmatory stage runs each sensitivity scenario only on the regimes with a = 150. Here each runs on every regime of the main scenario, with a = 150, 60 or 400, so on 324 settings (inner reader, profile and regime), with the passage reader the main scenario chose and with the scenario's own calibration: what counts as a hit and what a miss reads follow the scenario in the calibration, in the decisions of the policies and in the test outcomes. Each scenario changes one assumption of the main scenario and is a check of that assumption, not a second main result. This stage was added to ogbench after the preregistered confirmatory run had been made, so for that run this report is an analysis added afterwards. Nothing here has a bar, and nothing here judges a hypothesis.

Before running the scenarios over all regimes, the stage checked that the rows and this code reproduce what the run reported, after the same rounding. The calibration records, the main-scenario blocks with every value they hold, and each policy's max excess with its worst setting and interval, recomputed from the rows, with the intervals drawn by the function that draws those of the scenarios below, equal those of confirm_summary.json: 20,470 values compared. Each sensitivity scenario run on its own regimes, as the confirmatory stage runs it, gives that file's record of the scenario (its name, rule, follow-up, a values, calibration, regret and ledger count): 1,366 values compared.

In every scenario, as in the main results, a policy's excess in a setting is its mean cost over the cheapest mean cost among the price-blind policies (always whole, always inner, whole up to 1,200, whole up to 4,000, share rule 0.8), minus 1. The section of each scenario gives, for each policy, its max excess over the settings, the setting where it occurs (the first in order when several tie), a 95% bootstrap interval of its excess there from 2,000 resamples of the test documents, with the plan the blocks use and the scenario's outcomes and calibration, its mean excess over the settings, and how many settings have an excess above 5.00%, A1's bar, here only a reference line. The profiles sonnet-5.5 and opus-5.5 have the same price ratios and no price tier, so they give the same excess in every setting, and their settings count twice in each count of settings and in each mean excess.

## Max excess per policy in each scenario over all regimes

Each policy's max excess over all 324 settings, in the main scenario and in each sensitivity scenario. The table with these columns in confirm.md, the report of the confirmatory stage, covers the regimes with a = 150 only, so its figures, those of the main scenario included, can differ from these.

| Policy | Main | lenient hits | whole-file follow-up |
| --- | --- | --- | --- |
| always whole | 62.6% | 98.5% | 38.0% |
| always inner | 233.9% | 200.4% | 244.4% |
| whole up to 1,200 | 233.9% | 200.4% | 244.4% |
| whole up to 4,000 | 201.9% | 170.7% | 211.8% |
| share rule 0.8 | 199.6% | 168.7% | 209.1% |
| tuned threshold | 6.0% | 6.8% | 8.4% |
| break-even | 4.1% | 4.2% | 5.5% |
| break-even, binned q | 5.1% | 3.5% | 6.9% |
| break-even, blind | 4.1% | 5.5% | 5.3% |
| hindsight oracle | -0.2% | -0.2% | -0.2% |

## Sensitivity: lenient hits

A hit needs only one evidence unit of one annotator (any-unit recall), and a miss reads the file text not covered, as in the main scenario. A check of one assumption, not a second main result. Every regime of the main scenario was run, and the passage reader is the one the main scenario chose. 11 question costings took the ledger path.

| Inner reader | Reader | Calibration questions | Calibration miss rate |
| --- | --- | --- | --- |
| bm25-nodes@4 | bm25-nodes@4 | 2,101 | 30.3% |
| best passages | bm25-passages@4x3 | 2,101 | 36.7% |
| grep-2call | grep-2call | 2,101 | 32.5% |

Each policy's max excess over the 324 settings, where it occurs, the interval of its excess there, its mean excess and how many settings are above 5.00%, the reference line.

| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% |
| --- | --- | --- | --- | --- | --- |
| always whole | 98.5% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | [90.1, 107.7] | 46.5% | 264 |
| always inner | 200.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [187.5, 213.2] | 8.4% | 54 |
| whole up to 1,200 | 200.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [187.5, 213.2] | 8.4% | 54 |
| whole up to 4,000 | 170.7% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [159.6, 181.9] | 8.2% | 51 |
| share rule 0.8 | 168.7% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [158.5, 178.8] | 6.2% | 45 |
| tuned threshold | 6.8% | best passages, haiku-5.5, C = 150,000, T = 10, a = 60 | [3.1, 10.7] | -0.2% | 5 |
| break-even | 4.2% | best passages, sonnet-5.5, C = 150,000, T = 1, a = 60 | [1.9, 7.1] | -0.2% | 0 |
| break-even, binned q | 3.5% | best passages, haiku-5.5, C = 150,000, T = 1, a = 60 | [-2.0, 9.4] | -0.3% | 0 |
| break-even, blind | 5.5% | best passages, sonnet-5.5, C = 150,000, T = 1, a = 400 | [1.3, 9.8] | -0.1% | 2 |
| hindsight oracle | -0.2% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | n/a | -14.1% | 0 |

Each policy's max excess over the settings with each value of a. The report of the confirmatory stage gives this scenario at a = 150 only.

| Policy | a = 150 | a = 60 | a = 400 |
| --- | --- | --- | --- |
| always whole | 96.0% | 98.5% | 89.3% |
| always inner | 179.3% | 171.7% | 200.4% |
| whole up to 1,200 | 179.3% | 171.7% | 200.4% |
| whole up to 4,000 | 152.4% | 145.8% | 170.7% |
| share rule 0.8 | 150.5% | 143.9% | 168.7% |
| tuned threshold | 6.0% | 6.8% | 5.3% |
| break-even | 3.5% | 4.2% | 4.0% |
| break-even, binned q | 3.5% | 3.5% | 3.4% |
| break-even, blind | 5.0% | 3.8% | 5.5% |
| hindsight oracle | -0.3% | -0.4% | -0.2% |

## Sensitivity: whole-file follow-up

A hit needs every unit of one annotator, as in the main scenario, but a miss reads the whole file again instead of the text not covered. A check of one assumption, not a second main result. Every regime of the main scenario was run, and the passage reader is the one the main scenario chose. 25 question costings took the ledger path.

| Inner reader | Reader | Calibration questions | Calibration miss rate |
| --- | --- | --- | --- |
| bm25-nodes@4 | bm25-nodes@4 | 2,101 | 39.1% |
| best passages | bm25-passages@4x3 | 2,101 | 51.8% |
| grep-2call | grep-2call | 2,101 | 46.6% |

Each policy's max excess over the 324 settings, where it occurs, the interval of its excess there, its mean excess and how many settings are above 5.00%, the reference line.

| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% |
| --- | --- | --- | --- | --- | --- |
| always whole | 38.0% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | [32.6, 43.8] | 13.8% | 190 |
| always inner | 244.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [230.9, 257.5] | 15.6% | 106 |
| whole up to 1,200 | 244.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [230.9, 257.5] | 15.6% | 106 |
| whole up to 4,000 | 211.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [199.9, 224.4] | 13.5% | 100 |
| share rule 0.8 | 209.1% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [197.6, 220.8] | 12.8% | 98 |
| tuned threshold | 8.4% | best passages, haiku-5.5, C = 50,000, T = 10, a = 400 | [3.7, 13.4] | 0.8% | 15 |
| break-even | 5.5% | best passages, haiku-5.5, C = 50,000, T = 50, a = 400 | [3.0, 8.7] | 1.1% | 2 |
| break-even, binned q | 6.9% | best passages, fable-5.2, C = 150,000, T = 1, a = 60 | [3.4, 10.6] | 0.8% | 12 |
| break-even, blind | 5.3% | best passages, sonnet-5.5, C = 150,000, T = 50, a = 150 | [2.6, 8.4] | 0.7% | 4 |
| hindsight oracle | -0.2% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | n/a | -22.9% | 0 |

Each policy's max excess over the settings with each value of a. The report of the confirmatory stage gives this scenario at a = 150 only.

| Policy | a = 150 | a = 60 | a = 400 |
| --- | --- | --- | --- |
| always whole | 36.6% | 38.0% | 32.8% |
| always inner | 221.1% | 212.7% | 244.4% |
| whole up to 1,200 | 221.1% | 212.7% | 244.4% |
| whole up to 4,000 | 191.4% | 184.1% | 211.8% |
| share rule 0.8 | 188.9% | 181.6% | 209.1% |
| tuned threshold | 6.6% | 5.7% | 8.4% |
| break-even | 5.3% | 4.4% | 5.5% |
| break-even, binned q | 6.0% | 6.9% | 6.2% |
| break-even, blind | 5.3% | 5.2% | 5.0% |
| hindsight oracle | -0.3% | -0.4% | -0.2% |
