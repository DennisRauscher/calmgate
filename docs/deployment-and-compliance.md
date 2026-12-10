# Cloud Hosting, DSGVO (GDPR) & HIPAA Compliance Guide

> **Note:** This guide documents the technical and organizational architecture for operating CalmGate in production. It does not replace formal legal counsel or an accredited compliance audit.

CalmGate runs as a single self-hosted container with SQLite WAL, local encrypted-volume storage, and an external Ed25519 signing key. Because you control the host, network, storage, and identity provider, you can deploy it in EU-sovereign clouds (for **DSGVO / GDPR**) or BAA-covered US cloud accounts (for **HIPAA**) without sending approval payloads to a third-party SaaS.

---

## 1. Production Cloud Hosting Checklist

Before exposing CalmGate outside localhost, enforce these baseline production settings:

### Mandatory Fail-Closed Environment Variables

```bash
CALMGATE_MODE=production
CALMGATE_BASE_URL=https://approvals.yourcompany.com
CALMGATE_API_KEY=<generate-64-char-random-secret>
CALMGATE_WEBHOOK_SECRET=<generate-64-char-random-secret>
CALMGATE_ALLOWED_RESUME_HOSTS=n8n.internal.yourcompany.com,api.yourcompany.com
CALMGATE_SEED_DEMO=false
```

In `CALMGATE_MODE=production`, CalmGate refuses to start if `CALMGATE_API_KEY`, `CALMGATE_WEBHOOK_SECRET`, or `CALMGATE_ALLOWED_RESUME_HOSTS` are missing or still set to demo defaults.

### TLS Reverse Proxy (Caddy example)

Always terminate TLS 1.2+/1.3 in front of CalmGate and never expose port `3080` directly to the public internet:

```caddyfile
approvals.yourcompany.com {
    encode gzip zstd
    header {
        Strict-Transport-Security "max-age=31536000; includeSubDomains; preload"
        X-Content-Type-Options "nosniff"
        X-Frame-Options "DENY"
        Referrer-Policy "no-referrer"
    }
    reverse_proxy 127.0.0.1:3080
}
```

### Cloud Deployment Options

| Cloud / Stack | Best fit for | Storage & Encryption |
|---|---|---|
| **Hetzner Cloud (DE: Falkenstein / Nuremberg)** + Docker + Caddy | EU startups, agencies & **DSGVO** (German jurisdiction, AVV available in console) | LUKS-encrypted Hetzner Volume mounted at `/app/data` |
| **AWS (`eu-central-1` Frankfurt or US BAA account)** | Enterprise, **DSGVO** & **HIPAA** (AWS BAA eligible) | ECS Fargate / EC2 + KMS-encrypted EFS/EBS + ALB (TLS 1.3) |
| **GCP / Azure (EU region or BAA account)** | Enterprise & **HIPAA** | Cloud Run / Container Apps + CMEK-encrypted persistent volume |
| **Self-hosted / On-Prem / Coolify / Kubernetes** | Full data sovereignty & air-gapped networks | Encrypted host volume / PVC + internal VPN (WireGuard / Tailscale) |

### Backups & Signing Key Hygiene

Back up the SQLite database consistently (using SQLite's online backup API) and store the Ed25519 private key separately in your secret manager / KMS:

```bash
# Consistent online SQLite backup (WAL-safe)
docker exec calmgate python -c "import sqlite3; s=sqlite3.connect('/app/data/calmgate.sqlite'); d=sqlite3.connect('/app/data/backup.sqlite'); s.backup(d); d.close(); s.close()"
```

Keep `/app/data/ed25519_signing_key.pem` backed up in a separate secrets vault (for example AWS Secrets Manager, HashiCorp Vault, or 1Password). Anyone with write access to both the SQLite file and the private key could rewrite history; separating backup storage preserves cryptographic non-repudiation.

---

## 2. DSGVO / GDPR-Compliant Hosting (EU)

CalmGate is designed to support **Privacy by Design (Art. 25 DSGVO)** and **Technical & Organizational Measures / TOMs (Art. 32 DSGVO)**:

1. **EU Data Residency & AVV (Art. 28 DSGVO):**
   - Deploy in an EU/EEA region (for example Hetzner Cloud Germany, Open Telekom Cloud, StackIT, or AWS `eu-central-1`) and sign the cloud provider's Data Processing Agreement (AVV/DPA).
   - Because CalmGate is self-hosted, no approval payloads, customer emails, or attachments leave your infrastructure.
2. **Data Minimization (Art. 5(1)(c) DSGVO):**
   - Configure `display_fields` in `policy.yaml` so only the minimum facts needed for a decision are shown.
   - Avoid putting unnecessary personal data in `agent_summary` or outbound Slack/Teams webhook notifications (if Slack/Teams are US-hosted, omit PII from card fields or disable chat webhooks and rely on the EU-hosted CalmGate inbox).
3. **Access Control & Separation of Duties (Art. 32 DSGVO):**
   - Use project-scoped queues so each team or client only sees its own approvals (`allowed_projects`).
   - Enable the bundled **Keycloak / OIDC** profile (`docker compose --profile keycloak up -d`) with mandatory MFA for enterprise SSO.
   - Keep `forbid_self_approval: true` on high-risk rules and require multi-approval quorum (`required_approvals: 2`) for sensitive payouts or bulk actions.
   - Keep MCP `allow_decide: false` (default) so AI agents cannot bypass human oversight (Art. 22 DSGVO on automated individual decision-making).
4. **Accountability & Auditability (Art. 5(2) DSGVO):**
   - Every decision, edit, quorum sign-off, threshold change, RBAC update, and MCP toggle is hash-chained and Ed25519-signed.
   - Give internal DPOs or external auditors the read-only `auditor` role and export verifiable CSV/JSON evidence via `GET /v1/audit/export`.
5. **Retention & Right to Erasure (Art. 17 DSGVO):**
   - Because the Ed25519 audit ledger is append-only, use **pseudonymized references** (such as `customer_id` or `invoice_id`) in payloads whenever strict erasure of personal names may be required later, and define a scheduled retention policy for attachments in `/app/data/attachments`.

---

## 3. HIPAA-Compliant Hosting (US Healthcare / PHI)

If your AI workflows touch **Protected Health Information (PHI)**, CalmGate can be operated inside a HIPAA-compliant boundary when paired with the following safeguards (**45 CFR § 164.312**):

1. **HIPAA-Eligible Infrastructure & Signed BAA:**
   - Deploy exclusively inside a cloud account covered by a signed **Business Associate Agreement (BAA)** (for example AWS with BAA, GCP with BAA, or Azure with BAA) or on-premises hospital infrastructure.
   - Do **not** route PHI through third-party webhook channels (Slack, Teams, email) unless those services are also covered by your BAA and configured for HIPAA.
2. **Encryption at Rest & in Transit (§ 164.312(a)(2)(iv) & (e)(2)(ii)):**
   - Enforce **TLS 1.2+/1.3** on all ingress and egress traffic (`CALMGATE_BASE_URL=https://...`, HTTPS-only `resume_url` hosts).
   - Mount `/app/data` (SQLite database, attachments, and Ed25519 key) on an **AES-256 KMS-encrypted volume** (for example AWS EBS/EFS with customer-managed KMS keys).
3. **Access Control & Unique User Identification (§ 164.312(a)(1) & (d)):**
   - Set `CALMGATE_MODE=production` and `CALMGATE_SEED_DEMO=false`.
   - Authenticate all human reviewers via **Keycloak / OIDC SSO with MFA** (`CALMGATE_OIDC_ISSUER`, `CALMGATE_OIDC_CLIENT_ID`) behind a private VPC or VPN — do **not** send unauthenticated public Magic Links containing PHI.
   - Enforce least-privilege project scopes (`allowed_projects`), `forbid_self_approval: true`, and keep MCP `allow_decide: false`.
4. **Audit Controls & 6-Year Retention (§ 164.312(b) & § 164.530(j)):**
   - Run automated integrity checks (`GET /v1/audit/verify`) via your monitoring stack and alert immediately if `valid` is ever `false`.
   - Archive signed ledger exports (`GET /v1/audit/export?format=json`) to immutable WORM storage (for example AWS S3 Object Lock in Compliance Mode) for the HIPAA-mandated **6-year retention period**.
5. **PHI Minimization in Payloads & Attachments:**
   - Store clinical documents in your EHR or BAA-covered object store whenever possible and pass opaque reference IDs into CalmGate, or ensure `/app/data/attachments` resides on the KMS-encrypted volume with strict lifecycle cleanup.
