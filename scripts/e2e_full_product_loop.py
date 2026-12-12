"""
Full real product loop (no mocks):
  Register → 3 nose uploads → Identify → Staff login → Confirm → PII reveal

Run twice for p2-e2e-real exit criteria.

Usage:
  backend\\venv\\Scripts\\python.exe scripts\\e2e_full_product_loop.py
  backend\\venv\\Scripts\\python.exe scripts\\e2e_full_product_loop.py --loops 2 --base http://127.0.0.1:8000
  backend\\venv\\Scripts\\python.exe scripts\\e2e_full_product_loop.py --base https://noseprints.farhanbuilds.in
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def _staff_creds() -> tuple[str, str]:
    email = os.environ.get("STAFF_BOOTSTRAP_EMAIL") or os.environ.get("E2E_STAFF_EMAIL")
    password = os.environ.get("STAFF_BOOTSTRAP_PASSWORD") or os.environ.get("E2E_STAFF_PASSWORD")
    if not email or not password:
        # Load from backend/.env without printing secrets
        env_path = ROOT / "backend" / ".env"
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith("STAFF_BOOTSTRAP_EMAIL=") and not email:
                    email = line.split("=", 1)[1].strip().strip('"')
                if line.startswith("STAFF_BOOTSTRAP_PASSWORD=") and not password:
                    password = line.split("=", 1)[1].strip().strip('"')
    if not email or not password:
        raise SystemExit("Set STAFF_BOOTSTRAP_EMAIL/PASSWORD in backend/.env for staff E2E")
    return email, password


def one_loop(client: httpx.Client, loop_idx: int) -> None:
    from tests.fixtures_gen import ensure_fixtures

    fx = ensure_fixtures()
    nose_bytes = fx["nose_like"].read_bytes()
    junk = fx["keyboard"].read_bytes()

    health = client.get("/health").json()
    if health.get("database") != "connected":
        raise RuntimeError(f"database not connected: {health}")
    if health.get("ml_models", {}).get("embedding_mode") != "real":
        raise RuntimeError(f"embedding_mode not real: {health}")

    # Junk must fail quality-check
    kb = client.post(
        "/api/v1/noseprints/quality-check",
        params={"pre_cropped": "true"},
        files={"file": ("kb.jpg", junk, "image/jpeg")},
    ).json()
    if kb.get("passed") is True:
        raise RuntimeError("keyboard unexpectedly passed quality-check")

    suffix = uuid.uuid4().hex[:8]
    # Digits-only phone (avoid hex letters breaking staff reveal equality checks)
    phone = "+9198" + "".join(str(int(c, 16) % 10) for c in suffix)
    reg = client.post(
        "/api/v1/register",
        json={
            "owner": {
                "name": f"Loop{loop_idx} Owner {suffix}",
                "phone": phone,
                "email": f"loop{loop_idx}_{suffix}@example.com",
                "address": "E2E City",
                "consent": True,
            },
            "dog": {
                "name": f"Loop{loop_idx} Dog {suffix}",
                "breed": "Indie",
                "color": "Brown",
                "sex": "male",
                "status": "registered",
            },
        },
    )
    if reg.status_code >= 400:
        raise RuntimeError(f"register failed: {reg.status_code} {reg.text[:400]}")
    body = reg.json()
    dog_id = body["dog"]["id"]
    owner_phone = body["owner"]["phone"]

    for i in range(3):
        up = client.post(
            f"/api/v1/noseprints/upload/{dog_id}",
            params={"pre_cropped": "true"},
            files={"file": (f"nose{i}.jpg", nose_bytes, "image/jpeg")},
        )
        if up.status_code >= 400:
            raise RuntimeError(f"upload {i} failed: {up.status_code} {up.text[:400]}")

    prints = client.get(f"/api/v1/noseprints/{dog_id}")
    prints.raise_for_status()
    if len(prints.json()) < 3:
        raise RuntimeError(f"expected ≥3 prints, got {prints.json()}")

    ident = client.post(
        "/api/v1/match/identify",
        params={"pre_cropped": "true"},
        files={"file": ("query.jpg", nose_bytes, "image/jpeg")},
    )
    if ident.status_code >= 400:
        raise RuntimeError(f"identify failed: {ident.status_code} {ident.text[:400]}")
    ident_body = ident.json()
    match_log_id = ident_body.get("match_log_id")
    candidates = ident_body.get("candidates") or []
    if not match_log_id:
        raise RuntimeError(f"identify missing match_log_id: {ident_body}")

    email, password = _staff_creds()
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    if login.status_code >= 400:
        raise RuntimeError(f"staff login failed: {login.status_code} {login.text[:200]}")
    token = login.json().get("access_token")
    if not token:
        raise RuntimeError(f"no access_token: {login.json()}")
    headers = {"Authorization": f"Bearer {token}"}

    confirm = client.post(
        "/api/v1/match/confirm",
        headers=headers,
        json={
            "match_log_id": match_log_id,
            "confirmed": True,
            "staff_notes": f"e2e loop {loop_idx}",
        },
    )
    if confirm.status_code >= 400:
        raise RuntimeError(f"confirm failed: {confirm.status_code} {confirm.text[:400]}")
    conf_body = confirm.json()
    if not conf_body.get("confirmed"):
        raise RuntimeError(f"confirm not true: {conf_body}")
    contact = conf_body.get("owner") or {}
    revealed_phone = contact.get("phone") if isinstance(contact, dict) else None
    if not revealed_phone:
        raise RuntimeError(f"PII not revealed after confirm: {conf_body}")

    print(
        f"LOOP {loop_idx} OK dog={dog_id} match_log={match_log_id} "
        f"candidates={len(candidates)} owner_phone={owner_phone} revealed_ok={revealed_phone == owner_phone}"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--loops", type=int, default=2)
    args = parser.parse_args()
    base = args.base.rstrip("/")

    with httpx.Client(base_url=base, timeout=120.0) as client:
        for i in range(1, args.loops + 1):
            one_loop(client, i)
    print(f"OK: {args.loops} consecutive full product loops on {base}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
