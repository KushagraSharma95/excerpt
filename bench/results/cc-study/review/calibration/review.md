# Review of the calibration plan e6d9ebc0dae29bc2bc082904d8fcf4491d1d3ab06b78d941fc029a3ecd2222a2

Model claude-haiku-5-5 (profile haiku-5.5), instructions neutral, data set qasper, split train, 10000 bootstrap resamples over documents with the seed 20261215.

Everything in this file was chosen after the sessions ran and their results were known. A review of the draft write-up first computed numbers of this kind on 25 December 2026; the command that writes this file was added on 26 December 2026. Nothing in it has a bar, and it carries no verdict. Whole is the arm that starts from the whole file, nodes the arm that starts from the top sections; in both the agent was free to read more. Every cost is that of a session with all its calls, in units: a unit is the price of one uncached input token, and a million units are 0.1 USD. A percentage with a sign compares two totals of such costs, the first over the second, minus 1; a percentage without a sign is a share.

Priced again from their calls, the 300 sessions of the complete pairs cost exactly what was measured.

## Pairs

| planned pairs | complete pairs | documents |
|---|---|---|
| 150 | 150 | 139 |

## Cost

| arm | mean cost | calls per session | seconds per session |
|---|---|---|---|
| whole | 15020.63 | 2.000 | 4.07 |
| nodes | 9508.76 | 2.300 | 4.35 |

Whole minus nodes, per question: +5511.88 units, +0.0551 US cents. Nodes minus whole, per session: +0.300 calls, +0.28 seconds.

| nodes against whole | value | 95% interval |
|---|---|---|
| nodes over whole | -36.70% | -42.24% to -30.88% |
| nodes over whole, every session started cold | -29.43% | -34.26% to -24.50% |
| share of the pairs in which nodes cost more | 21.33% | 15.13% to 27.81% |

Nodes cost more in 32 pairs, and both arms the same in 0. Where nodes cost more, the median of nodes cost over whole cost is 1.171.

A session that starts cold is priced as if its first call had written the tokens that it read from the cache. The first call of 298 of the 300 sessions read 3268 tokens from the cache, the most frequent number; writing them instead costs 3758.20 units more at the base prices.

## Answers

Scores are the F1 of the final answer, times 100. The size strata are those of the plan, 0 with the smallest files. The first read is the nodes session's own; 0 pairs have no judgement of it.

| pairs | number | whole | nodes | nodes - whole | 95% interval |
|---|---|---|---|---|---|
| all | 150 | 36.85 | 37.37 | +0.52 | -3.26 to +4.25 |
| size stratum 0 | 50 | 40.42 | 41.90 | +1.48 | -6.23 to +9.58 |
| size stratum 1 | 50 | 43.25 | 43.37 | +0.13 | -6.94 to +6.69 |
| size stratum 2 | 50 | 26.90 | 26.85 | -0.05 | -5.00 to +4.69 |
| first read held the evidence | 101 | 38.62 | 41.12 | +2.50 | -2.72 to +7.83 |
| first read missed it | 49 | 33.21 | 29.65 | -3.57 | -8.01 to +0.40 |
| missed, whole file by the end | 16 | 31.44 | 32.51 | +1.07 | -3.27 to +6.48 |
| missed, not the whole file | 33 | 34.08 | 28.26 | -5.81 | -11.98 to -0.67 |

## Second searches

11 nodes sessions called read_file two or more times; 3 of them had the whole file by the end and 8 had not. A further read_file searches the file again and can send a section a second time. The surplus of a nodes session is the sum of its tool results minus the first tool result of the other arm's session, in tokens as the tool server estimates them; that first result is the whole file under one line that names it. A session for which one of these numbers is missing is left out. One read_file and then one read_more send every section once, so their surplus is what their own header lines add beyond that one line.

| surplus of the nodes sessions with | sessions | left out | smallest | median | largest | total |
|---|---|---|---|---|---|---|
| a second search and the whole file by the end | 3 | 0 | 1601 | 1945.0 | 2034 | 5580 |
| one read_file, then one read_more | 22 | 0 | 190 | 293.5 | 711 | 8201 |

| the first line's total, at the price of a cache write | units | share of the cost of all nodes sessions |
|---|---|---|
| less the second line's median for each session | 5874.38 | 0.41% |
| all of it | 6975.00 | 0.49% |

## A longer context

No session ran with more context. Every recorded call is priced again with the added tokens read from the cache. A call whose prompt is over 100000 tokens pays 5 times every price (the price tier); the column without the tier leaves that out.

| tokens added | nodes over whole | 95% interval | without the tier | sessions with a call in the tier | sessions |
|---|---|---|---|---|---|
| 0 | -36.70% | -42.24% to -30.88% | -36.70% | 0 | 300 |
| 20000 | -25.82% | -31.24% to -20.26% | -25.82% | 0 | 300 |
| 50000 | -16.03% | -21.15% to -10.77% | -16.03% | 0 | 300 |
| 100000 | -7.17% | -11.91% to -2.25% | -7.17% | 300 | 300 |
| 150000 | -2.25% | -6.75% to +2.48% | -2.25% | 300 | 300 |

Without the tier, both arms cost the same with 183729 tokens added.

## The order of the plan

The pairs in the plan's order, cut into 10 parts, and the nodes sessions that had the whole file by the end.

| part | pairs | whole file by the end | share |
|---|---|---|---|
| 1 | 15 | 2 | 13.33% |
| 2 | 15 | 5 | 33.33% |
| 3 | 15 | 2 | 13.33% |
| 4 | 15 | 4 | 26.67% |
| 5 | 15 | 3 | 20.00% |
| 6 | 15 | 3 | 20.00% |
| 7 | 15 | 5 | 33.33% |
| 8 | 15 | 2 | 13.33% |
| 9 | 15 | 2 | 13.33% |
| 10 | 15 | 1 | 6.67% |

| more calls of nodes, per question | value |
|---|---|
| charged at the measured rates, one for each whole file by the end | +0.1933 |
| recorded | +0.3000 |
