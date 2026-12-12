"""
Real product smoke (no mocks): health + register + nose quality gate + staff login probe.

Requires a live API with database connected (Supabase resumed or local docker pgvector).

Usage:
  set PYTHONPATH=D:\\NosePrints-Pawfriend\\backend
  backend\\venv\\Scripts\\python.exe scripts\\e2e_product_smoke.py
  backend\\venv\\Scripts\\python.exe scripts\\e2e_product_smoke.py --base https://noseprints.farhanbuilds.in
"""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "backend" / "tests" / "fixtures"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    base = args.base.rstrip("/")

    with httpx.Client(base_url=base, timeout=60.0) as client:
        health = client.get("/health")
        health.raise_for_status()
        body = health.json()
        print("health:", body)
        if body.get("database") != "connected":
            print("FAIL: database not connected — resume Supabase or use local docker pgvector")
            return 2
        if body.get("ml_models", {}).get("embedding_mode") != "real":
            print("FAIL: embedding_mode must be real")
            return 2

        # Quality-check: keyboard must fail; nose_like should pass heuristics path
        from tests.fixtures_gen import ensure_fixtures

        sys.path.insert(0, str(ROOT / "backend"))
        fx = ensure_fixtures()

        kb = client.post(
            "/api/v1/noseprints/quality-check",
            params={"pre_cropped": "true"},
            files={"file": ("keyboard.jpg", fx["keyboard"].read_bytes(), "image/jpeg")},
        )
        kb_json = kb.json()
        print("keyboard quality:", kb.status_code, kb_json.get("passed"), kb_json.get("issues", [])[:1])
        if kb_json.get("passed") is True:
            print("FAIL: keyboard must not pass quality-check")
            return 3

        nose = client.post(
            "/api/v1/noseprints/quality-check",
            params={"pre_cropped": "true"},
            files={"file": ("nose.jpg", fx["nose_like"].read_bytes(), "image/jpeg")},
        )
        nose_json = nose.json()
        print("nose_like quality:", nose.status_code, nose_json.get("passed"), nose_json.get("issues", [])[:1])

        # Register owner+dog (real DB write)
        suffix = uuid.uuid4().hex[:8]
        reg = client.post(
            "/api/v1/register",
            json={
                "owner": {
                    "name": f"E2E Owner {suffix}",
                    "phone": f"+9199{suffix[:8]}",
                    "email": f"e2e_{suffix}@example.com",
                    "address": "E2E",
                    "consent": True,
                },
                "dog": {
                    "name": f"E2E Dog {suffix}",
                    "breed": "Indie",
                    "color": "Brown",
                    "sex": "male",
                    "status": "registered",
                },
            },
        )
        if reg.status_code >= 400:
            print("FAIL register:", reg.status_code, reg.text[:300])
            return 4
        dog_id = reg.json()["dog"]["id"]
        print("registered dog", dog_id)

        # Staff login probe (bootstrap credentials from env on server)
        # Only checks endpoint exists / auth wiring — password not hardcoded here.
        login = client.post("/api/v1/auth/login", json={"email": "no-such@example.com", "password": "x"})
        print("staff login probe status:", login.status_code)
        if login.status_code not in (401, 403, 422):
            print("WARN: unexpected login status", login.status_code)

    print("OK: health + junk reject + register write path")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
