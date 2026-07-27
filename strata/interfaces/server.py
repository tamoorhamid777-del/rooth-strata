"""FastAPI web server + D3.js dashboard for Rooth Strata."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse

from strata import __version__
from strata.graph.connectors import MockConnector
from strata.graph.dag import CloudStateGraph
from strata.graph.diff import GraphDiffEngine
from strata.graph.discovery import ResourceDiscovery

app = FastAPI(
    title="Rooth Strata Dashboard",
    version=__version__,
    description="Autonomous Cloud State Reconciliation Engine",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:*", "http://127.0.0.1:*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def _get_data() -> tuple[ResourceDiscovery, CloudStateGraph]:
    connector = MockConnector()
    discovery = ResourceDiscovery(connector)
    resources = discovery.discover()
    graph = CloudStateGraph()
    graph.build(resources)
    return discovery, graph


# ── API Endpoints ──────────────────────────────────────────────────────────


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/api/graph")
def api_graph() -> JSONResponse:
    """Return the full cloud state graph as JSON."""
    _, graph = _get_data()
    return JSONResponse(content=json.loads(graph.to_json()))


@app.get("/api/resources")
def api_resources() -> JSONResponse:
    """Return all discovered resources."""
    discovery, _ = _get_data()
    return JSONResponse(content=[r.to_dict() for r in discovery.resources])


@app.get("/api/drift")
def api_drift() -> JSONResponse:
    """Return current drift items."""
    discovery, _ = _get_data()
    engine = GraphDiffEngine()
    items = engine.detect_drift(discovery.resources)
    return JSONResponse(content=[i.to_dict() for i in items])


@app.get("/api/finops")
def api_finops() -> JSONResponse:
    """Return FinOps orphaned resources."""
    discovery, _ = _get_data()
    orphaned = discovery.get_orphaned(14)
    total_savings = sum(r.cost_per_month for r in orphaned)
    return JSONResponse(
        content={
            "orphaned_count": len(orphaned),
            "total_monthly_savings": total_savings,
            "resources": [r.to_dict() for r in orphaned],
        }
    )


@app.get("/api/security")
def api_security() -> JSONResponse:
    """Return security violations."""
    from strata.autopilot.revert import AutoRevertEngine

    discovery, _ = _get_data()
    engine = AutoRevertEngine(dry_run=True)
    violations = engine.scan(discovery.resources)
    return JSONResponse(content=[v.to_dict() for v in violations])


@app.get("/api/reconcile/plan")
def api_reconcile_plan() -> JSONResponse:
    """Return the reconciliation plan."""
    from strata.autopilot.planner import ReconciliationPlanner
    from strata.autopilot.revert import AutoRevertEngine

    discovery, graph = _get_data()
    engine = GraphDiffEngine()
    drift_items = engine.detect_drift(discovery.resources)
    orphaned = discovery.get_orphaned(14)
    revert_engine = AutoRevertEngine(dry_run=True)
    violations = revert_engine.scan(discovery.resources)
    planner = ReconciliationPlanner(graph)
    plan = planner.build_plan(
        drift_items=drift_items, violations=violations, orphaned=orphaned, dry_run=True
    )
    return JSONResponse(content=plan.to_dict())


# ── Dashboard HTML ─────────────────────────────────────────────────────────

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Rooth Strata Dashboard</title>
<script src="https://d3js.org/d3.v7.min.js"></script>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: 'Segoe UI', system-ui, sans-serif; background: #0d1117; color: #e6edf3; }
  header { background: #161b22; border-bottom: 1px solid #30363d; padding: 12px 24px;
           display: flex; align-items: center; gap: 16px; }
  header h1 { font-size: 1.2rem; font-weight: 700; color: #58a6ff; }
  header .badge { background: #21262d; border: 1px solid #30363d; border-radius: 12px;
                  padding: 2px 10px; font-size: 0.75rem; color: #8b949e; }
  .layout { display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: auto auto;
            gap: 16px; padding: 16px; height: calc(100vh - 56px); }
  .panel { background: #161b22; border: 1px solid #30363d; border-radius: 8px;
           overflow: hidden; display: flex; flex-direction: column; }
  .panel-header { padding: 12px 16px; border-bottom: 1px solid #30363d;
                  display: flex; align-items: center; gap: 8px; font-weight: 600; font-size: 0.9rem; }
  .panel-body { flex: 1; overflow-y: auto; padding: 12px; }
  .graph-panel { grid-column: 1 / -1; }
  svg { width: 100%; height: 100%; }
  .node circle { stroke-width: 2; cursor: pointer; }
  .node text { font-size: 10px; fill: #e6edf3; pointer-events: none; }
  .link { stroke: #30363d; stroke-width: 1.5; fill: none; marker-end: url(#arrow); }
  .stat-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 12px; }
  .stat { background: #21262d; border-radius: 6px; padding: 12px; text-align: center; }
  .stat .value { font-size: 1.8rem; font-weight: 700; color: #58a6ff; }
  .stat .label { font-size: 0.75rem; color: #8b949e; margin-top: 4px; }
  .item { padding: 8px 0; border-bottom: 1px solid #21262d; font-size: 0.85rem; }
  .item:last-child { border-bottom: none; }
  .badge-risk { border-radius: 4px; padding: 1px 6px; font-size: 0.7rem; font-weight: 600; }
  .risk-critical { background: #3d1a1a; color: #f85149; }
  .risk-high { background: #3d2a1a; color: #e3b341; }
  .risk-medium { background: #3d3a1a; color: #d29922; }
  .risk-low { background: #1a3d1a; color: #3fb950; }
  .loading { color: #8b949e; text-align: center; padding: 24px; }
  .env-prod { color: #f85149; } .env-staging { color: #e3b341; } .env-dev { color: #3fb950; }
</style>
</head>
<body>
<header>
  <h1>🌐 Rooth Strata</h1>
  <span class="badge" id="version-badge">v0.1.0</span>
  <span class="badge" id="status-badge">● Live</span>
</header>
<div class="layout">
  <!-- Graph Panel -->
  <div class="panel graph-panel" style="height: 380px;">
    <div class="panel-header">🗺️ Cloud-Native State Graph</div>
    <div class="panel-body" id="graph-container" style="padding:0;">
      <div class="loading">Loading graph...</div>
    </div>
  </div>
  <!-- Drift Panel -->
  <div class="panel">
    <div class="panel-header">🔍 Drift Detection</div>
    <div class="panel-body" id="drift-panel"><div class="loading">Loading...</div></div>
  </div>
  <!-- FinOps Panel -->
  <div class="panel">
    <div class="panel-header">💰 FinOps</div>
    <div class="panel-body" id="finops-panel"><div class="loading">Loading...</div></div>
  </div>
  <!-- Security Panel -->
  <div class="panel">
    <div class="panel-header">🔒 Security</div>
    <div class="panel-body" id="security-panel"><div class="loading">Loading...</div></div>
  </div>
  <!-- Reconcile Panel -->
  <div class="panel">
    <div class="panel-header">⚙️ Reconciliation Plan</div>
    <div class="panel-body" id="reconcile-panel"><div class="loading">Loading...</div></div>
  </div>
</div>
<script>
const BASE = '';
const ENV_COLORS = { production: '#f85149', staging: '#e3b341', dev: '#3fb950', unknown: '#8b949e' };
const TYPE_COLORS = {
  aws_instance: '#58a6ff', aws_s3_bucket: '#3fb950', aws_db_instance: '#f85149',
  aws_lambda_function: '#d2a8ff', aws_sqs_queue: '#ffa657', aws_dynamodb_table: '#79c0ff',
  aws_security_group: '#ff7b72', aws_vpc: '#56d364', aws_eip: '#e3b341',
};

async function fetchJSON(url) {
  const r = await fetch(BASE + url);
  return r.json();
}

// ── Graph ──────────────────────────────────────────────────────────────────
async function renderGraph() {
  const data = await fetchJSON('/api/graph');
  const container = document.getElementById('graph-container');
  container.innerHTML = '';
  const W = container.clientWidth || 800, H = 340;
  const svg = d3.select(container).append('svg').attr('viewBox', `0 0 ${W} ${H}`);
  svg.append('defs').append('marker').attr('id','arrow').attr('viewBox','0 -5 10 10')
    .attr('refX',18).attr('refY',0).attr('markerWidth',6).attr('markerHeight',6)
    .attr('orient','auto').append('path').attr('d','M0,-5L10,0L0,5').attr('fill','#30363d');

  const sim = d3.forceSimulation(data.nodes)
    .force('link', d3.forceLink(data.edges).id(d => d.id).distance(100))
    .force('charge', d3.forceManyBody().strength(-200))
    .force('center', d3.forceCenter(W/2, H/2))
    .force('collision', d3.forceCollide(30));

  const link = svg.append('g').selectAll('line').data(data.edges).join('line')
    .attr('class','link');
  const node = svg.append('g').selectAll('g').data(data.nodes).join('g').attr('class','node')
    .call(d3.drag().on('start', (e,d) => { if(!e.active) sim.alphaTarget(0.3).restart(); d.fx=d.x; d.fy=d.y; })
      .on('drag', (e,d) => { d.fx=e.x; d.fy=e.y; })
      .on('end', (e,d) => { if(!e.active) sim.alphaTarget(0); d.fx=null; d.fy=null; }));
  node.append('circle').attr('r',14).attr('fill', d => TYPE_COLORS[d.resource_type] || '#58a6ff')
    .attr('stroke', d => d.iac_managed ? '#3fb950' : '#f85149');
  node.append('text').attr('dy','28').attr('text-anchor','middle').text(d => d.name.substring(0,12));
  node.append('title').text(d => `${d.name}\n${d.resource_type}\nenv: ${d.environment}\n$${d.cost_per_month}/mo`);

  sim.on('tick', () => {
    link.attr('x1',d=>d.source.x).attr('y1',d=>d.source.y).attr('x2',d=>d.target.x).attr('y2',d=>d.target.y);
    node.attr('transform', d => `translate(${Math.max(20,Math.min(W-20,d.x))},${Math.max(20,Math.min(H-20,d.y))})`);
  });
}

// ── Drift ──────────────────────────────────────────────────────────────────
async function renderDrift() {
  const items = await fetchJSON('/api/drift');
  const el = document.getElementById('drift-panel');
  if (!items.length) { el.innerHTML = '<div style="color:#3fb950;padding:16px">✅ No drift detected</div>'; return; }
  const counts = items.reduce((a,i) => { a[i.drift_type]=(a[i.drift_type]||0)+1; return a; }, {});
  let html = `<div class="stat-grid">
    <div class="stat"><div class="value">${items.length}</div><div class="label">Total Drift</div></div>
    <div class="stat"><div class="value" style="color:#3fb950">${counts.new||0}</div><div class="label">New</div></div>
    <div class="stat"><div class="value" style="color:#e3b341">${counts.modified||0}</div><div class="label">Modified</div></div>
    <div class="stat"><div class="value" style="color:#f85149">${counts.deleted||0}</div><div class="label">Deleted</div></div>
  </div>`;
  items.slice(0,8).forEach(i => {
    const rc = {critical:'risk-critical',high:'risk-high',medium:'risk-medium',low:'risk-low'}[i.risk_level]||'risk-low';
    html += `<div class="item"><strong>${i.resource_name}</strong> <span class="badge-risk ${rc}">${i.risk_level}</span>
      <br><small style="color:#8b949e">${i.resource_type} · ${i.drift_type}</small></div>`;
  });
  el.innerHTML = html;
}

// ── FinOps ─────────────────────────────────────────────────────────────────
async function renderFinOps() {
  const data = await fetchJSON('/api/finops');
  const el = document.getElementById('finops-panel');
  let html = `<div class="stat-grid">
    <div class="stat"><div class="value">${data.orphaned_count}</div><div class="label">Orphaned</div></div>
    <div class="stat"><div class="value" style="color:#3fb950">$${data.total_monthly_savings.toFixed(0)}</div><div class="label">Savings/mo</div></div>
    <div class="stat"><div class="value" style="color:#3fb950">$${(data.total_monthly_savings*12).toFixed(0)}</div><div class="label">Savings/yr</div></div>
    <div class="stat"><div class="value">${data.resources.length}</div><div class="label">Resources</div></div>
  </div>`;
  data.resources.slice(0,6).forEach(r => {
    const last = r.last_traffic ? r.last_traffic.substring(0,10) : 'Never';
    html += `<div class="item"><strong>${r.name}</strong> <span style="color:#e3b341">$${r.cost_per_month}/mo</span>
      <br><small style="color:#8b949e">${r.resource_type} · last traffic: ${last}</small></div>`;
  });
  el.innerHTML = html;
}

// ── Security ───────────────────────────────────────────────────────────────
async function renderSecurity() {
  const violations = await fetchJSON('/api/security');
  const el = document.getElementById('security-panel');
  if (!violations.length) { el.innerHTML = '<div style="color:#3fb950;padding:16px">✅ CIS Baseline Compliant</div>'; return; }
  const critical = violations.filter(v=>v.severity==='critical').length;
  let html = `<div class="stat-grid">
    <div class="stat"><div class="value" style="color:#f85149">${violations.length}</div><div class="label">Violations</div></div>
    <div class="stat"><div class="value" style="color:#f85149">${critical}</div><div class="label">Critical</div></div>
    <div class="stat"><div class="value" style="color:#3fb950">${violations.filter(v=>v.auto_reverted).length}</div><div class="label">Reverted</div></div>
    <div class="stat"><div class="value">${violations.filter(v=>v.severity==='high').length}</div><div class="label">High</div></div>
  </div>`;
  violations.slice(0,6).forEach(v => {
    const rc = {critical:'risk-critical',high:'risk-high',medium:'risk-medium',low:'risk-low'}[v.severity]||'risk-low';
    html += `<div class="item"><strong>${v.resource_name}</strong> <span class="badge-risk ${rc}">${v.severity}</span>
      <br><small style="color:#8b949e">[${v.rule_id}] ${v.description.substring(0,60)}</small></div>`;
  });
  el.innerHTML = html;
}

// ── Reconcile ──────────────────────────────────────────────────────────────
async function renderReconcile() {
  const plan = await fetchJSON('/api/reconcile/plan');
  const el = document.getElementById('reconcile-panel');
  const rc = {critical:'risk-critical',high:'risk-high',medium:'risk-medium',low:'risk-low'}[plan.total_risk]||'risk-low';
  let html = `<div class="stat-grid">
    <div class="stat"><div class="value">${plan.steps.length}</div><div class="label">Steps</div></div>
    <div class="stat"><div class="value"><span class="badge-risk ${rc}">${plan.total_risk}</span></div><div class="label">Risk</div></div>
    <div class="stat"><div class="value" style="color:#3fb950">$${plan.estimated_savings_monthly.toFixed(0)}</div><div class="label">Savings/mo</div></div>
    <div class="stat"><div class="value" style="color:${plan.requires_approval?'#f85149':'#3fb950'}">${plan.requires_approval?'Yes':'No'}</div><div class="label">Approval</div></div>
  </div>`;
  const ACTION_EMOJI = {revert:'🔒',create_pr:'📝',prune:'🗑️',update:'✏️',alert:'🚨',skip:'⏭️'};
  plan.steps.slice(0,6).forEach(s => {
    const emoji = ACTION_EMOJI[s.action] || '•';
    html += `<div class="item">${emoji} <strong>${s.resource_name}</strong>
      <br><small style="color:#8b949e">${s.description.substring(0,70)}</small></div>`;
  });
  if (plan.steps.length > 6) html += `<div class="item" style="color:#8b949e">... and ${plan.steps.length-6} more steps</div>`;
  el.innerHTML = html;
}

// ── Init ───────────────────────────────────────────────────────────────────
async function init() {
  await Promise.all([renderGraph(), renderDrift(), renderFinOps(), renderSecurity(), renderReconcile()]);
  document.getElementById('status-badge').textContent = '● Live';
}
init();
setInterval(init, 30000); // Refresh every 30s
</script>
</body>
</html>"""


@app.get("/", response_class=HTMLResponse)
def dashboard() -> HTMLResponse:
    """Serve the web dashboard."""
    return HTMLResponse(content=DASHBOARD_HTML)
