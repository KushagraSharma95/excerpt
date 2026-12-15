# Addendum 1 to the test plan: sizes and measures of the live sessions

14 December 2026 · KushagraSharma95

Frozen copy of the addendum as the author signed it, with the corrections and notes listed in its last section. "The test plan" and "the frozen plan" are the preregistration in `preregistration.md`.

This addendum fixes the sample sizes and the exact computations of Part B, the live sessions, as the test plan frozen on 13 December 2026 requires. It changes no bar and no word of the frozen plan. Status: signed off on 14 December 2026; no live session has touched a test question.

## What the 20 trial sessions showed

The agent never went back for the rest of a file, not even after the search had missed the evidence. The frozen cost model's main scenario assumes that it always does. Everything else behaved as the plan expects.

Ten QASPER train questions ran twice on 14 December 2026, once per arm, with Claude Haiku 5.5 in Claude Code 2.1.326. All 20 sessions finished cleanly. No test question was involved.

| What | Result |
| --- | --- |
| Model calls per session | 2 in all 20: one to read, one to answer |
| Use per session | mean 12,144 token units, worth $0.0012 at list prices; mean 4.0 seconds |
| Fixed prompt | 3,951 to 3,976 tokens; 3,268 of them read from the cache in all 20 |
| Real tokens of a tool result over our estimate | median 1.13 (1.05 to 1.28) |
| Cache accounting rule of B1 | held in 20 of 20 |
| Our price against Claude Code's own estimate | equal in 20 of 20 |
| Passage search cheaper than the whole file | 10 of 10 pairs; median 0.53 of the whole-file session's cost |
| Agent read again after its first read | 0 of 20 sessions; the passage arm had missed the evidence in 3 of its 10 |
| Live hit or miss equal to the offline one | 10 of 10 |
| Answer F1 | whole file 44.0, passages 42.8; 10 pairs are far too few to compare |

A token unit is the price of one uncached Haiku input token. A session's units are input + 1.25 x cache write + 0.1 x cache read + 5 x output.

## Runs and sizes

The main run is 960 test questions, 320 from each size group, each run once per arm: 1,920 sessions with Claude Haiku 5.5. That is 90 pairs above the 870 that B4 needs, as a margin for sessions that fail.

| Run | Questions | Instruction | Pairs | Sessions | What it is for |
| --- | --- | --- | --- | --- | --- |
| Calibration | 150 train, 50 per size group | neutral | 150 | 300 | Fixes the constants of the predictions |
| Exploratory | the same 150 train questions | urged | 150 | 300 | Shows whether an explicit instruction makes the agent read again. Labelled exploratory; it enters no bar |
| Main | 960 test, 320 per size group | neutral | 960 | 1,920 | B1 to B4 |

**Sampling.** Questions are drawn from the saved rows of the offline run of 13 December 2026: 2,101 kept train questions and 1,310 kept test questions. The test file is not opened to draw the sample. Size groups are thirds of a split by file size. The test thresholds are 5,107 and 7,835 tokens (our estimate), which gives groups of 433, 440 and 437 questions. Within a group, questions are taken in the order of a hash of the seed 20261215 and the question id. The ten trial questions are left out of the calibration sample.

**Smaller samples for the other models (the optional part).** Claude Sonnet 5.5, Claude Opus 5.5 and Claude Fable 5.2 each get 15 train pairs (5 per size group) for their own constants, then 60 test pairs (20 per size group): 150 sessions per model. These are the first questions of the Haiku plans, so every model answers the same questions. Their results are reported with intervals and without a verdict. The bars are read on Haiku, the plan's main model.

| Part | Sessions | Worth at list prices | Time on the Mac |
| --- | --- | --- | --- |
| Haiku: the three runs | 2,520 | about $3 | about 4 hours |
| Other models: three samples | 450 | roughly $25 to $45 | about 2 to 3 hours |

Every session is taken from the weekly allowance of the subscription. Nothing is billed. The worth and the times are estimates from the trial; larger models write more and think longer.

## Two predictions, one verdict

Two predicted costs per arm are committed for every sampled test question before any test session runs. B2's verdict is read on prediction M alone.

| Prediction | What it assumes about reading again | Standing |
| --- | --- | --- |
| M, the main scenario | The agent reads the rest of the file after an offline miss and never after an offline hit | The frozen cost model's own scenario. B2's bar is read on it |
| C, calibrated | The agent reads again as often as it did in the calibration run, counted separately after offline hits and offline misses | Added by this addendum, after the trial sessions. Reported beside M, without a verdict |

An offline hit means that, in the offline run, the top 4 sections for the question text held every evidence passage of at least one annotator. That holds for 67.9% of the kept test questions.

Both predictions use the same token constants. Each is a median over the calibration sessions: the uncached input, the cached part of the fixed prompt, the first call's cache write, the output of a tool call, the output of an answer, the ratio of real to estimated tokens of a tool result, and the header a tool result adds.

A predicted session is a list of model calls, priced exactly like a measured one:

- The first call reads the cached prompt, writes the question and outputs the tool call.
- The answer call reads everything before it, writes the tool call and the tool result, and outputs the answer.
- With a second read, one more call of the same shape sits between the two.

The first tool result is the whole file in one arm and the offline top 4 sections in the other. A second read is priced as the rest of the file in the passage arm, and as the one-line reply "nothing left" in the whole-file arm. Prediction C weights the two shapes by the calibrated shares.

**Expected outcome, written before the data.** If the main run looks like the trial, B2 fails its sign bar under M. M predicts that passage search is the dearer arm after every offline miss, which is 32% of the test questions, while the trial found it cheaper every time. The sign would then be right in about 68% of pairs, below the bar of 80%. B3 would fail as well, because the agent does not go back. Both would be reported as failures, as the frozen plan requires.

## How each measure is computed

The four measures and their bars are those of the frozen plan. This table fixes how each is computed from the session records of the main run.

| Measure | Exact computation | Bar from the frozen plan |
| --- | --- | --- |
| B1, cache accounting | Over every model call after the first in usable sessions: does its cache read equal the previous call's cache read plus cache write? The share that holds is reported. Sessions where it fails are listed and analysed, not dropped | None. Reported |
| B2, predicted cost | Over complete pairs. Sign: the share of pairs in which predicted and measured cost difference, whole file minus passages, have the same sign; a zero difference counts as wrong. Error: the median over all sessions of the absolute difference between predicted and measured cost, divided by the measured cost | Sign right in at least 80% of pairs, and median error at most 15%. Read on prediction M |
| B3, going back | Over the passage-arm sessions of complete pairs whose first read returned sections and not the whole file; a file of four sections or fewer comes whole and is counted apart. Miss: the first read did not deliver every evidence passage of any one annotator, judged on what the session received. Event: the whole file had been delivered by the end of the session. Reported: both rates, and the rate after a miss minus the rate after a hit | The 2.5th percentile of the bootstrap distribution of that difference is above zero |
| B4, answer quality | Token F1 of the final answer line against the gold answers; 0 when there is no final answer line. The mean paired difference, passages minus whole file, in points, with a 95% interval | "Equal within 3 points" is claimed only with at least 870 complete pairs and an interval inside -3 to +3. Otherwise the difference and its interval are reported without a claim |

Rules that all four share:

- **Usable session.** The agent ran to its end: a normal end, an answer without a final answer line, the turn limit, or the budget cap. A session that still ends in an error or a timeout after one retry, a guard stop or an interruption is not usable. Those are counted by kind and arm, never silently dropped.
- **Complete pair.** Both sessions of a question are usable.
- **Measured cost.** The session's token units at list prices, from the token counts Claude Code reports for each model call.
- **Intervals.** Percentile bootstrap that resamples papers, so the questions of one paper stay together; 10,000 resamples; seed 20261215. The two rates of B3 also get plain Wilson intervals.

Reported beside the bars, without a bar of their own: every measure by size group, B2's error by arm, B4 split by hit and miss, how often and by how much the passage arm was cheaper, the sequences of tool calls, and the sessions that started with a cold cache.

## Fixed settings

Both arms get the same instructions and the same two tools, so the agent cannot tell the arms apart before it reads.

| Setting | Value |
| --- | --- |
| Tool | Claude Code 2.1.326 in print mode on the author's Mac, signed in with the Claude subscription. No API key. The version is recorded for every run; a change during the study is reported |
| Models | claude-haiku-5-5 for the three runs. claude-sonnet-5-5, claude-opus-5-5 and claude-fable-5-2 for the smaller samples. No effort or thinking option is passed |
| Tools the agent has | read_file(path, query) and read_more(path), served by the study's own tool server. Built-in tools, user settings and connectors are switched off. A session that shows any other tool, server or plugin stops the run |
| Whole-file arm | The first read returns the whole file |
| Passage arm | The first read returns the top 4 sections by BM25 for the agent's own query. read_more returns the rest of the file. Another read_file returns the top 4 for the new query, without the sections already sent |
| Sessions | A fresh session per question and arm. The question starts with a random tag, so only the fixed prompt can come from the cache. Cache lifetime 5 minutes |
| Limits per session | 8 turns; 300 seconds; one retry after an error or a timeout; a cap on Claude Code's own cost estimate of $0.25 for Haiku, $1 for Sonnet, $2 for Opus and $4 for Fable. The cap guards against a runaway session; nothing is billed |
| Order | Size groups alternate. A question's two sessions run back to back. A hash of the seed and the question id decides which arm goes first |
| Seed | 20261215 for sampling, order and resampling |
| Prices | The list prices of the cost model, read on 12 December 2026 |

**Neutral instruction.** The text used in the trial, kept in `bench/ogbench/cc/spec.py`. It says that the file is not in the agent's context, that the agent should read it with its tools, that it may read more if what it has read does not contain the answer, and that the answer ends with one line "Final answer: ...".

**Urged instruction, exploratory run only.** The same text, with the reading paragraph replaced by: "When the user asks a question about a file, the file is not in your context. Read it with the tools you have been given, then answer from what you read. The first line of a tool result says whether you got the whole file or selected sections. If you got selected sections and they do not clearly contain the answer, read the rest of the file with read_more before you answer. Say that the file does not contain the answer only after you have read the whole file."

**One clarification of the frozen plan.** The offline run searched with the question text. In a live session the agent writes the query itself. The predictions use the offline result. B3, and the split of B4 by hit and miss, use what the session received.

## Stop rules and the allowance

No run can cost money, and every run stops by itself before it takes more of the week's allowance than agreed here.

- **No paid call.** Before every command the runner checks that Claude Code is signed in with the subscription and that no API key is in play. A session that reports extra usage, another model or a reached limit stops the run.
- **Ceiling on the weekly allowance.** After each session the runner reads the weekly usage that Claude Code reports. A run stops when that reading reaches 40%. A higher ceiling needs the author's word.
- **Guard stops.** A run that a guard stopped starts again only with an explicit acknowledgement. Every such stop is reported.
- **Start.** The first run starts after the weekly allowance resets on 15 December 2026 at 01:00, Dublin time. Before the reset the reading stood at 81%.
- **Estimate.** The Haiku runs should take less than one point of the weekly allowance, the three smaller samples roughly 3 to 11 points. The worth of a point is not published, so this is an estimate from this week's use. The smaller samples run in rising order of price, Sonnet, then Opus, then Fable, and the reading is checked after each.

## Order of steps and what is published

The predictions for the test questions are public before the first test session starts, and the commit times show it.

1. Calibration run on the 150 train questions.
2. The constants of the predictions are computed from the calibration sessions. The exploratory run follows; it feeds nothing.
3. Predictions M and C for the 960 test questions are written, committed and pushed to the public branch, with SHA-256 hashes of the plan, the offline table, the constants and the predictions.
4. On the Mac the runner checks the plan against the data and against the pushed predictions. It refuses to start a main run without them.
5. Main run, in plan order. It may pause and resume; a pause shows as a cold start, and cold starts are reported.
6. The session records leave the Mac as export lines: token counts, flags and scores, no text. They are committed to the branch. The analysis reads only those lines.
7. For each further model, if chosen: its 15 train pairs, its constants, its predictions pushed, then its 60 test pairs.
8. Part A's results are recomputed with the measured rates of reading again, as the frozen plan says.

The repository gets the plans, the reduced offline table, the constants, the predictions, the export lines, the analysis and its code. Raw session files, which hold the text of the answers, stay on the Mac.

## What this addendum leaves out

- **Reserve.** 350 kept test questions are not used by Part B. They stay untouched, as does the QuALITY dev split.
- **The urged instruction on test questions.** It is not part of this addendum. A run of that kind needs a further addendum, signed before any such session.
- **Trial and technical sessions.** The 20 trial sessions and the short technical sessions on a built-in document are reported separately and enter no measure.
- **Later changes.** A change to this addendum after sign-off is a dated deviation, listed with its reason.

## Sign-off and corrections

- **Signed off** by the author on 14 December 2026 at 20:41, Dublin time, with the optional part: the smaller samples for Sonnet, Opus and Fable are included.
- **Correction of 14 December 2026, 21:40.** The median cost ratio of the trial is 0.53. The signed text said 0.54, a rounding slip. No size, rule or bar changes.
- **Notes of 15 December 2026, written before the first session of the runs above.** They add procedure and change no size, no measure and no bar.
    1. *Rounding at a bar.* Every bar is compared on its number rounded to 12 decimals, so that floating-point noise at an exact boundary (0.15000000000000002 against 0.15) does not decide a verdict. The numbers reported are not rounded for this.
    2. *A spending ceiling per run.* Besides the weekly ceiling, every run has a ceiling on its worth at list prices, which the runner adds up from its own prices over the whole run: 2 USD for the calibration run, 2 USD for the exploratory run and 8 USD for the main run; for the smaller samples 2 and 8 USD for Sonnet (train pairs, test pairs), 4 and 16 USD for Opus, 8 and 32 USD for Fable. Each is about twice the upper estimate or more. A run that reaches its ceiling stops as it does at the weekly ceiling. Raising a ceiling is a dated deviation. Nothing is billed either way.
    3. *If no weekly reading is reported.* The trial ran at 81% of the weekly allowance, in a warning state, and its sessions carried a weekly reading. Whether Claude Code reports one at low use is seen only in the first sessions after the reset. If it does not, the runner cannot check the 40% ceiling. The three Haiku runs then go ahead under their spending ceilings (12 USD in all), the smaller samples for the other models wait for the author's word, and this is reported as a deviation.
    4. *Predictions for the exploratory run.* Predictions M and C for the 150 exploratory questions are made from the calibration constants and pushed before the exploratory run starts. They are reported beside its results. The run still enters no bar and feeds nothing.
    5. *A run and its predictions.* A run on test questions starts only with its pushed predictions, is resumed only with the same ones, and the analysis accepts a session record only if it carries the SHA-256 of their manifest.
