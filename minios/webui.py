"""Interactive stdlib Web UI for MiniOS Lab with silver splash, live state, and M0-M6 controls."""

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

from minios import banker, memory, pcb, scheduler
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
      --text:#e2e8f0; --muted:#94a3b8; --accent:#38bdf8; --ok:#34d399; --err:#f87171;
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
    .state-strip { display:flex; flex-wrap:wrap; gap:6px; align-items:center; }
    .pill { font-size:0.75rem; color:#cbd5e1; background:#0b1220; border:1px solid var(--border); border-radius:999px; padding:3px 9px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
    .pill.busy { border-color:#facc15; color:#fde047; }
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
    .row { display:flex; flex-wrap:wrap; gap:10px; align-items:flex-end; margin-bottom:10px; }
    .fld { display:flex; flex-direction:column; gap:3px; font-size:0.74rem; color:var(--muted); font-weight:600; }
    input, select { background:var(--panel2); color:var(--text); border:1px solid var(--border); border-radius:8px; padding:7px 10px; font-size:0.84rem; }
    button.btn { background:linear-gradient(180deg, #e2e8f0, #94a3b8); color:#0f172a; border:none; border-radius:8px; padding:7px 12px; font-size:0.82rem; font-weight:700; cursor:pointer; }
    button.btn.pri { background:#38bdf8; color:#082f49; }
    button.btn.sec { background:#1e293b; color:var(--text); border:1px solid var(--border); font-weight:600; }
    button.btn:hover:not(:disabled) { filter:brightness(1.08); }
    button.btn:disabled { opacity:0.55; cursor:wait; }
    label.chk { font-size:0.82rem; color:var(--text); display:inline-flex; align-items:center; gap:5px; cursor:pointer; }
    .panel { display:none; }
    .panel.active { display:block; }

    /* Prominent CLI Terminal Box */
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
    .console { background:#060911; border:1px solid var(--border); border-radius:10px; padding:12px; min-height:240px; max-height:360px; overflow:auto; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size:0.83rem; line-height:1.45; }
    .c-cmd { color:#38bdf8; font-weight:700; margin-top:6px; }
    .c-err { color:var(--err); white-space:pre-wrap; }
    .c-ok { color:var(--ok); white-space:pre-wrap; }
    .c-txt { color:#e2e8f0; white-space:pre-wrap; }

    /* Visualizers */
    .vis-box { background:var(--panel2); border:1px solid var(--border); border-radius:10px; padding:10px 12px; margin-bottom:10px; }
    .vis-head { display:flex; justify-content:space-between; font-size:0.78rem; color:var(--muted); margin-bottom:6px; }
    .bar-track { display:flex; width:100%; min-height:36px; border-radius:7px; overflow:hidden; border:1px solid var(--border); background:#070b12; }
    .seg { display:flex; flex-direction:column; justify-content:center; align-items:center; font-size:0.74rem; font-weight:700; color:#090d16; border-right:1px solid rgba(9,13,22,0.45); padding:2px; overflow:hidden; white-space:nowrap; transition:opacity 0.2s ease; }
    .seg small { font-size:0.65rem; font-weight:500; opacity:0.85; }
    .seg.idle { background:#334155; color:#cbd5e1; }
    .calc-wrap { overflow-x:auto; }
    table.calc-tbl { width:100%; border-collapse:collapse; font-size:0.8rem; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
    table.calc-tbl th, table.calc-tbl td { padding:6px 8px; border-bottom:1px solid var(--border); text-align:right; white-space:nowrap; }
    table.calc-tbl th { color:#7dd3fc; font-weight:700; text-transform:uppercase; font-size:0.72rem; background:#0b1220; }
    table.calc-tbl th:first-child, table.calc-tbl td:first-child { text-align:left; font-weight:700; color:#f8fafc; }
    table.calc-tbl tfoot td { color:#34d399; font-weight:700; border-top:1px solid #38bdf8; border-bottom:none; }
    .plots { display:grid; grid-template-columns:repeat(auto-fit, minmax(380px, 1fr)); gap:14px; margin-top:14px; }
    .plot-card { background:#020617; border:1px solid var(--border); border-radius:10px; overflow:hidden; display:flex; flex-direction:column; transition:border-color .15s ease, transform .15s ease; }
    .plot-card:hover { border-color:var(--accent); transform:translateY(-2px); }
    .plot-card-head { display:flex; justify-content:space-between; align-items:center; gap:8px; padding:8px 12px; font-size:12px; font-weight:600; color:#e2e8f0; border-bottom:1px solid var(--border); background:#0f172a; }
    .plot-card-head span.sub { font-size:11px; font-weight:400; color:var(--muted); }
    .plot-card img { width:100%; display:block; background:#fff; cursor:zoom-in; }
    .plot-modal { position:fixed; inset:0; background:rgba(2,6,23,.88); display:flex; align-items:center; justify-content:center; z-index:9998; padding:24px; }
    .plot-modal.hidden { display:none; }
    .plot-modal-inner { max-width:94vw; max-height:92vh; background:#0f172a; border:1px solid var(--border); border-radius:12px; padding:12px; display:flex; flex-direction:column; gap:10px; }
    .plot-modal-head { display:flex; justify-content:space-between; align-items:center; gap:12px; font-size:13px; font-weight:600; color:#f8fafc; }
    .plot-modal-inner img { max-width:90vw; max-height:80vh; border-radius:8px; background:#fff; object-fit:contain; }
    .m6-summary-box { margin-top:12px; padding:12px; background:#020617; border:1px solid var(--border); border-radius:8px; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:12px; color:#cbd5e1; white-space:pre-wrap; max-height:260px; overflow:auto; display:none; }
    .m6-summary-box.visible { display:block; }
    @media (max-width: 860px) { .layout { grid-template-columns:1fr; } .plots { grid-template-columns:1fr; } }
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
        <span class="brand-sub">by Saad, Javeria &amp; Ezzah</span>
      </div>
      <div class="state-strip">
        <span id="st-proc" class="pill">Processes: 0</span>
        <span id="st-banker" class="pill">Banker's: None</span>
        <span id="st-ram" class="pill">RAM: Uninit</span>
        <span id="st-page" class="pill">Page: 4096 B</span>
        <span id="status" class="pill">Ready</span>
      </div>
      <div class="hdr-actions">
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
            <span class="cli-badge">↑/↓ History • Ctrl+L Clear • Exact CLI Engine</span>
          </div>
          <form class="cli-bar" onsubmit="event.preventDefault(); runInput();">
            <span class="cli-prompt">minios&gt;</span>
            <input id="cmd" placeholder="Type CLI command here (e.g., load workloads/sample.csv, sched rr 4, bankers workloads/bankers.txt)..." autofocus />
            <button id="runBtn" class="btn pri" type="submit">Run Command</button>
            <button class="btn sec" type="button" onclick="clearConsole()">Clear</button>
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
          <div id="out" class="console"><div class="c-txt">MiniOS CLI ready. Type any command above (use ↑/↓ for command history) or pick a module below.</div></div>
        </div>

        <div class="card">
          <div id="tab-m0" class="panel active">
            <h2>M0 · Process Control Block &amp; Hierarchy</h2>
            <p class="guide-note">Step 1: Load <code>workloads/sample.csv</code> or spawn processes, then inspect <code>ps</code>, fork children, or view the transition log.</p>
            <div class="row">
              <label class="fld"><span>Workload CSV File</span><input id="m0-file" value="workloads/sample.csv" style="width:210px" /></label>
              <button class="btn pri" onclick="runCmd('load ' + val('m0-file'))">Load CSV</button>
              <button class="btn sec" onclick="runCmd('ps')">Show ps</button>
              <button class="btn sec" onclick="runCmd('ps --tree')">Show Tree</button>
              <button class="btn sec" onclick="runCmd('log')">Transition Log</button>
            </div>
            <div class="row">
              <label class="fld"><span>Name</span><input id="m0-name" placeholder="name" value="worker" style="width:100px" /></label>
              <label class="fld"><span>Arrival</span><input id="m0-arr" type="number" value="0" style="width:75px" /></label>
              <label class="fld"><span>Burst</span><input id="m0-burst" type="number" value="5" style="width:75px" /></label>
              <label class="fld"><span>Priority</span><input id="m0-prio" type="number" value="2" style="width:75px" /></label>
              <button class="btn" onclick="runCmd(`spawn ${val('m0-name')} ${val('m0-arr')} ${val('m0-burst')} ${val('m0-prio')}`)">Spawn</button>
              <label class="fld"><span>Target PID</span><input id="m0-pid" type="number" value="1" style="width:75px" /></label>
              <button class="btn sec" onclick="runCmd('fork ' + val('m0-pid'))">Fork PID</button>
              <button class="btn sec" onclick="runCmd('kill ' + val('m0-pid'))">Kill PID</button>
            </div>
          </div>

          <div id="tab-m1" class="panel">
            <h2>M1 · Tick-Driven CPU Scheduler</h2>
            <p class="guide-note">Load processes in M0 first, then choose a scheduling policy. Enable <b>Detail</b> to print the Arrival/Burst/CT/TAT/WT/RT breakdown.</p>
            <div class="row">
              <label class="fld"><span>Algorithm</span>
                <select id="m1-algo">
                  <option value="fcfs">FCFS (First-Come First-Served)</option>
                  <option value="sjf">SJF (Shortest Job First)</option>
                  <option value="srtf">SRTF (Preemptive SJF)</option>
                  <option value="rr" selected>RR (Round Robin)</option>
                  <option value="priority">Priority (Non-preemptive)</option>
                  <option value="mlfq">MLFQ (3-Queue Stretch)</option>
                </select>
              </label>
              <label class="fld"><span>Quantum (RR)</span><input id="m1-q" type="number" value="4" min="1" style="width:85px" /></label>
              <label class="chk"><input type="checkbox" id="m1-preempt" /> Preempt</label>
              <label class="chk"><input type="checkbox" id="m1-aging" /> Aging</label>
              <label class="chk"><input type="checkbox" id="m1-fair" checked /> Fairness</label>
              <label class="chk"><input type="checkbox" id="m1-detail" checked /> Detail</label>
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
              <label class="fld"><span>Banker's State File</span><input id="m3-file" value="workloads/bankers.txt" style="width:210px" /></label>
              <button class="btn pri" onclick="runCmd('bankers ' + val('m3-file'))">Load &amp; Check Safety</button>
              <button class="btn sec" onclick="runCmd('detect')">Run Detect</button>
            </div>
            <div class="row">
              <label class="fld"><span>Process PID</span><input id="m3-pid" type="number" value="1" style="width:85px" /></label>
              <label class="fld"><span>Request Vector (r1 r2 r3)</span><input id="m3-vec" value="1 0 2" style="width:160px" /></label>
              <button class="btn" onclick="runCmd(`request ${val('m3-pid')} ${val('m3-vec')}`)">Submit Request</button>
              <button class="btn sec" onclick="runCmd('request 0 0 2 0')">Test Unsafe (P0: 0 2 0)</button>
            </div>
          </div>

          <div id="tab-m4" class="panel">
            <h2>M4 · Memory Allocation, Paging, TLB &amp; Page Replacement</h2>
            <p class="guide-note">Initialize RAM and test First/Best/Worst Fit with the live RAM bar, or test paging translation, 4-entry LRU TLB, and Belady's anomaly.</p>
            <div class="row">
              <label class="fld"><span>RAM Size (KB)</span><input id="m4-ram" type="number" value="100" style="width:95px" /></label>
              <button class="btn pri" onclick="runCmd('mem init ' + val('m4-ram'))">Init RAM</button>
              <label class="fld"><span>PID</span><input id="m4-pid" type="number" value="1" style="width:70px" /></label>
              <label class="fld"><span>Block (KB)</span><input id="m4-kb" type="number" value="25" style="width:80px" /></label>
              <label class="fld"><span>Fit Strategy</span><select id="m4-fit"><option value="first">first</option><option value="best" selected>best</option><option value="worst">worst</option></select></label>
              <button class="btn" onclick="runCmd(`malloc ${val('m4-pid')} ${val('m4-kb')} ${val('m4-fit')}`)">Malloc</button>
              <button class="btn sec" onclick="runCmd('free ' + val('m4-pid'))">Free PID</button>
              <button class="btn sec" onclick="runCmd('mem --visual')">Refresh RAM</button>
            </div>
            <div class="row">
              <label class="fld"><span>Page Size (Bytes)</span><input id="m4-psize" type="number" value="4096" style="width:105px" /></label>
              <button class="btn sec" onclick="runCmd('pagesize ' + val('m4-psize'))">Set Pagesize</button>
              <label class="fld"><span>Page Table Frames</span><input id="m4-pt" value="5 2 7 1" style="width:130px" /></label>
              <button class="btn sec" onclick="runCmd(`pagetable ${val('m4-pid')} ${val('m4-pt')}`)">Set Pagetable</button>
              <label class="fld"><span>Logical Addr</span><input id="m4-addr" type="number" value="9000" style="width:100px" /></label>
              <button class="btn" onclick="runCmd(`translate ${val('m4-pid')} ${val('m4-addr')}`)">Translate</button>
              <button class="btn sec" onclick="runCmd('tlb')">TLB Stats</button>
            </div>
            <div class="row">
              <label class="fld"><span>Replacement</span><select id="m4-rep"><option value="fifo">FIFO</option><option value="lru">LRU</option><option value="opt">OPT</option></select></label>
              <label class="fld"><span>Frames</span><input id="m4-frames" type="number" value="3" style="width:75px" /></label>
              <label class="fld"><span>Reference String</span><input id="m4-refs" value="1 2 3 4 1 2 5 1 2 3 4 5" style="width:230px" /></label>
              <button class="btn sec" onclick="runCmd(`pagerep ${val('m4-rep')} ${val('m4-frames')} ${val('m4-refs')}`)">Run Page Replacement</button>
            </div>
          </div>

          <div id="tab-m5" class="panel">
            <h2>M5 · Linux /proc Kernel Validation</h2>
            <p class="guide-note">Launches 3 CPU-bound &amp; 3 I/O-bound processes with nice 0, 5, 10 and reads <code>/proc/&lt;pid&gt;/status</code> &amp; <code>stat</code>.</p>
            <div class="row">
              <button class="btn pri" onclick="runCmd('probe')">Run 1-Core Probe (~5s)</button>
              <button class="btn sec" onclick="runCmd('probe --all-cores')">Run All-Cores (Stretch)</button>
              <button class="btn sec" onclick="runCmd('probe --sched batch')">Run SCHED_BATCH (Stretch)</button>
              <button class="btn" onclick="viewM5Results()">View Saved probe.csv &amp; system.txt</button>
            </div>
          </div>

          <div id="tab-m6" class="panel">
            <h2>M6 · Multi-Seed Benchmark, Little's Law &amp; Plots</h2>
            <p class="guide-note">Generates 50-process CPU-heavy, interactive, and mixed workloads across 10+ seeds into <code>results/bench.csv</code> and renders plots.</p>
            <div class="row">
              <label class="fld"><span>Seeds (&gt;=10)</span><input id="m6-seeds" type="number" value="10" min="10" style="width:90px" /></label>
              <button class="btn pri" onclick="runCmd('bench ' + val('m6-seeds'))">Run Benchmark</button>
              <button class="btn sec" onclick="viewM6Summary()">Show Summary &amp; Little's Law</button>
              <button class="btn" onclick="generatePlots()">Generate &amp; Show Plots</button>
            </div>
            <pre id="m6SummaryBox" class="m6-summary-box"></pre>
            <div id="plots" class="plots"></div>
          </div>
        </div>

        <div class="card">
          <div class="vis-box">
            <div class="vis-head"><span>CPU Gantt Timeline</span><span id="ganttMeta">Run any scheduler in M1</span></div>
            <div id="ganttBar" class="bar-track"><div class="seg idle" style="width:100%">No schedule yet</div></div>
          </div>
          <div class="vis-box">
            <div class="vis-head"><span>Schedule Calculation Breakdown (ARR, BURST, FIRST, CT, TAT, WT, RT)</span><span id="calcMeta">Run any sched policy</span></div>
            <div class="calc-wrap">
              <table id="calcTbl" class="calc-tbl">
                <thead>
                  <tr><th>PID</th><th>Arrival</th><th>Burst</th><th>Prio</th><th>First Run</th><th>CT</th><th>TAT (CT - ARR)</th><th>WT (TAT - BURST)</th><th>RT (FIRST - ARR)</th></tr>
                </thead>
                <tbody id="calcBody"><tr><td colspan="9" style="text-align:center;color:#94a3b8">No scheduling run yet. Load sample.csv and run any scheduler.</td></tr></tbody>
                <tfoot id="calcFoot"></tfoot>
              </table>
            </div>
          </div>
          <div class="vis-box">
            <div class="vis-head"><span>Physical RAM Map</span><span id="ramMeta">Run mem init / malloc in M4</span></div>
            <div id="ramBar" class="bar-track"><div class="seg idle" style="width:100%">Memory uninitialized</div></div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <div id="plotModal" class="plot-modal hidden" onclick="if (event.target === this) closePlotModal()">
    <div class="plot-modal-inner">
      <div class="plot-modal-head">
        <span id="plotModalTitle">Analysis Plot</span>
        <button class="btn" onclick="closePlotModal()">Close</button>
      </div>
      <img id="plotModalImg" src="" alt="Expanded analysis plot" />
    </div>
  </div>

  <script>
    const PALETTE = ['#38bdf8', '#34d399', '#facc15', '#f472b6', '#a78bfa', '#fb923c', '#2dd4bf', '#f87171'];
    let animTimer = null;
    const cmdHistory = [];
    let histIdx = -1;

    function val(id) { return document.getElementById(id).value.trim(); }
    function colorFor(label) {
      if (label === 'IDLE' || label === 'FREE') return null;
      let h = 0;
      for (let i = 0; i < label.length; i++) h = (h * 31 + label.charCodeAt(i)) >>> 0;
      return PALETTE[h % PALETTE.length];
    }

    function appendConsole(cmdLabel, outText) {
      const box = document.getElementById('out');
      if (cmdLabel) {
        const cmdEl = document.createElement('div');
        cmdEl.className = 'c-cmd';
        cmdEl.textContent = 'minios> ' + cmdLabel;
        box.appendChild(cmdEl);
      }
      const lines = (outText || '(ok)').split('\\n');
      lines.forEach(line => {
        const div = document.createElement('div');
        if (line.startsWith('ERR ') || line.startsWith('DENIED') || line.startsWith('INVALID:') || line === 'UNSAFE') {
          div.className = 'c-err';
        } else if (line.startsWith('SAFE:') || line.startsWith('GRANTED') || line.startsWith('Loaded ') || line.startsWith('SYNC ') || line.startsWith('Saved ')) {
          div.className = 'c-ok';
        } else {
          div.className = 'c-txt';
        }
        div.textContent = line;
        box.appendChild(div);
      });
      box.scrollTop = box.scrollHeight;
    }

    function clearConsole() {
      document.getElementById('out').innerHTML = '<div class="c-txt">Console cleared.</div>';
    }

    async function refreshState() {
      try {
        const res = await fetch('/api/state');
        const s = await res.json();
        document.getElementById('st-proc').textContent = 'Processes: ' + s.processes;
        document.getElementById('st-banker').textContent = "Banker's: " + s.banker;
        document.getElementById('st-ram').textContent = 'RAM: ' + (s.ram_kb > 0 ? s.ram_kb + ' KB' : 'Uninit');
        document.getElementById('st-page').textContent = 'Page: ' + s.page_size + ' B';
      } catch (_) {}
    }

    function setBusy(busy, label) {
      const st = document.getElementById('status');
      const btn = document.getElementById('runBtn');
      st.textContent = busy ? ('Running: ' + label + '...') : 'Ready';
      st.classList.toggle('busy', busy);
      btn.disabled = busy;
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
    window.addEventListener('DOMContentLoaded', () => { playBootSplash(); refreshState(); loadExistingPlots(); });

    function showTab(id, btn) {
      document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
      document.querySelectorAll('.nav button').forEach(b => b.classList.remove('active'));
      document.getElementById('tab-' + id).classList.add('active');
      btn.classList.add('active');
      if (id === 'm6') loadExistingPlots();
    }

    function runSchedForm() {
      const algo = val('m1-algo');
      let cmd = 'sched ' + algo + (algo === 'rr' ? ' ' + val('m1-q') : '');
      if (document.getElementById('m1-preempt').checked) cmd += ' --preempt';
      if (document.getElementById('m1-aging').checked) cmd += ' --aging';
      if (document.getElementById('m1-fair').checked) cmd += ' --fairness';
      if (document.getElementById('m1-detail').checked) cmd += ' --detail';
      runCmd(cmd, document.getElementById('m1-anim').checked);
    }

    async function refreshScheduleTable() {
      try {
        const res = await fetch('/api/last-schedule');
        const data = await res.json();
        const body = document.getElementById('calcBody');
        const foot = document.getElementById('calcFoot');
        const meta = document.getElementById('calcMeta');
        if (!data.available) {
          meta.textContent = 'Run any sched policy';
          body.innerHTML = '<tr><td colspan="9" style="text-align:center;color:#94a3b8">No scheduling run yet. Load sample.csv and run any scheduler.</td></tr>';
          foot.innerHTML = '';
          return;
        }
        const qLbl = data.quantum ? ` (q=${data.quantum})` : '';
        meta.textContent = `Policy: ${data.algo.toUpperCase()}${qLbl} • CPU Util: ${data.cpu_util.toFixed(2)}% • Throughput: ${data.throughput.toFixed(2)} • Switches: ${data.switches}`;
        body.innerHTML = data.rows.map(r => `<tr>
          <td>${r.name} (PID ${r.pid})</td>
          <td>${r.arrival}</td>
          <td>${r.burst}</td>
          <td>${r.priority}</td>
          <td>${r.first_run}</td>
          <td>${r.completion}</td>
          <td>${r.completion} - ${r.arrival} = <b>${r.turnaround}</b></td>
          <td>${r.turnaround} - ${r.burst} = <b>${r.waiting}</b></td>
          <td>${r.first_run} - ${r.arrival} = <b>${r.response}</b></td>
        </tr>`).join('');
        foot.innerHTML = `<tr>
          <td colspan="6" style="text-align:left">Averages across ${data.rows.length} processes</td>
          <td>AVG_TAT = ${data.avg_tat.toFixed(2)}</td>
          <td>AVG_WT = ${data.avg_wt.toFixed(2)}</td>
          <td>AVG_RT = ${data.avg_rt.toFixed(2)}</td>
        </tr>`;
      } catch (_) {}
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
      setBusy(true, cmd);
      try {
        const res = await fetch('/api/exec', {
          method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({command:cmd})
        });
        const data = await res.json();
        const out = data.output || '(ok)';
        appendConsole(cmd, out);
        renderGantt(out, animateGantt || cmd.includes('--animate'));
        renderRam(out);
        if (/^(mem init|malloc |free )/.test(cmd) && !out.startsWith('ERR ')) {
          const mres = await fetch('/api/exec', {
            method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({command:'mem'})
          });
          const mdata = await mres.json();
          if (mdata.output) renderRam(mdata.output);
        }
        await refreshState();
        await refreshScheduleTable();
      } finally {
        setBusy(false, '');
      }
    }

    async function viewM5Results() {
      setBusy(true, 'loading M5 results');
      try {
        const res = await fetch('/api/m5-results');
        const data = await res.json();
        appendConsole('cat results/probe.csv results/system.txt', data.output);
      } finally {
        setBusy(false, '');
      }
    }

    const PLOT_META = {
      'avg_wt_by_algo_workload.png': ['Waiting Time (95% CI)', 'Core benchmark across workloads'],
      'rr_quantum_sweep.png': ['RR Quantum Sensitivity', 'Context switches & WT trade-off'],
      'response_vs_turnaround.png': ['Response vs Turnaround', 'Interactive vs batch balance'],
      'littles_law_occupancy.png': ["Little's Law Validation", 'Predicted L = lambda*W vs simulated L_sim'],
      'policy_tradeoff_heatmap.png': ['Policy Trade-Off Heatmap', 'Normalized AVG_WT, AVG_TAT, AVG_RT & switches'],
      'probe_linux_validation.png': ['Linux /proc Validation', 'Host scheduler ctxt & preemption probe'],
    };

    function openPlotModal(src, title) {
      document.getElementById('plotModalTitle').textContent = title;
      document.getElementById('plotModalImg').src = src;
      document.getElementById('plotModal').classList.remove('hidden');
    }

    function closePlotModal() {
      document.getElementById('plotModal').classList.add('hidden');
    }

    document.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape') closePlotModal();
    });

    function renderPlotCards(plots) {
      const container = document.getElementById('plots');
      if (!plots || !plots.length) {
        container.innerHTML = '<div style="grid-column:1/-1;padding:18px;border:1px dashed var(--border);border-radius:8px;color:var(--muted);font-size:13px">No plots generated yet. Click <b>Generate &amp; Show Plots</b> to render charts from <code>results/bench.csv</code>.</div>';
        return;
      }
      const ts = Date.now();
      container.innerHTML = plots.map(p => {
        const meta = PLOT_META[p] || [p, 'Generated analysis chart'];
        const url = `/plots/${p}?t=${ts}`;
        return `<div class="plot-card">
          <div class="plot-card-head"><span>${meta[0]}</span><span class="sub">${meta[1]} (click to zoom)</span></div>
          <img src="${url}" alt="${meta[0]}" onclick="openPlotModal('${url}', '${meta[0].replace(/'/g, '')}')" />
        </div>`;
      }).join('');
    }

    async function loadExistingPlots() {
      try {
        const res = await fetch('/api/plots');
        const data = await res.json();
        renderPlotCards(data.plots || []);
      } catch (_) {}
    }

    async function viewM6Summary() {
      setBusy(true, 'analysis.py --summary-only');
      try {
        const res = await fetch('/api/m6-summary');
        const data = await res.json();
        const box = document.getElementById('m6SummaryBox');
        box.textContent = data.output || '(no output)';
        box.classList.add('visible');
        appendConsole('python3 analysis.py --summary-only', data.output);
      } finally {
        setBusy(false, '');
      }
    }

    async function generatePlots() {
      setBusy(true, 'analysis.py');
      try {
        const res = await fetch('/api/plots', { method:'POST' });
        const data = await res.json();
        if (data.error) { appendConsole('python3 analysis.py', 'ERR PLOTS: ' + data.error); return; }
        renderPlotCards(data.plots);
        appendConsole('python3 analysis.py', `Generated ${data.plots.length} plots in results/plots/`);
      } finally {
        setBusy(false, '');
      }
    }

    function runInput() {
      const el = document.getElementById('cmd');
      const c = el.value.trim();
      if (!c) return;
      cmdHistory.push(c);
      histIdx = cmdHistory.length;
      el.value = '';
      runCmd(c);
    }

    document.getElementById('cmd').addEventListener('keydown', (ev) => {
      const el = ev.target;
      if (ev.key === 'ArrowUp') {
        ev.preventDefault();
        if (histIdx > 0) histIdx--;
        if (cmdHistory[histIdx] !== undefined) el.value = cmdHistory[histIdx];
      } else if (ev.key === 'ArrowDown') {
        ev.preventDefault();
        if (histIdx < cmdHistory.length - 1) { histIdx++; el.value = cmdHistory[histIdx]; }
        else { histIdx = cmdHistory.length; el.value = ''; }
      } else if (ev.ctrlKey && ev.key.toLowerCase() === 'l') {
        ev.preventDefault();
        clearConsole();
      }
    });
  </script>
</body>
</html>
"""


def _find_analysis_script() -> Path | None:
    """Locate root analysis.py for M6 plot generation."""
    candidate = Path("analysis.py")
    return candidate if candidate.is_file() else None


def _read_last_schedule_json() -> dict[str, object]:
    """Serialize the latest ScheduleResult for the Web UI calculation breakdown table."""
    # Lecture concept (Lecture 7, Ch. 6 / Bonus UI): Exposing ARR, BURST, FIRST, CT, TAT, WT, RT metrics
    with EXEC_LOCK:
        res = scheduler.get_last_schedule()
        if res is None:
            return {"available": False}
        return {
            "available": True,
            "algo": res.algo,
            "quantum": res.quantum,
            "avg_wt": res.avg_wt,
            "avg_tat": res.avg_tat,
            "avg_rt": res.avg_rt,
            "cpu_util": res.cpu_util,
            "throughput": res.throughput,
            "switches": res.switches,
            "rows": [
                {
                    "pid": m.pid,
                    "name": m.name,
                    "arrival": m.arrival,
                    "burst": m.burst,
                    "priority": m.priority,
                    "first_run": m.first_run,
                    "completion": m.completion,
                    "turnaround": m.turnaround,
                    "waiting": m.waiting,
                    "response": m.response,
                }
                for m in res.metrics
            ],
        }


def _read_state_snapshot() -> dict[str, object]:
    """Read current PCB count, Banker's status, RAM KB, and page size under EXEC_LOCK."""
    with EXEC_LOCK:
        procs = pcb.get_process_table()
        bstate = banker.get_state()
        return {
            "processes": len(procs),
            "banker": f"P={bstate.num_processes}" if bstate is not None else "None",
            "ram_kb": getattr(memory, "_TOTAL_KB", 0),
            "page_size": getattr(memory, "_PAGE_SIZE", 4096),
        }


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
    """Create the HTTP handler bound to MiniOS's shell dispatcher, state, and M5/M6 data."""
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
            # Lecture concept (Bonus interactive UI): Serve HTML dashboard, live OS state & M5/M6 outputs
            path_only = self.path.split("?", 1)[0]
            if path_only in ("/", "/index.html"):
                self._send_bytes(_INDEX_HTML.encode("utf-8"), "text/html; charset=utf-8")
                return

            if path_only == "/api/state":
                self._send_json(_read_state_snapshot())
                return

            if path_only == "/api/last-schedule":
                self._send_json(_read_last_schedule_json())
                return

            if path_only == "/api/m5-results":
                parts: list[str] = []
                for name in ("probe.csv", "probe_all_cores.csv", "system.txt"):
                    p = Path("results") / name
                    if p.is_file():
                        parts.append(f"=== results/{name} ===\n{p.read_text(encoding='utf-8').strip()}")
                self._send_json({"output": "\n\n".join(parts) or "No M5 probe results yet. Run 'probe' first."})
                return

            if path_only == "/api/m6-summary":
                script = _find_analysis_script()
                if script is None:
                    self._send_json({"output": "ERR IO: analysis.py not found."})
                    return
                if not Path("results/bench.csv").is_file():
                    with EXEC_LOCK:
                        execute_line("bench")
                res = subprocess.run(
                    [sys.executable, str(script), "--summary-only"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self._send_json({"output": res.stdout.strip() or res.stderr.strip()})
                return

            if path_only == "/api/plots":
                plots = sorted(p.name for p in _PLOTS_DIR.glob("*.png")) if _PLOTS_DIR.is_dir() else []
                self._send_json({"plots": plots})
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
