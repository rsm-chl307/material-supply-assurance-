"""Public-safe offline replay endpoints; never invoke a model, provider or database."""

import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from msa_backend.errors import ApiError
from msa_backend.replay import ReplayIntegrityError, load_replay

router = APIRouter(prefix="/demo/replay", tags=["demo"])
logger = logging.getLogger("msa_backend.replay")


def _artifact() -> dict[str, Any]:
    """Serve only a verified artifact; any integrity failure makes the replay unavailable."""
    try:
        return load_replay()
    except (OSError, ReplayIntegrityError) as exc:
        logger.error("replay artifact rejected: %s", exc)
        raise ApiError(503, "replay_unavailable", "Replay artifact failed verification") from exc


@router.get("")
def replay_artifact() -> dict[str, Any]:
    return _artifact()


@router.get("/{step}")
def replay_frame(step: int) -> dict[str, Any]:
    """One frame with the panels visible at that moment (decision panels from the decision)."""
    artifact = _artifact()
    if step < 1 or step > len(artifact["frames"]):
        raise HTTPException(404, "replay step unavailable")
    frame = artifact["frames"][step - 1]
    point = artifact["decision_point"]
    visible = frame["shortage_forecast_id"] is not None
    return {
        "artifact_version": artifact["artifact_version"],
        "evidence_class": artifact["evidence_class"],
        "entity": artifact["entity"],
        "step": step,
        "frame": frame,
        "shortage_forecast": point["shortage_forecast"] if visible else None,
        "recommendations": point["recommendations"] if visible else [],
        "outcome": artifact["outcome"] if step == len(artifact["frames"]) else None,
    }


@router.get("/view/page", response_class=HTMLResponse)
def replay_page() -> str:
    """Small static viewer; only the bundled artifact endpoint supplies data (text-only DOM)."""
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Material supply replay</title>
<style>body{font-family:sans-serif;max-width:60rem;margin:1rem auto;padding:0 1rem}
section{border:1px solid #ccc;border-radius:4px;padding:.5rem 1rem;margin:.5rem 0}
h2{font-size:1rem;margin:.3rem 0}pre{white-space:pre-wrap;margin:.2rem 0}</style>
<main><h1>Shipment replay</h1>
<p>SYNTHETIC retrospective data. No live LLM calls. Not a real-world accuracy claim.</p>
<button id="previous" type="button">Previous</button>
<button id="next" type="button">Next</button>
<section><h2>Timeline</h2><pre id="frame"></pre></section>
<section><h2>ETA (Physical Arrival vs Available-to-Use)</h2><pre id="eta"></pre></section>
<section><h2>Shortage risk</h2><pre id="shortage"></pre></section>
<section><h2>Advisory recommendations</h2><pre id="advice"></pre></section>
<section><h2>Incoming quality / compliance</h2><pre id="compliance"></pre></section>
</main>
<script>
let artifact, step = 0;
const put = (id, text) => { document.getElementById(id).textContent = text; };
function eta(label, p, resolved, check) {
  if (!p) return `${label}: resolved${resolved ? '' : ' (no forecast)'}`;
  if (p.availability !== 'AVAILABLE') return `${label}: UNKNOWN (${p.unknown_reason || ''})`;
  return `${label}: P50 ${p.p50} | P80 ${p.p80} | P90 ${p.p90}` +
    (check ? `\\n  actual ${check.actual_at}; P50 error ${check.p50_error_days} d` : '');
}
function show() {
  const f = artifact.frames[step], e = artifact.entity, d = artifact.decision_point;
  put('frame', `${artifact.artifact_version} | ${artifact.evidence_class} | ${e.shipment_line_id}` +
    ` | ${e.plant_id} x ${e.material_id}\\nstep ${step + 1}/8 | ${f.at} | ${f.kind} ` +
    `${f.stage || ''} | ${f.decision_phase}`);
  put('eta', eta('Physical Arrival', f.eta.physical_arrival, f.eta.physical_arrival_resolved,
    f.eta.physical_arrival_check) + '\\n' + eta('Available-to-Use', f.eta.available_to_use,
    f.eta.available_to_use_resolved, f.eta.available_to_use_check));
  const s = d.shortage_forecast;
  put('shortage', f.shortage_forecast_id ?
    `as of ${s.as_of}: P(shortage) ${s.shortage_probability}` +
    ` band ${s.risk_band} (optimistic ${s.shortage_probability_optimistic} ` +
    `${s.risk_band_optimistic}); first-shortage P50 ${s.first_shortage_p50}\\n${s.band_note}`
    : `Not computed before the decision point (${d.at}).`);
  put('advice', f.recommendation_ids.length ? d.recommendations.map(r =>
    `${r.action_type} ${r.status} | ${r.target.shipment_line_id || r.target.po_line_id} | ` +
    `${r.rule_id}${r.requires_human_approval ? ' | human approval required' : ''}`).join('\\n')
    : 'No recommendation before the decision point.');
  const c = f.compliance;
  put('compliance', `${c.status} | spec versions in force ${c.spec_versions_in_force.join(', ')}` +
    `\\n${artifact.compliance.document_note}`);
}
document.getElementById('previous').onclick = () => { step = Math.max(0, step - 1); show(); };
document.getElementById('next').onclick = () => { step = Math.min(7, step + 1); show(); };
fetch('/demo/replay').then(r => r.json()).then(x => { artifact = x; show(); });
</script></html>"""
