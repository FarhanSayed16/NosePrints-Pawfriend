# NosePrints × PawFriend — Complete Change Report, Cursor AI Verification Handoff & System Betterment Plan

**Report Date:** 11 December 2026  
**Repository:** `d:\NosePrints-Pawfriend`  
**Audience:** Farhan Sayed & Cursor AI (for independent code verification, gap audit, and phased betterment)  
**Verified Baseline at Report Time:**  
- Backend test suite: `backend\venv\Scripts\pytest.exe backend/tests -q` → **68 passed in 4.85s**  
- Frontend bundle: `npm run build` (`vite v8.2.1`) → **114 modules transformed, built in 462ms** (`dist/assets/index-DQeEN1Ru.js` 391.54 kB, `dist/assets/index-CLgL_Vb4.css` 53.27 kB)  
- Git working tree: **12 modified source/test files** + untracked `docs/` additions (`PROJECT_REPORT.md`, `PROJECT_DEEP_DIVE_STUDY_GUIDE.md`, `docs/diagrams/`) + `Farhan_sayed_44_Noseprints.zip` (uncommitted since commit `e4f0f09` on `2026-11-30`).

---

## Part 1 — Chronological Record of Everything Built & Changed (Why & What)

### Phase 1 — Core PWA, FastAPI Backend, pgvector Matching & Biometric Pipeline (`18 Aug – 05 Sep 2026`)
**Commits:** `caf24a1` → `ae26c73` (`2842f90`)  
**Why:** Build the end-to-end phone browser PWA and server biometric recognition stack so stray/pet dogs can be registered and matched without native app installs or paid vision APIs.  
**Key Changes:**
- **React 19 + Vite 8 PWA (`frontend/src/`):** Implemented custom CSS design tokens (`index.css`), SVG icon system (`Icon.jsx`), `Navbar`, `Footer`, `InstallPrompt`, `UpdatePrompt`, `ProcessingOverlay`, `CameraCapture` (WebRTC `getUserMedia` + live luma/Laplacian hints, **no auto-shutter**), `PhotoIntake`, `NoseCropEditor`, `AppearancePhoto`, and pages (`Home`, `Register`, `Identify`, `Directory`, `LostDogs`, `FoundIntake`, `ReportLost`, `Staff`).
- **S3/R2 & Local Tunnel Infrastructure (`226f1e3`, `70ff119`):** Added S3-compatible object storage via `boto3` (`storage.py`) with `S3_PUBLIC_BASE_URL` and local `./uploads/` fallback, `/health` storage/model reporting, Vite `tunnel` mode (`vite.config.js`, `noStoreHtml`, `basicSsl` disabled under Cloudflare TLS), and SW cleanup in dev/tunnel (`main.jsx`).
- **G0–G3 Anti-Junk Gates (`00ea941`, `44a684c`, `474e478`, `2842f90`):** Added synthetic junk fixtures (`fixtures_gen.py`), G0 full-frame reject, G1 nose crop heuristics (`nose_heuristics.py`), G1.1 crop re-detection + soft fallback (`capture_pipeline.py`), G3 look-photo soft warning (`look_gate.py`, WhatsApp green/UI screen heuristic + `"Use anyway"`), and strict candidate honesty (`apply_candidate_honesty` in `matcher.py`).

### Phase 2 — Offline ML Audits, Threshold Calibration & `merged_v1` Detector (`09–10 Nov 2026`)
**Commits:** `ffa67ed` → `8d2f560`  
**Why:** Validate whether retraining on existing public CVPR data helped, calibrate open-set rejection thresholds mathematically, and replace legacy detector weights safely.  
**Key Changes:**
- **ResNet50 + ArcFace Parity & Freeze (`f368cc1`):** Verified PyTorch `best_model.baseline.pt` vs. ONNX `embedding_model.onnx` cosine parity (**0.999999**). Continue-training on CVPR 2022 slightly regressed (**AUC 0.800 / Rank-1 78.3%** vs. baseline **AUC 0.8027 mean / 0.8020 max, Rank-1 78.56%**), so baseline `embedding_model.onnx` was retained (candidate saved only as `embedding_model.candidate.onnx`).
- **Experiment A (Multi-Print Aggregation) & Experiment C (Open-Set Thresholds) (`8d2f560`):** Kept production max-similarity aggregation (`MATCH_THRESHOLD = 0.56`, `MATCH_THRESHOLD_LOW = 0.51`) and strict public-demo threshold **`MATCH_THRESHOLD_STRICT = 0.60`** (`MATCH_STRICT_DEMO = true` in `backend/.env`), which reduced open-set unknown-dog FPIR from **7.0% (@0.56)** to **2.5% (@0.60)** on the 15% CVPR holdout.
- **Detector `merged_v1` Promotion:** Trained and promoted `merged_v1` YOLOv8n (`val mAP50 = 0.54057`, epoch 33) combining Roboflow `dog_nose` + synthetic negatives.

### Phase 3 — Nationwide Staff Lifecycle, Security, Audit Trail & Cloud Run Scaffolding (`16 Nov 2026`)
**Commits:** `b27d886` → `2c1307f`  
**Why:** Protect owner PII, support multi-shelter field operations across regions, audit sensitive staff actions, and prepare container deployment.  
**Key Changes:**
- **Database Migration (`backend/alembic/versions/20261116_nationwide.py`):** Added `staff_invites`, `password_reset_tokens` (SHA-256 `token_hash`, single-use timestamps), `audit_logs`, `staff_users.is_active`, `staff_users.updated_at`, `dogs.region`, and `dogs.shelter_code`.
- **RBAC & Auth Lifecycle (`deps.py`, `auth.py`, `Staff.jsx`, `StaffAcceptInvite.jsx`, `StaffResetPassword.jsx`):** Added `viewer` / `staff` / `admin` permissions, invite onboarding, password resets, optional email notification service (`notify.py`), and admin audit log + DPDP erasure UI.
- **Proxy-Aware Rate Limiting (`rate_limit.py`):** Extracted client IP from `x-forwarded-for` so Cloudflare Tunnel users are rate-limited per caller (`20/min` identify & auth, `30/min` upload/preview/look-check, `10/min` found-intake).
- **Cloud Run Packaging (`Dockerfile`, `.env.cloudrun.yaml.example`, `scripts/cloud_run_deploy.ps1`):** Multi-stage Node 20 frontend build + Python 3.12 backend container with `SERVE_FRONTEND=true`.

### Phase 4 — Two-Stage Detection, EXIF Rotation Fix, `merged_v2` Detector & Documentation (`19–30 Nov 2026`)
**Commits:** `143c88b` → `e4f0f09`  
**Why:** Distant street dog photos lost small noses inside full frames, sideways EXIF phone photos rotated bounding boxes incorrectly, and users needed clearer crop guidance and project documentation.  
**Key Changes:**
- **Stage-1 COCO Dog Detector + Aspect-Aware `head_roi` (`dog_detector.py`, `nose_detector.py`):** Added `dog_detector_coco.onnx` (`class 16 = dog`) to isolate upper head/muzzle ROIs on standing dogs while preserving square/curled dogs and allowing full-frame fallback when dog area `> 55%`.
- **EXIF Upright Decoding & Rotation Mapping (`image_io.py`, `imageFile.js`):** Client `createImageBitmap(..., { imageOrientation: "from-image" })` + backend EXIF transpose + `90°/180°/270°` rotated inference with `map_bbox_from_rotated` back-mapping.
- **Nose Detector `merged_v2` Training & Promotion (`build_merged_detector_v2.py`, `train_detector.py`, `promote_nose_onnx.py`):** Built `4,333` train / `160` val / `32` test images (Roboflow + `1,421` zoomed-out head ROIs + `711` close-up flip jitters + hard negatives). Trained on RTX 4050 (`yolov8n-nose-merged-v2`): **Epoch 31 reached `mAP50 = 0.63894`, `mAP50-95 = 0.29728`, `P = 0.677`, `R = 0.621`** (`Epoch 44` reached `mAP50 = 0.64319`, `mAP50-95 = 0.29067`). Seeded `ml/data/phone_eval/` (`17` images, `FAILURE_MAP.md`).
- **Crop Editor Visual Guide & Docs (`a452377`, `773e435`):** Added circular leather target overlay, `Tighten` pulse hint, README showcase, PlantUML diagrams (`docs/diagrams/`), and study/report docs.

### Phase 5 — Uncommitted Field Fixes from Live Phone Testing (`01 Dec 2026`, Currently in Working Tree)
**Why:** Real mobile field testing on `https://noseprints.farhanbuilds.in/i` surfaced concrete UX bugs and over-strict backend rejections on valid stray dog photos (shaded black leather `brightness=34`, horizontal nostrils `aspect=2.06`, close-up leather `sharpness=25.4 & 37.2`, curled side-profile `conf=0.13`, upward nostril `conf=0.10`, FFT/dark-center false alarms on tight black noses).

| Area | File(s) Modified | Exact Change & Rationale |
|---|---|---|
| **Crop UI & Drag** | `NoseCropEditor.jsx`, `NoseCropEditor.css` | Deleted `beginJumpDrag` and set `.crop-dim { pointer-events: none; }` so stray taps outside the box no longer teleport it; unified dashed circle inside `.crop-box`; enlarged 4 corner handles to `34×34px` biased slightly outward; changed `.crop-actions` from `position: sticky` to normal flow so `Nudge box` no longer clips behind action buttons; capped mobile `.crop-stage` to `min(46vh, 360px)`. |
| **Gallery & Error UX** | `PhotoIntake.jsx`, `CameraCapture.css`, `imageFile.js` | Removed auto-return to Camera tab on Gallery reject/cancel; kept user inside `NoseCropEditor` with inline `cropError` and `validating` state; moved Camera HUD text to top (`top: 0.65rem`) clear of shutter; joined backend error sentences cleanly with punctuation. |
| **Detector Plausibility & Zoom** | `nose_detector.py` | Added `_is_plausible_nose_box` (blocks strips `> 2.95` aspect and high-Laplacian binary/QR artifacts); prioritized center/muzzle zoom tiles before corner fallback; added whole-ROI CLAHE pass before zoomed CLAHE tiles. |
| **Error Priority** | `noseprints.py` | Updated `/quality-check` so specific `raw_issues` surface before generic headlines. |
| **Thresholds & `.env` Sync** | `config.py`, `backend/.env` | Lowered stale `.env` overrides (`MIN_SHARPNESS_SCORE` `100→55`, `MIN_BRIGHTNESS` `40→20`, `MAX_BRIGHTNESS` `220→235`, `MIN_SHARPNESS_SCORE_CROP` `38→20`); set `NOSE_MIN_LAPLACIAN=18.0`, `NOSE_CROP_MIN_ASPECT=0.45`, `NOSE_CROP_MAX_ASPECT=2.45`, `NOSE_MAX_EDGE_DENSITY=0.25`, `NOSE_MAX_GRID_REGULARITY=0.27`. |
| **Pre-Crop Soft Accept** | `capture_pipeline.py` | Extended `pre_cropped=true` G1 soft-accept to low-conf (`< 0.28`) YOLO hits (`0.10–0.13` on curled/upward dog noses) when strong leather heuristics pass; preserved first-pass full-frame detections in `NOSE_REDETECT_SOFT_FALLBACK` when second macro re-detect drops. |
| **FFT Grid, Dark Leather & Hue** | `nose_heuristics.py` | Mean-centered 2D FFT + 20% border cosine taper + 14px DC cutout in `grid_regularity` (real noses `0.13–0.26` vs. `keyboard.jpg` `0.287`); updated `dark_center_score` to reward textured dark leather (`std >= 12`, pixels `< 100`) on tight black crops; filtered `hue_spread_degrees` to RGB `chroma >= 30`, `>= 2%` pixels, and `cf >= 26.0`. |
| **Regression Tests** | `test_g1_nose_gate.py`, `test_dog_head_roi_and_fallback.py` | Added tests for corner zoom windows, specific `/quality-check` issue surfacing, calibrated horizontal/shaded/smooth leather crops, low-conf `pre_cropped` soft-accept vs. keyboard/wall rejection, dark-edge textured leather, and shadow hue noise. |

---

## Part 2 — Cursor AI Verification Checklist (Check Whether Everything Is Proper)

Cursor AI should independently audit these items against the live codebase:

1. **Commit & Clean Working Tree:** Inspect `git diff` across all 12 modified files plus untracked `docs/` files (`PROJECT_REPORT.md`, `PROJECT_DEEP_DIVE_STUDY_GUIDE.md`, `docs/diagrams/`). Confirm `backend/.env` and `Farhan_sayed_44_Noseprints.zip` stay out of git commits.
2. **Adversarial Re-Verification of Relaxed G1 Gates (`nose_heuristics.py` + `capture_pipeline.py` + `config.py`):**
   - Because `MIN_BRIGHTNESS=20`, `MIN_SHARPNESS_SCORE_CROP=20.0`, `NOSE_CROP_MAX_ASPECT=2.45`, textured dark leather credit (`std >= 12`, pixels `< 100`), and `pre_cropped` low-conf soft-acceptance (`conf < 0.28`) were opened to stop blocking real curled/shaded stray dog noses, **verify against expanded junk samples**: black leather bags/shoes, asphalt close-ups, dark keyboards/remotes, TV bezels, human nostrils/beards, and screen photos cropped manually inside `NoseCropEditor`.
   - Re-run `scripts/eval_phone_detect.py` on an expanded real phone capture set and confirm `prepare_nose_scan(..., pre_cropped=True)` pass/fail behavior end-to-end.
3. **End-to-End API + UI Verification on Live Tunnel:** Run live mobile tests over `https://noseprints.farhanbuilds.in`:
   - Gallery upload → crop → reject (verify stays in crop editor, never reopens Camera) → adjust → confirm → Register (`>= 3` nose prints + optional look photo) → Identify → Staff Queue confirmation → PII reveal.
4. **Migration & Schema Parity Check:** Verify `alembic current` against Supabase matches `backend/app/models/database.py` (head revision `20261116_nationwide`).
5. **Consistency Across Docs:** Ensure older November docs (`ACCURACY.md`, `SYSTEM_STATUS_AND_ENHANCEMENT_PLAN.md`) are understood as superseded by `merged_v2` detector training and Dec 1 threshold updates where applicable.

---

## Part 3 — Verified Gaps & Phased Betterment Plan (Make It Cleaner, Stronger & Live)

Every item below stems from direct inspection of current repo files and runtime configuration:

### Priority 0 — Immediate Fixes & Hygiene (Before Next Live Demo)
1. **Commit Working Changes & Archive Root Zip:**
   - Stage and commit the verified 12 modified files and new `docs/` deliverables (`git add ...`), move or delete `Farhan_sayed_44_Noseprints.zip` from repo root.
2. **Add Missing `pgvector` HNSW Index Alembic Migration (`database.py` vs. `alembic/versions/`):**
   - Currently `alembic/versions/` (`20260818_p3` and `20261116_nationwide`) have **no vector index on `nose_prints.embedding`** (`database.py` line 120–122 leaves it as a comment). Create a new Alembic migration adding `CREATE INDEX IF NOT EXISTS ix_nose_prints_embedding_hnsw ON nose_prints USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);`.
3. **Mobile Crop Viewport Polish (`NoseCropEditor.css`):**
   - On shorter smartphone screens, the 3-row `Nudge box` pushes `Cancel / Use this crop` slightly below the fold. Make `Nudge box` compact (collapsible toggle or tighter 2-column horizontal strip) so preview + tools + primary action buttons fit inside one screen without vertical scrolling.
4. **Multi-Print Register Recovery (`Register.jsx`):**
   - Currently if `2 of 3` sequential uploads succeed and the 3rd fails, user sees `"Only 2 of 3 nose prints saved"` without showing which prints already saved or allowing single-slot retry instead of re-uploading all 3. Track per-slot status (`saved` vs. `failed`) against `GET /api/v1/noseprints/{dogId}`.

### Priority 1 — Production "Always-Live" Cloud Hosting & Security (`ENV_AUDIT` Findings)
Currently the system is only live when your Windows PC runs Uvicorn + Vite + Cloudflare Tunnel (`DEBUG=true`, `STORAGE=local`, `DATABASE_SSL_VERIFY=false`, `SMTP=off`):
1. **Configure Durable S3 / Cloudflare R2 Storage (`S3_*`):**
   - Currently `S3_ENDPOINT_URL` and `S3_ACCESS_KEY` are empty (`storage = local`). Any container deploy (Cloud Run) loses `./uploads/` on restart. Provision Cloudflare R2 bucket + custom public domain and set `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET_NAME`, `S3_PUBLIC_BASE_URL`.
2. **Deploy Container to Cloud Run (`scripts/cloud_run_deploy.ps1`):**
   - **Slim `.dockerignore` first:** Exclude `backend/models/*.prev.onnx`, `backend/models/*.candidate.onnx`, and `backend/models/backups/` (~230 MB of unused rollback weights currently included in Docker context!).
   - Deploy with `DEBUG=false`, `SERVE_FRONTEND=true`, `DATABASE_SSL_VERIFY=true`, strict `CORS_ORIGINS=["https://id.pawfriend.in","https://noseprints.farhanbuilds.in"]`, `PUBLIC_APP_URL`, and `2Gi` RAM (`cloud_run_deploy.ps1`).
3. **Enable SMTP Email Delivery (`SMTP_*`):**
   - Configure transactional SMTP (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`) so staff invites, password resets, and owner reunion emails send automatically instead of logging staging links.
4. **Harden Multi-Instance Rate Limiting (`rate_limit.py`):**
   - `RateLimitMiddleware` currently keeps an unbounded in-memory Python `defaultdict(deque)` per process; add periodic stale-key pruning (immediate memory fix) and move to Redis or Cloudflare WAF rate-limiting rules before scaling workers.

### Priority 2 — ML Biometric Accuracy & Automated Quality Testing
1. **Collect Real Consented Field Pilot Dataset (`10–20` dogs → `50+` dogs, multi-session):**
   - `ml/data/phone_eval/` currently holds only `17` seed/junk files (`FAILURE_MAP.md`). Capture 3–5 real phone nose photos + whole-dog look photos per dog across shade/sun/curled angles on 10–20 dogs, then re-visit at `50+` dogs:
     - Fine-tune Stage-2 YOLOv8n (`merged_v3`) specifically on labeled angled/curled/macro street-dog muzzles (`dog_street_curled` had `0.116` conf).
     - Calibrate production cosine thresholds (`0.56` / `0.60`) and A/B test **Experiment A Method C (mean gallery embedding)** vs. current **Method B (max)** on real phone pairs.
     - Collect real user-uploaded false positives to evaluate if a lightweight binary `nose_vs_junk` ONNX classifier is needed alongside G1 heuristics.
2. **Add Frontend UI & E2E Tests:**
   - Add Vitest unit tests for `NoseCropEditor` coordinate clamping/handle math, `toJpegFile`, and `formatCaptureError`, plus a Playwright smoke flow (`Register → Crop → Identify → Staff Confirm`).
