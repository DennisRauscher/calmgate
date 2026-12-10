"""Native Slack Block Kit & Microsoft Teams Adaptive Card adapters for CalmGate."""
from __future__ import annotations

import hashlib
import hmac
import logging
import time
from typing import Any

import httpx

logger = logging.getLogger("calmgate.adapters")


def _risk_meta(risk_level: str) -> tuple[str, str]:
    lvl = (risk_level or "medium").lower()
    if lvl == "high":
        return "HIGH RISK", "Attention"
    if lvl == "low":
        return "LOW RISK", "Good"
    return "REVIEW REQUIRED", "Warning"


def build_slack_block_kit(item: dict[str, Any], magic_url: str) -> dict[str, Any]:
    """Build a Slack Block Kit message with deterministic canonical fact fields."""
    payload = item.get("edited_payload") or item.get("payload") or {}
    display_fields = item.get("display_fields") or list(payload.keys())
    risk_label, _ = _risk_meta(item.get("risk_level", "medium"))
    title = item.get("blast_radius") or item.get("step_name") or item.get("action")

    fact_fields = []
    for k in display_fields[:8]:
        val = payload.get(k, "—")
        val_str = str(val)
        if len(val_str) > 180:
            val_str = val_str[:177] + "..."
        fact_fields.append({"type": "mrkdwn", "text": f"*{k}*\n{val_str}"})

    blocks: list[dict[str, Any]] = [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": f"CalmGate · {title}"[:150]},
        },
        {
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": f"*{risk_label}*  |  Action: `{item.get('action')}`  |  Source: `{item.get('source', 'api')}`",
                }
            ],
        },
    ]

    if fact_fields:
        blocks.append({"type": "section", "fields": fact_fields})

    if item.get("agent_summary"):
        blocks.append(
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": f"_Untrusted AI note:_ {str(item['agent_summary'])[:280]}",
                    }
                ],
            }
        )

    actions_elements: list[dict[str, Any]] = [
        {
            "type": "button",
            "text": {"type": "plain_text", "text": "Open Review Card"},
            "url": magic_url,
            "action_id": "calmgate_open_magic",
        }
    ]
    # Only allow 1-click Slack Approve if no Step-Up OTP or mandatory choice is required
    if item.get("require_step_up") != "otp" and item.get("input_mode", "approve_deny") == "approve_deny":
        actions_elements.insert(
            0,
            {
                "type": "button",
                "style": "primary",
                "text": {"type": "plain_text", "text": "Approve"},
                "value": item["id"],
                "action_id": "calmgate_approve",
            },
        )
    actions_elements.append(
        {
            "type": "button",
            "style": "danger",
            "text": {"type": "plain_text", "text": "Deny"},
            "value": item["id"],
            "action_id": "calmgate_deny",
        }
    )

    blocks.append({"type": "actions", "elements": actions_elements})
    return {
        "text": f"CalmGate approval required: {title}",
        "blocks": blocks,
    }


def build_teams_adaptive_card(item: dict[str, Any], magic_url: str) -> dict[str, Any]:
    """Build a Microsoft Teams Incoming Webhook payload containing an Adaptive Card v1.4."""
    payload = item.get("edited_payload") or item.get("payload") or {}
    display_fields = item.get("display_fields") or list(payload.keys())
    risk_label, color = _risk_meta(item.get("risk_level", "medium"))
    title = item.get("blast_radius") or item.get("step_name") or item.get("action")

    facts = [
        {"title": str(k), "value": str(payload.get(k, "—"))[:220]}
        for k in display_fields[:8]
    ]
    facts.append({"title": "Action", "value": str(item.get("action", ""))})
    facts.append({"title": "SHA-256", "value": str(item.get("payload_hash", ""))[:20] + "..."})

    body: list[dict[str, Any]] = [
        {
            "type": "TextBlock",
            "text": f"CalmGate · {risk_label}",
            "weight": "Bolder",
            "size": "Small",
            "color": color,
        },
        {
            "type": "TextBlock",
            "text": str(title),
            "weight": "Bolder",
            "size": "Medium",
            "wrap": True,
        },
        {
            "type": "FactSet",
            "facts": facts,
        },
    ]

    if item.get("agent_summary"):
        body.append(
            {
                "type": "TextBlock",
                "text": f"Untrusted AI note: {str(item['agent_summary'])[:280]}",
                "isSubtle": True,
                "wrap": True,
                "size": "Small",
            }
        )

    card = {
        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
        "type": "AdaptiveCard",
        "version": "1.4",
        "body": body,
        "actions": [
            {
                "type": "Action.OpenUrl",
                "title": "Review & Decide in CalmGate",
                "url": magic_url,
            }
        ],
    }

    return {
        "type": "message",
        "attachments": [
            {
                "contentType": "application/vnd.microsoft.card.adaptive",
                "contentUrl": None,
                "content": card,
            }
        ],
    }


def verify_slack_signature(
    signing_secret: str,
    timestamp: str,
    raw_body: bytes,
    signature: str,
) -> bool:
    """Verify Slack v0 request signature with 5-minute replay window."""
    if not signing_secret or not timestamp or not signature:
        return False
    try:
        ts = int(timestamp)
    except ValueError:
        return False
    if abs(int(time.time()) - ts) > 300:
        return False
    basestring = f"v0:{timestamp}:".encode("utf-8") + raw_body
    expected = "v0=" + hmac.new(signing_secret.encode("utf-8"), basestring, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


async def dispatch_chat_cards(
    item: dict[str, Any],
    magic_url: str,
    slack_webhook_url: str | None,
    teams_webhook_url: str | None,
) -> None:
    """Send native Slack Block Kit and/or Teams Adaptive Card notifications if configured."""
    if not slack_webhook_url and not teams_webhook_url:
        return
    async with httpx.AsyncClient(timeout=8.0) as client:
        if slack_webhook_url:
            try:
                await client.post(slack_webhook_url, json=build_slack_block_kit(item, magic_url))
            except Exception as exc:
                logger.warning("Slack card delivery failed for %s: %s", item.get("id"), exc)
        if teams_webhook_url:
            try:
                await client.post(teams_webhook_url, json=build_teams_adaptive_card(item, magic_url))
            except Exception as exc:
                logger.warning("Teams card delivery failed for %s: %s", item.get("id"), exc)
