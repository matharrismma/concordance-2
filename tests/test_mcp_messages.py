"""What the MCP door does with a message that is not well formed (2026-12-10). A batch of 4,000 tool listings was one request
to the rate limit and 280 MB to answer; a `params` that was a list, and a body nested past the parser's depth, each dropped
the connection with no answer."""
from __future__ import annotations

import json

import pytest

from concordance.config import EngineConfig
from concordance.mcp import http as mcp_http
from concordance.mcp import server

C = EngineConfig()
H = {"accept": "application/json"}


def post(body):
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    status, _, out = mcp_http.handle_http("POST", H, raw, C)
    return status, json.loads(out) if out else None


def ping(i):
    return {"jsonrpc": "2.0", "id": i, "method": "ping"}


def test_a_batch_is_answered_up_to_the_limit_and_refused_past_it():
    status, out = post([ping(i) for i in range(mcp_http.MAX_BATCH)])
    assert status == 200 and [m["id"] for m in out] == list(range(mcp_http.MAX_BATCH))
    status, out = post([ping(i) for i in range(mcp_http.MAX_BATCH + 1)])
    assert status == 400 and out["error"]["code"] == -32600


def test_a_body_nested_past_the_parser_is_told_so():
    status, out = post(b"[" * 120000)
    assert status == 400 and out["error"]["code"] == -32700


@pytest.mark.parametrize("method", ["initialize", "tools/list", "tools/call", 5, None, ["ping"]])
@pytest.mark.parametrize("params", [[1], "x", 5])
def test_params_that_are_not_an_object_are_refused(method, params):
    _, out = post({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    assert out["id"] == 1 and out["error"]["code"] == -32600


def call(params):
    return server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}, C)


@pytest.mark.parametrize("name", [5, ["verify"], {"a": 1}, None])
def test_a_tool_is_named_in_words(name):
    assert call({"name": name})["error"]["code"] == -32602


@pytest.mark.parametrize("arguments", [[1], "x", 7])
def test_a_tool_is_given_an_object(arguments):
    out = call({"name": "verify", "arguments": arguments})
    assert "error" in out or (out["result"]["isError"] and "INTERNAL_FAILURE" not in out["result"]["content"][0]["text"])
