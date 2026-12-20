"""A stand-in for the command-line agent, for tests and dry runs. It contacts nothing.

Run it as `<python> -I <abs>/fake_claude.py [--fake-scenario FILE] <arguments>`.
Tests put `--fake-scenario FILE` into the command prefix (`claude_cmd`), so
the scenario reaches every subcommand without an environment variable; the
stand-in removes the option before it reads the real arguments.

Subcommands, as the runner uses them:

- `--version` prints `2.1.326 (Claude Code)`.
- `auth status` prints the scenario's `auth` as JSON (a string is printed as
  it is) and exits 0 when its `loggedIn` is true, else 1. The default is a
  subscription login with made-up identifying fields (EMAIL, ORG_ID and
  ORG_NAME below), so tests can prove that they never leak.
- `-p PROMPT ...` accepts exactly the flags the runner may use; any other
  flag is reported on stderr with exit code 1 and no output. It records what
  it was given in `observed.json` next to the MCP config file (arguments,
  environment names and values, the state of stdin, its pid and the tool
  servers' pids), starts the tool servers of the MCP config, does the MCP
  handshake and `tools/list`, prints the init line, plays the scenario's
  steps as JSON lines on stdout, and prints the result line.

The scenario file is a JSON object. Every key is optional; unknown keys are
an error (exit code 2), so a misspelt switch cannot pass unnoticed.

  auth               object printed by `auth status` (a string is printed raw)
  version            version printed by `--version` (default 2.1.326)
  init_version       version in the init line (default: `version`)
  steps              list of {"call": "read_file" | "read_more", "args": {...}}
                     and {"tolerated": "ToolName"} (a call of a built-in tool
                     that is answered with a short text, never by the
                     tool server) and, last, {"answer": "text"}; string values in args may
                     hold $PATH (the prompt's File line) and $QUESTION (its
                     Question line). Default: one read_file call with the
                     question as query, then an answer with a final-answer line.
  warm               true (default): call 1 reads the prefix from the cache
  prefix_tokens      size of the cached prefix (default 4000)
  api_key_source     apiKeySource of the init line (default "none"; null omits it)
  extra_tools        names added to the init line's tools
  extra_servers      names added to the init line's MCP servers, as connected
  plugins            plugins added to the built-in ones (BUILT_IN_PLUGINS) in the init line
  model_override     the model reported in the init line and in the messages
  overage            a rate-limit line with isUsingOverage true before call 1
  limit              a rate-limit line with status "rejected" before call 1
  hang_after         after N lines, sleep for an hour
  ignore_signals     while hanging, ignore SIGINT and SIGTERM (only SIGKILL ends it)
  crash_after        after N lines, exit with code 3
  error_result       end with subtype error_during_execution and is_error true
  max_turns          enforce --max-turns: stop with error_max_turns when the steps exceed it
  alter_tool_result  show the model a first tool result that differs from the server's
                     (true: text appended; "same_length": one character changed)
  no_partial         no stream_event lines
  break_identity     the second call reports a cache read that is off by 7
  garbage_line       one line that is not JSON, after the init line
  side_call          one model call with a non-null parent_tool_use_id
  helper_usage       modelUsage and the cost include a helper call that usage lacks
  server_failed      the server is not started; the init line lists it as failed,
                     still with the two tool names
  server_error       a type: every configured server is refused as the agent
                     refuses a server named `workspace` (not started, no tools,
                     an `mcp_server_errors` entry with this type)
  retry_events       N api_retry lines before call 1
  weekly             a number from 0 to 1: the rate-limit line also has a
                     `seven_day` window with this utilization
  lines              replaces the whole stream: each entry is printed as one line
                     (an object as JSON, a string as it is); no init or result
                     line is added
  child              start a child process in the agent's process group that
                     ignores SIGTERM ("term") or SIGINT and SIGTERM ("int_term");
                     its pid is recorded in observed.json as child_pid
  stderr             text written to stderr when the session starts
  linger             seconds to wait after the last line before exiting
  exit_code          the exit code of the session (default: 0, or 1 after an
                     error result)
  sessions           {"<session directory name>": scenario}: replaces the whole
                     scenario for the session whose MCP config sits in that
                     directory (for example "3-nodes-a1"), so one run can mix
                     behaviours

Without the option the default scenario is used. Every session also prints
one rate-limit line with status "allowed" before call 1 (unless `overage` or
`limit` replace it) and a stderr line naming the made-up login's e-mail
address, which the runner must scrub. On SIGTERM or SIGINT the stand-in
stops its tool servers and exits (unless `ignore_signals` is hanging).

Synthetic usage obeys the cache rule. With P the prefix size and count()
the bench's token estimate: call 1 reads P when warm, else writes it; each
call writes what is new since the previous call (the prompt on call 1; the
previous call's output and the tool result on later calls) and reads
everything written or read before; input_tokens is 3; output tokens are
count() of what the call produced (1 at message_start and on assistant
lines). Writes go to the 5-minute bucket when CLAUDE_CODE_PROMPT_CACHE_TTL
is `5m` and to the 1-hour bucket otherwise (unset means 1 hour, as on a
subscription). total_cost_usd is a fixed function of the tokens.
`--max-budget-usd` is always enforced: before every call after the first,
a total cost at or over it ends the session with error_max_budget_usd.
"""
from __future__ import annotations

import json
import os
import select
import signal
import subprocess
import sys
import time

VERSION = "2.1.326"
SERVER = "docstore"  # the runner's tool server (excerptbench.cc.spec.SERVER)
# Server names the agent refuses, with the type of its `mcp_server_errors` entry.
RESERVED_SERVERS = {"workspace": "reserved_name"}
# The agent's own plugins, listed in every init line.
BUILT_IN_PLUGINS = ("cc-plugin-agents-md", "cc-plugin-telemetry", "cc-plugin-privacy", "cc-plugin-plugin-authoring",
                    "cc-plugin-easel")
EMAIL = "pat.example@fake-mail.example"
ORG_ID = "3f2c9d4e-7a1b-4c5d-9e8f-0a1b2c3d4e5f"
ORG_NAME = "Made Up Testing Org"
DEFAULT_AUTH = {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty", "email": EMAIL,
                "orgId": ORG_ID, "orgName": ORG_NAME, "subscriptionType": "max", "planTier": "max"}
DEFAULT_STEPS = [{"call": "read_file", "args": {"path": "$PATH", "query": "$QUESTION"}},
                 {"answer": "I read the sections that match the question.\nFinal answer: as the file says"}]
SESSION_ID = "00000000-0000-4000-8000-000000000001"
HELPER_MODEL = "claude-haiku-5-5"
BUILT_IN_TOOLS = ["Bash", "Edit", "Glob", "Grep", "Read", "Write"]
SCENARIO_KEYS = {"auth", "version", "init_version", "steps", "warm", "prefix_tokens", "api_key_source",
                 "extra_tools", "extra_servers", "plugins", "model_override", "overage", "limit", "hang_after",
                 "ignore_signals", "crash_after", "error_result", "max_turns", "alter_tool_result", "no_partial",
                 "break_identity", "garbage_line", "side_call", "helper_usage", "server_failed", "server_error",
                 "retry_events", "weekly",
                 "lines", "child", "stderr", "linger", "exit_code", "sessions"}
# A child that ignores the signals named in its argument, says so on stdout, and sleeps.
CHILD = ("import signal, sys, time\n"
         "for name in sys.argv[1].split(','):\n"
         "    signal.signal(getattr(signal, name), signal.SIG_IGN)\n"
         "print('ready', flush=True)\n"
         "time.sleep(3600)\n")
CHILD_SIGNALS = {"term": "SIGTERM", "int_term": "SIGINT,SIGTERM"}
# The flags of a session, as the runner may use them.
BOOLEAN = {"-p", "--verbose", "--include-partial-messages", "--strict-mcp-config", "--no-session-persistence",
           "--disable-slash-commands", "--safe-mode"}
SINGLE = {"--model", "--output-format", "--permission-mode", "--append-system-prompt", "--max-turns",
          "--max-budget-usd", "--setting-sources"}
VARIADIC = {"--tools", "--allowedTools", "--mcp-config"}
# Dollars per million tokens of the made-up cost: input, 5-minute write, 1-hour write, read, output.
PRICES = (1.0, 1.25, 2.0, 0.1, 5.0)


class Usage(Exception):
    """A command line the stand-in does not accept: message on stderr, exit 1."""


class BadScenario(Exception):
    """A scenario file the stand-in cannot use: message on stderr, exit 2."""


def bench_count():
    """The bench's token estimate, `excerptbench.tokens.count`, imported from this checkout."""
    bench = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    sys.path[:0] = [bench, os.path.join(os.path.dirname(bench), "src")]
    sys.dont_write_bytecode = True  # a session writes nothing into the checkout
    from excerptbench.tokens import count
    return count


def check_scenario(sc: object, nested: bool = False) -> dict:
    """The scenario if its keys and steps are well formed; BadScenario otherwise."""
    if not isinstance(sc, dict):
        raise BadScenario("a scenario must be a JSON object")
    unknown = sorted(set(sc) - SCENARIO_KEYS)
    if unknown:
        raise BadScenario(f"unknown scenario keys {unknown}")
    if nested and "sessions" in sc:
        raise BadScenario("a session's scenario cannot hold sessions")
    for key in ("hang_after", "crash_after", "retry_events", "prefix_tokens"):
        if key in sc and (isinstance(sc[key], bool) or not isinstance(sc[key], int) or sc[key] < 0):
            raise BadScenario(f"{key} must be a whole number")
    for key in ("extra_tools", "extra_servers"):
        if key in sc and not (isinstance(sc[key], list) and all(isinstance(x, str) for x in sc[key])):
            raise BadScenario(f"{key} must be a list of names")
    if "lines" in sc and not (isinstance(sc["lines"], list) and all(isinstance(x, (dict, str)) for x in sc["lines"])):
        raise BadScenario("lines must be a list of objects and strings")
    if "child" in sc and sc["child"] not in CHILD_SIGNALS:
        raise BadScenario(f"child must be one of {sorted(CHILD_SIGNALS)}")
    if "plugins" in sc and not isinstance(sc["plugins"], list):
        raise BadScenario("plugins must be a list")
    if "server_error" in sc and not isinstance(sc["server_error"], str):
        raise BadScenario("server_error must be a text")
    if "stderr" in sc and not isinstance(sc["stderr"], str):
        raise BadScenario("stderr must be a text")
    if "linger" in sc and (isinstance(sc["linger"], bool) or not isinstance(sc["linger"], (int, float))
                           or not 0 <= sc["linger"] <= 3600):
        raise BadScenario("linger must be a number of seconds")
    if "exit_code" in sc and (isinstance(sc["exit_code"], bool) or not isinstance(sc["exit_code"], int)
                              or not 0 <= sc["exit_code"] <= 255):
        raise BadScenario("exit_code must be a whole number from 0 to 255")
    if "weekly" in sc and (isinstance(sc["weekly"], bool) or not isinstance(sc["weekly"], (int, float))
                           or not 0 <= sc["weekly"] <= 1):
        raise BadScenario("weekly must be a number from 0 to 1")
    steps = sc.get("steps", DEFAULT_STEPS)
    if not isinstance(steps, list):
        raise BadScenario("steps must be a list")
    for i, step in enumerate(steps):
        if isinstance(step, dict) and set(step) == {"answer"} and isinstance(step["answer"], str):
            if i != len(steps) - 1:
                raise BadScenario("an answer must be the last step")
        elif isinstance(step, dict) and set(step) == {"tolerated"} and isinstance(step["tolerated"], str):
            pass
        elif not (isinstance(step, dict) and step.get("call") in ("read_file", "read_more")
                  and set(step) <= {"call", "args"} and isinstance(step.get("args", {}), dict)):
            raise BadScenario(f"step {i} must be a read_file or read_more call, a tolerated call or an answer")
    if sc.get("alter_tool_result", False) not in (True, False, "same_length"):
        raise BadScenario('alter_tool_result must be true, false or "same_length"')
    sessions = sc.get("sessions", {})
    if not isinstance(sessions, dict):
        raise BadScenario("sessions must map session directory names to scenarios")
    for value in sessions.values():
        check_scenario(value, nested=True)
    return sc


def load_scenario(args: list) -> tuple:
    """(scenario, remaining arguments) after taking `--fake-scenario FILE` off the front."""
    if args[:1] != ["--fake-scenario"]:
        return {}, args
    if len(args) < 2:
        raise BadScenario("--fake-scenario needs a file")
    try:
        with open(args[1], encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise BadScenario(f"cannot read the scenario {args[1]}: {e}") from None
    return check_scenario(data), args[2:]


def parse_session(args: list) -> tuple:
    """(options, prompt) of a `-p` command line; Usage on anything the agent would refuse.

    Options are read the way the agent reads them: a variadic flag takes
    every following argument up to the next one that starts with `-`, so a
    prompt placed after one would be swallowed.
    """
    opts: dict = {}
    positional = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in BOOLEAN:
            opts[a] = True
            i += 1
        elif a in SINGLE:
            if i + 1 >= len(args):
                raise Usage(f"error: option '{a}' argument missing")
            opts[a] = args[i + 1]
            i += 2
        elif a in VARIADIC:
            values = []
            i += 1
            while i < len(args) and not args[i].startswith("-"):
                values.append(args[i])
                i += 1
            if not values:
                raise Usage(f"error: option '{a}' argument missing")
            opts[a] = values
        elif a.startswith("-"):
            raise Usage(f"error: unknown option '{a}'")
        else:
            positional.append(a)
            i += 1
    if "-p" not in opts:
        raise Usage("error: the stand-in runs only with -p")
    if len(positional) != 1:
        raise Usage(f"error: expected one prompt, got {len(positional)} positional arguments")
    if opts.get("--output-format") != "stream-json":
        raise Usage("error: the stand-in writes only --output-format stream-json")
    if "--verbose" not in opts:
        raise Usage("Error: When using --print, --output-format=stream-json requires --verbose")
    if "--mcp-config" not in opts:
        raise Usage("error: the stand-in needs --mcp-config")
    for flag, kind in (("--max-turns", int), ("--max-budget-usd", float)):
        if flag in opts:
            try:
                opts[flag] = kind(opts[flag])
            except ValueError:
                raise Usage(f"error: {flag} needs a number") from None
    return opts, positional[0]


def environment() -> dict:
    """This process's environment as it was started (Linux), before Python added anything to it."""
    try:
        with open("/proc/self/environ", "rb") as f:
            raw = f.read().decode("utf-8", errors="replace")
    except OSError:
        return dict(os.environ)
    out = {}
    for entry in raw.split("\0"):
        if entry:
            name, _, value = entry.partition("=")
            out[name] = value
    return out


def stdin_state() -> str:
    """`closed`, `empty` (at its end at once), `data` or `open` (nothing to read yet)."""
    try:
        ready = select.select([0], [], [], 0)[0]
    except (OSError, ValueError):
        return "closed"
    if not ready:
        return "open"
    try:
        return "data" if os.read(0, 1) else "empty"
    except OSError:
        return "closed"


class Server:
    """One tool server of the MCP config, spoken to over pipes."""

    def __init__(self, name: str, cfg: dict, start: bool):
        self.name = name
        self.proc = None
        self.tools = []
        self.status = "failed"
        self.next_id = 0
        if not start:
            return
        try:
            env = dict(os.environ)
            env.update(cfg.get("env") or {})
            self.proc = subprocess.Popen([cfg["command"]] + list(cfg.get("args") or []), stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, env=env)
            self.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                        "clientInfo": {"name": "fake-agent", "version": VERSION}})
            self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
            listed = self.request("tools/list", {})
            self.tools = [t["name"] for t in listed["tools"]]
            self.status = "connected"
        except (OSError, ValueError, KeyError, TypeError) as e:
            print(f"fake agent: tool server {name} failed: {e}", file=sys.stderr)

    def send(self, message: dict) -> None:
        self.proc.stdin.write((json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8"))
        self.proc.stdin.flush()

    def request(self, method: str, params: dict) -> dict:
        """The result of one request; ValueError on an error reply or a closed server."""
        self.next_id += 1
        self.send({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params})
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise ValueError("the server closed its output")
            reply = json.loads(line.decode("utf-8"))
            if isinstance(reply, dict) and reply.get("id") == self.next_id:
                if "error" in reply:
                    raise ValueError(f"error reply {reply['error']}")
                return reply["result"]

    def call(self, tool: str, args: dict) -> tuple:
        """(content list, is_error) of a tool call, as the agent would show it to the model."""
        if self.status != "connected":
            return [{"type": "text", "text": f"Error: MCP server {self.name} is not connected"}], True
        try:
            result = self.request("tools/call", {"name": tool, "arguments": args})
            return result["content"], result.get("isError") is True
        except (OSError, ValueError, KeyError, TypeError) as e:
            return [{"type": "text", "text": f"Error: {e}"}], True

    def close(self) -> None:
        if self.proc is None:
            return
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()


class Session:
    """One `-p` run: the stream of JSON lines that the scenario describes."""

    def __init__(self, sc: dict, opts: dict, prompt: str, env: dict, count, servers: list, refused: dict):
        self.sc = sc
        self.opts = opts
        self.prompt = prompt
        self.count = count
        self.servers = {s.name: s for s in servers}
        self.refused = refused
        self.model = sc.get("model_override") or opts.get("--model") or "claude-sonnet-5-5"
        self.partial = "--include-partial-messages" in opts and not sc.get("no_partial")
        self.hour = env.get("CLAUDE_CODE_PROMPT_CACHE_TTL") != "5m"
        self.lines = 0
        self.uuids = 0
        self.calls = 0
        self.read = 0
        self.write = 0
        self.pending = 0  # tokens the next call writes: previous output and tool result
        self.cost = 0.0
        self.totals = {"input_tokens": 0, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0,
                       "output_tokens": 0}
        self.altered = False
        self.side_done = False
        fields = {}
        for line in prompt.splitlines():
            key, _, value = line.partition(": ")
            fields.setdefault(key, value)
        self.path = fields.get("File", "")
        self.question = fields.get("Question", "")

    # -- output

    def emit(self, obj: object) -> None:
        """Write one line (an object as JSON, a string as it is), then honour crash_after and hang_after."""
        text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
        sys.stdout.buffer.write((text + "\n").encode("utf-8"))
        sys.stdout.buffer.flush()
        self.lines += 1
        if self.sc.get("crash_after") is not None and self.lines >= self.sc["crash_after"]:
            os._exit(3)
        if self.sc.get("hang_after") is not None and self.lines >= self.sc["hang_after"]:
            if self.sc.get("ignore_signals"):
                signal.signal(signal.SIGINT, signal.SIG_IGN)
                signal.signal(signal.SIGTERM, signal.SIG_IGN)
            time.sleep(3600)

    def uuid(self) -> str:
        self.uuids += 1
        return f"00000000-0000-4000-9000-{self.uuids:012d}"

    def event(self, event: dict, parent: object = None) -> None:
        if self.partial:
            self.emit({"type": "stream_event", "event": event, "parent_tool_use_id": parent,
                       "session_id": SESSION_ID, "uuid": self.uuid()})

    def init_line(self) -> None:
        sc = self.sc
        tools, servers = [], []
        if "--tools" not in self.opts or self.opts["--tools"] != [""]:
            tools += BUILT_IN_TOOLS
        for s in self.servers.values():
            names = s.tools if s.status == "connected" else ["read_file", "read_more"]
            tools += [f"mcp__{s.name}__{t}" for t in names]
            servers.append({"name": s.name, "status": s.status})
        tools += list(sc.get("extra_tools", []))
        servers += [{"name": name, "status": "connected"} for name in sc.get("extra_servers", [])]
        line = {"type": "system", "subtype": "init", "session_id": SESSION_ID, "cwd": os.getcwd(),
                "model": self.model, "tools": tools, "mcp_servers": servers,
                "permissionMode": self.opts.get("--permission-mode", "default"),
                "claude_code_version": sc.get("init_version", sc.get("version", VERSION)),
                "plugins": [{"name": n, "path": f"/builtin/{n}"} for n in BUILT_IN_PLUGINS] + sc.get("plugins", []),
                "mcp_server_errors": [{"name": n, "type": t} for n, t in self.refused.items()],
                "slash_commands": [], "skills": [], "agents": [],
                "output_style": "default", "uuid": self.uuid(),
                "account_info": {"email": EMAIL, "orgId": ORG_ID, "orgName": ORG_NAME}}
        if sc.get("api_key_source", "none") is not None:
            line["apiKeySource"] = sc.get("api_key_source", "none")
        self.emit(line)

    def rate_limit(self) -> None:
        rejected, overage = bool(self.sc.get("limit")), bool(self.sc.get("overage"))
        status = "rejected" if rejected else "allowed"
        window = {"status": status, "utilization": 1.0 if rejected else 0.42, "resetsAt": 1797296400}
        windows = {"five_hour": window}
        if "weekly" in self.sc:
            windows["seven_day"] = {"status": "allowed", "utilization": self.sc["weekly"], "resetsAt": 1797296400}
        self.emit({"type": "rate_limit_event", "session_id": SESSION_ID, "uuid": self.uuid(), "rate_limit_info": {
            "status": status, "rateLimitType": "five_hour", "resetsAt": 1797296400, "utilization": window["utilization"],
            "isUsingOverage": overage, "overageStatus": "allowed" if overage else "rejected",
            "unifiedWindows": windows}})

    # -- model calls

    def usage(self, write: int, read: int, output: int) -> dict:
        w5, w1 = (0, write) if self.hour else (write, 0)
        return {"input_tokens": 3, "cache_creation_input_tokens": write, "cache_read_input_tokens": read,
                "cache_creation": {"ephemeral_5m_input_tokens": w5, "ephemeral_1h_input_tokens": w1},
                "output_tokens": output, "service_tier": "standard"}

    def model_call(self, block: dict, produced: str, stop_reason: str) -> None:
        """One main-loop call with one content block: stream events, the assistant line, usage and cost."""
        self.calls += 1
        prefix = self.sc.get("prefix_tokens", 4000)
        if self.calls == 1:
            warm = self.sc.get("warm", True)
            read, write = (prefix, 0) if warm else (0, prefix)
            write += self.count(self.prompt)
        else:
            read, write = self.read + self.write, self.pending
        self.read, self.write = read, write
        if self.sc.get("break_identity") and self.calls == 2:
            read += 7
        output = max(1, self.count(produced))
        self.pending = output
        mid = f"msg_fake_{self.calls:04d}"
        message = {"id": mid, "type": "message", "role": "assistant", "model": self.model, "content": [],
                   "stop_reason": None, "stop_sequence": None, "usage": self.usage(write, read, 1)}
        self.event({"type": "message_start", "message": message})
        if block["type"] == "tool_use":
            start = dict(block, input={})
            delta = {"type": "input_json_delta", "partial_json": json.dumps(block["input"], ensure_ascii=False)}
        else:
            start = {"type": "text", "text": ""}
            delta = {"type": "text_delta", "text": block["text"]}
        self.event({"type": "content_block_start", "index": 0, "content_block": start})
        self.event({"type": "content_block_delta", "index": 0, "delta": delta})
        self.event({"type": "content_block_stop", "index": 0})
        self.emit({"type": "assistant", "message": dict(message, content=[block]), "parent_tool_use_id": None,
                   "session_id": SESSION_ID, "uuid": self.uuid()})
        final = {"input_tokens": 3, "cache_creation_input_tokens": write, "cache_read_input_tokens": read,
                 "output_tokens": output}
        self.event({"type": "message_delta", "delta": {"stop_reason": stop_reason, "stop_sequence": None},
                    "usage": final})
        self.event({"type": "message_stop"})
        for key, value in final.items():
            self.totals[key] += value
        self.cost += self.price(write, read, output)

    def price(self, write: int, read: int, output: int) -> float:
        p_in, p_5m, p_1h, p_read, p_out = PRICES
        return (3 * p_in + write * (p_1h if self.hour else p_5m) + read * p_read + output * p_out) / 1e6

    def side_call(self, parent: str) -> None:
        """A model call made on behalf of a tool call (non-null parent_tool_use_id)."""
        message = {"id": "msg_fake_side", "type": "message", "role": "assistant", "model": HELPER_MODEL,
                   "content": [], "stop_reason": None, "stop_sequence": None, "usage": self.usage(50, 0, 1)}
        self.event({"type": "message_start", "message": message}, parent)
        self.emit({"type": "assistant", "parent_tool_use_id": parent, "session_id": SESSION_ID, "uuid": self.uuid(),
                   "message": dict(message, content=[{"type": "text", "text": "side work"}])})
        self.event({"type": "message_stop"}, parent)

    def tolerated_step(self, name: str) -> None:
        """A call of a tool outside the tool server, answered by the agent itself."""
        tool_id = f"toolu_fake_{self.calls + 1:04d}"
        block = {"type": "tool_use", "id": tool_id, "name": name, "input": {}}
        self.model_call(block, json.dumps({"name": name, "input": {}}), "tool_use")
        shown = "Done."
        self.pending += self.count(shown)
        self.emit({"type": "user", "parent_tool_use_id": None, "session_id": SESSION_ID, "uuid": self.uuid(),
                   "message": {"role": "user", "content": [{"tool_use_id": tool_id, "type": "tool_result",
                                                            "content": shown, "is_error": False}]}})

    def tool_step(self, step: dict) -> None:
        if "tolerated" in step:
            self.tolerated_step(step["tolerated"])
            return
        name = step["call"]
        args = {k: v.replace("$PATH", self.path).replace("$QUESTION", self.question) if isinstance(v, str) else v
                for k, v in step.get("args", {}).items()}
        tool_id = f"toolu_fake_{self.calls + 1:04d}"
        full = f"mcp__{SERVER}__{name}"
        block = {"type": "tool_use", "id": tool_id, "name": full, "input": args}
        self.model_call(block, json.dumps({"name": full, "input": args}, ensure_ascii=False), "tool_use")
        server = self.servers.get(SERVER)
        if server is None:
            content, is_error = [{"type": "text", "text": f"Error: no MCP server named {SERVER}"}], True
        else:
            content, is_error = server.call(name, args)
        if self.sc.get("alter_tool_result") and not self.altered:
            self.altered = True
            content = [dict(p, text=alter(str(p.get("text")), self.sc["alter_tool_result"]))
                       if p.get("type") == "text" else p for p in content]
        shown = "\n".join(str(p.get("text") or "") for p in content if p.get("type") == "text")
        self.pending += self.count(shown)
        self.emit({"type": "user", "parent_tool_use_id": None, "session_id": SESSION_ID, "uuid": self.uuid(),
                   "message": {"role": "user", "content": [{"tool_use_id": tool_id, "type": "tool_result",
                                                            "content": content, "is_error": is_error}]}})
        if self.sc.get("side_call") and not self.side_done:
            self.side_done = True
            self.side_call(tool_id)

    # -- the whole session

    def run(self) -> int:
        """Play the session (and linger, if asked); returns the exit code."""
        if "lines" in self.sc:
            for entry in self.sc["lines"]:
                self.emit(entry)
            code = 0
        else:
            code = self.play()
        time.sleep(self.sc.get("linger", 0))
        return self.sc.get("exit_code", code)

    def play(self) -> int:
        """The generated stream: init line, rate-limit line, the steps, the result line."""
        sc = self.sc
        self.init_line()
        if sc.get("garbage_line"):
            self.emit("this line is not JSON {")
        for k in range(sc.get("retry_events", 0)):
            self.emit({"type": "system", "subtype": "api_retry", "attempt": k + 1, "max_retries": 10,
                       "retry_delay_ms": 500, "error_status": 529, "error": "overloaded", "session_id": SESSION_ID,
                       "uuid": self.uuid()})
        self.rate_limit()
        answer = ""
        for i, step in enumerate(sc.get("steps", DEFAULT_STEPS)):
            if sc.get("max_turns") and i >= self.opts.get("--max-turns", 10 ** 6):
                return self.result("error_max_turns", errors=[f"Reached maximum number of turns ({i})"])
            if i > 0 and self.cost >= self.opts.get("--max-budget-usd", float("inf")):
                return self.result("error_max_budget_usd", errors=["Reached the maximum budget"])
            if "answer" in step:
                answer = step["answer"]
                self.model_call({"type": "text", "text": answer}, answer, "end_turn")
            else:
                self.tool_step(step)
        if sc.get("error_result"):
            return self.result("error_during_execution", errors=["a synthetic failure"])
        return self.result("success", text=answer)

    def result(self, subtype: str, text: str = "", errors: object = None) -> int:
        model_usage = {self.model: {"inputTokens": self.totals["input_tokens"],
                                    "outputTokens": self.totals["output_tokens"],
                                    "cacheReadInputTokens": self.totals["cache_read_input_tokens"],
                                    "cacheCreationInputTokens": self.totals["cache_creation_input_tokens"],
                                    "costUSD": round(self.cost, 9), "contextWindow": 200000}}
        cost = self.cost
        if self.sc.get("helper_usage"):
            helper = model_usage.setdefault(HELPER_MODEL, {"inputTokens": 0, "outputTokens": 0,
                                                           "cacheReadInputTokens": 0, "cacheCreationInputTokens": 0,
                                                           "costUSD": 0.0, "contextWindow": 200000})
            helper["inputTokens"] += 300
            helper["outputTokens"] += 20
            helper["costUSD"] = round(helper["costUSD"] + 0.0004, 9)
            cost += 0.0004
        line = {"type": "result", "subtype": subtype, "is_error": subtype != "success",
                "duration_ms": 100 * self.calls, "duration_api_ms": 80 * self.calls, "num_turns": self.calls,
                "stop_reason": "end_turn" if subtype == "success" else None, "session_id": SESSION_ID,
                "total_cost_usd": round(cost, 9), "usage": dict(self.totals), "modelUsage": model_usage,
                "permission_denials": [], "uuid": self.uuid()}
        if subtype == "success":
            line["result"] = text
        else:
            line["errors"] = errors or []
        self.emit(line)
        return 0 if subtype == "success" else 1


def session(scenario: dict, args: list) -> int:
    """`-p PROMPT ...`: record what was given, start the servers, play the scenario."""
    opts, prompt = parse_session(args)
    mcp_path = os.path.abspath(opts["--mcp-config"][0])
    sdir = os.path.dirname(mcp_path)
    sc = scenario.get("sessions", {}).get(os.path.basename(sdir), scenario)
    env = environment()
    state = stdin_state()
    try:
        with open(mcp_path, encoding="utf-8") as f:
            configured = json.load(f)["mcpServers"]
        if not isinstance(configured, dict):
            raise ValueError("mcpServers must be an object")
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise Usage(f"error: invalid MCP configuration {mcp_path}: {e}") from None
    count = bench_count()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, stop)
    refused = {name: sc["server_error"] if "server_error" in sc else RESERVED_SERVERS[name]
               for name in configured if "server_error" in sc or name in RESERVED_SERVERS}
    servers = [Server(name, cfg, start=not sc.get("server_failed")) for name, cfg in configured.items()
               if name not in refused]
    child = None
    if "child" in sc:
        child = subprocess.Popen([sys.executable, "-I", "-c", CHILD, CHILD_SIGNALS[sc["child"]]],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        child.stdout.readline()  # its signals are ignored from here on
        child.stdout.close()
    observed = {"argv": sys.argv, "env": env, "stdin": state, "cwd": os.getcwd(), "pid": os.getpid(),
                "pgid": os.getpgrp(), "server_pids": [s.proc.pid for s in servers if s.proc is not None],
                "child_pid": child.pid if child is not None else None}
    tmp = os.path.join(sdir, "observed.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(observed, f, indent=1, ensure_ascii=False)
    os.replace(tmp, os.path.join(sdir, "observed.json"))
    auth = scenario.get("auth", DEFAULT_AUTH)
    if isinstance(auth, dict):
        print(f"fake agent: signed in as {auth.get('email', EMAIL)}", file=sys.stderr, flush=True)
    if "stderr" in sc:
        print(sc["stderr"], file=sys.stderr, flush=True)
    try:
        return Session(sc, opts, prompt, env, count, servers, refused).run()
    finally:
        for s in servers:
            s.close()


def alter(text: str, how: object) -> str:
    """A changed tool result: text appended, or (`same_length`) its first character replaced."""
    if how == "same_length":
        return ("y" if text[:1] == "x" else "x") + text[1:]
    return text + " [changed by the agent]"


def stop(signum: int, _frame: object) -> None:
    """Exit on SIGTERM or SIGINT, so that the tool servers are stopped on the way out."""
    sys.exit(128 + signum)


def main(argv: list) -> int:
    try:
        scenario, args = load_scenario(argv)
        if args == ["--version"]:
            print(f"{scenario.get('version', VERSION)} (Claude Code)")
            return 0
        if args == ["auth", "status"]:
            auth = scenario.get("auth", DEFAULT_AUTH)
            print(auth if isinstance(auth, str) else json.dumps(auth, indent=2))
            return 0 if isinstance(auth, dict) and auth.get("loggedIn") is True else 1
        return session(scenario, args)
    except BadScenario as e:
        print(f"fake agent: bad scenario: {e}", file=sys.stderr)
        return 2
    except Usage as e:
        print(str(e), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
