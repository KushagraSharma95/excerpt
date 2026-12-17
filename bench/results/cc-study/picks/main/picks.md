# Picks of the main plan e864bc54d47ff7e969e51744698c4ee8e2380fb3985088d1103a21c59fb485f6

Model claude-haiku-5-5 (profile haiku-5.5), instructions neutral, 10000 bootstrap resamples over documents with the seed 20261215.

Every analysis in this file was chosen after the sessions ran and their results were known, and every number in it was computed afterwards; none of them has a bar or a verdict. The predictions M and C had been made before the sessions ran. The best constant guess is chosen on the same pairs it is judged on. A pick decides only how a session starts: in both arms the agent was free to read more. Every cost is the cost of a whole session, every call included. A percentage with a sign compares two totals of such costs, the first over the second, minus 1; a percentage without a sign is a share, a rate or a probability.

The cost formulas give all 3840 values of M and C in the predictions file; at the context 0 the forecast's mean costs are those of the M predictions.

## Pairs

| planned pairs | complete pairs | documents | ties |
|---|---|---|---|
| 960 | 960 | 389 | 0 |

A tie is a pair whose two sessions cost the same. Cheaper always means strictly cheaper in measured cost.

## A constant guess against the predictions

The constant guess "this arm is the cheaper one" is wrong for both arms in a tie. The best guess is the one right in more pairs (whole on equal counts): nodes. A prediction calls for the arm it predicts cheaper, and for neither when it predicts the same cost.

| guess or prediction | calls nodes | calls whole | calls neither | right | share right | 95% interval | right minus best guess right, points | 95% interval, points | does not call the best guess's arm | prediction right there | best guess right there |
|---|---|---|---|---|---|---|---|---|---|---|---|
| guess whole | 0 | 960 | 0 | 292 | 30.42% | 27.39% to 33.50% | n/a | n/a | n/a | n/a | n/a |
| guess nodes | 960 | 0 | 0 | 668 | 69.58% | 66.50% to 72.61% | n/a | n/a | n/a | n/a | n/a |
| M | 653 | 307 | 0 | 633 | 65.94% | 62.91% to 68.91% | -3.65 | -7.23 to +0.00 | 307 | 136 | 171 |
| C | 952 | 8 | 0 | 670 | 69.79% | 66.74% to 72.78% | +0.21 | -0.21 to +0.75 | 8 | 5 | 3 |

## Picks

A pick names one arm for every question; its cost for a question is the measured cost of that arm's session. Hindsight takes the cheaper arm of each pair (whole on a tie); follows M (C) takes nodes where that prediction is strictly cheaper for nodes; the two size rules are those of the next section; whole up to t takes whole where the file has at most t tokens. The best threshold in hindsight, chosen on these pairs, is 1664 tokens. Each ratio is the pick's total cost over the other total, minus 1.

| pick | whole starts | mean cost | picked arm cheaper | against always nodes | 95% interval | against always whole | 95% interval | over hindsight | 95% interval |
|---|---|---|---|---|---|---|---|---|---|
| always whole | 960 | 13164.31 | 292 | +34.06% | +29.90% to +38.42% | +0.00% | +0.00% to +0.00% | +46.50% | +42.73% to +50.42% |
| always nodes | 0 | 9819.39 | 668 | +0.00% | +0.00% to +0.00% | -25.41% | -27.76% to -23.02% | +9.27% | +8.24% to +10.37% |
| hindsight | 292 | 8985.95 | 960 | -8.49% | -9.40% to -7.61% | -31.74% | -33.52% to -29.94% | +0.00% | +0.00% to +0.00% |
| follows M | 307 | 10610.62 | 633 | +8.06% | +5.84% to +10.39% | -19.40% | -21.45% to -17.29% | +18.08% | +15.82% to +20.46% |
| follows C | 8 | 9818.38 | 670 | -0.01% | -0.05% to +0.03% | -25.42% | -27.77% to -23.03% | +9.26% | +8.22% to +10.36% |
| size rule | 11 | 9820.61 | 667 | +0.01% | -0.06% to +0.09% | -25.40% | -27.75% to -23.02% | +9.29% | +8.25% to +10.38% |
| size rule, told the shares | 8 | 9819.34 | 668 | -0.00% | -0.07% to +0.08% | -25.41% | -27.76% to -23.03% | +9.27% | +8.23% to +10.37% |
| whole up to 1,200 | 0 | 9819.39 | 668 | +0.00% | +0.00% to +0.00% | -25.41% | -27.76% to -23.02% | +9.27% | +8.24% to +10.37% |
| whole up to 4,000 | 143 | 9881.27 | 639 | +0.63% | -0.07% to +1.33% | -24.94% | -27.28% to -22.56% | +9.96% | +8.88% to +11.09% |
| best threshold in hindsight | 6 | 9816.79 | 670 | -0.03% | -0.09% to +0.01% | -25.43% | -27.78% to -23.04% | +9.25% | +8.20% to +10.35% |

## The size rule of the offline test, replayed with the session costs

The offline test's rule knows only the file size. Calibration c4a731f613836a8a82951d5b102eef003b735143335468eb252f6933eca64fe1: miss rate 39.12% and read size 2751.54 tokens overall; a group of fewer than 30 calibration questions uses these (fallback). With the predicted session costs of a first read of the group's read size, a rule starts from nodes exactly when (1 - p) nodes0 + p nodes1 < whole0, where p is the group's miss rate (size rule) or q r_miss + (1 - q) r_hit with q that miss rate and the parameters' two shares of reading again (told the shares).

| lo | hi | calibration questions | miss rate | read | fallback | questions | whole starts, size rule | whole starts, told the shares |
|---|---|---|---|---|---|---|---|---|
| 0 | 3916 | 207 | 28.99% | 1705.61 | no | 128 | 11 | 8 |
| 3916 | 4730 | 213 | 36.15% | 1910.85 | no | 138 | 0 | 0 |
| 4730 | 5497 | 207 | 33.82% | 2390.12 | no | 80 | 0 | 0 |
| 5497 | 6482 | 211 | 42.65% | 2311.57 | no | 109 | 0 | 0 |
| 6482 | 7355 | 212 | 39.62% | 2578.60 | no | 118 | 0 | 0 |
| 7355 | 8015 | 210 | 33.81% | 2657.93 | no | 94 | 0 | 0 |
| 8015 | 8752 | 206 | 45.63% | 2821.57 | no | 94 | 0 | 0 |
| 8752 | 9469 | 213 | 36.62% | 3144.77 | no | 57 | 0 | 0 |
| 9469 | 11309 | 210 | 45.71% | 3556.70 | no | 80 | 0 | 0 |
| 11309 | none | 212 | 48.11% | 4413.23 | no | 62 | 0 | 0 |

Size rule: the largest file it starts whole has 1984 tokens, the smallest it starts from nodes 2049.
Size rule, told the shares: the largest file it starts whole has 1826 tokens, the smallest it starts from nodes 1984.

## The miss probability at which both starts cost the same

For each question, with its own read size: q* = (whole0 - nodes0) / (nodes1 - nodes0), the probability of the follow-up read up to which starting from nodes stays cheaper in expectation. 0 questions have nodes1 <= nodes0 and no such value.

| measure | value |
|---|---|
| questions with a value | 960 |
| smallest | 2.69% |
| percentile 1 | 20.67% |
| percentile 5 | 50.90% |
| percentile 25 | 73.21% |
| percentile 50 | 80.47% |
| percentile 75 | 86.18% |
| percentile 95 | 90.08% |
| percentile 99 | 92.29% |
| largest | 95.62% |
| questions above 30.00% | 941 |
| questions above 40.00% | 933 |
| questions above 50.00% | 915 |
| questions above 60.00% | 888 |
| questions above 70.00% | 777 |
| questions above 80.00% | 502 |
| questions above 90.00% | 51 |
| calibration miss rate, overall | 39.12% |
| smallest miss rate a group uses | 28.99% |
| largest miss rate a group uses | 48.11% |

## How the nodes sessions ended

| nodes session | pairs | nodes cheaper | mean cost, nodes | mean cost, whole | nodes over whole | offline hits | offline misses |
|---|---|---|---|---|---|---|---|
| whole file by the end | 276 | 0 | 15945.77 | 13122.18 | +21.52% | 146 | 130 |
| not the whole file | 684 | 668 | 7347.34 | 13181.31 | -44.26% | 507 | 177 |

After an offline hit, 146 of 653 nodes sessions had the whole file by the end (22.36%, Wilson 95% 19.33% to 25.71%); after an offline miss, 130 of 307 nodes sessions had the whole file by the end (42.35%, Wilson 95% 36.95% to 47.93%). These two rates are the scenario measured of the forecast below.

## Totals

| prediction | whole: predicted over measured | nodes: predicted over measured | nodes over whole |
|---|---|---|---|
| M | -0.55% | -1.46% | -26.10% |
| C | -0.55% | -8.73% | -31.55% |
| measured | n/a | n/a | -25.41% |

## The cost formulas with more context

No sessions are involved here: these are the cost formulas of the predictions with prefix_read (the tokens every call reads from the cache) raised by the context. The scenario main charges the nodes start nodes0 after an offline hit and nodes1 after an offline miss; the scenario measured charges (1 - r) nodes0 + r nodes1 with r the rate above for the question's offline judgement. Both rules decide again at each context. Better is the arm with the lower mean cost (whole on a tie); the best start per question is the cheaper of the two starts.

| context | scenario | always whole | always nodes | nodes over whole | better | size rule | over better | told the shares | over better | best start per question | over better | whole starts, size rule | whole starts, told the shares |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | main | 13092.17 | 9675.64 | -26.10% | nodes | 9674.26 | -0.01% | 9675.40 | -0.00% | 9262.35 | -4.27% | 11 | 8 |
| 0 | measured | 13092.17 | 9238.43 | -29.44% | nodes | 9239.20 | +0.01% | 9238.36 | -0.00% | 9236.27 | -0.02% | 11 | 8 |
| 20000 | main | 17092.17 | 14315.22 | -16.25% | nodes | 14328.62 | +0.09% | 14312.70 | -0.02% | 13262.35 | -7.35% | 35 | 22 |
| 20000 | measured | 17092.17 | 13813.43 | -19.18% | nodes | 13809.78 | -0.03% | 13807.13 | -0.05% | 13795.69 | -0.13% | 35 | 22 |
| 50000 | main | 23092.17 | 21274.60 | -7.87% | nodes | 21280.12 | +0.03% | 21269.60 | -0.02% | 19262.35 | -9.46% | 180 | 42 |
| 50000 | measured | 23092.17 | 20675.93 | -10.46% | nodes | 20696.76 | +0.10% | 20642.83 | -0.16% | 20561.90 | -0.55% | 180 | 42 |
| 100000 | main | 165460.84 | 164367.78 | -0.66% | nodes | 163538.54 | -0.50% | 163034.23 | -0.81% | 146311.75 | -10.99% | 739 | 315 |
| 100000 | measured | 165460.84 | 160567.14 | -2.96% | nodes | 161782.91 | +0.76% | 158898.48 | -1.04% | 157594.02 | -1.85% | 739 | 315 |
| 150000 | main | 215460.84 | 222362.57 | +3.20% | whole | 215083.00 | -0.18% | 216900.85 | +0.67% | 196311.75 | -8.89% | 948 | 512 |
| 150000 | measured | 215460.84 | 217754.64 | +1.06% | whole | 214853.47 | -0.28% | 212648.82 | -1.31% | 210566.90 | -2.27% | 948 | 512 |

The sessions themselves, which ran at the context 0, cost 13164.31 per pair on average from the whole start and 9819.39 from the nodes start (measured, the table of picks).
