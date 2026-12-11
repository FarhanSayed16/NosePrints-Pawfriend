# NosePrints × PawFriend — In-Depth Codebase & Component Study Guide

This document explains every layer of the **NosePrints × PawFriend** codebase in detail—UI components, visual design system, pages, frontend helpers, FastAPI routers, database tables, biometric ML pipelines, validation gates, security controls, and common professor/viva questions—based directly on the source files in this repository.

---

## 1. High-Level Architecture & Data Flow

```
Mobile / Desktop Browser (React 19 + Vite 8 PWA)
  │  Camera / Gallery → Client JPEG resize + EXIF upright → Interactive NoseCropEditor
  │  Axios client (/api/v1 via Vite proxy + Cloudflare Tunnel HTTPS)
  ▼
FastAPI Backend (:8000)
  ├── Middleware: CORSMiddleware, RateLimitMiddleware (sliding 60s window per IP)
  ├── Security/Auth: JWT staff tokens (python-jose), bcrypt hashes, RBAC (viewer/staff/admin)
  ├── G0/G1 Capture Pipeline: YOLOv8n dog detector → YOLOv8n nose detector → quality + G1 heuristics
  ├── G3 Look Gate: soft screen/grid/blur checks for optional full-dog photos
  ├── Embedder: ResNet50 + ArcFace ONNX → L2-normalized 512-d float vector
  ▼
Storage Layer
  ├── PostgreSQL + pgvector: owners, dogs, nose_prints (Vector(512)), match_logs, staff_users, audit_logs
  └── Object Storage: Cloudflare R2 / S3 (boto3) or local ./uploads/ fallback
```

---

## 2. Frontend Design System & Styling (`frontend/src/index.css`, `frontend/public/manifest.json`)

The UI uses plain modular CSS paired with CSS custom properties (`:root` variables in `frontend/src/index.css`) rather than a CSS framework, keeping mobile bundle size small (`~391 KB` JS / `~53 KB` CSS).

### 2.1 Color Palette, Typography & Surface Tokens
- **Brand Palette:**
  - `--clr-primary`: `#1b8cbe` (PawFriend blue), `--clr-primary-light`: `#4db5d9`, `--clr-primary-dark`: `#14709a`, soft tints `--clr-primary-50` (`#e8f4fa`) and `--clr-primary-100` (`#c5e4f3`).
  - **Semantic colors:** `--clr-secondary` / `--clr-success` (`#2ecc71`), `--clr-accent` (`#e67e22`), `--clr-warning` (`#f39c12`), `--clr-danger` (`#e74c3c`).
  - **Light-mode Surfaces:** `--clr-bg` (`#f8fafb`), `--clr-bg-secondary` (`#f0f4f7`), `--clr-bg-card` (`#ffffff`), `--clr-bg-glass` (`rgba(255, 255, 255, 0.97)`).
  - **Text Hierarchy:** `--clr-text` (`#1a2b3c`), `--clr-text-secondary` (`#5a6b7d`), `--clr-text-muted` (`#8a95a3`).
- **Typography:**
  - Headings (`h1`–`h6`): `--font-display` (`"Outfit", sans-serif`), `h1` uses responsive `clamp(2rem, 5vw, 3rem)`.
  - Body/UI text: `--font-body` (`"Inter", sans-serif`).
- **Reusable Design Primitives (`index.css`):**
  - **Cards & Layout:** `.container` (`max-width: 1200px`, centered), `.page`, `.glass-card`.
  - **Buttons:** `.btn` base pill/rounded control (`--radius-md: 12px`), variants `.btn-primary`, `.btn-secondary`, `.btn-accent`, `.btn-outline`, `.btn-danger`, sizes `.btn-sm`, `.btn-lg`.
  - **Forms:** `.form-group`, `.form-label`, `.form-input`, `.form-select` with `#1b8cbe` focus ring.
- **PWA Manifest (`frontend/public/manifest.json`):**
  - `display: "standalone"`, `theme_color: "#1b8cbe"`, `background_color: "#f8fafb"`, `orientation: "portrait-primary"`, 192px/512px icons (`any` + `maskable`), and quick home-screen shortcuts for `/identify` and `/register`.

---

## 3. UI Component Library (`frontend/src/components/`)

Every visual workflow is decomposed into focused, single-purpose components:

### 3.1 `Navbar` (`Navbar.jsx`, `Navbar.css`)
- Sticky top bar displaying the `paw` `<Icon />`, **NosePrints / by PawFriend.in** brand link, and 6 navigation links: `/` (Home), `/register` (Register), `/identify` (Identify), `/directory` (Directory), `/lost` (Lost Dogs), `/staff` (Staff).
- Highlights the active route via `useLocation().pathname` and toggles a responsive hamburger drawer (`menuOpen` state) on mobile viewports.

### 3.2 `Footer` (`Footer.jsx`, `Footer.css`)
- Brand attribution linking to `https://pawfriend.in`, two navigation link columns (Quick Links + About/Staff Portal), and legal/project footer copy.

### 3.3 `Icon` (`Icon.jsx`)
- Self-contained custom inline `<svg>` icon registry (`paw`, `home`, `register`, `scan`, `grid`, `alert`, `shield`, `user`, `dog`, `camera`, `check`, `checkBadge`, `searchEmpty`, etc.).
- Eliminates external icon font downloads or emojis so icons always inherit CSS `currentColor` cleanly across buttons and status badges.

### 3.4 `CameraCapture` (`CameraCapture.jsx`, `CameraCapture.css`)
- **Purpose:** Live HTML5 WebRTC camera viewfinder (`navigator.mediaDevices.getUserMedia`) for single (`mode="single"` on Identify) or multi-angle burst (`mode="multi"`, 3–5 shots on Register) capture.
- **Mobile Constraints Fallback:** Attempts `1280×720` with `{ ideal: facingMode }` (`"environment"` rear camera by default, switchable to `"user"`), then falls back to unconstrained `facingMode`, then `{ video: true }`.
- **Real-Time Client Quality Hints (`analyzeFrame`):** Samples the video feed onto a hidden `160px`-wide canvas, computes average luma brightness (`0.299R + 0.587G + 0.114B`) and discrete Laplacian focus variance (`gray[x±1] + gray[y±1] - 4*center`), and shows live guidance (`"Too dark"`, `"Hold steady"`, or `"Focus OK"`). **Crucial design rule:** There is **no auto-capture** and no client-side nose ML—this avoids false shutters on random background frames.
- **Circular Alignment Guide:** Renders a centered dashed target circle over the live stream so the user physically fills the lens with nose leather before tapping the manual shutter.

### 3.5 `PhotoIntake` (`PhotoIntake.jsx`, `PhotoIntake.css`)
- **Purpose:** Orchestrates the entire nose capture pipeline (both **Camera** and **Gallery Upload** tabs) in a finite state machine:
  - `PHASE.IDLE` → `PHASE.PREPARING` → `PHASE.DETECTING` → `PHASE.CROPPING` (plus `validating` flag during quality check).
- **Parallel Detection Flow (`openCrop`):**
  1. Converts the user's raw camera or phone-gallery file into a standardized EXIF-upright JPEG (`toJpegFile(..., quality: 0.85)`) while in parallel generating a lighter `1280px` preview JPEG (`quality: 0.72`) and calling `POST /api/v1/match/detect-preview`.
  2. Saves the suggested `bbox` and detector hint in `lastDetectRef` (keyed by file fingerprint) so re-editing does not repeat server calls.
  3. Shows `ProcessingOverlay` with the user's own thumbnail during preparation/detection.
- **Validation & Caching (`confirmCrop`):**
  - Sends the user's cropped region to `POST /api/v1/noseprints/quality-check?pre_cropped=true`.
  - Caches pass/fail results by `blobCacheKey(blob)` in a module-level `qualityCache` `Map` so repeated confirms on an unchanged crop don't hit the server unnecessarily.
  - On rejection, keeps the user directly inside `NoseCropEditor` (`phase = PHASE.CROPPING`) showing the inline `cropError` card instead of kicking back to Camera.
  - In `mode="multi"` (Register), stores 3–5 verified crops as `{ blob, url }` thumbnails (revoking object URLs cleanly on unmount/remove) until submitted together.

### 3.6 `NoseCropEditor` (`NoseCropEditor.jsx`, `NoseCropEditor.css`)
- **Purpose:** Interactive mobile-first crop editor allowing users to frame **only** the dog's nose leather before biometric checks run.
- **Props:** `imageUrl`, `initialBox` (normalized `0..1` `{ x1, y1, x2, y2 }` from YOLOv8 preview or centered fallback `0.36..0.64`), `message`, `errorMessage`, `busy`, `onConfirm(file)`, `onCancel()`, `onBoxChange()`.
- **Unified Visual Guide:** Renders a single dashed inner circle (`.crop-inner-circle`) and centered `+` crosshair (`.crop-crosshair`) directly inside `.crop-box` so what the user sees inside the circle always matches the cropped pixels.
- **Touch & Pointer Controls:**
  - **Drag inside box (`.crop-box`)** moves the frame (`cursor: grab` / `grabbing`). `.crop-dim` overlay outside the box uses `pointer-events: none` so stray thumb taps outside the frame do not accidentally jump the box.
  - **Four corner handles (`nw`, `ne`, `sw`, `se`)** with `34×34px` outward-biased touch targets resize the crop while respecting `MIN_NORM = 0.05`.
  - **Two-finger pinch** scales the box smoothly about its center on touch screens.
  - **Assist buttons:** Live circular `Crop` preview thumbnail (`<canvas>` slice debounced on box move), `-` / `+` resize, highlighted **`Tighten`** button (`factor = 0.68`, pulses when box covers `> 25%` of photo), **`Reset`** back to YOLO suggestion, and **`Nudge box`** (`↑ ← · → ↓` fine `1.8%` step arrows).
- **Output (`confirm`):** Slices the natural image pixels matching `box` onto a canvas, encodes JPEG at `quality = 0.92`, warns gently if cropped width/height `< 72px`, and passes the `File` upward via `onConfirm`.

### 3.7 `AppearancePhoto` (`AppearancePhoto.jsx`, `AppearancePhoto.css`)
- **Purpose:** Optional full-body or face photograph uploader (`softGate = true` by default) used on both Registration and Identify so PawFriend staff have visual coat/body context alongside nose crops.
- **Flow:** Converts to JPEG (`toJpegFile`), calls `POST /api/v1/dogs/look-check` (G3 soft gate), shows a clear inline error if hard-rejected, or displays a `"Use anyway"` / `"Choose another"` choice when `soft_warn: true` (sets `force: true` flag if overridden).

### 3.8 `ProcessingOverlay` (`ProcessingOverlay.jsx`, `ProcessingOverlay.css`)
- Accessible loading modal (`role="status"`, `aria-live="polite"`) showing a blurred circular preview image (if available), spinner, `title`, and `detail` message during heavy image encoding or API requests.

### 3.9 `InstallPrompt` & `UpdatePrompt` (`InstallPrompt.jsx`, `UpdatePrompt.jsx`, `InstallPrompt.css`)
- `InstallPrompt`: Listens for Chromium's `beforeinstallprompt` event on Android/desktop or detects iOS Safari (`iPad|iPhone|iPod`) to show an "Add to Home Screen" banner (dismissals stored for 7 days in `localStorage` under `"pwa-dismiss"`).
- `UpdatePrompt`: Active only in `import.meta.env.PROD` when a Service Worker is registered (`sw.js`), polling every 60s for a new worker (`reg.waiting`) and offering an inline **Update** button (`SKIP_WAITING` + reload). Note: `main.jsx` explicitly unregisters service workers and clears caches in `DEV` or `--mode tunnel` so phones testing via Cloudflare Tunnel always get fresh JS/CSS immediately.

---

## 4. Client Utilities, API Layer & Build Config

### 4.1 `frontend/src/utils/imageFile.js`
- **`toJpegFile(input, filename, { maxEdge = 1600, quality = 0.88 })`:**
  - Uses `createImageBitmap(blob, { imageOrientation: "from-image" })` so rotated phone photos (EXIF orientation tags 3, 6, 8) are normalized upright before any cropping or backend upload, falling back to `<img>` decode if needed.
  - Downscales images exceeding `MAX_UPLOAD_EDGE` (`1600px`) to keep Cloudflare tunnel uploads and CPU ONNX inference fast.
- **`blobCacheKey(blob)`:** Deterministic string `${size}:${type}:${name}:${lastModified}` for frontend crop validation caching.
- **`formatCaptureError(err, fallback)`:** Translates HTTP/Axios errors cleanly for field users—handles `502`/`504` timeouts, `429` rate limits, Cloudflare HTML error payloads (`isHtmlPayload`), `ECONNABORTED`, `Network Error`, and joins backend JSON `detail.message`, `detail.issues`, and `detail.suggestions` with punctuation.

### 4.2 `frontend/src/services/api.js`
- Dynamically sets `baseURL` from `VITE_API_URL` or `${window.location.origin}/api/v1` (same-origin avoids mobile HTTPS mixed-content issues).
- Configures `120000ms` timeout (important for cold CPU inference over tunnels).
- Request interceptor injects `Authorization: Bearer <staff_token>` from `localStorage` and **deletes** default `Content-Type: application/json` whenever `config.data instanceof FormData` so the browser sets the proper `multipart/form-data; boundary=...`.
- Exposes typed helper functions covering Registration, Owners, Dogs, NosePrints (`quality-check`, `upload`), Matching (`detect-preview`, `identify`, `queue`, `confirm`), Staff Auth/Admin (`login`, `bootstrap`, `invite`, `accept-invite`, `reset-password`, `audit`), and `/health`.

### 4.3 `frontend/vite.config.js` & `frontend/public/sw.js`
- **Dev vs. Tunnel Modes:**
  - `npm run dev` enables `@vitejs/plugin-basic-ssl` (self-signed HTTPS required by browser `getUserMedia` on LAN IPs).
  - `npm run tunnel` runs `vite build --mode tunnel && vite preview --host 0.0.0.0 --port 5173 --strictPort` without `basicSsl` because Cloudflare Tunnel terminates TLS publicly.
- **`noStoreHtml` plugin:** Adds `Cache-Control: no-store, no-cache, must-revalidate` headers on `/`, `/index.html`, `/sw.js`, and `/manifest.json` so mobile clients don't get stuck on stale HTML shells.
- **API Proxy:** Forwards `/api/v1`, `/uploads`, and `/health` to `http://127.0.0.1:8000`.
- **`sw.js` (`CACHE_NAME = "noseprints-v6"`):** Network-first navigation caching; explicitly skips `/api/`, `/src/`, `/@`, `.jsx`, `.tsx`.

---

## 5. Application Pages & Routes (`frontend/src/pages/`, `frontend/src/App.jsx`)

| Route | Component | Who Uses It | Key Implementation Details |
| :--- | :--- | :--- | :--- |
| `/` | `Home` | Public | Hero CTA links, 3-step explanation ("Scan → AI Match → Confirm & Reunite"), trust strip (staff-verified, no install, free). |
| `/register` | `Register` | Owner / Shelter | 5-step wizard: (1) Owner contact + mandatory DPDP consent checkbox → (2) Dog details (`breed`/`color` or `"Unknown"`) → atomic `POST /api/v1/register` → (3) `PhotoIntake` (`mode="multi"`, 3–5 cropped nose prints uploaded sequentially via `/noseprints/upload/{dogId}`) → (4) Optional `AppearancePhoto` (`profile-photo`) → (5) Completion summary. |
| `/identify` | `Identify` | Public / Rescuer | States: `ready` → `have-nose` → `loading` → `results` / `no-match`. Takes 1 nose crop (`PhotoIntake` `single`) + optional `AppearancePhoto`, calls `POST /api/v1/match/identify`. Filters displayed candidates through `visibleCandidates()` against `results.threshold_used` (`confidence_band: "likely" / "possible"`). Handles `soft_warn` by enabling `forceAppearance`. Shows "List as Found" link with `queryImageUrl` if unmatched. |
| `/directory` | `Directory` | Public / Staff | Paginated registry browser (`per_page: 20`) with filters (`name`, `breed`, `color`, `status`), dog photos, nose-print counts, and link to Report Lost. |
| `/lost` | `LostDogs` | Public | Displays dogs with `status = "lost"` (`GET /api/v1/dogs/lost`), last-seen notes, and quick CTA to scan found dogs. |
| `/found` | `FoundIntake` | Public Finder | Submits an unowned found dog (`POST /api/v1/dogs/found-intake`), optionally attaching the cropped `queryImageUrl` stored from `/identify` so future owner scans can match this found dog. Optional phone is hidden on public routes. |
| `/report-lost/:dogId` | `ReportLost` | Staff / Owner link | Fetches dog via `GET /api/v1/dogs/{id}`, submits optional `last_seen_note` to `POST /api/v1/dogs/{id}/report-lost` (requires staff auth; prompts `/staff` login on `401`). |
| `/staff` | `Staff` | Staff / Admin | JWT-authenticated portal with tabs: **Match Queue** (side-by-side query vs. matched crop + appearance hint `supports`/`conflicts`/`unclear`, Confirm/Reject decision + owner PII reveal), **Registry** (search + region/shelter filter + delete dog), **Data Erasure (DPDP)** (search owners + hard delete), **Staff & Audit** (admin-only invites, role changes, deactivation, audit log viewer). |
| `/staff/accept-invite` | `StaffAcceptInvite` | Invited Staff | Reads `?token=...`, validates password (`minLength=8`), activates account, stores JWT, redirects to `/staff`. |
| `/staff/reset-password` | `StaffResetPassword` | Staff | Handles both email reset-link request and token-based password reset. |

---

## 6. Backend Architecture (`backend/app/`)

Built on **FastAPI** (`0.115.0`) + async **SQLAlchemy** (`2.0.35`) with **asyncpg** (`0.29.0`) and **pgvector** (`0.3.2`).

### 6.1 Database Schema (`backend/app/models/database.py`)
1. **`owners`:** `id` (UUID PK), `name`, `phone`, `email`, `address`, `consent_given_at` (required UTC timestamp), `consent_text_version` (DPDP Act 2023 compliance), timestamps; `cascade="all, delete-orphan"` to `dogs`.
2. **`dogs`:** `id`, `owner_id` (nullable FK `SET NULL` for found intake), `name`, `breed`, `color`, `sex`, `approx_dob`, `microchip_id`, `status` (`registered` / `lost` / `found`), `last_seen_latitude`, `last_seen_longitude`, `last_seen_at`, `last_seen_note`, `found_notes`, `listed_as_found_at`, `profile_photo_url`, `region`, `shelter_code`. Indexed on `status`, `breed`, `region`, `shelter_code`.
3. **`nose_prints`:** `id`, `dog_id` (FK `CASCADE`), `embedding` (`Vector(512)`), `image_url`, `quality_score`, `captured_at`, `is_primary`. Supports multiple nose angles (3–5) per dog.
4. **`match_logs`:** `id`, `query_image_url`, `query_appearance_url`, `top_match_dog_id` (FK `SET NULL`), `top_match_score`, `confirmed_by`, `confirmed_at`, `result_status` (`matched` / `possible_match` / `no_match` / `false_positive`), `staff_notes`.
5. **`staff_users`:** `id`, `email` (unique), `password_hash`, `role` (`viewer` | `staff` | `admin`), `is_active`.
6. **`staff_invites` & `password_reset_tokens`:** Store SHA-256 `token_hash` (64-char hex), expiry timestamps, and single-use `accepted_at`/`used_at` timestamps.
7. **`audit_logs`:** Tracks sensitive staff operations (`actor_staff_id`, `action`, `resource_type`, `resource_id`, `detail`, `ip_address`).

### 6.2 API Routers (`backend/app/routers/`)
- **`registration.py` (`POST /api/v1/register`):** Creates `Owner` and `Dog` in a single atomic transaction after verifying `consent === true` (prevents orphaned owner rows).
- **`dogs.py` (`/api/v1/dogs/*`):** Searchable registry, `/lost`, `/found`, `/found-intake`, `/look-check` (runs `assess_look_photo`), `/{dog_id}/profile-photo`, `/report-lost`, `PATCH`/`DELETE`. Note: `_dog_to_response(..., staff_view=False)` suppresses `found_notes` on unauthenticated public routes.
- **`noseprints.py` (`/api/v1/noseprints/*`):**
  - `sniff_image_content_type` inspects magic bytes (`\xff\xd8\xff` JPEG, `\x89PNG`, `RIFF...WEBP`) so Android WebView uploads with blank MIME still work, while rejecting raw HEIC.
  - `POST /upload/{dog_id}`: Runs `require_embedding_model()` → `prepare_nose_scan` → `embedding_extractor.extract` → uploads crop to object storage → saves `NosePrint` with `is_primary=True` on first print.
  - `POST /quality-check`: Runs `prepare_nose_scan` and returns `QualityCheckResult` (surfacing exact `raw_issues` like blur/dark/aspect first).
- **`matching.py` (`/api/v1/match/*`):**
  - `POST /detect-preview`: Used by `PhotoIntake` to compute suggested normalized bbox `[x1, y1, x2, y2]` and reject junk frames (keyboards/full-frame false detections) honestly via G1 heuristics.
  - `POST /identify`: Extracts 512-d nose embedding, uploads nose crop (`match-queries`), optionally checks `appearance` image via G3 `assess_look_photo`, queries `find_matches`, and returns ranked candidates without exposing owner PII.
  - `GET /queue` & `POST /confirm`: Protected by staff JWT; `confirm` updates `MatchLog.result_status`, allows unlocking owner PII + optional contact notification.
- **`owners.py` (`/api/v1/owners/*`):** Public `POST /owners/` legacy creation; staff-protected list/get/patch/delete (`delete` cascades dog/noseprint deletion for DPDP erasure).
- **`auth.py` (`/api/v1/auth/*`):** `/bootstrap` (first admin), `/login`, `/me`, `/invite`, `/invites`, `/accept-invite`, `/request-password-reset`, `/reset-password`, staff role/deactivation endpoints, and `/audit`.

### 6.3 Rate Limiting (`backend/app/middleware/rate_limit.py`) & Storage (`backend/app/services/storage.py`)
- **`RateLimitMiddleware`:** In-memory sliding 60-second window keyed by `(client_ip, bucket_path)`, checking `x-forwarded-for` so clients behind Cloudflare Tunnel are throttled individually instead of sharing `127.0.0.1`:
  - Auth endpoints: `20/min`, `/match/identify`: `20/min`, upload/preview/look-check: `30/min`, `/found-intake`: `10/min`.
- **`StorageService`:** Uses `boto3` S3 client when `S3_ENDPOINT_URL` + `S3_ACCESS_KEY` are set (Cloudflare R2 / Backblaze B2 / S3 / GCS), otherwise saves to local `uploads/` directory (`mode` reported on `/health`).

---

## 7. Biometric ML Pipeline & Quality Gates (`backend/app/services/`, `ml/`)

All inference executes locally via `onnxruntime` (`CPUExecutionProvider`) with zero external AI/vision API calls. `ml_guard.require_embedding_model()` blocks placeholder embeddings unless `DEBUG=true`.

### 7.1 Stage-1 Dog Detector (`dog_detector.py` — COCO YOLOv8n)
- Loaded from `models/dog_detector_coco.onnx`, detects COCO class `16` (dog) at `DOG_DETECTOR_CONF = 0.25`.
- Extracts an aspect-aware `head_roi` crop (biased toward upper/front region on standing dogs) so Stage-2 runs on a focused animal crop instead of losing small noses inside wide street scenes.

### 7.2 Stage-2 Nose Detector (`nose_detector.py` — Fine-Tuned YOLOv8n `merged_v2`)
- Loaded from `models/nose_detector.onnx` (`[1, 3, 640, 640]`), fine-tuned on `merged_v2` (4,333 train / 160 val / 32 test images combining Roboflow `dog_nose v4`, zoomed-out head crops, and synthetic hard negatives; val mAP50 = `0.638`, field mean confidence improved `0.0206 → 0.2511`).
- Multi-pass localization strategy (`_run_nose_search` + `detect`):
  1. Stage-1 dog head ROI → primary confidence (`DETECTOR_CONF_THRESHOLD = 0.32`), retry confidence (`0.15`), CLAHE contrast enhancement (`30%` closeup padding), `90°`/`180°`/`270°` rotations (plus coordinate back-mapping), and multi-window zoom grids (center + 4 corners).
  2. Full-frame fallback when no dog is detected or dog area covers `> 55%` (close-up shots where Stage-1 `head_roi` might clip a low muzzle).

### 7.3 G0–G3 Capture Quality & Anti-Junk Gates (`capture_pipeline.py`, `quality.py`, `nose_heuristics.py`, `look_gate.py`)
1. **G0 Detection Gate (`capture_pipeline.py`):**
   - Rejects uncropped scene frames whose detection covers `> 85%` of the frame (`NOSE_MAX_BBOX_FRAME_FRACTION = 0.85`).
   - On client-cropped uploads (`pre_cropped=true`), if YOLO misses (`None`) or scores below `DETECTOR_MIN_ACCEPT_CONF` (`0.28`, common on curled side-profiles or upward macro nostrils), `prepare_nose_scan` enters heuristic soft-acceptance (`nose_likeness >= 0.48`, `dark_center >= 0.40`, `human_skin < 0.42`, `min(h,w) >= 64`) on the user's framed crop—still rejecting keyboards, walls, and denim legs.
   - G1.1 re-runs YOLO on the crop (`NOSE_REDETECT_ON_CROP = True`), with heuristic soft-fallback (`NOSE_REDETECT_SOFT_MIN_LIKENESS = 0.45`) when the initial pass or client crop is already valid.
2. **Sharpness, Brightness & Coverage (`quality.py`):**
   - Computes Laplacian variance (`sharpness`) and mean grayscale intensity (`brightness`).
   - Uses `MIN_SHARPNESS_SCORE = 55.0` for full frames and `MIN_SHARPNESS_SCORE_CROP = 20.0` for tight client crops (`MIN_BRIGHTNESS = 20`, `MAX_BRIGHTNESS = 235`), checking `MIN_NOSE_COVERAGE = 0.15` only when `check_coverage=True` (uncropped scenes).
3. **G1 Geometric & Classical Image Heuristics (`nose_heuristics.py`):**
   - **Aspect ratio:** `0.45–2.45` (rejects ultra-wide bars/keyboard strips while allowing horizontal dog nostrils).
   - **Flatness (`NOSE_MIN_LAPLACIAN = 18.0`):** Rejects blank walls and lens covers.
   - **Edge density (`NOSE_MAX_EDGE_DENSITY = 0.25`):** Canny (`80, 160`) rejects sharp text/screens/keyboards.
   - **Grid regularity (`NOSE_MAX_GRID_REGULARITY = 0.27`):** Mean-centered 2D FFT with 20% border taper and a 14px low-frequency DC cutout detects regular key/mesh grids (`keyboard.jpg = 0.287`, `fabric.jpg = 0.321`) without false-firing on natural dark oval noses (`0.13–0.26`).
   - **Colorfulness & Hue Spread (`NOSE_MAX_COLORFULNESS = 36.0`, `NOSE_MAX_HUE_SPREAD = 48.0`):** Hasler–Süsstrunk metric + circular hue std filtered by `chroma >= 30` and `cf >= 26.0` (blocks printed fabrics/screens without flagging monochrome fur shadows).
   - **Leather Center (`dark_center_score` + `pink_leather_score` >= `0.40`) & Human Skin (`NOSE_MAX_HUMAN_SKIN = 0.42`):** Credits both dark-center-on-lighter-muzzle and textured dark leather (`std >= 12`, center pixels `< 100`) as well as pink/brown noses, while rejecting uniform fur and peach human skin (`YCrCb ∩ HSV`).
4. **G3 Soft Look-Photo Gate (`look_gate.py`):**
   - Non-blocking warning system for optional body/face photos: checks blur (`LOOK_MIN_LAPLACIAN = 22.0`), high edges/grid, and `screen_ui_score` (WhatsApp green bubbles, saturated UI chrome, flat chat panels) to discourage screenshots without preventing rescue intake if the user clicks **"Use anyway"**.

### 7.4 Biometric Embedder & pgvector Matching (`embedding.py`, `matcher.py`, `ml/training/train_embedding.py`)
- **Model Architecture:** PyTorch `NosePrintEmbedder` — pretrained **ResNet50** backbone up to `avgpool` (2048-d) → `Linear(2048→1024)` + `BatchNorm1d` + `ReLU` + `Dropout(0.3)` → `Linear(1024→512)` + `BatchNorm1d` → L2 normalization.
- **Training Setup & Metrics (`CVPR 2022 Pet Biometric Challenge`, 6,000 dogs):** ArcFace margin loss (`scale=30.0`, `margin=0.5`), `224×224` input, ImageNet normalization (`mean=[0.485,0.456,0.406]`, `std=[0.229,0.224,0.225]`). Achieved **AUC 0.8027**, **Rank-1 78.56%**, **Rank-5 82.91%** (`2.5%` open-set false ID rate at `0.60`).
- **PostgreSQL Vector Search (`matcher.py`):**
  - Uses pgvector cosine distance operator `<=>`, computing `1 - (np.embedding <=> :query_vec) AS similarity_score`.
  - Fetches `max(top_k * 10, 30)` nearest nose prints, deduplicates by `dog_id` (keeping each dog's best-matching stored nose print), adds an optional non-biometric `appearance_hint` (`supports` ≥ `0.72` / `conflicts` < `0.42`) from 16×8×8 HSV histograms (`appearance.py`), and ranks lost dogs slightly higher via `LOST_STATUS_BOOST` (`+0.03`) while returning the **unmodified** raw cosine similarity.
  - **Match Honesty (`G2.1`):** Uses `MATCH_THRESHOLD_STRICT = 0.60` when `MATCH_STRICT_DEMO` is active (otherwise Likely `>= 0.56`, Possible `0.51–0.56`). Below threshold, `apply_candidate_honesty` returns `match_found=False`, `candidates=[]`, `top_score=0.0` (while logging the nearest neighbor only internally to `match_logs` for auditing).

---

## 8. Engineering Principles You Can Explain in Viva (Quick Reference Q&A)

1. **"Why did you build a custom `NoseCropEditor` instead of uploading full photos directly?"**
   - Field photos of street dogs often have the nose occupying `< 5%` of pixels, surrounded by distracting fur/ground textures. Manual cropping lets the user zoom to the nasal planum, normalizes EXIF rotation in-browser (`createImageBitmap`), caches quality validation by blob fingerprint, and guarantees `pre_cropped=true` sends a high-resolution crop for G1 verification and 224×224 ResNet50 embedding.
2. **"Why two YOLO stages instead of passing raw crops straight to ResNet50?"**
   - Stage-1 COCO YOLOv8n narrows street scenes down to the dog's head ROI, and Stage-2 fine-tuned YOLOv8n localizes just the nose. If someone uploads a keyboard or wall (`junk`), G0/G1 filters prevent spurious garbage vectors from entering `nose_prints` or matching random registered dogs.
3. **"Why not auto-capture inside `CameraCapture.jsx`?"**
   - Running YOLO + ResNet in-browser on every video frame would drain battery/fail on low-end phones, while triggering capture from blur/brightness alone (`analyzeFrame`) captures jeans, floors, or walls. Client checks remain live guidance hints only; biometric acceptance stays server-authoritative.
4. **"How is owner privacy protected?"**
   - `DogResponse` hides `found_notes` for non-staff requests (`staff_view=False`), `/identify` omits owner contact fields entirely, `/owners/` endpoints and `/match/queue` + `/confirm` require valid staff JWT tokens, and registration/erasure enforce explicit DPDP consent (`consent_given_at`) and cascading deletion (`deleteOwner`).
5. **"How do `L2 normalization` and `pgvector <=>` work together mathematically?"**
   - Because `embedding.py` divides the 512-d vector by its L2 norm (`||v|| = 1`), dot product equals cosine similarity (`[-1, 1]`), and pgvector's `<=>` cosine distance `1 - cos(θ)` matches `1 - similarity_score` cleanly while indexing efficiently with HNSW (`vector_cosine_ops`).
6. **"Why did you use Cloudflare Tunnel mode (`npm run tunnel`) without `basicSsl` and disable the Service Worker in dev/tunnel?"**
   - Phone browsers block `getUserMedia()` camera access on plain HTTP origins; `npm run dev` uses `basicSsl` for local LAN HTTPS, whereas `npm run tunnel` runs clean HTTP locally on `:5173` behind Cloudflare's TLS edge and unregisters `sw.js` in `main.jsx` so phones testing updates never load stale cached UI bundles.
