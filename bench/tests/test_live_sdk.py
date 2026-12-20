"""The real adapter through the real SDK, against a stub Messages API on the loopback interface.

Skipped when the `anthropic` SDK is not installed. The stub answers from a
FakeClient, so a whole run (prepare with API counts, then run) goes through
the SDK exactly as it would against the API, and the test sees every byte the
SDK sent.
"""
from __future__ import annotations

import json
import shutil
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from test_live_support import QASPER_TRAIN, block, filler, of, records

from conftest import write_data
from excerptbench import datasets
from excerptbench.live import cli
from excerptbench.live import client as client_mod
from excerptbench.live import prepare as prep
from excerptbench.live import spec as specs
from excerptbench.live.client import ApiError, ClientError
from excerptbench.live.fake import FakeClient, FakeClock
from excerptbench.live.runner import Runner

anthropic = pytest.importorskip("anthropic")

STUDY_KEY = "sk-study-key-for-the-stub-0001"
KEY_ENV = "EXCERPTBENCH_TEST_STUDY_KEY"
# What the surrounding tool's session might have in the environment: none of it may be used.
FOREIGN = {
    "ANTHROPIC_BASE_URL": "http://127.0.0.1:9/foreign-base-url",
    "ANTHROPIC_AUTH_TOKEN": "foreign-auth-token-0002",
    "ANTHROPIC_API_KEY": "sk-foreign-api-key-0003",
    "ANTHROPIC_CUSTOM_HEADERS": "x-foreign-header: foreign-value-0004",
    "ANTHROPIC_PROFILE": "foreign-profile",
}
PROXIES = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")
REQUEST_KEYS = {"model", "max_tokens", "system", "tools", "messages", "cache_control", "output_config"}


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):  # a client that gave up (the timeout test)
        pass


class Stub:
    """A loopback HTTP server that answers like the Messages API, from a FakeClient.

    `script` holds special answers for the next requests: (status, headers, body),
    "close" (drop the connection without an answer) or ("sleep", seconds).
    """

    def __init__(self, fake):
        self.fake = fake
        self.received = []
        self.sent = []
        self.script = []
        self.lock = threading.Lock()
        stub = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("content-length") or 0))
                with stub.lock:
                    stub.received.append({"path": self.path, "raw": raw, "body": json.loads(raw),
                                          "headers": [(k.lower(), v) for k, v in self.headers.items()]})
                    action = stub.script.pop(0) if stub.script else None
                if action == "close":
                    self.close_connection = True
                    return
                if isinstance(action, tuple) and action[0] == "sleep":
                    time.sleep(action[1])
                    action = None
                status, headers, payload = action or stub.answer(self.path, json.loads(raw))
                data = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                for k, v in headers.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(data)

        self.server = _Server(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True)
        self.thread.start()

    def answer(self, path, body):
        n = len(self.received)
        try:
            if path == "/v1/messages/count_tokens":
                return 200, {"request-id": f"req_count_{n}"}, {"input_tokens": self.fake.count_tokens(**body)}
            if path == "/v1/messages":
                r = self.fake.create(**body)
                payload = {"id": f"msg_{n}", "type": "message", "role": "assistant", "model": body["model"],
                           "content": r.content, "stop_reason": r.stop_reason, "stop_sequence": None,
                           "usage": r.usage}
                self.sent.append(payload)
                return 200, {"request-id": f"req_stub_{n}"}, payload
        except ApiError as e:
            return e.status or 500, {}, {"type": "error", "error": {"type": "invalid_request_error",
                                                                    "message": e.message}}
        return 404, {}, {"type": "error", "error": {"type": "not_found_error", "message": path}}

    def messages(self):
        return [r for r in self.received if r["path"] == "/v1/messages"]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def env(monkeypatch, loopback_only):
    """The study key under its own name, and foreign credentials that must not be used."""
    for name in PROXIES:
        monkeypatch.delenv(name, raising=False)
    for name in list(__import__("os").environ):
        if name.startswith("ANTHROPIC_"):
            monkeypatch.delenv(name)
    for name, value in FOREIGN.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv(KEY_ENV, STUDY_KEY)
    return monkeypatch


@pytest.fixture
def stub():
    s = Stub(FakeClient(clock=FakeClock()))
    yield s
    s.close()


def _assert_credentials(stub, version):
    """Every request carried the study key in one header, and nothing foreign."""
    assert stub.received
    for r in stub.received:
        names = [k for k, _ in r["headers"]]
        headers = dict(r["headers"])
        assert names.count("authorization") == 1 and headers["authorization"] == f"Bearer {STUDY_KEY}"
        assert "x-api-key" not in headers and "anthropic-beta" not in headers
        assert "x-foreign-header" not in headers
        assert headers["anthropic-version"] == version
        assert headers["x-stainless-retry-count"] == "0"
        everything = json.dumps(r["headers"]) + r["raw"].decode("utf-8")
        for value in FOREIGN.values():
            assert value not in everything
        assert r["path"] in ("/v1/messages", "/v1/messages/count_tokens")


def _build(stub, **kw):
    return client_mod.build(KEY_ENV, stub.url, **kw)


def test_a_whole_run_through_the_sdk(tmp_path, env, stub):
    import os

    data = write_data(tmp_path / "data")
    spec = specs.RunSpec("sdk", "test", (block(corpora=(QASPER_TRAIN,), later=1),))
    adapter = _build(stub)
    # the environment of the surrounding session is gone; the key was read first
    assert not [n for n in os.environ if n.startswith("ANTHROPIC_")]
    assert adapter.base_url == stub.url and adapter.api_version == anthropic._constants.ANTHROPIC_API_VERSION
    assert adapter.name == f"anthropic {anthropic.__version__}"
    marker = prep.prepare(spec, data, tmp_path / "a", filler(), "api", client=adapter)
    assert marker["counts"] == "api" and marker["count_calls"] == len(stub.received) > 10
    run = prep.load(tmp_path / "a")
    lines = []
    clock = stub.fake.clock
    r = Runner(run, adapter, 10.0, workers=1, clock=clock, out=lines.append, pulse_thread=False)
    assert r.run() == 0
    _assert_credentials(stub, adapter.api_version)
    recs = records(run.run_dir)
    start = of(recs, "run_start")[0]
    assert (start.client, start.base_url, start.api_version, start.counts) == \
        (adapter.name, stub.url, adapter.api_version, "api")
    assert [e.status for e in of(recs, "session_end")] == ["ok"] * 4

    sent = stub.messages()
    bodies = [m["body"] for m in sent]
    warmups = [b for b in bodies if b["max_tokens"] == 0]
    assert len(warmups) == 3  # read, grep and index families
    for b in warmups:
        assert set(b) == REQUEST_KEYS - {"cache_control"}
    lookups = [b for b in bodies if b["max_tokens"] != 0]
    for b in lookups:
        assert set(b) == REQUEST_KEYS
        assert b["cache_control"] == {"type": "ephemeral"} and b["output_config"] == {"effort": "medium"}
        assert b["max_tokens"] == 8192 and b["model"] == "claude-haiku-5-5"
        assert [blk.get("cache_control") for blk in b["system"]] == [None, {"type": "ephemeral"}]
        assert "thinking" not in b and "fallbacks" not in b and "stream" not in b
    # usage was parsed whole, breakdown included, in order
    calls = of(recs, "call")
    assert [c.usage for c in calls] == [p["usage"] for p in stub.sent]
    assert all(set(c.usage["cache_creation"]) == {"ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens"}
               for c in calls)
    assert [c.request_id for c in calls] == [f"req_stub_{i}" for i in
                                              [n for n, x in enumerate(stub.received, 1)
                                               if x["path"] == "/v1/messages"]]
    # each request replays the previous response of its session unchanged, thinking included
    pairs = 0
    for prev in range(len(sent) - 1):
        a, b = bodies[prev], bodies[prev + 1]
        if b["max_tokens"] and a["max_tokens"] and len(b["messages"]) > len(a["messages"]):
            assert b["messages"][:len(a["messages"])] == a["messages"]
            assert b["messages"][len(a["messages"])] == {"role": "assistant",
                                                         "content": stub.sent[prev]["content"]}
            assert any(blk["type"] == "thinking" for blk in b["messages"][len(a["messages"])]["content"])
            pairs += 1
    assert pairs == len(lookups) - 4  # every call but the first of each session

    # the SDK sent exactly what the runner built: the same run against the fake client directly
    direct = FakeClient(clock=FakeClock())
    prep.prepare(spec, data, tmp_path / "b", filler(), "api", client=direct)
    for name in prep.FILES:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    assert [c for c in direct.counted] == [x["body"] for x in stub.received[:len(direct.counted)]]
    r2 = Runner(prep.load(tmp_path / "b"), direct, 10.0, workers=1, clock=direct.clock,
                out=lambda s: None, pulse_thread=False)
    assert r2.run() == 0
    assert direct.requests == bodies


@pytest.mark.parametrize("status,headers,error,kind,after,code", [
    (429, {"retry-after": "7"}, "rate_limit_error", "rate_limit", 7.0, None),
    (429, {"retry-after-ms": "1500", "retry-after": "9"}, "rate_limit_error", "rate_limit", 1.5, None),
    (429, {}, "rate_limit_error", "spend_limit", None, "enforced_spend_limit_reached"),
    (529, {}, "overloaded_error", "overloaded", None, None),
    (401, {}, "authentication_error", "auth", None, None),
    (403, {}, "permission_error", "auth", None, None),
    (402, {}, "billing_error", "billing", None, None),
    (400, {}, "invalid_request_error", "bad_request", None, None),
    (413, {}, "request_too_large", "bad_request", None, None),
    (500, {}, "api_error", "server", None, None),
])
def test_error_statuses_through_the_sdk(env, stub, status, headers, error, kind, after, code):
    body = {"type": "error", "error": {"type": error, "message": f"stub {error}"}}
    if code:
        body["error"]["details"] = {"error_code": code}
    stub.script.append((status, {**headers, "request-id": "req_err_1"}, body))
    adapter = _build(stub)
    request = {"model": "claude-haiku-5-5", "max_tokens": 16, "messages": [{"role": "user", "content": "hi"}]}
    with pytest.raises(ApiError) as e:
        adapter.create(**request)
    err = e.value
    assert (err.kind, err.status, err.retry_after, err.code, err.sent) == (kind, status, after, code, True)
    assert err.request_id == "req_err_1" and f"stub {error}" in err.message
    assert len(stub.received) == 1  # the SDK did not retry on its own
    _assert_credentials(stub, adapter.api_version)


def test_transport_failures_through_the_sdk(env, stub, monkeypatch):
    request = {"model": "claude-haiku-5-5", "max_tokens": 16, "messages": [{"role": "user", "content": "hi"}]}
    adapter = _build(stub)
    stub.script.append("close")  # the server took the request and dropped the connection
    with pytest.raises(ApiError) as e:
        adapter.create(**request)
    assert (e.value.kind, e.value.sent) == ("connection", True) and len(stub.received) == 1
    # nothing listens on this port: the request never left
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    refused = client_mod.build(KEY_ENV, f"http://127.0.0.1:{port}")
    with pytest.raises(ApiError) as e:
        refused.create(**request)
    assert (e.value.kind, e.value.sent) == ("connection", False) and "ConnectError" in e.value.message
    # a read timeout: sent, and maybe billed
    monkeypatch.setattr(client_mod, "TIMEOUT_S", 0.3)
    slow = _build(stub)
    stub.script.append(("sleep", 1.0))
    with pytest.raises(ApiError) as e:
        slow.create(**request)
    assert (e.value.kind, e.value.sent) == ("timeout", True)
    # count_tokens errors map the same way
    stub.script.append((529, {}, {"type": "error", "error": {"type": "overloaded_error", "message": "x"}}))
    with pytest.raises(ApiError) as e:
        adapter.count_tokens(model="claude-haiku-5-5", messages=[{"role": "user", "content": "hi"}])
    assert e.value.kind == "overloaded"
    assert adapter.count_tokens(model="claude-haiku-5-5", messages=[{"role": "user", "content": "hi"}]) == 1


def test_build_needs_the_key_and_prints_only_its_name(tmp_path, env, stub, monkeypatch, capsys):
    monkeypatch.delenv(KEY_ENV)
    with pytest.raises(ClientError, match=f"the environment variable {KEY_ENV} is not set"):
        _build(stub)
    assert "ANTHROPIC_AUTH_TOKEN" in __import__("os").environ  # nothing purged before the key was found
    monkeypatch.setenv(KEY_ENV, STUDY_KEY)
    data = write_data(tmp_path / "data")
    spec = specs.RunSpec("sdk", "test", (block(corpora=(QASPER_TRAIN,), arms=("whole",), later=0),))
    (tmp_path / "spec.json").write_text(spec.to_json(), encoding="utf-8")
    monkeypatch.setattr(datasets, "load_filler", lambda root: filler(), raising=False)
    out = []
    code = cli.main(["prepare", "--spec", str(tmp_path / "spec.json"), "--data", str(data),
                     "--run", str(tmp_path / "run"), "--counts", "api", "--key-env", KEY_ENV,
                     "--base-url", stub.url], out=out.append)
    assert code == 0
    text = "\n".join(out) + capsys.readouterr().out
    assert f"key from ${KEY_ENV}" in text and stub.url in text and STUDY_KEY not in text
    monkeypatch.setenv(KEY_ENV, STUDY_KEY)
    code = cli.main(["run", "--run", str(tmp_path / "run"), "--max-usd", "1", "--key-env", KEY_ENV,
                     "--base-url", stub.url, "--workers", "1"], out=out.append)
    assert code == 0 and STUDY_KEY not in "\n".join(out)
    assert STUDY_KEY not in (tmp_path / "run" / "journal.jsonl").read_text(encoding="utf-8")
    _assert_credentials(stub, anthropic._constants.ANTHROPIC_API_VERSION)
    shutil.rmtree(tmp_path / "run")
