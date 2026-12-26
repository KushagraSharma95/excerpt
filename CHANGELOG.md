# Changelog

The format is that of [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
What a version number promises is in [docs/api.md](docs/api.md#stability).

## [0.2.0] - 2026-12-26

### Added

- A documented Python API: `load`, `loads`, `search`, `index`, `resolve` and
  `read`. `read` is provisional. The reference is `docs/api.md`.
- `Session`, which remembers the nodes it has sent and replaces a required node
  that was sent before with a one-line stub.
- Argument checks: a wrong type raises `TypeError` and a value that is not
  allowed `ValueError`, with the parameter and the value in the message.
- A typing marker (`py.typed`), so that type checkers use the annotations.
- Packaging for PyPI, where the package is called `excerpt-md`; the import and
  the commands stay `excerpt` and `excerpt-mcp`. It has classifiers, project
  links, the license as an SPDX expression with the `LICENSE` and `NOTICE`
  files, and workflows that test and publish. The version is read from the
  package, and a test keeps the plugin manifest and this changelog in step with
  it.

### Changed

- `excerpt.search`, `excerpt.resolve` and `excerpt.read` are now the functions
  of the new API. Their options are keyword-only, `resolve` returns a
  `Delivery` instead of a tuple, and the text of a search without a match is
  empty.
- The project was renamed after 0.1.0, with its package, commands, tools,
  environment variables and file extension. The README lists the old and new
  names.

### Removed

- `Block`, `Edge`, `load_text`, `predicted_share`, `rank`, `resolve_context`,
  `search_index` and `whole` are no longer exported by the package itself. They
  remain in its submodules, which are internal.

### Fixed

- BM25 adds up the terms of a query in a fixed order. Before, scores could
  differ in the last digits from one process to the next, and with them the
  order of nodes that match equally well.
- The MCP server no longer stops on a request it cannot use. Malformed
  parameters give the JSON-RPC error -32602, a message that is not an object, an
  empty batch or an `id` that is not a string or a finite number -32600, and an
  unexpected failure -32603.
- The MCP server checks the arguments of its tools. These give a tool error
  that names the argument, also where they were accepted before: a value of a
  wrong type, such as a boolean or a number written as a string; a number that
  is negative, a fraction or above the maximum of the tool's schema; a `level`
  that is neither `full` nor `dense`. As before, `null`, a `k` of 0 and an empty
  `level` stand for the default, and an empty list of `ids` is answered with
  "(nothing to deliver)". An unknown tool is reported before anything else.
- The MCP server answers a JSON-RPC batch, with one array of the responses. It
  ignored batches before.
- The MCP server reads and writes UTF-8 whatever the locale or the code page of
  the platform. A response that cannot be written as UTF-8, because a request
  held half of a surrogate pair, is written with JSON escapes.
- The MCP server no longer follows a symlink that takes the place of a file
  after its path was checked, on platforms that can refuse to.
- A call that fails because the audit log cannot be written no longer counts its
  nodes as delivered.
- A byte order mark at the start of a UTF-8 file no longer hides the first
  heading or tag, in `load`, the command and the server. It is dropped on
  reading, and `excerpt transpile`, `render` and `fmt` do not write it back.
- `validate` no longer raises `RecursionError` on a long chain of `requires`.
- Some input no longer takes seconds to minutes: a heading, a table row or the
  condition of an edge with a long run of spaces, a line with thousands of
  unfinished links, thousands of sections of the same name, and a request to
  the server with a very long path or thousands of unknown ids.
- In a session, a node sent only in part, at the `dense` level or cut by
  `passages`, is no longer replaced by a stub when a later node requires it.

## [0.1.0] - 2026-12-12

The first version on GitHub, under the project's former name: an MCP server, a
skill and a command-line tool.
