# Picks of the secondary plan c645b464187ca2a4cb93c971501d02b7dd33c1d43580640468d7bd1a163831b5

Model claude-opus-5-5 (profile opus-5.5), instructions neutral, 10000 bootstrap resamples over documents with the seed 20261215.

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
| guess whole | 0 | 60 | 0 | 18 | 30.00% | 17.86% to 42.62% | n/a | n/a | n/a | n/a | n/a |
| guess nodes | 60 | 0 | 0 | 42 | 70.00% | 57.38% to 82.14% | n/a | n/a | n/a | n/a | n/a |
| M | 32 | 28 | 0 | 38 | 63.33% | 50.82% to 75.41% | -6.67 | -25.00 to +10.53 | 28 | 12 | 16 |
| C | 60 | 0 | 0 | 42 | 70.00% | 57.38% to 82.14% | +0.00 | +0.00 to +0.00 | 0 | 0 | 0 |

## Picks

A pick names one arm for every question; its cost for a question is the measured cost of that arm's session. Hindsight takes the cheaper arm of each pair (whole on a tie); follows M (C) takes nodes where that prediction is strictly cheaper for nodes; the two size rules are those of the next section; whole up to t takes whole where the file has at most t tokens. The best threshold in hindsight, chosen on these pairs, is 0 tokens. Each ratio is the pick's total cost over the other total, minus 1.

| pick | whole starts | mean cost | picked arm cheaper | against always nodes | 95% interval | against always whole | 95% interval | over hindsight | 95% interval |
|---|---|---|---|---|---|---|---|---|---|
| always whole | 60 | 12168.41 | 18 | +52.88% | +33.56% to +76.47% | +0.00% | +0.00% to +0.00% | +63.39% | +45.61% to +84.62% |
| always nodes | 0 | 7959.44 | 42 | +0.00% | +0.00% to +0.00% | -34.59% | -43.33% to -25.13% | +6.88% | +3.74% to +10.06% |
| hindsight | 18 | 7447.39 | 60 | -6.43% | -9.14% to -3.60% | -38.80% | -45.84% to -31.32% | +0.00% | +0.00% to +0.00% |
| follows M | 28 | 9466.23 | 38 | +18.93% | +5.50% to +36.33% | -22.21% | -30.86% to -13.93% | +27.11% | +13.94% to +43.68% |
| follows C | 0 | 7959.44 | 42 | +0.00% | +0.00% to +0.00% | -34.59% | -43.33% to -25.13% | +6.88% | +3.74% to +10.06% |
| size rule | 0 | 7959.44 | 42 | +0.00% | +0.00% to +0.00% | -34.59% | -43.33% to -25.13% | +6.88% | +3.74% to +10.06% |
| size rule, told the shares | 0 | 7959.44 | 42 | +0.00% | +0.00% to +0.00% | -34.59% | -43.33% to -25.13% | +6.88% | +3.74% to +10.06% |
| whole up to 1,200 | 0 | 7959.44 | 42 | +0.00% | +0.00% to +0.00% | -34.59% | -43.33% to -25.13% | +6.88% | +3.74% to +10.06% |
| whole up to 4,000 | 10 | 8112.22 | 42 | +1.92% | -0.70% to +5.16% | -33.33% | -42.09% to -23.86% | +8.93% | +5.11% to +13.11% |
| best threshold in hindsight | 0 | 7959.44 | 42 | +0.00% | +0.00% to +0.00% | -34.59% | -43.33% to -25.13% | +6.88% | +3.74% to +10.06% |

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
| smallest | 65.15% |
| percentile 1 | 68.39% |
| percentile 5 | 78.03% |
| percentile 25 | 82.78% |
| percentile 50 | 87.50% |
| percentile 75 | 91.95% |
| percentile 95 | 93.53% |
| percentile 99 | 93.62% |
| largest | 93.71% |
| questions above 30.00% | 60 |
| questions above 40.00% | 60 |
| questions above 50.00% | 60 |
| questions above 60.00% | 60 |
| questions above 70.00% | 59 |
| questions above 80.00% | 52 |
| questions above 90.00% | 21 |
| calibration miss rate, overall | 39.12% |
| smallest miss rate a group uses | 28.99% |
| largest miss rate a group uses | 48.11% |

## How the nodes sessions ended

| nodes session | pairs | nodes cheaper | mean cost, nodes | mean cost, whole | nodes over whole | offline hits | offline misses |
|---|---|---|---|---|---|---|---|
| whole file by the end | 14 | 0 | 13188.19 | 11207.77 | +17.67% | 5 | 9 |
| not the whole file | 46 | 42 | 6368.08 | 12460.77 | -48.89% | 27 | 19 |

After an offline hit, 5 of 32 nodes sessions had the whole file by the end (15.62%, Wilson 95% 6.86% to 31.75%); after an offline miss, 9 of 28 nodes sessions had the whole file by the end (32.14%, Wilson 95% 17.93% to 50.66%). These two rates are the scenario measured of the forecast below.

## Totals

| prediction | whole: predicted over measured | nodes: predicted over measured | nodes over whole |
|---|---|---|---|
| M | +1.65% | +17.09% | -24.66% |
| C | +1.65% | -8.04% | -40.83% |
| measured | n/a | n/a | -34.59% |

## The cost formulas with more context

No sessions are involved here: these are the cost formulas of the predictions with prefix_read (the tokens every call reads from the cache) raised by the context. The scenario main charges the nodes start nodes0 after an offline hit and nodes1 after an offline miss; the scenario measured charges (1 - r) nodes0 + r nodes1 with r the rate above for the question's offline judgement. Both rules decide again at each context. Better is the arm with the lower mean cost (whole on a tie); the best start per question is the cheaper of the two starts.

| context | scenario | always whole | always nodes | nodes over whole | better | size rule | over better | told the shares | over better | best start per question | over better | whole starts, size rule | whole starts, told the shares |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | main | 12369.44 | 9319.37 | -24.66% | nodes | 9319.37 | +0.00% | 9319.37 | +0.00% | 8958.42 | -3.87% | 0 | 0 |
| 0 | measured | 12369.44 | 7792.88 | -37.00% | nodes | 7792.88 | +0.00% | 7792.88 | +0.00% | 7792.88 | +0.00% | 0 | 0 |
| 20000 | main | 14369.44 | 11786.04 | -17.98% | nodes | 11786.04 | +0.00% | 11786.04 | +0.00% | 10958.42 | -7.02% | 0 | 0 |
| 20000 | measured | 14369.44 | 10026.22 | -30.23% | nodes | 10026.22 | +0.00% | 10026.22 | +0.00% | 10026.22 | +0.00% | 0 | 0 |
| 50000 | main | 17369.44 | 15486.04 | -10.84% | nodes | 15486.04 | +0.00% | 15486.04 | +0.00% | 13958.42 | -9.86% | 0 | 0 |
| 50000 | measured | 17369.44 | 13376.22 | -22.99% | nodes | 13376.22 | +0.00% | 13376.22 | +0.00% | 13376.22 | +0.00% | 0 | 0 |
| 100000 | main | 22369.44 | 21652.71 | -3.20% | nodes | 21318.53 | -1.54% | 21652.71 | +0.00% | 18958.42 | -12.44% | 5 | 0 |
| 100000 | measured | 22369.44 | 18959.55 | -15.24% | nodes | 19009.72 | +0.26% | 18959.55 | +0.00% | 18948.34 | -0.06% | 5 | 0 |
| 150000 | main | 27369.44 | 27819.37 | +1.64% | whole | 26691.35 | -2.48% | 27819.37 | +1.64% | 23958.42 | -12.46% | 28 | 0 |
| 150000 | measured | 27369.44 | 24542.88 | -10.33% | nodes | 24943.26 | +1.63% | 24542.88 | +0.00% | 24411.17 | -0.54% | 28 | 0 |

The sessions themselves, which ran at the context 0, cost 12168.41 per pair on average from the whole start and 7959.44 from the nodes start (measured, the table of picks).
