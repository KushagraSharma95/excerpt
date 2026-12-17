# Measures of the exploratory plan 4be809dc2b5fd86cc665b657ff0d3ccceb78206c141571b0f72b2bcaba8d59d5

Model claude-haiku-5-5 (profile haiku-5.5), instructions urged, 10000 bootstrap resamples over documents with the seed 20261215.

The predictions were made from the parameters of the instruction variant neutral, not of this plan's variant urged.

Planned pairs 150, complete pairs 150, sessions not in the plan 0, planned sessions without a record 0.

## B1: cache identity

348 identity entries over 300 usable sessions, share true 1.000; sessions with a false entry: 0.

## B2: predicted against measured cost

| prediction | pairs | right | wrong | zero | sign right | 95% interval | median error | bar |
|---|---|---|---|---|---|---|---|---|
| M | 150 | 109 | 41 | 0 | 0.727 | 0.653 to 0.797 | 0.055 | failed |
| C | 150 | 108 | 42 | 0 | 0.720 | 0.649 to 0.789 | 0.086 | failed |

The bar: sign right at least 0.80 and median relative error at most 0.15.

## B3: the whole file by the end after a nodes first read

150 nodes sessions of complete pairs with a judged first read that was not the whole file (first read whole: 0, no first read: 0, no judgement: 0).

| event | misses | rate | Wilson 95% | hits | rate | Wilson 95% | difference | 2.5th percentile | bar |
|---|---|---|---|---|---|---|---|---|---|
| whole_by_end | 51 | 0.529 | 0.395 to 0.659 | 99 | 0.141 | 0.086 to 0.223 | 0.388 | 0.234 | passed |
| further_read | 51 | 0.529 | 0.395 to 0.659 | 99 | 0.141 | 0.086 to 0.223 | 0.388 | 0.234 | description |

The bar (whole_by_end): the 2.5th percentile of the bootstrap difference above 0.

## B4: answer score (F1 x 100)

| pairs | whole | nodes | nodes - whole | 95% interval | claim allowed | equal within 3 |
|---|---|---|---|---|---|---|
| 150 | 36.65 | 37.02 | 0.37 | -3.28 to 4.09 | no | no |

A claim needs 870 complete pairs or more. Secondary (F1 of the full answer x 100): 0.73, interval -0.25 to 1.72.

## Description

Nodes cheaper in 0.720 of the complete pairs; median nodes over whole cost 0.633; call 1 read from the cache in 0.977 of their sessions. Total 3845981 units, 0.3846 USD at the haiku-5.5 list price.
