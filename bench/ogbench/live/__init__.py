"""The live study: paid agent sessions against the Messages API, metered and journaled.

Modules: `spec` (run specifications and presets), `prompts` (the fixed
text), `tools` (the arms' tools), `prepare` (sampling, filler cut, token
counts), `plan` (a dry run from the cost model), `meter` (pricing and the
spend cap), `journal` (the record of a run), `session` (one session),
`runner` (workers, cache discipline, retries, resume), `client` (the real
SDK adapter), `fake` (a deterministic stand-in for the API) and `cli`.
Nothing here imports the `anthropic` package except `client.build`.
"""
