"""Ask an address somebody else chose, and never one inside the machine that asks.

A dropped link, a caller's model and a browser's push endpoint are addresses from outside. Checking the name and then
opening the URL looks the name up twice, and its owner can answer the second time with 127.0.0.1. Here the connection goes
to an address that was itself checked (2026-12-10). Only http and https are spoken, and a redirect is never followed: it
is another address from outside, for the caller to check.
"""
from __future__ import annotations

import http.client
import ipaddress
import socket
import urllib.request
from typing import List, Optional, Tuple


def public_addresses(host: str) -> Tuple[List[str], str]:
    """(the addresses the name resolves to, "") or ([], why not). One private answer refuses the whole host: a
    round-robin that sometimes points inside is still a way inside."""
    try:
        infos = socket.getaddrinfo(host, None, 0, socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        return [], f"cannot resolve {host}: {exc}"
    found: List[str] = []
    for info in infos:
        addr = str(info[4][0])
        try:
            ip = ipaddress.ip_address(addr.split("%")[0])
        except ValueError:
            return [], f"unreadable address for {host}"
        if not ip.is_global or ip.is_multicast:
            return [], (f"{host} resolves to {ip}, which is not on the public internet — a link "
                        f"drop may not be used to reach inside the machine that fetches it")
        found.append(addr)
    return found, "" if found else f"cannot resolve {host}"


def _connect(address, timeout=None, source_address=None) -> socket.socket:
    host, port = address
    found, why = public_addresses(host)
    refused: OSError = OSError(why)
    for ip in found:
        try:
            return socket.create_connection((ip, port), timeout, source_address)
        except OSError as exc:
            refused = exc
    raise refused


def _checked(connection):
    def make(*args, **kwargs):
        c = connection(*args, **kwargs)
        c._create_connection = _connect       # what connect() calls; TLS still names and checks the host
        return c
    return make


class _Http(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_checked(http.client.HTTPConnection), req)


class _Https(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_checked(http.client.HTTPSConnection), req)


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def opener(redirects: Optional[urllib.request.HTTPRedirectHandler] = None) -> urllib.request.OpenerDirector:
    """An opener that speaks http and https, to public addresses, and nothing else: no file:, no ftp:, no proxy."""
    o = urllib.request.OpenerDirector()
    for h in (_Http(), _Https(), redirects or _Stay(), urllib.request.HTTPErrorProcessor(),
              urllib.request.HTTPDefaultErrorHandler(), urllib.request.UnknownHandler()):
        o.add_handler(h)
    return o
