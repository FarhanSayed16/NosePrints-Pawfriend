"""G1 heuristics + capture gate tests (synthetic fixtures)."""

from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
import pytest
from fastapi import HTTPException

from app.schemas import QualityCheckResult
from app.routers.noseprints import router as noseprints_router
from app.services.capture_pipeline import prepare_nose_scan
from app.services.nose_detector import DetectionResult
from app.services.nose_heuristics import assess_nose_crop_heuristics, nose_likeness
from tests.fixtures_gen import ensure_fixtures


@pytest.fixture(scope="module")
def fixtures():
    return ensure_fixtures()


def _bgr_from_bytes(data: bytes) -> np.ndarray:
    arr = np.frombuffer(data, np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    assert img is not None
    return img


def test_keyboard_fails_heuristics(fixtures):
    img = _bgr_from_bytes(fixtures["keyboard"].read_bytes())
    result = assess_nose_crop_heuristics(img, pre_cropped=True)
    assert result.passed is False
    joined = " ".join(result.issues).lower()
    assert "keyboard" in joined or "grid" in joined or "edges" in joined


def test_blank_wall_fails_likeness(fixtures):
    img = _bgr_from_bytes(fixtures["blank_wall"].read_bytes())
    result = assess_nose_crop_heuristics(img, pre_cropped=True)
    assert result.passed is False
    joined = " ".join(result.issues).lower()
    assert "blank" in joined or "flat" in joined or "leather" in joined or "look like" in joined


def test_nose_like_passes_heuristics(fixtures):
    img = _bgr_from_bytes(fixtures["nose_like"].read_bytes())
    result = assess_nose_crop_heuristics(img, pre_cropped=True)
    assert result.passed is True, result.issues
    assert nose_likeness(img) >= 0.36


def test_pink_nose_like_passes_leather_center():
    """Pink leather is often brighter in the center — must not fail dark-center-only."""
    size = 160
    img = np.full((size, size, 3), (95, 105, 115), dtype=np.uint8)  # muzzle-ish border
    # Mild pink/brown leather (BGR) — not neon fabric dye
    cv2.ellipse(img, (80, 80), (45, 40), 0, 0, 360, (115, 125, 165), -1)
    rng = np.random.default_rng(3)
    noise = rng.integers(0, 10, img.shape, dtype=np.uint8)
    img = cv2.add(img, noise // 2)
    result = assess_nose_crop_heuristics(img, pre_cropped=True)
    assert result.passed is True, result.issues


def test_fabric_pattern_fails_heuristics(fixtures):
    img = _bgr_from_bytes(fixtures["fabric"].read_bytes())
    result = assess_nose_crop_heuristics(img, pre_cropped=True)
    assert result.passed is False
    joined = " ".join(result.issues).lower()
    assert (
        "colour" in joined
        or "color" in joined
        or "fabric" in joined
        or "leather" in joined
        or "colours" in joined
    )


def test_fur_like_fails_dark_center(fixtures):
    img = _bgr_from_bytes(fixtures["fur_like"].read_bytes())
    result = assess_nose_crop_heuristics(img, pre_cropped=True)
    assert result.passed is False
    joined = " ".join(result.issues).lower()
    assert "darker" in joined or "fur" in joined or "leather" in joined or "look like" in joined


def test_extreme_aspect_rejected():
    wide = np.full((40, 200, 3), 60, dtype=np.uint8)
    result = assess_nose_crop_heuristics(wide, pre_cropped=True)
    assert result.passed is False
    assert any("aspect" in i.lower() for i in result.issues)


def test_scene_rejects_near_full_bbox_fraction():
    crop = np.full((200, 200, 3), 60, dtype=np.uint8)
    result = assess_nose_crop_heuristics(
        crop,
        bbox=(0, 0, 200, 200),
        frame_w=200,
        frame_h=200,
        pre_cropped=False,
    )
    assert result.passed is False
    joined = " ".join(result.issues).lower()
    assert "whole" in joined or "entire" in joined or "almost" in joined


def test_pre_cropped_allows_large_bbox_fraction():
    """Client crop canvas is the nose — large bbox fraction is OK (heuristics still apply)."""
    # Nose-like dark ellipse so likeness/edges can pass
    crop = np.full((120, 120, 3), 140, dtype=np.uint8)
    cv2.ellipse(crop, (60, 60), (40, 35), 0, 0, 360, (25, 22, 20), -1)
    result = assess_nose_crop_heuristics(
        crop,
        bbox=(5, 5, 115, 115),
        frame_w=120,
        frame_h=120,
        pre_cropped=True,
    )
    assert result.passed is True, result.issues
    assert result.scores.get("bbox_crop_fraction", 0) >= 0.12


def _ok_quality():
    return QualityCheckResult(
        passed=True,
        sharpness_score=200.0,
        brightness_score=90.0,
        nose_coverage=0.25,
        issues=[],
    )


def test_prepare_rejects_keyboard_via_heuristics_even_if_yolo_fires(fixtures):
    """G1.3: shared prepare_nose_scan blocks junk before embed/match."""
    data = fixtures["keyboard"].read_bytes()
    img = _bgr_from_bytes(data)
    h, w = img.shape[:2]
    # Mid-size box so we exercise heuristics (not the immediate full-frame reject)
    fake = DetectionResult(
        original=img,
        crop=img.copy(),
        bbox=(int(w * 0.2), int(h * 0.2), int(w * 0.8), int(h * 0.8)),
        confidence=0.85,
    )
    with (
        patch("app.services.capture_pipeline.nose_detector") as det,
        patch("app.services.capture_pipeline.assess_crop_quality", return_value=_ok_quality()),
        patch("app.services.capture_pipeline.settings.DETECTOR_MIN_ACCEPT_CONF", 0.40),
        patch("app.services.capture_pipeline.settings.NOSE_REDETECT_ON_CROP", True),
    ):
        det.is_loaded = True
        det.detect.return_value = fake
        with pytest.raises(HTTPException) as exc:
            prepare_nose_scan(data, pre_cropped=True)
        assert exc.value.status_code == 422
        msg = exc.value.detail["message"].lower() if isinstance(exc.value.detail, dict) else str(exc.value.detail).lower()
        assert "nose" in msg or "usable" in msg or "whole" in msg or "keyboard" in msg or "edges" in msg


def test_g0_no_nose_still_rejected_before_heuristics():
    detection = DetectionResult(
        original=np.full((80, 80, 3), 80, dtype=np.uint8),
        crop=None,
        bbox=None,
        confidence=0.0,
    )
    with patch("app.services.capture_pipeline.nose_detector") as det:
        det.is_loaded = True
        det.detect.return_value = detection
        with pytest.raises(HTTPException) as exc:
            prepare_nose_scan(b"x", pre_cropped=True)
        assert exc.value.status_code == 422
        assert "No dog nose" in exc.value.detail["message"]


def test_quality_check_surfaces_specific_issue_before_generic_message():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(noseprints_router, prefix="/api/v1")
    exc = HTTPException(
        status_code=422,
        detail={
            "message": "Generic wrapper headline",
            "issues": ["Nose crop too blurry (sharpness: 12.0, minimum: 38.0)."],
            "scores": {"sharpness": 12.0},
        },
    )
    with patch("app.routers.noseprints.prepare_nose_scan", side_effect=exc):
        res = TestClient(app).post(
            "/api/v1/noseprints/quality-check?pre_cropped=true",
            files={"file": ("crop.jpg", b"jpegbytes", "image/jpeg")},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["passed"] is False
    assert body["issues"][0].startswith("Nose crop too blurry")


def test_calibrated_bounds_allow_shaded_horizontal_and_smooth_leather_crops():
    """Calibrated crop thresholds allow realistic aspect (~2.06), dark shade (~34), and ~25 Laplacian."""
    from app.services.quality import assess_crop_quality

    # Shaded dark horizontal nose leather (aspect ~2.06, dark center, smooth texture)
    img = np.full((90, 185, 3), 58, dtype=np.uint8)
    cv2.ellipse(img, (92, 45), (52, 26), 0, 0, 360, (24, 24, 26), -1)
    cv2.ellipse(img, (72, 42), (10, 8), 0, 0, 360, (8, 8, 10), -1)
    cv2.ellipse(img, (112, 42), (10, 8), 0, 0, 360, (8, 8, 10), -1)
    # Add fine leather pores so Laplacian sits around ~25-45 (not flat)
    rng = np.random.default_rng(7)
    noise = rng.integers(-6, 7, size=(52, 104, 1), dtype=np.int16)
    roi = img[19:71, 40:144].astype(np.int16) + noise
    img[19:71, 40:144] = np.clip(roi, 0, 255).astype(np.uint8)

    q = assess_crop_quality(img, (0, 0, 185, 90), 185, 90, check_coverage=False)
    h = assess_nose_crop_heuristics(img, pre_cropped=True)
    assert q.brightness_score >= 20
    assert q.passed is True, q.issues
    assert 2.0 <= h.scores["aspect_ratio"] <= 2.45
    assert h.passed is True, h.issues


def test_calibrated_bounds_still_reject_pitch_dark_or_bar_aspect():
    from app.services.quality import assess_crop_quality

    pitch_dark = np.full((120, 120, 3), 10, dtype=np.uint8)
    q = assess_crop_quality(pitch_dark, (0, 0, 120, 120), 120, 120, check_coverage=False)
    assert q.passed is False

    bar = np.full((40, 140, 3), 50, dtype=np.uint8)
    h = assess_nose_crop_heuristics(bar, pre_cropped=True)
    assert h.passed is False


def test_pre_cropped_low_conf_yolo_hit_soft_accepts_strong_nose_leather(fixtures):
    """Low-conf angled/closeup YOLO hits (e.g. 0.13) on clear nose leather must soft-accept on pre_cropped=True."""
    data = fixtures["nose_like"].read_bytes()
    img = _bgr_from_bytes(data)
    low_hit = DetectionResult(
        original=img,
        crop=img[40:120, 40:120].copy(),
        bbox=(40, 40, 120, 120),
        confidence=0.13,
    )
    with (
        patch("app.services.capture_pipeline.nose_detector") as det,
        patch("app.services.capture_pipeline.assess_crop_quality", return_value=_ok_quality()),
        patch("app.services.capture_pipeline.settings.DETECTOR_MIN_ACCEPT_CONF", 0.28),
        patch("app.services.capture_pipeline.settings.NOSE_REDETECT_ON_CROP", True),
        patch("app.services.capture_pipeline._redetect_on_crop", return_value=low_hit),
    ):
        det.is_loaded = True
        det.detect.return_value = low_hit
        scan = prepare_nose_scan(data, pre_cropped=True)
        assert scan.crop is not None
        assert scan.confidence >= 0.28


def test_pre_cropped_low_conf_yolo_hit_still_rejects_keyboard_and_wall(fixtures):
    """Even with a low-conf YOLO hit (< 0.28), pre_cropped soft-accept must reject keyboards and blank walls."""
    for key in ("keyboard", "blank_wall"):
        data = fixtures[key].read_bytes()
        img = _bgr_from_bytes(data)
        low_hit = DetectionResult(
            original=img,
            crop=img[10:70, 10:70].copy(),
            bbox=(10, 10, 70, 70),
            confidence=0.14,
        )
        with (
            patch("app.services.capture_pipeline.nose_detector") as det,
            patch("app.services.capture_pipeline.assess_crop_quality", return_value=_ok_quality()),
            patch("app.services.capture_pipeline.settings.DETECTOR_MIN_ACCEPT_CONF", 0.28),
            patch("app.services.capture_pipeline.settings.NOSE_REDETECT_ON_CROP", True),
        ):
            det.is_loaded = True
            det.detect.return_value = low_hit
            with pytest.raises(HTTPException) as exc:
                prepare_nose_scan(data, pre_cropped=True)
            assert exc.value.status_code == 422


def test_tight_textured_black_leather_with_darker_nostril_edges_passes():
    """Tight black-nose crops whose outer edges include dark nostrils must still pass dark_center."""
    crop = np.full((120, 140, 3), 24, dtype=np.uint8)
    rng = np.random.default_rng(42)
    pores = rng.integers(-14, 15, size=(120, 140, 1), dtype=np.int16)
    crop = np.clip(crop.astype(np.int16) + pores + 24, 0, 255).astype(np.uint8)
    cv2.ellipse(crop, (35, 60), (14, 10), 0, 0, 360, (10, 10, 12), -1)
    cv2.ellipse(crop, (105, 60), (14, 10), 0, 0, 360, (10, 10, 12), -1)
    h = assess_nose_crop_heuristics(crop, pre_cropped=True)
    assert h.scores["dark_center"] >= 0.40
    assert h.passed is True, h.issues


def test_dark_shadow_rgb_tint_does_not_trigger_hue_spread_on_dog_nose():
    """Near-monochrome dog noses with minor blue/warm shadow noise must not fail hue_spread."""
    crop = np.full((120, 120, 3), (88, 92, 98), dtype=np.uint8)
    # Dark center leather with subtle shadow color variation (chroma < 25)
    cv2.ellipse(crop, (60, 60), (36, 28), 0, 0, 360, (30, 36, 42), -1)
    crop[45:75, 45:60] = (46, 38, 34)
    crop[45:75, 60:75] = (34, 42, 50)
    rng = np.random.default_rng(9)
    crop = np.clip(crop.astype(np.int16) + rng.integers(-6, 7, size=crop.shape), 0, 255).astype(np.uint8)
    h = assess_nose_crop_heuristics(crop, pre_cropped=True)
    assert h.scores["hue_spread_deg"] <= 48.0
    assert h.passed is True, h.issues


def test_adversarial_asphalt_bag_screen_fail_heuristics(fixtures):
    """Expanded junk: asphalt, smooth black bag, bright UI screen must not look like nose leather."""
    for key in ("asphalt", "black_bag", "screen_ui"):
        img = _bgr_from_bytes(fixtures[key].read_bytes())
        result = assess_nose_crop_heuristics(img, pre_cropped=True)
        assert result.passed is False, f"{key} unexpectedly passed: {result.scores}"


def test_soft_accept_rejects_adversarial_junk_on_yolo_miss(fixtures):
    """pre_cropped soft-accept must not promote asphalt/bag/screen when YOLO misses."""
    for key in ("asphalt", "black_bag", "screen_ui", "keyboard"):
        data = fixtures[key].read_bytes()
        img = _bgr_from_bytes(data)
        miss = DetectionResult(original=img, crop=None, bbox=None, confidence=0.0)
        with patch("app.services.capture_pipeline.nose_detector") as det:
            det.is_loaded = True
            det.detect.return_value = miss
            with pytest.raises(HTTPException) as exc:
                prepare_nose_scan(data, pre_cropped=True)
            assert exc.value.status_code == 422
