# Python API

This page describes every name that the `excerpt` package exports. Import them
from the top level; submodules are internal (see [Stability](#stability)). The
package on PyPI is `excerpt-md` (`pip install excerpt-md`); the import is
`excerpt`.

A document is a list of *nodes*: the sections of a Markdown file, or the nodes
that an `.exc` file declares. Each node has an id, such as `deploying`. A node
can *require* others, and a delivery puts those before it, except inside a
cycle of `requires`.

| Part | Names |
| --- | --- |
| [Loading](#loading) | `load`, `loads` |
| [Reading](#reading) | `search`, `index`, `resolve`, `read`, `Session` |
| [Results and documents](#results-and-documents) | `Delivery`, `Document`, `Node` |
| [Format tools](#format-tools) | `parse`, `serialize`, `transpile`, `render`, `validate`, `fidelity` |
| [Version](#version) | `__version__` |

Each example runs on its own from the root of the repository. In the examples,
a comment on a line of its own is what the code above it prints.

Two rules hold for the names under Loading and Reading:

- **Errors.** An argument of a wrong type raises `TypeError`, and a value that
  is not allowed raises `ValueError`. The message names the parameter and the
  value, as in `k must be at least 1, got 0`. What can go wrong with a file is
  listed under `load`.
- **Roles.** `role` names the reader. A node with a scope, such as
  `scope=worker` in an `.exc` file, is seen only by the roles it lists, and
  `None` sees the nodes open to all. The other nodes are treated as if they
  did not exist. This is a filter, not a security boundary: any code in the
  same process can read the whole document.

## Loading

### `load`

```
load(path, *, encoding="utf-8")
```

Reads a Markdown or `.exc` file into a document. Plain Markdown is cut into
nodes at its level-1 and level-2 headings, and a section over about 600 tokens
again at its subheadings. Front matter and the text before the first heading
become nodes of their own. Text with `.exc` tags keeps the nodes it declares.
The content decides, not the file name.

| Parameter | Meaning |
| --- | --- |
| `path` | The file, as a `str` or an `os.PathLike`. |
| `encoding` | The text encoding of the file. In UTF-8 a leading byte order mark is skipped, since it would hide the first heading. |

Returns a [`Document`](#document).

Raises `TypeError` if `path` is not a `str` or an `os.PathLike` or `encoding`
not a `str`, `OSError` if the file cannot be read, `LookupError` if no text
encoding has that name, and `UnicodeError` if the file is not text in that
encoding.

```python
import excerpt

doc = excerpt.load("examples/handbook.md")
print(len(doc.nodes), doc.nodes[2].id)
# 8 orders-service
```

### `loads`

```
loads(text)
```

Does the same for text that is already in memory. Two things that reading a
file does are not done to `text`: a leading byte order mark is not skipped, and
a carriage return alone does not end a line.

| Parameter | Meaning |
| --- | --- |
| `text` | The text of the document, as a `str`. |

Returns a [`Document`](#document). Raises `TypeError` if `text` is not a `str`.

```python
import excerpt

doc = excerpt.loads("# Setup\n\nRun make.\n\n# Usage\n\nRun the binary.\n")
print([node.id for node in doc.nodes])
# ['setup', 'usage']
```

## Reading

### `search`

```
search(doc, query, *, k=4, depth=3, passages=0, role=None)
```

Delivers the nodes that best match a query and the nodes they require. Nodes
are ranked by the words they share with the query (BM25), without a model
call. A word is a run of ASCII letters and digits, so text in another script
is never matched. Case is ignored, and so is a final plural `s` in words of
more than three letters. Each node comes after the nodes it requires, except
inside a cycle of `requires`.

| Parameter | Meaning |
| --- | --- |
| `doc` | The document, from `load` or `loads`. |
| `query` | The question or task, in plain words. It must not be blank. |
| `k` | The most nodes to select, at least 1. |
| `depth` | How many `requires` steps to follow from a selected node. 0 follows none. Nodes beyond are left out, and no list of the `Delivery` names them. |
| `passages` | If above 0, cut a selected node to this many passages, as described below. 0 keeps all. |
| `role` | The reader's role. |

With `passages`, a selected node is cut to the passages that best match the
query. This is best effort. Prose is cut at blank lines. A block typed as list,
steps, table or code, by a tag or by the conversion of Markdown, is one
passage, kept or left out as a whole; an indented code block, or a list in a
`::full` block, counts as prose. Warnings, policies and passages that begin
with a `#` heading are always kept. A node of which no passage matches is
delivered whole, and so are the nodes that a selected one requires.

Returns a [`Delivery`](#delivery). If no node matches, its `text` and
`delivered` are empty and its `reason` is `"no match"`.

Raises `TypeError` for an argument of a wrong type, and `ValueError` if
`query` is blank, `role` is empty or a number is too low.

```python
import excerpt

doc = excerpt.load("examples/handbook.md")
found = excerpt.search(doc, "when is the staging database reset", k=1)
print(found.delivered)
# ['deploying']
print("every Sunday at 02:00 UTC" in found.text)
# True

nothing = excerpt.search(doc, "zebra")
print(nothing.delivered, nothing.reason)
# [] no match
```

### `index`

```
index(doc, query=None, *, form=None, hints=3, role=None)
```

Lists the nodes of a document, one row each, to choose ids from.

| Parameter | Meaning |
| --- | --- |
| `doc` | The document, from `load` or `loads`. |
| `query` | The question or task. It marks rows and never removes any. A blank query counts as none. |
| `form` | `"plain"`: `id\|type\|keywords`. `"compact"`: `id\|keywords`, without the keywords whose words are all in the id or that hold no ASCII letter or digit. `"hinted"`: compact, with `\|*` after the rows that best match the query. `None` is hinted with a query and compact without. |
| `hints` | The most rows to mark, at least 0. |
| `role` | The reader's role. |

Returns the rows as a `str`, one per line; empty if the role sees no node.

Raises `TypeError` for an argument of a wrong type, and `ValueError` if `form`
is unknown, `role` is empty or `hints` is negative.

```python
import excerpt

doc = excerpt.load("examples/runbook.exc")
print(excerpt.index(doc, "roll out the release"))
# concept-virtualenv|isolation,site-packages
# install|python3.11+,pip,venv,requirements.txt|*
# configure|config.toml,region,log level
# deploy-prod|release,rollout,health check|*
# troubleshoot|ModuleNotFoundError,permission denied,rollback|*
```

### `resolve`

```
resolve(doc, ids, *, depth=3, query=None, level="full", role=None)
```

Delivers nodes by id and the nodes they require. Each node comes after the
nodes it requires, except inside a cycle of `requires`.

| Parameter | Meaning |
| --- | --- |
| `doc` | The document, from `load` or `loads`. |
| `ids` | The ids of the nodes, in a list or another sequence. One id is a list of one, not a `str`. |
| `depth` | How many `requires` steps to follow from a requested node. 0 follows none. Nodes beyond are left out, and no list of the `Delivery` names them. |
| `query` | The question or task. It turns on the edges that depend on words of the query, and selects nothing. A blank query counts as none. |
| `level` | `"full"`, or `"dense"` for only the keywords or summary, the warnings and the policies of the requested nodes. The nodes they require are always delivered in full. |
| `role` | The reader's role. |

Returns a [`Delivery`](#delivery). An id that does not exist, or that the role
does not see, is no error; it is listed in `missing`.

Raises `TypeError` for an argument of a wrong type, such as a `str` for `ids`,
and `ValueError` if `ids` or `role` is empty, `level` is unknown or `depth` is
negative.

```python
import excerpt

doc = excerpt.load("examples/runbook.exc")
part = excerpt.resolve(doc, ["deploy-prod", "no-such-id"], role="worker")
print(part.delivered)
# ['concept-virtualenv', 'install', 'api-keys', 'configure', 'deploy-prod']
print(part.missing)
# ['no-such-id']
```

### `read`

```
read(doc, query=None, *, k=4, theta=0.8, passages=0, role=None)
```

**Provisional.** The switch between whole and partial reading may change or be
removed in a minor release.

Delivers the whole document, or a selection where that is much smaller.
Everything the role sees is delivered if there is no query, if a selective
reading is predicted to take at least the share `theta` of it, or if no node
matches. Otherwise nodes are selected as by `search`.

| Parameter | Meaning |
| --- | --- |
| `doc` | The document, from `load` or `loads`. |
| `query` | The question or task. A blank query counts as none. |
| `k` | The most nodes to select, at least 1. |
| `theta` | From this predicted share up, between 0 and 1, read whole. |
| `passages` | As in `search`, for a selective reading. |
| `role` | The reader's role. |

Returns a [`Delivery`](#delivery). Its `whole` tells which reading it is, and
its `reason` why.

Raises `TypeError` for an argument of a wrong type, and `ValueError` if `role`
is empty or a number is out of range.

```python
import excerpt

doc = excerpt.load("examples/handbook.md")
part = excerpt.read(doc, "when is the staging database reset", k=1)
print(part.whole, part.delivered)
# False ['deploying']
print(excerpt.read(doc).whole)
# True
```

### `Session`

```
Session(doc, *, role=None)
```

One reader of one document, with a memory of the nodes already sent. The
functions above keep no state; a session has the same four as methods, without
`doc` and `role`.

A node that was sent before and is now only required by another one is replaced
by a one-line stub and listed in `Delivery.stubbed`. A node that a query
selects or that is requested by id is always sent. A node sent in part, at the
`"dense"` level or cut by `passages`, does not count as sent: a later call that
delivers it only because another node requires it sends it whole.

| Parameter | Meaning |
| --- | --- |
| `doc` | The document, from `load` or `loads`. |
| `role` | The reader's role, fixed for the session. |

| Member | Meaning |
| --- | --- |
| `search(query, *, k=4, depth=3, passages=0)` | As the function `search`. |
| `index(query=None, *, form=None, hints=3)` | As the function `index`. It sends no node. |
| `resolve(ids, *, depth=3, query=None, level="full")` | As the function `resolve`. |
| `read(query=None, *, k=4, theta=0.8, passages=0)` | As the function `read`, and provisional like it. |
| `doc`, `role` | What the session was made with. Read-only. |
| `delivered` | The ids sent whole so far, as a `frozenset`. It is a copy that later calls do not change. |
| `reset()` | Forgets what was sent. Call it when the model no longer has the earlier text. |

Raises `TypeError` if `doc` is not a `Document` or `role` not a `str` or
`None`, and `ValueError` if `role` is empty. The methods raise what the
functions raise.

```python
import excerpt

session = excerpt.Session(excerpt.load("examples/runbook.exc"))
print(session.resolve(["install"]).delivered)
# ['concept-virtualenv', 'install']
later = session.resolve(["configure"])
print(later.delivered, later.stubbed)
# ['configure'] ['concept-virtualenv', 'install']
print(sorted(session.delivered))
# ['concept-virtualenv', 'configure', 'install']

session.reset()
print(session.resolve(["configure"]).stubbed)
# []
```

## Results and documents

### `Delivery`

The result of `search`, `resolve` and `read`, a dataclass.

| Field | Meaning |
| --- | --- |
| `text` | What to give the model. Its layout is for a model to read and is not a stable format; use the other fields in code. |
| `delivered` | The ids of the nodes whose content is in `text`, in that order. |
| `missing` | The requested ids that do not exist or that the role does not see. The two are not told apart. |
| `stubbed` | The required ids that a session had sent whole before and replaced by a stub. |
| `whole` | `True` if `read` delivered everything the role sees. |
| `reason` | `"no match"` if `search` found nothing. For `read`, why it read whole or in part, in words. Otherwise empty. |

```python
import excerpt

doc = excerpt.load("examples/runbook.exc")
part = excerpt.resolve(doc, ["configure", "api-keys"], depth=0)
print(part.delivered, part.missing, part.stubbed, part.whole)
# ['configure'] ['api-keys'] [] False
```

### `Document`

A parsed document, a dataclass. Make one with `load`, `loads`, `parse` or
`transpile`.

| Member | Meaning |
| --- | --- |
| `nodes` | All nodes, in file order. |
| `view(role=None)` | The nodes that a role sees, in file order. |
| `lookup(node_id, role=None)` | The first node with that id that the role sees, or `None`. |
| `meta`, `schema`, `index` | The lines of the `::meta`, `::schema` and `::index` blocks of an `.exc` file, or `None`. For converted Markdown `meta` holds two lines that the converter writes. The reading functions do not use them. |
| `diagnostics` | What the parser found wrong. `load` and `loads` drop it when they read the text as plain Markdown, which they do if it declares no node and no file block; `validate(parse(text))` always reports it. |

```python
import excerpt

doc = excerpt.load("examples/runbook.exc")
print(doc.lookup("api-keys"))
# None
print(doc.lookup("api-keys", "worker").scope)
# ('worker',)
print(len(doc.nodes), len(doc.view()), len(doc.view("worker")))
# 7 5 6
```

### `Node`

One section of a document, a dataclass.

| Member | Meaning |
| --- | --- |
| `id` | Its id. Two nodes may share one if no role sees both. |
| `type`, `title` | From the attributes; `"concept"` and `None` if not given. |
| `scope` | The roles declared for it, as a tuple; `("all",)` if none are. If `"all"` is among them, as in `("all", "worker")`, every reader sees the node. |
| `keywords()` | Its keywords, or its title if it has none. |
| `attrs` | Its attributes except the id, as a dict of `str`. |
| `blocks` | Its content blocks. Each has a `kind`, such as `"steps"`, and `lines`. |

```python
import excerpt

node = excerpt.load("examples/runbook.exc").lookup("install")
print(node.id, node.type, node.title, node.scope)
# install step Install ('all',)
print(node.keywords())
# ['python3.11+', 'pip', 'venv', 'requirements.txt']
print([block.kind for block in node.blocks])
# ['dense', 'steps', 'warning', 'edges']
```

## Format tools

For converting, writing and checking `.exc` files. The `excerpt` command does
the same from the shell. These functions do not check their arguments.

A byte order mark at the start of a file is dropped when the file is read, by
`load` as by the command, and is not written back: the output of `excerpt
transpile`, `excerpt render` and `excerpt fmt` has none, also where `fmt`
rewrites the file itself.

| Function | Meaning |
| --- | --- |
| `parse(text)` | Reads `.exc` or Markdown text as it is written: plain Markdown gives one node per `#` or `##` heading outside a code fence, and one for text before the first. Underlined headings and front matter are not recognized. Use it to check or rewrite a file, and `loads` to read one. Malformed text does not raise. |
| `serialize(doc, regenerate_index=False)` | Writes a document as `.exc` text, with a new `::index` block if asked. |
| `transpile(markdown, tau_max=600, keywords=True)` | Converts Markdown to a document without changing its content. Sections over `tau_max` tokens are split at their subheadings; `keywords` adds keywords to each node. |
| `render(doc)` | Writes a document as plain Markdown. |
| `validate(doc)` | Returns the problems of a document as a list of `(severity, code, message)`, where the severity is `"error"` or `"warning"`. Errors: a tag out of place, a node without an id, a node or block still open at the end of the text, one id with overlapping scopes, a malformed edge, a `confidence` outside 0 to 1. Warnings: an edge to an unknown node, a cycle of `requires`, a `::dense` block over 32 tokens, an `::index` that is out of date. A line that is not a well-formed tag with a reserved name is content, and is not reported. |
| `fidelity(markdown, doc, lam=0.02)` | Compares a conversion with its source. Outside code fences, blank lines, indentation and the amount of space between words are ignored. The result has the lines `lost` and `added`, with a heading written as its level and text, such as `(1, 'Setup')`; `phi`, a score of 1.0 that falls by the share of the lines lost and by `lam` for each line added, down to 0; and `exact`, which is `True` if the lines, so compared, are the same and in the same order. |

```python
import excerpt

markdown = "# Setup\n\n1. Run make.\n\n> [!WARNING]\n> Not as root.\n"
doc = excerpt.transpile(markdown)
text = excerpt.serialize(doc, regenerate_index=True)  # what an .exc file holds
again = excerpt.parse(text)
print(excerpt.validate(again))
# []
print(excerpt.render(again) == markdown, excerpt.fidelity(markdown, again).exact)
# True True
```

## Version

`__version__` is the version of the package, as a `str`.

```python
import excerpt

print(excerpt.__version__)
# 0.2.0
```

## Stability

Versions follow [semantic versioning](https://semver.org/).

- While the version is 0.x, a minor release may break the API. The
  [changelog](../CHANGELOG.md) then says so and, where possible, the old way
  still works for one release and warns.
- A patch release never changes ranking or defaults. Ranking can change only
  in a minor release.
- `read` is provisional: its switch between whole and partial reading may
  change or be removed in a minor release.
- Not promised: the text layout of `Delivery.text`, the ranking order, token
  estimates, and the submodules with everything imported from them.
- Python 3.9 or newer is supported.
