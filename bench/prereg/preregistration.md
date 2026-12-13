# Preregistration: break-even read rule, zero-cost study

13 December 2026 · KushagraSharma95

This preregistration fixes what the zero-cost study tests and what counts as success or failure, before the held-out data is opened. Part A is an offline test with no model calls. Part B covers live sessions and is fixed in an addendum once the route is chosen. Status: signed off by the author on 13 December 2026 and frozen. Changed on 13 December 2026 after the first draft was sent: the definition of the rule now says what the rule is told, a report on unknown session length was added, and a fifth hypothesis, A5, tests the rule when it is not told the session length. The definition of cost now says that it is the part that depends on the read, and a report gives every excess as a share of the session's cost as well.

## What has already been seen

The rule under test was designed after looking at earlier results, so it needs data that nothing has looked at. This table states how far each data set has been used.

| Data | What has been done with it |
| --- | --- |
| QASPER train, 2,101 kept questions | Calibration in the pilot. It stays the only calibration data |
| QASPER dev, 892 kept questions | Tested in the pilot. The size-conditioned rule and the tuned threshold were added after seeing these results |
| ConditionalQA train and dev | Calibrated and tested in the pilot |
| QASPER test, 1,451 questions in 416 documents, 1,310 kept | Downloaded on 13 December 2026 and loaded to check its structure: counts, exclusion reasons and total size. No retrieval, reading, policy or cost has been computed on it |
| QuALITY dev | Downloaded and loaded to check its structure only. It has no evidence annotations, so Part A cannot use it |

The pilot's results are public in `bench/results/pilot` on the branch `bench/read-policy`. Four live test sessions on 13 December 2026 used two documents from the QASPER train split and nothing else.

## Part A: offline test on the QASPER test split

Part A makes no model calls. It runs the pilot's pipeline once on the 1,310 kept questions of the QASPER test split, with every parameter taken from the train split. Five hypotheses are fixed here, each with the result that would count as a pass.

| Hypothesis | Passes if | Pilot value, QASPER dev |
| --- | --- | --- |
| A1, primary. The size-conditioned break-even rule is safe | Its excess is at most 5.0% in every one of the 324 settings | Largest excess 1.7% |
| A2. Every fixed policy fails somewhere | Each of the five fixed policies has an excess of at least 25% in at least one setting | Largest excess between 59% and 243% |
| A3. Passage search misses much of the evidence on human-written questions | Recall of BM25 nodes, top 4, has a 95% interval whose upper end is below 80% | 65.7%, interval 62.1 to 69.1 |
| A4. The rule is as safe as a threshold tuned for each setting | Its largest excess is at most 1.0 point above the tuned threshold's largest excess | 1.7% against 3.0% |
| A5. Without a forecast of the session length, the rule is still safer than every fixed policy | For each of the three readers, the rule that assumes 20 later calls has a largest excess below that of each of the five fixed policies | 10.4% against 22.5%, 13.0% against 44.3% and 2.9% against 18.6% |

The terms mean the following.

- **Setting.** One partial reader, one price profile, one context size, one number of later calls and one tool-call size. There are three readers (BM25 nodes top 4, the BM25 passage reader chosen on train, grep with two calls), four profiles (Haiku 5.5, Sonnet 5.5, Opus 5.5, Fable 5.2), three context sizes (5,000, 50,000 and 150,000 tokens), three numbers of later calls (1, 10, 50) and three tool-call sizes (60, 150, 400 tokens). That gives 324. Opus 5.5 and Sonnet 5.5 have the same price ratios, so 81 of the settings repeat 81 others.
- **Cost.** The mean predicted cost per kept question. A hit means the reader delivered every evidence unit of at least one annotator. A miss costs one more call that reads the rest of the file. The cost is the part that depends on the read: the ledger cost of the session with the read, minus the ledger cost of the same session with an empty read. The second term is the shared part of the session.
- **Excess.** A policy's cost divided by the cost of the cheapest fixed policy in the same setting, minus one. The five fixed policies are: always whole, always partial, whole up to 1,200 tokens, whole up to 4,000 tokens, and the share rule at 0.8. The excess is a share of the read's cost as defined above, and not of the session's cost. Every bar in this document is on this excess.
- **Size-conditioned break-even rule.** It is told the setting: the prices, the context size, the number of later calls and the tool-call size. About the question it uses only the file's size, with the train values of its size decile. It reads the whole file when the break-even formula says so. The code calls it `break-even, blind`.
- **Tuned threshold.** It reads whole up to a file size chosen on train for each setting.
- **Interval.** A bootstrap interval that resamples documents, with 2,000 resamples and seed 0.

These costs are predictions from the cost model at list prices. They are not metered and not billed. Part A therefore tests whether the rule and the retrieval gap hold on new questions, and says nothing about how a real agent behaves. A1 and A4 are about rules that are told the number of later calls. A real harness has to forecast that number, and the paragraph on session length in the next section covers the difference. A5 is about the rule when it is not told that number.

## How Part A is frozen and run

Everything that could change a result is fixed before the test split is read.

1. **Calibration.** Only QASPER train is used. The run recomputes the train values and stops unless they equal the ones the pilot published: miss rates, size deciles, the choice of passage reader and the tuned thresholds.
2. **Bars.** The bars of A1 to A4 are written to a file in the repository. Its SHA-256 goes into this document, and the run refuses to start without that value. The bar of A5 is fixed by the frozen copy of this document, which is in the same commit. The code reports the numbers of A5 and prints no pass or fail for it.
3. **Code.** The commit that holds the bars file, the confirmatory stage and the share stage is pushed to GitHub before the run. The push is the public timestamp.
4. **Exclusions.** The pilot's rules apply unchanged: unanswerable questions, questions whose evidence is only tables or figures, questions with no evidence, and evidence that cannot be found in the text. On the test split they leave 1,310 of 1,451 questions.
5. **One run.** The test split is run once, with seed 0. A rerun is allowed only after a technical failure, with the same commit and bars file, and the write-up reports it.
6. **Token counts.** Sizes come from the benchmark's estimator, as in the pilot. On two papers, real Haiku 5.5 counts were 13% and 16% higher. The run therefore also reports every result with all document and read sizes multiplied by 1.15. That check has no bar.

**Uncertainty.** The bars apply to the values computed on the full test split. For each policy's worst setting, the run also reports a 95% bootstrap interval of its excess, resampling documents. Those intervals have no bar.

**Session length.** A1 and A4 apply to rules that are told the setting, including the number of later calls. A real harness knows the context size and the prices and has to forecast the number of later calls. The run therefore also reports the size-conditioned rule and the tuned threshold when they assume 1, 10, 20 or 50 later calls in place of the true number. 20 is the mean of the three session lengths, rounded to a whole call. They decide with the assumed number, and every read is priced with the true one.

For each assumption the run reports the largest excess over the 324 settings with a 95% bootstrap interval at that setting, the mean excess, the number of settings above 5.0%, and the largest excess for each partial reader beside that of each fixed policy. It also reports the cost over a workload that holds each of the 27 session shapes once, against the best single fixed policy for that workload, with a 95% bootstrap interval. Of these reports, only the comparison in A5 has a bar.

**How A5 is read.** A5 uses the largest excess for each partial reader. The summary file of the run lists those values under `session_length`, `max_excess_by_inner`. For each of the three readers, the value of `break-even, blind` with 20 assumed calls has to be below the value of each of the five fixed policies. The values are compared as the summary file prints them. A5 covers sessions of 1 to 50 later calls, which is the range of the settings. A workload with a different mix of session lengths would call for a different assumption.

On the QASPER dev split, which has already been seen, assuming 20 raised the rule's largest excess from 1.7% to 13.0%, and assuming 10 raised it to 20.7%. With each reader the rule that assumes 20 stayed below the best fixed policy: 10.4% against 22.5%, 13.0% against 44.3% and 2.9% against 18.6%. A rule that assumes 1 or 50 did not: with the first reader it reached 31.0% and 25.8%. On the mixed workload the rule that assumes 20 stayed within 1% of the best single fixed policy for two of the three readers, with intervals that include zero, and was 0.8% to 3.4% cheaper for the third.

**Share of the session.** The excess is a share of the read's cost. The write-up also gives it as a share of what the session costs from the question on. For a setting, the shared part is the ledger cost of the same session with an empty read: the user message, the tool call, the answer and the later calls, with the context read from the cache on every call. A policy's excess on the session's cost is its cost minus the cost of the cheapest fixed policy, divided by the sum of the shared part and the cost of the cheapest fixed policy. The read's share of the session is the cost of the cheapest fixed policy divided by the same sum.

The write-up reports the smallest, median and largest read's share over the 324 settings. For each partial reader it reports the largest excess on the session's cost of every policy, and of the size-conditioned rule and the tuned threshold under each assumed number of later calls. For the workload of the 27 session shapes it reports each difference to the best single fixed policy, divided by the sum of the shared parts and that policy's cost. These figures are computed after the run by the benchmark's share stage, at the commit of the run, from the costs as the summary file prints them and the benchmark's ledger function, and the data is not read again. They have no bar.

On the QASPER dev split the read's share was between 3.7% and 74.4%, with a median of 22.8%. The largest excess on the session's cost was between 31.9% and 39.0% for the five fixed policies and 0.8% for the size-conditioned rule that is told the session. For the rule that assumes 20 later calls it was 1.7%, 2.0% and 1.4% with the three readers, against 3.6%, 7.1% and 10.3% for the best fixed policy.

| Frozen item | Value |
| --- | --- |
| Test data file, `qasper-test-v0.3.json`, SHA-256 | `6e29ad410e6e39aa1936017fb965b30a20eb2e7751997f55b97c9d281aa884e5` |
| Pilot calibration, `bench/results/pilot/predict_summary.json`, SHA-256 | `f18c3404181a3767604c71bef0c17bde34b32489caa3b4d3f756fd7e2b3b620a` |
| Bars file, `bench/prereg/bars.json`, SHA-256 | `648581601c3eb6b9a3f2333c338cd51c913bee18989a7b4a62f4973c371838ea` |
| Code commit | The commit that adds this file to the repository |

## Part B: live sessions

Part B measures what Part A cannot: how a real agent behaves, and whether real token records match the accounting. It runs only on the route the author chooses, and it is dropped if that choice is offline only. Its design is fixed here. Its sample sizes are fixed in an addendum, after 20 trial runs on train questions show what a run uses from the plan's allowance.

**Design.** A random sample of kept QASPER test questions is drawn with a fixed seed, in three groups by file size. Each question runs twice in fresh sessions: once reading the whole file, and once with passage search (BM25 nodes, top 4), after which the agent may still read the whole file. Haiku 5.5 is the main model. Sonnet 5.5, Opus 5.5 and Fable 5.2 get smaller samples if the allowance permits.

**Order.** Part A runs first. Then the predicted cost of both arms for every sampled question is committed and pushed. Only then does a live session touch a test question.

| Measure | Fixed in advance |
| --- | --- |
| B1. Cache accounting | The share of calls whose cache read equals the previous call's cache read plus cache write is reported. Sessions where it fails are analysed, not dropped |
| B2. Predicted cost | Passes if the predicted sign of the cost difference between the two arms is right in at least 80% of pairs, and the median absolute error of predicted session cost is at most 15% |
| B3. Going back for the whole file | Passes if the agent reads the whole file more often after a retrieval miss than after a hit, with a one-sided 97.5% bound above zero. Both rates are reported with intervals |
| B4. Answer quality | Answer F1 against the gold answers, whole against passages. Equal quality within 3 points is claimed only for a model with at least 870 pairs. Below that, the difference and its interval are reported without a claim |

The cost model's main scenario assumes that an agent always goes back after a miss and never after a hit. B3 measures how far real behaviour is from that, and the write-up recomputes Part A's results with the measured rates.

**What each route can deliver.**

|  | Claude Code on the Mac | Cloud sessions |
| --- | --- | --- |
| Output tokens | Complete for every run | Only for a session's last call, estimated otherwise |
| Tools the agent can see | A fixed short list, with connectors switched off | Every connected tool |
| Built-in prompt | Claude Code's own, recorded per run | About 57,300 tokens, fixed and not visible |
| Repeatable by other people | Yes, with Claude Code and a subscription | No |
| Cost figure | List price times recorded tokens, beside the tool's own estimate | List price times recorded tokens |

On either route the cost is an estimate at list prices, not a bill, and the sessions use the plan's weekly allowance.

## Reporting and deviations

Every result is published, whether its bar passes or fails.

- A failed bar is reported as a failure, with its number, in the write-up's summary of results.
- If A1 fails, the write-up does not claim that the rule is safe. It reports where the rule failed and by how much. If A5 fails, the write-up does not claim that the rule beats the fixed policies when the session length is unknown.
- Results on data seen before this preregistration are labelled exploratory. That covers the whole pilot.
- Analyses added after the test split is opened are labelled as added afterwards.
- Any deviation from this document is listed in the write-up with its reason.
- The frozen copy of this document is a Markdown file in the repository, in the same commit as the bars file.

## Sign-off

The author signs off by replying in the project thread. After that reply, the bars file and a frozen copy of this document are committed and pushed, the two empty values above are filled in, and Part A runs once. The author signed off on 13 December 2026 at 15:50 UTC, by choosing the option "Sign off as written" in the project thread. Since the sign-off, only the status wording in the first paragraph, this record and the two frozen values have changed.

Six points in this draft are worth a look before signing. The fourth, fifth and sixth follow the list.

1. The bar for A1, 5.0%, is the claim the write-up will make. A lower bar is a stronger claim with a higher risk of failing.
2. Calibration uses train only, although dev could be added. Train only keeps the rule exactly as the pilot published it.
3. Part A covers one corpus. A second untouched corpus would need its own short preregistration.

The fourth and fifth choices were added on 13 December 2026, after the first draft had been sent. A1 and A4 test a rule that is told how many calls follow the read. On the dev split a rule without that forecast went above 5%, so the write-up claims that safety only for a rule with a correct forecast. A5 tests what is left without a forecast: whether the rule that assumes 20 later calls still has a smaller worst case than every fixed policy with the same reader. Like the other bars, it comes from the dev split and is tested on new questions. A5 was added after the code of the test had been pushed. The code therefore reports its numbers, and the verdict is read from them as the paragraph on session length states.

The sixth point was added on the same day. It concerns the scale of every figure. The bars are on the read's cost, the part of a session's cost that the read decides. As a share of the session's cost the same differences are smaller, and the report on the share of the session gives them. A2 should be read with that report. On the dev split, with the first reader, always whole was up to 38.4% above the best fixed policy on the session's cost, and the other four fixed policies were at most 4.2% above it.
