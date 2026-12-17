# Picks of the secondary plan 8f64047a3ac1f03c033db0bbc6211e05ef16a88803371fd3e27b8a2f7ddf66aa

Model claude-sonnet-5-5 (profile sonnet-5.5), instructions neutral, 10000 bootstrap resamples over documents with the seed 20261215.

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
| guess whole | 0 | 60 | 0 | 9 | 15.00% | 6.78% to 23.73% | n/a | n/a | n/a | n/a | n/a |
| guess nodes | 60 | 0 | 0 | 51 | 85.00% | 76.27% to 93.22% | n/a | n/a | n/a | n/a | n/a |
| M | 32 | 28 | 0 | 37 | 61.67% | 50.00% to 73.21% | -23.33 | -38.33 to -8.47 | 28 | 7 | 21 |
| C | 60 | 0 | 0 | 51 | 85.00% | 76.27% to 93.22% | +0.00 | +0.00 to +0.00 | 0 | 0 | 0 |

## Picks

A pick names one arm for every question; its cost for a question is the measured cost of that arm's session. Hindsight takes the cheaper arm of each pair (whole on a tie); follows M (C) takes nodes where that prediction is strictly cheaper for nodes; the two size rules are those of the next section; whole up to t takes whole where the file has at most t tokens. The best threshold in hindsight, chosen on these pairs, is 0 tokens. Each ratio is the pick's total cost over the other total, minus 1.

| pick | whole starts | mean cost | picked arm cheaper | against always nodes | 95% interval | against always whole | 95% interval | over hindsight | 95% interval |
|---|---|---|---|---|---|---|---|---|---|
| always whole | 60 | 11785.11 | 9 | +81.72% | +61.82% to +104.08% | +0.00% | +0.00% to +0.00% | +87.88% | +69.66% to +108.30% |
| always nodes | 0 | 6485.49 | 51 | +0.00% | +0.00% to +0.00% | -44.97% | -51.00% to -38.20% | +3.39% | +1.57% to +5.27% |
| hindsight | 9 | 6272.78 | 60 | -3.28% | -5.01% to -1.55% | -46.77% | -51.99% to -41.06% | +0.00% | +0.00% to +0.00% |
| follows M | 28 | 8507.91 | 37 | +31.18% | +16.39% to +49.02% | -27.81% | -36.03% to -19.96% | +35.63% | +21.01% to +53.02% |
| follows C | 0 | 6485.49 | 51 | +0.00% | +0.00% to +0.00% | -44.97% | -51.00% to -38.20% | +3.39% | +1.57% to +5.27% |
| size rule | 0 | 6485.49 | 51 | +0.00% | +0.00% to +0.00% | -44.97% | -51.00% to -38.20% | +3.39% | +1.57% to +5.27% |
| size rule, told the shares | 0 | 6485.49 | 51 | +0.00% | +0.00% to +0.00% | -44.97% | -51.00% to -38.20% | +3.39% | +1.57% to +5.27% |
| whole up to 1,200 | 0 | 6485.49 | 51 | +0.00% | +0.00% to +0.00% | -44.97% | -51.00% to -38.20% | +3.39% | +1.57% to +5.27% |
| whole up to 4,000 | 10 | 6925.86 | 43 | +6.79% | +2.36% to +12.77% | -41.23% | -47.95% to -33.63% | +10.41% | +5.55% to +16.48% |
| best threshold in hindsight | 0 | 6485.49 | 51 | +0.00% | +0.00% to +0.00% | -44.97% | -51.00% to -38.20% | +3.39% | +1.57% to +5.27% |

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
| smallest | 65.93% |
| percentile 1 | 69.11% |
| percentile 5 | 78.63% |
| percentile 25 | 83.29% |
| percentile 50 | 87.84% |
| percentile 75 | 92.19% |
| percentile 95 | 93.76% |
| percentile 99 | 93.82% |
| largest | 93.91% |
| questions above 30.00% | 60 |
| questions above 40.00% | 60 |
| questions above 50.00% | 60 |
| questions above 60.00% | 60 |
| questions above 70.00% | 59 |
| questions above 80.00% | 54 |
| questions above 90.00% | 25 |
| calibration miss rate, overall | 39.12% |
| smallest miss rate a group uses | 28.99% |
| largest miss rate a group uses | 48.11% |

## How the nodes sessions ended

| nodes session | pairs | nodes cheaper | mean cost, nodes | mean cost, whole | nodes over whole | offline hits | offline misses |
|---|---|---|---|---|---|---|---|
| whole file by the end | 9 | 0 | 12447.84 | 11029.82 | +12.86% | 2 | 7 |
| not the whole file | 51 | 51 | 5433.31 | 11918.40 | -54.41% | 30 | 21 |

After an offline hit, 2 of 32 nodes sessions had the whole file by the end (6.25%, Wilson 95% 1.73% to 20.15%); after an offline miss, 7 of 28 nodes sessions had the whole file by the end (25.00%, Wilson 95% 12.68% to 43.36%). These two rates are the scenario measured of the forecast below.

## Totals

| prediction | whole: predicted over measured | nodes: predicted over measured | nodes over whole |
|---|---|---|---|
| M | +1.63% | +37.50% | -25.55% |
| C | +1.63% | +13.49% | -38.55% |
| measured | n/a | n/a | -44.97% |

## The cost formulas with more context

No sessions are involved here: these are the cost formulas of the predictions with prefix_read (the tokens every call reads from the cache) raised by the context. The scenario main charges the nodes start nodes0 after an offline hit and nodes1 after an offline miss; the scenario measured charges (1 - r) nodes0 + r nodes1 with r the rate above for the question's offline judgement. Both rules decide again at each context. Better is the arm with the lower mean cost (whole on a tie); the best start per question is the cheaper of the two starts.

| context | scenario | always whole | always nodes | nodes over whole | better | size rule | over better | told the shares | over better | best start per question | over better | whole starts, size rule | whole starts, told the shares |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | main | 11977.45 | 8917.51 | -25.55% | nodes | 8917.51 | +0.00% | 8917.51 | +0.00% | 8569.61 | -3.90% | 0 | 0 |
| 0 | measured | 11977.45 | 6819.60 | -43.06% | nodes | 6819.60 | +0.00% | 6819.60 | +0.00% | 6819.60 | +0.00% | 0 | 0 |
| 20000 | main | 13977.45 | 11384.18 | -18.55% | nodes | 11384.18 | +0.00% | 11384.18 | +0.00% | 10569.61 | -7.16% | 0 | 0 |
| 20000 | measured | 13977.45 | 8969.60 | -35.83% | nodes | 8969.60 | +0.00% | 8969.60 | +0.00% | 8969.60 | +0.00% | 0 | 0 |
| 50000 | main | 16977.45 | 15084.18 | -11.15% | nodes | 15084.18 | +0.00% | 15084.18 | +0.00% | 13569.61 | -10.04% | 0 | 0 |
| 50000 | measured | 16977.45 | 12194.60 | -28.17% | nodes | 12194.60 | +0.00% | 12194.60 | +0.00% | 12194.60 | +0.00% | 0 | 0 |
| 100000 | main | 21977.45 | 21250.84 | -3.31% | nodes | 20918.47 | -1.56% | 21250.84 | +0.00% | 18569.61 | -12.62% | 5 | 0 |
| 100000 | measured | 21977.45 | 17569.60 | -20.06% | nodes | 17676.28 | +0.61% | 17569.60 | +0.00% | 17569.14 | -0.00% | 5 | 0 |
| 150000 | main | 26977.45 | 27417.51 | +1.63% | whole | 26295.51 | -2.53% | 27417.51 | +1.63% | 23569.61 | -12.63% | 28 | 0 |
| 150000 | measured | 26977.45 | 22944.60 | -14.95% | nodes | 23806.55 | +3.76% | 22944.60 | +0.00% | 22931.62 | -0.06% | 28 | 0 |

The sessions themselves, which ran at the context 0, cost 11785.11 per pair on average from the whole start and 6485.49 from the nodes start (measured, the table of picks).
