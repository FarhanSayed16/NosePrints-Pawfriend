"""Tests for aspect-aware head_roi, close-up fallback, and wide-dog assist bounds."""

from unittest.mock import MagicMock, patch

import cv2
import numpy as np

from app.services.dog_detector import DogBox, DogDetector
from app.services.nose_detector import NoseDetector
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
