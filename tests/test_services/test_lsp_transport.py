"""Tests for LSP JSON-RPC 2.0 transport."""

from __future__ import annotations

import asyncio
import json

import pytest

from grimoire.services.lsp_transport import LspTransport


def _make_lsp_message(payload: dict) -> bytes:
    """Encode a payload as a valid LSP message with Content-Length header."""
    body = json.dumps(payload).encode("utf-8")
    header = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")
    return header + body


@pytest.fixture
def transport_pair():
    """Create a transport wired to in-memory streams."""
    reader = asyncio.StreamReader()
    # Use a simple mock for the writer
    written: list[bytes] = []

    class MockWriter:
        def write(self, data: bytes) -> None:
            written.append(data)

        async def drain(self) -> None:
            pass

    writer = MockWriter()
    transport = LspTransport(reader, writer)
    return transport, reader, written


@pytest.mark.asyncio
async def test_send_encodes_content_length_header(transport_pair):
    transport, _reader, written = transport_pair
    payload = {"jsonrpc": "2.0", "method": "test", "id": 1}
    await transport.send(payload)

    assert len(written) == 1
    raw = written[0]
    # Should contain Content-Length header
    assert b"Content-Length:" in raw
    # Split header from body
    header_end = raw.index(b"\r\n\r\n")
    header = raw[: header_end + 4]
    body = raw[header_end + 4 :]
    # Body should be valid JSON
    parsed = json.loads(body)
    assert parsed == payload
    # Content-Length should match body size
    length_str = header.decode("ascii").split(":")[1].strip().rstrip("\r\n")
    assert int(length_str) == len(body)


@pytest.mark.asyncio
async def test_receive_parses_content_length(transport_pair):
    transport, reader, _written = transport_pair
    payload = {"jsonrpc": "2.0", "id": 1, "result": {"key": "value"}}
    reader.feed_data(_make_lsp_message(payload))

    result = await transport.receive()
    assert result == payload


@pytest.mark.asyncio
async def test_receive_handles_multiple_headers(transport_pair):
    transport, reader, _written = transport_pair
    payload = {"jsonrpc": "2.0", "method": "test"}
    body = json.dumps(payload).encode("utf-8")
    # Include Content-Type header too (like some servers do)
    headers = (
        f"Content-Length: {len(body)}\r\n"
        f"Content-Type: application/vscode-jsonrpc; charset=utf-8\r\n"
        f"\r\n"
    ).encode("ascii")
    reader.feed_data(headers + body)

    result = await transport.receive()
    assert result == payload


@pytest.mark.asyncio
async def test_receive_raises_on_eof(transport_pair):
    transport, reader, _written = transport_pair
    reader.feed_eof()

    with pytest.raises((asyncio.IncompleteReadError, ValueError)):
        await transport.receive()


@pytest.mark.asyncio
async def test_roundtrip(transport_pair):
    """Send and receive a message through the same transport."""
    transport, reader, written = transport_pair
    payload = {"jsonrpc": "2.0", "method": "initialize", "id": 1, "params": {"processId": 123}}
    await transport.send(payload)

    # Feed the written data back into the reader
    reader.feed_data(written[0])
    result = await transport.receive()
    assert result == payload
