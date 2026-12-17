# ogbench main results with the measured rates of reading again

This report reads confirm_summary.json (SHA-256 c4a731f613836a8a82951d5b102eef003b735143335468eb252f6933eca64fe1). That file holds the preregistered confirmatory run, with the bars file of SHA-256 648581601c3eb6b9a3f2333c338cd51c913bee18989a7b4a62f4973c371838ea, on its test split, test. It also reads the reader rows that file was computed from, confirm_rows.jsonl (SHA-256 09d322bff65cc059b2924505ef6930e447347ed7220debf16425b315b8eab14e). The data is not read again, and no model read or answered anything. Costs are predictions from the cost model at list prices, not metered bills.

It also reads the records of the session study, sessions run before this stage with the model claude-haiku-5-5; this stage runs no session. These files of the study's directory, each with its SHA-256:

| File | SHA-256 |
| --- | --- |
| plans/main.plan | 8b72cd7e22f0181c7df5ef00bc7ca819c51134a067e073f2582e01129c32ba4f |
| plans/calibration.plan | 3da51ae7b72a941bcac651e0bb35170d2f95645437e951f0e73a2361064277d5 |
| exports/main.jsonl | b3abd088ccff0d359aabe896f17b5a60e84170d9d20fd0514aed13adf9bc40c9 |
| exports/calibration.jsonl | 6dab6827a675cb428e93ab76202d6fe228800058a63b0d555ef447ff75a1ffe7 |
| predictions/main/manifest.json | ccf3babd301c96839aa7fda6fb0f10fe8bdf484ff897390468df00d596f752b4 |
| predictions/main/predictions.jsonl | ba75a8250c3ca4d51da788f47e66bcff558951a19d684749c024a306f0f07b12 |
| params/haiku.json | 93dfd1797ae745da7a7600667ae766a0ddb96b85da14a3bf67536a4c03355c77 |
| offline.jsonl | 3dfb74cb00add51d3fca6881384138609a09594613c76b7d910576cc70c3113c |
| analysis/main/analysis.json | 321dbee1f5abd9f68d2cbc3488031ac8f69f6c2c127355a18dc2383c5e5a40d5 |

The main plan's hash, as the predictions' manifest and the analysis name it, is e864bc54d47ff7e969e51744698c4ee8e2380fb3985088d1103a21c59fb485f6, and the calibration plan's hash, as the parameters file names it, is e6d9ebc0dae29bc2bc082904d8fcf4491d1d3ab06b78d941fc029a3ecd2222a2.

The cost model prices a passage read as the reader's calls, plus one follow-up call that reads the rest of the file after a miss and none after a hit. The sessions measure how far real behaviour is from that: how often the agent goes back and reads again after an offline hit and after an offline miss. This report recomputes the main results with those rates of reading again. A pair of rates (r_hit, r_miss) is the probability of the one follow-up call after an offline hit and after an offline miss; the main scenario is the pair (0, 1). With w the cost of the whole read, c0 that of the reader's calls and c1 that of the same calls and the follow-up call, a question charged at a pair pays (1 - r) c0 + r c1 for a passage read, with r the pair's rate for its offline judgement, and w for a whole read. The rules are told a decision pair: the price-blind policies do not change; each break-even rule takes q r_miss + (1 - q) r_hit as the probability of a follow-up call, q the miss rate it uses; the tuned threshold is the one with the lowest mean cost on the calibration questions charged at the decision pair; and the hindsight oracle pays the smaller of w and the passage cost at the charged pair. Told the pair (0, 1), every rule decides as in the main results. The three decision pairs and the four charged pairs of the table below make 12 combinations, each over the 324 settings (inner reader, profile and regime) of the main scenario.

Before computing them, the stage checked, in order, that the rows and this code reproduce the calibration records and the main-scenario blocks of confirm_summary.json, after the same rounding (20,371 values compared); that the stage's own decisions under the pair (0, 1) are those of the predict stage for every policy and question in every distinct setting (3,183,300 decisions compared), and its own blocks for the decision pair as frozen and the charged pair of the main scenario are that file's (5,184 values compared); and that the files of the study belong together (27 values compared). The study's files were read and checked by the functions of the cc commands; the parameters recomputed from the calibration sessions give the calibrated shares and group sizes of params/haiku.json; the counts of measure B3 recomputed from the main sessions are those of analysis/main/analysis.json, which names the hashes of the main plan and the main export read; the two plans and the parameters name the same model; the calibration plan is of the main plan's dataset; params/haiku.json names the hash of the calibration plan read and, where it records one, the SHA-256 of the offline.jsonl read, and the predictions' manifest names the SHA-256 of the offline.jsonl and the params/haiku.json read; and the main plan's dataset and split are qasper and test, those of the bars, on which the offline results are.

The frozen test plan says that measure B3 measures how far real behaviour is from the main scenario and that the write-up recomputes the offline results with the measured rates. The combination of the decision pair as frozen with the charged pair whole file by the end, live judgement is that recomputation: the two rates of B3, with the rules as they were frozen. The plan did not say how a rate grouped by the live judgement enters a model whose hits and misses are offline ones; here the rate of B3 after a live hit is charged after an offline hit, and its rate after a live miss after an offline miss. Every other pair and every other combination was chosen after the sessions had been seen. This stage was added to ogbench after the preregistered confirmatory run had been made, so for that run this report is an analysis added afterwards. Nothing here has a bar, and nothing here judges a hypothesis.

Three limits. The rates were measured with one reader, bm25-nodes@4 with its top 4 sections, one model and one question per session, and they are applied here to every inner reader, profile and regime: for the two other inner readers that is an assumption. The cost model still has only two shapes of passage session, the reader's calls alone or followed by one call that reads the rest of the file, so a further read that is not the rest of the file is either ignored or priced as the rest. The intervals resample the test documents and do not include the uncertainty of the rates; the corners give a rough view of it. The corners are the four pairs made of the ends of the charged pair's two 95% Wilson intervals, with the decisions kept. With the decisions kept, the mean cost of every policy but the hindsight oracle is linear in the two rates, so its excess in a setting, that cost over the smallest of the price-blind mean costs, is quasi-convex in them and largest at a corner of the box of the two intervals. For those policies the largest of the max excess over the four corners is therefore an upper bound of the max excess over the whole box; the smallest of the four is not a lower bound; and the box of two separate 95% intervals is not a joint 95% region.

As in the other reports of ogbench, a policy's excess in a setting is its mean cost over the cheapest mean cost among the price-blind policies (always whole, always inner, whole up to 1,200, whole up to 4,000, share rule 0.8), minus 1, so every percentage of this report is a share of the read's cost. The profiles sonnet-5.5 and opus-5.5 have the same price ratios and no price tier, so they give the same excess in every setting, and their settings count twice in each count of settings and in each mean excess.

## Rates of reading again

A counted pair is counted over the passage sessions of a plan, grouped by the judgement of the question: its rate after a hit is the share of the hit group's sessions with the event, its rate after a miss that of the miss group's, each with its 95% Wilson interval. The events: whole file by the end, the session had the whole file by its end (whole_by_end, or fallback in an older record); any further read, it read again after its first read (reads above 1, or more than one tool in an older record); a second tool call, it goes back for a second tool call, as the calibrated shares p_back_hit and p_back_miss of the parameters count it. The offline judgement is the hit of the question's bm25-nodes@4 row in the offline table, as the predictions record it for the main plan; the live judgement is the session's first_read.hit, over the sessions measure B3 counts, whose first read was not the whole file and was judged. The calibrated shares are the parameters file's, which the predictions used. Each cell gives the rate, the sessions with the event of those in the group, and the interval.

| Pair | Used as | Plan | Sessions | Event | Judgement | After a hit | After a miss |
| --- | --- | --- | --- | --- | --- | --- | --- |
| as frozen | decision | none | none | none | none | 0 (fixed) | 1 (fixed) |
| told the calibrated shares | decision | plans/calibration.plan | usable passage sessions with a read, as forecast.parameters takes them | a second tool call | offline, the hit of the question in offline.jsonl | 0.129 (13 of 101) [0.077, 0.208] | 0.490 (24 of 49) [0.356, 0.625] |
| told the whole-file rates of the calibration run | decision | plans/calibration.plan | passage sessions of the complete pairs | whole file by the end | offline, the hit of the question in offline.jsonl | 0.109 (11 of 101) [0.062, 0.185] | 0.367 (18 of 49) [0.247, 0.507] |
| main scenario | charged | none | none | none | none | 0 (fixed) | 1 (fixed) |
| whole file by the end, live judgement | charged | plans/main.plan | passage sessions of the complete pairs that measure B3 counts | whole file by the end | live, the session's first_read.hit | 0.211 (151 of 715) [0.183, 0.243] | 0.510 (125 of 245) [0.448, 0.572] |
| whole file by the end, offline judgement | charged | plans/main.plan | passage sessions of the complete pairs | whole file by the end | offline, the hit of the question's line in predictions.jsonl | 0.224 (146 of 653) [0.193, 0.257] | 0.423 (130 of 307) [0.369, 0.479] |
| any further read, offline judgement | charged | plans/main.plan | passage sessions of the complete pairs | any further read | offline, the hit of the question's line in predictions.jsonl | 0.262 (171 of 653) [0.230, 0.297] | 0.518 (159 of 307) [0.462, 0.573] |

## Overview: break-even, blind

For the policy of bar A1, break-even, blind, in each combination: its max excess over the 324 settings, the setting where it occurs (the first in order when several tie), a 95% bootstrap interval of its excess there from 2,000 resamples of the test documents, with the plan the blocks use, its mean excess over the settings, how many settings are above 5.00%, A1's bar, here only a reference line, and its max excess over the settings of each inner reader. The first row is the main result of the confirmatory run. The second row is the recomputation the plan announced.

| Decision pair | Charged pair | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% | Max excess, bm25-nodes@4 | Max excess, best passages | Max excess, grep-2call |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| as frozen | main scenario | 4.1% | best passages, haiku-5.5, C = 50,000, T = 1, a = 60 | [1.4, 7.0] | 0.1% | 0 | 1.5% | 4.1% | 2.0% |
| as frozen | whole file by the end, live judgement | 17.2% | best passages, sonnet-5.5, C = 150,000, T = 1, a = 150 | [14.6, 19.7] | 1.2% | 24 | 2.9% | 17.2% | 4.5% |
| as frozen | whole file by the end, offline judgement | 24.1% | best passages, sonnet-5.5, C = 150,000, T = 1, a = 150 | [21.3, 26.7] | 1.8% | 30 | 5.2% | 24.1% | 6.8% |
| as frozen | any further read, offline judgement | 11.1% | best passages, haiku-5.5, C = 50,000, T = 1, a = 400 | [8.9, 13.3] | 0.6% | 20 | 0.3% | 11.1% | 2.9% |
| told the calibrated shares | main scenario | 10.6% | best passages, haiku-5.5, C = 150,000, T = 1, a = 150 | [6.0, 15.7] | 0.0% | 3 | 3.4% | 10.6% | 1.3% |
| told the calibrated shares | whole file by the end, live judgement | 2.0% | grep-2call, haiku-5.5, C = 5,000, T = 10, a = 60 | [1.5, 2.5] | -0.5% | 0 | 0.4% | 0.4% | 2.0% |
| told the calibrated shares | whole file by the end, offline judgement | 2.1% | grep-2call, haiku-5.5, C = 5,000, T = 10, a = 60 | [1.6, 2.7] | -0.5% | 0 | 0.3% | 0.2% | 2.1% |
| told the calibrated shares | any further read, offline judgement | 2.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | [0.7, 3.7] | -0.3% | 0 | 2.2% | 0.6% | 2.0% |
| told the whole-file rates of the calibration run | main scenario | 21.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | [15.9, 27.3] | 0.5% | 9 | 8.7% | 21.4% | 2.2% |
| told the whole-file rates of the calibration run | whole file by the end, live judgement | 2.7% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | [0.6, 4.9] | -0.2% | 0 | 2.7% | 2.4% | 2.1% |
| told the whole-file rates of the calibration run | whole file by the end, offline judgement | 2.2% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 | [1.6, 2.8] | -0.3% | 0 | 1.0% | 0.9% | 2.2% |
| told the whole-file rates of the calibration run | any further read, offline judgement | 8.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | [6.4, 10.6] | 0.2% | 4 | 8.5% | 7.4% | 2.2% |

## Decision pair: as frozen. Charged pair: main scenario

The rules are told the decision pair as frozen, (0.000, 1.000), and the passage reads are charged at the pair main scenario, (0.000, 1.000). Each policy's max excess over the 324 settings, where it occurs, the interval of its excess there, its mean excess, how many settings are above 5.00%, the reference line, and no corners, since the charged pair is fixed.

| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% | Corners |
| --- | --- | --- | --- | --- | --- | --- |
| always whole | 62.6% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | [57.3, 68.0] | 25.8% | 231 | n/a |
| always inner | 233.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [220.8, 246.6] | 12.4% | 79 | n/a |
| whole up to 1,200 | 233.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [220.8, 246.6] | 12.4% | 79 | n/a |
| whole up to 4,000 | 201.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [190.5, 214.0] | 11.1% | 78 | n/a |
| share rule 0.8 | 199.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [188.6, 210.7] | 9.9% | 77 | n/a |
| tuned threshold | 6.0% | best passages, haiku-5.5, C = 50,000, T = 10, a = 400 | [3.4, 9.2] | 0.2% | 3 | n/a |
| break-even | 4.1% | best passages, fable-5.2, C = 150,000, T = 1, a = 60 | [2.2, 6.3] | 0.4% | 0 | n/a |
| break-even, binned q | 5.1% | best passages, sonnet-5.5, C = 150,000, T = 10, a = 150 | [1.7, 8.7] | 0.1% | 2 | n/a |
| break-even, blind | 4.1% | best passages, haiku-5.5, C = 50,000, T = 1, a = 60 | [1.4, 7.0] | 0.1% | 0 | n/a |
| hindsight oracle | -0.2% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | n/a | -15.5% | 0 | n/a |

Each policy's max excess over the settings with each value of a.

| Policy | a = 150 | a = 60 | a = 400 |
| --- | --- | --- | --- |
| always whole | 60.6% | 62.6% | 55.4% |
| always inner | 210.6% | 202.2% | 233.9% |
| whole up to 1,200 | 210.6% | 202.2% | 233.9% |
| whole up to 4,000 | 181.6% | 174.2% | 201.9% |
| share rule 0.8 | 179.4% | 172.1% | 199.6% |
| tuned threshold | 5.5% | 4.1% | 6.0% |
| break-even | 4.1% | 4.1% | 4.0% |
| break-even, binned q | 5.1% | 3.9% | 4.8% |
| break-even, blind | 3.9% | 4.1% | 3.9% |
| hindsight oracle | -0.3% | -0.4% | -0.2% |

## Decision pair: as frozen. Charged pair: whole file by the end, live judgement

The rules are told the decision pair as frozen, (0.000, 1.000), and the passage reads are charged at the pair whole file by the end, live judgement, (0.211, 0.510). Each policy's max excess over the 324 settings, where it occurs, the interval of its excess there, its mean excess, how many settings are above 5.00%, the reference line, and the smallest and the largest of its max excess at the four corners. The corners are the four pairs made of the ends of the charged pair's two 95% Wilson intervals, with the decisions kept. With the decisions kept, the mean cost of every policy but the hindsight oracle is linear in the two rates, so its excess in a setting, that cost over the smallest of the price-blind mean costs, is quasi-convex in them and largest at a corner of the box of the two intervals. For those policies the largest of the max excess over the four corners is therefore an upper bound of the max excess over the whole box; the smallest of the four is not a lower bound; and the box of two separate 95% intervals is not a joint 95% region.

| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% | Corners |
| --- | --- | --- | --- | --- | --- | --- |
| always whole | 84.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | [81.0, 86.8] | 35.9% | 248 | 72.7% to 96.3% |
| always inner | 221.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [209.4, 234.0] | 10.8% | 76 | 211.1% to 232.9% |
| whole up to 1,200 | 221.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [209.4, 234.0] | 10.8% | 76 | 211.1% to 232.9% |
| whole up to 4,000 | 189.5% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [179.3, 200.0] | 9.5% | 62 | 179.9% to 199.4% |
| share rule 0.8 | 184.7% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [175.5, 194.0] | 7.9% | 62 | 175.2% to 194.6% |
| tuned threshold | 24.8% | best passages, haiku-5.5, C = 50,000, T = 1, a = 400 | [22.0, 27.6] | 1.3% | 28 | 15.5% to 35.3% |
| break-even | 9.7% | best passages, haiku-5.5, C = 50,000, T = 1, a = 400 | [8.0, 11.5] | 0.5% | 27 | 4.5% to 16.8% |
| break-even, binned q | 16.1% | best passages, sonnet-5.5, C = 150,000, T = 1, a = 60 | [13.7, 18.4] | 0.9% | 24 | 9.1% to 24.5% |
| break-even, blind | 17.2% | best passages, sonnet-5.5, C = 150,000, T = 1, a = 150 | [14.6, 19.7] | 1.2% | 24 | 9.2% to 27.0% |
| hindsight oracle | 0.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | n/a | -2.1% | 0 | 0.0% to 0.0% |

Each policy's max excess over the settings with each value of a.

| Policy | a = 150 | a = 60 | a = 400 |
| --- | --- | --- | --- |
| always whole | 81.3% | 84.0% | 74.4% |
| always inner | 199.2% | 191.1% | 221.8% |
| whole up to 1,200 | 199.2% | 191.1% | 221.8% |
| whole up to 4,000 | 169.9% | 162.8% | 189.5% |
| share rule 0.8 | 165.4% | 158.4% | 184.7% |
| tuned threshold | 19.0% | 18.9% | 24.8% |
| break-even | 9.6% | 9.5% | 9.7% |
| break-even, binned q | 15.2% | 16.1% | 16.0% |
| break-even, blind | 17.2% | 16.3% | 16.3% |
| hindsight oracle | 0.0% | 0.0% | 0.0% |

## Decision pair: as frozen. Charged pair: whole file by the end, offline judgement

The rules are told the decision pair as frozen, (0.000, 1.000), and the passage reads are charged at the pair whole file by the end, offline judgement, (0.224, 0.423). Each policy's max excess over the 324 settings, where it occurs, the interval of its excess there, its mean excess, how many settings are above 5.00%, the reference line, and the smallest and the largest of its max excess at the four corners. The corners are the four pairs made of the ends of the charged pair's two 95% Wilson intervals, with the decisions kept. With the decisions kept, the mean cost of every policy but the hindsight oracle is linear in the two rates, so its excess in a setting, that cost over the smallest of the price-blind mean costs, is quasi-convex in them and largest at a corner of the box of the two intervals. For those policies the largest of the max excess over the four corners is therefore an upper bound of the max excess over the whole box; the smallest of the four is not a lower bound; and the box of two separate 95% intervals is not a joint 95% region.

| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% | Corners |
| --- | --- | --- | --- | --- | --- | --- |
| always whole | 93.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | [89.9, 95.9] | 40.6% | 249 | 81.0% to 105.7% |
| always inner | 215.5% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [203.3, 227.6] | 10.0% | 73 | 205.3% to 226.4% |
| whole up to 1,200 | 215.5% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [203.3, 227.6] | 10.0% | 73 | 205.3% to 226.4% |
| whole up to 4,000 | 183.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [173.5, 194.1] | 9.0% | 57 | 174.6% to 193.4% |
| share rule 0.8 | 178.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [169.5, 187.7] | 7.1% | 56 | 169.5% to 188.2% |
| tuned threshold | 32.3% | best passages, haiku-5.5, C = 50,000, T = 1, a = 400 | [29.4, 35.2] | 2.0% | 32 | 22.2% to 43.4% |
| break-even | 14.4% | best passages, sonnet-5.5, C = 150,000, T = 1, a = 150 | [12.4, 16.4] | 0.9% | 34 | 7.9% to 22.4% |
| break-even, binned q | 21.9% | best passages, sonnet-5.5, C = 150,000, T = 1, a = 60 | [19.5, 24.3] | 1.4% | 24 | 13.8% to 31.0% |
| break-even, blind | 24.1% | best passages, sonnet-5.5, C = 150,000, T = 1, a = 150 | [21.3, 26.7] | 1.8% | 30 | 14.8% to 34.5% |
| hindsight oracle | 0.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | n/a | -1.6% | 0 | 0.0% to 0.0% |

Each policy's max excess over the settings with each value of a.

| Policy | a = 150 | a = 60 | a = 400 |
| --- | --- | --- | --- |
| always whole | 90.3% | 93.0% | 83.3% |
| always inner | 193.3% | 185.3% | 215.5% |
| whole up to 1,200 | 193.3% | 185.3% | 215.5% |
| whole up to 4,000 | 164.4% | 157.5% | 183.6% |
| share rule 0.8 | 159.7% | 152.9% | 178.6% |
| tuned threshold | 26.3% | 25.6% | 32.3% |
| break-even | 14.4% | 13.9% | 13.6% |
| break-even, binned q | 21.4% | 21.9% | 21.2% |
| break-even, blind | 24.1% | 22.5% | 21.9% |
| hindsight oracle | 0.0% | 0.0% | 0.0% |

## Decision pair: as frozen. Charged pair: any further read, offline judgement

The rules are told the decision pair as frozen, (0.000, 1.000), and the passage reads are charged at the pair any further read, offline judgement, (0.262, 0.518). Each policy's max excess over the 324 settings, where it occurs, the interval of its excess there, its mean excess, how many settings are above 5.00%, the reference line, and the smallest and the largest of its max excess at the four corners. The corners are the four pairs made of the ends of the charged pair's two 95% Wilson intervals, with the decisions kept. With the decisions kept, the mean cost of every policy but the hindsight oracle is linear in the two rates, so its excess in a setting, that cost over the smallest of the price-blind mean costs, is quasi-convex in them and largest at a corner of the box of the two intervals. For those policies the largest of the max excess over the four corners is therefore an upper bound of the max excess over the whole box; the smallest of the four is not a lower bound; and the box of two separate 95% intervals is not a joint 95% region.

| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% | Corners |
| --- | --- | --- | --- | --- | --- | --- |
| always whole | 76.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | [73.5, 78.4] | 30.8% | 242 | 65.9% to 87.1% |
| always inner | 230.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [218.3, 243.5] | 11.9% | 76 | 220.2% to 242.0% |
| whole up to 1,200 | 230.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [218.3, 243.5] | 11.9% | 76 | 220.2% to 242.0% |
| whole up to 4,000 | 197.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [186.9, 208.2] | 10.2% | 70 | 187.9% to 207.3% |
| share rule 0.8 | 192.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [183.0, 201.9] | 8.9% | 64 | 182.9% to 202.2% |
| tuned threshold | 18.1% | best passages, haiku-5.5, C = 50,000, T = 1, a = 400 | [15.7, 20.6] | 0.7% | 21 | 9.9% to 27.3% |
| break-even | 5.7% | best passages, haiku-5.5, C = 50,000, T = 1, a = 400 | [4.2, 7.1] | -0.1% | 5 | 2.1% to 11.1% |
| break-even, binned q | 10.8% | best passages, haiku-5.5, C = 50,000, T = 1, a = 400 | [8.9, 12.7] | 0.2% | 19 | 5.5% to 17.9% |
| break-even, blind | 11.1% | best passages, haiku-5.5, C = 50,000, T = 1, a = 400 | [8.9, 13.3] | 0.6% | 20 | 4.8% to 19.5% |
| hindsight oracle | 0.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | n/a | -1.9% | 0 | 0.0% to 0.0% |

Each policy's max excess over the settings with each value of a.

| Policy | a = 150 | a = 60 | a = 400 |
| --- | --- | --- | --- |
| always whole | 73.4% | 76.0% | 66.4% |
| always inner | 207.7% | 199.3% | 230.9% |
| whole up to 1,200 | 207.7% | 199.3% | 230.9% |
| whole up to 4,000 | 177.3% | 170.1% | 197.4% |
| share rule 0.8 | 172.6% | 165.4% | 192.4% |
| tuned threshold | 12.5% | 12.7% | 18.1% |
| break-even | 4.8% | 5.1% | 5.7% |
| break-even, binned q | 10.2% | 10.5% | 10.8% |
| break-even, blind | 11.0% | 10.7% | 11.1% |
| hindsight oracle | 0.0% | 0.0% | 0.0% |

## Decision pair: told the calibrated shares. Charged pair: main scenario

The rules are told the decision pair told the calibrated shares, (0.129, 0.490), and the passage reads are charged at the pair main scenario, (0.000, 1.000). Each policy's max excess over the 324 settings, where it occurs, the interval of its excess there, its mean excess, how many settings are above 5.00%, the reference line, and no corners, since the charged pair is fixed.

| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% | Corners |
| --- | --- | --- | --- | --- | --- | --- |
| always whole | 62.6% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | [57.3, 68.0] | 25.8% | 231 | n/a |
| always inner | 233.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [220.8, 246.6] | 12.4% | 79 | n/a |
| whole up to 1,200 | 233.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [220.8, 246.6] | 12.4% | 79 | n/a |
| whole up to 4,000 | 201.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [190.5, 214.0] | 11.1% | 78 | n/a |
| share rule 0.8 | 199.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [188.6, 210.7] | 9.9% | 77 | n/a |
| tuned threshold | 12.7% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | [7.8, 18.0] | 0.0% | 3 | n/a |
| break-even | 10.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 150 | [5.8, 15.0] | 0.1% | 3 | n/a |
| break-even, binned q | 8.5% | best passages, haiku-5.5, C = 150,000, T = 1, a = 60 | [4.2, 13.0] | 0.0% | 3 | n/a |
| break-even, blind | 10.6% | best passages, haiku-5.5, C = 150,000, T = 1, a = 150 | [6.0, 15.7] | 0.0% | 3 | n/a |
| hindsight oracle | -0.2% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | n/a | -15.5% | 0 | n/a |

Each policy's max excess over the settings with each value of a.

| Policy | a = 150 | a = 60 | a = 400 |
| --- | --- | --- | --- |
| always whole | 60.6% | 62.6% | 55.4% |
| always inner | 210.6% | 202.2% | 233.9% |
| whole up to 1,200 | 210.6% | 202.2% | 233.9% |
| whole up to 4,000 | 181.6% | 174.2% | 201.9% |
| share rule 0.8 | 179.4% | 172.1% | 199.6% |
| tuned threshold | 9.6% | 8.5% | 12.7% |
| break-even | 10.3% | 9.9% | 10.3% |
| break-even, binned q | 7.2% | 8.5% | 8.3% |
| break-even, blind | 10.6% | 9.4% | 7.5% |
| hindsight oracle | -0.3% | -0.4% | -0.2% |

## Decision pair: told the calibrated shares. Charged pair: whole file by the end, live judgement

The rules are told the decision pair told the calibrated shares, (0.129, 0.490), and the passage reads are charged at the pair whole file by the end, live judgement, (0.211, 0.510). Each policy's max excess over the 324 settings, where it occurs, the interval of its excess there, its mean excess, how many settings are above 5.00%, the reference line, and the smallest and the largest of its max excess at the four corners. The corners are the four pairs made of the ends of the charged pair's two 95% Wilson intervals, with the decisions kept. With the decisions kept, the mean cost of every policy but the hindsight oracle is linear in the two rates, so its excess in a setting, that cost over the smallest of the price-blind mean costs, is quasi-convex in them and largest at a corner of the box of the two intervals. For those policies the largest of the max excess over the four corners is therefore an upper bound of the max excess over the whole box; the smallest of the four is not a lower bound; and the box of two separate 95% intervals is not a joint 95% region.

| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% | Corners |
| --- | --- | --- | --- | --- | --- | --- |
| always whole | 84.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | [81.0, 86.8] | 35.9% | 248 | 72.7% to 96.3% |
| always inner | 221.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [209.4, 234.0] | 10.8% | 76 | 211.1% to 232.9% |
| whole up to 1,200 | 221.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [209.4, 234.0] | 10.8% | 76 | 211.1% to 232.9% |
| whole up to 4,000 | 189.5% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [179.3, 200.0] | 9.5% | 62 | 179.9% to 199.4% |
| share rule 0.8 | 184.7% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [175.5, 194.0] | 7.9% | 62 | 175.2% to 194.6% |
| tuned threshold | 1.9% | grep-2call, sonnet-5.5, C = 5,000, T = 10, a = 60 | [1.4, 2.4] | -0.5% | 0 | 1.8% to 4.0% |
| break-even | 0.3% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [0.0, 0.5] | -0.9% | 0 | 0.1% to 2.5% |
| break-even, binned q | 0.2% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [0.1, 0.4] | -1.0% | 0 | 0.1% to 1.9% |
| break-even, blind | 2.0% | grep-2call, haiku-5.5, C = 5,000, T = 10, a = 60 | [1.5, 2.5] | -0.5% | 0 | 1.9% to 3.0% |
| hindsight oracle | 0.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | n/a | -2.1% | 0 | 0.0% to 0.0% |

Each policy's max excess over the settings with each value of a.

| Policy | a = 150 | a = 60 | a = 400 |
| --- | --- | --- | --- |
| always whole | 81.3% | 84.0% | 74.4% |
| always inner | 199.2% | 191.1% | 221.8% |
| whole up to 1,200 | 199.2% | 191.1% | 221.8% |
| whole up to 4,000 | 169.9% | 162.8% | 189.5% |
| share rule 0.8 | 165.4% | 158.4% | 184.7% |
| tuned threshold | 1.8% | 1.9% | 0.4% |
| break-even | 0.2% | 0.2% | 0.3% |
| break-even, binned q | 0.2% | 0.1% | 0.2% |
| break-even, blind | 1.8% | 2.0% | 0.4% |
| hindsight oracle | 0.0% | 0.0% | 0.0% |

## Decision pair: told the calibrated shares. Charged pair: whole file by the end, offline judgement

The rules are told the decision pair told the calibrated shares, (0.129, 0.490), and the passage reads are charged at the pair whole file by the end, offline judgement, (0.224, 0.423). Each policy's max excess over the 324 settings, where it occurs, the interval of its excess there, its mean excess, how many settings are above 5.00%, the reference line, and the smallest and the largest of its max excess at the four corners. The corners are the four pairs made of the ends of the charged pair's two 95% Wilson intervals, with the decisions kept. With the decisions kept, the mean cost of every policy but the hindsight oracle is linear in the two rates, so its excess in a setting, that cost over the smallest of the price-blind mean costs, is quasi-convex in them and largest at a corner of the box of the two intervals. For those policies the largest of the max excess over the four corners is therefore an upper bound of the max excess over the whole box; the smallest of the four is not a lower bound; and the box of two separate 95% intervals is not a joint 95% region.

| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% | Corners |
| --- | --- | --- | --- | --- | --- | --- |
| always whole | 93.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | [89.9, 95.9] | 40.6% | 249 | 81.0% to 105.7% |
| always inner | 215.5% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [203.3, 227.6] | 10.0% | 73 | 205.3% to 226.4% |
| whole up to 1,200 | 215.5% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [203.3, 227.6] | 10.0% | 73 | 205.3% to 226.4% |
| whole up to 4,000 | 183.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [173.5, 194.1] | 9.0% | 57 | 174.6% to 193.4% |
| share rule 0.8 | 178.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [169.5, 187.7] | 7.1% | 56 | 169.5% to 188.2% |
| tuned threshold | 1.9% | grep-2call, sonnet-5.5, C = 5,000, T = 10, a = 60 | [1.4, 2.5] | -0.5% | 0 | 1.8% to 2.0% |
| break-even | 0.2% | best passages, sonnet-5.5, C = 150,000, T = 10, a = 400 | [-0.1, 0.5] | -1.1% | 0 | 0.0% to 1.0% |
| break-even, binned q | 0.1% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [0.0, 0.1] | -1.1% | 0 | 0.0% to 0.5% |
| break-even, blind | 2.1% | grep-2call, haiku-5.5, C = 5,000, T = 10, a = 60 | [1.6, 2.7] | -0.5% | 0 | 2.0% to 2.2% |
| hindsight oracle | 0.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | n/a | -1.6% | 0 | 0.0% to 0.0% |

Each policy's max excess over the settings with each value of a.

| Policy | a = 150 | a = 60 | a = 400 |
| --- | --- | --- | --- |
| always whole | 90.3% | 93.0% | 83.3% |
| always inner | 193.3% | 185.3% | 215.5% |
| whole up to 1,200 | 193.3% | 185.3% | 215.5% |
| whole up to 4,000 | 164.4% | 157.5% | 183.6% |
| share rule 0.8 | 159.7% | 152.9% | 178.6% |
| tuned threshold | 1.9% | 1.9% | 0.8% |
| break-even | 0.0% | 0.0% | 0.2% |
| break-even, binned q | 0.0% | 0.0% | 0.1% |
| break-even, blind | 2.0% | 2.1% | 0.8% |
| hindsight oracle | 0.0% | 0.0% | 0.0% |

## Decision pair: told the calibrated shares. Charged pair: any further read, offline judgement

The rules are told the decision pair told the calibrated shares, (0.129, 0.490), and the passage reads are charged at the pair any further read, offline judgement, (0.262, 0.518). Each policy's max excess over the 324 settings, where it occurs, the interval of its excess there, its mean excess, how many settings are above 5.00%, the reference line, and the smallest and the largest of its max excess at the four corners. The corners are the four pairs made of the ends of the charged pair's two 95% Wilson intervals, with the decisions kept. With the decisions kept, the mean cost of every policy but the hindsight oracle is linear in the two rates, so its excess in a setting, that cost over the smallest of the price-blind mean costs, is quasi-convex in them and largest at a corner of the box of the two intervals. For those policies the largest of the max excess over the four corners is therefore an upper bound of the max excess over the whole box; the smallest of the four is not a lower bound; and the box of two separate 95% intervals is not a joint 95% region.

| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% | Corners |
| --- | --- | --- | --- | --- | --- | --- |
| always whole | 76.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | [73.5, 78.4] | 30.8% | 242 | 65.9% to 87.1% |
| always inner | 230.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [218.3, 243.5] | 11.9% | 76 | 220.2% to 242.0% |
| whole up to 1,200 | 230.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [218.3, 243.5] | 11.9% | 76 | 220.2% to 242.0% |
| whole up to 4,000 | 197.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [186.9, 208.2] | 10.2% | 70 | 187.9% to 207.3% |
| share rule 0.8 | 192.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [183.0, 201.9] | 8.9% | 64 | 182.9% to 202.2% |
| tuned threshold | 2.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | [1.0, 4.0] | -0.3% | 0 | 1.9% to 7.5% |
| break-even | 1.6% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | [0.2, 3.0] | -0.8% | 0 | 0.2% to 6.1% |
| break-even, binned q | 1.1% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | [-0.2, 2.4] | -0.8% | 0 | 0.1% to 5.2% |
| break-even, blind | 2.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | [0.7, 3.7] | -0.3% | 0 | 2.0% to 6.6% |
| hindsight oracle | 0.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | n/a | -1.9% | 0 | 0.0% to 0.0% |

Each policy's max excess over the settings with each value of a.

| Policy | a = 150 | a = 60 | a = 400 |
| --- | --- | --- | --- |
| always whole | 73.4% | 76.0% | 66.4% |
| always inner | 207.7% | 199.3% | 230.9% |
| whole up to 1,200 | 207.7% | 199.3% | 230.9% |
| whole up to 4,000 | 177.3% | 170.1% | 197.4% |
| share rule 0.8 | 172.6% | 165.4% | 192.4% |
| tuned threshold | 1.9% | 1.9% | 2.5% |
| break-even | 0.8% | 0.3% | 1.6% |
| break-even, binned q | 0.4% | 0.3% | 1.1% |
| break-even, blind | 2.0% | 2.0% | 2.2% |
| hindsight oracle | 0.0% | 0.0% | 0.0% |

## Decision pair: told the whole-file rates of the calibration run. Charged pair: main scenario

The rules are told the decision pair told the whole-file rates of the calibration run, (0.109, 0.367), and the passage reads are charged at the pair main scenario, (0.000, 1.000). Each policy's max excess over the 324 settings, where it occurs, the interval of its excess there, its mean excess, how many settings are above 5.00%, the reference line, and no corners, since the charged pair is fixed.

| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% | Corners |
| --- | --- | --- | --- | --- | --- | --- |
| always whole | 62.6% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | [57.3, 68.0] | 25.8% | 231 | n/a |
| always inner | 233.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [220.8, 246.6] | 12.4% | 79 | n/a |
| whole up to 1,200 | 233.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [220.8, 246.6] | 12.4% | 79 | n/a |
| whole up to 4,000 | 201.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [190.5, 214.0] | 11.1% | 78 | n/a |
| share rule 0.8 | 199.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [188.6, 210.7] | 9.9% | 77 | n/a |
| tuned threshold | 21.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | [15.9, 27.1] | 0.5% | 9 | n/a |
| break-even | 22.0% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | [16.7, 28.0] | 0.6% | 9 | n/a |
| break-even, binned q | 22.2% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | [16.6, 28.1] | 0.5% | 9 | n/a |
| break-even, blind | 21.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | [15.9, 27.3] | 0.5% | 9 | n/a |
| hindsight oracle | -0.2% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | n/a | -15.5% | 0 | n/a |

Each policy's max excess over the settings with each value of a.

| Policy | a = 150 | a = 60 | a = 400 |
| --- | --- | --- | --- |
| always whole | 60.6% | 62.6% | 55.4% |
| always inner | 210.6% | 202.2% | 233.9% |
| whole up to 1,200 | 210.6% | 202.2% | 233.9% |
| whole up to 4,000 | 181.6% | 174.2% | 201.9% |
| share rule 0.8 | 179.4% | 172.1% | 199.6% |
| tuned threshold | 19.6% | 17.8% | 21.3% |
| break-even | 20.0% | 19.1% | 22.0% |
| break-even, binned q | 20.2% | 19.1% | 22.2% |
| break-even, blind | 18.4% | 17.4% | 21.4% |
| hindsight oracle | -0.3% | -0.4% | -0.2% |

## Decision pair: told the whole-file rates of the calibration run. Charged pair: whole file by the end, live judgement

The rules are told the decision pair told the whole-file rates of the calibration run, (0.109, 0.367), and the passage reads are charged at the pair whole file by the end, live judgement, (0.211, 0.510). Each policy's max excess over the 324 settings, where it occurs, the interval of its excess there, its mean excess, how many settings are above 5.00%, the reference line, and the smallest and the largest of its max excess at the four corners. The corners are the four pairs made of the ends of the charged pair's two 95% Wilson intervals, with the decisions kept. With the decisions kept, the mean cost of every policy but the hindsight oracle is linear in the two rates, so its excess in a setting, that cost over the smallest of the price-blind mean costs, is quasi-convex in them and largest at a corner of the box of the two intervals. For those policies the largest of the max excess over the four corners is therefore an upper bound of the max excess over the whole box; the smallest of the four is not a lower bound; and the box of two separate 95% intervals is not a joint 95% region.

| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% | Corners |
| --- | --- | --- | --- | --- | --- | --- |
| always whole | 84.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | [81.0, 86.8] | 35.9% | 248 | 72.7% to 96.3% |
| always inner | 221.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [209.4, 234.0] | 10.8% | 76 | 211.1% to 232.9% |
| whole up to 1,200 | 221.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [209.4, 234.0] | 10.8% | 76 | 211.1% to 232.9% |
| whole up to 4,000 | 189.5% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [179.3, 200.0] | 9.5% | 62 | 179.9% to 199.4% |
| share rule 0.8 | 184.7% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [175.5, 194.0] | 7.9% | 62 | 175.2% to 194.6% |
| tuned threshold | 2.2% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | [0.2, 4.4] | -0.2% | 0 | 2.0% to 9.7% |
| break-even | 2.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | [0.3, 4.4] | -0.7% | 0 | 0.4% to 9.7% |
| break-even, binned q | 2.6% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | [0.5, 4.8] | -0.6% | 0 | 0.4% to 10.3% |
| break-even, blind | 2.7% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | [0.6, 4.9] | -0.2% | 0 | 2.1% to 9.9% |
| hindsight oracle | 0.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | n/a | -2.1% | 0 | 0.0% to 0.0% |

Each policy's max excess over the settings with each value of a.

| Policy | a = 150 | a = 60 | a = 400 |
| --- | --- | --- | --- |
| always whole | 81.3% | 84.0% | 74.4% |
| always inner | 199.2% | 191.1% | 221.8% |
| whole up to 1,200 | 199.2% | 191.1% | 221.8% |
| whole up to 4,000 | 169.9% | 162.8% | 189.5% |
| share rule 0.8 | 165.4% | 158.4% | 184.7% |
| tuned threshold | 1.9% | 2.0% | 2.2% |
| break-even | 0.5% | 0.6% | 2.3% |
| break-even, binned q | 0.8% | 0.9% | 2.6% |
| break-even, blind | 2.0% | 2.1% | 2.7% |
| hindsight oracle | 0.0% | 0.0% | 0.0% |

## Decision pair: told the whole-file rates of the calibration run. Charged pair: whole file by the end, offline judgement

The rules are told the decision pair told the whole-file rates of the calibration run, (0.109, 0.367), and the passage reads are charged at the pair whole file by the end, offline judgement, (0.224, 0.423). Each policy's max excess over the 324 settings, where it occurs, the interval of its excess there, its mean excess, how many settings are above 5.00%, the reference line, and the smallest and the largest of its max excess at the four corners. The corners are the four pairs made of the ends of the charged pair's two 95% Wilson intervals, with the decisions kept. With the decisions kept, the mean cost of every policy but the hindsight oracle is linear in the two rates, so its excess in a setting, that cost over the smallest of the price-blind mean costs, is quasi-convex in them and largest at a corner of the box of the two intervals. For those policies the largest of the max excess over the four corners is therefore an upper bound of the max excess over the whole box; the smallest of the four is not a lower bound; and the box of two separate 95% intervals is not a joint 95% region.

| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% | Corners |
| --- | --- | --- | --- | --- | --- | --- |
| always whole | 93.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | [89.9, 95.9] | 40.6% | 249 | 81.0% to 105.7% |
| always inner | 215.5% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [203.3, 227.6] | 10.0% | 73 | 205.3% to 226.4% |
| whole up to 1,200 | 215.5% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [203.3, 227.6] | 10.0% | 73 | 205.3% to 226.4% |
| whole up to 4,000 | 183.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [173.5, 194.1] | 9.0% | 57 | 174.6% to 193.4% |
| share rule 0.8 | 178.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [169.5, 187.7] | 7.1% | 56 | 169.5% to 188.2% |
| tuned threshold | 2.1% | grep-2call, sonnet-5.5, C = 5,000, T = 10, a = 60 | [1.5, 2.7] | -0.3% | 0 | 2.0% to 4.7% |
| break-even | 0.3% | best passages, sonnet-5.5, C = 150,000, T = 1, a = 60 | [0.0, 0.6] | -0.9% | 0 | 0.1% to 4.8% |
| break-even, binned q | 0.6% | best passages, haiku-5.5, C = 150,000, T = 10, a = 60 | [0.2, 1.0] | -0.9% | 0 | 0.2% to 5.2% |
| break-even, blind | 2.2% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 | [1.6, 2.8] | -0.3% | 0 | 2.1% to 5.8% |
| hindsight oracle | 0.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | n/a | -1.6% | 0 | 0.0% to 0.0% |

Each policy's max excess over the settings with each value of a.

| Policy | a = 150 | a = 60 | a = 400 |
| --- | --- | --- | --- |
| always whole | 90.3% | 93.0% | 83.3% |
| always inner | 193.3% | 185.3% | 215.5% |
| whole up to 1,200 | 193.3% | 185.3% | 215.5% |
| whole up to 4,000 | 164.4% | 157.5% | 183.6% |
| share rule 0.8 | 159.7% | 152.9% | 178.6% |
| tuned threshold | 2.0% | 2.1% | 1.1% |
| break-even | 0.2% | 0.3% | 0.3% |
| break-even, binned q | 0.5% | 0.6% | 0.4% |
| break-even, blind | 2.1% | 2.2% | 1.0% |
| hindsight oracle | 0.0% | 0.0% | 0.0% |

## Decision pair: told the whole-file rates of the calibration run. Charged pair: any further read, offline judgement

The rules are told the decision pair told the whole-file rates of the calibration run, (0.109, 0.367), and the passage reads are charged at the pair any further read, offline judgement, (0.262, 0.518). Each policy's max excess over the 324 settings, where it occurs, the interval of its excess there, its mean excess, how many settings are above 5.00%, the reference line, and the smallest and the largest of its max excess at the four corners. The corners are the four pairs made of the ends of the charged pair's two 95% Wilson intervals, with the decisions kept. With the decisions kept, the mean cost of every policy but the hindsight oracle is linear in the two rates, so its excess in a setting, that cost over the smallest of the price-blind mean costs, is quasi-convex in them and largest at a corner of the box of the two intervals. For those policies the largest of the max excess over the four corners is therefore an upper bound of the max excess over the whole box; the smallest of the four is not a lower bound; and the box of two separate 95% intervals is not a joint 95% region.

| Policy | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% | Corners |
| --- | --- | --- | --- | --- | --- | --- |
| always whole | 76.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | [73.5, 78.4] | 30.8% | 242 | 65.9% to 87.1% |
| always inner | 230.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [218.3, 243.5] | 11.9% | 76 | 220.2% to 242.0% |
| whole up to 1,200 | 230.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [218.3, 243.5] | 11.9% | 76 | 220.2% to 242.0% |
| whole up to 4,000 | 197.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [186.9, 208.2] | 10.2% | 70 | 187.9% to 207.3% |
| share rule 0.8 | 192.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [183.0, 201.9] | 8.9% | 64 | 182.9% to 202.2% |
| tuned threshold | 7.3% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | [5.3, 9.3] | 0.2% | 4 | 2.1% to 14.5% |
| break-even | 7.6% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | [5.6, 9.6] | -0.4% | 4 | 1.1% to 14.4% |
| break-even, binned q | 8.0% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | [6.0, 9.9] | -0.3% | 5 | 1.4% to 15.2% |
| break-even, blind | 8.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | [6.4, 10.6] | 0.2% | 4 | 2.2% to 15.4% |
| hindsight oracle | 0.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | n/a | -1.9% | 0 | 0.0% to 0.0% |

Each policy's max excess over the settings with each value of a.

| Policy | a = 150 | a = 60 | a = 400 |
| --- | --- | --- | --- |
| always whole | 73.4% | 76.0% | 66.4% |
| always inner | 207.7% | 199.3% | 230.9% |
| whole up to 1,200 | 207.7% | 199.3% | 230.9% |
| whole up to 4,000 | 177.3% | 170.1% | 197.4% |
| share rule 0.8 | 172.6% | 165.4% | 192.4% |
| tuned threshold | 5.8% | 4.7% | 7.3% |
| break-even | 5.8% | 4.8% | 7.6% |
| break-even, binned q | 6.3% | 5.2% | 8.0% |
| break-even, blind | 6.1% | 5.1% | 8.5% |
| hindsight oracle | 0.0% | 0.0% | 0.0% |
