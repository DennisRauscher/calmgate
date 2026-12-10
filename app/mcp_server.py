"""Dual-Mode MCP Server & Proxy (stdio + Streamable HTTP) for CalmGate.

Uses an async ticket pattern so long-running human approvals never time out MCP clients:
  1. calmgate_request_approval -> returns a ticket immediately (approval_id + magic_url)
  2. calmgate_check_ticket     -> polls decision, edited payload, choice/text & Ed25519 token
  3. calmgate_get_pipeline_run -> fetches all steps & assets of a multi-step run
  4. calmgate_retrigger_gate   -> re-opens an earlier gate if allow_retrigger is enabled
  5. calmgate_verify_token     -> verifies an Ed25519 anti-TOCTOU token against the payload

Run as stdio MCP proxy for Claude Desktop / Cursor / Hermes:
  python -m app.mcp_server --url http://localhost:3080 --api-key hg_demo_dev_key_change_me
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any, Callable

MCP_PROTOCOL_VERSION = "2025-03-26"
SERVER_INFO = {"name": "calmgate-mcp", "version": "1.2.0"}

TOOL_CAPABILITY: dict[str, str] = {
    "calmgate_request_approval": "allow_request",
    "calmgate_report_incident": "allow_request",
    "calmgate_check_ticket": "allow_read",
    "calmgate_list_approvals": "allow_read",
    "calmgate_get_pipeline_run": "allow_read",
    "calmgate_verify_token": "allow_read",
    "calmgate_update_draft": "allow_edit_draft",
    "calmgate_retrigger_gate": "allow_retrigger",
    "calmgate_decide_approval": "allow_decide",
    "calmgate_get_config": "allow_admin_config",
    "calmgate_update_policy_yaml": "allow_admin_config",
    "calmgate_update_threshold": "allow_admin_config",
    "calmgate_set_rule_config": "allow_admin_config",
}

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "calmgate_list_approvals",
        "description": (
            "Search and list CalmGate approvals (pending, approved, denied, or all) "
            "using SQLite FTS5 full-text search and server-side pagination."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["pending", "approved", "denied", "shadow_allowed", "all"]},
                "project_id": {"type": "string"},
                "q": {"type": "string", "description": "Optional FTS5 full-text search query"},
                "page": {"type": "integer", "default": 1},
                "page_size": {"type": "integer", "default": 20},
            },
        },
    },
    {
        "name": "calmgate_update_draft",
        "description": (
            "Revise a pending approval's editable draft fields (within policy editable_fields allowlist) "
            "and/or update rich-text/HTML/file assets on behalf of a human reviewer, without approving it."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["approval_id"],
            "properties": {
                "approval_id": {"type": "string", "description": "Pending approval ID to revise"},
                "edited_fields": {"type": "object", "description": "Editable payload fields allowed by policy"},
                "assets": {"type": "array", "items": {"type": "object"}, "description": "Updated assets (e.g. revised HTML/Rich-Text or attachments)"},
                "agent_summary": {"type": "string", "description": "Short note explaining what was revised"},
                "actor": {"type": "string", "description": "Agent identity recorded in the Ed25519 audit ledger"},
            },
        },
    },
    {
        "name": "calmgate_decide_approval",
        "description": (
            "Submit a decision (approved, denied, or revise) on a pending approval via MCP. "
            "Disabled by default in CalmGate policy to prevent unauthorized AI auto-approvals."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["approval_id", "decision"],
            "properties": {
                "approval_id": {"type": "string"},
                "decision": {"type": "string", "enum": ["approved", "denied", "revise"]},
                "approver": {"type": "string"},
                "edited_fields": {"type": "object"},
                "selected_choice": {"type": "string"},
                "human_text_response": {"type": "string"},
                "guidance": {"type": "string"},
            },
        },
    },
    {
        "name": "calmgate_request_approval",
        "description": (
            "Submit a sensitive action or editorial pipeline gate to CalmGate. "
            "Returns immediately with an async ticket (approval_id, status, magic_url) "
            "or an immediate policy decision (auto_allowed / auto_denied / shadow_allowed)."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["action", "payload"],
            "properties": {
                "action": {"type": "string", "description": "Policy action name, e.g. stripe.refund, email.send_external, editorial.copy"},
                "payload": {"type": "object", "description": "Canonical action parameters rendered in the fact box"},
                "agent_summary": {"type": "string", "description": "Untrusted short explanation from the agent"},
                "project_id": {"type": "string", "description": "Target project queue ID"},
                "source": {"type": "string", "description": "Caller identifier, e.g. mcp:claude-desktop"},
                "requester": {"type": "string", "description": "Requester identity"},
                "run_id": {"type": "string", "description": "Optional pipeline run ID grouping multiple steps"},
                "run_title": {"type": "string", "description": "Optional human-readable pipeline title"},
                "step_index": {"type": "integer", "description": "1-based step index inside the pipeline"},
                "step_name": {"type": "string", "description": "Step label, e.g. '2. Key-Visuals'"},
                "pipeline_steps": {"type": "array", "items": {"type": "string"}, "description": "Ordered list of step names"},
                "allow_retrigger": {"type": "boolean", "description": "Allow humans to jump back and re-trigger this step"},
                "input_mode": {"type": "string", "enum": ["approve_deny", "multiple_choice", "text_input", "hybrid"]},
                "choices": {"type": "array", "items": {"type": "object"}, "description": "Multiple choice option objects"},
                "assets": {"type": "array", "items": {"type": "object"}, "description": "Visual or text assets to preview"},
            },
        },
    },
    {
        "name": "calmgate_report_incident",
        "description": (
            "Fail-safe tool for AI agents: report a pipeline failure, API error, or unexpected state "
            "to CalmGate so a human can choose how to recover (Retry, Skip, Manual Fix, or Abort)."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["title", "error_message"],
            "properties": {
                "title": {"type": "string", "description": "Short incident title"},
                "error_message": {"type": "string", "description": "Exact error message or HTTP failure"},
                "error_code": {"type": "string", "description": "Optional error code, e.g. HTTP_429 or TIMEOUT"},
                "failed_step": {"type": "string", "description": "Pipeline step or tool name that failed"},
                "context": {"type": "string", "description": "Diagnostic context or stack excerpt"},
                "project_id": {"type": "string"},
                "run_id": {"type": "string"},
                "run_title": {"type": "string"},
                "resume_url": {"type": "string"},
            },
        },
    },
    {
        "name": "calmgate_check_ticket",
        "description": (
            "Check the status of an async CalmGate approval ticket. "
            "Returns status (pending, approved, denied, revise), approval_token, "
            "edited_payload, selected_choice, human_text_response, and guidance."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["approval_id"],
            "properties": {
                "approval_id": {"type": "string", "description": "The ticket ID returned by calmgate_request_approval"},
            },
        },
    },
    {
        "name": "calmgate_get_pipeline_run",
        "description": "Retrieve all steps, decisions, chosen options, and assets belonging to a pipeline run_id.",
        "inputSchema": {
            "type": "object",
            "required": ["run_id"],
            "properties": {
                "run_id": {"type": "string", "description": "The pipeline run identifier"},
            },
        },
    },
    {
        "name": "calmgate_retrigger_gate",
        "description": "Re-open a previous pipeline gate as pending when allow_retrigger is enabled.",
        "inputSchema": {
            "type": "object",
            "required": ["approval_id"],
            "properties": {
                "approval_id": {"type": "string"},
                "actor": {"type": "string"},
                "reason": {"type": "string"},
            },
        },
    },
    {
        "name": "calmgate_verify_token",
        "description": "Verify a short-lived Ed25519 anti-TOCTOU approval token against the exact payload before execution.",
        "inputSchema": {
            "type": "object",
            "required": ["approval_token", "action", "payload"],
            "properties": {
                "approval_token": {"type": "string"},
                "action": {"type": "string"},
                "payload": {"type": "object"},
            },
        },
    },
    {
        "name": "calmgate_get_config",
        "description": "Admin MCP tool: read live policy.yaml, thresholds, rule modes/quorums, and MCP settings. Requires allow_admin_config and admin:config API key.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "calmgate_update_policy_yaml",
        "description": "Admin MCP tool: validate and hot-reload policy.yaml at runtime without restarting CalmGate. Requires allow_admin_config and admin:config API key.",
        "inputSchema": {
            "type": "object",
            "required": ["yaml_content"],
            "properties": {
                "yaml_content": {"type": "string", "description": "Full valid policy.yaml content"},
                "actor": {"type": "string", "description": "Admin/agent identity recorded in Ed25519 audit ledger"},
            },
        },
    },
    {
        "name": "calmgate_update_threshold",
        "description": "Admin MCP tool: update a live numeric policy threshold (e.g. refund_auto_limit). Requires allow_admin_config and admin:config API key.",
        "inputSchema": {
            "type": "object",
            "required": ["key", "value"],
            "properties": {
                "key": {"type": "string"},
                "value": {"type": "number"},
                "actor": {"type": "string"},
            },
        },
    },
    {
        "name": "calmgate_set_rule_config",
        "description": "Admin MCP tool: update a rule's live mode (enforce/shadow) and/or multi-approval quorum (1-10). Requires allow_admin_config and admin:config API key.",
        "inputSchema": {
            "type": "object",
            "required": ["rule_id"],
            "properties": {
                "rule_id": {"type": "string"},
                "mode": {"type": "string", "enum": ["enforce", "shadow"]},
                "required_approvals": {"type": "integer", "minimum": 1, "maximum": 10},
                "actor": {"type": "string"},
            },
        },
    },
]


def handle_mcp_jsonrpc(
    message: dict[str, Any],
    tool_executor: Callable[[str, dict[str, Any]], dict[str, Any]],
    mcp_settings: dict[str, bool] | None = None,
) -> dict[str, Any] | None:
    """Process a single MCP JSON-RPC 2.0 request with granular capability enforcement."""
    req_id = message.get("id")
    method = message.get("method", "")
    params = message.get("params") or {}
    perms = mcp_settings if mcp_settings is not None else {
        "enabled": True,
        "allow_read": True,
        "allow_request": True,
        "allow_edit_draft": True,
        "allow_decide": False,
        "allow_retrigger": True,
    }

    # Notifications have no id and expect no response
    if req_id is None and method.startswith("notifications/"):
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": True}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        if not perms.get("enabled", True):
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": []}}
        visible_tools = [
            t for t in MCP_TOOLS
            if perms.get(TOOL_CAPABILITY.get(t["name"], "allow_read"), False)
        ]
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": visible_tools}}

    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments") or {}
        if not perms.get("enabled", True):
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": "Blocked: MCP interface is disabled by CalmGate administrator."}],
                    "isError": True,
                },
            }
        cap = TOOL_CAPABILITY.get(tool_name)
        if cap and not perms.get(cap, False):
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Blocked: MCP capability '{cap}' (tool '{tool_name}') is disabled in CalmGate settings."}],
                    "isError": True,
                },
            }
        try:
            result = tool_executor(tool_name, arguments)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}],
                    "structuredContent": result,
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def _http_call(base_url: str, api_key: str, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    url = f"{base_url.rstrip('/')}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json", "X-API-Key": api_key}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"CalmGate HTTP {exc.code}: {detail}") from exc


def make_http_proxy_executor(base_url: str, api_key: str) -> Callable[[str, dict[str, Any]], dict[str, Any]]:
    def _exec(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        if tool_name == "calmgate_list_approvals":
            from urllib.parse import urlencode
            qs = urlencode({k: v for k, v in args.items() if v is not None})
            return _http_call(base_url, api_key, "GET", f"/v1/approvals?{qs}")
        if tool_name == "calmgate_update_draft":
            aid = args["approval_id"]
            body = {k: v for k, v in args.items() if k != "approval_id"}
            return _http_call(base_url, api_key, "PATCH", f"/v1/approvals/{aid}/draft", body)
        if tool_name == "calmgate_decide_approval":
            aid = args["approval_id"]
            body = {k: v for k, v in args.items() if k != "approval_id"}
            return _http_call(base_url, api_key, "POST", f"/v1/approvals/{aid}/decide", body)
        if tool_name == "calmgate_request_approval":
            payload = dict(args)
            payload.setdefault("source", "mcp:stdio")
            return _http_call(base_url, api_key, "POST", "/v1/approvals", payload)
        if tool_name == "calmgate_report_incident":
            payload = dict(args)
            payload.setdefault("source", "mcp:stdio")
            return _http_call(base_url, api_key, "POST", "/v1/incidents", payload)
        if tool_name == "calmgate_check_ticket":
            return _http_call(base_url, api_key, "GET", f"/v1/approvals/{args['approval_id']}")
        if tool_name == "calmgate_get_pipeline_run":
            return _http_call(base_url, api_key, "GET", f"/v1/runs/{args['run_id']}")
        if tool_name == "calmgate_retrigger_gate":
            return _http_call(
                base_url,
                api_key,
                "POST",
                f"/v1/approvals/{args['approval_id']}/retrigger",
                {"actor": args.get("actor", "mcp-agent"), "reason": args.get("reason", "")},
            )
        if tool_name == "calmgate_verify_token":
            return _http_call(base_url, api_key, "POST", "/v1/approvals/verify-token", args)
        if tool_name == "calmgate_get_config":
            return _http_call(base_url, api_key, "GET", "/v1/config/policy-yaml")
        if tool_name == "calmgate_update_policy_yaml":
            return _http_call(
                base_url,
                api_key,
                "PUT",
                "/v1/config/policy-yaml",
                {"yaml_content": args["yaml_content"], "actor": args.get("actor", "mcp-admin")},
            )
        if tool_name == "calmgate_update_threshold":
            return _http_call(
                base_url,
                api_key,
                "PUT",
                f"/v1/policy/thresholds/{args['key']}",
                {"value": args["value"], "actor": args.get("actor", "mcp-admin")},
            )
        if tool_name == "calmgate_set_rule_config":
            rid = args["rule_id"]
            out: dict[str, Any] = {"rule_id": rid}
            if args.get("mode"):
                out["mode"] = _http_call(
                    base_url,
                    api_key,
                    "PUT",
                    f"/v1/policy/rules/{rid}/mode",
                    {"mode": args["mode"], "actor": args.get("actor", "mcp-admin")},
                )
            if args.get("required_approvals") is not None:
                out["quorum"] = _http_call(
                    base_url,
                    api_key,
                    "PUT",
                    f"/v1/policy/rules/{rid}/quorum",
                    {"required_approvals": args["required_approvals"], "actor": args.get("actor", "mcp-admin")},
                )
            return out
        raise ValueError(f"Unknown MCP tool: {tool_name}")

    return _exec


def run_stdio_server(base_url: str, api_key: str) -> None:
    """Run MCP server over newline-delimited JSON-RPC on stdin/stdout."""
    executor = make_http_proxy_executor(base_url, api_key)
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue
        try:
            live_perms = _http_call(base_url, api_key, "GET", "/v1/mcp/settings").get("settings")
        except Exception:
            live_perms = None
        resp = handle_mcp_jsonrpc(msg, executor, mcp_settings=live_perms)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description="CalmGate Dual-Mode MCP Proxy (stdio)")
    parser.add_argument("--url", default=os.getenv("CALMGATE_BASE_URL", "http://localhost:3080"))
    parser.add_argument("--api-key", default=os.getenv("CALMGATE_API_KEY", "hg_demo_dev_key_change_me"))
    args = parser.parse_args()
    run_stdio_server(args.url, args.api_key)


if __name__ == "__main__":
    main()
