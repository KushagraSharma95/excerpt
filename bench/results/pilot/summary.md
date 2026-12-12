# ogbench pilot summary

No model read or answered anything here. Evidence recall says whether a reader delivered the text annotators marked as evidence; it is not answer accuracy. Costs are predictions from list prices recorded 2026-11-03 and a cost model, not metered bills. Token counts come from a heuristic estimator, and the grep readers are scripted stand-ins for an agent.

## Questions included

This table counts the questions of each split and why some were left out. Train is the calibration split and dev the test split.

| Dataset | Split | Questions | Included | Unanswerable | Tables or figures only | No evidence | Evidence not found |
| --- | --- | --- | --- | --- | --- | --- | --- |
| QASPER | train | 2,593 | 2,101 | 271 | 139 | 82 | 0 |
| QASPER | dev | 1,005 | 892 | 60 | 35 | 18 | 0 |
| ConditionalQA | train | 2,338 | 2,246 | 91 | 0 | 1 | 0 |
| ConditionalQA | dev | 285 | 271 | 14 | 0 | 0 | 0 |

## Evidence recall on the test split

Recall is the share of questions for which a reader delivered every evidence unit of at least one annotator. The interval is a 95% bootstrap interval that resamples documents. Strict recall counts only questions with an annotator whose units all have 8 or more words and occur once in the document, and counts a hit only through such an annotator. Share is delivered tokens over file tokens. None of this shows whether a model would answer correctly from the delivered text.

### QASPER

892 test questions over 276 documents; a whole file averages 6,994 tokens.

| Reader | Questions | Recall [95% CI] | Strict recall [95% CI] | Mean share | Median share | Mean tokens | Read whole |
| --- | --- | --- | --- | --- | --- | --- | --- |
| whole | 892 | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] (n=861) | 100.0% | 100.0% | 6,994 | 100% |
| bm25-nodes@1 | 892 | 23.8% [20.9, 26.8] | 24.0% [20.9, 27.1] (n=861) | 10.4% | 7.8% | 649 | 0% |
| bm25-nodes@2 | 892 | 40.5% [36.9, 44.0] | 41.0% [37.4, 44.6] (n=861) | 20.9% | 18.0% | 1,317 | 0% |
| bm25-nodes@4 | 892 | 65.7% [62.1, 69.1] | 66.7% [63.0, 70.2] (n=861) | 41.1% | 37.5% | 2,643 | 0% |
| bm25-nodes@8 | 892 | 88.5% [86.2, 90.6] | 89.4% [87.2, 91.6] (n=861) | 72.8% | 72.1% | 4,789 | 0% |
| bm25-passages@4x1 | 892 | 34.0% [30.8, 37.4] | 34.8% [31.2, 38.5] (n=861) | 18.3% | 16.7% | 1,108 | 0% |
| bm25-passages@4x2 | 892 | 48.1% [44.5, 51.7] | 49.5% [45.6, 53.4] (n=861) | 26.0% | 23.5% | 1,589 | 0% |
| bm25-passages@4x3 | 892 | 53.8% [50.2, 57.4] | 55.3% [51.5, 59.2] (n=861) | 31.3% | 28.7% | 1,925 | 0% |
| share-rule@0.8 | 892 | 67.0% [63.4, 70.5] | 67.9% [64.2, 71.7] (n=861) | 44.2% | 37.6% | 2,779 | 10% |
| grep-1call | 892 | 60.1% [57.2, 63.2] | 61.6% [58.5, 64.7] (n=861) | 34.9% | 33.3% | 2,205 | 0% |
| grep-2call | 892 | 60.1% [57.2, 63.2] | 61.6% [58.5, 64.7] (n=861) | 57.9% | 55.8% | 3,640 | 0% |
| oracle-evidence | 892 | 100.0% [100.0, 100.0] | 99.3% [98.7, 99.8] (n=861) | 4.2% | 3.3% | 252 | 0% |

### ConditionalQA

271 test questions over 59 documents; a whole file averages 2,321 tokens.

| Reader | Questions | Recall [95% CI] | Strict recall [95% CI] | Mean share | Median share | Mean tokens | Read whole |
| --- | --- | --- | --- | --- | --- | --- | --- |
| whole | 271 | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] (n=121) | 100.0% | 100.0% | 2,321 | 100% |
| bm25-nodes@1 | 271 | 38.0% [30.9, 45.3] | 54.5% [44.6, 64.0] (n=121) | 20.1% | 17.3% | 339 | 0% |
| bm25-nodes@2 | 271 | 57.9% [50.7, 65.4] | 73.6% [65.1, 81.5] (n=121) | 39.0% | 34.0% | 666 | 0% |
| bm25-nodes@4 | 271 | 79.3% [72.7, 86.5] | 90.1% [82.8, 95.8] (n=121) | 67.2% | 66.6% | 1,200 | 0% |
| bm25-nodes@8 | 271 | 90.8% [85.9, 95.6] | 95.0% [90.7, 99.0] (n=121) | 92.8% | 105.7% | 1,876 | 0% |
| bm25-passages@4x1 | 271 | 10.7% [6.7, 15.1] | 19.8% [11.8, 28.8] (n=121) | 36.2% | 32.9% | 632 | 0% |
| bm25-passages@4x2 | 271 | 19.6% [14.6, 24.6] | 38.0% [28.3, 48.0] (n=121) | 44.3% | 41.5% | 779 | 0% |
| bm25-passages@4x3 | 271 | 28.0% [22.6, 33.7] | 50.4% [40.2, 60.3] (n=121) | 50.8% | 48.6% | 892 | 0% |
| share-rule@0.8 | 271 | 83.8% [76.7, 91.0] | 94.2% [87.6, 99.1] (n=121) | 76.2% | 72.1% | 1,339 | 49% |
| grep-1call | 271 | 28.4% [23.1, 34.3] | 48.8% [39.8, 58.6] (n=121) | 21.7% | 19.2% | 389 | 0% |
| grep-2call | 271 | 28.4% [23.1, 34.3] | 48.8% [39.8, 58.6] (n=121) | 32.9% | 28.0% | 588 | 0% |
| oracle-evidence | 271 | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] (n=121) | 5.8% | 4.7% | 101 | 0% |

### ConditionalQA, queries with the scenario before the question

The same questions, with the scenario placed before the question in the query.

| Reader | Questions | Recall [95% CI] | Strict recall [95% CI] | Mean share | Median share | Mean tokens | Read whole |
| --- | --- | --- | --- | --- | --- | --- | --- |
| whole | 271 | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] (n=121) | 100.0% | 100.0% | 2,321 | 100% |
| bm25-nodes@1 | 271 | 35.1% [28.0, 42.6] | 45.5% [35.9, 54.9] (n=121) | 21.4% | 19.2% | 368 | 0% |
| bm25-nodes@2 | 271 | 55.7% [48.0, 63.6] | 67.8% [58.3, 77.2] (n=121) | 41.8% | 36.6% | 728 | 0% |
| bm25-nodes@4 | 271 | 80.8% [74.2, 87.3] | 87.6% [79.9, 94.8] (n=121) | 71.1% | 70.4% | 1,296 | 0% |
| bm25-nodes@8 | 271 | 95.9% [92.5, 98.8] | 97.5% [94.0, 100.0] (n=121) | 95.9% | 107.3% | 1,955 | 0% |
| bm25-passages@4x1 | 271 | 10.7% [6.6, 15.0] | 21.5% [13.3, 30.7] (n=121) | 39.9% | 36.9% | 709 | 0% |
| bm25-passages@4x2 | 271 | 19.2% [14.1, 24.0] | 38.0% [28.3, 47.2] (n=121) | 48.9% | 45.8% | 875 | 0% |
| bm25-passages@4x3 | 271 | 26.2% [21.4, 30.9] | 52.1% [43.7, 59.7] (n=121) | 55.8% | 53.2% | 1,000 | 0% |
| share-rule@0.8 | 271 | 85.2% [78.3, 91.7] | 90.9% [84.0, 97.3] (n=121) | 78.4% | 75.6% | 1,411 | 49% |
| grep-1call | 271 | 16.6% [11.9, 21.5] | 28.1% [20.7, 36.1] (n=121) | 15.0% | 12.3% | 265 | 0% |
| grep-2call | 271 | 16.6% [11.9, 21.5] | 28.1% [20.7, 36.1] (n=121) | 22.2% | 17.7% | 389 | 0% |
| oracle-evidence | 271 | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] (n=121) | 5.8% | 4.7% | 101 | 0% |

### By file size, test split

These tables split recall and mean delivered share by file size in estimated tokens. The question counts are in the header row; a bin with few questions is noisy, and its interval is in retrieval_summary.json.

#### QASPER

QASPER test questions by the size of their file. No test file falls in the bin up to 1,200.

| Reader | 1,200 to 4,000 (n=115): recall, share | above 4,000 (n=777): recall, share |
| --- | --- | --- |
| whole | 100.0%, 100.0% | 100.0%, 100.0% |
| bm25-nodes@1 | 28.7%, 14.6% | 23.0%, 9.7% |
| bm25-nodes@2 | 47.8%, 29.2% | 39.4%, 19.6% |
| bm25-nodes@4 | 75.7%, 57.3% | 64.2%, 38.7% |
| bm25-nodes@8 | 96.5%, 92.3% | 87.3%, 69.9% |
| bm25-passages@4x1 | 41.7%, 29.8% | 32.8%, 16.6% |
| bm25-passages@4x2 | 54.8%, 40.9% | 47.1%, 23.8% |
| bm25-passages@4x3 | 61.7%, 48.2% | 52.6%, 28.8% |
| share-rule@0.8 | 80.0%, 66.1% | 65.1%, 40.9% |
| grep-1call | 63.5%, 46.9% | 59.6%, 33.1% |
| grep-2call | 63.5%, 79.1% | 59.6%, 54.7% |
| oracle-evidence | 100.0%, 7.3% | 100.0%, 3.7% |

#### ConditionalQA

ConditionalQA test questions by the size of their file.

| Reader | up to 1,200 (n=69): recall, share | 1,200 to 4,000 (n=147): recall, share | above 4,000 (n=55): recall, share |
| --- | --- | --- | --- |
| whole | 100.0%, 100.0% | 100.0%, 100.0% | 100.0%, 100.0% |
| bm25-nodes@1 | 44.9%, 35.6% | 30.6%, 17.7% | 49.1%, 7.1% |
| bm25-nodes@2 | 72.5%, 66.1% | 51.0%, 35.3% | 58.2%, 14.7% |
| bm25-nodes@4 | 97.1%, 103.2% | 77.6%, 64.6% | 61.8%, 28.9% |
| bm25-nodes@8 | 98.6%, 108.2% | 93.2%, 99.3% | 74.5%, 56.3% |
| bm25-passages@4x1 | 10.1%, 59.1% | 8.8%, 33.7% | 16.4%, 14.4% |
| bm25-passages@4x2 | 13.0%, 70.7% | 19.7%, 41.8% | 27.3%, 17.9% |
| bm25-passages@4x3 | 23.2%, 81.1% | 28.6%, 47.8% | 32.7%, 20.5% |
| share-rule@0.8 | 100.0%, 110.5% | 84.4%, 77.8% | 61.8%, 28.9% |
| grep-1call | 34.8%, 34.2% | 23.8%, 20.3% | 32.7%, 9.8% |
| grep-2call | 34.8%, 52.4% | 23.8%, 30.7% | 32.7%, 14.6% |
| oracle-evidence | 100.0%, 9.2% | 100.0%, 5.7% | 100.0%, 1.9% |

### Paired comparisons with bm25-nodes@4, test split

Exact McNemar tests on the questions where exactly one of the two readers hit, with Holm adjustment across every row. They treat questions as independent, which they are not within a document, so the p-values are optimistic.

| Dataset | Reader | Only reader hit | Only bm25-nodes@4 hit | p | p (Holm) |
| --- | --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@1 | 0 | 374 | 5.2e-113 | 9.4e-112 |
| QASPER | bm25-nodes@2 | 0 | 225 | 3.7e-68 | 5.9e-67 |
| QASPER | bm25-nodes@8 | 203 | 0 | 1.6e-61 | 2.3e-60 |
| QASPER | bm25-passages@4x1 | 0 | 283 | 1.3e-85 | 2.2e-84 |
| QASPER | bm25-passages@4x2 | 0 | 157 | 1.1e-47 | 1.3e-46 |
| QASPER | bm25-passages@4x3 | 0 | 106 | 2.5e-32 | 1.7e-31 |
| QASPER | share-rule@0.8 | 12 | 0 | 0.00049 | 0.002 |
| QASPER | grep-1call | 104 | 154 | 0.0022 | 0.0044 |
| QASPER | grep-2call | 104 | 154 | 0.0022 | 0.0044 |
| ConditionalQA | bm25-nodes@1 | 0 | 112 | 3.9e-34 | 3.1e-33 |
| ConditionalQA | bm25-nodes@2 | 0 | 58 | 6.9e-18 | 4.2e-17 |
| ConditionalQA | bm25-nodes@8 | 31 | 0 | 9.3e-10 | 4.7e-09 |
| ConditionalQA | bm25-passages@4x1 | 0 | 186 | 2e-56 | 2.9e-55 |
| ConditionalQA | bm25-passages@4x2 | 0 | 162 | 3.4e-49 | 4.4e-48 |
| ConditionalQA | bm25-passages@4x3 | 0 | 139 | 2.9e-42 | 3.2e-41 |
| ConditionalQA | share-rule@0.8 | 12 | 0 | 0.00049 | 0.002 |
| ConditionalQA | grep-1call | 3 | 141 | 4.5e-38 | 4.5e-37 |
| ConditionalQA | grep-2call | 3 | 141 | 4.5e-38 | 4.5e-37 |

## Reading policies

Each policy chooses, per question, between reading the whole file and reading with an inner reader, and pays the actual cost of its choice: the whole read, or the inner read with the question's actual outcome, where a miss costs one more call that reads the rest of the file.

1. always whole: read the whole file.
2. always inner: read with the inner reader.
3. whole up to 1,200: whole when the file has at most 1,200 tokens, inner above.
4. whole up to 4,000: whole when the file has at most 4,000 tokens, inner above.
5. share rule 0.8: whole when the inner reader delivers at least 0.8 of the file's tokens, inner below: the engine's `read` default applied to this reader's delivery.
6. tuned threshold: whole up to a file size theta, inner above, where theta gives the lowest mean cost on the calibration split for the same reader, profile and regime (candidates 0 and every calibration file size; ties go to the smallest).
7. break-even: inner when its expected cost, at the reader's calibration miss rate and with the tokens it delivers on the question, is below the cost of reading whole.
8. break-even, binned q: the same, with the miss rate of the calibration questions in the question's quintile of delivered share (delivered over file tokens).
9. break-even, blind: the same from the file size alone, with the miss rate and the mean tokens per call of the calibration questions in the file's size decile.
10. hindsight oracle: the cheaper of whole and inner, knowing the outcome.

A bin or group with fewer than 30 calibration questions uses the reader's overall values. Policies 1 to 5 ignore prices. Policies 5, 7 and 8 use the tokens the inner reader delivers on the question, which an agent knows only after reading; 3, 4, 6 and 9 use only the file size. Policies 5, 6, 8 and 9 were added after the results of the first run had been seen, so their results are exploratory.

## Calibration

This table shows each inner reader's miss rate on the calibration split. The split also sets the bins and groups of the binned and blind break-even rules and the tuned thresholds, and it chooses the passage reader: the one with the lowest mean predicted cost per question (always inner) on the calibration split at sonnet-5.5, C = 50,000, T = 10, a = 150; those costs are listed.

| Dataset | Inner reader | Reader | Calibration questions | Calibration miss rate | Passage choice |
| --- | --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@4 | bm25-nodes@4 | 2,101 | 39.1% |  |
| QASPER | best passages | bm25-passages@4x3 | 2,101 | 51.8% | chosen from bm25-passages@4x1 13,094, bm25-passages@4x2 11,595, bm25-passages@4x3 11,020 |
| QASPER | grep-2call | grep-2call | 2,101 | 46.6% |  |
| ConditionalQA | bm25-nodes@4 | bm25-nodes@4 | 2,246 | 22.4% |  |
| ConditionalQA | best passages | bm25-passages@4x3 | 2,246 | 72.9% | chosen from bm25-passages@4x1 6,787, bm25-passages@4x2 6,370, bm25-passages@4x3 5,936 |
| ConditionalQA | grep-2call | grep-2call | 2,246 | 67.1% |  |

### Miss rate by delivered share

The binned break-even rule takes its miss rate from these bins: quintiles of the delivered share (tokens delivered over file tokens) on the calibration split, each including its lower edge. A test question falls in a bin by its own delivered share.

| Dataset | Inner reader | Delivered share | Calibration questions | Miss rate |
| --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@4 | 0.0% to 25.2% | 420 | 48.8% |
|  |  | 25.2% to 32.9% | 420 | 43.6% |
|  |  | 32.9% to 40.3% | 420 | 38.1% |
|  |  | 40.3% to 50.9% | 420 | 37.6% |
|  |  | 50.9% and above | 421 | 27.6% |
| QASPER | best passages | 0.0% to 19.1% | 420 | 61.4% |
|  |  | 19.1% to 24.3% | 420 | 59.0% |
|  |  | 24.3% to 29.7% | 420 | 50.5% |
|  |  | 29.7% to 37.7% | 420 | 49.3% |
|  |  | 37.7% and above | 421 | 39.0% |
| QASPER | grep-2call | 0.0% to 33.9% | 420 | 60.7% |
|  |  | 33.9% to 45.6% | 420 | 52.6% |
|  |  | 45.6% to 56.1% | 420 | 46.9% |
|  |  | 56.1% to 70.2% | 420 | 42.4% |
|  |  | 70.2% and above | 421 | 30.4% |
| ConditionalQA | bm25-nodes@4 | 0.0% to 40.8% | 449 | 44.5% |
|  |  | 40.8% to 57.8% | 449 | 32.5% |
|  |  | 57.8% to 77.8% | 449 | 22.9% |
|  |  | 77.8% to 104.0% | 447 | 12.3% |
|  |  | 104.0% and above | 452 | 0.0% |
| ConditionalQA | best passages | 0.0% to 30.3% | 449 | 77.3% |
|  |  | 30.3% to 42.1% | 449 | 74.8% |
|  |  | 42.1% to 57.1% | 449 | 72.8% |
|  |  | 57.1% to 73.8% | 449 | 73.7% |
|  |  | 73.8% and above | 450 | 66.0% |
| ConditionalQA | grep-2call | 0.0% to 17.0% | 449 | 74.8% |
|  |  | 17.0% to 25.7% | 449 | 67.0% |
|  |  | 25.7% to 34.6% | 449 | 69.5% |
|  |  | 34.6% to 48.2% | 449 | 64.1% |
|  |  | 48.2% and above | 450 | 60.2% |

## Predicted cost per question, middle regime

C = 50,000 cached tokens before the read, T = 10 later calls, a = 150 tokens per tool call, mode remainder. Cost is in fresh-input-token units, net of every term the policies share; USD is per 1,000 questions at list prices. Read whole is the share of questions the policy read whole; missed is the share where it relied on a partial read that missed and paid for a follow-up call. Above oracle is the mean cost above the hindsight oracle's. The tuned threshold's theta is in parentheses. These are model predictions, not metered bills, and they assume a miss costs exactly one follow-up call that reads the rest of the file.

### QASPER, haiku-5.5

QASPER at haiku-5.5, priced at $0.10 per million fresh input tokens.

| Inner reader | Policy | Cost | USD per 1,000 | Read whole | Missed | Above oracle |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 15,736 | 1.57 | 100% | 0% | 6,086 |
|  | always inner | 11,832 | 1.18 | 0% | 34% | 2,182 |
|  | whole up to 1,200 | 11,832 | 1.18 | 0% | 34% | 2,182 |
|  | whole up to 4,000 | 11,936 | 1.19 | 13% | 31% | 2,286 |
|  | share rule 0.8 | 11,851 | 1.19 | 4% | 34% | 2,200 |
|  | tuned threshold (3,056) | 11,848 | 1.18 | 3% | 34% | 2,198 |
|  | break-even | 11,940 | 1.19 | 16% | 31% | 2,290 |
|  | break-even, binned q | 11,880 | 1.19 | 8% | 34% | 2,230 |
|  | break-even, blind | 11,838 | 1.18 | 3% | 34% | 2,188 |
|  | hindsight oracle | 9,650 | 0.97 | 34% | 0% | 0 |
| best passages (bm25-passages@4x3) | always whole | 15,736 | 1.57 | 100% | 0% | 5,722 |
|  | always inner | 12,923 | 1.29 | 0% | 46% | 2,910 |
|  | whole up to 1,200 | 12,923 | 1.29 | 0% | 46% | 2,910 |
|  | whole up to 4,000 | 12,910 | 1.29 | 13% | 41% | 2,897 |
|  | share rule 0.8 | 12,926 | 1.29 | 0% | 46% | 2,912 |
|  | tuned threshold (3,056) | 12,929 | 1.29 | 3% | 45% | 2,916 |
|  | break-even | 12,998 | 1.30 | 26% | 36% | 2,984 |
|  | break-even, binned q | 12,948 | 1.29 | 11% | 42% | 2,934 |
|  | break-even, blind | 12,929 | 1.29 | 3% | 45% | 2,916 |
|  | hindsight oracle | 10,014 | 1.00 | 46% | 0% | 0 |
| grep-2call | always whole | 15,736 | 1.57 | 100% | 0% | 1,480 |
|  | always inner | 20,409 | 2.04 | 0% | 40% | 6,153 |
|  | whole up to 1,200 | 20,409 | 2.04 | 0% | 40% | 6,153 |
|  | whole up to 4,000 | 19,418 | 1.94 | 13% | 35% | 5,162 |
|  | share rule 0.8 | 18,986 | 1.90 | 17% | 34% | 4,730 |
|  | tuned threshold (15,817) | 15,610 | 1.56 | 98% | 1% | 1,354 |
|  | break-even | 15,490 | 1.55 | 93% | 3% | 1,234 |
|  | break-even, binned q | 15,649 | 1.56 | 97% | 2% | 1,393 |
|  | break-even, blind | 15,610 | 1.56 | 98% | 1% | 1,354 |
|  | hindsight oracle | 14,256 | 1.43 | 72% | 0% | 0 |

### QASPER, sonnet-5.5

QASPER at sonnet-5.5, priced at $2.00 per million fresh input tokens.

| Inner reader | Policy | Cost | USD per 1,000 | Read whole | Missed | Above oracle |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 12,239 | 24.48 | 100% | 0% | 4,733 |
|  | always inner | 8,758 | 17.52 | 0% | 34% | 1,252 |
|  | whole up to 1,200 | 8,758 | 17.52 | 0% | 34% | 1,252 |
|  | whole up to 4,000 | 8,878 | 17.76 | 13% | 31% | 1,372 |
|  | share rule 0.8 | 8,773 | 17.55 | 4% | 34% | 1,268 |
|  | tuned threshold (1,796) | 8,754 | 17.51 | 0% | 34% | 1,248 |
|  | break-even | 8,803 | 17.61 | 9% | 33% | 1,297 |
|  | break-even, binned q | 8,758 | 17.52 | 4% | 34% | 1,252 |
|  | break-even, blind | 8,761 | 17.52 | 2% | 34% | 1,256 |
|  | hindsight oracle | 7,506 | 15.01 | 34% | 0% | 0 |
| best passages (bm25-passages@4x3) | always whole | 12,239 | 24.48 | 100% | 0% | 4,451 |
|  | always inner | 9,460 | 18.92 | 0% | 46% | 1,671 |
|  | whole up to 1,200 | 9,460 | 18.92 | 0% | 46% | 1,671 |
|  | whole up to 4,000 | 9,512 | 19.02 | 13% | 41% | 1,724 |
|  | share rule 0.8 | 9,462 | 18.92 | 0% | 46% | 1,673 |
|  | tuned threshold (1,796) | 9,456 | 18.91 | 0% | 46% | 1,667 |
|  | break-even | 9,501 | 19.00 | 13% | 41% | 1,712 |
|  | break-even, binned q | 9,475 | 18.95 | 3% | 45% | 1,687 |
|  | break-even, blind | 9,457 | 18.91 | 2% | 46% | 1,668 |
|  | hindsight oracle | 7,788 | 15.58 | 46% | 0% | 0 |
| grep-2call | always whole | 12,239 | 24.48 | 100% | 0% | 1,556 |
|  | always inner | 14,090 | 28.18 | 0% | 40% | 3,408 |
|  | whole up to 1,200 | 14,090 | 28.18 | 0% | 40% | 3,408 |
|  | whole up to 4,000 | 13,538 | 27.08 | 13% | 35% | 2,855 |
|  | share rule 0.8 | 13,281 | 26.56 | 17% | 34% | 2,598 |
|  | tuned threshold (11,251) | 11,984 | 23.97 | 95% | 2% | 1,301 |
|  | break-even | 11,984 | 23.97 | 87% | 7% | 1,301 |
|  | break-even, binned q | 11,957 | 23.91 | 94% | 3% | 1,275 |
|  | break-even, blind | 11,969 | 23.94 | 96% | 2% | 1,287 |
|  | hindsight oracle | 10,683 | 21.37 | 64% | 0% | 0 |

### QASPER, opus-5.5

QASPER at opus-5.5, priced at $4.00 per million fresh input tokens. Its price ratios equal those of sonnet-5.5, so only the USD column differs.

| Inner reader | Policy | Cost | USD per 1,000 | Read whole | Missed | Above oracle |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 12,239 | 48.96 | 100% | 0% | 4,733 |
|  | always inner | 8,758 | 35.03 | 0% | 34% | 1,252 |
|  | whole up to 1,200 | 8,758 | 35.03 | 0% | 34% | 1,252 |
|  | whole up to 4,000 | 8,878 | 35.51 | 13% | 31% | 1,372 |
|  | share rule 0.8 | 8,773 | 35.09 | 4% | 34% | 1,268 |
|  | tuned threshold (1,796) | 8,754 | 35.01 | 0% | 34% | 1,248 |
|  | break-even | 8,803 | 35.21 | 9% | 33% | 1,297 |
|  | break-even, binned q | 8,758 | 35.03 | 4% | 34% | 1,252 |
|  | break-even, blind | 8,761 | 35.05 | 2% | 34% | 1,256 |
|  | hindsight oracle | 7,506 | 30.02 | 34% | 0% | 0 |
| best passages (bm25-passages@4x3) | always whole | 12,239 | 48.96 | 100% | 0% | 4,451 |
|  | always inner | 9,460 | 37.84 | 0% | 46% | 1,671 |
|  | whole up to 1,200 | 9,460 | 37.84 | 0% | 46% | 1,671 |
|  | whole up to 4,000 | 9,512 | 38.05 | 13% | 41% | 1,724 |
|  | share rule 0.8 | 9,462 | 37.85 | 0% | 46% | 1,673 |
|  | tuned threshold (1,796) | 9,456 | 37.82 | 0% | 46% | 1,667 |
|  | break-even | 9,501 | 38.00 | 13% | 41% | 1,712 |
|  | break-even, binned q | 9,475 | 37.90 | 3% | 45% | 1,687 |
|  | break-even, blind | 9,457 | 37.83 | 2% | 46% | 1,668 |
|  | hindsight oracle | 7,788 | 31.15 | 46% | 0% | 0 |
| grep-2call | always whole | 12,239 | 48.96 | 100% | 0% | 1,556 |
|  | always inner | 14,090 | 56.36 | 0% | 40% | 3,408 |
|  | whole up to 1,200 | 14,090 | 56.36 | 0% | 40% | 3,408 |
|  | whole up to 4,000 | 13,538 | 54.15 | 13% | 35% | 2,855 |
|  | share rule 0.8 | 13,281 | 53.12 | 17% | 34% | 2,598 |
|  | tuned threshold (11,251) | 11,984 | 47.93 | 95% | 2% | 1,301 |
|  | break-even | 11,984 | 47.93 | 87% | 7% | 1,301 |
|  | break-even, binned q | 11,957 | 47.83 | 94% | 3% | 1,275 |
|  | break-even, blind | 11,969 | 47.88 | 96% | 2% | 1,287 |
|  | hindsight oracle | 10,683 | 42.73 | 64% | 0% | 0 |

### QASPER, fable-5.2

QASPER at fable-5.2, priced at $8.00 per million fresh input tokens.

| Inner reader | Policy | Cost | USD per 1,000 | Read whole | Missed | Above oracle |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 10,491 | 83.92 | 100% | 0% | 4,057 |
|  | always inner | 7,220 | 57.76 | 0% | 34% | 787 |
|  | whole up to 1,200 | 7,220 | 57.76 | 0% | 34% | 787 |
|  | whole up to 4,000 | 7,350 | 58.80 | 13% | 31% | 916 |
|  | share rule 0.8 | 7,235 | 57.88 | 4% | 34% | 801 |
|  | tuned threshold (1,784) | 7,218 | 57.74 | 0% | 34% | 784 |
|  | break-even | 7,241 | 57.93 | 6% | 34% | 808 |
|  | break-even, binned q | 7,230 | 57.84 | 3% | 34% | 796 |
|  | break-even, blind | 7,221 | 57.76 | 1% | 34% | 787 |
|  | hindsight oracle | 6,434 | 51.47 | 34% | 0% | 0 |
| best passages (bm25-passages@4x3) | always whole | 10,491 | 83.92 | 100% | 0% | 3,815 |
|  | always inner | 7,728 | 61.82 | 0% | 46% | 1,052 |
|  | whole up to 1,200 | 7,728 | 61.82 | 0% | 46% | 1,052 |
|  | whole up to 4,000 | 7,813 | 62.50 | 13% | 41% | 1,137 |
|  | share rule 0.8 | 7,729 | 61.84 | 0% | 46% | 1,054 |
|  | tuned threshold (1,784) | 7,725 | 61.80 | 0% | 46% | 1,050 |
|  | break-even | 7,764 | 62.11 | 5% | 45% | 1,088 |
|  | break-even, binned q | 7,730 | 61.84 | 1% | 46% | 1,054 |
|  | break-even, blind | 7,724 | 61.79 | 1% | 46% | 1,048 |
|  | hindsight oracle | 6,676 | 53.41 | 46% | 0% | 0 |
| grep-2call | always whole | 10,491 | 83.92 | 100% | 0% | 1,650 |
|  | always inner | 10,931 | 87.45 | 0% | 40% | 2,090 |
|  | whole up to 1,200 | 10,931 | 87.45 | 0% | 40% | 2,090 |
|  | whole up to 4,000 | 10,598 | 84.78 | 13% | 35% | 1,757 |
|  | share rule 0.8 | 10,428 | 83.42 | 17% | 34% | 1,587 |
|  | tuned threshold (7,521) | 9,974 | 79.79 | 62% | 16% | 1,133 |
|  | break-even | 9,991 | 79.92 | 70% | 15% | 1,150 |
|  | break-even, binned q | 10,028 | 80.22 | 78% | 11% | 1,187 |
|  | break-even, blind | 10,154 | 81.23 | 76% | 12% | 1,313 |
|  | hindsight oracle | 8,841 | 70.73 | 59% | 0% | 0 |

### ConditionalQA, haiku-5.5

ConditionalQA at haiku-5.5, priced at $0.10 per million fresh input tokens.

| Inner reader | Policy | Cost | USD per 1,000 | Read whole | Missed | Above oracle |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 5,221 | 0.52 | 100% | 0% | 1,637 |
|  | always inner | 4,913 | 0.49 | 0% | 21% | 1,328 |
|  | whole up to 1,200 | 4,847 | 0.48 | 25% | 20% | 1,262 |
|  | whole up to 4,000 | 4,774 | 0.48 | 80% | 8% | 1,190 |
|  | share rule 0.8 | 4,801 | 0.48 | 35% | 19% | 1,217 |
|  | tuned threshold (3,510) | 4,735 | 0.47 | 76% | 9% | 1,151 |
|  | break-even | 4,778 | 0.48 | 58% | 15% | 1,194 |
|  | break-even, binned q | 4,674 | 0.47 | 73% | 9% | 1,090 |
|  | break-even, blind | 4,745 | 0.47 | 74% | 10% | 1,161 |
|  | hindsight oracle | 3,584 | 0.36 | 46% | 0% | 0 |
| best passages (bm25-passages@4x3) | always whole | 5,221 | 0.52 | 100% | 0% | 958 |
|  | always inner | 8,723 | 0.87 | 0% | 72% | 4,460 |
|  | whole up to 1,200 | 7,541 | 0.75 | 25% | 52% | 3,278 |
|  | whole up to 4,000 | 5,502 | 0.55 | 80% | 14% | 1,238 |
|  | share rule 0.8 | 8,079 | 0.81 | 16% | 61% | 3,816 |
|  | tuned threshold (12,994) | 5,221 | 0.52 | 100% | 0% | 958 |
|  | break-even | 5,221 | 0.52 | 100% | 0% | 958 |
|  | break-even, binned q | 5,221 | 0.52 | 100% | 0% | 958 |
|  | break-even, blind | 5,221 | 0.52 | 100% | 0% | 958 |
|  | hindsight oracle | 4,263 | 0.43 | 72% | 0% | 0 |
| grep-2call | always whole | 5,221 | 0.52 | 100% | 0% | 202 |
|  | always inner | 14,632 | 1.46 | 0% | 72% | 9,612 |
|  | whole up to 1,200 | 12,146 | 1.21 | 25% | 55% | 7,127 |
|  | whole up to 4,000 | 6,710 | 0.67 | 80% | 14% | 1,691 |
|  | share rule 0.8 | 14,542 | 1.45 | 1% | 71% | 9,523 |
|  | tuned threshold (12,994) | 5,221 | 0.52 | 100% | 0% | 202 |
|  | break-even | 5,221 | 0.52 | 100% | 0% | 202 |
|  | break-even, binned q | 5,221 | 0.52 | 100% | 0% | 202 |
|  | break-even, blind | 5,221 | 0.52 | 100% | 0% | 202 |
|  | hindsight oracle | 5,019 | 0.50 | 92% | 0% | 0 |

### ConditionalQA, sonnet-5.5

ConditionalQA at sonnet-5.5, priced at $2.00 per million fresh input tokens.

| Inner reader | Policy | Cost | USD per 1,000 | Read whole | Missed | Above oracle |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 4,061 | 8.12 | 100% | 0% | 1,273 |
|  | always inner | 3,561 | 7.12 | 0% | 21% | 773 |
|  | whole up to 1,200 | 3,519 | 7.04 | 25% | 20% | 731 |
|  | whole up to 4,000 | 3,615 | 7.23 | 80% | 8% | 827 |
|  | share rule 0.8 | 3,493 | 6.99 | 35% | 19% | 705 |
|  | tuned threshold (1,898) | 3,512 | 7.02 | 49% | 17% | 724 |
|  | break-even | 3,484 | 6.97 | 50% | 16% | 696 |
|  | break-even, binned q | 3,529 | 7.06 | 53% | 15% | 741 |
|  | break-even, blind | 3,508 | 7.02 | 42% | 17% | 720 |
|  | hindsight oracle | 2,788 | 5.58 | 46% | 0% | 0 |
| best passages (bm25-passages@4x3) | always whole | 4,061 | 8.12 | 100% | 0% | 745 |
|  | always inner | 5,883 | 11.77 | 0% | 72% | 2,568 |
|  | whole up to 1,200 | 5,208 | 10.42 | 25% | 52% | 1,892 |
|  | whole up to 4,000 | 4,108 | 8.22 | 80% | 14% | 792 |
|  | share rule 0.8 | 5,516 | 11.03 | 16% | 61% | 2,201 |
|  | tuned threshold (12,994) | 4,061 | 8.12 | 100% | 0% | 745 |
|  | break-even | 4,061 | 8.12 | 100% | 0% | 745 |
|  | break-even, binned q | 4,061 | 8.12 | 100% | 0% | 745 |
|  | break-even, blind | 4,061 | 8.12 | 100% | 0% | 745 |
|  | hindsight oracle | 3,316 | 6.63 | 72% | 0% | 0 |
| grep-2call | always whole | 4,061 | 8.12 | 100% | 0% | 253 |
|  | always inner | 9,262 | 18.52 | 0% | 72% | 5,455 |
|  | whole up to 1,200 | 7,850 | 15.70 | 25% | 55% | 4,042 |
|  | whole up to 4,000 | 4,798 | 9.60 | 80% | 14% | 990 |
|  | share rule 0.8 | 9,211 | 18.42 | 1% | 71% | 5,403 |
|  | tuned threshold (12,994) | 4,061 | 8.12 | 100% | 0% | 253 |
|  | break-even | 4,061 | 8.12 | 100% | 0% | 253 |
|  | break-even, binned q | 4,061 | 8.12 | 100% | 0% | 253 |
|  | break-even, blind | 4,061 | 8.12 | 100% | 0% | 253 |
|  | hindsight oracle | 3,808 | 7.62 | 92% | 0% | 0 |

### ConditionalQA, opus-5.5

ConditionalQA at opus-5.5, priced at $4.00 per million fresh input tokens. Its price ratios equal those of sonnet-5.5, so only the USD column differs.

| Inner reader | Policy | Cost | USD per 1,000 | Read whole | Missed | Above oracle |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 4,061 | 16.24 | 100% | 0% | 1,273 |
|  | always inner | 3,561 | 14.24 | 0% | 21% | 773 |
|  | whole up to 1,200 | 3,519 | 14.07 | 25% | 20% | 731 |
|  | whole up to 4,000 | 3,615 | 14.46 | 80% | 8% | 827 |
|  | share rule 0.8 | 3,493 | 13.97 | 35% | 19% | 705 |
|  | tuned threshold (1,898) | 3,512 | 14.05 | 49% | 17% | 724 |
|  | break-even | 3,484 | 13.94 | 50% | 16% | 696 |
|  | break-even, binned q | 3,529 | 14.12 | 53% | 15% | 741 |
|  | break-even, blind | 3,508 | 14.03 | 42% | 17% | 720 |
|  | hindsight oracle | 2,788 | 11.15 | 46% | 0% | 0 |
| best passages (bm25-passages@4x3) | always whole | 4,061 | 16.24 | 100% | 0% | 745 |
|  | always inner | 5,883 | 23.53 | 0% | 72% | 2,568 |
|  | whole up to 1,200 | 5,208 | 20.83 | 25% | 52% | 1,892 |
|  | whole up to 4,000 | 4,108 | 16.43 | 80% | 14% | 792 |
|  | share rule 0.8 | 5,516 | 22.07 | 16% | 61% | 2,201 |
|  | tuned threshold (12,994) | 4,061 | 16.24 | 100% | 0% | 745 |
|  | break-even | 4,061 | 16.24 | 100% | 0% | 745 |
|  | break-even, binned q | 4,061 | 16.24 | 100% | 0% | 745 |
|  | break-even, blind | 4,061 | 16.24 | 100% | 0% | 745 |
|  | hindsight oracle | 3,316 | 13.26 | 72% | 0% | 0 |
| grep-2call | always whole | 4,061 | 16.24 | 100% | 0% | 253 |
|  | always inner | 9,262 | 37.05 | 0% | 72% | 5,455 |
|  | whole up to 1,200 | 7,850 | 31.40 | 25% | 55% | 4,042 |
|  | whole up to 4,000 | 4,798 | 19.19 | 80% | 14% | 990 |
|  | share rule 0.8 | 9,211 | 36.84 | 1% | 71% | 5,403 |
|  | tuned threshold (12,994) | 4,061 | 16.24 | 100% | 0% | 253 |
|  | break-even | 4,061 | 16.24 | 100% | 0% | 253 |
|  | break-even, binned q | 4,061 | 16.24 | 100% | 0% | 253 |
|  | break-even, blind | 4,061 | 16.24 | 100% | 0% | 253 |
|  | hindsight oracle | 3,808 | 15.23 | 92% | 0% | 0 |

### ConditionalQA, fable-5.2

ConditionalQA at fable-5.2, priced at $8.00 per million fresh input tokens.

| Inner reader | Policy | Cost | USD per 1,000 | Read whole | Missed | Above oracle |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 3,481 | 27.85 | 100% | 0% | 1,091 |
|  | always inner | 2,885 | 23.08 | 0% | 21% | 495 |
|  | whole up to 1,200 | 2,854 | 22.84 | 25% | 20% | 465 |
|  | whole up to 4,000 | 3,036 | 24.29 | 80% | 8% | 646 |
|  | share rule 0.8 | 2,838 | 22.71 | 35% | 19% | 449 |
|  | tuned threshold (1,465) | 2,839 | 22.72 | 34% | 19% | 450 |
|  | break-even | 2,850 | 22.80 | 41% | 18% | 461 |
|  | break-even, binned q | 2,867 | 22.93 | 37% | 20% | 477 |
|  | break-even, blind | 2,848 | 22.78 | 27% | 19% | 458 |
|  | hindsight oracle | 2,390 | 19.12 | 46% | 0% | 0 |
| best passages (bm25-passages@4x3) | always whole | 3,481 | 27.85 | 100% | 0% | 639 |
|  | always inner | 4,464 | 35.71 | 0% | 72% | 1,621 |
|  | whole up to 1,200 | 4,042 | 32.34 | 25% | 52% | 1,200 |
|  | whole up to 4,000 | 3,411 | 27.29 | 80% | 14% | 569 |
|  | share rule 0.8 | 4,235 | 33.88 | 16% | 61% | 1,393 |
|  | tuned threshold (6,199) | 3,481 | 27.85 | 100% | 0% | 639 |
|  | break-even | 3,443 | 27.54 | 97% | 2% | 601 |
|  | break-even, binned q | 3,481 | 27.85 | 100% | 0% | 639 |
|  | break-even, blind | 3,481 | 27.85 | 100% | 0% | 639 |
|  | hindsight oracle | 2,842 | 22.74 | 72% | 0% | 0 |
| grep-2call | always whole | 3,481 | 27.85 | 100% | 0% | 292 |
|  | always inner | 6,578 | 52.62 | 0% | 72% | 3,389 |
|  | whole up to 1,200 | 5,702 | 45.61 | 25% | 55% | 2,513 |
|  | whole up to 4,000 | 3,842 | 30.73 | 80% | 14% | 653 |
|  | share rule 0.8 | 6,545 | 52.36 | 1% | 71% | 3,357 |
|  | tuned threshold (12,994) | 3,481 | 27.85 | 100% | 0% | 292 |
|  | break-even | 3,481 | 27.85 | 100% | 0% | 292 |
|  | break-even, binned q | 3,481 | 27.85 | 100% | 0% | 292 |
|  | break-even, blind | 3,481 | 27.85 | 100% | 0% | 292 |
|  | hindsight oracle | 3,188 | 25.51 | 89% | 0% | 0 |

## Break-even against each other policy

The difference is break-even minus the other policy, per question, with a 95% interval that resamples documents. A negative difference means the break-even rule is cheaper. This table is the middle regime at sonnet-5.5; opus-5.5 has the same price ratios and the same numbers.

| Dataset | Inner reader | Policy | Difference | 95% CI |
| --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@4 | always whole | -3,436.5 | [-3,994.1, -2,918.1] |
|  |  | always inner | 45.1 | [12.1, 78.0] |
|  |  | whole up to 1,200 | 45.1 | [12.1, 78.0] |
|  |  | whole up to 4,000 | -75.8 | [-146.1, -4.6] |
|  |  | share rule 0.8 | 29.2 | [-2.7, 59.2] |
|  |  | tuned threshold | 49.1 | [17.3, 81.4] |
|  |  | break-even, binned q | 44.8 | [17.5, 71.7] |
|  |  | break-even, blind | 41.2 | [11.1, 71.8] |
| QASPER | best passages | always whole | -2,738.5 | [-3,308.4, -2,183.9] |
|  |  | always inner | 40.9 | [-33.9, 119.2] |
|  |  | whole up to 1,200 | 40.9 | [-33.9, 119.2] |
|  |  | whole up to 4,000 | -11.4 | [-68.1, 50.7] |
|  |  | share rule 0.8 | 39.0 | [-35.7, 117.4] |
|  |  | tuned threshold | 44.9 | [-30.3, 123.5] |
|  |  | break-even, binned q | 25.1 | [-43.4, 101.3] |
|  |  | break-even, blind | 43.8 | [-29.2, 122.9] |
| QASPER | grep-2call | always whole | -255.4 | [-534.3, -4.6] |
|  |  | always inner | -2,106.5 | [-2,419.1, -1,784.1] |
|  |  | whole up to 1,200 | -2,106.5 | [-2,419.1, -1,784.1] |
|  |  | whole up to 4,000 | -1,554.2 | [-1,860.2, -1,245.9] |
|  |  | share rule 0.8 | -1,297.2 | [-1,564.5, -1,019.8] |
|  |  | tuned threshold | 0.2 | [-127.6, 121.0] |
|  |  | break-even, binned q | 26.4 | [-105.0, 155.2] |
|  |  | break-even, blind | 14.3 | [-117.0, 141.5] |
| ConditionalQA | bm25-nodes@4 | always whole | -576.8 | [-1,029.3, -143.7] |
|  |  | always inner | -76.5 | [-162.7, -6.0] |
|  |  | whole up to 1,200 | -34.4 | [-118.5, 26.9] |
|  |  | whole up to 4,000 | -131.1 | [-336.4, 78.7] |
|  |  | share rule 0.8 | -8.4 | [-83.0, 52.4] |
|  |  | tuned threshold | -27.8 | [-104.3, 46.1] |
|  |  | break-even, binned q | -45.0 | [-135.3, 39.6] |
|  |  | break-even, blind | -23.7 | [-123.6, 66.0] |
| ConditionalQA | best passages | always whole | 0.0 | [0.0, 0.0] |
|  |  | always inner | -1,822.5 | [-2,254.2, -1,409.3] |
|  |  | whole up to 1,200 | -1,147.3 | [-1,566.5, -752.5] |
|  |  | whole up to 4,000 | -46.8 | [-269.9, 153.7] |
|  |  | share rule 0.8 | -1,455.5 | [-1,875.8, -1,049.5] |
|  |  | tuned threshold | 0.0 | [0.0, 0.0] |
|  |  | break-even, binned q | 0.0 | [0.0, 0.0] |
|  |  | break-even, blind | 0.0 | [0.0, 0.0] |
| ConditionalQA | grep-2call | always whole | 0.0 | [0.0, 0.0] |
|  |  | always inner | -5,201.5 | [-5,625.9, -4,793.9] |
|  |  | whole up to 1,200 | -3,789.1 | [-4,471.3, -3,115.3] |
|  |  | whole up to 4,000 | -737.0 | [-1,254.1, -234.1] |
|  |  | share rule 0.8 | -5,150.0 | [-5,577.0, -4,744.4] |
|  |  | tuned threshold | 0.0 | [0.0, 0.0] |
|  |  | break-even, binned q | 0.0 | [0.0, 0.0] |
|  |  | break-even, blind | 0.0 | [0.0, 0.0] |

This table counts, over all 27 regimes and the 4 cached profiles (108 cases per row), where the interval lies.

| Dataset | Inner reader | Policy | Break-even cheaper | Interval covers 0 | Break-even dearer |
| --- | --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@4 | always whole | 105 | 3 | 0 |
|  |  | always inner | 8 | 18 | 82 |
|  |  | whole up to 1,200 | 8 | 18 | 82 |
|  |  | whole up to 4,000 | 60 | 40 | 8 |
|  |  | share rule 0.8 | 24 | 51 | 33 |
|  |  | tuned threshold | 0 | 21 | 87 |
|  |  | break-even, binned q | 0 | 48 | 60 |
|  |  | break-even, blind | 0 | 17 | 91 |
| QASPER | best passages | always whole | 93 | 15 | 0 |
|  |  | always inner | 18 | 73 | 17 |
|  |  | whole up to 1,200 | 18 | 73 | 17 |
|  |  | whole up to 4,000 | 46 | 62 | 0 |
|  |  | share rule 0.8 | 18 | 78 | 12 |
|  |  | tuned threshold | 4 | 74 | 30 |
|  |  | break-even, binned q | 6 | 86 | 16 |
|  |  | break-even, blind | 2 | 77 | 29 |
| QASPER | grep-2call | always whole | 56 | 52 | 0 |
|  |  | always inner | 108 | 0 | 0 |
|  |  | whole up to 1,200 | 108 | 0 | 0 |
|  |  | whole up to 4,000 | 108 | 0 | 0 |
|  |  | share rule 0.8 | 83 | 20 | 5 |
|  |  | tuned threshold | 16 | 92 | 0 |
|  |  | break-even, binned q | 2 | 82 | 24 |
|  |  | break-even, blind | 18 | 82 | 8 |
| ConditionalQA | bm25-nodes@4 | always whole | 65 | 43 | 0 |
|  |  | always inner | 85 | 23 | 0 |
|  |  | whole up to 1,200 | 44 | 64 | 0 |
|  |  | whole up to 4,000 | 43 | 59 | 6 |
|  |  | share rule 0.8 | 16 | 92 | 0 |
|  |  | tuned threshold | 21 | 83 | 4 |
|  |  | break-even, binned q | 0 | 99 | 9 |
|  |  | break-even, blind | 31 | 77 | 0 |
| ConditionalQA | best passages | always whole | 21 | 87 | 0 |
|  |  | always inner | 108 | 0 | 0 |
|  |  | whole up to 1,200 | 97 | 11 | 0 |
|  |  | whole up to 4,000 | 34 | 74 | 0 |
|  |  | share rule 0.8 | 107 | 1 | 0 |
|  |  | tuned threshold | 0 | 107 | 1 |
|  |  | break-even, binned q | 1 | 106 | 1 |
|  |  | break-even, blind | 0 | 107 | 1 |
| ConditionalQA | grep-2call | always whole | 8 | 100 | 0 |
|  |  | always inner | 108 | 0 | 0 |
|  |  | whole up to 1,200 | 104 | 4 | 0 |
|  |  | whole up to 4,000 | 79 | 29 | 0 |
|  |  | share rule 0.8 | 108 | 0 | 0 |
|  |  | tuned threshold | 0 | 104 | 4 |
|  |  | break-even, binned q | 0 | 101 | 7 |
|  |  | break-even, blind | 0 | 102 | 6 |

## Regret across regimes

Regret is a policy's mean cost over that of the hindsight oracle, minus 1. Excess is its mean cost over that of the cheapest price-blind policy (1 to 5) in the same regime, minus 1, so a negative excess beats every price-blind policy. Both are taken per regime, then averaged and maximised over the regimes. Best counts the regimes in which the policy is the cheapest one other than the oracle, every tied policy counting. These tables are sonnet-5.5 over the nine regimes with a = 150.

### QASPER, bm25-nodes@4

| Policy | Mean regret | Max regret | Mean excess | Max excess | Regimes where best |
| --- | --- | --- | --- | --- | --- |
| always whole | 63.1% | 63.1% | 38.6% | 57.4% | 0 |
| always inner | 19.6% | 52.8% | 0.2% | 1.1% | 2 |
| whole up to 1,200 | 19.6% | 52.8% | 0.2% | 1.1% | 2 |
| whole up to 4,000 | 21.0% | 51.1% | 1.4% | 2.7% | 0 |
| share rule 0.8 | 19.8% | 52.9% | 0.3% | 1.2% | 0 |
| tuned threshold | 19.4% | 49.3% | 0.0% | 0.8% | 5 |
| break-even | 19.8% | 49.0% | 0.3% | 1.3% | 0 |
| break-even, binned q | 19.0% | 48.6% | -0.2% | 0.4% | 2 |
| break-even, blind | 19.3% | 50.3% | -0.1% | 0.1% | 1 |
| hindsight oracle | 0.0% | 0.0% | -15.0% | -3.5% | n/a |

### QASPER, best passages

| Policy | Mean regret | Max regret | Mean excess | Max excess | Regimes where best |
| --- | --- | --- | --- | --- | --- |
| always whole | 57.1% | 57.1% | 29.3% | 50.2% | 0 |
| always inner | 25.3% | 68.3% | 1.0% | 7.1% | 0 |
| whole up to 1,200 | 25.3% | 68.3% | 1.0% | 7.1% | 0 |
| whole up to 4,000 | 25.6% | 63.9% | 1.4% | 4.3% | 1 |
| share rule 0.8 | 25.3% | 68.3% | 1.0% | 7.1% | 0 |
| tuned threshold | 23.5% | 55.6% | -0.2% | 0.1% | 5 |
| break-even | 23.8% | 57.3% | 0.0% | 0.6% | 1 |
| break-even, binned q | 23.9% | 55.2% | 0.1% | 1.5% | 1 |
| break-even, blind | 23.5% | 55.7% | -0.2% | 0.1% | 3 |
| hindsight oracle | 0.0% | 0.0% | -17.7% | -4.4% | n/a |

### QASPER, grep-2call

| Policy | Mean regret | Max regret | Mean excess | Max excess | Regimes where best |
| --- | --- | --- | --- | --- | --- |
| always whole | 16.2% | 29.8% | 6.3% | 22.5% | 1 |
| always inner | 39.0% | 109.1% | 28.0% | 104.7% | 0 |
| whole up to 1,200 | 39.0% | 109.1% | 28.0% | 104.7% | 0 |
| whole up to 4,000 | 33.1% | 93.2% | 22.5% | 89.0% | 0 |
| share rule 0.8 | 30.4% | 87.2% | 20.1% | 83.2% | 0 |
| tuned threshold | 8.6% | 12.2% | -0.7% | 0.9% | 2 |
| break-even | 8.7% | 12.2% | -0.6% | 0.8% | 1 |
| break-even, binned q | 8.4% | 11.9% | -0.8% | 0.3% | 6 |
| break-even, blind | 8.8% | 12.0% | -0.5% | 1.0% | 1 |
| hindsight oracle | 0.0% | 0.0% | -8.4% | -2.1% | n/a |

### ConditionalQA, bm25-nodes@4

| Policy | Mean regret | Max regret | Mean excess | Max excess | Regimes where best |
| --- | --- | --- | --- | --- | --- |
| always whole | 45.7% | 45.7% | 18.8% | 37.6% | 1 |
| always inner | 32.6% | 86.1% | 6.0% | 27.8% | 0 |
| whole up to 1,200 | 30.9% | 82.5% | 4.7% | 25.3% | 0 |
| whole up to 4,000 | 31.5% | 51.6% | 6.4% | 15.1% | 1 |
| share rule 0.8 | 29.8% | 79.5% | 3.9% | 23.2% | 2 |
| tuned threshold | 24.1% | 45.7% | 0.0% | 0.6% | 3 |
| break-even | 25.9% | 56.2% | 1.2% | 7.2% | 1 |
| break-even, binned q | 24.6% | 47.4% | 0.3% | 2.7% | 4 |
| break-even, blind | 25.0% | 47.7% | 0.6% | 2.9% | 1 |
| hindsight oracle | 0.0% | 0.0% | -18.5% | -5.5% | n/a |

### ConditionalQA, best passages

| Policy | Mean regret | Max regret | Mean excess | Max excess | Regimes where best |
| --- | --- | --- | --- | --- | --- |
| always whole | 22.5% | 22.5% | 2.9% | 9.1% | 5 |
| always inner | 91.6% | 248.3% | 59.5% | 184.4% | 0 |
| whole up to 1,200 | 67.4% | 181.5% | 39.6% | 129.9% | 0 |
| whole up to 4,000 | 26.6% | 56.3% | 6.1% | 27.6% | 3 |
| share rule 0.8 | 78.4% | 211.8% | 48.7% | 154.6% | 0 |
| tuned threshold | 19.2% | 22.5% | 0.0% | 0.6% | 5 |
| break-even | 19.2% | 22.5% | 0.0% | 0.8% | 6 |
| break-even, binned q | 19.2% | 22.5% | 0.1% | 0.6% | 5 |
| break-even, blind | 19.7% | 22.5% | 0.5% | 3.3% | 5 |
| hindsight oracle | 0.0% | 0.0% | -16.0% | -11.0% | n/a |

### ConditionalQA, grep-2call

| Policy | Mean regret | Max regret | Mean excess | Max excess | Regimes where best |
| --- | --- | --- | --- | --- | --- |
| always whole | 8.4% | 19.1% | 0.7% | 5.6% | 6 |
| always inner | 169.0% | 459.0% | 156.4% | 459.0% | 0 |
| whole up to 1,200 | 125.9% | 342.8% | 114.8% | 342.8% | 0 |
| whole up to 4,000 | 32.4% | 83.9% | 24.3% | 83.9% | 1 |
| share rule 0.8 | 167.4% | 454.9% | 154.9% | 454.9% | 0 |
| tuned threshold | 7.7% | 15.1% | 0.0% | 0.7% | 7 |
| break-even | 7.9% | 16.1% | 0.3% | 1.6% | 6 |
| break-even, binned q | 7.7% | 14.9% | 0.1% | 0.6% | 6 |
| break-even, blind | 7.7% | 15.1% | 0.0% | 0.7% | 7 |
| hindsight oracle | 0.0% | 0.0% | -6.9% | 0.0% | n/a |

### Max excess at every cached profile

This table gives each policy's max excess over the nine regimes with a = 150.

| Dataset | Inner reader | Profile | always whole | always inner | whole up to 1,200 | whole up to 4,000 | share rule 0.8 | tuned threshold | break-even | break-even, binned q | break-even, blind |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@4 | haiku-5.5 | 58.1% | 20.3% | 20.3% | 16.8% | 20.2% | 0.1% | 1.8% | 0.4% | 0.1% |
| QASPER | bm25-nodes@4 | sonnet-5.5 | 57.4% | 1.1% | 1.1% | 2.7% | 1.2% | 0.8% | 1.3% | 0.4% | 0.1% |
| QASPER | bm25-nodes@4 | opus-5.5 | 57.4% | 1.1% | 1.1% | 2.7% | 1.2% | 0.8% | 1.3% | 0.4% | 0.1% |
| QASPER | bm25-nodes@4 | fable-5.2 | 56.5% | 0.0% | 0.0% | 2.6% | 0.2% | 0.3% | 1.4% | 0.5% | 0.1% |
| QASPER | best passages | haiku-5.5 | 51.1% | 42.7% | 42.7% | 36.2% | 42.7% | 0.3% | 0.7% | 1.3% | 0.2% |
| QASPER | best passages | sonnet-5.5 | 50.2% | 7.1% | 7.1% | 4.3% | 7.1% | 0.1% | 0.6% | 1.5% | 0.1% |
| QASPER | best passages | opus-5.5 | 50.2% | 7.1% | 7.1% | 4.3% | 7.1% | 0.1% | 0.6% | 1.5% | 0.1% |
| QASPER | best passages | fable-5.2 | 49.1% | 0.8% | 0.8% | 2.3% | 0.9% | 0.0% | 0.8% | 0.2% | 0.2% |
| QASPER | grep-2call | haiku-5.5 | 24.0% | 211.8% | 211.8% | 182.9% | 172.6% | 0.9% | 1.2% | 0.3% | 0.9% |
| QASPER | grep-2call | sonnet-5.5 | 22.5% | 104.7% | 104.7% | 89.0% | 83.2% | 0.9% | 0.8% | 0.3% | 1.0% |
| QASPER | grep-2call | opus-5.5 | 22.5% | 104.7% | 104.7% | 89.0% | 83.2% | 0.9% | 0.8% | 0.3% | 1.0% |
| QASPER | grep-2call | fable-5.2 | 20.7% | 47.9% | 47.9% | 39.3% | 35.9% | 1.0% | 0.2% | -0.1% | 1.0% |
| ConditionalQA | bm25-nodes@4 | haiku-5.5 | 38.6% | 75.6% | 71.4% | 22.0% | 67.6% | 0.3% | 19.2% | 8.3% | 0.7% |
| ConditionalQA | bm25-nodes@4 | sonnet-5.5 | 37.6% | 27.8% | 25.3% | 15.1% | 23.2% | 0.6% | 7.2% | 2.7% | 2.9% |
| ConditionalQA | bm25-nodes@4 | opus-5.5 | 37.6% | 27.8% | 25.3% | 15.1% | 23.2% | 0.6% | 7.2% | 2.7% | 2.9% |
| ConditionalQA | bm25-nodes@4 | fable-5.2 | 36.4% | 8.4% | 6.7% | 14.4% | 5.5% | 0.7% | 1.4% | 2.2% | 0.8% |
| ConditionalQA | best passages | haiku-5.5 | 10.5% | 350.6% | 250.9% | 59.2% | 296.1% | 4.2% | 0.8% | 4.5% | 3.0% |
| ConditionalQA | best passages | sonnet-5.5 | 9.1% | 184.4% | 129.9% | 27.6% | 154.6% | 0.6% | 0.8% | 0.6% | 3.3% |
| ConditionalQA | best passages | opus-5.5 | 9.1% | 184.4% | 129.9% | 27.6% | 154.6% | 0.6% | 0.8% | 0.6% | 3.3% |
| ConditionalQA | best passages | fable-5.2 | 8.5% | 96.4% | 65.8% | 10.9% | 79.7% | 2.1% | 0.9% | 2.1% | 2.1% |
| ConditionalQA | grep-2call | haiku-5.5 | 6.6% | 852.4% | 639.3% | 162.1% | 844.9% | 0.7% | 1.7% | 0.6% | 0.7% |
| ConditionalQA | grep-2call | sonnet-5.5 | 5.6% | 459.0% | 342.8% | 83.9% | 454.9% | 0.7% | 1.6% | 0.6% | 0.7% |
| ConditionalQA | grep-2call | opus-5.5 | 5.6% | 459.0% | 342.8% | 83.9% | 454.9% | 0.7% | 1.6% | 0.6% | 0.7% |
| ConditionalQA | grep-2call | fable-5.2 | 4.3% | 250.8% | 185.8% | 42.5% | 248.5% | 1.6% | 1.5% | 1.2% | 1.1% |

## Cost model checks

The ledger and the closed forms were compared on 4,050 cases in exact arithmetic (every profile, C, T and a below, three file sizes, two partial sizes, both modes, hit and miss, and a three-call read): 0 differed.

### Break-even file size

F* is the file size in tokens above which a partial read of P = 800 tokens is expected to cost less than reading the whole file, for a miss rate q, at a = 150. R is the price of one extra call; the simplified R leaves out holding the tool call itself, and the last column says how far that changes F* in mode repeat at q = 0.3. In mode remainder with q = 1 a partial read never wins.

| Profile | C | T | R | Simplified R error | F* repeat q=0.3 | F* repeat q=1 | F* remainder q=0.3 | F* remainder q=1 | F* error with simplified R |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| haiku-5.5 | 5,000 | 1 | 1,552 | -13.0% | 1,385 | 2,750 | 1,293 | never | -3.2% |
| haiku-5.5 | 5,000 | 10 | 1,688 | -20.0% | 1,265 | 2,350 | 1,121 | never | -3.6% |
| haiku-5.5 | 5,000 | 50 | 2,288 | -41.0% | 1,150 | 1,966 | 957 | never | -3.9% |
| haiku-5.5 | 50,000 | 1 | 6,052 | -3.3% | 2,385 | 6,083 | 2,721 | never | -1.9% |
| haiku-5.5 | 50,000 | 10 | 6,188 | -5.5% | 1,865 | 4,350 | 1,979 | never | -2.4% |
| haiku-5.5 | 50,000 | 50 | 6,788 | -13.8% | 1,366 | 2,686 | 1,265 | never | -3.3% |
| haiku-5.5 | 150,000 | 1 | 16,052 | -1.3% | 4,607 | 13,491 | 5,896 | never | -1.0% |
| haiku-5.5 | 150,000 | 10 | 16,188 | -2.1% | 3,198 | 8,794 | 3,883 | never | -1.4% |
| haiku-5.5 | 150,000 | 50 | 16,788 | -5.6% | 1,846 | 4,286 | 1,951 | never | -2.4% |
| sonnet-5.5 | 5,000 | 1 | 1,245 | -15.7% | 1,327 | 2,558 | 1,210 | never | -3.4% |
| sonnet-5.5 | 5,000 | 10 | 1,312 | -20.0% | 1,265 | 2,350 | 1,121 | never | -3.6% |
| sonnet-5.5 | 5,000 | 50 | 1,612 | -34.9% | 1,169 | 2,030 | 984 | never | -3.8% |
| sonnet-5.5 | 50,000 | 1 | 3,495 | -5.6% | 1,847 | 4,288 | 1,952 | never | -2.4% |
| sonnet-5.5 | 50,000 | 10 | 3,562 | -7.4% | 1,651 | 3,636 | 1,672 | never | -2.7% |
| sonnet-5.5 | 50,000 | 50 | 3,862 | -14.6% | 1,349 | 2,630 | 1,241 | never | -3.3% |
| sonnet-5.5 | 150,000 | 1 | 8,495 | -2.3% | 3,000 | 8,135 | 3,601 | never | -1.5% |
| sonnet-5.5 | 150,000 | 10 | 8,562 | -3.1% | 2,508 | 6,493 | 2,897 | never | -1.8% |
| sonnet-5.5 | 150,000 | 50 | 8,862 | -6.3% | 1,749 | 3,963 | 1,813 | never | -2.6% |
| opus-5.5 | 5,000 | 1 | 1,245 | -15.7% | 1,327 | 2,558 | 1,210 | never | -3.4% |
| opus-5.5 | 5,000 | 10 | 1,312 | -20.0% | 1,265 | 2,350 | 1,121 | never | -3.6% |
| opus-5.5 | 5,000 | 50 | 1,612 | -34.9% | 1,169 | 2,030 | 984 | never | -3.8% |
| opus-5.5 | 50,000 | 1 | 3,495 | -5.6% | 1,847 | 4,288 | 1,952 | never | -2.4% |
| opus-5.5 | 50,000 | 10 | 3,562 | -7.4% | 1,651 | 3,636 | 1,672 | never | -2.7% |
| opus-5.5 | 50,000 | 50 | 3,862 | -14.6% | 1,349 | 2,630 | 1,241 | never | -3.3% |
| opus-5.5 | 150,000 | 1 | 8,495 | -2.3% | 3,000 | 8,135 | 3,601 | never | -1.5% |
| opus-5.5 | 150,000 | 10 | 8,562 | -3.1% | 2,508 | 6,493 | 2,897 | never | -1.8% |
| opus-5.5 | 150,000 | 50 | 8,862 | -6.3% | 1,749 | 3,963 | 1,813 | never | -2.6% |
| fable-5.2 | 5,000 | 1 | 1,091 | -17.5% | 1,297 | 2,456 | 1,167 | never | -3.5% |
| fable-5.2 | 5,000 | 10 | 1,125 | -20.0% | 1,265 | 2,350 | 1,121 | never | -3.6% |
| fable-5.2 | 5,000 | 50 | 1,275 | -29.4% | 1,193 | 2,110 | 1,019 | never | -3.8% |
| fable-5.2 | 50,000 | 1 | 2,216 | -8.6% | 1,561 | 3,338 | 1,545 | never | -2.9% |
| fable-5.2 | 50,000 | 10 | 2,250 | -10.0% | 1,490 | 3,100 | 1,443 | never | -3.0% |
| fable-5.2 | 50,000 | 50 | 2,400 | -15.6% | 1,328 | 2,560 | 1,211 | never | -3.4% |
| fable-5.2 | 150,000 | 1 | 4,716 | -4.1% | 2,150 | 5,299 | 2,385 | never | -2.1% |
| fable-5.2 | 150,000 | 10 | 4,750 | -4.7% | 1,990 | 4,767 | 2,157 | never | -2.3% |
| fable-5.2 | 150,000 | 50 | 4,900 | -7.7% | 1,628 | 3,560 | 1,640 | never | -2.8% |
| uncached | 5,000 | 1 | 7,050 | -4.3% | 2,098 | 5,125 | 2,311 | never | -2.1% |
| uncached | 5,000 | 10 | 8,400 | -19.6% | 1,269 | 2,364 | 1,127 | never | -3.5% |
| uncached | 5,000 | 50 | 14,400 | -53.1% | 1,125 | 1,882 | 921 | never | -4.0% |
| uncached | 50,000 | 1 | 52,050 | -0.6% | 8,848 | 27,625 | 11,954 | never | -0.5% |
| uncached | 50,000 | 10 | 53,400 | -3.1% | 2,496 | 6,455 | 2,881 | never | -1.8% |
| uncached | 50,000 | 50 | 59,400 | -12.9% | 1,389 | 2,765 | 1,299 | never | -3.2% |
| uncached | 150,000 | 1 | 152,050 | -0.2% | 23,848 | 77,625 | 33,382 | never | -0.2% |
| uncached | 150,000 | 10 | 153,400 | -1.1% | 5,224 | 15,546 | 6,777 | never | -0.9% |
| uncached | 150,000 | 50 | 159,400 | -4.8% | 1,978 | 4,725 | 2,140 | never | -2.3% |

## Repeated lookups in one file

K lookups hit one file in a session, s calls apart, with T_end calls after the last. A file read whole at the first lookup answers every later lookup from context. Partial throughout reads P tokens at every lookup, each after the first in one extra call. Deferral at lookup j reads P tokens at lookups 1 to j - 1 and the unread rest at lookup j. The hindsight optimum is the cheapest of these for the actual K. Costs are on the ledger, net of shared costs. Grid: C in 5,000, 50,000, 150,000; F in 1,200, 4,000, 16,000; K in 1, 2, 3, 4, 6, 10, 20; P in 200, 800; T_end in 1, 10, 50; a in 60, 150, 400; s in 1, 5, 20, four cached profiles: 1,944 points without K.

A rule that does not know K must choose its first read before K is known. At each point and K, rw(K) is the cost of reading whole first over the optimum, and rp(K) the cheapest cost of any strategy that starts partial over the optimum. A rule that starts whole has the worst ratio max rw(K) over K, and one that starts partial at least max rp(K), so no deterministic rule does better than the smaller of the two: the deterministic bound. Every strategy holds the tokens of the first lookup to the end, so with P below F reading whole first never costs more than F/P times the optimum, and at K = 1 it costs exactly that, so the deterministic bound is the smaller of F/P and max rp(K). A rule that starts whole with probability pi has an expected ratio of at least pi rw(K) + (1 - pi) rp(K) at each K; the randomised bound is the smallest worst case of that over pi, and no rule, randomised or not, does better on that family of sessions. This table gives the largest bounds over the points with a = 150 and where the randomised one occurs, with its pi and the K values whose lines meet there.

| Profile | C | Deterministic bound | Randomised bound | Randomised bound at | pi | K that bind |
| --- | --- | --- | --- | --- | --- | --- |
| haiku-5.5 | 5,000 | 1.77 | 1.67 | F = 1,200, P = 200, s = 1, T_end = 1 | 0.13 | 1 and 3 |
| haiku-5.5 | 50,000 | 4.19 | 2.95 | F = 1,200, P = 200, s = 1, T_end = 1 | 0.39 | 1 and 3 |
| haiku-5.5 | 150,000 | 6.00 | 4.16 | F = 1,200, P = 200, s = 1, T_end = 1 | 0.63 | 1 and 3 |
| sonnet-5.5 | 5,000 | 1.70 | 1.62 | F = 1,200, P = 200, s = 1, T_end = 1 | 0.12 | 1 and 3 |
| sonnet-5.5 | 50,000 | 3.04 | 2.45 | F = 1,200, P = 200, s = 1, T_end = 1 | 0.29 | 1 and 3 |
| sonnet-5.5 | 150,000 | 6.00 | 3.50 | F = 1,200, P = 200, s = 1, T_end = 1 | 0.50 | 1 and 3 |
| opus-5.5 | 5,000 | 1.70 | 1.62 | F = 1,200, P = 200, s = 1, T_end = 1 | 0.12 | 1 and 3 |
| opus-5.5 | 50,000 | 3.04 | 2.45 | F = 1,200, P = 200, s = 1, T_end = 1 | 0.29 | 1 and 3 |
| opus-5.5 | 150,000 | 6.00 | 3.50 | F = 1,200, P = 200, s = 1, T_end = 1 | 0.50 | 1 and 3 |
| fable-5.2 | 5,000 | 1.67 | 1.59 | F = 1,200, P = 200, s = 1, T_end = 1 | 0.12 | 1 and 3 |
| fable-5.2 | 50,000 | 2.37 | 2.08 | F = 1,200, P = 200, s = 1, T_end = 1 | 0.22 | 1 and 3 |
| fable-5.2 | 150,000 | 3.95 | 2.85 | F = 1,200, P = 200, s = 1, T_end = 1 | 0.37 | 1 and 3 |

Over all points the largest deterministic bound is 6.00 (first at haiku-5.5, C = 150,000, a = 60, F = 1,200, P = 200, s = 1, T_end = 1) and the largest randomised bound is 4.27 (at haiku-5.5, C = 150,000, a = 400, F = 1,200, P = 200, s = 1, T_end = 1, pi = 0.65, K = 1 and 2); the deterministic bound exceeds 2 at 249 points and the randomised bound at 197.

The online rule reads P tokens per lookup until the extra-call cost it has spent on the file reaches the cost of holding the unread remainder for the calls left in the session, then reads the remainder once. It always starts partial, so its ratio is at least rp(K). Against the hindsight optimum its worst ratio is 19.92, at haiku-5.5, C = 150,000, a = 400, K = 3, F = 1,200, P = 200, s = 1, T_end = 1, where reading whole at the first lookup is optimal. The ratio exceeds 2 at 3,463 of 13,608 combinations of point and K.

A deferral is strictly cheaper than both reading whole and partial throughout at 248 of the 13,608 combinations of point and K.
