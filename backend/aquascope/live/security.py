"""Security primitives of the live session API (docs/integration/AQUASCOPE_CONTRACT_2.0.md §9).

* Loopback only: requests from any non-loopback peer are refused unless AQUASCOPE_LIVE_ALLOW_REMOTE=1 (documented as
  unsafe; there is no TLS). `python -m aquascope.serve` additionally refuses to bind a non-loopback address.
* Request bodies on /api/live are limited to MAX_BODY_BYTES (checked on the declared length and while streaming).
* Session ownership: a random 256-bit bearer token returned once at creation; only its SHA-256 is stored; compared
  in constant time.
* The facilitator reveal key: AQUASCOPE_REVEAL_KEY (>= 16 characters), or a random key generated at start-up and
  written to data/live/reveal_key.txt (git-ignored). The key is never logged and never sent to the browser by Main.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import logging
import os
import secrets
from pathlib import Path

from starlette.types import ASGIApp, Receive, Scope, Send

from .. import config as C

log = logging.getLogger("aquascope.live")
MAX_BODY_BYTES = 8 * 1024
LIVE_PREFIXES = ("/api/live", "/api/privileged")
LIVE_DIR = Path(os.environ.get("AQUASCOPE_LIVE_DIR") or C.DATA_DIR / "live")


def is_loopback(host: str | None) -> bool:
    if host in ("testclient",):          # FastAPI TestClient (in-process, no network peer)
        return True
    try:
        return ipaddress.ip_address(host or "").is_loopback
    except ValueError:
        return False


def remote_allowed() -> bool:
    return os.environ.get("AQUASCOPE_LIVE_ALLOW_REMOTE") == "1"


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def token_matches(token: str | None, stored_hash: str) -> bool:
    return bool(token) and hmac.compare_digest(token_hash(token), stored_hash)


_REVEAL_KEY: str | None = None


def reveal_key() -> str:
    """The facilitator key: AQUASCOPE_REVEAL_KEY, else data/live/reveal_key.txt, else generated once and saved there."""
    global _REVEAL_KEY
    if _REVEAL_KEY is None:
        k = os.environ.get("AQUASCOPE_REVEAL_KEY")
        if k is not None and len(k) < 16:
            raise RuntimeError("AQUASCOPE_REVEAL_KEY must have at least 16 characters")
        p = LIVE_DIR / "reveal_key.txt"
        if k is None and p.exists():
            k = p.read_text(encoding="utf-8").strip()
            if len(k) < 16:
                raise RuntimeError(f"{p} holds a key shorter than 16 characters; delete it to generate a new one")
            log.info("facilitator reveal key read from %s (not logged)", p)
        if k is None:
            k = secrets.token_urlsafe(18)
            LIVE_DIR.mkdir(parents=True, exist_ok=True)
            p.write_text(k + "\n", encoding="utf-8")
            log.info("facilitator reveal key generated and written to %s (not logged)", p)
        _REVEAL_KEY = k
    return _REVEAL_KEY


def reveal_key_matches(candidate: str | None) -> bool:
    return bool(candidate) and hmac.compare_digest(candidate.encode(), reveal_key().encode())


def _deny(status: int, code: str, message: str):
    import json
    body = json.dumps({"error": {"code": code, "message": message}}).encode()
    headers = [(b"content-type", b"application/json"), (b"cache-control", b"no-store"),
               (b"content-length", str(len(body)).encode())]
    return status, headers, body


class LiveGuardMiddleware:
    """Pure ASGI middleware for /api/live and /api/privileged: loopback-only peers, bounded request bodies,
    `Cache-Control: no-store` on every response."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith(LIVE_PREFIXES):
            await self.app(scope, receive, send)
            return
        client = scope.get("client")
        if not remote_allowed() and not is_loopback(client[0] if client else None):
            log.warning("refused non-loopback live request from %s to %s", client, scope["path"])
            await self._send(send, *_deny(403, "loopback_only", "the live API accepts loopback connections only"))
            return
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        host = headers.get(b"host", b"").decode("latin-1").lower()
        hostname = host.rsplit(":", 1)[0] if not host.startswith("[") else host.split("]")[0] + "]"
        if not remote_allowed() and hostname not in ("127.0.0.1", "localhost", "[::1]", "testserver"):
            # DNS-rebinding defence: a page served from another name cannot reach the loopback API through it
            await self._send(send, *_deny(403, "bad_host", "the live API answers only to a loopback host name"))
            return
        if scope["method"] in ("POST", "PUT", "PATCH") and scope["path"].startswith("/api/live"):
            ctype = headers.get(b"content-type", b"").decode("latin-1").split(";")[0].strip().lower()
            if ctype != "application/json":
                # forces a CORS preflight for any cross-site caller; simple form posts are refused
                await self._send(send, *_deny(415, "unsupported_media_type", "send JSON (Content-Type: application/json)"))
                return
        for k, v in scope.get("headers", []):
            if k == b"content-length":
                try:
                    if int(v) > MAX_BODY_BYTES:
                        await self._send(send, *_deny(413, "body_too_large",
                                                      f"request body exceeds {MAX_BODY_BYTES} bytes"))
                        return
                except ValueError:
                    await self._send(send, *_deny(400, "bad_request", "invalid content-length"))
                    return
        # Buffer the (small) body completely before the app sees it, so a chunked body over the limit is refused
        # with 413 rather than parsed truncated.
        body, more = b"", True
        while more:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                return
            body += msg.get("body", b"")
            more = msg.get("more_body", False)
            if len(body) > MAX_BODY_BYTES:
                await self._send(send, *_deny(413, "body_too_large", f"request body exceeds {MAX_BODY_BYTES} bytes"))
                return
        delivered = False

        async def replay():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        async def nostore_send(msg):
            if msg["type"] == "http.response.start":
                headers = [(k, v) for k, v in msg.get("headers", []) if k.lower() != b"cache-control"]
                headers.append((b"cache-control", b"no-store"))
                msg = {**msg, "headers": headers}
            await send(msg)

        await self.app(scope, replay, nostore_send)

    @staticmethod
    async def _send(send: Send, status: int, headers, body: bytes) -> None:
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})
