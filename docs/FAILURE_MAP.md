# Phone / adversarial failure map (honest)

Last refresh: 2026-12-11. Soft-accept must not promote junk.

| Capture class | Expected gate | Notes |
|---------------|---------------|--------|
| Tight black leather + pores / nostrils | **pass** | Soft-accept OK if YOLO miss + likeness ≥ 0.48 |
| Shaded / horizontal nostrils | **pass** | Dec aspect + dark_center path |
| Keyboard / remote keys | **fail** | High edge + grid |
| Asphalt / pavement noise | **fail** | Heuristics reject |
| Smooth black bag + zipper/stitches | **fail** | High `grid_regularity` (>0.42) |
| Bright screen / TV UI crop | **fail** | Colorfulness / grid / likeness |
| Human skin / nostril | **fail** | `human_skin` + likeness |
| Blank wall | **fail** | Low Laplacian |

Automated: `pytest backend/tests/test_g1_nose_gate.py`  
Field: expand `ml/data/phone_eval/` with consented phone JPEGs; run `scripts/eval_phone_detect.py`.
