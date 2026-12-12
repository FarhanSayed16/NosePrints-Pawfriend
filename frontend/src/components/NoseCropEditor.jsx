import { useEffect, useRef, useState } from "react";
import { toJpegFile } from "../utils/imageFile";
import "./NoseCropEditor.css";

const MIN_NORM = 0.05;
const MIN_PX_SOFT = 72;
const CORNER_HANDLES = ["nw", "ne", "se", "sw"];
const NUDGE = 0.018;

function defaultBox() {
  return { x1: 0.36, y1: 0.30, x2: 0.64, y2: 0.58 };
}

function clampBox(next) {
  const x1 = Math.min(Math.max(0, next.x1), 1 - MIN_NORM);
  const y1 = Math.min(Math.max(0, next.y1), 1 - MIN_NORM);
  const x2 = Math.max(Math.min(1, next.x2), x1 + MIN_NORM);
  const y2 = Math.max(Math.min(1, next.y2), y1 + MIN_NORM);
  return { x1, y1, x2, y2 };
}

export default function NoseCropEditor({
  imageUrl,
  initialBox,
  message,
  errorMessage = "",
  busy = false,
  onConfirm,
  onCancel,
  onBoxChange,
}) {
  const imgRef = useRef(null);
  const frameRef = useRef(null);
  const [box, setBox] = useState(initialBox || defaultBox());
  const [preview, setPreview] = useState(null);
  const [warn, setWarn] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [showNudge, setShowNudge] = useState(false);
  const dragRef = useRef(null);
  const pinchRef = useRef(null);
  const previewTimer = useRef(null);
  const boxRef = useRef(box);
  boxRef.current = box;

  const isBusy = confirming || busy;
  const found = Boolean(message && /nose found/i.test(message));
  const boxFrac =
    Math.max(0, box.x2 - box.x1) * Math.max(0, box.y2 - box.y1);
  const needsTighten = boxFrac > 0.25;

  useEffect(() => {
    setBox(initialBox || defaultBox());
  }, [initialBox, imageUrl]);

  const clientToNorm = (clientX, clientY) => {
    const frame = frameRef.current;
    const rect = frame.getBoundingClientRect();
    return {
      x: (clientX - rect.left) / Math.max(rect.width, 1),
      y: (clientY - rect.top) / Math.max(rect.height, 1),
    };
  };

  const applyHandle = (orig, handle, dx, dy) => {
    const next = { ...orig };
    if (handle === "move") {
      const w = orig.x2 - orig.x1;
      const h = orig.y2 - orig.y1;
      let x1 = orig.x1 + dx;
      let y1 = orig.y1 + dy;
      x1 = Math.min(Math.max(0, x1), 1 - w);
      y1 = Math.min(Math.max(0, y1), 1 - h);
      return { x1, y1, x2: x1 + w, y2: y1 + h };
    }
    if (handle.includes("w")) next.x1 = orig.x1 + dx;
    if (handle.includes("e")) next.x2 = orig.x2 + dx;
    if (handle.includes("n")) next.y1 = orig.y1 + dy;
    if (handle.includes("s")) next.y2 = orig.y2 + dy;
    return clampBox(next);
  };

  const startPointerSession = (event, handle, startBox) => {
    const p = clientToNorm(event.clientX, event.clientY);
    dragRef.current = { handle, start: p, orig: { ...startBox } };
    onBoxChange?.();

    const onMove = (ev) => {
      if (!dragRef.current) return;
      const cur = clientToNorm(ev.clientX, ev.clientY);
      const { handle: h, start, orig } = dragRef.current;
      setBox(applyHandle(orig, h, cur.x - start.x, cur.y - start.y));
    };
    const onUp = () => {
      dragRef.current = null;
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onUp);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onUp);
  };

  const beginDrag = (event, handle) => {
    event.preventDefault();
    event.stopPropagation();
    event.currentTarget.setPointerCapture?.(event.pointerId);
    startPointerSession(event, handle, boxRef.current);
  };

  const scaleBox = (factor) => {
    onBoxChange?.();
    setBox((current) => {
      const cx = (current.x1 + current.x2) / 2;
      const cy = (current.y1 + current.y2) / 2;
      const w = Math.max(MIN_NORM, (current.x2 - current.x1) * factor);
      const h = Math.max(MIN_NORM, (current.y2 - current.y1) * factor);
      return clampBox({
        x1: cx - w / 2,
        y1: cy - h / 2,
        x2: cx + w / 2,
        y2: cy + h / 2,
      });
    });
  };

  const nudge = (dx, dy) => {
    onBoxChange?.();
    setBox((current) => applyHandle(current, "move", dx, dy));
  };

  useEffect(() => {
    const frame = frameRef.current;
    if (!frame) return undefined;

    const distance = (t1, t2) => Math.hypot(t1.clientX - t2.clientX, t1.clientY - t2.clientY);

    const onTouchStart = (ev) => {
      if (ev.touches.length === 2) {
        pinchRef.current = {
          startDist: distance(ev.touches[0], ev.touches[1]),
          orig: { ...boxRef.current },
        };
      }
    };
    const onTouchMove = (ev) => {
      if (ev.touches.length !== 2 || !pinchRef.current) return;
      ev.preventDefault();
      const dist = distance(ev.touches[0], ev.touches[1]);
      const factor = dist / Math.max(pinchRef.current.startDist, 1);
      const orig = pinchRef.current.orig;
      const cx = (orig.x1 + orig.x2) / 2;
      const cy = (orig.y1 + orig.y2) / 2;
      const w = Math.max(MIN_NORM, (orig.x2 - orig.x1) * factor);
      const h = Math.max(MIN_NORM, (orig.y2 - orig.y1) * factor);
      setBox(
        clampBox({
          x1: cx - w / 2,
          y1: cy - h / 2,
          x2: cx + w / 2,
          y2: cy + h / 2,
        }),
      );
    };
    const onTouchEnd = () => {
      pinchRef.current = null;
    };

    frame.addEventListener("touchstart", onTouchStart, { passive: true });
    frame.addEventListener("touchmove", onTouchMove, { passive: false });
    frame.addEventListener("touchend", onTouchEnd);
    frame.addEventListener("touchcancel", onTouchEnd);
    return () => {
      frame.removeEventListener("touchstart", onTouchStart);
      frame.removeEventListener("touchmove", onTouchMove);
      frame.removeEventListener("touchend", onTouchEnd);
      frame.removeEventListener("touchcancel", onTouchEnd);
    };
  }, []);

  useEffect(() => {
    if (previewTimer.current) clearTimeout(previewTimer.current);
    previewTimer.current = setTimeout(() => {
      const img = imgRef.current;
      if (!img || !img.naturalWidth) return;
      const canvas = document.createElement("canvas");
      const sx = box.x1 * img.naturalWidth;
      const sy = box.y1 * img.naturalHeight;
      const sw = (box.x2 - box.x1) * img.naturalWidth;
      const sh = (box.y2 - box.y1) * img.naturalHeight;
      canvas.width = 120;
      canvas.height = 120;
      const ctx = canvas.getContext("2d");
      ctx.drawImage(img, sx, sy, sw, sh, 0, 0, 120, 120);
      setPreview(canvas.toDataURL("image/jpeg", 0.72));
      const fracW = sw / img.naturalWidth;
      const fracH = sh / img.naturalHeight;
      if (Math.min(sw, sh) < MIN_PX_SOFT) {
        setWarn("Box is small — drag corners outward or tap + so the nose fills the circle.");
      } else if (fracW > 0.56 || fracH > 0.56) {
        setWarn(
          "Box is too wide — tap Tighten, or tap directly on the nose to frame only leather.",
        );
      } else if (fracW > 0.40 || fracH > 0.40) {
        setWarn("Tighten slightly so mostly wet nose leather fills the circle (not ears or fur).");
      } else {
        setWarn("");
      }
    }, 80);
    return () => clearTimeout(previewTimer.current);
  }, [box, imageUrl]);

  const confirm = async () => {
    if (isBusy) return;
    const fracW = Math.max(0, box.x2 - box.x1);
    const fracH = Math.max(0, box.y2 - box.y1);
    // Soft block only when box spans most of the scene (e.g. whole dog/room).
    if (fracW > 0.56 || fracH > 0.56 || fracW * fracH > 0.28) {
      setWarn(
        "Box still covers too much of the photo — tap Tighten or pinch around ONLY the nose leather.",
      );
      return;
    }
    setConfirming(true);
    try {
      const img = imgRef.current;
      const canvas = document.createElement("canvas");
      const sx = box.x1 * img.naturalWidth;
      const sy = box.y1 * img.naturalHeight;
      const sw = (box.x2 - box.x1) * img.naturalWidth;
      const sh = (box.y2 - box.y1) * img.naturalHeight;
      canvas.width = Math.max(1, Math.round(sw));
      canvas.height = Math.max(1, Math.round(sh));
      const ctx = canvas.getContext("2d");
      ctx.drawImage(img, sx, sy, sw, sh, 0, 0, canvas.width, canvas.height);
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.92));
      const file = await toJpegFile(blob, "nose-crop.jpg", { quality: 0.92 });
      await onConfirm(file);
    } catch {
      setWarn("Could not create crop — try again.");
    } finally {
      setConfirming(false);
    }
  };

  const style = {
    left: `${box.x1 * 100}%`,
    top: `${box.y1 * 100}%`,
    width: `${(box.x2 - box.x1) * 100}%`,
    height: `${(box.y2 - box.y1) * 100}%`,
  };

  const dim = {
    top: { left: 0, top: 0, right: 0, height: `${box.y1 * 100}%` },
    bottom: { left: 0, top: `${box.y2 * 100}%`, right: 0, bottom: 0 },
    left: { left: 0, top: `${box.y1 * 100}%`, width: `${box.x1 * 100}%`, height: `${(box.y2 - box.y1) * 100}%` },
    right: { left: `${box.x2 * 100}%`, top: `${box.y1 * 100}%`, right: 0, height: `${(box.y2 - box.y1) * 100}%` },
  };

  return (
    <div className="crop-editor">
      <div className={`crop-banner ${found ? "ok" : "assist"}`}>
        <strong>{found ? "Nose found — adjust box around nose leather" : "Position the box over the nose"}</strong>
        <span>
          Drag inside the box to move it, or drag the 4 corners / pinch to frame ONLY the nose leather.
        </span>
      </div>

      {errorMessage && (
        <div className="crop-error-card" role="alert">
          <strong>Could not use that crop</strong>
          <span>{errorMessage}</span>
        </div>
      )}

      <div className="crop-stage">
        <div className="crop-frame" ref={frameRef}>
          <img
            ref={imgRef}
            src={imageUrl}
            alt="Uploaded dog"
            draggable={false}
            onLoad={() => setBox((current) => ({ ...current }))}
          />
          <div className="crop-dim" style={dim.top} />
          <div className="crop-dim" style={dim.bottom} />
          <div className="crop-dim" style={dim.left} />
          <div className="crop-dim" style={dim.right} />
          <div className="crop-box" style={style} onPointerDown={(e) => beginDrag(e, "move")}>
            <span className="crop-inner-circle" aria-hidden />
            <span className="crop-crosshair" aria-hidden />
            {CORNER_HANDLES.map((h) => (
              <span key={h} className={`crop-handle ${h}`} onPointerDown={(e) => beginDrag(e, h)} />
            ))}
          </div>
        </div>
      </div>

      <div className="crop-controls">
        <div className="crop-preview-card">
          {preview ? <img src={preview} alt="" /> : <span className="crop-preview-empty">…</span>}
          <small>Crop</small>
        </div>

        <div className="crop-tools">
          <div className="crop-tool-row" role="group" aria-label="Resize">
            <button className="crop-tool" type="button" onClick={() => scaleBox(0.8)} title="Smaller" disabled={isBusy}>
              −
            </button>
            <button className="crop-tool" type="button" onClick={() => scaleBox(1.25)} title="Larger" disabled={isBusy}>
              +
            </button>
            <button
              className={`crop-tool accent${needsTighten ? " pulse" : ""}`}
              type="button"
              onClick={() => scaleBox(0.68)}
              title="Shrink box onto nose leather"
              disabled={isBusy}
            >
              Tighten
            </button>
            <button
              className="crop-tool"
              type="button"
              onClick={() => {
                onBoxChange?.();
                setBox(initialBox || defaultBox());
              }}
              disabled={isBusy}
            >
              Reset
            </button>
          </div>

          <div className="crop-move-block">
            <button
              type="button"
              className="crop-nudge-toggle"
              onClick={() => setShowNudge((v) => !v)}
              disabled={isBusy}
            >
              {showNudge ? "Hide nudge" : "Nudge box"}
            </button>
            {showNudge && (
            <div className="crop-dpad" role="group" aria-label="Move crop box">
              <button className="crop-dpad-btn up" type="button" onClick={() => nudge(0, -NUDGE)} aria-label="Move up" disabled={isBusy}>
                ↑
              </button>
              <button className="crop-dpad-btn left" type="button" onClick={() => nudge(-NUDGE, 0)} aria-label="Move left" disabled={isBusy}>
                ←
              </button>
              <button className="crop-dpad-btn center" type="button" disabled aria-hidden>
                ·
              </button>
              <button className="crop-dpad-btn right" type="button" onClick={() => nudge(NUDGE, 0)} aria-label="Move right" disabled={isBusy}>
                →
              </button>
              <button className="crop-dpad-btn down" type="button" onClick={() => nudge(0, NUDGE)} aria-label="Move down" disabled={isBusy}>
                ↓
              </button>
            </div>
            )}
          </div>
        </div>
      </div>

      {warn && <p className="crop-warn">{warn}</p>}
      <p className="crop-hint">
        Drag inside the frame to move it, or drag corners to resize around the nose leather.
      </p>

      <div className="crop-actions">
        <button className="btn btn-outline" type="button" onClick={onCancel} disabled={isBusy}>
          Cancel
        </button>
        <button className="btn btn-primary" type="button" onClick={confirm} disabled={isBusy}>
          {isBusy ? "Checking crop…" : "Use this crop"}
        </button>
      </div>
    </div>
  );
}
