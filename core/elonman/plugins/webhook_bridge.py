"""Way 4: the robot hands jobs to Grok Bot over an HTTPS webhook.

POSTs only to BOT_WEBHOOK_URL. The job text leaves this machine.
"""
import hashlib
import hmac
import json
import urllib.error
import urllib.request
from datetime import datetime, timezone

from .. import config

TIMEOUT_S = 10
HEADER = "X-Elonman-Signature"


def start(core):
    if not config.get("BOT_WEBHOOK_URL"):
        raise RuntimeError("BOT_WEBHOOK_URL is empty in core/.env")
    if not _secret():
        raise RuntimeError("BOT_WEBHOOK_SECRET is empty in core/.env")


def _secret() -> str:
    return (config.get("BOT_WEBHOOK_SECRET") or "").strip()


def signature_header(secret: str, t: int, body: bytes) -> str:
    """Stripe-style header: t=<unix seconds>,v1=<hex HMAC-SHA256(secret, b'<t>.' + body)>."""
    mac = hmac.new(secret.encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={t},v1={mac}"


def _heard(core, job: str) -> str:
    state = getattr(core, "state", None) or {}
    heard = state.get("last_heard")
    if isinstance(heard, str) and heard.strip():
        return heard
    return job


def send_job(core, job: str) -> int:
    url = config.get("BOT_WEBHOOK_URL")
    secret = _secret()
    if not url:
        raise RuntimeError("BOT_WEBHOOK_URL is empty in core/.env")
    if not secret:
        raise RuntimeError("BOT_WEBHOOK_SECRET is empty in core/.env")

    ts = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    body = json.dumps(
        {"job": job, "heard": _heard(core, job), "ts": ts},
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    t = int(datetime.now(timezone.utc).timestamp())
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "X-Elonman-Signature": signature_header(secret, t, body),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            status = resp.status
    except urllib.error.HTTPError as e:
        core.bus.emit("webhook_error", status=e.code, error=str(e.reason)[:200])
        raise
    except Exception as e:
        core.bus.emit("webhook_error", error=str(e)[:200])
        raise

    if not (200 <= status < 300):
        core.bus.emit("webhook_error", status=status, error=f"HTTP {status}")
        raise RuntimeError(f"webhook HTTP {status}")

    core.bus.emit("job_sent", via="webhook", status=status, text=str(job)[:300])
    return status
