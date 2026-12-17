# Picks of the secondary plan 9ea10986e55dec4666c4e174da933040292d49c874de3c90f38831bce9de7d8e

Model claude-fable-5-2 (profile fable-5.2), instructions neutral, 10000 bootstrap resamples over documents with the seed 20261215.

Every analysis in this file was chosen after the sessions ran and their results were known, and every number in it was computed afterwards; none of them has a bar or a verdict. The predictions M and C had been made before the sessions ran. The best constant guess is chosen on the same pairs it is judged on. A pick decides only how a session starts: in both arms the agent was free to read more. Every cost is the cost of a whole session, every call included. A percentage with a sign compares two totals of such costs, the first over the second, minus 1; a percentage without a sign is a share, a rate or a probability.

The cost formulas give all 240 values of M and C in the predictions file; at the context 0 the forecast's mean costs are those of the M predictions.

## Pairs

| planned pairs | complete pairs | documents | ties |
|---|---|---|---|
| 60 | 60 | 54 | 0 |

A tie is a pair whose two sessions cost the same. Cheaper always means strictly cheaper in measured cost.

## A constant guess against the predictions

The constant guess "this arm is the cheaper one" is wrong for both arms in a tie. The best guess is the one right in more pairs (whole on equal counts): nodes. A prediction calls for the arm it predicts cheaper, and for neither when it predicts the same cost.

| guess or prediction | calls nodes | calls whole | calls neither | right | share right | 95% interval | right minus best guess right, points | 95% interval, points | does not call the best guess's arm | prediction right there | best guess right there |
|---|---|---|---|---|---|---|---|---|---|---|---|
| guess whole | 0 | 60 | 0 | 20 | 33.33% | 21.05% to 45.76% | n/a | n/a | n/a | n/a | n/a |
| guess nodes | 60 | 0 | 0 | 40 | 66.67% | 54.24% to 78.95% | n/a | n/a | n/a | n/a | n/a |
| M | 32 | 28 | 0 | 40 | 66.67% | 54.10% to 78.33% | +0.00 | -18.03 to +17.46 | 28 | 14 | 14 |
| C | 60 | 0 | 0 | 40 | 66.67% | 54.24% to 78.95% | +0.00 | +0.00 to +0.00 | 0 | 0 | 0 |

## Picks

A pick names one arm for every question; its cost for a question is the measured cost of that arm's session. Hindsight takes the cheaper arm of each pair (whole on a tie); follows M (C) takes nodes where that prediction is strictly cheaper for nodes; the two size rules are those of the next section; whole up to t takes whole where the file has at most t tokens. The best threshold in hindsight, chosen on these pairs, is 0 tokens. Each ratio is the pick's total cost over the other total, minus 1.

| pick | whole starts | mean cost | picked arm cheaper | against always nodes | 95% interval | against always whole | 95% interval | over hindsight | 95% interval |
|---|---|---|---|---|---|---|---|---|---|
| always whole | 60 | 11838.95 | 20 | +43.28% | +27.24% to +62.63% | +0.00% | +0.00% to +0.00% | +52.59% | +37.42% to +70.47% |
| always nodes | 0 | 8262.75 | 40 | +0.00% | +0.00% to +0.00% | -30.21% | -38.51% to -21.41% | +6.50% | +3.87% to +9.21% |
| hindsight | 20 | 7758.46 | 60 | -6.10% | -8.44% to -3.72% | -34.47% | -41.34% to -27.23% | +0.00% | +0.00% to +0.00% |
| follows M | 28 | 9161.91 | 40 | +10.88% | +0.90% to +23.30% | -22.61% | -31.06% to -14.78% | +18.09% | +8.53% to +29.88% |
| follows C | 0 | 8262.75 | 40 | +0.00% | +0.00% to +0.00% | -30.21% | -38.51% to -21.41% | +6.50% | +3.87% to +9.21% |
| size rule | 0 | 8262.75 | 40 | +0.00% | +0.00% to +0.00% | -30.21% | -38.51% to -21.41% | +6.50% | +3.87% to +9.21% |
| size rule, told the shares | 0 | 8262.75 | 40 | +0.00% | +0.00% to +0.00% | -30.21% | -38.51% to -21.41% | +6.50% | +3.87% to +9.21% |
| whole up to 1,200 | 0 | 8262.75 | 40 | +0.00% | +0.00% to +0.00% | -30.21% | -38.51% to -21.41% | +6.50% | +3.87% to +9.21% |
| whole up to 4,000 | 10 | 8353.86 | 42 | +1.10% | -1.24% to +4.01% | -29.44% | -37.64% to -20.63% | +7.67% | +4.34% to +11.44% |
| best threshold in hindsight | 0 | 8262.75 | 40 | +0.00% | +0.00% to +0.00% | -30.21% | -38.51% to -21.41% | +6.50% | +3.87% to +9.21% |

## The size rule of the offline test, replayed with the session costs

The offline test's rule knows only the file size. Calibration c4a731f613836a8a82951d5b102eef003b735143335468eb252f6933eca64fe1: miss rate 39.12% and read size 2751.54 tokens overall; a group of fewer than 30 calibration questions uses these (fallback). With the predicted session costs of a first read of the group's read size, a rule starts from nodes exactly when (1 - p) nodes0 + p nodes1 < whole0, where p is the group's miss rate (size rule) or q r_miss + (1 - q) r_hit with q that miss rate and the parameters' two shares of reading again (told the shares).

| lo | hi | calibration questions | miss rate | read | fallback | questions | whole starts, size rule | whole starts, told the shares |
|---|---|---|---|---|---|---|---|---|
| 0 | 3916 | 207 | 28.99% | 1705.61 | no | 10 | 0 | 0 |
| 3916 | 4730 | 213 | 36.15% | 1910.85 | no | 8 | 0 | 0 |
| 4730 | 5497 | 207 | 33.82% | 2390.12 | no | 5 | 0 | 0 |
| 5497 | 6482 | 211 | 42.65% | 2311.57 | no | 7 | 0 | 0 |
| 6482 | 7355 | 212 | 39.62% | 2578.60 | no | 8 | 0 | 0 |
| 7355 | 8015 | 210 | 33.81% | 2657.93 | no | 5 | 0 | 0 |
| 8015 | 8752 | 206 | 45.63% | 2821.57 | no | 8 | 0 | 0 |
| 8752 | 9469 | 213 | 36.62% | 3144.77 | no | 2 | 0 | 0 |
| 9469 | 11309 | 210 | 45.71% | 3556.70 | no | 3 | 0 | 0 |
| 11309 | none | 212 | 48.11% | 4413.23 | no | 4 | 0 | 0 |

Size rule: the largest file it starts whole has none tokens, the smallest it starts from nodes 2947.
Size rule, told the shares: the largest file it starts whole has none tokens, the smallest it starts from nodes 2947.

## The miss probability at which both starts cost the same

For each question, with its own read size: q* = (whole0 - nodes0) / (nodes1 - nodes0), the probability of the follow-up read up to which starting from nodes stays cheaper in expectation. 0 questions have nodes1 <= nodes0 and no such value.

| measure | value |
|---|---|
| questions with a value | 60 |
| smallest | 61.05% |
| percentile 1 | 64.08% |
| percentile 5 | 74.47% |
| percentile 25 | 80.06% |
| percentile 50 | 85.95% |
| percentile 75 | 90.75% |
| percentile 95 | 92.30% |
| percentile 99 | 92.89% |
| largest | 92.98% |
| questions above 30.00% | 60 |
| questions above 40.00% | 60 |
| questions above 50.00% | 60 |
| questions above 60.00% | 60 |
| questions above 70.00% | 58 |
| questions above 80.00% | 45 |
| questions above 90.00% | 18 |
| calibration miss rate, overall | 39.12% |
| smallest miss rate a group uses | 28.99% |
| largest miss rate a group uses | 48.11% |

## How the nodes sessions ended

| nodes session | pairs | nodes cheaper | mean cost, nodes | mean cost, whole | nodes over whole | offline hits | offline misses |
|---|---|---|---|---|---|---|---|
| whole file by the end | 21 | 1 | 11914.28 | 10494.87 | +13.52% | 6 | 15 |
| not the whole file | 39 | 39 | 6296.54 | 12562.68 | -49.88% | 26 | 13 |

After an offline hit, 6 of 32 nodes sessions had the whole file by the end (18.75%, Wilson 95% 8.89% to 35.31%); after an offline miss, 15 of 28 nodes sessions had the whole file by the end (53.57%, Wilson 95% 35.81% to 70.47%). These two rates are the scenario measured of the forecast below.

## Totals

| prediction | whole: predicted over measured | nodes: predicted over measured | nodes over whole |
|---|---|---|---|
| M | +0.68% | +8.78% | -24.59% |
| C | +0.68% | -1.78% | -31.91% |
| measured | n/a | n/a | -30.21% |

## The cost formulas with more context

No sessions are involved here: these are the cost formulas of the predictions with prefix_read (the tokens every call reads from the cache) raised by the context. The scenario main charges the nodes start nodes0 after an offline hit and nodes1 after an offline miss; the scenario measured charges (1 - r) nodes0 + r nodes1 with r the rate above for the question's offline judgement. Both rules decide again at each context. Better is the arm with the lower mean cost (whole on a tie); the best start per question is the cheaper of the two starts.

| context | scenario | always whole | always nodes | nodes over whole | better | size rule | over better | told the shares | over better | best start per question | over better | whole starts, size rule | whole starts, told the shares |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | main | 11919.23 | 8988.07 | -24.59% | nodes | 8988.07 | +0.00% | 8988.07 | +0.00% | 8567.48 | -4.68% | 0 | 0 |
| 0 | measured | 11919.23 | 8249.79 | -30.79% | nodes | 8249.79 | +0.00% | 8249.79 | +0.00% | 8249.79 | +0.00% | 0 | 0 |
| 20000 | main | 12919.23 | 10221.41 | -20.88% | nodes | 10221.41 | +0.00% | 10221.41 | +0.00% | 9567.48 | -6.40% | 0 | 0 |
| 20000 | measured | 12919.23 | 9424.79 | -27.05% | nodes | 9424.79 | +0.00% | 9424.79 | +0.00% | 9424.79 | +0.00% | 0 | 0 |
| 50000 | main | 14419.23 | 12071.41 | -16.28% | nodes | 12071.41 | +0.00% | 12071.41 | +0.00% | 11067.48 | -8.32% | 0 | 0 |
| 50000 | measured | 14419.23 | 11187.29 | -22.41% | nodes | 11187.29 | +0.00% | 11187.29 | +0.00% | 11181.76 | -0.05% | 0 | 0 |
| 100000 | main | 16919.23 | 15154.74 | -10.43% | nodes | 15154.74 | +0.00% | 15154.74 | +0.00% | 13567.48 | -10.47% | 0 | 0 |
| 100000 | measured | 16919.23 | 14124.79 | -16.52% | nodes | 14124.79 | +0.00% | 14124.79 | +0.00% | 14023.54 | -0.72% | 0 | 0 |
| 150000 | main | 19419.23 | 18238.07 | -6.08% | nodes | 18207.47 | -0.17% | 18284.32 | +0.25% | 16067.48 | -11.90% | 2 | 1 |
| 150000 | measured | 19419.23 | 17062.29 | -12.14% | nodes | 17068.48 | +0.04% | 17085.44 | +0.14% | 16806.08 | -1.50% | 2 | 1 |

The sessions themselves, which ran at the context 0, cost 11838.95 per pair on average from the whole start and 8262.75 from the nodes start (measured, the table of picks).
