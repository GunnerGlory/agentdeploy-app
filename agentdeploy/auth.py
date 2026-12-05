"""API-key authentication.

If AGENTDEPLOY_API_KEY is set, every request (except the health probe and
the root page) must send it in the X-API-Key header. If it is not set, auth
is disabled and a warning is logged at startup — fine on your laptop, never
fine on a shared network. See docs/security.md.
"""
from __future__ import annotations

import secrets

from fastapi import Header, HTTPException, Request


async def require_api_key(request: Request, x_api_key: str | None = Header(default=None)):
    configured = request.app.state.settings.api_key
    if not configured:
        return
    if request.url.path in ("/health", "/"):
        return
    if not x_api_key or not secrets.compare_digest(x_api_key, configured):
        raise HTTPException(status_code=401, detail="missing or invalid X-API-Key header")
