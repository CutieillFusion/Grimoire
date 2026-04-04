"""LSP client — manages a single language server child process.

Handles the full lifecycle: spawn, initialize handshake, document
synchronization, and diagnostics collection via publishDiagnostics
notifications.
"""

from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path
from typing import Any, Callable

from grimoire.services.lsp_diagnostics import uri_to_path
from grimoire.services.lsp_transport import LspTransport

logger = logging.getLogger(__name__)


class LspClient:
    """Manages a single LSP server subprocess.

    Lifecycle: create → start() → [use] → stop()
    """

    def __init__(
        self,
        name: str,
        command: list[str],
        root_uri: str,
        on_diagnostics: Callable[[str, list[dict]], None] | None = None,
    ) -> None:
        self.name = name
        self.command = command
        self.root_uri = root_uri
        self._on_diagnostics = on_diagnostics
        self._process: asyncio.subprocess.Process | None = None
        self._transport: LspTransport | None = None
        self._request_id: int = 0
        self._pending: dict[int, asyncio.Future[Any]] = {}
        self._initialized: bool = False
        self._reader_task: asyncio.Task[None] | None = None
        self._diagnostics_event: asyncio.Event = asyncio.Event()
        self._open_files: set[str] = set()  # URIs of files we've sent didOpen for
        self._stopped: bool = False

    async def start(self) -> None:
        """Spawn the LSP server process and perform the initialize handshake."""
        self._process = await asyncio.create_subprocess_exec(
            *self.command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        assert self._process.stdout is not None
        self._transport = LspTransport(self._process.stdout, self._process)

        self._reader_task = asyncio.create_task(
            self._reader_loop(), name=f"lsp-reader-{self.name}"
        )

        root_path = uri_to_path(self.root_uri)
        project_name = Path(root_path).name

        result = await self._send_request(
            "initialize",
            {
                "processId": os.getpid(),
                "rootUri": self.root_uri,
                "rootPath": root_path,
                "workspaceFolders": [
                    {"uri": self.root_uri, "name": project_name}
                ],
                "capabilities": {
                    "textDocument": {
                        "publishDiagnostics": {
                            "relatedInformation": True,
                        },
                        "synchronization": {
                            "didOpen": True,
                            "didChange": True,
                            "didSave": True,
                            "willSave": False,
                            "dynamicRegistration": False,
                        },
                    },
                },
            },
        )
        logger.debug("LSP %s initialized: %s", self.name, result)
        await self._send_notification("initialized", {})
        self._initialized = True

    async def stop(self) -> None:
        """Send shutdown request, then exit notification, then kill process."""
        if self._stopped:
            return
        self._stopped = True

        if self._initialized and self._process and self._process.returncode is None:
            try:
                await asyncio.wait_for(self._send_request("shutdown", None), timeout=3.0)
                await self._send_notification("exit", None)
            except Exception:
                pass

        # Cancel reader task
        if self._reader_task and not self._reader_task.done():
            self._reader_task.cancel()
            try:
                await self._reader_task
            except (asyncio.CancelledError, Exception):
                pass

        # Kill process
        if self._process and self._process.returncode is None:
            try:
                self._process.kill()
                await asyncio.wait_for(self._process.wait(), timeout=2.0)
            except Exception:
                pass

        # Resolve any pending futures
        for future in self._pending.values():
            if not future.done():
                future.cancel()
        self._pending.clear()

    async def _reader_loop(self) -> None:
        """Background task: read messages from transport, dispatch responses/notifications."""
        assert self._transport is not None
        try:
            while True:
                message = await self._transport.receive()

                if "id" in message and "method" not in message:
                    req_id = message["id"]
                    future = self._pending.pop(req_id, None)
                    if future and not future.done():
                        if "error" in message:
                            future.set_exception(
                                LspError(message["error"].get("message", "Unknown LSP error"))
                            )
                        else:
                            future.set_result(message.get("result"))

                elif "method" in message:
                    method = message["method"]
                    params = message.get("params", {})

                    if method == "textDocument/publishDiagnostics":
                        uri = params.get("uri", "")
                        diagnostics = params.get("diagnostics", [])
                        if self._on_diagnostics:
                            self._on_diagnostics(uri, diagnostics)
                        self._diagnostics_event.set()

                    elif "id" in message:
                        # Server request — send empty response
                        await self._transport.send(
                            {"jsonrpc": "2.0", "id": message["id"], "result": None}
                        )

        except (asyncio.IncompleteReadError, asyncio.CancelledError, ConnectionError):
            pass
        except Exception:
            logger.debug("LSP %s reader loop error", self.name, exc_info=True)

    async def _send_request(self, method: str, params: dict | None) -> Any:
        """Send a JSON-RPC request and await the response."""
        assert self._transport is not None
        self._request_id += 1
        req_id = self._request_id

        future: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        self._pending[req_id] = future

        message: dict[str, Any] = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
        }
        if params is not None:
            message["params"] = params

        await self._transport.send(message)
        return await future

    async def _send_notification(self, method: str, params: dict | None) -> None:
        """Send a JSON-RPC notification (no response expected)."""
        assert self._transport is not None
        message: dict[str, Any] = {
            "jsonrpc": "2.0",
            "method": method,
        }
        if params is not None:
            message["params"] = params
        await self._transport.send(message)

    async def notify_did_open(self, uri: str, language_id: str, text: str) -> None:
        """Send textDocument/didOpen notification."""
        if not self._initialized:
            return
        self._open_files.add(uri)
        await self._send_notification(
            "textDocument/didOpen",
            {
                "textDocument": {
                    "uri": uri,
                    "languageId": language_id,
                    "version": 1,
                    "text": text,
                }
            },
        )

    async def notify_did_change(self, uri: str, text: str, version: int = 1) -> None:
        """Send textDocument/didChange notification (full document sync)."""
        if not self._initialized:
            return
        await self._send_notification(
            "textDocument/didChange",
            {
                "textDocument": {"uri": uri, "version": version},
                "contentChanges": [{"text": text}],
            },
        )

    async def notify_did_save(self, uri: str, text: str | None = None) -> None:
        """Send textDocument/didSave notification."""
        if not self._initialized:
            return
        params: dict[str, Any] = {"textDocument": {"uri": uri}}
        if text is not None:
            params["text"] = text
        await self._send_notification("textDocument/didSave", params)

    def prepare_for_diagnostics(self) -> None:
        """Clear the diagnostics event. Call before sending file changes."""
        self._diagnostics_event.clear()

    async def wait_for_diagnostics(self, timeout: float = 5.0) -> bool:
        """Wait up to timeout seconds for next publishDiagnostics notification.

        Call prepare_for_diagnostics() before sending file changes to avoid
        missing fast responses.
        """
        try:
            await asyncio.wait_for(self._diagnostics_event.wait(), timeout)
            return True
        except TimeoutError:
            return False

    def is_file_open(self, uri: str) -> bool:
        """Check if a file has been opened with this server."""
        return uri in self._open_files

    @property
    def is_running(self) -> bool:
        return self._process is not None and self._process.returncode is None


class LspError(Exception):
    """Error returned by an LSP server."""
