# objectgraph-bench

`ogbench` is an offline benchmark for one question: when an agent needs something
from a file, is it cheaper under prompt caching to read the whole file or only part
of it, and how much of the needed text does each way deliver? It calls the
objectgraph engine for parsing, search and rendering. It makes no model calls.

## What it measures

- **Evidence recall** of deterministic readers on two question answering datasets
  whose annotators marked the evidence: QASPER (papers) and ConditionalQA (public
  service pages). A reader hits when its output contains every evidence unit of at
  least one annotator. Tokens delivered and the share of the file are recorded too.
- **Predicted cost** of ten reading policies under prompt caching, from a per-call
  billing ledger and closed forms. The tests prove the two equal in exact arithmetic.
  The break-even rule is compared with every other policy per question, with
  document bootstrap intervals, and every policy's regret is summarised across
  regimes.
- **Repeated lookups** in one file: lower bounds on the worst cost ratio, against
  the hindsight optimum, of any rule that chooses its first read without knowing
  how many lookups will follow, and the ratio of one online rule, over a grid of
  sessions.

## What it does not measure

- No model reads or answers anything. Recall says whether the marked evidence was
  delivered. It is not answer accuracy.
- Costs are predictions from list prices and a cost model, not metered bills. The
  prices in `ogbench/costs.py` were recorded on 2026-11-03 for five-minute cache
  entries. Re-check them before any spend. The haiku-5.5 cache read ratio is assumed.
  haiku-5.5 list prices are higher for prompts above 100,000 tokens and the profile
  does not model that tier; no table reports USD at C = 150,000.
- Token counts come only from `ogbench/tokens.py`, which wraps the engine's
  estimator. It is a heuristic, not a provider tokenizer.
- `grep-1call` and `grep-2call` are scripted stand-ins for an agent using grep.
  No agent chose the patterns.
- A miss is assumed to cause exactly one follow-up call that reads the rest of the
  file. A real agent might answer wrongly, give up, or take several calls.

## Install

The engine and the benchmark are separate distributions. Install both, engine first:

```
python -m venv ~/venvs/ogbench
~/venvs/ogbench/bin/pip install -e .              # from the repository root
~/venvs/ogbench/bin/pip install -e 'bench[test]'
```

The code runs on Python 3.9 or later and uses only the standard library.

## Fetch the data

```
python -I -m ogbench fetch --data /path/to/benchdata
```

This downloads QASPER v0.3 (train and dev) from
`https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-train-dev-v0.3.tgz` and
ConditionalQA v1_0 (`documents.json`, `train.json`, `dev.json`) from
`https://raw.githubusercontent.com/haitian-sun/ConditionalQA/master/v1_0/`. Every
file is checked against a pinned SHA-256 and kept only if it matches. Only the
expected regular files are taken from the archive. A second run skips files it has.
The files land in `qasper/` and `conditionalqa/v1_0/` under the data directory.

Downloaded data is untrusted. Keep it outside the repository, run every stage that
reads it with `python -I` from a directory that is not the data directory, and
never commit it. The loaders parse it only as JSON and check every field.

## Run

```
cd /some/work/dir
python -I -m ogbench pilot --data /path/to/benchdata --out /path/to/out --seed 0
```

`pilot` runs four stages in order. Each can also run alone with the same options.

| Stage | Reads | Writes |
| --- | --- | --- |
| `retrieval` | the data | `retrieval.jsonl` (one line per question, query and reader), `retrieval_summary.json` |
| `predict` | `retrieval.jsonl` | `predict_summary.json` |
| `simulate` | nothing | `simulate_summary.json` |
| `report` | the three summaries | `summary.md` |

`--limit N` keeps the first N questions of each split, before exclusions. `--seed`
seeds every bootstrap. `--data` defaults to `$OGBENCH_DATA`. The full pilot took
under 3.5 minutes in one process, most of it in `retrieval`.

Every stage also updates `manifest.json`, which holds versions, input and output
digests, arguments and timings. It is the only file with timestamps. The same
inputs and seed give byte-identical result files whatever `PYTHONHASHSEED` is:
the engine's BM25 adds query terms in sorted order, so near-equal scores rank the
same way in every run.

`results/pilot/` holds the compact files of one full run: `summary.md`, the three
JSON summaries and the manifest. Per-question lines (about 29 MB) are not committed.

## Test

```
cd bench
python -m pytest -q
OGBENCH_DATA=/path/to/benchdata python -I -m pytest -q tests/test_real_data.py
```

The tests build small synthetic fixtures and refuse network connections. The one
real-data test skips unless `OGBENCH_DATA` is set.

## Datasets

- QASPER papers become Markdown: the title, the abstract, then each section as a
  heading at its nesting depth, then its paragraphs. Evidence that points at a
  table or figure is dropped. Evidence that names a nested section is matched to
  that section's heading.
- ConditionalQA pages become Markdown from their HTML elements: headings,
  paragraphs, list items and tables. The scenario-plus-question query is also
  scored in `retrieval`, as a second query variant.
- Lines that Markdown would read as headings, code fences or quotes are escaped.
- A question is excluded when it is unanswerable (every annotator said so), when
  its evidence is only tables or figures, when it has no evidence, or when its
  evidence is not found in the rendering. The summary counts each reason.
- Evidence is matched on canonical text: lowercase words of letters and digits.
  Strict recall counts only annotators whose units have at least 8 words and occur
  once in the document, so a match cannot be a coincidence elsewhere in the file.
- Train is the calibration split and dev the test split. Calibration supplies the
  miss rates, share bins and size groups of the break-even policies, the tuned
  thresholds and the choice of passage setting. Nothing is fitted on the test split.

## Readers

| Reader | What it delivers |
| --- | --- |
| `whole` | the raw Markdown file in one call |
| `bm25-nodes@k`, k = 1, 2, 4, 8 | the engine's search: the k best nodes by BM25 |
| `bm25-passages@4xp`, p = 1, 2, 3 | the 4 best nodes, keeping the p best passages of each |
| `share-rule@0.8` | the engine's `read` with defaults: whole when the predicted share is at least 0.8 |
| `grep-1call` | up to 3 query terms (stop words and question words removed), rarest first; up to 8 matching lines, each with one line of context, in one call, without line numbers |
| `grep-2call` | the matching lines in one call, then the same windows as `grep-1call` in a second |
| `oracle-evidence` | the shortest annotator's evidence only: a lower bound, not a reader |

Node renderings include node headers, so a node reader can deliver more tokens
than the raw file. Share is delivered tokens over file tokens and can pass 100%.

## Cost model

Costs are in units of one fresh input token. A profile prices a cache write at
`w`, a cache read at `r` and an output token at `o`.

| Profile | USD per million input | w | r | o |
| --- | --- | --- | --- | --- |
| haiku-5.5 | 0.10 | 1.25 | 0.10 (assumed) | 5 |
| sonnet-5.5 | 2.00 | 1.25 | 0.05 | 5 |
| opus-5.5 | 4.00 | 1.25 | 0.05 | 5 |
| fable-5.2 | 8.00 | 1.25 | 0.025 | 5 |
| uncached | not priced | 1 | 1 | 5 |

The ledger bills call by call. A warm call reads the previous call's prompt from
the cache at `r`, writes the previous output plus the new text at `w`, and pays `o`
for its own output. A cold call writes its whole prompt at `w`.

A read sits in a session: C0 cached tokens, a user turn of u = 50 tokens, a tool
call of a tokens, the tool results, an answer of 200 tokens, then T later calls that
each add 100 tokens and output 100. Costs are net of everything the policies
share. With h(T) = w + r*T and R = r*C + o*a + a*h(T), the price of one extra call
when its prompt is C tokens:

- whole: F*h
- partial: P*h + q*(R + P2*h), where q is the miss rate and P2 what a miss reads next
- break-even file size, a miss repeats a read of P: F* = (1 + q)*P + q*R/h
- break-even file size, a miss reads the rest: F* = P + q*R/((1 - q)*h), never when q = 1

The simplified R = r*C + o*a leaves out holding the tool call itself. It
understates R by a*h(T); `simulate` reports by how much.

## Policies

`predict` scores ten policies per question on the test split, for each inner
reader, cached profile and regime: C0 in 5,000, 50,000 and 150,000; T in 1, 10
and 50; a = 150, with 60 and 400 as sensitivity. The inner readers are
`bm25-nodes@4`, `grep-2call`, and the passage setting with the lowest always-inner
cost on the calibration split at sonnet-5.5, C0 = 50,000, T = 10, a = 150. Each
policy chooses whole or inner per question and pays the actual cost of its choice;
a miss of the inner reader then reads the rest of the file.

1. always whole;
2. always inner;
3. whole up to 1,200 file tokens, inner above;
4. whole up to 4,000 file tokens, inner above;
5. share rule 0.8: whole when the inner reader delivers at least 0.8 of the file,
   the engine's `read` default applied to this reader's delivery;
6. tuned threshold: whole up to theta, where theta gives the lowest mean cost on
   the calibration split for the same reader, profile and regime (candidates 0 and
   every calibration file size, ties to the smallest);
7. break-even: inner when its expected cost, at the calibration miss rate and with
   the question's own delivered tokens, is below the cost of reading whole;
8. break-even, binned q: the same, with the calibration miss rate of the question's
   quintile of delivered share (delivered over file tokens);
9. break-even, blind: the same from the file size alone, with the miss rate and the
   mean tokens per call of the question's calibration size decile;
10. hindsight oracle: the cheaper of whole and inner, knowing the outcome.

A bin or group with fewer than 30 calibration questions uses the reader's overall
values. Policies 1 to 5 ignore prices. Policies 5, 7 and 8 use tokens an agent
knows only after reading. Policies 5, 6, 8 and 9 were added after the results of
the first run had been seen, so their results are exploratory.

Break-even is compared with every other policy except the oracle, per question,
with a 95% interval that resamples documents. Regret is a policy's mean cost over
the oracle's, minus 1, and excess its mean cost over that of the cheapest of
policies 1 to 5 in the same regime, minus 1; both are summarised as a mean and a
max over the nine regimes with a = 150 and over all 27.

## Repeated lookups

`simulate` takes K lookups into one file, s regular calls apart, with T_end calls
after the last. A lookup that needs more than has been delivered adds an extra
call. The strategies are: whole at the first lookup; partial throughout, P tokens
per lookup; deferral at lookup j, P tokens per lookup until lookup j, which reads
the rest; and an online rule that reads P tokens per lookup until the extra-call
cost it has spent reaches the cost of holding the unread remainder for the calls
left, then reads the rest. The hindsight optimum is the cheapest of whole, partial
throughout and every deferral, for the actual K.

A rule that does not know K must choose its first read before K is known. For each
grid point other than K and each K in the grid, rw(K) is the cost of starting
whole and rp(K) the cheapest cost of starting partial, each over the optimum. No
deterministic rule has a worst ratio below min(max rw, max rp), and no rule at all,
randomised or not, below the minimum over pi in [0, 1] of the max over K of
pi rw(K) + (1 - pi) rp(K). `simulate` computes that minimum exactly: as a function
of pi it is convex and piecewise linear, so it is evaluated at 0, at 1 and where
two lines cross. It also reports the online rule's ratio to the optimum, checks
the ledger against the closed forms on a grid, and tabulates F*.
