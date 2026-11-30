# Prompt for Gemini Neon — NosePrints × PawFriend Verification & Code Upgrade

Copy-paste everything below the line into **Gemini Neon**, and attach **`D:\NosePrints-Pawfriend\gemini_neon_context.zip`**.

---

You are a senior computer-vision engineer and ML systems architect reviewing **NosePrints × PawFriend**, an AI-powered dog nose-print biometric identification PWA (`React/Vite + FastAPI + ONNX Runtime + Supabase pgvector`).

Read `00_START_HERE_README.md` and the attached codebase/docs inside the zip thoroughly. Treat the files, training logs, and metrics in the zip as ground truth—do **not** invent lab or commercial accuracy claims.

## Project Summary & Current Bottleneck
- **Product:** Phone PWA that registers dogs and identifies lost/stray dogs by **nose-leather texture** (512-d ResNet50+ArcFace cosine search), with **mandatory human staff confirmation** before revealing owner contact info.
- **Pipeline:** `Phone photo` → `detect-preview` (Stage-1 COCO `dog_detector_coco.onnx` → head ROI → CLAHE → Stage-2 `nose_detector.onnx` YOLOv8n + zoom/rotation retries + heuristic assist fallback) → `NoseCropEditor` → `prepare_nose_scan` (quality + leather/junk/skin heuristics) → `embedding_model.onnx` → `pgvector`.
- **Current status:**
  - Embedding + matching + gates work well **when a tight leather-dominant crop reaches `prepare_nose_scan`**.
  - On real 1–3 m phone dog photos, field success was **~1/3** (target **≥2/3**): Stage-2 YOLO misses small noses at phone distance, heuristic assist boxes can be loose (fur/whiskers), and strict `NOSE_MIN_LIKENESS` rejects loose crops.
  - Hardware available for retraining: **NVIDIA RTX 4050 Laptop GPU (6 GB VRAM)** on Windows.
  - **Key constraint right now:** The developer **does not currently have a fresh batch of real street-dog phone photos** (`phone_v1/train` only has 3 seeded `junk_*` files and `ml/data/phone_eval/` only has 1 real dog appearance JPEG plus junk/AI fixtures).

## New Findings From Code & Data Audit (Verify These!)
1. **Label-corruption bug in `ml/training/build_merged_detector_v1.py` (lines 165–171):**
   - `ml/data/detector/dog_nose_yolov8/` labels are **100% YOLO polygon segmentations** (`train`: 1,421 polygons, 0 five-column boxes, 2,892 empty files).
   - `offline_augment_train()` in `build_merged_detector_v1.py` assumed 5-column boxes when horizontally flipping: `cls, xc, yc, bw, bh = parts[0..4]; xc = 1.0 - xc`, corrupting ~600 flipped training labels out of 1,200 augmented images.
   - `merged_v1` peak `mAP50 = 0.54057` (`yolov8n-nose-merged-v1/results.csv`) actually **underperformed** the earlier uncorrupted `yolov8n-nose` run (`mAP50 = 0.56578`, `mAP50-95 = 0.27513`).
2. **Severe empty-background imbalance & scale mismatch:**
   - `dog_nose_yolov8/train/` is already 67% empty (2,892/4,313), and adding 204 synthetic negatives pushed `merged_v1` over 70% empty.
   - Sampled `dog_nose_yolov8` boxes have median area **16.8%** of frame (only **10.2%** are `< 5%`), whereas Stage-1 head ROIs on 1–3 m phone shots contain much smaller noses.
3. **Unused existing images on disk (`backend/uploads/`):**
   - 17 real uploaded images already exist in `backend/uploads/` (`dog-profiles/`, `match-appearance/`, `match-queries/`, `nose-prints/`) that are not yet all in `ml/data/phone_eval/`.

## Hard Constraints (Do Not Violate)
1. Target **dog nose leather only**—reject human faces/skin, keyboards, screens, walls, fabric, paws.
2. Do **not** weaken `NOSE_MIN_LIKENESS`, `NOSE_SOFT_MISS_MIN_LIKENESS`, or re-enable full-frame nose search after Stage-1 finds a dog.
3. Do **not** recommend `PetFace` or non-commercial datasets for product weights.
4. Keep **ResNet50+ArcFace `embedding_model.onnx`** frozen for now (AUC 0.803 / Rank-1 78.6% on CVPR; `MATCH_STRICT_DEMO` 0.60 cuts lab unknown FPIR to 2.5%; earlier CVPR continue-train regressed to 0.800).
5. Keep staff confirmation mandatory.

## What We Need From You (Gemini Neon)
1. **Verify our diagnosis & plan:**
   - Confirm whether our findings on `build_merged_detector_v1.py` (polygon→box conversion, flip bug, >70% empty imbalance, scale mismatch) accurately explain Stage-2 weakness.
   - Audit our **0-new-street-photo plan** (rebuilding `merged_v2` cleanly with polygon→box conversion, balanced ~15–20% negatives, synthetic zoomed-out "head-ROI" training scenes from the 1,421 labeled noses, plus seeding `phone_eval`/`phone_v1` from `backend/uploads/` and CC0/CC-BY full-dog photos) vs any higher-ROI alternatives you recommend.
2. **Deep code review of the attached pipeline:**
   - Review `backend/app/services/dog_detector.py`, `nose_detector.py`, `nose_heuristics.py`, `capture_pipeline.py`, `look_gate.py`, `config.py`, `frontend/src/components/NoseCropEditor.jsx`, `CameraCapture.jsx`, and `ml/training/train_detector.py`.
   - Flag any bugs, edge cases (e.g., `DOG_HEAD_HEIGHT_FRAC = 0.62` on lying/sideways dogs, zoom-window geometry, CLAHE settings, `decode_yolov8`, or heuristic thresholds), and point out anything unnecessary or suboptimal.
3. **Better code (drop-in replacements or clean diffs):**
   - Provide **complete, clean, production-ready Python code** for:
     a) A fixed & upgraded **`build_merged_detector_v2.py`** (polygon→tight-bbox conversion, proper horizontal flip, balanced background ratio, and realistic multi-scale / zoom-out head-ROI synthesis using existing `dog_nose_yolov8` + `negatives/` for RTX 4050 6GB).
     b) Any **Stage-1 / Stage-2 inference or heuristic improvements** (`dog_detector.py`, `nose_detector.py`, `nose_heuristics.py`, `eval_phone_detect.py`) that measurably help distant phone dog shots **without** increasing false accepts on junk/human/paw crops.
     c) Exact RTX 4050 6GB `train_detector.py` command + hyperparameters + promote/rollback checks.
4. **Clear next-step roadmap:**
   - **Phase A (Today, 0 new street photos):** exact commands & checks.
   - **Phase B (With CC0/CC-BY or `backend/uploads/` labeled head crops):** exact minimum labeling spec.
   - **Phase C (Later, once real Indian street-dog photos are collected):** what changes for Stage-2 v2 and ArcFace pilot calibration.
