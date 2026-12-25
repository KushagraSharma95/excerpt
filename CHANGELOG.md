# Changelog

The format is that of [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
What a version number promises is in [docs/api.md](docs/api.md#stability).

## [0.2.0] - Unreleased

### Added

- A documented Python API: `load`, `loads`, `search`, `index`, `resolve` and
  `read`. `read` is provisional. The reference is `docs/api.md`.
- `Session`, which remembers the nodes it has sent and replaces a required node
  that was sent before with a one-line stub.
- Argument checks: a wrong type raises `TypeError` and a value that is not
  allowed `ValueError`, with the parameter and the value in the message.
- A typing marker (`py.typed`), so that type checkers use the annotations.
- Packaging for PyPI: classifiers, project links, the license as an SPDX
  expression with the `LICENSE` and `NOTICE` files, and workflows that test and
  publish. The version is read from the package, and a test keeps the plugin
  manifest and this changelog in step with it.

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
- The MCP server no longer stops on a request it cannot use. An argument of a
  wrong type, outside the limits of the tool's schema or not among its choices
  gives a tool error that names it, malformed parameters give the JSON-RPC
  error -32602, and any other failure -32603. Numbers written as strings and
  numbers outside the limits, which were accepted before, are now errors.
- A byte order mark at the start of a UTF-8 file no longer hides the first
  heading or tag, in `load`, the command and the server.
- `validate` no longer raises `RecursionError` on a long chain of `requires`.
- A heading with a long run of spaces, and a document with thousands of
  sections of the same name, no longer take seconds to minutes to load.
- In a session, a node sent only in part, at the `dense` level or cut by
  `passages`, is no longer replaced by a stub when a later node requires it.

## [0.1.0] - 2026-12-12

The first version on GitHub, under the project's former name: an MCP server, a
skill and a command-line tool.
