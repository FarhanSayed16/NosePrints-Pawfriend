"""
Lightweight live training monitor served at http://127.0.0.1:8765.
Reads ml/runs/detector/yolov8n-nose-merged-v2/results.csv and the active
background task log every 5 seconds with zero external dependencies.
"""

from __future__ import annotations

import csv
import html
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "ml" / "runs" / "detector" / "yolov8n-nose-merged-v2" / "results.csv"
LOG_PATH = Path(
    r"C:\Users\farha\.gemini\antigravity\brain\3c0077ab-f56f-4082-b33c-cc0b1a33fbec\.system_generated\tasks\task-290.log"
)
TOTAL_EPOCHS = 65
BATCH_RE = re.compile(r"(\d+)/(\d+)\s+([0-9.]+G).*?(\d+)%\s+.*?(\d+/\d+)\s+.*?(\d+:\d+|\d+(?:\.\d+)?s)<(\d+:\d+|\d+(?:\.\d+)?s)")


def parse_progress() -> dict:
    rows: list[dict[str, float]] = []
    if CSV_PATH.exists():
        with CSV_PATH.open(encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                clean = {k.strip(): float(v.strip()) for k, v in r.items() if k and v.strip()}
                if "epoch" in clean:
                    rows.append(clean)

    live_line = ""
    if LOG_PATH.exists():
        txt = LOG_PATH.read_text(encoding="utf-8", errors="ignore")
        lines = [ln.strip() for ln in txt.replace("\r", "\n").splitlines() if ln.strip()]
        for ln in reversed(lines):
            if "/65" in ln or "Export" in ln or "ONNX" in ln or "Best weights" in ln:
                live_line = ln
                break
        if not live_line and lines:
            live_line = lines[-1]

    done = int(rows[-1]["epoch"]) if rows else 0
    elapsed_s = float(rows[-1]["time"]) if rows else 0.0
    avg_epoch_s = (elapsed_s / done) if done else 0.0
    recent = []
    if len(rows) >= 2:
        recent = [rows[i]["time"] - rows[i - 1]["time"] for i in range(max(1, len(rows) - 3), len(rows))]
    recent_avg_s = sum(recent) / len(recent) if recent else avg_epoch_s

    frac_cur = 0.0
    m = BATCH_RE.search(live_line)
    if m:
        frac_cur = float(m.group(4)) / 100.0

    completed = min(float(TOTAL_EPOCHS), done + (frac_cur if done < TOTAL_EPOCHS else 0.0))
    rem_epochs = max(0.0, TOTAL_EPOCHS - completed)
    eta_avg_min = (rem_epochs * avg_epoch_s) / 60.0
    eta_recent_min = (rem_epochs * recent_avg_s) / 60.0
    best_map50 = max((r.get("metrics/mAP50(B)", 0.0) for r in rows), default=0.0)
    best_ep = max(rows, key=lambda r: r.get("metrics/mAP50(B)", 0.0))["epoch"] if rows else 0

    return {
        "done_epochs": done,
        "total_epochs": TOTAL_EPOCHS,
        "pct": round(100.0 * completed / TOTAL_EPOCHS, 1),
        "elapsed_min": round(elapsed_s / 60.0, 1),
        "avg_epoch_s": round(avg_epoch_s, 1),
        "recent_epoch_s": round(recent_avg_s, 1),
        "eta_avg_min": round(eta_avg_min, 1),
        "eta_recent_min": round(eta_recent_min, 1),
        "best_map50": round(best_map50, 4),
        "best_epoch": int(best_ep),
        "live_line": live_line,
        "rows": rows,
    }


PAGE_HTML = """<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>NosePrints merged_v2 Live Training</title>
  <style>
    body { font-family: system-ui, sans-serif; background: #0f172a; color: #e2e8f0; margin: 24px; }
    .wrap { max-width: 880px; margin: auto; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin: 16px 0; }
    .card { background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 14px; }
    .lbl { font-size: 12px; color: #94a3b8; }
    .val { font-size: 22px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }
    .bar { height: 14px; background: #1e293b; border-radius: 999px; overflow: hidden; border: 1px solid #334155; }
    .fill { height: 100%; background: #1b8cbe; transition: width .3s; }
    pre { background: #020617; padding: 12px; border-radius: 8px; overflow-x: auto; font-size: 12px; color: #7dd3fc; }
    table { width: 100%; border-collapse: collapse; margin-top: 14px; font-size: 13px; }
    th, td { padding: 6px 10px; border-bottom: 1px solid #334155; text-align: right; font-variant-numeric: tabular-nums; }
    th:first-child, td:first-child { text-align: left; }
  </style>
</head>
<body>
<div class="wrap">
  <h2>NosePrints Detector Training — yolov8n-nose-merged-v2</h2>
  <p style="color:#94a3b8;font-size:13px">Auto-refreshes every 5 seconds · Baseline v1 best mAP50 = 0.5406</p>
  <div class="bar"><div id="fill" class="fill" style="width:0%"></div></div>
  <div class="grid">
    <div class="card"><div class="lbl">Progress</div><div id="prog" class="val">-</div></div>
    <div class="card"><div class="lbl">ETA (Avg / Recent)</div><div id="eta" class="val">-</div></div>
    <div class="card"><div class="lbl">Best mAP50</div><div id="map" class="val" style="color:#4ade80">-</div></div>
    <div class="card"><div class="lbl">Elapsed</div><div id="elap" class="val">-</div></div>
  </div>
  <pre id="live">Loading...</pre>
  <svg id="svg" viewBox="0 0 840 220" style="width:100%;background:#1e293b;border-radius:10px;border:1px solid #334155"></svg>
  <table><thead><tr><th>Epoch</th><th>Time(s)</th><th>mAP50</th><th>mAP50-95</th><th>Precision</th><th>Recall</th><th>Val Box</th></tr></thead><tbody id="tb"></tbody></table>
</div>
<script>
async function refresh() {
  const res = await fetch('/api/progress');
  const d = await res.json();
  document.getElementById('fill').style.width = d.pct + '%';
  document.getElementById('prog').textContent = `${d.done_epochs}/${d.total_epochs} (${d.pct}%)`;
  document.getElementById('eta').textContent = `${Math.round(d.eta_avg_min)}m / ${Math.round(d.eta_recent_min)}m`;
  document.getElementById('map').textContent = `${d.best_map50} (E${d.best_epoch})`;
  document.getElementById('elap').textContent = `${d.elapsed_min} min`;
  document.getElementById('live').textContent = d.live_line || 'Waiting...';
  const rows = d.rows || [];
  document.getElementById('tb').innerHTML = [...rows].reverse().slice(0, 15).map(r =>
    `<tr><td>${r.epoch}</td><td>${r.time.toFixed(0)}</td><td>${(r['metrics/mAP50(B)']||0).toFixed(4)}</td><td>${(r['metrics/mAP50-95(B)']||0).toFixed(4)}</td><td>${(r['metrics/precision(B)']||0).toFixed(3)}</td><td>${(r['metrics/recall(B)']||0).toFixed(3)}</td><td>${(r['val/box_loss']||0).toFixed(3)}</td></tr>`
  ).join('');
  const svg = document.getElementById('svg');
  if (!rows.length) return;
  const W=840, H=220, L=48, R=18, T=20, B=26, pw=W-L-R, ph=H-T-B;
  const maxE = Math.max(rows.length, 10);
  const x = e => L + ((e - 1) / Math.max(1, maxE - 1)) * pw;
  const y = v => T + (1 - Math.min(0.85, Math.max(0, v)) / 0.85) * ph;
  let h = `<line x1="${L}" y1="${y(0.5406)}" x2="${W-R}" y2="${y(0.5406)}" stroke="#f59e0b" stroke-dasharray="5 5"/>` +
          `<text x="${L-6}" y="${y(0.5406)+4}" text-anchor="end" fill="#f59e0b" font-size="11">v1</text>`;
  [0, 0.2, 0.4, 0.6, 0.8].forEach(t => {
    h += `<line x1="${L}" y1="${y(t)}" x2="${W-R}" y2="${y(t)}" stroke="#334155"/><text x="${L-6}" y="${y(t)+4}" text-anchor="end" fill="#94a3b8" font-size="11">${t.toFixed(1)}</text>`;
  });
  const poly = (k, col) => `<polyline fill="none" stroke="${col}" stroke-width="2.5" points="` +
    rows.map(r => `${x(r.epoch).toFixed(1)},${y(r[k]||0).toFixed(1)}`).join(' ') + `"/>`;
  h += poly('metrics/mAP50(B)', '#38bdf8') + poly('metrics/mAP50-95(B)', '#4ade80');
  svg.innerHTML = h;
}
refresh();
setInterval(refresh, 5000);
</script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/api/progress":
            body = json.dumps(parse_progress()).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
        else:
            body = PAGE_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        return


def main() -> None:
    if "--once" in __import__("sys").argv:
        print(json.dumps(parse_progress(), indent=2))
        return
    srv = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    print("Live training monitor running at http://127.0.0.1:8765")
    srv.serve_forever()


if __name__ == "__main__":
    main()
