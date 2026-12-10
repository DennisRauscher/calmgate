# Integrating CalmGate with OpenClaw

Connect OpenClaw routines to CalmGate either via the **Streamable HTTP MCP endpoint** (`POST /mcp`) or a lightweight pre-action HTTP hook so every sensitive tool call pauses in your centralized team inbox.

## 1. Create a dedicated OpenClaw project queue

```bash
curl -X POST http://localhost:3080/v1/projects \
  -H "Content-Type: application/json" \
  -d '{
    "name": "OpenClaw VIP Support",
    "source_type": "openclaw",
    "description": "Drafts replies to enterprise support tickets"
  }'
```

## 2. Option A: Connect via MCP

Configure CalmGate as an MCP tool server in OpenClaw:
- **Endpoint:** `http://localhost:3080/mcp`
- **Header:** `X-API-Key: <your_project_api_key>`

Instruct your OpenClaw agent to call `calmgate_request_approval` before sending external messages or modifying production records, then poll `calmgate_check_ticket`.

## 3. Option B: Pre-action REST hook

```bash
curl -X POST http://localhost:3080/v1/approvals \
  -H "Content-Type: application/json" \
  -H "X-API-Key: <your_project_api_key>" \
  -d '{
    "action": "email.send_external",
    "source": "openclaw:vip-support",
    "requester": "openclaw-agent@acme.de",
    "agent_summary": "Drafted apology reply for TechCorp AG.",
    "payload": {
      "to": "buyer@techcorp.de",
      "subject": "Update on order #4491",
      "body": "Hello, your shipment is scheduled for tomorrow morning."
    }
  }'
```

If a reviewer edits `subject` or `body` inside CalmGate, read the updated text from `edited_payload` before sending the email.
