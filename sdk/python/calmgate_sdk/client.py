"""Zero-dependency Python SDK for CalmGate with @gate.guard(...) decorator."""
from __future__ import annotations

import functools
import inspect
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable


class ApprovalDeniedError(RuntimeError):
    """Raised when CalmGate denies or sends back an action for revision."""

    def __init__(self, message: str, decision: dict[str, Any] | None = None):
        super().__init__(message)
        self.decision = decision or {}


class ApprovalTimeoutError(TimeoutError):
    """Raised when waiting for a human decision exceeds timeout_seconds."""


@dataclass
class ApprovalDecision:
    approval_id: str
    status: str
    approved: bool
    payload: dict[str, Any]
    approval_token: str | None = None
    selected_choice: str | None = None
    human_text_response: str | None = None
    guidance: str | None = None
    magic_url: str | None = None


class CalmGate:
    """Client for CalmGate REST API with @gate.guard(...) decorator."""

    def __init__(
        self,
        base_url: str = "http://localhost:3080",
        api_key: str = "hg_demo_dev_key_change_me",
        project_id: str | None = None,
        source: str = "python-sdk",
        requester: str = "python-agent",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.project_id = project_id
        self.source = source
        self.requester = requester

    def _req(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json", "X-API-Key": self.api_key}
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"CalmGate HTTP {exc.code}: {detail}") from exc

    def request_approval(
        self,
        action: str,
        payload: dict[str, Any],
        *,
        agent_summary: str = "",
        project_id: str | None = None,
        source: str | None = None,
        requester: str | None = None,
        resume_url: str | None = None,
        run_id: str | None = None,
        run_title: str | None = None,
        step_index: int = 1,
        step_name: str | None = None,
        pipeline_steps: list[str] | None = None,
        allow_retrigger: bool = False,
        input_mode: str = "approve_deny",
        choices: list[dict[str, Any]] | None = None,
        assets: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "action": action,
            "payload": payload,
            "agent_summary": agent_summary,
            "source": source or self.source,
            "requester": requester or self.requester,
            "step_index": step_index,
            "allow_retrigger": allow_retrigger,
            "input_mode": input_mode,
        }
        pid = project_id or self.project_id
        if pid:
            body["project_id"] = pid
        if resume_url:
            body["resume_url"] = resume_url
        if run_id:
            body["run_id"] = run_id
        if run_title:
            body["run_title"] = run_title
        if step_name:
            body["step_name"] = step_name
        if pipeline_steps:
            body["pipeline_steps"] = pipeline_steps
        if choices:
            body["choices"] = choices
        if assets:
            body["assets"] = assets
        return self._req("POST", "/v1/approvals", body)

    def get_approval(self, approval_id: str) -> dict[str, Any]:
        return self._req("GET", f"/v1/approvals/{approval_id}")

    def get_run(self, run_id: str) -> dict[str, Any]:
        return self._req("GET", f"/v1/runs/{run_id}")

    def retrigger(self, approval_id: str, actor: str = "python-sdk", reason: str = "") -> dict[str, Any]:
        return self._req("POST", f"/v1/approvals/{approval_id}/retrigger", {"actor": actor, "reason": reason})

    def verify_token(self, approval_token: str, action: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._req(
            "POST",
            "/v1/approvals/verify-token",
            {"approval_token": approval_token, "action": action, "payload": payload},
        )

    def wait_for_decision(
        self,
        approval_id: str,
        *,
        poll_interval: float = 2.0,
        timeout_seconds: float = 300.0,
    ) -> ApprovalDecision:
        deadline = time.time() + timeout_seconds
        while True:
            item = self.get_approval(approval_id)
            status = item.get("status", "pending")
            if status != "pending":
                return ApprovalDecision(
                    approval_id=approval_id,
                    status=status,
                    approved=status in ("approved", "auto_allowed", "shadow_allowed"),
                    payload=item.get("edited_payload") or item.get("payload") or {},
                    approval_token=item.get("approval_token"),
                    selected_choice=item.get("selected_choice"),
                    human_text_response=item.get("human_text_response"),
                    guidance=item.get("guidance"),
                    magic_url=item.get("magic_url"),
                )
            if time.time() >= deadline:
                raise ApprovalTimeoutError(f"Timed out waiting for CalmGate approval {approval_id}")
            time.sleep(poll_interval)

    def guard(
        self,
        action: str,
        *,
        agent_summary: str = "",
        project_id: str | None = None,
        wait: bool = True,
        poll_interval: float = 2.0,
        timeout_seconds: float = 300.0,
        input_mode: str = "approve_deny",
        choices: list[dict[str, Any]] | None = None,
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Decorator that gates a Python function behind CalmGate before execution."""

        def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            sig = inspect.signature(fn)

            @functools.wraps(fn)
            def wrapper(*args: Any, **kwargs: Any) -> Any:
                bound = sig.bind(*args, **kwargs)
                bound.apply_defaults()
                payload = dict(bound.arguments)
                res = self.request_approval(
                    action=action,
                    payload=payload,
                    agent_summary=agent_summary or f"Call {fn.__name__}",
                    project_id=project_id,
                    input_mode=input_mode,
                    choices=choices,
                )
                status = res.get("status")
                if status in ("auto_allowed", "shadow_allowed"):
                    return fn(*args, **kwargs)
                if status == "auto_denied":
                    raise ApprovalDeniedError(f"Action '{action}' auto-denied by policy.", res)
                if not wait:
                    return res
                decision = self.wait_for_decision(
                    res["approval_id"],
                    poll_interval=poll_interval,
                    timeout_seconds=timeout_seconds,
                )
                if not decision.approved:
                    raise ApprovalDeniedError(
                        f"Action '{action}' was {decision.status}: {decision.guidance or ''}",
                        decision.__dict__,
                    )
                # Apply any policy-allowed edited fields back into function kwargs
                merged = dict(bound.arguments)
                merged.update({k: v for k, v in decision.payload.items() if k in sig.parameters})
                return fn(**merged)

            return wrapper

        return decorator
