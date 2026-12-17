# Measures of the main plan e864bc54d47ff7e969e51744698c4ee8e2380fb3985088d1103a21c59fb485f6

Model claude-haiku-5-5 (profile haiku-5.5), instructions neutral, 10000 bootstrap resamples over documents with the seed 20261215.

Planned pairs 960, complete pairs 960, sessions not in the plan 0, planned sessions without a record 0.

## B1: cache identity

2340 identity entries over 1920 usable sessions, share true 1.000; sessions with a false entry: 0.

## B2: predicted against measured cost

| prediction | pairs | right | wrong | zero | sign right | 95% interval | median error | bar |
|---|---|---|---|---|---|---|---|---|
| M | 960 | 633 | 327 | 0 | 0.659 | 0.629 to 0.689 | 0.071 | failed |
| C | 960 | 670 | 290 | 0 | 0.698 | 0.667 to 0.728 | 0.088 | failed |

The bar: sign right at least 0.80 and median relative error at most 0.15.

## B3: the whole file by the end after a nodes first read

960 nodes sessions of complete pairs with a judged first read that was not the whole file (first read whole: 0, no first read: 0, no judgement: 0).

| event | misses | rate | Wilson 95% | hits | rate | Wilson 95% | difference | 2.5th percentile | bar |
|---|---|---|---|---|---|---|---|---|---|
| whole_by_end | 245 | 0.510 | 0.448 to 0.572 | 715 | 0.211 | 0.183 to 0.243 | 0.299 | 0.229 | passed |
| further_read | 245 | 0.673 | 0.612 to 0.729 | 715 | 0.231 | 0.201 to 0.263 | 0.443 | 0.372 | description |

The bar (whole_by_end): the 2.5th percentile of the bootstrap difference above 0.

## B4: answer score (F1 x 100)

| pairs | whole | nodes | nodes - whole | 95% interval | claim allowed | equal within 3 |
|---|---|---|---|---|---|---|
| 960 | 54.91 | 55.93 | 1.02 | -0.29 to 2.37 | yes | yes |

A claim needs 870 complete pairs or more. Secondary (F1 of the full answer x 100): -0.01, interval -0.45 to 0.42.

## Description

Nodes cheaper in 0.696 of the complete pairs; median nodes over whole cost 0.657; call 1 read from the cache in 0.999 of their sessions. Total 22064350 units, 2.2064 USD at the haiku-5.5 list price.
