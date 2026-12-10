/*
 * CalmGate Plain-Language Presenter
 * Translates technical action payloads into crystal-clear human review cards:
 * 1. What is it?  2. Why am I seeing it & is it dangerous?  3. Human-labeled details  4. What to do next?
 */
(function () {
  const FIELD_LABELS = {
    customer_name: 'Kunde / Empfänger',
    amount_eur: 'Betrag',
    currency: 'Währung',
    invoice_id: 'Rechnungs-Nr.',
    invoice_number: 'Rechnungs-Nr.',
    reason: 'Grund',
    to: 'E-Mail-Empfänger',
    crm_account: 'Kundenkonto',
    subject: 'Betreff',
    body: 'Nachrichtentext',
    vendor: 'Lieferant',
    cost_center: 'Kostenstelle',
    due_date: 'Fällig am',
    table: 'Datenbank / Tabelle',
    affected_rows: 'Betroffene Einträge',
    filter: 'Filter-Regel',
    deal_name: 'CRM-Deal',
    old_stage: 'Bisherige Phase',
    new_stage: 'Neue Phase',
    deal_value_eur: 'Deal-Volumen',
    campaign: 'Kampagne / Projekt',
    channel: 'Kanal',
    step_label: 'Pipeline-Schritt',
    deliverable: 'Entwurf / Ergebnis',
    title: 'Fehlermeldung',
    error_code: 'Fehlercode',
    error_message: 'Details',
    failed_step: 'Betroffener Schritt',
    context: 'Diagnose-Kontext'
  };

  function fmtEur(n) {
    return new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' }).format(Number(n || 0));
  }

  function detectSummaryMismatch(item) {
    const amt = item.payload?.amount_eur;
    const summary = item.agent_summary || '';
    if (amt === undefined || !summary) return null;
    const matches = summary.match(/(?:€\s*|\b)(\d+(?:[.,]\d+)?)\s*€/g) || summary.match(/€\s*(\d+(?:[.,]\d+)?)/g);
    if (!matches) return null;
    for (const m of matches) {
      const num = parseFloat(m.replace(/[^\d.,]/g, '').replace(',', '.'));
      if (!isNaN(num) && Math.abs(num - Number(amt)) > 1) {
        return `Die KI-Notiz nennt ${fmtEur(num)}, der echte Auftrag lautet aber auf ${fmtEur(amt)} (möglicher Prompt-Injection-Versuch!).`;
      }
    }
    return null;
  }

  window.hgLabel = function (key) {
    return FIELD_LABELS[key] || key.replace(/_/g, ' ');
  };

  window.hgFormatVal = function (key, val) {
    if (key === 'amount_eur' || key === 'deal_value_eur') return fmtEur(val);
    return String(val ?? '—');
  };

  window.hgDescribe = function (item) {
    const p = item.edited_payload || item.payload || {};
    const mismatch = detectSummaryMismatch(item);

    // 1. Plain-language Category, Short Queue Title & Hero Headline
    let category = 'AKTION';
    let shortTitle = item.action;
    let headline = item.blast_radius || item.action;
    let queueTag = item.risk_level === 'high' ? 'Hohes Risiko' : item.risk_level === 'low' ? 'Routine' : 'Prüfung nötig';

    if (item.action === 'stripe.refund') {
      category = 'ZAHLUNG · RÜCKERSTATTUNG';
      shortTitle = `Erstattung an ${p.customer_name || 'Kunde'}`;
      headline = `${fmtEur(p.amount_eur)} an ${p.customer_name || 'Kunde'} erstatten`;
      queueTag = item.require_step_up === 'otp' ? 'Hohes Risiko · Code nötig' : 'Zahlungs-Freigabe';
    } else if (item.action === 'email.send_external') {
      category = 'EXTERNE KUNDEN-E-MAIL';
      shortTitle = `E-Mail an ${p.to || 'Kunde'}`;
      headline = `E-Mail an ${p.crm_account || p.to || 'Kunde'} senden`;
      queueTag = 'Text prüf- & editierbar';
    } else if (item.action === 'accounting.approve_invoice') {
      category = 'BUCHHALTUNG · EINGANGSRECHNUNG';
      shortTitle = `Rechnung · ${p.vendor || 'Lieferant'}`;
      headline = `Rechnung von ${p.vendor || 'Lieferant'} (${fmtEur(p.amount_eur)}) freigeben`;
      queueTag = 'Routine · Sammel-Freigabe';
    } else if (item.action === 'crm.bulk_delete') {
      category = 'DATENBANK · MASSENLÖSCHUNG';
      shortTitle = `CRM-Löschung (${p.affected_rows || '?'} Einträge)`;
      headline = `${p.affected_rows || ''} Kontakte aus ${p.table || 'CRM'} löschen`;
      queueTag = 'Automatisch blockiert';
    } else if (item.action === 'crm.update_deal') {
      category = 'CRM · DEAL-STATUS';
      shortTitle = `Deal · ${p.deal_name || 'CRM'}`;
      headline = `Deal „${p.deal_name || ''}“ auf „${p.new_stage || ''}“ setzen`;
      queueTag = item.status === 'shadow_allowed' ? 'Nur beobachtet (Shadow)' : 'CRM-Änderung';
    } else if (item.action && item.action.startsWith('incident.')) {
      category = 'FAIL-SAFE · AGENT-FEHLER';
      shortTitle = p.title || 'Pipeline-Fehler gemeldet';
      headline = p.title ? `Fehler: ${p.title}` : 'Agent meldet ein Problem';
      queueTag = p.error_code ? `Fehler · ${p.error_code}` : 'Reaktion nötig';
    } else if (item.action && item.action.startsWith('editorial.')) {
      const totalSteps = (item.pipeline_steps || []).length;
      const stepNum = item.step_index || 1;
      category = totalSteps > 1
        ? `CONTENT-PIPELINE · SCHRITT ${stepNum} VON ${totalSteps}`
        : 'EDITORIAL · CONTENT-GATE';
      shortTitle = item.run_title ? `${item.run_title}` : (p.campaign || 'Content-Pipeline');
      headline = item.step_name
        ? `${item.step_name} — ${p.campaign || item.run_title || 'Freigabe'}`
        : (p.step_label || p.campaign || 'Editorial-Freigabe');
      queueTag = item.input_mode === 'multiple_choice'
        ? 'Auswahl erforderlich'
        : item.input_mode === 'hybrid'
          ? 'Auswahl + Anweisung'
          : item.input_mode === 'text_input'
            ? 'Text-Antwort nötig'
            : 'Pipeline-Gate';
    }

    // 2. Why am I seeing this? & Danger Verdict
    let verdictTitle = 'Prüfung erforderlich';
    let verdictBody = 'Dieser Vorgang überschreitet deine automatischen Regeln und wartet auf dein Okay.';
    let verdictTone = 'amber'; // 'red' | 'amber' | 'green' | 'slate'

    if (item.status === 'auto_denied') {
      verdictTone = 'red';
      verdictTitle = 'Automatisch blockiert – keine Aktion nötig';
      verdictBody = 'Deine Sicherheitsregel (Default-Deny) verbietet diese Aktion komplett. Es wurden keine Daten verändert.';
    } else if (item.status === 'shadow_allowed') {
      verdictTone = 'slate';
      verdictTitle = 'Nur beobachtet (Shadow Mode)';
      verdictBody = 'Dieser Vorgang lief normal weiter. Im Enforce-Modus hätte CalmGate ihn hier zur Prüfung angehalten.';
    } else if (item.status === 'approved' || item.status === 'auto_allowed') {
      verdictTone = 'green';
      verdictTitle = 'Freigegeben & kryptografisch signiert';
      verdictBody = `Entschieden von ${item.approver || 'System'}. Der Vorgang ist im Audit-Ledger unveränderlich gesichert.`;
    } else if (item.status === 'denied' || item.status === 'revise') {
      verdictTone = 'red';
      verdictTitle = item.status === 'revise' ? 'Zur Korrektur an die KI zurückgeschickt' : 'Abgelehnt – nicht ausgeführt';
      verdictBody = item.guidance ? `Dein Feedback: „${item.guidance}“` : 'Der Vorgang wurde gestoppt.';
    } else if (item.risk_level === 'high') {
      verdictTone = 'red';
      verdictTitle = 'Achtung: Hohes Risiko (irreversibel)';
      verdictBody = item.require_step_up === 'otp'
        ? 'Hier fließt echtes Geld über deinem Auto-Limit. Deshalb stoppt CalmGate den Agent und verlangt zusätzlich einen 6-stelligen Code.'
        : 'Diese Aktion kann nicht einfach rückgängig gemacht werden und braucht deine bewusste Freigabe.';
    } else if (item.risk_level === 'medium') {
      verdictTone = 'amber';
      verdictTitle = 'Mittleres Risiko: Geht direkt nach außen';
      verdictBody = (item.editable_fields && item.editable_fields.length)
        ? 'Die KI hat einen Entwurf vorbereitet. Du kannst den Text direkt hier anpassen, bevor er wirklich abgeschickt wird.'
        : 'Dieser Vorgang verändert Kundendaten oder sendet eine externe Nachricht.';
    } else {
      verdictTone = 'green';
      verdictTitle = 'Geringes Risiko: Routine-Vorgang im Budget';
      verdictBody = 'Unkritische Routine-Aktion unterhalb deines Limits. Du kannst sie einzeln oder links per Checkbox gesammelt freigeben.';
    }

    // 3. Clear "What should I do next?" instruction
    let nextStep = 'Prüfe die Fakten oben und klicke dann auf „Jetzt freigeben“ oder „Ablehnen“.';
    if (item.status !== 'pending') {
      nextStep = 'Für diesen Vorgang ist nichts weiter zu tun.';
    } else if (mismatch) {
      nextStep = 'Widerspruch erkannt! Prüfe den echten Betrag genau — im Zweifel auf „Ablehnen“ klicken.';
    } else if (item.require_step_up === 'otp') {
      nextStep = '1. Empfänger & Betrag prüfen  ·  2. 6-stelligen Code eingeben  ·  3. Freigeben oder Ablehnen.';
    } else if (item.input_mode === 'multiple_choice') {
      nextStep = '1. Bisherige Pipeline-Assets prüfen  ·  2. Option auswählen  ·  3. Freigeben, damit der nächste Schritt startet.';
    } else if (item.input_mode === 'hybrid') {
      nextStep = '1. Option wählen und/oder eigene Anweisung bzw. Entwurf anpassen  ·  2. Freigeben für den nächsten Pipeline-Schritt.';
    } else if (item.input_mode === 'text_input') {
      nextStep = '1. Deine Anweisung oder Antwort unten eintragen  ·  2. Freigeben, um den Prozess fortzusetzen.';
    } else if (item.editable_fields && item.editable_fields.length) {
      nextStep = '1. Entwurf lesen (und bei Bedarf direkt editieren)  ·  2. Freigeben oder Korrektur-Feedback senden.';
    } else if (item.risk_level === 'low') {
      nextStep = 'Kurz Betrag & Lieferant prüfen — dann direkt freigeben (oder mehrere links für Batch-Approve anhaken).';
    }

    return { category, shortTitle, headline, queueTag, verdictTitle, verdictBody, verdictTone, mismatch, nextStep };
  };

  // Distinct geometric category icon tiles for instant inbox scanning
  const ITEM_ICONS = {
    incident: {
      bg: 'bg-[#FCEEEB] border-[#EEBCB5]', fg: 'text-[#B43C2F]',
      svg: '<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>'
    },
    refund: {
      bg: 'bg-[#FEF5E7] border-[#F2CE9B]', fg: 'text-[#B45309]',
      svg: '<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="5" width="20" height="14" rx="2"/><line x1="2" y1="10" x2="22" y2="10"/></svg>'
    },
    email: {
      bg: 'bg-[#EFF6FF] border-[#BFDBFE]', fg: 'text-[#1D4ED8]',
      svg: '<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="M22 6l-10 7L2 6"/></svg>'
    },
    invoice: {
      bg: 'bg-[#EBF5F0] border-[#B8DEC9]', fg: 'text-[#2B6B4F]',
      svg: '<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16l3-2 3 2 3-2 3 2 3-2V8z"/><line x1="8" y1="10" x2="16" y2="10"/><line x1="8" y1="14" x2="13" y2="14"/></svg>'
    },
    blog: {
      bg: 'bg-[#ECFDF5] border-[#A7F3D0]', fg: 'text-[#0F766E]',
      svg: '<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>'
    },
    social: {
      bg: 'bg-[#F3EEFF] border-[#DDD6FE]', fg: 'text-[#6D28D9]',
      svg: '<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>'
    },
    crm: {
      bg: 'bg-[#F1F5F9] border-[#CBD5E1]', fg: 'text-[#334155]',
      svg: '<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/></svg>'
    }
  };

  window.hgItemIcon = function (item) {
    let key = item.icon || '';
    const act = item.action || '';
    if (!key || !ITEM_ICONS[key]) {
      if (act.startsWith('incident.')) key = 'incident';
      else if (act.startsWith('stripe.')) key = 'refund';
      else if (act.startsWith('email.')) key = 'email';
      else if (act.startsWith('accounting.')) key = 'invoice';
      else if (act.includes('channel_') || act.includes('copy') || act.includes('visuals')) key = 'social';
      else if (act.startsWith('editorial.')) key = 'blog';
      else key = 'crm';
    }
    const cfg = ITEM_ICONS[key] || ITEM_ICONS.crm;
    return `<span class="w-7 h-7 rounded-lg border ${cfg.bg} ${cfg.fg} flex items-center justify-center shrink-0">${cfg.svg}</span>`;
  };
})();
