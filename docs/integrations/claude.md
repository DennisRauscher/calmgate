# Integrating CalmGate with Claude (Claude Desktop, Claude Code & MCP)

CalmGate includes a **Dual-Mode MCP proxy** (`Streamable HTTP` and `stdio`) built on an async ticket pattern so long-running human approvals never hit MCP client timeouts.

## Option 1: Streamable HTTP (recommended, zero local setup)

Point any Streamable HTTP MCP client directly at your running CalmGate instance:

```json
{
  "mcpServers": {
    "calmgate": {
      "url": "http://localhost:3080/mcp",
      "headers": {
        "X-API-Key": "hg_demo_dev_key_change_me"
      }
    }
  }
}
```

## Option 2: Local `stdio` proxy (Claude Desktop / Cursor)

Add this block to `claude_desktop_config.json` (or your MCP client config):

```json
{
  "mcpServers": {
    "calmgate": {
      "command": "python",
      "args": [
        "-m",
        "app.mcp_server",
        "--url",
        "http://localhost:3080",
        "--api-key",
        "hg_demo_dev_key_change_me"
      ],
      "cwd": "/path/to/calmgate"
    }
  }
}
```

## Available MCP tools & configurable permissions

CalmGate exposes up to 8 MCP tools grouped by capability, configurable live under **Policies & Limits** or `PUT /v1/mcp/settings`:

1. `calmgate_list_approvals` (`allow_read`): search and paginate approvals via SQLite FTS5.
2. `calmgate_check_ticket` (`allow_read`): poll an async ticket (`approved`, `denied`, `revise`, `approval_token`, `edited_payload`, `selected_choice`, `human_text_response`).
3. `calmgate_get_pipeline_run` (`allow_read`): fetch all previous steps and assets for a `run_id`.
4. `calmgate_verify_token` (`allow_read`): verify an Ed25519 anti-TOCTOU approval token against the actual payload.
5. `calmgate_request_approval` (`allow_request`): submit a new action or editorial pipeline gate and return immediately with an async ticket.
6. `calmgate_report_incident` (`allow_request`): fail-safe tool for agents to report pipeline errors or rate limits so a human can choose Retry, Fallback, or Abort.
6. `calmgate_update_draft` (`allow_edit_draft`): revise editable fields and/or read-only HTML/Rich-Text/file assets on a pending approval without approving it.
7. `calmgate_retrigger_gate` (`allow_retrigger`): re-open a previous step when `allow_retrigger` is enabled.
8. `calmgate_decide_approval` (`allow_decide`, **disabled by default**): approve, deny, or request revision via MCP — explicitly off by default to prevent AI agents from rubber-stamping approvals.
9. `calmgate_get_config`, `calmgate_update_policy_yaml`, `calmgate_update_threshold`, `calmgate_set_rule_config` (`allow_admin_config`, **disabled by default**): Admin MCP tools to inspect and hot-reload `policy.yaml`, thresholds, and rule modes/quorums at runtime. Requires **both** `allow_admin_config: true` and an `X-API-Key` carrying the `admin:config` scope.
