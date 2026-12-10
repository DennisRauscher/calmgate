# Integrating CalmGate with ChatGPT (Actions & Custom GPTs)

CalmGate generates a ready-to-import OpenAPI 3.1 schema for every project queue. If you run three separate ChatGPT routines (for example invoices, customer replies, and social copy), create three separate projects in CalmGate so each routine gets its own queue and API key.

## 1. Create a project queue

In the CalmGate UI, open **Connect Hub**, select **ChatGPT**, and create a project (or call the API):

```bash
curl -X POST http://localhost:3080/v1/projects \
  -H "Content-Type: application/json" \
  -d '{
    "name": "ChatGPT Routine - Invoices",
    "source_type": "chatgpt",
    "description": "Checks incoming invoices before booking"
  }'
```

Copy the returned `id` (`project_id`) and `api_key`.

## 2. Import the OpenAPI 3.1 schema into your Custom GPT

1. Open your Custom GPT configuration and click **Create new action**.
2. Click **Import from URL** and enter:
   ```text
   https://your-calmgate-domain/v1/openapi/chatgpt/<project_id>
   ```
   (For local testing, paste the JSON returned by `http://localhost:3080/v1/openapi/chatgpt/<project_id>`.)
3. Under **Authentication**, choose **API Key**:
   - **Auth Type:** Custom
   - **Custom Header Name:** `X-API-Key`
   - **API Key:** your project `api_key`

## 3. Add a short instruction to the GPT prompt

```text
Before sending an external email, approving an invoice, or triggering any irreversible action,
always call `requestHumanApproval` with the exact structured payload. Wait for human approval
before confirming execution to the user.
```
