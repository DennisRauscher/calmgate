import type {
  IExecuteFunctions,
  INodeExecutionData,
  INodeType,
  INodeTypeDescription,
} from "n8n-workflow";

export class CalmGate implements INodeType {
  description: INodeTypeDescription = {
    displayName: "CalmGate",
    name: "calmGate",
    group: ["transform"],
    version: 1,
    subtitle: '={{$parameter["operation"]}}',
    description: "Send actions to CalmGate for human approval, pipeline gates, or Ed25519 token verification.",
    defaults: { name: "CalmGate" },
    inputs: ["main"],
    outputs: ["main"],
    credentials: [{ name: "calmGateApi", required: true }],
    properties: [
      {
        displayName: "Operation",
        name: "operation",
        type: "options",
        noDataExpression: true,
        options: [
          { name: "Request Approval", value: "requestApproval", description: "Submit an action or pipeline gate to CalmGate" },
          { name: "Verify Token", value: "verifyToken", description: "Verify an Ed25519 anti-TOCTOU approval token" },
          { name: "Get Pipeline Run", value: "getRun", description: "Fetch all steps and assets for a run_id" },
          { name: "Retrigger Gate", value: "retrigger", description: "Re-open a previous gate when allow_retrigger is enabled" },
        ],
        default: "requestApproval",
      },
      {
        displayName: "Action",
        name: "action",
        type: "string",
        default: "email.send_external",
        required: true,
        displayOptions: { show: { operation: ["requestApproval", "verifyToken"] } },
      },
      {
        displayName: "Project ID",
        name: "projectId",
        type: "string",
        default: "proj_billing_n8n",
        displayOptions: { show: { operation: ["requestApproval"] } },
      },
      {
        displayName: "Agent Summary (Untrusted Note)",
        name: "agentSummary",
        type: "string",
        default: "",
        displayOptions: { show: { operation: ["requestApproval"] } },
      },
      {
        displayName: "Payload JSON",
        name: "payloadJson",
        type: "json",
        default: "{}",
        required: true,
        displayOptions: { show: { operation: ["requestApproval", "verifyToken"] } },
      },
      {
        displayName: "Resume URL (n8n Wait Webhook)",
        name: "resumeUrl",
        type: "string",
        default: "={{$execution.resumeUrl}}",
        displayOptions: { show: { operation: ["requestApproval"] } },
      },
      {
        displayName: "Input Mode",
        name: "inputMode",
        type: "options",
        options: [
          { name: "Approve / Deny", value: "approve_deny" },
          { name: "Multiple Choice", value: "multiple_choice" },
          { name: "Text Input", value: "text_input" },
          { name: "Hybrid (Choice + Text + Approve)", value: "hybrid" },
        ],
        default: "approve_deny",
        displayOptions: { show: { operation: ["requestApproval"] } },
      },
      {
        displayName: "Pipeline Run ID",
        name: "runId",
        type: "string",
        default: "",
        displayOptions: { show: { operation: ["requestApproval", "getRun"] } },
      },
      {
        displayName: "Approval ID",
        name: "approvalId",
        type: "string",
        default: "",
        displayOptions: { show: { operation: ["retrigger"] } },
      },
      {
        displayName: "Approval Token",
        name: "approvalToken",
        type: "string",
        default: "",
        displayOptions: { show: { operation: ["verifyToken"] } },
      },
    ],
  };

  async execute(this: IExecuteFunctions): Promise<INodeExecutionData[][]> {
    const items = this.getInputData();
    const creds = await this.getCredentials("calmGateApi");
    const baseUrl = String(creds.baseUrl).replace(/\/+$/, "");
    const apiKey = String(creds.apiKey);
    const results: INodeExecutionData[] = [];

    for (let i = 0; i < items.length; i++) {
      const op = this.getNodeParameter("operation", i) as string;
      let response: unknown;

      if (op === "requestApproval") {
        const payloadRaw = this.getNodeParameter("payloadJson", i);
        const payload = typeof payloadRaw === "string" ? JSON.parse(payloadRaw) : payloadRaw;
        const runId = this.getNodeParameter("runId", i, "") as string;
        const resumeUrl = this.getNodeParameter("resumeUrl", i, "") as string;
        response = await this.helpers.httpRequest({
          method: "POST",
          url: `${baseUrl}/v1/approvals`,
          headers: { "X-API-Key": apiKey, "Content-Type": "application/json" },
          body: {
            action: this.getNodeParameter("action", i),
            project_id: this.getNodeParameter("projectId", i),
            agent_summary: this.getNodeParameter("agentSummary", i),
            source: "n8n:community-node",
            input_mode: this.getNodeParameter("inputMode", i),
            payload,
            ...(resumeUrl ? { resume_url: resumeUrl } : {}),
            ...(runId ? { run_id: runId } : {}),
          },
          json: true,
        });
      } else if (op === "verifyToken") {
        const payloadRaw = this.getNodeParameter("payloadJson", i);
        const payload = typeof payloadRaw === "string" ? JSON.parse(payloadRaw) : payloadRaw;
        response = await this.helpers.httpRequest({
          method: "POST",
          url: `${baseUrl}/v1/approvals/verify-token`,
          headers: { "X-API-Key": apiKey, "Content-Type": "application/json" },
          body: {
            approval_token: this.getNodeParameter("approvalToken", i),
            action: this.getNodeParameter("action", i),
            payload,
          },
          json: true,
        });
      } else if (op === "getRun") {
        const runId = this.getNodeParameter("runId", i) as string;
        response = await this.helpers.httpRequest({
          method: "GET",
          url: `${baseUrl}/v1/runs/${encodeURIComponent(runId)}`,
          headers: { "X-API-Key": apiKey },
          json: true,
        });
      } else if (op === "retrigger") {
        const approvalId = this.getNodeParameter("approvalId", i) as string;
        response = await this.helpers.httpRequest({
          method: "POST",
          url: `${baseUrl}/v1/approvals/${encodeURIComponent(approvalId)}/retrigger`,
          headers: { "X-API-Key": apiKey, "Content-Type": "application/json" },
          body: { actor: "n8n:community-node", reason: "Retriggered from n8n workflow" },
          json: true,
        });
      }

      results.push({ json: response as Record<string, unknown>, pairedItem: { item: i } });
    }

    return [results];
  }
}
