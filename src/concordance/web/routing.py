"""A request, a reply, and the one table from an address to the function that answers it."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Tuple

from ..config import EngineConfig

Response = Tuple[int, Dict[str, Any]]


@dataclass(frozen=True, slots=True)
class Request:
    """What a handler is given. `body` is the parsed JSON of a POST, or None."""
    method: str
    path: str
    query: Dict[str, str]
    body: Any
    config: EngineConfig
    session_gate_open: bool = False      # the person's own seeking has opened the Gate in this conversation
    operator: bool = False               # decided from the real socket peer and the keep token, for operator-only routes

    @property
    def surface(self) -> str:
        return self.config.surface


TABLE: Dict[Tuple[str, str], Callable[[Request], Response]] = {}


def route(method: str, *paths: str):
    """Answer `method` at each of `paths` with the function below. An address is answered in one place."""
    def keep(fn: Callable[[Request], Response]) -> Callable[[Request], Response]:
        for path in paths:
            if (method, path) in TABLE:
                raise ValueError(f"{method} {path} is answered twice: {TABLE[method, path].__name__} and {fn.__name__}")
            TABLE[method, path] = fn
        return fn
    return keep


def methods_for(path: str) -> Tuple[str, ...]:
    return tuple(sorted(m for m, p in TABLE if p == path))


def ok(payload: Dict[str, Any]) -> Response:
    return 200, payload


# Stable, machine-readable error codes so an agent branches on a CODE, not on prose (agent/bot audit F4, 2026-09-24).
# Every err carries one: the HTTP status's own, or a more specific code passed at the call site (OPERATOR_ONLY,
# SIGNATURE_REQUIRED).
_CODE_BY_STATUS = {
    400: "BAD_REQUEST", 401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED", 409: "CONFLICT", 413: "TOO_LARGE", 422: "UNPROCESSABLE",
    429: "RATE_LIMITED", 500: "SERVER_ERROR", 501: "NOT_IMPLEMENTED", 503: "UNAVAILABLE",
}


def err(status: int, msg: str, code: str = "") -> Response:
    return status, {"error": msg, "code": code or _CODE_BY_STATUS.get(status, "ERROR")}
