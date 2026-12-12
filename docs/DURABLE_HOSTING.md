# Durable hosting checklist (real always-on)

## 1. Object storage (R2 / S3)

`backend/app/services/storage.py` already switches to S3 when endpoint + access key are set.

Set in production env (never commit secrets):

- `S3_ENDPOINT_URL` (e.g. `https://<accountid>.r2.cloudflarestorage.com`)
- `S3_ACCESS_KEY` / `S3_SECRET_KEY`
- `S3_BUCKET_NAME`
- `S3_PUBLIC_BASE_URL` (R2 public domain so `<img>` works)

Confirm `/health` reports `"storage": "s3"`. Local tunnel/dev may stay `"storage": "local"`.

## 2. Database index

```powershell
cd backend
.\venv\Scripts\alembic.exe upgrade head
```

Revision `20261211_hnsw` creates `ix_nose_prints_embedding_hnsw`.

## 3. Cloud Run

```powershell
# Slim image: .dockerignore excludes *.prev.onnx, *.candidate.onnx, models/backups
.\scripts\cloud_run_deploy.ps1 -ProjectId YOUR_GCP_PROJECT
```

Required production flags: `DEBUG=false`, `SERVE_FRONTEND=true`, `DATABASE_SSL_VERIFY=true`, strict `CORS_ORIGINS`, `PUBLIC_APP_URL`.

## 4. SMTP

Configure `SMTP_*` so staff invites and password resets are real emails, not log-only links.
