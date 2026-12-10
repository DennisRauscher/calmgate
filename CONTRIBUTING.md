# Contributing to CalmGate

We'd love your help making Human-in-the-Loop awesome!

## Local Development

```bash
python -m venv .venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows
pip install -r requirements.txt
uvicorn app.main:app --reload --port 3080
```

Or run the full Docker stack with n8n:

```bash
docker compose up -d --build
```

## Good First Contributions
- Additional notification adapters (Slack Block Kit, Microsoft Teams Adaptive Cards, WhatsApp Business, SMTP)
- Official n8n Community Node (`n8n-nodes-calmgate`)
- Python & TypeScript SDK packages
- Dual-Mode MCP Proxy (`stdio` + Streamable HTTP)
- Policy expression extensions & unit tests

## Pull Requests
1. Fork the repo and create a feature branch (`feat/your-feature`).
2. Keep changes focused and preserve **Default-Deny** and **Fail-Closed** guarantees.
3. Open a Pull Request describing the use case and how you tested it.

All contributions are licensed under the [Apache License 2.0](./LICENSE).
