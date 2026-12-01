"""Supabase license key verification, machine device binding, and local cache."""

from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
import platform
from typing import Any, Optional
import uuid

from supabase import create_client

from app.config import STORAGE_DIR, settings
from app.models import LicenseStatusResponse


logger = logging.getLogger(__name__)
LICENSE_CACHE_PATH = STORAGE_DIR / "license_cache.json"


def get_local_device_id() -> str:
    """Return a deterministic machine identifier for license device binding."""
    raw = f"{platform.node()}|{platform.machine()}|{uuid.getnode()}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16].upper()
    return f"VXK-{digest}"


def _parse_iso_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _is_expired(expires_at: Optional[str]) -> bool:
    dt = _parse_iso_dt(expires_at)
    if dt is None:
        return False
    return datetime.now(timezone.utc) >= dt


def _get_supabase_client():
    url = (settings.supabase_url or "").strip()
    key = (
        settings.supabase_secret_key
        or settings.supabase_anon_key
        or settings.supabase_publishable_key
        or ""
    ).strip()
    if not url or not key:
        raise RuntimeError(
            "Supabase is not configured. Set SUPABASE_URL and SUPABASE_ANON_KEY (or SUPABASE_SECRET_KEY) in backend/.env."
        )
    return create_client(url, key)


def _save_cache(data: dict[str, Any]) -> None:
    LICENSE_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    LICENSE_CACHE_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _load_cache() -> Optional[dict[str, Any]]:
    if not LICENSE_CACHE_PATH.exists():
        return None
    try:
        return json.loads(LICENSE_CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


def get_license_status() -> LicenseStatusResponse:
    """Return cached local license status or dev-bypass state."""
    device_id = get_local_device_id()

    if settings.dev_bypass_license:
        return LicenseStatusResponse(
            licensed=True,
            bypass=True,
            plan="dev-bypass",
            status="active",
            device_id=device_id,
            notice="Development mode active (DEV_BYPASS_LICENSE=true).",
        )

    cached = _load_cache()
    if not cached:
        return LicenseStatusResponse(
            licensed=False,
            bypass=False,
            status="unlicensed",
            device_id=device_id,
            notice="No active license found on this device.",
        )

    if cached.get("device_id") != device_id:
        return LicenseStatusResponse(
            licensed=False,
            bypass=False,
            status="device_mismatch",
            device_id=device_id,
            notice="Cached license belongs to a different device.",
        )

    if cached.get("status") != "active" or _is_expired(cached.get("expires_at")):
        return LicenseStatusResponse(
            licensed=False,
            bypass=False,
            license_key=cached.get("license_key"),
            plan=cached.get("plan"),
            status="expired",
            device_id=device_id,
            expires_at=cached.get("expires_at"),
            notice="License expired or inactive. Please renew or enter a valid key.",
        )

    return LicenseStatusResponse(
        licensed=True,
        bypass=False,
        license_key=cached.get("license_key"),
        plan=cached.get("plan") or "pro",
        status="active",
        device_id=device_id,
        expires_at=cached.get("expires_at"),
        notice="License active.",
    )


def verify_license_key(
    license_key: str,
    device_id: Optional[str] = None,
) -> LicenseStatusResponse:
    """Verify license key against Supabase `licenses` table and bind to device_id."""
    normalized_key = (license_key or "").strip().upper()
    active_device = (device_id or get_local_device_id()).strip()

    if not normalized_key:
        raise ValueError("Please enter a VoxaKH Studio license key.")

    client = _get_supabase_client()
    resp = (
        client.table("licenses")
        .select("*")
        .eq("license_key", normalized_key)
        .limit(1)
        .execute()
    )
    rows = getattr(resp, "data", None) or []
    if not rows:
        raise ValueError("Invalid license key. Please check your key and try again.")

    row = rows[0]
    row_status = str(row.get("status") or "").strip().lower()
    if row_status != "active":
        raise ValueError(f"License key is not active (status: {row_status or 'unknown'}).")

    expires_at = row.get("expires_at")
    if _is_expired(expires_at):
        raise ValueError("This license key has expired.")

    bound_device = (row.get("device_id") or "").strip()
    if bound_device and bound_device != active_device:
        raise ValueError(
            "This license key is already activated on another device."
        )

    if not bound_device:
        (
            client.table("licenses")
            .update({"device_id": active_device})
            .eq("license_key", normalized_key)
            .execute()
        )

    plan = str(row.get("plan") or "lifetime")
    cache_payload = {
        "license_key": normalized_key,
        "device_id": active_device,
        "plan": plan,
        "status": "active",
        "expires_at": expires_at,
        "verified_at": datetime.now(timezone.utc).isoformat(),
    }
    _save_cache(cache_payload)

    return LicenseStatusResponse(
        licensed=True,
        bypass=False,
        license_key=normalized_key,
        plan=plan,
        status="active",
        device_id=active_device,
        expires_at=expires_at,
        notice=f"License activated ({plan} plan)!",
    )
