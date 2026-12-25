# Excerpt

Read long Markdown documents selectively from an LLM coding CLI. Instead of
loading a whole runbook, handbook or spec into context, the agent searches it
and receives only the sections it needs, plus the sections those depend on.

It ships four things:

- an **MCP server** with four tools (`excerpt_search`, `excerpt_index`,
  `excerpt_resolve`, `excerpt_read`) that works on plain `.md` files as
  they are, and on `.exc` files;
- a **skill** that tells the agent when to read selectively and when not to;
- the **`excerpt` command-line tool** to convert Markdown to `.exc`, validate,
  format, render back, and query from the shell;
- a **Python library** with the same functions.

No dependencies outside the Python standard library. Python 3.9 or newer.

## Should you use it? What the evidence says

Read this before installing. The numbers come from the published benchmark
of the format [1] (914 questions, 272 documents, one model), not from us.

| Way of reading | Share of file read | Questions answered |
| --- | --- | --- |
| Whole file | 100% | 97.2% |
| Index, then fetch (the format's own protocol) | 59% | 93.9% |
| BM25 over the same sections, same budget | about the same | statistically the same |

What follows from that:

- **Selective reading costs accuracy.** About three points on specific
  factual questions, and every miss was evidence that was never delivered.
  When a wrong answer is expensive, load the whole file.
- **The `.exc` syntax is not where the benefit is.** Plain BM25 over the same
  sections does as well as the index protocol. The measured gain comes from
  cutting documents into small, evenly sized, addressable sections. That is
  why this plugin's default path is `excerpt_search` on unmodified
  Markdown, and why converting to `.exc` is optional.
- **Short files should be read whole.** Below roughly 1,200 tokens the index
  plus a few sections is already most of the file. `excerpt_read` applies
  this rule per file.
- **Many questions about one file favour the whole file,** especially with
  prompt caching, unless already-sent sections are withheld (this server
  does that for dependencies).
- **Not measured there, so unknown:** summaries and other
  whole-document tasks, procedural questions where `requires` edges should
  matter, role scoping in real multi-agent systems, other models, documents
  beyond 14,000 tokens, and a comparison against an agent that simply uses
  grep and ranged file reads. That last baseline is what coding CLIs already
  do, and nobody has shown this approach beats it.

So this is a reasonable tool for one or two specific questions about a long
document, and for hosts that want a defined, role-scoped view of a document.
It is not a free reduction in tokens.

## Install

### Claude Code, as a plugin (skill and MCP server together)

```sh
claude plugin marketplace add KushagraSharma95/excerpt
claude plugin install excerpt@excerpt
```

The server runs with `python3`
straight from the plugin folder; nothing is installed with pip. It can read
`.md`, `.exc`, `.markdown`, `.mdx` and `.txt` files under the directory Claude
Code was started in.

### Any MCP-capable CLI, server only

Install the package, which provides the `excerpt` and `excerpt-mcp` commands.
The package on PyPI is `excerpt-md`; the import is `excerpt`.

```sh
pip install excerpt-md
```

Or install the current state of this repository:

```sh
pip install git+https://github.com/KushagraSharma95/excerpt
```

Then register the server:

```sh
# Claude Code
claude mcp add excerpt -- excerpt-mcp

# Codex CLI
codex mcp add excerpt -- excerpt-mcp

# Gemini CLI
gemini mcp add excerpt -- excerpt-mcp
```

Without installing, with [uv](https://docs.astral.sh/uv/):

```sh
# From PyPI
claude mcp add excerpt -- uvx --from excerpt-md excerpt-mcp

# From this repository
claude mcp add excerpt -- uvx --from git+https://github.com/KushagraSharma95/excerpt excerpt-mcp
```

In another CLI, register the command `uvx --from excerpt-md excerpt-mcp`.

Server options (flags or environment variables):

| Flag | Variable | Meaning |
| --- | --- | --- |
| `--root DIR` | `EXCERPT_ROOT` | Directory the server may read. Default: where it starts. |
| `--role NAME` | `EXCERPT_ROLE` | Reader role, fixed for the life of the server. |
| `--audit-log FILE` | `EXCERPT_AUDIT_LOG` | Append one JSON line per delivery. |
| `--no-session` | | Always resend dependencies that were already delivered. |

## Use from Python

The package that pip installs above is also a library. From a clone of this
repository:

```python
import excerpt

doc = excerpt.load("examples/handbook.md")  # Markdown or .exc
found = excerpt.search(doc, "when is the staging database reset", k=1)
print(found.delivered)
# ['deploying']
context = found.text  # what to give the model

session = excerpt.Session(excerpt.load("examples/runbook.exc"), role="worker")
first = session.search("install the dependencies", k=1)
print(first.delivered)
# ['concept-virtualenv', 'install']
second = session.search("which region do we run in", k=1)
print(second.delivered, second.stubbed)
# ['api-keys', 'configure'] ['concept-virtualenv', 'install']
```

The second search of the session also needs the two sections of the first.
They were already sent, so it returns a one-line stub for each.

| Name | What it is |
| --- | --- |
| `load(path)`, `loads(text)` | Read a Markdown or `.exc` file, or text, into a `Document`. |
| `search(doc, query)` | The sections that best match the query and what they require, up to `depth` steps (3 by default). |
| `index(doc, query?)` | One row per section, `id\|keywords`, to choose ids from. |
| `resolve(doc, ids)` | The named sections and what they require, up to `depth` steps (3 by default). |
| `read(doc, query?)` | The whole document, or a selection where that is much smaller. Provisional. |
| `Session(doc)` | The same four calls, with a memory of what was sent. |
| `Delivery` | What `search`, `resolve` and `read` return: the `text`, and the ids `delivered`, `missing` and `stubbed`. |
| `Document`, `Node` | A parsed document and its sections. |
| `parse`, `serialize` | Read and write `.exc` text as it is. |
| `transpile`, `render`, `fidelity` | Convert Markdown to `.exc` and back, and compare the two. |
| `validate` | The errors and warnings of a document. |
| `__version__` | The version of the package. |

These names follow semantic versioning. While the version is 0.x a minor
release may change them, and the changelog says so; a patch release never
changes ranking or defaults. Not promised: the layout of `Delivery.text`, the
ranking order, token estimates, and anything imported from a submodule. `read`
is provisional and may change or go in a minor release. A role filters what is
delivered; it does not hide the document from other code in the same process.

Every signature, with examples and the full policy, is in
[docs/api.md](https://github.com/KushagraSharma95/excerpt/blob/main/docs/api.md).

## Use it in a session

Ask a specific question about a long document:

> In docs/handbook.md, how do I roll back a production deploy?

The agent calls `excerpt_search("docs/handbook.md", "roll back a production
deploy")` and gets the matching section instead of the file. The tools:

| Tool | What it does |
| --- | --- |
| `excerpt_search(path, query, k?, passages?)` | BM25 picks the `k` best sections (default 4) and returns them with what they require, up to 3 steps away, prerequisites first. With `passages`, only the best-matching passages of each of the `k` sections (best effort): prose is cut at blank lines, and a block typed as list, steps, table or code is kept or left out as a whole. |
| `excerpt_index(path, query?)` | Call 1 of the two-call protocol: one row per section, `id\|keywords`. Rows ending in `\|*` best match the query. |
| `excerpt_resolve(path, ids, query?, depth?, level?)` | Call 2: the named sections and what they require, up to `depth` steps (3 by default), each after its prerequisites. |
| `excerpt_read(path, query?)` | Whole file when a selective reading would save little, otherwise selective. Says which, and why. |

## A working example

`examples/runbook.exc` is a small hand-written runbook with dependencies and
two role variants of one section. From a clone of this repository:

```console
$ excerpt index examples/runbook.exc -q "roll out the release"
concept-virtualenv|isolation,site-packages
install|python3.11+,pip,venv,requirements.txt|*
configure|config.toml,region,log level
deploy-prod|release,rollout,health check|*
troubleshoot|ModuleNotFoundError,permission denied,rollback|*

$ excerpt resolve examples/runbook.exc deploy-prod --role worker
--- node: concept-virtualenv (concept): Virtual environments ---
A virtual environment is a private directory of Python packages. ...

--- node: install (step): Install ---
1. Create the environment: `python -m venv .venv`
2. Install dependencies: `pip install -r requirements.txt`

> [!WARNING]
> Never install packages into the system Python.

edges: requires concept-virtualenv; precedes configure

--- node: api-keys (step): API keys ---
Keys are held by the orchestrator. Request one with `get_secret('prod/api-key')`.

--- node: configure (step): Configure ---
...
--- node: deploy-prod (step): Deploy to production ---
> [!IMPORTANT]
> A production deploy needs a second approver in the release channel.
...
```

Asking for `deploy-prod` delivered the four sections it depends on first, in
an order that can be followed top to bottom. The `worker` role received its
own variant of `api-keys`; with `--role orchestrator` the Vault instructions
appear instead, and with no role the section does not exist.

`examples/handbook.md` is ordinary Markdown. No conversion is needed to query it:

```console
$ excerpt search examples/handbook.md "when is the staging database reset" -k 1
$ excerpt transpile examples/handbook.md -o handbook.exc   # optional
$ excerpt render handbook.exc | diff - examples/handbook.md && echo identical
```

Without installing, replace `excerpt` with `PYTHONPATH=src python3 -m excerpt.cli`.

## The .exc format in one minute

Lines that begin with `::` and a reserved name are tags. Everything else is
Markdown, and any Markdown file is already a valid document.

```
::node[id=install type=step title="Install"]
::dense
python|venv|requirements.txt
::end
::steps
1. Create the environment: `python -m venv .venv`
::end
::warning
Never install into the system Python.
::end
::edges
  ->[:requires] concept-virtualenv
::end
::end
```

- `::dense` holds keywords for the index. `::route` holds other phrasings
  that are matched but never delivered.
- `::warning` and `::policy` are delivered at every level.
- Only `requires` edges change what is delivered; other labels are reported.
- `scope=role` limits a section to a role's view. Two sections may share an
  id if their scopes are disjoint.

## What is implemented

Implemented and tested:

- Parser and serializer for the full tag grammar: 22 reserved names, the
  attribute syntax, fence rules, backslash escapes, the `raw` attribute,
  implicit nodes for plain Markdown.
- `index` in plain, compact and hinted forms; BM25.
- `resolve`, computed closure first, then order,
  with depth, conditional edges, full and dense levels, role views.
- Passage-level delivery, session de-duplication of dependencies, and the
  whole-or-partial rule of `read`.
- Markdown conversion with typed blocks, splitting of sections over 600
  tokens at their subheadings, TF-IDF keywords, `contains` and `see-also`
  edges, and a fidelity check that refuses lossy output.
- A validator (parse errors, overlapping scopes, bad edges, unknown targets,
  `requires` cycles, stale index, oversized keyword lines).
- An MCP server over stdio whose root and role are fixed at start.

Not implemented in this version: workspaces across files and the SQLite
index, context facets (`when`), token budgets, content hashes and
conditional writes, the assertion decision rule (assertions are parsed and
delivered as text, never executed), `::schema` extension blocks, and
`excerpt split`, `hash` and `test`.

Deviations from the format's specification:

- Token counts are estimated without a tokenizer, so thresholds such as the
  600-token split are approximate.
- Converted files keep heading lines, alert markers and code fences
  verbatim inside their blocks, so rendering a converted file returns the
  source line for line rather than up to whitespace.
- Plain Markdown read through the server is segmented with the converter's
  rules (finer than top-level sections), since that is the part with
  measured benefit.
- In a session, any dependency already delivered whole is stubbed, not only those
  marked `skip-if-known`. A section requested by id is always sent again,
  in full unless the call asks for the `dense` level.

## Tests

```sh
pip install pytest
pytest
```

396 tests, including randomized checks of the format's two guarantees on 300
generated documents each: the resolver returns exactly the depth-bounded
dependency closure in prerequisite order and what a role
receives is unchanged when everything outside its view is deleted.
Conversion is checked on 400 generated Markdown files full
of awkward cases. Outside the suite, the converter was also run on 831 real
Markdown files from installed packages; all converted and rendered back
identical.

## Security notes

- Scoping is a view, not access control. Anyone who can open the file can
  read all of it. Do not put secrets in documents.
- A document from an untrusted source is an untrusted prompt. Keywords and
  `::route` text steer what an agent reads, and warnings are always
  delivered, which makes them a channel for prompt injection.
- The server only reads. It never executes anything named in a document,
  and it refuses a path that resolves, with symlinks followed, to a place
  outside its root.

## License

Apache-2.0. Built by KushagraSharma95 with Claude.

## Earlier name

This project was called objectgraph-plugin until December 2026. Its
package, commands and tools were renamed as follows.

| | Before | Now |
| --- | --- | --- |
| Package, plugin, MCP server | `objectgraph` | `excerpt` |
| Commands | `og`, `og-mcp` | `excerpt`, `excerpt-mcp` |
| Tools | `og_search`, `og_index`, `og_resolve`, `og_read` | `excerpt_search`, `excerpt_index`, `excerpt_resolve`, `excerpt_read` |
| Environment variables | `OG_ROOT`, `OG_ROLE`, `OG_AUDIT_LOG` | `EXCERPT_ROOT`, `EXCERPT_ROLE`, `EXCERPT_AUDIT_LOG` |
| File extension | `.og` | `.exc` |

A file written with the old extension works after it is renamed to `.exc`,
because its content is unchanged.

## Reference

[1] M. Dubey, ".OG: A Native File Format for the Agentic Era", 2026.
[arXiv:2604.27820](https://arxiv.org/abs/2604.27820). This project is an
independent implementation of the format and protocol described there.
