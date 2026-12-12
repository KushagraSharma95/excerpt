# ogbench pilot summary

No model read or answered anything here. Evidence recall says whether a reader delivered the text annotators marked as evidence; it is not answer accuracy. Costs are predictions from list prices recorded 2026-11-03 and checked against the vendor's price page as read on 2026-12-12, and a cost model, not metered bills. Token counts come from a heuristic estimator, and the grep readers are scripted stand-ins for an agent.

## Questions included

This table counts the questions of each split and why some were left out. Train is the calibration split and dev the test split.

| Dataset | Split | Questions | Included | Unanswerable | Tables or figures only | No evidence | Evidence not found |
| --- | --- | --- | --- | --- | --- | --- | --- |
| QASPER | train | 2,593 | 2,101 | 271 | 139 | 82 | 0 |
| QASPER | dev | 1,005 | 892 | 60 | 35 | 18 | 0 |
| ConditionalQA | train | 2,338 | 2,246 | 91 | 0 | 1 | 0 |
| ConditionalQA | dev | 285 | 271 | 14 | 0 | 0 | 0 |

### Table and figure evidence

QASPER annotators can cite a table or figure. Such evidence is dropped from the annotator's set, so a question can count as a hit on its text alone even when the table or figure part was not delivered. An annotator set is dropped entirely when no text evidence is left or its text is not found. This table counts, over the included questions: those where some annotator cited a table or figure; those where some kept set lost such a part; those where every kept set lost one; the annotator sets dropped, and the questions that lost at least one; and the text-only questions, none of whose annotators cited a table or figure, which form the text-only subset below.

| Dataset | Split | Cite a table or figure | Some kept set lost one | Every kept set lost one | Sets dropped | Questions with a set dropped | Text only |
| --- | --- | --- | --- | --- | --- | --- | --- |
| QASPER | train | 181 | 180 | 173 | 7 | 7 | 1,920 |
| QASPER | dev | 129 | 104 | 66 | 65 | 65 | 763 |
| ConditionalQA | train | 0 | 0 | 0 | 0 | 0 | 2,246 |
| ConditionalQA | dev | 0 | 0 | 0 | 0 | 0 | 271 |

## Evidence recall on the test split

Recall is the share of questions for which a reader delivered every evidence unit of at least one annotator. The interval is a 95% bootstrap interval that resamples documents. Strict recall counts only questions with an annotator whose units all have 8 or more words and occur once in the document, and counts a hit only through such an annotator. Any-unit recall is the lenient rule, a sensitivity check: at least one evidence unit of at least one annotator. Coverage is, per question, the largest share of one annotator's units that was delivered, averaged. Share is delivered tokens over file tokens. None of this shows whether a model would answer correctly from the delivered text.

### QASPER

892 test questions over 276 documents. A question's file averages 6,994 tokens over the questions and 7,020 over the documents.

| Reader | Questions | Recall [95% CI] | Strict recall [95% CI] | Any-unit recall [95% CI] | Mean coverage | Mean share | Median share | Mean tokens | Read whole |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| whole | 892 | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] (n=861) | 100.0% [100.0, 100.0] | 100.0% | 100.0% | 100.0% | 6,994 | 100% |
| bm25-nodes@1 | 892 | 23.8% [20.9, 26.8] | 24.0% [20.9, 27.1] (n=861) | 29.0% [25.9, 32.5] | 25.8% | 10.4% | 7.8% | 649 | 0% |
| bm25-nodes@2 | 892 | 40.5% [36.9, 44.0] | 41.0% [37.4, 44.6] (n=861) | 47.8% [44.2, 51.5] | 43.4% | 20.9% | 18.0% | 1,317 | 0% |
| bm25-nodes@4 | 892 | 65.7% [62.1, 69.1] | 66.7% [63.0, 70.2] (n=861) | 73.7% [70.6, 76.7] | 69.6% | 41.1% | 37.5% | 2,643 | 0% |
| bm25-nodes@8 | 892 | 88.5% [86.2, 90.6] | 89.4% [87.2, 91.6] (n=861) | 93.0% [91.1, 94.7] | 90.7% | 72.8% | 72.1% | 4,789 | 0% |
| bm25-passages@4x1 | 892 | 34.0% [30.8, 37.4] | 34.8% [31.2, 38.5] (n=861) | 50.4% [47.0, 53.9] | 40.6% | 18.3% | 16.7% | 1,108 | 0% |
| bm25-passages@4x2 | 892 | 48.1% [44.5, 51.7] | 49.5% [45.6, 53.4] (n=861) | 63.6% [60.1, 67.0] | 55.0% | 26.0% | 23.5% | 1,589 | 0% |
| bm25-passages@4x3 | 892 | 53.8% [50.2, 57.4] | 55.3% [51.5, 59.2] (n=861) | 68.7% [65.4, 71.9] | 60.8% | 31.3% | 28.7% | 1,925 | 0% |
| share-rule@0.8 | 892 | 67.0% [63.4, 70.5] | 67.9% [64.2, 71.7] (n=861) | 75.0% [71.8, 78.0] | 70.9% | 44.2% | 37.6% | 2,779 | 10% |
| grep-1call | 892 | 60.1% [57.2, 63.2] | 61.6% [58.5, 64.7] (n=861) | 72.1% [69.1, 75.1] | 65.8% | 34.9% | 33.3% | 2,205 | 0% |
| grep-2call | 892 | 60.1% [57.2, 63.2] | 61.6% [58.5, 64.7] (n=861) | 72.1% [69.1, 75.1] | 65.8% | 57.9% | 55.8% | 3,640 | 0% |
| oracle-evidence | 892 | 100.0% [100.0, 100.0] | 99.3% [98.7, 99.8] (n=861) | 100.0% [100.0, 100.0] | 100.0% | 4.2% | 3.3% | 252 | 0% |

### ConditionalQA

271 test questions over 59 documents. A question's file averages 2,321 tokens over the questions and 2,101 over the documents.

| Reader | Questions | Recall [95% CI] | Strict recall [95% CI] | Any-unit recall [95% CI] | Mean coverage | Mean share | Median share | Mean tokens | Read whole |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| whole | 271 | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] (n=121) | 100.0% [100.0, 100.0] | 100.0% | 100.0% | 100.0% | 2,321 | 100% |
| bm25-nodes@1 | 271 | 38.0% [30.9, 45.3] | 54.5% [44.6, 64.0] (n=121) | 64.2% [57.7, 70.8] | 50.6% | 20.1% | 17.3% | 339 | 0% |
| bm25-nodes@2 | 271 | 57.9% [50.7, 65.4] | 73.6% [65.1, 81.5] (n=121) | 81.5% [76.4, 86.9] | 70.1% | 39.0% | 34.0% | 666 | 0% |
| bm25-nodes@4 | 271 | 79.3% [72.7, 86.5] | 90.1% [82.8, 95.8] (n=121) | 92.6% [87.7, 97.1] | 86.7% | 67.2% | 66.6% | 1,200 | 0% |
| bm25-nodes@8 | 271 | 90.8% [85.9, 95.6] | 95.0% [90.7, 99.0] (n=121) | 96.3% [93.2, 99.2] | 94.5% | 92.8% | 105.7% | 1,876 | 0% |
| bm25-passages@4x1 | 271 | 10.7% [6.7, 15.1] | 19.8% [11.8, 28.8] (n=121) | 60.1% [53.0, 67.3] | 27.3% | 36.2% | 32.9% | 632 | 0% |
| bm25-passages@4x2 | 271 | 19.6% [14.6, 24.6] | 38.0% [28.3, 48.0] (n=121) | 78.2% [72.5, 83.8] | 42.6% | 44.3% | 41.5% | 779 | 0% |
| bm25-passages@4x3 | 271 | 28.0% [22.6, 33.7] | 50.4% [40.2, 60.3] (n=121) | 86.3% [81.0, 91.7] | 54.3% | 50.8% | 48.6% | 892 | 0% |
| share-rule@0.8 | 271 | 83.8% [76.7, 91.0] | 94.2% [87.6, 99.1] (n=121) | 93.4% [88.3, 97.8] | 89.2% | 76.2% | 72.1% | 1,339 | 49% |
| grep-1call | 271 | 28.4% [23.1, 34.3] | 48.8% [39.8, 58.6] (n=121) | 80.1% [74.6, 86.5] | 51.9% | 21.7% | 19.2% | 389 | 0% |
| grep-2call | 271 | 28.4% [23.1, 34.3] | 48.8% [39.8, 58.6] (n=121) | 80.1% [74.6, 86.5] | 51.9% | 32.9% | 28.0% | 588 | 0% |
| oracle-evidence | 271 | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] (n=121) | 100.0% [100.0, 100.0] | 100.0% | 5.8% | 4.7% | 101 | 0% |

### ConditionalQA, queries with the scenario before the question

The same questions, with the scenario placed before the question in the query.

| Reader | Questions | Recall [95% CI] | Strict recall [95% CI] | Any-unit recall [95% CI] | Mean coverage | Mean share | Median share | Mean tokens | Read whole |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| whole | 271 | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] (n=121) | 100.0% [100.0, 100.0] | 100.0% | 100.0% | 100.0% | 2,321 | 100% |
| bm25-nodes@1 | 271 | 35.1% [28.0, 42.6] | 45.5% [35.9, 54.9] (n=121) | 60.9% [54.6, 67.4] | 48.5% | 21.4% | 19.2% | 368 | 0% |
| bm25-nodes@2 | 271 | 55.7% [48.0, 63.6] | 67.8% [58.3, 77.2] (n=121) | 80.1% [73.3, 86.3] | 69.5% | 41.8% | 36.6% | 728 | 0% |
| bm25-nodes@4 | 271 | 80.8% [74.2, 87.3] | 87.6% [79.9, 94.8] (n=121) | 92.3% [87.5, 96.6] | 88.1% | 71.1% | 70.4% | 1,296 | 0% |
| bm25-nodes@8 | 271 | 95.9% [92.5, 98.8] | 97.5% [94.0, 100.0] (n=121) | 97.8% [95.3, 99.6] | 97.3% | 95.9% | 107.3% | 1,955 | 0% |
| bm25-passages@4x1 | 271 | 10.7% [6.6, 15.0] | 21.5% [13.3, 30.7] (n=121) | 65.3% [58.6, 72.1] | 29.2% | 39.9% | 36.9% | 709 | 0% |
| bm25-passages@4x2 | 271 | 19.2% [14.1, 24.0] | 38.0% [28.3, 47.2] (n=121) | 77.1% [70.9, 83.0] | 43.8% | 48.9% | 45.8% | 875 | 0% |
| bm25-passages@4x3 | 271 | 26.2% [21.4, 30.9] | 52.1% [43.7, 59.7] (n=121) | 84.9% [79.3, 90.4] | 55.0% | 55.8% | 53.2% | 1,000 | 0% |
| share-rule@0.8 | 271 | 85.2% [78.3, 91.7] | 90.9% [84.0, 97.3] (n=121) | 93.7% [88.8, 97.9] | 90.8% | 78.4% | 75.6% | 1,411 | 49% |
| grep-1call | 271 | 16.6% [11.9, 21.5] | 28.1% [20.7, 36.1] (n=121) | 64.2% [58.9, 69.4] | 36.6% | 15.0% | 12.3% | 265 | 0% |
| grep-2call | 271 | 16.6% [11.9, 21.5] | 28.1% [20.7, 36.1] (n=121) | 64.2% [58.9, 69.4] | 36.6% | 22.2% | 17.7% | 389 | 0% |
| oracle-evidence | 271 | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] (n=121) | 100.0% [100.0, 100.0] | 100.0% | 5.8% | 4.7% | 101 | 0% |

### Text-only questions, test split

Recall on the questions none of whose annotators cited a table or figure, beside recall on all questions. ConditionalQA has no table or figure evidence, so there the subset is every question.

| Dataset | Reader | Questions | Recall [95% CI] | Any-unit recall [95% CI] | Recall, all questions |
| --- | --- | --- | --- | --- | --- |
| QASPER | whole | 763 | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] | 100.0% |
|  | bm25-nodes@1 | 763 | 24.1% [21.0, 27.4] | 29.1% [25.7, 32.5] | 23.8% |
|  | bm25-nodes@2 | 763 | 40.8% [37.1, 44.3] | 48.2% [44.4, 51.9] | 40.5% |
|  | bm25-nodes@4 | 763 | 65.8% [61.9, 69.5] | 74.3% [70.7, 77.5] | 65.7% |
|  | bm25-nodes@8 | 763 | 88.3% [86.0, 90.6] | 93.2% [91.2, 95.1] | 88.5% |
|  | bm25-passages@4x1 | 763 | 34.1% [30.7, 37.7] | 51.0% [47.2, 54.8] | 34.0% |
|  | bm25-passages@4x2 | 763 | 49.0% [45.5, 52.6] | 64.7% [60.9, 68.3] | 48.1% |
|  | bm25-passages@4x3 | 763 | 54.9% [51.2, 58.6] | 69.9% [66.2, 73.2] | 53.8% |
|  | share-rule@0.8 | 763 | 67.1% [63.1, 70.9] | 75.6% [71.9, 78.9] | 67.0% |
|  | grep-1call | 763 | 61.2% [57.9, 64.6] | 73.4% [70.2, 76.5] | 60.1% |
|  | grep-2call | 763 | 61.2% [57.9, 64.6] | 73.4% [70.2, 76.5] | 60.1% |
|  | oracle-evidence | 763 | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] | 100.0% |
| ConditionalQA | whole | 271 | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] | 100.0% |
|  | bm25-nodes@1 | 271 | 38.0% [31.1, 45.3] | 64.2% [57.7, 71.0] | 38.0% |
|  | bm25-nodes@2 | 271 | 57.9% [50.9, 65.1] | 81.5% [76.2, 87.2] | 57.9% |
|  | bm25-nodes@4 | 271 | 79.3% [72.3, 86.0] | 92.6% [87.7, 97.3] | 79.3% |
|  | bm25-nodes@8 | 271 | 90.8% [85.7, 95.5] | 96.3% [93.2, 99.2] | 90.8% |
|  | bm25-passages@4x1 | 271 | 10.7% [6.7, 15.2] | 60.1% [53.9, 66.9] | 10.7% |
|  | bm25-passages@4x2 | 271 | 19.6% [14.6, 24.8] | 78.2% [72.4, 84.1] | 19.6% |
|  | bm25-passages@4x3 | 271 | 28.0% [22.5, 34.1] | 86.3% [80.9, 91.9] | 28.0% |
|  | share-rule@0.8 | 271 | 83.8% [76.4, 90.8] | 93.4% [88.4, 97.9] | 83.8% |
|  | grep-1call | 271 | 28.4% [23.2, 34.0] | 80.1% [74.3, 86.3] | 28.4% |
|  | grep-2call | 271 | 28.4% [23.2, 34.0] | 80.1% [74.3, 86.3] | 28.4% |
|  | oracle-evidence | 271 | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] | 100.0% |

### Delivered and covered tokens, test split

Covered tokens are the tokens of the file's own text a delivery contains, counted by line: a delivered line counts when it equals a line of the file, at most as often as that line occurs there. Engine markup (node headers, omitted-passage markers, the partial-node hint) and the hit lines that grep-2call repeats in its windows are not covered text. Overhead is the mean share of a delivery that is not new file text, over the questions with a delivery. After a miss, the follow-up call reads the file tokens not covered.

| Dataset | Reader | Mean delivered | Mean covered | Mean overhead |
| --- | --- | --- | --- | --- |
| QASPER | whole | 6,994 | 6,994 | 0.0% |
|  | bm25-nodes@1 | 649 | 630 | 4.9% |
|  | bm25-nodes@2 | 1,317 | 1,279 | 4.0% |
|  | bm25-nodes@4 | 2,643 | 2,566 | 3.6% |
|  | bm25-nodes@8 | 4,789 | 4,634 | 3.7% |
|  | bm25-passages@4x1 | 1,108 | 900 | 20.1% |
|  | bm25-passages@4x2 | 1,589 | 1,398 | 12.8% |
|  | bm25-passages@4x3 | 1,925 | 1,755 | 9.4% |
|  | share-rule@0.8 | 2,779 | 2,694 | 3.7% |
|  | grep-1call | 2,205 | 2,200 | 0.3% |
|  | grep-2call | 3,640 | 2,200 | 39.4% |
| ConditionalQA | whole | 2,321 | 2,321 | 0.0% |
|  | bm25-nodes@1 | 339 | 314 | 9.6% |
|  | bm25-nodes@2 | 666 | 616 | 8.4% |
|  | bm25-nodes@4 | 1,200 | 1,100 | 8.8% |
|  | bm25-nodes@8 | 1,876 | 1,699 | 9.7% |
|  | bm25-passages@4x1 | 632 | 264 | 58.7% |
|  | bm25-passages@4x2 | 779 | 415 | 47.3% |
|  | bm25-passages@4x3 | 892 | 546 | 39.2% |
|  | share-rule@0.8 | 1,339 | 1,212 | 9.6% |
|  | grep-1call | 389 | 383 | 1.6% |
|  | grep-2call | 588 | 383 | 34.4% |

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

Exact McNemar tests on the questions where exactly one of the two readers hit, with Holm adjustment across every row. They treat questions as independent, which they are not within a document, so the p-values are optimistic. grep-1call is left out: it delivers the same windows as grep-2call, so its hits are identical and testing both would count one comparison twice in the Holm family.

| Dataset | Reader | Only reader hit | Only bm25-nodes@4 hit | p | p (Holm) |
| --- | --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@1 | 0 | 374 | 5.2e-113 | 8.3e-112 |
| QASPER | bm25-nodes@2 | 0 | 225 | 3.7e-68 | 5.2e-67 |
| QASPER | bm25-nodes@8 | 203 | 0 | 1.6e-61 | 2e-60 |
| QASPER | bm25-passages@4x1 | 0 | 283 | 1.3e-85 | 1.9e-84 |
| QASPER | bm25-passages@4x2 | 0 | 157 | 1.1e-47 | 1.1e-46 |
| QASPER | bm25-passages@4x3 | 0 | 106 | 2.5e-32 | 1.5e-31 |
| QASPER | share-rule@0.8 | 12 | 0 | 0.00049 | 0.0015 |
| QASPER | grep-2call | 104 | 154 | 0.0022 | 0.0022 |
| ConditionalQA | bm25-nodes@1 | 0 | 112 | 3.9e-34 | 2.7e-33 |
| ConditionalQA | bm25-nodes@2 | 0 | 58 | 6.9e-18 | 3.5e-17 |
| ConditionalQA | bm25-nodes@8 | 31 | 0 | 9.3e-10 | 3.7e-09 |
| ConditionalQA | bm25-passages@4x1 | 0 | 186 | 2e-56 | 2.4e-55 |
| ConditionalQA | bm25-passages@4x2 | 0 | 162 | 3.4e-49 | 3.8e-48 |
| ConditionalQA | bm25-passages@4x3 | 0 | 139 | 2.9e-42 | 2.6e-41 |
| ConditionalQA | share-rule@0.8 | 12 | 0 | 0.00049 | 0.0015 |
| ConditionalQA | grep-2call | 3 | 141 | 4.5e-38 | 3.6e-37 |

## Reading policies

Each policy chooses, per question, between reading the whole file and reading with an inner reader, and pays the actual cost of its choice: the whole read, or the inner read with the question's actual outcome, where a miss costs one more call that reads the file text the inner reader did not cover.

1. always whole: read the whole file.
2. always inner: read with the inner reader.
3. whole up to 1,200: whole when the file has at most 1,200 tokens, inner above.
4. whole up to 4,000: whole when the file has at most 4,000 tokens, inner above.
5. share rule 0.8: whole when the inner reader delivers at least 0.8 of the file's tokens, inner below: the engine's `read` default applied to this reader's delivery.
6. tuned threshold: whole up to a file size theta, inner above, where theta gives the lowest mean cost on the calibration split for the same reader, profile and regime (candidates 0 and every calibration file size; ties go to the smallest).
7. break-even: inner when its expected cost, at the reader's calibration miss rate and with the tokens it delivers on the question, is below the cost of reading whole.
8. break-even, binned q: the same, with the miss rate of the calibration questions in the question's quintile of delivered share (delivered over file tokens).
9. break-even, blind: the same from the file size alone, with the miss rate, the mean tokens per call and the mean covered tokens of the calibration questions in the file's size decile.
10. hindsight oracle: the cheaper of whole and inner, knowing the outcome.

A bin or group with fewer than 30 calibration questions uses the reader's overall values. Policies 1 to 5 ignore prices. Policies 5, 7 and 8 use the tokens the inner reader delivers on the question, which an agent knows only after reading; 3, 4, 6 and 9 use only the file size. Policies 5, 6, 8 and 9 were added after the results of the first run had been seen, so their results are exploratory.

## Calibration

This table shows each inner reader's miss rate on the calibration split. The split also sets the bins and groups of the binned and blind break-even rules and the tuned thresholds, and it chooses the passage reader: the one with the lowest mean predicted cost per question (always inner) on the calibration split at sonnet-5.5, C = 50,000, T = 10, a = 150; those costs are listed.

| Dataset | Inner reader | Reader | Calibration questions | Calibration miss rate | Passage choice |
| --- | --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@4 | bm25-nodes@4 | 2,101 | 39.1% |  |
| QASPER | best passages | bm25-passages@4x3 | 2,101 | 51.8% | chosen from bm25-passages@4x1 13,360, bm25-passages@4x2 11,797, bm25-passages@4x3 11,182 |
| QASPER | grep-2call | grep-2call | 2,101 | 46.6% |  |
| ConditionalQA | bm25-nodes@4 | bm25-nodes@4 | 2,246 | 22.4% |  |
| ConditionalQA | best passages | bm25-passages@4x3 | 2,246 | 72.9% | chosen from bm25-passages@4x1 7,369, bm25-passages@4x2 6,892, bm25-passages@4x3 6,387 |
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

C = 50,000 cached tokens before the read, T = 10 later calls, a = 150 tokens per tool call, mode remainder. Cost is in fresh-input-token units, net of every term the policies share; USD is per 1,000 questions at list prices. Read whole is the share of questions the policy read whole; missed is the share where it relied on a partial read that missed and paid for a follow-up call. Above oracle is the mean cost above the hindsight oracle's. The tuned threshold's theta is in parentheses. These are model predictions, not metered bills, and they assume a miss costs exactly one follow-up call that reads the file text the inner reader did not cover. haiku-5.5 prices a call whose prompt is over 100,000 tokens at five times its base prices; a session wholly on one side of that threshold is priced by the closed form, one that straddles it by the per-call ledger. Over the 648 blocks of this scenario (dataset, inner reader, profile and regime), 0 question costings took the ledger path.

### QASPER, haiku-5.5

QASPER at haiku-5.5, priced at $0.10 per million fresh input tokens.

| Inner reader | Policy | Cost | USD per 1,000 | Read whole | Missed | Above oracle |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 15,736 | 1.57 | 100% | 0% | 6,086 |
|  | always inner | 11,893 | 1.19 | 0% | 34% | 2,243 |
|  | whole up to 1,200 | 11,893 | 1.19 | 0% | 34% | 2,243 |
|  | whole up to 4,000 | 11,992 | 1.20 | 13% | 31% | 2,341 |
|  | share rule 0.8 | 11,912 | 1.19 | 4% | 34% | 2,261 |
|  | tuned threshold (3,056) | 11,909 | 1.19 | 3% | 34% | 2,258 |
|  | break-even | 11,998 | 1.20 | 17% | 31% | 2,348 |
|  | break-even, binned q | 11,961 | 1.20 | 8% | 34% | 2,310 |
|  | break-even, blind | 11,899 | 1.19 | 3% | 34% | 2,248 |
|  | hindsight oracle | 9,650 | 0.97 | 34% | 0% | 0 |
| best passages (bm25-passages@4x3) | always whole | 15,736 | 1.57 | 100% | 0% | 5,722 |
|  | always inner | 13,104 | 1.31 | 0% | 46% | 3,091 |
|  | whole up to 1,200 | 13,104 | 1.31 | 0% | 46% | 3,091 |
|  | whole up to 4,000 | 13,074 | 1.31 | 13% | 41% | 3,061 |
|  | share rule 0.8 | 13,107 | 1.31 | 0% | 46% | 3,093 |
|  | tuned threshold (4,346) | 13,067 | 1.31 | 17% | 39% | 3,054 |
|  | break-even | 13,183 | 1.32 | 29% | 35% | 3,169 |
|  | break-even, binned q | 13,111 | 1.31 | 14% | 41% | 3,097 |
|  | break-even, blind | 13,076 | 1.31 | 4% | 45% | 3,063 |
|  | hindsight oracle | 10,014 | 1.00 | 46% | 0% | 0 |
| grep-2call | always whole | 15,736 | 1.57 | 100% | 0% | 1,480 |
|  | always inner | 21,627 | 2.16 | 0% | 40% | 7,371 |
|  | whole up to 1,200 | 21,627 | 2.16 | 0% | 40% | 7,371 |
|  | whole up to 4,000 | 20,547 | 2.05 | 13% | 35% | 6,291 |
|  | share rule 0.8 | 19,996 | 2.00 | 17% | 34% | 5,739 |
|  | tuned threshold (49,125) | 15,736 | 1.57 | 100% | 0% | 1,480 |
|  | break-even | 15,618 | 1.56 | 96% | 2% | 1,361 |
|  | break-even, binned q | 15,730 | 1.57 | 98% | 2% | 1,474 |
|  | break-even, blind | 15,665 | 1.57 | 99% | 1% | 1,409 |
|  | hindsight oracle | 14,256 | 1.43 | 72% | 0% | 0 |

### QASPER, sonnet-5.5

QASPER at sonnet-5.5, priced at $2.00 per million fresh input tokens.

| Inner reader | Policy | Cost | USD per 1,000 | Read whole | Missed | Above oracle |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 12,239 | 24.48 | 100% | 0% | 4,733 |
|  | always inner | 8,805 | 17.61 | 0% | 34% | 1,299 |
|  | whole up to 1,200 | 8,805 | 17.61 | 0% | 34% | 1,299 |
|  | whole up to 4,000 | 8,922 | 17.84 | 13% | 31% | 1,416 |
|  | share rule 0.8 | 8,821 | 17.64 | 4% | 34% | 1,315 |
|  | tuned threshold (1,796) | 8,801 | 17.60 | 0% | 34% | 1,295 |
|  | break-even | 8,858 | 17.72 | 10% | 33% | 1,352 |
|  | break-even, binned q | 8,805 | 17.61 | 4% | 34% | 1,299 |
|  | break-even, blind | 8,809 | 17.62 | 2% | 34% | 1,303 |
|  | hindsight oracle | 7,506 | 15.01 | 34% | 0% | 0 |
| best passages (bm25-passages@4x3) | always whole | 12,239 | 24.48 | 100% | 0% | 4,451 |
|  | always inner | 9,601 | 19.20 | 0% | 46% | 1,812 |
|  | whole up to 1,200 | 9,601 | 19.20 | 0% | 46% | 1,812 |
|  | whole up to 4,000 | 9,640 | 19.28 | 13% | 41% | 1,851 |
|  | share rule 0.8 | 9,602 | 19.20 | 0% | 46% | 1,814 |
|  | tuned threshold (3,056) | 9,613 | 19.23 | 3% | 45% | 1,825 |
|  | break-even | 9,646 | 19.29 | 15% | 40% | 1,858 |
|  | break-even, binned q | 9,609 | 19.22 | 4% | 45% | 1,820 |
|  | break-even, blind | 9,602 | 19.20 | 2% | 46% | 1,814 |
|  | hindsight oracle | 7,788 | 15.58 | 46% | 0% | 0 |
| grep-2call | always whole | 12,239 | 24.48 | 100% | 0% | 1,556 |
|  | always inner | 15,037 | 30.07 | 0% | 40% | 4,355 |
|  | whole up to 1,200 | 15,037 | 30.07 | 0% | 40% | 4,355 |
|  | whole up to 4,000 | 14,416 | 28.83 | 13% | 35% | 3,733 |
|  | share rule 0.8 | 14,066 | 28.13 | 17% | 34% | 3,383 |
|  | tuned threshold (15,817) | 12,140 | 24.28 | 98% | 1% | 1,458 |
|  | break-even | 12,056 | 24.11 | 91% | 5% | 1,373 |
|  | break-even, binned q | 12,126 | 24.25 | 97% | 2% | 1,443 |
|  | break-even, blind | 12,140 | 24.28 | 98% | 1% | 1,458 |
|  | hindsight oracle | 10,683 | 21.37 | 64% | 0% | 0 |

### QASPER, opus-5.5

QASPER at opus-5.5, priced at $4.00 per million fresh input tokens. Its price ratios equal those of sonnet-5.5, so only the USD column differs.

| Inner reader | Policy | Cost | USD per 1,000 | Read whole | Missed | Above oracle |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 12,239 | 48.96 | 100% | 0% | 4,733 |
|  | always inner | 8,805 | 35.22 | 0% | 34% | 1,299 |
|  | whole up to 1,200 | 8,805 | 35.22 | 0% | 34% | 1,299 |
|  | whole up to 4,000 | 8,922 | 35.69 | 13% | 31% | 1,416 |
|  | share rule 0.8 | 8,821 | 35.28 | 4% | 34% | 1,315 |
|  | tuned threshold (1,796) | 8,801 | 35.20 | 0% | 34% | 1,295 |
|  | break-even | 8,858 | 35.43 | 10% | 33% | 1,352 |
|  | break-even, binned q | 8,805 | 35.22 | 4% | 34% | 1,299 |
|  | break-even, blind | 8,809 | 35.23 | 2% | 34% | 1,303 |
|  | hindsight oracle | 7,506 | 30.02 | 34% | 0% | 0 |
| best passages (bm25-passages@4x3) | always whole | 12,239 | 48.96 | 100% | 0% | 4,451 |
|  | always inner | 9,601 | 38.40 | 0% | 46% | 1,812 |
|  | whole up to 1,200 | 9,601 | 38.40 | 0% | 46% | 1,812 |
|  | whole up to 4,000 | 9,640 | 38.56 | 13% | 41% | 1,851 |
|  | share rule 0.8 | 9,602 | 38.41 | 0% | 46% | 1,814 |
|  | tuned threshold (3,056) | 9,613 | 38.45 | 3% | 45% | 1,825 |
|  | break-even | 9,646 | 38.58 | 15% | 40% | 1,858 |
|  | break-even, binned q | 9,609 | 38.43 | 4% | 45% | 1,820 |
|  | break-even, blind | 9,602 | 38.41 | 2% | 46% | 1,814 |
|  | hindsight oracle | 7,788 | 31.15 | 46% | 0% | 0 |
| grep-2call | always whole | 12,239 | 48.96 | 100% | 0% | 1,556 |
|  | always inner | 15,037 | 60.15 | 0% | 40% | 4,355 |
|  | whole up to 1,200 | 15,037 | 60.15 | 0% | 40% | 4,355 |
|  | whole up to 4,000 | 14,416 | 57.66 | 13% | 35% | 3,733 |
|  | share rule 0.8 | 14,066 | 56.26 | 17% | 34% | 3,383 |
|  | tuned threshold (15,817) | 12,140 | 48.56 | 98% | 1% | 1,458 |
|  | break-even | 12,056 | 48.22 | 91% | 5% | 1,373 |
|  | break-even, binned q | 12,126 | 48.50 | 97% | 2% | 1,443 |
|  | break-even, blind | 12,140 | 48.56 | 98% | 1% | 1,458 |
|  | hindsight oracle | 10,683 | 42.73 | 64% | 0% | 0 |

### QASPER, fable-5.2

QASPER at fable-5.2, priced at $8.00 per million fresh input tokens.

| Inner reader | Policy | Cost | USD per 1,000 | Read whole | Missed | Above oracle |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 10,491 | 83.92 | 100% | 0% | 4,057 |
|  | always inner | 7,261 | 58.09 | 0% | 34% | 827 |
|  | whole up to 1,200 | 7,261 | 58.09 | 0% | 34% | 827 |
|  | whole up to 4,000 | 7,387 | 59.10 | 13% | 31% | 953 |
|  | share rule 0.8 | 7,276 | 58.20 | 4% | 34% | 842 |
|  | tuned threshold (1,784) | 7,258 | 58.07 | 0% | 34% | 825 |
|  | break-even | 7,288 | 58.30 | 6% | 34% | 854 |
|  | break-even, binned q | 7,270 | 58.16 | 3% | 34% | 837 |
|  | break-even, blind | 7,261 | 58.09 | 1% | 34% | 827 |
|  | hindsight oracle | 6,434 | 51.47 | 34% | 0% | 0 |
| best passages (bm25-passages@4x3) | always whole | 10,491 | 83.92 | 100% | 0% | 3,815 |
|  | always inner | 7,849 | 62.79 | 0% | 46% | 1,173 |
|  | whole up to 1,200 | 7,849 | 62.79 | 0% | 46% | 1,173 |
|  | whole up to 4,000 | 7,922 | 63.38 | 13% | 41% | 1,247 |
|  | share rule 0.8 | 7,850 | 62.80 | 0% | 46% | 1,175 |
|  | tuned threshold (1,784) | 7,846 | 62.77 | 0% | 46% | 1,170 |
|  | break-even | 7,906 | 63.25 | 7% | 44% | 1,230 |
|  | break-even, binned q | 7,849 | 62.79 | 2% | 46% | 1,173 |
|  | break-even, blind | 7,847 | 62.77 | 1% | 46% | 1,171 |
|  | hindsight oracle | 6,676 | 53.41 | 46% | 0% | 0 |
| grep-2call | always whole | 10,491 | 83.92 | 100% | 0% | 1,650 |
|  | always inner | 11,743 | 93.94 | 0% | 40% | 2,902 |
|  | whole up to 1,200 | 11,743 | 93.94 | 0% | 40% | 2,902 |
|  | whole up to 4,000 | 11,351 | 90.80 | 13% | 35% | 2,510 |
|  | share rule 0.8 | 11,101 | 88.81 | 17% | 34% | 2,260 |
|  | tuned threshold (11,251) | 10,281 | 82.25 | 95% | 2% | 1,440 |
|  | break-even | 10,231 | 81.85 | 84% | 9% | 1,390 |
|  | break-even, binned q | 10,187 | 81.49 | 93% | 4% | 1,346 |
|  | break-even, blind | 10,311 | 82.48 | 97% | 2% | 1,470 |
|  | hindsight oracle | 8,841 | 70.73 | 59% | 0% | 0 |

### ConditionalQA, haiku-5.5

ConditionalQA at haiku-5.5, priced at $0.10 per million fresh input tokens.

| Inner reader | Policy | Cost | USD per 1,000 | Read whole | Missed | Above oracle |
| --- | --- | --- | --- | --- | --- | --- |
| bm25-nodes@4 | always whole | 5,221 | 0.52 | 100% | 0% | 1,637 |
|  | always inner | 4,965 | 0.50 | 0% | 21% | 1,381 |
|  | whole up to 1,200 | 4,898 | 0.49 | 25% | 20% | 1,314 |
|  | whole up to 4,000 | 4,792 | 0.48 | 80% | 8% | 1,207 |
|  | share rule 0.8 | 4,851 | 0.49 | 35% | 19% | 1,267 |
|  | tuned threshold (3,510) | 4,755 | 0.48 | 76% | 9% | 1,171 |
|  | break-even | 4,795 | 0.48 | 58% | 15% | 1,211 |
|  | break-even, binned q | 4,726 | 0.47 | 73% | 9% | 1,141 |
|  | break-even, blind | 4,719 | 0.47 | 75% | 9% | 1,135 |
|  | hindsight oracle | 3,584 | 0.36 | 46% | 0% | 0 |
| best passages (bm25-passages@4x3) | always whole | 5,221 | 0.52 | 100% | 0% | 958 |
|  | always inner | 9,277 | 0.93 | 0% | 72% | 5,014 |
|  | whole up to 1,200 | 7,956 | 0.80 | 25% | 52% | 3,693 |
|  | whole up to 4,000 | 5,611 | 0.56 | 80% | 14% | 1,347 |
|  | share rule 0.8 | 8,553 | 0.86 | 16% | 61% | 4,290 |
|  | tuned threshold (12,994) | 5,221 | 0.52 | 100% | 0% | 958 |
|  | break-even | 5,221 | 0.52 | 100% | 0% | 958 |
|  | break-even, binned q | 5,221 | 0.52 | 100% | 0% | 958 |
|  | break-even, blind | 5,221 | 0.52 | 100% | 0% | 958 |
|  | hindsight oracle | 4,263 | 0.43 | 72% | 0% | 0 |
| grep-2call | always whole | 5,221 | 0.52 | 100% | 0% | 202 |
|  | always inner | 14,963 | 1.50 | 0% | 72% | 9,943 |
|  | whole up to 1,200 | 12,408 | 1.24 | 25% | 55% | 7,389 |
|  | whole up to 4,000 | 6,784 | 0.68 | 80% | 14% | 1,764 |
|  | share rule 0.8 | 14,871 | 1.49 | 1% | 71% | 9,851 |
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
|  | always inner | 3,602 | 7.20 | 0% | 21% | 814 |
|  | whole up to 1,200 | 3,559 | 7.12 | 25% | 20% | 771 |
|  | whole up to 4,000 | 3,629 | 7.26 | 80% | 8% | 841 |
|  | share rule 0.8 | 3,531 | 7.06 | 35% | 19% | 743 |
|  | tuned threshold (1,898) | 3,546 | 7.09 | 49% | 17% | 759 |
|  | break-even | 3,490 | 6.98 | 51% | 15% | 702 |
|  | break-even, binned q | 3,508 | 7.02 | 56% | 14% | 720 |
|  | break-even, blind | 3,588 | 7.18 | 50% | 15% | 800 |
|  | hindsight oracle | 2,788 | 5.58 | 46% | 0% | 0 |
| best passages (bm25-passages@4x3) | always whole | 4,061 | 8.12 | 100% | 0% | 745 |
|  | always inner | 6,314 | 12.63 | 0% | 72% | 2,998 |
|  | whole up to 1,200 | 5,532 | 11.06 | 25% | 52% | 2,216 |
|  | whole up to 4,000 | 4,192 | 8.38 | 80% | 14% | 877 |
|  | share rule 0.8 | 5,885 | 11.77 | 16% | 61% | 2,570 |
|  | tuned threshold (12,994) | 4,061 | 8.12 | 100% | 0% | 745 |
|  | break-even | 4,061 | 8.12 | 100% | 0% | 745 |
|  | break-even, binned q | 4,061 | 8.12 | 100% | 0% | 745 |
|  | break-even, blind | 4,061 | 8.12 | 100% | 0% | 745 |
|  | hindsight oracle | 3,316 | 6.63 | 72% | 0% | 0 |
| grep-2call | always whole | 4,061 | 8.12 | 100% | 0% | 253 |
|  | always inner | 9,520 | 19.04 | 0% | 72% | 5,712 |
|  | whole up to 1,200 | 8,054 | 16.11 | 25% | 55% | 4,246 |
|  | whole up to 4,000 | 4,855 | 9.71 | 80% | 14% | 1,047 |
|  | share rule 0.8 | 9,466 | 18.93 | 1% | 71% | 5,659 |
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
|  | always inner | 3,602 | 14.41 | 0% | 21% | 814 |
|  | whole up to 1,200 | 3,559 | 14.23 | 25% | 20% | 771 |
|  | whole up to 4,000 | 3,629 | 14.52 | 80% | 8% | 841 |
|  | share rule 0.8 | 3,531 | 14.13 | 35% | 19% | 743 |
|  | tuned threshold (1,898) | 3,546 | 14.19 | 49% | 17% | 759 |
|  | break-even | 3,490 | 13.96 | 51% | 15% | 702 |
|  | break-even, binned q | 3,508 | 14.03 | 56% | 14% | 720 |
|  | break-even, blind | 3,588 | 14.35 | 50% | 15% | 800 |
|  | hindsight oracle | 2,788 | 11.15 | 46% | 0% | 0 |
| best passages (bm25-passages@4x3) | always whole | 4,061 | 16.24 | 100% | 0% | 745 |
|  | always inner | 6,314 | 25.26 | 0% | 72% | 2,998 |
|  | whole up to 1,200 | 5,532 | 22.13 | 25% | 52% | 2,216 |
|  | whole up to 4,000 | 4,192 | 16.77 | 80% | 14% | 877 |
|  | share rule 0.8 | 5,885 | 23.54 | 16% | 61% | 2,570 |
|  | tuned threshold (12,994) | 4,061 | 16.24 | 100% | 0% | 745 |
|  | break-even | 4,061 | 16.24 | 100% | 0% | 745 |
|  | break-even, binned q | 4,061 | 16.24 | 100% | 0% | 745 |
|  | break-even, blind | 4,061 | 16.24 | 100% | 0% | 745 |
|  | hindsight oracle | 3,316 | 13.26 | 72% | 0% | 0 |
| grep-2call | always whole | 4,061 | 16.24 | 100% | 0% | 253 |
|  | always inner | 9,520 | 38.08 | 0% | 72% | 5,712 |
|  | whole up to 1,200 | 8,054 | 32.21 | 25% | 55% | 4,246 |
|  | whole up to 4,000 | 4,855 | 19.42 | 80% | 14% | 1,047 |
|  | share rule 0.8 | 9,466 | 37.87 | 1% | 71% | 5,659 |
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
|  | always inner | 2,920 | 23.36 | 0% | 21% | 530 |
|  | whole up to 1,200 | 2,889 | 23.11 | 25% | 20% | 499 |
|  | whole up to 4,000 | 3,048 | 24.38 | 80% | 8% | 658 |
|  | share rule 0.8 | 2,871 | 22.97 | 35% | 19% | 482 |
|  | tuned threshold (1,465) | 2,872 | 22.98 | 34% | 19% | 483 |
|  | break-even | 2,885 | 23.08 | 41% | 18% | 496 |
|  | break-even, binned q | 2,898 | 23.19 | 40% | 19% | 509 |
|  | break-even, blind | 2,878 | 23.03 | 31% | 19% | 489 |
|  | hindsight oracle | 2,390 | 19.12 | 46% | 0% | 0 |
| best passages (bm25-passages@4x3) | always whole | 3,481 | 27.85 | 100% | 0% | 639 |
|  | always inner | 4,833 | 38.66 | 0% | 72% | 1,991 |
|  | whole up to 1,200 | 4,319 | 34.55 | 25% | 52% | 1,477 |
|  | whole up to 4,000 | 3,483 | 27.87 | 80% | 14% | 641 |
|  | share rule 0.8 | 4,551 | 36.41 | 16% | 61% | 1,709 |
|  | tuned threshold (10,523) | 3,481 | 27.85 | 100% | 0% | 639 |
|  | break-even | 3,500 | 28.00 | 99% | 1% | 658 |
|  | break-even, binned q | 3,481 | 27.85 | 100% | 0% | 639 |
|  | break-even, blind | 3,481 | 27.85 | 100% | 0% | 639 |
|  | hindsight oracle | 2,842 | 22.74 | 72% | 0% | 0 |
| grep-2call | always whole | 3,481 | 27.85 | 100% | 0% | 292 |
|  | always inner | 6,798 | 54.39 | 0% | 72% | 3,610 |
|  | whole up to 1,200 | 5,876 | 47.01 | 25% | 55% | 2,688 |
|  | whole up to 4,000 | 3,891 | 31.13 | 80% | 14% | 702 |
|  | share rule 0.8 | 6,764 | 54.11 | 1% | 71% | 3,576 |
|  | tuned threshold (12,994) | 3,481 | 27.85 | 100% | 0% | 292 |
|  | break-even | 3,481 | 27.85 | 100% | 0% | 292 |
|  | break-even, binned q | 3,481 | 27.85 | 100% | 0% | 292 |
|  | break-even, blind | 3,481 | 27.85 | 100% | 0% | 292 |
|  | hindsight oracle | 3,188 | 25.51 | 89% | 0% | 0 |

## Break-even against each other policy

The difference is break-even minus the other policy, per question, with a 95% interval that resamples documents. A negative difference means the break-even rule is cheaper. This table is the middle regime at sonnet-5.5; opus-5.5 has the same price ratios and the same numbers.

| Dataset | Inner reader | Policy | Difference | 95% CI |
| --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@4 | always whole | -3,381.3 | [-3,937.5, -2,860.6] |
|  |  | always inner | 52.7 | [14.6, 91.1] |
|  |  | whole up to 1,200 | 52.7 | [14.6, 91.1] |
|  |  | whole up to 4,000 | -64.2 | [-134.2, 6.2] |
|  |  | share rule 0.8 | 36.9 | [0.0, 72.7] |
|  |  | tuned threshold | 56.9 | [21.7, 94.6] |
|  |  | break-even, binned q | 53.0 | [21.4, 85.9] |
|  |  | break-even, blind | 49.1 | [14.4, 85.1] |
| QASPER | best passages | always whole | -2,592.9 | [-3,166.6, -2,031.4] |
|  |  | always inner | 45.7 | [-36.0, 129.9] |
|  |  | whole up to 1,200 | 45.7 | [-36.0, 129.9] |
|  |  | whole up to 4,000 | 6.5 | [-54.3, 71.8] |
|  |  | share rule 0.8 | 43.8 | [-37.9, 127.9] |
|  |  | tuned threshold | 32.8 | [-43.2, 109.0] |
|  |  | break-even, binned q | 37.6 | [-38.0, 115.4] |
|  |  | break-even, blind | 44.2 | [-31.2, 120.1] |
| QASPER | grep-2call | always whole | -183.4 | [-445.4, 44.2] |
|  |  | always inner | -2,981.8 | [-3,347.2, -2,601.5] |
|  |  | whole up to 1,200 | -2,981.8 | [-3,347.2, -2,601.5] |
|  |  | whole up to 4,000 | -2,360.3 | [-2,738.4, -1,975.2] |
|  |  | share rule 0.8 | -2,010.2 | [-2,350.5, -1,657.7] |
|  |  | tuned threshold | -84.7 | [-256.3, 74.7] |
|  |  | break-even, binned q | -69.9 | [-243.1, 95.0] |
|  |  | break-even, blind | -84.7 | [-256.3, 74.7] |
| ConditionalQA | bm25-nodes@4 | always whole | -571.0 | [-1,015.5, -135.7] |
|  |  | always inner | -111.7 | [-207.8, -30.5] |
|  |  | whole up to 1,200 | -68.7 | [-163.2, 3.4] |
|  |  | whole up to 4,000 | -139.2 | [-345.9, 76.9] |
|  |  | share rule 0.8 | -41.4 | [-128.3, 29.7] |
|  |  | tuned threshold | -56.5 | [-128.1, 2.8] |
|  |  | break-even, binned q | -17.9 | [-132.7, 124.3] |
|  |  | break-even, blind | -97.6 | [-224.4, 6.1] |
| ConditionalQA | best passages | always whole | 0.0 | [0.0, 0.0] |
|  |  | always inner | -2,253.1 | [-2,715.5, -1,812.1] |
|  |  | whole up to 1,200 | -1,470.6 | [-1,930.5, -1,031.2] |
|  |  | whole up to 4,000 | -131.6 | [-390.0, 89.4] |
|  |  | share rule 0.8 | -1,824.5 | [-2,274.6, -1,384.9] |
|  |  | tuned threshold | 0.0 | [0.0, 0.0] |
|  |  | break-even, binned q | 0.0 | [0.0, 0.0] |
|  |  | break-even, blind | 0.0 | [0.0, 0.0] |
| ConditionalQA | grep-2call | always whole | 0.0 | [0.0, 0.0] |
|  |  | always inner | -5,458.9 | [-5,894.5, -5,039.8] |
|  |  | whole up to 1,200 | -3,992.6 | [-4,702.9, -3,291.5] |
|  |  | whole up to 4,000 | -794.1 | [-1,350.8, -252.1] |
|  |  | share rule 0.8 | -5,405.5 | [-5,845.1, -4,985.9] |
|  |  | tuned threshold | 0.0 | [0.0, 0.0] |
|  |  | break-even, binned q | 0.0 | [0.0, 0.0] |
|  |  | break-even, blind | 0.0 | [0.0, 0.0] |

This table counts, over all 27 regimes and the 4 cached profiles (108 cases per row), where the interval lies. It is descriptive: the intervals are not adjusted for the many comparisons, and the cases are not independent (opus-5.5 repeats sonnet-5.5, and neighbouring regimes share questions). Rerunning with another bootstrap seed moved about 1 to 1.5% of the classifications from one column to the next, so small counts are not evidence.

| Dataset | Inner reader | Policy | Break-even cheaper | Interval covers 0 | Break-even dearer |
| --- | --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@4 | always whole | 105 | 3 | 0 |
|  |  | always inner | 8 | 16 | 84 |
|  |  | whole up to 1,200 | 8 | 16 | 84 |
|  |  | whole up to 4,000 | 58 | 41 | 9 |
|  |  | share rule 0.8 | 23 | 49 | 36 |
|  |  | tuned threshold | 0 | 18 | 90 |
|  |  | break-even, binned q | 0 | 48 | 60 |
|  |  | break-even, blind | 0 | 17 | 91 |
| QASPER | best passages | always whole | 93 | 15 | 0 |
|  |  | always inner | 15 | 83 | 10 |
|  |  | whole up to 1,200 | 15 | 83 | 10 |
|  |  | whole up to 4,000 | 48 | 60 | 0 |
|  |  | share rule 0.8 | 15 | 86 | 7 |
|  |  | tuned threshold | 5 | 79 | 24 |
|  |  | break-even, binned q | 0 | 94 | 14 |
|  |  | break-even, blind | 2 | 87 | 19 |
| QASPER | grep-2call | always whole | 45 | 63 | 0 |
|  |  | always inner | 108 | 0 | 0 |
|  |  | whole up to 1,200 | 108 | 0 | 0 |
|  |  | whole up to 4,000 | 106 | 2 | 0 |
|  |  | share rule 0.8 | 87 | 21 | 0 |
|  |  | tuned threshold | 7 | 101 | 0 |
|  |  | break-even, binned q | 0 | 108 | 0 |
|  |  | break-even, blind | 12 | 87 | 9 |
| ConditionalQA | bm25-nodes@4 | always whole | 61 | 47 | 0 |
|  |  | always inner | 80 | 28 | 0 |
|  |  | whole up to 1,200 | 36 | 72 | 0 |
|  |  | whole up to 4,000 | 38 | 67 | 3 |
|  |  | share rule 0.8 | 15 | 93 | 0 |
|  |  | tuned threshold | 17 | 91 | 0 |
|  |  | break-even, binned q | 0 | 99 | 9 |
|  |  | break-even, blind | 22 | 86 | 0 |
| ConditionalQA | best passages | always whole | 7 | 101 | 0 |
|  |  | always inner | 108 | 0 | 0 |
|  |  | whole up to 1,200 | 108 | 0 | 0 |
|  |  | whole up to 4,000 | 41 | 67 | 0 |
|  |  | share rule 0.8 | 108 | 0 | 0 |
|  |  | tuned threshold | 3 | 100 | 5 |
|  |  | break-even, binned q | 0 | 108 | 0 |
|  |  | break-even, blind | 0 | 100 | 8 |
| ConditionalQA | grep-2call | always whole | 5 | 103 | 0 |
|  |  | always inner | 108 | 0 | 0 |
|  |  | whole up to 1,200 | 108 | 0 | 0 |
|  |  | whole up to 4,000 | 83 | 25 | 0 |
|  |  | share rule 0.8 | 108 | 0 | 0 |
|  |  | tuned threshold | 0 | 106 | 2 |
|  |  | break-even, binned q | 0 | 103 | 5 |
|  |  | break-even, blind | 0 | 104 | 4 |

## Regret across regimes

Regret is a policy's mean cost over that of the hindsight oracle, minus 1. Excess is its mean cost over that of the cheapest price-blind policy (1 to 5) in the same regime, minus 1, so a negative excess beats every price-blind policy. Both are taken per regime, then averaged and maximised over the regimes. Best counts the regimes in which the policy is the cheapest one other than the oracle, every tied policy counting. These tables are sonnet-5.5 over the nine regimes with a = 150.

### QASPER, bm25-nodes@4

| Policy | Mean regret | Max regret | Mean excess | Max excess | Regimes where best |
| --- | --- | --- | --- | --- | --- |
| always whole | 63.1% | 63.1% | 37.8% | 56.4% | 0 |
| always inner | 20.3% | 53.4% | 0.2% | 1.1% | 2 |
| whole up to 1,200 | 20.3% | 53.4% | 0.2% | 1.1% | 2 |
| whole up to 4,000 | 21.6% | 51.7% | 1.4% | 2.6% | 0 |
| share rule 0.8 | 20.5% | 53.5% | 0.3% | 1.2% | 0 |
| tuned threshold | 19.9% | 49.6% | -0.1% | 0.6% | 5 |
| break-even | 20.3% | 49.2% | 0.3% | 1.2% | 1 |
| break-even, binned q | 19.7% | 49.3% | -0.2% | 0.4% | 1 |
| break-even, blind | 19.9% | 51.3% | -0.1% | 0.1% | 1 |
| hindsight oracle | 0.0% | 0.0% | -15.5% | -4.1% | n/a |

### QASPER, best passages

| Policy | Mean regret | Max regret | Mean excess | Max excess | Regimes where best |
| --- | --- | --- | --- | --- | --- |
| always whole | 57.1% | 57.1% | 27.5% | 47.7% | 0 |
| always inner | 27.1% | 70.1% | 1.1% | 8.2% | 1 |
| whole up to 1,200 | 27.1% | 70.1% | 1.1% | 8.2% | 1 |
| whole up to 4,000 | 27.2% | 65.6% | 1.4% | 5.4% | 1 |
| share rule 0.8 | 27.1% | 70.1% | 1.1% | 8.2% | 0 |
| tuned threshold | 25.0% | 55.6% | -0.2% | 0.1% | 6 |
| break-even | 25.5% | 57.6% | 0.1% | 0.9% | 0 |
| break-even, binned q | 25.5% | 56.0% | 0.1% | 1.3% | 0 |
| break-even, blind | 25.3% | 56.1% | -0.1% | 0.2% | 2 |
| hindsight oracle | 0.0% | 0.0% | -18.9% | -6.0% | n/a |

### QASPER, grep-2call

| Policy | Mean regret | Max regret | Mean excess | Max excess | Regimes where best |
| --- | --- | --- | --- | --- | --- |
| always whole | 16.2% | 29.8% | 2.8% | 13.6% | 2 |
| always inner | 48.0% | 117.1% | 32.9% | 112.4% | 0 |
| whole up to 1,200 | 48.0% | 117.1% | 32.9% | 112.4% | 0 |
| whole up to 4,000 | 41.4% | 100.5% | 26.8% | 96.2% | 0 |
| share rule 0.8 | 37.9% | 93.8% | 23.6% | 89.6% | 0 |
| tuned threshold | 12.0% | 17.4% | -0.8% | 0.3% | 2 |
| break-even | 11.9% | 17.2% | -0.9% | 1.3% | 4 |
| break-even, binned q | 11.9% | 17.4% | -0.9% | 0.3% | 4 |
| break-even, blind | 12.5% | 19.3% | -0.4% | 0.8% | 1 |
| hindsight oracle | 0.0% | 0.0% | -11.2% | -2.1% | n/a |

### ConditionalQA, bm25-nodes@4

| Policy | Mean regret | Max regret | Mean excess | Max excess | Regimes where best |
| --- | --- | --- | --- | --- | --- |
| always whole | 45.7% | 45.7% | 17.7% | 35.8% | 1 |
| always inner | 34.0% | 87.6% | 6.3% | 28.8% | 0 |
| whole up to 1,200 | 32.3% | 84.0% | 5.0% | 26.3% | 0 |
| whole up to 4,000 | 32.0% | 52.1% | 5.9% | 14.0% | 1 |
| share rule 0.8 | 31.2% | 80.9% | 4.1% | 24.2% | 3 |
| tuned threshold | 25.3% | 45.7% | 0.1% | 0.4% | 2 |
| break-even | 27.2% | 56.8% | 1.3% | 7.6% | 1 |
| break-even, binned q | 25.1% | 47.6% | -0.1% | 2.4% | 4 |
| break-even, blind | 25.9% | 47.9% | 0.6% | 2.7% | 1 |
| hindsight oracle | 0.0% | 0.0% | -19.2% | -6.8% | n/a |

### ConditionalQA, best passages

| Policy | Mean regret | Max regret | Mean excess | Max excess | Regimes where best |
| --- | --- | --- | --- | --- | --- |
| always whole | 22.5% | 22.5% | 1.9% | 6.6% | 5 |
| always inner | 104.6% | 261.3% | 69.2% | 195.0% | 0 |
| whole up to 1,200 | 77.1% | 191.3% | 46.7% | 137.8% | 0 |
| whole up to 4,000 | 29.1% | 58.9% | 7.3% | 29.7% | 3 |
| share rule 0.8 | 89.6% | 223.0% | 56.9% | 163.7% | 0 |
| tuned threshold | 21.0% | 22.5% | 0.7% | 3.2% | 6 |
| break-even | 20.4% | 22.5% | 0.2% | 1.0% | 6 |
| break-even, binned q | 20.8% | 22.5% | 0.5% | 2.2% | 5 |
| break-even, blind | 21.5% | 22.5% | 1.0% | 3.2% | 5 |
| hindsight oracle | 0.0% | 0.0% | -16.8% | -12.9% | n/a |

### ConditionalQA, grep-2call

| Policy | Mean regret | Max regret | Mean excess | Max excess | Regimes where best |
| --- | --- | --- | --- | --- | --- |
| always whole | 8.4% | 19.1% | 0.4% | 4.0% | 7 |
| always inner | 175.9% | 465.4% | 162.5% | 465.4% | 0 |
| whole up to 1,200 | 131.4% | 347.8% | 119.6% | 347.8% | 0 |
| whole up to 4,000 | 33.9% | 85.3% | 25.5% | 85.3% | 0 |
| share rule 0.8 | 174.2% | 461.2% | 160.9% | 461.2% | 0 |
| tuned threshold | 8.1% | 16.4% | 0.2% | 1.6% | 7 |
| break-even | 7.8% | 14.6% | -0.1% | 0.2% | 6 |
| break-even, binned q | 7.9% | 15.2% | 0.0% | 0.1% | 8 |
| break-even, blind | 8.1% | 16.4% | 0.2% | 1.6% | 7 |
| hindsight oracle | 0.0% | 0.0% | -7.1% | 0.0% | n/a |

### Max excess at every cached profile

This table gives each policy's max excess over the nine regimes with a = 150.

| Dataset | Inner reader | Profile | always whole | always inner | whole up to 1,200 | whole up to 4,000 | share rule 0.8 | tuned threshold | break-even | break-even, binned q | break-even, blind |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@4 | haiku-5.5 | 57.1% | 20.7% | 20.7% | 17.2% | 20.6% | 0.1% | 1.7% | 0.6% | 0.1% |
| QASPER | bm25-nodes@4 | sonnet-5.5 | 56.4% | 1.1% | 1.1% | 2.6% | 1.2% | 0.6% | 1.2% | 0.4% | 0.1% |
| QASPER | bm25-nodes@4 | opus-5.5 | 56.4% | 1.1% | 1.1% | 2.6% | 1.2% | 0.6% | 1.2% | 0.4% | 0.1% |
| QASPER | bm25-nodes@4 | fable-5.2 | 55.5% | 0.0% | 0.0% | 2.6% | 0.2% | 0.2% | 1.6% | 0.3% | 0.1% |
| QASPER | best passages | haiku-5.5 | 48.5% | 43.9% | 43.9% | 37.2% | 43.9% | 0.0% | 1.0% | 0.7% | 0.3% |
| QASPER | best passages | sonnet-5.5 | 47.7% | 8.2% | 8.2% | 5.4% | 8.2% | 0.1% | 0.9% | 1.3% | 0.2% |
| QASPER | best passages | opus-5.5 | 47.7% | 8.2% | 8.2% | 5.4% | 8.2% | 0.1% | 0.9% | 1.3% | 0.2% |
| QASPER | best passages | fable-5.2 | 46.6% | 1.0% | 1.0% | 2.1% | 1.0% | 2.6% | 0.7% | 0.2% | 0.7% |
| QASPER | grep-2call | haiku-5.5 | 14.9% | 219.6% | 219.6% | 190.1% | 179.0% | 1.4% | 1.5% | 0.4% | 1.5% |
| QASPER | grep-2call | sonnet-5.5 | 13.6% | 112.4% | 112.4% | 96.2% | 89.6% | 0.3% | 1.3% | 0.3% | 0.8% |
| QASPER | grep-2call | opus-5.5 | 13.6% | 112.4% | 112.4% | 96.2% | 89.6% | 0.3% | 1.3% | 0.3% | 0.8% |
| QASPER | grep-2call | fable-5.2 | 12.0% | 55.6% | 55.6% | 46.5% | 42.3% | 0.9% | 0.4% | 0.1% | 0.5% |
| ConditionalQA | bm25-nodes@4 | haiku-5.5 | 36.8% | 76.6% | 72.4% | 22.3% | 68.6% | 0.3% | 19.4% | 7.1% | 0.8% |
| ConditionalQA | bm25-nodes@4 | sonnet-5.5 | 35.8% | 28.8% | 26.3% | 14.0% | 24.2% | 0.4% | 7.6% | 2.4% | 2.7% |
| ConditionalQA | bm25-nodes@4 | opus-5.5 | 35.8% | 28.8% | 26.3% | 14.0% | 24.2% | 0.4% | 7.6% | 2.4% | 2.7% |
| ConditionalQA | bm25-nodes@4 | fable-5.2 | 34.6% | 9.0% | 7.4% | 13.4% | 6.1% | 0.8% | 2.0% | 2.2% | 0.8% |
| ConditionalQA | best passages | haiku-5.5 | 7.1% | 361.2% | 258.9% | 61.3% | 305.2% | 2.4% | 1.3% | 2.9% | 2.8% |
| ConditionalQA | best passages | sonnet-5.5 | 6.6% | 195.0% | 137.8% | 29.7% | 163.7% | 3.2% | 1.0% | 2.2% | 3.2% |
| ConditionalQA | best passages | opus-5.5 | 6.6% | 195.0% | 137.8% | 29.7% | 163.7% | 3.2% | 1.0% | 2.2% | 3.2% |
| ConditionalQA | best passages | fable-5.2 | 6.1% | 107.0% | 73.7% | 13.0% | 88.8% | 3.9% | 0.7% | 2.6% | 3.2% |
| ConditionalQA | grep-2call | haiku-5.5 | 5.1% | 858.8% | 644.4% | 163.5% | 851.2% | 0.0% | 0.6% | 0.1% | 0.0% |
| ConditionalQA | grep-2call | sonnet-5.5 | 4.0% | 465.4% | 347.8% | 85.3% | 461.2% | 1.6% | 0.2% | 0.1% | 1.6% |
| ConditionalQA | grep-2call | opus-5.5 | 4.0% | 465.4% | 347.8% | 85.3% | 461.2% | 1.6% | 0.2% | 0.1% | 1.6% |
| ConditionalQA | grep-2call | fable-5.2 | 2.8% | 257.1% | 190.8% | 43.9% | 254.8% | 1.2% | 0.2% | 0.1% | 2.3% |

## Sensitivity: lenient hits

A hit needs only one evidence unit of one annotator (any-unit recall), and a miss reads the file text not covered, as in the main scenario. This is a sensitivity check of one assumption, not a second main result. Calibration miss rates, bins, groups, tuned thresholds, the break-even decisions and the test outcomes all follow this scenario; the passage reader is the one the main scenario chose. Only the regimes with a = 150 were run. 0 question costings took the ledger path because their session straddles the haiku-5.5 price tier threshold.

### Calibration miss rate, lenient hits

| Dataset | Inner reader | Reader | Calibration questions | Miss rate |
| --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@4 | bm25-nodes@4 | 2,101 | 30.3% |
| QASPER | best passages | bm25-passages@4x3 | 2,101 | 36.7% |
| QASPER | grep-2call | grep-2call | 2,101 | 32.5% |
| ConditionalQA | bm25-nodes@4 | bm25-nodes@4 | 2,246 | 7.5% |
| ConditionalQA | best passages | bm25-passages@4x3 | 2,246 | 16.6% |
| ConditionalQA | grep-2call | grep-2call | 2,246 | 17.7% |

### Max excess at every cached profile, lenient hits

Each policy's max excess over the nine regimes with a = 150.

| Dataset | Inner reader | Profile | always whole | always inner | whole up to 1,200 | whole up to 4,000 | share rule 0.8 | tuned threshold | break-even | break-even, binned q | break-even, blind |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@4 | haiku-5.5 | 72.7% | 1.7% | 1.7% | 3.5% | 1.7% | 0.0% | 1.1% | 0.5% | 0.0% |
| QASPER | bm25-nodes@4 | sonnet-5.5 | 72.1% | 0.0% | 0.0% | 3.4% | 0.3% | 0.0% | 1.3% | 0.4% | 0.0% |
| QASPER | bm25-nodes@4 | opus-5.5 | 72.1% | 0.0% | 0.0% | 3.4% | 0.3% | 0.0% | 1.3% | 0.4% | 0.0% |
| QASPER | bm25-nodes@4 | fable-5.2 | 71.2% | 0.0% | 0.0% | 3.4% | 0.3% | 0.0% | 0.7% | 0.1% | 0.0% |
| QASPER | best passages | haiku-5.5 | 82.4% | 6.7% | 6.7% | 4.5% | 6.7% | 2.2% | 1.7% | 0.4% | 2.0% |
| QASPER | best passages | sonnet-5.5 | 81.5% | 0.1% | 0.1% | 4.2% | 0.1% | 0.1% | 1.3% | 0.4% | 0.2% |
| QASPER | best passages | opus-5.5 | 81.5% | 0.1% | 0.1% | 4.2% | 0.1% | 0.1% | 1.3% | 0.4% | 0.2% |
| QASPER | best passages | fable-5.2 | 80.3% | 0.0% | 0.0% | 4.1% | 0.0% | 0.0% | 1.6% | 0.0% | 0.0% |
| QASPER | grep-2call | haiku-5.5 | 26.9% | 190.5% | 190.5% | 163.6% | 154.9% | 1.3% | 1.4% | 1.0% | 1.5% |
| QASPER | grep-2call | sonnet-5.5 | 25.4% | 92.7% | 92.7% | 78.0% | 72.9% | 1.3% | 1.0% | 0.8% | 1.5% |
| QASPER | grep-2call | opus-5.5 | 25.4% | 92.7% | 92.7% | 78.0% | 72.9% | 1.3% | 1.0% | 0.8% | 1.5% |
| QASPER | grep-2call | fable-5.2 | 23.6% | 40.9% | 40.9% | 32.7% | 29.5% | 1.3% | 0.3% | 0.1% | 1.6% |
| ConditionalQA | bm25-nodes@4 | haiku-5.5 | 60.6% | 2.3% | 0.0% | 28.4% | 0.2% | 7.7% | 4.7% | 6.1% | 6.6% |
| ConditionalQA | bm25-nodes@4 | sonnet-5.5 | 60.1% | 1.8% | 0.0% | 28.2% | 0.2% | 4.3% | 1.8% | 0.1% | 1.7% |
| ConditionalQA | bm25-nodes@4 | opus-5.5 | 60.1% | 1.8% | 0.0% | 28.2% | 0.2% | 4.3% | 1.8% | 0.1% | 1.7% |
| ConditionalQA | bm25-nodes@4 | fable-5.2 | 59.5% | 1.3% | 0.0% | 28.0% | 0.2% | 0.8% | 0.1% | 0.4% | 0.5% |
| ConditionalQA | best passages | haiku-5.5 | 78.5% | 23.9% | 12.1% | 41.0% | 16.8% | 8.6% | 9.6% | 7.4% | 7.3% |
| ConditionalQA | best passages | sonnet-5.5 | 77.3% | 6.7% | 1.8% | 40.4% | 2.5% | 10.2% | 2.5% | 10.1% | 9.2% |
| ConditionalQA | best passages | opus-5.5 | 77.3% | 6.7% | 1.8% | 40.4% | 2.5% | 10.2% | 2.5% | 10.1% | 9.2% |
| ConditionalQA | best passages | fable-5.2 | 75.8% | 3.6% | 1.6% | 39.6% | 1.1% | 1.9% | 5.1% | 2.1% | 1.8% |
| ConditionalQA | grep-2call | haiku-5.5 | 57.8% | 554.1% | 413.3% | 110.1% | 546.5% | 2.6% | 7.5% | 0.7% | 2.6% |
| ConditionalQA | grep-2call | sonnet-5.5 | 51.2% | 279.9% | 204.5% | 49.8% | 275.7% | 2.8% | 8.3% | 3.7% | 6.2% |
| ConditionalQA | grep-2call | opus-5.5 | 51.2% | 279.9% | 204.5% | 49.8% | 275.7% | 2.8% | 8.3% | 3.7% | 6.2% |
| ConditionalQA | grep-2call | fable-5.2 | 44.2% | 134.7% | 93.9% | 18.1% | 132.4% | 3.3% | 4.3% | 2.0% | 0.0% |

### Predicted cost at sonnet-5.5, lenient hits

C = 50,000, T = 10, a = 150; columns as in the main cost tables.

| Dataset | Inner reader | Policy | Cost | USD per 1,000 | Read whole | Missed | Above oracle |
| --- | --- | --- | --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@4 | always whole | 12,239 | 24.48 | 100% | 0% | 5,371 |
|  |  | always inner | 7,866 | 15.73 | 0% | 26% | 998 |
|  |  | whole up to 1,200 | 7,866 | 15.73 | 0% | 26% | 998 |
|  |  | whole up to 4,000 | 8,045 | 16.09 | 13% | 24% | 1,177 |
|  |  | share rule 0.8 | 7,882 | 15.76 | 4% | 26% | 1,013 |
|  |  | tuned threshold (1,796) | 7,862 | 15.72 | 0% | 26% | 993 |
|  |  | break-even | 7,884 | 15.77 | 6% | 26% | 1,016 |
|  |  | break-even, binned q | 7,873 | 15.75 | 3% | 26% | 1,005 |
|  |  | break-even, blind | 7,861 | 15.72 | 1% | 26% | 993 |
|  |  | hindsight oracle | 6,868 | 13.74 | 26% | 0% | 0 |
| QASPER | best passages | always whole | 12,239 | 24.48 | 100% | 0% | 5,830 |
|  |  | always inner | 7,633 | 15.27 | 0% | 31% | 1,224 |
|  |  | whole up to 1,200 | 7,633 | 15.27 | 0% | 31% | 1,224 |
|  |  | whole up to 4,000 | 7,838 | 15.68 | 13% | 29% | 1,429 |
|  |  | share rule 0.8 | 7,635 | 15.27 | 0% | 31% | 1,226 |
|  |  | tuned threshold (1,796) | 7,629 | 15.26 | 0% | 31% | 1,220 |
|  |  | break-even | 7,641 | 15.28 | 3% | 31% | 1,232 |
|  |  | break-even, binned q | 7,635 | 15.27 | 1% | 31% | 1,226 |
|  |  | break-even, blind | 7,628 | 15.26 | 0% | 31% | 1,219 |
|  |  | hindsight oracle | 6,409 | 12.82 | 31% | 0% | 0 |
| QASPER | grep-2call | always whole | 12,239 | 24.48 | 100% | 0% | 1,938 |
|  |  | always inner | 13,577 | 27.15 | 0% | 28% | 3,276 |
|  |  | whole up to 1,200 | 13,577 | 27.15 | 0% | 28% | 3,276 |
|  |  | whole up to 4,000 | 13,038 | 26.08 | 13% | 25% | 2,736 |
|  |  | share rule 0.8 | 12,778 | 25.56 | 17% | 25% | 2,476 |
|  |  | tuned threshold (8,664) | 11,749 | 23.50 | 79% | 6% | 1,447 |
|  |  | break-even | 11,820 | 23.64 | 77% | 10% | 1,519 |
|  |  | break-even, binned q | 11,728 | 23.46 | 87% | 5% | 1,427 |
|  |  | break-even, blind | 11,830 | 23.66 | 87% | 4% | 1,529 |
|  |  | hindsight oracle | 10,301 | 20.60 | 55% | 0% | 0 |
| ConditionalQA | bm25-nodes@4 | always whole | 4,061 | 8.12 | 100% | 0% | 1,608 |
|  |  | always inner | 2,763 | 5.53 | 0% | 7% | 310 |
|  |  | whole up to 1,200 | 2,734 | 5.47 | 25% | 7% | 281 |
|  |  | whole up to 4,000 | 3,397 | 6.79 | 80% | 5% | 945 |
|  |  | share rule 0.8 | 2,738 | 5.48 | 35% | 7% | 285 |
|  |  | tuned threshold (1,126) | 2,736 | 5.47 | 24% | 7% | 283 |
|  |  | break-even | 2,726 | 5.45 | 32% | 7% | 273 |
|  |  | break-even, binned q | 2,730 | 5.46 | 26% | 7% | 277 |
|  |  | break-even, blind | 2,745 | 5.49 | 14% | 7% | 292 |
|  |  | hindsight oracle | 2,453 | 4.91 | 32% | 0% | 0 |
| ConditionalQA | best passages | always whole | 4,061 | 8.12 | 100% | 0% | 1,952 |
|  |  | always inner | 2,674 | 5.35 | 0% | 14% | 566 |
|  |  | whole up to 1,200 | 2,643 | 5.29 | 25% | 11% | 534 |
|  |  | whole up to 4,000 | 3,381 | 6.76 | 80% | 6% | 1,273 |
|  |  | share rule 0.8 | 2,644 | 5.29 | 16% | 12% | 535 |
|  |  | tuned threshold (1,119) | 2,654 | 5.31 | 24% | 11% | 545 |
|  |  | break-even | 2,678 | 5.36 | 31% | 11% | 569 |
|  |  | break-even, binned q | 2,641 | 5.28 | 15% | 12% | 532 |
|  |  | break-even, blind | 2,653 | 5.31 | 18% | 12% | 544 |
|  |  | hindsight oracle | 2,109 | 4.22 | 15% | 0% | 0 |
| ConditionalQA | grep-2call | always whole | 4,061 | 8.12 | 100% | 0% | 560 |
|  |  | always inner | 6,054 | 12.11 | 0% | 20% | 2,553 |
|  |  | whole up to 1,200 | 5,225 | 10.45 | 25% | 17% | 1,724 |
|  |  | whole up to 4,000 | 4,022 | 8.04 | 80% | 6% | 521 |
|  |  | share rule 0.8 | 6,000 | 12.00 | 1% | 20% | 2,499 |
|  |  | tuned threshold (4,253) | 4,022 | 8.04 | 80% | 6% | 521 |
|  |  | break-even | 4,008 | 8.02 | 77% | 7% | 506 |
|  |  | break-even, binned q | 4,146 | 8.29 | 82% | 7% | 645 |
|  |  | break-even, blind | 4,022 | 8.04 | 80% | 6% | 521 |
|  |  | hindsight oracle | 3,501 | 7.00 | 76% | 0% | 0 |

## Sensitivity: whole-file follow-up

A hit needs every unit of one annotator, as in the main scenario, but a miss reads the whole file again instead of the text not covered. This is a sensitivity check of one assumption, not a second main result. Calibration miss rates, bins, groups, tuned thresholds, the break-even decisions and the test outcomes all follow this scenario; the passage reader is the one the main scenario chose. Only the regimes with a = 150 were run. 4 question costings took the ledger path because their session straddles the haiku-5.5 price tier threshold.

### Calibration miss rate, whole-file follow-up

| Dataset | Inner reader | Reader | Calibration questions | Miss rate |
| --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@4 | bm25-nodes@4 | 2,101 | 39.1% |
| QASPER | best passages | bm25-passages@4x3 | 2,101 | 51.8% |
| QASPER | grep-2call | grep-2call | 2,101 | 46.6% |
| ConditionalQA | bm25-nodes@4 | bm25-nodes@4 | 2,246 | 22.4% |
| ConditionalQA | best passages | bm25-passages@4x3 | 2,246 | 72.9% |
| ConditionalQA | grep-2call | grep-2call | 2,246 | 67.1% |

### Max excess at every cached profile, whole-file follow-up

Each policy's max excess over the nine regimes with a = 150.

| Dataset | Inner reader | Profile | always whole | always inner | whole up to 1,200 | whole up to 4,000 | share rule 0.8 | tuned threshold | break-even | break-even, binned q | break-even, blind |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@4 | haiku-5.5 | 32.3% | 32.6% | 32.6% | 28.4% | 32.5% | 1.0% | 2.0% | 0.4% | 1.3% |
| QASPER | bm25-nodes@4 | sonnet-5.5 | 31.8% | 6.0% | 6.0% | 4.3% | 6.1% | 0.3% | 2.1% | 0.5% | 0.4% |
| QASPER | bm25-nodes@4 | opus-5.5 | 31.8% | 6.0% | 6.0% | 4.3% | 6.1% | 0.3% | 2.1% | 0.5% | 0.4% |
| QASPER | bm25-nodes@4 | fable-5.2 | 31.1% | 0.6% | 0.6% | 1.2% | 0.6% | 0.6% | 1.9% | 0.6% | 1.0% |
| QASPER | best passages | haiku-5.5 | 26.8% | 55.4% | 55.4% | 47.8% | 55.4% | 0.5% | 1.3% | 1.0% | 0.5% |
| QASPER | best passages | sonnet-5.5 | 26.1% | 19.8% | 19.8% | 16.0% | 19.8% | 2.6% | 1.0% | 1.0% | 1.6% |
| QASPER | best passages | opus-5.5 | 26.1% | 19.8% | 19.8% | 16.0% | 19.8% | 2.6% | 1.0% | 1.0% | 1.6% |
| QASPER | best passages | fable-5.2 | 25.4% | 1.8% | 1.8% | 0.6% | 1.8% | 3.0% | 1.0% | 0.4% | 1.1% |
| QASPER | grep-2call | haiku-5.5 | 3.2% | 231.4% | 231.4% | 201.0% | 188.9% | 0.7% | 1.1% | 0.4% | 1.2% |
| QASPER | grep-2call | sonnet-5.5 | 2.2% | 124.2% | 124.2% | 107.1% | 99.5% | 0.1% | 1.2% | 0.5% | 0.5% |
| QASPER | grep-2call | opus-5.5 | 2.2% | 124.2% | 124.2% | 107.1% | 99.5% | 0.1% | 1.2% | 0.5% | 0.5% |
| QASPER | grep-2call | fable-5.2 | 0.9% | 67.5% | 67.5% | 57.4% | 52.1% | 0.0% | 0.9% | 0.2% | 0.3% |
| ConditionalQA | bm25-nodes@4 | haiku-5.5 | 22.5% | 85.8% | 81.3% | 26.2% | 77.1% | 1.2% | 13.9% | 6.8% | 1.6% |
| ConditionalQA | bm25-nodes@4 | sonnet-5.5 | 21.7% | 38.0% | 35.2% | 8.2% | 32.7% | 0.9% | 10.8% | 6.8% | 1.5% |
| ConditionalQA | bm25-nodes@4 | opus-5.5 | 21.7% | 38.0% | 35.2% | 8.2% | 32.7% | 0.9% | 10.8% | 6.8% | 1.5% |
| ConditionalQA | bm25-nodes@4 | fable-5.2 | 20.7% | 14.1% | 12.2% | 6.3% | 10.6% | 0.9% | 4.3% | 6.8% | 2.5% |
| ConditionalQA | best passages | haiku-5.5 | 3.2% | 378.2% | 271.7% | 64.8% | 319.6% | 3.2% | 1.3% | 1.9% | 3.2% |
| ConditionalQA | best passages | sonnet-5.5 | 2.8% | 212.0% | 150.7% | 33.3% | 178.1% | 2.8% | 0.4% | 1.2% | 2.8% |
| ConditionalQA | best passages | opus-5.5 | 2.8% | 212.0% | 150.7% | 33.3% | 178.1% | 2.8% | 0.4% | 1.2% | 2.8% |
| ConditionalQA | best passages | fable-5.2 | 2.3% | 124.0% | 86.6% | 16.6% | 103.2% | 2.3% | 0.9% | 0.8% | 2.3% |
| ConditionalQA | grep-2call | haiku-5.5 | 2.1% | 870.7% | 653.9% | 166.2% | 863.0% | 1.1% | 0.3% | 0.1% | 1.9% |
| ConditionalQA | grep-2call | sonnet-5.5 | 1.2% | 477.3% | 357.4% | 88.0% | 473.1% | 1.2% | 0.3% | 0.1% | 1.2% |
| ConditionalQA | grep-2call | opus-5.5 | 1.2% | 477.3% | 357.4% | 88.0% | 473.1% | 1.2% | 0.3% | 0.1% | 1.2% |
| ConditionalQA | grep-2call | fable-5.2 | 0.0% | 269.1% | 200.4% | 46.6% | 266.6% | 0.0% | 0.3% | 0.1% | 0.0% |

### Predicted cost at sonnet-5.5, whole-file follow-up

C = 50,000, T = 10, a = 150; columns as in the main cost tables.

| Dataset | Inner reader | Policy | Cost | USD per 1,000 | Read whole | Missed | Above oracle |
| --- | --- | --- | --- | --- | --- | --- | --- |
| QASPER | bm25-nodes@4 | always whole | 12,239 | 24.48 | 100% | 0% | 4,733 |
|  |  | always inner | 10,268 | 20.54 | 0% | 34% | 2,763 |
|  |  | whole up to 1,200 | 10,268 | 20.54 | 0% | 34% | 2,763 |
|  |  | whole up to 4,000 | 10,296 | 20.59 | 13% | 31% | 2,790 |
|  |  | share rule 0.8 | 10,279 | 20.56 | 4% | 34% | 2,773 |
|  |  | tuned threshold (4,310) | 10,295 | 20.59 | 16% | 30% | 2,789 |
|  |  | break-even | 10,463 | 20.93 | 32% | 27% | 2,957 |
|  |  | break-even, binned q | 10,278 | 20.56 | 21% | 30% | 2,772 |
|  |  | break-even, blind | 10,245 | 20.49 | 8% | 32% | 2,739 |
|  |  | hindsight oracle | 7,506 | 15.01 | 34% | 0% | 0 |
| QASPER | best passages | always whole | 12,239 | 24.48 | 100% | 0% | 4,451 |
|  |  | always inner | 11,014 | 22.03 | 0% | 46% | 3,226 |
|  |  | whole up to 1,200 | 11,014 | 22.03 | 0% | 46% | 3,226 |
|  |  | whole up to 4,000 | 10,939 | 21.88 | 13% | 41% | 3,151 |
|  |  | share rule 0.8 | 11,016 | 22.03 | 0% | 46% | 3,227 |
|  |  | tuned threshold (7,484) | 11,229 | 22.46 | 60% | 20% | 3,441 |
|  |  | break-even | 10,983 | 21.97 | 45% | 28% | 3,194 |
|  |  | break-even, binned q | 10,884 | 21.77 | 35% | 31% | 3,096 |
|  |  | break-even, blind | 11,114 | 22.23 | 39% | 29% | 3,325 |
|  |  | hindsight oracle | 7,788 | 15.58 | 46% | 0% | 0 |
| QASPER | grep-2call | always whole | 12,239 | 24.48 | 100% | 0% | 1,556 |
|  |  | always inner | 16,484 | 32.97 | 0% | 40% | 5,801 |
|  |  | whole up to 1,200 | 16,484 | 32.97 | 0% | 40% | 5,801 |
|  |  | whole up to 4,000 | 15,755 | 31.51 | 13% | 35% | 5,073 |
|  |  | share rule 0.8 | 15,271 | 30.54 | 17% | 34% | 4,588 |
|  |  | tuned threshold (49,125) | 12,239 | 24.48 | 100% | 0% | 1,556 |
|  |  | break-even | 12,213 | 24.43 | 94% | 4% | 1,530 |
|  |  | break-even, binned q | 12,264 | 24.53 | 98% | 2% | 1,581 |
|  |  | break-even, blind | 12,211 | 24.42 | 99% | 1% | 1,528 |
|  |  | hindsight oracle | 10,683 | 21.37 | 64% | 0% | 0 |
| ConditionalQA | bm25-nodes@4 | always whole | 4,061 | 8.12 | 100% | 0% | 1,273 |
|  |  | always inner | 3,975 | 7.95 | 0% | 21% | 1,187 |
|  |  | whole up to 1,200 | 3,922 | 7.84 | 25% | 20% | 1,134 |
|  |  | whole up to 4,000 | 3,785 | 7.57 | 80% | 8% | 997 |
|  |  | share rule 0.8 | 3,878 | 7.76 | 35% | 19% | 1,091 |
|  |  | tuned threshold (3,510) | 3,762 | 7.52 | 76% | 9% | 975 |
|  |  | break-even | 3,809 | 7.62 | 60% | 14% | 1,021 |
|  |  | break-even, binned q | 3,867 | 7.73 | 79% | 9% | 1,079 |
|  |  | break-even, blind | 3,785 | 7.57 | 80% | 8% | 997 |
|  |  | hindsight oracle | 2,788 | 5.58 | 46% | 0% | 0 |
| ConditionalQA | best passages | always whole | 4,061 | 8.12 | 100% | 0% | 745 |
|  |  | always inner | 7,004 | 14.01 | 0% | 72% | 3,688 |
|  |  | whole up to 1,200 | 6,053 | 12.11 | 25% | 52% | 2,737 |
|  |  | whole up to 4,000 | 4,336 | 8.67 | 80% | 14% | 1,020 |
|  |  | share rule 0.8 | 6,470 | 12.94 | 16% | 61% | 3,154 |
|  |  | tuned threshold (12,994) | 4,061 | 8.12 | 100% | 0% | 745 |
|  |  | break-even | 4,061 | 8.12 | 100% | 0% | 745 |
|  |  | break-even, binned q | 4,061 | 8.12 | 100% | 0% | 745 |
|  |  | break-even, blind | 4,061 | 8.12 | 100% | 0% | 745 |
|  |  | hindsight oracle | 3,316 | 6.63 | 72% | 0% | 0 |
| ConditionalQA | grep-2call | always whole | 4,061 | 8.12 | 100% | 0% | 253 |
|  |  | always inner | 10,005 | 20.01 | 0% | 72% | 6,197 |
|  |  | whole up to 1,200 | 8,443 | 16.89 | 25% | 55% | 4,635 |
|  |  | whole up to 4,000 | 4,965 | 9.93 | 80% | 14% | 1,158 |
|  |  | share rule 0.8 | 9,948 | 19.90 | 1% | 71% | 6,141 |
|  |  | tuned threshold (12,994) | 4,061 | 8.12 | 100% | 0% | 253 |
|  |  | break-even | 4,061 | 8.12 | 100% | 0% | 253 |
|  |  | break-even, binned q | 4,061 | 8.12 | 100% | 0% | 253 |
|  |  | break-even, blind | 4,061 | 8.12 | 100% | 0% | 253 |
|  |  | hindsight oracle | 3,808 | 7.62 | 92% | 0% | 0 |

## Cost model checks

The ledger and the closed forms were compared in exact arithmetic on 5,400 cases (every profile, C as below and 95,000, T and a as below, three file sizes, two partial sizes, both modes, hit and miss, and a three-call read). The closed forms assume one set of prices for the whole session, so a case is checked when all its calls are at or below the haiku-5.5 tier threshold of 100,000 prompt tokens (4,946 cases, every case of the other profiles among them), or all are above it (270, where the closed form is multiplied by the factor 5); 184 cases straddle the threshold and are not checked. Of the 5,216 checked, 0 differed.

### Break-even file size

F* is the file size in tokens above which a partial read of P = 800 tokens is expected to cost less than reading the whole file, for a miss rate q, at a = 150. R is the price of one extra call; the simplified R leaves out holding the tool call itself, and the last column says how far that changes F* in mode repeat at q = 0.3. In mode remainder with q = 1 a partial read never wins. At haiku-5.5 and C = 150,000 every call is over the price tier threshold, so R is five times its base value there; F*, which depends only on price ratios, is the same as it would be without the tier.

| Profile | C | T | R | Simplified R error | F* repeat q=0.3 | F* repeat q=1 | F* remainder q=0.3 | F* remainder q=1 | F* error with simplified R |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| haiku-5.5 | 5,000 | 1 | 1,552 | -13.0% | 1,385 | 2,750 | 1,293 | never | -3.2% |
| haiku-5.5 | 5,000 | 10 | 1,688 | -20.0% | 1,265 | 2,350 | 1,121 | never | -3.6% |
| haiku-5.5 | 5,000 | 50 | 2,288 | -41.0% | 1,150 | 1,966 | 957 | never | -3.9% |
| haiku-5.5 | 50,000 | 1 | 6,052 | -3.3% | 2,385 | 6,083 | 2,721 | never | -1.9% |
| haiku-5.5 | 50,000 | 10 | 6,188 | -5.5% | 1,865 | 4,350 | 1,979 | never | -2.4% |
| haiku-5.5 | 50,000 | 50 | 6,788 | -13.8% | 1,366 | 2,686 | 1,265 | never | -3.3% |
| haiku-5.5 | 150,000 | 1 | 80,262 | -1.3% | 4,607 | 13,491 | 5,896 | never | -1.0% |
| haiku-5.5 | 150,000 | 10 | 80,938 | -2.1% | 3,198 | 8,794 | 3,883 | never | -1.4% |
| haiku-5.5 | 150,000 | 50 | 83,938 | -5.6% | 1,846 | 4,286 | 1,951 | never | -2.4% |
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

K lookups hit one file in a session, s calls apart, with T_end calls after the last. A file read whole at the first lookup answers every later lookup from context. Partial throughout reads P tokens at every lookup, or what is left of the file when that is less, each after the first in one extra call. Deferral at lookup j reads P tokens at lookups 1 to j - 1 and the unread rest at lookup j. The hindsight optimum is the cheapest of these for the actual K. Costs are on the ledger, net of shared costs, with each call priced at its own haiku-5.5 tier. Grid: C in 5,000, 50,000, 150,000; F in 1,200, 4,000, 16,000; K in 1, 2, 3, 4, 6, 10, 20; P in 200, 800; T_end in 1, 10, 50; a in 60, 150, 400; s in 1, 5, 20, four cached profiles: 1,944 points without K.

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

Sessions that straddle the haiku-5.5 tier threshold occur at 97 combinations of point and K (fable-5.2 0, haiku-5.5 97, opus-5.5 0, sonnet-5.5 0); the ledger prices them exactly.

The online rule reads P tokens per lookup until the extra-call cost it has spent on the file reaches the cost of holding the unread remainder for the calls left in the session, then reads the remainder once. It is given the true number of calls left in the session, which no agent knows (it is not told how many lookups will follow), so it is not a rule that works without knowledge of the future. It always starts partial, so its ratio is at least rp(K). Against the hindsight optimum its worst ratio is 19.92, at haiku-5.5, C = 150,000, a = 400, K = 3, F = 1,200, P = 200, s = 1, T_end = 1, where reading whole at the first lookup is optimal. The ratio exceeds 2 at 3,489 of 13,608 combinations of point and K.

A deferral is strictly cheaper than both reading whole and partial throughout at 248 of the 13,608 combinations of point and K.
