# Integrating CalmGate with n8n

Use CalmGate to pause n8n workflows before high-impact actions (payments, outbound emails, CRM writes, or editorial publishing) and resume them automatically once a human approves or edits the payload.

## Option 1: n8n Community Node (`n8n-nodes-calmgate`)

1. Build or install the bundled node package in [`packages/n8n-nodes-calmgate`](../../packages/n8n-nodes-calmgate).
2. Create a **CalmGate API** credential with:
   - **Base URL:** `http://calmgate:3080` (inside Docker) or `http://localhost:3080`
   - **API Key:** your project-scoped `X-API-Key` from the CalmGate Connect Hub
3. Add the **CalmGate** node and choose an operation (`Request Approval`, `Verify Token`, `Get Pipeline Run`, or `Retrigger Gate`).

## Option 2: HTTP Request + Wait Node (zero plugins required)

Place an **HTTP Request** node directly before an n8n **Wait** node (`Resume: On Webhook Call`).

```json
{
  "method": "POST",
  "url": "http://calmgate:3080/v1/approvals",
  "headers": {
    "X-API-Key": "hg_proj_your_project_key",
    "Content-Type": "application/json"
  },
  "body": {
    "action": "stripe.refund",
    "source": "n8n:billing-workflow",
    "requester": "billing-agent@acme.de",
    "agent_summary": "Customer requested refund for duplicate charge.",
    "resume_url": "={{ $execution.resumeUrl.replace('http://localhost:5678', 'http://n8n:5678') }}",
    "payload": {
      "customer_name": "={{ $json.customer_name }}",
      "amount_eur": "={{ $json.amount_eur }}",
      "currency": "EUR",
      "invoice_id": "={{ $json.invoice_id }}"
    }
  }
}
```

When a human approves (or edits and approves) the card, CalmGate sends a signed `POST` callback to `resume_url` with:
- `decision` (`approved`, `denied`, `revise`)
- `payload` (including any allowed edits)
- `approval_token` (Ed25519 anti-TOCTOU token)
- `selected_choice` and `human_text_response` (for editorial/hybrid gates)

## Import the 3 included starter workflows

```bash
docker exec calmgate-n8n n8n import:workflow --separate --input=/demo-workflows
```
