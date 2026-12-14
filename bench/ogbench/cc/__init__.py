"""Sessions with the command-line agent: one agent process per session, on a subscription login.

Each question is asked twice in fresh sessions, once per arm (`whole`,
`nodes`), through the same two tools (`read_file`, `read_more`) that a small
stdio MCP server serves from `ogbench.live.tools`. Modules: `spec` (names,
models, instructions, the run configuration), `command` (argv, clean
environment, MCP configuration), `serve` and `server` (the tool server),
`stream` (the agent's output stream: parser, redaction, live guard
decisions), `guard` (preflight checks), `score` (final answer and answer
F1), `plan` (the trial plan), `journal` (append-only record with a lock),
`runner` (runs a plan), `report` (status, export, calibration),
`fake_claude` (a stand-in for the agent executable) and `cli`.
"""
