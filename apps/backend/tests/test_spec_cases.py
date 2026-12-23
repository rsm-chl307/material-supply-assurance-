"""Local SPEC review API (MVP steps 7-8); offline, temporary directories, SYNTHETIC files."""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Iterator
from importlib import resources
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from msa_backend.factory import create_app
from msa_backend.settings import Settings
from msa_backend.spec_cases import CaseStore, StoreError

SHEET = """Solar glass SG-111AR
Property,Unit,Guaranteed value
Thickness,mm,2.0 ± 0.10
PV transmittance,%,≥ 93.0
Overall bow,%,≤ 0.90
""".encode()
OCTETS = {"content-type": "application/octet-stream"}
MATERIAL = {
    "family": "SOLAR_GLASS",
    "variant": "FRONT_AR",
    "genre": "SUPPLIER_DATASHEET",
    "product": "SG-111AR",
}


@pytest.fixture(scope="module")
def register() -> Iterator[Path]:
    with resources.as_file(resources.files("synthetic_data.spec_v3") / "ctq_register.json") as p:
        yield Path(p)


def client(root: Path, register: Path, **kw: Any) -> TestClient:
    app = create_app(Settings(spec_data_dir=root, spec_register=register, **kw))
    return TestClient(
        app,
        raise_server_exceptions=False,
        base_url="http://localhost",
        client=("127.0.0.1", 5000),
    )


@pytest.fixture
def api(tmp_path: Path, register: Path) -> TestClient:
    return client(tmp_path / "cases", register)


def upload(api: TestClient, content: bytes = SHEET, name: str = "sheet.csv", **params: str) -> Any:
    query = {"filename": name, "actor": "Lin", "data_origin": "SYNTHETIC", **params}
    return api.post("/spec/cases", params=query, content=content, headers=OCTETS)


def post(api: TestClient, case: dict[str, Any], path: str, **body: Any) -> Any:
    payload = {"actor": "Lin", "expected_seq": case["seq"], **body}
    return api.post(f"/spec/cases/{case['case_id']}/{path}", json=payload)


def in_review(api: TestClient) -> dict[str, Any]:
    r = post(api, upload(api).json(), "material", **MATERIAL)
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()
    return out


def error(r: Any) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def outcome(case: dict[str, Any], ctq: str) -> str:
    return str(next(f["outcome"] for f in case["findings"] if f["ctq_id"] == ctq))


def test_disabled_unless_configured() -> None:
    app = create_app(Settings())
    c = TestClient(app, base_url="http://localhost", client=("127.0.0.1", 1))
    assert error(c.get("/spec/config")) == (503, "spec_review_disabled")


def test_full_review(api: TestClient) -> None:
    r = upload(api)
    assert r.status_code == 201
    case = r.json()
    assert case["status"] == "WAITING_MATERIAL"
    assert case["findings"] == []  # nothing is extracted before the confirmation
    assert case["material_guess"]["proposed"] == ["SOLAR_GLASS"]
    case = post(api, case, "material", **MATERIAL).json()
    assert outcome(case, "GL.TRANSMITTANCE") == "NEEDS_REVIEW"
    assert outcome(case, "GL.THICKNESS") == "PASS"
    correct = {"ctq_id": "GL.TRANSMITTANCE", "action": "CORRECT", "reason": "misread"}
    case = post(api, case, "reviews", **correct, value="≥ 94 %", cell="R4").json()
    assert outcome(case, "GL.TRANSMITTANCE") == "PASS"
    assert error(post(api, case, "sign-off", actor="Wu")) == (409, "open_items")
    for ctq in case["open_items"]:
        ask = {"ctq_id": ctq, "action": "ASK_SUPPLIER", "reason": "missing"}
        case = post(api, case, "reviews", **ask).json()
    assert error(post(api, case, "sign-off", actor="LIN")) == (409, "four_eyes")
    case = post(api, case, "sign-off", actor="Wu").json()
    assert case["status"] == "SIGNED_OFF"
    assert case["sign_off"]["outcome"] == case["outcome"] != "PASS"
    assert error(post(api, case, "reviews", **correct, value="≥ 95 %", cell="R4"))[0] == 409
    assert error(post(api, case, "material", **MATERIAL)) == (409, "signed_off")
    events = api.get(f"/spec/cases/{case['case_id']}/events").json()
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    assert {e["identity"] for e in events} == {"SELF_DECLARED"}
    assert api.get("/spec/cases").json()[0]["status"] == "SIGNED_OFF"


def test_state_survives_a_restart(tmp_path: Path, register: Path) -> None:
    case = in_review(client(tmp_path, register))
    again = client(tmp_path, register).get(f"/spec/cases/{case['case_id']}").json()
    assert again == case


def test_stale_page_cannot_overwrite(api: TestClient) -> None:
    case = in_review(api)
    ask = {"ctq_id": "GL.LENGTH", "action": "ASK_SUPPLIER", "reason": "missing"}
    assert post(api, case, "reviews", **ask).status_code == 200
    assert error(post(api, case, "reviews", **ask)) == (409, "state_changed")


def test_refused_review_leaves_no_event(api: TestClient) -> None:
    case = in_review(api)
    bad = {"ctq_id": "GL.BOW", "action": "CORRECT", "reason": "x", "cell": "R5"}
    assert error(post(api, case, "reviews", **bad, value="≤ 1 MPa")) == (422, "unit_mismatch")
    assert error(post(api, case, "reviews", **bad, value="≤ 90 %")) == (422, "implausible_value")
    assert error(post(api, case, "reviews", **bad, outcome="PASS")) == (422, "validation_error")
    assert api.get(f"/spec/cases/{case['case_id']}").json()["seq"] == case["seq"]


def _zip(**members: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in members.items():
            z.writestr(name.replace("__", "/"), data)
    return buf.getvalue()


@pytest.mark.parametrize(
    ("name", "content", "want"),
    [
        ("a.exe", b"MZ", (415, "unsupported_type")),
        ("a.csv", b"", (422, "empty_file")),
        ("a.pdf", b"hello", (415, "content_mismatch")),
        ("a.pdf", b"%PDF-1.7 broken", (422, "unreadable_file")),
        ("a.csv", b"a\x00b", (415, "content_mismatch")),
        ("a.docx", _zip(other=b"x"), (415, "content_mismatch")),
        ("a.docx", b"PK\x03\x04junk", (415, "content_mismatch")),
        ("a.xlsx", _zip(xl__workbook=b"0" * 210_000_000), (413, "file_too_large")),
        ("a.csv", b"a" * (20 * 1024 * 1024 + 1), (413, "file_too_large")),
    ],
)
def test_bad_uploads(
    api: TestClient, tmp_path: Path, name: str, content: bytes, want: tuple[int, str]
) -> None:
    assert error(upload(api, content, name)) == want
    root = tmp_path / "cases"
    assert not root.exists() or not list(root.iterdir())  # nothing is left behind


def test_real_observed_origin_is_accepted_locally(api: TestClient) -> None:
    case = upload(api, data_origin="REAL_OBSERVED").json()
    assert case["data_origin"] == "REAL_OBSERVED"


def test_file_name_cannot_escape(api: TestClient, tmp_path: Path) -> None:
    case = upload(api, name="..\\..\\etc/evil.csv").json()
    assert case["file"] == "evil.csv"
    stored = sorted(p.name for p in (tmp_path / "cases" / case["case_id"]).iterdir())
    assert stored == ["events.jsonl", "source.csv"]
    assert error(api.get("/spec/cases/..%2f..%2fetc"))[0] == 404


@pytest.mark.parametrize(
    ("headers", "peer"),
    [
        ({"host": "evil.example"}, "127.0.0.1"),
        ({"origin": "https://evil.example"}, "127.0.0.1"),
        ({"origin": "null"}, "127.0.0.1"),
        ({}, "192.168.1.20"),
    ],
)
def test_only_this_computer_and_origin(
    tmp_path: Path, register: Path, headers: dict[str, str], peer: str
) -> None:
    app = create_app(Settings(spec_data_dir=tmp_path, spec_register=register))
    c = TestClient(app, base_url="http://localhost", client=(peer, 1))
    assert error(c.get("/spec/config", headers=headers)) == (403, "local_only")


def test_upload_needs_a_preflighted_content_type(api: TestClient) -> None:
    query = {"filename": "a.csv", "actor": "Lin", "data_origin": "SYNTHETIC"}
    r = api.post("/spec/cases", params=query, content=SHEET, headers={"content-type": "text/plain"})
    assert error(r) == (415, "unsupported_type")


@pytest.mark.parametrize("change", ["edit", "remove", "swap"])
def test_changed_history_is_detected(api: TestClient, tmp_path: Path, change: str) -> None:
    case = in_review(api)
    ask = {"ctq_id": "GL.LENGTH", "action": "ASK_SUPPLIER", "reason": "missing"}
    post(api, case, "reviews", **ask)
    path = tmp_path / "cases" / case["case_id"] / "events.jsonl"
    lines = path.read_text("utf-8").splitlines()
    if change == "edit":
        lines[0] = lines[0].replace("Lin", "Eve")
    elif change == "remove":
        del lines[1]
    else:
        lines[1], lines[2] = lines[2], lines[1]
    path.write_text("\n".join(lines) + "\n", "utf-8")
    assert error(api.get(f"/spec/cases/{case['case_id']}")) == (500, "history_damaged")
    assert api.get("/spec/cases").json()[0]["status"] == "DAMAGED"


def test_changed_source_is_detected(tmp_path: Path) -> None:
    store = CaseStore(tmp_path)
    case_id, path = store.stage(".csv", b"a")
    store.create(case_id, "Lin", {"suffix": ".csv", "sha256": "0" * 64})
    with pytest.raises(StoreError, match="has changed"):
        store.source(case_id, store.events(case_id))
    assert json.loads((tmp_path / case_id / "events.jsonl").read_text("utf-8"))["seq"] == 1
    assert path.stat().st_mode & 0o077 == 0  # readable by this user only


def test_pdf_page_image_and_highlight(
    api: TestClient, tmp_path: Path, register: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from synthetic_data.spec_v3.build import build_corpus

    corpus = tmp_path / "corpus"
    build_corpus(corpus, seed=7, genres=("SUPPLIER_DATASHEET",))
    records = map(json.loads, (corpus / "truth/documents.jsonl").open(encoding="utf-8"))
    rec = next(r for r in records if r["file"].endswith(".pdf"))
    ((family, variant),) = rec["target_variants"].items()
    case = upload(api, (corpus / rec["file"]).read_bytes(), "sheet.pdf").json()
    chosen = {**MATERIAL, "family": family, "variant": variant, "product": rec["target_product"]}
    case = post(api, case, "material", **chosen).json()
    assert any(((f["extraction"] or {}).get("citation") or {}).get("box") for f in case["findings"])
    image = api.get(next(iter(case["images"].values()))["src"])
    assert image.headers["content-type"] == "image/png"
    assert image.content.startswith(b"\x89PNG")
    assert error(api.get(f"/spec/cases/{case['case_id']}/pages/999.png")) == (404, "page_not_found")

    def deleted_meanwhile(*_: object) -> None:
        raise FileNotFoundError

    monkeypatch.setattr("msa_backend.routers.spec_cases.save_page_image", deleted_meanwhile)
    (made,) = tmp_path.rglob("[0-9]*.png")
    made.unlink()
    assert error(api.get(str(image.url.path))) == (404, "page_not_found")


def test_api_gives_the_same_results_as_the_assessment(
    api: TestClient, tmp_path: Path, register: Path
) -> None:
    """Upload + confirm gives the same outcome and reason per CTQ as the direct call."""
    from datetime import date

    from spec_compliance.assessment.benchmark import AT, approve
    from spec_compliance.assessment.bridge import assess
    from spec_compliance.assessment.plausibility import load_category_forms, load_ranges
    from spec_compliance.assessment.products import extract_own
    from spec_compliance.assessment.requirements import register_spec, specification_version
    from spec_compliance.rules import Context
    from spec_compliance.v3.extract import Query
    from spec_compliance.v3.reader import read_document
    from synthetic_data.spec_v3.build import build_corpus

    from domain_contracts.provenance import DataOrigin

    corpus = tmp_path / "corpus"
    build_corpus(corpus, seed=7, genres=("COA_OR_CERT", "SUPPLIER_DATASHEET"))
    compared = 0
    for line in (corpus / "truth/documents.jsonl").open(encoding="utf-8"):
        rec = json.loads(line)
        path = corpus / rec["file"]
        for family, variant in rec["target_variants"].items():
            if family not in ("SOLAR_GLASS", "JUNCTION_BOX"):
                continue  # two families keep the test short
            product, genre = rec["target_product"], rec["genre"]
            spec = register_spec(register, family, variant, AT)
            query = Query({family: variant}, product, genre)
            direct = assess(
                rec["doc_id"],
                genre,
                extract_own(read_document(path), register, query),
                spec,
                [specification_version(spec, date(2025, 1, 1), AT)],
                approve(spec),
                Context(f"MAT-{family}", "SUP", "PLANT", AT),
                ranges=load_ranges(),
                category_forms=load_category_forms(),
                data_origin=DataOrigin.SYNTHETIC,
                recorded_at=AT,
                target_product=product,
            )
            case = upload(api, path.read_bytes(), path.name).json()
            chosen = {"family": family, "variant": variant, "genre": genre, "product": product}
            r = post(api, case, "material", **chosen, product_missing_ok=True)
            assert r.status_code == 200, (rec["doc_id"], r.text)
            got = {f["ctq_id"]: (f["outcome"], f["reason"]) for f in r.json()["findings"]}
            assert got == {f.ctq_id: (f.outcome.value, f.reason) for f in direct.findings}
            compared += len(got)
    assert compared > 50
