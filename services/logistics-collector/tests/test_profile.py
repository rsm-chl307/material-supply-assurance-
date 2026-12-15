from __future__ import annotations

import json
from pathlib import Path

import pytest

from conftest import IMO_A, IMO_B, ods_row, plain_cells, row, write_csv, write_manifest, write_ods
from logistics_collector.cli import main
from logistics_collector.providers.mpb.model import IssueCode
from logistics_collector.providers.mpb.profile import (
    ManifestError,
    deduplicate,
    distribution,
    percentile,
    run_profile,
    verify_manifest,
)
from logistics_collector.providers.mpb.reader import read_mpb_file
from logistics_collector.providers.mpb.report import render_markdown


def test_percentile_matches_linear_interpolation() -> None:
    v = [1.0, 2.0, 3.0, 4.0]
    assert percentile(v, 0) == 1.0
    assert percentile(v, 100) == 4.0
    assert percentile(v, 50) == pytest.approx(2.5)
    assert percentile(v, 10) == pytest.approx(1.3)
    with pytest.raises(ValueError):
        percentile([], 50)
    assert distribution([]) == {"n": 0}


def _dataset(tmp_path: Path) -> tuple[Path, Path]:
    raw = tmp_path / "raw"
    raw.mkdir()
    jan = [
        row(call_sign="A1", imo=IMO_A),
        row(call_sign="A1", imo=IMO_A),  # duplicate within the file
        row(call_sign="B2", imo=IMO_B, ship_type="散裝船", origin="Newcastle, NS‧紐塞(新堡)"),
        row(call_sign="C3", ship_type="運輸補給船", origin="臺中港", imo=""),
        row(call_sign="D4", arr_time="", ship_type="雜貨船", origin="布袋港"),
    ]
    write_csv(raw / "2024-01.csv", jan)
    feb = [
        # same call as A1 again in the next file (cross-file duplicate)
        row(call_sign="A1", imo=IMO_A),
        row(
            call_sign="E5",
            arr_date="20240205",
            arr_time="0100",
            dep_date="20240206",
            dep_time="0100",
            ship_type="油化船",
            origin="麗水",
        ),
    ]
    write_ods(raw / "2024-02.ods", [ods_row(plain_cells(r)) for r in feb])
    manifest = write_manifest(
        raw, tmp_path / "manifest.json", {"2024-01": "2024-01.csv", "2024-02": "2024-02.ods"}
    )
    return raw, manifest


def test_deduplicate_within_and_across_files(tmp_path: Path) -> None:
    raw, _ = _dataset(tmp_path)
    calls = [c for name in ("2024-01.csv", "2024-02.ods") for c in read_mpb_file(raw / name).calls]
    unique, dups, stats = deduplicate(calls)
    assert stats["duplicates_within_file"] == 1
    assert stats["duplicates_across_files"] == 1
    assert stats["duplicates_identical_all_fields"] == 2
    assert stats["unkeyed_rows"] == 1  # D4 has no arrival time
    assert len(unique) == len(calls) - 2
    assert all(d.has(IssueCode.DUPLICATE_CALL) for d in dups)
    assert sum(1 for c in unique if c.call_sign == "A1") == 1


def test_run_profile_sections(tmp_path: Path) -> None:
    raw, manifest = _dataset(tmp_path)
    p = run_profile(raw, manifest)
    meta = p["meta"]
    assert meta["manifest_all_sha256_ok"] is True
    assert meta["months_missing"] == []
    assert meta["rows"] == 7
    assert p["dedup"]["unique_calls"] == 5
    assert p["ship_types"]["by_group"]["CONTAINER"] == 1
    assert p["port_stay"]["by_group"]["CONTAINER"]["p50"] == pytest.approx(26.0)
    assert p["port_stay"]["by_group"]["TANKER"]["p50"] == pytest.approx(24.0)
    bulk = p["origins"]["DRY_BULK"]
    assert bulk["top_foreign_named"] == [["紐塞(新堡)", 1]]
    assert p["origins"]["GENERAL_CARGO"]["origin_kind"]["TAIWAN_DOMESTIC"] == 1
    assert p["issues"]["by_code_field"]["MISSING_ARRIVAL_TIME|arrival_time"] == 1
    assert p["fill_rates_by_month"]["2024-01"]["imo"] == pytest.approx(0.8)
    assert p["files"][1]["detected_format"] == "ods"
    json.dumps(p)  # serializable


def test_missing_month_is_reported(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    write_csv(raw / "2024-04.csv", [row(arr_date="20240401", dep_date="20240402")])
    write_csv(raw / "2024-06.csv", [row(arr_date="20240601", dep_date="20240602")])
    manifest = write_manifest(
        raw, tmp_path / "m.json", {"2024-04": "2024-04.csv", "2024-06": "2024-06.csv"}
    )
    assert run_profile(raw, manifest)["meta"]["months_missing"] == ["2024-05"]


def test_manifest_mismatch_refused(tmp_path: Path) -> None:
    raw, manifest = _dataset(tmp_path)
    (raw / "2024-01.csv").write_bytes((raw / "2024-01.csv").read_bytes() + b"\r\n")
    (raw / "extra.csv").write_bytes(b"x")
    _, checks, extra = verify_manifest(raw, manifest)
    assert [c.file for c in checks if not c.ok] == ["2024-01.csv"]
    assert extra == ["extra.csv"]
    with pytest.raises(ManifestError):
        run_profile(raw, manifest)


def test_manifest_missing_file_refused(tmp_path: Path) -> None:
    raw, manifest = _dataset(tmp_path)
    (raw / "2024-02.ods").unlink()
    with pytest.raises(ManifestError):
        run_profile(raw, manifest)


def test_render_markdown_labels_and_non_uses(tmp_path: Path) -> None:
    raw, manifest = _dataset(tmp_path)
    md = render_markdown(run_profile(raw, manifest))
    assert "REAL_OBSERVED (vessel level)" in md
    assert "Vessel ≠ Shipment" in md
    assert "Open Government Data License v1" in md
    assert "No ocean transit time" in md
    assert "No Taiwan arrival port" in md
    assert "## 10. Usability for the project" in md


def test_cli_writes_report_and_json_reproducibly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw, manifest = _dataset(tmp_path)
    out1, out2 = tmp_path / "r1.md", tmp_path / "r2.md"
    j1, j2 = tmp_path / "p1.json", tmp_path / "p2.json"
    args = ["profile-mpb", "--raw", str(raw), "--manifest", str(manifest)]
    assert main([*args, "--report", str(out1), "--json", str(j1)]) == 0
    assert main([*args, "--report", str(out2), "--json", str(j2)]) == 0
    assert out1.read_text(encoding="utf-8") == out2.read_text(encoding="utf-8")
    assert j1.read_bytes() == j2.read_bytes()
    assert json.loads(j1.read_text(encoding="utf-8"))["dedup"]["unique_calls"] == 5
    assert "profiled 2 files" in capsys.readouterr().out


def test_cli_refuses_on_checksum_mismatch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw, manifest = _dataset(tmp_path)
    (raw / "2024-02.ods").write_bytes(b"tampered")
    report = tmp_path / "r.md"
    code = main(
        ["profile-mpb", "--raw", str(raw), "--manifest", str(manifest), "--report", str(report)]
    )
    assert code == 2
    assert not report.exists()
    assert "refused" in capsys.readouterr().err
