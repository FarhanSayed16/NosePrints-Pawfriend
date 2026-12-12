# NosePrints — real runtime health

## Required processes

1. **API** — `backend`: `uvicorn app.main:app --reload --host 0.0.0.0 --port 8000`
2. **Frontend (HTTPS origin)** — `frontend`: `npm run tunnel` (port **5173**, not `npm run dev`)
3. **Cloudflared** Windows service — Running (maps `noseprints.farhanbuilds.in` → `localhost:5173`)

## One-shot check

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\ensure_runtime.ps1
```

## Healthy `/health` must include

- `"status": "healthy"`
- `"database": "connected"`
- nose / dog / embedding models loaded
- `"embedding_mode": "real"`

Public URL: `https://noseprints.farhanbuilds.in/health`

## Database disconnected?

If `/health` shows `"database": "disconnected"` and logs contain `ENOTFOUND` / `tenant/user ... not found`, the **Supabase project is paused or the pooler user is invalid**.

1. Open Supabase dashboard → project `tfzmlkpcxvkjvmiryuxo` (or your current project) → **Restore / Resume**.
2. Confirm `DATABASE_URL` in `backend/.env` matches the active pooler connection string.
3. Restart uvicorn, then re-run `scripts/ensure_runtime.ps1`.

Local fallback (real Postgres + pgvector, not a mock):

```powershell
docker compose up -d
# Point DATABASE_URL / DATABASE_URL_SYNC at localhost:5432 noseprints/noseprints, then:
cd backend
.\venv\Scripts\alembic.exe upgrade head
.\venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

## Cloud durability (Phase 3)

- R2/S3: set `S3_*` in env (see `.env.example`)
- Deploy: `scripts/cloud_run_deploy.ps1` with `DEBUG=false`
- HNSW: `alembic upgrade head` includes `20261211_hnsw`
