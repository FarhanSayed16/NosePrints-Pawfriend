"""
Build ml/data/detector/merged_v2 from Roboflow dog_nose_yolov8 + synthetic negatives.

Fixes three bugs in merged_v1:
1. Converts YOLO polygon segmentations (cls x1 y1 x2 y2 ...) into clean 5-col
   tight bounding boxes BEFORE any augmentation or horizontal flip.
2. Caps empty-label backgrounds at ~18% (instead of >54% in merged_v1).
3. Synthesizes zoomed-out head-ROI copies (shrinking full snout/face images to
   30-58% linear scale) so nose boxes hit 1.5-8% area while keeping real fur/muzzle context.
"""

from __future__ import annotations

import json
import random
import shutil
from pathlib import Path

import cv2
import numpy as np

ML_ROOT = Path(__file__).resolve().parents[1]
SRC = ML_ROOT / "data" / "detector" / "dog_nose_yolov8"
NEG = ML_ROOT / "data" / "detector" / "negatives"
OUT = ML_ROOT / "data" / "detector" / "merged_v2"
MANIFEST = OUT / "build_manifest.json"
CANVAS = 640
IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def polygon_to_bbox(parts: list[str]) -> tuple[str, float, float, float, float] | None:
    """Convert a 5-col YOLO box or multi-point YOLO polygon line into (cls, xc, yc, w, h)."""
    if len(parts) < 5:
        return None
    cls = parts[0]
    if len(parts) == 5:
        xc, yc, bw, bh = (float(v) for v in parts[1:5])
        x1 = float(np.clip(xc - bw / 2.0, 0.0, 1.0))
        y1 = float(np.clip(yc - bh / 2.0, 0.0, 1.0))
        x2 = float(np.clip(xc + bw / 2.0, 0.0, 1.0))
        y2 = float(np.clip(yc + bh / 2.0, 0.0, 1.0))
    elif (len(parts) - 1) % 2 == 0:
        coords = [float(v) for v in parts[1:]]
        xs = [float(np.clip(x, 0.0, 1.0)) for x in coords[0::2]]
        ys = [float(np.clip(y, 0.0, 1.0)) for y in coords[1::2]]
        x1, x2 = min(xs), max(xs)
        y1, y2 = min(ys), max(ys)
    else:
        return None

    bw = x2 - x1
    bh = y2 - y1
    if bw < 1e-4 or bh < 1e-4:
        return None
    return cls, (x1 + x2) / 2.0, (y1 + y2) / 2.0, bw, bh


def parse_label_file(path: Path) -> list[tuple[str, float, float, float, float]]:
    if not path.exists():
        return []
    boxes: list[tuple[str, float, float, float, float]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        parts = raw.strip().split()
        if not parts:
            continue
        parsed = polygon_to_bbox(parts)
        if parsed is not None:
            boxes.append(parsed)
    return boxes


def format_boxes(boxes: list[tuple[str, float, float, float, float]]) -> str:
    if not boxes:
        return ""
    return "\n".join(
        f"{cls} {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}" for cls, xc, yc, bw, bh in boxes
    ) + "\n"


def flip_boxes_h(
    boxes: list[tuple[str, float, float, float, float]],
) -> list[tuple[str, float, float, float, float]]:
    return [(cls, 1.0 - xc, yc, bw, bh) for cls, xc, yc, bw, bh in boxes]


def _collect_split_pairs(split: str) -> tuple[list[tuple[Path, Path]], list[tuple[Path, Path]]]:
    img_dir = SRC / split / "images"
    lab_dir = SRC / split / "labels"
    positives: list[tuple[Path, Path]] = []
    empties: list[tuple[Path, Path]] = []
    for img in sorted(img_dir.glob("*")):
        if img.suffix.lower() not in IMG_EXTS:
            continue
        lab = lab_dir / f"{img.stem}.txt"
        if parse_label_file(lab):
            positives.append((img, lab))
        else:
            empties.append((img, lab))
    return positives, empties


def _feathered_zoom_out(
    img: np.ndarray,
    boxes: list[tuple[str, float, float, float, float]],
    bg: np.ndarray | None,
    rng: np.random.Generator,
) -> tuple[np.ndarray, list[tuple[str, float, float, float, float]]]:
    """Shrink full face/snout image onto a 640x640 canvas to simulate 1-3m phone head ROIs."""
    scale = float(rng.uniform(0.30, 0.58))
    nw = max(64, int(round(CANVAS * scale)))
    nh = max(64, int(round(CANVAS * scale)))
    small = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)

    if bg is not None:
        canvas = cv2.resize(bg, (CANVAS, CANVAS), interpolation=cv2.INTER_AREA)
        # Soften background slightly so foreground dog head remains coherent
        canvas = cv2.GaussianBlur(canvas, (5, 5), 0)
    else:
        mean_col = np.mean(img, axis=(0, 1)).astype(np.uint8)
        canvas = np.full((CANVAS, CANVAS, 3), mean_col, dtype=np.uint8)

    ox = int(rng.integers(0, max(1, CANVAS - nw + 1)))
    oy = int(rng.integers(0, max(1, CANVAS - nh + 1)))

    # Feather edges (10 px) to avoid harsh synthetic sticker seams
    mask = np.ones((nh, nw), dtype=np.float32)
    pad = min(10, nw // 6, nh // 6)
    if pad > 1:
        ramp = np.linspace(0.0, 1.0, pad, dtype=np.float32)
        mask[:pad, :] *= ramp[:, None]
        mask[-pad:, :] *= ramp[::-1, None]
        mask[:, :pad] *= ramp[None, :]
        mask[:, -pad:] *= ramp[None, ::-1]
    m3 = mask[:, :, None]

    roi = canvas[oy : oy + nh, ox : ox + nw].astype(np.float32)
    blended = small.astype(np.float32) * m3 + roi * (1.0 - m3)
    canvas[oy : oy + nh, ox : ox + nw] = np.clip(blended, 0, 255).astype(np.uint8)

    remapped: list[tuple[str, float, float, float, float]] = []
    for cls, xc, yc, bw, bh in boxes:
        nxc = (ox + xc * nw) / CANVAS
        nyc = (oy + yc * nh) / CANVAS
        nbw = (bw * nw) / CANVAS
        nbh = (bh * nh) / CANVAS
        if nbw >= 1e-4 and nbh >= 1e-4:
            remapped.append((cls, nxc, nyc, nbw, nbh))
    return canvas, remapped


def _photometric_jitter(img: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    alpha = float(rng.uniform(0.75, 1.25))
    beta = float(rng.uniform(-22.0, 22.0))
    out = np.clip(img.astype(np.float32) * alpha + beta, 0, 255).astype(np.uint8)
    if rng.random() < 0.28:
        out = cv2.GaussianBlur(out, (3, 3), 0)
    return out


def _copy_positives_as_bbox(split_src: str, split_dst: str) -> tuple[list[Path], int]:
    positives, _ = _collect_split_pairs(split_src)
    img_dst = OUT / split_dst / "images"
    lab_dst = OUT / split_dst / "labels"
    img_dst.mkdir(parents=True, exist_ok=True)
    lab_dst.mkdir(parents=True, exist_ok=True)
    copied: list[Path] = []
    for img_p, lab_p in positives:
        boxes = parse_label_file(lab_p)
        if not boxes:
            continue
        dst_img = img_dst / img_p.name
        shutil.copy2(img_p, dst_img)
        (lab_dst / f"{img_p.stem}.txt").write_text(format_boxes(boxes), encoding="utf-8")
        copied.append(dst_img)
    return copied, len(copied)


def _add_balanced_negatives(
    split_src: str,
    split_dst: str,
    n_pos: int,
    neg_ratio: float,
    synth_pool: list[Path],
    rng: random.Random,
) -> dict[str, int]:
    """Add enough empty backgrounds to reach ~neg_ratio of total split (default ~18%)."""
    target_neg = max(1, int(round(n_pos * neg_ratio / max(1.0 - neg_ratio, 0.05))))
    _, real_empties = _collect_split_pairs(split_src)
    real_imgs = [img_p for img_p, _ in real_empties]
    rng.shuffle(real_imgs)

    img_dst = OUT / split_dst / "images"
    lab_dst = OUT / split_dst / "labels"

    n_synth = min(len(synth_pool), max(0, int(round(target_neg * 0.25))))
    n_real = min(len(real_imgs), max(0, target_neg - n_synth))

    for p in real_imgs[:n_real]:
        shutil.copy2(p, img_dst / p.name)
        (lab_dst / f"{p.stem}.txt").write_text("", encoding="utf-8")

    for p in synth_pool[:n_synth]:
        shutil.copy2(p, img_dst / f"neg_{p.name}")
        (lab_dst / f"neg_{p.stem}.txt").write_text("", encoding="utf-8")

    return {"real_empty": n_real, "synth_neg": n_synth, "total_neg": n_real + n_synth}


def _generate_train_augs(pos_imgs: list[Path], synth_bgs: list[Path]) -> dict[str, int]:
    """Generate clean zoomed-out head-ROI copies + close-up flip/jitter copies."""
    img_dir = OUT / "train" / "images"
    lab_dir = OUT / "train" / "labels"
    rng = np.random.default_rng(2026)

    bg_cache: list[np.ndarray] = []
    for p in synth_bgs[:80]:
        im = cv2.imread(str(p))
        if im is not None:
            bg_cache.append(im)

    zoom_count = 0
    closeup_count = 0

    for idx, img_p in enumerate(pos_imgs):
        img = cv2.imread(str(img_p))
        if img is None:
            continue
        boxes = parse_label_file(lab_dir / f"{img_p.stem}.txt")
        if not boxes:
            continue

        # 1. Zoom-out head-ROI simulation (every positive train image)
        b_zoom = boxes
        src_zoom = img
        if rng.random() < 0.5:
            src_zoom = cv2.flip(src_zoom, 1)
            b_zoom = flip_boxes_h(b_zoom)
        bg = bg_cache[int(rng.integers(0, len(bg_cache)))] if bg_cache and rng.random() < 0.7 else None
        z_img, z_boxes = _feathered_zoom_out(src_zoom, b_zoom, bg, rng)
        z_img = _photometric_jitter(z_img, rng)
        if z_boxes:
            stem = f"zoom_{idx:04d}_{img_p.stem[:32]}"
            cv2.imwrite(str(img_dir / f"{stem}.jpg"), z_img, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
            (lab_dir / f"{stem}.txt").write_text(format_boxes(z_boxes), encoding="utf-8")
            zoom_count += 1

        # 2. Clean close-up jitter + proper 5-col flip (~50% of train positives)
        if idx % 2 == 0:
            c_img = cv2.flip(img, 1)
            c_boxes = flip_boxes_h(boxes)
            c_img = _photometric_jitter(c_img, rng)
            stem = f"flip_{idx:04d}_{img_p.stem[:32]}"
            cv2.imwrite(str(img_dir / f"{stem}.jpg"), c_img, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
            (lab_dir / f"{stem}.txt").write_text(format_boxes(c_boxes), encoding="utf-8")
            closeup_count += 1

    return {"zoom_out_head_rois": zoom_count, "closeup_flip_jitters": closeup_count}


def verify_dataset(root: Path) -> dict[str, dict[str, int]]:
    """Sanity-check that every label is empty or valid 5-col floats in [0, 1]."""
    stats: dict[str, dict[str, int]] = {}
    for split in ("train", "valid", "test"):
        img_dir = root / split / "images"
        lab_dir = root / split / "labels"
        imgs = [p for p in img_dir.glob("*") if p.suffix.lower() in IMG_EXTS]
        pos = empty = boxes_total = 0
        for img_p in imgs:
            lab_p = lab_dir / f"{img_p.stem}.txt"
            assert lab_p.exists(), f"Missing label for {img_p}"
            lines = [ln.strip() for ln in lab_p.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if not lines:
                empty += 1
                continue
            pos += 1
            for ln in lines:
                parts = ln.split()
                assert len(parts) == 5, f"Non-5-col label in {lab_p}: {ln}"
                xc, yc, bw, bh = (float(v) for v in parts[1:5])
                assert 0.0 <= xc <= 1.0 and 0.0 <= yc <= 1.0, f"Center OOB in {lab_p}: {ln}"
                assert 0.0 < bw <= 1.0 and 0.0 < bh <= 1.0, f"Size OOB in {lab_p}: {ln}"
                boxes_total += 1
        stats[split] = {"images": len(imgs), "positive": pos, "empty": empty, "boxes": boxes_total}
    return stats


def write_data_yaml() -> None:
    yaml = f"""# merged_v2 — clean polygon->bbox Roboflow + zoomed-out head ROIs + ~18% negatives
path: {OUT.as_posix()}
train: train/images
val: valid/images
test: test/images

nc: 1
names: ['dog-nose']
"""
    (OUT / "data.yaml").write_text(yaml, encoding="utf-8")


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)

    train_pos, n_train_base = _copy_positives_as_bbox("train", "train")
    _, n_val_base = _copy_positives_as_bbox("valid", "valid")
    _, n_test_base = _copy_positives_as_bbox("test", "test")

    synth_all = sorted(NEG.glob("*.jpg")) if NEG.exists() else []
    rng = random.Random(42)
    rng.shuffle(synth_all)
    cut = int(len(synth_all) * 0.85)
    synth_train, synth_val = synth_all[:cut], synth_all[cut:]

    augs = _generate_train_augs(train_pos, synth_train)
    n_train_pos_total = n_train_base + augs["zoom_out_head_rois"] + augs["closeup_flip_jitters"]

    neg_train = _add_balanced_negatives("train", "train", n_train_pos_total, 0.18, synth_train, rng)
    neg_val = _add_balanced_negatives("valid", "valid", n_val_base, 0.18, synth_val, rng)
    neg_test = _add_balanced_negatives("test", "test", n_test_base, 0.18, [], rng)

    write_data_yaml()
    verified = verify_dataset(OUT)
    summary = {
        "source": str(SRC),
        "output": str(OUT),
        "base_positives": {"train": n_train_base, "valid": n_val_base, "test": n_test_base},
        "train_augmentations": augs,
        "negatives": {"train": neg_train, "valid": neg_val, "test": neg_test},
        "verified_counts": verified,
    }
    MANIFEST.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
