"""Unit tests for ml/training/build_merged_detector_v2.py polygon/flip/zoom math."""

import importlib.util
from pathlib import Path

import numpy as np

_SPEC = importlib.util.spec_from_file_location(
    "build_merged_detector_v2",
    Path(__file__).resolve().parents[2] / "ml" / "training" / "build_merged_detector_v2.py",
)
assert _SPEC and _SPEC.loader
b2 = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(b2)


def test_polygon_to_bbox_converts_segmentation_and_flips_cleanly():
    poly = ["0", "0.2", "0.3", "0.6", "0.3", "0.6", "0.7", "0.2", "0.7"]
    box = b2.polygon_to_bbox(poly)
    assert box is not None
    cls, xc, yc, bw, bh = box
    assert cls == "0"
    assert abs(xc - 0.4) < 1e-6
    assert abs(yc - 0.5) < 1e-6
    assert abs(bw - 0.4) < 1e-6
    assert abs(bh - 0.4) < 1e-6

    flipped = b2.flip_boxes_h([box])
    assert abs(flipped[0][1] - 0.6) < 1e-6
    assert abs(flipped[0][3] - 0.4) < 1e-6


def test_feathered_zoom_out_shrinks_box_and_keeps_bounds():
    img = np.full((640, 640, 3), 100, dtype=np.uint8)
    boxes = [("0", 0.5, 0.5, 0.4, 0.4)]  # area = 0.16
    rng = np.random.default_rng(1)
    z_img, z_boxes = b2._feathered_zoom_out(img, boxes, bg=None, rng=rng)
    assert z_img.shape == (640, 640, 3)
    assert len(z_boxes) == 1
    _cls, xc, yc, bw, bh = z_boxes[0]
    assert 0.0 < xc < 1.0 and 0.0 < yc < 1.0
    assert 0.01 < bw * bh < 0.08
