# Integrating CalmGate with Python & TypeScript SDKs

Both SDKs have **zero external runtime dependencies** and support single-step guards, multi-approval quorum, editorial pipelines, and Ed25519 token verification.

## Python (`sdk/python`)

```python
from calmgate_sdk import CalmGate, ApprovalDeniedError

gate = CalmGate(
    base_url="http://localhost:3080",
    api_key="hg_demo_dev_key_change_me",
    project_id="proj_billing_n8n",
)

@gate.guard(action="stripe.refund", agent_summary="Refund duplicate invoice")
def issue_refund(customer_name: str, amount_eur: float, invoice_id: str):
    print(f"Issuing refund of EUR {amount_eur} to {customer_name} ({invoice_id})")

try:
    issue_refund(customer_name="Acme GmbH", amount_eur=750.0, invoice_id="INV-2026-9001")
except ApprovalDeniedError as err:
    print("Blocked:", err)
```

For multi-step editorial pipelines, call `gate.request_approval(..., run_id="run_q4", pipeline_steps=[...], input_mode="hybrid", choices=[...], assets=[...], allow_retrigger=True)` and inspect results via `gate.wait_for_decision(ticket["approval_id"])`.

## TypeScript (`sdk/typescript`)

```ts
import { CalmGateClient } from "@calmgate/sdk";

const gate = new CalmGateClient({
  baseUrl: "http://localhost:3080",
  apiKey: "hg_demo_dev_key_change_me",
  projectId: "proj_vip_openclaw",
});

const sendExternalEmail = gate.guard(
  { action: "email.send_external", agentSummary: "Reply to enterprise customer" },
  async (payload, decision) => {
    // `payload` automatically includes any policy-allowed human edits
    console.log("Sending approved email with token:", decision.approval_token);
    return payload;
  },
);

await sendExternalEmail({
  to: "buyer@techcorp.de",
  subject: "Update on order #4491",
  body: "Your shipment arrives tomorrow.",
});
```
