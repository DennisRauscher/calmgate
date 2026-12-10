export type InputMode = "approve_deny" | "multiple_choice" | "text_input" | "hybrid";

export interface ChoiceOption {
  id: string;
  label: string;
  description?: string;
}

export interface PipelineAsset {
  type: "image" | "text";
  label?: string;
  url?: string;
  content?: string;
}

export interface ApprovalRequest {
  action: string;
  payload: Record<string, unknown>;
  agent_summary?: string;
  project_id?: string;
  source?: string;
  requester?: string;
  resume_url?: string;
  run_id?: string;
  run_title?: string;
  step_index?: number;
  step_name?: string;
  pipeline_steps?: string[];
  allow_retrigger?: boolean;
  input_mode?: InputMode;
  choices?: ChoiceOption[];
  assets?: PipelineAsset[];
}

export interface ApprovalResponse {
  approval_id: string;
  status: string;
  decision?: string;
  approval_token?: string | null;
  payload_hash: string;
  magic_url: string;
  [key: string]: unknown;
}

export interface ApprovalDecision {
  approval_id: string;
  status: string;
  approved: boolean;
  payload: Record<string, unknown>;
  approval_token?: string | null;
  selected_choice?: string | null;
  human_text_response?: string | null;
  guidance?: string | null;
  magic_url?: string;
}

export class ApprovalDeniedError extends Error {
  public readonly decision: Record<string, unknown>;
  constructor(message: string, decision: Record<string, unknown> = {}) {
    super(message);
    this.name = "ApprovalDeniedError";
    this.decision = decision;
  }
}

export interface CalmGateConfig {
  baseUrl?: string;
  apiKey?: string;
  projectId?: string;
  source?: string;
  requester?: string;
}

export class CalmGateClient {
  private readonly baseUrl: string;
  private readonly apiKey: string;
  private readonly projectId?: string;
  private readonly source: string;
  private readonly requester: string;

  constructor(config: CalmGateConfig = {}) {
    this.baseUrl = (config.baseUrl ?? "http://localhost:3080").replace(/\/+$/, "");
    this.apiKey = config.apiKey ?? "hg_demo_dev_key_change_me";
    this.projectId = config.projectId;
    this.source = config.source ?? "ts-sdk";
    this.requester = config.requester ?? "ts-agent";
  }

  private async req<T>(method: string, path: string, body?: unknown): Promise<T> {
    const res = await fetch(`${this.baseUrl}${path}`, {
      method,
      headers: {
        "Content-Type": "application/json",
        "X-API-Key": this.apiKey,
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    const text = await res.text();
    const data = text ? JSON.parse(text) : {};
    if (!res.ok) {
      throw new Error(`CalmGate HTTP ${res.status}: ${data.detail ?? text}`);
    }
    return data as T;
  }

  async requestApproval(input: ApprovalRequest): Promise<ApprovalResponse> {
    return this.req<ApprovalResponse>("POST", "/v1/approvals", {
      project_id: this.projectId,
      source: this.source,
      requester: this.requester,
      ...input,
    });
  }

  async getApproval(approvalId: string): Promise<Record<string, unknown>> {
    return this.req("GET", `/v1/approvals/${encodeURIComponent(approvalId)}`);
  }

  async getRun(runId: string): Promise<{ run_id: string; steps: Record<string, unknown>[] }> {
    return this.req("GET", `/v1/runs/${encodeURIComponent(runId)}`);
  }

  async retrigger(approvalId: string, actor = "ts-sdk", reason = ""): Promise<Record<string, unknown>> {
    return this.req("POST", `/v1/approvals/${encodeURIComponent(approvalId)}/retrigger`, { actor, reason });
  }

  async verifyToken(
    approvalToken: string,
    action: string,
    payload: Record<string, unknown>,
  ): Promise<{ valid: boolean; claims?: Record<string, unknown>; error?: string }> {
    return this.req("POST", "/v1/approvals/verify-token", {
      approval_token: approvalToken,
      action,
      payload,
    });
  }

  async waitForDecision(
    approvalId: string,
    options: { pollIntervalMs?: number; timeoutMs?: number } = {},
  ): Promise<ApprovalDecision> {
    const pollIntervalMs = options.pollIntervalMs ?? 2000;
    const timeoutMs = options.timeoutMs ?? 300_000;
    const deadline = Date.now() + timeoutMs;

    while (true) {
      const item = await this.getApproval(approvalId);
      const status = String(item.status ?? "pending");
      if (status !== "pending") {
        return {
          approval_id: approvalId,
          status,
          approved: status === "approved" || status === "auto_allowed" || status === "shadow_allowed",
          payload: ((item.edited_payload ?? item.payload) as Record<string, unknown>) ?? {},
          approval_token: (item.approval_token as string | null) ?? null,
          selected_choice: (item.selected_choice as string | null) ?? null,
          human_text_response: (item.human_text_response as string | null) ?? null,
          guidance: (item.guidance as string | null) ?? null,
          magic_url: item.magic_url as string | undefined,
        };
      }
      if (Date.now() >= deadline) {
        throw new Error(`Timed out waiting for CalmGate approval ${approvalId}`);
      }
      await new Promise((r) => setTimeout(r, pollIntervalMs));
    }
  }

  guard<TPayload extends Record<string, unknown>, TResult>(
    options: {
      action: string;
      agentSummary?: string;
      projectId?: string;
      pollIntervalMs?: number;
      timeoutMs?: number;
    },
    fn: (payload: TPayload, decision: ApprovalDecision) => Promise<TResult> | TResult,
  ): (payload: TPayload) => Promise<TResult> {
    return async (payload: TPayload): Promise<TResult> => {
      const res = await this.requestApproval({
        action: options.action,
        payload,
        agent_summary: options.agentSummary ?? `Guarded call: ${options.action}`,
        project_id: options.projectId,
      });
      if (res.status === "auto_denied") {
        throw new ApprovalDeniedError(`Action '${options.action}' auto-denied by policy.`, res);
      }
      if (res.status === "auto_allowed" || res.status === "shadow_allowed") {
        return fn(payload, {
          approval_id: res.approval_id,
          status: res.status,
          approved: true,
          payload,
          approval_token: res.approval_token,
          magic_url: res.magic_url,
        });
      }
      const decision = await this.waitForDecision(res.approval_id, {
        pollIntervalMs: options.pollIntervalMs,
        timeoutMs: options.timeoutMs,
      });
      if (!decision.approved) {
        throw new ApprovalDeniedError(
          `Action '${options.action}' was ${decision.status}: ${decision.guidance ?? ""}`,
          decision as unknown as Record<string, unknown>,
        );
      }
      return fn({ ...payload, ...decision.payload } as TPayload, decision);
    };
  }
}
