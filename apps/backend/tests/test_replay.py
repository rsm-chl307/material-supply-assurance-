"""Replay is fixed, versioned and independent of live LLM availability."""

from conftest import make_client
from msa_backend.replay import load_replay
from msa_backend.settings import Settings


def test_replay_with_llm_kill_switch_on() -> None:
    client = make_client(Settings())
    assert client.get("/live-llm/probe").status_code == 503
    artifact = client.get("/demo/replay")
    assert artifact.status_code == 200
    data = artifact.json()
    assert data == load_replay()
    assert data["evidence_class"] == "SYNTHETIC"
    assert data["seed"] == 20261218
    assert len(data["frames"]) == 8
    assert data["frames"][6]["kind"] == "PHYSICAL_ARRIVAL"
    assert data["frames"][7]["kind"] == "AVAILABLE_TO_USE"
    assert client.get("/demo/replay/8").json()["frame"] == data["frames"][7]
    assert client.get("/demo/replay/9").status_code == 404
    page = client.get("/demo/replay/view/page")
    assert page.status_code == 200
    assert "No live LLM calls" in page.text
