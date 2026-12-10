"""Example: Daily AI Blog & Multi-Channel Distribution Pipeline using CalmGate Python SDK.

Flow:
  1. Gate 1 (Topic & Angle)        -> Human picks 1 of 3 AI-proposed blog topics (multiple_choice)
  2. Gate 2 (Blogpost & Hero)      -> Human reviews generated HTML article + hero image before publish
  3. Publish blog post             -> Runs only after Gate 2 is approved
  4. Gate 3 (LinkedIn) & Gate 4 (X/Newsletter) -> Separate channel-specific visual + copy gates in the same run_id

Run against local CalmGate (http://localhost:3080):
  PYTHONPATH=sdk/python python examples/daily_blog_pipeline.py
"""
from __future__ import annotations

import time
from calmgate_sdk import CalmGate

gate = CalmGate(
    base_url="http://localhost:3080",
    api_key="hg_demo_dev_key_change_me",
    project_id="proj_daily_blog",
    source="python:daily-blog-pipeline",
    requester="blog-agent@acme.de",
)

STEPS = [
    "1. Thema & Angle",
    "2. Blogpost & Titelbild",
    "3. LinkedIn Post & Visual",
    "4. X Thread & Newsletter",
]


def run_daily_blog_pipeline() -> None:
    run_id = f"run_daily_blog_{int(time.time())}"
    run_title = "Daily Blog · KI-Agents sicher freigeben"

    # Gate 1: Human picks the blog topic & angle
    g1 = gate.request_approval(
        action="editorial.blog_idea",
        run_id=run_id,
        run_title=run_title,
        step_index=1,
        step_name=STEPS[0],
        pipeline_steps=STEPS,
        allow_retrigger=True,
        input_mode="hybrid",
        choices=[
            {"id": "approval_gate", "label": "Warum autonome KI-Agents ein Approval Gate brauchen", "description": "Praxisartikel über Prompt Injection, Quoren & Ed25519."},
            {"id": "cost_roi", "label": "Was ein einziger KI-Fehler im Support wirklich kostet", "description": "Rechenbeispiel für Agenturen & SaaS-Teams."},
            {"id": "mcp_security", "label": "MCP sicher im Team nutzen ohne Auto-Approvals", "description": "Wie man MCP-Rechte granular einschränkt."},
        ],
        agent_summary="3 tagesaktuelle Themenideen generiert. Bitte einen Angle auswählen.",
        payload={"campaign": "Daily Blog", "channel": "Unternehmensblog", "step_label": STEPS[0], "deliverable": "3 Themenvorschläge"},
    )
    print(f"[Gate 1] Created {g1['approval_id']} -> {g1['magic_url']}")
    d1 = gate.wait_for_decision(g1["approval_id"])
    if not d1.approved:
        print("Pipeline stopped at Gate 1:", d1.status)
        return

    chosen_topic = d1.selected_choice or "Warum autonome KI-Agents ein Approval Gate brauchen"
    print(f"[Gate 1 Approved] Topic: {chosen_topic}")

    # Gate 2: Review generated HTML blogpost + hero image before publishing
    g2 = gate.request_approval(
        action="editorial.blog_publish",
        run_id=run_id,
        run_title=run_title,
        step_index=2,
        step_name=STEPS[1],
        pipeline_steps=STEPS,
        allow_retrigger=True,
        input_mode="text_input",
        assets=[
            {"type": "image", "label": "Generiertes Titelbild (16:9)", "url": "/static/demo-assets/blog-hero.svg"},
            {
                "type": "html",
                "label": "Blogpost HTML-Entwurf (Read-Only)",
                "content": f"<article style='padding:20px;font-family:Inter,sans-serif'><h1>{chosen_topic}</h1><p>Entwurf basierend auf deiner Themenwahl...</p></article>",
            },
        ],
        agent_summary=f"Blogpost & Titelbild zu '{chosen_topic}' fertig. Vor Veröffentlichung prüfen.",
        payload={"campaign": "Daily Blog", "channel": "Unternehmensblog", "step_label": STEPS[1], "deliverable": chosen_topic},
    )
    print(f"[Gate 2] Created {g2['approval_id']} -> {g2['magic_url']}")
    d2 = gate.wait_for_decision(g2["approval_id"])
    if not d2.approved:
        print("Pipeline stopped at Gate 2:", d2.status)
        return

    print("[Published] Blog post is live! Generating channel-specific assets...")

    # Gate 3 & Gate 4: Fan-out to LinkedIn and X/Newsletter (each with its own visual + copy)
    g3 = gate.request_approval(
        action="editorial.channel_linkedin",
        run_id=run_id,
        run_title=run_title,
        step_index=3,
        step_name=STEPS[2],
        pipeline_steps=STEPS,
        allow_retrigger=True,
        input_mode="hybrid",
        choices=[
            {"id": "cta_github", "label": "CTA: GitHub Repo im ersten Kommentar"},
            {"id": "cta_blog", "label": "CTA: Direktlink zum Blogartikel"},
        ],
        assets=[{"type": "image", "label": "LinkedIn Grafik (3-Punkte-Übersicht)", "url": "/static/demo-assets/blog-linkedin-card.svg"}],
        agent_summary="LinkedIn-Post & eigenes Visual auf Basis des veröffentlichten Blogposts erstellt.",
        payload={
            "campaign": "Daily Blog Distribution",
            "channel": "LinkedIn",
            "step_label": STEPS[2],
            "deliverable": f"Neuer Artikel live: {chosen_topic}\n\nKI schreibt Entwürfe in Sekunden — aber die Freigabe gehört in Menschenhand.",
        },
    )
    g4 = gate.request_approval(
        action="editorial.channel_x_newsletter",
        run_id=run_id,
        run_title=run_title,
        step_index=4,
        step_name=STEPS[3],
        pipeline_steps=STEPS,
        allow_retrigger=True,
        input_mode="approve_deny",
        assets=[{"type": "image", "label": "X & Newsletter Share-Card", "url": "/static/demo-assets/blog-x-card.svg"}],
        agent_summary="X-Thread & Newsletter-Teaser inkl. eigenem Visual erstellt.",
        payload={
            "campaign": "Daily Blog Distribution",
            "channel": "X & Newsletter",
            "step_label": STEPS[3],
            "deliverable": f"1 Blogpost, 3 Kanäle, 0 ungeprüfte KI-Fehler. Neuer Artikel: {chosen_topic}",
        },
    )
    print(f"[Gate 3 - LinkedIn] {g3['approval_id']} | [Gate 4 - X/Newsletter] {g4['approval_id']}")


if __name__ == "__main__":
    run_daily_blog_pipeline()
