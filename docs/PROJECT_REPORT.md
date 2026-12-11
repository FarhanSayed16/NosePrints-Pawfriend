# NosePrints × PawFriend — Project Overview

## 1. Project Details

**NosePrints** is a biometric identification web application built for **PawFriend.in** to register pet dogs and help reunite lost or stray dogs using smartphone photos of their nose leather (nasal planum). Just as fingerprints identify humans, the ridge and pore patterns on a dog's nose leather remain distinct and stable without requiring microchips or dedicated scanning hardware.

The system runs as a mobile-friendly Progressive Web App. Pet owners and volunteers capture or upload photos directly from a phone browser during registration, lost/found reporting, or dog identification. Automated vector matching ranks candidate profiles, while owner contact details remain protected behind staff accounts until a PawFriend staff member reviews the comparison images and confirms the match.

Registration also captures mandatory user consent metadata (timestamp and consent version) and supports full deletion of owner and dog records in line with Digital Personal Data Protection (DPDP) requirements.

---

## 2. How the System Works

1. **Guided Photo Capture & Cropping:** The user takes or uploads a dog photo in the browser. A preview endpoint locates the dog and suggests a tight bounding box over the nose leather, which the user can adjust inside a circular crop guide.
2. **Quality & Non-Nose Validation:** Before biometric encoding, the backend checks orientation (EXIF upright), sharpness, brightness, and frame coverage, along with heuristic checks (aspect ratio, edge density, grid regularity, colorfulness, leather center tone, and human-skin filtering) to reject blurry, blank, or non-nose images.
3. **Biometric Embedding & Similarity Search:** Accepted nose crops are converted into normalized 512-dimensional vectors and matched using cosine similarity in PostgreSQL (pgvector). Multiple nose prints (typically 3–5 angles) are stored per dog, and matching takes the highest similarity score per dog across thresholds: Likely (>= 0.56), Possible (0.51–0.56), or Strict Demo (>= 0.60), with a small (+0.03) ranking boost for dogs marked lost.
4. **Staff Review Queue:** Matches are logged and queued in the JWT-protected staff portal. Owner phone, email, and address data are disclosed only after manual staff confirmation.

---

## 3. Machine Learning Models & Training

All ML inference runs locally on the backend server via ONNX Runtime without calling external vision or LLM APIs. Three models power the pipeline:

| Component | Model Architecture | Role | Training Dataset & Key Results |
| :--- | :--- | :--- | :--- |
| **Stage-1 Dog Detector** | YOLOv8n (COCO pretrained) | Detects the dog (class 16) and extracts an aspect-aware head/body region of interest | Pretrained COCO weights exported to ONNX |
| **Stage-2 Nose Detector** | YOLOv8n (single-class fine-tuned) | Localizes the tight nose-leather region with zoom, rotation, and CLAHE fallbacks | Trained on merged_v2 (4,333 train / 160 val / 32 test images built from Roboflow dog_nose v4 CC BY 4.0 + synthetic negatives + zoomed-out head crops). Trained on RTX 4050 GPU (65 max epochs, batch 16, 640x640, early-stopped at epoch 46); Epoch 31 best reached validation mAP50 = **0.638**, mAP50-95 = **0.297**, Precision = **0.676**, Recall = **0.621**; mean confidence on non-junk field photos improved from **0.0206 to 0.2511** |
| **Biometric Embedder** | ResNet50 + ArcFace projection head | Encodes 224x224 nose crops into L2-normalized 512-d vectors for cosine search | Trained with ArcFace angular margin loss (scale 30.0, margin 0.5), Adam optimizer, cosine LR schedule, and heavy Albumentations camera augmentations on the CVPR 2022 Pet Biometric Challenge dataset (6,000 dogs; 13,956 gallery / 6,044 probe images). Achieved **AUC 0.8027**, **Rank-1 78.56%**, **Rank-5 82.91%** (production max-similarity: **AUC 0.8020**, **Rank-1 78.42%**; open-set 0.60 threshold yields **2.5%** unknown false positive ID rate) |

All three models have regression and gate verification coverage (60 passing automated backend tests via pytest).

---

## 4. Technical Stack & External Integrations

| Area | Technologies Used | Purpose |
| :--- | :--- | :--- |
| **Frontend** | React 19, Vite 8, React Router 7, Axios | Guided camera capture, interactive nose crop editor, public lost/found pages, staff review portal |
| **Backend** | Python 3.12, FastAPI, Uvicorn, Pydantic, SQLAlchemy (async) | REST API endpoints, validation, sliding-window IP rate limiting, audit logging |
| **Database** | PostgreSQL 16 with pgvector (asyncpg, Alembic) | Relational tables (owners, dogs, nose_prints, match_logs, staff accounts, audit logs) and cosine vector search |
| **ML Inference & Training** | ONNX Runtime (CPU), OpenCV, NumPy, Pillow, PyTorch (CUDA), Ultralytics YOLOv8, Albumentations, scikit-learn | Production inference and GPU training/evaluation scripts |
| **Auth & Security** | python-jose (HS256 JWT), passlib + bcrypt, SHA-256 token hashing | Staff authentication, role permissions, invite/reset tokens, PII protection |
| **External Services & APIs** | Supabase (or local Docker Postgres), S3-compatible storage (boto3), SMTP email (smtplib), Cloudflare Tunnel (cloudflared), Browser MediaDevices & Canvas APIs | Managed PostgreSQL hosting, optional durable photo storage and match alerts, HTTPS mobile camera tunneling, and in-browser camera/crop capture |

*Dataset Licensing Note:* Production models strictly use properly licensed sources (CC BY 4.0 Roboflow nose data, CVPR 2022 challenge mirror, and synthetic negatives); non-commercial and unclear datasets such as PetFace, Nexdata, and StanfordExtra are excluded.

---

## 5. Current Scope & Limitations

- **Domain Gap:** Embedding benchmarks reflect curated CVPR challenge photos (0.8027 AUC) rather than unconstrained street lighting; threshold recalibration is planned once at least 150 staff-verified field captures are collected.
- **Challenging Street Poses:** Pretrained Stage-1 COCO occasionally misses tightly curled top-down sleeping dogs, and heavy wet-nose specular glare or sharp fur pores can trigger strict non-nose crop heuristics, requiring targeted field photos for the next fine-tuning cycle.
