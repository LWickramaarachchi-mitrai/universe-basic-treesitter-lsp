"""
graph_app.py  —  PickBasic Graph Explorer
==========================================
Web frontend for the Neo4j dependency graph.
Zero extra dependencies — uses Python stdlib HTTP server only.

Run:   python graph_app.py
Open:  http://localhost:5001
"""

from __future__ import annotations

import io
import json
import os
import queue
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse, unquote

REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)

from universe_basic_lsp.graph_store import GraphStore
from universe_basic_lsp.workspace_indexer import index_workspace

PORT = 5001

# ── HTML ──────────────────────────────────────────────────────────────────────

HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>PickBasic Graph Explorer</title>
<script src="https://d3js.org/d3.v7.min.js"></script>
<style>
  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

  body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    background: #0d1117; color: #c9d1d9;
    display: flex; flex-direction: column; height: 100vh; overflow: hidden;
  }

  /* ── Header ── */
  header {
    background: #161b22; border-bottom: 1px solid #30363d;
    padding: 0 20px; height: 52px;
    display: flex; align-items: center; gap: 14px; flex-shrink: 0;
  }
  header h1 { font-size: 16px; font-weight: 600; color: #f0f6fc; }
  .badge {
    background: #1f6feb; color: #fff; font-size: 11px;
    padding: 2px 8px; border-radius: 12px; font-weight: 500;
  }
  .header-spacer { flex: 1; }
  .neo4j-link {
    font-size: 12px; color: #58a6ff; text-decoration: none;
    padding: 5px 10px; border: 1px solid #30363d; border-radius: 6px;
  }
  .neo4j-link:hover { background: #161b22; }

  /* ── Layout ── */
  .main { display: flex; flex: 1; overflow: hidden; }

  /* ── Sidebar ── */
  .sidebar {
    width: 270px; min-width: 270px; background: #161b22;
    border-right: 1px solid #30363d;
    display: flex; flex-direction: column; overflow-y: auto;
  }
  .s-section { padding: 16px; border-bottom: 1px solid #30363d; }
  .s-section h3 {
    font-size: 11px; font-weight: 600; color: #8b949e;
    text-transform: uppercase; letter-spacing: 0.8px; margin-bottom: 12px;
  }

  /* Inputs & buttons */
  input[type="text"] {
    width: 100%; padding: 7px 10px;
    background: #0d1117; border: 1px solid #30363d; border-radius: 6px;
    color: #c9d1d9; font-size: 13px; outline: none; font-family: inherit;
  }
  input[type="text"]:focus { border-color: #1f6feb; box-shadow: 0 0 0 3px rgba(31,111,235,0.15); }

  .btn {
    width: 100%; padding: 8px 12px; border: none; border-radius: 6px;
    font-size: 13px; font-weight: 500; cursor: pointer;
    margin-top: 8px; transition: filter 0.15s; font-family: inherit;
  }
  .btn:hover:not(:disabled) { filter: brightness(1.12); }
  .btn:disabled { opacity: 0.45; cursor: not-allowed; }
  .btn-blue   { background: #1f6feb; color: #fff; }
  .btn-red    { background: #b91c1c; color: #fff; }
  .btn-ghost  { background: #21262d; color: #c9d1d9; border: 1px solid #30363d; }

  /* Stats */
  .stats-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .stat-card {
    background: #0d1117; border: 1px solid #30363d; border-radius: 8px;
    padding: 10px 8px; text-align: center;
  }
  .stat-val { font-size: 22px; font-weight: 700; color: #58a6ff; line-height: 1; }
  .stat-lbl { font-size: 11px; color: #8b949e; margin-top: 4px; }

  /* Progress */
  #progress-box {
    margin-top: 10px; background: #0d1117; border: 1px solid #30363d;
    border-radius: 6px; padding: 8px 10px; font-size: 11px; color: #8b949e;
    font-family: 'Consolas', monospace; max-height: 160px; overflow-y: auto;
    white-space: pre-wrap; word-break: break-all; display: none; line-height: 1.5;
  }
  #progress-box .ok   { color: #3fb950; }
  #progress-box .err  { color: #f85149; }
  #progress-box .info { color: #58a6ff; }

  /* Legend */
  .legend { display: flex; flex-direction: column; gap: 7px; }
  .legend-row { display: flex; align-items: center; gap: 9px; font-size: 12px; }
  .legend-dot { width: 11px; height: 11px; border-radius: 50%; flex-shrink: 0; }

  /* ── Graph canvas ── */
  .canvas-wrap { flex: 1; position: relative; overflow: hidden; background: #0d1117; }
  #graph-svg { width: 100%; height: 100%; display: block; }

  #empty-state {
    position: absolute; top: 50%; left: 50%; transform: translate(-50%,-50%);
    text-align: center; pointer-events: none;
  }
  #empty-state .es-icon { font-size: 56px; margin-bottom: 14px; opacity: 0.5; }
  #empty-state p { font-size: 14px; color: #8b949e; }

  /* Graph elements */
  .link { stroke-opacity: 0.35; }
  .link.lit { stroke-opacity: 0.9; }
  .link.include-edge { stroke-dasharray: 6, 3; stroke-opacity: 0.5; }
  .link.include-edge.lit { stroke-opacity: 1; }
  .node-label { font-size: 10px; fill: #8b949e; pointer-events: none; }
  .inc-label  { font-size: 10px; fill: #d29922; pointer-events: none; font-style: italic; }

  /* ── Detail panel ── */
  .detail {
    width: 280px; min-width: 280px; background: #161b22;
    border-left: 1px solid #30363d;
    display: none; flex-direction: column; overflow-y: auto;
  }
  .detail.open { display: flex; }
  .detail-head { padding: 16px; border-bottom: 1px solid #30363d; }
  .detail-head h2 { font-size: 15px; font-weight: 600; color: #f0f6fc; word-break: break-all; }
  .detail-head .d-path { font-size: 11px; color: #8b949e; margin-top: 5px; word-break: break-all; }
  .detail-head .d-module {
    display: inline-block; font-size: 11px; font-weight: 500;
    padding: 2px 8px; border-radius: 10px; margin-top: 6px;
  }
  .detail-body { padding: 14px; flex: 1; }
  .d-section { margin-bottom: 18px; }
  .d-section h4 {
    font-size: 11px; font-weight: 600; color: #8b949e;
    text-transform: uppercase; letter-spacing: 0.8px; margin-bottom: 9px;
  }
  .d-item {
    background: #0d1117; border: 1px solid #30363d; border-radius: 6px;
    padding: 8px 10px; margin-bottom: 5px; cursor: pointer;
    transition: border-color 0.15s;
  }
  .d-item:hover { border-color: #58a6ff; }
  .d-item .d-name { font-size: 13px; font-weight: 500; color: #c9d1d9; }
  .d-item .d-meta { font-size: 11px; color: #8b949e; margin-top: 3px; }
  .empty-msg { font-size: 12px; color: #484f58; font-style: italic; }

  /* ── Tooltip ── */
  #tooltip {
    position: fixed; background: #161b22; border: 1px solid #30363d;
    border-radius: 8px; padding: 10px 14px;
    pointer-events: none; opacity: 0; transition: opacity 0.12s;
    font-size: 12px; z-index: 999; max-width: 260px;
  }
  .tt-name { font-weight: 600; color: #f0f6fc; margin-bottom: 4px; }
  .tt-path { color: #8b949e; font-size: 11px; word-break: break-all; }
  .tt-stat { color: #3fb950; font-size: 11px; margin-top: 5px; }
</style>
</head>
<body>

<!-- Header -->
<header>
  <span style="font-size:22px">🔷</span>
  <h1>PickBasic Graph Explorer</h1>
  <span class="badge">Phase 2 — Enterprise Graph</span>
  <div class="header-spacer"></div>
  <a class="neo4j-link" href="http://localhost:7474" target="_blank">🗄 Neo4j Browser ↗</a>
</header>

<div class="main">

  <!-- Sidebar -->
  <div class="sidebar">

    <!-- Index -->
    <div class="s-section">
      <h3>Index Codebase</h3>
      <input type="text" id="dir-input"
             placeholder="Paste directory path…"
             value="C:\Users\lwickramaarachchi\Documents\govenence\code\code"/>
      <button class="btn btn-blue" id="btn-index" onclick="startIndex()">⚡ Index Directory</button>
      <button class="btn btn-red"  id="btn-clear" onclick="clearGraph()">🗑 Clear Graph</button>
      <div id="progress-box"></div>
    </div>

    <!-- Stats -->
    <div class="s-section">
      <h3>Graph Stats</h3>
      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-val" id="s-files">–</div>
          <div class="stat-lbl">Files</div>
        </div>
        <div class="stat-card">
          <div class="stat-val" id="s-subs">–</div>
          <div class="stat-lbl">Subroutines</div>
        </div>
        <div class="stat-card">
          <div class="stat-val" id="s-edges">–</div>
          <div class="stat-lbl">Call Edges</div>
        </div>
        <div class="stat-card">
          <div class="stat-val" id="s-stubs">–</div>
          <div class="stat-lbl">Unresolved</div>
        </div>
        <div class="stat-card" style="grid-column:span 2">
          <div class="stat-val" id="s-includes" style="color:#d29922">–</div>
          <div class="stat-lbl">$INCLUDE Edges</div>
        </div>
      </div>
      <button class="btn btn-ghost" onclick="loadAll()" style="margin-top:10px">🔄 Refresh</button>
    </div>

    <!-- Search -->
    <div class="s-section">
      <h3>Search Nodes</h3>
      <input type="text" id="search-input" placeholder="Subroutine name…"
             oninput="filterNodes(this.value)"/>
    </div>

    <!-- Legend -->
    <div class="s-section">
      <h3>Legend — Modules</h3>
      <div class="legend" id="legend-box"></div>
    </div>

    <!-- Node / Edge types -->
    <div class="s-section">
      <h3>Legend — Types</h3>
      <div class="legend">
        <div class="legend-row">
          <svg width="14" height="14"><circle cx="7" cy="7" r="6" fill="#58a6ff"/></svg>
          <span>Subroutine / Function</span>
        </div>
        <div class="legend-row">
          <svg width="14" height="14"><rect x="2" y="2" width="10" height="10"
            transform="rotate(45 7 7)" fill="#d29922" rx="1"/></svg>
          <span>$INCLUDE target</span>
        </div>
        <div class="legend-row" style="margin-top:6px">
          <svg width="28" height="14"><line x1="0" y1="7" x2="28" y2="7"
            stroke="#58a6ff" stroke-width="2"/></svg>
          <span>CALL dependency</span>
        </div>
        <div class="legend-row">
          <svg width="28" height="14"><line x1="0" y1="7" x2="28" y2="7"
            stroke="#d29922" stroke-width="2" stroke-dasharray="5,3"/></svg>
          <span>$INCLUDE dependency</span>
        </div>
      </div>
    </div>

  </div>

  <!-- Graph canvas -->
  <div class="canvas-wrap" id="canvas-wrap">
    <div id="empty-state">
      <div class="es-icon">🕸️</div>
      <p>Index a directory to see<br>the dependency graph</p>
    </div>
    <svg id="graph-svg"></svg>
  </div>

  <!-- Detail panel -->
  <div class="detail" id="detail-panel">
    <div class="detail-head">
      <h2 id="d-name">—</h2>
      <div class="d-path" id="d-path">—</div>
      <div class="d-module" id="d-module"></div>
    </div>
    <div class="detail-body">
      <div class="d-section">
        <h4>Called By &nbsp;<span id="callers-ct" style="color:#58a6ff"></span></h4>
        <div id="callers-list"></div>
      </div>
      <div class="d-section">
        <h4>Calls &nbsp;<span id="callees-ct" style="color:#58a6ff"></span></h4>
        <div id="callees-list"></div>
      </div>
      <div class="d-section" id="includes-section">
        <h4 style="color:#d29922">$INCLUDE &nbsp;<span id="includes-ct"></span></h4>
        <div id="includes-list"></div>
      </div>
    </div>
  </div>

</div>

<!-- Tooltip -->
<div id="tooltip">
  <div class="tt-name" id="tt-name"></div>
  <div class="tt-path" id="tt-path"></div>
  <div class="tt-stat" id="tt-stat"></div>
</div>

<script>
// ── Colour scheme ────────────────────────────────────────────────────────────
const MODULE_COLORS = {
  'SCRART':               '#1f6feb',
  'Insurance':            '#238636',
  'BEDS':                 '#d29922',
  'Collection Invoicing': '#8957e5',
  'Standing Orders':      '#cf222e',
  'my-work':              '#1a7f64',
  'STUB':                 '#484f58',
};
const FALLBACK = '#58a6ff';

function getModule(fp) {
  if (!fp) return 'STUB';
  return fp.replace(/\\/g, '/').split('/')[0] || 'STUB';
}
function nodeColor(fp) {
  return MODULE_COLORS[getModule(fp)] || FALLBACK;
}

// Build legend
const legendBox = document.getElementById('legend-box');
Object.entries(MODULE_COLORS).forEach(([name, color]) => {
  legendBox.innerHTML += `<div class="legend-row">
    <div class="legend-dot" style="background:${color}"></div>
    <span>${name}</span></div>`;
});

// ── D3 state ─────────────────────────────────────────────────────────────────
let svgEl, gEl, simulation;
let allNodes = [], allEdges = [];
let nodeEls, linkEls;

function initSVG() {
  const container = document.getElementById('canvas-wrap');
  const W = container.clientWidth, H = container.clientHeight;
  d3.select('#graph-svg').selectAll('*').remove();
  svgEl = d3.select('#graph-svg');

  // Zoom
  const zoom = d3.zoom().scaleExtent([0.05, 5])
    .on('zoom', e => gEl.attr('transform', e.transform));
  svgEl.call(zoom);

  // Arrow markers per module colour + one for includes
  const defs = svgEl.append('defs');
  Object.entries(MODULE_COLORS).forEach(([name, color]) => {
    const id = 'arr-' + name.replace(/\s/g, '_');
    defs.append('marker')
      .attr('id', id).attr('viewBox', '0 -4 8 8')
      .attr('refX', 22).attr('refY', 0)
      .attr('markerWidth', 5).attr('markerHeight', 5)
      .attr('orient', 'auto')
      .append('path').attr('d', 'M0,-4L8,0L0,4').attr('fill', color);
  });
  defs.append('marker')
    .attr('id', 'arr-default').attr('viewBox', '0 -4 8 8')
    .attr('refX', 22).attr('refY', 0)
    .attr('markerWidth', 5).attr('markerHeight', 5)
    .attr('orient', 'auto')
    .append('path').attr('d', 'M0,-4L8,0L0,4').attr('fill', FALLBACK);
  // Amber marker for $INCLUDE edges
  defs.append('marker')
    .attr('id', 'arr-include').attr('viewBox', '0 -4 8 8')
    .attr('refX', 18).attr('refY', 0)
    .attr('markerWidth', 5).attr('markerHeight', 5)
    .attr('orient', 'auto')
    .append('path').attr('d', 'M0,-4L8,0L0,4').attr('fill', '#d29922');

  gEl = svgEl.append('g');

  // Click on background → deselect
  svgEl.on('click', () => {
    clearSelection();
    document.getElementById('detail-panel').classList.remove('open');
  });

  return { W, H };
}

function renderGraph(data) {
  allNodes = data.nodes;
  allEdges = data.edges;
  if (!allNodes.length) return;

  document.getElementById('empty-state').style.display = 'none';
  const { W, H } = initSVG();

  // Degree for sizing
  const inDeg = {}, outDeg = {};
  allEdges.forEach(e => {
    outDeg[e.source] = (outDeg[e.source] || 0) + 1;
    inDeg[e.target]  = (inDeg[e.target]  || 0) + 1;
  });
  const totalDeg = id => (inDeg[id] || 0) + (outDeg[id] || 0);
  const radius   = id => Math.max(7, Math.min(22, 7 + totalDeg(id) * 1.4));

  // Links — solid for CALLS, dashed amber for INCLUDES
  linkEls = gEl.append('g').attr('class', 'links')
    .selectAll('line').data(allEdges).join('line')
    .attr('class', d => d.type === 'includes' ? 'link include-edge' : 'link')
    .attr('stroke', d => {
      if (d.type === 'includes') return '#d29922';
      const src = allNodes.find(n => n.id === d.source || n.id === d.source?.id);
      return src ? nodeColor(src.file_path) : FALLBACK;
    })
    .attr('stroke-width', d => d.type === 'includes' ? 1.0 : 1.2)
    .attr('marker-end', d => {
      if (d.type === 'includes') return 'url(#arr-include)';
      const src = allNodes.find(n => n.id === (d.source?.id || d.source));
      const mod = src ? getModule(src.file_path) : '';
      const id  = 'arr-' + mod.replace(/\s/g, '_');
      return `url(#${MODULE_COLORS[mod] ? id : 'arr-default'})`;
    });

  // Node groups — circles for subroutines, diamonds for $INCLUDE nodes
  nodeEls = gEl.append('g').attr('class', 'nodes')
    .selectAll('g').data(allNodes, d => d.id).join('g')
    .attr('class', 'node-g')
    .style('cursor', 'pointer')
    .call(d3.drag()
      .on('start', (e, d) => { if (!e.active) simulation.alphaTarget(0.3).restart(); d.fx=d.x; d.fy=d.y; })
      .on('drag',  (e, d) => { d.fx=e.x; d.fy=e.y; })
      .on('end',   (e, d) => { if (!e.active) simulation.alphaTarget(0); d.fx=null; d.fy=null; })
    )
    .on('click',     (e, d) => { e.stopPropagation(); selectNode(d); })
    .on('mouseover', (e, d) => { showTip(e, d, totalDeg); })
    .on('mousemove', moveTip)
    .on('mouseout',  hideTip);

  // Circles for subroutine nodes
  nodeEls.filter(d => d.type !== 'include')
    .append('circle')
    .attr('r', d => radius(d.id))
    .attr('fill',   d => nodeColor(d.file_path))
    .attr('stroke', d => d3.color(nodeColor(d.file_path)).brighter(0.8))
    .attr('stroke-width', 1.5);

  // Diamonds for $INCLUDE nodes
  nodeEls.filter(d => d.type === 'include')
    .append('rect')
    .attr('width', 18).attr('height', 18)
    .attr('x', -9).attr('y', -9)
    .attr('transform', 'rotate(45)')
    .attr('fill', '#d29922')
    .attr('stroke', '#f0b429')
    .attr('stroke-width', 1.5);

  // Labels — subroutines below circle, include targets in italic amber
  nodeEls.filter(d => d.type !== 'include')
    .append('text')
    .attr('class', 'node-label')
    .attr('y', d => radius(d.id) + 13)
    .attr('text-anchor', 'middle')
    .text(d => d.id.length > 18 ? d.id.slice(0, 16) + '…' : d.id);

  nodeEls.filter(d => d.type === 'include')
    .append('text')
    .attr('class', 'inc-label')
    .attr('y', 24)
    .attr('text-anchor', 'middle')
    .text(d => {
      const lbl = d.label || d.id;
      return lbl.length > 16 ? lbl.slice(0, 14) + '…' : lbl;
    });

  // Force simulation — include nodes repel less (they cluster near their users)
  simulation = d3.forceSimulation(allNodes)
    .force('link',    d3.forceLink(allEdges).id(d => d.id)
                        .distance(d => d.type === 'includes' ? 70 : 100)
                        .strength(d => d.type === 'includes' ? 0.3 : 0.5))
    .force('charge',  d3.forceManyBody().strength(-220))
    .force('center',  d3.forceCenter(W / 2, H / 2))
    .force('collide', d3.forceCollide(d => (d.type === 'include' ? 14 : radius(d.id)) + 10))
    .on('tick', tick);
}

function tick() {
  linkEls
    .attr('x1', d => d.source.x).attr('y1', d => d.source.y)
    .attr('x2', d => d.target.x).attr('y2', d => d.target.y);
  nodeEls.attr('transform', d => `translate(${d.x},${d.y})`);
}

// ── Selection / highlight ─────────────────────────────────────────────────────
function clearSelection() {
  if (!nodeEls) return;
  nodeEls.selectAll('circle').attr('opacity', 1);
  nodeEls.selectAll('text').attr('opacity', 1);
  linkEls.attr('opacity', 1).classed('lit', false);
}

function selectNode(d) {
  clearSelection();
  // Dim everything not connected
  const connected = new Set([d.id]);
  linkEls.each(l => {
    const sid = l.source.id || l.source;
    const tid = l.target.id || l.target;
    if (sid === d.id) connected.add(tid);
    if (tid === d.id) connected.add(sid);
  });
  nodeEls.selectAll('circle').attr('opacity', n => connected.has(n.id) ? 1 : 0.15);
  nodeEls.selectAll('text').attr('opacity',   n => connected.has(n.id) ? 1 : 0.1);
  linkEls.attr('opacity', l => {
    const sid = l.source.id || l.source;
    const tid = l.target.id || l.target;
    return (sid === d.id || tid === d.id) ? 1 : 0.05;
  }).classed('lit', l => {
    const sid = l.source.id || l.source;
    const tid = l.target.id || l.target;
    return sid === d.id || tid === d.id;
  });
  loadDetail(d.id);
}

// ── Search filter ─────────────────────────────────────────────────────────────
function filterNodes(val) {
  if (!nodeEls) return;
  const q = val.trim().toUpperCase();
  nodeEls.selectAll('circle').attr('opacity', d => !q || d.id.includes(q) ? 1 : 0.1);
  nodeEls.selectAll('text').attr('opacity',   d => !q || d.id.includes(q) ? 1 : 0.05);
  if (linkEls) linkEls.attr('opacity', !q ? 1 : 0.05);
}

// ── Tooltip ───────────────────────────────────────────────────────────────────
function showTip(e, d, degFn) {
  document.getElementById('tt-name').textContent = d.id;
  if (d.type === 'include') {
    document.getElementById('tt-path').textContent = '$INCLUDE target';
    document.getElementById('tt-stat').textContent =
      `included by ${degFn(d.id)} subroutine(s)`;
  } else {
    document.getElementById('tt-path').textContent = d.file_path || 'Unresolved external stub';
    document.getElementById('tt-stat').textContent =
      `${degFn(d.id)} connections · ${getModule(d.file_path)}`;
  }
  document.getElementById('tooltip').style.opacity = 1;
  moveTip(e);
}
function moveTip(e) {
  const t = document.getElementById('tooltip');
  t.style.left = (e.clientX + 16) + 'px';
  t.style.top  = (e.clientY - 8)  + 'px';
}
function hideTip() { document.getElementById('tooltip').style.opacity = 0; }

// ── Detail panel ──────────────────────────────────────────────────────────────
async function loadDetail(name) {
  const r = await fetch('/api/node/' + encodeURIComponent(name));
  const d = await r.json();
  const mod = getModule(d.file_path);
  const color = MODULE_COLORS[mod] || FALLBACK;

  document.getElementById('d-name').textContent = d.name;
  document.getElementById('d-path').textContent = d.file_path || 'External / unresolved';
  const modEl = document.getElementById('d-module');
  modEl.textContent = mod;
  modEl.style.background = color + '33';
  modEl.style.color = color;

  document.getElementById('callers-ct').textContent = d.callers.length;
  document.getElementById('callees-ct').textContent = d.callees.length;

  document.getElementById('callers-list').innerHTML = d.callers.length
    ? d.callers.map(c => `
        <div class="d-item" onclick="jumpTo('${c.name}')">
          <div class="d-name">${c.name}</div>
          <div class="d-meta">${shortPath(c.file_path)} &nbsp;·&nbsp; line ${c.line}</div>
        </div>`).join('')
    : '<div class="empty-msg">Nobody calls this</div>';

  document.getElementById('callees-list').innerHTML = d.callees.length
    ? d.callees.map(c => `
        <div class="d-item" onclick="jumpTo('${c.name}')">
          <div class="d-name">${c.name}</div>
          <div class="d-meta">${shortPath(c.file_path)}</div>
        </div>`).join('')
    : '<div class="empty-msg">Calls nothing indexed</div>';

  // $INCLUDE section
  const incSection = document.getElementById('includes-section');
  if (d.includes && d.includes.length) {
    document.getElementById('includes-ct').textContent = d.includes.length;
    document.getElementById('includes-list').innerHTML = d.includes.map(i => `
      <div class="d-item" style="border-color:#d2992244">
        <div class="d-name" style="color:#d29922">${i.path}</div>
        <div class="d-meta">line ${i.line}</div>
      </div>`).join('');
    incSection.style.display = 'block';
  } else {
    incSection.style.display = 'none';
  }

  document.getElementById('detail-panel').classList.add('open');
}

function shortPath(fp) {
  if (!fp) return 'unresolved';
  const parts = fp.replace(/\\/g, '/').split('/');
  return parts.slice(-2).join('/');
}

function jumpTo(name) {
  const d = allNodes.find(n => n.id === name);
  if (d) selectNode(d);
}

// ── API ───────────────────────────────────────────────────────────────────────
async function loadStats() {
  try {
    const r = await fetch('/api/stats');
    const d = await r.json();
    document.getElementById('s-files').textContent    = d.files;
    document.getElementById('s-subs').textContent     = d.subroutines;
    document.getElementById('s-edges').textContent    = d.edges;
    document.getElementById('s-stubs').textContent    = d.stubs;
    document.getElementById('s-includes').textContent = d.includes ?? '–';
  } catch (_) {}
}

async function loadGraph() {
  try {
    const r = await fetch('/api/graph');
    const d = await r.json();
    if (d.nodes && d.nodes.length) renderGraph(d);
  } catch (_) {}
}

async function loadAll() { await loadStats(); await loadGraph(); }

async function startIndex() {
  const path = document.getElementById('dir-input').value.trim();
  if (!path) return;

  const btn = document.getElementById('btn-index');
  const box = document.getElementById('progress-box');
  btn.disabled = true;
  btn.textContent = '⏳ Indexing…';
  box.style.display = 'block';
  box.innerHTML = '<span class="info">Starting indexer…</span>\n';

  try {
    const resp = await fetch('/api/index', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path })
    });
    const reader = resp.body.getReader();
    const dec = new TextDecoder();
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      const text = dec.decode(value);
      // colour-code lines
      text.split('\n').forEach(line => {
        if (!line.trim()) return;
        let cls = '';
        if (line.startsWith('  ✓')) cls = 'ok';
        else if (line.startsWith('  ✗') || line.includes('ERROR')) cls = 'err';
        else if (line.startsWith('Found') || line.startsWith('Resolv') || line.startsWith('Done')) cls = 'info';
        box.innerHTML += cls ? `<span class="${cls}">${escHtml(line)}</span>\n` : escHtml(line) + '\n';
        box.scrollTop = box.scrollHeight;
      });
    }
  } catch (e) {
    box.innerHTML += `<span class="err">Connection error: ${e}</span>\n`;
  }

  btn.disabled = false;
  btn.textContent = '⚡ Index Directory';
  await loadAll();
}

async function clearGraph() {
  if (!confirm('Clear the entire Neo4j graph? This cannot be undone.')) return;
  await fetch('/api/clear', { method: 'POST' });
  ['s-files','s-subs','s-edges','s-stubs','s-includes'].forEach(id => document.getElementById(id).textContent = '0');
  document.getElementById('empty-state').style.display = 'block';
  d3.select('#graph-svg').selectAll('*').remove();
  document.getElementById('detail-panel').classList.remove('open');
}

function escHtml(s) {
  return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

// ── Boot ──────────────────────────────────────────────────────────────────────
window.addEventListener('load', loadAll);
</script>
</body>
</html>"""


# ── HTTP Handler ──────────────────────────────────────────────────────────────

class Handler(BaseHTTPRequestHandler):

    def log_message(self, fmt, *args):
        pass  # silence access logs

    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', len(body))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path

        if path == '/':
            body = HTML.encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', len(body))
            self.end_headers()
            self.wfile.write(body)

        elif path == '/api/stats':
            try:
                store = GraphStore()
                with store._driver.session() as s:
                    files    = s.run("MATCH (f:File) RETURN count(f) AS n").single()["n"]
                    subs     = s.run("MATCH (s:Subroutine) RETURN count(s) AS n").single()["n"]
                    edges    = s.run("MATCH ()-[r:CALLS]->() RETURN count(r) AS n").single()["n"]
                    stubs    = s.run("MATCH (s:Subroutine) WHERE s.file_path IS NULL RETURN count(s) AS n").single()["n"]
                    includes = s.run("MATCH ()-[r:INCLUDES]->() RETURN count(r) AS n").single()["n"]
                store.close()
                self.send_json({"files": files, "subroutines": subs, "edges": edges,
                                "stubs": stubs, "includes": includes})
            except Exception as e:
                self.send_json({"files": 0, "subroutines": 0, "edges": 0,
                                "stubs": 0, "includes": 0, "error": str(e)})

        elif path == '/api/graph':
            try:
                store = GraphStore()
                with store._driver.session() as s:
                    # ── Subroutine nodes (involved in any relationship) ────────
                    node_rows = s.run("""
                        MATCH (sub:Subroutine)
                        WHERE (sub)-[:CALLS]-() OR ()-[:CALLS]->(sub)
                           OR ()-[:CONTAINS]->(sub)
                        RETURN sub.name AS id, sub.file_path AS file_path
                    """)
                    nodes = [{"id": r["id"], "file_path": r["file_path"],
                              "type": "subroutine"} for r in node_rows]

                    # ── CALL edges ─────────────────────────────────────────────
                    edge_rows = s.run("""
                        MATCH (a:Subroutine)-[r:CALLS]->(b:Subroutine)
                        RETURN a.name AS source, b.name AS target,
                               r.line AS line
                    """)
                    edges = [{"source": r["source"], "target": r["target"],
                              "line": r["line"], "type": "calls"} for r in edge_rows]

                    # ── Include nodes + INCLUDES edges ─────────────────────────
                    # Bridge via File→Subroutine so includes attach to subroutine nodes
                    inc_rows = s.run("""
                        MATCH (f:File)-[r:INCLUDES]->(inc:Include)
                        MATCH (f)-[:CONTAINS]->(sub:Subroutine)
                        RETURN sub.name AS sub_id,
                               inc.path AS inc_id,
                               r.line   AS line
                    """)
                    inc_node_ids = {}
                    for r in inc_rows:
                        inc_node_ids[r["inc_id"]] = True
                        edges.append({"source": r["sub_id"], "target": r["inc_id"],
                                      "line": r["line"], "type": "includes"})

                    for iid in inc_node_ids:
                        # Short display name: last token of "WWINSERT RBO.H" → "RBO.H"
                        nodes.append({"id": iid, "file_path": None,
                                      "type": "include",
                                      "label": iid.split()[-1] if iid else iid})

                store.close()
                self.send_json({"nodes": nodes, "edges": edges})
            except Exception as e:
                self.send_json({"nodes": [], "edges": [], "error": str(e)})

        elif path.startswith('/api/node/'):
            name = unquote(path[len('/api/node/'):]).upper()
            try:
                store = GraphStore()
                with store._driver.session() as s:
                    node = s.run(
                        "MATCH (s:Subroutine {name:$n}) RETURN s.name AS name, s.file_path AS fp",
                        n=name
                    ).single()
                    callers = list(s.run("""
                        MATCH (c:Subroutine)-[r:CALLS]->(s:Subroutine {name:$n})
                        RETURN c.name AS name, c.file_path AS file_path, r.line AS line
                        ORDER BY c.name
                    """, n=name))
                    callees = list(s.run("""
                        MATCH (s:Subroutine {name:$n})-[:CALLS]->(c:Subroutine)
                        RETURN c.name AS name, c.file_path AS file_path
                        ORDER BY c.name
                    """, n=name))
                    # Also return $INCLUDE targets for this subroutine's file
                    inc_node = None
                    if node and node["fp"]:
                        inc_rows = list(s.run("""
                            MATCH (f:File {path:$fp})-[r:INCLUDES]->(inc:Include)
                            RETURN inc.path AS path, r.line AS line
                            ORDER BY inc.path
                        """, fp=node["fp"]))
                    else:
                        # Maybe it's an Include node being clicked
                        inc_rows = []
                        inc_node = s.run(
                            "MATCH (inc:Include {path:$n}) RETURN inc.path AS path",
                            n=name
                        ).single()
                store.close()
                self.send_json({
                    "name":      node["name"] if node else name,
                    "file_path": node["fp"]   if node else None,
                    "node_type": "include" if (inc_node and not node) else "subroutine",
                    "callers":   [{"name": r["name"], "file_path": r["file_path"],
                                   "line": r["line"]} for r in callers],
                    "callees":   [{"name": r["name"], "file_path": r["file_path"]}
                                  for r in callees],
                    "includes":  [{"path": r["path"], "line": r["line"]}
                                  for r in inc_rows],
                })
            except Exception as e:
                self.send_json({"name": name, "file_path": None, "callers": [], "callees": [], "error": str(e)})

        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(length)

        if path == '/api/clear':
            try:
                store = GraphStore()
                with store._driver.session() as s:
                    s.run("MATCH (n) DETACH DELETE n")
                store.close()
                self.send_json({"ok": True})
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)})

        elif path == '/api/index':
            data      = json.loads(body)
            dir_path  = data.get('path', '').strip()

            # Stream indexer output back line by line via a queue
            q = queue.Queue()

            def run_indexer():
                if not Path(dir_path).exists():
                    q.put(f"  ✗ Path not found: {dir_path}\n")
                    q.put(None)
                    return
                try:
                    store = GraphStore()

                    class QueueWriter:
                        def write(self, txt):
                            if txt and txt.strip():
                                q.put(txt if txt.endswith('\n') else txt + '\n')
                        def flush(self): pass

                    old = sys.stdout
                    sys.stdout = QueueWriter()
                    try:
                        index_workspace(dir_path, store)
                    finally:
                        sys.stdout = old
                    store.close()
                except Exception as ex:
                    q.put(f"  ✗ ERROR: {ex}\n")
                finally:
                    q.put(None)  # sentinel

            t = threading.Thread(target=run_indexer, daemon=True)
            t.start()

            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Transfer-Encoding', 'chunked')
            self.end_headers()

            while True:
                item = q.get()
                if item is None:
                    break
                chunk = item.encode()
                self.wfile.write(f"{len(chunk):X}\r\n".encode())
                self.wfile.write(chunk)
                self.wfile.write(b"\r\n")
                self.wfile.flush()

            # Final empty chunk
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
            t.join()

        else:
            self.send_response(404)
            self.end_headers()


# ── Main ──────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    server = HTTPServer(('localhost', PORT), Handler)
    print(f"PickBasic Graph Explorer")
    print(f"  Open  →  http://localhost:{PORT}")
    print(f"  Neo4j →  http://localhost:7474")
    print(f"  Press Ctrl+C to stop\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
