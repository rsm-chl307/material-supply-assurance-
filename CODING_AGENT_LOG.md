# Coding Agent 開發紀錄

> 專案：Material Supply Assurance Platform（原物料供應保障平台）  
> Repository：`material-supply-assurance`  
> 用途：記錄 Claude Code／其他 Coding Agent 每次實際執行的任務、修改、驗證與交付。  
> 更新方式：每次 Agent 任務完成或中止後，新增一筆紀錄；不要覆寫舊紀錄。

## 使用規則
- 只記錄實際執行結果；Prompt 撰寫、討論、規劃不算程式實作完成。
- 「已完成」必須有檔案差異、Agent 回報或測試證據。
- 保留每次任務的日期、Agent／Model、修改檔案、測試結果與 Commit。
- 沒有執行測試時，填寫「未執行」及原因，不可留白造成誤解。
- 每次任務結束後，更新本檔，再開始下一個任務。

## A. 開發流程檢查清單

> **流程調整紀錄（2026-12-15）：** 實際執行順序依 `docs/planning/DEVELOPMENT_PLAN.md`（P0–P9）及授權閘門而定，與下列 Stage 編號不完全一致：
> - Stage 3A 的物流資料來源（XML／99641／Collector）因授權閘門 **Blocked**。ETA Baseline 與 Monte Carlo 已先在合成資料上完成，Collector 授權後只需替換輸入 adapter。
> - Stage 4 的 Shortage Risk Engine 只依賴 ETA 與合成資料，因此提前於 Event Intelligence 完成。
> - 新增 Stage 2 項目「LLM 支出防護」（`packages/llm-gateway`，CA-004），對應 AGENTS.md §7 的 app-level quota／kill switch。

### Stage 0 — 產品與技術規劃
- [x] 產品定位、核心問題與使用者確認（CA-001）
- [x] 專案範圍與非目標確認（CA-001）
- [x] 公開／Proxy／Synthetic 資料策略確認（CA-001）
- [x] 架構、成本、安全與部署原則確認（CA-001）

### Stage 1 — Monorepo Foundation
- [x] 檢查 Repository、Git status、既有目錄與測試方式（CA-002）
- [x] 確認或建立 Monorepo 目錄邊界（CA-002）
- [x] 將 `LOGISTICS_DATA_FEASIBILITY.md` 移至 `docs/research/logistics/`（CA-002）
- [x] 更新必要的 `AGENTS.md`、README 與 ADR（CA-002）
- [x] 檢查相對連結、Git diff 與回歸測試（CA-002）

### Stage 2 — 資料契約與合成資料
- [x] LLM 支出防護：離線 app-level spend guard 與 kill switch（CA-004，流程擴充）
- [ ] 定義並審查 Logistics Event Schema（**Blocked**：`packages/logistics-contracts` 正式 Schema 需 Owner 另行授權＋樣本 profiling）
- [x] 定義資料來源、時間語意、Provenance 與品質欄位（CA-004：`packages/domain-contracts`；物流事件部分隨上項 Blocked）
- [x] 建立合成 Supplier／Material／PO／Shipment 資料（CA-005）
- [x] 建立六階段物流與內部收料／IQC／QA 合成紀錄（CA-005）
- [x] 建立資料驗證、去重與可重現性測試（CA-005）

### Stage 3A — 物流資料與 ETA
- [ ] 驗證台灣港務 XML 欄位與更新限制（**Blocked**：需樣本下載／logistics-contracts 授權）
- [ ] 驗證航港局 99641 欄位與歷史涵蓋（**Blocked**：需樣本下載／logistics-contracts 授權）
- [ ] 實作 Collector Provider 與 Ingestion（**Blocked**：需樣本下載／logistics-contracts 授權）
- [ ] 實作 Normalization、Validation、Dedup、Freshness（**Blocked**：需樣本下載／logistics-contracts 授權）
- [x] 建立 ETA Baseline（CA-006，僅 SYNTHETIC 評估）
- [x] 建立 Monte Carlo 與 P50／P80／P90（CA-006）
- [ ] 評估 ML 是否有足夠資料支持（評估框架已就緒（CA-006）；需真實／Proxy 資料才有意義）

### Stage 3B — Material Spec Compliance
- [ ] 建立材料與文件測試集
- [ ] 實作 PDF／Excel Parsing
- [ ] 評估 chunking 與 Hybrid Retrieval
- [ ] 實作規格欄位擷取與單位正規化
- [ ] 實作 Deterministic Rule Engine
- [ ] 建立人工覆核、評估與 Audit Trail

### Stage 4 — 供應事件與風險分析
- [ ] 建立 Event Intelligence pipeline
- [ ] 建立 Event Confidence／Impact 評估
- [ ] 建立 Event–Shipment Matching 與人工標註評估
- [x] 建立 Shortage Risk Engine（CA-007，僅 SYNTHETIC 評估）
- [ ] 建立共同事件傳播與重複計算防護
- [ ] 建立人工核准門檻

### Stage 5 — Action Recommendation
- [ ] 建立催料建議
- [ ] 建立收料／IQC 優先序建議
- [ ] 建立替代供應來源評估
- [ ] 驗證建議的依據、限制與可追溯性

### Stage 6 — 平台整合與 MVP
- [ ] 建立 Backend API 與模組整合
- [ ] 實作 LangGraph Supervisor／Specialist Agents
- [ ] 建立內部 MCP 工具介面（依需要）
- [ ] 驗證 Draft／Formal 資料與權限邊界
- [ ] 整合 Dashboard、通知與 Audit Trail
- [ ] 完成端到端測試、成本與安全驗收
- [ ] 整理 Demo 與使用文件

## B. 任務索引

| Task ID | 日期 | Agent／Model | 任務名稱 | 狀態 | Commit |
|---|---|---|---|---|---|
| CA-001 | 2026-12-15 | Claude Code／Claude Opus 5.5 | Stage 0 Audit＋技術可行性研究 | Completed | `05dc63d` |
| CA-002 | 2026-12-15 | Claude Code／Claude Opus 5.5 | Monorepo Foundation（ADR-017） | Completed | `3a860e4` |
| CA-003 | 2026-12-15 | Claude Code／Claude Opus 5.5 | 開發計畫與 ADR-018 | Completed | `971e970`、`631c6f7` |
| CA-004 | 2026-12-15 | Claude Code／Claude Opus 5.5 | P1 Domain Contracts、LLM Gateway、CI | Completed | `5763d7b`、`a378734`、`2e3315f`、`aacf3d1` |
| CA-005 | 2026-12-15 | Claude Code／Claude Opus 5.5 | P2 合成資料產生器（ADR-019） | Completed | `e00116d` |
| CA-006 | 2026-12-15 | Claude Code／Claude Opus 5.5 | P5-WP5～7 ETA Baseline／Monte Carlo／評估 | Completed（SYNTHETIC） | `18618b7` |
| CA-007 | 2026-12-15 | Claude Code／Claude Opus 5.5 | P6 Shortage Risk | Completed（SYNTHETIC） | `265461d` |

狀態請使用：`Not Started` / `In Progress` / `Completed` / `Partially Completed` / `Blocked` / `Failed`。

## C. 單次 Coding Agent 執行紀錄模板

複製本區塊，將新紀錄加在本章最上方。

---

### CA-XXX — 任務名稱

- **日期／時間：**
- **Agent／Model：**
- **任務目標：**
- **執行前 Git 狀態：**
- **新增檔案：**
- **修改檔案：**
- **刪除檔案：**
- **主要實作內容：**
- **測試／驗證命令：**
- **測試結果：**
- **未完成項目／限制：**
- **風險與待 Owner 決策：**
- **Commit：**
- **最終狀態：** Not Started / In Progress / Completed / Partially Completed / Blocked / Failed

---

## C2. 執行紀錄（新紀錄加在最上方）

### CA-007 — P6 Shortage Risk

- **日期／時間：** 2026-12-15
- **Agent／Model：** Claude Code／Claude Opus 5.5
- **任務目標：** Plant × Material × Date 缺料風險（PROJECT_SCOPE §7），使用 ETA 分位數網格。
- **執行前 Git 狀態：** `dev/foundation` @ `18618b7`，clean
- **新增檔案：** `modules/shortage_risk/**`、`docs/validation/SHORTAGE_RISK_EVALUATION_SYNTHETIC.md`
- **修改檔案：** `.github/workflows/ci.yml`、`scripts/check_all.sh`、`README.md`、`modules/README.md`、`docs/planning/DEVELOPMENT_PLAN.md`
- **刪除檔案：** 無
- **主要實作內容：**
  - 可用量分成五種狀態，並與庫存快照交叉核對，異常一律回報。
  - 需求計畫：CONFIRMED 優先於 FORECAST；情境需求依日期覆蓋。
  - Monte Carlo 輸出缺料機率、預期缺口、首次缺料日與示意風險等級。
  - UNKNOWN 供給不假設會到貨。
  - 評估使用 Brier score，比較對象為確定性 P50 計畫。
- **測試／驗證命令：** `scripts/check_all.sh`；`uv run msa-shortage evaluate ...`（3 個 standard 資料集）
- **測試結果：** shortage_risk 26 passed；其他元件全數通過；CI run 49536097024 success。
  - ETA 完整覆蓋組：Brier 0.0298，確定性計畫 0.0429（SYNTHETIC）。
- **未完成項目／限制：** 供給獨立抽樣，未模擬共同延誤；待檢量假設全數允收；風險等級為示意值。
- **風險與待 Owner 決策：** 含 UNKNOWN 供給的組合高估缺料（預測 57.1%，實際 32.5%）→ 是否另外輸出「UNKNOWN 依需求日到貨」的樂觀上界。
- **Commit：** `265461d`
- **最終狀態：** Completed（僅合成資料驗證）

### CA-006 — P5-WP5～7 ETA Baseline／Monte Carlo／評估

- **日期／時間：** 2026-12-15
- **Agent／Model：** Claude Code／Claude Opus 5.5
- **任務目標：** 六階段 ETA 基準模型、Physical Arrival 與 Available-to-Use 的機率預測，以及評估框架。
- **執行前 Git 狀態：** `dev/foundation` @ `e00116d`
- **新增檔案：** `modules/eta_prediction/**`、`docs/validation/ETA_BASELINE_EVALUATION_SYNTHETIC.md`
- **修改檔案：**
  - `packages/domain-contracts`（0.2.0：quantiles、quality_borrowing_level）
  - `packages/synthetic-data`（shipment_bookings truth）
  - CI、check_all、README、計畫文件
- **刪除檔案：** 無
- **主要實作內容：**
  - 估計器：empirical baseline，Kaplan-Meier 為候選。
  - 階層借用：SUPPLIER_ROUTE → ROUTE_MODE → SIMILAR_ROUTE；無依據時輸出 UNKNOWN。
  - Monte Carlo：已完成階段不重抽樣。
  - 評估：rolling-origin 加上未見供應商 holdout。
- **測試／驗證命令：** `scripts/check_all.sh`；`uv run msa-eta evaluate --dataset data/synthetic/standard ...`
- **測試結果：** contracts 75、gateway 41、synthetic-data 70、eta 28 passed；CI run 49534687450 success。
  - AU：MAE 3.50 天，P80 覆蓋率 86.0%；naive 基準 MAE 11.89 天（SYNTHETIC）。
- **未完成項目／限制：** 真實物流輸入 adapter 待 logistics-contracts 授權；AIR 樣本少、覆蓋不足。
- **風險與待 Owner 決策：** 預設維持 empirical baseline（KM 的 MAE 沒有較好）。
- **Commit：** `18618b7`
- **最終狀態：** Completed（僅合成資料驗證）

### CA-005 — P2 合成資料產生器

- **日期／時間：** 2026-12-15
- **Agent／Model：** Claude Code／Claude Opus 5.5
- **任務目標：** 可擴充、具 ground truth 的合成資料（ADR-019），符合準企業級規模要求。
- **新增檔案：** `packages/synthetic-data/**`
- **修改檔案：** `DECISION_LOG.md`（ADR-019）、`DEVELOPMENT_PLAN.md`、CI、check_all、README
- **刪除檔案：** 無
- **主要實作內容：**
  - 與生成順序無關的 RNG，情境數量精確。
  - 共同驅動因素：假日、港口中斷。
  - 依 as_of 截斷觀測資料，ground truth 分開存放。
  - fail-closed 驗證後才以原子方式寫入。
  - enterprise preset：26.6 萬筆，7.2 秒。
- **測試結果：** domain-contracts 72、llm-gateway 41、synthetic-data 70 passed；CI run 49531874423 success。
- **未完成項目／限制：** 合成資料不代表真實商業表現。
- **Commit：** `e00116d`
- **最終狀態：** Completed

### CA-004 — P1 Domain Contracts、LLM Gateway、CI

- **日期／時間：** 2026-12-15
- **Agent／Model：** Claude Code／Claude Opus 5.5
- **主要實作內容：**
  - `packages/domain-contracts`：含 provenance 與 field lineage 的 Pydantic v2 契約。
  - `packages/llm-gateway`：離線 spend guard 與 kill switch。
  - 離線 GitHub Actions CI、`scripts/check_all.sh`、glossary 與測試慣例。
- **測試結果：** 各元件測試通過，CI green（各 commit 當時的確切數字見 `DEVELOPMENT_PLAN.md` §6）。
- **Commit：** `5763d7b`、`a378734`、`2e3315f`、`aacf3d1`
- **最終狀態：** Completed

### CA-003 — 開發計畫與 ADR-018

- **日期／時間：** 2026-12-15
- **主要實作內容：**
  - 新增 `docs/planning/DEVELOPMENT_PLAN.md`，含 scope 控制規則。
  - D1／D2／D7 記錄為 ADR-018。
  - 移除對已刪除研究檔案的引用。
- **測試結果：** 純文件，未執行程式測試。
- **Commit：** `971e970`、`631c6f7`
- **最終狀態：** Completed

### CA-002 — Monorepo Foundation

- **日期／時間：** 2026-12-15
- **主要實作內容：**
  - 建立 `apps/`、`services/`、`packages/`、`modules/`、`data/`、`docs/` 的邊界（ADR-017）。
  - 新增 AGENTS.md §12。
  - 將研究報告移至 `docs/research/logistics/`。
- **測試結果：** 當時尚無程式碼，未執行程式測試；連結與 git diff 已檢查。
- **Commit：** `3a860e4`
- **最終狀態：** Completed

### CA-001 — Stage 0 Audit＋技術可行性研究

- **日期／時間：** 2026-12-15
- **主要實作內容：**
  - Repository 與文件一致性稽核。
  - `docs/validation/TECHNICAL_FEASIBILITY_REPORT.md`：B1–B3、V1–V10，附官方來源與查閱日期。
- **測試結果：** 純研究，未執行程式測試；未呼叫付費 API（費用 US$0）。
- **Commit：** `05dc63d`
- **最終狀態：** Completed

---

## D. 下一個預定任務：CA-008 Spec Compliance 離線部分（P3／P4-WP1）

> 流程調整：原 D 節的 CA-001 Monorepo Foundation 已完成（見 CA-002），此處改為目前的下一個任務。

### 目標
1. 規格需求／條款契約（value_kind；typical value 不作為規格限制）。
2. 單位正規化與 Deterministic Rule Engine；缺少關鍵值 → UNKNOWN／NEEDS_REVIEW。
3. 以合成文件做數位 PDF／Excel 解析（不使用 AGPL 套件）。

### 範圍限制
- 不呼叫付費 LLM／Embedding API（V7／V8／V9 需授權）。
- 不下載 BGE-M3 等本地模型（需授權）。
- 不建立正式資料庫 Migration。

### 完成驗收
- [ ] 規則引擎單元測試涵蓋邊界值、缺值與單位錯誤
- [ ] 解析器在合成文件上有可重現的評估
- [ ] CI 與 check_all 已納入
- [ ] 本紀錄已更新

## E. 每次 Agent 結束時的標準回報
1. 實際完成與未完成項目。
2. 新增、修改、刪除檔案清單。
3. 測試／驗證命令與結果；未執行也需說明。
4. Git diff 摘要與未提交變更。
5. 風險、假設與待 Owner 決策事項。
6. 建議下一個最小可執行任務。
