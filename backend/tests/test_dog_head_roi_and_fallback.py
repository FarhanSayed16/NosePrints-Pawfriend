"""Tests for aspect-aware head_roi, close-up fallback, and wide-dog assist bounds."""

from unittest.mock import MagicMock, patch

import cv2
import numpy as np

from app.services.dog_detector import DogBox, DogDetector
from app.services.nose_detector import NoseDetector, _is_plausible_nose_box
from app.services.nose_heuristics import suggest_nose_bbox_norm


def _encode_jpg(img: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


def test_head_roi_clips_tall_standing_dog_and_keeps_curled_wide_dog():
    det = DogDetector()
    # Tall standing portrait: 400w x 800h -> clipped near upper 72%
    tall = DogBox(bbox=(100, 100, 500, 900), confidence=0.9)
    tx1, ty1, tx2, ty2 = det.head_roi(tall, frame_h=1000, frame_w=1000)
    assert ty2 < 900
    assert (ty2 - ty1) >= int((800 * 1.2) * 0.70)

    # Wide/square curled or top-down dog: 600w x 520h -> full padded height preserved
    wide = DogBox(bbox=(200, 100, 800, 620), confidence=0.9)
    wx1, wy1, wx2, wy2 = det.head_roi(wide, frame_h=1000, frame_w=1000)
    assert wy2 >= 620
    assert wx1 <= 200 and wx2 >= 800


def test_closeup_dog_area_allows_full_frame_fallback_but_distant_blocks_it():
    img = np.full((200, 200, 3), 120, dtype=np.uint8)
    raw = _encode_jpg(img)

    # Distant dog (~16% area): Stage-2 miss must NOT trigger full-frame fallback
    distant_dog = DogBox(bbox=(60, 60, 140, 140), confidence=0.8)
    # Close-up dog (~72% area): Stage-2 miss MUST allow full-frame fallback
    closeup_dog = DogBox(bbox=(15, 15, 185, 185), confidence=0.8)

    for dog_hit, expect_full_fallback in ((distant_dog, False), (closeup_dog, True)):
        nd = NoseDetector()
        nd._loaded = True
        calls = []

        def _fake_run(work_img, **kwargs):
            calls.append(work_img.shape[:2])
            if len(calls) == 1:
                return None, 0.0
            return (70, 70, 120, 120), 0.50

        mock_dog = MagicMock()
        mock_dog.is_loaded = True
        mock_dog.detect.return_value = dog_hit
        mock_dog.head_roi.return_value = (10, 10, 150, 150)

        with (
            patch("app.services.dog_detector.dog_detector", mock_dog),
            patch.object(nd, "_run_nose_search", side_effect=_fake_run),
        ):
            res = nd.detect(raw)

        if expect_full_fallback:
            assert len(calls) == 2
            assert res.bbox is not None
        else:
            assert len(calls) == 1
            assert res.bbox is None


def test_wide_dog_assist_finds_nose_in_lower_half():
    # Wide dog box where nose leather sits at ~72% down (curled pose)
    img = np.full((300, 400, 3), 170, dtype=np.uint8)
    cv2.circle(img, (200, 225), 16, (18, 18, 18), -1)
    hint = suggest_nose_bbox_norm(img, dog_bbox=(40, 20, 360, 280))
    assert hint is not None
    cy = (hint["y1"] + hint["y2"]) / 2.0
    assert cy > 0.60


def test_plausible_nose_box_filters_wide_strips_and_qr_grids():
    img = np.full((200, 220, 3), 150, dtype=np.uint8)
    # Normal dark blob nose candidate
    cv2.circle(img, (60, 60), 20, (25, 25, 25), -1)
    # Crisp 3px B/W QR matrix patch (random pattern avoids symmetric Canny cancel)
    rng = np.random.default_rng(7)
    qr = np.kron((rng.integers(0, 2, (16, 16)) * 255).astype(np.uint8), np.ones((3, 3), dtype=np.uint8))
    img[20:68, 130:178] = qr[:, :, None]

    assert _is_plausible_nose_box(img, (35, 35, 85, 85))
    assert not _is_plausible_nose_box(img, (10, 120, 190, 165))  # aspect 4.0 > 2.95
    assert not _is_plausible_nose_box(img, (130, 20, 178, 68))  # QR checkerboard

    # End-to-end _infer candidate fallback: candidate #1 QR (0.9) skipped for nose #2 (0.7)
    nd = NoseDetector()
    nd.input_name = "images"
    nd.input_shape = [1, 3, 200, 220]
    pred = np.zeros((1, 5, 8), dtype=np.float32)
    pred[0, :, 0] = [154.0, 44.0, 48.0, 48.0, 0.90]
    pred[0, :, 1] = [60.0, 60.0, 50.0, 50.0, 0.70]
    nd.session = MagicMock()
    nd.session.run.return_value = [pred]

    bbox, conf = nd._infer(img, 0.25)
    assert bbox is not None and abs(conf - 0.70) < 1e-4
    assert bbox[0] <= 60 <= bbox[2] and bbox[1] <= 60 <= bbox[3]


def test_zoom_windows_check_corners_when_center_misses():
    nd = NoseDetector()
    img = np.zeros((400, 400, 3), dtype=np.uint8)
    calls = []

    def _fake_infer(tile, conf_threshold):
        calls.append(tile.shape[:2])
        # Miss the 9 center tiles, hit on corner tile #10 (top-left quadrant)
        if len(calls) == 10:
            return (10, 10, 50, 50), 0.42
        return None, 0.0

    with patch.object(nd, "_infer", side_effect=_fake_infer):
        bbox, conf = nd._infer_zoom_windows(img, 0.20)
    assert len(calls) == 13
    assert bbox is not None and abs(conf - 0.42) < 1e-4
