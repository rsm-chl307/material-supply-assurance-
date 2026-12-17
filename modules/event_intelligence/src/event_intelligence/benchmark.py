"""Reproduce the labelled SYNTHETIC matching evaluation from a local CSV fixture."""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path

from domain_contracts.logistics import EtaStage

from event_intelligence.evaluation import LabelledCase, evaluate
from event_intelligence.matching import EventCandidate, EventScope, ShipmentExposure

DEFAULTS = {
    "event_port": "TWKHH",
    "event_start": "2026-12-17T08:00:00+08:00",
    "event_end": "2026-12-17T12:00:00+08:00",
    "shipment_port": "TWKHH",
    "shipment_stage": "MAIN_CARRIAGE",
    "shipment_start": "2026-12-17T06:00:00+08:00",
    "shipment_end": "2026-12-17T14:00:00+08:00",
}


def _value(row: dict[str, str | None], field: str) -> str:
    return row[field] or DEFAULTS[field]


def load_cases(path: Path) -> tuple[LabelledCase, ...]:
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    cases = []
    for row in rows:
        case_id = row["case_id"]

        event = EventCandidate(
            event_id=f"EVENT-{case_id}",
            evidence_reference=f"SYNTHETIC-NOTICE-{case_id}",
            scope=EventScope(row["scope"]),
            port=_value(row, "event_port"),
            start=datetime.fromisoformat(_value(row, "event_start")),
            end=datetime.fromisoformat(_value(row, "event_end")),
            vessel_imo=row["event_vessel"] or None,
        )
        shipment = ShipmentExposure(
            shipment_id=f"SHIP-{case_id}",
            port=_value(row, "shipment_port"),
            stage=EtaStage(_value(row, "shipment_stage")),
            start=datetime.fromisoformat(_value(row, "shipment_start")),
            end=datetime.fromisoformat(_value(row, "shipment_end")),
            vessel_imo=row["shipment_vessel"] or None,
            vessel_link_reference=row["link_reference"] or None,
        )
        if row["expected_match"] not in ("0", "1"):
            raise ValueError(f"invalid label for {case_id}")
        cases.append(LabelledCase(case_id, event, shipment, row["expected_match"] == "1"))
    return tuple(cases)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    cases = load_cases(args.fixture)
    result = evaluate(cases)
    errors = [
        case.case_id
        for case, prediction in zip(cases, result.predictions, strict=True)
        if case.expected_match != prediction.matched
    ]
    print(
        json.dumps(
            {
                "dataset_type": "SYNTHETIC",
                "sample_size": result.sample_size,
                "split_strategy": "single fixed labelled fixture; no train/test split or tuning",
                "rule_version": result.predictions[0].rule_version,
                "true_positive": result.true_positive,
                "false_positive": result.false_positive,
                "false_negative": result.false_negative,
                "true_negative": result.true_negative,
                "precision": result.precision,
                "recall": result.recall,
                "error_case_ids": errors,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
