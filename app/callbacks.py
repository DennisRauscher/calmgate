"""Reliable outbound webhook delivery for n8n resume_url callbacks with HMAC signing & backoff."""
from __future__ import annotations

import asyncio
from typing import Any

import httpx

from app.config import Settings
from app.crypto import canonical_json, hmac_sha256_hex
from app.db import Database


async def deliver_resume_callback(
    *,
    db: Database,
    settings: Settings,
    approval_id: str,
    resume_url: str,
    body: dict[str, Any],
    max_attempts: int = 3,
) -> None:
    allowed, err = settings.is_resume_url_allowed(resume_url)
    if not allowed:
        db.update_callback_status(approval_id, status="blocked_ssrf", attempts=0, last_error=err)
        db.append_audit(
            event_type="callback_blocked",
            action="webhook.resume",
            actor="calmgate-ssrf-guard",
            approval_id=approval_id,
            details={"resume_url": resume_url, "error": err},
        )
        return

    payload_str = canonical_json(body)
    signature = hmac_sha256_hex(settings.webhook_secret, payload_str)
    headers = {
        "Content-Type": "application/json",
        "X-CalmGate-Signature": f"sha256={signature}",
        "X-CalmGate-Approval-Id": approval_id,
    }

    last_error: str | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(resume_url, content=payload_str, headers=headers)
            if 200 <= resp.status_code < 300:
                db.update_callback_status(
                    approval_id, status="delivered", attempts=attempt, last_error=None
                )
                db.append_audit(
                    event_type="callback_delivered",
                    action="webhook.resume",
                    actor="calmgate-worker",
                    approval_id=approval_id,
                    details={"resume_url": resume_url, "status_code": resp.status_code, "attempt": attempt},
                )
                return
            last_error = f"HTTP {resp.status_code}: {resp.text[:160]}"
        except Exception as exc:
            last_error = str(exc)[:160]

        db.update_callback_status(
            approval_id, status="retrying", attempts=attempt, last_error=last_error
        )
        if attempt < max_attempts:
            await asyncio.sleep(2 ** attempt)

    db.update_callback_status(
        approval_id, status="failed", attempts=max_attempts, last_error=last_error
    )
    db.append_audit(
        event_type="callback_failed",
        action="webhook.resume",
        actor="calmgate-worker",
        approval_id=approval_id,
        details={"resume_url": resume_url, "attempts": max_attempts, "error": last_error},
    )
