import type { ICredentialType, INodeProperties } from "n8n-workflow";

export class CalmGateApi implements ICredentialType {
  name = "calmGateApi";
  displayName = "CalmGate API";
  documentationUrl = "https://github.com/DennisRauscher/calmgate";
  properties: INodeProperties[] = [
    {
      displayName: "Base URL",
      name: "baseUrl",
      type: "string",
      default: "http://calmgate:3080",
      required: true,
      description: "URL of your self-hosted CalmGate instance",
    },
    {
      displayName: "API Key",
      name: "apiKey",
      type: "string",
      typeOptions: { password: true },
      default: "",
      required: true,
      description: "Global or project-scoped CalmGate X-API-Key",
    },
  ];
}
