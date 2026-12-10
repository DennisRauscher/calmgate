"""SQLite WAL persistence layer with Ed25519-signed append-only audit ledger."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from app.crypto import Keyring, canonical_json, sha256_hex


class Database:
    def __init__(self, db_path: Path, keyring: Keyring):
        self.db_path = db_path
        self.keyring = keyring
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA busy_timeout=5000;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    source_type TEXT NOT NULL DEFAULT 'n8n',
                    description TEXT NOT NULL DEFAULT '',
                    api_key TEXT NOT NULL UNIQUE,
                    color TEXT NOT NULL DEFAULT '#1A2229',
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS members (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    role TEXT NOT NULL DEFAULT 'approver',
                    allowed_projects_json TEXT NOT NULL DEFAULT '["*"]',
                    max_approval_eur REAL,
                    can_edit_policies INTEGER NOT NULL DEFAULT 0,
                    oidc_group TEXT,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS approvals (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL DEFAULT 'default',
                    project_id TEXT NOT NULL DEFAULT 'proj_billing_n8n',
                    action TEXT NOT NULL,
                    rule_id TEXT,
                    mode TEXT NOT NULL DEFAULT 'enforce',
                    status TEXT NOT NULL,
                    risk_level TEXT NOT NULL DEFAULT 'medium',
                    blast_radius TEXT NOT NULL DEFAULT '',
                    agent_summary TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT 'api',
                    requester TEXT NOT NULL DEFAULT 'ai-agent',
                    payload_json TEXT NOT NULL,
                    edited_payload_json TEXT,
                    diff_json TEXT,
                    display_fields_json TEXT NOT NULL DEFAULT '[]',
                    editable_fields_json TEXT NOT NULL DEFAULT '[]',
                    payload_hash TEXT NOT NULL,
                    magic_token TEXT NOT NULL UNIQUE,
                    require_step_up TEXT NOT NULL DEFAULT 'none',
                    required_approvals INTEGER NOT NULL DEFAULT 1,
                    approvals_list_json TEXT NOT NULL DEFAULT '[]',
                    run_id TEXT,
                    run_title TEXT,
                    step_index INTEGER NOT NULL DEFAULT 1,
                    step_name TEXT,
                    pipeline_steps_json TEXT NOT NULL DEFAULT '[]',
                    allow_retrigger INTEGER NOT NULL DEFAULT 0,
                    input_mode TEXT NOT NULL DEFAULT 'approve_deny',
                    choices_json TEXT NOT NULL DEFAULT '[]',
                    selected_choice TEXT,
                    human_text_response TEXT,
                    assets_json TEXT NOT NULL DEFAULT '[]',
                    otp_code TEXT,
                    forbid_self_approval INTEGER NOT NULL DEFAULT 0,
                    resume_url TEXT,
                    callback_status TEXT NOT NULL DEFAULT 'none',
                    callback_attempts INTEGER NOT NULL DEFAULT 0,
                    callback_last_error TEXT,
                    decision TEXT,
                    approver TEXT,
                    guidance TEXT,
                    approval_token TEXT,
                    version INTEGER NOT NULL DEFAULT 1,
                    parent_id TEXT,
                    remind_after_at INTEGER,
                    reminded_at INTEGER,
                    escalate_to TEXT,
                    expires_at INTEGER NOT NULL,
                    created_at INTEGER NOT NULL,
                    decided_at INTEGER
                );

                CREATE INDEX IF NOT EXISTS idx_approvals_status ON approvals(status, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_approvals_action ON approvals(action, created_at DESC);

                CREATE TABLE IF NOT EXISTS audit_ledger (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    event_type TEXT NOT NULL,
                    approval_id TEXT,
                    workspace_id TEXT NOT NULL DEFAULT 'default',
                    action TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    decision TEXT,
                    payload_hash TEXT,
                    details_json TEXT NOT NULL,
                    prev_hash TEXT NOT NULL,
                    entry_hash TEXT NOT NULL,
                    signature TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS thresholds (
                    key TEXT PRIMARY KEY,
                    value REAL NOT NULL,
                    updated_by TEXT NOT NULL,
                    updated_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS rule_mode_overrides (
                    rule_id TEXT PRIMARY KEY,
                    mode TEXT NOT NULL,
                    updated_by TEXT NOT NULL,
                    updated_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS rule_approval_overrides (
                    rule_id TEXT PRIMARY KEY,
                    required_approvals INTEGER NOT NULL,
                    updated_by TEXT NOT NULL,
                    updated_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS rule_timeout_overrides (
                    rule_id TEXT PRIMARY KEY,
                    expires_in_minutes INTEGER NOT NULL,
                    on_expire TEXT NOT NULL DEFAULT 'deny',
                    updated_by TEXT NOT NULL,
                    updated_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS jit_grants (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL DEFAULT 'default',
                    action TEXT NOT NULL,
                    match_field TEXT,
                    match_value TEXT,
                    granted_by TEXT NOT NULL,
                    reason TEXT NOT NULL DEFAULT '',
                    expires_at INTEGER NOT NULL,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS learned_rules (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL DEFAULT 'default',
                    action TEXT NOT NULL,
                    match_field TEXT NOT NULL,
                    match_value TEXT NOT NULL,
                    max_amount_eur REAL,
                    created_by TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS mcp_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_by TEXT NOT NULL,
                    updated_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS spam_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_by TEXT NOT NULL,
                    updated_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS api_keys (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    key_prefix TEXT NOT NULL,
                    key_hash TEXT NOT NULL UNIQUE,
                    scopes_json TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER,
                    last_used_at INTEGER,
                    revoked_at INTEGER
                );
                """
            )
            # Safe migration for existing SQLite volumes
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(approvals)").fetchall()}
            if "project_id" not in cols:
                conn.execute("ALTER TABLE approvals ADD COLUMN project_id TEXT NOT NULL DEFAULT 'proj_billing_n8n'")
            if "required_approvals" not in cols:
                conn.execute("ALTER TABLE approvals ADD COLUMN required_approvals INTEGER NOT NULL DEFAULT 1")
            if "approvals_list_json" not in cols:
                conn.execute("ALTER TABLE approvals ADD COLUMN approvals_list_json TEXT NOT NULL DEFAULT '[]'")
            for col_name, col_def in [
                ("run_id", "TEXT"),
                ("run_title", "TEXT"),
                ("step_index", "INTEGER NOT NULL DEFAULT 1"),
                ("step_name", "TEXT"),
                ("pipeline_steps_json", "TEXT NOT NULL DEFAULT '[]'"),
                ("allow_retrigger", "INTEGER NOT NULL DEFAULT 0"),
                ("input_mode", "TEXT NOT NULL DEFAULT 'approve_deny'"),
                ("choices_json", "TEXT NOT NULL DEFAULT '[]'"),
                ("selected_choice", "TEXT"),
                ("human_text_response", "TEXT"),
                ("assets_json", "TEXT NOT NULL DEFAULT '[]'"),
                ("on_expire", "TEXT NOT NULL DEFAULT 'deny'"),
                ("icon", "TEXT"),
            ]:
                if col_name not in cols:
                    conn.execute(f"ALTER TABLE approvals ADD COLUMN {col_name} {col_def}")
            acols = {r["name"] for r in conn.execute("PRAGMA table_info(audit_ledger)").fetchall()}
            if "project_id" not in acols:
                conn.execute("ALTER TABLE audit_ledger ADD COLUMN project_id TEXT NOT NULL DEFAULT 'proj_billing_n8n'")

            # High-scale indexes + SQLite FTS5 full-text search index
            conn.executescript(
                """
                CREATE INDEX IF NOT EXISTS idx_approvals_status_created ON approvals(status, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_approvals_proj_status_created ON approvals(project_id, status, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_approvals_run_step ON approvals(run_id, step_index ASC);
                CREATE VIRTUAL TABLE IF NOT EXISTS approvals_fts USING fts5(
                    approval_id UNINDEXED,
                    search_text,
                    tokenize='unicode61 remove_diacritics 2'
                );
                """
            )
            # Backfill FTS5 index for any existing rows not yet indexed
            missing = conn.execute(
                """
                SELECT a.id FROM approvals a
                LEFT JOIN approvals_fts f ON f.approval_id = a.id
                WHERE f.approval_id IS NULL
                """
            ).fetchall()
            for m in missing:
                self._sync_fts_row(conn, m["id"])

    @staticmethod
    def _build_fts_text(row: sqlite3.Row) -> str:
        parts = [
            row["id"],
            row["action"],
            row["source"],
            row["requester"],
            row["agent_summary"],
            row["blast_radius"],
            row["rule_id"],
            row["status"],
            row["approver"],
            row["run_title"],
            row["step_name"],
            row["selected_choice"],
            row["human_text_response"],
            row["guidance"],
            row["payload_json"],
            row["edited_payload_json"],
        ]
        return " ".join(str(p) for p in parts if p)

    def _sync_fts_row(self, conn: sqlite3.Connection, approval_id: str) -> None:
        row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
        conn.execute("DELETE FROM approvals_fts WHERE approval_id = ?", (approval_id,))
        if row is not None:
            conn.execute(
                "INSERT INTO approvals_fts (approval_id, search_text) VALUES (?, ?)",
                (approval_id, self._build_fts_text(row)),
            )

    @staticmethod
    def _build_fts_query(raw_q: str) -> str:
        import re
        tokens = re.findall(r"[\w€@.\-]+", raw_q, flags=re.UNICODE)
        if not tokens:
            return ""
        escaped = ['"' + t.replace('"', '""') + '"*' for t in tokens[:10]]
        return " AND ".join(escaped)

    def append_audit(
        self,
        *,
        event_type: str,
        action: str,
        actor: str,
        details: dict[str, Any],
        approval_id: str | None = None,
        workspace_id: str = "default",
        decision: str | None = None,
        payload_hash: str | None = None,
    ) -> dict[str, Any]:
        now = int(time.time())
        event_id = f"evt_{now}_{sha256_hex(f'{event_type}:{action}:{actor}:{time.time_ns()}')[:10]}"
        with self._lock, self._connect() as conn:
            prev = conn.execute(
                "SELECT entry_hash FROM audit_ledger ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            prev_hash = prev["entry_hash"] if prev else "GENESIS"
            details_json = canonical_json(details)
            body = canonical_json(
                {
                    "event_id": event_id,
                    "event_type": event_type,
                    "approval_id": approval_id,
                    "workspace_id": workspace_id,
                    "action": action,
                    "actor": actor,
                    "decision": decision,
                    "payload_hash": payload_hash,
                    "details_json": details_json,
                    "prev_hash": prev_hash,
                    "created_at": now,
                }
            )
            entry_hash = sha256_hex(body)
            signature = self.keyring.sign(entry_hash)
            conn.execute(
                """
                INSERT INTO audit_ledger (
                    event_id, event_type, approval_id, workspace_id, action, actor,
                    decision, payload_hash, details_json, prev_hash, entry_hash, signature, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    event_type,
                    approval_id,
                    workspace_id,
                    action,
                    actor,
                    decision,
                    payload_hash,
                    details_json,
                    prev_hash,
                    entry_hash,
                    signature,
                    now,
                ),
            )
            return {
                "event_id": event_id,
                "entry_hash": entry_hash,
                "signature": signature,
                "created_at": now,
            }

    def verify_audit_chain(self) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM audit_ledger ORDER BY seq ASC").fetchall()
        expected_prev = "GENESIS"
        for row in rows:
            if row["prev_hash"] != expected_prev:
                return {
                    "valid": False,
                    "checked": row["seq"],
                    "total": len(rows),
                    "error": f"Chain break at seq {row['seq']}",
                }
            body = canonical_json(
                {
                    "event_id": row["event_id"],
                    "event_type": row["event_type"],
                    "approval_id": row["approval_id"],
                    "workspace_id": row["workspace_id"],
                    "action": row["action"],
                    "actor": row["actor"],
                    "decision": row["decision"],
                    "payload_hash": row["payload_hash"],
                    "details_json": row["details_json"],
                    "prev_hash": row["prev_hash"],
                    "created_at": row["created_at"],
                }
            )
            calc_hash = sha256_hex(body)
            if calc_hash != row["entry_hash"]:
                return {
                    "valid": False,
                    "checked": row["seq"],
                    "total": len(rows),
                    "error": f"Tampered payload hash at seq {row['seq']}",
                }
            if not self.keyring.verify(row["entry_hash"], row["signature"]):
                return {
                    "valid": False,
                    "checked": row["seq"],
                    "total": len(rows),
                    "error": f"Invalid Ed25519 signature at seq {row['seq']}",
                }
            expected_prev = row["entry_hash"]
        return {
            "valid": True,
            "total": len(rows),
            "public_key": self.keyring.public_key_b64,
        }

    def get_thresholds(self) -> dict[str, float]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM thresholds").fetchall()
        return {r["key"]: float(r["value"]) for r in rows}

    def set_threshold(self, key: str, value: float, actor: str) -> None:
        now = int(time.time())
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO thresholds (key, value, updated_by, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_by = excluded.updated_by, updated_at = excluded.updated_at
                """,
                (key, float(value), actor, now),
            )
        self.append_audit(
            event_type="threshold_updated",
            action=f"policy.threshold.{key}",
            actor=actor,
            details={"key": key, "new_value": float(value)},
        )

    def get_rule_mode_overrides(self) -> dict[str, str]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT rule_id, mode FROM rule_mode_overrides").fetchall()
        return {r["rule_id"]: r["mode"] for r in rows}

    def get_rule_approval_overrides(self) -> dict[str, int]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT rule_id, required_approvals FROM rule_approval_overrides").fetchall()
        return {r["rule_id"]: int(r["required_approvals"]) for r in rows}

    def get_rule_timeout_overrides(self) -> dict[str, dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT rule_id, expires_in_minutes, on_expire FROM rule_timeout_overrides").fetchall()
        return {
            r["rule_id"]: {"expires_in_minutes": int(r["expires_in_minutes"]), "on_expire": str(r["on_expire"])}
            for r in rows
        }

    def set_rule_timeout(self, rule_id: str, expires_in_minutes: int, on_expire: str, actor: str) -> None:
        now = int(time.time())
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO rule_timeout_overrides (rule_id, expires_in_minutes, on_expire, updated_by, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(rule_id) DO UPDATE SET
                    expires_in_minutes = excluded.expires_in_minutes,
                    on_expire = excluded.on_expire,
                    updated_by = excluded.updated_by,
                    updated_at = excluded.updated_at
                """,
                (rule_id, int(expires_in_minutes), on_expire, actor, now),
            )
        self.append_audit(
            event_type="rule_timeout_updated",
            action=f"policy.rule.{rule_id}",
            actor=actor,
            details={"rule_id": rule_id, "expires_in_minutes": int(expires_in_minutes), "on_expire": on_expire},
        )

    def list_expired_pending_approvals(self) -> list[dict[str, Any]]:
        now = int(time.time())
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM approvals WHERE status = 'pending' AND expires_at <= ? ORDER BY expires_at ASC LIMIT 100",
                (now,),
            ).fetchall()
        return [self._hydrate_approval(r) for r in rows]

    def set_rule_approvals(self, rule_id: str, required_approvals: int, actor: str) -> None:
        now = int(time.time())
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO rule_approval_overrides (rule_id, required_approvals, updated_by, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(rule_id) DO UPDATE SET required_approvals = excluded.required_approvals, updated_by = excluded.updated_by, updated_at = excluded.updated_at
                """,
                (rule_id, int(required_approvals), actor, now),
            )
        self.append_audit(
            event_type="rule_quorum_updated",
            action=f"policy.rule.{rule_id}",
            actor=actor,
            details={"rule_id": rule_id, "required_approvals": int(required_approvals)},
        )

    def set_rule_mode(self, rule_id: str, mode: str, actor: str) -> None:
        now = int(time.time())
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO rule_mode_overrides (rule_id, mode, updated_by, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(rule_id) DO UPDATE SET mode = excluded.mode, updated_by = excluded.updated_by, updated_at = excluded.updated_at
                """,
                (rule_id, mode, actor, now),
            )
        self.append_audit(
            event_type="rule_mode_updated",
            action=f"policy.rule.{rule_id}",
            actor=actor,
            details={"rule_id": rule_id, "mode": mode},
        )

    # --- MCP Capability Toggles (prevent unauthorized AI auto-approvals) ---

    DEFAULT_MCP_SETTINGS: dict[str, bool] = {
        "enabled": True,
        "allow_read": True,
        "allow_request": True,
        "allow_edit_draft": True,
        "allow_decide": False,       # Explicitly OFF by default so AI agents cannot rubber-stamp approvals!
        "allow_retrigger": True,
        "allow_admin_config": False, # Explicitly OFF by default; requires both toggle + admin:config API key!
    }

    def get_mcp_settings(self) -> dict[str, bool]:
        settings = dict(self.DEFAULT_MCP_SETTINGS)
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM mcp_settings").fetchall()
        for r in rows:
            if r["key"] in settings:
                settings[r["key"]] = str(r["value"]).lower() in ("1", "true", "yes")
        return settings

    def update_mcp_settings(self, updates: dict[str, bool], actor: str) -> dict[str, bool]:
        now = int(time.time())
        clean: dict[str, bool] = {}
        with self._lock, self._connect() as conn:
            for k, v in updates.items():
                if k in self.DEFAULT_MCP_SETTINGS:
                    bval = bool(v)
                    clean[k] = bval
                    conn.execute(
                        """
                        INSERT INTO mcp_settings (key, value, updated_by, updated_at)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_by = excluded.updated_by, updated_at = excluded.updated_at
                        """,
                        (k, "true" if bval else "false", actor, now),
                    )
        if clean:
            self.append_audit(
                event_type="mcp_settings_updated",
                action="mcp.permissions.update",
                actor=actor,
                details=clean,
            )
        return self.get_mcp_settings()

    # --- Spam & Loop Protection (Rate Limits, Queue Cap, Duplicate Breaker) ---

    DEFAULT_SPAM_SETTINGS: dict[str, Any] = {
        "enabled": True,
        "max_per_minute_per_source": 30,
        "max_per_hour_per_project": 300,
        "max_pending_per_project": 100,
        "dedupe_window_seconds": 30,
    }

    def get_spam_settings(self) -> dict[str, Any]:
        out = dict(self.DEFAULT_SPAM_SETTINGS)
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM spam_settings").fetchall()
        for r in rows:
            k = r["key"]
            if k == "enabled":
                out[k] = str(r["value"]).lower() in ("1", "true", "yes")
            elif k in out:
                try:
                    out[k] = int(r["value"])
                except ValueError:
                    pass
        return out

    def update_spam_settings(self, updates: dict[str, Any], actor: str) -> dict[str, Any]:
        now = int(time.time())
        clean: dict[str, Any] = {}
        with self._lock, self._connect() as conn:
            for k, v in updates.items():
                if k not in self.DEFAULT_SPAM_SETTINGS or v is None:
                    continue
                if k == "enabled":
                    val_str = "true" if bool(v) else "false"
                    clean[k] = bool(v)
                else:
                    ival = max(0, int(v))
                    val_str = str(ival)
                    clean[k] = ival
                conn.execute(
                    """
                    INSERT INTO spam_settings (key, value, updated_by, updated_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_by = excluded.updated_by, updated_at = excluded.updated_at
                    """,
                    (k, val_str, actor, now),
                )
        if clean:
            self.append_audit(
                event_type="spam_settings_updated",
                action="policy.spam_protection.update",
                actor=actor,
                details=clean,
            )
        return self.get_spam_settings()

    def check_spam_limits(
        self,
        *,
        project_id: str,
        source: str,
        action: str,
        payload_hash: str,
    ) -> tuple[bool, str, int]:
        """Return (allowed, reason, retry_after_seconds)."""
        cfg = self.get_spam_settings()
        if not cfg.get("enabled", True):
            return True, "ok", 0

        now = int(time.time())
        min_ago = now - 60
        hour_ago = now - 3600
        dedupe_sec = int(cfg.get("dedupe_window_seconds") or 0)
        max_min = int(cfg.get("max_per_minute_per_source") or 0)
        max_hr = int(cfg.get("max_per_hour_per_project") or 0)
        max_pend = int(cfg.get("max_pending_per_project") or 0)

        with self._lock, self._connect() as conn:
            if dedupe_sec > 0:
                dup = conn.execute(
                    """
                    SELECT id, created_at FROM approvals
                    WHERE project_id = ? AND action = ? AND payload_hash = ? AND created_at >= ?
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (project_id, action, payload_hash, now - dedupe_sec),
                ).fetchone()
                if dup:
                    rem = max(1, dedupe_sec - (now - int(dup["created_at"])))
                    return (
                        False,
                        f"Loop-Schutz aktiv: Identischer Vorgang ({action}) wurde bereits vor {now - int(dup['created_at'])}s eingereicht (Duplikat-Sperre: {dedupe_sec}s).",
                        rem,
                    )
            if max_min > 0:
                c_min = int(
                    conn.execute(
                        "SELECT COUNT(*) AS c FROM approvals WHERE source = ? AND created_at >= ?",
                        (source, min_ago),
                    ).fetchone()["c"]
                )
                if c_min >= max_min:
                    return (
                        False,
                        f"Rate-Limit überschritten: Quelle '{source}' hat bereits {c_min}/{max_min} Vorgänge in der letzten Minute erzeugt.",
                        60,
                    )
            if max_hr > 0:
                c_hr = int(
                    conn.execute(
                        "SELECT COUNT(*) AS c FROM approvals WHERE project_id = ? AND created_at >= ?",
                        (project_id, hour_ago),
                    ).fetchone()["c"]
                )
                if c_hr >= max_hr:
                    return (
                        False,
                        f"Stunden-Limit überschritten: Projekt '{project_id}' hat bereits {c_hr}/{max_hr} Vorgänge in der letzten Stunde erreicht.",
                        300,
                    )
            if max_pend > 0:
                c_pend = int(
                    conn.execute(
                        "SELECT COUNT(*) AS c FROM approvals WHERE project_id = ? AND status = 'pending'",
                        (project_id,),
                    ).fetchone()["c"]
                )
                if c_pend >= max_pend:
                    return (
                        False,
                        f"Queue-Cap erreicht: Projekt '{project_id}' hat bereits {c_pend}/{max_pend} offene Vorgänge. Bitte zuerst bestehende Vorgänge bearbeiten.",
                        120,
                    )
        return True, "ok", 0

    # --- Scoped API Keys (SHA-256 hashed at rest, one-time secret reveal, expiration & revocation) ---

    def create_api_key(
        self,
        *,
        name: str,
        scopes: list[str],
        created_by: str,
        expires_in_days: int | None = None,
    ) -> dict[str, Any]:
        import secrets

        now = int(time.time())
        secret_key = f"hg_live_{secrets.token_urlsafe(32)}"
        key_prefix = secret_key[:16]
        key_hash = sha256_hex(secret_key)
        key_id = f"key_{now}_{key_hash[:8]}"
        expires_at = now + int(expires_in_days) * 86400 if expires_in_days else None
        clean_scopes = sorted(set(str(s).strip() for s in scopes if str(s).strip()))
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO api_keys (id, name, key_prefix, key_hash, scopes_json, created_by, created_at, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    key_id,
                    name.strip(),
                    key_prefix,
                    key_hash,
                    json.dumps(clean_scopes),
                    created_by,
                    now,
                    expires_at,
                ),
            )
        self.append_audit(
            event_type="api_key_created",
            action="auth.api_key.create",
            actor=created_by,
            details={"key_id": key_id, "name": name.strip(), "key_prefix": key_prefix, "scopes": clean_scopes, "expires_at": expires_at},
        )
        return {
            "id": key_id,
            "name": name.strip(),
            "key_prefix": key_prefix,
            "secret_key": secret_key,  # Returned ONCE at creation time; only SHA-256 hash is stored!
            "scopes": clean_scopes,
            "created_by": created_by,
            "created_at": now,
            "expires_at": expires_at,
            "last_used_at": None,
            "revoked_at": None,
        }

    def list_api_keys(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM api_keys ORDER BY created_at DESC").fetchall()
        out = []
        for r in rows:
            out.append(
                {
                    "id": r["id"],
                    "name": r["name"],
                    "key_prefix": r["key_prefix"],
                    "scopes": json.loads(r["scopes_json"]),
                    "created_by": r["created_by"],
                    "created_at": r["created_at"],
                    "expires_at": r["expires_at"],
                    "last_used_at": r["last_used_at"],
                    "revoked_at": r["revoked_at"],
                }
            )
        return out

    def verify_api_key(self, raw_key: str) -> dict[str, Any] | None:
        if not raw_key:
            return None
        key_hash = sha256_hex(raw_key)
        now = int(time.time())
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM api_keys WHERE key_hash = ?", (key_hash,)).fetchone()
            if not row:
                return None
            if row["revoked_at"] is not None:
                return None
            if row["expires_at"] is not None and int(row["expires_at"]) < now:
                return None
            conn.execute("UPDATE api_keys SET last_used_at = ? WHERE id = ?", (now, row["id"]))
        return {
            "id": row["id"],
            "name": row["name"],
            "key_prefix": row["key_prefix"],
            "scopes": json.loads(row["scopes_json"]),
            "created_by": row["created_by"],
        }

    def revoke_api_key(self, key_id: str, actor: str) -> bool:
        now = int(time.time())
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "UPDATE api_keys SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
                (now, key_id),
            )
            ok = cur.rowcount > 0
        if ok:
            self.append_audit(
                event_type="api_key_revoked",
                action="auth.api_key.revoke",
                actor=actor,
                details={"key_id": key_id},
            )
        return ok

    def update_approval_draft(
        self,
        *,
        approval_id: str,
        edited_payload: dict[str, Any] | None,
        diff: dict[str, Any] | None,
        final_hash: str,
        assets: list[dict[str, Any]] | None = None,
        agent_summary: str | None = None,
    ) -> tuple[bool, str]:
        """Update a pending approval's editable draft fields and/or assets (e.g. HTML/Rich-Text revision via MCP)."""
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE approvals
                SET edited_payload_json = COALESCE(?, edited_payload_json),
                    diff_json = COALESCE(?, diff_json),
                    payload_hash = ?,
                    assets_json = COALESCE(?, assets_json),
                    agent_summary = COALESCE(?, agent_summary),
                    version = version + 1
                WHERE id = ? AND status = 'pending'
                """,
                (
                    json.dumps(edited_payload, ensure_ascii=False) if edited_payload is not None else None,
                    json.dumps(diff, ensure_ascii=False) if diff is not None else None,
                    final_hash,
                    json.dumps(assets, ensure_ascii=False) if assets is not None else None,
                    agent_summary,
                    approval_id,
                ),
            )
            if cur.rowcount == 0:
                return False, "Approval is not pending or not found"
            self._sync_fts_row(conn, approval_id)
            return True, "ok"

    def list_active_jit_grants(self) -> list[dict[str, Any]]:
        now = int(time.time())
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM jit_grants WHERE expires_at > ? ORDER BY expires_at ASC",
                (now,),
            ).fetchall()
        return [dict(r) for r in rows]

    def create_jit_grant(
        self,
        *,
        action: str,
        granted_by: str,
        duration_minutes: int = 30,
        match_field: str | None = None,
        match_value: str | None = None,
        reason: str = "",
    ) -> dict[str, Any]:
        now = int(time.time())
        grant_id = f"jit_{now}_{sha256_hex(f'{action}:{granted_by}:{time.time_ns()}')[:8]}"
        expires_at = now + duration_minutes * 60
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO jit_grants (id, workspace_id, action, match_field, match_value, granted_by, reason, expires_at, created_at)
                VALUES (?, 'default', ?, ?, ?, ?, ?, ?, ?)
                """,
                (grant_id, action, match_field, match_value, granted_by, reason, expires_at, now),
            )
        self.append_audit(
            event_type="jit_grant_created",
            action=action,
            actor=granted_by,
            details={
                "grant_id": grant_id,
                "duration_minutes": duration_minutes,
                "match_field": match_field,
                "match_value": match_value,
                "expires_at": expires_at,
            },
        )
        return {
            "id": grant_id,
            "action": action,
            "match_field": match_field,
            "match_value": match_value,
            "granted_by": granted_by,
            "expires_at": expires_at,
        }

    def revoke_jit_grant(self, grant_id: str, actor: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM jit_grants WHERE id = ?", (grant_id,))
            deleted = cur.rowcount > 0
        if deleted:
            self.append_audit(
                event_type="jit_grant_revoked",
                action="policy.jit.revoke",
                actor=actor,
                details={"grant_id": grant_id},
            )
        return deleted

    def list_learned_rules(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM learned_rules ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]

    def create_learned_rule(
        self,
        *,
        action: str,
        match_field: str,
        match_value: str,
        max_amount_eur: float | None,
        created_by: str,
    ) -> dict[str, Any]:
        now = int(time.time())
        rule_id = f"lrn_{now}_{sha256_hex(f'{action}:{match_field}:{match_value}')[:8]}"
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO learned_rules (id, workspace_id, action, match_field, match_value, max_amount_eur, created_by, created_at)
                VALUES (?, 'default', ?, ?, ?, ?, ?, ?)
                """,
                (rule_id, action, match_field, match_value, max_amount_eur, created_by, now),
            )
        self.append_audit(
            event_type="learned_rule_created",
            action=action,
            actor=created_by,
            details={
                "rule_id": rule_id,
                "match_field": match_field,
                "match_value": match_value,
                "max_amount_eur": max_amount_eur,
            },
        )
        return {
            "id": rule_id,
            "action": action,
            "match_field": match_field,
            "match_value": match_value,
            "max_amount_eur": max_amount_eur,
        }

    def delete_learned_rule(self, rule_id: str, actor: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM learned_rules WHERE id = ?", (rule_id,))
            deleted = cur.rowcount > 0
        if deleted:
            self.append_audit(
                event_type="learned_rule_deleted",
                action="policy.learned.delete",
                actor=actor,
                details={"rule_id": rule_id},
            )
        return deleted

    def count_recent_similar_approvals(self, action: str, match_field: str, match_value: str) -> int:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM approvals WHERE action = ? AND status = 'approved' ORDER BY decided_at DESC LIMIT 50",
                (action,),
            ).fetchall()
        count = 0
        for r in rows:
            try:
                p = json.loads(r["payload_json"])
                if str(p.get(match_field, "")) == str(match_value):
                    count += 1
            except Exception:
                continue
        return count

    def insert_approval(self, record: dict[str, Any]) -> None:
        cols = list(record.keys())
        placeholders = ",".join("?" for _ in cols)
        with self._lock, self._connect() as conn:
            conn.execute(
                f"INSERT INTO approvals ({','.join(cols)}) VALUES ({placeholders})",
                [record[c] for c in cols],
            )
            self._sync_fts_row(conn, record["id"])

    def get_approval(self, approval_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
        return self._hydrate_approval(row) if row else None

    def get_approval_by_magic_token(self, token: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM approvals WHERE magic_token = ?", (token,)).fetchone()
        return self._hydrate_approval(row) if row else None

    def list_approvals(
        self,
        status: str | None = None,
        project_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        result = self.query_approvals(
            status=status or "all",
            project_id=project_id or "all",
            page=1,
            page_size=limit,
        )
        return result["items"]

    def query_approvals(
        self,
        *,
        status: str = "all",
        project_id: str = "all",
        q: str | None = None,
        risk: str = "all",
        category: str = "all",
        sort: str = "newest",
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        page = max(1, int(page))
        page_size = max(1, min(200, int(page_size)))
        offset = (page - 1) * page_size

        clauses: list[str] = []
        params: list[Any] = []
        join_sql = ""

        if status == "approved":
            clauses.append("a.status IN ('approved', 'auto_allowed')")
        elif status == "denied":
            clauses.append("a.status IN ('denied', 'auto_denied', 'revise')")
        elif status == "callback_failed":
            clauses.append("a.callback_status = 'failed'")
        elif status and status != "all":
            clauses.append("a.status = ?")
            params.append(status)

        if project_id and project_id != "all":
            clauses.append("a.project_id = ?")
            params.append(project_id)

        if risk and risk != "all":
            clauses.append("a.risk_level = ?")
            params.append(risk)

        if category and category != "all":
            cat_map = {
                "incident": "a.action LIKE 'incident.%'",
                "editorial": "a.action LIKE 'editorial.%'",
                "payment": "a.action LIKE 'stripe.%'",
                "email": "a.action LIKE 'email.%'",
                "accounting": "a.action LIKE 'accounting.%'",
                "crm": "a.action LIKE 'crm.%'",
            }
            if category in cat_map:
                clauses.append(cat_map[category])

        cleaned_q = (q or "").strip()
        fts_expr = self._build_fts_query(cleaned_q) if cleaned_q else ""
        if fts_expr:
            join_sql = "JOIN approvals_fts f ON f.approval_id = a.id"
            clauses.append("f.search_text MATCH ?")
            params.append(fts_expr)
        elif cleaned_q:
            like = f"%{cleaned_q}%"
            clauses.append("(a.action LIKE ? OR a.payload_json LIKE ? OR a.agent_summary LIKE ? OR a.source LIKE ?)")
            params.extend([like, like, like, like])

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        order_sql = {
            "newest": "a.created_at DESC",
            "oldest": "a.created_at ASC",
            "risk_desc": "CASE a.risk_level WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END ASC, a.created_at DESC",
            "expiring_soon": "CASE WHEN a.status = 'pending' THEN 0 ELSE 1 END ASC, a.expires_at ASC",
        }.get(sort, "a.created_at DESC")

        # Fast aggregate counts scoped to project_id
        count_where = "WHERE project_id = ?" if (project_id and project_id != "all") else ""
        count_params = [project_id] if (project_id and project_id != "all") else []

        with self._lock, self._connect() as conn:
            total_filtered = int(
                conn.execute(
                    f"SELECT COUNT(*) AS c FROM approvals a {join_sql} {where}",
                    params,
                ).fetchone()["c"]
            )
            rows = conn.execute(
                f"SELECT a.* FROM approvals a {join_sql} {where} ORDER BY {order_sql} LIMIT ? OFFSET ?",
                [*params, page_size, offset],
            ).fetchall()
            status_rows = conn.execute(
                f"SELECT status, COUNT(*) AS c FROM approvals {count_where} GROUP BY status",
                count_params,
            ).fetchall()
            cb_failed_where = "WHERE callback_status = 'failed'" + (" AND project_id = ?" if (project_id and project_id != "all") else "")
            cb_failed_count = int(
                conn.execute(
                    f"SELECT COUNT(*) AS c FROM approvals {cb_failed_where}",
                    count_params,
                ).fetchone()["c"]
            )

        by_status = {r["status"]: int(r["c"]) for r in status_rows}
        counts = {
            "pending": by_status.get("pending", 0),
            "approved": by_status.get("approved", 0) + by_status.get("auto_allowed", 0),
            "denied": by_status.get("denied", 0) + by_status.get("auto_denied", 0) + by_status.get("revise", 0),
            "shadow": by_status.get("shadow_allowed", 0),
            "callback_failed": cb_failed_count,
            "total": sum(by_status.values()),
        }
        total_pages = max(1, (total_filtered + page_size - 1) // page_size)
        return {
            "items": [self._hydrate_approval(r) for r in rows],
            "counts": counts,
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total_filtered": total_filtered,
                "total_pages": total_pages,
                "has_prev": page > 1,
                "has_next": page < total_pages,
            },
            "search": {
                "query": cleaned_q,
                "engine": "sqlite-fts5",
                "sort": sort,
                "risk": risk,
                "category": category,
            },
        }

    # --- Projects (Multi-Source Queues) ---

    def list_projects(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT p.*,
                  (SELECT COUNT(*) FROM approvals a WHERE a.project_id = p.id AND a.status = 'pending') AS pending_count,
                  (SELECT COUNT(*) FROM approvals a WHERE a.project_id = p.id) AS total_count
                FROM projects p
                ORDER BY p.created_at ASC
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return dict(row) if row else None

    def get_project_by_api_key(self, api_key: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM projects WHERE api_key = ?", (api_key,)).fetchone()
        return dict(row) if row else None

    def create_project(
        self,
        *,
        project_id: str | None = None,
        name: str,
        source_type: str,
        description: str = "",
        color: str = "#1A2229",
        api_key: str | None = None,
    ) -> dict[str, Any]:
        now = int(time.time())
        slug = "".join(c if c.isalnum() else "_" for c in name.lower()).strip("_")[:24] or "proj"
        pid = project_id or f"proj_{slug}_{sha256_hex(f'{name}:{time.time_ns()}')[:5]}"
        key = api_key or f"hg_proj_{sha256_hex(f'{pid}:{time.time_ns()}')[:20]}"
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO projects (id, name, source_type, description, api_key, color, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (pid, name, source_type, description, key, color, now),
            )
        return self.get_project(pid) or {"id": pid, "name": name, "source_type": source_type, "api_key": key}

    def delete_project(self, project_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            return cur.rowcount > 0

    # --- Team Members & RBAC ---

    def list_members(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM members ORDER BY created_at ASC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["allowed_projects"] = json.loads(d.pop("allowed_projects_json"))
            d["can_edit_policies"] = bool(d["can_edit_policies"])
            out.append(d)
        return out

    def get_member_by_email(self, email: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM members WHERE lower(email) = lower(?)", (email,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["allowed_projects"] = json.loads(d.pop("allowed_projects_json"))
        d["can_edit_policies"] = bool(d["can_edit_policies"])
        return d

    def upsert_member(
        self,
        *,
        member_id: str | None = None,
        name: str,
        email: str,
        role: str,
        allowed_projects: list[str],
        max_approval_eur: float | None,
        can_edit_policies: bool,
        oidc_group: str | None = None,
    ) -> dict[str, Any]:
        now = int(time.time())
        mid = member_id or f"usr_{sha256_hex(email.lower())[:10]}"
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO members (id, name, email, role, allowed_projects_json, max_approval_eur, can_edit_policies, oidc_group, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(email) DO UPDATE SET
                    name = excluded.name,
                    role = excluded.role,
                    allowed_projects_json = excluded.allowed_projects_json,
                    max_approval_eur = excluded.max_approval_eur,
                    can_edit_policies = excluded.can_edit_policies,
                    oidc_group = excluded.oidc_group
                """,
                (
                    mid,
                    name,
                    email.strip().lower(),
                    role,
                    json.dumps(allowed_projects),
                    max_approval_eur,
                    1 if can_edit_policies else 0,
                    oidc_group,
                    now,
                ),
            )
        return self.get_member_by_email(email) or {}

    def delete_member(self, member_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM members WHERE id = ?", (member_id,))
            return cur.rowcount > 0

    def record_partial_approval(
        self,
        *,
        approval_id: str,
        approvals_list: list[dict[str, Any]],
        edited_payload: dict[str, Any] | None,
        diff: dict[str, Any] | None,
        final_hash: str,
    ) -> tuple[bool, str]:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE approvals
                SET approvals_list_json = ?,
                    edited_payload_json = COALESCE(?, edited_payload_json),
                    diff_json = COALESCE(?, diff_json),
                    payload_hash = ?
                WHERE id = ? AND status = 'pending'
                """,
                (
                    json.dumps(approvals_list, ensure_ascii=False),
                    json.dumps(edited_payload) if edited_payload is not None else None,
                    json.dumps(diff) if diff is not None else None,
                    final_hash,
                    approval_id,
                ),
            )
            if cur.rowcount == 0:
                return False, "Approval is no longer pending"
            self._sync_fts_row(conn, approval_id)
            return True, "ok"

    def list_run_approvals(self, run_id: str) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM approvals WHERE run_id = ? ORDER BY step_index ASC, created_at ASC",
                (run_id,),
            ).fetchall()
        return [self._hydrate_approval(r) for r in rows]

    def retrigger_approval(self, approval_id: str, reason: str | None = None) -> tuple[bool, str]:
        now = int(time.time())
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE approvals
                SET status = 'pending',
                    decision = NULL,
                    approver = NULL,
                    approvals_list_json = '[]',
                    selected_choice = NULL,
                    human_text_response = NULL,
                    guidance = ?,
                    version = version + 1,
                    decided_at = NULL,
                    expires_at = ?
                WHERE id = ? AND allow_retrigger = 1
                """,
                (reason, now + 86400, approval_id),
            )
            if cur.rowcount == 0:
                return False, "Re-trigger ist für dieses Gate nicht erlaubt oder nicht gefunden."
            self._sync_fts_row(conn, approval_id)
            return True, "ok"

    def atomic_decide(
        self,
        *,
        approval_id: str,
        new_status: str,
        decision: str,
        approver: str,
        approvals_list: list[dict[str, Any]] | None = None,
        selected_choice: str | None = None,
        human_text_response: str | None = None,
        edited_payload: dict[str, Any] | None,
        diff: dict[str, Any] | None,
        final_hash: str,
        guidance: str | None,
        approval_token: str | None,
    ) -> tuple[bool, str]:
        """Atomically transition pending -> decided so double-clicks can never execute twice."""
        now = int(time.time())
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE approvals
                SET status = ?,
                    decision = ?,
                    approver = ?,
                    approvals_list_json = COALESCE(?, approvals_list_json),
                    selected_choice = COALESCE(?, selected_choice),
                    human_text_response = COALESCE(?, human_text_response),
                    edited_payload_json = ?,
                    diff_json = ?,
                    payload_hash = ?,
                    guidance = ?,
                    approval_token = ?,
                    decided_at = ?
                WHERE id = ? AND status = 'pending'
                """,
                (
                    new_status,
                    decision,
                    approver,
                    json.dumps(approvals_list, ensure_ascii=False) if approvals_list is not None else None,
                    selected_choice,
                    human_text_response,
                    json.dumps(edited_payload) if edited_payload is not None else None,
                    json.dumps(diff) if diff is not None else None,
                    final_hash,
                    guidance,
                    approval_token,
                    now,
                    approval_id,
                ),
            )
            if cur.rowcount == 0:
                return False, "Already decided or not pending (idempotency lock)"
            self._sync_fts_row(conn, approval_id)
            return True, "ok"

    def update_callback_status(
        self,
        approval_id: str,
        *,
        status: str,
        attempts: int,
        last_error: str | None = None,
    ) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE approvals
                SET callback_status = ?, callback_attempts = ?, callback_last_error = ?
                WHERE id = ?
                """,
                (status, attempts, last_error, approval_id),
            )

    def list_audit_events(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_ledger ORDER BY seq DESC LIMIT ?",
                (limit,),
            ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try:
                d["details"] = json.loads(d.pop("details_json"))
            except Exception:
                d["details"] = {}
            result.append(d)
        return result

    def clear_all_for_reseed(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM approvals")

    @staticmethod
    def _hydrate_approval(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["payload"] = json.loads(d.pop("payload_json"))
        edited = d.pop("edited_payload_json")
        d["edited_payload"] = json.loads(edited) if edited else None
        diff = d.pop("diff_json")
        d["diff"] = json.loads(diff) if diff else None
        d["display_fields"] = json.loads(d.pop("display_fields_json"))
        d["editable_fields"] = json.loads(d.pop("editable_fields_json"))
        d["approvals_list"] = json.loads(d.pop("approvals_list_json", "[]") or "[]")
        d["required_approvals"] = int(d.get("required_approvals") or 1)
        d["pipeline_steps"] = json.loads(d.pop("pipeline_steps_json", "[]") or "[]")
        d["choices"] = json.loads(d.pop("choices_json", "[]") or "[]")
        d["assets"] = json.loads(d.pop("assets_json", "[]") or "[]")
        d["allow_retrigger"] = bool(d.get("allow_retrigger", 0))
        d["step_index"] = int(d.get("step_index") or 1)
        d["forbid_self_approval"] = bool(d["forbid_self_approval"])
        return d
