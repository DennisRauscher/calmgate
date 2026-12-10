"""Default-Deny YAML Policy Engine with safe expression evaluation, Shadow Mode, JIT & Learned Rules."""
from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass
class PolicyDecision:
    effect: str  # "allow" | "deny" | "require_approval"
    mode: str  # "enforce" | "shadow"
    rule_id: str
    risk_level: str
    blast_radius: str
    display_fields: list[str]
    editable_fields: list[str]
    require_step_up: str  # "none" | "otp"
    required_approvals: int
    forbid_self_approval: bool
    remind_after_minutes: int | None
    escalate_to: str | None
    expires_in_minutes: int
    reason: str
    on_expire: str = "deny"  # "deny" | "approve"
    shadow_would_be: str | None = None


_COND_RE = re.compile(
    r"^\s*([a-zA-Z0-9_]+)\s*(<=|>=|==|!=|<|>)\s*(threshold\.[a-zA-Z0-9_]+|-?\d+(?:\.\d+)?|'[^']*'|\"[^\"]*\")\s*$"
)


def _eval_condition(expr: str | None, payload: dict[str, Any], thresholds: dict[str, float]) -> bool:
    if expr is None:
        return True
    s = str(expr).strip()
    if s.lower() in ("true", ""):
        return True
    if s.lower() == "false":
        return False
    m = _COND_RE.match(s)
    if not m:
        return False
    field, op, rhs_raw = m.groups()
    if field not in payload:
        return False
    lhs = payload[field]
    if rhs_raw.startswith("threshold."):
        t_key = rhs_raw.split(".", 1)[1]
        if t_key not in thresholds:
            return False
        rhs: Any = thresholds[t_key]
    elif (rhs_raw.startswith("'") and rhs_raw.endswith("'")) or (
        rhs_raw.startswith('"') and rhs_raw.endswith('"')
    ):
        rhs = rhs_raw[1:-1]
    else:
        rhs = float(rhs_raw)

    try:
        if isinstance(rhs, (int, float)):
            lhs = float(lhs)
        if op == "<=":
            return lhs <= rhs
        if op == ">=":
            return lhs >= rhs
        if op == "<":
            return lhs < rhs
        if op == ">":
            return lhs > rhs
        if op == "==":
            return lhs == rhs
        if op == "!=":
            return lhs != rhs
    except Exception:
        return False
    return False


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:
        return "—"


class PolicyEngine:
    def __init__(self, policy_path: Path):
        self.policy_path = policy_path
        self.raw = self._load()

    def _load(self) -> dict[str, Any]:
        with self.policy_path.open("r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}

    def get_raw_yaml(self) -> str:
        return self.policy_path.read_text(encoding="utf-8")

    @staticmethod
    def validate_yaml(yaml_text: str) -> tuple[bool, dict[str, Any] | None, str]:
        try:
            parsed = yaml.safe_load(yaml_text)
        except yaml.YAMLError as exc:
            return False, None, f"YAML syntax error: {exc}"
        if not isinstance(parsed, dict):
            return False, None, "Root of policy.yaml must be a YAML mapping."
        default_eff = parsed.get("default", "deny")
        if default_eff not in ("deny", "allow"):
            return False, None, "Field 'default' must be 'deny' or 'allow'."
        rules = parsed.get("rules", [])
        if not isinstance(rules, list):
            return False, None, "Field 'rules' must be a list."
        for idx, r in enumerate(rules):
            if not isinstance(r, dict):
                return False, None, f"Rule #{idx + 1} must be a mapping."
            if not r.get("id") or not r.get("action"):
                return False, None, f"Rule #{idx + 1} requires both 'id' and 'action'."
            eff = r.get("effect", "require_approval")
            if eff not in ("allow", "deny", "require_approval"):
                return False, None, f"Rule '{r['id']}' has invalid effect '{eff}'."
        thresholds = parsed.get("thresholds", {})
        if thresholds is not None and not isinstance(thresholds, dict):
            return False, None, "Field 'thresholds' must be a mapping of key -> number."
        for k, v in (thresholds or {}).items():
            try:
                float(v)
            except (TypeError, ValueError):
                return False, None, f"Threshold '{k}' must be numeric."
        return True, parsed, "ok"

    def reload_from_yaml(self, yaml_text: str) -> tuple[bool, str]:
        import os

        ok, parsed, err = self.validate_yaml(yaml_text)
        if not ok or parsed is None:
            return False, err
        tmp_path = self.policy_path.with_suffix(".yaml.tmp")
        tmp_path.write_text(yaml_text, encoding="utf-8")
        os.replace(tmp_path, self.policy_path)
        self.raw = parsed
        return True, "ok"

    def reload(self) -> None:
        self.raw = self._load()

    @property
    def default_effect(self) -> str:
        return str(self.raw.get("default", "deny"))

    @property
    def rules(self) -> list[dict[str, Any]]:
        return list(self.raw.get("rules") or [])

    def default_thresholds(self) -> dict[str, float]:
        return {k: float(v) for k, v in (self.raw.get("thresholds") or {}).items()}

    def merged_thresholds(self, db_overrides: dict[str, float]) -> dict[str, float]:
        merged = self.default_thresholds()
        merged.update(db_overrides)
        return merged

    def effective_thresholds(self, db_overrides: dict[str, float]) -> dict[str, float]:
        return self.merged_thresholds(db_overrides)

    def list_rules(
        self,
        mode_overrides: dict[str, str],
        approval_count_overrides: dict[str, int] | None = None,
        timeout_overrides: dict[str, dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        count_ov = approval_count_overrides or {}
        to_ov = timeout_overrides or {}
        out = []
        for r in self.raw.get("rules", []):
            item = dict(r)
            item["effective_mode"] = mode_overrides.get(r["id"], r.get("mode", "enforce"))
            base_req = int(r.get("required_approvals", 1))
            item["effective_required_approvals"] = int(count_ov.get(r["id"], base_req))
            t_ov = to_ov.get(r["id"]) or {}
            item["effective_expires_in_minutes"] = int(t_ov.get("expires_in_minutes", r.get("expires_in_minutes", 1440)))
            item["effective_on_expire"] = str(t_ov.get("on_expire", r.get("on_expire", "deny")))
            out.append(item)
        return out

    def evaluate(
        self,
        *,
        action: str,
        payload: dict[str, Any],
        threshold_overrides: dict[str, float],
        mode_overrides: dict[str, str],
        approval_count_overrides: dict[str, int] | None = None,
        timeout_overrides: dict[str, dict[str, Any]] | None = None,
        active_jit_grants: list[dict[str, Any]],
        learned_rules: list[dict[str, Any]],
    ) -> PolicyDecision:
        thresholds = self.merged_thresholds(threshold_overrides)
        count_ov = approval_count_overrides or {}
        to_ov = timeout_overrides or {}

        # 1. Check active JIT temporary grants first (ephemeral zero-standing-privilege pass)
        for g in active_jit_grants:
            if fnmatch.fnmatch(action, g["action"]):
                mf, mv = g.get("match_field"), g.get("match_value")
                if not mf or str(payload.get(mf, "")) == str(mv):
                    return PolicyDecision(
                        effect="allow",
                        mode="enforce",
                        rule_id=f"jit:{g['id']}",
                        risk_level="low",
                        blast_radius=f"JIT Pass aktiv ({action})",
                        display_fields=list(payload.keys())[:5],
                        editable_fields=[],
                        require_step_up="none",
                        required_approvals=1,
                        forbid_self_approval=False,
                        remind_after_minutes=None,
                        escalate_to=None,
                        expires_in_minutes=60,
                        reason=f"Auto-allowed via temporary JIT grant by {g['granted_by']}",
                    )

        # 2. Check learned "Approve & Remember" rules
        for lr in learned_rules:
            if fnmatch.fnmatch(action, lr["action"]):
                if str(payload.get(lr["match_field"], "")) == str(lr["match_value"]):
                    max_amt = lr.get("max_amount_eur")
                    amt_ok = True
                    if max_amt is not None and "amount_eur" in payload:
                        try:
                            amt_ok = float(payload["amount_eur"]) <= float(max_amt)
                        except Exception:
                            amt_ok = False
                    if amt_ok:
                        return PolicyDecision(
                            effect="allow",
                            mode="enforce",
                            rule_id=f"learned:{lr['id']}",
                            risk_level="low",
                            blast_radius=f"Learned Rule ({lr['match_field']}={lr['match_value']})",
                            display_fields=list(payload.keys())[:5],
                            editable_fields=[],
                            require_step_up="none",
                            required_approvals=1,
                            forbid_self_approval=False,
                            remind_after_minutes=None,
                            escalate_to=None,
                            expires_in_minutes=60,
                            reason=f"Auto-allowed via Approve & Remember rule created by {lr['created_by']}",
                        )

        # 3. Evaluate YAML rules in order
        for rule in self.raw.get("rules", []):
            if not fnmatch.fnmatch(action, rule.get("action", "")):
                continue
            if not _eval_condition(rule.get("when"), payload, thresholds):
                continue

            rule_id = rule["id"]
            effect = rule.get("effect", "deny")
            mode = mode_overrides.get(rule_id, rule.get("mode", "enforce"))
            risk_level = rule.get("risk_level", "medium")
            tmpl = rule.get("blast_radius_template")
            blast_radius = (
                tmpl.format_map(_SafeDict(payload))
                if tmpl
                else f"Aktion {action} ({len(payload)} Felder)"
            )
            display_fields = list(rule.get("display_fields") or list(payload.keys())[:6])
            editable_fields = list(rule.get("editable_fields") or [])
            step_up = (
                "otp"
                if _eval_condition(rule.get("require_step_up_when", "false"), payload, thresholds)
                else "none"
            )
            req_approvals = int(count_ov.get(rule_id, rule.get("required_approvals", 1)))
            if rule.get("multi_approval_when") and _eval_condition(
                rule.get("multi_approval_when"), payload, thresholds
            ):
                req_approvals = max(req_approvals, int(rule.get("multi_approval_count", 2)))
            forbid_self = bool(rule.get("forbid_self_approval", False))
            remind = rule.get("remind_after_minutes")
            escalate = rule.get("escalate_to")
            t_ov = to_ov.get(rule_id) or {}
            expires = int(t_ov.get("expires_in_minutes", rule.get("expires_in_minutes", 1440)))
            on_expire = str(t_ov.get("on_expire", rule.get("on_expire", "deny")))
            if on_expire not in ("deny", "approve"):
                on_expire = "deny"

            if mode == "shadow" and effect in ("require_approval", "deny"):
                return PolicyDecision(
                    effect="allow",
                    mode="shadow",
                    rule_id=rule_id,
                    risk_level=risk_level,
                    blast_radius=blast_radius,
                    display_fields=display_fields,
                    editable_fields=editable_fields,
                    require_step_up=step_up,
                    required_approvals=req_approvals,
                    forbid_self_approval=forbid_self,
                    remind_after_minutes=remind,
                    escalate_to=escalate,
                    expires_in_minutes=expires,
                    on_expire=on_expire,
                    reason=f"Shadow Mode: allowed live, would have been '{effect}'",
                    shadow_would_be=effect,
                )

            return PolicyDecision(
                effect=effect,
                mode=mode,
                rule_id=rule_id,
                risk_level=risk_level,
                blast_radius=blast_radius,
                display_fields=display_fields,
                editable_fields=editable_fields,
                require_step_up=step_up,
                required_approvals=req_approvals,
                forbid_self_approval=forbid_self,
                remind_after_minutes=remind,
                escalate_to=escalate,
                expires_in_minutes=expires,
                on_expire=on_expire,
                reason=rule.get("description", f"Matched rule {rule_id}"),
            )

        # 4. Default-Deny fallback
        default_effect = self.raw.get("default", "deny")
        return PolicyDecision(
            effect=default_effect,
            mode="enforce",
            rule_id="default-deny",
            risk_level="high",
            blast_radius=f"Unbekannte Aktion: {action}",
            display_fields=list(payload.keys())[:6],
            editable_fields=[],
            require_step_up="none",
            required_approvals=1,
            forbid_self_approval=True,
            remind_after_minutes=None,
            escalate_to=None,
            expires_in_minutes=60,
            reason="Default-Deny policy: no explicit rule matched.",
        )
