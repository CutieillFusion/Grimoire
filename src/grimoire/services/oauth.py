"""OAuth 2.0 Authorization Code with PKCE flow for Grimoire.

Handles:
- PKCE code verifier/challenge generation
- Local HTTP server for OAuth callback
- Token exchange and refresh
- Token storage in ~/.grimoire/.credentials.json
- Auth state management
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import platform
import secrets
import shutil
import subprocess
import time
import webbrowser
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Event as ThreadingEvent
from threading import Thread
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx

from grimoire.constants.identity import CONFIG_DIR_NAME

# ── OAuth Configuration ──────────────────────────────────────────────────────

CONSOLE_AUTHORIZE_URL = "https://platform.claude.com/oauth/authorize"
CLAUDE_AI_AUTHORIZE_URL = "https://claude.com/cai/oauth/authorize"
TOKEN_URL = "https://platform.claude.com/v1/oauth/token"
API_KEY_URL = "https://api.anthropic.com/api/oauth/claude_cli/create_api_key"
PROFILE_URL = "https://api.anthropic.com/api/oauth/profile"
SUCCESS_URL = "https://platform.claude.com/oauth/code/success?app=grimoire"
MANUAL_REDIRECT_URL = "https://platform.claude.com/oauth/code/callback"
CLIENT_ID = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"

# Scopes requested during initial login (superset)
ALL_SCOPES = [
    "user:profile",
    "user:inference",
    "user:sessions:claude_code",
    "user:mcp_servers",
    "user:file_upload",
    "org:create_api_key",
]

# Scopes for Claude.ai inference (used for refresh)
CLAUDE_AI_SCOPES = [
    "user:profile",
    "user:inference",
    "user:sessions:claude_code",
    "user:mcp_servers",
    "user:file_upload",
]

# Token refresh buffer — refresh 5 minutes before expiry
REFRESH_BUFFER_MS = 5 * 60 * 1000


# ── PKCE Helpers ──────────────────────────────────────────────────────────────


def _base64url_encode(data: bytes) -> str:
    """Base64url encode without padding."""
    import base64

    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def generate_code_verifier() -> str:
    """Generate a cryptographically random PKCE code verifier."""
    return _base64url_encode(secrets.token_bytes(32))


def generate_code_challenge(verifier: str) -> str:
    """Generate a S256 PKCE code challenge from a verifier."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return _base64url_encode(digest)


def generate_state() -> str:
    """Generate a random state parameter for CSRF protection."""
    return _base64url_encode(secrets.token_bytes(32))


# ── Token Storage ─────────────────────────────────────────────────────────────


@dataclass
class OAuthTokens:
    """Stored OAuth tokens."""

    access_token: str
    refresh_token: str | None = None
    expires_at: float = 0.0  # Unix timestamp in milliseconds
    scopes: list[str] = field(default_factory=list)
    subscription_type: str | None = None
    account_email: str | None = None

    def is_expired(self) -> bool:
        """Check if the token is expired (with 5-minute buffer)."""
        return (time.time() * 1000) + REFRESH_BUFFER_MS >= self.expires_at

    def to_dict(self) -> dict[str, Any]:
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "expires_at": self.expires_at,
            "scopes": self.scopes,
            "subscription_type": self.subscription_type,
            "account_email": self.account_email,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> OAuthTokens:
        return cls(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token"),
            expires_at=data.get("expires_at", 0),
            scopes=data.get("scopes", []),
            subscription_type=data.get("subscription_type"),
            account_email=data.get("account_email"),
        )


def _get_credentials_path() -> Path:
    """Get the path to the credentials file."""
    config_dir = Path.home() / CONFIG_DIR_NAME
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir / ".credentials.json"


def save_tokens(tokens: OAuthTokens) -> None:
    """Save OAuth tokens to the credentials file."""
    path = _get_credentials_path()
    path.write_text(json.dumps(tokens.to_dict(), indent=2))
    # Restrict permissions to owner only
    path.chmod(0o600)


def load_tokens() -> OAuthTokens | None:
    """Load OAuth tokens from the credentials file."""
    path = _get_credentials_path()
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
        return OAuthTokens.from_dict(data)
    except (json.JSONDecodeError, KeyError):
        return None


def clear_tokens() -> None:
    """Delete stored OAuth tokens."""
    path = _get_credentials_path()
    if path.exists():
        path.unlink()


# ── OAuth Callback Server ────────────────────────────────────────────────────


class _OAuthCallbackHandler(BaseHTTPRequestHandler):
    """HTTP handler that captures the OAuth authorization code redirect."""

    auth_code: str | None = None
    received_state: str | None = None
    error: str | None = None
    _event: ThreadingEvent | None = None  # threading.Event, NOT asyncio.Event

    def do_GET(self, *args: Any, **kwargs: Any) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/callback":
            self.send_response(404)
            self.end_headers()
            return

        params = parse_qs(parsed.query)

        if "error" in params:
            _OAuthCallbackHandler.error = params["error"][0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(
                b"<html><body><h1>Authentication failed</h1>"
                b"<p>You can close this window.</p></body></html>"
            )
            if _OAuthCallbackHandler._event:
                _OAuthCallbackHandler._event.set()
            return

        code = params.get("code", [None])[0]
        state = params.get("state", [None])[0]

        if code and state:
            _OAuthCallbackHandler.auth_code = code
            _OAuthCallbackHandler.received_state = state
            # Redirect to success page
            self.send_response(302)
            self.send_header("Location", SUCCESS_URL)
            self.end_headers()
        else:
            self.send_response(400)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<html><body><h1>Missing code or state</h1></body></html>")

        if _OAuthCallbackHandler._event:
            _OAuthCallbackHandler._event.set()

    def log_message(self, format: str, *args: Any) -> None:
        """Suppress HTTP server log output."""
        pass


# ── OAuth Flow ────────────────────────────────────────────────────────────────


def build_auth_url(
    code_challenge: str,
    state: str,
    port: int,
    use_claude_ai: bool = True,
) -> str:
    """Build the OAuth authorization URL."""
    from urllib.parse import urlencode

    base_url = CLAUDE_AI_AUTHORIZE_URL if use_claude_ai else CONSOLE_AUTHORIZE_URL

    params = {
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": f"http://localhost:{port}/callback",
        "scope": " ".join(ALL_SCOPES),
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "state": state,
    }

    return f"{base_url}?{urlencode(params)}"


async def exchange_code_for_tokens(
    auth_code: str,
    code_verifier: str,
    state: str,
    port: int,
) -> OAuthTokens:
    """Exchange an authorization code for access and refresh tokens."""
    async with httpx.AsyncClient() as client:
        response = await client.post(
            TOKEN_URL,
            json={
                "grant_type": "authorization_code",
                "code": auth_code,
                "redirect_uri": f"http://localhost:{port}/callback",
                "client_id": CLIENT_ID,
                "code_verifier": code_verifier,
                "state": state,
            },
            headers={"Content-Type": "application/json"},
            timeout=15,
        )

        if response.status_code != 200:
            raise RuntimeError(f"Token exchange failed ({response.status_code}): {response.text}")

        data = response.json()
        expires_at = time.time() * 1000 + data.get("expires_in", 3600) * 1000
        scopes = data.get("scope", "").split()

        return OAuthTokens(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token"),
            expires_at=expires_at,
            scopes=scopes,
        )


async def refresh_oauth_token(tokens: OAuthTokens) -> OAuthTokens:
    """Refresh an expired OAuth token."""
    if not tokens.refresh_token:
        raise RuntimeError("No refresh token available — please log in again")

    async with httpx.AsyncClient() as client:
        response = await client.post(
            TOKEN_URL,
            json={
                "grant_type": "refresh_token",
                "refresh_token": tokens.refresh_token,
                "client_id": CLIENT_ID,
                "scope": " ".join(tokens.scopes or CLAUDE_AI_SCOPES),
            },
            headers={"Content-Type": "application/json"},
            timeout=15,
        )

        if response.status_code != 200:
            raise RuntimeError(f"Token refresh failed ({response.status_code}): {response.text}")

        data = response.json()
        expires_at = time.time() * 1000 + data.get("expires_in", 3600) * 1000
        scopes = data.get("scope", "").split()

        refreshed = OAuthTokens(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token", tokens.refresh_token),
            expires_at=expires_at,
            scopes=scopes,
            subscription_type=tokens.subscription_type,
            account_email=tokens.account_email,
        )
        save_tokens(refreshed)
        return refreshed


async def fetch_profile(access_token: str) -> dict[str, Any]:
    """Fetch the user's profile from the Anthropic API."""
    async with httpx.AsyncClient() as client:
        response = await client.get(
            PROFILE_URL,
            headers={
                "Authorization": f"Bearer {access_token}",
                "anthropic-beta": "oauth-2025-04-20",
            },
            timeout=10,
        )
        if response.status_code == 200:
            return response.json()
        return {}


def _is_wsl() -> bool:
    """Detect if running inside Windows Subsystem for Linux."""
    try:
        with open("/proc/version") as f:
            return "microsoft" in f.read().lower()
    except FileNotFoundError:
        return False


def _open_browser(url: str) -> bool:
    """Open a URL in the system browser, with WSL support."""
    try:
        if _is_wsl():
            # Try wslview first (from wslu package), then fall back to cmd.exe
            if shutil.which("wslview"):
                subprocess.Popen(
                    ["wslview", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
                return True
            # Fall back to PowerShell via cmd.exe
            subprocess.Popen(
                ["cmd.exe", "/c", "start", url.replace("&", "^&")],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        else:
            webbrowser.open(url)
            return True
    except Exception:
        return False


async def login() -> OAuthTokens:
    """Run the full OAuth login flow.

    1. Generate PKCE values
    2. Start local callback server
    3. Open browser to authorization URL
    4. Wait for callback with auth code
    5. Exchange code for tokens
    6. Fetch profile info
    7. Save tokens
    """
    code_verifier = generate_code_verifier()
    code_challenge = generate_code_challenge(code_verifier)
    state = generate_state()

    # Reset handler state
    _OAuthCallbackHandler.auth_code = None
    _OAuthCallbackHandler.received_state = None
    _OAuthCallbackHandler.error = None
    _OAuthCallbackHandler._event = ThreadingEvent()  # threading.Event is thread-safe

    # Bind to all interfaces so Windows browser can reach WSL localhost
    server = HTTPServer(("0.0.0.0", 0), _OAuthCallbackHandler)
    port = server.server_address[1]

    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        # Build and open the auth URL
        auth_url = build_auth_url(code_challenge, state, port)
        print("\nOpening browser for authentication...")
        print(f"If the browser doesn't open, visit:\n{auth_url}\n")
        _open_browser(auth_url)

        # Wait for callback using threading.Event (thread-safe, works from HTTP handler thread)
        print("Waiting for authentication callback...")
        got_callback = await asyncio.to_thread(
            _OAuthCallbackHandler._event.wait,
            120,  # timeout in seconds
        )

        if not got_callback:
            raise TimeoutError("OAuth login timed out after 2 minutes")

        if _OAuthCallbackHandler.error:
            raise RuntimeError(f"OAuth error: {_OAuthCallbackHandler.error}")

        if not _OAuthCallbackHandler.auth_code:
            raise RuntimeError("No authorization code received")

        if _OAuthCallbackHandler.received_state != state:
            raise RuntimeError("OAuth state mismatch — possible CSRF attack")

        auth_code = _OAuthCallbackHandler.auth_code

    finally:
        server.shutdown()
        thread.join(timeout=5)

    # Exchange code for tokens
    tokens = await exchange_code_for_tokens(auth_code, code_verifier, state, port)

    # Fetch profile
    profile = await fetch_profile(tokens.access_token)
    tokens.account_email = profile.get("account", {}).get("email")
    tokens.subscription_type = profile.get("organization", {}).get("organization_type")

    # Save tokens
    save_tokens(tokens)

    return tokens


# ── Auth Resolution ───────────────────────────────────────────────────────────


@dataclass
class ResolvedAuth:
    """Result of resolving authentication."""

    api_key: str | None = None  # For x-api-key header (sk-ant-...)
    auth_token: str | None = None  # For Authorization: Bearer header (OAuth)


async def resolve_auth() -> ResolvedAuth:
    """Resolve authentication credentials.

    Priority:
    1. GRIM_API_KEY env var → api_key
    2. ANTHROPIC_API_KEY env var → api_key
    3. OAuth tokens (refreshed if needed) → auth_token
    4. Raises an error prompting login
    """
    # Check env vars first — these are API keys, not OAuth tokens
    env_key = os.environ.get("GRIM_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
    if env_key:
        return ResolvedAuth(api_key=env_key)

    # Check for stored OAuth tokens
    tokens = load_tokens()
    if tokens:
        if tokens.is_expired():
            try:
                tokens = await refresh_oauth_token(tokens)
            except Exception as e:
                clear_tokens()
                raise RuntimeError(
                    "OAuth token expired and refresh failed. Run `grim --login` to re-authenticate."
                ) from e
        return ResolvedAuth(auth_token=tokens.access_token)

    raise RuntimeError(
        "No API key or OAuth tokens found.\n"
        "Either set ANTHROPIC_API_KEY or run `grim --login` to authenticate."
    )


async def get_api_key() -> str:
    """Get an API key or token for making requests. Legacy convenience wrapper."""
    auth = await resolve_auth()
    return auth.api_key or auth.auth_token or ""


def get_auth_status() -> dict[str, Any]:
    """Get current authentication status."""
    env_key = os.environ.get("GRIM_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
    if env_key:
        return {
            "authenticated": True,
            "method": "api_key",
            "source": "GRIM_API_KEY" if os.environ.get("GRIM_API_KEY") else "ANTHROPIC_API_KEY",
        }

    tokens = load_tokens()
    if tokens and not tokens.is_expired():
        return {
            "authenticated": True,
            "method": "oauth",
            "email": tokens.account_email,
            "subscription": tokens.subscription_type,
            "expires_at": tokens.expires_at,
        }

    return {"authenticated": False}
