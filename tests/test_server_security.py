"""BotServer: safe by default, limits on requests, an honest /health."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import pytest

from vkworkspace import Dispatcher
from vkworkspace.server import BotServer

TOKEN = "001.0123456789.0123456789:1000000001"


class _Writer:
    def __init__(self) -> None:
        self.data = b""
        self.closed = False

    def write(self, data: bytes) -> None:
        self.data += data

    async def drain(self) -> None:
        return None

    def close(self) -> None:
        self.closed = True

    async def wait_closed(self) -> None:
        return None

    @property
    def status(self) -> int:
        return int(self.data.split(b" ", 2)[1])

    @property
    def body(self) -> dict[str, Any]:
        return json.loads(self.data.split(b"\r\n\r\n", 1)[1])


async def _ask(server: BotServer, raw: bytes, eof: bool = True) -> _Writer:
    reader = asyncio.StreamReader()
    reader.feed_data(raw)
    if eof:
        reader.feed_eof()
    writer = _Writer()
    await server._handle_connection(reader, writer)  # type: ignore[arg-type]
    return writer


def _post(path: str, body: bytes, headers: str = "") -> bytes:
    return f"POST {path} HTTP/1.1\r\nContent-Length: {len(body)}\r\n{headers}\r\n".encode() + body


def _server(**kwargs: Any) -> BotServer:
    server = BotServer(token=TOKEN, api_url="https://mock.test/bot/v1", **kwargs)

    @server.route("/send")
    async def send(bot: Any, data: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, "got": data}

    return server


def test_the_default_address_is_this_machine_only():
    assert _server().host == "127.0.0.1"


async def test_another_address_without_a_key_is_refused():
    server = _server(host="0.0.0.0")
    with pytest.raises(ValueError, match="without api_key"):
        await server.start()


async def test_the_key_is_checked_and_a_header_without_a_space_counts():
    server = _server(api_key="secret")
    wrong = await _ask(server, _post("/send", b"{}", "X-Api-Key: nope\r\n"))
    assert wrong.status == 401
    right = await _ask(server, _post("/send", b'{"a": 1}', "x-api-key:secret\r\n"))
    assert right.status == 200
    assert right.body["got"] == {"a": 1}


@pytest.mark.parametrize(
    ("raw", "status"),
    [
        (_post("/send", b"x" * 2048), 413),
        (b"POST /send HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nhello\r\n0\r\n\r\n", 411),
        (b"POST /send HTTP/1.1\r\nContent-Length: ten\r\n\r\n", 400),
    ],
)
async def test_bodies_that_are_too_big_chunked_or_malformed(raw: bytes, status: int):
    server = _server(max_body=1024)
    assert (await _ask(server, raw)).status == status


async def test_a_client_that_does_not_finish_its_request_is_cut_off():
    server = _server(read_timeout=0.05)
    writer = await _ask(server, b"POST /send HTTP/1.1\r\nContent-Length: 10\r\n\r\n12", eof=False)
    assert writer.status == 408
    assert writer.closed


async def test_more_requests_than_the_limit_get_503():
    server = _server(max_connections=1)
    async with server._connections:
        writer = await _ask(server, _post("/send", b"{}"))
    assert writer.status == 503


async def test_health_answers_503_once_polling_fails_long_enough():
    dp = Dispatcher()
    server = _server(dispatcher=dp)
    ok = await _ask(server, b"GET /health HTTP/1.1\r\n\r\n")
    assert ok.status == 200
    assert ok.body["polling"] == "ok"
    dp._failing_since[1] = time.monotonic() - 120
    failing = await _ask(server, b"GET /health HTTP/1.1\r\n\r\n")
    assert failing.status == 503
    assert failing.body["polling"] == "failing"
    assert failing.body["polling_failing_for"] >= 120
