# ogbench excess on the read's cost and on the session's cost

This report reads confirm_summary.json alone (SHA-256 c4a731f613836a8a82951d5b102eef003b735143335468eb252f6933eca64fe1). That file holds the preregistered confirmatory run, with the bars file of SHA-256 648581601c3eb6b9a3f2333c338cd51c913bee18989a7b4a62f4973c371838ea, on its test split, test. The data is not read again, and no model read or answered anything.

Every cost in ogbench is net of what the policies share: the ledger cost of the session with the read minus that of the same session with an empty read. So every excess elsewhere in ogbench is a share of the cost that depends on the read, not of what the session costs. This report sets a second yardstick beside it, the same difference as a share of the session's cost. In a setting (inner reader, profile and regime):

- The shared part is the ledger cost of the session with an empty read: the user message, one tool call, the answer and the T later calls, with the context read from the cache on every call. What the context cost to build is not in it.
- The best fixed cost is the smallest cost among the price-blind policies (always whole, always inner, whole up to 1,200, whole up to 4,000, share rule 0.8).
- The read share is the best fixed cost over the shared part plus the best fixed cost.
- The excess on the read's cost of a cost is that cost over the best fixed cost, minus 1. It is the excess of the rest of ogbench.
- The excess on the session's cost of a cost is that cost minus the best fixed cost, over the shared part plus the best fixed cost. It equals the excess on the read's cost times the read share.

Costs are predictions from the cost model at list prices, not metered bills. Both yardsticks describe one read with the rest of the session held fixed, so neither is a share of a bill, and a session has many reads. The values are computed from the costs as confirm_summary.json prints them, so a figure can differ in the last printed digit from one computed from the unrounded costs. Nothing here has a bar.

## Read share

Over all settings of a dataset and over those with each context size C: how many there are, and the smallest, the median and the largest read share. The setting of the largest of all is the first in order where it occurs.

### QASPER

The largest read share is at grep-2call, fable-5.2, C = 5,000, T = 1, a = 60.

| Settings | Count | Smallest | Median | Largest |
| --- | --- | --- | --- | --- |
| all | 324 | 3.6% | 22.4% | 73.5% |
| C = 5,000 | 108 | 17.0% | 37.7% | 73.5% |
| C = 50,000 | 108 | 7.9% | 18.1% | 59.2% |
| C = 150,000 | 108 | 3.6% | 9.8% | 39.4% |

## Largest excess per policy

For each inner reader and policy, the largest excess over the inner reader's settings on each yardstick, and the setting where it occurs, the first in order when several tie. The two largest values of a policy can occur in different settings.

### QASPER

| Inner reader | Policy | Excess on the read's cost | Worst setting on the read's cost | Excess on the session's cost | Worst setting on the session's cost |
| --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 62.6% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | 40.3% | bm25-nodes@4, fable-5.2, C = 5,000, T = 1, a = 60 |
| bm25-nodes@4 | always inner | 21.6% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 3.4% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | whole up to 1,200 | 21.6% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 3.4% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | whole up to 4,000 | 18.0% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 2.9% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | share rule 0.8 | 21.6% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 3.4% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | tuned threshold | 2.5% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 10, a = 150 | 0.8% | bm25-nodes@4, fable-5.2, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | break-even | 2.8% | bm25-nodes@4, sonnet-5.5, C = 50,000, T = 1, a = 400 | 1.1% | bm25-nodes@4, sonnet-5.5, C = 50,000, T = 1, a = 400 |
| bm25-nodes@4 | break-even, binned q | 1.3% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 1, a = 400 | 0.4% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 1, a = 400 |
| bm25-nodes@4 | break-even, blind | 1.5% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 1, a = 150 | 0.4% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 1, a = 150 |
| bm25-nodes@4 | hindsight oracle | -2.3% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | -0.4% | bm25-nodes@4, fable-5.2, C = 5,000, T = 50, a = 60 |
| best passages | always whole | 59.8% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | 38.3% | best passages, fable-5.2, C = 5,000, T = 1, a = 60 |
| best passages | always inner | 40.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 6.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | whole up to 1,200 | 40.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 6.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | whole up to 4,000 | 34.1% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 5.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | share rule 0.8 | 40.0% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 6.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | tuned threshold | 6.0% | best passages, haiku-5.5, C = 50,000, T = 10, a = 400 | 1.9% | best passages, fable-5.2, C = 150,000, T = 1, a = 150 |
| best passages | break-even | 4.1% | best passages, fable-5.2, C = 150,000, T = 1, a = 60 | 1.7% | best passages, fable-5.2, C = 50,000, T = 1, a = 400 |
| best passages | break-even, binned q | 5.1% | best passages, sonnet-5.5, C = 150,000, T = 10, a = 150 | 1.6% | best passages, fable-5.2, C = 150,000, T = 1, a = 400 |
| best passages | break-even, blind | 4.1% | best passages, haiku-5.5, C = 50,000, T = 1, a = 60 | 1.5% | best passages, sonnet-5.5, C = 50,000, T = 1, a = 400 |
| best passages | hindsight oracle | -3.8% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | -0.7% | best passages, fable-5.2, C = 5,000, T = 50, a = 60 |
| grep-2call | always whole | 23.0% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 60 | 13.1% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | always inner | 233.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 37.1% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | whole up to 1,200 | 233.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 37.1% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | whole up to 4,000 | 201.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 32.1% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | share rule 0.8 | 199.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 31.7% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | tuned threshold | 3.0% | grep-2call, haiku-5.5, C = 5,000, T = 10, a = 60 | 2.2% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 |
| grep-2call | break-even | 0.9% | grep-2call, fable-5.2, C = 150,000, T = 1, a = 400 | 0.4% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 |
| grep-2call | break-even, binned q | 0.3% | grep-2call, fable-5.2, C = 150,000, T = 10, a = 150 | 0.2% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | break-even, blind | 2.0% | grep-2call, haiku-5.5, C = 5,000, T = 10, a = 60 | 1.4% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 |
| grep-2call | hindsight oracle | -0.2% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 0.0% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |

## Reference setting

Each inner reader in the reference regime and profile of predict, at which the passage reader is chosen, when the blocks hold it: the shared part, the best fixed cost and the first price-blind policy that has it, the read share, and each policy's cost with its excess on each yardstick.

### QASPER

| Setting | Shared part | Best fixed cost | Best fixed policy | Read share |
| --- | --- | --- | --- | --- |
| bm25-nodes@4, sonnet-5.5, C = 50,000, T = 10, a = 150 | 40,222 | 8,486 | always inner | 17.4% |
| best passages, sonnet-5.5, C = 50,000, T = 10, a = 150 | 40,222 | 8,913 | share rule 0.8 | 18.1% |
| grep-2call, sonnet-5.5, C = 50,000, T = 10, a = 150 | 40,222 | 12,106 | always whole | 23.1% |

| Inner reader | Policy | Cost | Excess on the read's cost | Excess on the session's cost |
| --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 12,106 | 42.7% | 7.4% |
| bm25-nodes@4 | always inner | 8,486 | 0.0% | 0.0% |
| bm25-nodes@4 | whole up to 1,200 | 8,486 | 0.0% | 0.0% |
| bm25-nodes@4 | whole up to 4,000 | 8,637 | 1.8% | 0.3% |
| bm25-nodes@4 | share rule 0.8 | 8,504 | 0.2% | 0.0% |
| bm25-nodes@4 | tuned threshold | 8,478 | -0.1% | 0.0% |
| bm25-nodes@4 | break-even | 8,546 | 0.7% | 0.1% |
| bm25-nodes@4 | break-even, binned q | 8,493 | 0.1% | 0.0% |
| bm25-nodes@4 | break-even, blind | 8,492 | 0.1% | 0.0% |
| bm25-nodes@4 | hindsight oracle | 7,273 | -14.3% | -2.5% |
| best passages | always whole | 12,106 | 35.8% | 6.5% |
| best passages | always inner | 8,917 | 0.0% | 0.0% |
| best passages | whole up to 1,200 | 8,917 | 0.0% | 0.0% |
| best passages | whole up to 4,000 | 9,032 | 1.3% | 0.2% |
| best passages | share rule 0.8 | 8,913 | 0.0% | 0.0% |
| best passages | tuned threshold | 8,926 | 0.1% | 0.0% |
| best passages | break-even | 9,064 | 1.7% | 0.3% |
| best passages | break-even, binned q | 8,933 | 0.2% | 0.0% |
| best passages | break-even, blind | 8,915 | 0.0% | 0.0% |
| best passages | hindsight oracle | 7,290 | -18.2% | -3.3% |
| grep-2call | always whole | 12,106 | 0.0% | 0.0% |
| grep-2call | always inner | 14,299 | 18.1% | 4.2% |
| grep-2call | whole up to 1,200 | 14,299 | 18.1% | 4.2% |
| grep-2call | whole up to 4,000 | 13,750 | 13.6% | 3.1% |
| grep-2call | share rule 0.8 | 13,609 | 12.4% | 2.9% |
| grep-2call | tuned threshold | 11,984 | -1.0% | -0.2% |
| grep-2call | break-even | 11,880 | -1.9% | -0.4% |
| grep-2call | break-even, binned q | 11,991 | -1.0% | -0.2% |
| grep-2call | break-even, blind | 11,977 | -1.1% | -0.2% |
| grep-2call | hindsight oracle | 10,396 | -14.1% | -3.3% |

## Session length unknown on both yardsticks

From the session-length report: a variant is a policy the report covers, told the true number of later calls T (`told`) or assuming a value of T. Its cost in a setting is the block's cost of the policy when told, and the report's cost under the assumption otherwise. For each inner reader: the largest excess of each variant over the inner reader's settings on each yardstick, and the setting where it occurs, the first in order when several tie; and beside them those of each price-blind policy, which assumes nothing, as in the largest excess per policy.

### QASPER

| Inner reader | Policy | Assumption | Excess on the read's cost | Worst setting on the read's cost | Excess on the session's cost | Worst setting on the session's cost |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | break-even, blind | told | 1.5% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 1, a = 150 | 0.4% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 1, a = 150 |
| bm25-nodes@4 | break-even, blind | assumes 1 | 36.4% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 | 1.3% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 |
| bm25-nodes@4 | break-even, blind | assumes 10 | 19.4% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 400 | 0.7% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 400 |
| bm25-nodes@4 | break-even, blind | assumes 20 | 7.1% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 1.1% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | break-even, blind | assumes 50 | 20.8% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 3.3% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | tuned threshold | told | 2.5% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 10, a = 150 | 0.8% | bm25-nodes@4, fable-5.2, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | tuned threshold | assumes 1 | 36.9% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 | 1.3% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 |
| bm25-nodes@4 | tuned threshold | assumes 10 | 13.6% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 | 0.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 |
| bm25-nodes@4 | tuned threshold | assumes 20 | 8.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 60 | 1.4% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 60 |
| bm25-nodes@4 | tuned threshold | assumes 50 | 20.7% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 3.3% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | always whole | none | 62.6% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | 40.3% | bm25-nodes@4, fable-5.2, C = 5,000, T = 1, a = 60 |
| bm25-nodes@4 | always inner | none | 21.6% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 3.4% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | whole up to 1,200 | none | 21.6% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 3.4% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | whole up to 4,000 | none | 18.0% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 2.9% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | share rule 0.8 | none | 21.6% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 3.4% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | break-even, blind | told | 4.1% | best passages, haiku-5.5, C = 50,000, T = 1, a = 60 | 1.5% | best passages, sonnet-5.5, C = 50,000, T = 1, a = 400 |
| best passages | break-even, blind | assumes 1 | 31.3% | best passages, haiku-5.5, C = 50,000, T = 50, a = 400 | 2.7% | best passages, haiku-5.5, C = 50,000, T = 50, a = 400 |
| best passages | break-even, blind | assumes 10 | 29.2% | best passages, haiku-5.5, C = 150,000, T = 50, a = 60 | 1.1% | best passages, haiku-5.5, C = 150,000, T = 50, a = 60 |
| best passages | break-even, blind | assumes 20 | 16.0% | best passages, haiku-5.5, C = 150,000, T = 50, a = 400 | 1.2% | best passages, haiku-5.5, C = 150,000, T = 1, a = 60 |
| best passages | break-even, blind | assumes 50 | 32.5% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 5.2% | best passages, haiku-5.5, C = 150,000, T = 1, a = 150 |
| best passages | tuned threshold | told | 6.0% | best passages, haiku-5.5, C = 50,000, T = 10, a = 400 | 1.9% | best passages, fable-5.2, C = 150,000, T = 1, a = 150 |
| best passages | tuned threshold | assumes 1 | 42.2% | best passages, haiku-5.5, C = 50,000, T = 50, a = 400 | 3.6% | best passages, haiku-5.5, C = 50,000, T = 50, a = 400 |
| best passages | tuned threshold | assumes 10 | 29.8% | best passages, haiku-5.5, C = 150,000, T = 50, a = 60 | 1.4% | best passages, haiku-5.5, C = 50,000, T = 50, a = 400 |
| best passages | tuned threshold | assumes 20 | 13.2% | best passages, sonnet-5.5, C = 150,000, T = 50, a = 60 | 2.0% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | tuned threshold | assumes 50 | 30.8% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 4.9% | best passages, haiku-5.5, C = 150,000, T = 1, a = 150 |
| best passages | always whole | none | 59.8% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | 38.3% | best passages, fable-5.2, C = 5,000, T = 1, a = 60 |
| best passages | always inner | none | 40.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 6.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | whole up to 1,200 | none | 40.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 6.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | whole up to 4,000 | none | 34.1% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 5.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | share rule 0.8 | none | 40.0% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 6.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | break-even, blind | told | 2.0% | grep-2call, haiku-5.5, C = 5,000, T = 10, a = 60 | 1.4% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 |
| grep-2call | break-even, blind | assumes 1 | 14.8% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 | 4.2% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 |
| grep-2call | break-even, blind | assumes 10 | 7.5% | grep-2call, sonnet-5.5, C = 50,000, T = 50, a = 60 | 2.1% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 400 |
| grep-2call | break-even, blind | assumes 20 | 6.6% | grep-2call, sonnet-5.5, C = 50,000, T = 50, a = 60 | 1.6% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 400 |
| grep-2call | break-even, blind | assumes 50 | 14.1% | grep-2call, haiku-5.5, C = 50,000, T = 1, a = 60 | 4.9% | grep-2call, haiku-5.5, C = 50,000, T = 1, a = 60 |
| grep-2call | tuned threshold | told | 3.0% | grep-2call, haiku-5.5, C = 5,000, T = 10, a = 60 | 2.2% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 |
| grep-2call | tuned threshold | assumes 1 | 14.7% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 | 4.2% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 |
| grep-2call | tuned threshold | assumes 10 | 7.5% | grep-2call, fable-5.2, C = 50,000, T = 50, a = 60 | 2.0% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 400 |
| grep-2call | tuned threshold | assumes 20 | 5.9% | grep-2call, sonnet-5.5, C = 50,000, T = 50, a = 60 | 1.7% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 400 |
| grep-2call | tuned threshold | assumes 50 | 17.8% | grep-2call, haiku-5.5, C = 50,000, T = 1, a = 60 | 6.2% | grep-2call, haiku-5.5, C = 50,000, T = 1, a = 60 |
| grep-2call | always whole | none | 23.0% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 60 | 13.1% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | always inner | none | 233.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 37.1% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | whole up to 1,200 | none | 233.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 37.1% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | whole up to 4,000 | none | 201.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 32.1% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | share rule 0.8 | none | 199.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 31.7% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |

## Mixed workload on both yardsticks

The session-length report's mixed workload asks every test question once in each regime, with one inner reader and profile, and a workload cost is a sum over the regimes of mean costs. The shared part of a workload is the sum of the shared parts of its settings, its best fixed cost is the workload cost of the best single fixed policy the report names, and its read share is the best fixed cost over the shared part plus the best fixed cost. The excess on each yardstick of each price-blind policy, of the per-regime pick (the cheapest price-blind policy of each regime, which needs to know the regime) and of each variant follows from its workload cost as in a setting.

### QASPER

| Inner reader | Profile | Shared part | Best single fixed policy | Best fixed cost | Read share |
| --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | haiku-5.5 | 17,874,500 | always inner | 1,136,650 | 5.98% |
| bm25-nodes@4 | sonnet-5.5 | 2,662,310 | always inner | 299,431 | 10.11% |
| bm25-nodes@4 | opus-5.5 | 2,662,310 | always inner | 299,431 | 10.11% |
| bm25-nodes@4 | fable-5.2 | 1,570,220 | always inner | 225,776 | 12.57% |
| best passages | haiku-5.5 | 17,874,500 | whole up to 4,000 | 1,222,140 | 6.40% |
| best passages | sonnet-5.5 | 2,662,310 | share rule 0.8 | 315,251 | 10.59% |
| best passages | opus-5.5 | 2,662,310 | share rule 0.8 | 315,251 | 10.59% |
| best passages | fable-5.2 | 1,570,220 | share rule 0.8 | 236,249 | 13.08% |
| grep-2call | haiku-5.5 | 17,874,500 | always whole | 1,431,380 | 7.41% |
| grep-2call | sonnet-5.5 | 2,662,310 | always whole | 423,380 | 13.72% |
| grep-2call | opus-5.5 | 2,662,310 | always whole | 423,380 | 13.72% |
| grep-2call | fable-5.2 | 1,570,220 | always whole | 328,431 | 17.30% |

| Inner reader | Profile | Policy | Assumption | Excess on the read's cost | Excess on the session's cost |
| --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | haiku-5.5 | always whole | none | 25.93% | 1.55% |
| bm25-nodes@4 | haiku-5.5 | always inner | none | 0.00% | 0.00% |
| bm25-nodes@4 | haiku-5.5 | whole up to 1,200 | none | 0.00% | 0.00% |
| bm25-nodes@4 | haiku-5.5 | whole up to 4,000 | none | 0.45% | 0.03% |
| bm25-nodes@4 | haiku-5.5 | share rule 0.8 | none | 0.13% | 0.01% |
| bm25-nodes@4 | haiku-5.5 | per-regime pick | none | -2.36% | -0.14% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | told | -2.36% | -0.14% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | assumes 1 | 13.53% | 0.81% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | assumes 10 | 5.66% | 0.34% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | assumes 20 | 0.17% | 0.01% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | assumes 50 | -0.11% | -0.01% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | told | -2.80% | -0.17% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | assumes 1 | 14.15% | 0.85% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | assumes 10 | 2.67% | 0.16% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | assumes 20 | 0.86% | 0.05% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | assumes 50 | -0.13% | -0.01% |
| bm25-nodes@4 | sonnet-5.5 | always whole | none | 41.39% | 4.19% |
| bm25-nodes@4 | sonnet-5.5 | always inner | none | 0.00% | 0.00% |
| bm25-nodes@4 | sonnet-5.5 | whole up to 1,200 | none | 0.00% | 0.00% |
| bm25-nodes@4 | sonnet-5.5 | whole up to 4,000 | none | 1.68% | 0.17% |
| bm25-nodes@4 | sonnet-5.5 | share rule 0.8 | none | 0.21% | 0.02% |
| bm25-nodes@4 | sonnet-5.5 | per-regime pick | none | -0.10% | -0.01% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | told | 0.02% | 0.00% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | assumes 1 | 3.63% | 0.37% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | assumes 10 | 0.82% | 0.08% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | assumes 20 | 0.12% | 0.01% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | assumes 50 | -0.03% | 0.00% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | told | 0.02% | 0.00% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | assumes 1 | 3.18% | 0.32% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | assumes 10 | 1.28% | 0.13% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | assumes 20 | 0.34% | 0.03% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | assumes 50 | -0.02% | 0.00% |
| bm25-nodes@4 | opus-5.5 | always whole | none | 41.39% | 4.19% |
| bm25-nodes@4 | opus-5.5 | always inner | none | 0.00% | 0.00% |
| bm25-nodes@4 | opus-5.5 | whole up to 1,200 | none | 0.00% | 0.00% |
| bm25-nodes@4 | opus-5.5 | whole up to 4,000 | none | 1.68% | 0.17% |
| bm25-nodes@4 | opus-5.5 | share rule 0.8 | none | 0.21% | 0.02% |
| bm25-nodes@4 | opus-5.5 | per-regime pick | none | -0.10% | -0.01% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | told | 0.02% | 0.00% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | assumes 1 | 3.63% | 0.37% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | assumes 10 | 0.82% | 0.08% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | assumes 20 | 0.12% | 0.01% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | assumes 50 | -0.03% | 0.00% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | told | 0.02% | 0.00% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | assumes 1 | 3.18% | 0.32% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | assumes 10 | 1.28% | 0.13% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | assumes 20 | 0.34% | 0.03% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | assumes 50 | -0.02% | 0.00% |
| bm25-nodes@4 | fable-5.2 | always whole | none | 45.47% | 5.72% |
| bm25-nodes@4 | fable-5.2 | always inner | none | 0.00% | 0.00% |
| bm25-nodes@4 | fable-5.2 | whole up to 1,200 | none | 0.00% | 0.00% |
| bm25-nodes@4 | fable-5.2 | whole up to 4,000 | none | 1.99% | 0.25% |
| bm25-nodes@4 | fable-5.2 | share rule 0.8 | none | 0.23% | 0.03% |
| bm25-nodes@4 | fable-5.2 | per-regime pick | none | 0.00% | 0.00% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | told | 0.08% | 0.01% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | assumes 1 | 0.53% | 0.07% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | assumes 10 | 0.15% | 0.02% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | assumes 20 | 0.12% | 0.02% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | assumes 50 | -0.01% | 0.00% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | told | 0.15% | 0.02% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | assumes 1 | 1.09% | 0.14% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | assumes 10 | 0.21% | 0.03% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | assumes 20 | 0.20% | 0.03% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | assumes 50 | -0.04% | -0.01% |
| best passages | haiku-5.5 | always whole | none | 17.12% | 1.10% |
| best passages | haiku-5.5 | always inner | none | 0.40% | 0.03% |
| best passages | haiku-5.5 | whole up to 1,200 | none | 0.40% | 0.03% |
| best passages | haiku-5.5 | whole up to 4,000 | none | 0.00% | 0.00% |
| best passages | haiku-5.5 | share rule 0.8 | none | 0.31% | 0.02% |
| best passages | haiku-5.5 | per-regime pick | none | -4.72% | -0.30% |
| best passages | haiku-5.5 | break-even, blind | told | -4.65% | -0.30% |
| best passages | haiku-5.5 | break-even, blind | assumes 1 | 8.45% | 0.54% |
| best passages | haiku-5.5 | break-even, blind | assumes 10 | 6.45% | 0.41% |
| best passages | haiku-5.5 | break-even, blind | assumes 20 | 1.47% | 0.09% |
| best passages | haiku-5.5 | break-even, blind | assumes 50 | -0.16% | -0.01% |
| best passages | haiku-5.5 | tuned threshold | told | -4.51% | -0.29% |
| best passages | haiku-5.5 | tuned threshold | assumes 1 | 9.50% | 0.61% |
| best passages | haiku-5.5 | tuned threshold | assumes 10 | 6.89% | 0.44% |
| best passages | haiku-5.5 | tuned threshold | assumes 20 | 0.13% | 0.01% |
| best passages | haiku-5.5 | tuned threshold | assumes 50 | -0.37% | -0.02% |
| best passages | sonnet-5.5 | always whole | none | 34.30% | 3.63% |
| best passages | sonnet-5.5 | always inner | none | 0.05% | 0.00% |
| best passages | sonnet-5.5 | whole up to 1,200 | none | 0.05% | 0.00% |
| best passages | sonnet-5.5 | whole up to 4,000 | none | 1.20% | 0.13% |
| best passages | sonnet-5.5 | share rule 0.8 | none | 0.00% | 0.00% |
| best passages | sonnet-5.5 | per-regime pick | none | -0.43% | -0.05% |
| best passages | sonnet-5.5 | break-even, blind | told | -0.01% | 0.00% |
| best passages | sonnet-5.5 | break-even, blind | assumes 1 | 6.83% | 0.72% |
| best passages | sonnet-5.5 | break-even, blind | assumes 10 | 2.83% | 0.30% |
| best passages | sonnet-5.5 | break-even, blind | assumes 20 | 1.14% | 0.12% |
| best passages | sonnet-5.5 | break-even, blind | assumes 50 | -0.12% | -0.01% |
| best passages | sonnet-5.5 | tuned threshold | told | 0.14% | 0.01% |
| best passages | sonnet-5.5 | tuned threshold | assumes 1 | 7.57% | 0.80% |
| best passages | sonnet-5.5 | tuned threshold | assumes 10 | 3.01% | 0.32% |
| best passages | sonnet-5.5 | tuned threshold | assumes 20 | 1.60% | 0.17% |
| best passages | sonnet-5.5 | tuned threshold | assumes 50 | -0.15% | -0.02% |
| best passages | opus-5.5 | always whole | none | 34.30% | 3.63% |
| best passages | opus-5.5 | always inner | none | 0.05% | 0.00% |
| best passages | opus-5.5 | whole up to 1,200 | none | 0.05% | 0.00% |
| best passages | opus-5.5 | whole up to 4,000 | none | 1.20% | 0.13% |
| best passages | opus-5.5 | share rule 0.8 | none | 0.00% | 0.00% |
| best passages | opus-5.5 | per-regime pick | none | -0.43% | -0.05% |
| best passages | opus-5.5 | break-even, blind | told | -0.01% | 0.00% |
| best passages | opus-5.5 | break-even, blind | assumes 1 | 6.83% | 0.72% |
| best passages | opus-5.5 | break-even, blind | assumes 10 | 2.83% | 0.30% |
| best passages | opus-5.5 | break-even, blind | assumes 20 | 1.14% | 0.12% |
| best passages | opus-5.5 | break-even, blind | assumes 50 | -0.12% | -0.01% |
| best passages | opus-5.5 | tuned threshold | told | 0.14% | 0.01% |
| best passages | opus-5.5 | tuned threshold | assumes 1 | 7.57% | 0.80% |
| best passages | opus-5.5 | tuned threshold | assumes 10 | 3.01% | 0.32% |
| best passages | opus-5.5 | tuned threshold | assumes 20 | 1.60% | 0.17% |
| best passages | opus-5.5 | tuned threshold | assumes 50 | -0.15% | -0.02% |
| best passages | fable-5.2 | always whole | none | 39.02% | 5.10% |
| best passages | fable-5.2 | always inner | none | 0.04% | 0.00% |
| best passages | fable-5.2 | whole up to 1,200 | none | 0.04% | 0.00% |
| best passages | fable-5.2 | whole up to 4,000 | none | 1.60% | 0.21% |
| best passages | fable-5.2 | share rule 0.8 | none | 0.00% | 0.00% |
| best passages | fable-5.2 | per-regime pick | none | -0.05% | -0.01% |
| best passages | fable-5.2 | break-even, blind | told | 0.39% | 0.05% |
| best passages | fable-5.2 | break-even, blind | assumes 1 | 2.26% | 0.30% |
| best passages | fable-5.2 | break-even, blind | assumes 10 | 0.96% | 0.13% |
| best passages | fable-5.2 | break-even, blind | assumes 20 | 0.49% | 0.06% |
| best passages | fable-5.2 | break-even, blind | assumes 50 | -0.09% | -0.01% |
| best passages | fable-5.2 | tuned threshold | told | 0.46% | 0.06% |
| best passages | fable-5.2 | tuned threshold | assumes 1 | 2.46% | 0.32% |
| best passages | fable-5.2 | tuned threshold | assumes 10 | 1.12% | 0.15% |
| best passages | fable-5.2 | tuned threshold | assumes 20 | 0.76% | 0.10% |
| best passages | fable-5.2 | tuned threshold | assumes 50 | -0.02% | 0.00% |
| grep-2call | haiku-5.5 | always whole | none | 0.00% | 0.00% |
| grep-2call | haiku-5.5 | always inner | none | 57.35% | 4.25% |
| grep-2call | haiku-5.5 | whole up to 1,200 | none | 57.35% | 4.25% |
| grep-2call | haiku-5.5 | whole up to 4,000 | none | 47.81% | 3.54% |
| grep-2call | haiku-5.5 | share rule 0.8 | none | 46.47% | 3.45% |
| grep-2call | haiku-5.5 | per-regime pick | none | -1.87% | -0.14% |
| grep-2call | haiku-5.5 | break-even, blind | told | -2.25% | -0.17% |
| grep-2call | haiku-5.5 | break-even, blind | assumes 1 | -0.72% | -0.05% |
| grep-2call | haiku-5.5 | break-even, blind | assumes 10 | -1.31% | -0.10% |
| grep-2call | haiku-5.5 | break-even, blind | assumes 20 | -1.47% | -0.11% |
| grep-2call | haiku-5.5 | break-even, blind | assumes 50 | -1.78% | -0.13% |
| grep-2call | haiku-5.5 | tuned threshold | told | -2.01% | -0.15% |
| grep-2call | haiku-5.5 | tuned threshold | assumes 1 | -0.78% | -0.06% |
| grep-2call | haiku-5.5 | tuned threshold | assumes 10 | -1.18% | -0.09% |
| grep-2call | haiku-5.5 | tuned threshold | assumes 20 | -1.32% | -0.10% |
| grep-2call | haiku-5.5 | tuned threshold | assumes 50 | -1.72% | -0.13% |
| grep-2call | sonnet-5.5 | always whole | none | 0.00% | 0.00% |
| grep-2call | sonnet-5.5 | always inner | none | 20.83% | 2.86% |
| grep-2call | sonnet-5.5 | whole up to 1,200 | none | 20.83% | 2.86% |
| grep-2call | sonnet-5.5 | whole up to 4,000 | none | 15.93% | 2.19% |
| grep-2call | sonnet-5.5 | share rule 0.8 | none | 14.77% | 2.03% |
| grep-2call | sonnet-5.5 | per-regime pick | none | -4.26% | -0.58% |
| grep-2call | sonnet-5.5 | break-even, blind | told | -4.59% | -0.63% |
| grep-2call | sonnet-5.5 | break-even, blind | assumes 1 | -2.84% | -0.39% |
| grep-2call | sonnet-5.5 | break-even, blind | assumes 10 | -3.34% | -0.46% |
| grep-2call | sonnet-5.5 | break-even, blind | assumes 20 | -3.59% | -0.49% |
| grep-2call | sonnet-5.5 | break-even, blind | assumes 50 | -4.49% | -0.62% |
| grep-2call | sonnet-5.5 | tuned threshold | told | -4.62% | -0.63% |
| grep-2call | sonnet-5.5 | tuned threshold | assumes 1 | -2.78% | -0.38% |
| grep-2call | sonnet-5.5 | tuned threshold | assumes 10 | -3.22% | -0.44% |
| grep-2call | sonnet-5.5 | tuned threshold | assumes 20 | -3.59% | -0.49% |
| grep-2call | sonnet-5.5 | tuned threshold | assumes 50 | -4.27% | -0.59% |
| grep-2call | opus-5.5 | always whole | none | 0.00% | 0.00% |
| grep-2call | opus-5.5 | always inner | none | 20.83% | 2.86% |
| grep-2call | opus-5.5 | whole up to 1,200 | none | 20.83% | 2.86% |
| grep-2call | opus-5.5 | whole up to 4,000 | none | 15.93% | 2.19% |
| grep-2call | opus-5.5 | share rule 0.8 | none | 14.77% | 2.03% |
| grep-2call | opus-5.5 | per-regime pick | none | -4.26% | -0.58% |
| grep-2call | opus-5.5 | break-even, blind | told | -4.59% | -0.63% |
| grep-2call | opus-5.5 | break-even, blind | assumes 1 | -2.84% | -0.39% |
| grep-2call | opus-5.5 | break-even, blind | assumes 10 | -3.34% | -0.46% |
| grep-2call | opus-5.5 | break-even, blind | assumes 20 | -3.59% | -0.49% |
| grep-2call | opus-5.5 | break-even, blind | assumes 50 | -4.49% | -0.62% |
| grep-2call | opus-5.5 | tuned threshold | told | -4.62% | -0.63% |
| grep-2call | opus-5.5 | tuned threshold | assumes 1 | -2.78% | -0.38% |
| grep-2call | opus-5.5 | tuned threshold | assumes 10 | -3.22% | -0.44% |
| grep-2call | opus-5.5 | tuned threshold | assumes 20 | -3.59% | -0.49% |
| grep-2call | opus-5.5 | tuned threshold | assumes 50 | -4.27% | -0.59% |
| grep-2call | fable-5.2 | always whole | none | 0.00% | 0.00% |
| grep-2call | fable-5.2 | always inner | none | 12.60% | 2.18% |
| grep-2call | fable-5.2 | whole up to 1,200 | none | 12.60% | 2.18% |
| grep-2call | fable-5.2 | whole up to 4,000 | none | 8.74% | 1.51% |
| grep-2call | fable-5.2 | share rule 0.8 | none | 7.64% | 1.32% |
| grep-2call | fable-5.2 | per-regime pick | none | -4.14% | -0.72% |
| grep-2call | fable-5.2 | break-even, blind | told | -4.49% | -0.78% |
| grep-2call | fable-5.2 | break-even, blind | assumes 1 | -3.46% | -0.60% |
| grep-2call | fable-5.2 | break-even, blind | assumes 10 | -3.80% | -0.66% |
| grep-2call | fable-5.2 | break-even, blind | assumes 20 | -4.28% | -0.74% |
| grep-2call | fable-5.2 | break-even, blind | assumes 50 | -4.80% | -0.83% |
| grep-2call | fable-5.2 | tuned threshold | told | -4.50% | -0.78% |
| grep-2call | fable-5.2 | tuned threshold | assumes 1 | -3.42% | -0.59% |
| grep-2call | fable-5.2 | tuned threshold | assumes 10 | -3.78% | -0.65% |
| grep-2call | fable-5.2 | tuned threshold | assumes 20 | -4.38% | -0.76% |
| grep-2call | fable-5.2 | tuned threshold | assumes 50 | -4.83% | -0.84% |
