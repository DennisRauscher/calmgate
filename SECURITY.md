# Security Policy

CalmGate is designed as a security boundary for AI agents and automated workflows. We take security reports seriously.

## Security Principles
- **Default-Deny:** Unmatched actions are denied by default.
- **Fail-Closed in Production:** Production mode refuses startup without non-demo API keys, webhook secrets, and an explicit `CALMGATE_ALLOWED_RESUME_HOSTS` SSRF allowlist.
- **External Signing Key:** Ed25519 audit ledger keys are stored outside SQLite.
- **Anti-Prompt-Injection UI:** Critical approval fields are rendered deterministically from canonical JSON with strict HTML escaping; agent summaries are explicitly separated as untrusted.

## Reporting a Vulnerability
Please **do not** open a public GitHub issue for security vulnerabilities.
Instead, use GitHub Security Advisories (Private Vulnerability Reporting) on this repository so we can coordinate a fix before disclosure.
