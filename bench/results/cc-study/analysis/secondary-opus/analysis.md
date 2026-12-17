# Measures of the secondary plan c645b464187ca2a4cb93c971501d02b7dd33c1d43580640468d7bd1a163831b5

Model claude-opus-5-5 (profile opus-5.5), instructions neutral, 10000 bootstrap resamples over documents with the seed 20261215.

Planned pairs 60, complete pairs 60, sessions not in the plan 0, planned sessions without a record 0.

## B1: cache identity

144 identity entries over 120 usable sessions, share true 1.000; sessions with a false entry: 0.

## B2: predicted against measured cost

| prediction | pairs | right | wrong | zero | sign right | 95% interval | median error | bar |
|---|---|---|---|---|---|---|---|---|
| M | 60 | 38 | 22 | 0 | 0.633 | 0.508 to 0.754 | 0.084 | failed |
| C | 60 | 42 | 18 | 0 | 0.700 | 0.574 to 0.821 | 0.106 | failed |

The bar: sign right at least 0.80 and median relative error at most 0.15.

## B3: the whole file by the end after a nodes first read

60 nodes sessions of complete pairs with a judged first read that was not the whole file (first read whole: 0, no first read: 0, no judgement: 0).

| event | misses | rate | Wilson 95% | hits | rate | Wilson 95% | difference | 2.5th percentile | bar |
|---|---|---|---|---|---|---|---|---|---|
| whole_by_end | 11 | 0.182 | 0.051 to 0.477 | 49 | 0.245 | 0.146 to 0.381 | -0.063 | -0.298 | failed |
| further_read | 11 | 0.545 | 0.280 to 0.787 | 49 | 0.306 | 0.195 to 0.445 | 0.239 | -0.096 | description |

The bar (whole_by_end): the 2.5th percentile of the bootstrap difference above 0.

## B4: answer score (F1 x 100)

| pairs | whole | nodes | nodes - whole | 95% interval | claim allowed | equal within 3 |
|---|---|---|---|---|---|---|
| 60 | 57.48 | 58.21 | 0.74 | -2.60 to 3.59 | no | no |

A claim needs 870 complete pairs or more. Secondary (F1 of the full answer x 100): 0.81, interval -0.47 to 2.07.

## Description

Nodes cheaper in 0.700 of the complete pairs; median nodes over whole cost 0.577; call 1 read from the cache in 1.000 of their sessions. Total 1207670 units, 4.8307 USD at the opus-5.5 list price.
