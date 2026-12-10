# Integrating CalmGate with Hermes & Local Agents

Hermes and local agent runtimes can talk to CalmGate over **MCP (`stdio` or Streamable HTTP)** or directly via the REST API, with Ed25519 anti-TOCTOU token verification before executing sensitive local tools.

## 1. Connect via MCP `stdio` or HTTP

- **Streamable HTTP:** `POST http://localhost:3080/mcp` with `X-API-Key: <project_api_key>`
- **`stdio` proxy:**
  ```bash
  python -m app.mcp_server --url http://localhost:3080 --api-key <project_api_key>
  ```

## 2. Verify the Ed25519 token right before execution

Before running a destructive or irreversible local tool (for example a database write or CRM bulk update), verify that the approved payload was not tampered with:

```bash
curl -X POST http://localhost:3080/v1/approvals/verify-token \
  -H "Content-Type: application/json" \
  -d '{
    "approval_token": "hg1.<claims>.<sig>",
    "action": "crm.update_deal",
    "payload": {
      "deal_name": "Nordwind Maschinenbau GmbH",
      "new_stage": "Proposal Sent",
      "deal_value_eur": 18500
    }
  }'
```

Proceed only when `"valid": true` is returned.
