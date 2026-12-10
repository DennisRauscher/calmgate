# Integrating CalmGate with Make, Zapier & Generic Webhooks

Any automation platform that can send an HTTP `POST` request and receive a webhook callback integrates with CalmGate in two steps.

## 1. Submit the action from your scenario or Zap

Send an HTTP `POST` to `https://your-calmgate-domain/v1/approvals`:

```json
{
  "action": "accounting.approve_invoice",
  "project_id": "proj_datev_chatgpt",
  "source": "make:invoice-pipeline",
  "requester": "invoice-bot@acme.de",
  "resume_url": "https://hook.eu2.make.com/your-resume-webhook",
  "agent_summary": "Monthly cloud infrastructure invoice detected.",
  "payload": {
    "vendor": "Hetzner Online GmbH",
    "invoice_number": "HETZ-2026-1102",
    "amount_eur": 142.80,
    "cost_center": "IT-INFRA"
  }
}
```

In production mode (`CALMGATE_MODE=production`), add your webhook host (for example `hook.eu2.make.com` or `hooks.zapier.com`) to `CALMGATE_ALLOWED_RESUME_HOSTS`.

## 2. Receive the signed decision callback

When a human approves, edits, or rejects the item, CalmGate sends a `POST` request to `resume_url` signed with:
- Header: `X-CalmGate-Signature: sha256=<hmac_hex>` (computed with `CALMGATE_WEBHOOK_SECRET`)
- Body: `approval_id`, `decision`, `approved`, `payload` (final edited payload), `approval_token`, `selected_choice`, `human_text_response`, and `guidance`.

Failed callbacks retry automatically with exponential backoff.
