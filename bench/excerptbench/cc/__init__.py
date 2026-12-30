"""Sessions with the command-line agent: one agent process per session, on a subscription login.

Each question is asked twice in fresh sessions, once per arm (`whole`,
`nodes`), through the same two tools (`read_file`, `read_more`) that a small
stdio MCP server serves from `excerptbench.live.tools`. Modules: `spec` (names,
models, instructions and their variants, the run configuration), `command`
(argv, clean environment, MCP configuration), `serve` and `server` (the tool
server), `stream` (the agent's output stream: parser, redaction, live guard
decisions), `guard` (preflight checks), `score` (final answer and answer
F1), `plan` (plans and their checks), `journal` (append-only record with a
lock), `runner` (runs a plan), `report` (status, export, calibration),
`study` (the offline table, size strata and study plans), `forecast`
(parameters, predicted session costs and their manifest), `analyse` (the
study's measures), `picks` (what the same records say beyond the measures,
all of it chosen after the sessions ran), `review` (further numbers from the
same records, added after a review of the draft write-up), `fake_claude` (a
stand-in for the agent executable) and `cli`.

Protocol cc-2, the test of the plugin as installed, asks each question in up
to five arms: the two above, the agent with its own tools (`builtin`), the
same with the plugin (`plugin`), and the plugin's tools alone
(`plugin-only`). Its modules: `arms` (what sets each arm apart: command line,
environment, what its stream may show; the plugin's digest) and `received`
(how much of the file reached the model, measured on the text of the tool
results). Its plans are made by `plan.installed`.
"""
