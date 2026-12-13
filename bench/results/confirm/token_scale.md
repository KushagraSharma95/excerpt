# ogbench max excess, session length and share of the session at the token scale

This report reads confirm_summary.json (SHA-256 c4a731f613836a8a82951d5b102eef003b735143335468eb252f6933eca64fe1). That file holds the preregistered confirmatory run, with the bars file of SHA-256 648581601c3eb6b9a3f2333c338cd51c913bee18989a7b4a62f4973c371838ea, on its test split, test. It also reads the reader rows that file was computed from, confirm_rows.jsonl (SHA-256 09d322bff65cc059b2924505ef6930e447347ed7220debf16425b315b8eab14e). The data is not read again, and no model read or answered anything. Costs are predictions from the cost model at list prices, not metered bills.

Every recorded size (file tokens, delivered tokens, covered tokens and each call's tokens) was multiplied by 1.15, the token scale of the bars file, and rounded half up, in both splits, and the main scenario was computed again, with its calibration, the passage choice included, recomputed from the scaled calibration rows. The confirmatory stage computes its token-scale check for the main results only: each policy's max excess, without an interval, and the quantities of A1, A2 and A4. This report adds, at the same scale, the 95% bootstrap interval of each policy's excess at its worst setting, the session-length report of the confirmatory stage and the share of the session, each computed by its stage's own functions. This stage was added to ogbench after the preregistered confirmatory run had been made, so for that run its three parts are analyses added afterwards. Nothing here has a bar, and nothing here judges a hypothesis.

Before computing the three parts, the stage checked that the rows and this code reproduce what the run reported, after the same rounding. The calibration records, the main-scenario blocks with every value they hold, each policy's max excess with its worst setting and interval, and the session-length report recomputed from the rows equal those of confirm_summary.json: 28,457 values compared. The main scenario recomputed from the scaled rows gives the scale, the regret, each policy's max excess and the quantities of A1, A2 and A4 of that file's token-scale check: 1,414 values compared.

The profiles sonnet-5.5 and opus-5.5 have the same price ratios and no price tier, so they give the same excess and the same read share in every setting: their settings count twice in every count of settings and in every mean or median over settings, and the two profiles count twice in every count over profiles.

## Max excess per policy at the token scale

Every cost, excess and setting count in this part is computed from the sizes multiplied by 1.15, the token scale, and where the text or a table below speaks of the main scenario, the main results or the main-scenario blocks, it means the main scenario recomputed from the scaled rows, not the results of confirm.md or share.md at the recorded sizes.

### Max excess per policy

For each policy, its max excess over the main-scenario blocks, the setting where it occurs (the first block in order when several tie), and a 95% bootstrap interval of its excess at that setting from 2,000 resamples of the test documents, with the plan the blocks use. In each resample the excess is the policy's mean cost over the smallest mean cost of the price-blind policies, minus 1.

| Policy | Max excess | Worst setting | 95% CI |
| --- | --- | --- | --- |
| always whole | 62.9% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | [57.6, 68.3] |
| always inner | 200.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [189.3, 212.2] |
| whole up to 1,200 | 200.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [189.3, 212.2] |
| whole up to 4,000 | 187.5% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [176.9, 198.5] |
| share rule 0.8 | 171.0% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | [161.1, 180.9] |
| tuned threshold | 6.0% | best passages, haiku-5.5, C = 50,000, T = 1, a = 60 | [3.3, 9.2] |
| break-even | 4.3% | best passages, fable-5.2, C = 150,000, T = 1, a = 150 | [2.3, 6.5] |
| break-even, binned q | 3.9% | best passages, haiku-5.5, C = 50,000, T = 1, a = 400 | [0.5, 7.5] |
| break-even, blind | 3.9% | best passages, haiku-5.5, C = 50,000, T = 1, a = 150 | [1.4, 6.8] |
| hindsight oracle | -0.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | n/a |

## Session length at the token scale

Every cost, excess and setting count in this part is computed from the sizes multiplied by 1.15, the token scale, and where the text or a table below speaks of the main scenario, the main results or the main-scenario blocks, it means the main scenario recomputed from the scaled rows, not the results of confirm.md or share.md at the recorded sizes.

### Session length unknown

The calibrated policies in the main results are told the setting, the number of later calls T included, and a harness cannot know T when it reads a file. Here `break-even, blind` and `tuned threshold` decide as if T were 1, 10, 20 or 50 (20 is the mean of 1, 10 and 50, the values of the main scenario, rounded to a whole call), with the true context size C and tool-call size a, and every read is priced at the true setting. `told` is told the true T and repeats the main result: its costs computed here equal those of the main-scenario blocks in all 648 values compared. A policy's excess in a setting is its mean cost over the cheapest mean cost among the price-blind policies of the true setting, minus 1. Nothing here has a bar.

For each policy and assumption: its max excess over the 324 main-scenario settings (inner reader, profile and regime), the setting where it occurs (the first block in order when several tie), a 95% bootstrap interval of its excess there from 2,000 resamples of the test documents, with the plan the blocks use, its mean excess over the settings, and how many settings have an excess above 5.00%, A1's bar, here only a reference line.

| Policy | Assumption | Max excess | Worst setting | 95% CI | Mean excess | Settings above 5.00% |
| --- | --- | --- | --- | --- | --- | --- |
| break-even, blind | told | 3.9% | best passages, haiku-5.5, C = 50,000, T = 1, a = 150 | [1.4, 6.8] | 0.1% | 0 |
| break-even, blind | assumes 1 | 36.8% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 150 | [31.4, 42.2] | 2.6% | 56 |
| break-even, blind | assumes 10 | 28.6% | best passages, haiku-5.5, C = 150,000, T = 50, a = 150 | [23.6, 33.6] | 1.0% | 25 |
| break-even, blind | assumes 20 | 13.3% | best passages, haiku-5.5, C = 150,000, T = 50, a = 400 | [9.9, 17.1] | 0.4% | 16 |
| break-even, blind | assumes 50 | 28.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | [22.1, 35.5] | 0.4% | 8 |
| tuned threshold | told | 6.0% | best passages, haiku-5.5, C = 50,000, T = 1, a = 60 | [3.3, 9.2] | 0.1% | 2 |
| tuned threshold | assumes 1 | 37.0% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 | [31.7, 42.4] | 2.7% | 56 |
| tuned threshold | assumes 10 | 31.7% | best passages, haiku-5.5, C = 150,000, T = 50, a = 150 | [26.6, 36.9] | 1.1% | 25 |
| tuned threshold | assumes 20 | 13.0% | best passages, haiku-5.5, C = 150,000, T = 50, a = 60 | [9.9, 16.4] | 0.5% | 15 |
| tuned threshold | assumes 50 | 27.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | [21.1, 34.2] | 0.4% | 10 |

#### Max excess by inner reader

Each policy's max excess over the settings of one inner reader under each assumption, beside the smallest max excess among the price-blind policies over the same settings, with that policy's name (the first in order when several are equal in the rounded summary): what the best fixed default risks with that reader.

| Inner reader | Policy | told | assumes 1 | assumes 10 | assumes 20 | assumes 50 | Best price-blind policy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | break-even, blind | 1.2% | 36.8% | 17.3% | 5.5% | 13.2% | whole up to 4,000 (12.3%) |
| bm25-nodes@4 | tuned threshold | 2.5% | 37.0% | 14.5% | 8.3% | 13.0% | whole up to 4,000 (12.3%) |
| best passages | break-even, blind | 3.9% | 33.2% | 28.6% | 13.3% | 28.4% | whole up to 4,000 (27.9%) |
| best passages | tuned threshold | 6.0% | 34.2% | 31.7% | 13.0% | 27.4% | whole up to 4,000 (27.9%) |
| grep-2call | break-even, blind | 2.1% | 12.4% | 9.3% | 6.8% | 14.5% | always whole (23.7%) |
| grep-2call | tuned threshold | 3.1% | 14.4% | 8.9% | 8.9% | 16.9% | always whole (23.7%) |

#### Mixed workload

A mixed workload asks every test question once in each of the 27 regimes, with one inner reader and profile. A policy's workload cost is the sum over the regimes of its mean cost. The best single fixed policy is the price-blind policy with the lowest workload cost, the first in order on ties. This table gives each price-blind policy's workload cost over that of the best single one, minus 1, and the same for picking the cheapest price-blind policy in each regime, which needs to know the regime.

| Inner reader | Profile | Best single fixed policy | always whole | always inner | whole up to 1,200 | whole up to 4,000 | share rule 0.8 | Per-regime pick |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | haiku-5.5 | always inner | 30.3% | 0.0% | 0.0% | 0.1% | 0.2% | -1.4% |
| bm25-nodes@4 | sonnet-5.5 | always inner | 44.1% | 0.0% | 0.0% | 0.6% | 0.2% | 0.0% |
| bm25-nodes@4 | opus-5.5 | always inner | 44.1% | 0.0% | 0.0% | 0.6% | 0.2% | 0.0% |
| bm25-nodes@4 | fable-5.2 | always inner | 47.7% | 0.0% | 0.0% | 0.7% | 0.2% | 0.0% |
| best passages | haiku-5.5 | share rule 0.8 | 21.5% | 0.1% | 0.1% | 0.0% | 0.0% | -3.3% |
| best passages | sonnet-5.5 | share rule 0.8 | 37.4% | 0.0% | 0.0% | 0.6% | 0.0% | -0.1% |
| best passages | opus-5.5 | share rule 0.8 | 37.4% | 0.0% | 0.0% | 0.6% | 0.0% | -0.1% |
| best passages | fable-5.2 | share rule 0.8 | 41.7% | 0.0% | 0.0% | 0.7% | 0.0% | 0.0% |
| grep-2call | haiku-5.5 | always whole | 0.0% | 47.0% | 47.0% | 43.0% | 37.5% | -2.2% |
| grep-2call | sonnet-5.5 | always whole | 0.0% | 15.3% | 15.3% | 13.2% | 10.0% | -4.9% |
| grep-2call | opus-5.5 | always whole | 0.0% | 15.3% | 15.3% | 13.2% | 10.0% | -4.9% |
| grep-2call | fable-5.2 | always whole | 0.0% | 8.1% | 8.1% | 6.5% | 3.8% | -4.9% |

Each policy's excess over the best single fixed policy under each assumption: its workload cost over that of the best single fixed policy, minus 1, with a 95% interval from 2,000 resamples of the test documents, in each of which the best single fixed policy is chosen again.

| Inner reader | Profile | Policy | told | assumes 1 | assumes 10 | assumes 20 | assumes 50 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | -1.3% [-2.4, -0.1] | 15.6% [11.8, 19.5] | 4.6% [2.7, 6.9] | 0.3% [-0.5, 1.3] | -0.1% [-0.3, 0.3] |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | -1.4% [-2.5, -0.1] | 16.3% [12.4, 20.2] | 3.8% [1.9, 6.1] | 1.0% [0.0, 2.1] | -0.1% [-0.3, 0.3] |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | 0.1% [-0.3, 0.5] | 2.8% [1.9, 3.8] | 0.6% [0.2, 1.1] | 0.1% [-0.2, 0.4] | 0.0% [-0.3, 0.2] |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | 0.1% [-0.3, 0.5] | 2.8% [1.8, 3.8] | 1.0% [0.5, 1.6] | 0.2% [-0.1, 0.5] | 0.0% [-0.2, 0.1] |
| bm25-nodes@4 | opus-5.5 | break-even, blind | 0.1% [-0.3, 0.5] | 2.8% [1.9, 3.8] | 0.6% [0.2, 1.1] | 0.1% [-0.2, 0.4] | 0.0% [-0.3, 0.2] |
| bm25-nodes@4 | opus-5.5 | tuned threshold | 0.1% [-0.3, 0.5] | 2.8% [1.8, 3.8] | 1.0% [0.5, 1.6] | 0.2% [-0.1, 0.5] | 0.0% [-0.2, 0.1] |
| bm25-nodes@4 | fable-5.2 | break-even, blind | 0.1% [-0.2, 0.3] | 0.2% [0.0, 0.5] | 0.2% [-0.1, 0.4] | 0.1% [-0.2, 0.3] | 0.0% [-0.2, 0.2] |
| bm25-nodes@4 | fable-5.2 | tuned threshold | 0.1% [-0.1, 0.3] | 0.3% [0.1, 0.6] | 0.3% [0.0, 0.5] | 0.1% [-0.1, 0.2] | 0.0% [-0.2, 0.1] |
| best passages | haiku-5.5 | break-even, blind | -3.3% [-4.7, -1.8] | 11.3% [7.6, 15.3] | 8.3% [4.9, 11.7] | 2.1% [0.1, 4.5] | -0.2% [-0.4, 0.2] |
| best passages | haiku-5.5 | tuned threshold | -3.0% [-4.4, -1.3] | 12.2% [8.5, 16.5] | 9.5% [6.0, 13.2] | 1.7% [-0.3, 4.1] | -0.2% [-0.4, 0.1] |
| best passages | sonnet-5.5 | break-even, blind | 0.3% [-0.4, 0.9] | 6.2% [4.5, 7.9] | 2.6% [1.6, 3.8] | 0.9% [0.2, 1.5] | -0.1% [-0.3, 0.1] |
| best passages | sonnet-5.5 | tuned threshold | 0.2% [-0.4, 0.9] | 5.6% [4.2, 7.2] | 2.5% [1.4, 3.7] | 1.2% [0.5, 1.9] | -0.1% [-0.2, 0.1] |
| best passages | opus-5.5 | break-even, blind | 0.3% [-0.4, 0.9] | 6.2% [4.5, 7.9] | 2.6% [1.6, 3.8] | 0.9% [0.2, 1.5] | -0.1% [-0.3, 0.1] |
| best passages | opus-5.5 | tuned threshold | 0.2% [-0.4, 0.9] | 5.6% [4.2, 7.2] | 2.5% [1.4, 3.7] | 1.2% [0.5, 1.9] | -0.1% [-0.2, 0.1] |
| best passages | fable-5.2 | break-even, blind | 0.3% [0.0, 0.5] | 1.3% [0.8, 1.9] | 0.7% [0.4, 1.1] | 0.2% [-0.1, 0.4] | -0.1% [-0.3, 0.1] |
| best passages | fable-5.2 | tuned threshold | 0.4% [0.1, 0.7] | 1.5% [1.0, 2.1] | 1.2% [0.8, 1.7] | 0.1% [-0.1, 0.4] | 0.0% [-0.1, 0.0] |
| grep-2call | haiku-5.5 | break-even, blind | -2.6% [-3.6, -1.6] | -0.9% [-1.4, -0.5] | -1.6% [-2.5, -1.0] | -1.9% [-2.8, -1.2] | -2.1% [-3.4, -0.8] |
| grep-2call | haiku-5.5 | tuned threshold | -2.6% [-3.5, -1.7] | -0.8% [-1.1, -0.6] | -1.3% [-1.6, -1.0] | -1.5% [-1.8, -1.2] | -2.1% [-3.4, -0.8] |
| grep-2call | sonnet-5.5 | break-even, blind | -5.1% [-6.4, -3.9] | -3.3% [-4.2, -2.4] | -3.6% [-4.6, -2.6] | -4.1% [-5.2, -3.0] | -5.1% [-6.6, -3.6] |
| grep-2call | sonnet-5.5 | tuned threshold | -5.2% [-6.5, -3.9] | -3.0% [-3.8, -2.3] | -3.8% [-4.8, -2.8] | -3.9% [-5.0, -2.9] | -5.1% [-6.7, -3.5] |
| grep-2call | opus-5.5 | break-even, blind | -5.1% [-6.4, -3.9] | -3.3% [-4.2, -2.4] | -3.6% [-4.6, -2.6] | -4.1% [-5.2, -3.0] | -5.1% [-6.6, -3.6] |
| grep-2call | opus-5.5 | tuned threshold | -5.2% [-6.5, -3.9] | -3.0% [-3.8, -2.3] | -3.8% [-4.8, -2.8] | -3.9% [-5.0, -2.9] | -5.1% [-6.7, -3.5] |
| grep-2call | fable-5.2 | break-even, blind | -5.2% [-6.5, -3.9] | -4.0% [-5.1, -3.0] | -4.6% [-5.8, -3.4] | -4.9% [-6.2, -3.6] | -5.5% [-7.0, -4.0] |
| grep-2call | fable-5.2 | tuned threshold | -5.2% [-6.6, -3.8] | -4.0% [-5.1, -2.9] | -4.7% [-6.0, -3.4] | -4.8% [-6.0, -3.5] | -5.5% [-7.0, -3.8] |

## Share of the session at the token scale

Every cost, excess and setting count in this part is computed from the sizes multiplied by 1.15, the token scale, and where the text or a table below speaks of the main scenario, the main results or the main-scenario blocks, it means the main scenario recomputed from the scaled rows, not the results of confirm.md or share.md at the recorded sizes.

The results of the share stage at the scale, computed by its own functions from the scaled blocks and the session-length report above, each value rounded as a summary file holds it, so a figure can differ in its last printed digit from one computed from unrounded costs. In a setting (inner reader, profile and regime), the shared part is the ledger cost of the session with an empty read, which depends on no recorded size; the best fixed cost is the smallest cost among the price-blind policies (always whole, always inner, whole up to 1,200, whole up to 4,000, share rule 0.8); and the read share is the best fixed cost over the shared part plus the best fixed cost. The excess on the read's cost of a cost is that cost over the best fixed cost, minus 1, the excess of the rest of ogbench; its excess on the session's cost is that cost minus the best fixed cost, over the shared part plus the best fixed cost, which is the excess on the read's cost times the read share. Both describe one read with the rest of the session held fixed, so neither is a share of a bill, and a session has many reads.

### Read share

Over all settings of a dataset and over those with each context size C: how many there are, and the smallest, the median and the largest read share. The setting of the largest of all is the first in order where it occurs.

#### QASPER

The largest read share is at grep-2call, fable-5.2, C = 5,000, T = 1, a = 60.

| Settings | Count | Smallest | Median | Largest |
| --- | --- | --- | --- | --- |
| all | 324 | 4.0% | 24.8% | 76.0% |
| C = 5,000 | 108 | 19.1% | 40.9% | 76.0% |
| C = 50,000 | 108 | 9.0% | 20.3% | 61.8% |
| C = 150,000 | 108 | 4.0% | 10.8% | 42.8% |

### Largest excess per policy

For each inner reader and policy, the largest excess over the inner reader's settings on each yardstick, and the setting where it occurs, the first in order when several tie. The two largest values of a policy can occur in different settings.

#### QASPER

| Inner reader | Policy | Excess on the read's cost | Worst setting on the read's cost | Excess on the session's cost | Worst setting on the session's cost |
| --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 62.9% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | 42.5% | bm25-nodes@4, fable-5.2, C = 5,000, T = 1, a = 60 |
| bm25-nodes@4 | always inner | 13.8% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 2.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | whole up to 1,200 | 13.8% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 2.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | whole up to 4,000 | 12.3% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 2.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | share rule 0.8 | 13.7% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 2.4% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | tuned threshold | 2.5% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 1, a = 400 | 0.8% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 1, a = 400 |
| bm25-nodes@4 | break-even | 2.9% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 10, a = 60 | 1.0% | bm25-nodes@4, sonnet-5.5, C = 50,000, T = 1, a = 400 |
| bm25-nodes@4 | break-even, binned q | 1.2% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 1, a = 60 | 0.3% | bm25-nodes@4, fable-5.2, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | break-even, blind | 1.2% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 1, a = 60 | 0.3% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 1, a = 60 |
| bm25-nodes@4 | hindsight oracle | -2.1% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | -0.4% | bm25-nodes@4, fable-5.2, C = 5,000, T = 50, a = 60 |
| best passages | always whole | 60.2% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | 40.5% | best passages, fable-5.2, C = 5,000, T = 1, a = 60 |
| best passages | always inner | 30.1% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 5.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | whole up to 1,200 | 30.1% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 5.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | whole up to 4,000 | 27.9% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 5.0% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | share rule 0.8 | 29.8% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 5.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | tuned threshold | 6.0% | best passages, haiku-5.5, C = 50,000, T = 1, a = 60 | 2.0% | best passages, haiku-5.5, C = 50,000, T = 1, a = 60 |
| best passages | break-even | 4.3% | best passages, fable-5.2, C = 150,000, T = 1, a = 150 | 1.6% | best passages, fable-5.2, C = 150,000, T = 1, a = 150 |
| best passages | break-even, binned q | 3.9% | best passages, haiku-5.5, C = 50,000, T = 1, a = 400 | 1.3% | best passages, haiku-5.5, C = 50,000, T = 1, a = 400 |
| best passages | break-even, blind | 3.9% | best passages, haiku-5.5, C = 50,000, T = 1, a = 150 | 1.3% | best passages, haiku-5.5, C = 50,000, T = 1, a = 150 |
| best passages | hindsight oracle | -3.5% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | -0.7% | best passages, fable-5.2, C = 5,000, T = 50, a = 60 |
| grep-2call | always whole | 23.7% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 60 | 14.5% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | always inner | 200.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 35.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | whole up to 1,200 | 200.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 35.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | whole up to 4,000 | 187.5% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 33.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | share rule 0.8 | 171.0% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 30.5% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | tuned threshold | 3.1% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 | 2.3% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 |
| grep-2call | break-even | 0.8% | grep-2call, sonnet-5.5, C = 150,000, T = 10, a = 400 | 0.5% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 |
| grep-2call | break-even, binned q | 0.7% | grep-2call, haiku-5.5, C = 50,000, T = 50, a = 60 | 0.2% | grep-2call, haiku-5.5, C = 5,000, T = 1, a = 60 |
| grep-2call | break-even, blind | 2.1% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 | 1.6% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 |
| grep-2call | hindsight oracle | -0.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | -0.1% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |

### Reference setting

Each inner reader in the reference regime and profile of predict, at which the passage reader is chosen, when the blocks hold it: the shared part, the best fixed cost and the first price-blind policy that has it, the read share, and each policy's cost with its excess on each yardstick.

#### QASPER

| Setting | Shared part | Best fixed cost | Best fixed policy | Read share |
| --- | --- | --- | --- | --- |
| bm25-nodes@4, sonnet-5.5, C = 50,000, T = 10, a = 150 | 40,222 | 9,589 | always inner | 19.3% |
| best passages, sonnet-5.5, C = 50,000, T = 10, a = 150 | 40,222 | 10,032 | share rule 0.8 | 20.0% |
| grep-2call, sonnet-5.5, C = 50,000, T = 10, a = 150 | 40,222 | 13,922 | always whole | 25.7% |

| Inner reader | Policy | Cost | Excess on the read's cost | Excess on the session's cost |
| --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 13,922 | 45.2% | 8.7% |
| bm25-nodes@4 | always inner | 9,589 | 0.0% | 0.0% |
| bm25-nodes@4 | whole up to 1,200 | 9,589 | 0.0% | 0.0% |
| bm25-nodes@4 | whole up to 4,000 | 9,649 | 0.6% | 0.1% |
| bm25-nodes@4 | share rule 0.8 | 9,611 | 0.2% | 0.0% |
| bm25-nodes@4 | tuned threshold | 9,582 | -0.1% | 0.0% |
| bm25-nodes@4 | break-even | 9,637 | 0.5% | 0.1% |
| bm25-nodes@4 | break-even, binned q | 9,594 | 0.1% | 0.0% |
| bm25-nodes@4 | break-even, blind | 9,594 | 0.0% | 0.0% |
| bm25-nodes@4 | hindsight oracle | 8,364 | -12.8% | -2.5% |
| best passages | always whole | 13,922 | 38.8% | 7.7% |
| best passages | always inner | 10,035 | 0.0% | 0.0% |
| best passages | whole up to 1,200 | 10,035 | 0.0% | 0.0% |
| best passages | whole up to 4,000 | 10,094 | 0.6% | 0.1% |
| best passages | share rule 0.8 | 10,032 | 0.0% | 0.0% |
| best passages | tuned threshold | 10,021 | -0.1% | 0.0% |
| best passages | break-even | 10,141 | 1.1% | 0.2% |
| best passages | break-even, binned q | 10,031 | 0.0% | 0.0% |
| best passages | break-even, blind | 10,032 | 0.0% | 0.0% |
| best passages | hindsight oracle | 8,383 | -16.4% | -3.3% |
| grep-2call | always whole | 13,922 | 0.0% | 0.0% |
| grep-2call | always inner | 15,734 | 13.0% | 3.3% |
| grep-2call | whole up to 1,200 | 15,734 | 13.0% | 3.3% |
| grep-2call | whole up to 4,000 | 15,459 | 11.0% | 2.8% |
| grep-2call | share rule 0.8 | 15,034 | 8.0% | 2.1% |
| grep-2call | tuned threshold | 13,697 | -1.6% | -0.4% |
| grep-2call | break-even | 13,569 | -2.5% | -0.7% |
| grep-2call | break-even, binned q | 13,718 | -1.5% | -0.4% |
| grep-2call | break-even, blind | 13,761 | -1.2% | -0.3% |
| grep-2call | hindsight oracle | 11,742 | -15.7% | -4.0% |

### Session length unknown on both yardsticks

From the session-length report: a variant is a policy the report covers, told the true number of later calls T (`told`) or assuming a value of T. Its cost in a setting is the block's cost of the policy when told, and the report's cost under the assumption otherwise. For each inner reader: the largest excess of each variant over the inner reader's settings on each yardstick, and the setting where it occurs, the first in order when several tie; and beside them those of each price-blind policy, which assumes nothing, as in the largest excess per policy.

#### QASPER

| Inner reader | Policy | Assumption | Excess on the read's cost | Worst setting on the read's cost | Excess on the session's cost | Worst setting on the session's cost |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | break-even, blind | told | 1.2% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 1, a = 60 | 0.3% | bm25-nodes@4, sonnet-5.5, C = 150,000, T = 1, a = 60 |
| bm25-nodes@4 | break-even, blind | assumes 1 | 36.8% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 150 | 1.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 150 |
| bm25-nodes@4 | break-even, blind | assumes 10 | 17.3% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 400 | 0.7% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 400 |
| bm25-nodes@4 | break-even, blind | assumes 20 | 5.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 1.0% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | break-even, blind | assumes 50 | 13.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 2.3% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | tuned threshold | told | 2.5% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 1, a = 400 | 0.8% | bm25-nodes@4, haiku-5.5, C = 50,000, T = 1, a = 400 |
| bm25-nodes@4 | tuned threshold | assumes 1 | 37.0% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 | 1.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 60 |
| bm25-nodes@4 | tuned threshold | assumes 10 | 14.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 150 | 0.6% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 150 |
| bm25-nodes@4 | tuned threshold | assumes 20 | 8.3% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 50, a = 400 | 0.8% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 150 |
| bm25-nodes@4 | tuned threshold | assumes 50 | 13.0% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 2.3% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | always whole | none | 62.9% | bm25-nodes@4, haiku-5.5, C = 5,000, T = 50, a = 60 | 42.5% | bm25-nodes@4, fable-5.2, C = 5,000, T = 1, a = 60 |
| bm25-nodes@4 | always inner | none | 13.8% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 2.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | whole up to 1,200 | none | 13.8% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 2.5% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | whole up to 4,000 | none | 12.3% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 2.2% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| bm25-nodes@4 | share rule 0.8 | none | 13.7% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 | 2.4% | bm25-nodes@4, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | break-even, blind | told | 3.9% | best passages, haiku-5.5, C = 50,000, T = 1, a = 150 | 1.3% | best passages, haiku-5.5, C = 50,000, T = 1, a = 150 |
| best passages | break-even, blind | assumes 1 | 33.2% | best passages, haiku-5.5, C = 150,000, T = 50, a = 60 | 2.2% | best passages, haiku-5.5, C = 50,000, T = 50, a = 400 |
| best passages | break-even, blind | assumes 10 | 28.6% | best passages, haiku-5.5, C = 150,000, T = 50, a = 150 | 1.2% | best passages, haiku-5.5, C = 150,000, T = 50, a = 150 |
| best passages | break-even, blind | assumes 20 | 13.3% | best passages, haiku-5.5, C = 150,000, T = 50, a = 400 | 1.2% | best passages, haiku-5.5, C = 150,000, T = 1, a = 150 |
| best passages | break-even, blind | assumes 50 | 28.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 5.1% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | tuned threshold | told | 6.0% | best passages, haiku-5.5, C = 50,000, T = 1, a = 60 | 2.0% | best passages, haiku-5.5, C = 50,000, T = 1, a = 60 |
| best passages | tuned threshold | assumes 1 | 34.2% | best passages, haiku-5.5, C = 150,000, T = 50, a = 60 | 2.1% | best passages, haiku-5.5, C = 50,000, T = 10, a = 60 |
| best passages | tuned threshold | assumes 10 | 31.7% | best passages, haiku-5.5, C = 150,000, T = 50, a = 150 | 1.3% | best passages, haiku-5.5, C = 150,000, T = 50, a = 150 |
| best passages | tuned threshold | assumes 20 | 13.0% | best passages, haiku-5.5, C = 150,000, T = 50, a = 60 | 1.5% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | tuned threshold | assumes 50 | 27.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 4.9% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | always whole | none | 60.2% | best passages, haiku-5.5, C = 5,000, T = 50, a = 60 | 40.5% | best passages, fable-5.2, C = 5,000, T = 1, a = 60 |
| best passages | always inner | none | 30.1% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 5.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | whole up to 1,200 | none | 30.1% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 5.4% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | whole up to 4,000 | none | 27.9% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 5.0% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| best passages | share rule 0.8 | none | 29.8% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 | 5.3% | best passages, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | break-even, blind | told | 2.1% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 | 1.6% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 |
| grep-2call | break-even, blind | assumes 1 | 12.4% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 | 3.8% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 |
| grep-2call | break-even, blind | assumes 10 | 9.3% | grep-2call, sonnet-5.5, C = 50,000, T = 50, a = 60 | 2.8% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 400 |
| grep-2call | break-even, blind | assumes 20 | 6.8% | grep-2call, sonnet-5.5, C = 50,000, T = 50, a = 60 | 1.7% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 400 |
| grep-2call | break-even, blind | assumes 50 | 14.5% | grep-2call, haiku-5.5, C = 50,000, T = 1, a = 60 | 5.5% | grep-2call, haiku-5.5, C = 50,000, T = 1, a = 60 |
| grep-2call | tuned threshold | told | 3.1% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 | 2.3% | grep-2call, sonnet-5.5, C = 5,000, T = 1, a = 60 |
| grep-2call | tuned threshold | assumes 1 | 14.4% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 | 4.5% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 150 |
| grep-2call | tuned threshold | assumes 10 | 8.9% | grep-2call, haiku-5.5, C = 50,000, T = 50, a = 60 | 2.5% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 400 |
| grep-2call | tuned threshold | assumes 20 | 8.9% | grep-2call, haiku-5.5, C = 50,000, T = 50, a = 60 | 1.7% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 400 |
| grep-2call | tuned threshold | assumes 50 | 16.9% | grep-2call, haiku-5.5, C = 50,000, T = 1, a = 150 | 6.3% | grep-2call, haiku-5.5, C = 50,000, T = 1, a = 150 |
| grep-2call | always whole | none | 23.7% | grep-2call, haiku-5.5, C = 5,000, T = 50, a = 60 | 14.5% | grep-2call, fable-5.2, C = 5,000, T = 1, a = 60 |
| grep-2call | always inner | none | 200.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 35.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | whole up to 1,200 | none | 200.9% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 35.8% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | whole up to 4,000 | none | 187.5% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 33.4% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |
| grep-2call | share rule 0.8 | none | 171.0% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 | 30.5% | grep-2call, haiku-5.5, C = 150,000, T = 1, a = 400 |

### Mixed workload on both yardsticks

The session-length report's mixed workload asks every test question once in each regime, with one inner reader and profile, and a workload cost is a sum over the regimes of mean costs. The shared part of a workload is the sum of the shared parts of its settings, its best fixed cost is the workload cost of the best single fixed policy the report names, and its read share is the best fixed cost over the shared part plus the best fixed cost. The excess on each yardstick of each price-blind policy, of the per-regime pick (the cheapest price-blind policy of each regime, which needs to know the regime) and of each variant follows from its workload cost as in a setting.

#### QASPER

| Inner reader | Profile | Shared part | Best single fixed policy | Best fixed cost | Read share |
| --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | haiku-5.5 | 17,874,500 | always inner | 1,267,130 | 6.62% |
| bm25-nodes@4 | sonnet-5.5 | 2,662,310 | always inner | 337,975 | 11.26% |
| bm25-nodes@4 | opus-5.5 | 2,662,310 | always inner | 337,975 | 11.26% |
| bm25-nodes@4 | fable-5.2 | 1,570,220 | always inner | 255,632 | 14.00% |
| best passages | haiku-5.5 | 17,874,500 | share rule 0.8 | 1,358,140 | 7.06% |
| best passages | sonnet-5.5 | 2,662,310 | share rule 0.8 | 354,317 | 11.75% |
| best passages | opus-5.5 | 2,662,310 | share rule 0.8 | 354,317 | 11.75% |
| best passages | fable-5.2 | 1,570,220 | share rule 0.8 | 266,512 | 14.51% |
| grep-2call | haiku-5.5 | 17,874,500 | always whole | 1,650,500 | 8.45% |
| grep-2call | sonnet-5.5 | 2,662,310 | always whole | 486,885 | 15.46% |
| grep-2call | opus-5.5 | 2,662,310 | always whole | 486,885 | 15.46% |
| grep-2call | fable-5.2 | 1,570,220 | always whole | 377,694 | 19.39% |

| Inner reader | Profile | Policy | Assumption | Excess on the read's cost | Excess on the session's cost |
| --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | haiku-5.5 | always whole | none | 30.25% | 2.00% |
| bm25-nodes@4 | haiku-5.5 | always inner | none | 0.00% | 0.00% |
| bm25-nodes@4 | haiku-5.5 | whole up to 1,200 | none | 0.00% | 0.00% |
| bm25-nodes@4 | haiku-5.5 | whole up to 4,000 | none | 0.11% | 0.01% |
| bm25-nodes@4 | haiku-5.5 | share rule 0.8 | none | 0.15% | 0.01% |
| bm25-nodes@4 | haiku-5.5 | per-regime pick | none | -1.38% | -0.09% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | told | -1.35% | -0.09% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | assumes 1 | 15.63% | 1.03% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | assumes 10 | 4.59% | 0.30% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | assumes 20 | 0.33% | 0.02% |
| bm25-nodes@4 | haiku-5.5 | break-even, blind | assumes 50 | -0.06% | 0.00% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | told | -1.41% | -0.09% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | assumes 1 | 16.27% | 1.08% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | assumes 10 | 3.82% | 0.25% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | assumes 20 | 0.97% | 0.06% |
| bm25-nodes@4 | haiku-5.5 | tuned threshold | assumes 50 | -0.07% | 0.00% |
| bm25-nodes@4 | sonnet-5.5 | always whole | none | 44.06% | 4.96% |
| bm25-nodes@4 | sonnet-5.5 | always inner | none | 0.00% | 0.00% |
| bm25-nodes@4 | sonnet-5.5 | whole up to 1,200 | none | 0.00% | 0.00% |
| bm25-nodes@4 | sonnet-5.5 | whole up to 4,000 | none | 0.58% | 0.07% |
| bm25-nodes@4 | sonnet-5.5 | share rule 0.8 | none | 0.22% | 0.02% |
| bm25-nodes@4 | sonnet-5.5 | per-regime pick | none | -0.05% | -0.01% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | told | 0.09% | 0.01% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | assumes 1 | 2.80% | 0.32% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | assumes 10 | 0.61% | 0.07% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | assumes 20 | 0.11% | 0.01% |
| bm25-nodes@4 | sonnet-5.5 | break-even, blind | assumes 50 | -0.03% | 0.00% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | told | 0.14% | 0.02% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | assumes 1 | 2.80% | 0.32% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | assumes 10 | 1.03% | 0.12% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | assumes 20 | 0.17% | 0.02% |
| bm25-nodes@4 | sonnet-5.5 | tuned threshold | assumes 50 | -0.05% | -0.01% |
| bm25-nodes@4 | opus-5.5 | always whole | none | 44.06% | 4.96% |
| bm25-nodes@4 | opus-5.5 | always inner | none | 0.00% | 0.00% |
| bm25-nodes@4 | opus-5.5 | whole up to 1,200 | none | 0.00% | 0.00% |
| bm25-nodes@4 | opus-5.5 | whole up to 4,000 | none | 0.58% | 0.07% |
| bm25-nodes@4 | opus-5.5 | share rule 0.8 | none | 0.22% | 0.02% |
| bm25-nodes@4 | opus-5.5 | per-regime pick | none | -0.05% | -0.01% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | told | 0.09% | 0.01% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | assumes 1 | 2.80% | 0.32% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | assumes 10 | 0.61% | 0.07% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | assumes 20 | 0.11% | 0.01% |
| bm25-nodes@4 | opus-5.5 | break-even, blind | assumes 50 | -0.03% | 0.00% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | told | 0.14% | 0.02% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | assumes 1 | 2.80% | 0.32% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | assumes 10 | 1.03% | 0.12% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | assumes 20 | 0.17% | 0.02% |
| bm25-nodes@4 | opus-5.5 | tuned threshold | assumes 50 | -0.05% | -0.01% |
| bm25-nodes@4 | fable-5.2 | always whole | none | 47.75% | 6.69% |
| bm25-nodes@4 | fable-5.2 | always inner | none | 0.00% | 0.00% |
| bm25-nodes@4 | fable-5.2 | whole up to 1,200 | none | 0.00% | 0.00% |
| bm25-nodes@4 | fable-5.2 | whole up to 4,000 | none | 0.71% | 0.10% |
| bm25-nodes@4 | fable-5.2 | share rule 0.8 | none | 0.24% | 0.03% |
| bm25-nodes@4 | fable-5.2 | per-regime pick | none | 0.00% | 0.00% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | told | 0.06% | 0.01% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | assumes 1 | 0.23% | 0.03% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | assumes 10 | 0.15% | 0.02% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | assumes 20 | 0.05% | 0.01% |
| bm25-nodes@4 | fable-5.2 | break-even, blind | assumes 50 | -0.01% | 0.00% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | told | 0.09% | 0.01% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | assumes 1 | 0.35% | 0.05% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | assumes 10 | 0.28% | 0.04% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | assumes 20 | 0.07% | 0.01% |
| bm25-nodes@4 | fable-5.2 | tuned threshold | assumes 50 | -0.03% | 0.00% |
| best passages | haiku-5.5 | always whole | none | 21.53% | 1.52% |
| best passages | haiku-5.5 | always inner | none | 0.08% | 0.01% |
| best passages | haiku-5.5 | whole up to 1,200 | none | 0.08% | 0.01% |
| best passages | haiku-5.5 | whole up to 4,000 | none | 0.03% | 0.00% |
| best passages | haiku-5.5 | share rule 0.8 | none | 0.00% | 0.00% |
| best passages | haiku-5.5 | per-regime pick | none | -3.26% | -0.23% |
| best passages | haiku-5.5 | break-even, blind | told | -3.31% | -0.23% |
| best passages | haiku-5.5 | break-even, blind | assumes 1 | 11.31% | 0.80% |
| best passages | haiku-5.5 | break-even, blind | assumes 10 | 8.26% | 0.58% |
| best passages | haiku-5.5 | break-even, blind | assumes 20 | 2.08% | 0.15% |
| best passages | haiku-5.5 | break-even, blind | assumes 50 | -0.23% | -0.02% |
| best passages | haiku-5.5 | tuned threshold | told | -2.97% | -0.21% |
| best passages | haiku-5.5 | tuned threshold | assumes 1 | 12.23% | 0.86% |
| best passages | haiku-5.5 | tuned threshold | assumes 10 | 9.47% | 0.67% |
| best passages | haiku-5.5 | tuned threshold | assumes 20 | 1.74% | 0.12% |
| best passages | haiku-5.5 | tuned threshold | assumes 50 | -0.24% | -0.02% |
| best passages | sonnet-5.5 | always whole | none | 37.42% | 4.39% |
| best passages | sonnet-5.5 | always inner | none | 0.04% | 0.00% |
| best passages | sonnet-5.5 | whole up to 1,200 | none | 0.04% | 0.00% |
| best passages | sonnet-5.5 | whole up to 4,000 | none | 0.57% | 0.07% |
| best passages | sonnet-5.5 | share rule 0.8 | none | 0.00% | 0.00% |
| best passages | sonnet-5.5 | per-regime pick | none | -0.11% | -0.01% |
| best passages | sonnet-5.5 | break-even, blind | told | 0.27% | 0.03% |
| best passages | sonnet-5.5 | break-even, blind | assumes 1 | 6.16% | 0.72% |
| best passages | sonnet-5.5 | break-even, blind | assumes 10 | 2.65% | 0.31% |
| best passages | sonnet-5.5 | break-even, blind | assumes 20 | 0.88% | 0.10% |
| best passages | sonnet-5.5 | break-even, blind | assumes 50 | -0.12% | -0.01% |
| best passages | sonnet-5.5 | tuned threshold | told | 0.22% | 0.03% |
| best passages | sonnet-5.5 | tuned threshold | assumes 1 | 5.65% | 0.66% |
| best passages | sonnet-5.5 | tuned threshold | assumes 10 | 2.51% | 0.29% |
| best passages | sonnet-5.5 | tuned threshold | assumes 20 | 1.17% | 0.14% |
| best passages | sonnet-5.5 | tuned threshold | assumes 50 | -0.06% | -0.01% |
| best passages | opus-5.5 | always whole | none | 37.42% | 4.39% |
| best passages | opus-5.5 | always inner | none | 0.04% | 0.00% |
| best passages | opus-5.5 | whole up to 1,200 | none | 0.04% | 0.00% |
| best passages | opus-5.5 | whole up to 4,000 | none | 0.57% | 0.07% |
| best passages | opus-5.5 | share rule 0.8 | none | 0.00% | 0.00% |
| best passages | opus-5.5 | per-regime pick | none | -0.11% | -0.01% |
| best passages | opus-5.5 | break-even, blind | told | 0.27% | 0.03% |
| best passages | opus-5.5 | break-even, blind | assumes 1 | 6.16% | 0.72% |
| best passages | opus-5.5 | break-even, blind | assumes 10 | 2.65% | 0.31% |
| best passages | opus-5.5 | break-even, blind | assumes 20 | 0.88% | 0.10% |
| best passages | opus-5.5 | break-even, blind | assumes 50 | -0.12% | -0.01% |
| best passages | opus-5.5 | tuned threshold | told | 0.22% | 0.03% |
| best passages | opus-5.5 | tuned threshold | assumes 1 | 5.65% | 0.66% |
| best passages | opus-5.5 | tuned threshold | assumes 10 | 2.51% | 0.29% |
| best passages | opus-5.5 | tuned threshold | assumes 20 | 1.17% | 0.14% |
| best passages | opus-5.5 | tuned threshold | assumes 50 | -0.06% | -0.01% |
| best passages | fable-5.2 | always whole | none | 41.72% | 6.05% |
| best passages | fable-5.2 | always inner | none | 0.03% | 0.00% |
| best passages | fable-5.2 | whole up to 1,200 | none | 0.03% | 0.00% |
| best passages | fable-5.2 | whole up to 4,000 | none | 0.72% | 0.10% |
| best passages | fable-5.2 | share rule 0.8 | none | 0.00% | 0.00% |
| best passages | fable-5.2 | per-regime pick | none | -0.01% | 0.00% |
| best passages | fable-5.2 | break-even, blind | told | 0.26% | 0.04% |
| best passages | fable-5.2 | break-even, blind | assumes 1 | 1.34% | 0.19% |
| best passages | fable-5.2 | break-even, blind | assumes 10 | 0.71% | 0.10% |
| best passages | fable-5.2 | break-even, blind | assumes 20 | 0.16% | 0.02% |
| best passages | fable-5.2 | break-even, blind | assumes 50 | -0.09% | -0.01% |
| best passages | fable-5.2 | tuned threshold | told | 0.41% | 0.06% |
| best passages | fable-5.2 | tuned threshold | assumes 1 | 1.54% | 0.22% |
| best passages | fable-5.2 | tuned threshold | assumes 10 | 1.24% | 0.18% |
| best passages | fable-5.2 | tuned threshold | assumes 20 | 0.15% | 0.02% |
| best passages | fable-5.2 | tuned threshold | assumes 50 | -0.05% | -0.01% |
| grep-2call | haiku-5.5 | always whole | none | 0.00% | 0.00% |
| grep-2call | haiku-5.5 | always inner | none | 47.03% | 3.98% |
| grep-2call | haiku-5.5 | whole up to 1,200 | none | 47.03% | 3.98% |
| grep-2call | haiku-5.5 | whole up to 4,000 | none | 43.00% | 3.63% |
| grep-2call | haiku-5.5 | share rule 0.8 | none | 37.53% | 3.17% |
| grep-2call | haiku-5.5 | per-regime pick | none | -2.19% | -0.18% |
| grep-2call | haiku-5.5 | break-even, blind | told | -2.56% | -0.22% |
| grep-2call | haiku-5.5 | break-even, blind | assumes 1 | -0.94% | -0.08% |
| grep-2call | haiku-5.5 | break-even, blind | assumes 10 | -1.64% | -0.14% |
| grep-2call | haiku-5.5 | break-even, blind | assumes 20 | -1.88% | -0.16% |
| grep-2call | haiku-5.5 | break-even, blind | assumes 50 | -2.08% | -0.18% |
| grep-2call | haiku-5.5 | tuned threshold | told | -2.57% | -0.22% |
| grep-2call | haiku-5.5 | tuned threshold | assumes 1 | -0.85% | -0.07% |
| grep-2call | haiku-5.5 | tuned threshold | assumes 10 | -1.31% | -0.11% |
| grep-2call | haiku-5.5 | tuned threshold | assumes 20 | -1.49% | -0.13% |
| grep-2call | haiku-5.5 | tuned threshold | assumes 50 | -2.10% | -0.18% |
| grep-2call | sonnet-5.5 | always whole | none | 0.00% | 0.00% |
| grep-2call | sonnet-5.5 | always inner | none | 15.34% | 2.37% |
| grep-2call | sonnet-5.5 | whole up to 1,200 | none | 15.34% | 2.37% |
| grep-2call | sonnet-5.5 | whole up to 4,000 | none | 13.22% | 2.04% |
| grep-2call | sonnet-5.5 | share rule 0.8 | none | 10.01% | 1.55% |
| grep-2call | sonnet-5.5 | per-regime pick | none | -4.86% | -0.75% |
| grep-2call | sonnet-5.5 | break-even, blind | told | -5.13% | -0.79% |
| grep-2call | sonnet-5.5 | break-even, blind | assumes 1 | -3.26% | -0.50% |
| grep-2call | sonnet-5.5 | break-even, blind | assumes 10 | -3.60% | -0.56% |
| grep-2call | sonnet-5.5 | break-even, blind | assumes 20 | -4.08% | -0.63% |
| grep-2call | sonnet-5.5 | break-even, blind | assumes 50 | -5.10% | -0.79% |
| grep-2call | sonnet-5.5 | tuned threshold | told | -5.18% | -0.80% |
| grep-2call | sonnet-5.5 | tuned threshold | assumes 1 | -3.02% | -0.47% |
| grep-2call | sonnet-5.5 | tuned threshold | assumes 10 | -3.80% | -0.59% |
| grep-2call | sonnet-5.5 | tuned threshold | assumes 20 | -3.93% | -0.61% |
| grep-2call | sonnet-5.5 | tuned threshold | assumes 50 | -5.10% | -0.79% |
| grep-2call | opus-5.5 | always whole | none | 0.00% | 0.00% |
| grep-2call | opus-5.5 | always inner | none | 15.34% | 2.37% |
| grep-2call | opus-5.5 | whole up to 1,200 | none | 15.34% | 2.37% |
| grep-2call | opus-5.5 | whole up to 4,000 | none | 13.22% | 2.04% |
| grep-2call | opus-5.5 | share rule 0.8 | none | 10.01% | 1.55% |
| grep-2call | opus-5.5 | per-regime pick | none | -4.86% | -0.75% |
| grep-2call | opus-5.5 | break-even, blind | told | -5.13% | -0.79% |
| grep-2call | opus-5.5 | break-even, blind | assumes 1 | -3.26% | -0.50% |
| grep-2call | opus-5.5 | break-even, blind | assumes 10 | -3.60% | -0.56% |
| grep-2call | opus-5.5 | break-even, blind | assumes 20 | -4.08% | -0.63% |
| grep-2call | opus-5.5 | break-even, blind | assumes 50 | -5.10% | -0.79% |
| grep-2call | opus-5.5 | tuned threshold | told | -5.18% | -0.80% |
| grep-2call | opus-5.5 | tuned threshold | assumes 1 | -3.02% | -0.47% |
| grep-2call | opus-5.5 | tuned threshold | assumes 10 | -3.80% | -0.59% |
| grep-2call | opus-5.5 | tuned threshold | assumes 20 | -3.93% | -0.61% |
| grep-2call | opus-5.5 | tuned threshold | assumes 50 | -5.10% | -0.79% |
| grep-2call | fable-5.2 | always whole | none | 0.00% | 0.00% |
| grep-2call | fable-5.2 | always inner | none | 8.15% | 1.58% |
| grep-2call | fable-5.2 | whole up to 1,200 | none | 8.15% | 1.58% |
| grep-2call | fable-5.2 | whole up to 4,000 | none | 6.45% | 1.25% |
| grep-2call | fable-5.2 | share rule 0.8 | none | 3.78% | 0.73% |
| grep-2call | fable-5.2 | per-regime pick | none | -4.87% | -0.94% |
| grep-2call | fable-5.2 | break-even, blind | told | -5.17% | -1.00% |
| grep-2call | fable-5.2 | break-even, blind | assumes 1 | -4.00% | -0.78% |
| grep-2call | fable-5.2 | break-even, blind | assumes 10 | -4.57% | -0.89% |
| grep-2call | fable-5.2 | break-even, blind | assumes 20 | -4.88% | -0.95% |
| grep-2call | fable-5.2 | break-even, blind | assumes 50 | -5.48% | -1.06% |
| grep-2call | fable-5.2 | tuned threshold | told | -5.21% | -1.01% |
| grep-2call | fable-5.2 | tuned threshold | assumes 1 | -4.00% | -0.78% |
| grep-2call | fable-5.2 | tuned threshold | assumes 10 | -4.71% | -0.91% |
| grep-2call | fable-5.2 | tuned threshold | assumes 20 | -4.77% | -0.93% |
| grep-2call | fable-5.2 | tuned threshold | assumes 50 | -5.48% | -1.06% |
