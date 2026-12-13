# ogbench annotators per question in the QASPER splits

For each QASPER split whose file is in the data directory, this report counts how many annotators answered each question: the number of answers the file gives for it. A strict hit needs every evidence unit of at least one annotator, so a question that more annotators answered gives a reader more ways to hit. The splits differ in how many annotators answered each question, and that matters when the miss rate of one split calibrates a policy that is evaluated on another, as train calibrates the policies evaluated on dev in the pilot and on test in the confirmatory run. The counts do not say how much of a difference in miss rates they explain.

The counts are of the files as they are: every question the loader returns, before any exclusion. An answer that says the question is unanswerable counts, and so do questions the readers later leave out. No reader ran, and no model read or answered anything. Nothing here has a bar.

For each split: its file and the file's SHA-256, the papers and questions in it, the number of questions with each number of answers, the mean number of answers per question and the share of questions with more than one answer. A split without questions has no mean and no share.

| Split | File | SHA-256 | Papers | Questions | 1 answer | 2 answers | 3 answers | 4 answers | 5 answers | 6 answers | Mean answers per question | More than one answer |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| train | qasper/qasper-train-v0.3.json | 9458bfe76074a8fa8d1685af02bcc73537aa6d338ad20591dfaff1946bc88bf4 | 888 | 2,593 | 2,511 | 82 | 0 | 0 | 0 | 0 | 1.03 | 3.2% |
| dev | qasper/qasper-dev-v0.3.json | 2ae7ee62a65b1c4225791c70de80c2aad4e8998cf1fd4f09a53103db4f21af93 | 281 | 1,005 | 261 | 729 | 15 | 0 | 0 | 0 | 1.76 | 74.0% |
| test | qasper/qasper-test-v0.3.json | 6e29ad410e6e39aa1936017fb965b30a20eb2e7751997f55b97c9d281aa884e5 | 416 | 1,451 | 24 | 837 | 516 | 65 | 6 | 3 | 2.45 | 98.3% |
