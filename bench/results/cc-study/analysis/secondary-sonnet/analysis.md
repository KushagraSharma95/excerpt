# Measures of the secondary plan 8f64047a3ac1f03c033db0bbc6211e05ef16a88803371fd3e27b8a2f7ddf66aa

Model claude-sonnet-5-5 (profile sonnet-5.5), instructions neutral, 10000 bootstrap resamples over documents with the seed 20261215.

Planned pairs 60, complete pairs 60, sessions not in the plan 0, planned sessions without a record 0.

## B1: cache identity

131 identity entries over 120 usable sessions, share true 1.000; sessions with a false entry: 0.

## B2: predicted against measured cost

| prediction | pairs | right | wrong | zero | sign right | 95% interval | median error | bar |
|---|---|---|---|---|---|---|---|---|
| M | 60 | 37 | 23 | 0 | 0.617 | 0.500 to 0.732 | 0.069 | failed |
| C | 60 | 51 | 9 | 0 | 0.850 | 0.763 to 0.932 | 0.076 | passed |

The bar: sign right at least 0.80 and median relative error at most 0.15.

## B3: the whole file by the end after a nodes first read

60 nodes sessions of complete pairs with a judged first read that was not the whole file (first read whole: 0, no first read: 0, no judgement: 0).

| event | misses | rate | Wilson 95% | hits | rate | Wilson 95% | difference | 2.5th percentile | bar |
|---|---|---|---|---|---|---|---|---|---|
| whole_by_end | 12 | 0.333 | 0.138 to 0.609 | 48 | 0.104 | 0.045 to 0.222 | 0.229 | -0.051 | failed |
| further_read | 12 | 0.333 | 0.138 to 0.609 | 48 | 0.146 | 0.072 to 0.272 | 0.188 | -0.102 | description |

The bar (whole_by_end): the 2.5th percentile of the bootstrap difference above 0.

## B4: answer score (F1 x 100)

| pairs | whole | nodes | nodes - whole | 95% interval | claim allowed | equal within 3 |
|---|---|---|---|---|---|---|
| 60 | 53.05 | 54.40 | 1.35 | -2.88 to 6.52 | no | no |

A claim needs 870 complete pairs or more. Secondary (F1 of the full answer x 100): 0.51, interval -1.49 to 2.48.

## Description

Nodes cheaper in 0.850 of the complete pairs; median nodes over whole cost 0.520; call 1 read from the cache in 1.000 of their sessions. Total 1096236 units, 2.1925 USD at the sonnet-5.5 list price.
