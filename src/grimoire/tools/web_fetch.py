"""WebFetch tool — fetch a URL, convert to markdown, summarize with Haiku."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from grimoire.core.tool import Tool, ToolResult, ToolSummary, ToolUseContext

MAX_FETCH_BYTES = 10 * 1024 * 1024  # 10MB
MAX_CONTENT_CHARS = 100_000
FETCH_TIMEOUT = 30.0


class WebFetchInput(BaseModel):
    url: str = Field(description="The URL to fetch (http or https)")
    prompt: str = Field(description="What information to extract from the page")


class WebFetchTool(Tool):
    name = "WebFetch"
    description = (
        "Fetch a web page and extract information from it. "
        "Provide a URL and a prompt describing what you want to learn from the page. "
        "The page content is fetched, converted to markdown, and summarized."
    )
    input_schema = WebFetchInput
    is_read_only = False
    is_concurrency_safe = False

    def format_summary(self, tool_input: dict[str, Any], result: str, is_error: bool) -> ToolSummary:
        url = tool_input.get("url", "")
        try:
            domain = url.split("/")[2][:40]
        except (IndexError, AttributeError):
            domain = url[:40]
        return ToolSummary(name="WebFetch", context=domain)

    async def call(self, tool_input: WebFetchInput, context: ToolUseContext) -> ToolResult:
        url = tool_input.url.strip()

        # Validate URL
        if len(url) > 2000:
            return ToolResult(content="URL too long (max 2000 chars)", is_error=True)

        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return ToolResult(content="Only http/https URLs are supported", is_error=True)

        # Upgrade http to https
        if parsed.scheme == "http":
            url = "https" + url[4:]

        # Fetch the page
        try:
            async with httpx.AsyncClient(
                follow_redirects=True,
                timeout=FETCH_TIMEOUT,
                limits=httpx.Limits(max_connections=5),
            ) as client:
                response = await client.get(
                    url,
                    headers={"User-Agent": "Mozilla/5.0 (compatible; Grimoire/1.0)"},
                )

            if response.status_code != 200:
                return ToolResult(
                    content=f"HTTP {response.status_code}: {response.reason_phrase}",
                    is_error=True,
                )

            content_type = response.headers.get("content-type", "")
            raw = response.text

            if len(raw) > MAX_FETCH_BYTES:
                raw = raw[:MAX_FETCH_BYTES]

        except httpx.TimeoutException:
            return ToolResult(content=f"Request timed out after {FETCH_TIMEOUT}s", is_error=True)
        except Exception as e:
            return ToolResult(content=f"Fetch error: {e}", is_error=True)

        # Convert HTML to markdown
        if "html" in content_type:
            try:
                import html2text

                h = html2text.HTML2Text()
                h.ignore_links = False
                h.ignore_images = True
                h.body_width = 0
                markdown = h.handle(raw)
            except Exception:
                markdown = raw

            # SPA fallback: if html2text extracted nothing (client-side rendered),
            # send raw HTML so Haiku can still extract metadata, title, meta tags, etc.
            if len(markdown.strip()) < 50 and len(raw) > 200:
                markdown = raw
        else:
            markdown = raw

        # Truncate
        if len(markdown) > MAX_CONTENT_CHARS:
            markdown = markdown[:MAX_CONTENT_CHARS] + "\n\n[Content truncated]"

        # Summarize with Haiku
        try:
            from grimoire.services.haiku import query_haiku

            summary = await query_haiku(
                system=(
                    "You are a helpful assistant that extracts information from web pages. "
                    "Answer the user's prompt based on the page content. Be concise and accurate. "
                    "If the content doesn't contain relevant information, say so."
                ),
                user_content=f"Page URL: {url}\n\nPage content:\n{markdown}\n\nPrompt: {tool_input.prompt}",
            )
            return ToolResult(content=summary)

        except Exception as e:
            # Fall back to returning raw markdown if Haiku fails
            return ToolResult(
                content=f"[Haiku summarization failed: {e}]\n\nRaw content:\n{markdown[:20000]}"
            )
