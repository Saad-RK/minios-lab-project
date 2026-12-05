"""Interactive stdlib Web UI for MiniOS Lab with silver startup splash and M0-M6 controls."""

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
import webbrowser

from minios.shell import EXEC_LOCK, execute_line

_PLOTS_DIR = Path("results/plots")

_INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>MiniOS — Operating Systems Simulator</title>
  <style>
    :root {
      --bg:#090d16; --panel:#111827; --panel2:#0f172a; --border:#263248;
      --text:#e2e8f0; --muted:#94a3b8; --accent:#38bdf8; --ok:#34d399;
    }
    * { box-sizing:border-box; }
    body { margin:0; background:radial-gradient(circle at top, #151e31 0%, var(--bg) 60%); color:var(--text); font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; min-height:100vh; }
    code, pre, input, select { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }

    /* Silver metallic startup splash screen */
    #splash {
      position:fixed; inset:0; z-index:50; display:flex; align-items:center; justify-content:center;
      background:radial-gradient(circle at center, #161f33 0%, #070b12 75%);
      transition:opacity 0.55s ease, visibility 0.55s ease;
    }
    #splash.hidden { opacity:0; visibility:hidden; pointer-events:none; }
    .splash-card {
      width:min(620px, 92vw); padding:44px 32px; border-radius:26px; text-align:center;
      background:linear-gradient(145deg, rgba(30,41,59,0.88), rgba(15,23,42,0.95));
      border:1px solid rgba(203,213,225,0.28);
      box-shadow:0 28px 80px rgba(0,0,0,0.65), inset 0 1px 0 rgba(255,255,255,0.18);
    }
    .silver-logo {
      margin:0; font-size:clamp(3.2rem, 9vw, 5.2rem); font-weight:800; letter-spacing:0.06em;
      font-family: "SF Pro Rounded", "Nunito", "Quicksand", ui-rounded, system-ui, sans-serif;
      background:linear-gradient(180deg, #ffffff 0%, #e2e8f0 32%, #94a3b8 55%, #f1f5f9 78%, #64748b 100%);
      -webkit-background-clip:text; background-clip:text; color:transparent;
      filter:drop-shadow(0 4px 18px rgba(226,232,240,0.22));
    }
    .credits { margin:10px 0 4px; font-size:1.05rem; font-weight:600; color:#cbd5e1; letter-spacing:0.04em; }
    .sub { margin:0 0 26px; font-size:0.86rem; color:var(--muted); }
    .boot-track { width:78%; height:10px; margin:0 auto 12px; border-radius:999px; background:#0b1220; border:1px solid var(--border); overflow:hidden; }
    .boot-fill { width:0%; height:100%; background:linear-gradient(90deg, #94a3b8, #f8fafc, #38bdf8); transition:width 0.35s ease; }
    .boot-msg { font-size:0.8rem; color:var(--muted); min-height:1.2em; }

    /* Main workspace */
    .shell { max-width:1320px; margin:0 auto; padding:18px; display:grid; gap:14px; }
    header { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:10px; background:var(--panel); border:1px solid var(--border); border-radius:14px; padding:12px 18px; }
    .brand { display:flex; align-items:baseline; gap:12px; }
    .brand-title { font-size:1.35rem; font-weight:800; background:linear-gradient(180deg, #fff, #94a3b8); -webkit-background-clip:text; background-clip:text; color:transparent; }
    .brand-sub { font-size:0.82rem; color:var(--muted); }
    .hdr-actions { display:flex; gap:8px; align-items:center; }
    .layout { display:grid; grid-template-columns: 230px 1fr; gap:14px; align-items:start; }
    .nav { background:var(--panel); border:1px solid var(--border); border-radius:14px; padding:10px; display:grid; gap:6px; }
    .nav button { width:100%; text-align:left; background:transparent; color:var(--text); border:1px solid transparent; border-radius:9px; padding:9px 11px; font-size:0.86rem; font-weight:600; cursor:pointer; }
    .nav button:hover { background:#1e293b; }
    .nav button.active { background:rgba(56,189,248,0.14); border-color:rgba(56,189,248,0.45); color:#7dd3fc; }
    .main { display:grid; gap:14px; }
    .card { background:var(--panel); border:1px solid var(--border); border-radius:14px; padding:14px 16px; }
    .card h2 { margin:0 0 6px; font-size:1rem; color:#f1f5f9; }
    .guide-note { margin:0 0 12px; font-size:0.84rem; color:var(--muted); line-height:1.4; }
    .row { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:10px; }
    input, select { background:var(--panel2); color:var(--text); border:1px solid var(--border); border-radius:8px; padding:7px 10px; font-size:0.84rem; }
    button.btn { background:linear-gradient(180deg, #e2e8f0, #94a3b8); color:#0f172a; border:none; border-radius:8px; padding:7px 12px; font-size:0.82rem; font-weight:700; cursor:pointer; }
    button.btn.pri { background:#38bdf8; color:#082f49; }
    button.btn.sec { background:#1e293b; color:var(--text); border:1px solid var(--border); font-weight:600; }
    button.btn:hover { filter:brightness(1.08); }
    label.chk { font-size:0.82rem; color:var(--text); display:inline-flex; align-items:center; gap:5px; cursor:pointer; }
    .panel { display:none; }
    .panel.active { display:block; }

    /* Visualizers */
    .vis-box { background:var(--panel2); border:1px solid var(--border); border-radius:10px; padding:10px 12px; margin-bottom:10px; }
    .vis-head { display:flex; justify-content:space-between; font-size:0.78rem; color:var(--muted); margin-bottom:6px; }
    .bar-track { display:flex; width:100%; min-height:36px; border-radius:7px; overflow:hidden; border:1px solid var(--border); background:#070b12; }
    .seg { display:flex; flex-direction:column; justify-content:center; align-items:center; font-size:0.74rem; font-weight:700; color:#090d16; border-right:1px solid rgba(9,13,22,0.45); padding:2px; overflow:hidden; white-space:nowrap; transition:opacity 0.2s ease; }
    .seg small { font-size:0.65rem; font-weight:500; opacity:0.85; }
    .seg.idle { background:#334155; color:#cbd5e1; }
    pre.console { background:#060911; border:1px solid var(--border); border-radius:10px; padding:12px; min-height:250px; max-height:380px; overflow:auto; white-space:pre-wrap; margin:0; font-size:0.83rem; line-height:1.45; }
    .cli-hero { border:1.5px solid rgba(56,189,248,0.55); box-shadow:0 0 0 1px rgba(56,189,248,0.15), 0 12px 30px rgba(0,0,0,0.35); background:linear-gradient(180deg, #131d31 0%, #0f172a 100%); }
    .cli-head { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:8px; }
    .cli-badge { font-size:0.75rem; font-weight:700; color:#7dd3fc; background:rgba(56,189,248,0.14); border:1px solid rgba(56,189,248,0.35); border-radius:999px; padding:2px 9px; }
    .cli-bar { display:flex; align-items:center; gap:8px; background:#060911; border:2px solid #38bdf8; border-radius:10px; padding:5px 8px 5px 12px; margin-bottom:9px; }
    .cli-bar:focus-within { box-shadow:0 0 0 3px rgba(56,189,248,0.28); }
    .cli-prompt { color:#38bdf8; font-weight:800; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size:0.95rem; user-select:none; }
    .cli-bar input { flex:1; background:transparent; border:none; outline:none; color:#f8fafc; font-size:0.95rem; padding:6px 4px; }
    .cli-chips { display:flex; flex-wrap:wrap; gap:6px; margin-bottom:10px; align-items:center; }
    .cli-chip { background:#1e293b; color:#cbd5e1; border:1px solid var(--border); border-radius:999px; padding:3px 10px; font-size:0.76rem; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; cursor:pointer; }
    .cli-chip:hover { border-color:#38bdf8; color:#fff; }
    .plots { display:grid; grid-template-columns:repeat(auto-fit, minmax(260px, 1fr)); gap:10px; margin-top:10px; }
    .plots img { width:100%; border-radius:8px; border:1px solid var(--border); background:#fff; }
    @media (max-width: 860px) { .layout { grid-template-columns:1fr; } }
  </style>
</head>
<body>
  <div id="splash">
    <div class="splash-card">
      <h1 class="silver-logo">MiniOS</h1>
      <div class="credits">by Saad, Javeria &amp; Ezzah</div>
      <div class="sub">CS 225 Operating Systems Simulator</div>
      <div class="boot-track"><div id="bootFill" class="boot-fill"></div></div>
      <div id="bootMsg" class="boot-msg">Booting kernel modules...</div>
    </div>
  </div>

  <div class="shell">
    <header>
      <div class="brand">
        <span class="brand-title">MiniOS</span>
        <span class="brand-sub">by Saad, Javeria &amp; Ezzah • Interactive OS Lab</span>
      </div>
      <div class="hdr-actions">
        <span id="status" class="brand-sub">Ready</span>
        <button class="btn sec" onclick="replaySplash()">Replay Boot</button>
        <button class="btn sec" onclick="runCmd('reset')">Reset OS</button>
      </div>
    </header>

    <div class="layout">
      <nav class="nav">
        <button class="active" onclick="showTab('m0', this)">M0 · Process Table</button>
        <button onclick="showTab('m1', this)">M1 · CPU Scheduler</button>
        <button onclick="showTab('m2', this)">M2 · Sync Lab</button>
        <button onclick="showTab('m3', this)">M3 · Banker's</button>
        <button onclick="showTab('m4', this)">M4 · Memory &amp; Paging</button>
        <button onclick="showTab('m5', this)">M5 · Linux /proc Probe</button>
        <button onclick="showTab('m6', this)">M6 · Bench &amp; Plots</button>
      </nav>

      <div class="main">
        <div class="card cli-hero">
          <div class="cli-head">
            <h2 style="margin:0">MiniOS Command-Line Interface (Core REPL)</h2>
            <span class="cli-badge">Primary CLI Engine • Type any command below</span>
          </div>
          <form class="cli-bar" onsubmit="event.preventDefault(); runInput();">
            <span class="cli-prompt">minios&gt;</span>
            <input id="cmd" placeholder="Type CLI command here (e.g., load workloads/sample.csv, sched rr 4, bankers workloads/bankers.txt)..." autofocus />
            <button class="btn pri" type="submit">Run Command</button>
            <button class="btn sec" type="button" onclick="document.getElementById('out').textContent='Cleared.'">Clear</button>
          </form>
          <div class="cli-chips">
            <span class="brand-sub">Quick CLI:</span>
            <button type="button" class="cli-chip" onclick="runCmd('help')">help</button>
            <button type="button" class="cli-chip" onclick="runCmd('guide')">guide</button>
            <button type="button" class="cli-chip" onclick="runCmd('load workloads/sample.csv')">load workloads/sample.csv</button>
            <button type="button" class="cli-chip" onclick="runCmd('ps')">ps</button>
            <button type="button" class="cli-chip" onclick="runCmd('sched rr 4 --fairness', true)">sched rr 4</button>
            <button type="button" class="cli-chip" onclick="runCmd('bankers workloads/bankers.txt')">bankers workloads/bankers.txt</button>
            <button type="button" class="cli-chip" onclick="runCmd('mem init 100')">mem init 100</button>
          </div>
          <pre id="out" class="console">MiniOS CLI ready. Type a command in the bright minios&gt; prompt above, or use the M0–M6 controls below.</pre>
        </div>

        <div class="card">
          <div id="tab-m0" class="panel active">
            <h2>M0 · Process Control Block &amp; Hierarchy</h2>
            <p class="guide-note">Step 1: Load <code>workloads/sample.csv</code> or spawn processes, then inspect <code>ps</code>, fork children, or view the transition log.</p>
            <div class="row">
              <input id="m0-file" value="workloads/sample.csv" style="width:210px" />
              <button class="btn pri" onclick="runCmd('load ' + val('m0-file'))">Load CSV</button>
              <button class="btn sec" onclick="runCmd('ps')">Show ps</button>
              <button class="btn sec" onclick="runCmd('ps --tree')">Show Tree</button>
              <button class="btn sec" onclick="runCmd('log')">Transition Log</button>
            </div>
            <div class="row">
              <input id="m0-name" placeholder="name" value="worker" style="width:100px" />
              <input id="m0-arr" type="number" value="0" style="width:70px" title="arrival" />
              <input id="m0-burst" type="number" value="5" style="width:70px" title="burst" />
              <input id="m0-prio" type="number" value="2" style="width:70px" title="priority" />
              <button class="btn" onclick="runCmd(`spawn ${val('m0-name')} ${val('m0-arr')} ${val('m0-burst')} ${val('m0-prio')}`)">Spawn</button>
              <input id="m0-pid" type="number" value="1" style="width:65px" title="PID" />
              <button class="btn sec" onclick="runCmd('fork ' + val('m0-pid'))">Fork PID</button>
              <button class="btn sec" onclick="runCmd('kill ' + val('m0-pid'))">Kill PID</button>
            </div>
          </div>

          <div id="tab-m1" class="panel">
            <h2>M1 · Tick-Driven CPU Scheduler</h2>
            <p class="guide-note">Load processes in M0 first, then choose a scheduling policy. Enable <b>Animate</b> to watch the Gantt bar build live.</p>
            <div class="row">
              <select id="m1-algo">
                <option value="fcfs">FCFS (First-Come First-Served)</option>
                <option value="sjf">SJF (Shortest Job First)</option>
                <option value="srtf">SRTF (Preemptive SJF)</option>
                <option value="rr" selected>RR (Round Robin)</option>
                <option value="priority">Priority (Non-preemptive)</option>
                <option value="mlfq">MLFQ (3-Queue Stretch)</option>
              </select>
              <input id="m1-q" type="number" value="4" min="1" style="width:70px" title="RR Quantum" />
              <label class="chk"><input type="checkbox" id="m1-preempt" /> Preempt</label>
              <label class="chk"><input type="checkbox" id="m1-aging" /> Aging</label>
              <label class="chk"><input type="checkbox" id="m1-fair" checked /> Fairness</label>
              <label class="chk"><input type="checkbox" id="m1-anim" checked /> Animate</label>
              <button class="btn pri" onclick="runSchedForm()">Run Scheduler</button>
            </div>
          </div>

          <div id="tab-m2" class="panel">
            <h2>M2 · Multithreaded Synchronization Lab</h2>
            <p class="guide-note">Uses real OS threads, mutex locks, and semaphores. Watch lost updates vs. mutex protection or deadlock watchdog cycle detection.</p>
            <div class="row">
              <button class="btn pri" onclick="runCmd('sync race')">Race Condition (1M x 2)</button>
              <button class="btn sec" onclick="runCmd('sync bounded-buffer 4 1.0')">Bounded Buffer (size 5)</button>
              <button class="btn sec" onclick="runCmd('sync philosophers 5 0.8')">Dining Philosophers</button>
              <button class="btn sec" onclick="runCmd('sync readers-writers 5 0.6')">Readers-Writers</button>
              <button class="btn sec" onclick="runCmd('sync philosophers 5 0.5 --deadlock')">Deadlock Watchdog</button>
            </div>
          </div>

          <div id="tab-m3" class="panel">
            <h2>M3 · Banker's Algorithm &amp; Deadlock Detection</h2>
            <p class="guide-note">Load <code>workloads/bankers.txt</code>, then test resource requests or run wait-for graph deadlock detection.</p>
            <div class="row">
              <input id="m3-file" value="workloads/bankers.txt" style="width:210px" />
              <button class="btn pri" onclick="runCmd('bankers ' + val('m3-file'))">Load &amp; Check Safety</button>
              <button class="btn sec" onclick="runCmd('detect')">Run Detect</button>
            </div>
            <div class="row">
              <input id="m3-pid" type="number" value="1" style="width:70px" title="PID" />
              <input id="m3-vec" value="1 0 2" style="width:140px" title="r1 r2 r3" />
              <button class="btn" onclick="runCmd(`request ${val('m3-pid')} ${val('m3-vec')}`)">Submit Request</button>
              <button class="btn sec" onclick="runCmd('request 0 0 2 0')">Test Unsafe (P0: 0 2 0)</button>
            </div>
          </div>

          <div id="tab-m4" class="panel">
            <h2>M4 · Memory Allocation, Paging, TLB &amp; Page Replacement</h2>
            <p class="guide-note">Initialize RAM and test First/Best/Worst Fit with the live RAM bar, or test paging translation, 4-entry LRU TLB, and Belady's anomaly.</p>
            <div class="row">
              <input id="m4-ram" type="number" value="100" style="width:80px" />
              <button class="btn pri" onclick="runCmd('mem init ' + val('m4-ram'))">Init RAM (KB)</button>
              <input id="m4-pid" type="number" value="1" style="width:65px" />
              <input id="m4-kb" type="number" value="25" style="width:70px" />
              <select id="m4-fit"><option value="first">first</option><option value="best" selected>best</option><option value="worst">worst</option></select>
              <button class="btn" onclick="runCmd(`malloc ${val('m4-pid')} ${val('m4-kb')} ${val('m4-fit')}`)">Malloc</button>
              <button class="btn sec" onclick="runCmd('free ' + val('m4-pid'))">Free PID</button>
              <button class="btn sec" onclick="runCmd('mem --visual')">Refresh RAM</button>
            </div>
            <div class="row">
              <input id="m4-psize" type="number" value="4096" style="width:85px" />
              <button class="btn sec" onclick="runCmd('pagesize ' + val('m4-psize'))">Set Pagesize</button>
              <input id="m4-pt" value="5 2 7 1" style="width:110px" />
              <button class="btn sec" onclick="runCmd(`pagetable ${val('m4-pid')} ${val('m4-pt')}`)">Set Pagetable</button>
              <input id="m4-addr" type="number" value="9000" style="width:90px" />
              <button class="btn" onclick="runCmd(`translate ${val('m4-pid')} ${val('m4-addr')}`)">Translate</button>
              <button class="btn sec" onclick="runCmd('tlb')">TLB Stats</button>
            </div>
            <div class="row">
              <select id="m4-rep"><option value="fifo">FIFO</option><option value="lru">LRU</option><option value="opt">OPT</option></select>
              <input id="m4-frames" type="number" value="3" style="width:65px" />
              <input id="m4-refs" value="1 2 3 4 1 2 5 1 2 3 4 5" style="width:220px" />
              <button class="btn sec" onclick="runCmd(`pagerep ${val('m4-rep')} ${val('m4-frames')} ${val('m4-refs')}`)">Run Page Replacement</button>
            </div>
          </div>

          <div id="tab-m5" class="panel">
            <h2>M5 · Linux /proc Kernel Validation</h2>
            <p class="guide-note">Launches 3 CPU-bound and 3 I/O-bound processes pinned to core 0 with nice 0, 5, 10 and reads <code>/proc/&lt;pid&gt;/status</code> &amp; <code>stat</code>.</p>
            <div class="row">
              <button class="btn pri" onclick="runCmd('probe')">Run Ubuntu /proc Probe (~5s)</button>
            </div>
          </div>

          <div id="tab-m6" class="panel">
            <h2>M6 · Multi-Seed Benchmark &amp; Matplotlib Plots</h2>
            <p class="guide-note">Generates 50-process CPU-heavy, interactive, and mixed workloads across 10+ seeds into <code>results/bench.csv</code> and renders plots.</p>
            <div class="row">
              <input id="m6-seeds" type="number" value="10" min="10" style="width:75px" />
              <button class="btn pri" onclick="runCmd('bench ' + val('m6-seeds'))">Run Benchmark</button>
              <button class="btn" onclick="generatePlots()">Generate &amp; Show Plots</button>
            </div>
            <div id="plots" class="plots"></div>
          </div>
        </div>

        <div class="card">
          <div class="vis-box">
            <div class="vis-head"><span>CPU Gantt Timeline</span><span id="ganttMeta">Run any scheduler in M1</span></div>
            <div id="ganttBar" class="bar-track"><div class="seg idle" style="width:100%">No schedule yet</div></div>
          </div>
          <div class="vis-box">
            <div class="vis-head"><span>Physical RAM Map</span><span id="ramMeta">Run mem init / malloc in M4</span></div>
            <div id="ramBar" class="bar-track"><div class="seg idle" style="width:100%">Memory uninitialized</div></div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <script>
    const PALETTE = ['#38bdf8', '#34d399', '#facc15', '#f472b6', '#a78bfa', '#fb923c', '#2dd4bf', '#f87171'];
    let animTimer = null;

    function val(id) { return document.getElementById(id).value.trim(); }
    function colorFor(label) {
      if (label === 'IDLE' || label === 'FREE') return null;
      let h = 0;
      for (let i = 0; i < label.length; i++) h = (h * 31 + label.charCodeAt(i)) >>> 0;
      return PALETTE[h % PALETTE.length];
    }

    function playBootSplash() {
      const splash = document.getElementById('splash');
      const fill = document.getElementById('bootFill');
      const msg = document.getElementById('bootMsg');
      const steps = [
        [20, 'Initializing PCB & Process Table (M0)...'],
        [45, 'Loading Tick-Driven CPU Scheduler (M1)...'],
        [68, 'Mounting Sync Lab & Banker Engine (M2–M3)...'],
        [88, 'Configuring Paging MMU & /proc Probe (M4–M5)...'],
        [100, 'System Ready.']
      ];
      splash.classList.remove('hidden');
      fill.style.width = '0%';
      steps.forEach(([pct, text], idx) => {
        setTimeout(() => {
          fill.style.width = pct + '%';
          msg.textContent = text;
          if (pct === 100) setTimeout(() => splash.classList.add('hidden'), 380);
        }, (idx + 1) * 450);
      });
    }
    function replaySplash() { playBootSplash(); }
    window.addEventListener('DOMContentLoaded', playBootSplash);

    function showTab(id, btn) {
      document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
      document.querySelectorAll('.nav button').forEach(b => b.classList.remove('active'));
      document.getElementById('tab-' + id).classList.add('active');
      btn.classList.add('active');
    }

    function runSchedForm() {
      const algo = val('m1-algo');
      let cmd = 'sched ' + algo + (algo === 'rr' ? ' ' + val('m1-q') : '');
      if (document.getElementById('m1-preempt').checked) cmd += ' --preempt';
      if (document.getElementById('m1-aging').checked) cmd += ' --aging';
      if (document.getElementById('m1-fair').checked) cmd += ' --fairness';
      runCmd(cmd, document.getElementById('m1-anim').checked);
    }

    function renderGantt(text, animate) {
      const match = text.match(/^GANTT:\\s*(.+)$/m);
      if (!match) return;
      const segs = [];
      const re = /\\[(\\d+)-([^\\]]+)-(\\d+)\\]/g;
      let m;
      while ((m = re.exec(match[1])) !== null) segs.push({ start:+m[1], label:m[2], end:+m[3] });
      if (!segs.length) return;
      if (animTimer) { clearInterval(animTimer); animTimer = null; }
      const total = segs[segs.length - 1].end || 1;
      const bar = document.getElementById('ganttBar');
      document.getElementById('ganttMeta').textContent = `Total: ${total} ticks • Segments: ${segs.length}`;
      bar.innerHTML = '';
      const nodes = segs.map(s => {
        const d = document.createElement('div');
        d.className = 'seg' + (s.label === 'IDLE' ? ' idle' : '');
        d.style.width = (((s.end - s.start) / total) * 100).toFixed(3) + '%';
        const col = colorFor(s.label);
        if (col) d.style.background = col;
        d.title = `${s.label}: [${s.start}, ${s.end})`;
        d.innerHTML = `<span>${s.label}</span><small>${s.start}-${s.end}</small>`;
        if (animate) d.style.opacity = '0.12';
        bar.appendChild(d);
        return d;
      });
      if (animate) {
        let i = 0;
        animTimer = setInterval(() => {
          if (i >= nodes.length) { clearInterval(animTimer); animTimer = null; return; }
          nodes[i++].style.opacity = '1';
        }, 200);
      }
    }

    function renderRam(text) {
      const hdr = text.match(/^Memory Map \\(Total:\\s*(\\d+)\\s*KB\\):/m);
      if (!hdr) return;
      const total = +hdr[1] || 1;
      const rows = [];
      const re = /^\\s*\\[(\\d+)\\.\\.(\\d+)\\)\\s+(\\d+)\\s+KB\\s+(.+)$/gm;
      let m;
      while ((m = re.exec(text)) !== null) rows.push({ start:+m[1], end:+m[2], size:+m[3], owner:m[4].trim() });
      if (!rows.length) return;
      const bar = document.getElementById('ramBar');
      document.getElementById('ramMeta').textContent = `Total: ${total} KB • Blocks: ${rows.length}`;
      bar.innerHTML = '';
      rows.forEach(r => {
        const d = document.createElement('div');
        const isFree = r.owner === 'FREE';
        d.className = 'seg' + (isFree ? ' idle' : '');
        d.style.width = ((r.size / total) * 100).toFixed(3) + '%';
        const col = colorFor(r.owner);
        if (col && !isFree) d.style.background = col;
        d.title = `${r.owner}: [${r.start}..${r.end}) (${r.size} KB)`;
        d.innerHTML = `<span>${r.owner}</span><small>${r.size}K</small>`;
        bar.appendChild(d);
      });
    }

    async function runCmd(cmd, animateGantt = false) {
      const status = document.getElementById('status');
      status.textContent = 'Running: ' + cmd + '...';
      try {
        const res = await fetch('/api/exec', {
          method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({command:cmd})
        });
        const data = await res.json();
        const out = data.output || '(ok)';
        const box = document.getElementById('out');
        box.textContent += `\\nminios> ${cmd}\\n${out}\\n`;
        box.scrollTop = box.scrollHeight;
        renderGantt(out, animateGantt || cmd.includes('--animate'));
        renderRam(out);
        if (/^(mem init|malloc |free )/.test(cmd) && !out.startsWith('ERR ')) {
          const mres = await fetch('/api/exec', {
            method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({command:'mem'})
          });
          const mdata = await mres.json();
          if (mdata.output) renderRam(mdata.output);
        }
      } finally {
        status.textContent = 'Ready';
      }
    }

    async function generatePlots() {
      const status = document.getElementById('status');
      status.textContent = 'Generating M6 plots...';
      try {
        const res = await fetch('/api/plots', { method:'POST' });
        const data = await res.json();
        const box = document.getElementById('out');
        if (data.error) { box.textContent += '\\nERR PLOTS: ' + data.error + '\\n'; return; }
        const ts = Date.now();
        document.getElementById('plots').innerHTML = data.plots.map(p => `<img src="/plots/${p}?t=${ts}" alt="${p}" />`).join('');
        box.textContent += `\\nGenerated ${data.plots.length} plots in results/plots/\\n`;
        box.scrollTop = box.scrollHeight;
      } finally {
        status.textContent = 'Ready';
      }
    }

    function runInput() {
      const el = document.getElementById('cmd');
      if (!el.value.trim()) return;
      const c = el.value.trim();
      el.value = '';
      runCmd(c);
    }
  </script>
</body>
</html>
"""


def _find_analysis_script() -> Path | None:
    """Locate root analysis.py for M6 plot generation."""
    candidate = Path("analysis.py")
    return candidate if candidate.is_file() else None


class _QuietHTTPServer(ThreadingHTTPServer):
    """Threading HTTP server that cleans up daemon threads and ignores client disconnects."""

    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request: object, client_address: object) -> None:
        _, exc, _ = sys.exc_info()
        if isinstance(exc, (BrokenPipeError, ConnectionResetError)):
            return
        super().handle_error(request, client_address)


def make_handler() -> type[BaseHTTPRequestHandler]:
    """Create the HTTP handler bound to MiniOS's shell dispatcher and M6 plots."""
    # Lecture concept (Bonus interactive UI): Stdlib HTTP bridge across MiniOS modules (M0-M6)

    class MiniOSHandler(BaseHTTPRequestHandler):
        """Serve the silver-splash Web UI, JSON command execution, and PNG plots."""

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

        def _send_bytes(self, data: bytes, content_type: str, status: HTTPStatus = HTTPStatus.OK) -> None:
            try:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _send_json(self, payload: dict[str, object], status: HTTPStatus = HTTPStatus.OK) -> None:
            self._send_bytes(json.dumps(payload).encode("utf-8"), "application/json", status=status)

        def do_GET(self) -> None:  # noqa: N802
            # Lecture concept (Bonus interactive UI): Serve HTML dashboard & M6 matplotlib PNG plots
            path_only = self.path.split("?", 1)[0]
            if path_only in ("/", "/index.html"):
                self._send_bytes(_INDEX_HTML.encode("utf-8"), "text/html; charset=utf-8")
                return

            if path_only.startswith("/plots/"):
                filename = Path(path_only).name
                img_path = _PLOTS_DIR / filename
                if img_path.is_file() and img_path.suffix == ".png":
                    self._send_bytes(img_path.read_bytes(), "image/png")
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
                    with EXEC_LOCK:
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
            cmd = str(payload.get("command", "")).strip()
            head = cmd.split(maxsplit=1)[0].lower() if cmd else ""
            if head in ("tui", "web", "exit"):
                self._send_json({"output": f"Command '{head}' is a terminal-session control and is disabled inside Web UI."})
                return

            captured = io.StringIO()
            with EXEC_LOCK, redirect_stdout(captured):
                output, _ = execute_line(cmd)
            printed = captured.getvalue().strip()
            combined = "\n".join(part for part in (printed, output or "") if part)
            self._send_json({"output": combined})

    return MiniOSHandler


def start_web_background(host: str = "127.0.0.1", port: int = 8765) -> tuple[ThreadingHTTPServer, int]:
    """Start the Web UI server in a daemon thread so terminal & web run together."""
    # Lecture concept (Bonus interactive UI): Non-blocking background HTTP server thread
    try:
        server = _QuietHTTPServer((host, port), make_handler())
    except OSError:
        server = _QuietHTTPServer((host, 0), make_handler())
    actual_port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, actual_port


def open_browser_if_gui(url: str) -> None:
    """Open the Web UI URL in the default browser when a desktop display exists."""
    import os

    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            pass


def serve_ui(host: str = "127.0.0.1", port: int = 8765, *, open_browser: bool = True) -> int:
    """Start the local MiniOS Web UI server until Ctrl+C."""
    # Lecture concept (Bonus interactive UI): Stdlib HTTP server lifecycle
    server, actual_port = start_web_background(host=host, port=port)
    url = f"http://{host}:{actual_port}"
    print(f"MiniOS Web UI running at {url} (Press Ctrl+C to stop)")
    if open_browser:
        open_browser_if_gui(url)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        print("\nStopping MiniOS Web UI.")
    finally:
        server.shutdown()
        server.server_close()
    return 0

