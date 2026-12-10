"""Configuration & Fail-Closed production guards for CalmGate."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse


@dataclass(frozen=True)
class Settings:
    mode: str  # "demo" or "production"
    base_url: str
    data_dir: Path
    policy_path: Path
    api_key: str
    webhook_secret: str
    allowed_resume_hosts: tuple[str, ...]
    seed_demo: bool
    oidc_issuer: str | None = None
    oidc_client_id: str | None = None
    oidc_role_claim: str = "realm_access.roles"
    slack_webhook_url: str | None = None
    slack_signing_secret: str | None = None
    teams_webhook_url: str | None = None

    @property
    def is_demo(self) -> bool:
        return self.mode == "demo"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "calmgate.sqlite"

    @property
    def key_path(self) -> Path:
        return self.data_dir / "ed25519_signing_key.pem"

    def validate_startup(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if not self.is_demo:
            if not self.api_key or self.api_key.startswith("hg_demo_"):
                raise RuntimeError(
                    "Fail-Closed: CALMGATE_API_KEY must be set to a non-demo key in production mode."
                )
            if not self.webhook_secret or self.webhook_secret.startswith("hg_demo_"):
                raise RuntimeError(
                    "Fail-Closed: CALMGATE_WEBHOOK_SECRET must be set in production mode."
                )
            if not self.allowed_resume_hosts:
                raise RuntimeError(
                    "Fail-Closed: CALMGATE_ALLOWED_RESUME_HOSTS must be configured in production mode."
                )

    def is_resume_url_allowed(self, url: str) -> tuple[bool, str]:
        try:
            parsed = urlparse(url)
        except Exception:
            return False, "Malformed URL"
        if parsed.scheme not in ("http", "https"):
            return False, f"Scheme '{parsed.scheme}' not allowed"
        host = (parsed.hostname or "").lower()
        if not host:
            return False, "Missing hostname"
        if host in self.allowed_resume_hosts:
            return True, "ok"
        return False, f"Host '{host}' is not in CALMGATE_ALLOWED_RESUME_HOSTS (SSRF guard)"


def load_settings() -> Settings:
    mode = os.getenv("CALMGATE_MODE", "demo").strip().lower()
    hosts_raw = os.getenv("CALMGATE_ALLOWED_RESUME_HOSTS", "n8n,localhost,127.0.0.1")
    hosts = tuple(h.strip().lower() for h in hosts_raw.split(",") if h.strip())
    return Settings(
        mode=mode,
        base_url=os.getenv("CALMGATE_BASE_URL", "http://localhost:3080").rstrip("/"),
        data_dir=Path(os.getenv("CALMGATE_DATA_DIR", "./data")),
        policy_path=Path(os.getenv("CALMGATE_POLICY_PATH", "./policy.yaml")),
        api_key=os.getenv("CALMGATE_API_KEY", "hg_demo_dev_key_change_me"),
        webhook_secret=os.getenv("CALMGATE_WEBHOOK_SECRET", "hg_demo_webhook_secret_change_me"),
        allowed_resume_hosts=hosts,
        seed_demo=os.getenv("CALMGATE_SEED_DEMO", "true").lower() in ("1", "true", "yes"),
        oidc_issuer=os.getenv("CALMGATE_OIDC_ISSUER") or None,
        oidc_client_id=os.getenv("CALMGATE_OIDC_CLIENT_ID") or None,
        oidc_role_claim=os.getenv("CALMGATE_OIDC_ROLE_CLAIM", "realm_access.roles"),
        slack_webhook_url=os.getenv("CALMGATE_SLACK_WEBHOOK_URL") or None,
        slack_signing_secret=os.getenv("CALMGATE_SLACK_SIGNING_SECRET") or None,
        teams_webhook_url=os.getenv("CALMGATE_TEAMS_WEBHOOK_URL") or None,
    )
