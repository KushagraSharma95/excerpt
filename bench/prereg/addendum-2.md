# Addendum 2 to the test plan: the plugin as installed

28 December 2026 · KushagraSharma95

Frozen copy of the addendum as the author signed it. After the sign-off two passages were changed, both to record it: the first line under Status, which had read "Draft for the author's sign-off. No session of this test has run.", and the section Sign-off, which had read "Not yet signed. The author signs by choosing a scope: the main part alone, 750 sessions, or the main part with the samples, 1,110 sessions. The date, the time and the chosen scope are entered here, and the frozen copy goes into the repository as `bench/prereg/addendum-2.md`." Notes and deviations, if any, are listed in the last section with their dates. "The test plan" and "the frozen plan" are the preregistration in `preregistration.md`; Addendum 1 is `addendum-1.md`.

This addendum adds one test to the study: the plugin as people install it, compared with Claude Code's own file reading and with the study's tool. It changes no bar and no word of the frozen plan or of Addendum 1.

## Status

- **Signed off by the author on 28 December 2026 at 14:42, Dublin time, with the samples.** No session of this test had run.
- **Added afterwards.** The test was designed after the results of Part B were known. It has no bar and gives no verdict. Its results are reported with intervals and labelled as added.
- **Why an addendum.** Addendum 1 says that any further live run or new condition needs one, signed before its first session.

## Why this test

Part B measured the study's own tool server, not the plugin. Its result, a session 25.4% cheaper on Claude Haiku 5.5, belongs to that tool in that setting and cannot be quoted for the plugin.

The search is the same in both: BM25 over the file's sections, the top 4, plus the sections those depend on. For all 960 questions of the main run, the study's tool and the plugin's excerpt\_search return the same text, apart from the first line that the study's tool adds. What differs is everything around the search.

|  | Part B: the study's tool | Plugin 0.2.0 in an ordinary Claude Code |
| --- | --- | --- |
| Tools the agent has | read\_file and read\_more, nothing else | The built-in tools (Read, Bash and others), the plugin's four tools and its skill |
| How the tools reach the model | Loaded with the first request | By name only. The model must call a tool search to load a plugin tool, which is one more model call |
| What comes with selected sections | A first line that says sections were selected and names read\_more | Nothing |
| Getting the rest of a file | read\_more returns only what was not yet sent | No such tool. The file is read again in full |
| Largest tool result | 500,000 characters, declared by the server | 50,000 characters. A longer result is replaced by a pointer to a saved file |
| Fixed text before the question | 9,149 characters of system text and tool definitions | 40,623 characters, 4.4 times as much |

A user who installs the plugin gets the right-hand column. That column has never been measured. The sizes in the last row are from Claude Code 2.1.358.

## What was checked first, without any model call

The design rests on eleven checks of Claude Code 2.1.358, run on Linux against a local stand-in for the model service. Scripted replies took the place of a model, so no model was called and nothing was spent.

| Check | Result |
| --- | --- |
| Loading the plugin from a folder for one session | Works. Plugin excerpt 0.2.0, its server connected, its skill listed. Nothing is installed into the user's settings |
| What the plugin adds to the first request | 1,131 characters after the question: four tool names, the server's instructions and one line for the skill. System text and tool definitions are identical with and without the plugin |
| How the plugin's tools arrive | Deferred. The model sees the names and must call ToolSearch before it can call one. This holds for Claude Haiku 5.5 |
| A plugin tool without prior approval, unattended | Denied. The test therefore approves the four plugin tools in advance, as a user does at first use |
| Built-in reading, unattended | Read and read-only shell commands work inside the session's folder and are denied outside it |
| Writing, deleting, running a script, fetching a web page, unattended | Denied in 8 of 8 attempts. The file was unchanged |
| A whole file of 212,399 characters through the plugin | Replaced by a pointer to a saved file. The built-in Read returned the same file in pages |
| The top 4 sections of that file, 28,084 characters | Arrived whole |
| A line of 18,021 characters through the built-in Read | Arrived whole. Read puts a line number in front of every line |
| The study's two arms on this version | Run as before. Three new built-in plugin names appear, which the guard must be told to accept |
| Calls to a second model inside a session | None in any check |

Counted on the test files themselves, again without a model: 15 of the 960 questions of the main run have a file of more than 50,000 characters, so the limit on a tool result matters for about one question in sixty. With the question as its query, the plugin's excerpt\_read returns the whole file for 87 of the 960.

These checks have two limits. The Mac may run another version, so the rehearsal repeats there what it can. And a stand-in shows what Claude Code sends and allows, not what a model chooses to do.

## The five arms

Each question runs once in each of five arms. Arms 3 and 4 are the comparison a user cares about: Claude Code alone against Claude Code with the plugin installed.

| Arm | Tools the agent has | Setting | What it stands for |
| --- | --- | --- | --- |
| 1. Study, whole file | read\_file and read\_more; the first read returns the whole file | Part B, unchanged | The study's baseline, measured again today |
| 2. Study, sections | read\_file and read\_more; the first read returns the top 4 sections | Part B, unchanged | The study's result, measured again today |
| 3. Claude Code alone | The built-in tools, as they come | Claude Code's defaults | A user without the plugin |
| 4. Plugin installed | The built-in tools, plus plugin 0.2.0 with its four tools and its skill | Claude Code's defaults | A user with the plugin |
| 5. Plugin tools only | The plugin's four tools, nothing else | Part B's settings, with the plugin's server in place of the study's | The plugin's tools, like for like against the study's |

- **The same in every arm.** The question text, the file, the model, and the neutral instruction of Addendum 1, which asks for a last line "Final answer: ...".
- **Where the file is.** In arms 3 to 5 it is a real file in the session's folder, at the path the question names. In arms 1 and 2 the study's server serves it, as in Part B.
- **Why arm 5.** If arm 4 shows no gain, arm 5 tells whether the plugin's tools fall short or the agent did not pick them.
- **Where arms 3 and 4 leave the defaults.** The user's own settings, plugins, connectors and memory files are kept out. The neutral instruction is appended. Nobody is there to approve anything, so whatever would need approval is denied. The cache lifetime is 5 minutes, as in Part B; a subscriber's default is one hour.

## Questions, models and sizes

The main part is 150 test questions in five arms on Claude Haiku 5.5: 750 sessions. Haiku is the study's main model, and all 150 questions were part of the main run of 17 December 2026, so arms 1 and 2 can be set against their own earlier sessions.

| Part | Model | Questions | Arms | Sessions |
| --- | --- | --- | --- | --- |
| Main | Claude Haiku 5.5 | 150 test questions, 50 per size group | 1 to 5 | 750 |
| Samples (the optional part) | Claude Sonnet 5.5, Claude Opus 5.5, Claude Fable 5.2 | 60 of the 150, 20 per size group | 3 and 4 | 120 per model, 360 in all |

**Sampling.** The 150 questions are the 60 test questions of Part B's smaller samples plus 90 more, 30 per size group. The 90 are drawn from the other 900 questions of the main run, in the order of a hash of the seed 20261228 and the question id. Size groups and thresholds are those of Addendum 1. The test file is not opened to draw the sample. The reserve of 350 unused test questions stays untouched.

**Why the samples.** Which tool an agent picks is likely to depend on the model, and many users of the plugin run a dearer model than Haiku. The samples use the 60 questions that the same three models answered with the study's tool on 17 December. Those earlier sessions are quoted beside the new ones, with their date. They are not run again.

**What these sizes can show.** Judged from the main run's own records, 150 pairs fix a difference in session cost to about 5 or 6 percentage points either way, and 60 pairs to about 9. Answer quality is out of reach: 150 pairs leave 3 to 4 F1 points either way, 60 pairs about 5.

| Part | Worth at list prices | Time on the Mac |
| --- | --- | --- |
| Main: 750 sessions | about $1 to $2 | about 1 to 2 hours |
| Samples: 360 sessions | roughly $20 to $30 | about 1 hour |

Every session is taken from the weekly allowance of the subscription. Nothing is billed. Worth and time are estimates from Part B, whose sessions were smaller: 3.9 seconds and $0.0012 each on Haiku, and $0.018, $0.040 and $0.080 each on Sonnet, Opus and Fable. The rehearsal replaces these estimates with measured values before the run starts.

## What is measured and compared

Two results lead: what a session costs with the plugin installed against Claude Code alone, and how often the agent reads through the plugin at all. Everything else is reported beside them. Nothing has a bar.

**Per session.** Every measure is computed on the Mac from the session's own record. The text of files, tool results and answers does not leave the Mac; counts, flags and scores do.

| Measure | Exact computation |
| --- | --- |
| Cost | Token units at list prices, from the token counts Claude Code reports for each model call, as in Addendum 1. A call by a second model inside a session is priced at that model's list price and counted in the session |
| Model calls, seconds | Calls of the session's model; wall time of the session |
| Read | A tool result that holds at least one full line of the file's running text of eight words or more. Headings do not count. The line numbers that Read adds are removed before matching |
| First read through the plugin | In arm 4: the session's first read came from excerpt\_search, excerpt\_read or excerpt\_resolve. Reported with it: any call to a plugin tool, a call to ToolSearch, a use of the skill, and sessions without a read |
| Share of the file received | Estimated tokens of the file's lines found in the tool results, over those of all its lines; at the first read and at the end. "Whole file by the end" is a share of at least 99% |
| Evidence hit | As B3 of Addendum 1, judged on text: the first read, or all reads together, hold every evidence passage of at least one annotator |
| Answer | Token F1 of the final answer line, as B4 of Addendum 1 |

In arms 1 and 2 the same sessions are also judged from the study server's own log, as in Part B. How often the two ways agree is reported.

**Named comparisons.** Each is the difference between two arms on the same questions: the relative difference of the two mean session costs, the mean paired difference in token units and in cents at list prices, and the same for calls, seconds, evidence hits and F1.

| Name | Arms | Question it answers |
| --- | --- | --- |
| A, leading | 4 against 3 | Does installing the plugin make a session cheaper? |
| B, leading | arm 4 alone | How often does the agent's first read go through the plugin? |
| C | 5 against 1 | The study's own question, asked of the plugin's tools |
| D | 5 against 2 | The plugin's tools against the study's tool, same setting |
| E | 3 against 1 | Claude Code's own reading against the study's baseline |
| F | 2 against 1, today and on 17 December | Has the study's result moved with the version of Claude Code and with time? |

The other pairs of arms are tabulated without comment.

**Rules that all share.**

- **Usable session and complete pair.** As in Addendum 1. Sessions that are not usable are counted by kind and arm, never silently dropped.
- **Intervals.** 95%, percentile bootstrap that resamples papers; 10,000 resamples; seed 20261228. The share of B also gets a plain Wilson interval.
- **Answers.** F1 differences are reported with their intervals and without a claim, whatever they show.
- **Samples.** A and B on 60 questions per model, with intervals and without a verdict.

**Reported beside them, without a claim.** Every measure by size group. Arm 4 split by whether the first read went through the plugin; these are not random groups. The sequences of tool calls. Denied calls. Sessions of more than 8 turns. Tool results that came back as a pointer to a saved file. Sessions that started with a cold cache. And two repricings from the same token counts: every session as if it started cold, and cache writes at the one-hour price of 2 instead of 1.25.

## Expected outcome, written before the data

On Haiku the plugin as installed is expected to show little or no gain over Claude Code alone. Three costs work against it, and each is larger than it looks.

- **One more model call.** The plugin's tools are deferred, so the agent must call ToolSearch first. Each call reads the fixed prompt again. With a fixed prompt of roughly 14,000 tokens and Haiku's cache price of a tenth, that call comes to about 2,500 to 3,500 token units. The whole average gain of the sections arm in Part B was 3,345 units per session.
- **Going back costs the whole file.** In Part B the agent could ask for the rest of a file. The plugin has no such tool, so a second look means reading the file in full.
- **The agent may not pick the plugin.** Read is already loaded and needs no extra step.

| Comparison | Expectation |
| --- | --- |
| A on Haiku: arm 4 against arm 3 | Between 8% dearer and 8% cheaper. The interval is expected to include zero |
| B on Haiku: first read through the plugin | Between 20% and 70% of sessions. This is the least predictable number of the test |
| C: arm 5 against arm 1 | 10% to 25% cheaper |
| D: arm 5 against arm 2 | Equal, or up to 15% dearer |
| E: arm 3 against arm 1 | 15% to 35% dearer, because of the larger fixed prompt |
| F: arm 2 against arm 1, today | 15% to 30% cheaper. The figure of 17 December for the same 150 questions is computed and pushed with the plan, before any session |
| A on the dearer models | Equal, or up to 25% cheaper, and more where the plugin is picked more often. In Part B these models went back less often and gained more |

These are expectations, not bars. They are the reasoning of the design, written down so that a reader can see what was thought before the data. A clear gain on Haiku, of more than 10%, would contradict this reasoning and would be reported as such.

## Fixed settings

Arms 1 and 2 run exactly as in Part B. Arms 3 and 4 run Claude Code as it comes, and differ from each other only by the plugin.

| Setting | Value |
| --- | --- |
| Tool | Claude Code in print mode on the author's Mac, signed in with the Claude subscription. No API key. The current release on the day of the run is used; the author updates Claude Code first if the Mac is behind. The version is recorded and must be the same in every session of a run. Part B ran on 2.1.326; the checks above on 2.1.358 |
| Plugin | excerpt 0.2.0, the tagged release, loaded from a folder for the session only. Nothing is installed into the author's Claude Code settings |
| Models | claude-haiku-5-5 for the main part. claude-sonnet-5-5, claude-opus-5-5 and claude-fable-5-2 for the samples: the models of Part B. No effort or thinking option is passed |
| Arms 1 and 2 | The settings of Addendum 1, unchanged. The guard accepts today's built-in plugin names |
| Arms 3 and 4 | Claude Code's default tools, tool search and result limits. The author's own settings, plugins, connectors and memory files are kept out. Arm 4 adds the plugin and approves its four tools in advance. Nothing else is approved in either arm |
| Arm 5 | As arms 1 and 2: built-in tools off, tool search off, skills off, result limit raised. The plugin's server takes the place of the study's, and its four tools are approved |
| Instruction | The neutral instruction of Addendum 1 in every arm, appended to Claude Code's own system text |
| File and folder | Arms 3 to 5 share one folder outside any repository. It holds only the current question's file, at qasper/\<paper id>.md, placed before a session and removed after it. A session that leaves the file changed, or anything else in the folder, stops the run |
| Sessions | A fresh session per question and arm. The question starts with a random tag, so only the fixed prompt can come from the cache. Cache lifetime 5 minutes. At every start of the runner, one uncounted warm-up session for each kind of fixed prompt |
| Limits per session | 300 seconds; one retry after an error or a timeout; the cost caps of Addendum 1. The turn limit is 8 in arms 1 and 2, as in Part B, and 16 in arms 3 to 5, which need more steps. Sessions of more than 8 turns are counted |
| Order | Size groups alternate. A question's sessions run back to back, in an order set by a hash of the seed and the question id |
| Guard | The rehearsal records each arm's tools, plugins and servers. A session that shows one the rehearsal did not, lacks one of the arm's own tools, or reports another model, an API key, extra usage or a reached limit stops the run |
| Seed | 20261228 for sampling, order and resampling |
| Prices | The list prices of the cost model, as in Part B |

**The claim that the search is the same was checked.** Arms 1 and 2 use the search code of the study's branch, arms 4 and 5 that of release 0.2.0. On 28 December 2026 both were given every file and question of the main run, with the question text as the query. The results were the same in 960 of 960, apart from the first line that the study's tool adds. The check is repeated on the Mac for the 150 questions before the run, and any difference is reported with the results.

## What each result allows the write-up to say

The wording is fixed before the data. Whatever comparison A shows, the study's 25.4% is never quoted for the plugin.

| If comparison A shows | The draft write-up may say |
| --- | --- |
| An interval wholly on the cheaper side | "In this test a session with the plugin installed cost X% less than Claude Code alone (interval a to b)." |
| An interval that includes zero | "The test showed no difference in cost; the interval was a to b." Neither "the plugin saves" nor "the plugin does not save" |
| An interval wholly on the dearer side | "In this test a session with the plugin installed cost X% more than Claude Code alone (interval a to b)." |

- **Every such sentence names its setting.** The model, the versions of Claude Code and of the plugin, scientific papers as the files, and one question per session.
- **Tool choice is stated as counted.** "The agent's first read went through the plugin in N of M sessions."
- **The samples show a direction and are no test.** They "agree with" or "differ from" the Haiku result. They never "confirm" or "replicate" it.
- **No claim about answers** rests on this test, in either direction.
- **No claim about an invoice.** Costs are token units at list prices, in sessions of one question.
- **The plugin's own texts.** Whether its README and skill text change after the test is the author's decision. This addendum fixes only how the test's results may be quoted.

## Stop rules, the allowance and the Mac

No run can cost money, no session is allowed to change anything on the Mac, and every run stops by itself before it takes more of the week's allowance than agreed here.

- **No paid call.** As in Addendum 1. Before every command the runner checks that Claude Code is signed in with the subscription and that no API key is in play. A session that reports extra usage, another model or a reached limit stops the run.
- **Ceiling on the weekly allowance.** A run stops when the weekly reading reaches 40%, as in Addendum 1. A higher ceiling needs the author's word.
- **Spending ceilings at list prices,** added up by the runner over a whole run: 5 USD for the main part, and for the samples 8 USD for Sonnet, 16 USD for Opus and 32 USD for Fable. Each is at least twice the upper estimate. Nothing is billed either way.
- **Order of the samples.** Rising price: Sonnet, then Opus, then Fable. The weekly reading is checked after each.
- **What the agent can do on the Mac.** In arms 3 and 4 the agent has Claude Code's built-in tools, in the unattended mode that denies whatever would need approval. In the checks, reading worked only inside the session's folder, and every attempt to write, delete, run a script or fetch a web page was denied. That folder holds one public research article at a time. The runner checks the folder after every session.
- **What Claude Code itself writes.** As in any session, it keeps its own records in the author's configuration folder: counters of starts and of plugin use, an empty data folder for the plugin, and copies of tool results that were too long. No setting is changed and nothing is installed.
- **Guard stops.** As in Addendum 1. A stopped run starts again only with an explicit acknowledgement, and every stop is reported.

## Order of steps and what is published

The plan, the code and this addendum are public before the first session on a test question, and the commit times show it.

1. The author signs this addendum.
2. Its frozen copy, the runner's new code with its tests, the plan of the 150 questions with its hash, and the figures of 17 December for the same questions are committed and pushed to the public branch.
3. Rehearsal on the Mac with train questions only: 5 questions in the five arms on Haiku and, if the samples are chosen, 2 questions in arms 3 and 4 for each further model. It records each arm's tools, plugins and servers, the size of the fixed prompts and the seconds per session.
4. The check of the two versions of the search code on the 150 files. No model is involved.
5. The main part, in plan order. It may pause and resume. A pause shows as cold starts, and cold starts are reported.
6. The session records leave the Mac as export lines: token counts, tool names, counts, flags and scores, no text. They are committed to the branch. The analysis reads only those lines.
7. If chosen, the samples for Sonnet, Opus and Fable, each followed by its export lines.
8. The analysis and its record are committed. The results enter the draft write-up as a separate part, labelled as added afterwards. Each sentence there is the author's to accept.

**What the rehearsal may change.** Only what is needed to make the run work as described here, such as a list of the guard. It changes no arm, no measure and no wording rule. If the Mac's own configuration adds a tool or server that these settings cannot keep out, the run does not start. Any other change is a dated note to this addendum, written before the first session on a test question.

The repository gets the frozen addendum, the plan, the export lines, the analysis and its code. Raw session files, which hold the text of the answers, stay on the Mac. Rehearsal sessions are reported apart and enter no measure.

## What this addendum leaves out

The test covers one corner: one question per session, about scientific papers, with one version of Claude Code and one version of the plugin.

- **Long sessions.** A real session often reads several files and keeps a long history. Nothing here measures that.
- **Other kinds of files.** The plugin is meant for runbooks, handbooks, specifications and skill files as well. Only scientific papers are tested.
- **Changes to the plugin.** Whether other tool descriptions, another skill text or a rest-only tool would change the result is not tested. A changed plugin is a new version and needs a new test.
- **Other settings and the user's own wording.** Every session carries the study's neutral instruction and a question that names the file. How people phrase their own requests, and settings such as loading the plugin's tools up front, are not tested.
- **Answer quality.** 150 pairs cannot show a difference of a few F1 points.
- **The urged instruction** of Addendum 1 is not used.
- **Reserve.** The 350 unused test questions and the QuALITY dev split stay untouched.
- **Later changes.** A change to this addendum after sign-off is a dated deviation, listed with its reason.

## Sign-off

**Signed off** by the author on 28 December 2026 at 14:42, Dublin time, with the samples: the main part and the samples for Sonnet, Opus and Fable, 1,110 sessions. Apart from the first line under Status, which had said that this was a draft, the text above is as it stood at the sign-off. The frozen copy is `bench/prereg/addendum-2.md` in the repository.

**Notes of 29 December 2026, written before the first session of this test.** No session of this test had run, on a train question or on a test question. Notes 1 to 8 say how the runner applies the signed text where the checks showed more than the text foresaw. They change no arm, no question, no measure and no comparison, and they loosen no wording rule. The checks ran Claude Code 2.1.358 against a local stand-in service, with no model and no account. Note 9 gives the figure that step 2 asks for, and what follows from it.

1. *Helper agents and the cost of a session.* Among the built-in tools of arms 3 and 4 is one that starts a helper agent. In the checks a helper ran in the background. Its model calls stand in the session's record without usable token counts, and such a session ends with more than one result line, whose totals per model include the helper's calls. The cost of a session is therefore the calls of the main loop, priced one by one as in Addendum 1, plus the rest of the totals: for each model and kind of token, the totals minus the main loop's calls, at that model's list price. Without a helper the rest is zero, and the cost is that of Addendum 1's method. The totals are those of the result line with the largest cost. A rest below zero counts as zero and is flagged. The spending ceiling of a run adds up the totals. "Model calls" are the calls of the main loop; how many helpers a session started is reported beside them.
2. *What a read is judged on.* Reads, the first read, the share of the file and evidence hits are judged on the tool results of the main loop, which is what the agent's own context received. What a helper read does not stand in the session's record. For comparison B a session whose main loop has no read counts as a session without a read, as signed; how many of these had started a helper is reported beside it. A tool result that came back as a pointer to a saved file is a read only if the part the agent received holds a full line of the file's text.
3. *A session with several result lines.* An agent that started a helper can answer first and then only take note of the helper's report. The answer of a session is the text of the last result line that holds a final answer line; if none holds one, it is the last result text that is not empty. Turns and denied calls are summed over the result lines. A record that ends while a further cycle or a helper is still open is flagged, and the session is kept.
4. *The lists of the guard.* The lists that step 3 records are made by a command of their own, `cc lists`, on the Mac before the rehearsal, with the version of Claude Code that the runs use. A run on another version needs new lists. The command starts one session per arm on a sample document that is part of the runner, reads the session's first line and ends it. A first model request may be out by then; nothing of it is read or counted. A session whose first line shows a tool, plugin or server that the lists of its arm do not name stops the run, as signed. So does a session whose first line lacks any name of those lists; the signed text asked this only for the arm's own tools.
5. *A call of a tool that the lists do not name.* A model can ask for a tool under any name. In arms 1 and 2 such a call stops the run, as in Part B. In arms 3 to 5 it is flagged and counted, and the session is kept: Claude Code answers the call with an error, as it would in a user's session. If such a call to a tool of a server is answered without an error, or a record shows a tool that was run outside Claude Code, the run stops in every arm.
6. *Model names.* The model that a session reports can carry a suffix after the model's id, such as a date. Such a name is taken as the plan's model and flagged. In the checks every helper ran on the session's own model. Should Claude Code run a helper on another model, the signed table of measures prices its calls at that model's list price. The configuration of a run names the models that a session's totals may hold: the session's own and claude-haiku-5-5. Any other model name stops the run.
7. *The sentences.* The signed forms stand word for word when every question of the plan is behind a figure. When fewer are, because sessions failed or are missing, the sentence says so: "In this test, on N of its M questions, a session ...". An export that does not hold every session of the plan is called incomplete before the sentences. A sample's sentences begin "In this sample of M questions" and are followed by "A sample shows a direction and is no test." A figure on a part of the plan's questions names that part: "In this test, on the M questions of the subset, ...". Comparisons C to F get sentences of the forms signed for A. A rehearsal gets none.
8. *Plans and rehearsals.* The plans are in `bench/results/cc-installed/plans/`, with their hashes in the README of that folder. The plan of the main part is `installed-haiku.plan`, SHA-256 27843a63ab8709ffbcecc23410608b865a84a6423da54d033a56ea382c14c486. The three samples run the same 60 questions in the same order. The rehearsal plans hold train questions only: the rehearsal on Haiku runs the first 5 of 6 drawn questions in the five arms, and the rehearsal of each further model the first 2 of 3 in arms 3 and 4.
9. *The figure of 17 December for the 150 questions.* It was computed on 28 December and is in `bench/results/cc-installed/earlier/`. On these 150 questions the study's sections arm was 15.91% cheaper than its whole-file arm on 17 December (interval 22.14% to 9.62%), and 14.27% cheaper on the 60 questions of the samples. On all 960 questions of that run it was 25.41% cheaper. The 150 were drawn by the signed rule, and the draw was not repeated. They are, by chance, questions on which reading by sections did less well than on the rest: the sections arm ended with the whole file in 61 of the 150 sessions (40.7%), against 276 of all 960 (28.8%). The earlier figures of the three samples' models on their 60 questions are in the same folder. Three things follow.
    - *How F is read.* The expectation for F, "15% to 30% cheaper", was written with the figure of all 960 questions in mind, before the figure of the 150 was computed. Today's figure is set beside 15.91%, the figure of the same questions. Part of that low figure is chance in the sessions of that day, so today's figure is expected to lie nearer to 25% even if nothing has changed. A move in that direction is not read as a change of Claude Code or of the tool.
    - *Arms 4 and 5.* They use the same search as arm 2. The 150 questions are therefore likely to be less favourable to the plugin than the 960 as a whole. No figure of this test on the 150 questions is quoted as a figure for the 960.
    - *The size of the main part.* Whether the main part keeps these 150 questions or runs all 960 questions of the main run of 17 December is the author's decision. It is entered below with its date, before the first session on a test question. In either case the 150 questions of the plan above are run, and reported as drawn.

**The author's decision of 29 December 2026, entered before the first session of this test.**

10. *Deviation: the size of the main part.* On 29 December 2026 at 06:02, Dublin time, the author decided that the main part runs all 960 questions of the main run of 17 December in the five arms, 4,800 sessions on Claude Haiku 5.5, in place of the 150 questions as signed. The reason is note 9: the 150 questions are, by chance, less favourable to reading by sections than the 960 as a whole, and a run of all 960 leaves nothing to a draw. No session of this test had run, on a train question or on a test question, when this was decided and written. The plan is `installed-haiku-960.plan` in the folder of note 8, SHA-256 ae8c3c857c971407ce26521472afbab270806ef560b859ba933ed7dc099427a0. It was made by the command that made the plan of note 8, with 320 questions for each size group, which is all there are.
    - *What leads.* Comparisons A to F are computed on all 960 questions, and the signed sentences are written for them.
    - *The 150 and the 60 questions.* The 150 questions of note 8 and the 60 questions of the samples are among the 960 and are not run a second time on Haiku. Their figures are reported beside the leading ones, as figures of a subset and in the sentences of note 7. Within a question the order of the arms is the same in both plans; the place of a question in the run is not, since the plan of all 960 orders its questions anew.
    - *The earlier figure for F* is that of all 960 questions: on 17 December the sections arm was 25.41% cheaper (interval 27.75% to 23.07%). The records for the 960 and for the two subsets are in `bench/results/cc-installed/earlier/`.
    - *The search check* of step 4 runs on the 389 files of this plan, which hold the 126 files of the 150 questions.
    - *Ceilings.* The spending ceiling of the main part rises in proportion to its sessions, from 5 USD for 750 sessions to 32 USD for 4,800 sessions at list prices. The weekly ceiling stays at 40%, and a session's budget stays as signed. The estimate that the author had with the decision was about 6 USD. It was widened to 6 to 10 USD the same morning, because arms 3 to 5 carry a longer fixed prompt than the two arms whose sessions of 17 December the estimate was taken from, and the author was told. The figure that the rehearsal gives goes to the author before the main part starts.
    - *What does not change.* The arms, the settings, the measures, the comparisons, the wording rules, the three samples on their 60 questions, and the reserve: the 350 test questions that the run of 17 December did not use stay untouched.

**Note of 29 December 2026 on the first step on the Mac, written before the first session on a train question or a test question.**

11. *Deviation: one tool is kept out of arms 3 and 4.* On 29 December 2026 at 06:09, Dublin time, the lists of note 4 were made on the Mac for the first time, twice in a row with the same result. Those were ten sessions on the runner's sample document, each ended at its first line; no session on a train question or a test question had run when this note was written. In arms 3 and 4 the first line named a tool that is neither built in by its name nor the plugin's: `mcp__claude-code-remote__list_events`. The name has the form of a server's tool, and the first line names no server for it. The lists pass a tool only if it is the arm's own or has the name of a built-in tool, so the command reported this one as a problem in both arms, and a run cannot start on lists that have a problem. The lists of that step are in `bench/results/cc-installed/lists/mac-first.json`, SHA-256 37011b72a885a08f92b34899bd042d4fe76e0dd3a3dc9551708cd397d432fb07.
    - *What the tool is.* In Claude Code's sessions in the cloud a tool of this name lists the events of another session: the messages, the answers and the tool calls. On the Mac its description was not read, since the lists hold names only.
    - *Where it comes from.* It is taken to be a part of the agent that shows under the subscription sign-in, and not something of the author's settings or machine. The first line names no server for it. Arms 1, 2 and 5 switch the built-in tools off and did not list it, while arm 5 kept the four tools of the plugin's server; by the vendor's documentation that switch leaves the tools of servers alone. No setting, plugin, connector or skill of the author's appears in any list. The name is in the program file of version 2.1.358, of which the Linux build was searched. In the checks of the notes above, which had no sign-in, it was never listed. This is an inference: the pages of the vendor's documentation that were read do not name the tool.
    - *What changes.* Arms 3 and 4 pass `--disallowedTools mcp__claude-code-remote__list_events`. By the vendor's documentation a tool named there is taken out of what the model is given. "The built-in tools, as they come" therefore holds for every tool but this one. The option is the same in both arms, which still differ from each other only by the plugin. Arms 1, 2 and 5 are as they were.
    - *Why.* The signed text keeps the author's own settings, plugins, connectors and memory files out of arms 3 and 4, and gives them the built-in tools and, in arm 4, the plugin. A tool that reads other sessions of the account is nearer to a connector than to a tool for work on files, and it has no part in reading a file. Whether a session is given it rests with the vendor and the sign-in, and could change during a run of several hours; if the option works on the Mac as it did in the checks, a session's first line is the same either way. Two other ways were set aside. Entering the tool in the lists as if it were built in would have made an exception to the rule of the lists for a tool that only some sessions have. Switching off the vendor's feature settings as a whole was not tried: it would change far more than one tool, and move the arms away from the conditions of 17 December.
    - *What it does to the figures.* In both arms the fixed prompt is shorter by whatever this tool adds to it. That amount was not measured. In the cloud sessions the definition of the tool of this name is about 2,400 characters long; if the Mac's is alike and is sent in full, every model call of arms 3 and 4 carries a few hundred tokens less, most of them read from the cache. The tool and the option are the same in both arms, so neither arm is favoured. The cost of both is lower by that amount than in a session with the tool, so a percentage between them is taken on a slightly smaller base.
    - *What was checked.* With Claude Code 2.1.358 against the local stand-in service, the option took a named built-in tool and a named tool of the plugin's server off a session's first line. A name that the session does not have changed nothing: the lists were those made before the change, and the requests carried the same tool definitions and the same fixed text as before. Whether the option keeps this tool out under the subscription sign-in is not known until the lists are made again on the Mac. If they still name it, no run starts, and what is done then is a further note.
    - *What else the first lists show.* Against the lists made without a sign-in, the Mac's sessions list four more built-in tools (`McpTaskCheck`, `PushNotification`, `RemoteTrigger`, `SavePlugin`) and do not list `WebFetch`, for which there is a helper agent `web-fetch`. They list one more built-in plugin (`cc-plugin-telemetry`), four more skills (`claude-approvals`, `design-sync`, `eval-builder`, `schedule`) and eleven more slash commands. The names of these tools, of the plugin, of the helper agent and of the skills are in the agent's program file as well. They are left as they come, as signed, and the lists record them. A call that the main loop makes to any tool stands in the session's record under the tool's name.
    - *The author's word.* This note changes a command line of two arms, which is more than the signed text lets a rehearsal change. The author was told of the finding and of the change the same morning, before the change was built, and is asked to agree to it. The answer is entered below with its date. The lists and the rehearsal on train questions are made with the option in the meantime. No session on a test question starts before the author has agreed.

**Note of 29 December 2026 on the lists made with the option and on the rehearsals, written before the first session on a test question.**

12. *What the second lists and the rehearsals showed.* The times are those of 29 December 2026, Dublin time.
    - *The lists.* At 07:58 the lists were made again on the Mac, at the commit that holds note 11 (`33f2d9b`), twice in a row with the same result. They name no problem in any arm. Against the first lists, arms 3 and 4 no longer list the tool of note 11, and nothing else differs. So the option keeps that tool out under the subscription sign-in as well, which note 11 had left open. The file is `results/cc-installed/rehearsal/lists-haiku.json`, SHA-256 7b5cd9da22f2c725222a84be1e576327d840e68a907c8cb34b51327a4000f0ee, and the main part runs with it. The lists of arms 3 and 4 for Sonnet and for Opus were made the same way at 08:08 and 08:09 (`lists-sonnet.json` and `lists-opus.json` in the same folder). They are those of Haiku in everything but the model's name.
    - *The rehearsals.* They ran on train questions, by the plans of note 8: on Haiku five questions in the five arms, 25 sessions, from 08:02; on Sonnet and on Opus two questions in arms 3 and 4, four sessions each, from 08:08. All 33 sessions ended with the status `ok` on their first attempt and without a flag, and no guard stopped a run. No helper agent was started. For every session the worth that the runner computes is the total that the agent itself reports. The export lines are in `results/cc-installed/rehearsal/`. They are no results: `cc compare` marks such a file as a rehearsal and writes no sentence for it.
    - *Worth and time, measured.* These figures replace the estimates of the section on questions, models and sizes and of note 10. On Haiku one question in the five arms took 22.7 seconds of session time and was worth 0.0074 USD at list prices. For the 960 questions of the main part that makes about 6 hours and about 7 USD. One question in arms 3 and 4 took 9.4 seconds and 0.051 USD on Sonnet, and 19.6 seconds and 0.118 USD on Opus. For the 60 questions of a sample that makes about 10 minutes and about 3 USD on Sonnet, and about 20 minutes and about 7 USD on Opus. Warm-up sessions and pauses are not counted, and the figures for Sonnet and Opus rest on two questions each. All are under the spending ceilings of 32, 8 and 16 USD.
    - *The weekly reading.* In the rehearsals on Haiku, Sonnet and Opus the weekly reading stood at 24%. The sessions give 5 January 2027 at 01:00 as the time of its reset.
    - *Fable.* The lists of arms 3 and 4 for Fable were made twice shortly before 08:10, with the same result and without a problem. The rehearsal on Fable did not run. Its run stopped at the weekly ceiling after its warm-up session, before a session on a train question. A session on Fable reports two weekly readings: the one that every session reports, at 24%, and a second one, at 46%. The runs on Sonnet and on Opus reported the first only, and the run on Haiku reported no reading above 24%. The name of the second one in the session's record is `seven_day_overage_included`. The text of the agent's program, of which the Linux build of version 2.1.358 was searched, describes an "overage-included weekly" window as a "per-model bucket" that only some accounts' sessions carry, and it holds the message "You've used your included Fable usage for this week". It is taken to be the use of Fable that the subscription includes for a week. That is an inference from the program's text. The runner takes the largest weekly reading that a session reports. It has done so since the commit that froze Addendum 1 (`514b092`), so the runs of that addendum stood under the same rule. The ceiling of 40% therefore holds for each weekly reading, and the sample on Fable cannot run while its own reading is at 40% or above. That reading has the same time of reset.
    - *What follows.* This note changes nothing in the plan. The main part and the samples on Sonnet and on Opus run in the signed order. The sample on Fable is not part of that start. Before it runs, its lists are made again and its rehearsal runs. The author was asked the same morning whether the sample on Fable waits for the reset, runs sooner under a higher ceiling, which needs the author's word, or is left out, which would be a deviation. The answer is entered below with its date. Without an answer the sample waits, as the signed rule has it.

**Note of 29 December 2026 with the author's answers to notes 11 and 12, written before the first session on a test question.**

13. *The author's answers.* Both were given on cards in the project's thread on 29 December 2026, after the lists and the rehearsals of note 12. The times are Dublin time.
    - *To note 11.* At 08:52 the author agreed to the change: the tool of note 11 stays out of arms 3 and 4. The card asked "Agree to keep the cloud-session tool out of both Claude Code arms?", and the answer was "Agree: keep it out".
    - *To note 12.* At 08:52 the author chose that the sample on Fable waits for the reset of its weekly reading on 5 January 2027. The card asked "Run the Fable sample after the weekly reset on 5 January?", and the answer was "Wait for the reset on 5 January". The ceiling of 40% stays as signed. The start of 29 December holds the main part and the samples on Sonnet and on Opus. The sample on Fable follows after the reset, with its lists made again and its rehearsal before it. A report written before it has run says that this sample is still to come.

**Note of 30 December 2026 on the date of the start and the weekly ceiling, written before the first session on a test question.**

14. *A later start, under a higher weekly ceiling.* The times are Dublin time.
    - *The start.* The start that note 13 gives for 29 December was not made on that day. On 30 December at 09:56 its command was sent to the Mac. It did not run, because the Claude Code session there that was to give it had reached a usage limit of the subscription. No session on a test question had run when this note was written.
    - *The author's word.* On 30 December 2026 at 11:17 the author chose to start on that day with a ceiling of 75% on the weekly reading in place of 40%. The card in the project's thread asked "Start the long plugin test after your weekly reset on 5 January?", and the answer was "Start today, stop at 75% instead of 40%". The signed text allows a higher ceiling with the author's word.
    - *Why it was asked.* The runs of this start were estimated at 8 to 12 points of the weekly allowance. On 29 December the reading stood at 24%, and by 30 December other work on the same subscription had probably brought it near the ceiling of 40%. That is an estimate; the reading of the day was not known when the author was asked.
    - *What it covers.* The ceiling of 75% holds for the runs of this start: the main part and the samples on Sonnet and on Opus. The sample on Fable waits for the reset of 5 January 2027 and keeps the ceiling of 40%, as in note 13. The ceiling decides only when a run stops. It changes no arm, no question, no measure, no spending ceiling and no wording rule, and there was no result that could have led to the choice.
    - *How the start is made.* The author gives the command in a terminal on the Mac. Just before the runs it makes the lists of the three models once more and compares them with the lists of the rehearsals. If a list differs, or the agent's version or the sign-in is not as it was, no run starts.
