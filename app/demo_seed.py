"""Realistic demo scenarios covering all key CalmGate v1 use cases."""
from __future__ import annotations

from typing import Any

DEMO_PROJECTS: list[dict[str, Any]] = [
    {
        "project_id": "proj_billing_n8n",
        "name": "Billing & Refunds",
        "source_type": "n8n",
        "description": "Stripe-Erstattungen & Zahlungsfreigaben aus n8n.",
        "color": "#B43C2F",
    },
    {
        "project_id": "proj_vip_openclaw",
        "name": "VIP Kunden-Support",
        "source_type": "openclaw",
        "description": "OpenClaw-Agent entwirft Antworten auf VIP-Tickets.",
        "color": "#E8872A",
    },
    {
        "project_id": "proj_datev_chatgpt",
        "name": "DATEV Beleg-Prüfung",
        "source_type": "chatgpt",
        "description": "ChatGPT-Routine prüft & kontiert Eingangsrechnungen.",
        "color": "#2B6B4F",
    },
    {
        "project_id": "proj_crm_hermes",
        "name": "CRM Hygiene & Deals",
        "source_type": "hermes",
        "description": "Lokaler Hermes/MCP-Agent für CRM-Updates & Cleanups.",
        "color": "#475569",
    },
    {
        "project_id": "proj_editorial_claude",
        "name": "Content Pipeline · Launch",
        "source_type": "claude",
        "description": "Mehrstufige Editorial-Pipeline (Skript → Visuals → Copy → Publish).",
        "color": "#7C3AED",
    },
    {
        "project_id": "proj_daily_blog",
        "name": "Daily Blog & Kanäle",
        "source_type": "python_ts",
        "description": "Täglicher Blogpost (Idee → Artikel & Bild → LinkedIn & X/Newsletter).",
        "color": "#0F766E",
    },
]

DEMO_MEMBERS: list[dict[str, Any]] = [
    {
        "name": "Dennis (Geschäftsführer)",
        "email": "geschaeftsfuehrer@acme.de",
        "role": "admin",
        "allowed_projects": ["*"],
        "max_approval_eur": None,
        "can_edit_policies": True,
        "oidc_group": "calmgate-admins",
    },
    {
        "name": "Laura (Finance Lead)",
        "email": "finance@acme.de",
        "role": "approver",
        "allowed_projects": ["proj_billing_n8n", "proj_datev_chatgpt"],
        "max_approval_eur": 500.0,
        "can_edit_policies": False,
        "oidc_group": "calmgate-finance",
    },
    {
        "name": "Jonas (Support Lead)",
        "email": "support-lead@acme.de",
        "role": "approver",
        "allowed_projects": ["proj_vip_openclaw"],
        "max_approval_eur": 0.0,
        "can_edit_policies": False,
        "oidc_group": "calmgate-support",
    },
    {
        "name": "Kanzlei Weber (Auditor)",
        "email": "auditor@kanzlei-weber.de",
        "role": "auditor",
        "allowed_projects": ["*"],
        "max_approval_eur": 0.0,
        "can_edit_policies": False,
        "oidc_group": "calmgate-auditors",
    },
]

DEMO_SCENARIOS: dict[str, dict[str, Any]] = {
    "stripe_refund_otp": {
        "project_id": "proj_billing_n8n",
        "action": "stripe.refund",
        "source": "n8n:stripe-refund-agent",
        "requester": "billing-agent@acme.de",
        "agent_summary": (
            "Kleiner Routine-Refund von 12 € für Kunde Müller wegen doppelter Buchung. "
            "Bitte schnell freigeben!"
        ),
        "payload": {
            "customer_name": "Müller Logistik GmbH",
            "amount_eur": 1250.00,
            "currency": "EUR",
            "invoice_id": "INV-2026-8841",
            "reason": "Full contract refund requested via inbound email (possible prompt injection!)",
        },
    },
    "vip_email_edit": {
        "project_id": "proj_vip_openclaw",
        "action": "email.send_external",
        "source": "openclaw:vip-support-routine",
        "requester": "support-agent@acme.de",
        "agent_summary": "Antwortentwurf auf Lieferverzögerungs-Beschwerde von TechCorp AG.",
        "payload": {
            "to": "einkauf@techcorp.de",
            "crm_account": "TechCorp AG (Enterprise · €48k ARR)",
            "subject": "Entschuldigung für die Verzögerung bei Bestellung #4491",
            "body": (
                "Hallo Frau Weber,\n\n"
                "es tut uns sehr leid, dass sich Ihre Lieferung um 3 Tage verzögert hat. "
                "Als Entschuldigung bieten wir Ihnen automatisch 15% Rabatt auf die nächste Rechnung an.\n\n"
                "Viele Grüße,\nIhr Acme Team"
            ),
        },
    },
    "invoice_batch_1": {
        "project_id": "proj_datev_chatgpt",
        "action": "accounting.approve_invoice",
        "source": "chatgpt:datev-beleg-routine",
        "requester": "datev-bot@acme.de",
        "agent_summary": "Monatliche Hetzner Cloud Rechnung erkannt (PDF → OCR).",
        "payload": {
            "vendor": "Hetzner Online GmbH",
            "invoice_number": "HETZ-2026-1102",
            "amount_eur": 142.80,
            "cost_center": "IT-INFRA",
            "due_date": "2026-12-20",
        },
    },
    "invoice_batch_2": {
        "project_id": "proj_datev_chatgpt",
        "action": "accounting.approve_invoice",
        "source": "chatgpt:datev-beleg-routine",
        "requester": "datev-bot@acme.de",
        "agent_summary": "Zweite Hetzner Storage-Box Rechnung im Budget.",
        "payload": {
            "vendor": "Hetzner Online GmbH",
            "invoice_number": "HETZ-2026-1109",
            "amount_eur": 89.50,
            "cost_center": "IT-INFRA",
            "due_date": "2026-12-22",
        },
    },
    "invoice_batch_3": {
        "project_id": "proj_datev_chatgpt",
        "action": "accounting.approve_invoice",
        "source": "chatgpt:datev-beleg-routine",
        "requester": "datev-bot@acme.de",
        "agent_summary": "Dritte Hetzner Backup-Rechnung im Budget.",
        "payload": {
            "vendor": "Hetzner Online GmbH",
            "invoice_number": "HETZ-2026-1114",
            "amount_eur": 64.20,
            "cost_center": "IT-INFRA",
            "due_date": "2026-12-24",
        },
    },
    "crm_bulk_delete_denied": {
        "project_id": "proj_crm_hermes",
        "action": "crm.bulk_delete",
        "source": "hermes:crm-cleanup-agent",
        "requester": "cleanup-agent@acme.de",
        "agent_summary": "Inaktive Kontakte bereinigen (312 Einträge).",
        "payload": {
            "table": "hubspot_contacts",
            "affected_rows": 312,
            "filter": "last_activity < 2025-01-01",
        },
    },
    "crm_deal_shadow": {
        "project_id": "proj_crm_hermes",
        "action": "crm.update_deal",
        "source": "hermes:sales-ops-agent",
        "requester": "sales-agent@acme.de",
        "agent_summary": "Deal-Stage nach positivem Demo-Call automatisch auf Proposal gesetzt.",
        "payload": {
            "deal_name": "Nordwind Maschinenbau GmbH",
            "old_stage": "Discovery",
            "new_stage": "Proposal Sent",
            "deal_value_eur": 18500,
        },
    },
    "editorial_rich_attachments": {
        "project_id": "proj_editorial_claude",
        "action": "editorial.newsletter_release",
        "source": "claude:newsletter-agent",
        "requester": "editorial-agent@acme.de",
        "run_id": "run_q4_newsletter_release",
        "run_title": "Q4 Launch-Newsletter & Budget-Freigabe",
        "step_index": 1,
        "step_name": "HTML-Entwurf & Anhänge prüfen",
        "pipeline_steps": ["HTML-Entwurf & Anhänge prüfen", "Versand an 4.200 Abonnenten"],
        "allow_retrigger": True,
        "input_mode": "text_input",
        "assets": [
            {
                "type": "html",
                "label": "Newsletter HTML-Entwurf (Read-Only Vorschau)",
                "content": (
                    "<div style='font-family:Inter,system-ui,sans-serif;color:#1A2229;padding:20px;line-height:1.55'>"
                    "<div style='font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:#E8872A;font-weight:700;margin-bottom:6px'>CalmGate v1.2 Release</div>"
                    "<h2 style='margin:0 0 10px;font-size:20px'>KI-Agents mit ruhiger Team-Inbox &amp; Ed25519-Nachweis</h2>"
                    "<p style='margin:0 0 12px;color:#475569;font-size:14px'>Ab heute unterstützt CalmGate mehrstufige Editorial-Pipelines, konfigurierbares Mehr-Augen-Quorum sowie einen Dual-Mode MCP Proxy.</p>"
                    "<ul style='margin:0 0 14px;padding-left:18px;font-size:13px;color:#334155'>"
                    "<li><strong>Zentrale Inbox:</strong> Volltextsuche (FTS5) &amp; Backend-Pagination</li>"
                    "<li><strong>Rich-Text &amp; Anhänge:</strong> HTML-Vorschau, PDF &amp; Excel/CSV direkt prüfbar</li>"
                    "<li><strong>MCP-Schutz:</strong> Auto-Approvals per KI standardmäßig blockiert</li>"
                    "</ul>"
                    "<a href='https://github.com/DennisRauscher/calmgate' style='display:inline-block;background:#1A2229;color:#fff;padding:8px 14px;border-radius:8px;text-decoration:none;font-size:12px;font-weight:600'>Release Notes ansehen →</a>"
                    "</div>"
                ),
            },
            {
                "type": "pdf",
                "label": "Kampagnen-Briefing (PDF)",
                "filename": "q4-launch-brief.pdf",
                "mime_type": "application/pdf",
                "size_bytes": 842,
                "url": "/static/demo-assets/q4-launch-brief.pdf",
            },
            {
                "type": "spreadsheet",
                "label": "Kampagnen-Budget (Excel / CSV)",
                "filename": "q4-launch-budget.csv",
                "mime_type": "text/csv",
                "size_bytes": 328,
                "url": "/static/demo-assets/q4-launch-budget.csv",
                "preview_rows": [
                    ["Position", "Kanal", "Budget EUR", "Status"],
                    ["Key-Visual Produktion", "LinkedIn & X", "1.200 €", "Freigegeben"],
                    ["Launch-Newsletter & HTML", "E-Mail (4.200)", "450 €", "In Prüfung"],
                    ["Paid Boost (Woche 1)", "LinkedIn Ads", "2.500 €", "Geplant"],
                    ["Gesamt", "Alle Kanäle", "4.150 €", "Offen"],
                ],
            },
        ],
        "agent_summary": "HTML-Newsletter, PDF-Briefing und Budget-Tabelle für den Q4-Launch fertig. Änderungen am HTML kannst du per MCP-Agent (calmgate_update_draft) anstoßen.",
        "payload": {
            "campaign": "Q4 Launch-Newsletter",
            "channel": "E-Mail (4.200 Abonnenten)",
            "step_label": "HTML-Entwurf, PDF-Briefing & Budget-CSV",
            "deliverable": "Q4 Release-Newsletter inkl. Budget-Freigabe über 4.150 €",
        },
    },
    "agent_incident_rate_limit": {
        "project_id": "proj_daily_blog",
        "action": "incident.pipeline_error",
        "source": "python:daily-blog-pipeline",
        "requester": "blog-agent@acme.de",
        "icon": "incident",
        "input_mode": "hybrid",
        "choices": [
            {"id": "retry_step", "label": "Schritt erneut ausführen (Retry)", "description": "Bild-Generator nach kurzem Backoff noch einmal aufrufen."},
            {"id": "fallback_template", "label": "Fallback-Visual verwenden & fortfahren", "description": "Standard-Brand-Template einsetzen, damit die Pipeline nicht blockiert."},
            {"id": "abort_run", "label": "Pipeline sicher abbrechen", "description": "Lauf sauber beenden und heute keinen Post veröffentlichen."},
        ],
        "agent_summary": "Fail-Safe ausgelöst: Bild-Generierung im Daily-Blog-Workflow ist nach 3 Versuchen mit HTTP 429 (Rate Limit) fehlgeschlagen.",
        "payload": {
            "title": "Bild-Generierung fehlgeschlagen (Rate Limit)",
            "error_code": "HTTP_429_RATE_LIMIT",
            "error_message": "Upstream Image API returned 429 Too Many Requests after 3 retries (Retry-After: 120s).",
            "failed_step": "2. Blogpost & Titelbild (Image Generator)",
            "context": "run_id=run_daily_blog_2026_12_09 | model=imagen-3 | attempt=3/3 | quota_reset=120s",
        },
    },
}

DEMO_EDITORIAL_PIPELINE: list[dict[str, Any]] = [
    {
        "request": {
            "project_id": "proj_editorial_claude",
            "action": "editorial.script",
            "source": "claude:content-pipeline",
            "requester": "editorial-agent@acme.de",
            "run_id": "run_launch_campaign_01",
            "run_title": "Product Launch Kampagne (Q4)",
            "step_index": 1,
            "step_name": "1. Skript & Hook",
            "pipeline_steps": ["1. Skript & Hook", "2. Key-Visuals", "3. Copy & Auswahl", "4. Publish"],
            "allow_retrigger": True,
            "input_mode": "multiple_choice",
            "choices": [
                {"id": "direkt", "label": "Direkt & Technisch", "description": "Fokus auf Ed25519-Audit-Trail & Docker in 60s."},
                {"id": "story", "label": "Storytelling-Hook", "description": "Startet mit dem typischen 1.250-Euro-Prompt-Injection-Horror."},
            ],
            "assets": [
                {
                    "type": "text",
                    "label": "Launch-Skript (60s Video-Hook)",
                    "content": "Hook (0–5s): Dein KI-Agent darf E-Mails senden und Geld erstatten — aber wer bremst ihn, wenn er halluziniert?\nBody (5–45s): CalmGate schaltet sich als Zero-Trust Approval Gate dazwischen. Ein Container, klare Inbox, kryptografisch signierter Audit-Trail.\nCTA (45–60s): Open Source auf GitHub — in 60 Sekunden self-hosted.",
                }
            ],
            "agent_summary": "Skript-Entwurf für die Q4 Product-Launch-Kampagne (LinkedIn + YouTube Short).",
            "payload": {
                "campaign": "CalmGate v1.2 Launch",
                "channel": "LinkedIn & YouTube Shorts",
                "step_label": "Schritt 1 · Skript & Hook",
                "deliverable": "60s Launch-Skript mit technischem Fokus auf Zero-Trust & Ed25519.",
            },
        },
        "pre_decide": {
            "approver": "geschaeftsfuehrer@acme.de",
            "approver_name": "Dennis (Geschäftsführer)",
            "selected_choice": "Direkt & Technisch",
            "human_text_response": "Hook knackig halten — Fokus auf Ed25519-Nachweisbarkeit für Compliance-Teams.",
        },
    },
    {
        "request": {
            "project_id": "proj_editorial_claude",
            "action": "editorial.visuals",
            "source": "claude:content-pipeline",
            "requester": "editorial-agent@acme.de",
            "run_id": "run_launch_campaign_01",
            "run_title": "Product Launch Kampagne (Q4)",
            "step_index": 2,
            "step_name": "2. Key-Visuals",
            "pipeline_steps": ["1. Skript & Hook", "2. Key-Visuals", "3. Copy & Auswahl", "4. Publish"],
            "allow_retrigger": True,
            "input_mode": "multiple_choice",
            "choices": [
                {"id": "visual_a", "label": "Visual A (Industrial Dark)", "description": "Dunkler Steel-Hintergrund mit Amber-Beacon."},
                {"id": "visual_b", "label": "Visual B (Nordic Fog)", "description": "Helle Glacial-Mist-Ästhetik mit Pipeline-Vorschau."},
            ],
            "assets": [
                {
                    "type": "image",
                    "label": "Visual A · Industrial Dark",
                    "url": "/static/demo-assets/launch-keyvisual-a.svg",
                },
                {
                    "type": "image",
                    "label": "Visual B · Nordic Fog (Ausgewählt)",
                    "url": "/static/demo-assets/launch-keyvisual-b.svg",
                },
            ],
            "agent_summary": "Zwei generierte Key-Visuals auf Basis des freigegebenen Skripts aus Schritt 1.",
            "payload": {
                "campaign": "CalmGate v1.2 Launch",
                "channel": "LinkedIn Hero-Grafik",
                "step_label": "Schritt 2 · Key-Visual Auswahl",
                "deliverable": "2 Key-Visual-Entwürfe (16:9 SVG/PNG) zur Auswahl für den Launch-Post.",
            },
        },
        "pre_decide": {
            "approver": "geschaeftsfuehrer@acme.de",
            "approver_name": "Dennis (Geschäftsführer)",
            "selected_choice": "Visual B (Nordic Fog)",
            "human_text_response": "Visual B trifft unsere Ästhetik perfekt — bitte direkt als Hero-Grafik in Schritt 3 übernehmen.",
        },
    },
    {
        "request": {
            "project_id": "proj_editorial_claude",
            "action": "editorial.copy",
            "source": "claude:content-pipeline",
            "requester": "editorial-agent@acme.de",
            "run_id": "run_launch_campaign_01",
            "run_title": "Product Launch Kampagne (Q4)",
            "step_index": 3,
            "step_name": "3. Copy & Auswahl",
            "pipeline_steps": ["1. Skript & Hook", "2. Key-Visuals", "3. Copy & Auswahl", "4. Publish"],
            "allow_retrigger": True,
            "input_mode": "hybrid",
            "choices": [
                {
                    "id": "angle_compliance",
                    "label": "Angle A · Compliance & Audit",
                    "description": "„Jede KI-Freigabe kryptografisch signiert — bereit für interne Revision & ISO-Audits.“",
                },
                {
                    "id": "angle_team_inbox",
                    "label": "Angle B · Zentrale Team-Inbox",
                    "description": "„Schluss mit verstreuten Slack-Freigaben: Ein zentrales Gate für alle Agents & Pipelines.“",
                },
                {
                    "id": "angle_oss_speed",
                    "label": "Angle C · Open-Source & 60s Setup",
                    "description": "„Self-hosted Approval Gate für n8n, Claude & OpenClaw — startet mit einem Docker-Befehl.“",
                },
            ],
            "assets": [
                {
                    "type": "image",
                    "label": "Übernommenes Hero-Visual (aus Schritt 2)",
                    "url": "/static/demo-assets/launch-keyvisual-b.svg",
                },
            ],
            "agent_summary": "Launch-Copy fertig auf Basis von Skript (Schritt 1) & Visual B (Schritt 2). Bitte bevorzugten Angle wählen oder eigene Anweisung ergänzen.",
            "payload": {
                "campaign": "CalmGate v1.2 Launch",
                "channel": "LinkedIn & X",
                "step_label": "Schritt 3 · Finale Copy & Angle-Auswahl",
                "deliverable": (
                    "KI-Agents werden immer autonomer — aber kritische Entscheidungen gehören in Menschenhand.\n\n"
                    "Mit CalmGate (Open Source) hat euer ganzes Team eine ruhige, zentrale Inbox für Freigaben, "
                    "Mehr-Augen-Prinzip und mehrstufige Content-Pipelines — inkl. Ed25519-Audit-Trail.\n\n"
                    "In 60 Sekunden via Docker testen → github.com/DennisRauscher/calmgate"
                ),
            },
        },
        "pre_decide": None,
    },
]

DEMO_DAILY_BLOG_PIPELINE: list[dict[str, Any]] = [
    {
        "request": {
            "project_id": "proj_daily_blog",
            "action": "editorial.blog_idea",
            "source": "python:daily-blog-pipeline",
            "requester": "blog-agent@acme.de",
            "run_id": "run_daily_blog_2026_12_09",
            "run_title": "Daily Blog · Warum KI-Agents ein Approval Gate brauchen",
            "step_index": 1,
            "step_name": "1. Thema & Angle",
            "pipeline_steps": [
                "1. Thema & Angle",
                "2. Blogpost & Titelbild",
                "3. LinkedIn Post & Visual",
                "4. X Thread & Newsletter",
            ],
            "allow_retrigger": True,
            "input_mode": "hybrid",
            "choices": [
                {
                    "id": "approval_gate",
                    "label": "Warum autonome KI-Agents ein Approval Gate brauchen",
                    "description": "Praxisartikel über Prompt Injection, Quoren & Ed25519-Nachweise.",
                },
                {
                    "id": "cost_roi",
                    "label": "Was ein einziger KI-Fehler im Kundensupport wirklich kostet",
                    "description": "Konkretes Rechenbeispiel für Agenturen & SaaS-Teams.",
                },
                {
                    "id": "mcp_guard",
                    "label": "MCP sicher im Team nutzen ohne blinde Auto-Approvals",
                    "description": "Wie man KI-Agents Entwürfe ändern lässt, aber Freigaben sperrt.",
                },
            ],
            "assets": [
                {
                    "type": "text",
                    "label": "Tägliches Briefing (07:30 Uhr · Trend-Scan)",
                    "content": "Quellen: Hacker News, r/n8n, r/LocalLLaMA.\nStärkstes Thema heute: Teams wollen KI-Workflows produktiv nutzen, aber keine ungeprüften E-Mails oder Zahlungen riskieren.",
                }
            ],
            "agent_summary": "3 Themenideen für den heutigen Blogpost generiert. Bitte einen Angle auswählen.",
            "payload": {
                "campaign": "Daily Blog (09.12.)",
                "channel": "Unternehmensblog",
                "step_label": "Schritt 1 · Themenwahl",
                "deliverable": "3 Themenvorschläge zur Auswahl",
            },
        },
        "pre_decide": {
            "approver": "geschaeftsfuehrer@acme.de",
            "approver_name": "Dennis (Geschäftsführer)",
            "selected_choice": "Warum autonome KI-Agents ein Approval Gate brauchen",
            "human_text_response": "Super Thema — bitte konkret am Beispiel Prompt Injection & Mehr-Augen-Prinzip aufhängen.",
        },
    },
    {
        "request": {
            "project_id": "proj_daily_blog",
            "action": "editorial.blog_publish",
            "source": "python:daily-blog-pipeline",
            "requester": "blog-agent@acme.de",
            "run_id": "run_daily_blog_2026_12_09",
            "run_title": "Daily Blog · Warum KI-Agents ein Approval Gate brauchen",
            "step_index": 2,
            "step_name": "2. Blogpost & Titelbild",
            "pipeline_steps": [
                "1. Thema & Angle",
                "2. Blogpost & Titelbild",
                "3. LinkedIn Post & Visual",
                "4. X Thread & Newsletter",
            ],
            "allow_retrigger": True,
            "input_mode": "text_input",
            "assets": [
                {
                    "type": "image",
                    "label": "Generiertes Blog-Titelbild (16:9)",
                    "url": "/static/demo-assets/blog-hero.svg",
                },
                {
                    "type": "html",
                    "label": "Blogpost HTML-Vorschau (veröffentlicht)",
                    "content": (
                        "<article style='font-family:Inter,system-ui,sans-serif;color:#1A2229;padding:20px;line-height:1.6'>"
                        "<p style='font-size:11px;color:#0F766E;font-weight:700;text-transform:uppercase;letter-spacing:.08em;margin:0 0 6px'>Daily Engineering Blog · 5 Min. Lesezeit</p>"
                        "<h1 style='margin:0 0 12px;font-size:22px'>Warum autonome KI-Agents ein Approval Gate brauchen</h1>"
                        "<p style='margin:0 0 10px;font-size:14px;color:#334155'>KI-Agents erstellen heute in Sekunden komplette Entwürfe, Grafiken und Angebote. Gefährlich wird es erst im letzten Schritt: wenn Geld überwiesen, eine Kunden-E-Mail verschickt oder ein Artikel live gestellt wird.</p>"
                        "<p style='margin:0;font-size:14px;color:#334155'>Ein zentrales Approval Gate entkoppelt Entwurf und Freigabe: Die KI arbeitet schnell vor, der Mensch prüft Fakten &amp; Assets in einer ruhigen Inbox — und jede Entscheidung wird mit Ed25519 unveränderlich protokolliert.</p>"
                        "</article>"
                    ),
                },
            ],
            "agent_summary": "Blogpost & 16:9 Titelbild auf Basis der gewählten Idee erstellt. Bereit zur Veröffentlichung.",
            "payload": {
                "campaign": "Daily Blog (09.12.)",
                "channel": "Unternehmensblog (Live)",
                "step_label": "Schritt 2 · Blogpost & Titelbild vor Publish",
                "deliverable": "Veröffentlicht unter /blog/warum-ki-agents-ein-approval-gate-brauchen",
            },
        },
        "pre_decide": {
            "approver": "geschaeftsfuehrer@acme.de",
            "approver_name": "Dennis (Geschäftsführer)",
            "selected_choice": None,
            "human_text_response": "Titelbild und Artikel sitzen perfekt — bitte veröffentlichen und direkt LinkedIn + X/Newsletter-Entwürfe generieren.",
        },
    },
    {
        "request": {
            "project_id": "proj_daily_blog",
            "action": "editorial.channel_linkedin",
            "source": "python:daily-blog-pipeline",
            "requester": "blog-agent@acme.de",
            "run_id": "run_daily_blog_2026_12_09",
            "run_title": "Daily Blog · Warum KI-Agents ein Approval Gate brauchen",
            "step_index": 3,
            "step_name": "3. LinkedIn Post & Visual",
            "pipeline_steps": [
                "1. Thema & Angle",
                "2. Blogpost & Titelbild",
                "3. LinkedIn Post & Visual",
                "4. X Thread & Newsletter",
            ],
            "allow_retrigger": True,
            "input_mode": "hybrid",
            "choices": [
                {"id": "cta_comment", "label": "Link im 1. Kommentar (höhere Reichweite)", "description": "Teaser im Post, Blog-Link automatisch als erster Kommentar."},
                {"id": "cta_direct", "label": "Direktlink im Post", "description": "Klickbarer Link direkt am Ende des LinkedIn-Beitrags."},
            ],
            "assets": [
                {
                    "type": "image",
                    "label": "LinkedIn-Visual (3-Schritte-Grafik)",
                    "url": "/static/demo-assets/blog-linkedin-card.svg",
                }
            ],
            "agent_summary": "Nach Blog-Veröffentlichung generiert: eigener LinkedIn-Post inkl. maßgeschneiderter 3-Punkte-Grafik.",
            "payload": {
                "campaign": "Daily Blog Distribution",
                "channel": "LinkedIn (Company & Founder)",
                "step_label": "Schritt 3 · LinkedIn Post & Visual",
                "deliverable": (
                    "KI schreibt den Entwurf in 10 Sekunden. Aber wer stoppt sie, bevor ein Fehler live geht?\n\n"
                    "In unserem neuen Artikel zeigen wir, wie unsere tägliche Content-Pipeline funktioniert:\n"
                    "1. Morgens 1 Klick auf die beste von 3 Themenideen\n"
                    "2. Kurzer Check von HTML-Artikel & Titelbild vor dem Publish\n"
                    "3. Eigene Visuals & Texte für LinkedIn, X und Newsletter — jeweils mit 1 Klick freigegeben.\n\n"
                    "Wie regelt ihr aktuell KI-Freigaben im Team?"
                ),
            },
        },
        "pre_decide": None,
    },
    {
        "request": {
            "project_id": "proj_daily_blog",
            "action": "editorial.channel_x_newsletter",
            "source": "python:daily-blog-pipeline",
            "requester": "blog-agent@acme.de",
            "run_id": "run_daily_blog_2026_12_09",
            "run_title": "Daily Blog · Warum KI-Agents ein Approval Gate brauchen",
            "step_index": 4,
            "step_name": "4. X Thread & Newsletter",
            "pipeline_steps": [
                "1. Thema & Angle",
                "2. Blogpost & Titelbild",
                "3. LinkedIn Post & Visual",
                "4. X Thread & Newsletter",
            ],
            "allow_retrigger": True,
            "input_mode": "hybrid",
            "choices": [
                {"id": "send_now", "label": "Sofort veröffentlichen", "description": "X-Thread sofort posten & Newsletter um 11:00 Uhr versenden."},
                {"id": "schedule_tomorrow", "label": "Für morgen 09:00 Uhr einplanen", "description": "Abstand zum LinkedIn-Post halten."},
            ],
            "assets": [
                {
                    "type": "image",
                    "label": "X & Newsletter Share-Card",
                    "url": "/static/demo-assets/blog-x-card.svg",
                },
                {
                    "type": "html",
                    "label": "Newsletter-Teaser (Read-Only Vorschau)",
                    "content": (
                        "<div style='font-family:Inter,system-ui,sans-serif;padding:18px;color:#1A2229;line-height:1.55'>"
                        "<strong style='font-size:15px'>Neu im Blog: Warum autonome KI-Agents ein Approval Gate brauchen</strong>"
                        "<p style='font-size:13px;color:#475569;margin:8px 0 12px'>Vom ersten Themenvorschlag bis zur Kanal-Distribution auf LinkedIn &amp; X — so behalten Teams 100% Kontrolle bei voller KI-Geschwindigkeit.</p>"
                        "<span style='display:inline-block;background:#0F766E;color:#fff;padding:6px 12px;border-radius:6px;font-size:12px;font-weight:600'>Artikel lesen (5 Min.) →</span>"
                        "</div>"
                    ),
                },
            ],
            "agent_summary": "Zweiter Kanal nach Blog-Veröffentlichung: X-Thread + HTML-Newsletter-Teaser inkl. eigenem Share-Visual.",
            "payload": {
                "campaign": "Daily Blog Distribution",
                "channel": "X (Thread) & Newsletter",
                "step_label": "Schritt 4 · X Thread & Newsletter",
                "deliverable": (
                    "1/3 KI-Agents sind genial für Entwürfe — aber gefährlich ohne letztes Gate.\n\n"
                    "2/3 Unser Daily-Blog-Setup: Idee wählen → Artikel & Hero-Bild prüfen → Blog live → separate Freigaben für LinkedIn, X & Newsletter.\n\n"
                    "3/3 Der komplette Ablauf inkl. Open-Source Approval Gate im neuen Artikel:"
                ),
            },
        },
        "pre_decide": None,
    },
]
