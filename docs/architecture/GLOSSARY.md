# Glossary

Domain and engineering terms used across the repository. Authoritative definitions remain in `PROJECT_SCOPE.md` and `DECISION_LOG.md`; this file only collects them and gives each one its code name. If a term here disagrees with those documents, the root documents win — please report the mismatch.

## Evidence and data

| Term | Meaning | Code |
|---|---|---|
| Real Observed | Genuine operational data with traceable provenance | `DataOrigin.REAL_OBSERVED` |
| Public / Proxy | Public dataset or proxy observation; closeness to the target process must be documented | `DataOrigin.PUBLIC_PROXY` |
| Synthetic / Assumption-based | Generated data or assumed parameters; generator and version must be disclosed. Validates pipelines, not real-world accuracy | `DataOrigin.SYNTHETIC` |
| Provenance | Record-level origin: source reference or generator, retrieval and recording time | `Provenance` |
| Field lineage | Field-level origin for important or label fields (B4 Q7) | `FieldLineage`, `Record.LINEAGE_FIELDS` |
| Right-censored | An observation whose end event has not happened yet; kept, never dropped silently | — (P5) |
| Vessel ≠ Shipment | A vessel track is not proof that a shipment was aboard. A vessel link needs a document-backed reference | `Shipment.vessel_link_reference` |

## Materials and specifications

| Term | Meaning | Code |
|---|---|---|
| Material family | Solar Glass, Encapsulant Film, Aluminum Frame, TOPCon Solar Cell, Junction Box | `MaterialFamily` |
| Encapsulant type | POE / EPE (target) and EVA (comparison) — never merged | `EncapsulantType` |
| Specification version | A versioned spec with plant and effective-date applicability; only APPROVED versions apply | `SpecificationVersion` |
| TDS / COA | Technical Data Sheet (supplier spec) / Certificate of Analysis (lot test results) | — (P3/P4) |
| Typical value | A characteristic value on a TDS; never treated as a limit | — (P3) |

## Supply chain transactions

| Term | Meaning | Code |
|---|---|---|
| PO / PO Line | Purchase order and its line; ETA can be forecast before any shipment exists | `PurchaseOrder`, `PurchaseOrderLine` |
| Shipment / Shipment Line | Physical consignment; one PO line may be split across several shipment lines | `Shipment`, `ShipmentLine` |
| Goods receipt | Physical receipt at the plant (may be partial) | `GoodsReceipt`, `ReceiptLine` |
| IQC | Incoming Quality Control inspection; retests are new attempts and the latest completed attempt is authoritative | `IqcInspection` |
| QA release | Quality release of inspected quantity (may be staged); only RELEASED quantity becomes usable | `QaRelease` |
| Available inventory | Released, unblocked quantity at a plant | `InventorySnapshot.available` |

## ETA

| Term | Meaning | Code |
|---|---|---|
| Six stages | Supplier Manufacturing, Origin Inland, Export Customs, Main Carriage (ocean/air), Import Customs, Destination Inland | `EtaStage` |
| Physical Arrival ETA | When goods physically arrive at the destination plant | `PredictionTarget.PHYSICAL_ARRIVAL` |
| Available-to-Use ETA | When goods are received, inspected and released for use — **the primary business KPI** | `PredictionTarget.AVAILABLE_TO_USE` |
| P50 / P80 / P90 | Quantiles of the predicted date distribution. Interval width (A9) = P90 − P50 | `EtaPrediction.p50/p80/p90` |
| UNKNOWN | Status when there is no defensible basis for a prediction; carries no numbers | `PredictionAvailability.UNKNOWN` |
| Hierarchical borrowing | Falling back to broader evidence when data are thin (supplier + route → route + mode → similar route → proxy / synthetic, Scope §6.3); the level used is recorded | `BorrowingLevel` |
| Calibration | Whether e.g. 80 % of actuals fall on or before P80 | — (P5 evaluation) |

## Risk and actions

| Term | Meaning | Code |
|---|---|---|
| Risk event | A detected material-shortage or supply risk, with evidence references | `RiskEvent` |
| Action recommendation | Advisory suggestion; commercial actions (expedite, alternate source) always need human approval | `ActionRecommendation`, `COMMERCIAL_ACTIONS` |
| Draft vs authoritative | Agents create drafts; authoritative state changes pass backend validation and leave an audit trail | — (P8) |

## Cost control

| Term | Meaning | Code |
|---|---|---|
| LLM gateway | The only component allowed to call a paid model | `packages/llm-gateway` |
| Reservation | A worst-case cost reserved atomically before a call and settled from actual usage afterwards | `SqliteLedger.reserve` |
| Kill switch | Disables all live model calls; fails closed when unreadable | `LLMGateway.kill_switch_active` |
| Replay | Precomputed demo output used by default instead of live calls | — (P9) |
