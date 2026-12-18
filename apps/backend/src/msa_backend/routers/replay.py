"""Public-safe offline replay endpoints; never invoke a model or provider."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from msa_backend.replay import load_replay

router = APIRouter(prefix="/demo/replay", tags=["demo"])


@router.get("")
def replay_artifact() -> dict[str, object]:
    return load_replay()


@router.get("/{step}")
def replay_frame(step: int) -> dict[str, object]:
    artifact = load_replay()
    if step < 1 or step > len(artifact["frames"]):
        raise HTTPException(404, "replay step unavailable")
    return {
        "artifact_version": artifact["artifact_version"],
        "evidence_class": artifact["evidence_class"],
        "step": step,
        "frame": artifact["frames"][step - 1],
    }


@router.get("/view/page", response_class=HTMLResponse)
def replay_page() -> str:
    """Small static viewer; only the bundled artifact endpoint supplies data."""
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Material supply replay</title><main><h1>Shipment replay</h1>
<p>SYNTHETIC retrospective data. No live LLM calls.</p>
<button id="previous" type="button">Previous</button>
<button id="next" type="button">Next</button><pre id="frame"></pre></main>
<script>
let artifact, step = 0;
function show() {
  const f = artifact.frames[step];
  document.getElementById('frame').textContent =
    `${artifact.artifact_version} | ${artifact.shipment_id} | ${step + 1}/8\n` +
    `${f.at} | ${f.kind} | ${f.stage || ''}`;
}
document.getElementById('previous').onclick = () => { step = Math.max(0, step - 1); show(); };
document.getElementById('next').onclick = () => { step = Math.min(7, step + 1); show(); };
fetch('/demo/replay').then(r => r.json()).then(x => { artifact = x; show(); });
</script></html>"""
