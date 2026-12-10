"""CalmGate FastAPI Application — Async Approval Gate, Policy Engine & Ed25519 Audit Ledger."""
from __future__ import annotations

import asyncio
import csv
import io
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.adapters import (
    build_slack_block_kit,
    build_teams_adaptive_card,
    dispatch_chat_cards,
    verify_slack_signature,
)
from app.callbacks import deliver_resume_callback
from app.config import load_settings
from app.crypto import Keyring, generate_magic_token, generate_otp, hash_payload, sha256_hex
from app.db import Database
from app.demo_seed import (
    DEMO_DAILY_BLOG_PIPELINE,
    DEMO_EDITORIAL_PIPELINE,
    DEMO_MEMBERS,
    DEMO_PROJECTS,
    DEMO_SCENARIOS,
)
from app.mcp_server import handle_mcp_jsonrpc
from app.policy import PolicyEngine

settings = load_settings()
settings.validate_startup()
keyring = Keyring(settings.key_path)
db = Database(settings.db_path, keyring)
policy_engine = PolicyEngine(settings.policy_path)

STATIC_DIR = Path(__file__).parent / "static"


# --- Pydantic Models ---

class ApprovalCreateRequest(BaseModel):
    action: str = Field(..., min_length=1, max_length=120)
    payload: dict[str, Any] = Field(default_factory=dict)
    agent_summary: str = Field(default="", max_length=2000)
    source: str = Field(default="api", max_length=120)
    requester: str = Field(default="ai-agent", max_length=120)
    resume_url: str | None = Field(default=None, max_length=2000)
    workspace_id: str = Field(default="default", max_length=64)
    project_id: str = Field(default="proj_billing_n8n", max_length=80)
    parent_id: str | None = Field(default=None, max_length=120)
    run_id: str | None = Field(default=None, max_length=100)
    run_title: str | None = Field(default=None, max_length=160)
    step_index: int = Field(default=1, ge=1, le=50)
    step_name: str | None = Field(default=None, max_length=80)
    pipeline_steps: list[str] = Field(default_factory=list)
    allow_retrigger: bool = False
    input_mode: str = Field(default="approve_deny", pattern="^(approve_deny|multiple_choice|text_input|hybrid)$")
    choices: list[dict[str, Any]] = Field(default_factory=list)
    assets: list[dict[str, Any]] = Field(default_factory=list)
    icon: str | None = Field(default=None, max_length=40)


class IncidentReportRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    error_message: str = Field(..., min_length=1, max_length=4000)
    error_code: str = Field(default="PIPELINE_ERROR", max_length=80)
    failed_step: str = Field(default="Unbekannter Schritt", max_length=200)
    context: str = Field(default="", max_length=4000)
    project_id: str = Field(default="proj_daily_blog", max_length=80)
    source: str = Field(default="agent:failsafe", max_length=120)
    requester: str = Field(default="ai-agent", max_length=120)
    run_id: str | None = Field(default=None, max_length=100)
    run_title: str | None = Field(default=None, max_length=200)
    step_index: int = Field(default=1, ge=1, le=50)
    step_name: str | None = Field(default=None, max_length=120)
    pipeline_steps: list[str] = Field(default_factory=list)
    resume_url: str | None = Field(default=None, max_length=2000)
    suggested_actions: list[dict[str, Any]] | None = None


class RetriggerRequest(BaseModel):
    actor: str = Field(default="geschaeftsfuehrer@acme.de", max_length=120)
    reason: str | None = Field(default=None, max_length=500)


class ProjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    source_type: str = Field(
        default="n8n",
        pattern="^(n8n|openclaw|hermes|claude|chatgpt|mcp|python_ts|webhook)$",
    )
    description: str = Field(default="", max_length=240)
    color: str = Field(default="#1A2229", max_length=16)


class MemberUpsertRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    email: str = Field(..., min_length=3, max_length=120)
    role: str = Field(default="approver", pattern="^(admin|approver|auditor)$")
    allowed_projects: list[str] = Field(default_factory=lambda: ["*"])
    max_approval_eur: float | None = Field(default=None, ge=0)
    can_edit_policies: bool = False
    oidc_group: str | None = Field(default=None, max_length=80)


class ApprovalDecideRequest(BaseModel):
    decision: str = Field(..., pattern="^(approved|denied|revise)$")
    approver: str = Field(default="geschaeftsfuehrer@acme.de", min_length=1, max_length=120)
    edited_fields: dict[str, Any] | None = None
    guidance: str | None = Field(default=None, max_length=1000)
    selected_choice: str | None = Field(default=None, max_length=200)
    human_text_response: str | None = Field(default=None, max_length=4000)
    otp_code: str | None = Field(default=None, max_length=16)
    grant_jit_minutes: int | None = Field(default=None, ge=5, le=240)
    remember_rule: bool = False


class BatchApproveRequest(BaseModel):
    approval_ids: list[str] = Field(..., min_length=1, max_length=50)
    approver: str = Field(default="geschaeftsfuehrer@acme.de", min_length=1, max_length=120)


class DraftUpdateRequest(BaseModel):
    edited_fields: dict[str, Any] | None = None
    assets: list[dict[str, Any]] | None = None
    agent_summary: str | None = Field(default=None, max_length=2000)
    actor: str = Field(default="mcp-agent", max_length=120)


class McpSettingsUpdateRequest(BaseModel):
    enabled: bool | None = None
    allow_read: bool | None = None
    allow_request: bool | None = None
    allow_edit_draft: bool | None = None
    allow_decide: bool | None = None
    allow_retrigger: bool | None = None
    allow_admin_config: bool | None = None
    actor: str = Field(default="geschaeftsfuehrer@acme.de", max_length=120)


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    scopes: list[str] = Field(default_factory=lambda: ["approvals:read", "approvals:write"])
    expires_in_days: int | None = Field(default=90, ge=1, le=3650)
    actor: str = Field(default="geschaeftsfuehrer@acme.de", max_length=120)


class PolicyYamlUpdateRequest(BaseModel):
    yaml_content: str = Field(..., min_length=1, max_length=200000)
    actor: str = Field(default="geschaeftsfuehrer@acme.de", max_length=120)


class RuleTimeoutUpdateRequest(BaseModel):
    expires_in_minutes: int = Field(..., ge=1, le=43200)
    on_expire: str = Field(..., pattern="^(deny|approve)$")
    actor: str = Field(default="geschaeftsfuehrer@acme.de", max_length=120)


class SpamSettingsUpdateRequest(BaseModel):
    enabled: bool | None = None
    max_per_minute_per_source: int | None = Field(default=None, ge=0, le=10000)
    max_per_hour_per_project: int | None = Field(default=None, ge=0, le=100000)
    max_pending_per_project: int | None = Field(default=None, ge=0, le=100000)
    dedupe_window_seconds: int | None = Field(default=None, ge=0, le=86400)
    actor: str = Field(default="geschaeftsfuehrer@acme.de", max_length=120)


class AttachmentUploadRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=200)
    mime_type: str = Field(default="application/octet-stream", max_length=120)
    content_base64: str = Field(..., min_length=1)


class ThresholdUpdateRequest(BaseModel):
    value: float
    actor: str = Field(default="admin@acme.de", max_length=120)


class RuleModeUpdateRequest(BaseModel):
    mode: str = Field(..., pattern="^(enforce|shadow)$")
    actor: str = Field(default="admin@acme.de", max_length=120)


class RuleApprovalsUpdateRequest(BaseModel):
    required_approvals: int = Field(..., ge=1, le=5)
    actor: str = Field(default="admin@acme.de", max_length=120)


class VerifyTokenRequest(BaseModel):
    token: str
    payload: dict[str, Any] | None = None


class LearnedRuleCreateRequest(BaseModel):
    action: str
    match_field: str
    match_value: str
    max_amount_eur: float | None = None
    created_by: str = "geschaeftsfuehrer@acme.de"


# --- Auth Helper ---

def resolve_api_key_identity(x_api_key: str | None) -> dict[str, Any] | None:
    if not x_api_key:
        return None
    if x_api_key == settings.api_key:
        return {
            "kind": "bootstrap",
            "name": "Bootstrap Root Key",
            "scopes": ["admin:config", "approvals:read", "approvals:write", "approvals:decide"],
        }
    scoped = db.verify_api_key(x_api_key)
    if scoped:
        return {"kind": "scoped", **scoped}
    proj = db.get_project_by_api_key(x_api_key)
    if proj:
        return {
            "kind": "project",
            "name": proj["name"],
            "project_id": proj["id"],
            "scopes": ["approvals:read", "approvals:write"],
        }
    return None


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if x_api_key:
        if resolve_api_key_identity(x_api_key) is not None:
            return
        raise HTTPException(status_code=401, detail="Invalid, expired, or revoked X-API-Key")
    if settings.is_demo:
        return
    raise HTTPException(status_code=401, detail="Missing X-API-Key")


def require_admin_config(x_api_key: str | None, actor: str | None = None) -> dict[str, Any]:
    """Enforce admin:config scope for API/MCP runtime config changes (or local admin role in demo UI)."""
    if x_api_key:
        ident = resolve_api_key_identity(x_api_key)
        if not ident:
            raise HTTPException(status_code=401, detail="Invalid, expired, or revoked X-API-Key")
        if "admin:config" not in ident.get("scopes", []):
            raise HTTPException(status_code=403, detail="API key lacks required 'admin:config' scope")
        return ident
    if settings.is_demo:
        if actor:
            mem = db.get_member_by_email(actor)
            if mem and mem.get("role") != "admin":
                raise HTTPException(status_code=403, detail=f"Nur Admins dürfen die Runtime-Konfiguration ändern (Rolle: {mem['role']}).")
        return {"kind": "demo_ui", "name": actor or "demo-admin", "scopes": ["admin:config"]}
    raise HTTPException(status_code=401, detail="Admin configuration requires an X-API-Key with 'admin:config' scope")


# --- Core Approval Creation Logic ---

_spam_blocked_total: int = 0
_spam_recent_blocks: list[dict[str, Any]] = []
_spam_last_audit_by_key: dict[str, int] = {}


def create_approval_internal(req: ApprovalCreateRequest, *, bypass_spam: bool = False) -> dict[str, Any]:
    global _spam_blocked_total
    now = int(time.time())
    if req.resume_url:
        ok, err = settings.is_resume_url_allowed(req.resume_url)
        if not ok:
            raise HTTPException(status_code=400, detail=f"Blocked resume_url: {err}")

    if not bypass_spam:
        pre_hash = hash_payload(req.payload)
        allowed, reason, retry_after = db.check_spam_limits(
            project_id=req.project_id,
            source=req.source,
            action=req.action,
            payload_hash=pre_hash,
        )
        if not allowed:
            _spam_blocked_total += 1
            _spam_recent_blocks.insert(
                0,
                {
                    "timestamp": now,
                    "project_id": req.project_id,
                    "source": req.source,
                    "action": req.action,
                    "reason": reason,
                },
            )
            del _spam_recent_blocks[10:]
            audit_key = f"{req.source}:{req.action}"
            if now - _spam_last_audit_by_key.get(audit_key, 0) >= 60:
                _spam_last_audit_by_key[audit_key] = now
                db.append_audit(
                    event_type="spam_rate_limit_blocked",
                    action=req.action,
                    actor=req.requester,
                    decision="rate_limited",
                    payload_hash=pre_hash,
                    details={"source": req.source, "project_id": req.project_id, "reason": reason},
                )
            raise HTTPException(
                status_code=429,
                detail=reason,
                headers={"Retry-After": str(retry_after)},
            )

    decision = policy_engine.evaluate(
        action=req.action,
        payload=req.payload,
        threshold_overrides=db.get_thresholds(),
        mode_overrides=db.get_rule_mode_overrides(),
        approval_count_overrides=db.get_rule_approval_overrides(),
        timeout_overrides=db.get_rule_timeout_overrides(),
        active_jit_grants=db.list_active_jit_grants(),
        learned_rules=db.list_learned_rules(),
    )

    p_hash = hash_payload(req.payload)
    approval_id = f"apr_{now}_{sha256_hex(f'{req.action}:{p_hash}:{time.time_ns()}')[:8]}"
    magic_token = generate_magic_token()

    version = 1
    if req.parent_id:
        parent = db.get_approval(req.parent_id)
        if parent:
            version = int(parent.get("version", 1)) + 1

    # Immediate allow / deny / shadow
    if decision.effect in ("allow", "deny"):
        status = "shadow_allowed" if decision.mode == "shadow" else (
            "auto_allowed" if decision.effect == "allow" else "auto_denied"
        )
        token = (
            keyring.issue_approval_token(
                approval_id=approval_id,
                action=req.action,
                payload_hash=p_hash,
                decision=status,
                approver=f"policy:{decision.rule_id}",
            )
            if decision.effect == "allow"
            else None
        )
        record = {
            "id": approval_id,
            "workspace_id": req.workspace_id,
            "project_id": req.project_id,
            "action": req.action,
            "rule_id": decision.rule_id,
            "mode": decision.mode,
            "status": status,
            "risk_level": decision.risk_level,
            "blast_radius": decision.blast_radius,
            "agent_summary": req.agent_summary,
            "source": req.source,
            "requester": req.requester,
            "payload_json": _dumps(req.payload),
            "edited_payload_json": None,
            "diff_json": None,
            "display_fields_json": _dumps(decision.display_fields),
            "editable_fields_json": _dumps(decision.editable_fields),
            "payload_hash": p_hash,
            "magic_token": magic_token,
            "require_step_up": "none",
            "otp_code": None,
            "forbid_self_approval": 1 if decision.forbid_self_approval else 0,
            "resume_url": req.resume_url,
            "callback_status": "none",
            "callback_attempts": 0,
            "callback_last_error": None,
            "decision": status,
            "approver": f"policy:{decision.rule_id}",
            "guidance": decision.reason,
            "approval_token": token,
            "version": version,
            "parent_id": req.parent_id,
            "remind_after_at": None,
            "reminded_at": None,
            "escalate_to": decision.escalate_to,
            "expires_at": now + decision.expires_in_minutes * 60,
            "created_at": now,
            "decided_at": now,
        }
        db.insert_approval(record)
        db.append_audit(
            event_type="policy_auto_decision",
            action=req.action,
            actor=f"policy:{decision.rule_id}",
            approval_id=approval_id,
            decision=status,
            payload_hash=p_hash,
            details={
                "rule_id": decision.rule_id,
                "mode": decision.mode,
                "shadow_would_be": decision.shadow_would_be,
                "reason": decision.reason,
                "source": req.source,
            },
        )
        return {
            "approval_id": approval_id,
            "status": status,
            "decision": status,
            "rule_id": decision.rule_id,
            "mode": decision.mode,
            "shadow_would_be": decision.shadow_would_be,
            "reason": decision.reason,
            "approval_token": token,
            "payload_hash": p_hash,
            "magic_url": f"{settings.base_url}/m/{magic_token}",
        }

    # Pending human approval
    otp_code = generate_otp() if decision.require_step_up == "otp" else None
    remind_at = (
        now + decision.remind_after_minutes * 60 if decision.remind_after_minutes else None
    )
    record = {
        "id": approval_id,
        "workspace_id": req.workspace_id,
        "project_id": req.project_id,
        "action": req.action,
        "rule_id": decision.rule_id,
        "mode": decision.mode,
        "status": "pending",
        "risk_level": decision.risk_level,
        "blast_radius": decision.blast_radius,
        "agent_summary": req.agent_summary,
        "source": req.source,
        "requester": req.requester,
        "payload_json": _dumps(req.payload),
        "edited_payload_json": None,
        "diff_json": None,
        "display_fields_json": _dumps(decision.display_fields),
        "editable_fields_json": _dumps(decision.editable_fields),
        "payload_hash": p_hash,
        "magic_token": magic_token,
        "require_step_up": decision.require_step_up,
        "required_approvals": decision.required_approvals,
        "approvals_list_json": "[]",
        "run_id": req.run_id or approval_id,
        "run_title": req.run_title,
        "step_index": req.step_index,
        "step_name": req.step_name,
        "pipeline_steps_json": _dumps(req.pipeline_steps),
        "allow_retrigger": 1 if req.allow_retrigger else 0,
        "input_mode": req.input_mode,
        "choices_json": _dumps(req.choices),
        "selected_choice": None,
        "human_text_response": None,
        "assets_json": _dumps(req.assets),
        "icon": req.icon,
        "otp_code": otp_code,
        "forbid_self_approval": 1 if decision.forbid_self_approval else 0,
        "resume_url": req.resume_url,
        "callback_status": "waiting" if req.resume_url else "none",
        "callback_attempts": 0,
        "callback_last_error": None,
        "decision": None,
        "approver": None,
        "guidance": None,
        "approval_token": None,
        "version": version,
        "parent_id": req.parent_id,
        "remind_after_at": remind_at,
        "reminded_at": None,
        "escalate_to": decision.escalate_to,
        "expires_at": now + decision.expires_in_minutes * 60,
        "on_expire": decision.on_expire,
        "created_at": now,
        "decided_at": None,
    }
    db.insert_approval(record)
    db.append_audit(
        event_type="approval_requested",
        action=req.action,
        actor=req.requester,
        approval_id=approval_id,
        decision="pending",
        payload_hash=p_hash,
        details={
            "rule_id": decision.rule_id,
            "risk_level": decision.risk_level,
            "require_step_up": decision.require_step_up,
            "source": req.source,
            "version": version,
        },
    )
    return {
        "approval_id": approval_id,
        "status": "pending",
        "rule_id": decision.rule_id,
        "risk_level": decision.risk_level,
        "require_step_up": decision.require_step_up,
        "payload_hash": p_hash,
        "magic_url": f"{settings.base_url}/m/{magic_token}",
        "expires_at": record["expires_at"],
    }


def _dumps(obj: Any) -> str:
    import json
    return json.dumps(obj, ensure_ascii=False)


def _seed_pipeline(
    entries: list[dict[str, Any]], run_id_override: str | None = None
) -> list[dict[str, Any]]:
    created: list[dict[str, Any]] = []
    for entry in entries:
        req_data = dict(entry["request"])
        if run_id_override:
            req_data["run_id"] = run_id_override
        res = create_approval_internal(ApprovalCreateRequest(**req_data), bypass_spam=True)
        pre = entry.get("pre_decide")
        if pre:
            aid = res["approval_id"]
            p_hash = res["payload_hash"]
            token = keyring.issue_approval_token(
                approval_id=aid,
                action=req_data["action"],
                payload_hash=p_hash,
                decision="approved",
                approver=pre["approver"],
            )
            db.atomic_decide(
                approval_id=aid,
                new_status="approved",
                decision="approved",
                approver=pre["approver"],
                approvals_list=[
                    {
                        "approver": pre["approver"],
                        "approver_name": pre["approver_name"],
                        "decided_at": int(time.time()),
                    }
                ],
                selected_choice=pre.get("selected_choice"),
                human_text_response=pre.get("human_text_response"),
                guidance=None,
                edited_payload=None,
                diff=None,
                final_hash=p_hash,
                approval_token=token,
            )
            db.append_audit(
                event_type="human_approved",
                action=req_data["action"],
                actor=pre["approver"],
                approval_id=aid,
                decision="approved",
                payload_hash=p_hash,
                details={
                    "selected_choice": pre.get("selected_choice"),
                    "human_text_response": pre.get("human_text_response"),
                    "run_id": req_data.get("run_id"),
                    "step_index": req_data.get("step_index"),
                },
            )
            res["status"] = "approved"
        created.append(res)
    return created


def _seed_editorial_pipeline(run_id_override: str | None = None) -> list[dict[str, Any]]:
    return _seed_pipeline(DEMO_EDITORIAL_PIPELINE, run_id_override=run_id_override)


def _seed_demo_if_empty() -> None:
    if not settings.seed_demo:
        return
    if len(db.list_projects()) == 0:
        for proj in DEMO_PROJECTS:
            db.create_project(**proj)
    else:
        for proj in DEMO_PROJECTS:
            if db.get_project(proj["project_id"]) is None:
                db.create_project(**proj)
    if len(db.list_members()) == 0:
        for mem in DEMO_MEMBERS:
            db.upsert_member(**mem)
    if len(db.list_approvals(limit=1)) == 0:
        for key in (
            "crm_bulk_delete_denied",
            "crm_deal_shadow",
            "invoice_batch_1",
            "invoice_batch_2",
            "invoice_batch_3",
            "vip_email_edit",
            "stripe_refund_otp",
        ):
            s = DEMO_SCENARIOS[key]
            create_approval_internal(ApprovalCreateRequest(**s))
    if len(db.list_run_approvals("run_launch_campaign_01")) == 0:
        _seed_editorial_pipeline()
    if len(db.list_run_approvals("run_q4_newsletter_release")) == 0:
        create_approval_internal(ApprovalCreateRequest(**DEMO_SCENARIOS["editorial_rich_attachments"]), bypass_spam=True)
    if len(db.list_run_approvals("run_daily_blog_2026_12_09")) == 0:
        _seed_pipeline(DEMO_DAILY_BLOG_PIPELINE)
    if db.query_approvals(category="incident", page=1, page_size=1)["pagination"]["total_filtered"] == 0:
        create_approval_internal(ApprovalCreateRequest(**DEMO_SCENARIOS["agent_incident_rate_limit"]), bypass_spam=True)


def sweep_expired_approvals() -> list[dict[str, Any]]:
    """Auto-approve or auto-decline pending approvals whose expires_at deadline has passed."""
    expired = db.list_expired_pending_approvals()
    resolved: list[dict[str, Any]] = []
    for item in expired:
        on_expire = str(item.get("on_expire") or "deny")
        if on_expire == "approve":
            new_status = "auto_allowed"
            decision_val = "approved"
            event_type = "timeout_auto_approved"
            token = keyring.issue_approval_token(
                approval_id=item["id"],
                action=item["action"],
                payload_hash=item["payload_hash"],
                decision="auto_allowed",
                approver="policy:timeout",
            )
            guidance = "Automatisch freigegeben nach Ablauf des konfigurierten Timeouts."
        else:
            new_status = "auto_denied"
            decision_val = "denied"
            event_type = "timeout_auto_denied"
            token = None
            guidance = "Automatisch abgelehnt nach Ablauf des konfigurierten Timeouts."

        ok, _ = db.atomic_decide(
            approval_id=item["id"],
            new_status=new_status,
            decision=decision_val,
            approver="policy:timeout",
            edited_payload=None,
            diff=None,
            final_hash=item["payload_hash"],
            guidance=guidance,
            approval_token=token,
        )
        if not ok:
            continue
        db.append_audit(
            event_type=event_type,
            action=item["action"],
            actor="policy:timeout",
            approval_id=item["id"],
            decision=new_status,
            payload_hash=item["payload_hash"],
            details={"rule_id": item.get("rule_id"), "on_expire": on_expire, "expires_at": item.get("expires_at")},
        )
        resolved.append({"approval_id": item["id"], "status": new_status, "on_expire": on_expire})
    return resolved


async def _expiry_sweeper_loop() -> None:
    while True:
        try:
            sweep_expired_approvals()
        except Exception:
            pass
        await asyncio.sleep(15)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _seed_demo_if_empty()
    sweeper = asyncio.create_task(_expiry_sweeper_loop())
    try:
        yield
    finally:
        sweeper.cancel()


app = FastAPI(
    title="CalmGate",
    description="Open-source Human-in-the-Loop Approval Gate & Ed25519 Audit Ledger for n8n, AI Agents & MCP.",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# --- UI Routes ---

@app.get("/", response_class=HTMLResponse)
def index_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/m/{magic_token}", response_class=HTMLResponse)
def magic_link_page(magic_token: str) -> FileResponse:
    return FileResponse(STATIC_DIR / "magic.html")


# --- Core REST API ---

@app.get("/v1/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "version": "1.0.0",
        "mode": settings.mode,
        "public_key": keyring.public_key_b64,
        "allowed_resume_hosts": list(settings.allowed_resume_hosts),
    }


@app.post("/v1/approvals", dependencies=[Depends(require_api_key)])
def create_approval(
    req: ApprovalCreateRequest,
    background_tasks: BackgroundTasks,
    x_api_key: str | None = Header(default=None),
) -> dict[str, Any]:
    if x_api_key:
        proj = db.get_project_by_api_key(x_api_key)
        if proj:
            req.project_id = proj["id"]
    result = create_approval_internal(req)
    # Push native Slack / Microsoft Teams cards if webhooks are configured
    if result["status"] == "pending" and (settings.slack_webhook_url or settings.teams_webhook_url):
        full_item = db.get_approval(result["approval_id"])
        if full_item:
            background_tasks.add_task(
                dispatch_chat_cards,
                item=full_item,
                magic_url=result["magic_url"],
                slack_webhook_url=settings.slack_webhook_url,
                teams_webhook_url=settings.teams_webhook_url,
            )
    # If auto-decided AND caller passed an n8n resume_url, fire callback immediately!
    if req.resume_url and result["status"] in ("auto_allowed", "auto_denied", "shadow_allowed"):
        background_tasks.add_task(
            deliver_resume_callback,
            db=db,
            settings=settings,
            approval_id=result["approval_id"],
            resume_url=req.resume_url,
            body={
                "approval_id": result["approval_id"],
                "decision": result["status"],
                "approved": result["status"] in ("auto_allowed", "shadow_allowed"),
                "payload": req.payload,
                "payload_hash": result["payload_hash"],
                "approval_token": result.get("approval_token"),
            },
        )
    return result


@app.get("/v1/approvals")
def list_approvals(
    status: str = Query(default="all"),
    project_id: str = Query(default="all"),
    q: str | None = Query(default=None),
    risk: str = Query(default="all"),
    category: str = Query(default="all"),
    sort: str = Query(default="newest"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    limit: int | None = Query(default=None, ge=1, le=500),
) -> dict[str, Any]:
    effective_size = limit if limit is not None else page_size
    res = db.query_approvals(
        status=status,
        project_id=project_id,
        q=q,
        risk=risk,
        category=category,
        sort=sort,
        page=page,
        page_size=effective_size,
    )
    for item in res["items"]:
        item["magic_url"] = f"{settings.base_url}/m/{item['magic_token']}"
        if not settings.is_demo:
            item["otp_code"] = None
    return {
        "items": res["items"],
        "counts": res["counts"],
        "pagination": res["pagination"],
        "search": res["search"],
        "mode": settings.mode,
    }


def _create_incident_internal(req: IncidentReportRequest) -> dict[str, Any]:
    choices = req.suggested_actions or [
        {"id": "retry_step", "label": "Schritt erneut ausführen (Retry)", "description": "Fehlgeschlagenen Aufruf noch einmal versuchen."},
        {"id": "skip_step", "label": "Überspringen & fortfahren", "description": "Mit Fallback-Wert oder nächstem Schritt weitermachen."},
        {"id": "abort_run", "label": "Prozess sicher abbrechen", "description": "Pipeline sauber stoppen ohne weitere Aktionen."},
    ]
    return create_approval_internal(
        ApprovalCreateRequest(
            project_id=req.project_id,
            action="incident.pipeline_error",
            source=req.source,
            requester=req.requester,
            agent_summary=f"Fail-Safe Incident: {req.title} ({req.error_code})",
            resume_url=req.resume_url,
            run_id=req.run_id,
            run_title=req.run_title,
            step_index=req.step_index,
            step_name=req.step_name or f"Fehler: {req.failed_step}",
            pipeline_steps=req.pipeline_steps,
            allow_retrigger=False,
            input_mode="hybrid",
            choices=choices,
            icon="incident",
            payload={
                "title": req.title,
                "error_code": req.error_code,
                "error_message": req.error_message,
                "failed_step": req.failed_step,
                "context": req.context,
            },
        )
    )


@app.post("/v1/incidents", dependencies=[Depends(require_api_key)])
def report_incident(
    req: IncidentReportRequest,
    x_api_key: str | None = Header(default=None),
) -> dict[str, Any]:
    """Agent Fail-Safe endpoint: report a pipeline or connection error to CalmGate for human recovery."""
    if x_api_key:
        proj = db.get_project_by_api_key(x_api_key)
        if proj:
            req.project_id = proj["id"]
    return _create_incident_internal(req)


@app.post("/v1/approvals/{approval_id}/retry-callback")
async def retry_approval_callback(
    approval_id: str,
    actor: str = Query(default="geschaeftsfuehrer@acme.de"),
) -> dict[str, Any]:
    """Manually retry a failed or pending outbound resume_url callback and return transparent debug status."""
    item = db.get_approval(approval_id)
    if not item:
        raise HTTPException(status_code=404, detail="Approval not found")
    if not item.get("resume_url"):
        raise HTTPException(status_code=400, detail="Dieser Vorgang hat keine resume_url konfiguriert.")
    body = {
        "approval_id": item["id"],
        "decision": item.get("decision") or item["status"],
        "approved": item["status"] in ("approved", "auto_allowed", "shadow_allowed"),
        "payload": item.get("edited_payload") or item["payload"],
        "payload_hash": item["payload_hash"],
        "approval_token": item.get("approval_token"),
        "selected_choice": item.get("selected_choice"),
        "human_text_response": item.get("human_text_response"),
        "guidance": item.get("guidance"),
    }
    await deliver_resume_callback(
        db=db,
        settings=settings,
        approval_id=item["id"],
        resume_url=item["resume_url"],
        body=body,
    )
    updated = db.get_approval(approval_id)
    db.append_audit(
        event_type="callback_manual_retry",
        action=item["action"],
        actor=actor,
        approval_id=approval_id,
        decision=updated["callback_status"] if updated else "unknown",
        details={
            "resume_url": item["resume_url"],
            "callback_status": updated["callback_status"] if updated else None,
            "callback_last_error": updated["callback_last_error"] if updated else None,
        },
    )
    return {
        "approval_id": approval_id,
        "callback_status": updated["callback_status"] if updated else "unknown",
        "callback_attempts": updated["callback_attempts"] if updated else 0,
        "callback_last_error": updated["callback_last_error"] if updated else None,
    }


@app.get("/v1/approvals/{approval_id}")
def get_approval(approval_id: str) -> dict[str, Any]:
    item = db.get_approval(approval_id)
    if not item:
        raise HTTPException(status_code=404, detail="Approval not found")
    item["magic_url"] = f"{settings.base_url}/m/{item['magic_token']}"
    if not settings.is_demo:
        item["otp_code"] = None
    return item


@app.get("/v1/approvals/{approval_id}/cards")
def get_approval_cards(approval_id: str) -> dict[str, Any]:
    """Return native Slack Block Kit and Microsoft Teams Adaptive Card payloads for an approval."""
    item = db.get_approval(approval_id)
    if not item:
        raise HTTPException(status_code=404, detail="Approval not found")
    magic_url = f"{settings.base_url}/m/{item['magic_token']}"
    return {
        "approval_id": approval_id,
        "slack": build_slack_block_kit(item, magic_url),
        "teams": build_teams_adaptive_card(item, magic_url),
    }


@app.post("/v1/integrations/slack/interact")
async def slack_interact(request: Request, background_tasks: BackgroundTasks) -> dict[str, Any]:
    """Handle interactive Approve/Deny button clicks from Slack Block Kit cards."""
    import json
    from urllib.parse import parse_qs

    raw_body = await request.body()
    if settings.slack_signing_secret:
        ts = request.headers.get("X-Slack-Request-Timestamp", "")
        sig = request.headers.get("X-Slack-Signature", "")
        if not verify_slack_signature(settings.slack_signing_secret, ts, raw_body, sig):
            raise HTTPException(status_code=401, detail="Invalid Slack signature")

    form = parse_qs(raw_body.decode("utf-8"))
    payload_raw = (form.get("payload") or [""])[0]
    if not payload_raw:
        raise HTTPException(status_code=400, detail="Missing Slack payload")
    slack_data = json.loads(payload_raw)
    actions = slack_data.get("actions") or []
    if not actions:
        return {"text": "No action received."}
    act = actions[0]
    action_id = act.get("action_id", "")
    approval_id = act.get("value", "")
    user_info = slack_data.get("user") or {}
    actor = user_info.get("username") or user_info.get("name") or user_info.get("id") or "slack-user"

    if action_id not in ("calmgate_approve", "calmgate_deny"):
        return {"text": "Opened in CalmGate."}

    item = db.get_approval(approval_id)
    if not item:
        return {"text": f"Approval {approval_id} not found."}

    decision = "approved" if action_id == "calmgate_approve" else "denied"
    res = _process_decision(
        item,
        ApprovalDecideRequest(decision=decision, approver=f"slack:{actor}"),
        background_tasks,
    )
    return {
        "replace_original": False,
        "text": f"CalmGate: `{approval_id}` marked as *{res['status']}* by `{actor}`.",
    }


@app.get("/v1/magic/{magic_token}")
def get_approval_by_magic(magic_token: str) -> dict[str, Any]:
    item = db.get_approval_by_magic_token(magic_token)
    if not item:
        raise HTTPException(status_code=404, detail="Magic link not found or expired")
    if not settings.is_demo:
        item["otp_code"] = None
    return item


def _process_decision(
    item: dict[str, Any],
    req: ApprovalDecideRequest,
    background_tasks: BackgroundTasks,
) -> dict[str, Any]:
    if item["status"] != "pending":
        raise HTTPException(status_code=409, detail=f"Approval is already '{item['status']}' (idempotency lock)")
    if int(time.time()) > int(item["expires_at"]):
        raise HTTPException(status_code=410, detail="Approval expired (fail-closed -> denied)")

    # Separation of duties check
    if item["forbid_self_approval"] and req.approver.strip().lower() == item["requester"].strip().lower():
        raise HTTPException(
            status_code=403,
            detail="Separation of Duties: requester cannot approve their own action.",
        )

    # RBAC check (Role, Project Scope & Approval Limit)
    member = db.get_member_by_email(req.approver)
    if member:
        if member["role"] == "auditor":
            raise HTTPException(
                status_code=403,
                detail=f"{member['name']} hat die Rolle 'Auditor' (nur Lesezugriff) und darf nichts freigeben.",
            )
        allowed_projects = member.get("allowed_projects") or []
        if "*" not in allowed_projects and item.get("project_id") not in allowed_projects:
            raise HTTPException(
                status_code=403,
                detail=f"{member['name']} hat kein Freigaberecht für dieses Projekt ({item.get('project_id')}).",
            )
        max_eur = member.get("max_approval_eur")
        amt_eur = item["payload"].get("amount_eur")
        if req.decision == "approved" and max_eur is not None and amt_eur is not None:
            if float(amt_eur) > float(max_eur):
                raise HTTPException(
                    status_code=403,
                    detail=f"Freigabe-Limit überschritten: {member['name']} darf bis €{max_eur:.0f} freigeben (Vorgang: €{float(amt_eur):.2f}). Bitte an Admin/GF eskalieren.",
                )

    # Step-up OTP verification on approvals
    if req.decision == "approved" and item["require_step_up"] == "otp":
        expected_otp = db.get_approval(item["id"])["otp_code"]
        if not req.otp_code or req.otp_code.strip() != str(expected_otp):
            raise HTTPException(status_code=403, detail="Invalid or missing 6-digit Step-Up OTP code.")

    # Safe Edit & Approve (strict allowlist!)
    final_payload = dict(item["payload"])
    diff: dict[str, Any] = {}
    if req.decision == "approved" and req.edited_fields:
        allowed_fields = set(item["editable_fields"])
        for k, v in req.edited_fields.items():
            if k not in allowed_fields:
                raise HTTPException(
                    status_code=403,
                    detail=f"Field '{k}' is read-only and not in policy editable_fields allowlist.",
                )
            if final_payload.get(k) != v:
                diff[k] = {"before": final_payload.get(k), "after": v}
                final_payload[k] = v

    final_hash = hash_payload(final_payload)
    new_status = "approved" if req.decision == "approved" else ("revise" if req.decision == "revise" else "denied")

    # Multi-Approval Quorum check (Vier-/Sechs-Augen-Prinzip)
    existing_approvals: list[dict[str, Any]] = list(item.get("approvals_list") or [])
    required_approvals = int(item.get("required_approvals") or 1)
    if req.decision == "approved":
        already_signed = any(
            str(a.get("approver", "")).strip().lower() == req.approver.strip().lower()
            for a in existing_approvals
        )
        if already_signed:
            raise HTTPException(
                status_code=409,
                detail="Du hast diesen Vorgang bereits freigegeben — eine weitere Person muss gegenzeichnen.",
            )
        approver_name = member["name"] if member else req.approver
        existing_approvals.append(
            {
                "approver": req.approver,
                "approver_name": approver_name,
                "decided_at": int(time.time()),
            }
        )
        if len(existing_approvals) < required_approvals:
            ok, err = db.record_partial_approval(
                approval_id=item["id"],
                approvals_list=existing_approvals,
                edited_payload=final_payload if diff else None,
                diff=diff if diff else None,
                final_hash=final_hash,
            )
            if not ok:
                raise HTTPException(status_code=409, detail=err)
            db.append_audit(
                event_type="human_partial_approved",
                action=item["action"],
                actor=req.approver,
                approval_id=item["id"],
                decision="partial_approved",
                payload_hash=final_hash,
                details={
                    "approvals_count": len(existing_approvals),
                    "required_approvals": required_approvals,
                    "edited": bool(diff),
                },
            )
            return {
                "approval_id": item["id"],
                "status": "partial_approved",
                "approved": False,
                "approvals_count": len(existing_approvals),
                "required_approvals": required_approvals,
                "approvals_list": existing_approvals,
                "payload": final_payload,
                "payload_hash": final_hash,
            }

    approval_token = (
        keyring.issue_approval_token(
            approval_id=item["id"],
            action=item["action"],
            payload_hash=final_hash,
            decision=new_status,
            approver=req.approver,
        )
        if req.decision == "approved"
        else None
    )

    # Require choice selection when input_mode demands multiple_choice
    if req.decision == "approved" and item.get("input_mode") == "multiple_choice" and not req.selected_choice:
        raise HTTPException(status_code=400, detail="Bitte wähle eine der Optionen aus, bevor du fortfährst.")

    ok, err = db.atomic_decide(
        approval_id=item["id"],
        new_status=new_status,
        decision=req.decision,
        approver=req.approver,
        approvals_list=existing_approvals if req.decision == "approved" else None,
        selected_choice=req.selected_choice,
        human_text_response=req.human_text_response,
        edited_payload=final_payload if diff else None,
        diff=diff if diff else None,
        final_hash=final_hash,
        guidance=req.guidance,
        approval_token=approval_token,
    )
    if not ok:
        raise HTTPException(status_code=409, detail=err)

    db.append_audit(
        event_type=f"human_{new_status}",
        action=item["action"],
        actor=req.approver,
        approval_id=item["id"],
        decision=new_status,
        payload_hash=final_hash,
        details={
            "edited": bool(diff),
            "diff": diff,
            "guidance": req.guidance,
            "selected_choice": req.selected_choice,
            "human_text_response": req.human_text_response,
            "step_up_used": item["require_step_up"] if req.decision == "approved" else "none",
            "version": item["version"],
        },
    )

    # Optional temporary JIT pass
    jit_grant = None
    if req.decision == "approved" and req.grant_jit_minutes:
        jit_grant = db.create_jit_grant(
            action=item["action"],
            granted_by=req.approver,
            duration_minutes=req.grant_jit_minutes,
            reason=f"Granted from {item['id']}",
        )

    # Check if we should suggest "Approve & Remember"
    remember_suggestion = None
    if req.decision == "approved" and "vendor" in final_payload:
        vendor = str(final_payload["vendor"])
        similar_count = db.count_recent_similar_approvals(item["action"], "vendor", vendor)
        if req.remember_rule:
            db.create_learned_rule(
                action=item["action"],
                match_field="vendor",
                match_value=vendor,
                max_amount_eur=policy_engine.merged_thresholds(db.get_thresholds()).get(
                    "invoice_batch_limit", 200
                ),
                created_by=req.approver,
            )
        elif similar_count >= 2:
            remember_suggestion = {
                "action": item["action"],
                "match_field": "vendor",
                "match_value": vendor,
                "max_amount_eur": policy_engine.merged_thresholds(db.get_thresholds()).get(
                    "invoice_batch_limit", 200
                ),
                "similar_count": similar_count,
            }

    # Demo convenience: if "revise" with guidance on demo email, auto-create v2 revised proposal!
    revised_child = None
    if req.decision == "revise" and req.guidance and settings.is_demo and not item.get("resume_url"):
        new_payload = dict(item["payload"])
        if "body" in new_payload:
            new_payload["body"] = (
                f"{new_payload['body']}\n\n[KI-Korrektur nach Feedback: „{req.guidance}“]"
            )
        revised_child = create_approval_internal(
            ApprovalCreateRequest(
                action=item["action"],
                payload=new_payload,
                agent_summary=f"Überarbeitete v{int(item['version']) + 1} nach Feedback: {req.guidance}",
                source=item["source"],
                requester=item["requester"],
                parent_id=item["id"],
            )
        )

    # Fire outbound n8n resume callback if configured
    if item.get("resume_url"):
        background_tasks.add_task(
            deliver_resume_callback,
            db=db,
            settings=settings,
            approval_id=item["id"],
            resume_url=item["resume_url"],
            body={
                "approval_id": item["id"],
                "run_id": item.get("run_id"),
                "step_index": item.get("step_index"),
                "decision": new_status,
                "approved": req.decision == "approved",
                "approver": req.approver,
                "selected_choice": req.selected_choice,
                "human_text_response": req.human_text_response,
                "payload": final_payload,
                "diff": diff,
                "guidance": req.guidance,
                "payload_hash": final_hash,
                "approval_token": approval_token,
            },
        )

    return {
        "approval_id": item["id"],
        "status": new_status,
        "approved": req.decision == "approved",
        "payload": final_payload,
        "diff": diff,
        "payload_hash": final_hash,
        "approval_token": approval_token,
        "jit_grant": jit_grant,
        "remember_suggestion": remember_suggestion,
        "revised_child": revised_child,
    }


@app.post("/v1/approvals/{approval_id}/decide")
def decide_approval(
    approval_id: str, req: ApprovalDecideRequest, background_tasks: BackgroundTasks
) -> dict[str, Any]:
    item = db.get_approval(approval_id)
    if not item:
        raise HTTPException(status_code=404, detail="Approval not found")
    return _process_decision(item, req, background_tasks)


@app.post("/v1/magic/{magic_token}/decide")
def decide_by_magic_link(
    magic_token: str, req: ApprovalDecideRequest, background_tasks: BackgroundTasks
) -> dict[str, Any]:
    item = db.get_approval_by_magic_token(magic_token)
    if not item:
        raise HTTPException(status_code=404, detail="Magic link not found")
    return _process_decision(item, req, background_tasks)


@app.post("/v1/approvals/batch-approve")
def batch_approve(req: BatchApproveRequest, background_tasks: BackgroundTasks) -> dict[str, Any]:
    results = []
    remember_suggestion = None
    for aid in req.approval_ids:
        item = db.get_approval(aid)
        if not item or item["status"] != "pending":
            continue
        if item["require_step_up"] == "otp":
            results.append({"approval_id": aid, "skipped": True, "reason": "Requires Step-Up OTP"})
            continue
        res = _process_decision(
            item, ApprovalDecideRequest(decision="approved", approver=req.approver), background_tasks
        )
        if res.get("remember_suggestion"):
            remember_suggestion = res["remember_suggestion"]
        results.append({"approval_id": aid, "status": res["status"]})
    return {"processed": len(results), "results": results, "remember_suggestion": remember_suggestion}


@app.post("/v1/approvals/{approval_id}/retrigger")
def retrigger_gate(approval_id: str, req: RetriggerRequest) -> dict[str, Any]:
    item = db.get_approval(approval_id)
    if not item:
        raise HTTPException(status_code=404, detail="Approval not found")
    ok, err = db.retrigger_approval(approval_id, reason=req.reason)
    if not ok:
        raise HTTPException(status_code=400, detail=err)
    db.append_audit(
        event_type="gate_retriggered",
        action=item["action"],
        actor=req.actor,
        approval_id=approval_id,
        decision="retriggered",
        payload_hash=item["payload_hash"],
        details={
            "run_id": item.get("run_id"),
            "step_index": item.get("step_index"),
            "step_name": item.get("step_name"),
            "reason": req.reason,
        },
    )
    return {"approval_id": approval_id, "status": "pending", "retriggered": True}


@app.get("/v1/runs/{run_id}")
def get_pipeline_run(run_id: str) -> dict[str, Any]:
    steps = db.list_run_approvals(run_id)
    for s in steps:
        s["magic_url"] = f"{settings.base_url}/m/{s['magic_token']}"
        if not settings.is_demo:
            s["otp_code"] = None
    return {"run_id": run_id, "steps": steps}


@app.post("/v1/approvals/verify-token")
def verify_token(req: VerifyTokenRequest) -> dict[str, Any]:
    return keyring.verify_approval_token(req.token, expected_payload=req.payload)


# --- Audit Ledger ---

@app.get("/v1/audit")
def list_audit(limit: int = Query(default=100, le=500)) -> dict[str, Any]:
    return {
        "events": db.list_audit_events(limit=limit),
        "verification": db.verify_audit_chain(),
    }


@app.get("/v1/audit/verify")
def verify_audit() -> dict[str, Any]:
    return db.verify_audit_chain()


@app.get("/v1/audit/export")
def export_audit(format: str = Query(default="csv", pattern="^(csv|json)$")):
    events = db.list_audit_events(limit=1000)
    if format == "json":
        return JSONResponse(
            content={"verification": db.verify_audit_chain(), "events": events},
            headers={"Content-Disposition": "attachment; filename=calmgate-audit-ledger.json"},
        )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["seq", "created_at", "event_type", "approval_id", "action", "actor", "decision", "payload_hash", "entry_hash", "signature"]
    )
    for e in events:
        writer.writerow(
            [e["seq"], e["created_at"], e["event_type"], e["approval_id"], e["action"], e["actor"], e["decision"], e["payload_hash"], e["entry_hash"], e["signature"]]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=calmgate-audit-ledger.csv"},
    )


# --- Policies, Thresholds, Shadow Mode, JIT Grants & Learned Rules ---

@app.get("/v1/policy")
def get_policy() -> dict[str, Any]:
    db_thresholds = db.get_thresholds()
    mode_overrides = db.get_rule_mode_overrides()
    approval_overrides = db.get_rule_approval_overrides()
    timeout_overrides = db.get_rule_timeout_overrides()
    return {
        "default": policy_engine.raw.get("default", "deny"),
        "thresholds": policy_engine.merged_thresholds(db_thresholds),
        "rules": policy_engine.list_rules(mode_overrides, approval_overrides, timeout_overrides),
        "jit_grants": db.list_active_jit_grants(),
        "learned_rules": db.list_learned_rules(),
    }


@app.put("/v1/policy/rules/{rule_id}/timeout")
def update_rule_timeout(
    rule_id: str,
    req: RuleTimeoutUpdateRequest,
    x_api_key: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_config(x_api_key, actor=req.actor)
    db.set_rule_timeout(rule_id, req.expires_in_minutes, req.on_expire, actor=req.actor)
    return {
        "rule_id": rule_id,
        "expires_in_minutes": req.expires_in_minutes,
        "on_expire": req.on_expire,
        "status": "updated",
    }


@app.post("/v1/approvals/sweep-expired")
def trigger_expiry_sweep() -> dict[str, Any]:
    resolved = sweep_expired_approvals()
    return {"resolved_count": len(resolved), "resolved": resolved}


@app.put("/v1/policy/rules/{rule_id}/approvals")
def update_rule_approvals(rule_id: str, req: RuleApprovalsUpdateRequest) -> dict[str, Any]:
    db.set_rule_approvals(rule_id, req.required_approvals, req.actor)
    return {"rule_id": rule_id, "required_approvals": req.required_approvals, "status": "updated"}


@app.put("/v1/policy/thresholds/{key}")
def update_threshold(key: str, req: ThresholdUpdateRequest) -> dict[str, Any]:
    db.set_threshold(key, req.value, req.actor)
    return {"key": key, "value": req.value, "status": "updated"}


@app.put("/v1/policy/rules/{rule_id}/mode")
def update_rule_mode(rule_id: str, req: RuleModeUpdateRequest) -> dict[str, Any]:
    db.set_rule_mode(rule_id, req.mode, req.actor)
    return {"rule_id": rule_id, "mode": req.mode, "status": "updated"}


@app.delete("/v1/jit-grants/{grant_id}")
def revoke_jit(grant_id: str) -> dict[str, Any]:
    ok = db.revoke_jit_grant(grant_id, "admin@acme.de")
    if not ok:
        raise HTTPException(status_code=404, detail="JIT grant not found")
    return {"status": "revoked"}


@app.post("/v1/learned-rules")
def create_learned(req: LearnedRuleCreateRequest) -> dict[str, Any]:
    return db.create_learned_rule(
        action=req.action,
        match_field=req.match_field,
        match_value=req.match_value,
        max_amount_eur=req.max_amount_eur,
        created_by=req.created_by,
    )


@app.delete("/v1/learned-rules/{rule_id}")
def delete_learned(rule_id: str) -> dict[str, Any]:
    ok = db.delete_learned_rule(rule_id, "admin@acme.de")
    if not ok:
        raise HTTPException(status_code=404, detail="Learned rule not found")
    return {"status": "deleted"}


# --- Demo Playground Endpoints ---

@app.post("/v1/demo/trigger/{scenario_key}")
def trigger_demo(scenario_key: str) -> dict[str, Any]:
    if scenario_key == "daily_blog_pipeline":
        run_id = f"run_daily_blog_{int(time.time())}"
        items = _seed_pipeline(DEMO_DAILY_BLOG_PIPELINE, run_id_override=run_id)
        return {"triggered": len(items), "run_id": run_id, "items": items}
    if scenario_key == "editorial_pipeline":
        run_id = f"run_editorial_{int(time.time())}"
        items = _seed_editorial_pipeline(run_id_override=run_id)
        return {"triggered": len(items), "run_id": run_id, "items": items}
    if scenario_key == "all":
        created = []
        for k in (
            "crm_bulk_delete_denied",
            "crm_deal_shadow",
            "invoice_batch_1",
            "invoice_batch_2",
            "invoice_batch_3",
            "vip_email_edit",
            "stripe_refund_otp",
        ):
            created.append(create_approval_internal(ApprovalCreateRequest(**DEMO_SCENARIOS[k])))
        return {"triggered": len(created), "items": created}
    if scenario_key not in DEMO_SCENARIOS:
        raise HTTPException(status_code=404, detail=f"Unknown scenario '{scenario_key}'")
    return create_approval_internal(ApprovalCreateRequest(**DEMO_SCENARIOS[scenario_key]))


# --- Projects (Multi-Source Queues) ---

@app.get("/v1/projects")
def list_projects() -> dict[str, Any]:
    return {"projects": db.list_projects()}


@app.post("/v1/projects")
def create_project(req: ProjectCreateRequest) -> dict[str, Any]:
    proj = db.create_project(
        name=req.name,
        source_type=req.source_type,
        description=req.description,
        color=req.color,
    )
    db.append_audit(
        event_type="project_created",
        action=f"project.{req.source_type}",
        actor="admin@acme.de",
        details={"project_id": proj["id"], "name": req.name, "source_type": req.source_type},
    )
    return proj


@app.delete("/v1/projects/{project_id}")
def delete_project(project_id: str) -> dict[str, Any]:
    if not db.delete_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    return {"status": "deleted"}


@app.post("/v1/projects/{project_id}/test")
def test_project_event(project_id: str) -> dict[str, Any]:
    proj = db.get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    return create_approval_internal(
        ApprovalCreateRequest(
            project_id=proj["id"],
            action="email.send_external",
            source=f"{proj['source_type']}:{proj['name']}",
            requester=f"{proj['source_type']}-bot@acme.de",
            agent_summary=f"Test-Vorgang aus {proj['source_type'].upper()} für Projekt „{proj['name']}“.",
            payload={
                "to": "kunde@beispiel.de",
                "crm_account": f"Test-Kunde ({proj['name']})",
                "subject": f"[{proj['name']}] Live-Test aus {proj['source_type']}",
                "body": f"Hallo,\n\ndieser Test-Vorgang wurde direkt aus deiner {proj['source_type']}-Integration für das Projekt „{proj['name']}“ an CalmGate gesendet.",
            },
        )
    )


# --- Team Members, RBAC & OIDC/Keycloak ---

@app.get("/v1/members")
def list_members() -> dict[str, Any]:
    return {
        "members": db.list_members(),
        "oidc": {
            "enabled": bool(settings.oidc_issuer),
            "issuer": settings.oidc_issuer,
            "client_id": settings.oidc_client_id,
            "role_claim": settings.oidc_role_claim,
        },
    }


@app.post("/v1/members")
def upsert_member(req: MemberUpsertRequest) -> dict[str, Any]:
    member = db.upsert_member(
        name=req.name,
        email=req.email,
        role=req.role,
        allowed_projects=req.allowed_projects,
        max_approval_eur=req.max_approval_eur,
        can_edit_policies=req.can_edit_policies,
        oidc_group=req.oidc_group,
    )
    db.append_audit(
        event_type="member_updated",
        action="rbac.member.upsert",
        actor="admin@acme.de",
        details={
            "email": req.email,
            "role": req.role,
            "allowed_projects": req.allowed_projects,
            "max_approval_eur": req.max_approval_eur,
        },
    )
    return member


@app.delete("/v1/members/{member_id}")
def delete_member(member_id: str) -> dict[str, Any]:
    if not db.delete_member(member_id):
        raise HTTPException(status_code=404, detail="Member not found")
    return {"status": "deleted"}


# --- Draft Revision, Attachments & MCP Settings ---

def _apply_draft_update(approval_id: str, req: DraftUpdateRequest) -> dict[str, Any]:
    item = db.get_approval(approval_id)
    if not item:
        raise HTTPException(status_code=404, detail="Approval not found")
    if item["status"] != "pending":
        raise HTTPException(status_code=409, detail="Only pending approvals can be revised")

    final_payload = dict(item.get("edited_payload") or item["payload"])
    diff: dict[str, Any] = dict(item.get("diff") or {})
    if req.edited_fields:
        allowed_fields = set(item["editable_fields"])
        for k, v in req.edited_fields.items():
            if k not in allowed_fields:
                raise HTTPException(
                    status_code=403,
                    detail=f"Field '{k}' is read-only and not in policy editable_fields allowlist.",
                )
            if final_payload.get(k) != v:
                diff[k] = {"before": item["payload"].get(k), "after": v}
                final_payload[k] = v

    final_hash = hash_payload(final_payload)
    ok, err = db.update_approval_draft(
        approval_id=approval_id,
        edited_payload=final_payload if req.edited_fields else None,
        diff=diff if diff else None,
        final_hash=final_hash,
        assets=req.assets,
        agent_summary=req.agent_summary,
    )
    if not ok:
        raise HTTPException(status_code=409, detail=err)

    db.append_audit(
        event_type="draft_updated",
        action=item["action"],
        actor=req.actor,
        approval_id=approval_id,
        decision="pending",
        payload_hash=final_hash,
        details={
            "edited_fields": list((req.edited_fields or {}).keys()),
            "assets_updated": req.assets is not None,
        },
    )
    updated = db.get_approval(approval_id)
    return {"approval_id": approval_id, "status": "pending", "version": updated["version"], "item": updated}


@app.patch("/v1/approvals/{approval_id}/draft")
def update_draft(approval_id: str, req: DraftUpdateRequest) -> dict[str, Any]:
    """Revise editable fields and/or Rich-Text/HTML/file assets on a pending approval."""
    return _apply_draft_update(approval_id, req)


@app.get("/v1/mcp/settings")
def get_mcp_settings() -> dict[str, Any]:
    return {"settings": db.get_mcp_settings()}


@app.get("/v1/spam/settings")
def get_spam_settings() -> dict[str, Any]:
    return {
        "settings": db.get_spam_settings(),
        "blocked_total": _spam_blocked_total,
        "recent_blocks": _spam_recent_blocks,
    }


@app.put("/v1/spam/settings")
def put_spam_settings(
    req: SpamSettingsUpdateRequest,
    x_api_key: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_config(x_api_key, actor=req.actor)
    updates = {
        "enabled": req.enabled,
        "max_per_minute_per_source": req.max_per_minute_per_source,
        "max_per_hour_per_project": req.max_per_hour_per_project,
        "max_pending_per_project": req.max_pending_per_project,
        "dedupe_window_seconds": req.dedupe_window_seconds,
    }
    return {
        "settings": db.update_spam_settings(updates, actor=req.actor),
        "blocked_total": _spam_blocked_total,
        "recent_blocks": _spam_recent_blocks,
    }


@app.put("/v1/mcp/settings")
def put_mcp_settings(
    req: McpSettingsUpdateRequest,
    x_api_key: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_config(x_api_key, actor=req.actor)
    updates = {
        k: v
        for k, v in {
            "enabled": req.enabled,
            "allow_read": req.allow_read,
            "allow_request": req.allow_request,
            "allow_edit_draft": req.allow_edit_draft,
            "allow_decide": req.allow_decide,
            "allow_retrigger": req.allow_retrigger,
            "allow_admin_config": req.allow_admin_config,
        }.items()
        if v is not None
    }
    return {"settings": db.update_mcp_settings(updates, actor=req.actor)}


# --- Scoped API Keys (SHA-256 hashed, one-time reveal, expiration & revocation) ---

@app.get("/v1/api-keys")
def list_api_keys(x_api_key: str | None = Header(default=None)) -> dict[str, Any]:
    require_admin_config(x_api_key)
    return {
        "keys": db.list_api_keys(),
        "available_scopes": ["admin:config", "approvals:read", "approvals:write", "approvals:decide"],
    }


@app.post("/v1/api-keys")
def create_api_key(
    req: ApiKeyCreateRequest,
    x_api_key: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_config(x_api_key, actor=req.actor)
    return db.create_api_key(
        name=req.name,
        scopes=req.scopes,
        created_by=req.actor,
        expires_in_days=req.expires_in_days,
    )


@app.delete("/v1/api-keys/{key_id}")
def revoke_api_key(
    key_id: str,
    actor: str = Query(default="geschaeftsfuehrer@acme.de"),
    x_api_key: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_config(x_api_key, actor=actor)
    ok = db.revoke_api_key(key_id, actor=actor)
    if not ok:
        raise HTTPException(status_code=404, detail="API key not found or already revoked")
    return {"status": "revoked", "id": key_id}


# --- Runtime Policy Configuration (Hot-Reload via API, MCP Admin & UI) ---

@app.get("/v1/config/policy-yaml")
def get_policy_yaml(x_api_key: str | None = Header(default=None)) -> dict[str, Any]:
    require_admin_config(x_api_key)
    raw_yaml = policy_engine.get_raw_yaml()
    return {
        "yaml_content": raw_yaml,
        "sha256": sha256_hex(raw_yaml),
        "default": policy_engine.default_effect,
        "rules_count": len(policy_engine.rules),
        "thresholds": policy_engine.effective_thresholds(db.get_thresholds()),
        "mcp_settings": db.get_mcp_settings(),
    }


@app.post("/v1/config/policy-yaml/validate")
def validate_policy_yaml(
    req: PolicyYamlUpdateRequest,
    x_api_key: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_config(x_api_key, actor=req.actor)
    ok, parsed, err = policy_engine.validate_yaml(req.yaml_content)
    if not ok:
        return {"valid": False, "error": err}
    return {
        "valid": True,
        "default": (parsed or {}).get("default", "deny"),
        "rules_count": len((parsed or {}).get("rules", [])),
        "thresholds_count": len((parsed or {}).get("thresholds", {}) or {}),
    }


@app.put("/v1/config/policy-yaml")
def update_policy_yaml(
    req: PolicyYamlUpdateRequest,
    x_api_key: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_config(x_api_key, actor=req.actor)
    before_hash = sha256_hex(policy_engine.get_raw_yaml())
    ok, err = policy_engine.reload_from_yaml(req.yaml_content)
    if not ok:
        raise HTTPException(status_code=400, detail=err)
    after_hash = sha256_hex(req.yaml_content)
    db.append_audit(
        event_type="policy_yaml_updated",
        action="policy.yaml.reload",
        actor=req.actor,
        payload_hash=after_hash,
        details={
            "before_sha256": before_hash,
            "after_sha256": after_hash,
            "rules_count": len(policy_engine.rules),
        },
    )
    return {
        "status": "reloaded",
        "sha256": after_hash,
        "rules_count": len(policy_engine.rules),
        "default": policy_engine.default_effect,
    }


@app.post("/v1/attachments", dependencies=[Depends(require_api_key)])
def upload_attachment(req: AttachmentUploadRequest) -> dict[str, Any]:
    """Upload a binary attachment (PDF, Excel, CSV, DOCX, image) for inclusion in approval assets."""
    import base64
    import re

    try:
        raw = base64.b64decode(req.content_base64, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid base64 payload: {exc}") from exc
    if len(raw) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Attachment exceeds 15 MB limit")

    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(req.filename).name)[:120] or "file.bin"
    digest = sha256_hex(raw.decode("latin1"))
    att_id = f"att_{int(time.time())}_{digest[:10]}"
    att_dir = settings.data_dir / "attachments"
    att_dir.mkdir(parents=True, exist_ok=True)
    stored_path = att_dir / f"{att_id}__{safe_name}"
    stored_path.write_bytes(raw)
    meta_path = att_dir / f"{att_id}.meta.json"
    import json
    meta = {
        "id": att_id,
        "filename": safe_name,
        "mime_type": req.mime_type,
        "size_bytes": len(raw),
        "sha256": digest,
        "stored_file": stored_path.name,
        "url": f"/v1/attachments/{att_id}",
    }
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    return meta


@app.get("/v1/attachments/{attachment_id}")
def download_attachment(attachment_id: str) -> FileResponse:
    import json
    import re

    if not re.fullmatch(r"att_[A-Za-z0-9_]+", attachment_id):
        raise HTTPException(status_code=400, detail="Invalid attachment ID")
    att_dir = settings.data_dir / "attachments"
    meta_path = att_dir / f"{attachment_id}.meta.json"
    if not meta_path.exists():
        raise HTTPException(status_code=404, detail="Attachment not found")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    file_path = att_dir / meta["stored_file"]
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Attachment file missing")
    mime = meta.get("mime_type") or "application/octet-stream"
    disp = "inline" if (mime == "application/pdf" or mime.startswith("image/")) else "attachment"
    return FileResponse(
        path=file_path,
        media_type=mime,
        headers={
            "Content-Disposition": f'{disp}; filename="{meta["filename"]}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


# --- Streamable HTTP MCP Endpoint (v1.2 Dual-Mode MCP Proxy) ---

@app.post("/mcp")
async def mcp_streamable_http(
    request: Request,
    background_tasks: BackgroundTasks,
    x_api_key: str | None = Header(default=None),
) -> JSONResponse:
    """MCP Streamable HTTP JSON-RPC 2.0 endpoint with configurable capability gating."""
    body = await request.json()
    project_override = None
    if x_api_key:
        proj = db.get_project_by_api_key(x_api_key)
        if proj:
            project_override = proj["id"]

    def _local_executor(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        if tool_name == "calmgate_list_approvals":
            res = db.query_approvals(
                status=args.get("status", "pending"),
                project_id=args.get("project_id", project_override or "all"),
                q=args.get("q"),
                page=int(args.get("page", 1)),
                page_size=int(args.get("page_size", 20)),
            )
            return res
        if tool_name == "calmgate_update_draft":
            aid = args["approval_id"]
            return _apply_draft_update(
                aid,
                DraftUpdateRequest(
                    edited_fields=args.get("edited_fields"),
                    assets=args.get("assets"),
                    agent_summary=args.get("agent_summary"),
                    actor=args.get("actor", "mcp-agent"),
                ),
            )
        if tool_name == "calmgate_decide_approval":
            item = db.get_approval(args["approval_id"])
            if not item:
                raise ValueError("Approval not found")
            return _process_decision(
                item,
                ApprovalDecideRequest(
                    decision=args["decision"],
                    approver=args.get("approver", "mcp-agent"),
                    edited_fields=args.get("edited_fields"),
                    selected_choice=args.get("selected_choice"),
                    human_text_response=args.get("human_text_response"),
                    guidance=args.get("guidance"),
                ),
                background_tasks,
            )
        if tool_name == "calmgate_request_approval":
            req_data = dict(args)
            req_data.setdefault("source", "mcp:streamable-http")
            if project_override and "project_id" not in req_data:
                req_data["project_id"] = project_override
            return create_approval_internal(ApprovalCreateRequest(**req_data))
        if tool_name == "calmgate_report_incident":
            req_data = dict(args)
            req_data.setdefault("source", "mcp:streamable-http")
            if project_override and "project_id" not in req_data:
                req_data["project_id"] = project_override
            return _create_incident_internal(IncidentReportRequest(**req_data))
        if tool_name == "calmgate_check_ticket":
            item = db.get_approval(args["approval_id"])
            if not item:
                raise ValueError("Approval ticket not found")
            item["magic_url"] = f"{settings.base_url}/m/{item['magic_token']}"
            if not settings.is_demo:
                item["otp_code"] = None
            return item
        if tool_name == "calmgate_get_pipeline_run":
            steps = db.list_run_approvals(args["run_id"])
            return {"run_id": args["run_id"], "steps": steps}
        if tool_name == "calmgate_retrigger_gate":
            ok, err = db.retrigger_approval(args["approval_id"], reason=args.get("reason") or "")
            if not ok:
                raise ValueError(err or "Retrigger failed")
            item = db.get_approval(args["approval_id"])
            db.append_audit(
                event_type="gate_retriggered",
                action=item["action"] if item else "unknown",
                actor=args.get("actor", "mcp-agent"),
                approval_id=args["approval_id"],
                decision="pending",
                payload_hash=item["payload_hash"] if item else None,
                details={"reason": args.get("reason", "")},
            )
            return {"approval_id": args["approval_id"], "status": "pending", "item": item}
        if tool_name == "calmgate_verify_token":
            ok, claims, err = keyring.verify_approval_token(
                args["approval_token"],
                expected_action=args["action"],
                expected_payload_hash=hash_payload(args["payload"]),
            )
            return {"valid": ok, "claims": claims, "error": err}
        if tool_name in ("calmgate_get_config", "calmgate_update_policy_yaml", "calmgate_update_threshold", "calmgate_set_rule_config"):
            # Admin MCP tools strictly require an API key with admin:config scope!
            ident = resolve_api_key_identity(x_api_key)
            if not ident or "admin:config" not in ident.get("scopes", []):
                raise PermissionError("Admin MCP tools require an X-API-Key with 'admin:config' scope.")
            actor = args.get("actor") or f"mcp-admin:{ident.get('name', 'key')}"
            if tool_name == "calmgate_get_config":
                raw_yaml = policy_engine.get_raw_yaml()
                return {
                    "yaml_content": raw_yaml,
                    "sha256": sha256_hex(raw_yaml),
                    "rules_count": len(policy_engine.rules),
                    "thresholds": policy_engine.effective_thresholds(db.get_thresholds()),
                    "mcp_settings": db.get_mcp_settings(),
                }
            if tool_name == "calmgate_update_policy_yaml":
                before_hash = sha256_hex(policy_engine.get_raw_yaml())
                ok, err = policy_engine.reload_from_yaml(args["yaml_content"])
                if not ok:
                    raise ValueError(err)
                after_hash = sha256_hex(args["yaml_content"])
                db.append_audit(
                    event_type="policy_yaml_updated",
                    action="policy.yaml.reload",
                    actor=actor,
                    payload_hash=after_hash,
                    details={"before_sha256": before_hash, "after_sha256": after_hash, "via": "mcp"},
                )
                return {"status": "reloaded", "sha256": after_hash, "rules_count": len(policy_engine.rules)}
            if tool_name == "calmgate_update_threshold":
                db.set_threshold(args["key"], float(args["value"]), actor=actor)
                return {"key": args["key"], "value": float(args["value"]), "status": "updated"}
            if tool_name == "calmgate_set_rule_config":
                rid = args["rule_id"]
                if args.get("mode"):
                    db.set_rule_mode(rid, args["mode"], actor=actor)
                if args.get("required_approvals") is not None:
                    db.set_rule_approvals(rid, int(args["required_approvals"]), actor=actor)
                return {"rule_id": rid, "mode": args.get("mode"), "required_approvals": args.get("required_approvals"), "status": "updated"}
        raise ValueError(f"Unknown MCP tool: {tool_name}")

    resp = handle_mcp_jsonrpc(body, _local_executor, mcp_settings=db.get_mcp_settings())
    if resp is None:
        return JSONResponse(status_code=202, content={"accepted": True})
    return JSONResponse(content=resp)


# --- ChatGPT Actions OpenAPI 3.1 Schema Generator ---

@app.get("/v1/openapi/chatgpt/{project_id}")
def chatgpt_openapi(project_id: str) -> dict[str, Any]:
    proj = db.get_project(project_id)
    name = proj["name"] if proj else project_id
    return {
        "openapi": "3.1.0",
        "info": {
            "title": f"CalmGate — {name}",
            "version": "1.0.0",
            "description": "Request human approval before executing high-impact actions.",
        },
        "servers": [{"url": settings.base_url}],
        "paths": {
            "/v1/approvals": {
                "post": {
                    "operationId": "requestHumanApproval",
                    "summary": f"Send an action to CalmGate queue ({name})",
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["action", "payload"],
                                    "properties": {
                                        "project_id": {"type": "string", "default": project_id},
                                        "action": {"type": "string", "example": "email.send_external"},
                                        "agent_summary": {"type": "string"},
                                        "payload": {"type": "object"},
                                    },
                                }
                            }
                        },
                    },
                    "responses": {"200": {"description": "Approval created or auto-decided"}},
                }
            }
        },
    }
