# 🐾 NosePrints × PawFriend

**AI-powered dog nose-print biometric identification for [PawFriend.in](https://pawfriend.in)**

Like human fingerprints, every dog's nose-leather ridge pattern is unique and remains invariant for life. **NosePrints** lets pet owners, rescue volunteers, and shelter staff register dogs and identify lost or stray dogs directly from a mobile browser (Progressive Web App — no app install required), while keeping owner contact details locked behind **mandatory human staff confirmation**.

> **Honest v1 scope & accuracy:** Nose-print leather biometrics only (retina/iris scanning is out of scope for v1). Published lab benchmarks (`CVPR 2022 Pet Biometric Challenge`, 6,000 dogs) achieve **AUC 0.8027 / Rank-1 78.6%** on cropped nose prints. Real-world street/phone performance depends heavily on nose-crop quality and distance, which is why **AI suggests matches and PawFriend staff confirm** before releasing owner contact data.

---

## 📸 System Showcase

### Desktop Web App (React + Vite PWA)

| Home & Biometric Overview | 4-Step DPDP-Compliant Registration |
| :---: | :---: |
| ![Home Hero](docs/assets/home-hero.png) | ![Register Flow](docs/assets/register-flow.png) |

| Identify & Guided Scan | Lost Dogs Alert Board |
| :---: | :---: |
| ![Identify Page](docs/assets/identify-page.png) | ![Lost Dogs Page](docs/assets/lost-dogs.png) |

### Mobile Field Capture (`NoseCropEditor` on Android Chrome)

| Guided Nose-Leather Crop on Real Street Dog |
| :---: |
| <img src="docs/assets/mobile-nose-crop.jpg" alt="Mobile NoseCropEditor" width="320" /> |
| *Two-stage COCO dog detection + aspect-aware head ROI + circular leather guide (`Pinch until ONLY the wet black/pink nose leather fills the circle`).* |

---

## 🧠 End-to-End Biometric Pipeline

```text
Phone Browser (React PWA — Camera / Gallery)
  │
  ├─▶ POST /api/v1/match/detect-preview
  │     ├─ Stage-1: dog_detector_coco.onnx (COCO dog) → aspect-aware head_roi
  │     ├─ Contrast: CLAHE on head ROI
  │     ├─ Stage-2: nose_detector.onnx (YOLOv8n dog-nose + zoom & rotation retries)
  │     └─ Fallback: tight 0.85× leather-assist box if Stage-2 misses
  │
  ├─▶ NoseCropEditor (pinch/drag/Tighten until wet leather fills circle)
  │
  ├─▶ POST /api/v1/noseprints/quality-check (or /match/identify | /upload/{dog_id})
  │     ├─ EXIF-upright decode + optional re-detect on crop
  │     ├─ Quality Gate: Laplacian sharpness, brightness, framing coverage
  │     └─ Anti-Junk / Anti-Human Gates: edge density, FFT grid, colorfulness,
  │        hue spread, dark/pink leather center, human-skin filter
  │
  ├─▶ embedding_model.onnx (ResNet50 + ArcFace → L2-normalized 512-d vector)
  │
  ├─▶ PostgreSQL + pgvector cosine similarity search (1 - <=>)
  │     ├─ Strict Demo (≥ 0.60) / Likely (≥ 0.56) / Possible (≥ 0.51)
  │     └─ Optional +0.03 ranking boost for dogs marked LOST (display score unchanged)
  │
  └─▶ Staff Review Queue (/staff · JWT protected)
        └─ Staff Confirm → reveals owner PII (audit-logged) + optional SMTP email
```

---

## 📊 ML Models & Evaluation Metrics

| Component | Model / Dataset | Honest Metrics | Runtime Artifact |
| :--- | :--- | :--- | :--- |
| **Stage-1 Dog Detector** | YOLOv8n COCO (`class 16 = dog`) | Crop gate for distant/full-body scenes | `backend/models/dog_detector_coco.onnx` |
| **Stage-2 Nose Detector** | YOLOv8n (`dog-nose`) | `merged_v1`: val `mAP50 = 0.5406`<br/>`merged_v2` (polygon→bbox fix + 18% negatives + zoomed-out head ROIs): retraining | `backend/models/nose_detector.onnx` |
| **Biometric Embedder** | ResNet50 + ArcFace (`512-d`, `224×224`) | CVPR 6,000-dog lab eval: **AUC `0.8027`**, **Rank-1 `78.56%`**, **Rank-5 `82.91%`** | `backend/models/embedding_model.onnx` |
| **Open-Set Thresholds** | Experiment C (`5,100` known / `900` unknown IDs) | At **`0.60`** (strict): Known TAR `74.5%`, **Unknown FPIR `2.5%`**<br/>At **`0.56`** (likely): Known TAR `76.8%`, **Unknown FPIR `7.0%`** | [EXPERIMENT_C_OPEN_SET_RESULTS.md](docs/EXPERIMENT_C_OPEN_SET_RESULTS.md) |

### Evaluation Plots (`ml/eval_results/`)

| Embedding ROC Curve (`AUC = 0.8027`) | Cosine Similarity Distribution | Open-Set Known vs Unknown ROC |
| :---: | :---: | :---: |
| ![ROC Curve](docs/assets/roc-curve.png) | ![Similarity Distribution](docs/assets/similarity-distribution.png) | ![Open-Set ROC](docs/assets/openset-roc.png) |

---

## 🛠️ Tech Stack

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| **Frontend PWA** | React 19, Vite 8, React Router 7, Axios | Camera capture, crop editor, installable PWA (`sw.js`, `manifest.json`) |
| **Backend API** | Python 3.12, FastAPI, SQLAlchemy (async), Pydantic | REST endpoints, rate limiting, JWT staff auth, audit logging |
| **ML Inference** | ONNX Runtime (CPU), OpenCV, NumPy | Two-stage detection, quality/junk gates, 512-d embedding extraction |
| **ML Training** | PyTorch, Ultralytics YOLOv8, scikit-learn, Albumentations | Detector & ArcFace embedding training, ROC/AUC & open-set eval |
| **Database** | PostgreSQL 16 + `pgvector` (Supabase or Docker) | Owners, dogs, 512-d embeddings, match queue, staff & audit logs |
| **Storage & Tunnel** | Local filesystem / S3-R2 + Cloudflare Tunnel | Image storage + HTTPS mobile testing (`npm run tunnel`) |

---

## 🔌 Core API & PWA Routes

### Backend API (`/api/v1` + `/health`)
| Area | Endpoints | Notes |
| :--- | :--- | :--- |
| **System** | `GET /health`, `GET /` | Live DB ping + ONNX model load status (`embedding_mode: real`) |
| **Registration** | `POST /api/v1/register` | Transactional owner + dog creation with DPDP consent timestamp |
| **Owners** | `POST/GET /api/v1/owners`, `GET/PATCH/DELETE /api/v1/owners/{id}` | Staff-protected PII access & DPDP deletion |
| **Dogs** | `GET /api/v1/dogs`, `GET /dogs/lost`, `GET /dogs/found`, `POST /dogs/found-intake`, `POST /dogs/look-check`, `POST /dogs/{id}/profile-photo`, `POST /dogs/{id}/report-lost` | Directory search, lost boost, found stray intake, soft look-photo gate |
| **Nose Prints** | `POST /api/v1/noseprints/quality-check`, `POST /api/v1/noseprints/upload/{dog_id}`, `GET /noseprints/{dog_id}`, `DELETE /noseprints/{id}` | Enforces Stage-1/Stage-2 detection + leather heuristics before embedding |
| **Matching** | `POST /api/v1/match/detect-preview`, `POST /api/v1/match/identify`, `GET /api/v1/match/queue`, `POST /api/v1/match/confirm` | Public match search returns dog info only; staff JWT required to confirm & reveal owner contact |
| **Staff Auth** | `POST /api/v1/auth/bootstrap`, `POST /auth/login`, `GET /auth/me`, `POST /auth/invite`, `POST /auth/accept-invite`, `POST /auth/request-password-reset`, `POST /auth/reset-password`, `GET /auth/audit` | Role-based staff management + audit trail |

### Frontend Pages
- `/` (`Home`) · `/register` (`Register`) · `/identify` (`Identify`) · `/directory` (`Directory`) · `/lost` (`LostDogs`) · `/found` (`FoundIntake`) · `/report-lost/:dogId` (`ReportLost`) · `/staff` (`Staff`) · `/staff/accept-invite` · `/staff/reset-password`

---

## 🚀 Quick Start

### Prerequisites
- **Python 3.12** (recommended for CUDA ML training + FastAPI backend)
- **Node.js 18+**
- **PostgreSQL + pgvector** (Supabase URI in `backend/.env` **or** local `docker-compose up -d`)

### 1. Database (if running locally without Supabase)
```powershell
docker-compose up -d
```

### 2. Backend (`:8000`)
```powershell
cd D:\NosePrints-Pawfriend\backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy ..\.env.example .env    # Configure DATABASE_URL, JWT_SECRET_KEY, STAFF_BOOTSTRAP_*
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
- Health check: http://127.0.0.1:8000/health
- Swagger docs (`DEBUG=true`): http://127.0.0.1:8000/docs

### 3. Frontend PWA (`:5173`)
```powershell
cd D:\NosePrints-Pawfriend\frontend
npm install
npm run dev       # Local HTTPS dev (camera on LAN)
# OR for Cloudflare tunnel (serves HTTP + proxies /api, /uploads, /health → :8000):
npm run tunnel
```

### 4. Backend Automated Tests
```powershell
cd D:\NosePrints-Pawfriend\backend
.\venv\Scripts\python.exe -m pytest tests -q
```

---

## 🎯 ML Training, Evaluation & Gated Promotion

### Stage-2 Detector (`merged_v2` on RTX 4050 6GB)
```powershell
# 1. Build clean polygon->bbox dataset with ~18% negatives and zoomed-out head ROIs
cd D:\NosePrints-Pawfriend\ml\training
..\.venv\Scripts\python.exe build_merged_detector_v2.py

# 2. Train YOLOv8n from COCO weights and export candidate ONNX (never overwrites live)
..\.venv\Scripts\python.exe train_detector.py `
  --weights ..\yolov8n.pt `
  --data ..\data\detector\merged_v2\data.yaml `
  --epochs 65 --batch 16 --imgsz 640 --patience 15 `
  --scale 0.65 --mosaic 0.85 --mixup 0.10 --hsv-s 0.45 --hsv-v 0.40 --box 8.5 `
  --name yolov8n-nose-merged-v2 `
  --export-path ..\..\backend\models\nose_detector.candidate.onnx
```

### Gated Promotion & Field Eval (`phone_eval`)
```powershell
cd D:\NosePrints-Pawfriend\backend
$env:PYTHONPATH="D:\NosePrints-Pawfriend\backend"

# Promote candidate -> nose_detector.onnx ONLY if mean phone_eval confidence improves
.\venv\Scripts\python.exe ..\scripts\promote_nose_onnx.py

# Inspect per-image Stage-1/Stage-2 tags in ml/data/phone_eval/FAILURE_MAP.md
.\venv\Scripts\python.exe ..\scripts\eval_phone_detect.py

# Live training dashboard (while training runs)
.\venv\Scripts\python.exe ..\scripts\watch_train_progress.py
```

---

## 📁 Project Structure

```text
NosePrints-Pawfriend/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI entrypoint + /health + lifespan model loading
│   │   ├── config.py                # Pydantic settings & ML/gate/matching thresholds
│   │   ├── db.py, schemas.py        # Async SQLAlchemy + Pydantic contracts
│   │   ├── models/database.py       # owners, dogs, nose_prints (Vector 512), match_logs, staff
│   │   ├── routers/                 # auth, registration, owners, dogs, noseprints, matching
│   │   └── services/                # dog_detector, nose_detector, nose_heuristics, look_gate,
│   │                                # capture_pipeline, embedding, matcher, quality, storage, notify
│   ├── models/                      # dog_detector_coco.onnx, nose_detector.onnx, embedding_model.onnx
│   └── tests/                       # 59 unit/API gate tests (G0-G3, YOLO decode, head_roi, builder)
├── frontend/
│   ├── public/                      # manifest.json, sw.js, PWA icons, hero-dog.jpg
│   └── src/
│       ├── components/              # PhotoIntake, CameraCapture, NoseCropEditor, Navbar, Footer
│       ├── pages/                   # Home, Register, Identify, Directory, LostDogs, FoundIntake, Staff
│       └── services/api.js          # Axios API client
├── ml/
│   ├── training/                    # build_merged_detector_v2.py, train_detector.py,
│   │                                # train_embedding.py, evaluate.py, experiment_a/c, export_onnx.py
│   └── eval_results/                # ROC curves, similarity distributions, detector QA
├── scripts/                         # eval_phone_detect.py, prep_phone_head_crops.py,
│                                    # promote_nose_onnx.py, watch_train_progress.py, cloud_run_deploy.ps1
└── docs/                            # Master plans, field betterment plan, deploy guides & assets/
```

---

## 📚 Key Documentation

| Document | Topic |
| :--- | :--- |
| [docs/FINAL_FIELD_BETTERMENT_PLAN.md](docs/FINAL_FIELD_BETTERMENT_PLAN.md) | Diagnosis & roadmap for phone field detection (`~1/3 → ≥2/3`) |
| [docs/ACCURACY.md](docs/ACCURACY.md) | Honest model benchmarks & limitations |
| [docs/EXPERIMENT_A_MULTIPRINT_RESULTS.md](docs/EXPERIMENT_A_MULTIPRINT_RESULTS.md) | Multi-print gallery aggregation (`max` vs `mean`) |
| [docs/EXPERIMENT_C_OPEN_SET_RESULTS.md](docs/EXPERIMENT_C_OPEN_SET_RESULTS.md) | Open-set unknown-dog FPIR calibration (`0.56` vs `0.60`) |
| [docs/DATASET_INVENTORY.md](docs/DATASET_INVENTORY.md) & [docs/DATA_LICENSES.md](docs/DATA_LICENSES.md) | On-disk datasets & commercial licensing register |
| [docs/DEPLOY.md](docs/DEPLOY.md) & [docs/FINAL_DEPLOY_GUIDE.md](docs/FINAL_DEPLOY_GUIDE.md) | Local Cloudflare tunnel + Google Cloud Run production deploy |
| [docs/VIVA_EXPLANATION_GUIDE.md](docs/VIVA_EXPLANATION_GUIDE.md) | Plain-English architecture & algorithm walkthrough |

---

Built for **[PawFriend.in](https://pawfriend.in)** 🐾
