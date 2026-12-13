# ogbench excess on the read's cost and on the session's cost

This report reads session_length_summary.json alone (SHA-256 391f6e0cf5304878998bf85027bb59e49ed68ee9b55714b01a5647a873d05452). That file holds the session-length reports of the pilot's evaluation splits, which have been seen and on which the policies were designed, so this is exploratory. The data is not read again, and no model read or answered anything.

Every cost in ogbench is net of what the policies share: the ledger cost of the session with the read minus that of the same session with an empty read. So every excess elsewhere in ogbench is a share of the cost that depends on the read, not of what the session costs. This report sets a second yardstick beside it, the same difference as a share of the session's cost. In a setting (inner reader, profile and regime):

- The shared part is the ledger cost of the session with an empty read: the user message, one tool call, the answer and the T later calls, with the context read from the cache on every call. What the context cost to build is not in it.
- The best fixed cost is the smallest cost among the price-blind policies (always whole, always inner, whole up to 1,200, whole up to 4,000, share rule 0.8).
- The read share is the best fixed cost over the shared part plus the best fixed cost.
- The excess on the read's cost of a cost is that cost over the best fixed cost, minus 1. It is the excess of the rest of ogbench.
- The excess on the session's cost of a cost is that cost minus the best fixed cost, over the shared part plus the best fixed cost. It equals the excess on the read's cost times the read share.

Costs are predictions from the cost model at list prices, not metered bills. Both yardsticks describe one read with the rest of the session held fixed, so neither is a share of a bill, and a session has many reads. The values are computed from the costs as session_length_summary.json prints them, so a figure can differ in the last printed digit from one computed from the unrounded costs. Nothing here has a bar.

## Read share

Over all settings of a dataset and over those with each context size C: how many there are, and the smallest, the median and the largest read share. The setting of the largest of all is the first in order where it occurs.

### QASPER

The largest read share is at grep-2call, fable-5.2, C = 5,000, T = 1, a = 60.

| Settings | Count | Smallest | Median | Largest |
| --- | --- | --- | --- | --- |
| all | 324 | 3.7% | 22.8% | 74.4% |
| C = 5,000 | 108 | 17.5% | 39.3% | 74.4% |
| C = 50,000 | 108 | 8.2% | 19.3% | 59.5% |
| C = 150,000 | 108 | 3.7% | 10.5% | 39.7% |

### ConditionalQA

The largest read share is at grep-2call, fable-5.2, C = 5,000, T = 1, a = 60.

| Settings | Count | Smallest | Median | Largest |
| --- | --- | --- | --- | --- |
| all | 324 | 1.5% | 10.1% | 51.3% |
| C = 5,000 | 108 | 7.4% | 21.6% | 51.3% |
| C = 50,000 | 108 | 3.4% | 8.8% | 32.8% |
| C = 150,000 | 108 | 1.5% | 3.9% | 17.9% |

## Largest excess per policy

For each inner reader and policy, the largest excess over the inner reader's settings on each yardstick, and the setting where it occurs, the first in order when several tie. The two largest values of a policy can occur in different settings.

### QASPER

| Inner reader | Policy | Excess on the read's cost | Worst setting on the read's cost | Excess on the session's cost | Worst setting on the session's cost |
| --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 59.1% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | 38.4% | bm25-nodes@4, fable-5.2, C = 5,000, T = 1, a = 60 |
| bm25-nodes@4 | always inner | 26.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 4.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | whole up to 1,200 | 26.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 4.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | whole up to 4,000 | 22.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 3.6% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | share rule 0.8 | 26.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 4.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | tuned threshold | 0.6% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 10, a = 150 | 0.2% | bm25-nodes@4, fable-5.2, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | break-even | 1.8% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 1, a = 60 | 0.6% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 1, a = 400 |
| bm25-nodes@4 | break-even, binned q | 0.6% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 10, a = 400 | 0.2% | bm25-nodes@4, fable-5.2, C = 50,000, T = 1, a = 400 |
| bm25-nodes@4 | break-even, blind | 0.1% | bm25-nodes@4, sonnet-5.5, C = 50,000, T = 10, a = 400 | 0.0% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 1, a = 400 |
| bm25-nodes@4 | hindsight oracle | -2.4% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | -0.5% | bm25-nodes@4, fable-5.2, C = 5,000, T = 50, a = 60 |
| best passages | always whole | 51.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | 33.1% | best passages, fable-5.2, C = 5,000, T = 1, a = 60 |
| best passages | always inner | 51.8% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 8.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | whole up to 1,200 | 51.8% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 8.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | whole up to 4,000 | 44.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 7.1% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | share rule 0.8 | 51.8% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 8.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | tuned threshold | 3.0% | best passages, haiku-5.5, C = 50,000, T = 10, a = 400 | 0.9% | best passages, fable-5.2, C = 150,000, T = 1, a = 150 |
| best passages | break-even | 1.0% | best passages, haiku-5.5, C = 150,000, T = 50, a = 150 | 0.4% | best passages, sonnet-5.5, C = 50,000, T = 1, a = 150 |
| best passages | break-even, binned q | 1.6% | best passages, fable-5.2, C = 150,000, T = 1, a = 400 | 0.6% | best passages, fable-5.2, C = 150,000, T = 1, a = 400 |
| best passages | break-even, blind | 1.0% | best passages, sonnet-5.5, C = 50,000, T = 1, a = 400 | 0.4% | best passages, sonnet-5.5, C = 50,000, T = 1, a = 400 |
| best passages | hindsight oracle | -3.9% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | -0.8% | best passages, fable-5.2, C = 5,000, T = 50, a = 60 |
| grep-2call | always whole | 18.6% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 60 | 10.3% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | always inner | 243.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 39.0% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | whole up to 1,200 | 243.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 39.0% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | whole up to 4,000 | 210.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 33.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | share rule 0.8 | 198.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 31.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | tuned threshold | 1.7% | grep-2call, sonnet-5.5, C = 5,000, T = 50, a = 60 | 1.1% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 |
| grep-2call | break-even | 1.5% | grep-2call, haiku-5.5, C = 150,000, T = 10, a = 150 | 0.3% | grep-2call, sonnet-5.5, C = 150,000, T = 1, a = 150 |
| grep-2call | break-even, binned q | 0.5% | grep-2call, fable-5.2, C = 150,000, T = 10, a = 400 | 0.2% | grep-2call, sonnet-5.5, C = 50,000, T = 1, a = 400 |
| grep-2call | break-even, blind | 1.7% | grep-2call, sonnet-5.5, C = 5,000, T = 50, a = 60 | 0.8% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | hindsight oracle | -0.6% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | -0.1% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |

### ConditionalQA

| Inner reader | Policy | Excess on the read's cost | Worst setting on the read's cost | Excess on the session's cost | Worst setting on the session's cost |
| --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 39.3% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | 16.1% | bm25-nodes@4, fable-5.2, C = 5,000, T = 1, a = 60 |
| bm25-nodes@4 | always inner | 87.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 5.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | whole up to 1,200 | 82.7% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 4.9% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | whole up to 4,000 | 26.3% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 6.3% | bm25-nodes@4, fable-5.2, C = 5,000, T = 1, a = 60 |
| bm25-nodes@4 | share rule 0.8 | 78.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 4.7% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | tuned threshold | 0.9% | bm25-nodes@4, fable-5.2, C = 50,000, T = 50, a = 400 | 0.2% | bm25-nodes@4, fable-5.2, C = 50,000, T = 1, a = 150 |
| bm25-nodes@4 | break-even | 19.4% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 150 | 1.2% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 1, a = 400 |
| bm25-nodes@4 | break-even, binned q | 9.9% | bm25-nodes@4, fable-5.2, C = 150,000, T = 10, a = 400 | 1.1% | bm25-nodes@4, sonnet-5.5, C = 50,000, T = 1, a = 400 |
| bm25-nodes@4 | break-even, blind | 3.2% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 10, a = 60 | 0.3% | bm25-nodes@4, sonnet-5.5, C = 5,000, T = 1, a = 150 |
| bm25-nodes@4 | hindsight oracle | -4.3% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | -0.4% | bm25-nodes@4, fable-5.2, C = 5,000, T = 50, a = 60 |
| best passages | always whole | 8.2% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | 3.4% | best passages, fable-5.2, C = 5,000, T = 1, a = 60 |
| best passages | always inner | 398.2% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 23.7% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | whole up to 1,200 | 285.8% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 17.0% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | whole up to 4,000 | 68.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 4.1% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | share rule 0.8 | 336.7% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 20.0% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | tuned threshold | 4.1% | best passages, sonnet-5.5, C = 50,000, T = 50, a = 60 | 1.8% | best passages, fable-5.2, C = 5,000, T = 1, a = 150 |
| best passages | break-even | 1.8% | best passages, fable-5.2, C = 50,000, T = 10, a = 60 | 0.6% | best passages, haiku-5.5, C = 5,000, T = 1, a = 150 |
| best passages | break-even, binned q | 2.9% | best passages, sonnet-5.5, C = 50,000, T = 50, a = 60 | 1.2% | best passages, fable-5.2, C = 5,000, T = 1, a = 150 |
| best passages | break-even, blind | 3.4% | best passages, haiku-5.5, C = 50,000, T = 50, a = 60 | 1.4% | best passages, sonnet-5.5, C = 5,000, T = 1, a = 150 |
| best passages | hindsight oracle | -11.7% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | -0.3% | best passages, haiku-5.5, C = 150,000, T = 50, a = 400 |
| grep-2call | always whole | 7.8% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 60 | 2.2% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | always inner | 947.3% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 56.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | whole up to 1,200 | 711.1% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 42.3% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | whole up to 4,000 | 181.1% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 10.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | share rule 0.8 | 938.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 55.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | tuned threshold | 1.8% | grep-2call, sonnet-5.5, C = 5,000, T = 10, a = 60 | 0.9% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | break-even | 1.5% | grep-2call, sonnet-5.5, C = 5,000, T = 50, a = 60 | 0.2% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | break-even, binned q | 2.0% | grep-2call, sonnet-5.5, C = 5,000, T = 50, a = 60 | 0.2% | grep-2call, sonnet-5.5, C = 5,000, T = 50, a = 60 |
| grep-2call | break-even, blind | 2.4% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 | 1.2% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 |
| grep-2call | hindsight oracle | 0.0% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 150 | 0.0% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 150 |

## Reference setting

Each inner reader in the reference regime and profile of predict, at which the passage reader is chosen, when the blocks hold it: the shared part, the best fixed cost and the first price-blind policy that has it, the read share, and each policy's cost with its excess on each yardstick.

### QASPER

| Setting | Shared part | Best fixed cost | Best fixed policy | Read share |
| --- | --- | --- | --- | --- |
| bm25-nodes@4, sonnet-5.5, C = 50,000, T = 10, a = 150 | 40,222 | 8,805 | always inner | 18.0% |
| best passages, sonnet-5.5, C = 50,000, T = 10, a = 150 | 40,222 | 9,601 | always inner | 19.3% |
| grep-2call, sonnet-5.5, C = 50,000, T = 10, a = 150 | 40,222 | 12,239 | always whole | 23.3% |

| Inner reader | Policy | Cost | Excess on the read's cost | Excess on the session's cost |
| --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 12,239 | 39.0% | 7.0% |
| bm25-nodes@4 | always inner | 8,805 | 0.0% | 0.0% |
| bm25-nodes@4 | whole up to 1,200 | 8,805 | 0.0% | 0.0% |
| bm25-nodes@4 | whole up to 4,000 | 8,922 | 1.3% | 0.2% |
| bm25-nodes@4 | share rule 0.8 | 8,821 | 0.2% | 0.0% |
| bm25-nodes@4 | tuned threshold | 8,801 | 0.0% | 0.0% |
| bm25-nodes@4 | break-even | 8,858 | 0.6% | 0.1% |
| bm25-nodes@4 | break-even, binned q | 8,805 | 0.0% | 0.0% |
| bm25-nodes@4 | break-even, blind | 8,809 | 0.0% | 0.0% |
| bm25-nodes@4 | hindsight oracle | 7,506 | -14.8% | -2.6% |
| best passages | always whole | 12,239 | 27.5% | 5.3% |
| best passages | always inner | 9,601 | 0.0% | 0.0% |
| best passages | whole up to 1,200 | 9,601 | 0.0% | 0.0% |
| best passages | whole up to 4,000 | 9,640 | 0.4% | 0.1% |
| best passages | share rule 0.8 | 9,602 | 0.0% | 0.0% |
| best passages | tuned threshold | 9,613 | 0.1% | 0.0% |
| best passages | break-even | 9,646 | 0.5% | 0.1% |
| best passages | break-even, binned q | 9,609 | 0.1% | 0.0% |
| best passages | break-even, blind | 9,602 | 0.0% | 0.0% |
| best passages | hindsight oracle | 7,788 | -18.9% | -3.6% |
| grep-2call | always whole | 12,239 | 0.0% | 0.0% |
| grep-2call | always inner | 15,037 | 22.9% | 5.3% |
| grep-2call | whole up to 1,200 | 15,037 | 22.9% | 5.3% |
| grep-2call | whole up to 4,000 | 14,416 | 17.8% | 4.1% |
| grep-2call | share rule 0.8 | 14,066 | 14.9% | 3.5% |
| grep-2call | tuned threshold | 12,140 | -0.8% | -0.2% |
| grep-2call | break-even | 12,056 | -1.5% | -0.3% |
| grep-2call | break-even, binned q | 12,126 | -0.9% | -0.2% |
| grep-2call | break-even, blind | 12,140 | -0.8% | -0.2% |
| grep-2call | hindsight oracle | 10,683 | -12.7% | -3.0% |

### ConditionalQA

| Setting | Shared part | Best fixed cost | Best fixed policy | Read share |
| --- | --- | --- | --- | --- |
| bm25-nodes@4, sonnet-5.5, C = 50,000, T = 10, a = 150 | 40,222 | 3,531 | share rule 0.8 | 8.1% |
| best passages, sonnet-5.5, C = 50,000, T = 10, a = 150 | 40,222 | 4,061 | always whole | 9.2% |
| grep-2call, sonnet-5.5, C = 50,000, T = 10, a = 150 | 40,222 | 4,061 | always whole | 9.2% |

| Inner reader | Policy | Cost | Excess on the read's cost | Excess on the session's cost |
| --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 4,061 | 15.0% | 1.2% |
| bm25-nodes@4 | always inner | 3,602 | 2.0% | 0.2% |
| bm25-nodes@4 | whole up to 1,200 | 3,559 | 0.8% | 0.1% |
| bm25-nodes@4 | whole up to 4,000 | 3,629 | 2.8% | 0.2% |
| bm25-nodes@4 | share rule 0.8 | 3,531 | 0.0% | 0.0% |
| bm25-nodes@4 | tuned threshold | 3,546 | 0.4% | 0.0% |
| bm25-nodes@4 | break-even | 3,490 | -1.2% | -0.1% |
| bm25-nodes@4 | break-even, binned q | 3,508 | -0.7% | -0.1% |
| bm25-nodes@4 | break-even, blind | 3,588 | 1.6% | 0.1% |
| bm25-nodes@4 | hindsight oracle | 2,788 | -21.1% | -1.7% |
| best passages | always whole | 4,061 | 0.0% | 0.0% |
| best passages | always inner | 6,314 | 55.5% | 5.1% |
| best passages | whole up to 1,200 | 5,532 | 36.2% | 3.3% |
| best passages | whole up to 4,000 | 4,192 | 3.2% | 0.3% |
| best passages | share rule 0.8 | 5,885 | 44.9% | 4.1% |
| best passages | tuned threshold | 4,061 | 0.0% | 0.0% |
| best passages | break-even | 4,061 | 0.0% | 0.0% |
| best passages | break-even, binned q | 4,061 | 0.0% | 0.0% |
| best passages | break-even, blind | 4,061 | 0.0% | 0.0% |
| best passages | hindsight oracle | 3,316 | -18.3% | -1.7% |
| grep-2call | always whole | 4,061 | 0.0% | 0.0% |
| grep-2call | always inner | 9,520 | 134.4% | 12.3% |
| grep-2call | whole up to 1,200 | 8,054 | 98.3% | 9.0% |
| grep-2call | whole up to 4,000 | 4,855 | 19.6% | 1.8% |
| grep-2call | share rule 0.8 | 9,466 | 133.1% | 12.2% |
| grep-2call | tuned threshold | 4,061 | 0.0% | 0.0% |
| grep-2call | break-even | 4,061 | 0.0% | 0.0% |
| grep-2call | break-even, binned q | 4,061 | 0.0% | 0.0% |
| grep-2call | break-even, blind | 4,061 | 0.0% | 0.0% |
| grep-2call | hindsight oracle | 3,808 | -6.2% | -0.6% |

## Session length unknown on both yardsticks

From the session-length report: a variant is a policy the report covers, told the true number of later calls T (`told`) or assuming a value of T. Its cost in a setting is the block's cost of the policy when told, and the report's cost under the assumption otherwise. For each inner reader: the largest excess of each variant over the inner reader's settings on each yardstick, and the setting where it occurs, the first in order when several tie; and beside them those of each price-blind policy, which assumes nothing, as in the largest excess per policy.

### QASPER

| Inner reader | Policy | Assumption | Excess on the read's cost | Worst setting on the read's cost | Excess on the session's cost | Worst setting on the session's cost |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | break-even, blind | told | 0.1% | bm25-nodes@4, sonnet-5.5, C = 50,000, T = 10, a = 400 | 0.0% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 1, a = 400 |
| bm25-nodes@4 | break-even, blind | assumes 1 | 31.0% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 | 1.1% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 |
| bm25-nodes@4 | break-even, blind | assumes 10 | 18.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 150 | 0.7% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 150 |
| bm25-nodes@4 | break-even, blind | assumes 20 | 10.4% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 1.7% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | break-even, blind | assumes 50 | 25.8% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 4.1% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | tuned threshold | told | 0.6% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 10, a = 150 | 0.2% | bm25-nodes@4, fable-5.2, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | tuned threshold | assumes 1 | 31.7% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 | 1.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 |
| bm25-nodes@4 | tuned threshold | assumes 10 | 11.4% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 | 1.0% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | tuned threshold | assumes 20 | 13.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 60 | 2.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 60 |
| bm25-nodes@4 | tuned threshold | assumes 50 | 25.8% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 4.1% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | always whole | none | 59.1% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | 38.4% | bm25-nodes@4, fable-5.2, C = 5,000, T = 1, a = 60 |
| bm25-nodes@4 | always inner | none | 26.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 4.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | whole up to 1,200 | none | 26.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 4.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | whole up to 4,000 | none | 22.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 3.6% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | share rule 0.8 | none | 26.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 4.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | break-even, blind | told | 1.0% | best passages, sonnet-5.5, C = 50,000, T = 1, a = 400 | 0.4% | best passages, sonnet-5.5, C = 50,000, T = 1, a = 400 |
| best passages | break-even, blind | assumes 1 | 25.8% | best passages, haiku-5.5, C = 50,000, T = 50, a = 400 | 2.3% | best passages, haiku-5.5, C = 50,000, T = 50, a = 400 |
| best passages | break-even, blind | assumes 10 | 20.7% | best passages, haiku-5.5, C = 150,000, T = 50, a = 60 | 0.8% | best passages, haiku-5.5, C = 150,000, T = 50, a = 60 |
| best passages | break-even, blind | assumes 20 | 13.0% | best passages, haiku-5.5, C = 150,000, T = 50, a = 400 | 2.0% | best passages, haiku-5.5, C = 150,000, T = 1, a = 150 |
| best passages | break-even, blind | assumes 50 | 43.7% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 7.1% | best passages, haiku-5.5, C = 150,000, T = 1, a = 150 |
| best passages | tuned threshold | told | 3.0% | best passages, haiku-5.5, C = 50,000, T = 10, a = 400 | 0.9% | best passages, fable-5.2, C = 150,000, T = 1, a = 150 |
| best passages | tuned threshold | assumes 1 | 33.2% | best passages, haiku-5.5, C = 50,000, T = 50, a = 400 | 3.0% | best passages, haiku-5.5, C = 50,000, T = 50, a = 400 |
| best passages | tuned threshold | assumes 10 | 20.8% | best passages, haiku-5.5, C = 150,000, T = 50, a = 60 | 1.2% | best passages, haiku-5.5, C = 50,000, T = 50, a = 400 |
| best passages | tuned threshold | assumes 20 | 18.1% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 2.9% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | tuned threshold | assumes 50 | 41.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 6.7% | best passages, haiku-5.5, C = 150,000, T = 1, a = 60 |
| best passages | always whole | none | 51.0% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | 33.1% | best passages, fable-5.2, C = 5,000, T = 1, a = 60 |
| best passages | always inner | none | 51.8% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 8.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | whole up to 1,200 | none | 51.8% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 8.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | whole up to 4,000 | none | 44.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 7.1% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | share rule 0.8 | none | 51.8% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 8.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | break-even, blind | told | 1.7% | grep-2call, sonnet-5.5, C = 5,000, T = 50, a = 60 | 0.8% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | break-even, blind | assumes 1 | 10.3% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 | 3.0% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 |
| grep-2call | break-even, blind | assumes 10 | 4.2% | grep-2call, sonnet-5.5, C = 50,000, T = 50, a = 60 | 1.3% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 400 |
| grep-2call | break-even, blind | assumes 20 | 2.9% | grep-2call, sonnet-5.5, C = 50,000, T = 50, a = 60 | 1.4% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | break-even, blind | assumes 50 | 16.2% | grep-2call, haiku-5.5, C = 50,000, T = 1, a = 60 | 5.7% | grep-2call, haiku-5.5, C = 50,000, T = 1, a = 60 |
| grep-2call | tuned threshold | told | 1.7% | grep-2call, sonnet-5.5, C = 5,000, T = 50, a = 60 | 1.1% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 |
| grep-2call | tuned threshold | assumes 1 | 11.2% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 | 3.3% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 |
| grep-2call | tuned threshold | assumes 10 | 4.8% | grep-2call, fable-5.2, C = 50,000, T = 50, a = 60 | 1.0% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | tuned threshold | assumes 20 | 3.9% | grep-2call, haiku-5.5, C = 50,000, T = 50, a = 60 | 1.0% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | tuned threshold | assumes 50 | 20.4% | grep-2call, haiku-5.5, C = 50,000, T = 1, a = 60 | 7.2% | grep-2call, haiku-5.5, C = 50,000, T = 1, a = 60 |
| grep-2call | always whole | none | 18.6% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 60 | 10.3% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | always inner | none | 243.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 39.0% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | whole up to 1,200 | none | 243.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 39.0% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | whole up to 4,000 | none | 210.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 33.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | share rule 0.8 | none | 198.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 31.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |

### ConditionalQA

| Inner reader | Policy | Assumption | Excess on the read's cost | Worst setting on the read's cost | Excess on the session's cost | Worst setting on the session's cost |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | break-even, blind | told | 3.2% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 10, a = 60 | 0.3% | bm25-nodes@4, sonnet-5.5, C = 5,000, T = 1, a = 150 |
| bm25-nodes@4 | break-even, blind | assumes 1 | 17.4% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 50, a = 400 | 0.8% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 400 |
| bm25-nodes@4 | break-even, blind | assumes 10 | 10.0% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 | 0.5% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 1, a = 60 |
| bm25-nodes@4 | break-even, blind | assumes 20 | 10.9% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 60 | 1.1% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 1, a = 60 |
| bm25-nodes@4 | break-even, blind | assumes 50 | 29.9% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 60 | 2.3% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 1, a = 400 |
| bm25-nodes@4 | tuned threshold | told | 0.9% | bm25-nodes@4, fable-5.2, C = 50,000, T = 50, a = 400 | 0.2% | bm25-nodes@4, fable-5.2, C = 50,000, T = 1, a = 150 |
| bm25-nodes@4 | tuned threshold | assumes 1 | 17.4% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 50, a = 400 | 0.9% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 400 |
| bm25-nodes@4 | tuned threshold | assumes 10 | 10.0% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 | 0.5% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 1, a = 150 |
| bm25-nodes@4 | tuned threshold | assumes 20 | 22.3% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 150 | 1.4% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 150 |
| bm25-nodes@4 | tuned threshold | assumes 50 | 30.6% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 2.3% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 1, a = 400 |
| bm25-nodes@4 | always whole | none | 39.3% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | 16.1% | bm25-nodes@4, fable-5.2, C = 5,000, T = 1, a = 60 |
| bm25-nodes@4 | always inner | none | 87.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 5.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | whole up to 1,200 | none | 82.7% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 4.9% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | whole up to 4,000 | none | 26.3% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 6.3% | bm25-nodes@4, fable-5.2, C = 5,000, T = 1, a = 60 |
| bm25-nodes@4 | share rule 0.8 | none | 78.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 4.7% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | break-even, blind | told | 3.4% | best passages, haiku-5.5, C = 50,000, T = 50, a = 60 | 1.4% | best passages, sonnet-5.5, C = 5,000, T = 1, a = 150 |
| best passages | break-even, blind | assumes 1 | 7.1% | best passages, haiku-5.5, C = 5,000, T = 50, a = 150 | 1.4% | best passages, sonnet-5.5, C = 5,000, T = 1, a = 150 |
| best passages | break-even, blind | assumes 10 | 5.1% | best passages, haiku-5.5, C = 5,000, T = 50, a = 150 | 1.0% | best passages, fable-5.2, C = 5,000, T = 1, a = 150 |
| best passages | break-even, blind | assumes 20 | 4.9% | best passages, fable-5.2, C = 50,000, T = 50, a = 60 | 1.0% | best passages, fable-5.2, C = 5,000, T = 1, a = 150 |
| best passages | break-even, blind | assumes 50 | 3.4% | best passages, haiku-5.5, C = 50,000, T = 50, a = 60 | 0.6% | best passages, haiku-5.5, C = 5,000, T = 1, a = 150 |
| best passages | tuned threshold | told | 4.1% | best passages, sonnet-5.5, C = 50,000, T = 50, a = 60 | 1.8% | best passages, fable-5.2, C = 5,000, T = 1, a = 150 |
| best passages | tuned threshold | assumes 1 | 7.1% | best passages, haiku-5.5, C = 5,000, T = 50, a = 150 | 1.8% | best passages, fable-5.2, C = 5,000, T = 1, a = 150 |
| best passages | tuned threshold | assumes 10 | 4.9% | best passages, fable-5.2, C = 50,000, T = 50, a = 60 | 0.5% | best passages, haiku-5.5, C = 5,000, T = 50, a = 400 |
| best passages | tuned threshold | assumes 20 | 4.9% | best passages, fable-5.2, C = 50,000, T = 50, a = 60 | 0.5% | best passages, haiku-5.5, C = 5,000, T = 50, a = 400 |
| best passages | tuned threshold | assumes 50 | 4.1% | best passages, sonnet-5.5, C = 50,000, T = 50, a = 60 | 0.6% | best passages, haiku-5.5, C = 5,000, T = 1, a = 150 |
| best passages | always whole | none | 8.2% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | 3.4% | best passages, fable-5.2, C = 5,000, T = 1, a = 60 |
| best passages | always inner | none | 398.2% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 23.7% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | whole up to 1,200 | none | 285.8% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 17.0% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | whole up to 4,000 | none | 68.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 4.1% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | share rule 0.8 | none | 336.7% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 20.0% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | break-even, blind | told | 2.4% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 | 1.2% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 |
| grep-2call | break-even, blind | assumes 1 | 7.8% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 60 | 1.2% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 |
| grep-2call | break-even, blind | assumes 10 | 5.1% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 | 0.7% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 |
| grep-2call | break-even, blind | assumes 20 | 4.3% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 | 0.6% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 |
| grep-2call | break-even, blind | assumes 50 | 7.8% | grep-2call, haiku-5.5, C = 5,000, T = 1, a = 150 | 3.2% | grep-2call, haiku-5.5, C = 5,000, T = 1, a = 150 |
| grep-2call | tuned threshold | told | 1.8% | grep-2call, sonnet-5.5, C = 5,000, T = 10, a = 60 | 0.9% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | tuned threshold | assumes 1 | 7.8% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 60 | 1.0% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 60 |
| grep-2call | tuned threshold | assumes 10 | 5.1% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 | 0.7% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 |
| grep-2call | tuned threshold | assumes 20 | 4.5% | grep-2call, haiku-5.5, C = 5,000, T = 1, a = 150 | 1.9% | grep-2call, haiku-5.5, C = 5,000, T = 1, a = 150 |
| grep-2call | tuned threshold | assumes 50 | 7.8% | grep-2call, haiku-5.5, C = 5,000, T = 1, a = 150 | 3.2% | grep-2call, haiku-5.5, C = 5,000, T = 1, a = 150 |
| grep-2call | always whole | none | 7.8% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 60 | 2.2% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | always inner | none | 947.3% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 56.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | whole up to 1,200 | none | 711.1% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 42.3% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | whole up to 4,000 | none | 181.1% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 10.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | share rule 0.8 | none | 938.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 55.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |

## Mixed workload on both yardsticks

The session-length report's mixed workload asks every test question once in each regime, with one inner reader and profile, and a workload cost is a sum over the regimes of mean costs. The shared part of a workload is the sum of the shared parts of its settings, its best fixed cost is the workload cost of the best single fixed policy the report names, and its read share is the best fixed cost over the shared part plus the best fixed cost. The excess on each yardstick of each price-blind policy, of the per-regime pick (the cheapest price-blind policy of each regime, which needs to know the regime) and of each variant follows from its workload cost as in a setting.

### QASPER

| Inner reader | Profile | Shared part | Best single fixed policy | Best fixed cost | Read share |
| --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | haiku-5.5 | 17,874,500 | always inner | 1,183,750 | 6.21% |
| bm25-nodes@4 | sonnet-5.5 | 2,662,310 | always inner | 310,770 | 10.45% |
| bm25-nodes@4 | opus-5.5 | 2,662,310 | always inner | 310,770 | 10.45% |
| bm25-nodes@4 | fable-5.2 | 1,570,220 | always inner | 234,107 | 12.97% |
| best passages | haiku-5.5 | 17,874,500 | whole up to 4,000 | 1,311,290 | 6.83% |
| best passages | sonnet-5.5 | 2,662,310 | always inner | 339,686 | 11.32% |
| best passages | opus-5.5 | 2,662,310 | always inner | 339,686 | 11.32% |
| best passages | fable-5.2 | 1,570,220 | always inner | 254,227 | 13.93% |
| grep-2call | haiku-5.5 | 17,874,500 | always whole | 1,446,660 | 7.49% |
| grep-2call | sonnet-5.5 | 2,662,310 | always whole | 428,018 | 13.85% |
| grep-2call | opus-5.5 | 2,662,310 | always whole | 428,018 | 13.85% |
| grep-2call | fable-5.2 | 1,570,220 | always whole | 332,029 | 17.45% |

| Inner reader | Profile | Policy | Assumption | Excess on the read's cost | Excess on the session's cost |
| --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | haiku-5.5 | always whole | none | 22.21% | 1.38% |
| bm25-nodes@4 | haiku-5.5 | always inner | none | 0.00% | 0.00% |
| bm25-nodes@4 | haiku-5.5 | whole up to 1,200 | none | 0.00% | 0.00% |
| bm25-nodes@4 | haiku-5.5 | whole up to 4,000 | none | 0.06% | 0.00% |
| bm25-nodes@4 | haiku-5.5 | share rule 0.8 | none | 0.12% | 0.01% |
| bm25-nodes@4 | haiku-5.5 | per-regime pick | none | -2.92% | -0.18% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | told | -3.32% | -0.21% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | assumes 1 | 9.67% | 0.60% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | assumes 10 | 4.48% | 0.28% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | assumes 20 | -0.75% | -0.05% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | assumes 50 | -0.12% | -0.01% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | told | -3.66% | -0.23% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | assumes 1 | 10.03% | 0.62% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | assumes 10 | 1.38% | 0.09% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | assumes 20 | -0.43% | -0.03% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | assumes 50 | -0.09% | -0.01% |
| bm25-nodes@4 | sonnet-5.5 | always whole | none | 37.73% | 3.94% |
| bm25-nodes@4 | sonnet-5.5 | always inner | none | 0.00% | 0.00% |
| bm25-nodes@4 | sonnet-5.5 | whole up to 1,200 | none | 0.00% | 0.00% |
| bm25-nodes@4 | sonnet-5.5 | whole up to 4,000 | none | 1.23% | 0.13% |
| bm25-nodes@4 | sonnet-5.5 | share rule 0.8 | none | 0.18% | 0.02% |
| bm25-nodes@4 | sonnet-5.5 | per-regime pick | none | -0.15% | -0.02% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | told | -0.31% | -0.03% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | assumes 1 | 2.74% | 0.29% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | assumes 10 | 0.33% | 0.03% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | assumes 20 | -0.12% | -0.01% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | assumes 50 | -0.04% | 0.00% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | told | -0.30% | -0.03% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | assumes 1 | 2.33% | 0.24% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | assumes 10 | 0.62% | 0.06% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | assumes 20 | 0.03% | 0.00% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | assumes 50 | -0.02% | 0.00% |
| bm25-nodes@4 | opus-5.5 | always whole | none | 37.73% | 3.94% |
| bm25-nodes@4 | opus-5.5 | always inner | none | 0.00% | 0.00% |
| bm25-nodes@4 | opus-5.5 | whole up to 1,200 | none | 0.00% | 0.00% |
| bm25-nodes@4 | opus-5.5 | whole up to 4,000 | none | 1.23% | 0.13% |
| bm25-nodes@4 | opus-5.5 | share rule 0.8 | none | 0.18% | 0.02% |
| bm25-nodes@4 | opus-5.5 | per-regime pick | none | -0.15% | -0.02% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | told | -0.31% | -0.03% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | assumes 1 | 2.74% | 0.29% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | assumes 10 | 0.33% | 0.03% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | assumes 20 | -0.12% | -0.01% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | assumes 50 | -0.04% | 0.00% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | told | -0.30% | -0.03% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | assumes 1 | 2.33% | 0.24% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | assumes 10 | 0.62% | 0.06% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | assumes 20 | 0.03% | 0.00% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | assumes 50 | -0.02% | 0.00% |
| bm25-nodes@4 | fable-5.2 | always whole | none | 41.83% | 5.43% |
| bm25-nodes@4 | fable-5.2 | always inner | none | 0.00% | 0.00% |
| bm25-nodes@4 | fable-5.2 | whole up to 1,200 | none | 0.00% | 0.00% |
| bm25-nodes@4 | fable-5.2 | whole up to 4,000 | none | 1.53% | 0.20% |
| bm25-nodes@4 | fable-5.2 | share rule 0.8 | none | 0.19% | 0.02% |
| bm25-nodes@4 | fable-5.2 | per-regime pick | none | -0.01% | 0.00% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | told | -0.05% | -0.01% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | assumes 1 | 0.19% | 0.02% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | assumes 10 | 0.02% | 0.00% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | assumes 20 | 0.00% | 0.00% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | assumes 50 | -0.01% | 0.00% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | told | 0.03% | 0.00% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | assumes 1 | 0.68% | 0.09% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | assumes 10 | 0.11% | 0.01% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | assumes 20 | 0.08% | 0.01% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | assumes 50 | -0.03% | 0.00% |
| best passages | haiku-5.5 | always whole | none | 10.32% | 0.71% |
| best passages | haiku-5.5 | always inner | none | 1.21% | 0.08% |
| best passages | haiku-5.5 | whole up to 1,200 | none | 1.21% | 0.08% |
| best passages | haiku-5.5 | whole up to 4,000 | none | 0.00% | 0.00% |
| best passages | haiku-5.5 | share rule 0.8 | none | 1.23% | 0.08% |
| best passages | haiku-5.5 | per-regime pick | none | -6.34% | -0.43% |
| best passages | haiku-5.5 | break-even, blind | told | -6.42% | -0.44% |
| best passages | haiku-5.5 | break-even, blind | assumes 1 | 3.25% | 0.22% |
| best passages | haiku-5.5 | break-even, blind | assumes 10 | 1.36% | 0.09% |
| best passages | haiku-5.5 | break-even, blind | assumes 20 | -0.44% | -0.03% |
| best passages | haiku-5.5 | break-even, blind | assumes 50 | 0.48% | 0.03% |
| best passages | haiku-5.5 | tuned threshold | told | -6.47% | -0.44% |
| best passages | haiku-5.5 | tuned threshold | assumes 1 | 4.02% | 0.27% |
| best passages | haiku-5.5 | tuned threshold | assumes 10 | 1.59% | 0.11% |
| best passages | haiku-5.5 | tuned threshold | assumes 20 | -1.78% | -0.12% |
| best passages | haiku-5.5 | tuned threshold | assumes 50 | 0.01% | 0.00% |
| best passages | sonnet-5.5 | always whole | none | 26.00% | 2.94% |
| best passages | sonnet-5.5 | always inner | none | 0.00% | 0.00% |
| best passages | sonnet-5.5 | whole up to 1,200 | none | 0.00% | 0.00% |
| best passages | sonnet-5.5 | whole up to 4,000 | none | 0.28% | 0.03% |
| best passages | sonnet-5.5 | share rule 0.8 | none | 0.02% | 0.00% |
| best passages | sonnet-5.5 | per-regime pick | none | -1.11% | -0.13% |
| best passages | sonnet-5.5 | break-even, blind | told | -1.17% | -0.13% |
| best passages | sonnet-5.5 | break-even, blind | assumes 1 | 3.71% | 0.42% |
| best passages | sonnet-5.5 | break-even, blind | assumes 10 | 1.00% | 0.11% |
| best passages | sonnet-5.5 | break-even, blind | assumes 20 | -0.37% | -0.04% |
| best passages | sonnet-5.5 | break-even, blind | assumes 50 | -0.17% | -0.02% |
| best passages | sonnet-5.5 | tuned threshold | told | -1.22% | -0.14% |
| best passages | sonnet-5.5 | tuned threshold | assumes 1 | 4.06% | 0.46% |
| best passages | sonnet-5.5 | tuned threshold | assumes 10 | 0.93% | 0.10% |
| best passages | sonnet-5.5 | tuned threshold | assumes 20 | 0.17% | 0.02% |
| best passages | sonnet-5.5 | tuned threshold | assumes 50 | -0.33% | -0.04% |
| best passages | opus-5.5 | always whole | none | 26.00% | 2.94% |
| best passages | opus-5.5 | always inner | none | 0.00% | 0.00% |
| best passages | opus-5.5 | whole up to 1,200 | none | 0.00% | 0.00% |
| best passages | opus-5.5 | whole up to 4,000 | none | 0.28% | 0.03% |
| best passages | opus-5.5 | share rule 0.8 | none | 0.02% | 0.00% |
| best passages | opus-5.5 | per-regime pick | none | -1.11% | -0.13% |
| best passages | opus-5.5 | break-even, blind | told | -1.17% | -0.13% |
| best passages | opus-5.5 | break-even, blind | assumes 1 | 3.71% | 0.42% |
| best passages | opus-5.5 | break-even, blind | assumes 10 | 1.00% | 0.11% |
| best passages | opus-5.5 | break-even, blind | assumes 20 | -0.37% | -0.04% |
| best passages | opus-5.5 | break-even, blind | assumes 50 | -0.17% | -0.02% |
| best passages | opus-5.5 | tuned threshold | told | -1.22% | -0.14% |
| best passages | opus-5.5 | tuned threshold | assumes 1 | 4.06% | 0.46% |
| best passages | opus-5.5 | tuned threshold | assumes 10 | 0.93% | 0.10% |
| best passages | opus-5.5 | tuned threshold | assumes 20 | 0.17% | 0.02% |
| best passages | opus-5.5 | tuned threshold | assumes 50 | -0.33% | -0.04% |
| best passages | fable-5.2 | always whole | none | 30.60% | 4.26% |
| best passages | fable-5.2 | always inner | none | 0.00% | 0.00% |
| best passages | fable-5.2 | whole up to 1,200 | none | 0.00% | 0.00% |
| best passages | fable-5.2 | whole up to 4,000 | none | 0.67% | 0.09% |
| best passages | fable-5.2 | share rule 0.8 | none | 0.02% | 0.00% |
| best passages | fable-5.2 | per-regime pick | none | -0.21% | -0.03% |
| best passages | fable-5.2 | break-even, blind | told | -0.18% | -0.02% |
| best passages | fable-5.2 | break-even, blind | assumes 1 | 1.00% | 0.14% |
| best passages | fable-5.2 | break-even, blind | assumes 10 | 0.09% | 0.01% |
| best passages | fable-5.2 | break-even, blind | assumes 20 | -0.06% | -0.01% |
| best passages | fable-5.2 | break-even, blind | assumes 50 | -0.06% | -0.01% |
| best passages | fable-5.2 | tuned threshold | told | -0.15% | -0.02% |
| best passages | fable-5.2 | tuned threshold | assumes 1 | 1.13% | 0.16% |
| best passages | fable-5.2 | tuned threshold | assumes 10 | 0.22% | 0.03% |
| best passages | fable-5.2 | tuned threshold | assumes 20 | 0.22% | 0.03% |
| best passages | fable-5.2 | tuned threshold | assumes 50 | -0.11% | -0.02% |
| grep-2call | haiku-5.5 | always whole | none | 0.00% | 0.00% |
| grep-2call | haiku-5.5 | always inner | none | 62.85% | 4.71% |
| grep-2call | haiku-5.5 | whole up to 1,200 | none | 62.85% | 4.71% |
| grep-2call | haiku-5.5 | whole up to 4,000 | none | 52.80% | 3.95% |
| grep-2call | haiku-5.5 | share rule 0.8 | none | 48.28% | 3.62% |
| grep-2call | haiku-5.5 | per-regime pick | none | -1.40% | -0.10% |
| grep-2call | haiku-5.5 | break-even, blind | told | -1.78% | -0.13% |
| grep-2call | haiku-5.5 | break-even, blind | assumes 1 | -0.81% | -0.06% |
| grep-2call | haiku-5.5 | break-even, blind | assumes 10 | -1.16% | -0.09% |
| grep-2call | haiku-5.5 | break-even, blind | assumes 20 | -0.75% | -0.06% |
| grep-2call | haiku-5.5 | break-even, blind | assumes 50 | -0.93% | -0.07% |
| grep-2call | haiku-5.5 | tuned threshold | told | -1.58% | -0.12% |
| grep-2call | haiku-5.5 | tuned threshold | assumes 1 | -0.68% | -0.05% |
| grep-2call | haiku-5.5 | tuned threshold | assumes 10 | -1.05% | -0.08% |
| grep-2call | haiku-5.5 | tuned threshold | assumes 20 | -1.08% | -0.08% |
| grep-2call | haiku-5.5 | tuned threshold | assumes 50 | -0.96% | -0.07% |
| grep-2call | sonnet-5.5 | always whole | none | 0.00% | 0.00% |
| grep-2call | sonnet-5.5 | always inner | none | 25.62% | 3.55% |
| grep-2call | sonnet-5.5 | whole up to 1,200 | none | 25.62% | 3.55% |
| grep-2call | sonnet-5.5 | whole up to 4,000 | none | 20.19% | 2.80% |
| grep-2call | sonnet-5.5 | share rule 0.8 | none | 17.23% | 2.39% |
| grep-2call | sonnet-5.5 | per-regime pick | none | -3.08% | -0.43% |
| grep-2call | sonnet-5.5 | break-even, blind | told | -3.44% | -0.48% |
| grep-2call | sonnet-5.5 | break-even, blind | assumes 1 | -2.24% | -0.31% |
| grep-2call | sonnet-5.5 | break-even, blind | assumes 10 | -2.67% | -0.37% |
| grep-2call | sonnet-5.5 | break-even, blind | assumes 20 | -3.10% | -0.43% |
| grep-2call | sonnet-5.5 | break-even, blind | assumes 50 | -2.86% | -0.40% |
| grep-2call | sonnet-5.5 | tuned threshold | told | -3.79% | -0.52% |
| grep-2call | sonnet-5.5 | tuned threshold | assumes 1 | -2.38% | -0.33% |
| grep-2call | sonnet-5.5 | tuned threshold | assumes 10 | -2.93% | -0.41% |
| grep-2call | sonnet-5.5 | tuned threshold | assumes 20 | -3.03% | -0.42% |
| grep-2call | sonnet-5.5 | tuned threshold | assumes 50 | -3.00% | -0.42% |
| grep-2call | opus-5.5 | always whole | none | 0.00% | 0.00% |
| grep-2call | opus-5.5 | always inner | none | 25.62% | 3.55% |
| grep-2call | opus-5.5 | whole up to 1,200 | none | 25.62% | 3.55% |
| grep-2call | opus-5.5 | whole up to 4,000 | none | 20.19% | 2.80% |
| grep-2call | opus-5.5 | share rule 0.8 | none | 17.23% | 2.39% |
| grep-2call | opus-5.5 | per-regime pick | none | -3.08% | -0.43% |
| grep-2call | opus-5.5 | break-even, blind | told | -3.44% | -0.48% |
| grep-2call | opus-5.5 | break-even, blind | assumes 1 | -2.24% | -0.31% |
| grep-2call | opus-5.5 | break-even, blind | assumes 10 | -2.67% | -0.37% |
| grep-2call | opus-5.5 | break-even, blind | assumes 20 | -3.10% | -0.43% |
| grep-2call | opus-5.5 | break-even, blind | assumes 50 | -2.86% | -0.40% |
| grep-2call | opus-5.5 | tuned threshold | told | -3.79% | -0.52% |
| grep-2call | opus-5.5 | tuned threshold | assumes 1 | -2.38% | -0.33% |
| grep-2call | opus-5.5 | tuned threshold | assumes 10 | -2.93% | -0.41% |
| grep-2call | opus-5.5 | tuned threshold | assumes 20 | -3.03% | -0.42% |
| grep-2call | opus-5.5 | tuned threshold | assumes 50 | -3.00% | -0.42% |
| grep-2call | fable-5.2 | always whole | none | 0.00% | 0.00% |
| grep-2call | fable-5.2 | always inner | none | 17.20% | 3.00% |
| grep-2call | fable-5.2 | whole up to 1,200 | none | 17.20% | 3.00% |
| grep-2call | fable-5.2 | whole up to 4,000 | none | 12.80% | 2.23% |
| grep-2call | fable-5.2 | share rule 0.8 | none | 10.21% | 1.78% |
| grep-2call | fable-5.2 | per-regime pick | none | -3.04% | -0.53% |
| grep-2call | fable-5.2 | break-even, blind | told | -3.69% | -0.64% |
| grep-2call | fable-5.2 | break-even, blind | assumes 1 | -3.03% | -0.53% |
| grep-2call | fable-5.2 | break-even, blind | assumes 10 | -3.22% | -0.56% |
| grep-2call | fable-5.2 | break-even, blind | assumes 20 | -3.43% | -0.60% |
| grep-2call | fable-5.2 | break-even, blind | assumes 50 | -3.71% | -0.65% |
| grep-2call | fable-5.2 | tuned threshold | told | -3.78% | -0.66% |
| grep-2call | fable-5.2 | tuned threshold | assumes 1 | -3.04% | -0.53% |
| grep-2call | fable-5.2 | tuned threshold | assumes 10 | -3.09% | -0.54% |
| grep-2call | fable-5.2 | tuned threshold | assumes 20 | -3.55% | -0.62% |
| grep-2call | fable-5.2 | tuned threshold | assumes 50 | -3.83% | -0.67% |

### ConditionalQA

| Inner reader | Profile | Shared part | Best single fixed policy | Best fixed cost | Read share |
| --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | haiku-5.5 | 17,874,500 | whole up to 4,000 | 461,227 | 2.52% |
| bm25-nodes@4 | sonnet-5.5 | 2,662,310 | share rule 0.8 | 125,191 | 4.49% |
| bm25-nodes@4 | opus-5.5 | 2,662,310 | share rule 0.8 | 125,191 | 4.49% |
| bm25-nodes@4 | fable-5.2 | 1,570,220 | share rule 0.8 | 93,316 | 5.61% |
| best passages | haiku-5.5 | 17,874,500 | always whole | 480,000 | 2.62% |
| best passages | sonnet-5.5 | 2,662,310 | always whole | 142,016 | 5.06% |
| best passages | opus-5.5 | 2,662,310 | always whole | 142,016 | 5.06% |
| best passages | fable-5.2 | 1,570,220 | always whole | 110,167 | 6.56% |
| grep-2call | haiku-5.5 | 17,874,500 | always whole | 480,000 | 2.62% |
| grep-2call | sonnet-5.5 | 2,662,310 | always whole | 142,016 | 5.06% |
| grep-2call | opus-5.5 | 2,662,310 | always whole | 142,016 | 5.06% |
| grep-2call | fable-5.2 | 1,570,220 | always whole | 110,167 | 6.56% |

| Inner reader | Profile | Policy | Assumption | Excess on the read's cost | Excess on the session's cost |
| --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | haiku-5.5 | always whole | none | 4.07% | 0.10% |
| bm25-nodes@4 | haiku-5.5 | always inner | none | 10.95% | 0.28% |
| bm25-nodes@4 | haiku-5.5 | whole up to 1,200 | none | 9.18% | 0.23% |
| bm25-nodes@4 | haiku-5.5 | whole up to 4,000 | none | 0.00% | 0.00% |
| bm25-nodes@4 | haiku-5.5 | share rule 0.8 | none | 7.82% | 0.20% |
| bm25-nodes@4 | haiku-5.5 | per-regime pick | none | -5.57% | -0.14% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | told | -5.88% | -0.15% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | assumes 1 | -0.36% | -0.01% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | assumes 10 | -1.20% | -0.03% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | assumes 20 | -1.80% | -0.05% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | assumes 50 | -1.24% | -0.03% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | told | -5.89% | -0.15% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | assumes 1 | -0.49% | -0.01% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | assumes 10 | -1.20% | -0.03% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | assumes 20 | -2.32% | -0.06% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | assumes 50 | -1.33% | -0.03% |
| bm25-nodes@4 | sonnet-5.5 | always whole | none | 13.44% | 0.60% |
| bm25-nodes@4 | sonnet-5.5 | always inner | none | 2.07% | 0.09% |
| bm25-nodes@4 | sonnet-5.5 | whole up to 1,200 | none | 0.81% | 0.04% |
| bm25-nodes@4 | sonnet-5.5 | whole up to 4,000 | none | 1.92% | 0.09% |
| bm25-nodes@4 | sonnet-5.5 | share rule 0.8 | none | 0.00% | 0.00% |
| bm25-nodes@4 | sonnet-5.5 | per-regime pick | none | -3.62% | -0.16% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | told | -3.22% | -0.14% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | assumes 1 | 0.01% | 0.00% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | assumes 10 | -1.03% | -0.05% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | assumes 20 | -2.19% | -0.10% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | assumes 50 | -2.04% | -0.09% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | told | -3.58% | -0.16% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | assumes 1 | -0.20% | -0.01% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | assumes 10 | -2.19% | -0.10% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | assumes 20 | -2.73% | -0.12% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | assumes 50 | -2.17% | -0.10% |
| bm25-nodes@4 | opus-5.5 | always whole | none | 13.44% | 0.60% |
| bm25-nodes@4 | opus-5.5 | always inner | none | 2.07% | 0.09% |
| bm25-nodes@4 | opus-5.5 | whole up to 1,200 | none | 0.81% | 0.04% |
| bm25-nodes@4 | opus-5.5 | whole up to 4,000 | none | 1.92% | 0.09% |
| bm25-nodes@4 | opus-5.5 | share rule 0.8 | none | 0.00% | 0.00% |
| bm25-nodes@4 | opus-5.5 | per-regime pick | none | -3.62% | -0.16% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | told | -3.22% | -0.14% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | assumes 1 | 0.01% | 0.00% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | assumes 10 | -1.03% | -0.05% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | assumes 20 | -2.19% | -0.10% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | assumes 50 | -2.04% | -0.09% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | told | -3.58% | -0.16% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | assumes 1 | -0.20% | -0.01% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | assumes 10 | -2.19% | -0.10% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | assumes 20 | -2.73% | -0.12% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | assumes 50 | -2.17% | -0.10% |
| bm25-nodes@4 | fable-5.2 | always whole | none | 18.06% | 1.01% |
| bm25-nodes@4 | fable-5.2 | always inner | none | 1.84% | 0.10% |
| bm25-nodes@4 | fable-5.2 | whole up to 1,200 | none | 0.69% | 0.04% |
| bm25-nodes@4 | fable-5.2 | whole up to 4,000 | none | 4.43% | 0.25% |
| bm25-nodes@4 | fable-5.2 | share rule 0.8 | none | 0.00% | 0.00% |
| bm25-nodes@4 | fable-5.2 | per-regime pick | none | -1.29% | -0.07% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | told | -1.16% | -0.07% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | assumes 1 | 0.13% | 0.01% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | assumes 10 | -0.54% | -0.03% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | assumes 20 | -0.82% | -0.05% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | assumes 50 | -0.59% | -0.03% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | told | -1.24% | -0.07% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | assumes 1 | -0.61% | -0.03% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | assumes 10 | -0.76% | -0.04% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | assumes 20 | -1.03% | -0.06% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | assumes 50 | -0.72% | -0.04% |
| best passages | haiku-5.5 | always whole | none | 0.00% | 0.00% |
| best passages | haiku-5.5 | always inner | none | 117.87% | 3.08% |
| best passages | haiku-5.5 | whole up to 1,200 | none | 81.65% | 2.14% |
| best passages | haiku-5.5 | whole up to 4,000 | none | 15.08% | 0.39% |
| best passages | haiku-5.5 | share rule 0.8 | none | 98.04% | 2.56% |
| best passages | haiku-5.5 | per-regime pick | none | -0.87% | -0.02% |
| best passages | haiku-5.5 | break-even, blind | told | -0.54% | -0.01% |
| best passages | haiku-5.5 | break-even, blind | assumes 1 | -0.09% | 0.00% |
| best passages | haiku-5.5 | break-even, blind | assumes 10 | -0.38% | -0.01% |
| best passages | haiku-5.5 | break-even, blind | assumes 20 | -0.54% | -0.01% |
| best passages | haiku-5.5 | break-even, blind | assumes 50 | -0.59% | -0.02% |
| best passages | haiku-5.5 | tuned threshold | told | -0.55% | -0.01% |
| best passages | haiku-5.5 | tuned threshold | assumes 1 | -0.28% | -0.01% |
| best passages | haiku-5.5 | tuned threshold | assumes 10 | -0.56% | -0.01% |
| best passages | haiku-5.5 | tuned threshold | assumes 20 | -0.56% | -0.01% |
| best passages | haiku-5.5 | tuned threshold | assumes 50 | -0.53% | -0.01% |
| best passages | sonnet-5.5 | always whole | none | 0.00% | 0.00% |
| best passages | sonnet-5.5 | always inner | none | 60.01% | 3.04% |
| best passages | sonnet-5.5 | whole up to 1,200 | none | 39.51% | 2.00% |
| best passages | sonnet-5.5 | whole up to 4,000 | none | 4.10% | 0.21% |
| best passages | sonnet-5.5 | share rule 0.8 | none | 48.79% | 2.47% |
| best passages | sonnet-5.5 | per-regime pick | none | -1.91% | -0.10% |
| best passages | sonnet-5.5 | break-even, blind | told | -1.19% | -0.06% |
| best passages | sonnet-5.5 | break-even, blind | assumes 1 | -0.63% | -0.03% |
| best passages | sonnet-5.5 | break-even, blind | assumes 10 | -0.90% | -0.05% |
| best passages | sonnet-5.5 | break-even, blind | assumes 20 | -0.90% | -0.05% |
| best passages | sonnet-5.5 | break-even, blind | assumes 50 | -1.33% | -0.07% |
| best passages | sonnet-5.5 | tuned threshold | told | -1.23% | -0.06% |
| best passages | sonnet-5.5 | tuned threshold | assumes 1 | -0.76% | -0.04% |
| best passages | sonnet-5.5 | tuned threshold | assumes 10 | -1.25% | -0.06% |
| best passages | sonnet-5.5 | tuned threshold | assumes 20 | -1.25% | -0.06% |
| best passages | sonnet-5.5 | tuned threshold | assumes 50 | -1.28% | -0.06% |
| best passages | opus-5.5 | always whole | none | 0.00% | 0.00% |
| best passages | opus-5.5 | always inner | none | 60.01% | 3.04% |
| best passages | opus-5.5 | whole up to 1,200 | none | 39.51% | 2.00% |
| best passages | opus-5.5 | whole up to 4,000 | none | 4.10% | 0.21% |
| best passages | opus-5.5 | share rule 0.8 | none | 48.79% | 2.47% |
| best passages | opus-5.5 | per-regime pick | none | -1.91% | -0.10% |
| best passages | opus-5.5 | break-even, blind | told | -1.19% | -0.06% |
| best passages | opus-5.5 | break-even, blind | assumes 1 | -0.63% | -0.03% |
| best passages | opus-5.5 | break-even, blind | assumes 10 | -0.90% | -0.05% |
| best passages | opus-5.5 | break-even, blind | assumes 20 | -0.90% | -0.05% |
| best passages | opus-5.5 | break-even, blind | assumes 50 | -1.33% | -0.07% |
| best passages | opus-5.5 | tuned threshold | told | -1.23% | -0.06% |
| best passages | opus-5.5 | tuned threshold | assumes 1 | -0.76% | -0.04% |
| best passages | opus-5.5 | tuned threshold | assumes 10 | -1.25% | -0.06% |
| best passages | opus-5.5 | tuned threshold | assumes 20 | -1.25% | -0.06% |
| best passages | opus-5.5 | tuned threshold | assumes 50 | -1.28% | -0.06% |
| best passages | fable-5.2 | always whole | none | 0.00% | 0.00% |
| best passages | fable-5.2 | always inner | none | 47.14% | 3.09% |
| best passages | fable-5.2 | whole up to 1,200 | none | 30.13% | 1.98% |
| best passages | fable-5.2 | whole up to 4,000 | none | 1.65% | 0.11% |
| best passages | fable-5.2 | share rule 0.8 | none | 37.83% | 2.48% |
| best passages | fable-5.2 | per-regime pick | none | -1.89% | -0.12% |
| best passages | fable-5.2 | break-even, blind | told | -1.17% | -0.08% |
| best passages | fable-5.2 | break-even, blind | assumes 1 | -0.91% | -0.06% |
| best passages | fable-5.2 | break-even, blind | assumes 10 | -0.91% | -0.06% |
| best passages | fable-5.2 | break-even, blind | assumes 20 | -0.91% | -0.06% |
| best passages | fable-5.2 | break-even, blind | assumes 50 | -1.33% | -0.09% |
| best passages | fable-5.2 | tuned threshold | told | -1.40% | -0.09% |
| best passages | fable-5.2 | tuned threshold | assumes 1 | -0.72% | -0.05% |
| best passages | fable-5.2 | tuned threshold | assumes 10 | -1.24% | -0.08% |
| best passages | fable-5.2 | tuned threshold | assumes 20 | -1.24% | -0.08% |
| best passages | fable-5.2 | tuned threshold | assumes 50 | -1.66% | -0.11% |
| grep-2call | haiku-5.5 | always whole | none | 0.00% | 0.00% |
| grep-2call | haiku-5.5 | always inner | none | 282.55% | 7.39% |
| grep-2call | haiku-5.5 | whole up to 1,200 | none | 209.97% | 5.49% |
| grep-2call | haiku-5.5 | whole up to 4,000 | none | 48.99% | 1.28% |
| grep-2call | haiku-5.5 | share rule 0.8 | none | 279.95% | 7.32% |
| grep-2call | haiku-5.5 | per-regime pick | none | -0.40% | -0.01% |
| grep-2call | haiku-5.5 | break-even, blind | told | -0.37% | -0.01% |
| grep-2call | haiku-5.5 | break-even, blind | assumes 1 | 0.00% | 0.00% |
| grep-2call | haiku-5.5 | break-even, blind | assumes 10 | -0.13% | 0.00% |
| grep-2call | haiku-5.5 | break-even, blind | assumes 20 | -0.30% | -0.01% |
| grep-2call | haiku-5.5 | break-even, blind | assumes 50 | -0.24% | -0.01% |
| grep-2call | haiku-5.5 | tuned threshold | told | -0.37% | -0.01% |
| grep-2call | haiku-5.5 | tuned threshold | assumes 1 | 0.00% | 0.00% |
| grep-2call | haiku-5.5 | tuned threshold | assumes 10 | -0.16% | 0.00% |
| grep-2call | haiku-5.5 | tuned threshold | assumes 20 | -0.33% | -0.01% |
| grep-2call | haiku-5.5 | tuned threshold | assumes 50 | -0.24% | -0.01% |
| grep-2call | sonnet-5.5 | always whole | none | 0.00% | 0.00% |
| grep-2call | sonnet-5.5 | always inner | none | 145.44% | 7.37% |
| grep-2call | sonnet-5.5 | whole up to 1,200 | none | 106.62% | 5.40% |
| grep-2call | sonnet-5.5 | whole up to 4,000 | none | 21.74% | 1.10% |
| grep-2call | sonnet-5.5 | share rule 0.8 | none | 144.03% | 7.29% |
| grep-2call | sonnet-5.5 | per-regime pick | none | -0.85% | -0.04% |
| grep-2call | sonnet-5.5 | break-even, blind | told | -0.66% | -0.03% |
| grep-2call | sonnet-5.5 | break-even, blind | assumes 1 | -0.09% | 0.00% |
| grep-2call | sonnet-5.5 | break-even, blind | assumes 10 | -0.67% | -0.03% |
| grep-2call | sonnet-5.5 | break-even, blind | assumes 20 | -0.67% | -0.03% |
| grep-2call | sonnet-5.5 | break-even, blind | assumes 50 | -0.44% | -0.02% |
| grep-2call | sonnet-5.5 | tuned threshold | told | -0.60% | -0.03% |
| grep-2call | sonnet-5.5 | tuned threshold | assumes 1 | -0.38% | -0.02% |
| grep-2call | sonnet-5.5 | tuned threshold | assumes 10 | -0.38% | -0.02% |
| grep-2call | sonnet-5.5 | tuned threshold | assumes 20 | -0.67% | -0.03% |
| grep-2call | sonnet-5.5 | tuned threshold | assumes 50 | -0.41% | -0.02% |
| grep-2call | opus-5.5 | always whole | none | 0.00% | 0.00% |
| grep-2call | opus-5.5 | always inner | none | 145.44% | 7.37% |
| grep-2call | opus-5.5 | whole up to 1,200 | none | 106.62% | 5.40% |
| grep-2call | opus-5.5 | whole up to 4,000 | none | 21.74% | 1.10% |
| grep-2call | opus-5.5 | share rule 0.8 | none | 144.03% | 7.29% |
| grep-2call | opus-5.5 | per-regime pick | none | -0.85% | -0.04% |
| grep-2call | opus-5.5 | break-even, blind | told | -0.66% | -0.03% |
| grep-2call | opus-5.5 | break-even, blind | assumes 1 | -0.09% | 0.00% |
| grep-2call | opus-5.5 | break-even, blind | assumes 10 | -0.67% | -0.03% |
| grep-2call | opus-5.5 | break-even, blind | assumes 20 | -0.67% | -0.03% |
| grep-2call | opus-5.5 | break-even, blind | assumes 50 | -0.44% | -0.02% |
| grep-2call | opus-5.5 | tuned threshold | told | -0.60% | -0.03% |
| grep-2call | opus-5.5 | tuned threshold | assumes 1 | -0.38% | -0.02% |
| grep-2call | opus-5.5 | tuned threshold | assumes 10 | -0.38% | -0.02% |
| grep-2call | opus-5.5 | tuned threshold | assumes 20 | -0.67% | -0.03% |
| grep-2call | opus-5.5 | tuned threshold | assumes 50 | -0.41% | -0.02% |
| grep-2call | fable-5.2 | always whole | none | 0.00% | 0.00% |
| grep-2call | fable-5.2 | always inner | none | 115.14% | 7.55% |
| grep-2call | fable-5.2 | whole up to 1,200 | none | 83.76% | 5.49% |
| grep-2call | fable-5.2 | whole up to 4,000 | none | 15.71% | 1.03% |
| grep-2call | fable-5.2 | share rule 0.8 | none | 113.99% | 7.47% |
| grep-2call | fable-5.2 | per-regime pick | none | -0.76% | -0.05% |
| grep-2call | fable-5.2 | break-even, blind | told | -0.54% | -0.04% |
| grep-2call | fable-5.2 | break-even, blind | assumes 1 | -0.45% | -0.03% |
| grep-2call | fable-5.2 | break-even, blind | assumes 10 | -0.68% | -0.04% |
| grep-2call | fable-5.2 | break-even, blind | assumes 20 | -0.68% | -0.04% |
| grep-2call | fable-5.2 | break-even, blind | assumes 50 | -0.37% | -0.02% |
| grep-2call | fable-5.2 | tuned threshold | told | -0.59% | -0.04% |
| grep-2call | fable-5.2 | tuned threshold | assumes 1 | -0.38% | -0.02% |
| grep-2call | fable-5.2 | tuned threshold | assumes 10 | -0.68% | -0.04% |
| grep-2call | fable-5.2 | tuned threshold | assumes 20 | -0.68% | -0.04% |
| grep-2call | fable-5.2 | tuned threshold | assumes 50 | -0.37% | -0.02% |
