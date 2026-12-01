"""Who answers a bot behind an HTTP proxy: the proxy, the TLS certificate, the server.

Standard library only, Python 3.11+, no bot token needed::

    python scripts/check_proxy.py https://api.example.test/bot/v1/self/get --proxy http://proxy:3128

It prints

1. the proxy's answer to ``CONNECT`` (status line and headers);
2. the TLS certificate presented through the tunnel — subject, issuer,
   validity, SHA-256 — and whether this machine's trust store accepts it;
3. one ``GET`` of the URL without a token: status, the headers that name the
   answering server or proxy (``Server``, ``Via``, ``X-Squid-Error``, …) and
   the start of the body.

If the certificate is issued by the proxy's own CA rather than by the server's
CA, the proxy decrypts the traffic: it can then answer HTTP requests itself,
for example with ``504 Gateway Timeout``. Compare the headers printed here with
the ``details`` of a ``VKTeamsHTTPError`` in the bot's log.

Without ``--proxy`` the server is contacted directly.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import os
import socket
import ssl
import sys
import tempfile
import time
from typing import Any
from urllib.parse import urlsplit

TELLING_HEADERS = (
    "server",
    "via",
    "x-squid-error",
    "x-cache",
    "x-cache-lookup",
    "proxy-agent",
    "content-type",
)
TIMEOUT = 15.0


def read_head(sock: socket.socket | ssl.SSLSocket) -> tuple[bytes, bytes]:
    """Status line and headers of an HTTP response, and what came after them."""
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = sock.recv(65536)
        if not chunk:
            break
        data += chunk
        if len(data) > 1 << 20:
            break
    head, _, rest = data.partition(b"\r\n\r\n")
    return head, rest


def print_head(head: bytes, *, only_telling: bool) -> None:
    lines = head.decode("iso-8859-1").split("\r\n")
    print(f"   {lines[0]}")
    for line in lines[1:]:
        name = line.split(":", 1)[0].strip().lower()
        if not only_telling or name in TELLING_HEADERS:
            print(f"   {line}")


def open_tunnel(proxy: str, host: str, port: int) -> socket.socket:
    parts = urlsplit(proxy)
    if parts.scheme != "http" or not parts.hostname:
        sys.exit(f"--proxy must be http://host:port, got {proxy!r}")
    print(f"1. CONNECT {host}:{port} via {parts.hostname}:{parts.port or 80}")
    started = time.monotonic()
    sock = socket.create_connection((parts.hostname, parts.port or 80), timeout=TIMEOUT)
    sock.sendall(f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n".encode("ascii"))
    head, _ = read_head(sock)
    print(f"   answered in {(time.monotonic() - started) * 1000:.0f} ms:")
    print_head(head, only_telling=False)
    status = head.split(b" ", 2)[1:2]
    if status != [b"200"]:
        sock.close()
        sys.exit("   the proxy did not open the tunnel")
    return sock


def connect(host: str, port: int, proxy: str | None) -> socket.socket:
    if proxy:
        return open_tunnel(proxy, host, port)
    print(f"1. direct connection to {host}:{port} (no --proxy)")
    return socket.create_connection((host, port), timeout=TIMEOUT)


def decode_certificate(der: bytes) -> dict[str, Any]:
    """Fields of a certificate that was not verified (CPython's own decoder)."""
    decode = getattr(ssl._ssl, "_test_decode_cert", None)  # type: ignore[attr-defined]
    if decode is None:
        return {}
    fd, path = tempfile.mkstemp(suffix=".pem")
    try:
        with os.fdopen(fd, "w", encoding="ascii") as fp:
            fp.write(ssl.DER_cert_to_PEM_cert(der))
        return decode(path)
    finally:
        with contextlib.suppress(OSError):
            os.remove(path)


def name(rdns: Any) -> str:
    return ", ".join(f"{key}={value}" for rdn in rdns or () for key, value in rdn)


def show_certificate(host: str, port: int, proxy: str | None) -> None:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # to see the certificate whoever issued it
    with connect(host, port, proxy) as raw, ctx.wrap_socket(raw, server_hostname=host) as tls:
        der = tls.getpeercert(binary_form=True) or b""
        print(f"2. TLS {tls.version()}, certificate presented for {host}:")
        info = decode_certificate(der)
        if info:
            print(f"   subject:  {name(info.get('subject'))}")
            print(f"   issuer:   {name(info.get('issuer'))}")
            print(f"   valid:    {info.get('notBefore')} to {info.get('notAfter')}")
        print(f"   SHA-256:  {hashlib.sha256(der).hexdigest()}")

    trusted = ssl.create_default_context()
    try:
        with (
            connect_quiet(host, port, proxy) as raw,
            trusted.wrap_socket(raw, server_hostname=host),
        ):
            print("   this machine's trust store accepts it")
    except ssl.SSLCertVerificationError as exc:
        print(f"   this machine's trust store does NOT accept it: {exc.verify_message}")


def connect_quiet(host: str, port: int, proxy: str | None) -> socket.socket:
    stdout = sys.stdout
    sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    try:
        return connect(host, port, proxy)
    finally:
        sys.stdout.close()
        sys.stdout = stdout


def request(host: str, port: int, path: str, proxy: str | None) -> None:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with connect_quiet(host, port, proxy) as raw, ctx.wrap_socket(raw, server_hostname=host) as tls:
        started = time.monotonic()
        tls.sendall(
            f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUser-Agent: vkworkspace-check-proxy\r\n"
            "Accept: */*\r\nConnection: close\r\n\r\n".encode("ascii")
        )
        head, rest = read_head(tls)
        with contextlib.suppress(OSError, TimeoutError):
            while len(rest) < 4096 and (chunk := tls.recv(4096)):
                rest += chunk
        print(f"3. GET {path} (no token) answered in {(time.monotonic() - started) * 1000:.0f} ms:")
        print_head(head, only_telling=True)
        body = " ".join(rest.decode("utf-8", "replace").split())
        if body:
            print(f"   body: {body[:300]!r}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("url", help="https://host[:port]/path — the request goes without a token")
    parser.add_argument("--proxy", help="http://host:port of the HTTP proxy the bot uses")
    args = parser.parse_args()
    parts = urlsplit(args.url)
    if parts.scheme != "https" or not parts.hostname:
        sys.exit("the URL must be https://…")
    host, port = parts.hostname, parts.port or 443
    path = parts.path or "/"
    show_certificate(host, port, args.proxy)
    request(host, port, path, args.proxy)


if __name__ == "__main__":
    main()
