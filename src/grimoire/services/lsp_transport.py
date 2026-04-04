"""JSON-RPC 2.0 transport over stdio for LSP communication.

Handles Content-Length header framing per the LSP specification.
Pure asyncio — no threads or third-party dependencies.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any


class LspTransport:
    """Read/write LSP JSON-RPC messages over async stdin/stdout streams."""

    def __init__(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter | asyncio.subprocess.Process,
    ) -> None:
        self._reader = reader
        self._writer = writer

    async def send(self, message: dict[str, Any]) -> None:
        """Encode and send a JSON-RPC message with Content-Length header."""
        body = json.dumps(message).encode("utf-8")
        header = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")

        writer = self._writer
        if isinstance(writer, asyncio.subprocess.Process):
            assert writer.stdin is not None
            writer.stdin.write(header + body)
            await writer.stdin.drain()
        else:
            writer.write(header + body)
            await writer.drain()

    async def receive(self) -> dict[str, Any]:
        """Read one JSON-RPC message (blocks until available).

        Parses Content-Length header, reads that many bytes, decodes JSON.
        Raises asyncio.IncompleteReadError if the stream closes.
        """
        content_length = await self._read_headers()
        body = await self._reader.readexactly(content_length)
        return json.loads(body.decode("utf-8"))

    async def _read_headers(self) -> int:
        """Read HTTP-style headers until blank line, return Content-Length value."""
        content_length = -1
        while True:
            line = await self._reader.readline()
            if not line:
                raise asyncio.IncompleteReadError(b"", None)
            decoded = line.decode("ascii").strip()
            if not decoded:
                # Blank line = end of headers
                break
            if decoded.lower().startswith("content-length:"):
                content_length = int(decoded.split(":", 1)[1].strip())
        if content_length < 0:
            raise ValueError("Missing Content-Length header in LSP message")
        return content_length
