# Review of the exploratory plan 4be809dc2b5fd86cc665b657ff0d3ccceb78206c141571b0f72b2bcaba8d59d5

Model claude-haiku-5-5 (profile haiku-5.5), instructions urged, data set qasper, split train, 10000 bootstrap resamples over documents with the seed 20261215.

Everything in this file was chosen after the sessions ran and their results were known. A review of the draft write-up first computed numbers of this kind on 25 December 2026; the command that writes this file was added on 26 December 2026. Nothing in it has a bar, and it carries no verdict. Whole is the arm that starts from the whole file, nodes the arm that starts from the top sections; in both the agent was free to read more. Every cost is that of a session with all its calls, in units: a unit is the price of one uncached input token, and a million units are 0.1 USD. A percentage with a sign compares two totals of such costs, the first over the second, minus 1; a percentage without a sign is a share.

Priced again from their calls, the 300 sessions of the complete pairs cost exactly what was measured.

## Pairs

| planned pairs | complete pairs | documents |
|---|---|---|
| 150 | 150 | 139 |

## Cost

| arm | mean cost | calls per session | seconds per session |
|---|---|---|---|
| whole | 15136.33 | 2.000 | 3.84 |
| nodes | 10503.54 | 2.320 | 4.17 |

Whole minus nodes, per question: +4632.79 units, +0.0463 US cents. Nodes minus whole, per session: +0.320 calls, +0.33 seconds.

| nodes against whole | value | 95% interval |
|---|---|---|
| nodes over whole | -30.61% | -35.97% to -25.13% |
| nodes over whole, every session started cold | -24.70% | -29.20% to -20.25% |
| share of the pairs in which nodes cost more | 28.00% | 21.05% to 35.06% |

Nodes cost more in 42 pairs, and both arms the same in 0. Where nodes cost more, the median of nodes cost over whole cost is 1.169.

A session that starts cold is priced as if its first call had written the tokens that it read from the cache. The first call of 291 of the 300 sessions read 3314 tokens from the cache, the most frequent number; writing them instead costs 3811.10 units more at the base prices.

## Answers

Scores are the F1 of the final answer, times 100. The size strata are those of the plan, 0 with the smallest files. The first read is the nodes session's own; 0 pairs have no judgement of it.

| pairs | number | whole | nodes | nodes - whole | 95% interval |
|---|---|---|---|---|---|
| all | 150 | 36.65 | 37.02 | +0.37 | -3.28 to +4.09 |
| size stratum 0 | 50 | 44.38 | 40.12 | -4.26 | -11.78 to +3.14 |
| size stratum 1 | 50 | 39.80 | 41.90 | +2.11 | -3.84 to +8.22 |
| size stratum 2 | 50 | 25.77 | 29.04 | +3.26 | -1.00 to +8.76 |
| first read held the evidence | 99 | 37.32 | 39.25 | +1.93 | -2.65 to +6.65 |
| first read missed it | 51 | 35.34 | 32.68 | -2.66 | -8.77 to +3.04 |
| missed, whole file by the end | 27 | 34.78 | 34.24 | -0.54 | -9.59 to +7.96 |
| missed, not the whole file | 24 | 35.96 | 30.93 | -5.03 | -13.24 to +1.79 |

## Second searches

0 nodes sessions called read_file two or more times; 0 of them had the whole file by the end and 0 had not. A further read_file searches the file again and can send a section a second time. The surplus of a nodes session is the sum of its tool results minus the first tool result of the other arm's session, in tokens as the tool server estimates them; that first result is the whole file under one line that names it. A session for which one of these numbers is missing is left out. One read_file and then one read_more send every section once, so their surplus is what their own header lines add beyond that one line.

| surplus of the nodes sessions with | sessions | left out | smallest | median | largest | total |
|---|---|---|---|---|---|---|
| a second search and the whole file by the end | 0 | 0 | n/a | n/a | n/a | 0 |
| one read_file, then one read_more | 34 | 0 | 190 | 332.0 | 1390 | 14456 |

| the first line's total, at the price of a cache write | units | share of the cost of all nodes sessions |
|---|---|---|
| less the second line's median for each session | n/a | n/a |
| all of it | n/a | n/a |

## A longer context

No session ran with more context. Every recorded call is priced again with the added tokens read from the cache. A call whose prompt is over 100000 tokens pays 5 times every price (the price tier); the column without the tier leaves that out.

| tokens added | nodes over whole | 95% interval | without the tier | sessions with a call in the tier | sessions |
|---|---|---|---|---|---|
| 0 | -30.61% | -35.97% to -25.13% | -30.61% | 0 | 300 |
| 20000 | -20.87% | -26.03% to -15.68% | -20.87% | 0 | 300 |
| 50000 | -12.07% | -16.99% to -7.17% | -12.07% | 0 | 300 |
| 100000 | -4.08% | -8.74% to +0.53% | -4.08% | 300 | 300 |
| 150000 | +0.37% | -4.12% to +4.82% | +0.37% | 300 | 300 |

Without the tier, both arms cost the same with 144775 tokens added.

## The order of the plan

The pairs in the plan's order, cut into 10 parts, and the nodes sessions that had the whole file by the end.

| part | pairs | whole file by the end | share |
|---|---|---|---|
| 1 | 15 | 3 | 20.00% |
| 2 | 15 | 4 | 26.67% |
| 3 | 15 | 2 | 13.33% |
| 4 | 15 | 5 | 33.33% |
| 5 | 15 | 7 | 46.67% |
| 6 | 15 | 5 | 33.33% |
| 7 | 15 | 5 | 33.33% |
| 8 | 15 | 3 | 20.00% |
| 9 | 15 | 3 | 20.00% |
| 10 | 15 | 4 | 26.67% |

| more calls of nodes, per question | value |
|---|---|
| charged by the cost formulas in the scenario main, one after each offline miss | +0.3267 |
| charged at the measured rates, one for each whole file by the end | +0.2733 |
| recorded | +0.3200 |
