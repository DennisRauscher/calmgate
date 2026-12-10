# Integrating CalmGate with Slack & Microsoft Teams

CalmGate can push native **Slack Block Kit** cards and **Microsoft Teams Adaptive Cards v1.4** automatically whenever an action enters `pending`, while keeping the centralized inbox and Ed25519 audit ledger as the single source of truth.

## 1. Configure environment variables

Set one or both webhook URLs in your `.env` or `docker-compose.yml`:

```bash
CALMGATE_SLACK_WEBHOOK_URL=https://hooks.slack.com/services/T000/B000/XXXX
CALMGATE_SLACK_SIGNING_SECRET=your_slack_signing_secret
CALMGATE_TEAMS_WEBHOOK_URL=https://outlook.office.com/webhook/XXXX
```

## 2. Enable 1-click Approve/Deny from Slack (optional)

1. In your Slack App settings, enable **Interactivity & Shortcuts**.
2. Set the **Request URL** to:
   ```text
   https://your-calmgate-domain/v1/integrations/slack/interact
   ```
3. High-risk items requiring 6-digit Step-Up OTP or mandatory Multiple-Choice input automatically omit the 1-click Approve button and route the reviewer to the zero-login Magic Link review card instead.

## 3. Preview card payloads via API

Inspect the exact Slack Block Kit JSON and Teams Adaptive Card JSON for any approval:

```bash
curl -s http://localhost:3080/v1/approvals/<approval_id>/cards
```
