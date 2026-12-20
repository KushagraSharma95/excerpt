"""Clients the runner talks to: the response and error shapes, and the real SDK adapter.

The runner sees only `Response` and `ApiError`, from the fake client or from
`AnthropicClient`. The `anthropic` package is imported in `build` only, so
importing this module needs nothing outside the standard library.
"""
from __future__ import annotations

import inspect
import os
import time
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Mapping, MutableMapping, Optional

API_URL = "https://api.anthropic.com"
KEY_ENV = "EXCERPTBENCH_ANTHROPIC_API_KEY"
SDK_MAJOR = 2  # the 2.x SDK sends anthropic-version 2026-10-21
TIMEOUT_S = 600.0
CONNECT_TIMEOUT_S = 10.0

# Error kinds, and what the runner does with them (see runner.py).
KINDS = ("auth", "billing", "spend_limit", "rate_limit", "overloaded", "bad_request", "server",
         "connection", "timeout")
SPEND_LIMIT_CODE = "enforced_spend_limit_reached"
# Connection failures that happen before a request is on the wire.
NOT_SENT = ("ConnectError", "ConnectTimeout", "PoolTimeout")


class ClientError(Exception):
    """The real client cannot be built; the message is one line for the user."""


@dataclass
class Response:
    """One Messages API response as the runner uses it.

    `content` holds the content blocks as plain JSON data, exactly as they are
    replayed in the next request; `usage` is the raw usage object.
    """

    content: List[Dict[str, Any]]
    stop_reason: Optional[str]
    usage: Dict[str, Any]
    request_id: Optional[str] = None
    model: Optional[str] = None


class ApiError(Exception):
    """A request that did not produce a response.

    `kind` is one of KINDS. `sent` is False only when the request certainly
    never reached the server; otherwise it may have been billed.
    """

    def __init__(self, kind: str, message: str, status: Optional[int] = None,
                 retry_after: Optional[float] = None, request_id: Optional[str] = None,
                 sent: bool = True, code: Optional[str] = None):
        super().__init__(message)
        if kind not in KINDS:
            raise ValueError(f"unknown error kind {kind!r}")
        self.kind = kind
        self.message = message
        self.status = status
        self.retry_after = retry_after
        self.request_id = request_id
        self.sent = sent
        self.code = code


def kind_of_status(status: int, code: Optional[str]) -> str:
    """The error kind of an HTTP error status."""
    if status == 429 and code == SPEND_LIMIT_CODE:
        return "spend_limit"
    if status in (401, 403):
        return "auth"
    if status == 402:
        return "billing"
    if status == 429:
        return "rate_limit"
    if status == 529:
        return "overloaded"
    if status in (408, 409) or status >= 500:
        return "server"
    return "bad_request"


def retry_after(headers: Mapping[str, str], now: Optional[float] = None) -> Optional[float]:
    """Seconds to wait from `retry-after-ms` or `retry-after` (seconds or an HTTP date)."""
    ms = headers.get("retry-after-ms")
    if ms is not None:
        try:
            return max(0.0, float(ms) / 1000.0)
        except ValueError:
            pass
    value = headers.get("retry-after")
    if value is None:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(value).timestamp()
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    return max(0.0, when - (time.time() if now is None else now))


def purge_environment(environ: MutableMapping[str, str]) -> List[str]:
    """Remove every ANTHROPIC_* variable, so that nothing of another session reaches the SDK."""
    names = sorted(n for n in environ if n.startswith("ANTHROPIC_"))
    for n in names:
        del environ[n]
    return names


class AnthropicClient:
    """The real client: the SDK's Messages API with retries off (the runner retries)."""

    def __init__(self, sdk: Any, module: Any, base_url: str, key_env: str):
        self.sdk = sdk
        self.module = module
        self.base_url = base_url
        self.key_env = key_env
        self.name = f"anthropic {module.__version__}"
        headers = getattr(sdk, "default_headers", {}) or {}
        self.api_version = headers.get("anthropic-version")

    def create(self, **request: Any) -> Response:
        try:
            message = self.sdk.messages.create(**request)
        except Exception as e:  # mapped below; anything else is a bug and propagates
            raise self._error(e) from e
        data = message.to_dict(mode="json")
        content = data.get("content")
        usage = data.get("usage")
        if not isinstance(content, list) or not isinstance(usage, dict):
            raise ApiError("server", "response without content or usage", sent=True,
                           request_id=getattr(message, "_request_id", None))
        return Response(content, data.get("stop_reason"), usage,
                        getattr(message, "_request_id", None), data.get("model"))

    def count_tokens(self, **request: Any) -> int:
        try:
            result = self.sdk.messages.count_tokens(**request)
        except Exception as e:
            raise self._error(e) from e
        return int(result.input_tokens)

    def _error(self, e: Exception) -> Exception:
        m = self.module
        if isinstance(e, m.APIStatusError):
            code = getattr(e, "error_code", None)
            headers = e.response.headers if getattr(e, "response", None) is not None else {}
            return ApiError(kind_of_status(e.status_code, code), _one_line(e), e.status_code,
                            retry_after(headers), getattr(e, "request_id", None), True, code)
        if isinstance(e, m.APIConnectionError):  # includes APITimeoutError
            cause = type(e.__cause__).__name__ if e.__cause__ is not None else ""
            sent = cause not in NOT_SENT
            kind = "timeout" if isinstance(e, m.APITimeoutError) else "connection"
            return ApiError(kind, f"{_one_line(e)} ({cause or 'no cause'})", sent=sent)
        return e


def _one_line(e: Exception) -> str:
    return " ".join(str(e).split())[:500]


def build(key_env: str = KEY_ENV, base_url: Optional[str] = None,
          environ: Optional[MutableMapping[str, str]] = None, http_client: Any = None) -> AnthropicClient:
    """The real client, or ClientError with a one-line reason.

    Reads the key from `key_env`, then removes every ANTHROPIC_* variable from
    the environment, and passes the key and base URL to the SDK explicitly.
    """
    environ = os.environ if environ is None else environ
    try:
        import anthropic  # the optional dependency, imported only here
    except ImportError:
        raise ClientError("the anthropic SDK is not installed (pip install 'anthropic>=2')") from None
    version = getattr(anthropic, "__version__", "0")
    try:
        major = int(version.split(".")[0])
    except ValueError:
        major = 0
    if major < SDK_MAJOR:
        raise ClientError(f"anthropic {version} is too old; version {SDK_MAJOR} or later is needed")
    key = environ.get(key_env)
    if not key:
        raise ClientError(f"no API key: the environment variable {key_env} is not set")
    purge_environment(environ)
    url = base_url or API_URL
    kwargs: Dict[str, Any] = dict(api_key=key, base_url=url, max_retries=0,
                                  timeout=anthropic.Timeout(TIMEOUT_S, connect=CONNECT_TIMEOUT_S))
    if "open_telemetry" in inspect.signature(anthropic.Anthropic.__init__).parameters:
        kwargs["open_telemetry"] = False
    if http_client is not None:
        kwargs["http_client"] = http_client
    sdk = anthropic.Anthropic(**kwargs)
    return AnthropicClient(sdk, anthropic, url, key_env)
