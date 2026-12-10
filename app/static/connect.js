/*
 * CalmGate Connect Hub — tailored copy-paste setup guides for every AI/automation source.
 */
(function () {
  window.HG_SOURCES = [
    { id: 'n8n', label: 'n8n', badge: 'Workflow', desc: 'Wait-Node + automatisches Webhook-Resume' },
    { id: 'openclaw', label: 'OpenClaw', badge: 'Agent', desc: 'Skill / Pre-Action Hook vor Tool-Ausführung' },
    { id: 'hermes', label: 'Hermes', badge: 'Agent', desc: 'Lokaler Agent-Wrapper mit Policy-Gate' },
    { id: 'claude', label: 'Claude / MCP', badge: 'Routine & MCP', desc: 'Claude Routines, Projects & MCP Tool-Call' },
    { id: 'chatgpt', label: 'ChatGPT', badge: 'GPT Actions', desc: 'Fertiges OpenAPI 3.1 Schema für Custom GPTs & Routinen' },
    { id: 'python_ts', label: 'Lokal / Code', badge: 'Python · TS · cURL', desc: '3 Zeilen Code für jedes lokale Skript' }
  ];

  window.hgSourceLabel = function (sourceType) {
    const found = window.HG_SOURCES.find(s => s.id === sourceType);
    return found ? found.label : sourceType;
  };

  window.hgBuildGuide = function (sourceId, project) {
    const baseUrl = window.location.origin;
    const pid = project?.id || 'proj_billing_n8n';
    const key = project?.api_key || 'hg_demo_dev_key_change_me';
    const pname = project?.name || 'Mein Projekt';

    if (sourceId === 'n8n') {
      return {
        title: `n8n mit „${pname}“ verbinden`,
        steps: [
          'Füge vor der kritischen Aktion (z. B. Stripe, Gmail, ERP) einen HTTP Request Node ein (POST auf /v1/approvals).',
          'Setze den Header X-API-Key auf deinen Projekt-Key — CalmGate ordnet den Vorgang dadurch automatisch dieser Projekt-Queue zu.',
          'Hänge direkt danach einen Wait Node (On Webhook Call) an und übergib {{ $execution.resumeUrl }} als resume_url.'
        ],
        codeLabel: 'HTTP Request Node (JSON Body)',
        code: `{
  "project_id": "${pid}",
  "action": "stripe.refund",
  "source": "n8n:${pname}",
  "agent_summary": "Kurze Beschreibung was die KI vorhat",
  "resume_url": "{{ $execution.resumeUrl.replace('http://localhost:5678', 'http://n8n:5678') }}",
  "payload": {
    "customer_name": "{{ $json.customer }}",
    "amount_eur": {{ $json.amount }},
    "invoice_id": "{{ $json.invoice_id }}"
  }
}`
      };
    }

    if (sourceId === 'openclaw') {
      return {
        title: `OpenClaw mit „${pname}“ verbinden`,
        steps: [
          'Lege in deinem OpenClaw-Workspace einen Pre-Action-Tool-Aufruf (oder Skill-Anweisung) an, der vor jeder Schreibaktion CalmGate fragt.',
          'Über den Projekt-Key landet genau diese OpenClaw-Routine in ihrer eigenen Queue (du kannst beliebig viele OpenClaw-Projekte anlegen).',
          'Warte auf decision === "approved" (oder polle GET /v1/approvals/{approval_id}), bevor OpenClaw das echte Tool ausführt.'
        ],
        codeLabel: 'OpenClaw Skill / Tool-Hook (cURL / Fetch)',
        code: `curl -X POST ${baseUrl}/v1/approvals \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: ${key}" \\
  -d '{
    "project_id": "${pid}",
    "action": "email.send_external",
    "source": "openclaw:${pname}",
    "agent_summary": "OpenClaw möchte eine E-Mail an den Kunden senden.",
    "payload": {
      "to": "kunde@firma.de",
      "subject": "Angebots-Update",
      "body": "Hallo, anbei das aktualisierte Angebot..."
    }
  }'`
      };
    }

    if (sourceId === 'hermes') {
      return {
        title: `Hermes Agent mit „${pname}“ verbinden`,
        steps: [
          'Kapsle kritische Hermes-Tools (z. B. Datei-, Mail-, CRM- oder Shell-Aktionen) in eine kleine Gate-Funktion.',
          'CalmGate prüft deine YAML-Policy (Default-Deny) und pausiert riskante Calls automatisch in der Queue dieses Projekts.',
          'Prüfe vor der Ausführung das signierte approval_token über POST /v1/approvals/verify-token (Anti-TOCTOU).'
        ],
        codeLabel: 'Hermes Tool-Wrapper (Python)',
        code: `import httpx, time

def calmgate_guard(action: str, payload: dict, summary: str = ""):
    headers = {"X-API-Key": "${key}"}
    r = httpx.post("${baseUrl}/v1/approvals", headers=headers, json={
        "project_id": "${pid}", "action": action,
        "source": "hermes:${pname}", "agent_summary": summary, "payload": payload
    }).json()
    if r["status"] in ("auto_allowed", "shadow_allowed"):
        return payload
    if r["status"] == "auto_denied":
        raise PermissionError("Blocked by CalmGate policy")
    while True:
        time.sleep(3)
        st = httpx.get(f"${baseUrl}/v1/approvals/{r['approval_id']}").json()
        if st["status"] == "approved":
            return st.get("edited_payload") or st["payload"]
        if st["status"] in ("denied", "revise"):
            raise PermissionError(f"Human decision: {st['status']} ({st.get('guidance')})")`
      };
    }

    if (sourceId === 'claude') {
      return {
        title: `Claude / Claude Routines & MCP mit „${pname}“ verbinden`,
        steps: [
          'Gib deiner Claude-Routine (oder deinem lokalen MCP-Server) ein Tool request_human_approval, das auf CalmGate zeigt.',
          'Ergänze in den System-Instructions: „Rufe vor jeder irreversiblen Aktion zuerst request_human_approval auf und führe erst nach Freigabe aus.“',
          'Für mehrere Claude-Routinen legst du einfach jeweils ein eigenes Projekt in CalmGate an — jede Routine erhält ihre eigene Queue.'
        ],
        codeLabel: 'Claude Tool / MCP Definition (JSON)',
        code: `{
  "name": "request_human_approval",
  "description": "Sendet eine geplante Aktion an CalmGate (${pname}) zur menschlichen Freigabe.",
  "endpoint": "${baseUrl}/v1/approvals",
  "headers": { "X-API-Key": "${key}" },
  "default_body": {
    "project_id": "${pid}",
    "source": "claude:${pname}"
  }
}`
      };
    }

    if (sourceId === 'chatgpt') {
      return {
        title: `ChatGPT Routine / Custom GPT mit „${pname}“ verbinden`,
        steps: [
          'Öffne dein Custom GPT / deine ChatGPT-Routine → „Create new action“ → „Import from URL“ oder füge das OpenAPI 3.1 Schema ein.',
          `Schema-URL für dieses Projekt: ${baseUrl}/v1/openapi/chatgpt/${pid}`,
          'Setze unter Authentication: API Key → Custom Header Name „X-API-Key“ → deinen Projekt-Key unten.'
        ],
        codeLabel: 'ChatGPT Action Header & System-Instruction',
        code: `Header: X-API-Key: ${key}
OpenAPI Schema URL: ${baseUrl}/v1/openapi/chatgpt/${pid}

System-Instruction für diese ChatGPT-Routine:
"Bevor du eine E-Mail versendest, eine Rechnung freigibst oder Daten änderst,
rufe IMMER requestHumanApproval mit project_id='${pid}' auf und warte auf die Freigabe."`
      };
    }

    return {
      title: `Lokales Skript / Python / TS mit „${pname}“ verbinden`,
      steps: [
        'Kein SDK-Zwang: Ein einziger HTTP-POST reicht, um jedes lokale Skript, jeden Cronjob oder jeden Custom-Agent abzusichern.',
        'Jedes Projekt hat seinen eigenen API-Key, damit alle Vorgänge sauber getrennt in ihrer eigenen Inbox-Queue landen.',
        'Klicke oben auf „Test-Vorgang senden“, um sofort einen Live-Eintrag in dieser Queue zu sehen.'
      ],
      codeLabel: 'cURL Quickstart',
      code: `curl -X POST ${baseUrl}/v1/approvals \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: ${key}" \\
  -d '{
    "project_id": "${pid}",
    "action": "accounting.approve_invoice",
    "source": "local:${pname}",
    "payload": { "vendor": "Hetzner Online GmbH", "amount_eur": 120.00, "invoice_number": "INV-42" }
  }'`
    };
  };
})();
