# CalmGate Agent & Maintenance Rules

Any AI agent or contributor modifying this repository MUST follow these rules before considering a task complete.

## 1. Mandatory documentation sync (README + Skills)

Whenever you add, change, or remove a feature, REST endpoint, policy option, UI workflow, SDK, MCP tool, adapter, or Docker service:

1. **Always update `README.md` and `docs/integrations/*.md` in this repo:**
   - Keep `README.md` source-agnostic (do not frame CalmGate as an n8n-only tool) and keep the feature overview, integrations table, demo scenarios, REST API list, SDK/MCP usage, and Roadmap accurate.
   - Keep every integration guide under `docs/integrations/` (`chatgpt.md`, `claude.md`, `openclaw.md`, `hermes.md`, `python-typescript.md`, `n8n.md`, `make-zapier.md`, `slack-teams.md`) and `docs/deployment-and-compliance.md` (Cloud, DSGVO/GDPR, HIPAA) up to date whenever endpoints, auth headers, security controls, SDK APIs, MCP tools, or adapters change, and add a new `.md` guide + README link for any new integration.
   - Follow clean, human-sounding prose rules: concrete facts over hype, sentence-case headings, straight quotes, and no em/en dashes or decorative emojis in headings.
2. **Always update the companion Agent Skills repo (`../calmgate-skills`, `DennisRauscher/calmgate-skills`):**
   - `skills/calmgate/SKILL.md` — general overview and routing.
   - `skills/calmgate-setup/SKILL.md` — Docker deployment, project queues, SDKs, n8n node, MCP proxy, Slack/Teams adapters, and agent integrations.
   - `skills/calmgate-customize/SKILL.md` — `policy.yaml` rules, thresholds, multi-approval quorum, editorial pipelines, HITL inputs, and `presenter.js`.
   - `skills/calmgate-audit/SKILL.md` — Ed25519 ledger verification, audit event types, anti-TOCTOU tokens, and compliance exports.
   - `skills/calmgate-access/SKILL.md` — local RBAC, EUR limits, multi-approval quorum separation, and Keycloak/OIDC.
   - Bump `metadata.version` in updated skills and commit/push both repositories when shipping changes.

## 2. Security & UX invariants

- Never render `agent_summary` as trusted HTML or let it override canonical `payload` fields.
- Never allow `GET` requests to approve, deny, or mutate state (email scanners pre-click GET links).
- Keep the Ed25519 signing key outside SQLite (`/app/data/ed25519_signing_key.pem`).
- Preserve fail-closed startup checks when `CALMGATE_MODE=production`.
- Keep the UI calm and inbox-focused (Nordic Mist `#EDF1F5`, Steel `#1A2229`, Amber `#E8872A`, Pine `#2B6B4F`, Oxide `#B43C2F`, floating toasts, no layout-shifting banners).
- Always rebuild and smoke-test the Docker container (`docker compose up -d --build calmgate`) before committing.
