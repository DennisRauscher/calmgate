<p align="center">
  <img src="./docs/assets/calmgate-banner.svg" alt="CalmGate — The calm approval inbox and control plane for AI agents" width="100%" />
</p>

<p align="center">
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-Apache_2.0-1A2229.svg?style=flat-square" alt="Apache-2.0 License" /></a>
  <a href="#roadmap"><img src="https://img.shields.io/badge/version-1.2.0-E8872A.svg?style=flat-square" alt="Version 1.2.0" /></a>
  <a href="#60-second-quickstart"><img src="https://img.shields.io/badge/docker-1_container-3B4854.svg?style=flat-square" alt="Docker Ready" /></a>
  <a href="#security-and-compliance"><img src="https://img.shields.io/badge/audit-Ed25519_signed-2B6B4F.svg?style=flat-square" alt="Ed25519 Signed Audit" /></a>
  <a href="https://github.com/DennisRauscher/calmgate-skills"><img src="https://img.shields.io/badge/agent_skills-calmgate--skills-475569.svg?style=flat-square" alt="CalmGate Agent Skills" /></a>
</p>

<p align="center">
  <a href="#see-calmgate-in-action">Demo & Video</a> ·
  <a href="#60-second-quickstart">Quickstart</a> ·
  <a href="#integrations">Integrations</a> ·
  <a href="./docs/deployment-and-compliance.md">Cloud, DSGVO & HIPAA</a> ·
  <a href="#the-problem">The problem</a> ·
  <a href="#how-calmgate-compares">Comparison</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#agent-skills">Agent Skills</a> ·
  <a href="#roadmap">Roadmap</a> ·
  <a href="./CONTRIBUTING.md">Contributing</a>
</p>

**CalmGate** is a **source-agnostic**, open-source approval inbox, multi-step pipeline gate, compliance audit ledger, and default-deny policy engine for **any** AI agent, routine, or workflow automation. Connect ChatGPT, Claude, OpenClaw, Hermes, MCP clients, Python, TypeScript, REST/Webhooks, n8n, Make, Zapier, Slack, and Microsoft Teams — all running self-hosted in one Docker container.

<p align="center">
  <img src="./docs/assets/calmgate-ecosystem-graph.svg" alt="CalmGate Source-Agnostic Ecosystem: ChatGPT, Claude, OpenClaw, Hermes, MCP, Python, TypeScript, n8n, Make, Zapier into One Approval Gate" width="100%" />
</p>

## See CalmGate in action

### Full 2:27 Video Walkthrough (AI Automation Dennis)

<p align="center">
  <a href="https://youtu.be/83Hh6wuMweM">
    <img src="./docs/assets/youtube-walkthrough-card.png" alt="Watch the CalmGate 2:27 Walkthrough on AI Automation Dennis" width="85%" />
  </a>
</p>

<p align="center">
  <em>Watch the full end-to-end walkthrough on <a href="https://youtu.be/83Hh6wuMweM">AI Automation Dennis (YouTube)</a> — showing real autonomous AI fail-cases, live workflow pause &amp; resume (using n8n as an example), team reviews, MCP guardrails, and GDPR/HIPAA self-hosting.</em>
</p>

### Key Features (Live Demo GIFs)

| 1. Live Workflow Pause &amp; Resume (Example: n8n) | 2. Centralized Team Inbox &amp; Dynamic Rules |
|---|---|
| ![Live workflow pausing at CalmGate Wait node](./docs/assets/demo-n8n-pause.gif) | ![Centralized CalmGate Team Inbox with multi-approver quorum and auto-decline timeout](./docs/assets/demo-inbox-approval.gif) |
| Works with any webhook, SDK, MCP client, or workflow engine (shown here with n8n's Wait node): runs actively pause until approved. | Review together as a team with RBAC roles, configurable quorum (`2/2`), topic choices, and automatic timeout rules. |

| 3. Sandboxed HTML &amp; Hero Image Preview | 4. Multi-Channel Full Pipeline Highlight |
|---|---|
| ![Desktop and Mobile HTML blog preview next to generated hero image](./docs/assets/demo-html-preview.gif) | ![Full Pipeline Highlight view showing completed steps and active social channel gate](./docs/assets/demo-pipeline-highlight.gif) |
| Inspect rendered HTML in Desktop and Mobile view alongside generated visuals before anything hits production. | Keep every completed pipeline asset in context while the active LinkedIn / X gate is highlighted in amber. |

#### 5. MCP Anti-Auto-Approval Guard &amp; Loop Protection (`HTTP 429`)

<p align="center">
  <img src="./docs/assets/demo-guardrails-audit.gif" alt="MCP permissions with AI self-approval off by default and HTTP 429 duplicate loop blocker" width="85%" />
</p>

*Granular MCP capability toggles (`allow_decide: OFF` by default so AI cannot rubber-stamp its own approvals) paired with rate limits, queue caps, and duplicate-payload loop blocking.*

## Why CalmGate exists

AI agents and workflow automations handle drafting and research well, right up until they send money, email a customer, or write to a production database.

In practice, human approvals usually end up scattered across Slack DMs, emails, and brittle webhook waits: corporate email scanners pre-click GET links, double-clicks issue the same refund twice, and workflow engines prune execution logs right before an auditor asks who signed off on a payout.

CalmGate gives your entire team one centralized approval inbox with separate queues per project and source. Non-technical approvers get a clean mobile card with no login wall, engineers get a deterministic policy engine outside the LLM, and internal or external auditors get a read-only role over an Ed25519-signed ledger that fails verification if anyone tampers with it.

## Centralized team gate and compliance

- One inbox for all AI sources: connect n8n, OpenClaw, Hermes, Claude routines, ChatGPT Actions (via generated OpenAPI 3.1 schemas), MCP clients, or local scripts, and split multiple routines from the same source into separate project queues with dedicated API keys.
- Fast at scale without extra infrastructure: browse pending, approved, denied, shadow, or failed-callback items with server-side pagination, built-in SQLite FTS5 full-text search, sorting (`newest`, `oldest`, `risk_desc`, `expiring_soon`), risk/category filters, and distinct per-item category icons.
- Agent fail-safe incidents and transparent callback debugging: agents can report pipeline failures via `POST /v1/incidents` or MCP (`calmgate_report_incident`) so humans can choose Retry, Fallback, or Abort, while failed outbound callbacks surface a debug card with exact error details, JSON payload inspection, and one-click retry (`POST /v1/approvals/{id}/retry-callback`).
- Configurable multi-approval quorum: require 1, 2, 3, or more distinct human sign-offs per rule (for example, 2 approvals above a payout threshold or 2 reviewers on outbound copy), with live quorum progress shown on each card.
- Multi-step editorial and content pipelines: group multi-stage runs (`run_id`, `pipeline_steps`, `step_index`) into a GitLab-style pipeline stepper with two views (**Focus** for the active step or **Full Pipeline Highlight** showing all previous steps with the active approval highlighted), configurable preview formats (Desktop/Mobile/Full/HTML for emails and Original/16:9/1:1/4:5 for images), inline PDFs, Excel/CSV tables, downloadable file attachments, optional gate re-triggering (`allow_retrigger: true`), and flexible human inputs (`approve_deny`, `multiple_choice`, `text_input`, or `hybrid`).
- Time-based auto-approve and auto-decline: configure per-rule expiration windows (`expires_in_minutes`, `on_expire: deny | approve`) live in the UI or `policy.yaml` with a background sweeper, relative age indicators (`vor X Min./Tagen/Wochen`), and Ed25519-signed timeout decisions.
- Built-in spam and loop protection: configurable rate limits (`max_per_minute_per_source`, `max_per_hour_per_project`), per-project pending queue caps (`max_pending_per_project`), and an identical-payload duplicate breaker (`dedupe_window_seconds`) return `HTTP 429 Too Many Requests` with `Retry-After` so a runaway agent loop can never flood your inbox.
- Agent access via MCP with anti-auto-approval guardrails: agents can read queues, revise drafts and HTML/Rich-Text assets (`calmgate_update_draft`), or submit requests via `POST /mcp` or `stdio`, while admins toggle each MCP capability (`enabled`, `allow_read`, `allow_request`, `allow_edit_draft`, `allow_retrigger`, `allow_decide`) live in the UI (`allow_decide` is off by default so AI cannot rubber-stamp approvals).
- Built for compliance and external auditors: every approval, partial sign-off, edit, choice, rejection, gate re-trigger, threshold change, and RBAC update is hash-chained and Ed25519-signed with an external private key, viewable as a visual timeline and exportable as CSV or JSON.
- Simple RBAC by default, Keycloak when you grow: start immediately with local roles (`admin`, `approver` with per-project scopes and EUR limits, and read-only `auditor`), or start the bundled Keycloak OIDC profile (`docker compose --profile keycloak up -d`) for enterprise SSO.

## The problem

Teams running n8n, Make, Zapier, or custom AI agents in production keep running into the same six failure modes:

| Failure mode | What happens in practice | How CalmGate handles it |
|---|---|---|
| Email scanners and double-clicks | Outlook or Defender pre-clicks GET links, or a user clicks Approve twice and triggers duplicate payouts | POST-confirm magic links immune to link scanners, paired with an atomic SQLite WAL idempotency lock |
| UI prompt injection | A hijacked agent writes "Tiny €12 refund" in its summary while the actual payload is €1,250 | Deterministic fact boxes rendered directly from the canonical payload; the AI summary sits in a separate untrusted note |
| No safe "Edit & Approve" | A reviewer wants to fix two sentences in an AI email draft, but can only reject and restart the workflow | Policy-controlled `editable_fields` allowlist (edit `subject` and `body`, keep `to` and `amount` locked) with a signed diff |
| Rubber-stamp fatigue | Reviewers blindly click Approve on 20 routine vendor invoices every morning | Batch approvals, one-click "Approve & Remember" rules after repeated approvals, and 30-minute JIT passes |
| Dead-end rejections | Rejecting a draft kills the run without telling the agent what to fix | "Reject with Guidance" returns structured feedback to n8n or the agent so it can submit a revised v2 |
| Pruned logs and TOCTOU | n8n prunes execution history, and a caller could mutate a payload after approval | Ed25519-signed append-only audit ledger (signing key outside SQLite) plus short-lived signed approval tokens |

## How CalmGate compares

Different human-in-the-loop tools optimize for different workflows. The overview below summarizes each project's primary focus and hosting model based on public documentation (as of December 2026 — PRs welcome if anything has changed):

| Project | Primary focus | License & hosting | Notable strengths |
|---|---|---|---|
| **CalmGate** | Source-agnostic approval inbox, multi-step content/action pipelines, and compliance audit ledger | Open source (Apache-2.0), self-hosted in 1 Docker container | Works across ChatGPT, Claude, OpenClaw, Hermes, MCP, Python/TS, n8n, Make, Zapier, Slack & Teams; zero-login POST-safe mobile magic links, allowlist Edit & Approve, multi-approver quorum, auto-timeouts, loop blocker (`HTTP 429`), and Ed25519 hash-chain ledger |
| **n8n Native HITL** | Built-in human approval steps inside n8n workflows | Fair-code (Sustainable Use License), self-hosted or n8n Cloud | Zero extra infrastructure when all approvals live exclusively inside n8n |
| **Preloop** | AI agent security control plane, MCP firewall, and model gateway | Open source (Apache-2.0), self-hosted | Real-time MCP tool-call interception (YAML/CEL), LLM budget & model routing, mobile companion app, and tamper-evident audit trails |
| **gotoHuman** | Event-driven content & workflow review inbox for AI automations | Managed SaaS (with open SDKs, MCP server & n8n node) | No-code review template builder, inline editing & feedback inbox, and async webhook resumption without running your own server |
| **HumanLayer** | Multiplayer coding agent workspace & developer control plane | Open source (Apache-2.0), self-hosted | Tailored to software engineering teams supervising coding agents (Claude Code, Codex, code diffs, Linear/GitHub task queues) |

## 60-second quickstart

### Option 1: One-line Docker run (Pre-built Multi-Arch `amd64` + `arm64`)

```bash
docker run -d --name calmgate -p 3080:3080 \
  -e CALMGATE_MODE=demo \
  ghcr.io/dennisrauscher/calmgate:latest
```

### Option 2: Build from source with Docker Compose

Start CalmGate locally with six pre-loaded interactive demo scenarios across multiple sources:

```bash
git clone https://github.com/DennisRauscher/calmgate.git
cd calmgate
docker compose up -d --build
```

Open the CalmGate inbox at [`http://localhost:3080`](http://localhost:3080).

## Integrations

CalmGate is source-agnostic. Every agent, routine, or workflow platform can get its own project queue and API key. Each integration has a dedicated setup guide with copy-paste examples:

| Platform / Stack | Integration method | Guide |
|---|---|---|
| **ChatGPT (Actions & Custom GPTs)** | Auto-generated OpenAPI 3.1 schema per project queue (`/v1/openapi/chatgpt/{project_id}`) | [docs/integrations/chatgpt.md](./docs/integrations/chatgpt.md) |
| **Claude (Desktop, Code & MCP)** | Dual-Mode MCP proxy (`POST /mcp` Streamable HTTP or `stdio` async ticket pattern) | [docs/integrations/claude.md](./docs/integrations/claude.md) |
| **OpenClaw** | MCP tool server or pre-action REST hook with project API key | [docs/integrations/openclaw.md](./docs/integrations/openclaw.md) |
| **Hermes & Local Agents** | MCP (`stdio` / HTTP) or REST guard with Ed25519 token verification | [docs/integrations/hermes.md](./docs/integrations/hermes.md) |
| **Python & TypeScript** | Zero-dependency SDKs (`@gate.guard(...)` & `@calmgate/sdk`) | [docs/integrations/python-typescript.md](./docs/integrations/python-typescript.md) |
| **n8n** | Community Node (`n8n-nodes-calmgate`) or HTTP Request + Wait-node `resume_url` | [docs/integrations/n8n.md](./docs/integrations/n8n.md) |
| **Make, Zapier & Webhooks** | Plain HTTP `POST /v1/approvals` + HMAC-signed async callback with retries | [docs/integrations/make-zapier.md](./docs/integrations/make-zapier.md) |
| **Slack & Microsoft Teams** | Native Block Kit & Adaptive Cards v1.4 + interactive Slack buttons | [docs/integrations/slack-teams.md](./docs/integrations/slack-teams.md) |

### Built-in demo scenarios on `localhost:3080`

1. Prompt injection and step-up OTP (`stripe.refund`): the untrusted AI note claims a "€12 routine refund", while the deterministic fact box exposes €1,250 and requires a 6-digit OTP (also testable via the zero-login mobile magic link).
2. VIP email (`email.send_external`): edit `subject` and `body` inline via the policy allowlist while `to` stays read-only, or click Reject with Guidance to generate a revised v2 proposal.
3. Accounting batch (`accounting.approve_invoice`, 3 items): select all three low-risk invoices, click Batch Approve, and accept the one-click "Approve & Remember" rule suggestion.
4. CRM bulk delete (`crm.bulk_delete`): blocked automatically by the default-deny policy and recorded in the Ed25519 audit ledger.
5. Shadow mode (`crm.update_deal`): runs in `mode: shadow` so it observes without blocking, then switches to `enforce` in one click under Policies & Limits.
6. Editorial content pipeline (`editorial.*`, 4-step launch campaign): inspect steps 1 (Script) and 2 (Key-Visuals) in the pipeline stepper with their SVG asset previews and recorded decisions, optionally re-trigger an earlier gate, and decide step 3 using multiple-choice cards, free-text instructions, and inline copy edits.
7. Daily AI blog and multi-channel distribution (`proj_daily_blog`): inspect the full 4-step blog run from topic selection to published HTML article + hero image and approve the channel-specific LinkedIn and X/Newsletter posts with their own generated visuals.

## Example: Daily AI blog and multi-channel pipeline

One of the most common real-world CalmGate workflows is a daily content pipeline where AI handles drafting and image generation, while a human stays in control at four clean checkpoints inside the same `run_id`:

<p align="center">
  <img src="./docs/assets/calmgate-pipeline-architecture.svg" alt="CalmGate Multi-Step Pipeline and Safety Net Architecture" width="100%" />
</p>

How it works in the CalmGate inbox:

1. **Gate 1 (Topic & Angle):** The agent proposes 3 daily topics. You pick one option card in a single click and optionally leave a short direction note.
2. **Gate 2 (Blogpost & Hero Image before publish):** The agent generates the full article and a 16:9 hero image. You inspect both in the reading pane (sandboxed read-only HTML preview + image). If you want the HTML revised, ask your MCP agent (`calmgate_update_draft`) or click Reject with Guidance without editing raw HTML by hand.
3. **Publish & Fan-out (Gates 3 & 4):** Once published, the pipeline generates separate channel-tailored visuals and copy for LinkedIn and X/Newsletter under the same `run_id`. Each channel waits for its own approval, while the GitLab-style stepper at the top shows every earlier gate, asset, and decision (with optional one-click re-triggering if you want to jump back).

See the runnable Python SDK example in [`examples/daily_blog_pipeline.py`](./examples/daily_blog_pipeline.py), or inspect the pre-loaded live run directly under **Daily Blog & Kanäle** at `http://localhost:3080`.

## Architecture

```mermaid
flowchart LR
    subgraph Callers["Workflows & Agents"]
        N8N["n8n / Make / Zapier\n(Wait Node + resume_url)"]
        SDK["AI Agents\n(REST / SDK)"]
        MCP["MCP Proxy\n(v1.2 Dual-Mode)"]
    end

    subgraph Core["CalmGate (1 Container · SQLite WAL)"]
        POL["Default-Deny Policy Engine\n(YAML + Live UI Thresholds)"]
        GATE["Approval Gate\n(Idempotent · Step-Up OTP · JIT)"]
        RETRY["Callback Retry Queue\n(SSRF Allowlist + HMAC-SHA256)"]
        LEDGER["Ed25519 Audit Ledger\n(Append-Only · External Key)"]
    end

    subgraph Humans["Zero-Friction Approvers"]
        WEB["Inbox & Mobile Magic-Link\n(Fact-Box · Edit · Batch · Guidance)"]
    end

    N8N --> POL
    SDK --> POL
    MCP --> POL
    POL -->|"allow / deny / shadow"| LEDGER
    POL -->|"require_approval"| GATE
    GATE --> WEB
    WEB -->|"Signed POST (+ OTP)"| GATE
    GATE --> LEDGER
    LEDGER -->|"Signed Approval Token"| RETRY
    RETRY -->|"HMAC-signed resume"| N8N
```

## Declarative policy (`policy.yaml`) and live thresholds

Keep rule structure and field allowlists in Git, while letting ops or finance adjust numeric limits in the UI. Every threshold change is signed and written to the audit ledger.

```yaml
default: deny

thresholds:
  refund_auto_limit: 50
  otp_step_up_limit: 500

rules:
  - id: stripe-refund-approval
    action: "stripe.refund"
    when: "amount_eur > threshold.refund_auto_limit"
    effect: require_approval
    mode: enforce # switchable to 'shadow' live in UI
    risk_level: high
    blast_radius_template: "1 Stripe Refund · €{amount_eur} to {customer_name}"
    display_fields: [customer_name, amount_eur, currency, invoice_id, reason]
    editable_fields: [] # strictly read-only
    require_step_up_when: "amount_eur >= threshold.otp_step_up_limit"
    forbid_self_approval: true
    expires_in_minutes: 1440
    on_expire: deny
```

## REST API

CalmGate works over plain HTTP from n8n, Make, Python, TypeScript, or cURL:

```bash
curl -X POST http://localhost:3080/v1/approvals \
  -H "Content-Type: application/json" \
  -H "X-API-Key: hg_demo_dev_key_change_me" \
  -d '{
    "action": "stripe.refund",
    "source": "n8n:billing-agent",
    "requester": "billing-agent@acme.de",
    "agent_summary": "Customer requested refund for duplicate invoice.",
    "resume_url": "http://n8n:5678/webhook-waiting/123",
    "payload": {
      "customer_name": "Acme Corp",
      "amount_eur": 750,
      "currency": "EUR",
      "invoice_id": "INV-2026-9001"
    }
  }'
```

Main endpoints:

- `POST /v1/approvals` evaluates the policy and creates a pending approval (or pipeline gate with `run_id`, `pipeline_steps`, `input_mode`, `choices`, `assets`, and `allow_retrigger`), or returns an immediate allow, deny, or shadow decision.
- `GET /v1/approvals?status=pending|approved|denied|shadow_allowed|callback_failed|all&sort=newest|oldest|risk_desc|expiring_soon&risk=...&category=...&q=...&page=1&page_size=20` returns server-paginated, sorted, and filtered approvals with SQLite FTS5 full-text search.
- `POST /v1/incidents` lets AI agents report fail-safe pipeline errors with recovery options (Retry, Skip, Abort) and free-text human instructions.
- `POST /v1/approvals/{id}/retry-callback` retries a failed outbound `resume_url` callback and returns transparent delivery/error diagnostics.
- `POST /v1/approvals/{id}/decide` approves (including multi-approval quorum partial sign-offs), edits and approves, records `selected_choice` and `human_text_response`, denies, rejects with guidance, or grants a 30-minute JIT pass.
- `GET /v1/runs/{run_id}` returns all steps, decisions, and assets belonging to a multi-step pipeline run.
- `POST /v1/approvals/{id}/retrigger` re-opens an earlier pipeline gate as `pending` when `allow_retrigger` is enabled.
- `PATCH /v1/approvals/{id}/draft` revises editable fields (within policy allowlist) and/or HTML/Rich-Text/file assets on a pending approval without approving it.
- `POST /v1/attachments` and `GET /v1/attachments/{id}` upload and serve binary attachments (PDF, Excel, CSV, DOCX, images) with SHA-256 hashes and `X-Content-Type-Options: nosniff`.
- `GET /v1/mcp/settings` and `PUT /v1/mcp/settings` read and update granular MCP capability toggles (Ed25519-audited; `allow_decide` and `allow_admin_config` are `false` by default).
- `GET /v1/spam/settings` and `PUT /v1/spam/settings` configure rate limits, pending queue caps, and duplicate-loop protection (`HTTP 429` + `Retry-After`).
- `GET /v1/config/policy-yaml`, `POST /v1/config/policy-yaml/validate`, and `PUT /v1/config/policy-yaml` validate and hot-reload `policy.yaml` at runtime without restarting (requires `admin:config` scope).
- `GET /v1/api-keys`, `POST /v1/api-keys`, and `DELETE /v1/api-keys/{id}` issue, list, and revoke SHA-256-hashed scoped API keys (`admin:config`, `approvals:read`, `approvals:write`, `approvals:decide`) with one-time secret reveal, optional expiration, and last-used tracking.
- `GET /v1/approvals/{id}/cards` returns native Slack Block Kit and Microsoft Teams Adaptive Card payloads; `POST /v1/integrations/slack/interact` handles signed Slack button clicks.
- `POST /v1/approvals/verify-token` verifies a short-lived Ed25519 approval token against the actual payload before execution.
- `GET /v1/audit/verify` checks every hash link and Ed25519 signature in the audit ledger.
- `GET /v1/audit/export?format=csv|json` downloads the audit ledger as CSV or JSON.
- `POST /mcp` serves the Streamable HTTP MCP endpoint using an async ticket pattern (`calmgate_request_approval`, `calmgate_check_ticket`, `calmgate_get_pipeline_run`, `calmgate_retrigger_gate`, `calmgate_verify_token`).

## SDKs, n8n node, chat cards, and MCP

- **Python SDK (`sdk/python`):** zero-dependency client with `@gate.guard(action="stripe.refund")` decorator, `wait_for_decision`, `get_run`, `retrigger`, and `verify_token`.
- **TypeScript SDK (`sdk/typescript`):** zero-dependency `fetch` client (`@calmgate/sdk`) with `gate.guard(...)` wrapper for Node 18+, Deno, and Bun.
- **n8n Community Node (`packages/n8n-nodes-calmgate`):** ready-to-publish `n8n-nodes-calmgate` package supporting Request Approval, Verify Token, Get Pipeline Run, and Retrigger Gate.
- **Slack and Microsoft Teams cards:** set `CALMGATE_SLACK_WEBHOOK_URL` (plus optional `CALMGATE_SLACK_SIGNING_SECRET`) or `CALMGATE_TEAMS_WEBHOOK_URL` to push native approval cards automatically whenever an item enters `pending`.
- **Dual-Mode MCP proxy (`app/mcp_server.py`):** connect via Streamable HTTP at `http://localhost:3080/mcp` or run `python -m app.mcp_server --url http://localhost:3080` over `stdio` for Claude Desktop, Cursor, or Hermes.

## Security and compliance

When `CALMGATE_MODE=production` is set, the server refuses to start without a non-demo `CALMGATE_API_KEY`, a `CALMGATE_WEBHOOK_SECRET`, and an explicit `CALMGATE_ALLOWED_RESUME_HOSTS` allowlist.

Outbound `resume_url` callbacks only hit hosts in that allowlist (preventing SSRF) and include an `X-CalmGate-Signature: sha256=...` HMAC header with automatic retry backoff.

Each approval returns an Ed25519-signed `hg1.<claims>.<sig>` token bound to the canonical `payload_hash` and a one-time `nonce`, so callers can verify the payload was not altered between approval and execution. The Ed25519 private key is stored outside SQLite (`/app/data/ed25519_signing_key.pem`), so edits to the database file fail signature verification. Setting `forbid_self_approval: true` prevents requesters from approving their own actions.

For production cloud hosting recipes (Hetzner DE, AWS, GCP/Azure, Caddy TLS, encrypted backups) as well as **DSGVO / GDPR** and **HIPAA** compliance checklists, see the **[Cloud Hosting, DSGVO & HIPAA Guide](./docs/deployment-and-compliance.md)**.

## Roadmap

- [x] v1.0: default-deny policy engine, async webhook resume for n8n and Make, zero-login mobile magic links, step-up OTP, Edit & Approve, Reject with Guidance, batch approvals, "Approve & Remember", 30-minute JIT passes, shadow mode, Ed25519 audit ledger, and three n8n demo workflows.
- [x] v1.1: zero-dependency [Python SDK (`@gate.guard(...)`)](./sdk/python) and [TypeScript SDK](./sdk/typescript), [n8n Community Node (`n8n-nodes-calmgate`)](./packages/n8n-nodes-calmgate), native Slack Block Kit and Microsoft Teams Adaptive Card adapters (`GET /v1/approvals/{id}/cards`, `POST /v1/integrations/slack/interact`), configurable multi-approval quorum (2/3+ sign-offs), and multi-step editorial pipelines with asset context, optional gate re-triggering, and multiple-choice/text inputs.
- [x] v1.2: dual-mode MCP proxy (`POST /mcp` Streamable HTTP and `python -m app.mcp_server` over `stdio`) using an async ticket pattern (`calmgate_request_approval`, `calmgate_check_ticket`, `calmgate_get_pipeline_run`, `calmgate_retrigger_gate`, `calmgate_verify_token`) so long-running approvals never time out MCP clients.

## Agent skills

A dedicated companion repository maintains ready-to-use agent skills (`SKILL.md`) for deploying, extending, auditing, and managing access in CalmGate:

- **[DennisRauscher/calmgate-skills](https://github.com/DennisRauscher/calmgate-skills)** includes `calmgate` (general router), `calmgate-setup`, `calmgate-customize`, `calmgate-audit`, and `calmgate-access`.

## Open source and license

CalmGate is licensed under the [Apache License 2.0](./LICENSE). You can self-host it, inspect the code, fork it, and use it in client or internal stacks without license fees.

Pull requests and issue reports are welcome; see [CONTRIBUTING.md](./CONTRIBUTING.md) for local setup. For security bugs, follow the disclosure process in [SECURITY.md](./SECURITY.md).
