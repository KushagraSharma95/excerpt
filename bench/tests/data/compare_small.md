# The plugin as installed: Claude Haiku 5.5

This analysis was added after the study's results were known. It has no bar and gives no verdict. What it computes and how its results may be put in words was fixed in prereg/addendum-2.md, signed before the first session.

Plan PLAN (installed), data set qasper, split test, model claude-haiku-5-5, instructions neutral, Claude Code 2.1.358. Plugin digest: 5b50560f239e212d730c612713f8c8ab8831382a26a5249d9e1f6a4845500886.

A cost is that of a whole session at list prices, helpers included, in units: a unit is the price of one uncached input token, and a million units are 0.1 USD. It is no invoice: the sessions were part of a subscription. A difference is always the first arm minus the second, so below zero the first cost less. Intervals are 95%, from 1000 draws of the documents with the seed 5.

## In words

- **A. Does installing the plugin make a session cheaper?** The test showed no difference in cost; the interval was 20.0% less to 0.0% more. Setting: Claude Haiku 5.5, Claude Code 2.1.358, plugin excerpt 0.2.0, scientific papers as the files, one question per session.
- **B. How often does the agent read through the plugin?** The agent's first read went through the plugin in 1 of 2 sessions.
- **C. The study's own question, asked of the plugin's tools.** The test showed no difference in cost; the interval was 25.0% less to 25.0% more. Setting: Claude Haiku 5.5, Claude Code 2.1.358, plugin excerpt 0.2.0, scientific papers as the files, one question per session.
- **D. The plugin's tools against the study's tool, in the same setting.** In this test a session with the plugin's tools alone cost 85.7% more than a session with the study's tool giving sections (interval 50.0% to 100.0%). Setting: Claude Haiku 5.5, Claude Code 2.1.358, plugin excerpt 0.2.0, scientific papers as the files, one question per session.
- **E. Claude Code's own reading against the study's baseline.** In this test a session of Claude Code alone cost 58.3% less than a session with the study's tool giving the whole file (interval 50.0% to 75.0%). Setting: Claude Haiku 5.5, Claude Code 2.1.358, scientific papers as the files, one question per session.
- **F. The study's own result, measured again today.** In this test a session with the study's tool giving sections cost 41.7% less than a session with the study's tool giving the whole file (interval 37.5% to 50.0%). Setting: Claude Haiku 5.5, Claude Code 2.1.358, scientific papers as the files, one question per session.

The plan makes no claim about the quality of answers, whatever the scores show. They are in the tables, their differences with intervals.

## Sessions

The plan has 10 sessions on 2 questions; the export holds 10 of them, 0 are missing, and 0 lines belong to no session of the plan. 2 questions have a usable session in every arm. Warm-up sessions are in no export line. A session that a guard stop ended is run again and only its last attempt is exported; the stops are in the run's journal.

| Status | Study, whole file | Study, sections | Claude Code alone | Plugin installed | Plugin tools only |
| --- | --- | --- | --- | --- | --- |
| max_turns | 0 | 0 | 1 | 0 | 0 |
| ok | 2 | 2 | 1 | 2 | 2 |
| usable | 2 | 2 | 2 | 2 | 2 |

| Flag | Study, whole file | Study, sections | Claude Code alone | Plugin installed | Plugin tools only |
| --- | --- | --- | --- | --- | --- |
| cycle_open | 0 | 0 | 2 | 0 | 0 |
| model_suffix | 0 | 1 | 0 | 0 | 0 |
| task_open | 0 | 0 | 1 | 1 | 0 |
| totals_order | 0 | 0 | 0 | 0 | 1 |

How the costs came about:

| Usable sessions | Study, whole file | Study, sections | Claude Code alone | Plugin installed | Plugin tools only |
| --- | --- | --- | --- | --- | --- |
| whose totals hold more than the main loop's calls | 0 | 0 | 0 | 1 | 0 |
| whose totals hold less (flag usage_short) | 1 | 0 | 0 | 0 | 0 |
| priced from the main loop's calls alone: the result line had no totals | 0 | 1 | 0 | 0 | 0 |
| with a model without a list price: no cost | 0 | 0 | 0 | 0 | 0 |
| with a helper's prompt above the size where the list price of its model rises | 0 | 0 | 1 | 0 | 0 |
| whose totals name the model with a suffix (flag model_suffix) | 0 | 1 | 0 | 0 | 0 |
| whose largest totals were not in the last result line (flag totals_order) | 0 | 0 | 0 | 0 | 1 |
| that ended with a cycle still open (flag cycle_open) | 0 | 0 | 2 | 0 | 0 |
| that ended with a background task still open (flag task_open) | 0 | 0 | 1 | 1 | 0 |
| Largest gap to the agent's own cost, USD | 0.002000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 |

A helper's calls that only the totals show can be priced but not counted, so they are missing from the numbers of model calls.

## The arms

Over each arm's own usable sessions:

|  | Study, whole file | Study, sections | Claude Code alone | Plugin installed | Plugin tools only |
| --- | --- | --- | --- | --- | --- |
| Usable sessions | 2 | 2 | 2 | 2 | 2 |
| with a known cost | 2 | 2 | 2 | 2 | 2 |
| Mean cost, units | 6000.0 | 3500.0 | 2500.0 | 2400.0 | 6500.0 |
| Mean cost, cents | 0.0600 | 0.0350 | 0.0250 | 0.0240 | 0.0650 |
| Mean model calls | 1.50 | 3.00 | 4.00 | 5.50 | 7.00 |
| Mean seconds | 15.00 | 14.00 | 37.00 | 35.00 | 9.00 |
| Mean answer score (F1 x 100) | 60.0 | 45.0 | 70.0 | 80.0 | 35.0 |
| Sessions with a read | 2 of 2 (100.00%) | 2 of 2 (100.00%) | 2 of 2 (100.00%) | 1 of 2 (50.00%) | 2 of 2 (100.00%) |
| Mean share of the file, first read, of sessions with a read | 99.00% | 25.00% | 50.00% | 10.00% | 40.00% |
| Mean share of the file, by the end | 100.00% | 30.00% | 75.00% | 20.00% | 80.00% |
| Whole file by the end | 2 of 2 (100.00%) | 0 of 2 (0.00%) | 1 of 2 (50.00%) | 0 of 2 (0.00%) | 1 of 2 (50.00%) |
| First read held the evidence | 2 of 2 (100.00%) | 1 of 2 (50.00%) | 1 of 2 (50.00%) | 0 of 2 (0.00%) | 1 of 2 (50.00%) |
| Evidence held by the end | 2 of 2 (100.00%) | 2 of 2 (100.00%) | 1 of 2 (50.00%) | 1 of 2 (50.00%) | 1 of 2 (50.00%) |
| Median prompt of the first call, tokens | 7150 | 5500 | 4300 | 3530 | 9300 |
| Sessions over 8 turns | 0 | 0 | 2 | 1 | 1 |
| Sessions at the turn limit | 0 | 0 | 1 | 0 | 0 |
| Denied calls | 0 in 0 sessions | 0 in 0 sessions | 1 in 1 sessions | 2 in 1 sessions | 0 in 0 sessions |
| Results that point to a file on disk | 0 in 0 sessions | 0 in 0 sessions | 0 in 0 sessions | 0 in 0 sessions | 3 in 1 sessions |
| Cold start: nothing read from the cache | 0 | 0 | 0 | 1 | 0 |
| Cold start: under half of the arm's median | 0 | 0 | 1 | 1 | 0 |
| Sessions with a helper agent | 0 | 0 | 1 | 1 | 0 |
| Sessions of more than one cycle | 0 | 0 | 0 | 1 | 0 |
| Sessions whose answer is not from the last result line | 0 | 0 | 0 | 1 | 0 |
| Calls of tools that were not listed | none | none | none | Grep 1 | none |

A read is a result, no error, with a line of the file of 8 words or more. A session without a read holds no evidence, neither at its first read nor by the end.

Over the 2 questions with a usable session in every arm:

|  | Study, whole file | Study, sections | Claude Code alone | Plugin installed | Plugin tools only |
| --- | --- | --- | --- | --- | --- |
| Usable sessions | 2 | 2 | 2 | 2 | 2 |
| with a known cost | 2 | 2 | 2 | 2 | 2 |
| Mean cost, units | 6000.0 | 3500.0 | 2500.0 | 2400.0 | 6500.0 |
| Mean cost, cents | 0.0600 | 0.0350 | 0.0250 | 0.0240 | 0.0650 |
| Mean model calls | 1.50 | 3.00 | 4.00 | 5.50 | 7.00 |
| Mean seconds | 15.00 | 14.00 | 37.00 | 35.00 | 9.00 |
| Mean answer score (F1 x 100) | 60.0 | 45.0 | 70.0 | 80.0 | 35.0 |
| Sessions with a read | 2 of 2 (100.00%) | 2 of 2 (100.00%) | 2 of 2 (100.00%) | 1 of 2 (50.00%) | 2 of 2 (100.00%) |
| Mean share of the file, first read, of sessions with a read | 99.00% | 25.00% | 50.00% | 10.00% | 40.00% |
| Mean share of the file, by the end | 100.00% | 30.00% | 75.00% | 20.00% | 80.00% |
| Whole file by the end | 2 of 2 (100.00%) | 0 of 2 (0.00%) | 1 of 2 (50.00%) | 0 of 2 (0.00%) | 1 of 2 (50.00%) |
| First read held the evidence | 2 of 2 (100.00%) | 1 of 2 (50.00%) | 1 of 2 (50.00%) | 0 of 2 (0.00%) | 1 of 2 (50.00%) |
| Evidence held by the end | 2 of 2 (100.00%) | 2 of 2 (100.00%) | 1 of 2 (50.00%) | 1 of 2 (50.00%) | 1 of 2 (50.00%) |
| Median prompt of the first call, tokens | 7150 | 5500 | 4300 | 3530 | 9300 |
| Sessions over 8 turns | 0 | 0 | 2 | 1 | 1 |
| Sessions at the turn limit | 0 | 0 | 1 | 0 | 0 |
| Denied calls | 0 in 0 sessions | 0 in 0 sessions | 1 in 1 sessions | 2 in 1 sessions | 0 in 0 sessions |
| Results that point to a file on disk | 0 in 0 sessions | 0 in 0 sessions | 0 in 0 sessions | 0 in 0 sessions | 3 in 1 sessions |
| Cold start: nothing read from the cache | 0 | 0 | 0 | 1 | 0 |
| Cold start: under half of the arm's median | 0 | 0 | 1 | 1 | 0 |
| Sessions with a helper agent | 0 | 0 | 1 | 1 | 0 |
| Sessions of more than one cycle | 0 | 0 | 0 | 1 | 0 |
| Sessions whose answer is not from the last result line | 0 | 0 | 0 | 1 | 0 |
| Calls of tools that were not listed | none | none | none | Grep 1 | none |

## The named comparisons

### A: plugin installed against Claude Code alone

Does installing the plugin make a session cheaper?

| Measure | Pairs | Plugin installed | Claude Code alone | Difference | Interval |
| --- | --- | --- | --- | --- | --- |
| Cost, relative | 2 |  |  | -4.00% | -20.00% to +0.00% |
| Cost, units | 2 | 2400.0 | 2500.0 | -100.0 | -200.0 to +0.0 |
| Cost, cents | 2 | 0.0240 | 0.0250 | -0.0010 | -0.0020 to +0.0000 |
| Model calls | 2 | 5.50 | 4.00 | +1.50 | +1.00 to +2.00 |
| Seconds | 2 | 35.00 | 37.00 | -2.00 | -5.00 to +1.00 |
| First read held the evidence, % | 2 | 0.00 | 50.00 | -50.00 | -100.00 to +0.00 |
| Evidence held by the end, % | 2 | 50.00 | 50.00 | +0.00 | -100.00 to +100.00 |
| Whole file by the end, % | 2 | 0.00 | 50.00 | -50.00 | -100.00 to +0.00 |
| Answer score (F1 x 100) | 2 | 80.00 | 70.00 | +10.00 | -10.00 to +30.00 |

In 1 of 2 pairs a session with the plugin installed cost less; in 1 both cost the same.

### C: plugin tools only against study, whole file

The study's own question, asked of the plugin's tools.

| Measure | Pairs | Plugin tools only | Study, whole file | Difference | Interval |
| --- | --- | --- | --- | --- | --- |
| Cost, relative | 2 |  |  | +8.33% | -25.00% to +25.00% |
| Cost, units | 2 | 6500.0 | 6000.0 | +500.0 | -1000.0 to +2000.0 |
| Cost, cents | 2 | 0.0650 | 0.0600 | +0.0050 | -0.0100 to +0.0200 |
| Model calls | 2 | 7.00 | 1.50 | +5.50 | +5.00 to +6.00 |
| Seconds | 2 | 9.00 | 15.00 | -6.00 | -10.00 to -2.00 |
| First read held the evidence, % | 2 | 50.00 | 100.00 | -50.00 | -100.00 to +0.00 |
| Evidence held by the end, % | 2 | 50.00 | 100.00 | -50.00 | -100.00 to +0.00 |
| Whole file by the end, % | 2 | 50.00 | 100.00 | -50.00 | -100.00 to +0.00 |
| Answer score (F1 x 100) | 2 | 35.00 | 60.00 | -25.00 | -30.00 to -20.00 |

In 1 of 2 pairs a session with the plugin's tools alone cost less.

### D: plugin tools only against study, sections

The plugin's tools against the study's tool, in the same setting.

| Measure | Pairs | Plugin tools only | Study, sections | Difference | Interval |
| --- | --- | --- | --- | --- | --- |
| Cost, relative | 2 |  |  | +85.71% | +50.00% to +100.00% |
| Cost, units | 2 | 6500.0 | 3500.0 | +3000.0 | +1000.0 to +5000.0 |
| Cost, cents | 2 | 0.0650 | 0.0350 | +0.0300 | +0.0100 to +0.0500 |
| Model calls | 2 | 7.00 | 3.00 | +4.00 | +4.00 to +4.00 |
| Seconds | 2 | 9.00 | 14.00 | -5.00 | -6.00 to -4.00 |
| First read held the evidence, % | 2 | 50.00 | 50.00 | +0.00 | -100.00 to +100.00 |
| Evidence held by the end, % | 2 | 50.00 | 100.00 | -50.00 | -100.00 to +0.00 |
| Whole file by the end, % | 2 | 50.00 | 0.00 | +50.00 | +0.00 to +100.00 |
| Answer score (F1 x 100) | 2 | 35.00 | 45.00 | -10.00 | -10.00 to -10.00 |

In 0 of 2 pairs a session with the plugin's tools alone cost less.

### E: Claude Code alone against study, whole file

Claude Code's own reading against the study's baseline.

| Measure | Pairs | Claude Code alone | Study, whole file | Difference | Interval |
| --- | --- | --- | --- | --- | --- |
| Cost, relative | 2 |  |  | -58.33% | -75.00% to -50.00% |
| Cost, units | 2 | 2500.0 | 6000.0 | -3500.0 | -4000.0 to -3000.0 |
| Cost, cents | 2 | 0.0250 | 0.0600 | -0.0350 | -0.0400 to -0.0300 |
| Model calls | 2 | 4.00 | 1.50 | +2.50 | +2.00 to +3.00 |
| Seconds | 2 | 37.00 | 15.00 | +22.00 | +20.00 to +24.00 |
| First read held the evidence, % | 2 | 50.00 | 100.00 | -50.00 | -100.00 to +0.00 |
| Evidence held by the end, % | 2 | 50.00 | 100.00 | -50.00 | -100.00 to +0.00 |
| Whole file by the end, % | 2 | 50.00 | 100.00 | -50.00 | -100.00 to +0.00 |
| Answer score (F1 x 100) | 2 | 70.00 | 60.00 | +10.00 | -20.00 to +40.00 |

In 2 of 2 pairs a session of Claude Code alone cost less.

### F: study, sections against study, whole file

The study's own result, measured again today.

| Measure | Pairs | Study, sections | Study, whole file | Difference | Interval |
| --- | --- | --- | --- | --- | --- |
| Cost, relative | 2 |  |  | -41.67% | -50.00% to -37.50% |
| Cost, units | 2 | 3500.0 | 6000.0 | -2500.0 | -3000.0 to -2000.0 |
| Cost, cents | 2 | 0.0350 | 0.0600 | -0.0250 | -0.0300 to -0.0200 |
| Model calls | 2 | 3.00 | 1.50 | +1.50 | +1.00 to +2.00 |
| Seconds | 2 | 14.00 | 15.00 | -1.00 | -4.00 to +2.00 |
| First read held the evidence, % | 2 | 50.00 | 100.00 | -50.00 | -100.00 to +0.00 |
| Evidence held by the end, % | 2 | 100.00 | 100.00 | +0.00 | +0.00 to +0.00 |
| Whole file by the end, % | 2 | 0.00 | 100.00 | -100.00 | -100.00 to -100.00 |
| Answer score (F1 x 100) | 2 | 45.00 | 60.00 | -15.00 | -20.00 to -10.00 |

In 2 of 2 pairs a session with the study's tool giving sections cost less.

## B: which tool the agent picked

The agent's first read went through the plugin in 1 of 2 sessions.

| In the arm with the plugin | Sessions | Share | Wilson interval | Interval over documents |
| --- | --- | --- | --- | --- |
| First read by excerpt_search, excerpt_read or excerpt_resolve | 1 | 50.00% | 9.45% to 90.55% | 0.00% to 100.00% |
| First read by any tool of the plugin | 1 | 50.00% | 9.45% to 90.55% | 0.00% to 100.00% |
| Any call of a plugin tool | 2 | 100.00% | 34.24% to 100.00% | 100.00% to 100.00% |
| Any read by a plugin tool | 1 | 50.00% | 9.45% to 90.55% | 0.00% to 100.00% |
| ToolSearch called | 1 | 50.00% | 9.45% to 90.55% | 0.00% to 100.00% |
| The plugin's skill used | 2 | 100.00% | 34.24% to 100.00% | 100.00% to 100.00% |
| No read at all | 1 | 50.00% | 9.45% to 90.55% | 0.00% to 100.00% |
| No read in the main loop, and a helper agent was started (such a session may have read through its helper) | 0 | 0.00% | 0.00% to 65.76% | 0.00% to 0.00% |

A helper may also read in a session whose main loop reads later; those sessions are in "Sessions with a helper agent" above.

First reads by tool: excerpt_search 1.

## By size of the file

Size group 0 has the smallest files. Each group has only a part of the questions, so its intervals are wider than those above.

### Size group 0

|  | Study, whole file | Study, sections | Claude Code alone | Plugin installed | Plugin tools only |
| --- | --- | --- | --- | --- | --- |
| Usable sessions | 1 | 1 | 1 | 1 | 1 |
| with a known cost | 1 | 1 | 1 | 1 | 1 |
| Mean cost, units | 4000.0 | 2000.0 | 1000.0 | 800.0 | 3000.0 |
| Mean cost, cents | 0.0400 | 0.0200 | 0.0100 | 0.0080 | 0.0300 |
| Mean model calls | 1.00 | 2.00 | 3.00 | 4.00 | 6.00 |
| Mean seconds | 10.00 | 12.00 | 30.00 | 25.00 | 8.00 |
| Mean answer score (F1 x 100) | 50.0 | 40.0 | 90.0 | 80.0 | 30.0 |
| Sessions with a read | 1 of 1 (100.00%) | 1 of 1 (100.00%) | 1 of 1 (100.00%) | 1 of 1 (100.00%) | 1 of 1 (100.00%) |
| Mean share of the file, first read, of sessions with a read | 98.00% | 20.00% | 40.00% | 10.00% | 30.00% |
| Mean share of the file, by the end | 100.00% | 20.00% | 50.00% | 30.00% | 100.00% |
| Whole file by the end | 1 of 1 (100.00%) | 0 of 1 (0.00%) | 0 of 1 (0.00%) | 0 of 1 (0.00%) | 1 of 1 (100.00%) |
| First read held the evidence | 1 of 1 (100.00%) | 1 of 1 (100.00%) | 0 of 1 (0.00%) | 0 of 1 (0.00%) | 0 of 1 (0.00%) |
| Evidence held by the end | 1 of 1 (100.00%) | 1 of 1 (100.00%) | 0 of 1 (0.00%) | 1 of 1 (100.00%) | 0 of 1 (0.00%) |
| Median prompt of the first call, tokens | 4800 | 3700 | 1600 | 460 | 4900 |
| Sessions over 8 turns | 0 | 0 | 1 | 1 | 0 |
| Sessions at the turn limit | 0 | 0 | 0 | 0 | 0 |
| Denied calls | 0 in 0 sessions | 0 in 0 sessions | 0 in 0 sessions | 0 in 0 sessions | 0 in 0 sessions |
| Results that point to a file on disk | 0 in 0 sessions | 0 in 0 sessions | 0 in 0 sessions | 0 in 0 sessions | 3 in 1 sessions |
| Cold start: nothing read from the cache | 0 | 0 | 0 | 1 | 0 |
| Cold start: under half of the arm's median | 0 | 0 | 0 | 0 | 0 |
| Sessions with a helper agent | 0 | 0 | 0 | 1 | 0 |
| Sessions of more than one cycle | 0 | 0 | 0 | 1 | 0 |
| Sessions whose answer is not from the last result line | 0 | 0 | 0 | 1 | 0 |
| Calls of tools that were not listed | none | none | none | none | none |

| Comparison | Pairs | Cost, relative | Interval | Units | Calls | Seconds | F1 x 100 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A: plugin installed against Claude Code alone | 1 | -20.00% | n/a | -200.0 | +1.00 | -5.00 | -10.00 |
| C: plugin tools only against study, whole file | 1 | -25.00% | n/a | -1000.0 | +5.00 | -2.00 | -20.00 |
| D: plugin tools only against study, sections | 1 | +50.00% | n/a | +1000.0 | +4.00 | -4.00 | -10.00 |
| E: Claude Code alone against study, whole file | 1 | -75.00% | n/a | -3000.0 | +2.00 | +20.00 | +40.00 |
| F: study, sections against study, whole file | 1 | -50.00% | n/a | -2000.0 | +1.00 | +2.00 | -10.00 |

The agent's first read went through the plugin in 1 of 1 sessions. First reads by tool: excerpt_search 1.

### Size group 1

|  | Study, whole file | Study, sections | Claude Code alone | Plugin installed | Plugin tools only |
| --- | --- | --- | --- | --- | --- |
| Usable sessions | 1 | 1 | 1 | 1 | 1 |
| with a known cost | 1 | 1 | 1 | 1 | 1 |
| Mean cost, units | 8000.0 | 5000.0 | 4000.0 | 4000.0 | 10000.0 |
| Mean cost, cents | 0.0800 | 0.0500 | 0.0400 | 0.0400 | 0.1000 |
| Mean model calls | 2.00 | 4.00 | 5.00 | 7.00 | 8.00 |
| Mean seconds | 20.00 | 16.00 | 44.00 | 45.00 | 10.00 |
| Mean answer score (F1 x 100) | 70.0 | 50.0 | 50.0 | 80.0 | 40.0 |
| Sessions with a read | 1 of 1 (100.00%) | 1 of 1 (100.00%) | 1 of 1 (100.00%) | 0 of 1 (0.00%) | 1 of 1 (100.00%) |
| Mean share of the file, first read, of sessions with a read | 100.00% | 30.00% | 60.00% | n/a | 50.00% |
| Mean share of the file, by the end | 100.00% | 40.00% | 100.00% | 10.00% | 60.00% |
| Whole file by the end | 1 of 1 (100.00%) | 0 of 1 (0.00%) | 1 of 1 (100.00%) | 0 of 1 (0.00%) | 0 of 1 (0.00%) |
| First read held the evidence | 1 of 1 (100.00%) | 0 of 1 (0.00%) | 1 of 1 (100.00%) | 0 of 1 (0.00%) | 1 of 1 (100.00%) |
| Evidence held by the end | 1 of 1 (100.00%) | 1 of 1 (100.00%) | 1 of 1 (100.00%) | 0 of 1 (0.00%) | 1 of 1 (100.00%) |
| Median prompt of the first call, tokens | 9500 | 7300 | 7000 | 6600 | 13700 |
| Sessions over 8 turns | 0 | 0 | 1 | 0 | 1 |
| Sessions at the turn limit | 0 | 0 | 1 | 0 | 0 |
| Denied calls | 0 in 0 sessions | 0 in 0 sessions | 1 in 1 sessions | 2 in 1 sessions | 0 in 0 sessions |
| Results that point to a file on disk | 0 in 0 sessions | 0 in 0 sessions | 0 in 0 sessions | 0 in 0 sessions | 0 in 0 sessions |
| Cold start: nothing read from the cache | 0 | 0 | 0 | 0 | 0 |
| Cold start: under half of the arm's median | 0 | 0 | 0 | 0 | 0 |
| Sessions with a helper agent | 0 | 0 | 1 | 0 | 0 |
| Sessions of more than one cycle | 0 | 0 | 0 | 0 | 0 |
| Sessions whose answer is not from the last result line | 0 | 0 | 0 | 0 | 0 |
| Calls of tools that were not listed | none | none | none | Grep 1 | none |

| Comparison | Pairs | Cost, relative | Interval | Units | Calls | Seconds | F1 x 100 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A: plugin installed against Claude Code alone | 1 | +0.00% | n/a | +0.0 | +2.00 | +1.00 | +30.00 |
| C: plugin tools only against study, whole file | 1 | +25.00% | n/a | +2000.0 | +6.00 | -10.00 | -30.00 |
| D: plugin tools only against study, sections | 1 | +100.00% | n/a | +5000.0 | +4.00 | -6.00 | -10.00 |
| E: Claude Code alone against study, whole file | 1 | -50.00% | n/a | -4000.0 | +3.00 | +24.00 | -20.00 |
| F: study, sections against study, whole file | 1 | -37.50% | n/a | -3000.0 | +2.00 | -4.00 | -20.00 |

The agent's first read went through the plugin in 0 of 1 sessions. First reads by tool: none.

## The arm with the plugin, by its first read

These are not random groups: the agent chose how to read, and it may choose differently on easy and on hard questions. A difference between the groups does not show what the plugin does.

| Sessions | Number | Mean units | Mean cents | Mean calls | F1 x 100 |
| --- | --- | --- | --- | --- | --- |
| First read through the plugin | 1 | 800.0 | 0.0080 | 4.00 | 80.0 |
| the same questions, Claude Code alone | 1 | 1000.0 | 0.0100 | 3.00 | 90.0 |
| First read another way, or none | 1 | 4000.0 | 0.0400 | 7.00 | 80.0 |
| the same questions, Claude Code alone | 1 | 4000.0 | 0.0400 | 5.00 | 50.0 |

## The most frequent sequences of tool calls

At most 10 per arm.

| Study, whole file | Sessions |
| --- | --- |
| mcp__docstore__read_file | 1 |
| mcp__docstore__read_file > mcp__docstore__read_more | 1 |

| Study, sections | Sessions |
| --- | --- |
| mcp__docstore__read_file | 2 |

| Claude Code alone | Sessions |
| --- | --- |
| Read | 1 |
| Read > Bash | 1 |

| Plugin installed | Sessions |
| --- | --- |
| Skill > ToolSearch > excerpt_search > Read | 1 |
| excerpt_index > Grep | 1 |

| Plugin tools only | Sessions |
| --- | --- |
| excerpt_search | 1 |
| excerpt_search > excerpt_read | 1 |

## The same token counts at other prices

No session ran this way. The recorded token counts are priced as if every session had written its first prompt into the cache, and with cache writes at 2 instead of 1.25 times the input price.

| Comparison | Priced as if | Pairs | First, units | Second, units | Relative | Interval |
| --- | --- | --- | --- | --- | --- | --- |
| A: plugin installed against Claude Code alone | every session started cold | 2 | 4700.0 | 5375.0 | -12.56% | -62.79% to +0.00% |
| A: plugin installed against Claude Code alone | cache writes at the one-hour price | 2 | 3060.0 | 3100.0 | -1.29% | -29.23% to +6.12% |
| C: plugin tools only against study, whole file | every session started cold | 2 | 11100.0 | 7725.0 | +43.69% | +25.24% to +52.91% |
| C: plugin tools only against study, whole file | cache writes at the one-hour price | 2 | 7100.0 | 6450.0 | +10.08% | -9.30% to +19.77% |
| F: study, sections against study, whole file | every session started cold | 2 | 6375.0 | 7725.0 | -17.48% | -17.96% to -16.50% |
| F: study, sections against study, whole file | cache writes at the one-hour price | 2 | 3650.0 | 6450.0 | -43.41% | -53.49% to -38.37% |

## Do the two ways of judging a read agree?

In the study's two arms the tool server's own log says what was sent. In every arm the text of the tool results is judged. This is how often the two say the same.

| Measure | Study, whole file | Study, sections |
| --- | --- | --- |
| First read held the evidence | 2 of 2 (100.00%) | 1 of 1 (100.00%) |
| Evidence held by the end | 2 of 2 (100.00%) | 1 of 1 (100.00%) |
| Whole file by the end | 2 of 2 (100.00%) | 1 of 2 (50.00%) |

## The earlier run on the same questions

2 of the plan's questions have both sessions of the study's two arms in the earlier run. Those sessions ran before this test was designed. Whether a session had the whole file by its end is taken from the tool server's log there and from the text of the results today.

The earlier run ran on 17 December 2026, as stated when the record was made. Its intervals are 95%, from 1000 draws of the documents with the seed 5.

Sections against whole file, then:

| Measure | Sections | Whole file | Difference | Interval |
| --- | --- | --- | --- | --- |
| Cost, relative |  |  | -47.62% | -52.27% to -45.12% |
| Cost, units | 3300.0 | 6300.0 | -3000.0 | -3700.0 to -2300.0 |
| Cost, cents | 0.0330 | 0.0630 | -0.0300 | -0.0370 to -0.0230 |
| Model calls | 1.00 | 1.00 | +0.00 | +0.00 to +0.00 |
| Seconds | 4.00 | 4.00 | +0.00 | -1.00 to +1.00 |
| Whole file by the end, % | 50.0 | 100.0 | -50.00 | -100.00 to +0.00 |
| Answer score (F1 x 100) | 50.0 | 50.0 | +0.00 | -10.00 to +10.00 |

Sections against whole file, today:

| Measure | Sections | Whole file | Difference | Interval |
| --- | --- | --- | --- | --- |
| Cost, relative |  |  | -41.67% | -50.00% to -37.50% |
| Cost, units | 3500.0 | 6000.0 | -2500.0 | -3000.0 to -2000.0 |
| Cost, cents | 0.0350 | 0.0600 | -0.0250 | -0.0300 to -0.0200 |
| Model calls | 3.00 | 1.50 | +1.50 | +1.00 to +2.00 |
| Seconds | 14.00 | 15.00 | -1.00 | -4.00 to +2.00 |
| Whole file by the end, % | 0.0 | 100.0 | -100.00 | -100.00 to -100.00 |
| Answer score (F1 x 100) | 45.0 | 60.0 | -15.00 | -20.00 to -10.00 |

| Arm | Questions | Then, units | Today, units | Today minus then | Interval |
| --- | --- | --- | --- | --- | --- |
| Study, whole file | 2 | 6300.0 | 6000.0 | -300.0 | -400.0 to -200.0 |
| Study, sections | 2 | 3300.0 | 3500.0 | +200.0 | -100.0 to +500.0 |

Sections minus whole file, on the questions with a cost in both arms of both runs:

| Sections minus whole file | Questions | Then | Today | Today minus then | Interval |
| --- | --- | --- | --- | --- | --- |
| Cost, units | 2 | -3000.0 | -2500.0 | +500.0 | +300.0 to +700.0 |
| Cost, cents | 2 | -0.0300 | -0.0250 | +0.0050 | +0.0030 to +0.0070 |
| Cost, relative | 2 | -47.62% | -41.67% |  |  |

## The other pairs of arms

Without comment.

### Plugin installed against study, whole file

| Measure | Pairs | Plugin installed | Study, whole file | Difference | Interval |
| --- | --- | --- | --- | --- | --- |
| Cost, relative | 2 |  |  | -60.00% | -80.00% to -50.00% |
| Cost, units | 2 | 2400.0 | 6000.0 | -3600.0 | -4000.0 to -3200.0 |
| Cost, cents | 2 | 0.0240 | 0.0600 | -0.0360 | -0.0400 to -0.0320 |
| Model calls | 2 | 5.50 | 1.50 | +4.00 | +3.00 to +5.00 |
| Seconds | 2 | 35.00 | 15.00 | +20.00 | +15.00 to +25.00 |
| First read held the evidence, % | 2 | 0.00 | 100.00 | -100.00 | -100.00 to -100.00 |
| Evidence held by the end, % | 2 | 50.00 | 100.00 | -50.00 | -100.00 to +0.00 |
| Whole file by the end, % | 2 | 0.00 | 100.00 | -100.00 | -100.00 to -100.00 |
| Answer score (F1 x 100) | 2 | 80.00 | 60.00 | +20.00 | +10.00 to +30.00 |

In 2 of 2 pairs a session with the plugin installed cost less.

### Claude Code alone against study, sections

| Measure | Pairs | Claude Code alone | Study, sections | Difference | Interval |
| --- | --- | --- | --- | --- | --- |
| Cost, relative | 2 |  |  | -28.57% | -50.00% to -20.00% |
| Cost, units | 2 | 2500.0 | 3500.0 | -1000.0 | -1000.0 to -1000.0 |
| Cost, cents | 2 | 0.0250 | 0.0350 | -0.0100 | -0.0100 to -0.0100 |
| Model calls | 2 | 4.00 | 3.00 | +1.00 | +1.00 to +1.00 |
| Seconds | 2 | 37.00 | 14.00 | +23.00 | +18.00 to +28.00 |
| First read held the evidence, % | 2 | 50.00 | 50.00 | +0.00 | -100.00 to +100.00 |
| Evidence held by the end, % | 2 | 50.00 | 100.00 | -50.00 | -100.00 to +0.00 |
| Whole file by the end, % | 2 | 50.00 | 0.00 | +50.00 | +0.00 to +100.00 |
| Answer score (F1 x 100) | 2 | 70.00 | 45.00 | +25.00 | +0.00 to +50.00 |

In 2 of 2 pairs a session of Claude Code alone cost less.

### Plugin installed against study, sections

| Measure | Pairs | Plugin installed | Study, sections | Difference | Interval |
| --- | --- | --- | --- | --- | --- |
| Cost, relative | 2 |  |  | -31.43% | -60.00% to -20.00% |
| Cost, units | 2 | 2400.0 | 3500.0 | -1100.0 | -1200.0 to -1000.0 |
| Cost, cents | 2 | 0.0240 | 0.0350 | -0.0110 | -0.0120 to -0.0100 |
| Model calls | 2 | 5.50 | 3.00 | +2.50 | +2.00 to +3.00 |
| Seconds | 2 | 35.00 | 14.00 | +21.00 | +13.00 to +29.00 |
| First read held the evidence, % | 2 | 0.00 | 50.00 | -50.00 | -100.00 to +0.00 |
| Evidence held by the end, % | 2 | 50.00 | 100.00 | -50.00 | -100.00 to +0.00 |
| Whole file by the end, % | 2 | 0.00 | 0.00 | +0.00 | +0.00 to +0.00 |
| Answer score (F1 x 100) | 2 | 80.00 | 45.00 | +35.00 | +30.00 to +40.00 |

In 2 of 2 pairs a session with the plugin installed cost less.

### Plugin tools only against Claude Code alone

| Measure | Pairs | Plugin tools only | Claude Code alone | Difference | Interval |
| --- | --- | --- | --- | --- | --- |
| Cost, relative | 2 |  |  | +160.00% | +150.00% to +200.00% |
| Cost, units | 2 | 6500.0 | 2500.0 | +4000.0 | +2000.0 to +6000.0 |
| Cost, cents | 2 | 0.0650 | 0.0250 | +0.0400 | +0.0200 to +0.0600 |
| Model calls | 2 | 7.00 | 4.00 | +3.00 | +3.00 to +3.00 |
| Seconds | 2 | 9.00 | 37.00 | -28.00 | -34.00 to -22.00 |
| First read held the evidence, % | 2 | 50.00 | 50.00 | +0.00 | +0.00 to +0.00 |
| Evidence held by the end, % | 2 | 50.00 | 50.00 | +0.00 | +0.00 to +0.00 |
| Whole file by the end, % | 2 | 50.00 | 50.00 | +0.00 | -100.00 to +100.00 |
| Answer score (F1 x 100) | 2 | 35.00 | 70.00 | -35.00 | -60.00 to -10.00 |

In 0 of 2 pairs a session with the plugin's tools alone cost less.

### Plugin tools only against plugin installed

| Measure | Pairs | Plugin tools only | Plugin installed | Difference | Interval |
| --- | --- | --- | --- | --- | --- |
| Cost, relative | 2 |  |  | +170.83% | +150.00% to +275.00% |
| Cost, units | 2 | 6500.0 | 2400.0 | +4100.0 | +2200.0 to +6000.0 |
| Cost, cents | 2 | 0.0650 | 0.0240 | +0.0410 | +0.0220 to +0.0600 |
| Model calls | 2 | 7.00 | 5.50 | +1.50 | +1.00 to +2.00 |
| Seconds | 2 | 9.00 | 35.00 | -26.00 | -35.00 to -17.00 |
| First read held the evidence, % | 2 | 50.00 | 0.00 | +50.00 | +0.00 to +100.00 |
| Evidence held by the end, % | 2 | 50.00 | 50.00 | +0.00 | -100.00 to +100.00 |
| Whole file by the end, % | 2 | 50.00 | 0.00 | +50.00 | +0.00 to +100.00 |
| Answer score (F1 x 100) | 2 | 35.00 | 80.00 | -45.00 | -50.00 to -40.00 |

In 0 of 2 pairs a session with the plugin's tools alone cost less.

Export files, by SHA-256:

- ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff
