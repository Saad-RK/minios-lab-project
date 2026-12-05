"""Zero-dependency local Web UI frontend for MiniOS Lab (M0-M6 + Stretch) using Python stdlib."""

from __future__ import annotations

from contextlib import redirect_stdout
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import subprocess
import sys
import threading

from minios.shell import execute_line

_PLOTS_DIR = Path("results/plots")
_EXEC_LOCK = threading.Lock()

_INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>MiniOS Lab — Interactive Console (M0–M6)</title>
  <style>
    :root { --bg:#0f172a; --panel:#1e293b; --accent:#38bdf8; --text:#e2e8f0; --muted:#94a3b8; --border:#334155; }
    * { box-sizing: border-box; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
    body { margin: 0; background: var(--bg); color: var(--text); padding: 18px; }
    .wrap { max-width: 1240px; margin: 0 auto; display: grid; gap: 14px; }
    header { display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid var(--border); padding-bottom:10px; }
    h1 { margin:0; font-size:1.2rem; color: var(--accent); }
    .grid { display:grid; grid-template-columns: 350px 1fr; gap:14px; align-items:start; }
    .card { background:var(--panel); border:1px solid var(--border); border-radius:8px; padding:12px; }
    .card h2 { margin:0 0 8px 0; font-size:0.95rem; color:var(--accent); }
    .group { margin-bottom:10px; padding-bottom:8px; border-bottom:1px solid var(--border); }
    .group:last-child { border-bottom:none; margin-bottom:0; padding-bottom:0; }
    .group-title { font-size:0.78rem; color:var(--muted); margin:0 0 6px 0; text-transform:uppercase; letter-spacing:0.04em; display:flex; justify-content:space-between; align-items:center; }
    .btns { display:flex; flex-wrap:wrap; gap:6px; }
    button { background:#0ea5e9; color:#082f49; border:none; border-radius:5px; padding:6px 9px; font-size:0.78rem; font-weight:700; cursor:pointer; }
    button.sec { background:#334155; color:var(--text); font-weight:500; }
    button:hover { filter:brightness(1.12); }
    form { display:flex; gap:8px; margin-bottom:10px; }
    input[type="text"], #cmd { flex:1; background:#0b1220; color:var(--text); border:1px solid var(--border); border-radius:6px; padding:9px; }
    .gantt-box { background:#0b1220; border:1px solid var(--border); border-radius:6px; padding:10px; margin-bottom:10px; }
    .gantt-title { font-size:0.78rem; color:var(--muted); margin-bottom:8px; display:flex; justify-content:space-between; }
    .gantt-bar { display:flex; width:100%; min-height:38px; border-radius:5px; overflow:hidden; border:1px solid var(--border); background:#111827; }
    .gantt-seg { display:flex; flex-direction:column; justify-content:center; align-items:center; font-size:0.74rem; font-weight:700; color:#0f172a; border-right:1px solid rgba(15,23,42,0.4); padding:3px 2px; overflow:hidden; white-space:nowrap; transition:opacity 0.2s ease; }
    .gantt-seg small { font-weight:500; font-size:0.66rem; opacity:0.85; }
    .gantt-seg.idle { background:#475569; color:#e2e8f0; }
    pre { background:#0b1220; border:1px solid var(--border); border-radius:6px; padding:12px; min-height:340px; max-height:480px; overflow:auto; white-space:pre-wrap; margin:0; line-height:1.4; }
    .plots { display:grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap:12px; margin-top:10px; }
    .plots img { width:100%; border-radius:6px; border:1px solid var(--border); background:#fff; }
    .hint { color:var(--muted); font-size:0.8rem; }
    label.chk { font-size:0.74rem; color:var(--text); text-transform:none; cursor:pointer; display:flex; align-items:center; gap:4px; }
    @media (max-width: 860px) { .grid { grid-template-columns: 1fr; } }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <h1>MiniOS Lab — Full Modules Dashboard (M0–M6 + Stretch)</h1>
      <span id="status" class="hint">Ready • Stdlib http.server</span>
    </header>
    <div class="grid">
      <div class="card">
        <h2>All Modules</h2>

        <div class="group">
          <div class="group-title">M0 · Shell &amp; Process Table</div>
          <div class="btns">
            <button onclick="runCmd('load workloads/sample.csv')">load sample.csv</button>
            <button class="sec" onclick="runCmd('ps')">ps</button>
            <button class="sec" onclick="runCmd('fork 1')">fork 1</button>
            <button class="sec" onclick="runCmd('ps --tree')">ps --tree</button>
            <button class="sec" onclick="runCmd('log')">log</button>
            <button class="sec" onclick="runCmd('reset')">reset</button>
          </div>
        </div>

        <div class="group">
          <div class="group-title">
            <span>M1 · CPU Scheduler</span>
            <label class="chk"><input type="checkbox" id="animChk" /> Animate</label>
          </div>
          <div class="btns">
            <button class="sec" onclick="runSched('sched fcfs')">fcfs</button>
            <button class="sec" onclick="runSched('sched sjf')">sjf</button>
            <button class="sec" onclick="runSched('sched srtf')">srtf</button>
            <button class="sec" onclick="runSched('sched rr 4')">rr 4</button>
            <button class="sec" onclick="runSched('sched priority')">priority</button>
            <button class="sec" onclick="runSched('sched mlfq --fairness')">mlfq</button>
            <button class="sec" onclick="runSched('sched priority --preempt --aging --fairness')">aging</button>
          </div>
        </div>

        <div class="group">
          <div class="group-title">M2 · Synchronization Lab</div>
          <div class="btns">
            <button class="sec" onclick="runCmd('sync race')">race</button>
            <button class="sec" onclick="runCmd('sync bounded-buffer 4 0.8')">bounded-buffer</button>
            <button class="sec" onclick="runCmd('sync philosophers 5 0.6')">philosophers</button>
            <button class="sec" onclick="runCmd('sync readers-writers 5 0.6')">readers-writers</button>
            <button class="sec" onclick="runCmd('sync philosophers 5 0.5 --deadlock')">deadlock cycle</button>
          </div>
        </div>

        <div class="group">
          <div class="group-title">M3 · Banker's &amp; Deadlock</div>
          <div class="btns">
            <button onclick="runCmd('bankers workloads/bankers.txt')">bankers.txt</button>
            <button class="sec" onclick="runCmd('request 1 1 0 2')">req P1 (1 0 2)</button>
            <button class="sec" onclick="runCmd('request 0 0 2 0')">req P0 (0 2 0)</button>
            <button class="sec" onclick="runCmd('detect')">detect</button>
          </div>
        </div>

        <div class="group">
          <div class="group-title">M4 · Memory &amp; Paging</div>
          <div class="btns">
            <button onclick="runCmd('mem init 100')">mem init 100</button>
            <button class="sec" onclick="runCmd('malloc 1 25 best')">malloc best</button>
            <button class="sec" onclick="runCmd('free 1')">free 1</button>
            <button class="sec" onclick="runCmd('mem')">mem</button>
            <button class="sec" onclick="runCmd('pagesize 4096')">pagesize 4096</button>
            <button class="sec" onclick="runCmd('pagetable 1 5 2 7 1')">pagetable</button>
            <button class="sec" onclick="runCmd('translate 1 9000')">translate 9000</button>
            <button class="sec" onclick="runCmd('tlb')">tlb</button>
            <button class="sec" onclick="runCmd('pagerep fifo 3 1 2 3 4 1 2 5 1 2 3 4 5')">pagerep (Belady)</button>
          </div>
        </div>

        <div class="group">
          <div class="group-title">M5 · Ubuntu /proc Validation</div>
          <div class="btns">
            <button onclick="runCmd('probe')">Run probe (CPU vs IO)</button>
          </div>
        </div>

        <div class="group">
          <div class="group-title">M6 · Benchmark &amp; Plots</div>
          <div class="btns">
            <button onclick="runCmd('bench')">Run bench</button>
            <button class="sec" onclick="generatePlots()">Generate &amp; View Plots</button>
          </div>
        </div>
      </div>

      <div class="card">
        <h2>MiniOS Terminal Output</h2>
        <form onsubmit="event.preventDefault(); runInput();">
          <input id="cmd" placeholder="Type any MiniOS command (e.g., load workloads/sample.csv, sched fcfs, sync race)..." autofocus />
          <button type="submit">Run</button>
          <button type="button" class="sec" onclick="clearOut()">Clear</button>
        </form>
        <div class="gantt-box">
          <div class="gantt-title">
            <span>Visual CPU Gantt Chart</span>
            <span id="ganttMeta">Load a workload and run any sched policy</span>
          </div>
          <div id="ganttBar" class="gantt-bar">
            <div class="gantt-seg idle" style="width:100%">No schedule run yet</div>
          </div>
        </div>
        <pre id="out">Ready. Click 'load sample.csv' then any M1 scheduler button (or any M0–M6 action).</pre>
        <div id="plots" class="plots"></div>
      </div>
    </div>
  </div>
  <script>
    const PALETTE = ['#38bdf8', '#4ade80', '#facc15', '#f472b6', '#a78bfa', '#fb923c', '#2dd4bf', '#f87171'];
    let animTimer = null;

    function colorFor(label) {
      if (label === 'IDLE') return null;
      let hash = 0;
      for (let i = 0; i < label.length; i++) hash = (hash * 31 + label.charCodeAt(i)) >>> 0;
      return PALETTE[hash % PALETTE.length];
    }

    function renderGanttFromOutput(text, animate) {
      const match = text.match(/^GANTT:\\s*(.+)$/m);
      if (!match) return;
      const segs = [];
      const re = /\\[(\\d+)-([^\\]]+)-(\\d+)\\]/g;
      let m;
      while ((m = re.exec(match[1])) !== null) {
        segs.push({ start: Number(m[1]), label: m[2], end: Number(m[3]) });
      }
      if (!segs.length) return;

      if (animTimer) { clearInterval(animTimer); animTimer = null; }
      const total = segs[segs.length - 1].end || 1;
      const bar = document.getElementById('ganttBar');
      const meta = document.getElementById('ganttMeta');
      meta.textContent = `Total ticks: ${total} • Segments: ${segs.length}`;
      bar.innerHTML = '';

      const nodes = segs.map(s => {
        const div = document.createElement('div');
        const pct = ((s.end - s.start) / total) * 100;
        div.className = 'gantt-seg' + (s.label === 'IDLE' ? ' idle' : '');
        div.style.width = pct.toFixed(3) + '%';
        const col = colorFor(s.label);
        if (col) div.style.background = col;
        div.title = `${s.label}: [${s.start}, ${s.end}) (${s.end - s.start} ticks)`;
        div.innerHTML = `<span>${s.label}</span><small>${s.start}-${s.end}</small>`;
        if (animate) div.style.opacity = '0.12';
        bar.appendChild(div);
        return div;
      });

      if (animate) {
        let idx = 0;
        animTimer = setInterval(() => {
          if (idx >= nodes.length) { clearInterval(animTimer); animTimer = null; return; }
          nodes[idx].style.opacity = '1';
          idx++;
        }, 220);
      }
    }

    function runSched(baseCmd) {
      const anim = document.getElementById('animChk').checked;
      runCmd(baseCmd, anim);
    }

    async function runCmd(cmd, forceAnimate = false) {
      const status = document.getElementById('status');
      status.textContent = 'Running: ' + cmd + '...';
      try {
        const res = await fetch('/api/exec', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({command: cmd})
        });
        const data = await res.json();
        const outText = data.output || '(ok)';
        const box = document.getElementById('out');
        box.textContent += "\\nminios> " + cmd + "\\n" + outText + "\\n";
        box.scrollTop = box.scrollHeight;
        renderGanttFromOutput(outText, forceAnimate || cmd.includes('--animate'));
      } finally {
        status.textContent = 'Ready • Stdlib http.server';
      }
    }

    async function generatePlots() {
      const status = document.getElementById('status');
      status.textContent = 'Generating M6 plots...';
      try {
        const res = await fetch('/api/plots', { method: 'POST' });
        const data = await res.json();
        const box = document.getElementById('out');
        if (data.error) {
          box.textContent += "\\nERR PLOTS: " + data.error + "\\n";
          return;
        }
        const grid = document.getElementById('plots');
        const ts = Date.now();
        grid.innerHTML = data.plots.map(p => `<img src="/plots/${p}?t=${ts}" alt="${p}" />`).join('');
        box.textContent += "\\nGenerated " + data.plots.length + " plots in results/plots/\\n";
        box.scrollTop = box.scrollHeight;
      } finally {
        status.textContent = 'Ready • Stdlib http.server';
      }
    }

    function runInput() {
      const el = document.getElementById('cmd');
      if (!el.value.trim()) return;
      const val = el.value.trim();
      el.value = '';
      runCmd(val);
    }

    function clearOut() {
      document.getElementById('out').textContent = 'Cleared.';
    }
  </script>
</body>
</html>
"""


def _find_analysis_script() -> Path | None:
    """Locate root analysis.py or work/m6/analysis.py for plot generation."""
    for candidate in (Path("analysis.py"), Path("work/m6/analysis.py")):
        if candidate.is_file():
            return candidate
    return None


def make_handler() -> type[BaseHTTPRequestHandler]:
    """Create the HTTP handler bound to MiniOS's shell dispatcher and M6 plots."""
    # Lecture concept (Bonus interactive UI): Stdlib HTTP bridge across all MiniOS modules (M0-M6)

    class MiniOSHandler(BaseHTTPRequestHandler):
        """Serve the single-page UI, JSON command execution, and PNG plot files."""

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

        def _send_json(self, payload: dict[str, object], status: HTTPStatus = HTTPStatus.OK) -> None:
            resp = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp)))
            self.end_headers()
            self.wfile.write(resp)

        def do_GET(self) -> None:  # noqa: N802
            # Lecture concept (Bonus interactive UI): Serve HTML dashboard & M6 matplotlib PNG plots
            path_only = self.path.split("?", 1)[0]
            if path_only in ("/", "/index.html"):
                body = _INDEX_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if path_only.startswith("/plots/"):
                filename = Path(path_only).name
                img_path = _PLOTS_DIR / filename
                if img_path.is_file() and img_path.suffix == ".png":
                    data = img_path.read_bytes()
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return

            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:  # noqa: N802
            # Lecture concept (Bonus interactive UI): Execute MiniOS shell commands & trigger M6 plot script
            if self.path == "/api/plots":
                script = _find_analysis_script()
                if script is None:
                    self._send_json({"error": "analysis.py not found."})
                    return
                if not Path("results/bench.csv").is_file():
                    with _EXEC_LOCK:
                        execute_line("bench")
                res = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, check=False)
                if res.returncode != 0:
                    self._send_json({"error": res.stderr.strip() or res.stdout.strip()})
                    return
                plots = sorted(p.name for p in _PLOTS_DIR.glob("*.png"))
                self._send_json({"plots": plots})
                return

            if self.path != "/api/exec":
                self.send_error(HTTPStatus.NOT_FOUND)
                return

            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8", errors="replace")
            try:
                payload = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                payload = {}
            cmd = str(payload.get("command", ""))

            captured = io.StringIO()
            with _EXEC_LOCK, redirect_stdout(captured):
                output, _ = execute_line(cmd)
            printed = captured.getvalue().strip()
            combined = "\n".join(part for part in (printed, output or "") if part)
            self._send_json({"output": combined})

    return MiniOSHandler


def serve_ui(host: str = "127.0.0.1", port: int = 8765) -> int:
    """Start the local MiniOS Web UI server until Ctrl+C."""
    # Lecture concept (Bonus interactive UI): Stdlib HTTP server lifecycle
    server = ThreadingHTTPServer((host, port), make_handler())
    print(f"MiniOS Web UI running at http://{host}:{port} (Press Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping MiniOS Web UI.")
    finally:
        server.server_close()
    return 0
