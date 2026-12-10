"""Cryptography helpers: canonical JSON, SHA-256, Ed25519 audit signing, HMAC & approval tokens."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def hash_payload(payload: dict[str, Any]) -> str:
    return sha256_hex(canonical_json(payload))


def hmac_sha256_hex(secret: str, body: str) -> str:
    return hmac.new(secret.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()


def generate_magic_token() -> str:
    return secrets.token_urlsafe(24)


def generate_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


class Keyring:
    """Ed25519 signing key persisted outside the SQLite database."""

    def __init__(self, key_path: Path):
        self.key_path = key_path
        self._private_key = self._load_or_create()
        self._public_key = self._private_key.public_key()

    def _load_or_create(self) -> Ed25519PrivateKey:
        if self.key_path.exists():
            raw = self.key_path.read_bytes()
            key = serialization.load_pem_private_key(raw, password=None)
            assert isinstance(key, Ed25519PrivateKey)
            return key
        self.key_path.parent.mkdir(parents=True, exist_ok=True)
        key = Ed25519PrivateKey.generate()
        pem = key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        self.key_path.write_bytes(pem)
        return key

    @property
    def public_key_b64(self) -> str:
        raw = self._public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        return base64.urlsafe_b64encode(raw).decode("ascii")

    def sign(self, message: str) -> str:
        sig = self._private_key.sign(message.encode("utf-8"))
        return base64.urlsafe_b64encode(sig).decode("ascii")

    def verify(self, message: str, signature_b64: str) -> bool:
        try:
            sig = base64.urlsafe_b64decode(signature_b64.encode("ascii"))
            self._public_key.verify(sig, message.encode("utf-8"))
            return True
        except Exception:
            return False

    def issue_approval_token(
        self,
        *,
        approval_id: str,
        action: str,
        payload_hash: str,
        decision: str,
        approver: str,
        ttl_seconds: int = 900,
    ) -> str:
        """Short-lived signed anti-TOCTOU token bound to canonical payload_hash."""
        claims = {
            "sub": approval_id,
            "act": action,
            "ph": payload_hash,
            "dec": decision,
            "apr": approver,
            "nonce": secrets.token_hex(8),
            "iat": int(time.time()),
            "exp": int(time.time()) + ttl_seconds,
        }
        body = base64.urlsafe_b64encode(canonical_json(claims).encode("utf-8")).decode("ascii")
        sig = self.sign(body)
        return f"hg1.{body}.{sig}"

    def verify_approval_token(self, token: str, expected_payload: dict[str, Any] | None = None) -> dict[str, Any]:
        parts = token.split(".")
        if len(parts) != 3 or parts[0] != "hg1":
            return {"valid": False, "error": "Malformed token format"}
        _, body, sig = parts
        if not self.verify(body, sig):
            return {"valid": False, "error": "Invalid Ed25519 signature"}
        try:
            claims = json.loads(base64.urlsafe_b64decode(body.encode("ascii")).decode("utf-8"))
        except Exception:
            return {"valid": False, "error": "Corrupted token claims"}
        if int(time.time()) > int(claims.get("exp", 0)):
            return {"valid": False, "error": "Approval token expired"}
        if expected_payload is not None:
            actual_hash = hash_payload(expected_payload)
            if actual_hash != claims.get("ph"):
                return {
                    "valid": False,
                    "error": "TOCTOU mismatch: payload hash does not match approved payload",
                    "expected_hash": claims.get("ph"),
                    "actual_hash": actual_hash,
                }
        return {"valid": True, "claims": claims}
