# Review of the main plan e864bc54d47ff7e969e51744698c4ee8e2380fb3985088d1103a21c59fb485f6

Model claude-haiku-5-5 (profile haiku-5.5), instructions neutral, data set qasper, split test, 10000 bootstrap resamples over documents with the seed 20261215.

Everything in this file was chosen after the sessions ran and their results were known. A review of the draft write-up first computed numbers of this kind on 25 December 2026; the command that writes this file was added on 26 December 2026. Nothing in it has a bar, and it carries no verdict. Whole is the arm that starts from the whole file, nodes the arm that starts from the top sections; in both the agent was free to read more. Every cost is that of a session with all its calls, in units: a unit is the price of one uncached input token, and a million units are 0.1 USD. A percentage with a sign compares two totals of such costs, the first over the second, minus 1; a percentage without a sign is a share.

Priced again from their calls, the 1920 sessions of the complete pairs cost exactly what was measured.

## Pairs

| planned pairs | complete pairs | documents |
|---|---|---|
| 960 | 960 | 389 |

## Cost

| arm | mean cost | calls per session | seconds per session |
|---|---|---|---|
| whole | 13164.31 | 2.003 | 3.68 |
| nodes | 9819.39 | 2.434 | 4.12 |

Whole minus nodes, per question: +3344.92 units, +0.0334 US cents. Nodes minus whole, per session: +0.431 calls, +0.44 seconds.

| nodes against whole | value | 95% interval |
|---|---|---|
| nodes over whole | -25.41% | -27.76% to -23.02% |
| nodes over whole, every session started cold | -19.80% | -21.68% to -17.91% |
| share of the pairs in which nodes cost more | 30.42% | 27.39% to 33.50% |

Nodes cost more in 292 pairs, and both arms the same in 0. Where nodes cost more, the median of nodes cost over whole cost is 1.187.

A session that starts cold is priced as if its first call had written the tokens that it read from the cache. The first call of 1918 of the 1920 sessions read 3268 tokens from the cache, the most frequent number; writing them instead costs 3758.20 units more at the base prices.

## Answers

Scores are the F1 of the final answer, times 100. The size strata are those of the plan, 0 with the smallest files. The first read is the nodes session's own; 0 pairs have no judgement of it.

| pairs | number | whole | nodes | nodes - whole | 95% interval |
|---|---|---|---|---|---|
| all | 960 | 54.91 | 55.93 | +1.02 | -0.29 to +2.37 |
| size stratum 0 | 320 | 55.74 | 58.21 | +2.47 | -0.08 to +5.09 |
| size stratum 1 | 320 | 52.83 | 54.13 | +1.30 | -0.82 to +3.44 |
| size stratum 2 | 320 | 56.17 | 55.45 | -0.72 | -3.09 to +1.51 |
| first read held the evidence | 715 | 55.31 | 56.87 | +1.56 | -0.06 to +3.24 |
| first read missed it | 245 | 53.75 | 53.17 | -0.57 | -2.56 to +1.44 |
| missed, whole file by the end | 125 | 53.57 | 54.79 | +1.22 | -1.74 to +4.31 |
| missed, not the whole file | 120 | 53.93 | 51.48 | -2.45 | -5.21 to +0.13 |

## Second searches

83 nodes sessions called read_file two or more times; 29 of them had the whole file by the end and 54 had not. A further read_file searches the file again and can send a section a second time. The surplus of a nodes session is the sum of its tool results minus the first tool result of the other arm's session, in tokens as the tool server estimates them; that first result is the whole file under one line that names it. A session for which one of these numbers is missing is left out. One read_file and then one read_more send every section once, so their surplus is what their own header lines add beyond that one line.

| surplus of the nodes sessions with | sessions | left out | smallest | median | largest | total |
|---|---|---|---|---|---|---|
| a second search and the whole file by the end | 29 | 0 | 410 | 1867.0 | 6344 | 61613 |
| one read_file, then one read_more | 199 | 0 | 163 | 337.0 | 1377 | 76196 |

| the first line's total, at the price of a cache write | units | share of the cost of all nodes sessions |
|---|---|---|
| less the second line's median for each session | 64800.00 | 0.69% |
| all of it | 77016.25 | 0.82% |

## A longer context

No session ran with more context. Every recorded call is priced again with the added tokens read from the cache. A call whose prompt is over 100000 tokens pays 5 times every price (the price tier); the column without the tier leaves that out.

| tokens added | nodes over whole | 95% interval | without the tier | sessions with a call in the tier | sessions |
|---|---|---|---|---|---|
| 0 | -25.41% | -27.76% to -23.02% | -25.41% | 0 | 1920 |
| 20000 | -14.46% | -16.77% to -12.11% | -14.46% | 0 | 1920 |
| 50000 | -6.27% | -9.90% to -3.15% | -5.13% | 1 | 1920 |
| 100000 | +2.91% | +0.75% to +5.15% | +2.91% | 1920 | 1920 |
| 150000 | +7.23% | +5.09% to +9.43% | +7.23% | 1920 | 1920 |

Without the tier, both arms cost the same with 77563 tokens added.

## The order of the plan

The pairs in the plan's order, cut into 10 parts, and the nodes sessions that had the whole file by the end.

| part | pairs | whole file by the end | share |
|---|---|---|---|
| 1 | 96 | 38 | 39.58% |
| 2 | 96 | 28 | 29.17% |
| 3 | 96 | 31 | 32.29% |
| 4 | 96 | 30 | 31.25% |
| 5 | 96 | 25 | 26.04% |
| 6 | 96 | 26 | 27.08% |
| 7 | 96 | 26 | 27.08% |
| 8 | 96 | 22 | 22.92% |
| 9 | 96 | 27 | 28.12% |
| 10 | 96 | 23 | 23.96% |

The complete pairs among the first 60 questions of the plan, and the other complete pairs.

| pairs | number | whole file by the end | share | first read missed | offline misses |
|---|---|---|---|---|---|
| the first 60 questions | 60 | 28 | 46.67% | 14 | 28 |
| the others | 900 | 248 | 27.56% | 231 | 279 |

Over all pairs, 146 of 653 nodes sessions had the whole file by the end after an offline hit (22.36%) and 130 of 307 after an offline miss (42.35%). At these two shares 19.01 of the 60 among the first 60 questions would have had it.

| sample plan | kind | model | questions | the plan's first questions, in order |
|---|---|---|---|---|
| 8f64047a3ac1f03c033db0bbc6211e05ef16a88803371fd3e27b8a2f7ddf66aa | secondary | claude-sonnet-5-5 | 60 | yes |
| c645b464187ca2a4cb93c971501d02b7dd33c1d43580640468d7bd1a163831b5 | secondary | claude-opus-5-5 | 60 | yes |
| 9ea10986e55dec4666c4e174da933040292d49c874de3c90f38831bce9de7d8e | secondary | claude-fable-5-2 | 60 | yes |

| more calls of nodes, per question | value |
|---|---|
| charged by the cost formulas in the scenario main, one after each offline miss | +0.3198 |
| charged at the measured rates, one for each whole file by the end | +0.2875 |
| recorded | +0.4313 |
