# Measures of the secondary plan 9ea10986e55dec4666c4e174da933040292d49c874de3c90f38831bce9de7d8e

Model claude-fable-5-2 (profile fable-5.2), instructions neutral, 10000 bootstrap resamples over documents with the seed 20261215.

Planned pairs 60, complete pairs 60, sessions not in the plan 0, planned sessions without a record 0.

## B1: cache identity

147 identity entries over 120 usable sessions, share true 1.000; sessions with a false entry: 0.

## B2: predicted against measured cost

| prediction | pairs | right | wrong | zero | sign right | 95% interval | median error | bar |
|---|---|---|---|---|---|---|---|---|
| M | 60 | 40 | 20 | 0 | 0.667 | 0.541 to 0.783 | 0.073 | failed |
| C | 60 | 40 | 20 | 0 | 0.667 | 0.542 to 0.789 | 0.127 | failed |

The bar: sign right at least 0.80 and median relative error at most 0.15.

## B3: the whole file by the end after a nodes first read

60 nodes sessions of complete pairs with a judged first read that was not the whole file (first read whole: 0, no first read: 0, no judgement: 0).

| event | misses | rate | Wilson 95% | hits | rate | Wilson 95% | difference | 2.5th percentile | bar |
|---|---|---|---|---|---|---|---|---|---|
| whole_by_end | 21 | 0.619 | 0.409 to 0.792 | 39 | 0.205 | 0.108 to 0.355 | 0.414 | 0.141 | passed |
| further_read | 21 | 0.762 | 0.549 to 0.894 | 39 | 0.231 | 0.126 to 0.383 | 0.531 | 0.302 | description |

The bar (whole_by_end): the 2.5th percentile of the bootstrap difference above 0.

## B4: answer score (F1 x 100)

| pairs | whole | nodes | nodes - whole | 95% interval | claim allowed | equal within 3 |
|---|---|---|---|---|---|---|
| 60 | 60.26 | 61.55 | 1.28 | -0.42 to 3.29 | no | no |

A claim needs 870 complete pairs or more. Secondary (F1 of the full answer x 100): 0.15, interval -1.18 to 1.41.

## Description

Nodes cheaper in 0.667 of the complete pairs; median nodes over whole cost 0.596; call 1 read from the cache in 1.000 of their sessions. Total 1206102 units, 9.6488 USD at the fable-5.2 list price.
