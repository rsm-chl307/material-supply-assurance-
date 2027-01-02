# Coding Agent 開發紀錄

> 專案：Material Supply Assurance Platform（原物料供應保障平台）  
> Repository：`material-supply-assurance`  
> 用途：記錄 Claude Code／其他 Coding Agent 每次實際執行的任務、修改、驗證與交付。  
> 更新方式：每次 Agent 任務完成或中止後，新增一筆紀錄；不要覆寫舊紀錄。

## 使用規則
- 交接時先讀 §A、§B、§D、最新相關的 §C2 紀錄，再依任務 ID 搜尋舊紀錄；完整歷史保留於本檔，不必每次從頭載入全部 §C2。這是 Owner 於 2026-12-17 核准的閱讀方式，不能用摘要覆蓋正式決策。
- 代號對照與目前整體進度請先看 `docs/development/README.md` 的 **Progress map and identifiers**；本檔 Stage 是功能清單，非 T 任務卡或 V 驗證問題的連號。
- 只記錄實際執行結果；Prompt 撰寫、討論、規劃不算程式實作完成。
- 「已完成」必須有檔案差異、Agent 回報或測試證據。
- 保留每次任務的日期、Agent／Model、修改檔案、測試結果與 Commit。
- 沒有執行測試時，填寫「未執行」及原因，不可留白造成誤解。
- 每次任務結束後，更新本檔，再開始下一個任務。

## A. 開發流程檢查清單

> **流程調整紀錄（2026-12-15）：** 實際執行順序依 `docs/planning/DEVELOPMENT_PLAN.md`（P0–P9）及授權閘門而定，與下列 Stage 編號不完全一致：
> - 2026-12-24：Stage 3B 新增「RAG 規格審查」項目（ADR-044）。原因：範圍 §5.1 第 2 項的條款檢索尚未實作，流程需要延伸。
> - Stage 3A 的物流資料來源（XML／99641／Collector）因授權閘門 **Blocked**。ETA Baseline 與 Monte Carlo 已先在合成資料上完成，Collector 授權後只需替換輸入 adapter。
> - Stage 4 的 Shortage Risk Engine 只依賴 ETA 與合成資料，因此提前於 Event Intelligence 完成。
> - 新增 Stage 2 項目「LLM 支出防護」（`packages/llm-gateway`，CA-004），對應 AGENTS.md §7 的 app-level quota／kill switch。
> - 自 CA-008 Part B 起改為平行開發（AGENTS.md §8.1）：主 agent 分析可平行的任務並與 Owner 討論，之後交給 subagents，由主 agent 整合驗證後 commit。
>
> **流程調整紀錄（2026-12-16）：** 補勾 CA-009～CA-017 的證據並更新 §D。原因：這幾次階段結束時只新增了 §B／§C，漏了 §A 勾選和 §D 更新，由本次補齊（CA-018）。
> - 99641 已獲 Owner 核准下載並完成分析（CA-013），原本「需樣本下載」的 Blocked 理由已不成立。
> - Collector 的排程收集與 `logistics-contracts` 正式 Schema 仍屬授權閘門。
>
> **流程調整紀錄（2026-12-16）：** Owner 要求以 Stage 依賴順序作為主要進度視圖，同時核准不相依的後續工作可平行。Stage 2 唯一未完成的正式 Logistics Event Schema 仍需 `packages/logistics-contracts/README.md` 列出的來源、到達定義、樣本 profiling、契約技術與 Owner 授權；T5/T6 不依賴該契約，已分別核准離線執行。此註記說明既有實際順序，不將 Blocked 項目勾為完成。
>
> **流程調整紀錄（2026-12-16，CA-023）：** 依現有決議與樣本完成 Stage 2 契約前置判讀，並修正 Stage 2／3A 待辦中「尚需樣本下載」的過期阻塞理由。正式 Schema 的獨立 Owner 授權仍未取得；來源時區與跨港一致性仍待驗證，因此不勾選完成。
>
> **流程調整紀錄（2026-12-16，CA-024）：** Owner 指示單次建議直接在對話回報；Repository 文件保留需長期保存的決策、證據、實際完成事項及待授權狀態。CA-023 的歷史紀錄保留，已從當前證據文件移除當時的方案比較與建議。

> **流程調整紀錄（2026-12-17，CA-030）：** P7 原列 C11 外部事件來源／授權決策為先決條件；Owner 另行核准先做僅合成資料、無外部擷取及付費 API 的 P7-WP1 離線部分，故 Stage 4 的 Event Confidence／Impact 項目先完成離線評分。C11、來源接入、matching 與重新計算仍未完成；沒有把 P7 全部標為完成。

> **流程調整紀錄（2026-12-17，CA-036）：** Owner 再核准 P7-WP2 僅合成資料的匹配與評估，故在 C11 真實來源決策前先驗證匹配規則與評估管線。這是原 P7-WP2 流程的合成切片延伸；真實來源擷取、LLM gateway、真實／專家標註與重算仍未完成，不勾選完整 Event–Shipment Matching 項目。

> **流程調整紀錄（2026-12-17，CA-037）：** Owner 核准降低交接文件 token 負擔。`HANDOFF.md` 改為只放目前狀態、有效閘門與完整下一步任務卡；本檔完整歷史不刪改，但交接時按 §A／§B／§D 及相關 §C2 紀錄閱讀。`AGENTS.md` 的三份根目錄權威文件改為依主題搜尋並讀完相關段落，跨領域、修改登錄或適用性不明時讀全檔。此調整不改產品決策或授權閘門。

> **流程調整紀錄（2026-12-17，CA-038）：** P8-WP3 原檢查項目涵蓋完整 Supervisor／Specialist 架構；Owner 要求先實作。實際交付先以可驗證的離線風險／行動流程切片建立路由、checkpoint 與 mock 測試，故檢查項目加註「部分完成」，不將尚未建立的 specialist 與 durable persistence 勾選為完成。這是原流程的必要細分，保留後續驗收邊界。

> **流程調整紀錄（2026-12-18，CA-042）：** P8-WP4 的內部 MCP 工具介面先交付可測的 in-process 契約與後端寫入委託，正式 transport 與可信資料 loader 尚未建立；Stage 6 檢查項目加註「部分完成」，不將整體 MCP 服務標為完成。

> **流程調整紀錄（2026-12-18，CA-043）：** P8-WP3 在既有 `agent_state` schema 與角色上完成本機持久化 checkpoint，但正式身分／thread 所有權、保留策略與 production 連線尚未建立；Stage 6 檢查項目更新已實作與待驗證範圍，仍不勾選完整 Supervisor／Specialist 項目。

> **流程調整紀錄（2026-12-18，CA-044）：** 四項授權離線單元 CA-040～043 完成後，原 §D「下一步」仍列它們未實作並寫 backend checkpoint 待建；現況盤點證明此流程已走完，因此更新 §D 為 CA-029 截止後驗證與其前可獨立執行的 P9-WP1 replay 延伸。沒有勾選新的 Stage 6 完成項目，也沒有變更授權閘門。

> **流程調整紀錄（2026-12-19，CA-048）：** Owner 明確要求依 CA-046 研究製作更完整英文合成 SPEC，並將原 v1 退出未來正式 SPEC 參考；因此新增獨立 v2 草案資料集，保留 v1 僅作歷史 benchmark 重播。既有 v1 parser 未具備 v2 控制欄位，故未將 v2 冒充已通過的合規測試。§D 改列 v2 parser／COA 整合與既有 P9 replay 延伸，未新增正式規格批准。

> **流程調整紀錄（2026-12-19，CA-049）：** Owner 改由 Claude Code 接續開發。§D 尚有 CA-029 截止前的過期敘述，且計畫 §7 也保留舊下一步；本次依 CA-047／048 的已完成證據修正當前進度與交接任務卡，不更動歷史 §C2 紀錄、已確認決策或授權閘門。§A 無新階段可勾選。

> **流程調整紀錄（2027-01-01，CA-181）：** Owner 以 ADR-074 延伸 stage 36，要求先建立本機 ERP 模擬操作台驗證資料變動，才繼續後續產品階段。原 §A 能力清單沒有對應的新完成項目，因此不補勾；§B／§C2 記錄執行，§D 改列 Owner 的本機試用。

> **流程調整紀錄（2027-01-01，CA-182）：** Owner 以 ADR-075 延伸本機驗證流程，將操作台整合到物料跟催網站並修正 CA-181 審查問題。§A 沒有對應的新完整產品能力，不補勾；§B／§C2 記錄驗收，§D 改列新版頁面的 Owner 試用。

> **流程調整紀錄（2027-01-02，CA-186）：** Owner 要求檢視 agent 對話 token 消耗並記錄不降低品質的改善方法。`AGENTS.md` 新增 §8.3，要求按主題限量讀取、程式凍結後做完整回歸、縮小工具輸出與 CI 重複回報；不刪減 §8～§11 的驗收或文件。§A 沒有新的產品能力可勾選；§B／§C2 記錄這項流程工作。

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
- [x] 定義並審查 Logistics Event Schema（CA-025；ADR-028 授權；`packages/logistics-contracts` 0.1.0；來源時區與跨港一致性仍待驗證）
- [x] 定義資料來源、時間語意、Provenance 與品質欄位（CA-004：`packages/domain-contracts`；物流事件部分隨上項 Blocked）
- [x] 建立合成 Supplier／Material／PO／Shipment 資料（CA-005）
- [x] 建立六階段物流與內部收料／IQC／QA 合成紀錄（CA-005）
- [x] 建立資料驗證、去重與可重現性測試（CA-005）

### Stage 3A — 物流資料與 ETA
- [ ] 驗證台灣港務 XML 欄位與更新限制（CA-047 完成高雄 48 小時取樣稽核；末輪漏取，跨港與長期穩定度仍待驗證，擴大收集需另行授權）
- [x] 驗證航港局 99641 欄位與歷史涵蓋（CA-013：81 個月檔分析；CA-016：參數校正）
- [ ] 實作 Collector Provider 與 Ingestion（CA-013 MPB reader、CA-026 離線 MPB/TWPort adapter、CA-028 合成資料本機寫入、CA-047 高雄限量取樣稽核已完成；正式排程收集未授權）
- [ ] 實作 Normalization、Validation、Dedup、Freshness（CA-026 離線正規化與批內去重、CA-028 跨批次修訂及證據門檻 freshness 已完成；真實來源門檻與時區語意待驗證）
- [x] 建立 ETA Baseline（CA-006，僅 SYNTHETIC 評估）
- [x] 建立 Monte Carlo 與 P50／P80／P90（CA-006）
- [ ] 評估 ML 是否有足夠資料支持（評估框架已就緒（CA-006）；需真實／Proxy 資料才有意義）

### Stage 3B — Material Spec Compliance
- [x] 建立材料與文件測試集（CA-009：歷史 v1 合成 SPEC／COA benchmark 與正確答案；CA-048：七組英文 v2 SPEC 草案；CA-051：v2 SPEC parser 與連結 COA benchmark；CA-053～CA-059：SPEC 語料 v3 與引用真值，僅 SYNTHETIC）
- [x] 實作 PDF／Excel Parsing（CA-010；CA-061 增加 DOCX／CSV 讀取與原物料偵測確認）
- [x] 評估 chunking 與 Hybrid Retrieval（CA-017；CA-063／CA-064 SPEC v3 共 54 組，僅 SYNTHETIC；V9 付費模型比較仍屬授權閘門）
- [ ] RAG 規格審查（ADR-044；R1 規格庫完成於 CA-100，R2 檢索評估完成於 CA-101，R3 之後未核准）
- [x] 實作規格欄位擷取與單位正規化（CA-008A 單位正規化；CA-010 從文件擷取欄位；CA-060／CA-062 SPEC v3 CTQ 抽取器 0.1.0／0.2.0，僅 SYNTHETIC）
- [x] 實作 Deterministic Rule Engine（CA-008A）
- [x] 建立人工覆核、評估與 Audit Trail（CA-008A 審核流程；CA-012 合成資料端到端評估；CA-015 資料庫雜湊鏈稽核表；CA-066 本機版文件覆核流程）

### Stage 4 — 供應事件與風險分析
- [ ] 建立 Event Intelligence pipeline
- [x] 建立 Event Confidence／Impact 離線評分（CA-030，僅 SYNTHETIC；真實來源校正與影響評估仍待 C11）
- [ ] 建立 Event–Shipment Matching 與人工標註評估（部分完成：CA-036 合成資料候選匹配及 14 例手工標籤評估；真實來源／專家標註未執行）
- [x] 建立 Shortage Risk Engine（CA-007，僅 SYNTHETIC 評估）
- [ ] 建立共同事件傳播與重複計算防護
- [ ] 建立人工核准門檻

### Stage 5 — Action Recommendation
- [x] 建立催料建議（CA-011：`AR-EXPEDITE-LATE-SUPPLY` 等規則，商業行動一律待人工核准）
- [x] 建立收料／IQC 優先序建議（CA-011：`AR-IQC-PRIORITY`）
- [ ] 建立替代供應來源評估（部分完成：CA-011 只會建議「評估替代來源」，沒有供應商產能或報價資料，無法實際評估）
- [x] 驗證建議的依據、限制與可追溯性（CA-011：每筆建議都有 evidence_ids、rule_id／version 及測試，僅 SYNTHETIC）

### Stage 6 — 平台整合與 MVP
- [ ] 建立 Backend API 與模組整合（部分完成：CA-014 FastAPI 骨架；CA-038 風險／行動 graph；CA-050 replay 以離線 builder 串接 ETA→缺料→建議模組輸出；CA-066 本機版 SPEC 覆核 API；正式 API 層模組整合待後續）
- [ ] 實作 LangGraph Supervisor／Specialist Agents（部分完成：CA-038 離線風險／行動專門流程與 Supervisor；CA-043 本機 PostgreSQL checkpoint；其他專門流程、正式身分與 thread 所有權待後續）
- [ ] 建立內部 MCP 工具介面（部分完成：CA-042 in-process tools/list、tools/call 契約及 mock 測試；正式 SDK transport／trusted loader 待後續）
- [x] 驗證 Draft／Formal 資料與權限邊界（CA-015 schema／角色；CA-034 Draft／正式 SPEC 表、後端驗證、四眼與本機權限測試；HTTP 身分整合另待 P9）
- [ ] 整合 Dashboard、通知與 Audit Trail
- [ ] 完成端到端測試、成本與安全驗收
- [ ] 整理 Demo 與使用文件（部分完成：CA-041／050 SYNTHETIC replay 2.0.0 與 stage 21 文件；產品 dashboard 與使用手冊待後續）

## B. 任務索引

| Task ID | 日期 | Agent／Model | 任務名稱 | 狀態 | Commit |
|---|---|---|---|---|---|
| CA-192 | 2027-01-02 | Codex | 本機 Copilot AI 開關與已存讀信回答修正 | Completed with limitations；AI 試問通過，讀信八行修正、兩行標籤爭議；既有效能測試在全套超時 | 程式凍結 `6527470`；文件本次 commit |
| CA-191 | 2027-01-02 | Claude Code | ADR-076 AI 試用：Copilot、個案、讀信 | Completed with limitations；Copilot 通過；個案無效益；讀信安全項目未過，不啟用 | `33bfebf` 與本次 commit；網站 `fa40f75`（本機） |
| CA-190 | 2027-01-02 | Claude Code | ADR-076 Copilot 與缺料個案 | Completed with limitations；規則版，未呼叫模型 | 本次 commit；網站 `a134b40`（本機） |
| CA-189 | 2027-01-02 | Claude Code | ADR-076 30 封信件評分 | Completed；評分一次後修正一項 | `1b217f6` |
| CA-188 | 2027-01-02 | Claude Code | ADR-076 產銷試算 | Completed with limitations；本機合成資料，十題獨立手算未做 | 本次 commit；網站 `2dd573c`（本機） |
| CA-187 | 2027-01-02 | Claude Code | ADR-077 待驗貨依預計放行日計入 | Completed；本機合成資料 | `243114d`（訊息誤標 CA-186）；網站 `67f44f7`（本機） |
| CA-186 | 2027-01-02 | Codex | 對話 token 消耗分析與低輸出流程規則 | Completed with limitations；無用量表，無數值節省率 | 本次 commit |
| CA-185 | 2027-01-01 | Claude Code | ADR-076 測試信箱與 SpecGuard 併入供應商回覆、CA-184 獨立驗證 | Completed with limitations；本機合成資料，尚無獨立評分 | `ba290f6`；網站 `67760d2`（本機） |
| CA-184 | 2027-01-01 | Codex | ADR-075 儲存表單與工單需求量錯誤修正 | Completed with limitations；本機合成資料、Owner 的 8790 待重啟 | 本次 commit；網站 `8ab6264`（本機） |
| CA-183 | 2027-01-01 | Claude Code | 轉交採購清單改寫與 CA-182 獨立驗證 | Completed（只在本機）；CA-182 有 2 項待修 | 網站 `dd5ed7e` |
| CA-182 | 2027-01-01 | Codex | ERP 模擬整合網站與審查修正（ADR-075） | Completed with limitations；僅本機合成資料，Owner 試用待完成 | 本次 commit；網站 `e3aa7f3`（本機） |
| CA-181 | 2027-01-01 | Codex | 本機 ERP 模擬操作台、重新讀取 ERP、a–e 瀏覽器驗收（ADR-074） | Completed with limitations；僅合成資料與本機 | 本次 commit；網站本機 commit |
| CA-108 | 2026-12-24 | Claude Code（主 agent，Opus 5.6） | 擷取器 0.5.0（修正真實背板文件的讀取錯誤）；登入設定接上預覽；公開文件標記材料 | Completed；未看過的真實文件尚未評分 | 本次 commit |
| CA-109 | 2026-12-24 | Claude Code（主 agent，Opus 5.6） | 真實 Google 登入成功；開啟登入的 Cloud Shell 腳本 | Completed（本機）；腳本尚未在雲端執行 | 本次 commit |
| CA-110 | 2026-12-24 | Claude Code（主 agent，Opus 5.6） | 新增材料的 AI 建議：登入即可使用，本機開啟 | Completed；等 Owner 試用後才部署 | 本次 commit |
| CA-111 | 2026-12-24 | Claude Code（主 agent，Opus 5.6） | 登出後回到預設畫面，草稿與審查文件跟著帳號 | Completed（本機）；等 Owner 確認 | 本次 commit |
| CA-134 | 2026-12-26 | Claude Code（主 agent） | 三項修正：產品標題誤判、單位寫法、第二個數值的警告（extractor 0.11.0） | Completed（本機，未部署，未盲測） | 本次 commit |
| CA-161 | 2026-12-30 | Claude Code（主 agent） | 人工審查標準（AGENTS.md §8.2）與清單 `docs/HUMAN_REVIEW.md` | Completed：只改文件 | 本次 commit |
| CA-159 | 2026-12-30 | Claude Code（主 agent） | 可讀性重構第 1–3 項（AGENTS.md §5.1），輸出不變 | Completed（本機，未部署）：新舊程式 5,711 個比對欄位零差異 | 本次 commit |
| CA-160 | 2026-12-30 | Claude Code（主 agent） | 「單位由 AI 選擇」說明文字與部署前免費檢查 | Completed（本機，未部署、未公開） | 網站 `1aa610f`、本次 commit |
| CA-161 | 2026-12-30 | Claude Code（主 agent） | 首頁直接顯示三份示範，一按看到結果 | Completed（本機，未公開） | 網站 `3b83fba`、`2d5ff73`、本次 commit |
| CA-180 | 2027-01-01 | Claude Code | 去掉「與前次不同」與「與前次比較」 | Completed（只在本機） |
| CA-179 | 2027-01-01 | Claude Code | 待辦清單與會議模式的畫面：一週內／一個月內、推薦處置、實際日期（ADR-073 第 4 步） | Completed（只在本機）；等待 Owner 試用 |
| CA-178 | 2027-01-01 | Claude Code | 推薦處置與建議加購量（ADR-073 第 3 步，contracts 0.8.0） | Completed |
| CA-177 | 2027-01-01 | Claude Code | 接近真實的一個月示範資料、ERP 異動讀取（ADR-073 第 1、2 步） | Completed |
| CA-176 | 2027-01-01 | Claude Code | Owner 試用意見：早會清單改說原物料、首頁去掉適用對象、會議選單去掉時間字樣 | Completed |
| CA-175 | 2027-01-01 | Claude Code（主 agent＋subagent） | 會議模式的畫面（ADR-072） | Completed；等待 Owner 試用 |
| CA-174 | 2026-12-31 | Claude Code | 會議模式的資料：六頁各一組數字（ADR-072） | Completed |
| CA-173 | 2026-12-31 | Claude Code | 物料跟催改從 ERP pipeline 讀資料；一個腳本啟動全站（ADR-072） | Completed |
| CA-172 | 2026-12-31 | Claude Code（主 agent＋subagent） | 模擬 ERP 與 pipeline（ADR-072） | Completed |
| CA-171 | 2026-12-31 | Claude Code（主 agent＋subagents） | 物料跟催的用詞、封面、缺料清單與選日期 | Completed |
| CA-170 | 2026-12-31 | Claude Code | 讀信改用 AI 的費用、測試與通過標準（只有計畫） | Completed；等待 Owner 決定 |
| CA-169 | 2026-12-31 | Claude Code（主 agent＋subagents） | 追供應商工具：兩個角色走查後的修正，第三、四輪 QA（ADR-071，第 3 階段） | Completed with limitations |
| CA-168 | 2026-12-31 | Claude Code（主 agent＋subagents） | 追供應商工具：兩輪 QA 與修正（ADR-071，第 3 階段） | Completed with limitations |
| CA-167 | 2026-12-31 | Claude Code（subagent，主 agent 合併） | 供應商回覆：讀信、比對、報告、回信草稿（ADR-071，第 2 階段） | Completed with limitations |
| CA-166 | 2026-12-31 | Claude Code（subagent，主 agent 合併） | 今天要追的料：匯入、計算、清單（ADR-071，第 2 階段） | Completed with limitations |
| CA-165 | 2026-12-31 | Claude Code（主 agent） | 追供應商的日常工具：定案、共用資料格式、合成資料（ADR-071，第 1 階段） | Completed with limitations |
| CA-164 | 2026-12-31 | Claude Code（主 agent） | 上下不同的公差、AI 數值帶入人工覆核、同意框、再判讀一次（ADR-070） | Completed（2026-12-31 公開） | 網站 `ba6e267`、本次 commit |
| CA-163 | 2026-12-30 | Claude Code（主 agent） | Control Tower：不再自動載入 Demo；每頁有返回鍵 | Completed（2026-12-30 公開） | 網站 `1a39ce4`、本次 commit |
| CA-162 | 2026-12-30 | Claude Code（主 agent） | 全站「返回」一次退一層；首頁只留範例與上傳 | Completed（本機，未公開） | 網站 `a754304`、本次 commit |
| CA-158 | 2026-12-30 | Claude Code（主 agent） | 網站「新增材料」：說明還缺什麼；修正改單位後無法確認要求 | Completed（2026-12-30 公開） | 網站 `29cd2cd` 與本次 commit |
| CA-157 | 2026-12-30 | Claude Code（主 agent） | 修正盲測發現的三個問題（extractor 0.13.0），以已存回答重測 98 份已知文件 | Completed（本機，未部署）：處理正確 693／872 不變，錯的值 15 → 12，TI-2 的 6 個值改由人決定；兩份文件尚無 AI 回答 | 本次 commit |
| CA-156 | 2026-12-29 | Claude Code（主 agent） | AGENTS.md 新增 §5.1（程式要讓人讀得懂）；檢查現有程式的可讀性 | Completed：只改文件，程式未改 | 本次 commit |
| CA-155 | 2026-12-29 | Claude Code（主 agent；子代理蒐集、標註、裁決） | 本機版（prompt 4.0.0）對 32 份沒看過的新文件盲測 | Completed：依事先規則通過；參考值誤判 0／76，正確值顯示 107／175，處理正確 186／256（73%）；TI-2 有保留 | `fcfd1c6`、`7984b16` 與本次 commit |
| CA-154 | 2026-12-29 | Claude Code（主 agent） | 單位由 AI 從清單選、兩種單位並列、參考聲明時由人決定（prompt 4.0.0），再測 66 份已知文件 | Completed：依事先規則通過（一項剛好在上限）；參考值誤判 4 → 0，正確值顯示 242 → 274 | `bc2753d` 與本次 commit |
| CA-153 | 2026-12-29 | Claude Code（主 agent） | 本機建入「先問全文聲明」（prompt 3.0.0）並回歸 66 份已知文件 | Completed：回歸未通過；參考值誤判 15 → 4，程式規則的缺陷已修 | `fcb2a6d` 與本次 commit |
| CA-152 | 2026-12-29 | Claude Code（主 agent） | AI 判讀改善方法的小規模 A/B 測試（20 份已知文件） | Completed：「先問全文聲明」把誤判由 12、16 降到 0，未建入產品 | `541f015` 與本次 commit |
| CA-151 | 2026-12-28 | Claude Code（主 agent；子代理蒐集、標註、裁決） | SPECGUARD 凍結與最終盲測：第六批 29 份文件 | **Completed**：盲測未通過（11／90 參考值被當成保證值）；其餘兩項達標 | `ba5c8fc`、`269a439`、`276b385` 與本次 commit |
| CA-150 | 2026-12-28 | Claude Code（主 agent） | 到貨預測：公開資料來源調查（逐一開啟並檢查真實紀錄） | Completed（只調查；未匯入專案） | 本次 commit |
| CA-149 | 2026-12-27 | Claude Code（主 agent） | 上線步驟 0：5 份範例的新設計回答與部署包 | Completed；未部署 | `76a7601` 與本次 commit |
| CA-148 | 2026-12-27 | Claude Code（主 agent） | 上線評估：以 0.8.0 重做部署前檢查 | Completed（本機）；未部署 | 本次 commit |
| CA-147 | 2026-12-27 | Claude Code（主 agent） | 部分符合的數值可判「合格（與預設規格不同）」；修正「表格第一列被當成標題」 | Completed（本機）；未部署 | 本次 commit |
| CA-146 | 2026-12-27 | Claude Code（主 agent） | 本機 AI 即時試用；右側面板改為兩步驟，加入「不合格」 | Completed（本機）；未部署；標題誤認的修正待 Owner 同意 | 本次 commit |
| CA-145 | 2026-12-27 | Claude Code（主 agent） | 部署前的免費檢查（第二種 AI 設計） | Completed（本機）；未部署；範例的新回答待 Owner 同意付費 | 本次 commit |
| CA-144 | 2026-12-27 | Claude Code（主 agent） | 兩種標示改依「使用者接下來要做什麼」來分 | Completed（本機） | 本次 commit |
| CA-143 | 2026-12-27 | Claude Code（主 agent） | 網站用詞「規則」改為「關鍵字搜尋」，「系統沒找到」改為兩種標示 | Completed（本機）；用詞待 Owner 確認 | 本次 commit |
| CA-142 | 2026-12-26 | Claude Code（主 agent） | 第二種 AI 設計（A＋B）接上本機網站畫面，用已存的回答展示 | Completed（本機）；未部署 | 本次 commit |
| CA-141 | 2026-12-26 | Claude Code（主 agent） | 盲測後三項修正（extractor 0.12.0），用已存回答免費重測 | Completed；開發成績：處理正確 258→280／335 | 本次 commit |
| CA-140 | 2026-12-26 | Claude Code（主 agent） | 第八次 AI 盲測：第二種設計，第五批第 2 半 18 份（付費） | Completed；**首次達標**：正確顯示 60／89 | 本次 commit |
| CA-139 | 2026-12-26 | Claude Code（主 agent） | 第二種設計的警告分兩級，用已存回答免費重測 | Completed；82 個正確值：輕提醒 48、真的可疑 34 | 本次 commit |
| CA-138 | 2026-12-26 | Claude Code（主 agent） | AI 版第二種設計（A＋B：分欄回答、全部送 AI）與 19 份已知文件重測（付費） | Completed；開發成績：處理正確 87→130／172 | 本次 commit |
| CA-137 | 2026-12-26 | Claude Code（主 agent） | 第七次 AI 盲測：第五批第 1 半 19 份（付費） | Completed；未達標：正確顯示 41／102 | 本次 commit |
| CA-136 | 2026-12-26 | Claude Code（子代理標註與裁決，主 agent 驗證） | 第五批測試集：標註、裁決、分兩半鎖定 | Completed（已鎖定，未評分） | 本次 commit |
| CA-135 | 2026-12-26 | Claude Code（子代理蒐集，主 agent 整合） | 第五批測試集（十種新材料 37 份）：蒐集公開文件 | Completed（蒐集；未標註、未鎖定） | 本次 commit |
| CA-133 | 2026-12-26 | Claude Code（主 agent） | 第六次 AI 版盲測：第四批第 2 半 | Completed（未達標：49/102，差 2 項） | 本次 commit |
| CA-132 | 2026-12-26 | Claude Code（主 agent） | 五項修正：單位寫法、測試方法編號、測試條件警告、上下限與公差、數字寫法（extractor 0.10.0） | Completed（本機，未部署，未盲測） | 本次 commit |
| CA-131 | 2026-12-26 | Claude Code（主 agent） | 第五次 AI 版盲測：第四批第 1 半（九種新材料） | Completed（未達標：37/109） | 本次 commit |
| CA-130 | 2026-12-25 | Claude Code（主 agent＋子代理） | 第四批測試集（九種新材料 38 份）：蒐集、標註、分兩半鎖定 | Completed（未評分） | 本次 commit |
| CA-129 | 2026-12-25 | Claude Code（主 agent） | 三項修正：不補單位、多種尺寸不自選、僅供參考仍讀出（extractor 0.9.0） | Completed（本機，未部署，未盲測） | 本次 commit |
| CA-128 | 2026-12-25 | Claude Code（主 agent） | 四項修正（extractor 0.8.0）；第四次 AI 盲測：第 2 半 | Completed（未達標；API US$0.0126） | `c60401e`、本次 commit |
| CA-127 | 2026-12-25 | Claude Code（主 agent） | 第三次 AI 盲測：十種新材料，第 1 半 | Completed（未達標；API US$0.0122） | 本次 commit |
| CA-126 | 2026-12-25 | Claude Code（主 agent） | 評分工具支援新材料；凍結版本；第 1 半估價 | Completed（未盲測） | 本次 commit |
| CA-125 | 2026-12-25 | Claude Code（主 agent） | 補 17 種單位；有疑慮的值改為附警告顯示；完整表現拆解 | Completed（本機，未部署） | 本次 commit |
| CA-124 | 2026-12-25 | Claude Code（主 agent＋子代理） | 第五項評測指標；第三批測試集（其他原物料） | Completed（已鎖定，未評分） | 本次 commit |
| CA-123 | 2026-12-25 | Claude Code（主 agent） | 全文聲明改判參考值；重問 2 份文件並修正系列名稱誤擋 | Completed（本機，未部署；API US$0.0015） | 本次 commit |
| CA-122 | 2026-12-25 | Claude Code（主 agent） | 修正讀取器、規則與檢查，extractor 0.6.0 | Completed（本機，未部署） | 本次 commit |
| CA-121 | 2026-12-25 | Claude Code（主 agent） | 第二次 AI 盲測（真實公開文件） | Completed（未達標） | 本次 commit |
| CA-120 | 2026-12-25 | Claude Code（主 agent＋6 個 subagent） | 第二批真實文件：尋找、標註、核對、鎖定 | Completed（未評分） | 本次 commit |
| CA-119 | 2026-12-25 | Claude Code（主 agent） | 「文件沒有寫明」、四項標準評分、第二次讀值 | Completed（本機，未部署） | 本次 commit |
| CA-118 | 2026-12-25 | Claude Code（主 agent） | 下一次 AI 版盲測的通過標準（ADR-050） | Completed（只有規範） | 本次 commit |
| CA-117 | 2026-12-25 | Claude Code（主 agent）＋ 2 子代理 | 數值性質由人判斷、PDF 讀取修正、錯誤注入測試、簡報材料 | Completed（本機，未部署） | 本次 commit |
| CA-116 | 2026-12-25 | Claude Code（主 agent，Opus 5.6） | AI 版在同一批真實公開文件的盲測（付費） | Completed；未達標：正確顯示 5／89 | 本次 commit |
| CA-115 | 2026-12-25 | Claude Code（主 agent，Opus 5.6） | 核對全部標註；規則版在 24 份真實公開文件的盲測 | Completed；0 誤判，但只判定 2／102 | 本次 commit |
| CA-114 | 2026-12-25 | Claude Code（主 agent，Opus 5.6） | 抽查公開文件標註、評分工具、停用舊網址 | 標註抽查未達標，評分 Blocked（等 Owner） | 本次 commit |
| CA-113 | 2026-12-25 | Claude Code（主 agent，Opus 5.6） | 更新履歷能力盤點 | Completed | 本次 commit |
| CA-112 | 2026-12-24 | Claude Code（主 agent，Opus 5.6） | 登入、新增材料與 AI 建議上線 | Completed；等 Owner 在正式網站確認儲存 | 本次 commit |
| CA-107 | 2026-12-24 | Claude Code（主 agent，Opus 5.6） | Google 登入與個人設定（M4，本機）、修改視窗改版、M3 背板實測、刪除 `ZZ_TEST` | Completed（本機，未公開）；M3 讀取未達標 | 本次 commit |
| CA-106 | 2026-12-24 | Claude Code（主 agent，Opus 5.6） | SpecGuard 移除示範提示、新增材料入口、改寫試用說法；Google 登入提案 | Completed（畫面，本機）；提案待審；M3 等真實文件 | 本次 commit |
| CA-105 | 2026-12-24 | Claude Code（主 agent，Opus 5.6） | 管理員材料設定 M2：四步驟新增材料、試用模式、待確認名稱 | Completed（M2，本機） | 本次 commit |
| CA-104 | 2026-12-24 | Claude Code（主 agent，Opus 5.6） | SpecGuard 第二版公開；管理員材料設定 M1 | Completed（M1，本機） | 本次 commit |
| CA-103 | 2026-12-24 | Claude Code（主 agent，Opus 5.6） | SpecGuard 第三輪文字修正；管理員設定材料提案 | 待 Owner 審核 | 本次 commit |
| CA-102 | 2026-12-24 | Claude Code（主 agent，Opus 5.6） | SpecGuard 第二輪畫面修正、本機即時 AI、新增材料與 token 評估 | Completed（畫面待 Owner 看） | 本次 commit |
| CA-101 | 2026-12-24 | Claude Code（主 agent，Opus 5.6） | RAG R2：規格庫檢索評估；接手 SpecGuard UI/UX | Completed（UI 待 Owner 看畫面） | 本次 commit |
| CA-100 | 2026-12-24 | Claude Code（主 agent，Opus 5.6） | RAG R1：合成內部規格庫與評估規則 | Completed | 本次 commit |
| CA-099 | 2026-12-24 | Claude Code（主 agent，Opus 5.6） | RAG 規格審查範圍提案 | 待 Owner 審核 | 本次 commit |
| CA-098 | 2026-12-24 | Claude Code（主 agent，Opus 5.6） | 履歷能力盤點 | Completed | 本次 commit |
| CA-097 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | 公開規格文件：整理筆記、改用原廠版本、刪除 3 份 | Completed | 本次 commit |
| CA-096 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | 獨立測試集：公開文件下載與樣品審查 | 進行中 | 本次 commit |
| CA-095 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | 修復 CI 型別檢查；Actions 改用 Node.js 24 | Completed | `0566380`＋本次 commit |
| CA-094 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | SPEC 即時 AI 正式公開；獨立測試集指令 | Completed with limitations | 本次 commit；網站 `main` `49e845a` |
| CA-093 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | SPEC 即時 AI（本機完成） | Completed with limitations（未部署） | 本次 commit；網站 `feat/specguard`（本機） |
| CA-092 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | SPEC 網站正式公開 | Completed with limitations（AI 密碼流程未測；舊網址未更新） | 本次 commit；網站 `main` `094af43` |
| CA-091 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | 標準範例改為 8～9 頁；GCP 驗收通過 | Completed with limitations（網站未公開） | 本次 commit；網站 `feat/specguard`（本機） |
| CA-090 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | 規則讀一半、AI 補一半的標準範例；GCP 首次部署結果 | Completed with limitations（網站未公開） | 本次 commit；網站 `feat/specguard`（本機） |
| CA-089 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | Cloud Shell 部署包、範例說明 | Completed with limitations（未部署） | `791997d`＋本次 commit；網站 `feat/specguard`（本機） |
| CA-088 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | 標準範例改為每種原物料一份 | Completed | 本次 commit；網站 `feat/specguard`（本機） |
| CA-087 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | SPEC 上線準備（步驟 10、11、13）：存取控制、部署檔、驗收腳本 | Completed with limitations（未部署） | `050686a`＋本次 commit；網站 `feat/specguard`（本機） |
| CA-086 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | 標準範例合併為一組；取消文件來源檢查（ADR-042） | Completed | 本次 commit；網站 `feat/specguard`（本機） |
| CA-085 | 2026-12-23 | Claude Code（主 agent，Opus 5.6）；ADR-041 部分由另一 agent 撰寫 | 原文放大檢視、兩版共用範例、提交 ADR-041 | Completed with limitations | 本次 2 個 commit；網站 `feat/specguard`（本機） |
| CA-084 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | SPEC AI 頁面串接（重播模式）、兩版 STANDARD 範例 | Completed with limitations | 本次 commit；網站 `feat/specguard`（本機） |
| CA-083 | 2026-12-23 | 子代理（新版面）＋Claude Code（主 agent，Opus 5.6；驗收與測試） | SPEC AI 版盲測：第七代版面、90 份付費測試 | Completed with limitations（通過停止條件） | `b03398d`、`96d5770`＋本次 commit |
| CA-082 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | SPEC AI 版：修正 `to` 誤判、第一版排除掃描檔 | Completed with limitations（尚未盲測） | 本次 commit |
| CA-081 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | SPEC AI 版：核對分成「擋下」與「警告」兩級 | Completed with limitations（未達 50% 目標） | 本次 commit |
| CA-080 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | SPEC AI 版：V7／V8 與 60 份試驗（首次真實呼叫） | Completed；未達停止條件 | 本次 commit |
| CA-079 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | SPEC AI 版：OpenAI 連接程式、網站後端、試驗工具（stage 29） | Completed with limitations（離線；未呼叫模型） | 本次 commit |
| CA-078 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | SPEC 網站版本機開啟問題與頁面影像錯誤修正 | Completed | 本次 commit；網站 `779396d`（未推送） |
| CA-077 | 2026-12-23 | Claude Code（主 agent，Opus 5.6） | SPEC 網站版：規則版服務與頁面、AI 版設計預覽（ADR-040，stage 28） | Completed with limitations（僅本機，待 Owner 檢視） | 本次 commit；網站 `feat/specguard`（未推送） |
| CA-076 | 2026-12-22 | 子代理（新版面）＋Claude Code（主 agent，Opus 5.6；驗收與評分） | 第六代保留集版面；0.4.0 新種子評分一次（ADR-039 盲測第 1 輪） | Completed with limitations（安全目標達標） | `7de61ed`＋本次 commit |
| CA-075 | 2026-12-22 | Claude Code（主 agent，Opus 5.6） | 擷取器 0.4.0（看不懂就轉人工）、試片規則；ADR-039 | Completed | `37df2fc` |
| CA-074 | 2026-12-22 | 子代理（新版面）＋Claude Code（主 agent，Opus 5.6；驗收與評分） | 第五代保留集版面；0.3.5 新種子評分一次 | Completed（**評分未達標**） | `5d1eccb`＋本次 commit |
| CA-073 | 2026-12-22 | 子代理（實作）＋Claude Code（主 agent，Opus 5.6；審查與整合） | LLM 備援離線部分（假模型，未呼叫 API） | Completed with limitations | `f5a70e8` |
| CA-072 | 2026-12-22 | Claude Code（主 agent，Opus 5.6） | 擷取器 0.3.5（否定句方向、不取第一列） | Completed | `78f8155` |
| CA-071 | 2026-12-22 | Claude Code（主 agent，Opus 5.6） | 擷取器 0.3.4（分不清哪個上下限有效時轉人工、欄名單位） | Completed | `de3f83b`、`988d535` |
| CA-070 | 2026-12-22 | 子代理（新版面）＋Claude Code（主 agent，Opus 5.6；驗收與評分） | 第四代保留集版面；0.3.3 新種子評分一次 | Completed（**評分未達標**） | `dc191c9`＋本次 commit |
| CA-069 | 2026-12-22 | Claude Code（主 agent，Opus 5.6） | 擷取器 0.3.3（檢驗報告只認實測值、子項、一列兩組）；評分加入數值核對；LLM 引入時間點評估 | Completed with limitations | 本次 commit |
| CA-068 | 2026-12-22 | Claude Code（主 agent，Opus 5.6） | 擷取器 0.3.1／0.3.2；第三代保留集版面；一鍵快速評分；LLM 備援評估（未呼叫 API） | Completed with limitations | `c7bac11`、`cc8ef67`、`cef9fd0`＋本次 commit |
| CA-067 | 2026-12-22 | Claude Code（主 agent，Opus 5.6） | 網站專案盤點（唯讀）；擷取器 0.3.0；第二代保留集版面；評分讀取暫存 | Completed with limitations | `dac94b2`、`13ed7f8`、`f01e86a`、`76fc291`＋本次 commit |
| CA-066 | 2026-12-22 | Claude Code（主 agent，Opus 5.6） | SPEC MVP 步驟 7–8（本機版）：人工覆核、檔案儲存 API、頁面接通；單位 month 與 %/degC（契約 0.7.0） | Completed with limitations | `a9a833f`、`9e08cf0`、`1e63e29`＋本次 commit |
| CA-065 | 2026-12-22 | Claude Code（主 agent，Opus 5.6） | SPEC MVP 步驟 6：抽取結果接上規則引擎、合理範圍檢查、`EvidenceRef.section`（契約 0.6.0）、本地頁面設計 | Completed with limitations | `cb285cd`、`b787a51`＋本次 commit |
| CA-064 | 2026-12-22 | Claude Code（主 agent，Opus 5.6） | SPEC MVP 步驟 4：standard dense／hybrid 補完，54 組全部評分 | Completed with limitations | 本次 commit |
| CA-063 | 2026-12-22 | Claude Code（主 agent，Opus 5.5／5.6） | SPEC MVP 步驟 4：檢索評估（切塊 × 檢索法 × 查詢）；standard dense／hybrid 待向量 | Partially Completed | `9a0249e`＋本次 commit |
| CA-062 | 2026-12-21 | Claude Code（主 agent，Opus 5.5） | SPEC MVP 步驟 3：抽取器 0.2.0（多批號防護、附錄、產品卡片、散文）、新種子 holdout、splits v3.0.0、0.1.0／0.2.0 同集比較 | Completed with limitations | `6fed82a`＋本次 commit |
| CA-061 | 2026-12-21 | Claude Code（主 agent，Opus 5.5） | SPEC MVP 步驟 1–2：DOCX／CSV 格式雙胞胎與讀取器、原物料偵測與使用者確認；ADR-034 MVP 定義 | Completed with limitations | `6e5967c` |
| CA-060 | 2026-12-21 | Claude Code（主 agent，Opus 5.5） | SPEC 語料 v3 Phase D：CTQ 規則式抽取基線、splits v2.0.0、holdout 一次評分 | Completed with limitations | `b830837` |
| CA-059 | 2026-12-20 | Claude Code（主 agent，Opus 5.5） | SPEC 語料 v3.2：章節路徑、錨點與轉指鏈真值（ADR-032 (2)–(3)） | Completed with limitations | `bb22334` |
| CA-058 | 2026-12-20 | Claude Code（主 agent，Opus 5.5） | SPEC 語料 v3.1 覆蓋率稽核、挑戰批次與固定測試集（ADR-033） | Completed with limitations | `11f45c7` |
| CA-057 | 2026-12-20 | Claude Code（主 agent，Opus 5.5） | CA-029 收集器修正（停止原因、錯過輪次紀錄） | Completed | `27acff2` |
| CA-056 | 2026-12-20 | Claude Code（主 agent，Opus 5.5） | SPEC 語料 v3.1（版面家族、模組 BOM、CTQ 分散、holdout）＋ ADR-032 | Completed with limitations | `cbfd009` |
| CA-055 | 2026-12-20 | Claude Code（主 agent，Opus 5.5） | SPEC 語料 v3 Phase C（掃描化：Augraphy 降質＋Tesseract OCR） | Completed with limitations | `6268f03` |
| CA-054 | 2026-12-19 | Claude Code（主 agent，Opus 5.5） | SPEC 語料 v3 Phase B（世界模型＋九種文件類型＋干擾＋真值，`small`） | Completed with limitations | `e03c933` |
| CA-053 | 2026-12-19 | Claude Code（主 agent，Opus 5.5） | SPEC 語料 v3 Phase A（CTQ 登錄）＋ Phase E（公開文件基準 ledger） | Completed with limitations | `ec4477b` |
| CA-052 | 2026-12-19 | Claude Code（主 agent，Opus 5.5） | 擬真 SPEC 語料研究（格式多樣性與關鍵指標） | Completed（研究） | `84d4b8b` |
| CA-051 | 2026-12-19 | Claude Code（主 agent，Opus 5.5） | v2 SPEC parser 與連結 COA benchmark | Completed with limitations | `f68233e` |
| CA-050 | 2026-12-19 | Claude Code（主 agent，Opus 5.5） | P9-WP1 replay 2.0.0：多面板一致性預先計算 | Completed with limitations | `9860994` |
| CA-049 | 2026-12-19 | Codex（主 agent） | Claude Code 交接與當前進度文件同步 | Completed（文件交接） | `2b12ac3` |
| CA-048 | 2026-12-19 | Codex（主 agent） | 五類材料英文企業深度合成 SPEC v2 | Completed with limitations | `7bbd9de` |
| CA-047 | 2026-12-19 | Codex（主 agent） | CA-029 截止後原始檔與取樣節奏稽核 | Completed with limitations | `4887569` |
| CA-046 | 2026-12-19 | Codex（主 agent） | 五類材料企業級 SPEC 公開來源深度研究 | Completed（研究；未實作） | `c72b4c3` |
| CA-045 | 2026-12-18 | Codex（主 agent） | 五類材料英文合成 SPEC 覆蓋盤點 | Completed（文件稽核） | 本次 commit |
| CA-044 | 2026-12-18 | Codex（主 agent） | 離線可先行工作盤點與現況紀錄修正 | Completed（文件稽核） | 本次 commit |
| CA-043 | 2026-12-18 | Codex（主 agent） | P8-WP3 PostgreSQL checkpoint 後續 | Completed（本機持久化；production 綁定待後續） | 本次 commit |
| CA-042 | 2026-12-18 | Codex（主 agent） | P8-WP4 內部 MCP 工具契約 | Completed（離線契約切片） | 本次 commit |
| CA-041 | 2026-12-18 | Codex（主 agent） | P9-WP1 合成資料離線 replay | Completed（貨件時間線切片） | 本次 commit |
| CA-040 | 2026-12-18 | Codex（主 agent） | P9-WP2 離線邀請／額度與可信索引設計 | Completed（離線設計；正式整合待後續） | 本次 commit |
| CA-039 | 2026-12-18 | Codex（主 agent） | 履歷技術與成果參考文件 | Completed（文件整理） | 本次 commit |
| CA-038 | 2026-12-17 | Codex（主 agent） | P8-WP3 離線 LangGraph 流程 | Completed（離線切片；持久化待後續） | 本次 commit |
| CA-037 | 2026-12-17 | Codex（主 agent） | 精簡交接文件與必讀範圍 | Completed（文件流程） | 本次 commit |
| CA-036 | 2026-12-17 | Codex（主 agent） | P7-WP2 合成資料候選匹配與標註評估 | Completed（合成切片） | 本次 commit |
| CA-035 | 2026-12-17 | Codex（主 agent） | P5-WP4 正式里程碑匯入 | Completed（後端邊界） | 本次 commit |
| CA-034 | 2026-12-17 | Codex（主 agent） | P8-WP2 後端 Draft／正式權限邊界 | Completed（內部服務） | 本次 commit |
| CA-001 | 2026-12-15 | Claude Code／Claude Opus 5.5 | Stage 0 Audit＋技術可行性研究 | Completed | `05dc63d` |
| CA-002 | 2026-12-15 | Claude Code／Claude Opus 5.5 | Monorepo Foundation（ADR-017） | Completed | `3a860e4` |
| CA-003 | 2026-12-15 | Claude Code／Claude Opus 5.5 | 開發計畫與 ADR-018 | Completed | `971e970`、`631c6f7` |
| CA-004 | 2026-12-15 | Claude Code／Claude Opus 5.5 | P1 Domain Contracts、LLM Gateway、CI | Completed | `5763d7b`、`a378734`、`2e3315f`、`aacf3d1` |
| CA-005 | 2026-12-15 | Claude Code／Claude Opus 5.5 | P2 合成資料產生器（ADR-019） | Completed | `e00116d` |
| CA-006 | 2026-12-15 | Claude Code／Claude Opus 5.5 | P5-WP5～7 ETA Baseline／Monte Carlo／評估 | Completed（SYNTHETIC） | `18618b7` |
| CA-007 | 2026-12-15 | Claude Code／Claude Opus 5.5 | P6 Shortage Risk | Completed（SYNTHETIC） | `265461d` |
| CA-007b | 2026-12-15 | Claude Code／Claude Opus 5.5 | 缺料樂觀上界（Owner 決策） | Completed（SYNTHETIC） | `c25e169` |
| CA-008A | 2026-12-15 | Claude Code／Claude Opus 5.5 | Spec Compliance 契約＋規則引擎＋審核流程 | Completed | `32da608` |
| CA-008P | 2026-12-15 | Claude Code／Claude Opus 5.5（主 agent） | 平行前置：契約 0.4.0（ShortageForecast 共用化、建議可追溯欄位）＋文件格式規範 | Completed | `2356dbf` |
| CA-009 | 2026-12-15 | Subagent（Claude Opus 5.5）＋主 agent | 合成 COA／規格文件產生器（ADR-006、P4-WP2）＋交接文件、99641 下載 | Completed | `e2ade3f` |
| CA-012 | 2026-12-15 | Claude Code／Claude Opus 5.5（主 agent） | 規格合規端到端基準測試（T1） | Completed | `cd42550` |
| CA-013 | 2026-12-15 | Subagent（Claude Opus 5.5） | 99641 歷史資料分析＋logistics-collector（T2） | Completed | `fffe5ca` |
| CA-014 | 2026-12-15 | Subagent（Claude Opus 5.5） | FastAPI 後端骨架（T4） | Completed | `db59594`、`0a81bab` |
| CA-015 | 2026-12-15 | Claude Code／Claude Opus 5.5（主 agent） | 持久化基礎（ADR-026） | Completed | `12ad00e` |
| CA-016 | 2026-12-16 | Claude Code／Claude Opus 5.5（主 agent） | T2b 99641 參數校正 | Completed | `2b166c0` |
| CA-017 | 2026-12-16 | Claude Code／Claude Opus 5.5（主 agent） | T3 檢索 baseline | Completed | `5b1d238`、`a531c84` |
| CA-010 | 2026-12-15 | Subagent（Claude Opus 5.5） | 數位 PDF／Excel 解析與結構化切塊（P3-WP2） | Completed | `c23bf02` |
| CA-008Q | 2026-12-15 | Claude Code／Claude Opus 5.5（主 agent） | 四眼原則 demo 關閉＋docs/development 階段文件 | Completed | `c580699` |
| CA-011 | 2026-12-15 | Subagent（Claude Opus 5.5） | 規則式行動建議（P8-WP1） | Completed（誤觸停止後重新啟動） | `e75ce37` |
| CA-018 | 2026-12-16 | Claude Code／Claude Opus 5.5（主 agent） | Owner 工作偏好寫入 AGENTS.md §13、Codex 交接、補齊本紀錄 | Completed | `22993e2`＋本次 commit |
| CA-033 | 2026-12-17 | Codex（主 agent） | C11 港口管制頁條款／歷史唯讀查核 | Completed（VERIFY 保留） | 本次 commit |
| CA-032 | 2026-12-17 | Codex（主 agent） | CA-029 逾時排程恢復與休眠上限 | Completed（觀察仍 In Progress） | 本次 commit |
| CA-031 | 2026-12-17 | Codex（主 agent） | C11 航船布告來源適用性查核 | Completed（唯讀研究） | 本次 commit |
| CA-030 | 2026-12-17 | Codex（主 agent） | P7-WP1 合成資料事件證據評分與 C11 決策材料 | Completed（SYNTHETIC-only） | 本次 commit |
| CA-029 | 2026-12-17 | Codex（主 agent） | Stage 3A：高雄 TWPort 限量觀察啟動 | Completed with limitations（最終稽核 CA-047） | 本次 commit |
| CA-028 | 2026-12-17 | Codex（主 agent） | Stage 3A：Collector 本機持久化與 freshness | Completed（合成資料範圍） | `7e4905a` |
| CA-027 | 2026-12-17 | Codex（主 agent） | P5-WP4：離線里程碑候選匯入 | Completed（驗證核心） | `79aecda` |
| CA-026 | 2026-12-16 | Codex（主 agent） | Stage 3A：離線 MPB／TWPort Provider adapter | Completed（離線範圍） | `10420a0` |
| CA-025 | 2026-12-16 | Codex（主 agent） | P5-WP1：正式物流事件共用契約 | Completed | `25e9232` |
| CA-024 | 2026-12-16 | Codex（主 agent） | 調整 Stage 2 文件：單次建議改在對話回報 | Completed | `816ff9d` |
| CA-023 | 2026-12-16 | Codex（主 agent） | Stage 2 物流事件契約前置判讀與決策簡報 | Completed（正式 Schema Blocked） | `99f51f2` |
| CA-022 | 2026-12-16 | Codex（主 agent） | T6：混合檢索保留測試組調參 | Completed | `fdb0a6c` |
| CA-021 | 2026-12-16 | Codex（主 agent） | T5：以產生器 0.2.0 重跑 ETA／缺料合成資料評估；記錄 V9 指標決策 | Completed | `244a2ff` |
| CA-020 | 2026-12-16 | Codex（主 agent） | 統一進度代號導航與現況對照 | Completed | `64db99b` |
| CA-019 | 2026-12-16 | Codex（主 agent） | 修正開發文件索引與後端階段文件的過期授權狀態 | Completed | `c153db0` |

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

### CA-192 — 本機 Copilot AI 開關、讀信已知錯誤修正（ADR-076）

- **日期／授權：** 2027-01-02；Owner 授權本機 `gpt-6-luna`、只送合成資料、累計上限 US$0.10；讀信只重算已存回答，任務 4 才做新盲測。未委派子代理；未讀禁止的兩個資料夾。
- **內容：** `MSA_FOLLOWUP_AI=1` 才在該次程序開 Copilot AI，未設定時維持關閉；只從本機 secrets 取 OpenAI 所需欄位，持久帳本在 `data/processed/followup/ai-ledger.sqlite3`，預設總上限 US$0.10。SpecGuard kill switch 仍為 1，個案仍用固定順序。AI 無回答或額度不足退回關鍵字。讀信以通用檢查修正八行；K2-119 與 K2-078 的標籤有爭議，不為其特寫規則；`INSTRUCTIONS` 未改。見 stage 38、40 與 `docs/validation/REPLY_READING_REPAIR_CA192.md`。
- **實測與費用：** 8780 回 `{"ai":true}`，8781 預設關閉回 `{"ai":false}`。瀏覽器在 `localhost:5181` 問四題，查詢分別為 SHORTAGES、MATERIAL、WAITING_WORK、CHANGE_REQUESTED；「幫我改資料」畫面拒絕。四次付費呼叫的帳本累計 **US$0.000291**；讀信重算零費用，雲端資源零。成本是本地帳本實際值，非 API 平台帳單。
- **驗證：** `uv run --no-sync pytest -q tests/test_replies_ai_read.py` 39 passed；`MSA_LLM_KILL_SWITCH=1 uv run --no-sync pytest -q tests/test_followup_assistant.py`（載入本機資料庫環境）9 passed。`scripts/check_all.sh apps/backend` 360 passed／0 failed／36 skipped，ruff、mypy 與 LLM import check 通過。`scripts/check_all.sh modules/order_followup` 三次全套各 1,379 passed／1 failed／0 skipped；失敗均是未修改的 `test_many_short_lines_are_read_quickly` 在此主機超出 2 秒約 0.01–0.08 秒；單跑該測試 1 passed。三組重算命令和完整分項見驗證報告；blind-1 C 57/80 一般訊息完成、8/146 假警報、無新增安全錯誤。
- **限制／下步：** 全套讀信元件效能門檻未通過，不能宣稱完整驗收。blind-1 已成開發資料；任務 4 前不改凍結程式，也不啟用讀信 AI。程式凍結 commit `6527470`，文件本次 commit；網站 repo 未推送。最終狀態：Completed with limitations。

### CA-191 — AI 試用：Copilot、缺料個案、讀供應商訊息（ADR-076）

- **日期／授權：** 2027-01-02；Owner「先寫3.的prompt給codex 然後執行1. 2.」（上限 US$0.10 與 US$0.60）。
- **子代理（只寫資料夾外檔案）：** 一位寫 60 題與 20 個案例；一位寫 200 封訊息；一位不看答案獨立標註 200 封。主代理核對數量、雜湊值與格式。
- **Copilot：** 60 題對 56 題，關鍵字版 31 題，10 個更改要求全部拒絕；通過。評分程式第一次多比對了無關欄位，更正後以存檔回答重算。
- **個案：** AI 與固定順序都是 20／20，AI 多查 28 次；維持固定順序。第一次執行因服務不理會所選日期而無效，修正後重跑一次。
- **讀信（版本 `33bfebf`，200 封、363 行，只跑一次）：** 一般訊息完成 71 %（規則 16 %），假警報 5 %（規則 32 %）；但 2 行把矛盾或已過的日期當成確定，2 封漏顯示之後漲價的句子。依事先規則不啟用。事後已用程式檢查修正，只在已知訊息上確認，不是新分數。完整分項見 `docs/validation/REPLY_READING_AI_BLIND_CA191.md`。
- **試算驗算：** 規則、三個早上的資料和 Codex 提示詞放在 `/workspace/followup-qa/trial-1/`。寫規則時發現並修正：加量的用料排在同日既有工單之前。
- **驗證：** order_followup 1,369 passed；後端無資料庫 360 passed、35 skipped；以本機資料庫另跑 assistant 與 trial 12 passed；網站 267 passed；ruff、mypy、tsc、oxlint 通過。
- **費用：** US$0.0224＋US$0.0741＝US$0.0965；專案測試累計約 US$0.851。**最終狀態：** Completed with limitations

### CA-190 — Copilot 與缺料個案（ADR-076）

- **日期／授權：** 2027-01-02；Owner「接續加入ai agent/ ai copilot的預定功能」。未委派子代理。
- **內容：** Copilot 回答問題並帶到對應畫面；缺料個案整理一項物料的相關資料與通知草稿。兩者只查詢、不寫入。模型只選擇查詢項目，數字由程式查出。見 stage 40。
- **驗證：** 後端無資料庫 360 passed、33 skipped（需本機資料庫）；以本機資料庫另跑 assistant 6、mail 與 trial 12、erp 9 項，全部通過；其餘需資料庫而略過的測試本次未執行，因未改到相關程式。網站 266 passed；ruff、mypy、tsc、oxlint 通過。瀏覽器檢查桌面與手機，無頁面錯誤。一項網站測試原本要求這些頁面沒有 Copilot，因功能新增改為「只有新的 Copilot，且不呼叫控制塔的 Copilot」。網站第一次完整執行時 W3Pages 一項逾時，單獨及再次完整執行均通過。
- **限制：** 尚未用模型，效果與費用未量測；試用計畫 `docs/planning/ASSISTANT_TRIAL_PLAN.md` 等 Owner 核准。
- **費用：** US$0。**最終狀態：** Completed with limitations

### CA-189 — 30 封獨立信件評分一次（ADR-076）

- **日期／授權：** 2027-01-02；信件與答案由 Codex 撰寫，Owner 告知完成。評分版本 `74dd727`，無模型。
- **結果：** 完整分項見 `docs/validation/MAIL_FLOW_SCORE_CA189.md`。寄件人與訂單變更沒有誤判；規格 178 項中 58 項正確、84 項交由人判斷、34 項漏讀、2 項不符（經查為答案有誤）。
- **修正：** 漏讀來自同事轉寄的文件，已修正並加測試；修正後只在同一批已知信件上檢查，不是新分數。
- **限制：** 文件版面單一，比要求的變化少。**費用：** US$0。**最終狀態：** Completed

### CA-188 — 產銷試算（ADR-076）

- **日期／授權：** 2027-01-02；Owner「並接著開發產銷試算」。未委派子代理。
- **內容：** 一次試算一項變動（產線停機、訂單加量、交期提前），列出哪些客戶訂單延後、原因是工時或缺料；結果可帶入會議模式。新增三個唯讀 mart 檢視（migration 0008，只在本機 `msa_erp_demo`）。方法與理由見 stage 39。
- **驗證：** 無變動時，30 個早上與會議模式的訂單與原因完全相同。order_followup 1,341 項，平行執行時 1 項計時測試逾時，單獨重跑通過。後端 386 項，3 項因測試時載入了 secrets 環境變數而失敗；乾淨環境重跑這三個檔案 48 passed、1 skipped。erp-pipeline 56 passed；網站 263 passed；ruff、mypy、tsc、oxlint 通過。瀏覽器檢查桌面、手機寬度、帶入及移出會議，無頁面錯誤。
- **驗收條件更正：** 原寫「工時變少，延遲訂單數不會減少」並不成立：生產延到到料之後，該訂單就不再缺料。改為「訂單不會因此提早完成」，並在畫面列出這類訂單。
- **限制：** 十題獨立手算未做，因此舊控制塔仍留在本機選單。不含加班、委外、改順序、第二家供應商。
- **費用：** US$0。**最終狀態：** Completed with limitations

### CA-187 — 待驗貨依預計放行日計入（ADR-077）

- **日期／授權：** 2027-01-02；Owner「同意把待驗的貨改成以上四點的算法」。未委派子代理。commit `243114d` 的訊息誤標為 CA-186。
- **內容：** 待驗批自預計放行日起計入；逾期未放行不計並請品保處理；不合格不計；只靠待驗貨撐住的物料，列出最晚放行日。契約 0.11.0，migration 0007。見 stage 36 §11。
- **驗證：** order_followup 1,333 passed；網站 260 passed；CI success。30 個早上檢查：1/13 RM-1183 定位膠帶 2,700 PCS「最晚 1/20 放行，否則 1/21 停線」，1/14 逾期後轉為停線項目，其餘早上不變。瀏覽器確認 1/13 的「待品保放行」。
- **費用：** US$0。**最終狀態：** Completed

### CA-186 — 對話 token 消耗分析與低輸出流程規則

- **日期／授權：** 2027-01-02；Owner 要求在 CA-184 完成後評估 agent token 消耗，將不犧牲功能的做法寫入文件；需犧牲驗收或文件的選項先交 Owner 決定。執行者 Codex，未委派。
- **觀察：** 本次工作曾讀取過寬的檔案／diff 輸出、在最後小修改之前先跑網站完整測試而需要重跑，並反覆輪詢 CI。測試執行時間本身不是對話 token；工具輸出與重複說明會增加上下文。系統沒有提供此對話的 token 用量表，所以不宣稱總量或節省比例。
- **內容：** `AGENTS.md` §8.3 設定按主題限量閱讀、焦點紅綠測試後凍結程式再跑完整驗收、限定工具輸出、合併瀏覽器驗收、精簡 CI 狀態回報，以及文件以連結保留單一詳細證據。新增 stage 37 方法與限制，更新索引、交接及本紀錄。完整測試、瀏覽器、審查、CI 與三份交接文件均維持；沒有修改產品程式。
- **驗證：** 文件連結與章節以 `rg` 查核，`git diff --check` 通過；程式測試未執行，原因是本次僅修改流程文件。數值 token 降幅未驗證，未來若可取得用量表，須以同類任務比較。
- **待 Owner 決定：** 若日後想以省 token 為由改成只跑焦點測試、取消瀏覽器驗收，或移除必備的 coding log／stage／handover 更新，需先明確核准；本次未採用，詳 stage 37 §6。
- **費用／Commit：** 未呼叫付費 API 或新增計費資源；既有服務帳務未查。本次文件 commit，網站沒有變更。**最終狀態：** Completed with limitations（沒有 token 用量表）。

### CA-185 — 測試信箱、SpecGuard 併入供應商回覆（ADR-076）

- **日期／授權：** 2027-01-01；Owner 四項決定見 ADR-076。未委派子代理。
- **內容：** 本機測試信箱逐封讀信 → 通訊錄確認寄件人 → 規則分類 → 交期比對與 SpecGuard 規格比對 → 給供應商及公司內部的草稿 → 由人按寄出，只進本機寄件匣。網站新增收件匣、信件頁、寄件匣，信件內直接覆核規格；`/specguard` 保留。契約 0.10.0（聯絡人角色）。另完成設計文件：未來上線的收信方式、產銷試算、虛擬人物信件任務說明。
- **測試：** 後端 359 passed、23 skipped（skipped 為需資料庫或選用項目）；order_followup 1,326 項中，與其他檢查同時執行時 1 項計時測試逾時，單獨重跑通過；followup-contracts 5 passed；網站完整測試 259 passed（之後只改選單徽章，重跑 Mail 5 passed、Followup 59 passed）；ruff、mypy、tsc、oxlint 通過。
- **瀏覽器：** 以獨立服務檢查 8 封開發信件的桌面畫面、手機寬度收件匣，以及勾選未找到項目、寄出、開啟交期比對。無頁面錯誤。
- **CA-184 獨立驗證：** 檢驗放行、收料、工單需求量改 0 後表單都會關閉；還原後 `ChaseList` 與起始相同。通過。已重啟 8780、8790。
- **發現：** 收料後貨品進入待驗，依現行規則放行前不算可用，因此停線日可能提前（RM-1316 由 1/26 變 1/18）。非程式錯誤，是否調整規則待 Owner 決定。
- **限制：** 8 封信件是開發時使用，不是評分。掃描檔不讀；分類為規則，不是 AI。
- **費用：** US$0。**Commit：** `ba290f6`；網站 `67760d2`（只在本機）。**最終狀態：** Completed with limitations

### CA-184 — ADR-075 儲存表單與工單需求量錯誤修正

- **日期／授權：** 2027-01-01；Owner 指定為 ADR-075 內的錯誤修正。Codex 執行，未委派。先在主 repo `dev/foundation`、網站 `feat/followup` 各自 `git pull --ff-only`，均已是最新；網站起點 `dd5ed7e`。未改缺料計算、pipeline 或資料庫結構。
- **內容：** 網站以採購單號＋項次＋批次、檢驗批號或工單來源列辨識選取資料，不再用陣列位置。請求內容在 `try` 內組成；找不到原列時顯示可理解的錯誤，`finally` 一定解除忙碌狀態。寫入、更新與重新讀取全成功後關閉操作表單，保留結果與紀錄；中途失敗仍只重試剩餘步驟。操作台用 Pydantic 的巢狀 `field` 區分需求日 `date` 與需求量 `Decimal`，保留「不得小於已發料」規則。
- **先失敗再修正：** 新增的兩項網站測試在修正前 2 failed、3 passed，且檢驗再次點擊重現未捕捉例外；修正後焦點測試 5 passed。需求量 `0`、`86400`、`210` 的模型測試修正前 2 failed、1 passed、1 skipped；修正後三者皆作數量。資料庫回復交易另驗證三個值可依序寫入；已發料大於 0 時，改 0 仍拒絕。
- **真實瀏覽器：** Chromium 封鎖 `fonts.googleapis.com`／`fonts.gstatic.com`；使用獨立 5182／8782／8791 與 `/tmp/msa-ca184-browser`。RM-1183 放行 QL-00331、RM-1316 全數收 PO-2701025 2,800 KG、WO-260158 需求量改 0 都成功，表單關閉而結果／紀錄保留；PO-2701029 未被收料，只有一筆新收料。各次缺料追蹤與會議模式一致；每次還原後最終 `ChaseList` 全欄位與起始 JSON 相同，資料庫為 1/14 07:40。截圖在 `tmp/ca184_browser/`。只停止自行啟動的驗收服務，沒有停止 8780、8790、5181、8770、8000。
- **測試：** `scripts/check_all.sh apps/erp-simulator`：8 passed、8 skipped，ruff、mypy 通過；有資料庫的 `uv run pytest -q`：16 passed、0 skipped（異動在回復交易內）。網站 `npm test -- --no-file-parallelism`：254 passed、0 failed、0 skipped；`npm run typecheck`、`npm run lint` 通過。第一次 `check_all.sh` 停在新測試的 ruff 格式檢查，格式化後完整重跑通過；沒有刪除或弱化既有測試。SPEC 測試未帶入密鑰變數，也未重跑與本次無關的元件。
- **限制／費用：** 本機合成資料與瀏覽器驗證，尚非真實 ERP。Owner 現有的 8790 程序仍載入舊版 API；需要 Owner 協調重啟後才會生效，本次未碰該服務。沒有付費 API 呼叫或新增計費雲端資源；既有 CI 帳務未另查。
- **Commit：** 本次 commit；網站 `8ab6264`（`feat/followup`，只在本機，不 push）。**最終狀態：** Completed with limitations（Owner 的 8790 待重啟）。

### CA-183 — 轉交採購清單改寫與 CA-182 獨立驗證

- **Owner 決定（文字）：** 不寫「首日」，直接寫日期；語氣自然；請對方先交的數量用補足前的最大缺量，不是第一天的缺量；其他供應商只列交期天數、預計到貨日、最低下單數，由採購自行決定。
- **內容：** 畫面與複製文字共用同一份內容。其他供應商若已有未交訂單，同一行列出。詳細面板「首日缺量」改為「{日期}缺量」；Excel／CSV 欄名改為「停線日缺量」。契約 0.9.0：`PurchaseOption.min_qty`、`ReceiptUse.supplier_id`。計算規則未改。
- **測試：** 網站 252 passed，tsc、oxlint 通過；order_followup 1,318、contracts 5 passed；後端跟催無資料庫 77 passed、8 skipped，接本機資料庫的 ERP／會議 14 passed；ruff、mypy 通過。瀏覽器檢查桌面與手機寬度。測試資料只多出新欄位；舊句子的期望值依 Owner 決定更新。
- **CA-182 獨立驗證：** 四種搜尋、情境 a 至 c、還原後清單完全相同、會議模式一致、1/15 不可編輯、手機寬度都符合。發現 2 項錯誤，未修改，交回 Codex：(1) 儲存成功後表單未關閉；檢驗完成後再按一次會出錯並卡在「正在儲存」，收料後表單跳到下一張採購單並沿用舊數量；(2) 工單需求量無法改為 0，回 422。
- **限制：** 1/14 沒有「缺料且兩家都有未交訂單」的物料，該寫法只在測試中驗證。
- **Commit：** 本次 commit；網站 `dd5ed7e`（只在本機）。**費用：** US$0。**最終狀態：** Completed

### CA-182 — ERP 模擬整合網站與審查修正（ADR-075）

- **日期／授權：** 2027-01-01；Owner 明確核准 ADR-075，延伸 ADR-074。執行者 Codex，未委派子代理。只使用本機 `msa_erp_demo` 的合成資料；沒有部署、付費 API、真實 ERP／資料或網站 push。
- **內容：** 在網站 `feat/followup` 新增 `/followup/erp`，以既有頁框呈現選物料、事件、儲存並更新、前後結果與人可讀的紀錄。一次操作依序寫 ERP、執行既有 CLI、重新讀取追料快照；失敗只重試剩餘步驟，防止重複收料。1/15 擋下編輯，確認後才回到 1/14；自有匯入檔不清除。操作台改為 API-only，刪除舊 HTML／路由；搜尋加入料名、料號、採購單及工單，Pydantic 區分操作內容，缺欄位回 422，固定錯誤代碼由網站翻譯。重新讀取回傳日期與該日是否真有變動。`run_local_site.sh` 啟動 API；沒有改缺料計算、pipeline 規則或資料庫結構。
- **驗收證據：** Chromium 在獨立的 5182／8782／8791 與 `/tmp/msa-ca182-browser` 重跑 a～d：RM-1183 放行後不再預計停線；RM-1316 的 PO-2701029 改 1/25 後首日從 1/26 變 2/1；RM-1008 可用庫存 0 後 1/15 新增到一週內；還原後 `ChaseList` 所有欄位與起始 JSON 完全相同。每一步物料風險與會議模式相同。四種搜尋、1/15 禁止修改與「沒有變動」、雙擊及失敗重試只產生一筆收料、超量／負庫存／缺欄位 422 均通過。正式版關閉 flag 後，瀏覽器訪問路徑為找不到頁面，選單也不存在。桌面／手機、深淺色截圖與橫向溢位檢查見 `tmp/ca182_browser/`。最後確認資料庫 1/14 07:40 與追料原始清單。
- **測試：** `MSA_FOLLOWUP_ROOT=/tmp/msa-ca182-check scripts/check_all.sh apps/backend apps/erp-simulator`：後端 352 passed、23 skipped；操作台 5 passed、7 skipped；ruff、mypy 均通過，SPEC 未帶 secrets。帶本機 PostgreSQL 的後端 ERP／會議測試 14 passed；操作台 12 passed，資料庫異動測試都會回復交易。網站最後以 `npm test -- --no-file-parallelism` 250 passed、0 failed、0 skipped；`npm run typecheck`、`npm run lint`、`VITE_FOLLOWUP=0 npm run build` 通過且沒有 ERP 頁面 chunk。較早一次平行完整測試 250 passed；改載入條件後一次平行完整測試 249 passed、1 failed（既有 W3 頁面逾時），該檔單獨 7 passed；另一輪與建置同時執行時出現至少 7 項逾時，提早中止，逐檔重跑後全過。沒有改動或弱化舊測試。舊頁沒有測試可移除（0 項）。
- **驗收隔離：** 重啟測試網站時曾漏設 `FOLLOWUP_ORIGIN`，第一次瀏覽器腳本誤指向現有 8780；其 Origin 保護拒絕寫入，腳本立即停止。唯讀核對 8780 仍是 1/14 原始狀態。後續固定代理到 8782 與暫存目錄，沒有停止或重啟 Owner 的服務。
- **限制／費用：** 近期修改紀錄仍只在程序記憶體；還原 CLI 若失敗須重試還原。真實使用者與真實 ERP 未驗證。API／雲端費用 US$0（沒有呼叫）；本機服務與既有 PostgreSQL 用於驗收。
- **Commit：** 本次 commit；網站 `e3aa7f3`（`feat/followup`，只在本機，不 push）。**最終狀態：** Completed with limitations（Owner 試用待完成）。

### CA-181 — ERP 模擬操作台與重新讀取（ADR-074）

- **日期／授權：** 2027-01-01；Owner 明確核准 ADR-074。執行者 Codex，未委派子代理。範圍僅本機 `msa_erp_demo` 與 SYNTHETIC 資料；未部署、未使用付費 API、未推送網站。
- **內容：** 新增 `apps/erp-simulator/` FastAPI／HTML 操作台與 `scripts/run_erp_simulator.sh`；在既有 `erp_sim_rw` 權限下以同一交易刪除／插入一列，加入唯一列、非負數量、收料上限、來源與本機請求保護。後端新增 `POST /api/followup/source/refresh`，重讀 mart 並取代已顯示日期，同時保留本機決定；網站資料來源頁新增按鈕與中英文文字、失效並更新追料與會議快取。新增 CI 與 `scripts/check_all.sh` 元件；沒有 migration。
- **驗收證據：** `docs/development/36_ERP_PIPELINE_AND_MEETING.md` §10 的 a–e 手算與瀏覽器結果。CHANGES 與強制 FULL 的追料清單相同；最後還原的 `ChaseList` 所有欄位與初始 JSON 完全相同。使用另開的 8781／5182 和暫存 follow-up 目錄；現有 8780 未重啟或停止。資料型別 SYNTHETIC，不是實際 ERP 或商業效果驗證。
- **測試：** 網站 `npm test` 246 passed、0 failed、0 skipped；`npm run typecheck`（tsc）、`npm run lint`（oxlint）通過。後端 `MSA_FOLLOWUP_ROOT=/tmp/msa-ca181-ci scripts/check_all.sh apps/backend`：ruff、mypy 通過，pytest 352 passed、0 failed、22 skipped（未帶 secrets）；本機 PostgreSQL 的 `uv run pytest -q tests/test_followup_erp.py tests/test_followup_meeting.py`：13 passed、0 failed、0 skipped。pipeline 本機 PostgreSQL `uv run pytest -q`：56 passed、0 failed、0 skipped；無資料庫 `scripts/check_all.sh services/erp-pipeline`：9 passed、0 failed、47 skipped，ruff／mypy 通過。操作台本機 PostgreSQL `uv run pytest -q`：9 passed、0 failed、0 skipped；無資料庫 `scripts/check_all.sh apps/erp-simulator`：4 passed、0 failed、5 skipped，ruff／mypy 通過。初次資料庫回歸因舊測試假設最近四筆執行紀錄固定，1 failed、12 passed；調整為驗證最近紀錄排序與所顯示日期的 run 後重跑 13 passed。CI 的 PostgreSQL 測試明確略過。
- **限制：** 操作台近期修改紀錄僅留在程序記憶體。還原依序執行既有 `simulate`、`run` CLI；若第二步失敗，須排除後再重新讀取。尚未由真實使用者試用。API／雲端費用 US$0（未呼叫）；本機 PostgreSQL 與瀏覽器使用既有資源。
- **Commit：** 本次 commit；網站 `522d368`（`feat/followup`，只 commit 不 push）。**最終狀態：** Completed with limitations（Owner 試用仍待完成）。

### CA-180 — 去掉與前次的比較

- **內容：** 缺料追蹤去掉「與前次不同」數字卡與「與前次比較」欄，早會清單也去掉該欄；已解除缺料的清單保留並寫出原因。Excel／CSV 匯出與資料契約未改。
- **測試：** 網站 245 passed，tsc、oxlint 通過。驗證這項已移除功能的 1 項測試刪除，另 1 項縮減為仍存在的部分。
- **Commit：** 網站 `31d1007`（只在本機）。**費用：** US$0。**最終狀態：** Completed

### CA-179 — 待辦清單與會議模式的畫面（ADR-073 第 4 步）

- **內容：** 缺料追蹤、早會清單、轉交採購清單、會議模式都分成「一週內」「一個月內」，每項有推薦處置、負責、最晚日期、建議加購量；詳細面板列出核准供應商的交貨天數、最快到貨、建議量、是否趕得上。圖表改成每週一條並寫出品名。低於安全庫存但未預計停線的物料另列。文字一律寫實際日期與「預計因缺料停線」，不再出現今天、資料日、次一工作天。資料來源頁新增讀取紀錄。供應商回覆頁只改文字，清單沒有分成兩組。
- **測試：** 網站完整測試 246 passed（分三份同時跑），tsc、oxlint 通過。後端跟催測試 82 passed（接本機資料庫），其餘後端測試第一次 3 failed、287 passed：原因是執行時帶入了本機密鑰環境變數；在乾淨環境重跑這三個檔案 48 passed、1 skipped。contracts 5 passed；ruff、mypy 通過。瀏覽器在 1/5、1/12、1/14 與手機寬度看過，沒有錯誤。
- **測試期望值：** 因 Owner 要求的用字與欄位而更新；兩天的缺料示範資料由目前的服務重新錄製，會議示範資料以計算補上新欄位。
- **限制：** 安全庫存天數、24/7 產線、缺料頻率都是假設。1/14 有 13 張客戶訂單可能延遲，偏高，是缺料的連帶結果。角色 agent 走查依 Owner 指示未執行。
- **Commit：** 本次 commit；網站 `3099802`（只在本機）。**費用：** US$0。**最終狀態：** Completed

### CA-178 — 推薦處置與建議加購量（ADR-073 第 3 步）

- **內容：** `chase/actions.py` 依固定順序選出第一個有用的處置：放行檢驗 → 催逾期批次 → 提前已下單批次 → 請購單轉採購單 → 加購 → 加購並調整工單。加購量＝安全庫存－期間最低庫存，再依最小訂購量與倍數進位。推算範圍改為 7 天與 30 天（日曆天）。系統只建議，不下單，也不排最便宜的供應商。
- **測試：** `test_chase_actions.py` 為手算例子；order_followup 1,318 passed；後端相關測試通過。
- **Commit：** `fb85731`。**費用：** US$0。**最終狀態：** Completed

### CA-177 — 接近真實的一個月與異動讀取（ADR-073 第 1、2 步）

- **內容：** `factory_month.py` 產生 2027-01-04 至 02-02 共 30 個早上，產線 A 24/7、產線 B 兩班，有安全庫存，每個缺料都有預先安排的原因。多數早上一週內 0～1 項、一個月內 1～4 項，沒有物料真的停線。pipeline 只讀異動，週日完整核對；包含補登、沖銷與 1/12 第一次讀取失敗後重跑。
- **測試：** synthetic-data 新測試 6 passed；pipeline 55 項中先有 2 項失敗，修正後該 2 項重跑通過。一般日約讀 300 筆異動，而不是約 9,000 筆。
- **Commit：** `410dbf3`。**費用：** US$0。**最終狀態：** Completed

### CA-176 — Owner 試用後的第一批修改

- **內容：** 早會清單不再列檔名與列數，改成「依哪個時間的 ERP 資料，共檢查幾項生產所需原物料；停線、無法計算、無預計停線各幾項」，並可展開品名。契約 0.7.0 新增 `ChaseList.without_stop`。首頁所有產品去掉適用對象；會議選單去掉過去、現在、未來。
- **測試：** `modules/order_followup` 1,312 passed；contracts 5 passed；後端相關測試通過；網站完整測試 245 passed，tsc、oxlint 通過。期間 `PlanGate.test.tsx` 有一次在多項檢查同時執行時失敗，單獨重跑三次與最後完整執行都通過。
- **Commit：** 網站 `ce4780e`（只在本機）。**費用：** US$0。**最終狀態：** Completed

### CA-175 — 會議模式的畫面

- **內容：** 設計 **subagent** 完成頁框、今日重點、物料風險、供應商交期；之後完成生產達成、產能運用、訂單交付、情境比較與資料來源頁。主 agent 審查結論句的程式與畫面並重跑檢查，並修正情境比較的結論：同時說出對工單最有幫助的措施。
- **測試：** 網站完整測試 245 項中 244 passed、1 failed（結論句修改後期望值未更新）；更新後該檔 30 passed，tsc、oxlint 通過。1/12 與 1/15 兩天在瀏覽器走完七頁，沒有錯誤。
- **情境比較的資料（主 agent）：** `order_followup/chase/scenarios.py`，和缺料清單同一套計算，只改一個假設；手算例子 2 項，且「目前」這一列和缺料清單相同。
- **發現、未修：** 「第 3 項數量只能交 800，單價調整為 55.2 元」只讀到單價，數量只留在引用的原文裡（讀信規則的限制；已決定不再加規則）。
- **限制：** 整體改善或退步以 5 個百分點為界，是假設，未經主管確認。
- **Commit：** `17b5565`；網站 `17b75c3`、`ae232d1`、`7f71a8e`（只在本機，未推送）。**費用：** US$0。**最終狀態：** Completed

### CA-174 — 會議模式的資料

- **內容：** `GET /api/followup/meeting?day=` 回傳今日重點、物料風險、供應商交期、生產達成、產能運用、訂單交付；定義寫在 `docs/architecture/MEETING_MODE.md`。缺料直接用物控的清單，不另外計算。
- **測試：** `tests/test_followup_meeting.py` 5 passed（小例子手算；另一項和缺料清單比對）；ruff、mypy 通過。
- **限制：** 主管想看什麼仍是假設，未經主管確認。畫面與情境比較尚未製作。
- **Commit：** `4c09b96`。**費用：** US$0。**最終狀態：** Completed

### CA-173 — 物料跟催改從 ERP pipeline 讀資料

- **內容：** 新增 `erp_source.py`；檔案匯入和 ERP 共用同一段儲存程式 `save_day`；服務啟動時自動載入；`GET /source` 說明資料新舊與有問題的列；資料庫沒回應時回 503，不刪資料。`scripts/run_local_site.sh` 一次啟動四個服務。
- **驗收：** 十個工作天的完整缺料清單，ERP 與檔案兩種來源相同（`test_followup_erp.py` 5 passed）。
- **過程中發現並修正：** (1) 資料庫數字帶尾端零（972.000000），會印在信件裡；(2) 測試失敗時 pytest 把含密碼的本機唯讀資料庫位址印在終端機輸出，已立即更換密碼並改寫測試，未進入 Git。
- **Commit：** `84b10e0`。**費用：** US$0。**最終狀態：** Completed

### CA-172 — 模擬 ERP 與 pipeline

- **內容：** 產生器（主 agent）：十個工作天、19 張表。Pipeline（**subagent 執行**，主 agent 審查 `run.py`、`database.py`、資料表檢視並重跑檢查）：raw → staging → core → mart，資料庫 `msa_erp_demo`，只放合成資料。
- **測試：** 有資料庫 51 passed；沒有資料庫 9 passed、42 skipped（CI 沒有 PostgreSQL）。ruff、mypy 通過。
- **修正：** subagent 發現產生器的工單指向尚未成立的客戶訂單；改為留空並加測試。
- **限制：** SQL 01、02、05 已由主 agent 逐行審查，03、04 由測試驗證。真實 ERP 的欄位會不同，需另外對應與授權。
- **Commit：** `b594656`、`0a894df`、`dcd2789`、`9567a79`、`0aba61a`。**費用：** US$0。**最終狀態：** Completed

### CA-171 — 物料跟催的用詞、封面、缺料清單與選日期

- **內容：** 語言專家（**subagent**）整理用詞表並改寫文字；設計（**subagent**）重做封面、頁框、日期選擇與缺料清單；主 agent 加 `POST /demo/day`、改匯出檔與報告用詞，並逐一點過所有入口。
- **原因：** Owner 回報用詞難懂、介面退化、提醒太多、不能回到前一天、封面太直接，以及會議模式與 SpecGuard 連不上（主 agent 沒有啟動這兩個服務）。
- **測試：** 網站 210 passed、tsc 與 oxlint 通過；後端 63 passed。
- **Commit：** `df8c416`、`9782f33`；網站 `a8fde2f`、`7042569`（只在本機，未推送）。回覆頁之後完成並驗收：網站 211 passed、tsc 與 oxlint 通過，所有入口逐一點過。**費用：** US$0。**最終狀態：** Completed

### CA-170 — 讀信改用 AI 的計畫

- **內容：** `docs/planning/REPLY_READING_AI_PLAN.md`：模型、費用（預估 US$0.38，上限 US$0.60）、測試與通過標準。沒有付費呼叫。
- **待 Owner 決策：** 是否同意這個計畫。**Commit：** `574702e`。**最終狀態：** Completed

### CA-169 — 追供應商工具：角色走查後的修正，第三、四輪 QA

- 日期：2026-12-31；授權：ADR-071 與 Owner「如果沒有要我決策的部分你就直接開發…」；費用 US$0；沒有部署，網站沒有推送
- 委派：物控開發、採購開發、Frontend、QA 與兩個角色 agent；主 agent 負責契約 0.4.0～0.6.0、接受日期的歷史、合併與核對
- 追料清單：匯出檔與畫面一致；盤點與 ERP 不同時用較少者並請人決定；電話日期可撤回，部分數量要說明其餘；累計缺量；轉採購指向真正能補缺口的訂單；檔案不完整時不判定解決
- 供應商回覆：漲價與取消獨立標出；拒絕的句子不再能一鍵變成同意；信裡的日期只詢問、不預填；先問物控可回答；拒絕會留在等待；可改決定
- 結果（合成資料，完整表格 `docs/validation/FOLLOWUP_QA_CA169.md`）：第四輪 150 封新信，默默漏掉 1、錯誤數值 0；平常信 75 封中 29 封不必處理不清楚的項目。修正後隨機情境 5,037 個停線日，0 個被藏住
- **結論：** 用規則讀信無法推廣到新寫法，誤報約三分之一，不再補規則；是否改用 AI 讀信由 Owner 決定
- 測試（`7158308`）：`modules/order_followup` 1,309 通過；後端 `tests/test_followup*.py` 70 通過；ruff、mypy 通過；307 個缺料與標準答案 0 差異。後端完整測試未在本機重跑，由 CI 執行
- 沒有測：真實信件、真實 ERP 匯出檔、真實使用者、兩人同時使用

### CA-168 — 追供應商工具：兩輪 QA 與修正

- 日期：2026-12-31；授權：ADR-071 與 Owner「如果沒有要我決策的部分你就直接開發…」；費用 US$0；沒有部署，網站沒有推送
- 委派：QA agent（只回報，不改檔）兩輪；採購開發 agent 修正讀信；物控開發 agent 修正匯入；採購與物控角色 agent 以真實瀏覽器各走一遍。主 agent 修正接受日期的歷史、網址檢查，並合併
- 結果（全部合成資料，完整表格在 `docs/validation/FOLLOWUP_QA_CA168.md`）：第二輪 150 封新信，默默漏掉 0、錯誤數值 1；平常信件 106 項中誤報 26 項。第一輪在 339 項中有 13 項被說成相同且沒有顯示原句、9 項錯誤數值，修正後都是 0（開發者已知這些例子）
- 第二輪找到三個會藏住停線的流程問題（重新決定、分批後改回、ERP 改到分批的最後一天），已在 `c9e0356` 修正並加測試；**修正後尚未重跑隨機測試**
- 測試（`c9e0356` 內容）：後端 `tests/test_followup*.py` 44 通過；`modules/order_followup` 667 通過；ruff、mypy 通過。後端完整測試未在本機重跑，由 CI 執行
- 角色走查結論：兩個角色都認為還不能給 Owner 試用；要改的項目列為 CA-169
- 沒有測：真實信件、真實 ERP 匯出檔、真實使用者、兩人同時使用

### CA-167 — 供應商回覆：讀信、比對、報告、回信草稿

- 日期：2026-12-31；執行：subagent（採購開發），主 agent 合併（`a8c16ef`、`b04d003`）；費用 US$0，沒有使用 AI 模型
- 新增：`modules/order_followup/src/order_followup/replies/`、`msa_backend/followup/reply_routes.py`；接受的日期立即進入追料清單；契約 0.3.0
- 內部報告與給供應商的草稿是兩種沒有共同父類別的資料；QA 檢查 440 份草稿，沒有內部資料外洩
- 核對：三組合成資料 45 封信、215 項，210 項正確，5 項交給人看，漏掉 0（主 agent 執行）
- 限制：附件不讀；沒有真實信件

### CA-166 — 今天要追的料：匯入、計算、清單

- 日期：2026-12-31；執行：subagent（物控開發），主 agent 合併（`4ffa42b`、`64f797a`、`e7febae`）；費用 US$0
- 新增：`modules/order_followup/src/order_followup/chase/`、`msa_backend/followup/chase_routes.py`、`state_routes.py`；契約 0.2.0（接受真實 ERP 的編號寫法、記錄誰填日期）
- 核對：三組合成資料 307 個缺料、所有欄位，與標準答案 0 差異（主 agent 執行）；QA 的獨立計算程式 320 個隨機情境、2,179 個停線日，0 差異
- CI 曾失敗：新元件被列為執行時依賴，會進入公開服務包；改為開發依賴後通過
- 網頁：Frontend subagent 完成兩個頁面並接上本機服務（網站 `feat/followup`，本機提交 `41f11a7`、`835e4f5` 及其後，未推送；正式建置預設關閉）

### CA-165 — 追供應商的日常工具：定案、共用資料格式、合成資料

- 日期：2026-12-31；授權：Owner「同意以這 21 項定案，開始第 1 階段」；之後「如果沒有要我決策的部分你就直接開發，不用每個階段都停下來 如果有重大品質缺陷或者是不清楚的開發路線再停下來跟我報告」；費用 US$0；沒有部署
- 定案：`docs/planning/PRODUCT_DIRECTION.md`、ADR-071、`PROJECT_SCOPE.md` §1、§13
- 委派（唯讀）：採購角色與物控角色 agent 各檢視一次流程。採納的修改在 PRODUCT_DIRECTION §9a。這是角色扮演的假設，不是使用者證據
- 新增：`packages/followup-contracts` 0.1.0、`modules/order_followup`（骨架）、`msa_backend/followup`（本機服務與儲存）、`docs/architecture/FOLLOWUP_API.md`、`msa-synthetic followup`（10 個早上、72 個料、17 種埋入情況）；CI 與 `check_all.sh` 加入兩個元件
- 標準答案在儲存庫外的 `/workspace/followup-qa/`，只給 QA；開發 agent 不得讀答案與產生器。雜湊（SHA-256 前 12 碼）：seed 1 `9be9fb864a0e`、seed 2 `d0152df15488`、seed 3 `b80f354e1a81`
- 測試：followup-contracts 5 通過；order_followup 1 通過（只有骨架）；合成資料新增 8 通過；後端新增 3 通過；ruff、mypy 通過。合成資料與後端的完整測試未執行（只新增檔案），由 CI 執行
- 沒有測：真實使用者、真實 ERP 匯出檔；網頁尚未開始

### CA-164 — 上下不同的公差、AI 數值帶入、重複判讀

- 日期：2026-12-31；授權：Owner「如果spec是-10, +30這種誤差表示的話系統會讀不懂，加入讓系統讀懂這種／ai檢測出來的數值目前沒有直接帶入人工復合…／同意鍵就不見了。修正這個問題／我希望可以重複判讀」；未委派；費用 US$0；沒有部署，沒有推送網站 `main`
- 公差：「300 -10/+30 mm」等寫法讀成 290～330 mm，用於文件、AI 回答、人工更正與買方要求（extractor 0.14.0，`docs/validation/SPEC_EXTRACTOR_0_14_0.md`）；寫法不明確的仍交給人
- **途中發現的缺陷：** 規則把「300 mm ±5%」讀成 ±5 mm（應為 ±15 mm），可能誤判合格。本機已修，**公開版 `76a7601` 仍有**
- 網頁與服務：更正欄位先帶入 AI 的數值與位置（被擋下的要按一下才帶入）；同意框不再消失；「再判讀一次」顯示費用上限，已由人確認的項目不變，失敗時保留上一次結果
- 測試：`modules/spec_compliance` 與 `apps/backend` 全部測試分組執行，結果見下；ruff、mypy 通過；98 份已知文件 872 項免費重播，沒有一項改變；錯誤注入 3,896 列相同。網站 vitest 分組全部通過（SpecGuard 頁 52、設定與新增材料 17、其餘 86），lint、型別檢查、建置通過。真實瀏覽器 1300 與 390 px 以假 AI 走過完整流程
- 結果：`modules/spec_compliance` 1346 通過、0 失敗、2 略過；`apps/backend` 275 通過、0 失敗、15 略過（略過的 17 項都需要另外開啟的本機資料庫，未執行）
- 調整的既有測試一項：`test_material_setup.py` 原本記錄「買方要求不接受上下不同的公差」，依 Owner 要求改為新的預期值。`SpecSetup.test.tsx` 一項在多組同時執行時超過 30 秒，單獨重跑 7 項通過
- **服務更新包（2026-12-31，Owner「製作新的服務更新包」）：** `6100fa59dd51`，SHA-256 `98c2e55ad216…5108`；乾淨環境安裝後兩種 AI 設計各 23／23；公開版網頁與新網頁各配新服務，1300 與 390 px 正常。舊包另存 `tmp/spec-web-cloudshell-0c5e952.tar.gz`
- **部署與公開（2026-12-31）：** 服務由 Owner 部署，`check.sh` 20／20；Owner「把 feat/specguard（ba6e267）推送到網站的 main 正式公開」，`1a39ce4..ba6e267` 已推送，約 35 秒後生效。公開網址以合成文件走過（1300 與 390 px）：雙邊公差與 ±5% 讀取正確，範例、更正提示、材料設定的上下誤差欄位正常，沒有頁面錯誤。沒有在公開版執行付費 AI，因此「再判讀一次」與帶入 AI 數值未在公開版驗證
- 沒有測：付費 AI、真實手機、未看過的文件（872 項裡沒有結果因新寫法改變，不能說明真實文件的讀取率）

### CA-163 — Control Tower 起始畫面與返回鍵

- 日期：2026-12-30；授權：Owner「control tower不要預設載入demo，在總覽的部分放兩個按鈕: 載入demo以及匯入資料」「control tower專案沒有直觀的返回鍵，這部分也修正一下」；未委派；費用 US$0；沒有推送網站 `main`（網站 `1a39ce4`）
- 沒有計畫時顯示「載入 Demo」與「匯入資料」（到「資料與品質」的上傳分頁）；其他需要計畫的頁面也是同一畫面。Demo 仍是原本的擴充示範計畫；開始載入後重新整理不會重複執行
- 頁首固定有「返回」：退回上一步；沒有上一步時先到總覽，再到產品組合。內容區的「返回先前分析」只在起點超過一步時顯示
- 測試：網站 vitest 分組執行全部通過，lint、型別檢查、建置通過。原本驗證「自動載入」的測試依 Owner 的決定改為按下按鈕才載入；真實瀏覽器 1300 與 390 px 走過
- **公開（2026-12-30）：** Owner「把 feat/specguard 的這五個版本推送到網站的 main，正式公開」。`29cd2cd..1a39ce4` 已推送；公開網址以 1300 與 390 px 走過範例、返回、材料設定、載入 Demo、匯入資料，結果正確，沒有執行付費 AI。服務仍是 `76a7601`
- 上線後約 1–2 分鐘內有頁面載入卡住，之後 31 個程式檔取三輪皆正常，推測是新檔案尚未傳到所有節點。重複測試另外碰到同一來源每小時新訪客上限（429），畫面顯示「連不到檢測服務」，說法不準確，尚未修改
- 沒有測：真實手機

### CA-162 — 全站返回邏輯與首頁精簡

- 日期：2026-12-30；授權：Owner「1.選擇原物料的部分可以去掉了…先看示範也改成叫做範例即可／試用範例的10份也去掉…請做完整的調查並且修正這些不直觀的操作」；未委派；費用 US$0；沒有推送網站 `main`
- 原因：開啟的文件、設定步驟與分頁只存在畫面狀態，沒有進入瀏覽紀錄；頁面上的「回到」連結又多疊一頁，接著按返回會回到剛離開的頁面
- 規則（`web/src/lib/navigation.ts`）：開啟新內容加一步；篩選只更新網址；「回到」退回原來那一步並恢復捲動位置
- SpecGuard：文件、重新選擇材料、材料設定、新增材料的四個步驟都可返回與重新整理；返回時自動儲存已填內容；左上箭頭一次退一層；放大圖、修改表單、手機的項目面板用返回關閉
- Control Tower：資料、物料、行動中心的分頁，指南章節，手機選單與指南側欄；情境切換不再各留一步
- 首頁：移除「1. 選擇原物料」與範例清單（規格比對 10 份、AI 5 份）；上傳後由系統建議材料，由人確認。「先看示範」改為「範例」
- 測試：網站 137 項，最後一次完整執行 136 通過、1 失敗（網址原本要求只能有情境，現在也記住分頁；改為檢查情境值後該檔 6 項通過）；lint、型別檢查、建置通過。移除 3 項針對已移除畫面的測試，其餘依新畫面調整操作步驟。真實瀏覽器 1300 與 390 px 走過上述返回路徑
- 沒有測：真實手機、以公開版服務 `76a7601` 重走（呼叫的介面沒有改變）。沒有改：小型確認視窗不佔一步；上傳自有 CSV 的欄位設定離開頁面後仍不保留

### CA-161 — 首頁直接顯示三份示範

- 日期：2026-12-30；授權：Owner「為了讓使用者可以快速直觀的了解網頁功能，我希望你可以把demo重放出來(不一定要五個都放)」；未委派；費用 US$0；沒有推送網站 `main`
- 查明：範例沒有刪除。2026-12-24 加入登入時改為訪客從空白開始（ADR-047），範例要先按「載入範例材料」，再展開右側清單才看得到
- 修改（只有網頁）：首頁最上方三張示範卡，一按就載入範例材料、採用預先填好的材料並顯示結果。規格比對頁：全部合格、有不合格、要由人判斷各一；AI 頁：三份長型錄，執行 AI 仍需密碼。帳號只有自己的材料、沒有範例材料時不顯示
- 檢查：用公開版的服務 `76a7601`（空白起始與已載入兩種）走過 6 份示範，1300 px 全部、390 px 規格比對頁，每份約 1–3 秒，結果與卡片說明相符，無橫向捲動
- 同日 Owner 看過本機畫面：「一樣把示範收到旁邊，但是稍微明顯一點」。改放右側欄最上方，展開並加外框；手機放在內容上方（`2d5ff73`）。改後重跑：132 項與瀏覽器檢查全部通過
- 測試：網站 vitest 132 通過（新增 2）、lint、型別檢查、建置通過。兩項既有測試改為指明「選擇原物料」區塊內的按鈕（頁面多了同名開頭的示範卡），驗證內容不變。第一次執行有 PlanGate、OverviewPage、W3 三項失敗，當時另一個專案的測試佔滿電腦；限制同時數後全部通過。Python 程式沒有修改，未執行

### CA-160 — 「單位由 AI 選擇」的說明文字與部署前免費檢查

- 日期：2026-12-30；授權：Owner「同意在本機補上「單位由 AI 選擇」的說明文字，並完成免費的部署前檢查」；未委派；沒有部署，沒有推送網站 `main`；費用 US$0
- 文字：分三種情況：系統不認得單位寫法、AI 與系統讀到的單位不同、項目沒有單位；中英文都有。服務會顯示的疑點代碼已逐一比對，沒有其他缺漏
- 部署包 `0c5e952ddb0d`：乾淨環境兩種設計各 23／23；公開版的包另存為 `tmp/spec-web-cloudshell-76a7601.tar.gz`，供退回
- 瀏覽器：新網頁配新服務，5 份範例都走到結案；用本機假模型走過單位說明到採用（1300 與 390 px，無橫向捲動）。鋁框範例第一次因 8 個瀏覽器同時執行而回「使用人數較多」（原有上限），單獨重跑正常
- **更新順序與上次相反：先網頁，再服務。** 舊網頁配新服務會顯示代碼 `UNIT_BY_MODEL`；新網頁配公開版服務正常
- 額度：60 頁文件一次執行（含重試）最多預留 US$0.0214，低於每人每天 US$0.03
- 漏洞：網站 0，Python 仍只有 `pillow` 1 個（沒有修正版）；相依套件沒有變
- 測試：網站 vitest 130 通過（新增 3）、lint、型別檢查、建置通過；Python 程式沒有修改，未重跑（`0c5e952` 的 CI 通過）
- 發現、未修：換算後的數值會顯示全部小數，例如 13.5 ksi 顯示為 93.0792195 MPa
- 沒有測：雲端環境、以新提示詞經由服務的付費呼叫、真實手機

### CA-161 — 人工審查標準與清單

- 日期：2026-12-30；授權：Owner 要求加入審查標準與規則、建立 `docs/HUMAN_REVIEW.md`，標準要嚴、AGENTS.md 字數要少；未委派；費用 US$0
- 內容：AGENTS.md §8.2（兩個條件都符合才需人工審查，最多 10 個檔案）；清單列入 9 個檔案，狀態都是未審
- 與提案的差別：原提案是符合任一項就要審，改為兩項都要符合；合併到 `main` 或部署前改為提醒 Owner，不強制擋下，以減輕負擔
- 測試：未執行，因為只改文件

### CA-159 — 可讀性重構第 1–3 項，輸出不變

- 日期：2026-12-30；授權：Owner「在 dev/foundation 上進行第 1–3 項重構」（CA-156 的提案；條件是 CA-155 盲測先跑完，已於 2026-12-29 完成）；費用 US$0；未委派
- 第 1 項：刪除 5 個沒有人呼叫的函式（`_column`、`_latin_ok`、`items_for`、`is_zip`、`model_json_schemas`）與 `v2/evaluate.py` 結尾一個不可能成立的檢查。`backend_draft_writer` 保留（之後要接線）
- 第 2 項：`spec_ai.py` 的 `_result()`：每種結果各自寫出完整輸出，不再先寫後覆寫
- 第 3 項：`v3/extract.py`：`extract()` 分成 6 個有註解的步驟；隱藏狀態 17 個減為 13 個，集中宣告並說明；`_row_candidates()` 分成表格與文句兩段；`_resolve_in_inner` 併回 `_resolve_in`
- 版本號不變（extractor 0.13.0），因為輸出沒有改變
- 新舊比對（免費，不呼叫 AI）：655 份文件（434 份合成、221 份公開），加上兩種設計的已存回答與人工造出的結果種類；5,711 個欄位 0 差異。故意改壞一處時抓到 63 個差異。頁面標框以替身代替，因為那段程式沒有改。比對工具是暫存檔，沒有提交
- 測試：`modules/spec_compliance` 1,305 通過、2 略過；`apps/backend` 268 通過、15 略過；`packages/synthetic-data` 322 通過、1 略過；`packages/domain-contracts` 111 通過；`services/logistics-collector` 103 通過、2 略過；ruff、mypy 通過。其他元件沒有修改，未執行
- 未完成：第 4 項（`checks.py` 與 `fields_checks.py` 互相借用私有名稱）等下次要改 AI 檢查時再做；公開網站仍是舊程式，不需因此部署

### CA-158 — 「新增材料」說明還缺什麼，並修正改單位後卡住的問題

- 日期：2026-12-30；授權：Owner 在公開網站測試時卡在第 2 步，要求「在本機修改這兩項」；未委派；費用 US$0
- 公開：Owner「同意把這次「新增材料」的網頁修改推送到網站的 main，讓它正式公開」；推送 `1db2268` → `29cd2cd`，服務端沒有修改
- Owner 遇到的原因：從文件帶入的要求數值還沒勾選「我已核對，要求正確」（刻意的設計），但畫面沒有說是哪幾項、缺什麼
- 另外找到的 bug（已重現）：自己填的數值，之後再選或改單位，確認會被取消，畫面上卻沒有勾選框可以重新確認
- 修改：每個項目旁與「下一步」上方列出缺少的步驟（含材料英文名稱）；所有已填的要求都有勾選框；範圍或誤差只填一格不再算填完
- Owner 決定：「鐵與氧化鐵不同」不加專屬提示，沿用一般說明
- 測試：網站 vitest 127 通過（新增 1）、lint、型別檢查與建置通過；以瀏覽器和假資料看過寬、窄兩種畫面（無橫向捲動）；後端沒有修改，未執行
- 公開後檢查（公開網址）：先填數值再選單位後可勾選確認並進入下一步，提示清單隨之消失，寬、窄畫面皆正常（API 以假資料攔截，未建立草稿）；首頁、總覽、SPECGUARD、設定頁與 session、config、cases API 皆正常回應
- 未完成：`UNIT_BY_MODEL` 的說明文字

### CA-157 — 修正盲測發現的三個問題，免費重測 98 份已知文件

- 日期：2026-12-30；授權：Owner「在本機修正這三個問題，並用已存的回答對 98 份已知文件（原本 66 份加這次 32 份）免費重測」；ADR-069；費用 US$0（kill switch 開啟，沒有呼叫）；未委派
- 內容（extractor 0.13.0，prompt 不變）：「不具承諾、不是合約」的聲明讓數值性質改由人決定；整頁背景圖的頁面只要有一種內嵌字型就視為一般文字；鐵與氧化鐵（Fe2O3）視為不同數值，只顯示原文、不換算
- 結果（已知文件，開發數字）：處理正確 693／872 不變；顯示錯的值 15 → 12；漏掉 146 → 149（多的 3 項有顯示原文）；TI-2 被說成保證值 6 → 0；正確值沒有減少
- 未量測：AK-1、GY-3 從未送給 AI，沒有已存回答；只確認現在讀得到文字與表格，其 10 項仍算漏掉
- 錯誤注入（免費）：3,352 個錯誤答案，0 個被直接採用、0 個無提示顯示、22 個只有輕提醒
- 測試：`modules/spec_compliance` 1,305 通過、2 略過（新增 23）；`apps/backend` 268 通過、15 略過（本機資料庫為選用）；ruff、mypy 通過；其他元件沒有修改，未執行
- 合成文件前後比對：480 份、5,457 項檢查，新舊程式結果完全相同
- 未完成：網站沒有 `UNIT_BY_MODEL`、`OTHER_CHEMICAL_FORM` 的說明文字；沒有未看過的文件可證明修正有效
- 報告：`docs/validation/SPEC_EXTRACTOR_0_13_0.md`

### CA-156 — 程式可讀性規則（AGENTS.md §5.1）與現況檢查

- 日期：2026-12-29；授權：Owner 要求把三項工作方式寫入 AGENTS.md（減少封裝、不過度防禦、考慮人類閱讀成本），並檢查現有程式、提出改善建議與成本；未委派；費用 US$0
- 內容：AGENTS.md 新增 §5.1。與 §9、§13.1 的關係由 agent 補寫：影響正確性的檢查與其測試保留；現有測試不因本節刪除；現有程式在任務本來就要改到時才調整，單獨重構需 Owner 同意
- 檢查方式：以語法樹掃描非測試程式（60,388 行、2,122 個函式），再閱讀核心檔案。只在同一檔案用一次的私有函式 388 個，其中 8 行以內 124 個；超過 80 行的函式 69 個；完全沒有被呼叫的函式 6 個
- 主要發現：`v3/extract.py` 的 `extract()` 設定 17 個隱藏狀態；`llm_fallback/fields_checks.py` 借用 `checks.py` 的 19 個私有名稱；`spec_ai.py` 的 `_result()` 反覆覆寫同一個結果
- 程式未改：ADR-068 規定盲測執行前程式停在 `6f7a1cd`；改善建議已在對話回報，待 Owner 決定
- 測試：檢查期間執行 `modules/spec_compliance`：1,282 通過、2 略過（本機資料庫為選用）；其他元件未執行，因為沒有改程式
- 未完成：沒有逐行審查所有檔案；沒有檢查網站的 JavaScript（在另一個 repository）

### CA-155 — 本機版對 32 份新文件盲測

- 日期：2026-12-29；授權：Owner「同意派子代理蒐集並標註約 30 份沒看過的新公開文件，鎖定後用 gpt-6-luna 對這個本機版盲測一次」（上一則提問寫明上限 US$0.10、不部署）；ADR-068；費用 30 次呼叫 US$0.027483，授權已用完
- 順序：規則、品項先提交（`fcfd1c6`）→ 蒐集 → 標註 → 鎖定並提交（`7984b16`）→ 測一次；受測程式固定在 `6f7a1cd`
- 委派（皆由子代理執行，主 agent 核對雜湊、鎖定、計分）：蒐集 3 位、資格審查 1 位、標註 4 份（每批 2 位）、裁決 1 位；兩位標註者 256 項中 244 項相同
- 結果（依事先規則**通過**）：1a 0／76、1b 0、正確值顯示 107／175（61%）、數值性質平均 96%；處理正確 186／256（73%；什麼都不讀 28%），漏掉 65，顯示錯 3、依據不明 2
- 保留：TI-2 聲明「不具承諾」，AI 仍把 6 個值說成保證值；依既有標註規則屬「文件沒說明」，不計入 1a。若視為參考值則為 6／86，不通過
- 蒐集疏失：對約五個拒絕存取或排除 ClaudeBot 的網站多送一次請求（皆失敗）；3 份檔案在讀條款前或從同一廠商另一網站下載，已刪除未使用；主 agent 請審查者確認 TI-4 時多寫「strip」，仍以原定義剔除
- 發現的程式問題（未修）：整頁背景圖被當成掃描檔（AK-1、GY-3）；Fe2O3 當成 Fe（SA-1、SA-3，與 CS-1 相同）；「不具承諾」的聲明沒有套用
- 測試：未執行元件測試，程式沒有修改；以已存回答重算，256 列完全相同
- 報告：`docs/validation/SPEC_BLIND_TEST_RESULT_CA155.md`、`SPEC_PUBLIC_TESTSET_V7_CA155.md`

### CA-154 — 單位清單、兩種單位並列、參考聲明時由人決定

- 日期：2026-12-29；授權：Owner「在本機實作解法 1、2、3，並用 gpt-6-luna 對同樣 66 份已知文件再測一次」（上一則提問寫明上限 US$0.15、不部署）；ADR-067；費用 65 次呼叫 US$0.070571；未委派
- 內容：`unit_choices.py`（單位清單與換算）、prompt 4.0.0 的 `unit_code`、`one_of_two_units`、`leave_worth_open`；2.0.0 與 3.0.0 的已存回答仍可使用
- 規則與程式先提交（`bc2753d`）；免費重播先確認解法 2、3 有效，並修掉自己多寫、會誤降 ZO-1 的條件
- 結果（依事先規則**通過**）：參考值被當成保證值 0；保證值被當成參考值 6；正確值顯示 274／376；處理正確 507／616（82%）；顯示但錯誤或依據不明 28（上限 28，剛好在邊界）；錯誤值未經人工即採用 0
- 測試後的修改：AI 回答 OTHER 時不再發警告（15 個多餘警告），重播後各項數字不變
- 錯誤注入（免費，新增「選錯單位」）：2,288 個錯誤答案，0 個被直接採用、0 個無提示顯示、15 個只有輕提醒
- 更正：前一次給 Owner 的回覆把「參考值判對」的首次結果寫成「138 以上」，沒有依據；正確為 151（報告檔無誤）
- 測試：`modules/spec_compliance` 1,282 通過、2 略過；`apps/backend` 268 通過、15 略過（本機資料庫為選用）；付費前與修改後各一次
- 未完成：網站沒有 `UNIT_BY_MODEL` 的說明文字；沒有未看過的文件可做盲測
- 報告：`docs/validation/SPEC_REGRESSION_RESULT_CA154.md`

### CA-153 — 本機建入「先問全文聲明」與 66 份回歸測試

- 日期：2026-12-29；授權：Owner「把「先問全文聲明」建入本機版，補上類別名稱那句，再用採用目前設計的全部 66 份已知文件做回歸測試」（上一則提問寫明 gpt-6-luna、上限 US$0.15、不部署）；ADR-066；費用 65 次呼叫 US$0.067279；未委派
- 內容：prompt 與回答格式 3.0.0；`apply_statements` 由程式把「僅供參考」套到涵蓋的數值；舊版 2.0.0 的已存回答仍可使用
- 判斷規則與程式先提交（`fcb2a6d`）；付費前舊回答重播 616 項與 A/B 報告皆零差異
- 結果（依事先規則**未通過**）：參考值被當成保證值 15 → 4（目標 0）；保證值被當成參考值 7 → 21（上限 9）；正確值顯示 248 → 242；處理正確 479 → 478／616；錯誤值未經人工即採用 0
- 自己的錯誤：21 個當中 13 個是我新寫的程式規則造成，把隔壁欄標題「典型值」套到保證值欄，AI 本身答對。已修正並加測試；免費重播後為 8（事後數字）
- 未解決：CE-2 的 4 項，AI 找到聲明但範圍判斷太小；都帶警告、需人工確認
- 分析：376 個有寫明的數值中 121 個沒有以正確值呈現，其中 79 個 AI 的數字正確但被程式檢查擋下，96 個在兩次測試都失敗於同一處；解法提案見報告第 4 節，未實作
- 測試：`apps/backend` 268 通過、15 略過（本機資料庫為選用；假模型的回覆改為新格式）；`modules/spec_compliance` 付費前 1,268 通過、2 略過；修正後 1,269 通過、2 略過，ruff 與 mypy 通過
- 未執行：錯誤注入測試（CA-138）沒有重跑；網站範例沒有新格式的回答，仍使用 2.0.0 的已存回答
- 報告：`docs/validation/SPEC_REGRESSION_RESULT_CA153.md`

### CA-152 — AI 判讀改善方法的小規模 A/B 測試

- 日期：2026-12-29；授權：Owner「根據這幾種方法做A/B TEST, 做小規模的測試」（gpt-6-luna、約 20 份已知文件、上限 US$0.25）；ADR-065；費用 119 次呼叫 US$0.136763；未委派實作（只用 subagent 讀公開網頁）
- 規則與腳本先提交（`541f015`）；付費前用舊回答驗證腳本，190 項與正式計分零差異
- 結果（60 個參考值中被當成保證值）：現況重跑兩次 12、16；先問全文聲明 0；`medium` 16；兩者合併 0；二次複查 5
- 依事先規則：只有二次複查通過；先問聲明因「保證值少 6 個」未通過，查明後沒有任何一個被改成參考值（3 個改交人工且現況本來就讀錯、4 個是類別名稱、2 個各組都一樣）。這是看過結果後的解讀，需重測
- 沒有方法能明確提高正確值顯示；問兩次抓不到這種錯（20 個錯誤兩次都相同）；Pint 只能讀 34 個單位中的 6 個
- 更正先前的建議：單靠字詞規則自動降級效果不足（38 個抓到 8 個）
- 測試：`ruff` 通過；元件測試未執行，因為 `modules/` 沒有變動
- 報告：`docs/validation/SPEC_AB_TEST_RESULT_CA152.md`

### CA-151（續）— 最終盲測結果：未通過

- 日期：2026-12-28；授權：同一次授權（上限 US$0.10）；Owner 調高 API 金鑰上限後執行唯一一次；費用 28 次呼叫 US$0.029937，總帳本累計 US$0.451720
- 執行前：雜湊與鎖定相符，`76a7601` 之後程式碼沒有變動；用 gateway 的 `set_kill_switch` 解除自動跳起的開關
- 結果：處理正確 199／281（71%；什麼都不讀 41%）；正確值顯示 87／160（54%，達標）；價值判斷 83%（達標）；錯誤值未經人工即採用 0；**參考值被當成保證值 11／90（目標 0，未達標）**
- 原因：11 項來自 4 份文件，數值旁有 ±、≥、min、max，「僅供參考」寫在文件別處，AI 沒有套用
- 依裁決者的 11 項銅片標法重算：同樣未通過
- 免費重播一次，逐列結果相同；元件測試未執行，因為程式碼沒有變動
- 限制：29 份、AI 標註、沒有真人查核；玻璃只有 1 份
- 報告：`docs/validation/SPEC_FINAL_TEST_RESULT_CA151.md`

### CA-151 — SPECGUARD 凍結與最終盲測（未測，等待 API 金鑰上限）

- 日期：2026-12-28；授權：Owner「同意凍結 SPECGUARD，並派子代理蒐集和標註約 40 份新文件，鎖定後用 gpt-6-luna 做一次最終盲測」（上限 US$0.10）；ADR-064；實際花費 US$0
- 凍結版本：`76a7601`（extractor 0.12.1，第二種設計）；測試規則在找文件之前提交（`ba5c8fc`）
- 子代理執行：蒐集 3 位、標註 4 位、裁決 1 位；主 agent 驗證雜湊、條款、重複與鎖定
- 結果：29 份（目標 40）：網站現有材料 11 份、五種新材料 18 份；281 項（有寫明 168、不清楚 47、沒寫 66）；兩人一致 272/281
- 主 agent 在測試前改回裁決者的一條決定（銅片 11 項維持「不清楚」），理由與影響見測試集報告
- **受阻**：OpenAI 回覆 `api_key_spend_limit_exceeded`，4 個請求全被拒絕，沒有收到任何回答，沒有計分；沒有繞過上限
- 自己的錯誤：合併的材料清單版本名稱含「+」，計分程式不接受；只改名稱後重新鎖定，並確認 29 份都能建立計分所需的要求
- 測試：未執行元件測試，程式碼沒有變動
- 報告：`docs/validation/SPEC_FINAL_TEST_PROTOCOL_CA151.md`、`docs/validation/SPEC_PUBLIC_TESTSET_V6_CA151.md`

### CA-150 — 到貨預測：公開資料來源調查

- 日期：2026-12-28；授權：Owner「授權你開始查網路上的公開資料…請做詳細一點的調查」；費用 US$0；未委派 subagent
- 完成：`docs/research/logistics/ETA_PUBLIC_DATA_SOURCES_CA150.md`。確認可用 4 個新來源（GHSC-PSM 43,396 筆、祕魯海關每週申報、世界銀行 LPI 2.0 含台灣、Cargo 2000），有條件 3 個，不採用 6 類
- 方法：每個可用來源都讀過授權或法律依據，並分析真實紀錄；樣本只在暫存區，沒有進 Git 或資料庫
- 主要發現：祕魯檔案缺少的抵達日是「拍檔時船未到」，用下一週檔案補回 72%（有艙單號者，4,174／5,810）；只用完整紀錄會低估天數
- 限制：沒有任何以台灣為目的地的逐筆貨件，也沒有檢驗放行資料；四個來源都只能標示 PUBLIC_PROXY
- 測試：`modules/eta_prediction` 28 passed（未改程式）；其餘元件未執行，因為只新增文件
- Owner 待決：是否正式下載、SPECGUARD 是否凍結並做最終盲測

### CA-149 — 上線步驟 0：範例的新回答與部署包

- 日期：2026-12-27；授權：Owner「開始第一步」（gpt-6-luna、5 份虛構範例、上限 US$0.03）；沒有部署
- 費用：5 次呼叫，US$0.007785；總帳本累計 US$0.421783（上限 US$5）
- 結果：53 項全部與標準答案一致（含 1 項「沒寫」；虛構範例，只供展示，不是效能數字）：25 項兩邊一致、24 項由人確認、1 項沒寫、3 項是檢查程式誤擋 AI 的正確回答，改由人確認
- 發現、未修：條件欄「120 °C, 3 min」的 min（分鐘）可能被當成下限；「-0.31」的負號被判為數值被切斷
- 部署包 `76a760110547`：乾淨環境兩種設計各 23／23；瀏覽器把 5 份範例都走到結案。公開版的舊部署包另存，供退回
- 上線步驟 1（同日，Owner 在 Cloud Shell 執行）：後端更新為 `76a7601`，沿用第一版設計；`check.sh` 20／20；從公開網址 18／18，現有網頁可正常使用
- 上線步驟 2（同日，Owner「同意把 feat/specguard 推送到網站的 main，讓新網頁正式公開」）：網站 `main` 由 `6ffd6ef` 更新為 `1db2268`；公開網址 18／18，電腦版與 390 px 寬度正常，「合格（與預設規格不同）」可用。未測：公開網站上的 AI 判讀（需密碼、會付費）
- 上線步驟 3（同日，Owner 在 Cloud Shell 執行）：切換為 A＋B 設計，版本 `spec-web-00008-zrv`；`check.sh` 20／20，公開網址再檢查一次通過。公開網站的 AI 判讀也測過（Owner 授權，1 份虛構範例，US$0.0016）：6 項一致、5 項等待確認，全部與標準答案相同，採用流程正常；密碼檔用後已刪除。本機 8772 與 5181 已關閉
- 測試：只改 `scripts/`，元件程式沒有改，元件測試未重跑（CI 執行）

### CA-148 — 上線評估

- 日期：2026-12-27；授權：Owner「評估是否可以上線了」（只評估，沒有部署）；費用 US$0
- 部署包 `b911d26b4b14` 在乾淨環境：第一版設計 23／23；A＋B 設計 22／23，缺的是 5 份範例的新回答（需付費）
- 瀏覽器：舊網頁＋新後端可採用 AI 數值；新網頁配兩種設計都走完到結案，含 2 項「合格（與預設規格不同）」；做判定的人結案會被拒絕，換名字後可以
- 網站正式建置成功；漏洞：網站 0，Python 仍只有 `pillow` 1 個（沒有修正版）；網站建置檔沒有比對到金鑰格式
- CI：`b911d26` 通過
- 結論：技術上可以依 stage 30 §5 的順序上線；每一步需 Owner 同意。沒有測：真實手機、雲端環境、雲端上的付費呼叫

### CA-147 — 合格（與預設規格不同）、標題誤認修正

- 日期：2026-12-27；授權：Owner「在這種狀況改成也可以選用合格…在合格後面可能註明與預設規格不同之類的」、「在本機修正『表格第一列被誤認為標題』這個缺陷」；沒有部署
- 費用：US$0（只用已存回答）
- 合格選項（ADR-063，assessment 0.8.0）：只限數值部分符合要求的項目；必填理由；項目、整份文件與結案紀錄都標明與預設規格不同；判定的人不能自己結案；系統已判定的結果與參考值仍不能這樣判
- 標題誤認（extractor 0.12.1）：以文字開頭的數值列（`min. 1500`）不再當成標題。試用文件的反向電壓改為參考值，接觸電阻改為可確認的數值並提醒另有 8 mΩ
- **更正 CA-146：**「37 份已知文件 335 項重播，結果完全不變」當時並沒有真的執行（路徑設錯，比對的是同一份舊結果）。本次重新執行並確認程序正常結束：A＋B 設計 37 份 335 項、第一版設計 842 項，新舊規則每一項都相同
- 測試：spec_compliance 1,257 passed、2 skipped（之後只改測試的型別註記，該檔重跑 35 passed）；backend 268 passed、15 skipped（local DB opt-in）；網站 126 passed；ruff、mypy、型別、lint 通過。網站測試前兩次有 3 個、4 個無關的測試逾時（另一個專案的測試佔滿電腦），減少同時數後全部通過。瀏覽器走過「合格（與預設規格不同）」與兩項修正的畫面。其他元件沒有改，由 CI 執行
- 改寫的測試：原本斷言「人永遠不能判合格」的三處，因 ADR-063 改變規則而更新
- 網站程式只在本機分支 `feat/specguard`

### CA-146 — 本機 AI 即時試用、兩步驟面板、人工判定不合格

- 日期：2026-12-27；授權：Owner「同意，在本機開啟 AI 即時判讀，上限 US$0.05」、「同意，在本機照這個方案修改右側面板並加入不合格選項 另外兩項也授權查明」；沒有部署
- 費用：Owner 用自製的虛構接線盒規格書判讀一次，US$0.000925（帳本累計 US$0.018785，上限 US$0.05）；其餘檢查都用已存回答，US$0
- 不合格選項（ADR-062，assessment 0.7.0）：文件值只有一部分符合要求時（例：保證 ≥ 35 A，要求 ≥ 40 A），人可以判定不合格；不能判合格，也不能推翻系統已判定的結果。數值、出處與系統原本的判定都保留；判定的人不能自己結案
- 面板：步驟 1 確認有沒有讀對（每個疑點一題），步驟 2 才顯示比對結果並做決定；「無可用數值」改為「AI 讀到：…（尚未採用）」
- 查明兩項被誤擋的原因（同一個缺陷，**尚未修正**）：表格第一列的值以文字開頭（`min. 1500`）時，被當成標題，`min.` 因此套用到整欄。AI 對 `typ. 45` 和 `max. 5` 都答對。試修後兩項都正常；37 份已知文件 335 項重播，結果完全不變
- 測試：spec_compliance 1,250 passed、2 skipped；backend 268 passed、15 skipped；網站 123 passed；型別、lint 通過。瀏覽器以已存回答走過判定不合格與合格流程，手機寬度沒有橫向捲動。勾選警告的網站測試改為回答問題（Owner 同意的設計變更）。其他元件沒有改，未執行，由 CI 執行
- 網站程式只在本機分支 `feat/specguard`

### CA-145 — 部署前的免費檢查

- 日期：2026-12-27；授權：Owner「同意，先在本機完成這些免費的部署前檢查」；API 費用 US$0；沒有部署，沒有推送網站 `main`
- 部署設定：`cloudbuild.yaml` 指定 AI 設計，預設 `fields`；`deploy.sh`／`check.sh` 可加 `text` 先維持舊設計；驗收腳本會確認目前的設計
- **更新順序（用瀏覽器實測新舊網頁 × 新舊後端）**：先後端（舊設計）→ 再網頁 → 最後切換新設計。先更新網頁會無法採用 AI 數值（422）；舊網頁配新設計時，被撤回的結果仍顯示「合格」
- 舊資料：用公開版 `274dd7c` 建立的材料設定，新版打開後內容與匯出完全相同（資料夾儲存；Firestore 程式沒有改，未在雲端實測）
- 額度：60 頁文件每次最多預留 US$0.022，低於每人每天 US$0.03
- 手機寬度：上傳 → AI → 覆核 → 結案走完；修正手機上看不到「測試中」標示。採用過數值的人不能自己結案，換一位覆核人即可（原有設計）
- 網站介紹文字改為和現在一致的說法；漏洞：網站 0，Python 仍只有 `pillow` 1 個（沒有修正版）
- 乾淨環境的部署包 `30b34fc`：舊設計 23／23；新設計 22／23，缺的是 5 份範例的新回答
- 測試：網站 116 項全部通過（同機器有別的專案在測試，3 項滿載逾時，單獨重跑通過）；後端受影響的 8 個測試檔 142 passed、1 skipped（其他後端測試由 CI 執行）；型別、lint 通過
- 網站程式只在本機分支 `feat/specguard`

### CA-144 — 標示改依下一步動作來分

- 日期：2026-12-27；授權：Owner「同意在本機照上表調整這兩種標示的分法」；API 費用 US$0；沒有部署
- 內容：AI 有讀到內容且還沒判定 →「AI 已讀到，等待確認」；兩邊不同、只有關鍵字搜尋讀到、部分符合、文字聲明、AI 沒有可用答案 →「需人工確認」。只改顯示，判定不變
- 統計（37 份真實文件 335 項，已存結果）：等待確認 202、需人工確認 41、都沒找到 86、合格 6。41 項的原因：AI 自己不確定 21、AI 答案被擋下 18、兩邊一致但仍無法判定 2
- 同日 Owner 決定：原因維持在右側面板顯示，列表不加；「需人工確認」改為「無法判定，需自行判斷」，因為兩種標示都要人確認，原文字看不出差別（規格比對頁也一起改）。改字後重跑 Spec 相關 44 項測試、型別、lint，全部通過
- 同日 Owner 再同意：文字定為「無法判定，需使用者自行判斷」；等待確認的項目拿掉重複的原文圖片，只留 AI 建議旁的一張。11 份展示文件有 24 項重複，兩張都指同一行；若關鍵字搜尋引用的是另一段，仍保留那段文字。網站 116 項測試全部通過（新增 1）
- 同日 Owner 要求：等待確認的項目不再說明關鍵字搜尋有沒有找到，只寫「請對照下方的原文，決定是否採用。」改後 116 項測試全部通過
- 測試：網站 115 項全部通過（新增 1）；型別、lint 通過；瀏覽器看過檸檬酸範例（8 項都是等待確認）。後端沒有改，未重跑
- 網站程式只在本機分支 `feat/specguard`

### CA-143 — 網站用詞與「沒找到」的兩種標示

- 日期：2026-12-27；授權：Owner「規則改為其他比較易懂的詞……然後改為兩種標示」；API 費用 US$0；沒有部署
- 內容：畫面上的「規則」改為「關鍵字搜尋」；AI 回答後，「系統沒找到」改為「AI 已讀到，等待確認」或「關鍵字和 AI 都沒找到」，也可用來篩選；AI 回答被擋下或不確定的標為「需人工確認」。只改顯示，判定不變
- 量測（37 份真實文件，已存結果）：規則讀到 8／335 項，8 項全對，AI 也全部讀到；其中 6 項可直接判定。是否保留規則待 Owner 決定
- 測試：網站測試、型別、lint 通過（只改網站，後端沒有改，未重跑）
- 網站程式只在本機分支 `feat/specguard`

### CA-142 — 第二種設計（A＋B）接上本機網站畫面

- 日期：2026-12-26；授權：Owner 同意第 1 步「在本機把 A＋B 設計接上網站畫面，不顯示分級，用已存的回答展示」；ADR-061；API 費用 US$0；沒有部署，沒有推送網站 `main`
- 後端：`MSA_SPEC_AI_DESIGN`（預設仍是第一種）；每項附文件上的項目名稱、上下限、性質、測試條件；兩邊不同時列出兩個數值，由人選
- **補上的漏洞**：規則讀到的值和 AI 不同時，網站原本仍會照規則判合格、可以直接結案。現在寫入 `SECOND_READING` 紀錄，該項退回待處理，人選定之前不判定。數字相同但一邊說是保證值、一邊說不是，也算不同
- 畫面：兩個讀數並排、文件原字、新警告與擋下原因的中英文字；不顯示分級
- 展示：`scripts/build_spec_local_demo.py`，10 份公開文件（只在本機，不進 Git）加 1 份自製 SYNTHETIC 文件；後者的 AI 回答是手寫的，因為已存的回答裡沒有兩邊不同的例子
- 測試：spec_compliance 1,247 passed／2 skipped（新增 4）；backend 265／15（新增 8）；synthetic-data 322／1；其他 8 個元件 410／2；失敗 0；26 個語料 0 退步；37 份真實文件重放逐項相同（280／335）。網站 113 項：滿載時 1 項逾時（W3Pages，與本次無關），單獨重跑 7／7 通過。瀏覽器實測採用流程與英文版通過
- 限制：重播模式下新上傳的文件沒有 AI 結果；網站內建 5 份範例沒有第二種設計的已存回答；Owner 尚未看過畫面
- 網站程式只在本機分支 `feat/specguard`
- 文件：`docs/development/28_SPEC_WEB_P9.md` §9

### CA-141 — 第八次盲測後的三項修正（extractor 0.12.0）

- 日期：2026-12-26；授權：Owner「在本機修正這三項，並用已存的回答免費重測」；ADR-060；API 費用 US$0
- 內容：(1) 上下限符號只寫在項目名稱、同列又有別的數字時，不和數值湊成保證值，只顯示原文；(2) 「____」分隔線與版本號「V5 (11/24)」不再當成別的產品；(3) 更多單位寫法，以及被 PDF 拆開的「% w/w」；另修正「1.10 mm (±5 %)」被當成單位矛盾
- 更正：CA-140 報告說 CA-3 的單位和上下限在同一格，實際上是單位被拆開
- 結果（37 份已知文件，**開發成績**）：正確 150→169、正確交給人 108→111、漏讀 63→43、錯值 3→4、無明確依據 11→8；處理正確 258→280／335（84 %），什麼都不讀 119；沒有正確值變成錯誤
- 新增一個錯值：IP-2 沸點範圍，AI 只取到兩個界限中的一個，只有輕提醒
- 第一種設計（網站使用）：七批 1,415 項，六批不變，一批多 2 個正確值
- 測試：spec_compliance 1,243 passed／2 skipped（新增 10）；synthetic-data 322／1；backend 257／15；其他 8 個元件 410／2；失敗 0；26 個語料 0 退步；錯誤注入 3,794 個，無警告 0
- 限制：沒有未看過的鎖定文件，新文件上的效果未知；沒有部署
- 報告：`docs/validation/SPEC_EXTRACTOR_0_12_0.md`

### CA-140 — 第八次 AI 盲測（第二種設計，第五批第 2 半）

- 日期：2026-12-26；授權：Owner「意用 gpt-6-luna 以 A＋B 設計，對第五批第 2 半的 18 份文件盲測一次」，回覆前一則提問，上限 US$0.15；實際 US$0.019047、18 次呼叫；授權已用完
- 執行前：程式凍結於 `2c53586`，檔案鎖與評分鎖相符；執行後沒有改程式
- **達標（ADR-050，首次）**：正確顯示 60／89（67 %，目標 50 %）；參考值被說成保證值 0／37；性質判斷 82 %（目標 70 %）；未經人確認就採用的錯值 0
- 全部 163 項：正確 63、該交給人且有交 65、漏讀 24、錯值 2、無明確依據 9；處理正確 128（79 %），什麼都不讀 74（45 %）
- 以文件重抽 10,000 次的 95 % 區間：正確顯示 51～80 %
- **沒做好的**：警告分級在新文件上失效，11 個不正確的值有 7 個只有輕提醒；PV-3 有 3 項把實測值當成保證的上下限，也只有輕提醒
- 測試：未執行（程式沒有改）
- 限制：十種材料在第 1 半都見過；標籤由 AI 製作；第一種設計沒有跑過這 18 份，進步幅度只能參考
- 報告：`docs/validation/SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA140.md`；第 2 半改為開發資料，沒有剩下未看過的鎖定文件

### CA-139 — 警告分兩級（輕提醒／真的可疑）

- 日期：2026-12-26；授權：Owner「在本機把警告分成「輕提醒」和「真的可疑」兩級，並用已存的回答免費重測」；ADR-059；API 費用 US$0
- 內容：四種代碼列為輕提醒（名稱由 AI 判定、不認得的字、只換寫法、規則讀不懂），其餘一律算真的可疑，包括以後新增的代碼；`1,200` 這類有兩種讀法的數字、規則看到的嚴重疑慮另外分出來；規則原本只回報第一個疑慮，現在內部保留全部
- 結果（同 19 份已知文件，開發數字）：處理成績不變（130／172）；82 個正確值：輕提醒 48、真的可疑 34；唯一的錯值（CA-4 草酸）**只有輕提醒**；依據不明的 2 項都是真的可疑
- 錯誤注入五組亂數：顯示出來的 487 個錯誤答案中，459 個真的可疑、28 個只有輕提醒、無警告 0；28 個中 23 個是拿了別的項目的值而程式認不出名稱，5 個是把 Na₂O 的下標 2 當成數值
- 修改一個自己在 CA-138 寫的斷言：只有輕提醒時結果為 `CHECKED`，不再是 `WARNED`（本次刻意改變的行為）
- 測試：spec_compliance 1,233 passed／2 skipped（新增 4）；synthetic-data 322／1；backend 257／15；其他 8 個元件 410／2；失敗 0；ruff、mypy 通過；26 個語料 0 退步
- 限制：分級是在看過這 19 份之後定的；輕提醒仍須由人核對名稱；網站還沒有對應畫面，沒有部署
- 報告：`docs/validation/SPEC_WARNING_LEVELS_CA139.md`

### CA-138 — AI 版第二種設計（A＋B）與重測

- 日期：2026-12-26；授權：Owner「同意，改成 A＋B 的設計並重新測試這 19 份文件」，上限 US$0.15；實際 US$0.018454、19 次呼叫；授權已用完；ADR-058
- 內容：A：AI 分欄回答，每欄附依據文字，程式只擋矛盾，不認得的字改成警告；B：所有項目都送 AI，規則當第二意見，兩者不同時並列給人選
- **開發成績，不是盲測**（設計前已知道這 19 份的錯誤原因）：全部 172 項：正確 46→87、正確交給人 41→43、漏讀 74→39、錯值 7→1、無明確依據 4→2；處理正確 87→130（76 %），什麼都不讀 45；未經人確認就採用的錯值 0
- 仍未達標的一條：參考值被 AI 說成保證值 4 項（上限 0），全部在 CC-3
- 成本：每 1,000 份 US$0.64→0.97；輸入 73,745、輸出 18,458 tokens；每多一個正確值 US$0.00015（舊設計的 token 沒有記錄，只有推算值）
- 錯誤注入：643 個錯誤答案，擋下 382、只顯示原文 152、並列 6、附警告顯示 103、無警告 0
- 測試：spec_compliance 1,229 passed／2 skipped（新增 19）；synthetic-data 322／1；backend 257／15；其他 8 個元件 410／2；失敗 0；ruff、mypy 通過；26 個語料 0 退步；舊設計成績重算後不變（46 正確、7 錯）
- 限制：82 個正確值全部帶有警告，警告需要分級才有用；看到結果後沒有再改程式；舊的測試集沒有用新設計試過（需付費）；第 2 半仍未看過；網站仍用第一種設計，沒有部署
- 報告：`docs/validation/SPEC_AI_FIELDS_DESIGN_CA138.md`

### CA-137 — 第七次 AI 盲測（第五批第 1 半）

- 日期：2026-12-26；授權：Owner「同意用 gpt-6-luna 對第 1 半的 19 份文件盲測一次」，上限 US$0.15；實際 US$0.0122、19 次呼叫；授權已用完
- 執行前：程式自 `8129345` 起沒有改過，94 個檔案雜湊相符
- **未達標**：正確顯示 41／102（40 %，目標 50 %）；參考值被 AI 說成保證值 4／37（上限 0）；性質判斷 79 %（達標）；未經人確認就採用的錯值 0
- 全部 172 項：正確 46、該交給人且有交 41、漏讀 74、錯值 7、無明確依據 4；處理正確 87（51 %），什麼都不讀 45（26 %）
- 同一批回答（重新對照引文）：0.8.0 48、0.9.0 41、0.10.0 42、0.11.0 43；CA-134 的修正只多 1 項
- AI 的回答裡有正確數字的共 79／102；損失主要在檢查與規則沒送出的項目
- 測試：未執行（程式沒有改）
- 報告：`docs/validation/SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA137.md`；第 1 半改為開發資料，第 2 半仍未看過

### CA-136 — 第五批測試集：標註並鎖定

- 日期：2026-12-26；授權：Owner「同意派子代理標註這 37 份文件」；付費 API 0
- 子代理執行：標註 4 位、裁決 1 位；主 agent 只做工具、雜湊與數量檢查，沒有讀文件或標註內容
- 結果：37 份、10 種材料、335 項（有寫明 216、不清楚 47、沒寫 72）；第 1 半 19 份 172 項，第 2 半 18 份 163 項
- 兩人一致 320/335（95.5 %），數值性質 216/216；裁決者盲查 165 項，163 項一開始相同，標註者確定錯 1 項（一致率不是正確率；沒有真人查核）
- 已知缺點：裁決者比對後修正了自己的三條一般決定，四項不算獨立確認；PV-3 一個判斷決定 7 項；兩半難度不同（什麼都不讀分別得 26 %、45 %）
- 測試：未執行元件測試，因為程式碼沒有變動；`build_truth.py`、`validate.py`、檔案鎖、評分鎖與免費估算都通過
- 免費估算：第 1 半約 US$0.021（最壞保留 0.1057），第 2 半約 US$0.022（0.1026）
- 報告：`docs/validation/SPEC_PUBLIC_TESTSET_V5_CA135.md`；下一步：Owner 核准一次付費盲測

### CA-135 — 第五批測試集：蒐集 37 份新文件

- 日期：2026-12-26；授權：Owner「…另外開始蒐集新文件」；ADR-057；兩個子代理蒐集，主 agent 驗證；API 費用 US$0
- 先鎖定 90 個品項與規則，才開始搜尋；交回 39 份，主 agent 移出 2 份（PV-2 看不出原廠授權、PO-2 條款限制交給第三方），留下 37 份、35 家發行者
- 驗證：帳冊與檔案雜湊一致、沒有重複、和前幾批沒有重複；主 agent 沒有打開任何文件
- 測試：未執行（沒有改程式）
- 限制：條款 36 份不明確、1 份限制出版；PVC 只有 2 份、POM 3 份；中文不足；子代理的小疏失見報告
- 報告：`docs/validation/SPEC_PUBLIC_TESTSET_V5_CA135.md`
- 下一步：Owner 同意後，兩位標註者、裁判、分兩半鎖定

### CA-134 — 三項修正（extractor 0.11.0）

- 日期：2026-12-26；授權：Owner「在本機進行這三項修正，另外開始蒐集新文件」；ADR-057；API 費用 US$0
- 內容：材料名或系列名不再當成別的產品標題（條件嚴格）；更多單位寫法；電阻率疑似遺失指數時不給值；同一項目有第二個數值時警告
- 六套已知文件（1,243 項，同一批回答）：正確 322 → 341、該交給人且有交 566 → 566、漏讀 311 → 291、錯值 13 → 14、無明確依據 31 → 31；原本正確的值沒有變壞
- **這是開發數字**：新增 19 項全部在 CA-133 那套，其他五套沒有變化
- 既有測試 `test_a_series_title_may_begin_another_card` 抓到第一版規則的漏洞；收緊規則，測試未改
- 測試：`modules/spec_compliance` 1,210 passed、2 skipped（新增 33 個）；`apps/backend` 257 passed、15 skipped；其他 9 個元件通過；合成回歸 26/26 組 0 退步；錯誤注入 3,661 個錯答案、0 個沒有警告、不看就採用的錯誤 PASS 10；網站未改，未執行
- 報告：`docs/validation/SPEC_EXTRACTOR_0_11_0.md`
- 下一步：完成第五批文件的蒐集（CA-135），再標註、鎖定

### CA-133 — 第六次 AI 版盲測：第四批第 2 半

- 日期：2026-12-26；授權：Owner「同意用 gpt-6-luna 對第 2 半的 19 份文件盲測一次」（一次，上限 US$0.15，已用完）；實際 US$0.0145，19 次呼叫
- 程式：extractor 0.10.0、prompt 1.1.0，commit `daf0a13`；執行前 106 個檔案雜湊相符、CI 通過
- 結果：**未達標**。正確值 49/102（48 %，目標 50 %，差 2 項）；參考值被當成保證值 2/63（上限 0）；性質 87 %（達標）；未經人確認就採用的錯值 0
- 全部 176 項：正確 49、該交給人且有交 61、漏讀 58、錯值 3、無明確依據 5；處理正確 62.5 %（什麼都不讀 37.5 %）
- 同一批 AI 回答比較：0.8.0 = 50、0.9.0 = 39、0.10.0 = 49 項正確；錯值加無依據 14、8、8。CA-132 的修正在新文件上有效（+10，沒有變壞）
- 主因：三份文件把材料名或系列名當成別的產品標題，21 項被拒；單位 10
- 測試：未執行元件測試（沒有改程式）
- 報告：`docs/validation/SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA133.md`；第 2 半現為開發材料，已沒有未看過的真實文件
- 下一步：Owner 決定是否在本機修正產品標題判斷

### CA-132 — 五項修正（extractor 0.10.0）

- 日期：2026-12-26；授權：Owner「在本機進行這五項修正」；ADR-056；API 費用 US$0（只重播已存的回答）
- 內容：認得文件旁邊的特殊單位寫法（沒寫仍不補）、測試方法編號不再當成產品、新警告 `OTHER_TEST_CONDITION`、上下限與公差欄和數字一起讀、小數逗號與 `61 HB`
- 五套已知文件（1,067 項，新舊程式、同一批回答）：正確 233 → 273、該交給人且有交 505 → 505、漏讀 289 → 253、錯值 14 → 10、無明確依據 26 → 26；原本正確的值沒有任何一項變壞
- **這是開發數字**：新增的 40 項有 37 項在修正所依據的 CA-131 那套，其他四套合計只多 3 項
- 若人不看就採用，CA-131 那套的錯誤 PASS 為 5 → 16；新增的 11 項數字都正確，但供應商沒有保證
- 試過後放棄：自動補回 AI 漏抄的上下限（只多 1 項，卻放鬆 3 個既有測試守住的檢查）
- 測試：`modules/spec_compliance` 1,177 passed、2 skipped（新增 30 個，既有測試未改）；`apps/backend` 257 passed、15 skipped；其他 9 個元件通過；合成回歸 25/25 組 0 退步；錯誤注入 3,661 個錯答案、0 個沒有警告、不看就採用的錯誤 PASS 10；網站 108 passed
- 限制：未知文件上的效果不明；網站新文字只在本機分支，未在瀏覽器操作
- 報告：`docs/validation/SPEC_EXTRACTOR_0_10_0.md`
- 下一步：Owner 決定是否核准用第 2 半（19 份未看過的文件）盲測

### CA-131 — 第五次 AI 版盲測：第四批第 1 半

- 日期：2026-12-26；授權：Owner「開始測試第1半」（一次，上限 US$0.15，已用完）；實際 US$0.0127，18 次呼叫
- 程式：extractor 0.9.0、prompt 1.1.0，自 `f8fcd3e` 起沒有變動；鎖定檔 80/80 雜湊相符
- 結果：**未達標**。正確值 37/109（34 %，目標 50 %）；參考值被當成保證值 8/63（上限 0）；性質 90 %（達標）；未經人確認就採用的錯值 0
- 全部 176 項：正確 37、該交給人且有交 53、漏讀 76、錯值 7、無明確依據 3；處理正確 51 %（什麼都不讀 32 %）
- 同一批 AI 回答比較：0.7.0 = 34、0.8.0 = 49、0.9.0 = 37 項正確；錯值 10、13、7。CA-129「不補單位」擋太多，開發數字沒有延續到新文件
- 主因：單位印在旁邊但寫法不認得 23、誤認成別的產品 14（其中 2 項擋得對）、多欄 8
- 測試：未執行元件測試（沒有改程式）
- 報告：`docs/validation/SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA131.md`；第 1 半現為開發材料，第 2 半仍未使用
- 下一步：Owner 決定是否在本機修正

### CA-130 — 第四批測試集：38 份新文件，兩半鎖定

- 日期：2026-12-25；依據：ADR-052，Owner「開始找約 30～40 份新的公開文件，並標註、鎖定」；付費 API 0
- 子代理執行：蒐集 2 位（各兩輪）、標註 4 位、裁決 1 位；主 agent 只做規則、工具、雜湊與數量檢查，沒有讀文件、標註或裁決內容
- 找文件之前已固定：10 種新材料 92 個品項、標註與裁決規則、比對與分半程式
- 結果：38 份、9 種材料、35 家發行者、352 項（有寫明 230、不清楚 33、沒寫 89）；兩半各 19 份、176 項；玻璃纖維紗找不到合格文件
- 標註：兩人一致 345/352（98.0 %），數值性質 229/229；裁決者盲查 160 項，159 項相同（這是一致率，不是正確率；沒有真人查核）
- 主 agent 移除 5 份來源不合規則的文件（4 份經銷商授權無法確認、1 份繞過 robots.txt）；並撤回裁決者 1 項和固定規則衝突的決定
- 已知缺點：中文或中英對照只有 7 份；碳黑吸油值的單位訂錯，相關項目為「不清楚」；使用條款全部看不出來，文件不進 Git
- 測試：未執行元件測試，因為程式碼沒有變動；品項表轉登錄檔、`build_truth.py`、`validate.py`、評分鎖與免費估算都通過
- 免費估算：第 1 半約 US$0.021（最壞保留 0.1013），第 2 半約 US$0.023（0.1075）
- 報告：`docs/validation/SPEC_PUBLIC_TESTSET_V4_CA130.md`；下一步：Owner 核准一次付費盲測

### CA-129 — 三項修正（extractor 0.9.0）

- 日期：2026-12-25；依據：ADR-055，Owner「在本機修改這三項」；本機，未部署，付費 API 0
- 沒寫單位一律不補、只顯示原文；同一列有多種尺寸的不同數值時不自選（新代碼 `SEVERAL_COLUMNS`）；「僅供參考」的表格仍讀出，標為參考值（非保證值）
- 附帶修正規則版兩個缺陷：「表干时间/h ≤3」被無警告讀成 3 分鐘；同一段聲明中 typical 之後的「已作廢」被略過
- 已知文件（開發數字，非盲測）：第 2 半 83 → 102／155，無明確依據 13 → 1、錯值 2 → 1；其餘三套 200 → 201／273、230 → 234／300、112 → 113／163
- 測試：`modules/spec_compliance` 1,147 passed、2 skipped；`apps/backend` 257 passed、15 skipped；其餘 9 個元件通過；回歸 25 組與小型組 0 變差（第一次跑有 15 組變差：「典型值僅供參考」誤擋旁邊的保證值，已修正並加測試）；錯誤注入 3,658 個 0 個無提醒；網站 108 passed
- 限制：沒有未看過的真實文件，對新文件的效果未知。報告：`docs/validation/SPEC_EXTRACTOR_0_9_0.md`

### CA-128 — 四項修正（extractor 0.8.0）與第四次 AI 盲測（第 2 半）：未達標

- 日期：2026-12-25；依據：ADR-054；Owner「進行這四項修正 並重新測試一次」「修好直接測試，我已授權」；上限沿用 CA-127 的 US$0.10；凍結於 `c60401e`；16 次呼叫，US$0.0126
- 修正：沒寫單位且數字異常不再給值；規格欄優先於典型值欄；從數字旁、標題、單位欄、前一行找單位並增加寫法；新增材料的類型用管理員填的允收類型辨識。只影響 AI 回答，規則版不變，一律附警告由人確認
- 155 項：讀對 34、正確交給人 49（合計 83，54%；「什麼都不讀」40%）；漏讀 57（17 項有顯示原文）、錯值 2、無明確依據 13
- 及格線：參考值說成保證 3／41（上限 0）未過、正確顯示 32／65（49.2%，目標 50%）未過、性質 76% 通過；未經人採用的錯值 0
- 對照：同一批回答用修正前程式（免費）為 24／65、75／155；多出的 8 項全對，都來自「找單位」；另外三項修正在這批文件沒有影響
- 最嚴重錯誤：0.1 wt%（1,000 ppm）顯示成 0.1 ppm，單位和欄名黏在一起沒認出來（CA-129 更正：原寫「標題欄在讀表時遺失」）；若不看警告直接接受，不合格會變合格
- 測試：`modules/spec_compliance` 1,135 passed、2 skipped；`apps/backend` 257 passed、15 skipped；其餘 9 個元件通過；回歸 25 組與小型組 0 變差；錯誤注入 3,658 個 0 個無提醒
- 已沒有未看過的真實文件；未部署。報告：`docs/validation/SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA128.md`

### CA-127 — 第三次 AI 盲測（十種新材料，第 1 半）：未達標

- 日期：2026-12-25；依據：Owner 同意盲測一次、上限 US$0.10；凍結於 `af4621f`；17 次呼叫，US$0.0122
- 163 項：讀對 30、正確交給人 61（合計 91，56%）；漏讀 58（32 項有顯示原文）、錯值 10、無明確依據 4；「什麼都不讀」為 40%
- 及格線：參考值說成保證 9／39（上限 0）、正確顯示 29／80（36%，目標 50%）、性質 55%；未經人採用的錯值 0
- 錯值原因：讀到旁邊的典型值欄 5、單位錯 4（CA-125「補上項目單位」造成，都有兩個強警告）、下限顯示成單一數字 1
- 第 1 半已成開發資料，第 2 半未使用；沒有改程式，未另跑測試
- 報告：`docs/validation/SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA127.md`

### CA-126 — 評分工具支援十種新材料、凍結版本

- 日期：2026-12-25；依據：ADR-052，Owner 同意步驟 1～3；付費 API 0
- 用網站設定頁的同一段程式，從鎖定的項目清單產生設定檔（10 種、91 項），沒有讀文件
- 看到成績前先定：換算後的標註值容許 0.5% 進位差；評分改用新項目自己的合理範圍；兩批已知文件的成績不變
- 自製文件 10 份：91 項中 76 項讀對、0 錯，15 項交給人（類型項目、連字號範圍）
- 第 1 半免費估價：送出 17／18 份、128 項；約 US$0.020，偏高 0.037，最壞預留 0.0963
- 測試：`modules/spec_compliance` 1101 passed, 2 skipped；評分程式自我檢查 684 項 0 差異；`apps/backend` 未重跑（沒有改它的程式）

### CA-124（完成） — 第三批測試集標註、裁決、分半鎖定

- 日期：2026-12-25；依據：ADR-052；由 7 次子代理工作執行（蒐集 2、標註 4、裁決 1），主 agent 只做機械檢查，沒有讀文件內容
- 35 份、10 種材料、318 項（原目標 40 份）；6 份條款受限的文件依 Owner 指示換掉；全部 35 份都沒找到限制說明，但也不是明文許可
- 兩位標註者 304／318 項相同（95.6%）；14 項裁決各採 7 項；抽查 70 項全部正確；一般規則另改 5 項
- 分半：第 1 半 18 份 163 項、第 2 半 17 份 155 項，鎖定雜湊見報告
- 限制：標註與裁決是同一系列模型，不是專家；標註者 A（第一批）寫答案前看過買方限值，已複查類型項目
- 測試：未執行（沒有改程式）；付費 API 0；報告 `docs/validation/SPEC_PUBLIC_TESTSET_V3_CA124.md`

### CA-125 — 補單位、三種顯示層級、完整拆解（extractor 0.7.0、contracts 0.9.0）

- 日期：2026-12-25；依據：ADR-053（Owner 指示）；本機，未部署，付費 API 0
- 單位：17 種可用於項目（契約新增 13 種）；第三批 91 個項目的單位全部可讀（原 69）。只看項目清單，沒有讀第三批文件
- 三層：有疑慮但讀得懂 → 顯示值、附警告、人逐項確認；讀不懂 → 只顯示原文與位置，人自行填寫；原文找不到、其他產品、標準編號等 → 仍擋下
- 完整拆解（300 項）：盲測當時處理正確 209（70%），漏讀 80、錯值 2、無明確依據卻給值 9；「全部交給人」的基準是 66%。同一批文件現在 230（77%），漏讀 55、錯值 0、無明確依據 15（開發數字，非盲測）
- 測試：`modules/spec_compliance` 1,101 passed、2 skipped；`apps/backend` 257 passed、15 skipped，之後改 gf 只重跑相關 62 項；其餘 9 個元件通過；回歸 0 變差；錯誤注入 3,693 個，0 個無提醒、0 個未經人採用；網站 108 passed
- 限制：設定用提示詞 1.3.0 未用模型試過；沒有真人試用警告；對沒看過的文件效果未知
- 報告：`docs/validation/SPEC_UNITS_AND_ANSWER_LEVELS_CA125.md`

### CA-124 — 第五項指標；開始建立第三批測試集（進行中）

- 日期：2026-12-25；依據：ADR-052（Owner 同意）
- 評測規範新增第五項「AI 答案處理正確率」：只報告、不設及格線，不取代「正確顯示」
- 第三批：10 種五大材料以外的原物料，每種目標 4 份；91 個項目的清單在找文件之前鎖定（`items.json` SHA-256 `975bf610…`）；其中 22 項的單位目前程式讀不了
- 進行中：兩個子代理蒐集文件（各 5 種材料）。之後：雙人獨立標註、第三人裁決、分成兩半鎖定
- 測試：未執行（只改文件，沒有改程式）；付費 API 0

### CA-123 — 全文「僅供參考」改判參考值；重問「沒寫」的 2 份文件

- 日期：2026-12-25；依據：ADR-049 第 3 點與 ADR-051；Owner 指示「不能改成判定為參考值嗎」及「授權重試」
- 全文聲明為參考值時，數字一律標為參考值（含 ≥、min.），不能判合格；數值自己寫明保證、聲明指名別的對象（E-105 的 EVA）、或只說不負保證責任時交給人
- 付費重問：E-101、J-102 各 1 次，gpt-6-luna，US$0.0015（上限 0.012）；E-101 的 6 項 AI 全部讀對，確認原因是舊讀取缺陷
- 重問後發現並修正誤擋：「T1200 Series」是系列名稱，不是其他產品；另加防線，不採用同表其他型號欄位的值
- 同樣 68 項：36 → 39（開發數字，非盲測）；0 個錯值顯示，0 個未經人採用
- 測試：`modules/spec_compliance` 1,073 passed、2 skipped；`apps/backend` 255 passed、15 skipped（都需本機資料庫）；27 組回歸 0 變差；錯誤注入 0 個無提醒、0 個未經人採用；報告 `docs/validation/SPEC_EXTRACTOR_0_6_0.md` §5

### CA-122 — 修正讀取器、規則與檢查（extractor 0.6.0）

- 日期：2026-12-25；依據：ADR-051，Owner 指示「開始修正」；本機，未部署，付費 API 0
- 規則：次方遺失時不再讀成 1；不再採用型錄中其他產品的值；全文聲明「僅供參考」或不保證時交給人（修正時發現的既有漏洞，E-002 會誤判合格）
- 讀取：無外框表格、全粗體表格、上標次方、背景圖上的真文字；檢查：常見寫法與單位，附警告
- 已知文件重播（舊回答依引文對應到新列，非盲測）：CA-121 組 18 → 36／68；CA-116 組 5 → 50／89；規則自行判定共 6 項，都正確
- 回歸：27 組合成語料、56,146 項，0 變差；錯誤注入 3,693 個，0 個無提醒、0 個未經人採用
- 測試：`modules/spec_compliance` 1,070 passed、2 skipped；`apps/backend` 255 passed、15 skipped（都需本機資料庫）；網站程式未改，未重跑
- 報告：`docs/validation/SPEC_EXTRACTOR_0_6_0.md`；對沒看過的文件是否有效仍未知

### CA-121 — 第二次 AI 盲測（真實公開文件）：未達標

- 日期：2026-12-25；依據：Owner 核准「同意用 AI 版對這批鎖定的文件盲測一次」，上限 US$0.15
- 費用 US$0.0172，21 次呼叫；程式與凍結版本 `802bd86` 相同；只跑一次
- 正確顯示 18／68（26 %，標準 50 %）；性質平均 65 %（標準 70 %）；參考值被叫成保證值 1（標準 0，未顯示給人）；錯誤值未經人採用 0
- 占全部 109 項：20（18 %）。約 38 個 AI 讀對的值被檢查擋下；E-101 表格讀取遺失內容；5 份被當成掃描檔
- 規則自己讀錯 2 項（次方遺失、讀到別的產品），另有 1 項不該直接判不合格；沒有誤判合格
- 測試：未執行（沒有改程式）
- 報告：`docs/validation/SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA121.md`；這批文件以後只能用於開發

### CA-120 — 第二批新的真實文件：標註、核對、鎖定

- 日期：2026-12-25；依據：ADR-050、Owner 指示「找新的真實文件，標註、核對並鎖定」
- 由 subagent 執行：1 個找文件、4 個標註（每份 2 人獨立）、1 個裁決；主 agent 只看統計、寫工具與規則、驗證檔案指紋
- 26 份、300 項：寫明 109、無法確定 72、沒寫 119；修正前兩人一致 276／302（91.4 %）；抽查 70 項沒有讀錯數值
- 已鎖定：`truth.jsonl` `ad8b8a75…`；程式凍結於 `802bd86`；尚未評分
- 會送給 AI：21 份、68 項；5 份被程式當成掃描檔，不送；不為此修改程式
- 偏差：1 位標註者看過買方限值；主 agent 統計時看到少數幾個列的文字，之後未改程式
- 測試：未執行（沒有改程式）；CA-119 的 CI 通過；付費 API 0
- 報告：`docs/validation/SPEC_PUBLIC_TESTSET_V2_CA120.md`；下一步：Owner 核准一次付費盲測

### CA-119 — 「文件沒有寫明」與第二次讀值

- 日期：2026-12-25；依據：ADR-050；Owner 同意在本機修改 AI 提示、標註規則、評分程式、檢查程式並更正講稿
- 提示 1.1.0 加入 `NOT_DECLARED`；舊提示 1.0.0 的已存回答仍可重播，但不再送出
- 新增 `llm_fallback/worth.py`（四項標準）與 `llm_fallback/spelling.py`（特殊寫法換成標準寫法再讀，一律附警告 `READ_AS`）；同一列重複的相同數值附 `VALUE_REPEATED`
- 已知公開文件重播：正確顯示 26 → 51／93（55 %）、錯誤顯示 3 → 5；**開發數字，不是盲測**。合成 438 → 440／472。錯誤注入 3,875 個，0 個無提醒、0 個未經人採用
- 第一版把較長的邊當成長度，在 2 份文件上讀錯，已改成只接受兩邊相同
- 新提示的效果未知，需付費測試。標註規則第二版在 Git 以外：`/workspace/spec-independent-testset/7-label-v2/`
- 測試：`modules/spec_compliance` 1,034 passed、2 skipped；`apps/backend` 255 passed、15 skipped；網站 107 passed、tsc 與 oxlint 通過。讀取規則未改，未重跑 4,954 份回歸
- 報告：`docs/validation/SPEC_SECOND_READING_CA119.md`；未部署；付費 API 0；委派：無（尋找新文件另記）

### CA-118 — 下一次 AI 版盲測的通過標準

- 日期：2026-12-25；依據：ADR-050（Owner 同意四項標準與「文件沒有寫明」）
- 將標準寫入 `docs/validation/EVALUATION_SYSTEM.md` §3a：安全、數值（至少 50 %）、性質（兩類平均至少 70 %）、兩者皆對（只記錄）；新增性質類別 `NOT_DECLARED`
- 以已存回答試算（免費，開發數字）：性質標對 55／89；供應商規格 39／72、參考值 16／17，平均 74 %；數值與性質皆對 17／89。CA-116 的「未達標」不變
- 未做：Prompt、回答格式、評分程式與標註規則檔尚未加入第三類；沒有新的真實文件；未執行盲測
- 測試：未執行（只修改文件，沒有修改程式）
- 費用：付費 API 0；委派：無
- 最終狀態：Completed（只有規範）

### CA-117 — 數值性質改由人判斷、PDF 讀取修正、錯誤注入測試、簡報材料

- 日期：2026-12-25；依據：ADR-049（Owner 同意在本機修改並修好 PDF 讀取缺陷、改稱「參考值」）；Owner 要求準備簡報材料並繼續評測
- AI 版：只因角色不明而被擋的數值與單一數字改為顯示，由人選「供應商規格／參考值／不適用」；後端強制，沒有選擇就不接受。文件自己稱為參考值的只能記為參考值。文件別處的整體說明（如「以上數值僅供參考」）也會檢查。Prompt 未修改
- 讀取：表格超出頁面的 2 份 PDF 可讀（擷取器 0.5.1）；724 份 PDF 前後比較，只有這 2 份不同
- 重播已存回答（免費）：真實文件正確顯示 5 → 26 項、錯誤顯示 1 → 3 項；**屬開發數字，不是盲測**。合成 90 份 400 → 438／472
- 新增 `scripts/spec_fault_injection.py`：3,876 個改錯的回答，擋下 3,621 個，255 個附警告或提問，0 個無提醒、0 個未經人採用。若人不看就全部接受，會有 15 個誤判合格
- 文件：`docs/validation/SPEC_ROLE_CHOICE_AND_FAULTS_CA117.md`、`docs/validation/EVALUATION_SYSTEM.md`；簡報材料在 `tmp/presentation/`（不進 Git）
- 測試：`check_all.sh modules/spec_compliance` 970 passed、2 skipped；`apps/backend` 255 passed、15 skipped（略過為本機資料庫選擇性測試）；網站 107 passed、tsc 與 oxlint 通過；規則版回歸 4,954 份、56,146 項，0 變差。第一次回歸因自設時限中斷，已重跑完成
- 修改既有測試 7 個案例：原本預期「拒絕」，依 ADR-049 改為「顯示並由人判斷」，另加測「即使直接送進規則引擎也不會判定」
- 限制：未部署；網站修改只在本機分支 `feat/specguard`；改進版沒有新的真實文件成績
- 費用：付費 API 0；委派：兩個子代理（一個提問、一個作答），只寫入 `tmp/presentation/`，主 agent 抽查內容與數字

### CA-116 — AI 版盲測：同一批真實公開文件

- 日期：2026-12-25；依據：Owner 核准以未修改的 AI 版盲測一次，上限 US$0.15
- 新增 `scripts/score_labelled_ai.py`；執行前寫定標準（程式不得自行接受錯誤值；至少一半可回答項目顯示正確值）
- 結果：**未達標**。送出 21 份、190 項，89 項有明確數值，正確顯示 5 項（6 %），錯誤顯示 1 項；程式自行接受 0 項。若人員不看就全部接受，會有 1 次誤判合格（帶 5 個警告）
- 原因：模型把 86／89 項判為有寫明，其中 78 項的文字與標註重疊；但 63 項因模型沒有稱為「保證值」而被擋（`ROLE_NOT_ACCEPTED`）。報告：`docs/validation/SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA116.md`
- 費用：US$0.013939（21 次呼叫）。帳本另有 21 筆 `UNKNOWN`、US$0.117125，來自付費前的離線試跑，沒有送出也沒有花費；帳本只增不改，所以保留。腳本已修正
- 測試：ruff 通過；新腳本本身 mypy 無錯誤（`spec_llm_pilot.py` 有 1 個既有的匯出錯誤，未處理）；產品程式未修改，未重跑回歸
- 委派：無

### CA-115 — 規則版盲測：24 份真實公開文件

- 日期：2026-12-25；依據：Owner 要求核對其餘 16 份，承接「先抽查，再評分」
- 標註核對：273 項中 22 項錯誤（8.1 %），另有 3 項小修正，全部套用；其中 2～4 項屬判斷問題。原始標註保存在 `3-label/review/codex-original/`
- 評分一次（擷取器 0.5.0，未修改）：可判定 102 項，判定 2 項且都正確，0 誤判合格、0 誤判不合格；有寫明的 131 個值讀對 6 個。材料建議 20／24 正確、1 份錯誤。報告：`docs/validation/SPEC_PUBLIC_DOCUMENTS_BLIND_CA115.md`
- 主因：找不到項目 77 個、找到但讀不出數值 25 個、旁邊有無法解釋的文字 14 個、檔案讀取失敗 5 個（2 份 PDF 的表格超出頁面範圍，屬程式缺陷，尚未修正）
- 結論：合成資料的成績不能代表真實廠商文件；只判定 2 項，所以「0 誤判」不能證明錯誤率低
- Codex 合成測試集收尾已確認：120 份文件與答案未變，未鎖定；每組 3 種非 PDF 版面及 `A-L10`、`B-L02`、`B-L08`、`B-L12` 仍須由未參與評分的人或代理看過
- 測試：評分程式在已知文件自我測試（CA-114）；本次沒有修改產品程式，未重跑回歸
- 費用：付費 API 0；委派：兩個子代理核對標註（只寫入 `review/b2`、`review/b3`）

### CA-114 — 抽查公開文件標註（未達標，尚未評分）

- 日期：2026-12-25；依據：Owner 選擇「先抽查，再評分」，並決定不保留舊網址 `supplychain-control-tower-dataco.pages.dev`
- Codex 已標註 24 份公開文件（273 項），`build_truth.py`、`validate.py` 無錯誤
- 抽查：由子代理先獨立標註 8 份再比對；3 份因有明確數值的項目少而指定，5 份以種子 20261225 隨機抽出。看到結果前定下的標準：影響評分的錯誤超過 5 % 就停止
- 結果：95 項中 11 項錯誤（11.6 %），隨機 5 份為 59 項中 5 項（8.5 %）。套用修正後（暫存副本）標準答案改變 5 項（5.3 %）、隨機部分 3 項（5.1 %）。沒有抄錯的數值；主要是漏標，以及「有寫明」與「無法確定」的判斷。沒有鎖定、沒有評分、沒有改動標註檔
- 限制：抽查者也是 AI；圖片無法放大，`A-002` 主要依文字檔核對。主 agent 沒有看文件與答案，細節在 `3-label/review/`（Git 以外）
- 新增 `scripts/score_labelled_documents.py`：先鎖定雜湊、只能評分一次；以已知合成文件自我測試 60 份 684 項、103 份 1,176 項，與原基準程式 0 項不同
- 合成測試集：`validate.py` 無錯誤，`audit.py` 82／84（未過項目數符合已接受的兩項）；寫了較短的收尾 Prompt `1-author/PROMPT-FINISH.md`
- 舊網址：從 SPEC 服務的允許來源移除（下次部署生效）；Cloudflare 專案須由 Owner 刪除。後端相關測試 10 passed，其餘未執行
- 費用：付費 API 0；委派：標註抽查（唯讀來源，只寫入 `review/`）

### CA-113 — 更新履歷能力盤點

- 日期：2026-12-25；依據：Owner 要求依最新內容整理履歷可寫的技術能力，並確認是否已有類似文件
- 產出：更新 `tmp/RESUME_CAPABILITY_INVENTORY.md`（不進 Git）：新增技能總覽（中英文）、CA-099 之後的功能、第三個專案的定位；階段文件 19 已註記
- 數字取自既有報告；測試：未執行（只改文件）；付費 API：0；委派：無

### CA-112 — 登入與新增材料上線

- 日期：2026-12-24；依據：Owner 在 Cloud Shell 執行步驟 1、2 並要求公開新網站（含 2B 移除示範提示）
- 步驟 1（Owner）：部署服務 `274dd7c`，檢查全部 PASS；步驟 2（Owner）：建立 Firestore `(default)`（`asia-east1`、免費額度、防刪）。第一次設定權限時遇到 Google 的暫時衝突而停止，重跑後成功，檢查全部 PASS
- 步驟 3（主 agent）：網站 `6e9bcb8` → `6ffd6ef` 推送到 `main`，約 70 秒後生效
- 修正：`setup_accounts.sh` 遇到權限衝突時最多重試 5 次，並新增測試；Cloud Shell 上的版本沒有這項修正
- 公開網址驗收：17／17 通過（含 3 位訪客同時使用）
- 測試：`scripts/check_all.sh apps/backend` 253 passed、15 skipped（本機資料庫選用測試）
- 未確認：以真實帳號在正式網站儲存材料、登出再登入
- 費用：驗收沒有付費 AI 呼叫；雲端費用以 Google 帳單為準；委派：無

### CA-111 — 登出後回到預設值

- 日期：2026-12-24；依據：Owner 回報在材料設定頁登出後仍停在原頁，並看得到尚未完成的材料，要求回到預設值
- 原因：畫面登出時只重抓資料，沒有關閉開啟中的草稿；登入前以訪客身分建立的草稿登出後又出現。另發現登入期間的審查文件，登出後同一瀏覽器仍看得到，一併修正
- 做法：登出後回到 `/specguard` 並重設畫面，清除此瀏覽器的訪客設定、訪客草稿和 AI 解鎖；帳號的草稿與審查文件分開存放，再登入可取回（工作區閒置 4 小時內）；登入時帶入訪客的草稿與文件
- 測試修改：`test_settings_of_the_account_survive_a_restart_and_stay_private` 原本在登出後讀取審查文件，現改為再登入後讀取，因為登出後刻意不再提供
- 測試：`scripts/check_all.sh apps/backend` 252 passed、15 skipped（本機資料庫選用測試）；網站分兩組 34＋71＝105 passed。其中一項非 SpecGuard 測試在多組檢查同時執行時失敗一次（未記下名稱），單獨重跑該組 71 項全過；lint、型別檢查、建置通過
- 網站 `feat/specguard` 本機提交 `6ffd6ef`，未推送；未執行：真實帳號實測、部署
- 費用：US$0；委派：無

### CA-110 — 新增材料的 AI 建議在本機開啟

- 日期：2026-12-24；依據：Owner 要求在「新增材料」開放 AI 建議、不另設密碼，完成後才部署；沿用先前提出的本機總額上限 US$0.05
- 現況：程式原本就以登入為唯一門檻，本機因沒有載入金鑰而關閉；程式碼沒有修改，新增一個自動測試（未登入拒絕、登入後不需 AI 密碼、送出文件前仍需同意）
- 真實呼叫：以測試金鑰登入的本機服務，三份虛構文件，`gpt-6-luna` 1 次，6 秒，8 個項目、5 個帶入公司要求數值；沒有逐項核對內容是否正確
- 預覽（8771）改為 AI 開啟；帳本沿用 `ai-ledger-live.sqlite3`，總額上限含先前花費
- 測試：`scripts/check_all.sh apps/backend` 251 passed、15 skipped（本機資料庫選用測試）
- 未執行：Owner 以真實帳號試用、部署
- 追加（Owner 試用後）：Owner 未上傳文件而得到 15 個項目，查證為設計行為（送出 0 份文件、要求數值全部留空，US$0.000823）。依 Owner 要求在按鈕下方加一行說明，沒有文件時才顯示；網站 `feat/specguard` 本機提交 `14de711`，未推送。網站測試 104 passed，lint、型別檢查、建置通過
- 費用：主 agent US$0.000745，Owner 試用 US$0.000823；委派：無

### CA-109 — 真實登入、開啟登入的 Cloud Shell 腳本

- 日期：2026-12-24；依據：Owner 回報登入成功；先前約定登入成功後寫腳本供審核（ADR-047）
- 登入：同意畫面原為 Internal，一般 Gmail 被擋（`org_internal`），Owner 改為 External 後登入成功（服務紀錄：第一次 403，第二次 200）。該次沒有儲存設定，「登出再登入後設定仍在」尚未以真實帳號測試
- 新增 `setup_accounts.sh`：先詢問再動作；已有其他資料庫時停止；可用 `off` 還原。`cloudbuild.yaml` 改用 `--update-env-vars`，之後部署不會清掉登入設定
- 發現：開啟登入後訪客從空白開始，舊版網站會看不到範例，所以先部署程式，開啟登入後立即公開網站
- `accept_spec_web.py`：登入模式會先載入範例（原本 22 項中途失敗）
- 測試：`scripts/check_all.sh apps/backend` 250 passed、15 skipped（本機資料庫選用測試）；驗收腳本在本機三種設定（無登入、登入、模擬 Cloud Run＋Firestore）。三種都是 22／22
- 未執行：腳本在真實 GCP 上執行、真實 Firestore 讀寫、部署、公開網站
- 費用：US$0；委派：查證 Google 官方文件（唯讀子代理）

### CA-108 — 擷取器 0.5.0、登入設定、標記材料

- 日期：2026-12-24；依據：Owner 選 1A（修改凍結的讀取規則並重新驗證）、2B（示範提示等登入測試後一起公開）；ADR-048。Owner 另要求給 Codex 省 token 的標記 Prompt
- 擷取器 0.5.0：「引用標準」欄被當成數值（真正原因：新材料的類型代碼 `STANDARD` 與欄名相同）、第二頁無表頭的表格、欄名中間有空格、中英文名稱相連、一格兩個方向、只讀到單位的一部分（`KV` 讀成 V）
- 結果：三份已知真實文件 30 個值，正確 0 → 21，錯誤接受 0；既有 4,954 份合成文件 56,146 項，變好 0、變差 0；新種子 8601／8602（520 份、5,888 項，版面已知）0 誤判。見 `docs/validation/SPEC_EXTRACTOR_0_5_0.md`
- 第一版曾使 5 項檢驗報告退回人工（「film/glass」被當成單位），已修正
- 測試修改：`test_material_setup.py` 中 `N/10mm` 的預期由「不支援」改為 `N/cm`，因為本版刻意支援此單位；另加 `N/15mm` 不支援
- 登入：Owner 已建立 OAuth client 並寫入本機設定檔（清掉結尾空白）；預覽的 Google 按鈕正常載入。真實帳號登入：等 Owner 測試
- 標記材料（Git 以外的 `spec-independent-testset/3-label/`）：24 份公開文件、文字、頁面圖片、`PROMPT-LITE.md`、`build_truth.py`（以假答案測試）。主 agent 沒有看文件內容
- 測試：spec_compliance 各測試檔分組執行，共 953 passed、2 skipped（本機資料庫選用測試），ruff、format、mypy 通過；`scripts/check_all.sh apps/backend` 246 passed、15 skipped
- 限制：尚未在沒看過的真實文件上評分；M3 的付費 AI 測試沒有重跑
- 費用：US$0；委派：無

### CA-107 — Google 登入（本機）、修改視窗、背板實測

- 日期：2026-12-24；依據：Owner 同意在本機開發登入、訪客空白加範例按鈕、修改視窗要有「試算影響／完成／取消」與完成提示、刪除 `ZZ_TEST`；另要求登入按鈕融入 UI（ADR-047）
- 登入：`spec_accounts.py`、`spec_store.py`；名單外帳號拒絕且不留資料；訪客與帳號各有自己的設定；新增依賴 PyJWT
- 網站（只在本機分支）：登入在頁首，登入後為頭像選單；修改視窗直接「完成」，該列顯示「✓ 設定已完成」；修改原因改為可不填
- M3：6 份公開背板規格書（3 份是掃描圖檔）。設定可用；規則版 30 個值讀對 0 個、錯誤接受 0 個；AI 引文正確但 18 個只有 2 個通過檢查。見 `docs/validation/SPEC_MATERIAL_SETUP_BACKSHEET_M3.md`。修正：`N/mm2`、`kV` 不再被當成不支援的單位
- `ZZ_TEST`：確認只有 2 筆後，在單一交易內刪除；剩 5 種材料，防刪保護已恢復並測試
- 測試：`scripts/check_all.sh` backend 246 passed、15 skipped（本機資料庫選用測試；`test_spec_admin.py` 另在有資料庫時執行通過）；spec_compliance 928 passed、2 skipped；網站 104 passed。真實 Google 帳號與 Firestore：未執行（尚未建立）
- 費用：約 US$0.0033（M3 四次呼叫）；委派：一個唯讀網頁查詢 subagent（Google 設定文件）

### CA-106 — 示範提示、新增材料入口、Google 登入提案

- 日期：2026-12-24；依據：Owner 五點回覆（不顯示示範提示；看不懂試用模式、找不到入口；評估登入；2A 若不衝突即核准；再說明 `ZZ_TEST`）
- 網站（只在本機分支）：移除「這是示範系統」提示；選材料處加「新增其他材料」；「試用」改為「逐項確認」，並說明原因。網站 101 passed，typecheck、lint 通過；瀏覽器 1440 與 390 寬皆可由入口進到新增欄位
- 提案：`docs/planning/ACCOUNT_LOGIN_PROPOSAL.md`（待審，未開發）
- M3：Owner 已附條件核准（`gpt-6-luna`，上限 US$0.05，只用合成或公開文件）；尚未開始，未付費。公開背板規格書集中在 ENF 網站，該站拒絕自動存取（403），沒有繞過；需由 Owner 在瀏覽器下載
- `ZZ_TEST`：未獲同意刪除，未處理
- 費用：US$0；委派：兩個唯讀網頁查詢 subagent（免費額度、ENF 條款）

### CA-105 — 管理員材料設定 M2：四步驟新增材料、試用模式、待確認名稱

- 日期：2026-12-24；依據：Owner「同意做2a, 3a」「同意做付費測試」（總上限 US$0.05）；ADR-046
- 內容：`material_setup.py`（AI 提案與程式檢查）、`spec_setup.py`（草稿、檔案、試讀、啟用、待確認名稱）；評估層強制試用模式；結束試用的條件（暫定）；存檔前改為試算全部範例；網站四步驟頁面，只在本機分支 commit，未公開
- 付費測試：`gpt-6-luna` 10 次，US$0.0073；文件全為自製合成背板文件
- 付費測試發現並修正：原本比對模型寫的引文，正確的要求因分欄符號不同被退回，簡體名稱被改成繁體；改為模型只指出列號，原文由程式從文件取出
- 測試：spec_compliance 923 passed、2 skipped；backend 243 passed（含資料庫測試）；網站 101 passed，typecheck、lint 通過；瀏覽器走完新增、試用、兩份文件檢測
- 更正 CA-104：當時記錄「會還原的資料庫測試」並不正確，該測試實際寫入兩筆 `ZZ_TEST` 到 `msa_dev`。測試已修正並會自行檢查；兩筆資料仍在，待 Owner 決定是否刪除
- 未執行：未修改的元件（交由 CI）；M3
- 限制：不支援的單位需工程師加入；標題列沒有樣式的 PDF 表格讀不出數值（交由人）；這是功能測試，不是準確率；委派：無

### CA-104 — SpecGuard 第二版公開；管理員材料設定 M1

- 日期：2026-12-24；依據：Owner「修正這個問題就可以commit並佈署到正是網站了」「同意做2a, 3a」；ADR-046
- 公開：網站 `main` 由 `49e845a` 快轉到 `6e9bcb8`；正式網址驗收 17/17，瀏覽器走完一份範例；未測正式站的 AI 密碼流程，未呼叫付費 AI
- M1：`SpecRequirement.family` 改為開放的材料代碼（contracts 0.8.0）；migration 0007（只能新增版本）；`spec_admin.py`、`spec_password.py`；已確認的文件固定使用當時的設定；存檔前用範例文件試算，影響到未修改項目就拒絕
- 網站：`/specguard/settings`，只在本機分支 commit，未公開
- replay 重建並重新釘選：只有版本與雜湊欄位改變
- 測試：contracts 111；synthetic-data 322 passed、1 skipped；spec_compliance 902 passed、2 skipped；backend 212 passed、15 skipped（其中資料庫測試另行連線補跑，16 passed）；eta 28、event 16、action 40、shortage 29；網站 96 passed，typecheck、lint 通過
- 未執行：llm-gateway、logistics-contracts、logistics-collector（未修改，交由 CI）；瀏覽器中的實際存檔（`msa_dev` 的版本不能刪除，改以 API 測試和會還原的資料庫測試驗證）
- 限制：每種材料只用 2 份範例試算；盲測成績只適用原本的名稱；新增材料與項目屬於 M2
- 費用：US$0；委派：無

### CA-103 — SpecGuard 第三輪文字修正；管理員設定材料提案

- 日期：2026-12-24；依據：Owner 對 AI 分頁的意見與管理員功能要求
- 查證：畫面上的「可請 AI 協助」數量來自規則未讀到的項目（`llm_fallback/select.py`），沒有使用答案；但標準範例的說明文字透露了答案所在位置，已改掉
- 畫面：11 種提醒改為「確認句＋原因」；只改文字，核對規則和必須逐項勾選不變；網站程式未 commit
- **更正**：CA-102 說沒有綁定特定材料的程式，不正確；共用合約 `MaterialFamily` 寫死五種，已更正報告
- 提案：`docs/planning/ADMIN_MATERIAL_SETUP_PROPOSAL.md`，未核准、未寫程式
- 測試：SpecGuard 20 passed、其餘 71 passed，typecheck、lint、build 通過；真實呼叫 1 次，US$0.0002

### CA-102 — SpecGuard 第二輪修正與新增材料評估

- 日期：2026-12-24；依據：Owner 看過 5180 後的意見，並授權使用真實 AI
- 解鎖失敗原因：伺服器紀錄為連續 5 次密碼錯誤（401）後鎖定（423）；本機密碼和正式網站不同。畫面新增「顯示密碼」、去除前後空白、說明鎖定規則
- 畫面：「允收標準未經品保核准」改為白話；移除所有重播說明；網站程式未 commit
- 本機即時 AI：2 次真實呼叫，共 US$0.0011（本機總上限 US$0.10）；自行上傳文件未同意前不能執行，兩次都成功回覆
- 實驗（SYNTHETIC）：同義字刪到只剩主名稱時，數值正確率由 99.2% 降到 30.2%；報告 `docs/validation/SPEC_ALIAS_AND_TOKEN_CHECK_SYNTHETIC.md`
- 測試：SpecGuard 20 passed、其餘 71 passed，typecheck、lint、build 通過；主 repo 只改文件，未執行測試

### CA-101 補記 — Owner 決定獨立測試集的名稱來源

- 日期：2026-12-24；Owner 選 1A：多數名稱沒有打開過的公開來源，列為已知限制；`audit.py` 84 項中這 2 項不通過可接受，程式和門檻不改
- 影響：這套合成文件不能證明系統讀得懂真實廠商用語，由公開文件測試；Codex 的收尾指示在 `1-author/FEEDBACK-5.md`（Git 外）
- 測試：未執行（只改文件）；付費 API：0

### CA-101 — RAG R2：規格庫檢索評估；接手 SpecGuard UI/UX

- 日期：2026-12-24；依據：ADR-044、ADR-045；Owner「ui/ux由你接手」、要求參考 Redis 的 RAG 評估文章
- 新增：`retrieval/spec_library.py`、`spec_library_eval.py`、CLI `library-eval`（含 Kaggle 匯出與匯入）、`tests/test_spec_library_search.py`、報告 `docs/validation/SPEC_LIBRARY_RETRIEVAL_SYNTHETIC.md` 與結果 JSON；評估規則新增第 8 節（看到分數後才加，未改任何門檻）
- 結果（SYNTHETIC，`check`）：料號查詢 540/540；描述搜尋 Recall@5 英文 95.0、中文 98.0；條款 Recall@5 91.8、context precision 70.9（`dev` 69.9，略低於 70 的下限）；`final` 未讀未評
- 測試：spec_compliance 各測試檔平行執行，其中 2 檔逾時，改為逐項平行重跑後全部通過；另 2 項略過（既有）。之後新增 3 項測試，該檔重跑 17 passed。ruff、mypy strict 通過
- UI/UX（網站 repo 工作區，未 commit）：審查 Codex 的改動並修正 4 點；SpecGuard 20 passed、其餘 71 passed，typecheck、lint、build 通過；瀏覽器完成自行上傳到結果頁（1440 與 390 px）
- 限制：規格庫與題目出自同一產生器；本規格庫尚未在 Kaggle 實際跑過；付費 API：0

### CA-100 — RAG R1：合成內部規格庫與評估規則

- 日期：2026-12-24；依據：ADR-044（Owner「同意照建議，先做免費的規格庫與檢索評估」）、ADR-045（Owner 指定 context relevance、groundedness、answer relevance 為評估依據）
- 新增：`packages/synthetic-data/src/synthetic_data/spec_library/`、`tests/test_spec_library.py`、CLI `spec-library`、`docs/validation/RAG_EVALUATION_PROTOCOL.md`（看到分數前先定稿）、階段文件 32
- 產物：`data/synthetic/spec-library-1.0.0`（不進 Git；manifest SHA-256 `493ebcb6…`）：100 料號、200 份規格版本、40 份共用規範、120 份廠商文件；寫出後重新讀檔驗證答案
- 測試：synthetic-data 各測試檔分開平行執行，另有 ruff、mypy strict。結果：1 項失敗，其餘通過，1 個檔案略過（未安裝 scan 套件）；失敗項修正後重跑該檔 6 passed
- **發現並修正：CI 從 CA-097 起失敗**，原因是公開文件清冊的 PDB-CE-003 註記缺少「not expert-reviewed」；只補註記，未改測試。先前推送後沒有檢查 CI，是我的疏漏
- 限制：全部 SYNTHETIC，規格庫與題目出自同一產生器；付費 API：0

### CA-099 — RAG 規格審查範圍提案（待 Owner 審核）

- 日期：2026-12-24；依據：Owner「好，先寫 RAG 規格審查的範圍提案給我審核」；`PROJECT_SCOPE.md` §5.1 第 2 項、ADR-003
- 產出：`tmp/RAG_SPEC_REVIEW_PROPOSAL.md`（不進 Git）。內容：料號查詢與描述檢索、人員確認規格、檢索條款後由 LLM 說明測試條件差異；規則仍負責判定，凍結的擷取器與提示詞不變
- 未核准、未開發；測試未執行（只寫文件）；付費 API：0。估計付費約 US$0.36，提議上限 US$0.60

### CA-098 — 履歷能力盤點

- 日期：2026-12-24；依據：Owner 要求依目前進度整理履歷能力並記錄
- 產出：`tmp/RESUME_CAPABILITY_INVENTORY.md`（不進 Git），取代 CA-039 的舊版；階段文件 19 已註記
- 結論：SPEC 線上流程把整份文件送給模型，沒有使用檢索，因此不寫成 RAG 系統；檢索為離線評估
- 數字取自既有報告；測試：未執行（只改文件）；付費 API：0

### CA-097 — 公開規格文件：整理筆記、改用原廠版本、刪除 3 份

- 日期：2026-12-23；依據：Owner「同意，整理筆記、找原廠版本後刪除這 3 份 PDF」；Jolywood 以個人非商用保留
- 筆記：`docs/data/PUBLIC_SPEC_REFERENCE_NOTES.md`（自行整理的欄位、寫法與事實，不含原文段落或圖表）
- 原廠版本：HY Solar 官網下載 PDB-CE-003，舊版的 107 個不同數字全部存在；取代 PDB-CE-001
- 刪除前核對 SHA-256：PDB-GL-001、PDB-GL-002、PDB-CE-001；另於 2026-12-24 經 Owner 同意，核對雜湊後刪除其他工作階段暫存的 6 個複本；來源紀錄保留並註記。本機現有 20 份 PDF，來源紀錄 23 筆
- 注意：HY Solar 的 robots.txt 要求間隔 60 秒；讀到之前已連續開啟數頁，之後改為遵守
- 更正：commit `d28a562` 誤把來源清單覆寫成數字，隨即由 Git 舊版還原並重新更新；已逐份核對現存 20 份檔案的雜湊值
- 其餘 16 份標案、VDE 等文件的條款這次未逐一查核；程式未變更，未跑測試

### CA-096 — 獨立測試集：公開文件下載與樣品審查（進行中）

- 編號說明：commit `4ae06a7` 誤標為 CA-095；CA-095 屬於另一工作階段的 CI 修正 `0566380`

- 日期：2026-12-23；依據：Owner「把沒有禁止條款的原始 PDF下載到本機，等所有檔案都準備好後再交給codex和claude標註答案」、「把適合的網頁型錄請codex自行轉為pdf或word」
- Codex 清單 40 份：14 份標為檔案、26 份為網頁；條款全為 UNCLEAR
- 已下載 7 份原始 PDF（膠膜 2、玻璃 1、電池片 2、接線盒 2），SHA-256 與條款查核在 repo 外 `4-originals/ledger.jsonl`；文件內未找到機密或禁止重製字樣（關鍵字搜尋）。T-001、J-008 的網站憑證無效，改由一般 http 下載，未略過憑證檢查
- 未下載：A-001（網站故障，無法讀條款）、E-005（逾時）、E-007（憑證過期）、G-001／G-008（404）、G-002（條款禁止）、G-004（網頁）
- 既有文件：Jolywood 條款限個人非商業使用，不納入；AGC 與 ENF 託管文件條款禁止複製，不納入；HY Solar、Amphenol 於 2026-12-19 已用於版面研究，不算未見過的文件。既有檔案未刪除，待 Owner 決定
- 網頁轉 PDF：19 個可轉、3 個待確認，指令已備妥
- Codex 合成樣品第二版：內容通過，版面須修正（`FEEDBACK-2.md`）。評分者看過六份樣品與 Codex 回報的統計，未讀答案檔與設計文件；樣品不得進入正式組
- 2026-12-24：Codex 完成 120 份初稿，`validate.py` 兩組皆 no errors；審查後**未通過、不鎖定**，意見在 `FEEDBACK-3.md`。主因：兩組共 914 個有寫明的項目，907 個用同一套 58 個名稱；另有難度與格式綁定、答案位置固定、寫法與單位單一、中英對照的項目名稱只有英文等，共 17 點
- 更正：commit `1d235d4` 寫的「平均約 1.3 種寫法、58 個項目全部有相同寫法」量測方式錯誤（`quote` 只有數值，不含名稱）；改由文件內容重新量測，結論不變、程度更嚴重
- 第二輪完整稽核：`items.json` 的 58 項要求與系統的買方要求逐項一致；120 份皆可被系統開啟（未做擷取或評分）。新增 `1-author/audit.py`（70 項檢查，初稿通過 23 項），Codex 須自行跑到通過才交件；標註規則同步寫入 `3-label/PROMPT.md`
- 名稱單一的部分原因是 `FEEDBACK-1.md` 要求不要照抄 `items.json` 名稱，但沒有說明普通名稱仍應出現
- 2026-12-24：網頁轉 PDF 第一輪 22 頁：3 份通過、3 份排除、16 份失敗。審查後 9 份是檢查誤判（電話、頁尾、上標、頁碼），7 份真的有遺漏、遮擋或文字損壞（捲動容器、固定外框、未開分頁、文字陰影）。以同一套瀏覽器對 8 個網頁試印，7 份問題皆可修正；試印檔只在暫存區。T-003 漏掉整張電性表，原檢查未發現。意見在 `2-sources/FEEDBACK-W1.md`，由 Codex 重做
- 2026-12-24：網頁轉 PDF 第二輪改由 Claude 執行（Owner「同意，由你接手轉換這19個網頁」）。22 頁中 18 份完成、4 份排除、0 份失敗；共 65 頁，每頁都以圖片看過。鋁框 3、玻璃 2、膠膜 4、電池片 4、接線盒 5。1,536 個表格儲存格的文字全部能在 PDF 找到；另查遮擋、截斷與誤藏內容。程式為 repo 外的 `2-sources/build/convert2.py`、`pages2.json`、`finalize2.py`
- G-007 改列排除：網站以 `@media print` 禁止列印並標示內容受保護；第一輪與這次試印都以螢幕樣式列印，等於繞過限制，發現後停止。這次產生的 PDF 已刪除；第一輪的 PDF、網頁存檔與預覽圖也已在 Owner 同意後刪除，只留文字紀錄
- 限制：A-005、T-004 的圖片主機拒絕提供圖片，圖片空白（A-005 的厚度寫「見圖」）；J-007 的 3D 模型無法列印；18 份的條款狀態仍為 UNCLEAR，只供本機內部使用，這次未重新查條款
- 官方 PDF 連結 10 筆記錄在 `2-sources/official_pdfs.csv`，未下載
- 官方 PDF 條款查核（7 筆，未下載）：G-005、T-003、J-002、J-004、J-006 未找到禁止複製的條款，也沒有明確授權；T-002 檔案主機回 403，不繞過；G-004 更正為網頁，不是 PDF
- 官方 PDF 下載（Owner「同意，下載這 5 份官方 PDF，並試轉 G-004 網頁」）：J-004、J-006、G-005 可用；J-002 是以前研究用過的同一份型錄（FD 2389 R1），不算未見過；T-003 頁尾標示為他公司內部文件、未經書面許可不得揭露，打開發現後即刪除。G-004 會跳轉回首頁且沒有規格數值，維持排除。同一產品的 PDF 與網頁版只能算一份
- 揭露：Claude 因此看過這 18 份公開文件的內容；受測系統已凍結，Claude 主 agent 不參與標註
- 揭露：這次審查用程式讀過兩組初稿的答案檔與文件，只輸出彙總數字；評分者另看過 A 組總覽圖，以及約 25 份 A 組文件的文字與答案，未看 B 組內容、`DESIGN.md` 與製作程式。這批初稿將重做，不得用於評分
- 2026-12-24 第三次審查：Codex 重做後 `validate.py` 無錯誤、原 `audit.py` 70 項通過 68 項，審查後**仍不通過、不鎖定**。主因：不可能的負數上限（A 13、B 10）、以附加公司名和文件編號避開重複句檢查、每家公司都生產五種材料、PDF 仍是兩種骨架、338 個名稱都沒有打開過的來源、只看文件的重標未做。原 `audit.py` 有漏洞，已補每組 7 項檢查（現為 84 項通過 68 項），並讓中英對照名稱可分開登記來源；意見在 `1-author/FEEDBACK-4.md`
- 揭露：這次看過 A 組總覽圖、約 9 份 A 組文件與 A 組部分答案；B 組只輸出彙總數字；未讀製作程式與 `DESIGN.md` 內容。A 組將重做
- 未執行：標註、評分、付費呼叫；程式未變更，未跑測試

### CA-095 — 修復 CI 型別檢查；Actions 改用 Node.js 24

- 日期：2026-12-23；依據：Owner「全面診斷並修復 GitHub Actions CI 失敗問題」
- 根因：CA-090 新增的 `packages/synthetic-data/tests/test_spec_v3_demo.py` 有 3 處未寫型別參數的 `dict`，mypy strict 報 `type-arg`；run #111～#116 因此失敗，該元件的測試在 CI 被略過。本機與 CI 結果相同，不是環境差異；CA-090、CA-091 的紀錄只列出測試結果，未列型別檢查
- 修正：改為 `dict[str, Any]`（與 `build_corpus` 宣告的回傳型別一致）；`actions/checkout` v4→v7；`astral-sh/setup-uv` v6→v10.4.2（v8 起沒有主版本標籤，故以 commit SHA 固定），並明確設定 `prune-cache: true` 維持原行為。產品程式、依賴與 lock 檔未變更
- 測試：`scripts/check_all.sh` 逐一執行 11 個元件，1,795 passed、19 skipped、0 failed；CI run #119（`e9d6cbd`，含本修正）12 個 job 全部成功，無 Node.js 20 警告；run #117、#118 因後續推送而自動取消，不是失敗
- 未執行：需本機資料庫的選用測試與掃描檔測試（共 19 項略過，CI 也略過）
- 費用：付費 API 0 次

### CA-094 — SPEC 即時 AI 正式公開；獨立測試集指令

- 日期：2026-12-23；依據：Owner「同意發布網頁並進行驗收…連同ai頁面一起驗收」、「幫我寫PROMPT給CODEX」
- 部署：Owner 部署 `dcaf133e7924`（live），`check.sh` 19／19；網站 `main` 由 `094af43` 快轉至 `49e845a`
- 驗收：正式網址 18／18（含密碼解鎖）；瀏覽器桌機尺寸跑範例、手機尺寸跑上傳文件，皆無錯誤；付費執行 2 次，共 US$0.0024；雲端帳本可寫入
- 獨立測試集：在 repo 外建立三份 Codex 指令與答案檢查程式；Codex 首批 5 份樣品經審查退回（只有逐行文字、寫出答案標記、照抄項目名稱與界限值），意見在 `1-author/FEEDBACK-1.md`；評分者未讀設計文件與答案
- 免費診斷：holdout 7 新版面 280 份、2,388 個有寫明的數值，規則讀出 202、交給 AI 893、交給人 1,293（其中數值衝突 943）；目前網站判讀流程不使用 chunking 或 BM25
- 未執行：服務重啟後帳本是否保留、實體手機；程式未變更，未重跑單元測試

### CA-093 — SPEC 即時 AI（本機完成）

- 日期：2026-12-23；依據：Owner「我希望可以開放AI功能，不要只是把已經跑好的放到DEMO」、「同意以上方案」（ADR-043）
- 完成：花費帳本改存雲端物件（重啟不歸零、讀不到就停用）；範例即時詢問、失敗才顯示存檔並標明；上傳文件須逐份同意，由後端強制；沒有可用答案時自動重問一次；`setup_ai.sh`、`deploy.sh ... live`；網站上傳、同意與說明
- 付費實測：30 次呼叫，US$0.0122（核准上限 US$0.05）；其中 23 次以腳本用數字比對答案（未比對大於、小於符號），顯示的數值 0 項錯誤；電池片範例前 7 次有 5 次數值全部留空（被核對擋下），稍後 6 次皆正常；重問機制只在假模型上驗證
- 測試：llm-gateway 69 passed；backend 190 passed、14 skipped（本機資料庫，需另行啟用）；spec_compliance 的 LLM 部分 155 passed（其餘未重跑，程式未變更）；網站 84 passed；瀏覽器桌機與手機尺寸無錯誤
- 限制：帳本未在真實 Cloud Storage 測試；真實供應商文件準確率未知；未部署、未公開

### CA-092 — SPEC 網站正式公開

- 日期：2026-12-23；依據：Owner「已重新部署並設定好 Cloudflare」、「同意，推送到 main 並執行驗收腳本」
- 上線：網站 `main` 由 `2ffe1d5` 快轉至 `094af43`，約 1 分鐘後生效；網址 `https://operations-intelligence.pages.dev/specguard`
- 上線前測試：網站 82 passed，lint、型別檢查、build 通過
- 驗收：`scripts/accept_spec_web.py` 於主網址 **17／17 通過**，5 人同時 20 份文件，最慢 6.4 秒；瀏覽器 1440px 與 390px 走到結果頁（12 項），無錯誤
- 第二個網址 `supplychain-control-tower-dataco.pages.dev`：驗收**失敗**（`/api/spec/*` 回 404，腳本中止）；該網址仍是沒有產品入口頁的舊版，非本次推送造成，原因待 Owner 於 Cloudflare 確認
- 雲端版本修正：首次重新部署誤用 Cloud Shell 內的舊部署包（範例只有 1 頁，驗收腳本不比對頁數，因此未擋下）；Owner 改用 `68e709bfa710` 的部署包後，五份標準範例為 8、9、8、9、9 頁，主網址驗收再次 **17／17 通過**（最慢 4.6 秒）。修正前曾有一次 16／17，5 人同時使用未通過，推測為自身測試超過每小時 20 個工作區的上限
- 未執行：AI 密碼流程（agent 沒有密碼）、實體手機；重新部署後的 `check.sh` 未收到結果；backend 程式未變更，未重跑測試
- 費用：付費 AI 呼叫 0 次；雲端用量未查帳單

### CA-091 — 標準範例改為 8～9 頁；GCP 驗收通過

- 日期：2026-12-23；依據：Owner「希望至少可以有6~10頁」
- 範例：改為完整型錄（產品系列、其他型號、品質、包裝、使用、訂購），規格在第 3 頁；電池改用 `CE-CAT-10-S04`，詢問 AI 前已固定
- AI：詢問 25 項（文件有寫 24 項），22 項顯示正確值、2 項被核對擋下、1 項正確回答未寫、0 項錯值；費用 US$0.0044，連同 CA-090 共 US$0.0070（核准上限 US$0.05，本次以剩餘額度執行）
- 部署：Owner 重跑 `check.sh`，**19／19 通過**，包含先前未驗證的「5 人同時使用」與「刪除工作區」；AI 密碼流程未在 GCP 測試；8～9 頁範例尚未部署
- 測試：synthetic-data 310 passed、1 skipped；網站 82 passed；本機驗收 19/20（本機無 HTTPS，cookie 一項預期不通過）；瀏覽器桌機與手機流程無錯誤；backend 程式未變更，未重跑

### CA-090 — 規則讀一半、AI 補一半的標準範例；GCP 首次部署結果

- 日期：2026-12-23；依據：Owner「核准新做 5 份規則讀一半、AI 補一半的範例」
- 範例：新增展示版面 `CAT-TABLEFAQ`（split `demo`，seed 9001），五種原物料各一份、一頁；先選定文件才詢問 AI。僅供展示，不得當成準確率
- AI：詢問 24 項，22 項顯示正確值、2 項被核對擋下、0 項錯值；實際費用 US$0.0026（核准上限 US$0.05）；緊急停用開關維持開啟
- 部署：Owner 在 Cloud Shell 執行 `setup.sh`、`deploy.sh` 成功（版本 `e7d7468`）；`check.sh` 前 17 項通過，之後 Cloud Shell 查詢網址失敗而中斷，「5 人同時使用」與「刪除工作區」**尚未在 GCP 驗證**；腳本已加上查詢網址失敗時重試
- 測試：synthetic-data 310 passed、1 skipped；backend 184 passed、14 skipped；網站 82 passed；本機驗收 19/20（本機無 HTTPS，cookie 一項預期不通過）；瀏覽器桌機與手機流程無錯誤

### CA-089 — Cloud Shell 部署包、範例說明

- 日期：2026-12-23；依據：Owner「決定在google cloud shell執行即可」、「為何標準範例大部分的都是系統找不到相關規格」
- 部署包：`bundle.sh` 產生一個壓縮檔（程式、範例、腳本，不含機密），由 Owner 在 Cloud Shell 執行；以假的 gcloud 演練準備與部署流程，**未實際部署**
- 範例：說明文字寫明標準範例為何多半讀不到；一般版先列精簡範例。查 86 份有預存回答的文件，沒有適合「規則讀一半、AI 補一半」的五種原物料組合
- 測試：網站 82 passed；部署設定測試 4 passed；費用 US$0

### CA-088 — 標準範例每種原物料只留一份

- 日期：2026-12-23；依據：Owner「我希望的是只各選一個當範例」（更正 CA-086 的理解）
- 保留規則讀不懂、有預存 AI 回答的 5 份，兩版共用；移除兩版結果相同的 5 份（含 Owner 先前選的 9 頁玻璃與 10 頁接線盒型錄，可再加回）
- 測試：網站 82 passed；10 份範例逐份 API 實測結果不變；瀏覽器走查無錯誤；驗收腳本改為 10 份範例，在本機預覽上重跑
- 費用：US$0

### CA-087 — SPEC 上線準備（步驟 10、11、13）

- 日期：2026-12-23；依據：Owner「開始10、11、13的規畫準備與執行」
- 步驟 10：只接受經網站轉送的請求（代理金鑰）、每位訪客的次數上限；沒有金鑰時 Cloud Run 上拒絕啟動。個人帳號待 Owner 決定
- 步驟 11：Dockerfile、cloudbuild、打包、一次性準備與部署腳本；**未部署、未建立任何雲端資源**
- 步驟 13：驗收腳本；讀檔記憶體上限 1,500 → 900 MB
- 驗收：打包後在乾淨環境、單核心啟動，22／22 通過；記憶體峰值 881 MB；5 人同時使用時最慢 26 秒
- 漏洞掃描：網站 0；Python 1 個（pillow CVE-2026-137940，未使用該功能，尚無修正版）
- 測試：backend 184 passed、14 skipped；網站 82 passed
- 費用：US$0；估計 Demo 在免費額度內，整月滿載上限約 US$70
- 限制：本機沒有 Docker 與 gcloud，映像檔建置與部署指令未實際執行
- 待 Owner 決策：部署核准、是否需要個人帳號

### CA-086 — 標準範例合併、取消來源檢查

- 日期：2026-12-23；依據：Owner 三點指示（合併範例、不寫細節、取消真實文件檢查）
- 範例：10 份合併為「標準範例」，只顯示文件類型、格式與頁數；判讀結果與 CA-085 相同（API 逐份實測）
- 決策：ADR-042，不檢查文件來源，只提醒機密文件不得上傳；CA-085 提出的「恢復拒絕」不執行
- 測試：網站 81 passed；後端 SPEC 三個測試檔通過；瀏覽器走查無錯誤
- 費用：US$0

### CA-085 — 原文放大檢視、兩版共用範例、提交 ADR-041

- 日期：2026-12-23；依據：Owner 指示（原文可放大並保留標示框；STANDARD 玻璃與接線盒改用其他候選；兩版使用相同 SPEC；另一 agent 的相關修改測試通過後提交並推送）
- 網站：點頁面圖或「放大原文」開啟大圖，50%–300%，保留標示框與引用文字；手機從 200% 開始
- 範例：玻璃改 `GL-CAT-05-S05`、接線盒改 `JB-CAT-03-S03`；兩版共用 10 份文件。API 實測：原 STANDARD 5 份待詢問 AI 的項目為 0；新版面 5 份有預存回答
- 頁面圖 110 → 200 dpi
- ADR-041（另一 agent）：上傳檔記為 `UNVERIFIED`。補上其遺漏的 `logistics-contracts` schema（完整測試時發現 1 項失敗，重新產生後通過）與 `rules.py` 格式
- 測試：11 個元件合計 1,767 passed、19 skipped；網站 81 passed；瀏覽器走查電腦與手機，無錯誤
- 費用：US$0
- 限制：API 現在也接受明確標示 `REAL_OBSERVED` 的上傳（原本會拒絕）；真實文件驗收仍未核准。頁面尚未以真實連線呼叫 AI
- 待 Owner 決策：上述 `REAL_OBSERVED` 是否維持接受

### CA-084 — SPEC AI 頁面串接與 STANDARD 範例

- 日期：2026-12-23；依據：Owner「已完成，同意先提交到本機再接上 AI 頁面」、「把DEMO用的SPEC加上STANDARD版…五個原物料、兩種版本的判讀系統都要」
- 網站：先將另一 agent 的 10 個檔案提交到本機（`372129c`），再接上 AI 頁面；未推送、未部署
- 後端：新增重播模式（沒有 API key 時只顯示範例預存的真實回覆，不可能產生費用）；只有 SYNTHETIC 文件可送 AI（ADR-041）；AI 建議附頁面圖與標示框
- 範例：規則版新增 5 份、AI 版 5 份；候選與理由見 stage 29 §9
- 發現並修正：頁面標示框可能標到相似句子（`locate`）；切換項目時舊的 AI 建議殘留在畫面（重複的 React key）
- 測試：spec_compliance 885 passed、2 skipped；backend 175 passed、14 skipped；網站 80 passed；瀏覽器走查（電腦與手機）逐項採用 9 項建議，無錯誤。其他元件未重跑
- 費用：US$0（沒有呼叫 API）
- 限制：頁面尚未以真實連線執行；結案仍需另一人；網站上傳功能依賴另一 agent 尚未提交的後端修改（ADR-041）
- 待 Owner 決策：頁面與範例檢視；是否提交另一 agent 的後端修改

### CA-083 — SPEC AI 版盲測

- 日期：2026-12-23；依據：Owner「同意委派一個子代理撰寫全新版面」、「我核准本次測試，產生完測試文件後直接測試」
- 委派：子代理在獨立 worktree 撰寫 8 種版面（holdout7）；主 agent 檢查 diff、逐版面對照答案卷、重跑測試。**非完全盲測**：子代理的環境自動載入 HANDOFF 與 commit 標題
- 核對規則與提示詞在出題前凍結於 `b8f5cbf`，測試後未修改；只付費執行一次
- 結果：可回答 472 項，顯示正確 400 項（85%，目標 50%）；錯誤 PASS 0、用錯依據 0；顯示錯誤 1 項。模型自行編造 8 項，1 項帶警告顯示、其餘擋下
- 限制：8 種版面中 4 種因數字衝突或多批號直接轉人工，未送模型；全新版面 2,388 個數值中只有 893 個（37%）會送 AI。每個顯示值都帶警告。規則本身讀錯 0 項
- 測試：synthetic-data `test_spec_v3*.py` 188 passed、1 skipped（掃描測試檔整份略過，需另裝套件）；該元件其他測試與其他元件未重跑
- 費用：US$0.097（上限 0.20）；累計 US$0.156。報告：`docs/validation/SPEC_LLM_BLIND_CA083.md`
- 待 Owner 決策：串接 AI 頁面（網站資料夾有另一 agent 未提交的修改）。最終狀態：Completed with limitations

### CA-082 — SPEC AI 版：`to` 誤判與掃描檔

- 日期：2026-12-23；依據：Owner「同意修正 to 的誤判，並先排除掃描檔」
- 完成：完整限值前的 `to` 不再當成範圍；「10 to max. 20」、「up to」、`to` 後只有數字仍擋下。掃描檔（OCR 文字層）整份不送模型
- **計分範圍改變（Owner 同意）**：50% 目標只計非掃描檔
- 結果（已看過的文件，**非正式成績**）：可回答 113 項，顯示 76 項且全部正確（67%）；全部不看就採用時錯誤 PASS 0、錯誤 FAIL 0
- 查證：`gpt-6-luna` 官方標示可輸入圖片；本專案未實作，官方圖片指南沒有此模型的計費規則
- 測試：`spec_compliance` 884 passed、2 skipped；後端 171 passed、14 skipped；ruff、mypy、匯入規則通過；其他元件未改動，未重跑
- 費用：US$0。報告：`docs/validation/SPEC_LLM_PILOT_CA080.md` §10
- 待 Owner 決策：是否委派子代理撰寫全新版面做盲測。最終狀態：Completed with limitations

### CA-081 — SPEC AI 版：兩級核對

- 日期：2026-12-23；依據：Owner「同意改成兩級核對，開始修改」
- 完成：文字、數值、單位不符等仍擋下；名稱或用語有疑問改為警告。警告項目不會直接進入規則引擎；人工採用時必須逐項確認警告，並寫入歷史紀錄
- 從嚴處理：明確寫著別的產品或批號仍擋下
- 結果（已看過的 60 份、已存回覆，**非正式成績**）：顯示 74 項，73 項正確；正確項目占可回答的 38%（原 3%；目標 50%）。全部不看就採用時，錯誤 PASS 0、錯誤 FAIL 1
- 測試：`spec_compliance` 873 passed、2 skipped；後端 171 passed、14 skipped；ruff、mypy 通過；其他元件未改動，未重跑
- 費用：US$0。報告：`docs/validation/SPEC_LLM_PILOT_CA080.md` §9
- 待 Owner 決策：是否修正「數值被截斷」的誤判、掃描檔是否排除在 AI 版第一版之外。最終狀態：Completed with limitations

### CA-080 — SPEC AI 版：連線測試與 60 份試驗

- 日期：2026-12-23；依據：Owner「核准執行連線測試和 60 份試驗」（上限 US$0.03、US$0.40）
- 結果：V7、V8 通過。試驗 60 份全部成功（59 次新呼叫，1 份沿用連線測試的回覆）；可回答的 193 項只採用 6 項（3%），錯誤 PASS 0、用錯依據 0。**未達「至少 50%」，不繼續花費**
- 原因：模型在新版面 113 項中 97 項完全正確，但程式核對（項目名稱、句子用語）擋下 92 項；掃描檔另有 OCR 文字損壞問題
- 變更：`scripts/spec_llm_pilot.py` 新增 `--stored`（用已存回覆免費重新評分）。核對規則未修改
- 測試：`--stored` 重新評分結果與付費執行一致；ruff 通過。產品程式未改動，未重跑元件測試
- 費用：約 US$0.06。報告：`docs/validation/SPEC_LLM_PILOT_CA080.md`
- 待 Owner 決策：是否把核對分成「硬性擋下」與「提醒人確認」。最終狀態：Completed，試驗未通過

### CA-079 — SPEC AI 版：離線部分

- 日期：2026-12-23；依據：Owner 指示「開始開發引入llm的版本」（ADR-034 步驟 5、ADR-040）
- 完成：OpenAI Responses API 連接程式；補上快取寫入單價（先前會少記費用）；網站後端的密碼解鎖、三層費用上限、AI 建議與人工採用；`estimate`／`connect`／`pilot` 工具；密碼設定工具
- 測試：gateway 58 passed；後端 170 passed、14 skipped；`spec_compliance` 867 passed、2 skipped；其他元件未改動，未重跑
- 估價：60 份試驗約 US$0.09（最壞預留 US$0.37）；完整一輪約 US$0.60
- 未做：真實呼叫（待核准 V7／V8）；AI 頁面串接（另一個 agent 正在修改網站檔案，避免互相覆蓋）
- 待 Owner 決策：OpenAI 專案與上限、V7／V8 及試驗的核准。最終狀態：Completed with limitations；費用 US$0

### CA-078 — SPEC 網站版：本機開啟問題修正

- 日期：2026-12-23；依據：Owner 回報無法開啟（ADR-040）
- 網站開發伺服器原本只聽 IPv6（`::1`），`127.0.0.1` 連不到；改聽 `127.0.0.1`。啟動腳本在服務已執行時直接說明並結束
- 頁面影像：產生途中文件被刪除時由 500 改為 404；PDFium 不支援多執行緒同時使用，改為排隊
- 測試：後端 160 passed、14 skipped；網站 76 passed；瀏覽器流程重跑，無 500。未改動 `spec_compliance`，未重跑
- 限制：未能從 Owner 的瀏覽器確認，待 Owner 回報。最終狀態：Completed

### CA-077 — SPEC 網站版：規則版與 AI 版預覽

- 日期：2026-12-23；依據：Owner 指示（ADR-040）；未部署、未推送網站分支、未呼叫 LLM，費用零
- 後端：新增獨立服務 `spec_web`（訪客各自的暫存區、CSRF、來源檢查、大小／頁數／份數上限、閒置 4 小時清除）與受限子程序試讀 `spec_probe`；審查路由與本機版共用
- 網站：獨立分支與工作目錄，`/specguard` 規則版可操作，`/specguard/ai` 只有標明「開發中」的預覽；入口頁文字移除未使用的 RAG 說法
- 測試：後端 160 passed、14 skipped（本機資料庫選用測試）；`spec_compliance` 867 passed、2 skipped；網站 76 passed，型別、lint、build 無誤；瀏覽器實際走完流程（桌面與手機寬度）。其他元件未改動，未重跑
- 限制：確認材料後的規則運算沒有獨立時間上限；覆核人未驗證身分；雲端速度與費用未量測；容器映像尚未製作
- 待 Owner 決策：檢視後的調整、是否部署。最終狀態：Completed with limitations

### CA-075～CA-076 — 擷取器 0.4.0 與 holdout 10（盲測第 1 輪）

- 日期：2026-12-22；依據：Owner「同意以上範圍與停止條件，開始做擷取器 0.4.0」（ADR-039，含最多兩輪、每輪一個子代理寫版面）；未呼叫 LLM 或付費 API，費用零
- CA-075（0.4.0，評估 0.3.0）：數值所在列及旁邊有看不懂的字或數字就轉人工；平均合格但單片試片超出界限轉人工
  - 已知 4,434 份、50,258 項：數位文件剩 3 項錯誤，皆為已知答案卷錯誤；holdout 9 的誤判合格 9→0、讀錯數值 66→0；掃描檔仍有 1 誤判不合格、2 讀錯（範圍外）
  - 約 600 條手寫陷阱；代表性案例寫入 `test_v3_extract_040.py`。0.3.4 的 3 個測試案例依新規則改為預期轉人工
- CA-076（版面由**子代理撰寫**，非完全盲測：作者的環境自動載入 HANDOFF 內容）：holdout 10（種子 8401／8402，520 份、5,888 項，0.4.0 凍結後只評一次、不用快取）：誤判合格 0、誤判不合格 0、讀錯數值 0
  - 第 1–4 代版面新數值 1328／1399（94.9%）；第 5 代 53／266；新版面 118／2183（5.4%），其餘轉人工
  - 「已知版面 ≥ 90%」以第 1–4 代計算達標；若把第 5 代也算已知則為 82.9%，未達標
- 測試：0.4.0 凍結時 11 個元件 1,624 passed、19 skipped、0 failed；合併新版面後補跑 `test_spec_v3_holdout6.py` 40 passed、`test_spec_v3_ctq.py` 6 passed；ruff、format、mypy 無誤
- 評分後未修改規則；依 ADR-039 凍結，不做第 2 輪
- 待 Owner 決策：下一步方向（LLM 試驗／接網站／真實文件試用）；LLM 讀到的值可否自動判定。最終狀態：Completed with limitations

### CA-071～CA-074 — 擷取器 0.3.4／0.3.5、LLM 備援離線部分、holdout 9

- 日期：2026-12-22；依據：Owner「開始做擷取器 0.3.4」（同意的順序：先改預設、再支援欄名、先在現有文件證明、再由未看過規則的子代理出題並用新種子評一次）及先前同意的 LLM 離線委派；未呼叫 LLM 或付費 API；OpenAI／雲端費用零
- CA-071（0.3.4）：同列多個上下限且無法判斷時轉人工；讀欄名的上下限與單位、一列一型號；不認得的單位轉人工。現有文件 44,370 項，比 0.3.3 多判對 1,039、退步 0
- CA-072（0.3.5）：否定句方向（「never above」曾被讀成下限）、直式表格不取第一列；兩項缺口由 LLM 子代理回報，主 agent 重現並擴大修正。現有文件 0 進步、0 退步
- CA-073（**子代理執行**）：`llm_fallback/` 與 136 項測試；主 agent 讀過程式、合併 0.3.5 後重跑。因 0.3.5 改變一項拒絕原因代碼（仍被拒絕），更新該測試預期值。沒有供應商介面，未接入複核流程
- CA-074（版面由**子代理撰寫**，非完全盲測）：holdout 9（種子 8301／8302，0.3.5 凍結後只評一次；520 份）**未達標**：誤判合格 9、誤判不合格 0、讀錯數值 66，全在新版面
  - 舊版面新數值 1768／1821，無誤判；新版面 474／2129
  - 主因：舊版值在有名稱的列，新值在下一列且名稱空白，規則只看到舊值
  - LLM 離線試算：新版面有 1,111 項文件有答案但規則未決；全部最壞預留 US$1.27
- 測試：11 個元件 1,557 passed、19 skipped、0 failed；ruff、format、mypy 無誤（`check_all.sh` 依序執行時逾時，未完成的元件改為平行補跑）
- 評分後未修改規則
- 待 Owner 決策：是否做 0.3.6；多試片時單片不合格是否轉人工；LLM 讀到的值可否自動判定。最終狀態：Completed（評分未達標）

### CA-070 — 新版面（子代理）與 0.3.3 保留集評分

- 日期：2026-12-22；依據：Owner「同意委派兩個子代理，完成後用新種子評分 0.3.3」；版面由**子代理**撰寫，主 agent 審查、整合、評分；未呼叫 LLM 或付費 API；OpenAI／雲端費用零
- 隔離：獨立 git worktree，移除擷取器與驗證報告；寫入探測確認未影響主目錄。子代理仍從專案說明看到少量弱點描述，非完全盲測
- 新版面 6 種（3 種為檢驗報告，含不合格項目）；s8101 重建逐位元相同，s8001 只差已知的答案修正（`76fc291`）
- holdout 8（種子 8201／8202，0.3.3 凍結後產生、只評一次；520 份）：**未達標**。誤判合格 15、誤判不合格 1、讀錯數值 323
  - 舊版面新數值 1780／1781，無誤判；新版面結論正確 1025／2161，其中 307 項為剛好答對
  - 原因：同列有「內部管制值」與「對客戶保證值」兩欄時一律取第一欄；內部欄在前的 41 份全錯
  - 對照 0.3.2：誤判合格 17、誤判不合格 3、讀錯數值 411
- 測試：`packages/synthetic-data` 198 passed、1 skipped、0 failed；ruff、format、mypy 無誤；其他元件程式未改動，未重跑
- 未依此結果修改規則。LLM 付費試驗的前提未達成
- 待 Owner 決策：是否做 0.3.4。最終狀態：Completed（評分未達標）

---

### CA-069 — 擷取器 0.3.3、數值核對與 LLM 引入時間點

- 日期：2026-12-22；執行者：Claude Code（主 agent，Opus 5.6）；依據：Owner「照這個順序開始做 0.3.3，另外評估可以引進 llm 的時間點」；未委派子代理；未呼叫 LLM 或付費 API；費用零
- 評分新增 `wrong_basis`：結論正確但讀錯數值也計為錯誤。以 0.3.2 重核 21 份語料（3,394 份、38,482 項）：598 項讀錯，595 項在 COA-LINES，其餘 3 項為標準答案錯誤 1、OCR 誤讀 2
- 擷取器 0.3.3：檢驗報告只認實測值，分不清就轉人工（判定層另有第二道檢查）；支援子項與一列兩組。判定層 0.2.2
- 結果（現有文件，SYNTHETIC，開發時已看過）：COA-LINES 811／812、QS-SUBITEMS 1221／1221、CAT-TWOUP 1178／1178；讀錯降為 3 項；與 0.3.2 相比無退步
- 手寫反例約 55 則，語料已全對後仍找出 5 個漏洞，已修正並列為測試
- 限制：**尚未以新版面、新種子評分，不能宣稱已可推廣**；掃描件約 10 %；COA-LINES 產生器有單位標示瑕疵，待下次修正
- LLM：時間點與條件見 `docs/planning/SPEC_LLM_FALLBACK_EVALUATION.md` §8；離線部分可先做，付費試驗須等 0.3.3 通過新版面測試且 Owner 核准
- 測試：11 個元件分組平行執行（內容同 `scripts/check_all.sh`），1,288 passed、19 skipped、0 failed；ruff、format、mypy 無誤
- 待 Owner 決策：是否委派兩個子代理（新版面、LLM 離線部分）。最終狀態：Completed with limitations

---

### CA-068 — 擷取器 0.3.1／0.3.2 與 LLM 備援評估

- 日期：2026-12-22；執行者：Claude Code（主 agent，Opus 5.6）；依據：ADR-038（Owner 指示三項工作，並要求評估 LLM）；未委派子代理；未呼叫 LLM 或付費 API；費用零
- 評分加速：`scripts/score_spec_dev.py`；520 份由 8.4 秒→2～3 秒（使用暫存），首次讀檔 33 秒；現有 2,354 份約 10～23 秒
- 關卡（現有文件，SYNTHETIC）：0.3.0→0.3.2 多對 789 項；1 項掃描件由合格退為人工；holdout 5 為 3114→3901／3901。仍列 2 筆誤判合格（已知標準答案錯誤）與 1 筆誤判不合格（OCR 誤讀）
- holdout 6（新版面，種子 8101／8102，0.3.1 只評一次；520 份、5,888 項）：**誤判合格 8、誤判不合格 18**，全在「數值 – 名稱」條列；0.3.0 相同。0.3.1 的防護只涵蓋句子，未達標準
- 修正（0.3.2）：名稱前有未認領的數值時，不取後面的數值；另以手寫反例補上否定句、他廠數值、兩名稱兩數值等漏洞
- holdout 7（同版面、新種子 8103／8104，只評一次）：誤判合格 0、誤判不合格 0；判定正確 62.4 %（0.3.1）→75.6 %（0.3.2）。只證明新數值，未證明新版面
- **更正（同日）**：COA-LINES 讀到的是規格值而非實測值；holdout 6 判對的 315 項中 301 項屬此情形，18 項不合格全未抓到。可能造成誤判合格，holdout 7 的 0 筆不涵蓋此漏洞，須優先修正
- 未解決：QS-SUBITEMS 未讀到；CAT-TWOUP、COA-LINES 只讀到部分；掃描件約 10 %
- LLM 評估：`docs/planning/SPEC_LLM_FALLBACK_EVALUATION.md`；建議 gpt-6-luna 作備援，520 份一輪估 US$0.62（0.44～1.13），60 份試驗約 US$0.07；皆為估算
- 測試：11 個元件分組平行執行（內容同 `scripts/check_all.sh`），1,252 passed、19 skipped、0 failed；ruff、format、mypy 無誤
- 待 Owner 決策：是否先做 0.3.3；是否核准 LLM 小型試驗。最終狀態：Completed with limitations

---

### CA-067 — 網站盤點與擷取器 0.3.0

- 日期：2026-12-22；執行者：Claude Code（主 agent，Opus 5.6）；依據：ADR-037（Owner「照順序進行…先確保可以解決原有的問題後再產生新的版面跟新種子測試」）；未委派子代理；未使用 LLM、付費 API 或雲端資源；費用零
- 網站盤點：`docs/planning/WEBSITE_INTEGRATION_INVENTORY.md`；網站 repo 未改動
- 擷取器 0.3.0：只讀目標產品卡、辨認實際交貨子批號、接回換行句子、雙語清單、換算單位；掃描件列出多個產品時一律轉人工
- 關卡（現有文件，SYNTHETIC）：數位文件誤判合格 0、誤判不合格 0；例：s6301 判定正確 1534→1978／1978。掃描件原有 4 筆誤判合格已消除，仍有 1 筆誤判不合格（OCR 誤讀）
- holdout 5（種子 8001／8002，0.3.0 凍結後產生、只評一次；520 份、5,888 項）：
  - 判定正確 70.2 %→79.8 %；舊版面 1797／1797；四個新版面 62.6 %（CAT-TYPEBLOCKS、COA-LOTSHEETS 全對；DS-NARRATIVE 51.7 %；QS-STACKED 9.5 %）
  - **誤判合格 2**（0.2.0 也有同樣 2 筆）：查明為標準答案標錯，產生器已修正，原分數不改；未達「誤判合格 0」的原定標準
  - 誤判不合格 2：句子把數值寫在名稱前面時，取到下一個特性的數值。同一機制可能造成誤判合格，須先加防護
- 評分讀取暫存 `MSA_SPEC_READ_CACHE`：兩套標準語料 137 秒→28 秒，結果相同；單次保留集評分不使用
- 測試：11 個元件分組平行執行（內容同 `scripts/check_all.sh`），1,207 passed、19 skipped、0 failed；ruff、format、mypy 無誤
- 待 Owner 決策：是否做 0.3.1（防護與新版面）；網站本地草稿的處理。最終狀態：Completed with limitations

---

### CA-066 — SPEC MVP 步驟 7–8（本機版）：人工覆核與後端 API

- 日期：2026-12-22；執行者：Claude Code（主 agent，Opus 5.6）；依據：ADR-034 步驟 7–8、ADR-036（Owner「1.A 2.A」）；未委派子代理；未使用 LLM、付費 API 或雲端資源；費用零
- 契約 0.7.0：`MeasureUnit` 新增 month 與 %/degC；replay 來源重建（`*_c070`）並重新釘選，只有版本與雜湊欄位改變
- 覆核規則 `assessment/review.py`：確認讀取、更正數值、判斷聲明、請供應商補件；結果一律由規則引擎重算；結案需全部覆核，改過數值的人不能結案
- 後端：`/spec` 路由，資料存本機檔案（事件只新增、SHA-256 鏈）；僅限本機、預設關閉；拒收真實供應商文件；不寫資料庫
- 頁面接上 API；啟動：`scripts/run_spec_review.sh`
- 結果（SYNTHETIC）：
  - holdout 3（種子 6201／7201，0.2.0）：**誤判合格 7**，同一份文件把鄰近產品欄位的保證值當成目標產品；0.2.1 隱藏該欄後消除
  - holdout 4（種子 6301／6302／7301／7302，0.2.1，凍結後產生、只評一次）：560 份、6,346 項，誤判合格 0、誤判不合格 0、判定正確 77.3 %；117 個不合格項找到 72 個，其餘轉人工
  - 開發集誤判合格 1（同 CA-065 已知項）
- 測試：11 個元件分組平行執行（內容同 `scripts/check_all.sh`），1,181 passed、19 skipped、0 failed；ruff、format、mypy 無誤。瀏覽器實測上傳、更正後重新判定、結案皆通過
- 限制：姓名自行填寫、未驗證身分；雜湊鏈抓不到檔尾被截斷或整份重寫；掃描件未評分；擷取器會漏讀雙語清單（列入 0.3.0）
- 待 Owner 決策：是否做擷取器 0.3.0；網站後端與程式庫資訊。最終狀態：Completed with limitations

---

### CA-065 — SPEC MVP 步驟 6：接上規則引擎；本地頁面設計

- 日期：2026-12-22；執行者：Claude Code（主 agent，Opus 5.6）；依據：ADR-034 步驟 6、ADR-035（Owner「照建議開始做步驟 6，接上規則引擎」「可以先開始設計頁面」）；未委派子代理；未使用 LLM、付費 API 或雲端資源；費用零
- 契約：`EvidenceRef` 新增選填 `section`（0.6.0，相容新增）；JSON Schema 重新產生；replay 來源以相同種子重建（`*_c060`）並重新釘選 SHA-256，逐欄比對只有版本與雜湊欄位改變
- 新增 `spec_compliance/assessment/`：登錄表→DRAFT 要求；供應商數值→量測→規則引擎；不確定一律不送入引擎（不可能 PASS）；檢查合理範圍、測試條件數字、其他產品章節、無法辨識的類別。擷取器 0.2.0 未改動
- CLI：`msa-spec v3-assess`（有誤判合格時 exit 1）、`msa-spec v3-review-export`
- 結果（SYNTHETIC；預期答案由獨立程式計算）：
  - 開發集 438 份：誤判合格 1（擷取器漏看行銷文案的矛盾）、誤判不合格 0、可判定項目判定正確 95.4 %
  - holdout 1（種子 6001／7001，0.1.0）：**誤判合格 12**，都是型錄取到別張產品卡的值；0.1.1 以章節擋下
  - holdout 2（種子 6101／7101／7102，0.1.1，凍結後產生、只評一次）：463 份、5,262 項，誤判合格 0、誤判不合格 4（電池片寬度當成長度）、判定正確 72.1 %；COA 因批號不明多數轉人工
- 頁面：`apps/frontend/spec-review/`（靜態、繁中／英文、沿用 Owner 網站配色）；以 headless Chromium 實際操作 6 份文件，1440 與 390 px 無橫向溢出、無 console 錯誤；未連接上傳、後端或線上網站
- 測試：全回歸（`scripts/check_all.sh` 10 個元件＋spec_compliance 分組執行，於 `cb285cd` 前）1,117 passed、19 skipped、0 failed；之後只改 spec_compliance（0.1.1、匯出、測試），該元件重跑 451 passed、2 skipped，合計 1,128 passed；ruff、format、mypy 無誤
- 限制：合理範圍與類別寫法是假設，未經專家審查；差十倍的誤讀只約 59–74 % 會被範圍檢查抓到；掃描件未在步驟 6 評分；產品卡版面已被查看，不再是未見版面
- 待 Owner 決策：是否新增單位 month 與 %/degC；是否開始步驟 7–8。最終狀態：Completed with limitations

---

### CA-064 — SPEC MVP 步驟 4：standard 檢索評估補完

- 日期：2026-12-22；執行者：Claude Code（主 agent，Opus 5.6）；依據：ADR-034 步驟 4、Owner「已放入VECTORS.NPY, 開始下一步」；接續 CA-063；未委派子代理；未使用 LLM 或付費 API；費用零（向量由 Owner 在 Kaggle 免費 GPU 計算，868.9 秒）
- 向量驗證：420,767,872 bytes、(205453, 1024) float16、文字 SHA-256 與匯出檔一致、模型 revision 相同；與 small 批次共有 45,076 段，抽 5,000 段 cosine 最低 0.99994
- 執行：`msa-spec v3-retrieval --embedder precomputed`（standard，3 workers，約 6 分鐘，可用記憶體最低 2.4 GB）；18 組完成，BM25 6 組與 CA-063 的結果在所有細分完全相同。三份語料共 54 組全部記錄
- 結果（SYNTHETIC，dev；standard、register 查詢、1,024 token 內命中）：明寫數值 章節＋BM25 98.5 %、章節＋BGE-M3 94.4 %、章節＋混合 97.8 %；轉指事實 34.1 %／55.3 %／35.8 %，固定視窗＋BM25 56.5 %。與 small 相比整體 MRR 差最多 0.012。整體 recall@5 仍只有固定視窗＋BM25＋register 過 85 % critical 門檻（88.1 %）
- 測試：本次未改程式碼（CA-063 commit `bf700f5` 後無程式差異），未重跑全回歸；最近一次為 CA-063 的 1,070 passed、19 skip、0 failed
- 限制：只有英文查詢與 dev 語料；檢索尚未接入抽取器
- 待 Owner 決策：是否採用章節切塊＋BM25 建議；是否新增合理範圍檢查；步驟 6–8 的範圍。Commit：本次 `dev/foundation` commit；最終狀態：Completed with limitations

---

### CA-063 — SPEC MVP 步驟 4：檢索評估（部分完成）

- 日期：2026-12-21～22；執行者：Claude Code（主 agent；前段 Opus 5.5，2026-12-22 08:36 UTC 後由 Opus 5.6 接續）；依據：ADR-034 步驟 4、Owner「記錄每一種方法組合的分數」；未委派子代理；未使用 LLM 或付費 API；費用零（BGE-M3 向量由 Owner 在 Kaggle 免費 GPU 計算）
- 實作：`retrieval/spec_v3_eval.py`（切塊 A 列／B 章節／C 固定視窗 × BM25／BGE-M3／RRF × name／register 查詢；hit@k、recall@k、MRR、512／1,024／2,048 token 閱讀量內命中）；CLI `v3-retrieval`、`v3-retrieval-export`；`scripts/kaggle_bge_m3_embed.py`；評估工具 0.1.1 修正短數值誤配長數字（整體 hit／recall／MRR 變動最多 0.0014）
- 結果（SYNTHETIC，dev）：small（150 份、1,906 事實）與 DOCX／CSV 雙胞胎（190 份、2,183 事實）各 18 組完成；standard（650 份、8,196 事實）只有 BM25 6 組。明寫數值的事實以章節切塊＋BM25 在 1,024 token 內命中 99.2 %（small）／98.5 %（standard）；轉指事實任何組合最高約 58 %。整體 recall@5 只有固定視窗＋BM25＋register 過 85 % critical 門檻（87.6 %／88.1 %）。報告 `docs/validation/SPEC_RETRIEVAL_V3_SYNTHETIC.md`、完整分數 `SPEC_RETRIEVAL_V3_RESULTS.json`
- standard 的 BM25 以 hashing stub 執行；已驗證 small 上 stub 與 BGE-M3 的 BM25 六組在所有細分完全相同；stub 的 dense／hybrid 已捨棄、不列入報告
- 中斷紀錄：2026-12-22 08:34 UTC 前一個 session 中止。VS Code 紀錄顯示視窗端主動要求關閉，extension host 以 code 0 結束，容器未重開機，Git 無損壞、無檔案遺失。Owner 當時表示已上傳 standard 的兩個向量檔，但容器內找不到；視窗關閉的觸發原因未能確定
- 測試：11 個元件以 `scripts/check_all.sh <component>` 並行執行（spec_compliance 以相同指令分組執行）：1,070 passed、19 skip（18 個選用本機 DB＋1 個掃描模組）、0 failed
- 未完成：standard 的 dense／hybrid 12 組，缺 `vectors.npy`（420,767,872 bytes）與 `vectors_meta.json`。限制：只有英文查詢、只有 dev、130 筆雙胞胎事實無法標註
- Commit：`9a0249e`（工具）＋本次 `dev/foundation` commit；最終狀態：Partially Completed

---

### CA-062 — SPEC MVP 步驟 3：抽取器 0.2.0 與新 holdout

- 日期：2026-12-21；執行者：Claude Code（主 agent，Opus 5.5）；依據：Owner「做1 2 3」（項目 2）、「開始做，直到需要我授權的步驟」、「記錄每一種方法組合的分數」；ADR-034 步驟 3；未委派子代理；未使用 LLM 或付費 API；費用零
- 實作：`v3/lots.py`（多批號證明書：找出批號（表頭欄位、批號欄、批號列、批號區塊），沒有交貨批號 → 全部 NEEDS_REVIEW `MULTI_LOT`；`Query.lot` 或文件內交貨標記（delivered／shipped／交货，或符號＋圖例）可選定批號；買方批號不在證明書 → `LOT_MISMATCH`）；`v3/layouts.py`（產品卡片、並排產品表；OCR 層只標記待審）；`extract.py`（引用本文件附錄時進入附錄找值、散文分句、OCR 散文否決）；`values.py`（at least／does not exceed／or more 等比較詞）；`reader.py`（CSV「Lot …」表頭）；版本 `spec-v3-extract-0.2.0`
- 開發紀律：只用 dev、regression、dev OCR（3.1.0）與 12 個手作範例（`tests/test_v3_handmade.py`）；未開啟 holdout 文件。原始碼雜湊 `4388a994…` 凍結並先 commit（`6fed82a`），之後才產生新 holdout。限制：舊 holdout 的家族名稱與彙總弱點事先已知；建立 splits 程式時曾印出一筆已用過的舊 holdout 雙胞胎的 metadata（版面與干擾標籤）
- 新資料（git-ignored）：small holdout s4001（150 份）、standard holdout s4001（650）、challenge holdout s5001（30）、格式雙胞胎（190）、掃描雙胞胎（120；OCR 數值完整 light 90.6%、heavy 84.0%）；定位驗證全部 0 缺漏、鏈 0 未解。`splits.py` 增加 `holdout_formats`，寫出 `docs/data/spec_v3_2_benchmark_splits_v3.json` v3.0.0（regression 39 與 v2.0.0 相同、fixed holdout 159、challenge 30、OCR 114、formats 190）
- 結果（SYNTHETIC，0.1.0 → 0.2.0，同一份新 holdout，各評一次）：錯誤數值 small holdout 33→4、standard 部分 4→0、challenge 5→2、格式雙胞胎 67→2、OCR 文字層 30→28；value precision 97.2%→99.6%。COA-MULTILOT 全部改為拒答（value 48.3%→0%，holdout 的交貨批號標示方式不在規則內）；DS-PROSE 雙胞胎 36.1%→92.8%、PDF 62.6%→65.1%（錯誤 2→4）；BOM-ANNEX、CAT-CARDS 不變；PDF 未見版面 value 71.3%→67.8%。已見版面與所有 dev 集持平或改善（dev OCR 錯誤 24→17）。24 組結果存於 `docs/validation/SPEC_EXTRACTOR_0_2_0_RESULTS.json`，報告 `docs/validation/SPEC_EXTRACTOR_0_2_0_SYNTHETIC.md`
- 測試：`uv run pytest -q tests/test_v3_handmade.py` 12 passed（開發中曾因預期值寫成 "92.0"（正規化後為 "92"）及附錄鍵未經 skeleton 而失敗，已修正）；spec_compliance 386 passed、2 skipped
- 全回歸：`MSA_LLM_KILL_SWITCH=1 scripts/check_all.sh` 1,063 passed、19 skip（18 個選用本機 DB＋1 個掃描模組）、0 failed（11 components）
- 限制：PDF 未見版面的強化目標大致未達成（只有安全性目標達成）；`Query.lot` 未在 benchmark 中被使用（真值沒有交貨批號欄位）；全部 SYNTHETIC
- 待 Owner 決策：是否讓 holdout 版面家族轉為開發用（可看產生器範本）並另建新家族當下一個 holdout；網站上傳流程是否請使用者輸入交貨批號。Commit：`6fed82a`＋本次 `dev/foundation` commit；最終狀態：Completed with limitations

---

### CA-061 — SPEC MVP 步驟 1–2：DOCX／CSV 與原物料偵測

- 日期：2026-12-21；執行者：Claude Code（主 agent，Opus 5.5）；依據：Owner「做1 2 3, 授權新增」（授權新增 python-docx）、「核准目前MVP的定義」（記為 ADR-034，PROJECT_SCOPE §5.4）；未委派子代理；未使用 LLM、OCR 引擎或付費 API；費用零
- 實作：`spec_v3/formats.py`（DOCX／CSV 格式雙胞胎：由來源 manifest 種子重建 IR，先比對來源 SHA-256 才輸出；CSV 依難度用 cp950／UTF-8 BOM／UTF-8）與 CLI `corpus-v3-formats`；`anchors.py` 非 PDF 引用改用 cells；驗證腳本支援 DOCX／CSV；`spec_compliance/v3/reader.py` 新增 `read_docx`、`read_csv`（☒／☐ 轉為 ■／□）；`score.py` 支援 `P12`／`T3.R5`／`R7` 定位；`v3/material.py` 原物料偵測（別名共用權重、標題中材料名稱、多材料判定）與 `MaterialSelection`（PROPOSED→CONFIRMED／OVERRIDDEN，具名使用者、時間順序、只能選已登錄材料）；CLI `msa-spec v3-material`；兩個 components 新增 `python-docx>=1.1,<2`（MIT，連帶 lxml）
- 發現並修正：安裝 lxml 後 openpyxl 會改用 lxml 寫 XML，造成 XLSX 位元組改變（重建比對有 5 份不符）；`synthetic_data/__init__.py` 預設 `OPENPYXL_LXML=False`，既有 XLSX 恢復位元組一致
- 產出（git-ignored）：`spec-corpus-v3-small-formats-3.2.0`、`spec-corpus-v3-small-holdout-formats-3.2.0`（各 190 份：DOCX 130、CSV 60；cp950 2、UTF-8 BOM 38、UTF-8 20）；定位驗證 dev 2,423／5,769／131 鏈、holdout 2,356／5,477／67 鏈，0 缺漏
- 結果（SYNTHETIC）：dev 雙胞胎抽取 DOCX 數值 99.4%、CSV 96.8%、精確度 99.6%（CSV 讀取器在 dev 上調整）；PDF／XLSX 結果不變。原物料偵測只在 dev 調整，凍結後各 holdout 評一次：所有數位文件（small、formats、standard、challenge holdout）全部正確；holdout OCR 文字層 60 份中 50 正確、8 錯、2 未提出；純影像一律請使用者選擇。holdout 雙胞胎未做抽取評分（留給 0.2.0＋splits v3.0.0）
- 測試：`tests/test_spec_v3_formats.py` 8 passed；`tests/test_v3_formats_material.py` 11 passed（其中 1 個第一次因測試讀錯報表欄位失敗，修正測試後通過）；`MSA_LLM_KILL_SWITCH=1 scripts/check_all.sh` 結果見下行
- 全回歸：`MSA_LLM_KILL_SWITCH=1 scripts/check_all.sh` 1,051 passed、19 skip（18 個選用本機 DB＋1 個掃描模組）、0 failed（11 components）；第一次執行因依賴 synthetic-data 的 5 個 components lock 檔未更新而在 eta_prediction 失敗，`uv lock` 後重跑通過
- 限制：python-docx 產生的 Word 比真實文件簡單；CSV 標題判斷為啟發式；OCR 文字層的多材料 BOM 常漏一種材料；全部 SYNTHETIC
- 待 Owner 決策：無（步驟 5、9–13 開始前另行詢問）；Commit：本次 `dev/foundation` commit；最終狀態：Completed with limitations

---

### CA-060 — SPEC 語料 v3 Phase D：CTQ 規則式抽取基線

- 日期：2026-12-20～21；執行者：Claude Code（主 agent，Opus 5.5）；依據：Owner「開始v3.2以及phase d」、ADR-031／032／033；未委派子代理；未使用 LLM、未呼叫 OCR 引擎；費用零
- 實作：`modules/spec_compliance/src/spec_compliance/v3/`（`reader.py` 版面讀取、章節與表號、OCR 文字層偵測與雙語列合併；`values.py` 比較符號與限值解析；`register.py` 依路徑讀 CTQ 登錄；`extract.py` 狀態／數值／引用／轉指鏈、拒答規則；`score.py`、`benchmark.py` 評分與分項）；CLI `msa-spec v3-benchmark`；測試 `tests/test_v3_extract.py` 24 個；splits v2.0.0 `docs/data/spec_v3_2_benchmark_splits.json`（文件選取與 v1.0.0 相同，v1.0.0 未改）；holdout 掃描 3.2.0（120 份，數值完整 heavy 83.6%／light 84.5%）
- 開發（僅 dev、挑戰 dev、回歸集）：small dev 狀態 99.4%、數值 99.2%、錯誤數值 3、轉指鏈召回 94.1%、頁碼 100%、章節 100%、錨點 96.2%；standard dev 99.2%／98.6%／19；回歸集 small 99.7%／100%／1、challenge 98.2%／98.0%／0；dev 掃描 3.1.0 OCR 文字層數值 27.8%（精確度 85.2%），純影像 100% NEEDS_REVIEW
- Holdout（抽取器原始碼雜湊 `941bc026…` 凍結後各評一次）：固定 holdout small 部分 狀態 91.3%、數值 83.3%、錯誤數值 45（見過版面 97.7%／1；未見版面 69.5%／44，其中 COA-MULTILOT 42：未辨識交貨批號）；standard 部分 98.5%／2；holdout 挑戰 80.9%／4（未見 76.1%）；holdout OCR 文字層 數值 25.2%、精確度 84.6%、錯誤 24，純影像 100% NEEDS_REVIEW。OCR 集第一次執行因掃描語料無登錄檔副本、在評分前失敗，以 `--register` 重跑一次（抽取器未改）；CLI 改為明確報錯
- 測試：`MSA_LLM_KILL_SWITCH=1 scripts/check_all.sh` 1,032 passed、19 skip（18 個選用本機 DB＋1 個掃描模組）、0 failed（11 components）
- 限制：全部 SYNTHETIC；規則式對未見版面泛化差；多批號 COA 會讀錯批號（最主要安全缺口）；OCR 文字層只能取回約四分之一數值；3.2.0 dev 掃描版未重建；holdout 錯誤未逐文件診斷，任何修正須以新版抽取器配新 splits 版本評分
- Owner 方向（2026-12-21，尚未施工）：SPEC 判讀將成為 Owner 既有 GCP 網站的一項功能；上傳 PDF／Word／Excel／CSV，系統偵測原物料、使用者確認或改選；部署與雲端資源仍受授權閘門
- 待 Owner 決策：下一版範圍（多批號防護、未見版面、RAG 比較）；Commit：本次 `dev/foundation` commit；最終狀態：Completed with limitations

---

### CA-059 — SPEC 語料 v3.2：章節路徑、錨點與轉指鏈真值

- 日期：2026-12-20；執行者：Claude Code（主 agent，Opus 5.5）；依據：Owner「開始v3.2以及phase d」、ADR-032 (2)–(3)、「OCR 選 1，章節引用照建議順序，也要記錄轉指鏈」；未委派子代理；未使用 LLM
- 實作：新增 `spec_v3/anchors.py`（排版後依文件順序以標題堆疊建立 `Fact.locations`：章節路徑＋錨點 table_row／clause／note／checklist／paragraph／drawing；`Fact.references`：POINTER（含 `points_to`）、SUPERSEDED、CONTEXT、AMENDS）；`ir.py` 新增欄位；`render_pdf.py`／`render_xlsx.py` 記錄每個區塊與表格列的頁碼／儲存格（不改輸出）；`genres.py`、`layouts.py`、`bom.py` 標記指向列；`build.py`／`challenge.py` 呼叫 annotate 並在 manifest 記錄 `reference_roles`；`CORPUS_VERSION = "3.2.0"`、`SPLITS_VERSION = "2.0.0"`；驗證腳本新增結構檢查（章節標題、錨點、表號、引用文字）與轉指鏈逐跳解析
- 修正產生器缺陷（Phase D 開發時發現）：CAT-MATRIX、DS-COLUMNS 會在標準單位欄（mm）下寫出替代單位數值（µm）；改為數值格自帶單位（不改亂數序列）。受影響：small dev 2 份、small holdout 1 份、standard dev 10 份、standard holdout 8 份，真值不變；修正前 3.2.0 與 3.1.0 渲染位元組完全相同（150／150、150／150、30／30、30／30）
- 產出（git-ignored）：`spec-corpus-v3-{small,small-holdout,standard,standard-holdout,challenge-dev,challenge-holdout}-3.2.0`。驗證：small dev 定位 1,988／結構 5,003／0 缺漏、轉指鏈 131 全解析；small holdout 1,945／4,795／67；standard dev 8,555／21,536／578；standard holdout 8,437／20,883／354；challenge dev 264／576／14；challenge holdout 284／522／0；無 `unplaced` 事實
- 測試：`tests/test_spec_v3_anchors.py` 7 passed；synthetic-data（掃描 extra 使用中，未 sync，直接執行 ruff／format／mypy／pytest）177 passed；其餘 10 個 components `MSA_LLM_KILL_SWITCH=1 scripts/check_all.sh <components>` 862 passed、18 skip（選用本機 DB 等）、0 failed。未對 synthetic-data 執行 `check_all.sh`，原因：其 `uv sync --locked` 會移除掃描 extra，中斷進行中的 holdout 掃描
- 限制：small dev 3.2.0 掃描版第一次執行中途失敗（推測與 benchmark 同時執行造成記憶體不足），重跑已停止以讓 holdout 掃描使用 CPU，OCR 開發暫用 3.1.0 dev 掃描版；holdout 掃描 3.2.0 與 splits v2.0.0 尚未完成（列入 CA-060）；全部為 SYNTHETIC／DRAFT_SYNTHETIC_NOT_APPROVED
- 費用：零；待 Owner 決策：無；Commit：本次 `dev/foundation` commit；最終狀態：Completed with limitations

---

### CA-058 — SPEC 語料 v3.1 覆蓋率稽核、挑戰批次與固定測試集

- 日期：2026-12-20；執行者：Claude Code（主 agent，Opus 5.5）；依據：Owner 貼上的任務「Synthetic SPEC Dataset Coverage Audit & Incremental Expansion」，以及「如果你覺得沒有特別需要授權的部分就可以在REVIEW並規畫完後直接開始執行」（記為 ADR-033）；未委派子代理；未使用 LLM
- Phase A–D（唯讀）：以確定性腳本統計六個語料的實際內容（非依產生器能力推論），報告 `tmp/SPEC_SYNTHETIC_COVERAGE_AUDIT.md`（本機、git-ignored）。發現：dev 與 holdout 有 11 份（standard 50 份）位元組完全相同的文件（圖面與一份修訂通知，不受世界種子影響），doc id 全部重複；PLACEHOLDER 僅 1 個事實；無缺單位、無「引用不存在附件」；DELEGATED 中 440／451 來自 BOM 統括句；XLSX 5 份且只有兩種狀態；沒有掃描版 holdout；驗證腳本不檢查 PLACEHOLDER
- Phase E：新增 `spec_v3/challenge.py`（以既有版面建構器產生文件，再對 IR 中選定數值格做三種轉換：範本未填、引用不存在附件、移除單位；狀態語意不變）與 CLI `corpus-v3-challenge`；`spec_v3/splits.py` 與 CLI `corpus-v3-splits`（純函式選取、排除與 dev 相同雜湊的文件、釘住來源 manifest 雜湊）；`scripts/verify_spec_corpus_v3_locators.py` 改為也檢查 PLACEHOLDER；修正潛在 bug：datasheet 典型值欄位單位與單位欄不一致（只在兩者不同時改寫、不改變亂數序列）。產出（git-ignored）：challenge dev（seed 2001，30 份，XLSX 10）、challenge holdout（seed 3001，30 份，25 份為未見版面）、small holdout 掃描版（scan seed 1001）、standard dev／holdout 正式保存。釘住名單 `docs/data/spec_v3_benchmark_splits.json`
- 結果：挑戰事實 dev PLACEHOLDER 30／缺附件 41／缺單位 32；holdout 49／50／30。回歸集 39 份；固定 holdout 158 份（139 base＋11 補足＋8 CONFLICT）＋挑戰 30 份；排除 dev 相同文件 11 份。定位驗證：small dev 1,988／0、small holdout 1,945／0、standard dev 8,555／0、standard holdout 8,437／0、challenge dev 264／0、challenge holdout 284／0。holdout 掃描版：60 份來源→120 份、每版 854 頁、耗時 46 分鐘；數值完整 heavy 83.6%（635）／light 84.5%（271）；固定 holdout 內 110 份 OCR 雙胞胎：84.0%（898），見過版面 85.9%、未見版面 82.5%
- 保存驗證：既有 small dev、small holdout、small scan 3.1.0、3.0.0 fixtures 與公開基準的檔案樹雜湊在本次前後相同；以修正後程式重建 small dev、small holdout、standard holdout 的 manifest 與既有版本位元組相同；standard dev 只有 `V3-AF-DS-07-S01` 一份 PDF 不同（真值相同），standard 語料改以修正後版本保存
- 驗證：`uv run pytest -q tests/test_spec_v3_challenge.py` 8 passed；`uv sync --locked --extra scan` 後 synthetic-data 170 passed；`MSA_LLM_KILL_SWITCH=1 scripts/check_all.sh` 1,001 passed、19 skip（18 個選用本機 DB＋1 個掃描模組）、0 failed（11 components）；公開基準檔案雜湊不變；ruff、mypy 通過
- 限制：挑戰批次刻意高密度，不代表真實頻率；轉換只作用於表格格與點線引導行，不含散文；未涵蓋繁中單語文件、整份改版取代鏈、模糊化掃描、OCR 單位損壞指標；全部為 SYNTHETIC／DRAFT_SYNTHETIC_NOT_APPROVED
- 費用：零；待 Owner 決策：無；Commit：本次 `dev/foundation` commit；最終狀態：Completed with limitations

---

### CA-057 — CA-029 收集器修正（停止原因、錯過輪次紀錄）

- 日期：2026-12-20；執行者：Claude Code（主 agent，Opus 5.5）；依據：Owner 回覆「排入，v3.1 commit 後修正 CA-029 的兩個缺陷」；未委派子代理；僅離線，未發出任何網路請求，未重啟蒐集
- 修改：`services/logistics-collector/src/logistics_collector/pilot.py`：正常結束（到期、請求上限、輪次上限）寫入 `stopped_reason`、`final_status`（DONE／STOPPED）與 `stopped_at`，之後再執行仍回 DONE；排定輪次延遲超過 15 分鐘或到期前未執行，於 `schedule_events` 記錄 `ROUND_MISSED`（`due_at`、`detected_at`、`late_seconds`、`outcome` 為 RUN_LATE／NOT_RUN_BEFORE_DEADLINE）；舊 manifest 無 `final_status` 時維持原意（STOPPED）。`tests/test_pilot.py` 新增 7 項測試。更新階段文件 14、README 索引、`docs/validation/TWPORT_BOUNDED_OBSERVATION_CA029.md`（後續修正段落）、HANDOFF
- 根因分析（推論，未驗證）：最後一輪到期時未達任何上限，唯一會跳過到期輪次而結束的路徑是到期後才醒來，最可能是主機休眠期間程序未執行；修正讓此類缺口可稽核，但無法讓主機保持喚醒
- 驗證：`cd services/logistics-collector && uv run pytest -q tests` 103 passed、2 skip（選用本機 DB）；ruff、mypy 通過；`MSA_LLM_KILL_SWITCH=1 scripts/check_all.sh` 993 passed、19 skip（18 個選用本機 DB＋1 個掃描模組）、0 failed（11 components）；確認 `data/public/twport_pilot/manifest.json` 未被修改（mtime 仍為 2026-12-18T17:45:51Z）
- 費用：零；待 Owner 決策：無；保留審查日 2027-01-18 不變；Commit：`27acff2`；最終狀態：Completed

---

### CA-056 — SPEC 語料 v3.1（版面家族、模組 BOM、CTQ 分散、頁數分布、多樣性指標、holdout）

- 日期：2026-12-20；執行者：Claude Code（主 agent，Opus 5.5）；依據：Owner 抽樣 v3.0 後回覆「1. a, 2. a」（記為 ADR-031），以及討論後對 Phase D 的回覆「OCR 選 1，章節引用照建議順序，也要記錄轉指鏈」（記為 ADR-032）；未委派子代理
- 完成：新增 `spec_v3/layouts.py`（30 個版面家族，6 個 holdout）、`bom.py`（模組 BOM，一份文件涵蓋五種材料）、`clauses.py`（干擾數字條款庫，含編號子節）、`sections.py`（頁數配置、封面，拆出以避免循環 import）、`diversity.py`（結構簽章、5-gram 近重複、事實分散、頁數分布）；修改 `genres.py`（散置條款、表格附註）、`build.py`（split、layout 紀錄、manifest 多樣性）、`ir.py`、`render_pdf.py`（圖面尺寸表；中文換行不拆英數字串；欄寬下限）、`cli.py`（`--split`、`--seed` 預設 dev 1／holdout 1001）；CORPUS_VERSION 3.1.0；測試 `tests/test_spec_v3_layouts.py`（13）並更新 `test_spec_v3_corpus.py`；`DECISION_LOG.md` ADR-031、ADR-032；驗證報告 `docs/validation/SPEC_CORPUS_V3_1_SYNTHETIC.md`（新）與 `SPEC_CORPUS_V3_SCAN_SYNTHETIC.md`（3.1.0 結果，3.0.0 留作歷史）；更新階段文件 26、README 索引、元件 README、HANDOFF
- 結果（small dev，seed 1）：150 份、1,478 頁、最長 47 頁；頁數分布 1 頁 29.0%／2–9 頁 32.4%／10–39 頁 33.8%／40+ 4.8%（v3.0：44／40／16／0%）；結構簽章 102；近重複 2.7%；長文件事實分布於 ≥3 頁 42.9%（v3.0：0%）；首個事實位置中位數 0.327（v3.0：0.717）。holdout（seed 1001，60 份為未見版面）：1,444 頁、簽章 97。standard（各 650 份）：dev 6,989 頁、holdout 6,767 頁，最長 47 頁，近重複約 10%（主要是圖面 83%）
- 定位驗證：small dev 1,987／0 缺漏、small holdout 1,941／0、standard dev 8,548／0、standard holdout 8,422／0。首次 standard 驗證發現 2 處表格內數值被斷行（中文窄欄 `93`／`.5%`；欄寬剛好一字寬因浮點誤差斷成 `10^1`／`5`），修正渲染器後四組全部重建重驗
- 掃描版（3.1.0，dev）：60 份來源→120 份（純影像、OCR 文字層各 60），每版 764 頁；OCR 頁面相似度 heavy 0.874／light 0.912；CTQ 數值完整 heavy 89.3%（646）／light 80.0%（80）；耗時 33 分鐘；本地 522 MB（git-ignored）
- 驗證：`MSA_LLM_KILL_SWITCH=1 scripts/check_all.sh`（不含 extra，同 CI）986 passed、19 skip（18 個選用本機 DB＋1 個掃描模組）、0 failed（11 components）；`uv sync --locked --extra scan` 後 synthetic-data 162 passed；ruff、ruff format --check、mypy 通過；跨程序（不同 PYTHONHASHSEED）重建 manifest 相同
- 限制：版面仍由模板產生（30 個家族）；DELEGATED 比例因 BOM 統括轉指而升高（26→451）；XLSX 降為 5 份；干擾條款來自約 45 個模板；圖面重複度高；全部為 SYNTHETIC／DRAFT_SYNTHETIC_NOT_APPROVED，不得稱為專家審閱；holdout 不可用於開發
- 費用：未呼叫付費 API、未啟用雲端資源，費用零；待 Owner 決策：無（ADR-032 已決定 v3.2→Phase D 順序；`EvidenceRef` 加章節欄位屆時須審查契約）；Commit：`cbfd009`；最終狀態：Completed with limitations

---

### CA-055 — SPEC 語料 v3 Phase C（掃描化：Augraphy 降質＋Tesseract OCR）

- 日期：2026-12-20；執行者：Claude Code（主 agent，Opus 5.5）；依據：Owner 回覆「phase c: 1. a … 3.,ok」及「用 Tesseract，開始做 phase c」（記為 ADR-030）；未委派子代理
- 安裝（已核准）：系統套件 `tesseract-ocr` 5.5.0 與 `eng`、`chi_sim`、`chi_tra` 語言包（Apache-2.0）；`packages/synthetic-data` 選用 extra `scan`：augraphy 8.2.6（MIT）、pytesseract 0.3.13（Apache-2.0）、pypdfium2 5.15.2（BSD-3/Apache-2.0；repo 中 spec_compliance 已間接使用）。augraphy 連帶安裝 opencv-python（Apache-2.0）、scikit-image、scikit-learn、scipy、numba、matplotlib 等（BSD/類 BSD 授權），已逐一檢查授權欄位
- 完成：`spec_v3/scan.py`；CLI `msa-synthetic corpus-v3-scan`；測試 `tests/test_spec_v3_scan.py`（8，缺套件或 Tesseract 時 skip）；`DECISION_LOG.md` ADR-030；驗證報告 `docs/validation/SPEC_CORPUS_V3_SCAN_SYNTHETIC.md`；更新階段文件 26、README 索引、元件 README、HANDOFF
- 結果：50 份來源（hard 全部＋realistic 20%）→ 100 份掃描文件（純影像、OCR 文字層各 50），每版 290 頁；OCR 頁面相似度 heavy 0.838／light 0.915；CTQ 數值經 OCR 仍完整 heavy 86.6%（306）／light 86.8%（53）；子集重跑 byte-identical 且與完整產出一致
- 證據與限制：SYNTHETIC；降質與 OCR 錯誤為模擬（錯誤由 Tesseract 實際產生，非人工注入），不代表真實掃描準確度；byte 一致需相同工具版本；CI 與 `check_all.sh` 不安裝 extra，掃描測試須另行 `uv sync --extra scan` 後執行
- 驗證：`uv sync --extra scan && uv run pytest -q tests/test_spec_v3_scan.py` 8 passed；`uv sync --locked --extra scan` 後 synthetic-data 149 passed、mypy 通過；Augraphy 會在工作目錄寫入 `augraphy_cache/`，已改為在暫存目錄執行並刪除殘留（30 張合成頁面圖，未提交），修正後子集重跑與完整產出 byte-identical；`MSA_LLM_KILL_SWITCH=1 scripts/check_all.sh`（不含 extra，同 CI）973 passed、19 skip（18 個選用本機 DB＋1 個掃描模組）、0 failed（11 components）；依賴 synthetic-data 的 5 個元件 `uv.lock` 僅更新 extra 中繼資料（無版本變動）
- 費用：未呼叫付費 API、未啟用雲端資源，費用零；安裝的是本機開源套件；待 Owner 決策：無；Commit：`6268f03`；最終狀態：Completed with limitations

---

### CA-054 — SPEC 語料 v3 Phase B（世界模型＋九種文件類型＋干擾＋真值，`small`）

- 日期：2026-12-19；執行者：Claude Code（主 agent，Opus 5.5）；依據：Owner 回覆 CA-052 §7 第 2 題 a（9 種文件類型、1–60 頁、先 `small` 後 `standard`）；未委派子代理
- 完成：`packages/synthetic-data/src/synthetic_data/spec_v3/` 新增 `world.py`、`ir.py`、`phrasing.py`、`genres.py`、`render_pdf.py`、`render_xlsx.py`、`build.py`；CLI `msa-synthetic corpus-v3`；`scripts/verify_spec_corpus_v3_locators.py`；測試 `tests/test_spec_v3_corpus.py`（15）；驗證報告 `docs/validation/SPEC_CORPUS_V3_SMALL_SYNTHETIC.md`；更新階段文件 26、README 索引、元件 README、HANDOFF
- 結果：`small`（seed 1）135 份文件（PDF 125、XLSX 10）、609 頁（每份 1–30 頁）、1,539 個 CTQ 真值（STATED 946、NOT_STATED 557、DELEGATED 26、CONFLICT 7、PLACEHOLDER 3）、41 種干擾標記；定位檢查 1,034 項 0 缺漏；同 seed 全檔 sha256 一致；`standard` 試建 585 份、1–46 頁，定位檢查 4,433 項 0 缺漏
- 證據與限制：SYNTHETIC，非專家審查；僅數位文字層（掃描/OCR 為 Phase C，需先核准套件與授權）；干擾比例為設計假設；`standard` 最長 46 頁，未達核准上限 60；部分干擾在 `small` 中稀少；v1/v2 程式未修改（僅 CLI 新增子命令）
- 驗證：`cd packages/synthetic-data && uv run pytest -q` 141 passed；ruff、mypy 通過；`MSA_LLM_KILL_SWITCH=1 scripts/check_all.sh` 973 passed、18 個選用本機 DB skip、0 failed（11 components）
- 費用：未呼叫付費 API、未啟用雲端資源、未新增相依套件，費用零；待 Owner 決策：Phase C 套件與授權清單（下一步提出）；Commit：`e03c933`；最終狀態：Completed with limitations

---

### CA-053 — SPEC 語料 v3 Phase A（CTQ 登錄）＋ Phase E（公開文件基準 ledger）

- 日期：2026-12-19；執行者：Claude Code（主 agent，Opus 5.5）；依據：Owner 回覆 CA-052 研究 §7「1. a, 2 a, 3.a, 4. a, 5. 如果無法讀取也沒關係，你可以去自行找其他更相關的spec文件」；未委派子代理開發
- 完成：`packages/synthetic-data/src/synthetic_data/spec_v3/`（`ctq_register.json` 五類材料 58 個 CTQ、`ctq.py` 載入與 fail-closed 驗證）；`docs/data/public_spec_document_ledger.json`（22 份公開 PDF：URL、存取日、sha256、頁數、文字層、條款狀態、觀察到的干擾）；本機 git-ignored `data/public/spec_documents/`；測試 `tests/test_spec_v3_ctq.py`（6）；階段文件 `docs/development/26_SPEC_CORPUS_V3_P3.md`
- 證據與限制：CTQ 買方限值為 SYNTHETIC 假設，公開錨點僅為 PUBLIC_PROXY 範圍依據；ledger 標註為 agent 標註，非專家審查；多數文件再利用條款未驗證，PDF 不提交；鋁框以 MIL-A-8625F、Hydro 6063 等代理文件
- 驗證：`cd packages/synthetic-data && uv run pytest -q tests/test_spec_v3_ctq.py` 6 passed；`MSA_LLM_KILL_SWITCH=1 scripts/check_all.sh` 958 passed、18 個選用本機 DB skip、0 failed（11 components）
- 費用：未呼叫付費 API、未啟用雲端資源，費用零；待 Owner 決策：無（Phase C 套件與授權清單將於進入 C 前提出）；Commit：`ec4477b`；最終狀態：Completed with limitations

---

### CA-052 — 擬真 SPEC 語料研究（格式多樣性與關鍵指標）

- 日期：2026-12-19；執行者：Claude Code（主 agent，Opus 5.5）；依據：Owner 指示「先作完整的研究再決定下一步」，認為現有合成資料過於制式；僅研究，未修改程式；使用 web-fetch 子代理作為抓取工具（唯讀，未改檔），未委派開發工作
- 完成：`docs/research/REALISTIC_SPEC_CORPUS_RESEARCH.md`。分析 12 份公開文件（供應商 datasheet、型錄、品質規格書、買方採購規格與品質計畫、VDE 框架規格、MIL 規格與修訂、台灣模組技術規範、公用事業材料規範、EPRI 規格指引），歸納七個難度軸（文件類型與權威、長度與位置、版面、文字層品質、需求表達、間接引用與變更、文件本身缺陷），並提出五類材料的 CTQ 候選、v3 語料計畫（CTQ 登錄、世界模型、≥9 種文件類型、可開關干擾庫、分級規模、CTQ 層級評分、真實文件對照）與分期閘門
- 證據與限制：外部文件皆 PUBLIC_PROXY，僅作結構參考；PDF 只下載到暫存區分析，未提交；Owner 提供的 NY DPS 連結三種 URL 皆回傳伺服器例外頁，無法取得，未納入分析；標準全文（GB/T、T/CPIA、IEC、CNS）付費未讀
- 驗證：純研究，未執行程式測試（未修改程式碼）
- 費用：未呼叫付費 API、未啟用雲端資源，費用零；待 Owner 決策：研究文件 §7 五題（CTQ 登錄框架、Phase B 規模、降質庫與 OCR 引擎、本機保存公開文件、提供 NY DPS PDF）；Commit：`84d4b8b`；最終狀態：Completed（研究）

---

### CA-051 — v2 SPEC parser 與連結 COA benchmark

- 日期：2026-12-19；執行者：Claude Code（主 agent，Opus 5.5）；依據：`PROJECT_SCOPE.md` §5、`docs/development/24_ENTERPRISE_SYNTHETIC_SPECS_P3.md` §6、`HANDOFF.md` 候選任務卡；Owner 本次指示「實作v2 SPEC parser／COA benchmark」並對四項授權問題回覆「1.a 2.a 3.a 4.a」；未委派 subagent
- Owner 決策：1A v2 control-plan 結構為 `spec_compliance` 模組內版本化資料形狀，benchmark 評估後才考慮升為共享契約；共享契約僅加法變更 `MeasureUnit`（`N/cm`、`deg`、`mm2`），domain contracts 0.4.0→0.5.0。2A 非數值列須方法 ID／版次相符、圖面版次相符（需圖面時）、profile 適用、證據引用存在且 COA 明示 CONFORMS 才 PASS；任一缺口 UNKNOWN／NEEDS_REVIEW；需未提供受控文件之列（visual atlas、model table、master sample）一律 NEEDS_REVIEW；INFORMATIONAL 永不 PASS；QA 保有最終權限。3A 每 profile 24 份 COA（共 168，半數乾淨），混合 v1 與 v2 型缺陷。4A SPEC／COA 皆由 PDF＋XLSX 端到端解析，truth-SPEC 與 parsed-SPEC 模式分開量測，v1 benchmark 保持可重現
- 執行前 Git 狀態：`dev/foundation`，HEAD `9860994`，與 origin 同步，工作樹乾淨
- 完成：authored 結構真值 `enterprise_spec_v2_structure.json`（82 控制列→85 結構化需求：NUMERIC 50、ATTESTATION 17、INFORMATIONAL 14、HOLD 3、CATEGORICAL 1）；`msa-synthetic coa-v2` 產生 specs、168 份 COA（PDF／XLSX 交錯）、`truth/`、含全部 SHA-256 的 manifest；`spec_compliance/v2`：SPEC／COA 讀取器（PDF 表格與 XLSX）、需求文字直譯器、文件閘門＋逐列評估（數值列走既有 `rules.check_requirement`）、三模式 benchmark 與 `msa-spec benchmark-v2`；因共享 schema 版本變更，replay artifact 重建並重新 pin（逐欄比對僅 38 個 `schema_version` 與來源雜湊改變，數值不變）；本機重建 `data/synthetic/replay_source_20261218/`、`replay_decision_20260301T1741/`（舊 0.4.0 版移至暫存區）並新增 `data/synthetic/spec-v2-coa-2.0.0/`（皆 git-ignored）
- 新增檔案：`packages/synthetic-data/src/synthetic_data/enterprise_spec_v2_structure.json`、`enterprise_coa_v2.py`、`packages/synthetic-data/tests/test_enterprise_coa_v2.py`、`modules/spec_compliance/src/spec_compliance/v2/`（`__init__.py`、`model.py`、`readers.py`、`interpret.py`、`evaluate.py`、`benchmark.py`）、`modules/spec_compliance/tests/test_v2.py`、`docs/development/25_SPEC_V2_COA_BENCHMARK_P3.md`、`docs/validation/SPEC_V2_COA_BENCHMARK_SYNTHETIC.md`
- 修改檔案：`packages/domain-contracts/src/domain_contracts/spec.py`、`base.py`、`schemas/*.schema.json`（26）、`modules/spec_compliance/src/spec_compliance/units.py`、`cli.py`、`README.md`、`packages/synthetic-data/src/synthetic_data/cli.py`、`README.md`、`apps/backend/src/msa_backend/replay.py`、`replay_artifact.json`、`docs/validation/REPLAY_V2_COHERENCE_P9.md`、`docs/data/ENTERPRISE_SYNTHETIC_SPEC_V2.md`、`docs/development/README.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`CODING_AGENT_LOG.md`、`HANDOFF.md`；本機 `tmp/LEARNING_NOTES.md`；未修改權威根登錄
- 驗證：`packages/domain-contracts` 110 passed；`packages/synthetic-data` 120 passed（新 5）；`modules/spec_compliance` 339 passed／2 skipped（optional local DB；新 27，含 v1 `tests/test_benchmark.py` 全過）；`apps/backend` 119 passed／14 skipped，`python -m msa_backend.replay_build verify` 通過、以重新生成來源重建之 artifact 位元組相同；ruff／format／mypy strict 各元件通過；`msa-spec benchmark-v2` false PASS 總數 0；`scripts/check_all.sh`（11 元件）952 passed／18 optional DB skipped／0 failed，exit 0
- 證據與限制：資料型別 SYNTHETIC、`DRAFT_SYNTHETIC_NOT_APPROVED`；SPEC 解析 PDF 與 XLSX 皆 85/85 需求完全一致、metadata 49/49；三模式列與判定準確率 1.0、false PASS 0（含 9 份缺關鍵證據 COA）。直譯器規則依此 fixture 開發，100% 為回歸檢查而非泛化；oracle 與 evaluator 採同一優先順序（決策 2A），獨立部分為共享規則引擎與檔案讀取；僅單一版面數位檔，無掃描檔或供應商用語；數值需求僅於 benchmark 內以 ADR-021 demo profile 核准，未持久化、無買方權限；未稱 expert-reviewed。詳 `docs/validation/SPEC_V2_COA_BENCHMARK_SYNTHETIC.md`
- 費用：未呼叫付費 API、未啟用雲端資源、未下載模型或外部資料，費用零；待 Owner 決策：v2 共享契約升級、後端正式核准／持久化、replay `document_check` 整合是否列為下一步；Commit：`f68233e`；最終狀態：Completed with limitations

---

### CA-050 — P9-WP1 replay 2.0.0：多面板一致性預先計算

- 日期：2026-12-19；執行者：Claude Code（主 agent，Opus 5.5）；依據：`docs/planning/DEVELOPMENT_PLAN.md` P9-WP1、Owner 2026-12-18 離線授權、`HANDOFF.md` §5 任務卡及 Owner 本次接手指示；未委派 subagent
- 執行前 Git 狀態：`dev/foundation`，HEAD `2b12ac3`，與 `origin/dev/foundation` 同步，工作樹乾淨；最近完整回歸 CA-048：897 passed／18 optional DB skipped／0 failed
- 完成：replay artifact 升為 2.0.0，改播在途貨件線 `S-PO-P01-AF-0007-1-L1`（P01 × MAT-AF-001，truth 有缺料）。八幀各自以 `eta_prediction` 在該時刻截斷資料重算 Physical Arrival／Available-to-Use P50/P80/P90；第 3 幀（出口報關完成）為決策點，使用同一 generator、同 seed／config、只改 `as_of` 的第二份來源（builder 驗證 config 與 6 個 truth 檔雜湊完全相同），將該幀 ETA 原樣餵入 `shortage_risk` 再餵入 `action_recommendation`，建議引用 forecast ID 與該幀 ETA ID；合規面板為各幀可見的規格版本、收料、IQC、QA 放行，明示 SPEC/COA 文件未連結（`NOT_LINKED`）。serving（`replay.py`）只依賴 shared contracts，驗證 pinned SHA-256 與跨面板一致性，失敗回 503；builder（`replay_build.py`）驗證來源 manifest 全部檔案雜湊、拒絕多餘檔案／非 SYNTHETIC／不同世界／決策時間不符／模組輸入問題
- 新增檔案：`apps/backend/src/msa_backend/replay_build.py`、`apps/backend/replay/decision_source.toml`、`docs/validation/REPLAY_V2_COHERENCE_P9.md`；忽略目錄 `data/synthetic/replay_decision_20260301T1741/`
- 修改檔案：`apps/backend/src/msa_backend/replay.py`、`replay_artifact.json`、`routers/replay.py`、`tests/test_replay.py`、`apps/backend/pyproject.toml`（runtime 加 `msa-eta-prediction`、dev 加 `msa-synthetic-data`）、`apps/backend/uv.lock`、`apps/backend/README.md`、`docs/development/21_REPLAY_DEMO_P9.md`、`docs/development/README.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`CODING_AGENT_LOG.md`、`HANDOFF.md`；本機 `tmp/LEARNING_NOTES.md`；未修改 shared contracts、權威根登錄或授權決策
- 驗證：`cd apps/backend && uv run pytest -q tests/test_replay.py` 24 passed／0 failed／0 skipped；`uv run pytest -q` 119 passed／14 skipped（optional local DB）／0 failed；`uv run ruff check .`、`uv run ruff format --check .`、`uv run mypy src tests` 通過；以重新生成的兩份來源重建 artifact 與已提交檔位元組相同（測試與 CLI `cmp` 皆確認），`python -m msa_backend.replay_build verify` 通過；`scripts/check_all.sh`（11 元件）920 passed／18 optional DB skipped／0 failed，exit 0
- 證據與限制：資料型別 SYNTHETIC；決策點缺料 CRITICAL（P=0.9905，首缺 P50 2026-03-09，truth 首缺同日），同 pair 建議 15 筆（8 DRAFT follow-up、7 PENDING_APPROVAL expedite），其中 2 筆指向本貨件線；實際 Available-to-Use 落在第 2–7 幀 P80 內、第 1 幀超出 P90。單一貨件不構成校準證據。只有一條線、一個決策點；缺料模組無法在較早時間截斷，故決策前不顯示缺料／建議；無 SPEC/COA 文件合規、無事件面板（C11 閘門）；SHA-256 pin 為完整性檢查而非簽章。詳 `docs/validation/REPLAY_V2_COHERENCE_P9.md`
- 費用：未呼叫付費 API、未啟用雲端資源、未下載模型或外部資料，費用零；待 Owner 決策：無新增；Commit：本次 `dev/foundation` commit；最終狀態：Completed with limitations

---

### CA-049 — Claude Code 交接與當前進度文件同步

- 日期：2026-12-19；執行者：Codex（主 agent）；依據：Owner 要求更新交接／進度文件並改由 Claude Code 接續；未委派 subagent
- 執行前 Git 狀態：`dev/foundation`，HEAD `7bbd9de`，與 `origin/dev/foundation` 同步，工作樹乾淨；最近完整回歸 CA-048：897 passed／18 optional DB skipped／0 failed
- 完成：核對 Git、`CLAUDE.md` 的 `@AGENTS.md`／`@HANDOFF.md` 匯入、CA-047／048 證據、進度索引及授權邊界；更新 `HANDOFF.md` 的已驗證 commit／測試數、無進行中實作、git-ignored 本機資料位置、首個可執行 P9-WP1 replay 延伸任務卡、v2 SPEC 後續候選與 C11 閘門；修正計畫 §7 過期的 CA-029 觀察中敘述，更新 development 索引與 Stage 17 交接方法；在目前 shell 輸出 Claude Code 接手 prompt
- 修改檔案：`HANDOFF.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`docs/development/README.md`、`docs/development/17_CONTEXT_EFFICIENT_HANDOFF_P0.md`、`CODING_AGENT_LOG.md`；未修改程式、資料、權威根登錄或授權決策；§A 無新增可勾選項目
- 驗證：`git status --short --branch`、`git log -3 --oneline`、`cat CLAUDE.md`、`wc -c HANDOFF.md`、`git diff --check` 與文件內容／連結查核；`scripts/check_all.sh` 未執行（純文件交接，無程式變更），最近完整回歸保持 CA-048 的 897 passed／18 optional DB skipped／0 failed
- 限制與費用：沒有進行下一單元的程式實作；未呼叫付費 API、未啟用雲端資源，費用零；P9 replay 延伸可依既有離線授權執行，v2 parser／COA benchmark 需先審查契約與驗收，C11 live 來源／付費測試／production 整合仍有閘門；Commit：本次 `dev/foundation` 文件 commit；最終狀態：Completed（文件交接）

---

### CA-048 — 五類材料英文企業深度合成 SPEC v2

- 日期：2026-12-19；執行者：Codex（主 agent）；依據：Owner 要求依 CA-046 研究合成更完整 SPEC、將原版改為歷史參考；`PROJECT_SCOPE.md` §§2.2–2.3、3.4、5，`DECISION_LOG.md` B2，`OPEN_QUESTIONS.md` B2；未委派 subagent
- 執行前 Git 狀態：`dev/foundation`，HEAD `4887569`，工作樹乾淨；CA-047 已先完成、記錄並推送
- 完成：在 `packages/synthetic-data` 建立英文 v2 合成 SPEC 產生器及七組 profile（五類材料、82 條控制項），輸出 JSON／PDF／XLSX 各 7 份、版本與來源目錄 SHA-256 manifest；文件涵蓋適用型號、設計圖／BOM、方法與修訂、測試條件、抽樣／證據、包裝儲存、偏差與變更控制。每筆皆為 SYNTHETIC、DRAFT_SYNTHETIC_NOT_APPROVED，且具逐列 basis／source reference；原 `documents` v1 只保留歷史 parser benchmark，未接入正式 backend rule。最終生成資料存於 git-ignored `data/synthetic/specs-v2-2.0.0/`。
- 新增檔案：`packages/synthetic-data/src/synthetic_data/enterprise_specs.py`、`enterprise_spec_profiles.json`、`tests/test_enterprise_specs.py`、`docs/data/ENTERPRISE_SYNTHETIC_SPEC_V2.md`、`docs/development/24_ENTERPRISE_SYNTHETIC_SPECS_P3.md`；修改檔案：`packages/synthetic-data/src/synthetic_data/cli.py`、`README.md`、`docs/data/SYNTHETIC_SPEC_DOCUMENTS.md`、`docs/development/04_SPEC_COMPLIANCE_P3_P4.md`、`README.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`CODING_AGENT_LOG.md`、`HANDOFF.md`；本機 `tmp/LEARNING_NOTES.md`
- 驗證：兩次相同 seed 輸出 `diff -rq` 無差異；七份 PDF 各 2 頁且文字可擷取完整控制表與最後變更控制段落；離線 wheel build 包含 catalogue JSON；`uv run --no-sync pytest -q tests/test_enterprise_specs.py` 2 passed／0 failed／0 skipped；synthetic-data 元件 `ruff check .`、`ruff format --check .`、`mypy src tests` 全通過，`pytest -q tests` 115 passed／0 failed／0 skipped；`scripts/check_all.sh` 897 passed／18 optional DB skipped／0 failed，11 元件；`git diff --check` 通過
- 證據與限制：資料型別 SYNTHETIC；公開來源只用於欄位結構，數值、方法 ID、抽樣數、圖面與 BOM ID 均為合成假設。無 QA 專家審核、無 v2 對應 COA／parser benchmark，不能聲稱真實企業採購可直接使用或 real-world accuracy。v1 benchmark 仍可重播，但不供未來正式規格採用。
- 費用：本次未呼叫付費 API、未啟用雲端資源，費用零；待 Owner 決策：真實採購限值／方法／抽樣與正式批准需 QA 設計審核，正式來源擷取另受既有閘門；Commit：本次 `dev/foundation` commit；最終狀態：Completed with limitations

---

### CA-047 — CA-029 截止後原始檔與取樣節奏稽核

- 日期：2026-12-19；執行者：Codex（主 agent）；依據：ADR-029、P5-WP3、Owner 要求回報 CA-029 資料蒐集狀況；未委派 subagent
- 執行前 Git 狀態：`dev/foundation`，HEAD `c72b4c3`，工作樹乾淨；原截止 2026-12-19T03:33:51Z 已過
- 完成：唯讀檢查本機 manifest、PID、log 和 18 份原始 XML；18/18 bytes、SHA-256、解析列數相符；6 輪、18/24 次 OK、0 ERROR／RESERVED，每 feed 每 UTC 日 3 次，未超上限；type 5／6／7 各輪列數與 22 欄位集合見 `docs/validation/TWPORT_BOUNDED_OBSERVATION_CA029.md`。第二至第三輪間隔 12.37 小時，最後預定 2026-12-18T23:45:49Z 一輪漏取；log 為 DONE、PID 已結束，漏取原因未證實。未新增網路請求、未重設或延長授權。
- 新增檔案：`docs/validation/TWPORT_BOUNDED_OBSERVATION_CA029.md`；修改檔案：`docs/development/14_TWPORT_BOUNDED_OBSERVATION_P5.md`、`docs/development/README.md`、`CODING_AGENT_LOG.md`、`HANDOFF.md`、本機 `tmp/LEARNING_NOTES.md`
- 驗證：本機 `uv run --project services/logistics-collector --no-sync python` 唯讀逐檔稽核；`uv run --no-sync pytest -q tests`（於 collector 目錄）96 passed／2 optional DB skipped／0 failed；`scripts/check_all.sh` 895 passed／18 optional DB skipped／0 failed，11 元件。起初於 repo 根目錄用單一 collector venv 執行 pytest，產生 9 個其他元件依賴的 collection errors；改按 monorepo 各元件環境執行後全數通過。
- 證據類別與限制：港口船舶清單為 REAL_OBSERVED，作為貨件 ETA 證據僅 PUBLIC_PROXY；只驗證取樣時的高雄欄位／列數變化，無法推定 10 分鐘更新頻率、貨件關聯、時區、跨港與長期可靠性；type 5／6 的 VISA_NO 有重複，未當作唯一識別。原始檔保留至 manifest 所載留存檢討日。
- 費用：本次 0 次網路與付費 API、0 雲端資源；待 Owner 決策：擴大蒐集才需另行授權；Commit：本次 `dev/foundation` commit；最終狀態：Completed with limitations

---

### CA-046 — 五類材料企業級 SPEC 公開來源深度研究

- 日期：2026-12-19；執行者：Codex（主 agent）；依據：Owner 要求先研究五類原物料更完整的 SPEC，參考政府或實際供應商文件；`PROJECT_SCOPE.md` §2.2–2.3、§5，`DECISION_LOG.md` B2，`OPEN_QUESTIONS.md` B2；未委派 subagent
- 執行前 Git 狀態：`dev/foundation`，HEAD `f029495`，工作樹乾淨
- 完成：對照現有 29 個 canonical parameter 與五類材料的供應商原始來源、印度 BHEL 公開採購 SPEC／品質計畫、台灣經濟部模組登錄／工廠查驗規定，以及 IEC／ISO 公開摘要；建立 `docs/research/FIVE_MATERIAL_SPEC_DEPTH_REVIEW.md` 的來源矩陣、欄位缺口、英文 SPEC v2 文件組合及後續驗收；發現 Jolywood／Betterial 官方 EPE 資料，更新 B2 舊「找不到 EPE」證據，但未變更暫定類別或 Owner 決議
- 新增檔案：`docs/research/FIVE_MATERIAL_SPEC_DEPTH_REVIEW.md`
- 修改檔案：`OPEN_QUESTIONS.md`、`docs/development/04_SPEC_COMPLIANCE_P3_P4.md`、`docs/development/README.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`CODING_AGENT_LOG.md`、`HANDOFF.md`；本機 `tmp/LEARNING_NOTES.md`
- 驗證：公開官方／供應商頁面與文件唯讀查核（查閱日 2026-12-19）、本機來源路徑與 Markdown 連結檢查、`git diff --check`；`scripts/check_all.sh` **未執行**（純研究與文件，未修改程式或規格數值）；最近完整回歸仍為 CA-043：895 passed／18 skipped／0 failed
- 限制：公開 TDS 是 PUBLIC_PROXY，不能自動轉成台灣企業採購限值；部分供應商資料缺 revision，Jolywood 電池 PDF 此次未能開啟；公開可讀不代表可再散布，BHEL 文件有權利聲明；沒有下載／提交來源 PDF 或付費標準全文；未由合格專家審核
- 費用：未呼叫付費 API 或啟用雲端資源，費用零；待 Owner 決策：後續若要實作英文 SPEC v2／更動共用契約，再明確界定該單元；Commit：本次 `dev/foundation` 文件 commit；最終狀態：Completed（研究）

---

### CA-045 — 五類材料英文合成 SPEC 覆蓋盤點

- 日期：2026-12-18；執行者：Codex（主 agent）；依據：Owner 詢問五項產品是否已有合成 SPEC，並要求 SPEC 使用英文；未委派 subagent
- 執行前 Git 狀態：`dev/foundation`，HEAD `e6f6407`，工作樹乾淨
- 完成：核對 `synthetic_data.documents.catalogue` 五種材料、每類兩個英文 grade；查驗 `data/synthetic/docs_standard/manifest.json` 的 15 份 SPEC（8 PDF／7 XLSX）、87 條 requirement、360 份 COA，以及 PDF／XLSX 實際英文內容；更新 Stage 3B 文件與索引，明確區分合成假設和真實採購規格
- 修改檔案：`docs/development/04_SPEC_COMPLIANCE_P3_P4.md`、`docs/development/README.md`、`CODING_AGENT_LOG.md`、`HANDOFF.md`；本機 `tmp/LEARNING_NOTES.md`
- 驗證：唯讀解析 manifest／truth、以既有 `uv run python` 開啟 PDF 與 XLSX 範例、`git diff --check`、本機 Markdown 連結檢查；`scripts/check_all.sh` **未執行**（純文件盤點，無程式變更）。最近完整回歸仍為 CA-043：895 passed／18 skipped／0 failed
- 限制：數值全為 `ASSUMPTION`，未由供應商資料或領域專家確認；POE／EPE 有生成 grade，EVA 僅為比較分類；本機生成檔案受 git ignore，不在版本庫
- 費用：未呼叫付費 API 或啟用雲端資源，費用零；待 Owner 決策：本次無；Commit：本次 `dev/foundation` 文件 commit；最終狀態：Completed（文件稽核）

---

### CA-044 — 離線可先行工作盤點與現況紀錄修正

- 日期：2026-12-18；執行者：Codex（主 agent）；依據：Owner 本次要求更新紀錄並重新盤點可先行工作；`AGENTS.md` §§8、10.1–10.3；未委派 subagent
- 執行前 Git 狀態：`dev/foundation`，HEAD `d3fe21c`，工作樹乾淨；CA-029 限量觀察獨立執行
- 完成：核對 CA-040～043 log／stage／handoff 與現有程式；建立 `docs/development/23_READY_WORK_AUDIT.md`，列出已授權可立即離線延伸、可另列單元的計畫工作及精確閘門；修正 root README 的舊骨架宣稱、`HANDOFF.md` backend revision 0005、開發索引的固定 pilot 計數及 §D 過期待辦；V10 離線 guard 狀態同步至 `OPEN_QUESTIONS.md`，保留 OPEN
- 新增檔案：`docs/development/23_READY_WORK_AUDIT.md`
- 修改檔案：`README.md`、`OPEN_QUESTIONS.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`docs/development/README.md`、`CODING_AGENT_LOG.md`、`HANDOFF.md`；本機 `tmp/LEARNING_NOTES.md`
- 驗證：`git status --short --branch`、主題搜尋與相關原始碼／文件閱讀、唯讀檢查 pilot manifest（盤點時 9 attempts／3 rounds／未停止）、本地 Markdown 連結檢查、`git diff --check`；`scripts/check_all.sh` **未執行**（純文件／現況修正，無程式變更）。最近完整回歸仍為 CA-043 的 895 passed／18 skipped／0 failed。
- 限制：這是 readiness 盤點，未交付候選項目的程式碼；pilot 動態數字以本機 manifest 為準，不能提早宣稱完成；C11、付費 API、雲端／正式身分閘門不變
- 費用：未呼叫付費 API 或啟用雲端資源，費用零；待 Owner 決策：本次無新增；Commit：本次 `dev/foundation` 文件 commit；最終狀態：Completed（文件稽核）

---

### CA-043 — P8-WP3 PostgreSQL checkpoint 後續

- 日期：2026-12-18；執行者：Codex（主 agent）；依據：Owner 明確授權、`docs/planning/DEVELOPMENT_PLAN.md` P8-WP3、ADR-026；未委派 subagent
- 執行前 Git 狀態：`dev/foundation`，HEAD `1196add`，工作樹乾淨；既有 `agent_state` schema／`msa_agent_rw` 可用，不需新 schema／角色／資料庫
- 完成：鎖定 `langgraph-checkpoint-postgres==3.3.0`；手寫 SQL Alembic revision 0006 建立 checkpoint 表與權限；PostgresSaver strict serializer、既有 schema search_path、無 runtime setup DDL；本機 `msa_dev` 已套用 0006，跨獨立 runner 的中斷／恢復通過
- 新增檔案：`apps/backend/migrations/versions/0006_agent_checkpoints.py`、`apps/backend/src/msa_backend/checkpoints.py`、`apps/backend/tests/test_checkpoints.py`
- 修改檔案：`apps/backend/pyproject.toml`、`apps/backend/uv.lock`、`apps/backend/README.md`、`docs/development/18_LANGGRAPH_WORKFLOWS_P8.md`、`docs/development/README.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`CODING_AGENT_LOG.md`、`HANDOFF.md`；本機 `tmp/LEARNING_NOTES.md`
- 驗證：`uv run alembic upgrade head --sql` 成功渲染；本機 `uv run alembic upgrade head` → 0006；local `uv run pytest -q tests/test_checkpoints.py`：1 passed、0 skipped；local `uv run pytest -q`：110 passed、0 skipped；offline backend `uv run pytest -q`：96 passed、14 skipped；`scripts/check_all.sh`：895 passed、18 skipped、0 failed（11 元件；Ruff／format／mypy／import guard 通過）
- 限制：SYNTHETIC workflow 與本機開發 DB；測試以現有 migrator login 寫入，再查 group role 權限，尚無獨立 agent login 或正式身分／thread 所有權綁定；未驗證跨實例併發、正式復原與保存策略
- 費用：付費 API／雲端用量零；待 Owner 決策：本單元無新增授權需求；production 連線與保存政策需後續審查
- Commit：本次 `dev/foundation` commit；最終狀態：Completed（本機持久化）

---

### CA-042 — P8-WP4 內部 MCP 工具契約

- 日期：2026-12-18；執行者：Codex（主 agent）；依據：Owner 明確授權、`docs/planning/DEVELOPMENT_PLAN.md` P8-WP4、`PROJECT_SCOPE.md` §10.3；未委派 subagent
- 執行前 Git 狀態：`dev/foundation`，HEAD `0a5dbd1`，工作樹乾淨
- 完成：建立 in-process MCP-shaped tools/list 與 tools/call 契約；可信貨件／缺料讀取、Spec Draft 受控寫入；agent role 與 DRAFT 檢查，寫入 adapter 委託後端既有 `submit_spec_draft` 驗證
- 新增檔案：`apps/backend/src/msa_backend/internal_mcp.py`、`apps/backend/tests/test_internal_mcp.py`、`docs/development/22_INTERNAL_MCP_P8.md`
- 修改檔案：`apps/backend/README.md`、`docs/development/README.md`、`CODING_AGENT_LOG.md`、`HANDOFF.md`；本機 `tmp/LEARNING_NOTES.md`
- 驗證：`cd apps/backend && uv run pytest -q tests/test_internal_mcp.py`：2 passed；`uv run pytest -q`：96 passed、13 skipped、0 failed；`uv run ruff check src/msa_backend/internal_mcp.py tests/test_internal_mcp.py`、`uv run ruff format --check src/msa_backend/internal_mcp.py tests/test_internal_mcp.py`、`uv run mypy src tests` 通過；全專案回歸待四單元結束
- 限制：SYNTHETIC/mock；無正式 MCP SDK transport 或對外端點；正式身分、資料載入與網路相容性未驗證
- 費用：付費 API／雲端用量零；待 Owner 決策：無新增；Commit：本次 `dev/foundation` commit；最終狀態：Completed（離線契約切片）

---

### CA-041 — P9-WP1 合成資料離線 replay

- 日期：2026-12-18；執行者：Codex（主 agent）；依據：Owner 明確授權、`docs/planning/DEVELOPMENT_PLAN.md` P9-WP1、`PROJECT_SCOPE.md` §11.3
- 執行前 Git 狀態：`dev/foundation`，HEAD `60a8e21`，工作樹乾淨；未委派 subagent
- 完成：固定 seed 的 SYNTHETIC 小型資料集產生 8 步貨件重播 artifact，含版本、seed、config／manifest hash；新增 JSON／逐格／瀏覽頁 API；LLM 關閉仍可重播
- 新增檔案：`apps/backend/src/msa_backend/replay.py`、`replay_artifact.json`、`routers/replay.py`、`tests/test_replay.py`、`docs/development/21_REPLAY_DEMO_P9.md`；忽略目錄 `data/synthetic/replay_source_20261218/`
- 修改檔案：`apps/backend/src/msa_backend/factory.py`、`apps/backend/README.md`、`docs/development/README.md`、`CODING_AGENT_LOG.md`、`HANDOFF.md`；本機 `tmp/LEARNING_NOTES.md`
- 驗證：`cd apps/backend && uv run pytest -q tests/test_replay.py`：1 passed；`uv run pytest -q`：94 passed、13 skipped、0 failed；`uv run ruff check src tests/test_replay.py`、`uv run ruff format --check src tests/test_replay.py`、`uv run mypy src tests` 通過；`scripts/check_all.sh` 四單元結束再執行
- 限制：SYNTHETIC 回顧式貨件時間線，未涵蓋五功能完整 demo 或個案機率式預測；不能聲稱真實 ETA 準確度
- 費用：付費 API／雲端用量零；待 Owner 決策：無新增；Commit：本次 `dev/foundation` commit；最終狀態：Completed（限定範圍）

---

### CA-040 — P9-WP2 離線邀請／額度與可信索引設計

- 日期：2026-12-18；執行者：Codex（主 agent）；依據：Owner 本次明確授權、`docs/planning/DEVELOPMENT_PLAN.md` P9-WP2、`PROJECT_SCOPE.md` §11.3
- 執行前 Git 狀態：`dev/foundation`，HEAD `9215774`，工作樹乾淨；未委派 subagent
- 完成：新增程序內的預設關閉邀請身分與每邀請／UTC 每日全域額度策略；設計可信 shipment／document 索引與 kill switch UI；未開放 HTTP／正式身分服務
- 新增檔案：`apps/backend/src/msa_backend/demo_access.py`、`apps/backend/tests/test_demo_access.py`、`docs/architecture/DEMO_ACCESS_DESIGN.md`、`docs/development/20_DEMO_ACCESS_P9.md`
- 修改檔案：`docs/development/README.md`、`CODING_AGENT_LOG.md`、`HANDOFF.md`、`apps/backend/README.md`；本機 `tmp/LEARNING_NOTES.md`
- 驗證：`cd apps/backend && uv run pytest -q tests/test_demo_access.py`：2 passed；`uv run pytest -q`：93 passed、13 skipped、0 failed；`uv run ruff check src/msa_backend/demo_access.py tests/test_demo_access.py`、`uv run ruff format --check src/msa_backend/demo_access.py tests/test_demo_access.py`、`uv run mypy src tests` 通過；`scripts/check_all.sh` 未執行（本單元先跑 affected backend，四單元結束再全回歸）
- 限制：SYNTHETIC 測試；程序內計數與 SHA-256 邀請碼摘要僅為離線政策原型，非正式憑證／分散式額度；UI 為 wireframe，正式身分及共享 ledger 未接線
- 費用：付費 API／雲端用量零；待 Owner 決策：本次無新增授權需求，正式整合另需審查
- Commit：本次單元的 `dev/foundation` commit；最終狀態：Completed（離線切片）

---

### CA-039 — 履歷技術與成果參考文件

- 日期：2026-12-18；執行者：Codex（主 agent）
- 依據：Owner 明確要求整理目前使用技術、應用位置、功能及履歷參考 MD；ADR-023 D6 規定 `tmp/` 報告預設不提交
- 執行前 Git 狀態：`dev/foundation`，HEAD `8ef31cc`，工作樹乾淨；CA-029 限量觀察獨立進行，本任務未改動其資料或程式
- 完成：核對元件原始碼、相依設定、現況交接與驗證報告；建立繁體中文 `tmp/RESUME_TECH_REFERENCE.md`，列出技術／位置／功能／狀態、可改寫履歷條目、數字使用限制與未落地項目；建立英文階段文件並更新索引、交接和學習筆記
- 新增檔案：`docs/development/19_RESUME_TECH_REFERENCE.md`；本機 git-ignored `tmp/RESUME_TECH_REFERENCE.md`
- 修改檔案：`docs/development/README.md`、`CODING_AGENT_LOG.md`、`HANDOFF.md`；本機 git-ignored `tmp/LEARNING_NOTES.md`
- 測試／驗證：`test -s tmp/RESUME_TECH_REFERENCE.md`、本地相對連結存在性檢查、`git diff --check`；`scripts/check_all.sh` 未執行（純文件整理，無程式變更）
- 結果：文件與引用檢查通過；程式測試 **未執行**，因此本次新增 pass／fail／skip 均為 0；最近一次完整回歸仍是 CA-038 的 890 passed／17 skipped／0 failed
- 限制：履歷範例需按 Owner 本人實際貢獻選用；所有合成 benchmark 不能當成真實營運績效；`tmp/` 檔案不隨 Git 同步
- 費用：本次未呼叫付費 API 或啟用雲端資源，API／雲端用量為零
- 待 Owner 決策：無；若要將履歷參考檔納入 Git，需另行要求
- Commit：本次文件工作單元的 commit（`dev/foundation`）；本機 `tmp/` 檔不提交
- 最終狀態：Completed（文件整理）

---

### CA-038 — P8-WP3 離線 LangGraph 流程

- 日期：2026-12-17；執行者：Codex（主 agent）
- 依據：Owner 明確要求先實作 P8-WP3；`docs/planning/DEVELOPMENT_PLAN.md` P8-WP3、`PROJECT_SCOPE.md` §10.1、`DECISION_LOG.md` A5／ADR-023 D4；未委派 subagent
- 執行前 Git 狀態：`dev/foundation`，HEAD `00e510e`，工作樹乾淨；CA-029 背景程序仍在執行，本機 manifest 為 6/24 attempts、2 rounds、未停止，下一輪 2026-12-17T17:22:10Z
- 完成：短缺風險與行動建議各建立唯讀 specialist graph；後端以 typed request 直達單一專門流程，跨模組順序執行兩者後進 Supervisor；只注入語言 callable，不連付費 API；可用同一 thread checkpoint 中斷／恢復審閱；`WorkflowRunner` 拒絕重複 thread ID，對待審與拒絕結果隱藏文字。原有數值引擎、正式狀態與資料表未改動。
- 新增檔案：`apps/backend/src/msa_backend/workflows.py`、`apps/backend/tests/test_workflows.py`、兩個模組各自的 `agents/__init__.py`／`agents/workflow.py`、`docs/development/18_LANGGRAPH_WORKFLOWS_P8.md`
- 修改檔案：`apps/backend/README.md`、三個元件的 `pyproject.toml`／`uv.lock`、`docs/development/README.md`、`CODING_AGENT_LOG.md`、`HANDOFF.md`；本機 `tmp/LEARNING_NOTES.md`（git-ignored）
- 測試／驗證：`cd apps/backend && MSA_LLM_KILL_SWITCH=1 uv run pytest -q tests/test_workflows.py`：**7 passed、0 failed、0 skipped**；`scripts/check_all.sh`：**890 passed、17 skipped、0 failed**（11 元件；Ruff／format／mypy／LLM import guard 通過）。17 skipped 為 opt-in 本機 DB 測試（spec retrieval 2、backend 13、collector 2），本工作未更動 DB。`git diff --check` 通過；差異、祕密資料與資料檔邊界已檢查。
- 證據類別與限制：測試輸入與 mock 語言回應皆為 SYNTHETIC；只能證明路由、審閱恢復與輸出邊界，不能證明真實說明正確性。預設 `InMemorySaver` 重啟會遺失 checkpoint；`agent_state` durable saver、其他 specialist、正式身分／HTTP／LLM gateway 待後續工作及既有閘門。
- 費用：未呼叫付費 API、未啟用雲端資源；本工作單元 API／雲端用量為零。僅下載免費 Python 函式庫依賴。
- 待 Owner 決策：本次無新增授權需求；後續若需真實 LLM 呼叫、production 身分整合或新增 DB／雲端資源，須依既有閘門另行核准。
- Commit：本次已驗證工作單元的 commit（`dev/foundation`）；提交後以 `git log -1` 取得雜湊
- 最終狀態：Completed（P8-WP3 離線流程切片，持久化與 production 整合尚未完成）

---

### CA-037 — 精簡交接文件與必讀範圍

- 日期：2026-12-17；執行者：Codex（主 agent）
- 依據：Owner 明確核准依前次建議修改交接與其他 AI 必讀文件；`AGENTS.md` §§1、10.1、10.3
- 執行前 Git 狀態：`dev/foundation`，HEAD `6ec9e46`，工作樹乾淨；CA-029 觀察獨立運行，本機 manifest 為 6/24 attempts、6 OK、2 rounds
- 完成：`HANDOFF.md` 刪除重複的歷史敘述與規則副本，保留當前驗證狀態、CA-029 執行中上限／缺口、有效閘門、兩張完整任務卡及操作陷阱；`AGENTS.md` 明訂三份權威登錄按主題閱讀及必要時全讀、本紀錄按章節讀取。歷史記錄與權威文件均保留，未更動產品決策。
- 新增檔案：`docs/development/17_CONTEXT_EFFICIENT_HANDOFF_P0.md`
- 修改檔案：`AGENTS.md`、`HANDOFF.md`、`CODING_AGENT_LOG.md`、`docs/development/README.md`、`docs/development/12_MILESTONE_IMPORT_P5.md`；本機 `tmp/LEARNING_NOTES.md`（git-ignored）
- 刪除檔案：無
- 測試／驗證：`scripts/check_all.sh` 未執行（僅文件閱讀流程修改，無程式變更）；`wc -l -w -c HANDOFF.md`、`git diff --check`、`HANDOFF.md` 15 個檔案引用與階段索引 18 個連結存在性檢查（0 缺漏）、有效閘門核對、祕密資料／資料檔邊界檢查；精確結果見下。
- 結果：`HANDOFF.md` 由 155 行／2,495 words／19,046 bytes 減為 54 行／846 words／6,533 bytes（bytes 減少 65.7%）；未量測實際模型 token。`git diff --check` 通過，無資料檔／祕密資料變更。
- 限制：不同模型與中文的 token 數不等於 words／bytes；`AGENTS.md` 仍須完整閱讀，重大功能仍須查找三份權威登錄的所有相關要求。CA-029 動態請求數以本機 manifest 為準。
- 待 Owner 決策：本次無新增授權需求
- Commit：本次文件工作單元的 commit（`dev/foundation`）
- 最終狀態：Completed（文件流程）

### CA-036 — P7-WP2：合成資料候選匹配與標註評估

- 日期：2026-12-17；執行者：Codex（主 agent）
- 依據：Owner 授權 CA-029 前四項工作之第 4 項；`docs/planning/DEVELOPMENT_PLAN.md` P7-WP2 合成切片；`PROJECT_SCOPE.md` §8
- 執行前 Git 狀態：`dev/foundation`，HEAD `03ed942`，工作樹乾淨；CA-029 觀察獨立運行
- 完成：新增來源中立的港口／時間／階段與有文件船舶連結候選匹配規則、固定 14 例 SYNTHETIC 標註集及可重現評估 CLI。所有輸出只為 `POTENTIAL`，不直接改 ETA；未呼叫 LLM 或擷取真實來源。
- 新增檔案：`modules/event_intelligence/src/event_intelligence/matching.py`、`evaluation.py`、`benchmark.py`、`tests/test_matching.py`、`tests/fixtures/matching_cases.csv`、`docs/validation/EVENT_MATCHING_SYNTHETIC.md`
- 修改檔案：`modules/event_intelligence/src/event_intelligence/__init__.py`、`modules/event_intelligence/README.md`、`docs/development/15_EVENT_EVIDENCE_SCORING_P7.md`、`docs/development/README.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`HANDOFF.md`、`CODING_AGENT_LOG.md`；本機 `tmp/LEARNING_NOTES.md`（git-ignored）
- 測試：`cd modules/event_intelligence && uv run pytest -q`：16 passed、0 skipped／failed；`uv run python -m event_intelligence.benchmark tests/fixtures/matching_cases.csv`：14 例，TP=5、FP=2、FN=1、TN=6，Precision=5/7、Recall=5/6；`scripts/check_all.sh`：**883 passed、17 skipped、0 failed**（11 元件；Ruff、format、mypy、LLM import guard 通過）。17 skipped 為未載入 URL 的選擇性本機 DB 測試（retrieval 2、backend 13、collector 2）。
- 證據：`docs/validation/EVENT_MATCHING_SYNTHETIC.md`；版本化合成標註 CSV；無真實來源或 LLM 抽取
- 費用：未使用付費 API／雲端資源；本機測試成本零
- 限制：14 例是人工設計合成資料，未經專家審閱；標註包含刻意隱藏的泊位／進出方向及錯誤預測時間以暴露 FP/FN，不能代表真實準確率。C11、真實來源抽取與 P7-WP3 仍 OPEN。
- 待 Owner 決策：C11 真實來源、授權及使用條件；本合成切片無新增授權需求
- Commit：本次已驗證工作單元的 commit（`dev/foundation`）
- 最終狀態：Completed（合成切片；完整 P7-WP2 仍待 C11）

### CA-035 — P5-WP4：正式里程碑匯入

- 日期：2026-12-17；執行者：Codex（主 agent）
- 依據：Owner 授權 CA-029 前四項工作之第 3 項；`docs/planning/DEVELOPMENT_PLAN.md` P5-WP4；CA-027 候選驗證核心
- 執行前 Git 狀態：`dev/foundation`，HEAD `a5dfc6d`，工作樹乾淨；CA-029 觀察獨立運行
- 完成：建立 `core.milestone_event` append-only 修訂表、跨批重複／修訂檢查、同交易 audit 寫入，以及 `POST /milestones/intake`。路由預設 503 關閉，需伺服器端可信的人員身分及貨件／文件索引才能開啟；HTTP 請求無法提供此索引。未推定船舶與貨件關聯。
- 新增檔案：`apps/backend/migrations/versions/0005_milestone_intake.py`、`apps/backend/src/msa_backend/milestone_authority.py`、`apps/backend/src/msa_backend/routers/milestones.py`、`apps/backend/tests/test_milestone_authority.py`
- 修改檔案：`apps/backend/src/msa_backend/factory.py`、`apps/backend/tests/test_migrations.py`、`apps/backend/README.md`、`docs/development/12_MILESTONE_IMPORT_P5.md`、`docs/development/README.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`HANDOFF.md`、`CODING_AGENT_LOG.md`；本機 `tmp/LEARNING_NOTES.md`（git-ignored）
- 測試：載入本機 URL 後 `cd apps/backend && uv run alembic upgrade head && uv run pytest -q tests/test_milestone_authority.py tests/test_milestones.py tests/test_migrations.py`：31 passed、0 skipped／failed；`scripts/check_all.sh`：**877 passed、17 skipped、0 failed**（11 元件；Ruff、format、mypy、LLM import guard 通過）。17 skipped 為未載入 URL 的選擇性本機 DB 測試（retrieval 2、backend 13、collector 2）。
- 證據：`docs/development/12_MILESTONE_IMPORT_P5.md`；本機 `msa_dev` revision 0005，測試交易 rollback；所有業務記錄 SYNTHETIC
- 費用：未使用付費 API／雲端資源；本機測試成本零
- 限制：正式資料表及封閉路由已建，但 production 身分驗證及可信貨件／文件 registry 尚未接上；全域 advisory lock 適合目前少量人工匯入，吞吐量尚未量測；沒有真實貨運效益驗證。
- 待 Owner 決策：本單元無新增授權需求；C11 真實來源決策仍 OPEN
- Commit：本次已驗證工作單元的 commit（`dev/foundation`）
- 最終狀態：Completed（後端邊界；production wiring 待 P9）

### CA-034 — P8-WP2：後端 Draft／正式權限邊界

- 日期：2026-12-17；執行者：Codex（主 agent）
- 依據：Owner 授權 CA-029 前四項工作之第 2 項；`docs/planning/DEVELOPMENT_PLAN.md` P8-WP2；ADR-021、ADR-026
- 執行前 Git 狀態：`dev/foundation`，HEAD `e0b09a9`，工作樹乾淨；CA-029 觀察獨立運行
- 完成：既有 `work`／`core`／`audit` schema 中建立 Draft、核准需求與正式判定表；agent 只能插入 Draft 欄位，正式表不可更新／刪除；後端驗證已審查 payload 雜湊、人工核准、四眼原則、QA 正式權限、完整需求覆蓋、判定彙總及 incomplete-SPEC PASS 上限；正式寫入與 audit 同交易。未開放未驗證身分的 HTTP 業務入口。
- 新增檔案：`apps/backend/migrations/versions/0004_spec_authority.py`、`apps/backend/src/msa_backend/spec_authority.py`、`apps/backend/tests/test_spec_authority.py`、`docs/development/16_BACKEND_SPEC_AUTHORITY_P8.md`
- 修改檔案：`apps/backend/tests/test_migrations.py`、`apps/backend/README.md`、`docs/development/README.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`HANDOFF.md`、`CODING_AGENT_LOG.md`；本機 `tmp/LEARNING_NOTES.md`（git-ignored）
- 測試：載入本機 URL 後 `cd apps/backend && uv run alembic upgrade head && uv run pytest -q tests/test_spec_authority.py tests/test_migrations.py`：16 passed、0 skipped／failed；`scripts/check_all.sh`：**875 passed、14 skipped、0 failed**（11 元件；Ruff、format、mypy、LLM import guard 通過）。14 skipped 為未載入 URL 的選擇性本機 DB 測試（retrieval 2、backend 10、collector 2）。
- 證據：`docs/development/16_BACKEND_SPEC_AUTHORITY_P8.md`；本機 `msa_dev` revision 0004（SYNTHETIC 測試，交易 rollback）；無外部資料
- 費用：未使用付費 API／雲端資源；本機測試成本零
- 限制：無已驗證身分的 HTTP 入口；數值合規計算仍由 Spec Compliance 模組處理；正式需求退休及例外流程待後續工作。合成測試不能證明真實商業表現。
- 待 Owner 決策：本單元無新增授權需求；外部 C11 來源及付費 API 閘門未變
- Commit：本次已驗證工作單元的 commit（`dev/foundation`）
- 最終狀態：Completed（內部服務；HTTP 身分整合待後續）

### CA-033 — C11：港口管制頁條款／歷史唯讀查核

- 日期：2026-12-17；執行者：Codex（主 agent）
- 依據：Owner 授權 CA-029 完成前的四項工作之第 1 項；`PROJECT_SCOPE.md` §8；`docs/planning/DEVELOPMENT_PLAN.md` P7／C11
- 執行前 Git 狀態：`dev/foundation`，HEAD `358ddc8`，工作樹乾淨；CA-029 背景觀察獨立運行
- 完成：唯讀核對港務公司網站資料開放宣告及高雄港口管制頁。確認前者列 OGDL v1、標示來源要求與例外；後者顯示目前進／出港狀態、位置、時間與原因。未找到此頁正式歷史管制狀態資料或文件化 API；宣告是否涵蓋獨立 `kh-vtc1` 子網域及自動化擷取仍 VERIFY。C11 保持 OPEN，未接入或儲存資料。
- 新增檔案：無；修改檔案：`docs/research/EVENT_SOURCE_C11_DECISION_BRIEF.md`、`docs/development/15_EVENT_EVIDENCE_SCORING_P7.md`、`OPEN_QUESTIONS.md`、`HANDOFF.md`、`CODING_AGENT_LOG.md`；本機 `tmp/LEARNING_NOTES.md`（git-ignored）
- 測試：`scripts/check_all.sh` 未執行（文件／唯讀研究，無程式變更）；`git diff --check` 與 `git diff --cached --check` 通過；未執行資料擷取／基準測試
- 證據：[TIPC 資料開放宣告](https://kh.twport.com.tw/ind/Service/Articles?a=2232)、[高雄港口管制頁](https://kh-vtc1.twport.com.tw/DelphiWWW/VDMSWWW_MET_v2.0.html)，2026-12-17 查核；詳見 C11 brief
- 費用：無付費 API 或雲端資源；唯讀網頁查核
- 限制：沒有官方明確確認子網域／自動化使用條款；未找到歷史狀態不等於不存在；未作長期可用性或資料品質測試
- 待 Owner 決策：C11 實際來源、採樣與保存條件仍未定；正式來源試點前需完成此決策
- Commit：本次文件 commit（`dev/foundation`）；提交後以 `git log -1` 取得雜湊
- 最終狀態：Completed（唯讀查核；C11 仍 OPEN）

### CA-032 — CA-029 逾時排程恢復與休眠上限

- 日期：2026-12-17；執行者：Codex（主 agent）
- 依據：Owner 詢問 CA-029 現況；ADR-029 授權的高雄 48 小時／24 次限量觀察；`HANDOFF.md` Stage 3A 任務卡
- 執行前 Git 狀態：`dev/foundation`，HEAD `15f26b4`，工作樹乾淨；本機 CA-029 manifest 為 3/24 次成功，背景程序在睡眠
- 發現與處置：11:21Z 發現程序仍存活但已超過 09:33:51Z 預定第二輪，manifest 無新請求及錯誤；逾時原因未證實。以既有 `run_once` 在 11:22:10Z 執行一輪到期請求，type 5/6/7 均成功（51／85／32 列；41,523／72,809／27,847 bytes）。manifest 變為 6/24 attempts、6 success、0 error、2 rounds，下一輪 17:22:10Z，原截止 2026-12-19T03:33:51Z 不變。程式將每次休眠上限設為 60 秒以定期重查時間。確認無 RESERVED 請求後停止舊睡眠程序，以同一 manifest 啟動新版背景程序；未重設請求數、時間或來源範圍。
- 新增檔案：無；本機第二輪原始 XML 與 manifest 更新位於 git-ignored `data/public/twport_pilot/`，未提交
- 修改檔案：`services/logistics-collector/src/logistics_collector/pilot.py`、`services/logistics-collector/tests/test_pilot.py`、`docs/development/14_TWPORT_BOUNDED_OBSERVATION_P5.md`、`docs/development/README.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`HANDOFF.md`、`CODING_AGENT_LOG.md`；本機 `tmp/LEARNING_NOTES.md`（git-ignored）
- 測試／驗證：`cd services/logistics-collector && uv run ruff check . && uv run ruff format --check . && uv run mypy src tests && MSA_LLM_KILL_SWITCH=1 uv run pytest -q tests/test_pilot.py`：7 passed、0 skipped／failed；`scripts/check_all.sh`：**871 passed、11 skipped、0 failed**（11 元件；Ruff、format、mypy 與 LLM import guard 通過）。11 skipped 為未載入 URL 的本機選擇性 DB 測試（retrieval 2、backend 7、collector 2）。六份原始檔與 manifest 的 byte count／SHA-256 全相符。`git diff --check` 與 staged diff/祕密資料邊界檢查通過。
- 證據：`docs/development/14_TWPORT_BOUNDED_OBSERVATION_P5.md`、本機 manifest、6 份帶 SHA-256 的原始 XML（REAL_OBSERVED 船舶層級）；公開檔案未寫入 `msa_dev` 或 Git。
- 費用：第二輪為 3 次官方免費來源請求；未呼叫付費 API、未啟用雲端資源，新增 API／雲端帳單為零
- 限制：09:33→11:22 的採樣缺口已發生，不能補回；60 秒重查只降低後續睡過頭風險，無法確保主機持續運作。48 小時觀察尚未結束，需在最終報告披露實際間隔、請求數、變化及限制。船貨連結、來源時區及真實 ETA 效益仍未驗證。
- 待 Owner 決策：本次恢復在 ADR-029 原授權內，無新增請求上限；C11 仍待來源與使用條件決策，現有航船布告查核資料已整理，無需再轉換或匯入。
- Commit：本次已驗證恢復工作單元的 commit（`dev/foundation`）；提交後以 `git log -1` 取得雜湊
- 最終狀態：Completed（排程恢復；CA-029 觀察 In Progress）

### CA-031 — C11：航船布告來源適用性查核

- 日期：2026-12-17；執行者：Codex（主 agent）
- 依據：Owner 要求檢查 C11 航船布告是否符合專案需求並提供後續建議；`PROJECT_SCOPE.md` §8；`docs/planning/DEVELOPMENT_PLAN.md` P7
- 執行前 Git 狀態：`dev/foundation`，HEAD `fc1ca18`，工作樹乾淨；CA-029 本機限量觀察獨立進行
- 完成：檢查官方資料集頁、OGDL v1 與航船布告 GEOJSON 端點；唯讀記憶體分析 7,612 個圖徵、1,916 個布告編號、公告種類、時間／幾何缺漏及近期高雄例子。判定此來源只適合作補充海事風險候選，不足以單獨判斷港口管制或貨件延誤；辨認港務公司官方港口管制頁為更直接的作業中斷候選，但其再利用條款及歷史資料仍待驗證。修訂 C11 建議，沒有核准或實作正式來源接入。
- 新增檔案：`docs/validation/EVENT_SOURCE_FIT_C11.md`
- 修改檔案：`docs/research/EVENT_SOURCE_C11_DECISION_BRIEF.md`、`docs/development/15_EVENT_EVIDENCE_SCORING_P7.md`、`docs/development/README.md`、`OPEN_QUESTIONS.md`、`HANDOFF.md`、`CODING_AGENT_LOG.md`；本機 `tmp/LEARNING_NOTES.md`（git-ignored）
- 測試／驗證：`git diff --check`、`git diff --cached --check`（通過）；`scripts/check_all.sh` **未執行**，原因是本單元僅研究與文件變更，沒有程式碼／測試變更。最近一次完整回歸為 CA-030 的 870 passed、11 skipped、0 failed，不能算作本單元重新執行。
- 來源與資料邊界：官方 [資料集頁](https://data.gov.tw/dataset/179037)、[授權條款](https://data.gov.tw/license)、[高雄港口管制頁](https://kh-vtc1.twport.com.tw/DelphiWWW/VDMSWWW_MET_v2.0.html)；查核日 2026-12-17。四次唯讀 GET（首次最多讀 4,000,001 bytes，其餘各讀 9,535,580 bytes），沒有儲存或提交原始回應；此資料對貨件中斷為 PUBLIC_PROXY。
- 費用：未呼叫付費 API、未啟用雲端資源；新增 API／雲端費用為零；公開來源標示免費
- 限制：即時回應會變動，未保存快照，無法重現逐筆結果；時間無時區、metadata 更新頻率含糊，港口位置與公告修訂未驗證。未建立人工標註資料，無法估算辨識準確率或 ETA 效益。
- 待 Owner 決策：C11 允許哪些來源及其採樣、保存、標示與存取條件；建議航船布告作補充候選，先驗證港口管制頁的條款與歷史可用性，再決定是否試點。
- Commit：本次研究文件 commit（`dev/foundation`）；提交後以 `git log -1` 取得雜湊
- 最終狀態：Completed（唯讀適用性查核；C11 仍 OPEN）

### CA-030 — P7-WP1：離線事件證據評分與 C11 決策材料

- 日期：2026-12-17；執行者：Codex（主 agent）
- 依據：Owner 指示先做僅合成資料、無外部擷取與付費 API 的 P7-WP1，並整理 C11；`PROJECT_SCOPE.md` §8；`docs/planning/DEVELOPMENT_PLAN.md` P7-WP1
- 執行前 Git 狀態：`dev/foundation`，HEAD `e0607cf`，工作樹乾淨；CA-029 本機 git-ignored 限量觀察仍在背景執行
- 完成：新增獨立事件評分元件，對同一候選分別計算 Event／Impact 證據分數，包含權威性、新近程度、獨立來源印證、相關性與矛盾扣分；同發布者重複不增加印證。驗證時間、分數範圍、重複參照。輸出永遠維持 `POTENTIAL`，沒有正式 ETA 寫入。整理 C11 官方來源／授權材料與待 Owner 問題；未擷取 P7 資料。
- 新增檔案：`modules/event_intelligence/{pyproject.toml,uv.lock,README.md,src/event_intelligence/{__init__.py,py.typed,scoring.py},tests/test_scoring.py}`、`docs/development/15_EVENT_EVIDENCE_SCORING_P7.md`、`docs/research/EVENT_SOURCE_C11_DECISION_BRIEF.md`
- 修改檔案：`scripts/check_all.sh`、`.github/workflows/ci.yml`、`README.md`、`docs/development/README.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`CODING_AGENT_LOG.md`、`HANDOFF.md`；本機 `tmp/LEARNING_NOTES.md`（git-ignored）
- 測試／驗證：`cd modules/event_intelligence && uv sync --locked --python 3.12 -q && uv run ruff check . && uv run ruff format . && uv run mypy src tests && uv run pytest -q`：10 passed、0 skipped／failed；`scripts/check_all.sh`：**870 passed、11 skipped、0 failed**（11 元件；Ruff、format、mypy 與 LLM import guard 0 違規）。11 skipped 為未載入 URL 的選擇性本機 DB 測試（retrieval 2、backend 7、collector 2）。
- 證據：`docs/development/15_EVENT_EVIDENCE_SCORING_P7.md` 與 `docs/research/EVENT_SOURCE_C11_DECISION_BRIEF.md`（官方來源連結及 2026-12-17 查核日）；測試資料型別 SYNTHETIC／Assumption-based
- 費用：未呼叫付費 API、未啟用雲端資源；本單元新增 API／雲端用量為零；僅唯讀查閱官方網頁，未下載 P7 資料
- 限制：分數權重與 30 日衰減為合成假設，非已校正機率或正式批准閾值；來源身分與權威性由呼叫端聲明。CWA 使用規範全文無法在唯讀瀏覽器中確認。P7-WP2/3、真實來源評估與貨件連結未執行。
- 待 Owner 決策：C11 首個准許來源類別及其採樣、保存、標示與存取條件；決策前不接入即時來源。
- Commit：本次已驗證工作單元的 commit（`dev/foundation`）；提交後以 `git log -1` 取得雜湊
- 最終狀態：Completed（P7-WP1 SYNTHETIC-only；C11 仍 OPEN）

### CA-029 — Stage 3A：高雄 TWPort 限量觀察啟動

- 日期：2026-12-17；執行者：Codex（主 agent）
- 依據：Owner 選擇方案 C；ADR-029；`docs/planning/DEVELOPMENT_PLAN.md` P5-WP3
- 執行前 Git 狀態：`dev/foundation`，HEAD `7e4905a`，工作樹乾淨
- 完成：核對官方高雄 type 5/6/7 來源頁與 OGDL v1；實作硬性 48 小時／24 次／每 feed 每 UTC 日 4 次上限、6 小時間隔、5 MB 回應上限、請求前保留配額、失敗即停與中斷拒絕自動重試；原始 XML 與 SHA-256 清單存於 git-ignored `data/public/twport_pilot/`。首次 3 次請求全部成功解析（type 5／6／7：63／80／36 列，51,115／68,722／31,337 bytes）。背景程序已啟動，後續觀察仍進行中。
- 新增檔案：`services/logistics-collector/src/logistics_collector/pilot.py`、`tests/test_pilot.py`、`docs/development/14_TWPORT_BOUNDED_OBSERVATION_P5.md`、`docs/decisions/ADR-029-bounded-stage-3a-observation.md`；本機 `data/public/twport_pilot/` 原始檔／manifest／PID／log（git-ignored）
- 修改檔案：`services/logistics-collector/README.md`、`DECISION_LOG.md`、`OPEN_QUESTIONS.md`、`docs/development/README.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`HANDOFF.md`、`CODING_AGENT_LOG.md`；本機 `tmp/LEARNING_NOTES.md`（git-ignored）
- 測試／驗證：`cd services/logistics-collector && uv run ruff check . && uv run ruff format --check . && uv run mypy src tests && MSA_LLM_KILL_SWITCH=1 uv run pytest -q tests/test_pilot.py`（6 passed、0 skipped／failed）；`scripts/check_all.sh`（860 passed、11 skipped、0 failed，十個元件；LLM import guard 0 違規）。11 skipped 為未載入 URL 的選擇性 DB 測試（retrieval 2、backend 7、collector 2）。首次真實擷取 3 attempts／3 success／0 error；原始檔 SHA-256 見階段文件與本機 manifest。
- 費用：官方來源標示免費；未呼叫付費 API、未啟用雲端資源；首次 3 次請求未產生 API／雲端帳單。後續最多還有 21 次免費公開來源請求。
- 限制：48 小時尚未結束，背景程序依賴本機環境持續運作；樣本僅高雄船舶層級，不能宣稱長期穩定、時區依據、船貨連結或 ETA 準確度。正式收集超過本次上限仍受授權閘門限制。
- 後續：於截止 2026-12-19T03:33:51Z 或提前停止時，檢查 manifest、原始檔與程序，完成 `docs/validation/` 結果報告並更新本紀錄、階段文件與交接檔；不得重設 manifest 擴大請求數。
- Commit：本次已驗證程式與啟動狀態的 commit（`dev/foundation`）；提交後以 `git log -1` 取得雜湊
- 最終狀態：In Progress（限量觀察已啟動，結果待截止或提前停止）

### CA-028 — Stage 3A：Collector 本機持久化與 freshness

- 日期：2026-12-17；執行者：Codex（主 agent）
- 依據：Owner 授權 Stage 3A 方案 C；ADR-026；`docs/planning/DEVELOPMENT_PLAN.md` P5-WP3；`HANDOFF.md` 任務卡
- 執行前 Git 狀態：`dev/foundation`，HEAD `79aecda`，工作樹乾淨
- 完成：Collector 獨立 Alembic migration 建立 `logistics.snapshot`、不可更新事件修訂表及後端唯讀 view；以原始 bytes 算 SHA-256 來源版本，跨批次重複不增修訂、更正值增修訂；`msa_dev` 拒絕非 SYNTHETIC 輸入；freshness 區分 MISSING／UNKNOWN／FRESH／STALE。既有 bootstrap 已有 logistics schema 與 writer group role，故只新增本機 collector login，URL 保存在 repo 外的 secrets.env。
- 新增檔案：`services/logistics-collector/alembic.ini`、`migrations/{env.py,versions/0001_events.py}`、`src/logistics_collector/{storage.py,freshness.py}`、`tests/{test_storage.py,test_freshness.py}`、`docs/development/13_LOGISTICS_STORAGE_FRESHNESS_P5.md`
- 修改檔案：`services/logistics-collector/pyproject.toml`、`uv.lock`、`README.md`、`docs/development/README.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`HANDOFF.md`、`CODING_AGENT_LOG.md`；本機 `tmp/LEARNING_NOTES.md`（git-ignored）
- 測試／驗證：`cd services/logistics-collector && uv run alembic upgrade head --sql`（SQL 正常輸出）；`uv run ruff check . && uv run ruff format --check . && uv run mypy src tests && MSA_LLM_KILL_SWITCH=1 uv run pytest -q`（89 passed、2 skipped、0 failed）；以本機 secrets 載入 DB URL 後執行 `uv run alembic upgrade head`（成功）、`MSA_LLM_KILL_SWITCH=1 uv run pytest -q tests/test_storage.py`（3 passed、0 skipped／failed）及 `MSA_LLM_KILL_SWITCH=1 uv run pytest -q`（91 passed、0 skipped／failed）。`scripts/check_all.sh`（854 passed、11 skipped、0 failed，十個元件）。11 skipped 為標準離線命令未載入 DB URL 的選用測試（retrieval 2、backend 7、collector 2）。
- 測試期間發現與修正：首次 DB 測試的 rollback 未包住 writer 已提交的內層交易，留下 6 筆 SYNTHETIC snapshot／4 筆事件修訂；修正測試先啟動外層交易，從第二連線確認 rollback 後無殘留。以限定 provider/dataset 且事前確認數量為 6 的交易清除本次產生資料，後續確認 0 筆。
- 費用：未呼叫付費 API、未啟用雲端資源；本工作單元新增 API／雲端用量為零
- 限制：公開／真實資料不得寫入 `msa_dev`，目前未建立其專用 DB；尚無持續收集、來源時區證據與實測更新週期；里程碑候選仍未持久化為後端正式業務紀錄。
- Owner 決策：方案 C 核准高雄 type 5/6/7 最多 48 小時／24 次請求；限量觀察前須完成停止、保存規則。本單元完成儲存與保存規則，下一單元實作與啟動限量觀察。
- Commit：本次已驗證工作單元的 commit（`dev/foundation`）；提交後以 `git log -1` 取得雜湊
- 最終狀態：Completed（合成資料持久化與 freshness；限量觀察尚未啟動）

### CA-027 — P5-WP4：離線里程碑候選匯入

- 日期：2026-12-17；執行者：Codex（主 agent）
- 依據：Owner 授權 Stage 3A 方案 C；`docs/planning/DEVELOPMENT_PLAN.md` P5-WP4；`HANDOFF.md` 任務卡
- 執行前 Git 狀態：`dev/foundation`，HEAD `10420a0`，工作樹乾淨
- 完成：後端加入手動／CSV 共用候選匯入；以可信貨件、分批貨件、文件對應索引檢查來源與船貨連結；拒絕無時區時間、錯誤貨件或文件、重複與過期修訂；保留但標記較晚收到的較早 ACT 事件；產生共用事件契約候選，不做正式資料寫入。
- 新增檔案：`apps/backend/src/msa_backend/milestones.py`、`apps/backend/tests/test_milestones.py`、`docs/development/12_MILESTONE_IMPORT_P5.md`
- 修改檔案：`apps/backend/pyproject.toml`、`uv.lock`、`README.md`、`docs/development/README.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`HANDOFF.md`、`CODING_AGENT_LOG.md`；本機 `tmp/LEARNING_NOTES.md`（git-ignored）
- 測試／驗證：`cd apps/backend && uv run pytest -q tests/test_milestones.py`（初次 15 passed；加入跨貨件文件測試後為 16 passed；再加入原始／正規化時間一致性測試後為 17 passed）；`uv run ruff check . && uv run ruff format --check . && uv run mypy src tests && MSA_LLM_KILL_SWITCH=1 uv run pytest -q`（78 passed、7 skipped、0 failed）；`scripts/check_all.sh`（845 passed、9 skipped、0 failed，十個元件；LLM import guard 0 違規）。9 skipped 為選擇性 DB 測試（retrieval 2、backend 7）。
- 費用：未呼叫付費 API、未啟用雲端資源；本工作單元新增 API／雲端用量為零
- 限制：此單元只產生候選；尚無可信文件資料庫、HTTP 入口或正式寫入；合成資料測試不能證明真實貨件 ETA 準確度。下一單元需補持久化與 freshness。
- Owner 決策：2026-12-17 選擇方案 C，核准順序執行離線匯入、合成資料持久化，及最多 48 小時／24 次請求的高雄 TWPort 限量觀察；觀察必須先有停止與保存規則。
- Commit：本次已驗證工作單元的 commit（`dev/foundation`）；提交後以 `git log -1` 取得雜湊
- 最終狀態：Completed（P5-WP4 驗證核心；儲存與入口仍待後續工作）

### CA-026 — Stage 3A：離線 MPB／TWPort Provider adapter

- 日期：2026-12-16；執行者：Codex（主 agent）
- 依據：Owner 指示進入 Stage 3A；`docs/planning/DEVELOPMENT_PLAN.md` P5-WP2/3；`HANDOFF.md` 任務卡；ADR-017／024／028
- 執行前 Git 狀態：`dev/foundation`，HEAD `25e9232`，工作樹乾淨
- 完成：既有 MPB reader 輸出船舶層級共用事件；新增 TWPort Big5 XML 離線解析及 type 5/6/7 時間欄位映射；保留原始時間、來源與問題代碼；同一批快照可去重並標記修訂；不推定船貨連結、不宣稱未知時區為 UTC；三份既有高雄樣本唯讀驗證
- 新增檔案：`services/logistics-collector/src/logistics_collector/normalization.py`、`providers/mpb/normalize.py`、`providers/twport/{__init__.py,reader.py,normalize.py}`、`tests/test_normalization.py`、`docs/development/11_OFFLINE_LOGISTICS_PROVIDERS_P5.md`
- 修改檔案：`services/logistics-collector/pyproject.toml`、`uv.lock`、`README.md`、`docs/development/07_PUBLIC_LOGISTICS_DATA_P5.md`、`docs/development/README.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`OPEN_QUESTIONS.md`、`HANDOFF.md`、`CODING_AGENT_LOG.md`；本機 `tmp/LEARNING_NOTES.md`（git-ignored）
- 測試／驗證：先前 `cd services/logistics-collector && uv run ruff check . && uv run ruff format --check . && uv run mypy src tests && uv run pytest -q`（80 passed、0 skipped／failed）；三份既有 TWPort XML 本機唯讀解析（65／74／31 列；98／265／122 個有時間值事件；INVALID_IMO 13／7／3）。前次自動核准審查點數不足時，以各元件 `.venv/bin/` 工具完成 804 passed、9 skipped、0 failed；後端非 endpoint 測試為 37 passed、7 skipped，24 個 endpoint 測試當時未完成。接手後重新執行 `scripts/check_all.sh` **完整通過：828 passed、9 skipped、0 failed**（十個元件；Ruff／mypy 全過；LLM import guard 0 違規）。各元件通過數依腳本順序：110、14、41、113、28、29、312、40、61、80。9 skipped 為未提供 DB URL 的選擇性整合測試（retrieval 2、backend 7）。另重新執行 `cd apps/backend && MSA_LLM_KILL_SWITCH=1 uv run pytest -q tests/test_endpoints.py`：24 passed、0 skipped／failed。`git diff HEAD --check`、`git diff --check`、`git diff --cached --check` 通過。
- 費用：未呼叫付費 API，未啟用雲端資源；本次新增 API／雲端用量為零
- 限制：樣本只有高雄一次擷取；來源時區、跨港 identity 與長期 freshness 未驗證；MPB 以檔名加列號作來源參照，重發檔案時不保證穩定；批次去重尚未持久化；Stage 3A 尚未全部完成。標準離線回歸的 9 個選擇性 DB 整合測試未執行。
- 後續閘門：持續收集／排程、外部資料下載、真實資料寫入與部署未獲本次授權
- Commit：本次已驗證工作單元的 commit（`dev/foundation`）；提交後以 `git log -1` 取得雜湊
- 最終狀態：Completed（P5-WP2/3 離線範圍；Stage 3A 其餘工作仍開放）

### CA-025 — P5-WP1：正式物流事件共用契約

- 日期：2026-12-16；執行者：Codex（主 agent）
- 依據：Owner 在對話核准 P5-WP1 本機契約與測試；ADR-028；`docs/planning/DEVELOPMENT_PLAN.md` P5-WP1
- 執行前 Git 狀態：`dev/foundation`，HEAD `816ff9d`，工作樹乾淨
- 完成：建立獨立 `packages/logistics-contracts` 0.1.0；Pydantic v2 船舶／貨件事件模型、原始與正規化事件代碼、PLN／EST／ACT、時間依據、來源與欄位血緣、修訂及去重鍵；匯出版本化 JSON Schema；加入 14 個離線測試及第十個 CI／全專案檢查元件；Stage 2 最後一項完成
- 新增檔案：`packages/logistics-contracts/pyproject.toml`、`uv.lock`、`src/logistics_contracts/{__init__.py,events.py,py.typed,schema_export.py}`、`schemas/{EventSubject,LogisticsEvent}.schema.json`、`tests/test_events.py`、`docs/development/10_LOGISTICS_EVENT_CONTRACT_P5.md`
- 修改檔案：`packages/logistics-contracts/README.md`、`.github/workflows/ci.yml`、`scripts/check_all.sh`、`DECISION_LOG.md`、`OPEN_QUESTIONS.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`docs/development/README.md`、`docs/development/02_ETA_PREDICTION_P5.md`、`docs/development/09_LOGISTICS_CONTRACT_READINESS_P5.md`、`HANDOFF.md`、`CODING_AGENT_LOG.md`；本機 `tmp/LEARNING_NOTES.md`（git-ignored）
- 測試／驗證：`cd packages/logistics-contracts && uv run ruff check . && uv run ruff format --check . && uv run mypy src tests && uv run python -m logistics_contracts.schema_export schemas && uv run pytest -q`（14 passed、0 skipped／failed）；`scripts/check_all.sh`（816 passed、9 skipped、0 failed，10 元件）；`git diff --check`（完成前檢查）
- 費用：離線測試；未呼叫付費 API，未啟用雲端資源；本次新增 API／雲端用量為零
- 限制：只有合成與公開欄位格式測試，未驗證真實貨件 ETA；TWPort 時區、跨港一致性仍 VERIFY；文件宣稱的船貨連結仍需後端驗證；持久化跨批次去重尚未實作
- 後續閘門：持續收集／排程、額外資料下載、新 schema／role／database、付費服務仍需另行授權
- Commit：本次 commit
- 最終狀態：Completed

### CA-024 — 調整 Stage 2 文件與建議呈現位置

- 日期：2026-12-16；執行者：Codex（主 agent）
- 依據：Owner 指示單次建議直接在對話回報，文件只保存決策、證據與實際完成事項
- 執行前 Git 狀態：`dev/foundation`，HEAD `99f51f2`，工作樹乾淨
- 完成：移除 Stage 2 證據文件中的單次方案比較、建議與核准請求；同步修正階段文件、索引、計畫、套件 README 與交接檔的描述；保留 CA-023 歷史紀錄和正式 Schema 的授權閘門
- 修改檔案：`docs/architecture/LOGISTICS_EVENT_CONTRACT_DECISION_BRIEF.md`、`docs/development/09_LOGISTICS_CONTRACT_READINESS_P5.md`、`docs/development/README.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`packages/logistics-contracts/README.md`、`HANDOFF.md`、`CODING_AGENT_LOG.md`
- 測試／驗證：文件與連結檢查、`git diff --check`；程式測試未執行（僅文件文字調整，沒有程式或測試變更）
- 費用：未呼叫付費 API，未啟用雲端資源；本次新增 API／雲端用量為零
- 限制：正式 P5-WP1 契約仍待 Owner 另行授權，尚未實作
- Commit：本次 commit
- 最終狀態：Completed

### CA-023 — Stage 2 物流事件契約前置判讀

- 日期：2026-12-16；執行者：Codex（主 agent）
- 依據：Owner 要求先完成 Stage 2 未完成事項直到需要決策；P5-WP1；ADR-017／018；`packages/logistics-contracts/README.md` 授權閘門
- 執行前 Git 狀態：`dev/foundation`，HEAD `fdb0a6c`，工作樹乾淨
- 完成：核對正式決議、業務到貨定義、現有 domain 契約、MPB 歷史與 KHH TWPort 三份既有樣本；提出限定範圍的正式契約決策簡報；同步開放問題、計畫、套件 README、階段文件與交接檔；Stage 2 正式 Schema 保持未完成
- 新增檔案：`docs/architecture/LOGISTICS_EVENT_CONTRACT_DECISION_BRIEF.md`、`docs/development/09_LOGISTICS_CONTRACT_READINESS_P5.md`
- 修改檔案：`OPEN_QUESTIONS.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`packages/logistics-contracts/README.md`、`docs/development/README.md`、`HANDOFF.md`、`CODING_AGENT_LOG.md`；本機 `tmp/LEARNING_NOTES.md`（git-ignored）
- 測試／驗證：`scripts/check_all.sh`（802 passed、9 skipped、0 failed，9 元件）；`scripts/secrets_status.sh`（kill switch 已設定）；三份既有 TWPort XML 之唯讀欄位計數及 `sha256sum`；`git diff --check`（完成前檢查）
- 結果：既有樣本分別有 65／74／31 筆船舶紀錄，全部具 `VISA_NO`；`IMO` 為 46／46／29 筆。Physical Arrival 與契約技術已有正式決議，無須重開。未定義或實作正式事件 Schema。
- 費用：未呼叫付費 API，未啟用雲端資源；本次新增 API／雲端用量為零
- 限制：樣本只有高雄一次擷取；無貨件連結與時區依據，不能驗證真實 Shipment ETA；正式 Schema、持續收集及新資料庫物件仍有授權閘門
- Owner 待決：是否核准決策簡報 §4 的限定 P5-WP1 契約實作（Option A），或延後／調整範圍
- Commit：本次 commit
- 最終狀態：Completed（前置判讀）；正式 Schema Blocked

### CA-022 — T6：混合檢索保留測試組調參

- 日期：2026-12-16；執行者：Codex（主 agent）
- 依據：Owner 核准 T6；ADR-027 指標；P3-WP3 後續；`docs/development/08_RETRIEVAL_BASELINE_P3.md` §6
- 執行前 Git 狀態：`dev/foundation`，HEAD `244a2ff`，工作樹乾淨
- 完成：新增 `retrieval-tune` CLI 與固定種子、按材料參數分組的調參／測試切分；比較 dense、等權 RRF、加權 RRF、僅含拉丁字詞時使用 BM25；以既有本機 BGE-M3 和合成資料向量運行；保留原搜尋預設值
- 修改檔案：`modules/spec_compliance/src/spec_compliance/cli.py`、`retrieval/tuning.py`、`tests/test_retrieval.py`、`modules/spec_compliance/README.md`、`docs/validation/RETRIEVAL_TUNING_SYNTHETIC.md`、`docs/development/08_RETRIEVAL_BASELINE_P3.md`、`docs/development/README.md`、`docs/planning/DEVELOPMENT_PLAN.md`、`HANDOFF.md`、`CODING_AGENT_LOG.md`；本機 `tmp/LEARNING_NOTES.md`
- 測試／驗證命令：`modules/spec_compliance/.venv/bin/pytest modules/spec_compliance/tests/test_retrieval.py -q`（16 passed、2 skipped）；從本機 secrets 載入 `MSA_INDEXER_DATABASE_URL` 後執行同命令（18 passed、0 skipped）；`scripts/check_all.sh`（802 passed、9 skipped、0 failed，9 元件）；`modules/spec_compliance/.venv/bin/msa-spec retrieval-tune --dataset data/synthetic/docs_standard --model-dir data/models/bge-m3 --report /tmp/retrieval_tuning_v1.md --json data/processed/retrieval_tuning_standard.json --db`（先載入本機 indexer URL，成功，無 parse error）；`modules/spec_compliance/.venv/bin/ruff check`、`modules/spec_compliance/.venv/bin/mypy`（通過）；`git diff --check`（完成前檢查）
- 結果：19 個調參參數組／10 個測試組；調參選 BM25 權重 0.5，但測試六格平均 0.896，低於等權 RRF 的 0.913；Latin-only 與等權 RRF 在此資料相同。未採用調整後權重。
- 費用：離線本機模型及資料庫；未呼叫付費 API，未啟用雲端資源
- 限制：只用 SYNTHETIC 文件與 agent 撰寫查詢，family 測試僅 10 個獨立問題；V9 公開文件與付費模型比較仍未執行。首次運行因選用 `sentence-transformers` 未安裝而停止，之後從離線 lockfile cache 恢復並成功重跑。
- Commit：本次 commit
- 最終狀態：Completed

### CA-021 — T5：更新 ETA／缺料合成資料基準

- 日期：2026-12-16；執行者：Codex（主 agent）
- 依據：Owner 核准 T5、T6 及 V9 指標；HANDOFF T5；CA-016 後續；ADR-027
- 執行前 Git 狀態：`dev/foundation`，HEAD `64db99b`，工作樹乾淨
- 完成：產生器 0.2.0 的 standard 與 seeds 1–3 資料集；重跑 ETA 與缺料報告；保留 0.1.0 報告為 `_V010.md`；將 Owner 核准的主要指標記入範圍、決策與開放問題，V9 仍 OPEN
- 修改檔案：`PROJECT_SCOPE.md`、`DECISION_LOG.md`、`OPEN_QUESTIONS.md`、`HANDOFF.md`、`CODING_AGENT_LOG.md`、`docs/development/README.md`、`docs/development/02_ETA_PREDICTION_P5.md`、`docs/development/03_SHORTAGE_RISK_P6.md`、兩份更新及兩份封存的 `docs/validation/*EVALUATION_SYNTHETIC*.md`；本機 `tmp/LEARNING_NOTES.md`
- 測試／驗證：`scripts/check_all.sh` 修改前通過（800 passed、9 skipped、0 failed）；產生器 4 次成功（39,332／42,004／44,428／39,004 筆）；`msa-eta evaluate` 7,100 個 predictions 成功；`msa-eta predict` 3 次成功（888／1,005／848 筆）；`msa-shortage evaluate` 645 pairs 成功；`git diff --check`（完成前檢查）
- 主要結果：Available-to-Use empirical MAE 3.52 d、P80 coverage 86.2%（n=1,491）；Physical Arrival empirical MAE 3.35 d、P80 coverage 86.8%（n=1,365）；ETA-covered 缺料 Brier 0.0330，P50 comparator 0.0404（396 pairs）。全部是 SYNTHETIC 評估。
- 費用：未呼叫付費 API；未啟用雲端資源
- 限制：Port disruption 長度採 PUBLIC_PROXY 校正，但 enterprise 資料與標籤仍為合成；沒有真實預測效度。Stage 2 正式物流契約仍有 Owner 閘門。
- Commit：本次 commit
- 最終狀態：Completed

### CA-020 — 統一進度代號導航與現況對照

- 日期：2026-12-16；執行者：Codex（主 agent）
- 依據：Owner 指出 Stage、T、V 代號混用，難以追蹤整體進度；既有 Stage 清單、開發計畫與交接任務卡
- 執行前 Git 狀態：`dev/foundation`，HEAD `c153db0`，工作樹乾淨
- 完成：在 `docs/development/README.md` 加入代號定義、各能力對照與現況；從 `HANDOFF.md`、本紀錄及 foundation 階段文件連到該索引；說明目前只有 T1～T6，V9 是驗證問題
- 修改檔案：`CODING_AGENT_LOG.md`、`HANDOFF.md`、`docs/development/README.md`、`docs/development/00_FOUNDATION_P0_P1.md`；另更新本機未追蹤的 `tmp/LEARNING_NOTES.md`
- 測試／驗證：文件一致性與 `git diff --check`；程式測試未執行（只改文件與進度導航）
- 費用：未呼叫付費 API，未啟用雲端資源
- 限制：沒有改動產品決策、授權閘門或原 Stage 清單；T5／T6 與 V9 主要 k 仍待 Owner 決定
- Commit：本次 commit
- 最終狀態：Completed

### CA-019 — 修正開發文件索引的過期授權狀態

- 日期：2026-12-16；執行者：Codex（主 agent）
- 依據：Owner 要求先更新 README；`HANDOFF.md` §4、ADR-023～026、CA-014～017
- 執行前 Git 狀態：`dev/foundation`，HEAD `96958fc`，工作樹乾淨
- 完成：修正 `docs/development/README.md` 中已完成的本機 PostgreSQL／pgvector、BGE-M3、FastAPI 與 D4～D6 授權狀態；同步修正 `06_BACKEND_SKELETON_P9.md` 中過期的 persistence proposal 和下一步措辭；更新交接檔與本紀錄
- 測試／驗證：`scripts/check_all.sh` 在修改前通過（exit 0；9 元件，合計 800 passed／9 skipped，跳過者為選用 DB 測試）；`scripts/secrets_status.sh` 只顯示狀態，kill switch 為 SET；修改後執行 `git diff --check`（結果見本紀錄完成報告）
- 費用：未呼叫付費 API，未啟用雲端資源
- 限制：僅修正文件狀態，不變更任何授權閘門；T5／T6 與 V9 主要 k 仍待 Owner 決定
- Commit：本次 commit
- 最終狀態：Completed

### CA-018 — Owner 工作偏好寫入 AGENTS.md、Codex 交接、補齊本紀錄

- 日期：2026-12-16；執行者：Claude Code（主 agent）
- 背景：Owner 要把工作交接給 Codex，並詢問本紀錄是否已是最新
- 完成：
  - `AGENTS.md` §13：準企業級品質、commit／push 節奏、決策時說明概念並維護 `tmp/LEARNING_NOTES.md`。前兩項原本只存在 Claude 私有記憶，第三項是 Owner 2026-12-16 的新指示（`22993e2`）
  - `HANDOFF.md`：列出等待 Owner 回覆的兩個問題（V9 主要 k 值；是否開始 T5／T6）
  - 交接 prompt `tmp/CODEX_HANDOFF_PROMPT.md`（`tmp/` 不進 Git，只存在本機）
  - 補齊本紀錄：§A 依 CA-009～017 的證據勾選或加註，§B 填入實際 commit，§D 更新為目前的下一步（見 A 節的「流程調整紀錄（2026-12-16）」）
- 測試：未執行，原因是只改文件，沒有改程式碼
- 限制：`tmp/` 的學習筆記與 prompt 只存在本機；Codex 若在其他機器上執行會看不到
- Commit：`22993e2`＋本次 commit

### CA-017 — T3：檢索 baseline（P3-WP3）

- 日期：2026-12-16；執行者：Claude Code（主 agent）
- 依據：P3-WP3、A3、B6 Q2、ADR-024／025／026；Owner 核准建立 indexer 登入帳號（2026-12-16）
- 完成：
  - 登入帳號 `msa_indexer`（屬於 `msa_indexer_rw`）：只能在 retrieval 新增與讀取；已驗證無法修改、刪除，也無法存取 audit；`MSA_INDEXER_DATABASE_URL` 存在 repo 外的機密檔
  - `spec_compliance.retrieval`：BM25、EmbeddingProvider 介面（測試用 stub、本機 BGE-M3、只經 gateway 的付費 provider，未呼叫）、RRF 混合、pgvector 儲存（只能新增、只收合成資料、chunk id 依文件版本產生）、評估（相關性取自產生器的正確答案，而非 parser）
  - CLI `msa-spec retrieval-eval`；可選安裝 `local-embeddings`（PyTorch CPU）
  - `msa_dev` 已寫入 standard 合成資料集：375 份文件、3,201 段、3,201 個向量、1 筆評估紀錄
  - 報告 `docs/validation/RETRIEVAL_BASELINE_SYNTHETIC.md`
- 結果（SYNTHETIC，document 任務 Recall@5）：BM25 en 0.952／換句話說 0.502／中文 0.000；BGE-M3 0.993／0.977／0.986；混合 0.995／0.960／0.986。HNSW 與精確搜尋的 top-10 一致率 0.966
- 發現：未加權的 RRF 在換句話說的查詢上比單用向量差（Recall@1 0.546 對 0.602）
- 測試：`scripts/check_all.sh` 9 元件全過（spec_compliance 310 passed／2 skipped）；有 DB 時 retrieval 的 2 個 DB 測試通過、backend 68 passed
  - 調整：DB 測試原本假設檢索資料表是空的，寫入正式評估資料後失敗 2 個；改為只檢查測試自己寫入的資料列（backend 測試加上 document_key／model_key 條件；retrieval 測試改用不同 seed 產生的新文件版本），驗證內容不變
- 費用：API 0、雲端 0；本機 CPU 嵌入 1,762 秒（約每秒 1.8 段，比先前探測的每秒 5.9 段慢）；記憶體峰值未量測（監測腳本失敗）
- 限制：只用合成資料；查詢文字由 agent 撰寫；V9 的主要 k 值尚未決定（C7）；混合檢索的權重尚未調整
- 更正（同日補記）：上方「記憶體峰值未量測」有誤。監測腳本其實有完成，只是比評估晚結束；實測峰值約 2.4 GB RSS（每秒取樣一次，含 uv 外層程序，屬近似值）
- Commit：見任務索引

### CA-016 — T2b：以 99641 校正合成資料參數（P2-WP4 延伸）

- 日期：2026-12-16；執行者：Claude Code（主 agent）
- 依據：HANDOFF T2b；`MPB_99641_PROFILE.md` §10；ADR-026（排除 26 個偏低月份）
- 完成：
  - `services/logistics-collector`：`providers/mpb/calibration.py`、`msa-logistics calibrate-mpb`、報告 `docs/research/logistics/MPB_99641_CALIBRATION.md`（可逐位元組重現）
  - 方法：全國貨櫃船每日到港量 ≤ 前後 14 天中位數的 0.6 倍即視為異常日；相隔 ≤1 天的異常日合併為一段；排除農曆年與偏低月份；另做門檻 0.5／0.7 的敏感度分析
  - 結果：18 段（約每年 4.5 次），長度 1／2／3 天；各門檻合計 1～4 天
  - `packages/synthetic-data` 0.2.0：`scenario.port_disruption_length` 由 ASSUMPTION 2-4-9 改為 PUBLIC_PROXY 1-2-4 天
  - 不校正：農曆年（產生器模擬的是出口國停工，此資料觀察不到，且排除後只剩 2 年可用）；船舶停港時間（產生器沒有模擬）
  - 測試調整：`test_all_assumption_based_in_this_version` 是 0.1.0 專屬的檢查，改為 `test_only_calibrated_parameters_are_public_proxy`（只允許該參數為 PUBLIC_PROXY，且必須引用報告），屬於更嚴格的檢查
  - 依賴 synthetic-data 的 4 個 module 的 uv.lock 已更新
- 測試：`scripts/check_all.sh` 9 元件全過（synthetic-data 113、logistics-collector 68、backend 61＋7 skipped）
- 限制：全國資料合併所有港口，單一港口事件會被稀釋；到港量是港口狀況的替代指標，不代表貨物延誤；ETA／缺料驗證報告仍是 0.1.0 產生器的結果，需重跑
- Commit：見任務索引

### CA-015 — 持久化基礎：角色、schema、稽核表、檢索資料表（ADR-026）

- 日期：2026-12-15；執行者：Claude Code（主 agent）
- Owner 指示：「1～9 依照你的建議，99641 偏低月份先排除」→ ADR-026（第 7 項採用雜湊鏈、第 8 項 checkpoint 另開 `agent_state` schema，由主 agent 定案並記錄）
- 完成：
  - `apps/backend/db/bootstrap.sql`：角色、9 個 schema（擁有者 msa_migrator）、預設權限；不設定任何密碼
  - Alembic（只寫 SQL）：0001 `audit.event`（只能新增、雜湊鏈、`verify_chain()`）、0002 檢索資料表（pgvector HNSW）、0003 鎖住版本表
  - 已套用至本機 `msa_dev`（head 0003）；`MSA_MIGRATOR_DATABASE_URL` 寫入 repo 外的機密檔
  - 測試中發現權限缺口：PostgreSQL 15+ 資料庫擁有者自動擁有 public schema，應用程式帳號可建表 → 資料庫擁有者改為 msa_migrator，已修正
  - 99641 偏低的 26 個月份：排除（文件與交接已更新）
- 測試：backend 有本機 DB 68 passed；無 DB 61 passed／7 skipped（CI 路徑）
- 限制：雜湊鏈為竄改偵測而非防止；業務資料表待 P8-WP2；檢索 indexer 尚無登入角色
- Commit：見任務索引

### CA-013 — 99641 歷史資料讀取與分析（T2，P5-WP2 部分）【由 subagent 執行】

- 日期：2026-12-15；執行者：Subagent（Claude Opus 5.5）；主 agent 驗證與整合
- 依據：ADR-024(d)、ADR-025；Owner 核准下載 99641 與建立 `services/logistics-collector`
- 完成：MPB reader（CSV／ODS、Big5／UTF-8-BOM、依內容判斷格式）、內部模型 `MpbPortCall`（非共用契約）、CLI `msa-logistics profile-mpb`、報告 `docs/research/logistics/MPB_99641_PROFILE.md`（REAL_OBSERVED，船舶層級）
- 主 agent 驗證：範圍僅該元件與報告；無網路相關 import；加入 `scripts/check_all.sh` 與 CI 後在乾淨 worktree 全數通過（logistics-collector 62 passed）；重跑 CLI，報告與提交版本位元組完全相同
- 結果：81 檔、255,905 列、254,882 次不重複靠港；貨櫃船停港 P50 12.1 h／P90 27.6 h；2021-Q4 高峰 15.3 h；農曆年 7/7 年到港量下降
- 限制：26 個月檔筆數明顯偏低（疑似發布範圍改變，原因不明，待 Owner 決定）；無海運時間、無到港港口欄位、無貨物關聯
- 另：BGE-M3＋PyTorch CPU 實測（scratchpad 臨時環境，不進 repo）：1024 維、約 5.9 chunks/s、峰值記憶體約 2 GB、中文查詢可找到英文規格段落
- Commit：見任務索引

### CA-014 — FastAPI 後端骨架（T4）【由 subagent 執行】

- 日期：2026-12-15；執行者：Subagent（Claude Opus 5.5）；主 agent 驗證與整合
- 依據：ADR-023（D3 FastAPI、D4 程式位置）；HANDOFF T4；Owner 同意本輪平行切分
- 完成：`apps/backend`（/health、/ready、/version、/contracts/schema-version、/live-llm/probe）；停用開關預設開啟（fail-closed）；DB 密碼遮罩；持久化設計提案 `apps/backend/docs/PERSISTENCE_PROPOSAL.md`（PROPOSAL，未建任何資料表）
- 主 agent 驗證：範圍僅 `apps/backend`；未 import 模組內部或 LLM SDK；加入 `scripts/check_all.sh` 與 CI 後在乾淨 worktree 全數通過：contracts 110、llm-gateway 41、synthetic-data 113、eta 28、shortage 29、spec 296、action_recommendation 40、backend 58 passed／1 skipped（本機 DB 選擇性測試，CI 無 DB 故跳過；subagent 回報本機執行通過）
- 限制：psycopg 為 LGPL-3.0（僅作為函式庫使用）；停用開關需重啟才生效；持久化有 6 項待 Owner 決策
- Commit：見任務索引

### CA-012 — 規格合規端到端基準測試（P4-WP4 合成部分，HANDOFF T1）

- 日期：2026-12-15；執行者：Claude Code（主 agent）；同時進行中的 subagent：CA-013（T2）、CA-014（T4）
- 依據：ADR-006；DEVELOPMENT_PLAN P4-WP4；Owner 同意本輪平行切分
- 完成：
  - `spec_compliance.benchmark` 與 CLI `msa-spec benchmark`（`truth_spec`／`parsed_spec` 兩種模式）
  - 補上 18 個真實常見的欄位名稱同義詞（`parsing/labels.py`）：欄位覆蓋率 2069→2587／2587
  - 發現並修正安全缺口：規格書有未解析列時，需求會被默默漏掉，首次執行時產生 14 個誤判 PASS；新增「規格不完整則判定最多 NEEDS_REVIEW」防護（`ParseReport.unresolved_rows`、`verdict_outcome`），並以 mutation 測試確認
  - 報告 `docs/validation/SPEC_COMPLIANCE_BENCHMARK_SYNTHETIC.md`；格式規範 v1.1 澄清事項
- 測試：spec_compliance `uv run pytest` 296 passed（新增 7）；mutation：移除防護後 2 個測試失敗
- 結果（SYNTHETIC，standard 375 份）：truth_spec 檢查 2088/2088、判定 360/360、誤判 PASS 0；parsed_spec 檢查 2064/2088、判定 346/360、誤判 PASS 0（14 份因規格值 `150 typ. MPa` 無法解析而被防護降為 NEEDS_REVIEW）
- 限制：合成文件版面單一；例外條款未測；A8 門檻仍為暫定；後端核准流程尚需實作同一防護（P8-WP2）
- Commit：見任務索引

### CA-009 — 合成 COA／規格文件產生器（ADR-006、P4-WP2）【由 subagent 執行】＋交接文件、99641 下載

- 日期：2026-12-15；執行者：Subagent（Claude Opus 5.5）＋主 agent 驗證、整合；交接文件與下載由主 agent 執行
- 依據：ADR-006；DEVELOPMENT_PLAN P4-WP2；格式規範 `docs/data/SYNTHETIC_SPEC_DOCUMENTS.md`；Owner 指示（交接文件、核准下載 99641、記得更新本 log）
- 完成：
  - `synthetic_data.documents` 與 CLI `msa-synthetic documents`：SPEC／COA 的 PDF（reportlab）與 XLSX（openpyxl），16 種瑕疵各恰好 12 筆（standard），對照答案檔；同 seed 位元組一致
  - standard preset：375 份文件、預期判定 PASS 204／NEEDS_REVIEW 96／FAIL 60（subagent 回報）
  - 交接：新增 `HANDOFF.md`、`CLAUDE.md`（引用 AGENTS.md 與 HANDOFF.md）；AGENTS.md 新增 §10.3 及「每個 agent 都必須更新本 log」的規定
  - `scripts/set_secret.sh`（隱藏輸入寫入 API key）
  - 99641 下載：81 個月檔（2020-01～2026-10，資料集本身缺 2024-05），62 MB，manifest 含 SHA-256，git-ignored
- 主 agent 驗證：
  - 變更範圍僅 `packages/synthetic-data`；不 import `modules/`；無網路、無機密
  - 在乾淨 HEAD worktree 套用並重新 lock eta_prediction、shortage_risk、action_recommendation 後執行 `scripts/check_all.sh`：contracts 110、llm-gateway 41、synthetic-data 113、eta_prediction 28、shortage_risk 29、spec_compliance 289、action_recommendation 40（0 failed、0 skipped）
- 限制與待辦：
  - 產生器有 18 個欄位名稱解析器無法對應（例如 "Average thickness"、"Wafer size"、"Open circuit voltage (Voc)"），standard 集造成 104 個判定不一致；除此之外解析器＋規則引擎與預期完全一致（subagent 交叉檢查，主 agent 未重跑）→ HANDOFF T1
  - 與格式規範的偏差：乾淨的類別列預期 PASS／ALLOWED；PDF 指數寫成 ×10^15（內建字型缺上標 4–9）→ 規範文件待更新（T1）
- Commit：見任務索引

### CA-011 — 規則式行動建議（P8-WP1）【由 subagent 執行】

- 日期：2026-12-15；執行者：Subagent（Claude Opus 5.5，第一次誤觸停止後由 Owner 指示重新啟動）；主 agent 驗證與整合
- 依據：DEVELOPMENT_PLAN P8-WP1；PROJECT_SCOPE §9；契約 0.4.0
- 完成：新模組 `modules/action_recommendation`（7 條規則、CLI `msa-recommend generate|evaluate`、40 個測試）
- 主 agent 驗證：
  - 變更範圍僅該模組；src 只 import `domain_contracts`；無網路、無機密；無任何 APPROVED 輸出
  - subagent 的 uv.lock 依賴未提交的 synthetic-data 變更，已在乾淨 HEAD worktree 重新 lock
  - 加入 `scripts/check_all.sh` 與 CI matrix 後，在乾淨 worktree 執行 `scripts/check_all.sh`：contracts 110、llm-gateway 41、synthetic-data 70、eta_prediction 28、shortage_risk 29、spec_compliance 289、action_recommendation 40（0 failed、0 skipped）
  - 評估數字為 subagent 回報（SYNTHETIC），主 agent 未重跑評估
- 限制：recall 等同風險分級本身；無成本資料；SupplierMaterial 無 id；高壓情境下建議數量多
- Commit：見任務索引

### CA-010 — 數位 PDF／Excel 解析與結構化切塊（P3-WP2）【由 subagent 執行】

- 日期：2026-12-15；執行者：Subagent（Claude Opus 5.5）；主 agent 驗證與整合
- 依據：DEVELOPMENT_PLAN P3-WP2；ADR-005（數位 PDF／Excel，不做 OCR）；格式規範 `docs/data/SYNTHETIC_SPEC_DOCUMENTS.md`
- 完成：`modules/spec_compliance/src/spec_compliance/parsing/`（pdfplumber／openpyxl）、CLI `msa-spec parse`、118 個新測試（fixtures 於測試時產生，未提交二進位檔）
- 主 agent 驗證：
  - 變更範圍僅 `modules/spec_compliance`；無網路、無機密、無 PyMuPDF（AGPL）；依賴授權 MIT／BSD／Apache-2.0
  - 抽查：量測值為 DETERMINISTIC_PARSER、規格僅產生 DRAFT、供應商判定欄不參與合規
  - 在乾淨 HEAD worktree 套用變更後執行 `scripts/check_all.sh`：contracts 110、llm-gateway 41、synthetic-data 70、eta_prediction 28、shortage_risk 29、spec_compliance 289（0 failed、0 skipped）
- 備註：worktree 隔離未生效，subagent 直接在主工作目錄作業；路徑互不重疊，已逐檔確認
- 限制：尚未以產生器實際輸出做端到端驗證（待 CA-009）；無邊框 PDF 表格限左對齊；標籤同義詞為假設
- Commit：見任務索引

### CA-008Q — 四眼原則 demo 設定、階段開發文件（docs/development）

- 日期：2026-12-15；執行者：Claude Code（主 agent）
- Owner 指示：「demo時關閉四眼原則」；「補 documentation 在 docs folder，每完成一個階段記錄完成事項與方法，並寫入 agents.md」
- 完成：
  - `RequirementWorkflow(four_eyes=False)` 自我核准時於稽核紀錄附註 `four-eyes disabled (demo profile, ADR-021)`；新增 2 個測試案例
  - DECISION_LOG §E 新增 ADR-020（樂觀上界）、ADR-021（四眼原則 demo 關閉）、ADR-022（開發流程規則）
  - AGENTS.md 新增 §10.2 階段開發文件規則；§11 第 10 點、§12.1 `docs/` 列同步更新
  - 新增 `docs/development/README.md` 及 00–04 五份階段文件；DEVELOPMENT_PLAN 進度表更新
- 測試：`scripts/check_all.sh` 全數通過（見本次 commit 訊息）
- 限制：subagent 任務 CA-009／CA-010 進行中；CA-011 subagent 被使用者中止，待 Owner 指示
- Commit：見任務索引

### CA-008A — Spec Compliance：契約、單位正規化、規則引擎、審核流程

- **日期／時間：** 2026-12-15
- **Agent／Model：** Claude Code／Claude Opus 5.5（主 agent 執行；§8.1 平行規則從 Part B 開始實施）
- **任務目標：** P3-WP1、P3-WP5、P4-WP1，完全離線。
- **執行前 Git 狀態：** `dev/foundation` @ `6d8fc26`
- **新增檔案：**
  - `packages/domain-contracts/src/domain_contracts/spec.py`、`tests/test_spec.py`、6 個新 schema
  - `modules/spec_compliance/**`
- **修改檔案：**
  - `domain_contracts/base.py`（0.3.0）、`transitions.py`、`schema_export.py`、所有 schema（版本號）
  - CI、`check_all.sh`、README、`modules/README.md`、`DEVELOPMENT_PLAN.md`
- **刪除檔案：** 無
- **主要實作內容：**
  - 規格條款契約：`value_kind`；typical 值不能成為限制。
  - 例外條款、量測值與證據、檢核結果、判定、稽核紀錄。
  - 單位正規化：Decimal 精確換算；不認得或大小寫有歧義的單位一律拒絕。
  - 數值文字解析，以及區間式規則引擎。
  - 審核流程：只有人可以改狀態；四眼原則；只能追加的 Audit Trail。
  - 五種材料的參數目錄（ASSUMPTION）。
- **測試／驗證命令：** `scripts/check_all.sh`；在 `rules.py` 植入 4 種缺陷，做 mutation 檢查。
- **測試結果：** contracts 97、gateway 41、synthetic-data 70、eta 28、shortage 29、spec_compliance 170，全數 passed。
  - A8 單位／邊界測試 100%。
  - 2,000 個隨機案例中，「缺少關鍵資料卻判 PASS」為 0。
  - 4 種植入缺陷都被測試抓到。
- **未完成項目／限制：** 文件解析（Part B）；檢索與 LLM 擷取需要授權；持久化屬於 backend（D3）。
- **風險與待 Owner 決策：** 四眼原則預設開啟；單人 demo 可以關閉，但需要你同意。
- **Commit：** `32da608`
- **最終狀態：** Completed

### CA-007b — 缺料樂觀上界

- **日期／時間：** 2026-12-15
- **主要實作內容：** 依 Owner 決策新增 `*_optimistic` 欄位，假設沒有 ETA 的供給會在 PO 需求日到貨。
- **測試結果：** shortage_risk 29 passed。
  - UNKNOWN 供給組：保守值 57.1%、樂觀值 30.2%、實際 32.5%（SYNTHETIC）。
- **Commit：** `c25e169`
- **最終狀態：** Completed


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

## D. 下一個預定任務：Owner 檢視 SPEC 網站版（stage 28）

> CA-192（2027-01-02）：Codex 任務 3 完成並凍結程式 `6527470`。下一步是任務 4：在獨立標註完成後，依 Owner 的 US$0.10 上限對全新 200 封合成信只做一次讀信盲測；任務 4 完成前不改凍結範圍。另有任務 5 比對試算十題，不能與任務 3／4 並行。既有效能測試全套超時限制詳見 CA-192 紀錄。

> 2027-01-02：Owner 同意開啟本機 Copilot 的 AI（總上限 US$0.10）和讀信再盲測一次（新增上限 US$0.10），並改由 Codex 執行。五份任務提示詞在 `/workspace/followup-qa/codex/`（Git 之外），順序見 `HANDOFF.md`。尚未執行。

> CA-191（2027-01-02）：AI 試用完成。下一步等 Owner 決定：Copilot 是否開啟 AI、讀信是否用新訊息再盲測一次；等 Codex 交試算十題後由主代理比對。

> CA-190（2027-01-02）：信件評分、Copilot 與缺料個案完成。下一步等 Owner 決定：AI 讀信測試、Copilot／個案的模型試用（`docs/planning/ASSISTANT_TRIAL_PLAN.md`）、試算十題手算由誰做。

> CA-188（2027-01-02）：產銷試算與待驗貨算法完成。下一步：用 Codex 的 30 封信評分一次，然後做 Copilot 與個案 Agent（ADR-076）；試算的十題獨立手算待安排。

> CA-186（2027-01-02）：低輸出流程已記在 `AGENTS.md` §8.3 與 stage 37；未減少驗收或文件。下一步工作卡仍依 CA-185；若要省略必要檢查或紀錄，先取得 Owner 決定。

> CA-185（2027-01-01）：下一步為 Codex 撰寫虛擬信件（`docs/planning/VIRTUAL_MAIL_BRIEF.md`）後評分一次；同時可做產銷試算（`docs/planning/PRODUCTION_TRIAL_DESIGN.md`）。AI 讀信測試待 Owner 核准費用。

> CA-184（2027-01-01）：ADR-075 兩項錯誤已修正並在隔離服務驗收；`msa_erp_demo` 停在 2027-01-14 07:40 原始狀態。Owner 目前的 8790 尚需協調重啟以載入 API 修正；網站 `feat/followup` 不推送。下一步仍是 Owner 本機試用 stage 36 §10.1，再依既有授權繼續。

> CA-182（2027-01-01）：ADR-075 網站版 ERP 模擬與審查修正已完成，`msa_erp_demo` 停在 2027-01-14 07:40 原始狀態。下一步：Owner 在本機試用 stage 36 §10.1 的新頁面；之後才依 ADR-071 討論第 4 階段。網站 `feat/followup` 不推送，部署與真實 ERP 均需另行授權。

> CA-181（2027-01-01）：ADR-074 操作台與重新讀取已完成，`msa_erp_demo` 停在 2027-01-14 原始狀態。下一步：Owner 在本機試用 stage 36 §10 的流程；之後才依 ADR-071 討論第 4 階段。網站 `feat/followup` 不推送，部署與真實 ERP 均需另行授權。

> CA-179（2027-01-01）：ADR-073 第 1～4 步完成（只在本機）。下一步：Owner 試用；Owner 決定讀信 AI 計畫；之後 ADR-071 第 4 階段。
>
> CA-174（2026-12-31）：物料跟催已從模擬 ERP 讀資料，會議模式七頁與資料來源頁完成（CA-175，只在本機）。下一步：Owner 試用；Owner 決定讀信 AI 計畫；之後 ADR-071 第 4 階段（規格信件、料件匯入、Copilot 帶路）。
>
> CA-169（2026-12-31）：追供應商工具的修正與四輪 QA 完成。下一步：Owner 在本機試用（合成資料）；Owner 決定讀信方式（規則或 AI，付費測試須另外同意）；之後第 4 階段（規格信件與料件匯入）。

> CA-164（2026-12-31）：公差、AI 數值帶入、重複判讀已公開（ADR-070；服務 `6100fa59dd51`、網站 `ba6e267`）。待 Owner：在公開版實際執行一次 AI 並試「再判讀一次」；決定是否開始抵達時間預測（CA-150）。
>
> CA-163（2026-12-30）：Control Tower 起始畫面與返回鍵已公開（網站 `1a39ce4`，含 CA-160 至 CA-162 的網頁）。下一步待 Owner 決定：在 Cloud Shell 部署服務 `0c5e952ddb0d`（stage 30 §5 第 2 步）。
>
> CA-162（2026-12-30）：返回邏輯與首頁精簡在本機完成（網站 `a754304`），與 CA-160、CA-161 一起待 Owner 同意公開。
>
> CA-161（2026-12-30）：首頁三份示範在本機完成（網站 `3b83fba`、`2d5ff73`），待 Owner 同意公開。
>
> CA-160（2026-12-30）：部署前的免費檢查完成。待 Owner 決定是否上線：先推送網頁（`1aa610f`），再由 Owner 在 Cloud Shell 部署服務 `0c5e952ddb0d`（stage 30 §5）。
>
> CA-158（2026-12-30）：網站「新增材料」的兩項修改已公開（網站 `main` `29cd2cd`）。鐵與氧化鐵不加專屬提示（Owner 決定）；上線前仍缺 `UNIT_BY_MODEL` 的說明文字。

> CA-157（2026-12-30）：盲測發現的三個問題已在本機修正，98 份已知文件免費重測沒有退步。待 Owner 決定：是否準備上線。上線前網站要補 `UNIT_BY_MODEL`、`OTHER_CHEMICAL_FORM` 的說明文字。

> CA-159（2026-12-30）：可讀性重構第 1–3 項完成，輸出不變。第 4 項等下次修改 AI 檢查時再做。

> CA-156（2026-12-29）：AGENTS.md §5.1 已加入。待 Owner 決定：盲測（CA-155，ADR-068）執行後，是否做可讀性重構。盲測前不改程式。

> CA-155（2026-12-29）：本機版盲測通過（TI-2 有保留）。待 Owner 決定：先修「不具承諾」聲明等問題，或直接準備上線。網站仍是 `76a7601`；沒有未看過的文件了。

> CA-154（2026-12-29）：解法 1、2、3 已在本機版，66 份已知文件的回歸通過。待 Owner 決定：是否蒐集新文件做盲測，再談上線。網站仍是 `76a7601`。

> CA-153（2026-12-29）：「先問全文聲明」已在本機版，回歸未通過（剩 CE-2 的 4 項）。待 Owner 決定：是否實作「由 AI 從清單選單位」、「兩種單位並列」與「有參考聲明時改由人決定」。網站仍是 `76a7601`。

> CA-152（2026-12-29）：A/B 測試完成。待 Owner 決定：是否把「先問全文聲明」建入本機版並用 66 份已知文件回歸測試。

> CA-151（2026-12-28）：最終盲測完成，未通過（參考值被當成保證值 11／90）。SPECGUARD 維持凍結；下一步待 Owner 決定：ETA 資料下載與開發計畫。

> CA-150（2026-12-28）：到貨預測的公開資料來源已查證。下一步待 Owner 決定：正式下載並寫開發計畫；SPECGUARD 凍結與最終盲測。
>
> CA-149（2026-12-27）：範例的新回答與部署包完成。後端已由 Owner 更新（步驟 1）。網站已更新並切換為 A＋B 設計（步驟 2、3），上線完成。公開網站的 AI 判讀已測通。待 Owner：更換 AI 密碼、確認 OpenAI 用量上限。
>
> CA-142（2026-12-26）：第二種設計已接上本機網站。下一步待 Owner：檢視畫面；之後才是本機付費試用自己的文件，再來是部署（各需另外同意）。
>
> CA-141（2026-12-26）：三項修正完成。下一步待 Owner 決定：在本機把第二種設計接上網站畫面，或蒐集全新材料的文件再盲測。
>
> CA-140（2026-12-26）：第二種設計盲測達標。下一步待 Owner 決定：先修「實測值當成保證值」等問題，再做網站畫面與部署；新材料需另收新文件。
>
> CA-139（2026-12-26）：警告已分兩級。下一步待 Owner 決定：用沒看過的第 2 半（18 份）付費盲測一次。
>
> CA-138（2026-12-26）：第二種設計已在本機完成。下一步待 Owner 決定：警告分級，再用沒看過的第 2 半（18 份）付費盲測一次。
>
> CA-120（2026-12-25）：新的 26 份真實文件已鎖定，程式凍結於 `802bd86`；付費盲測已完成（CA-121）：26 %，未達標。缺陷已在本機修正（CA-122）。下一步待 Owner 決定：第三批新文件與付費盲測，或部署。
>
> CA-117（2026-12-25）：等 Owner 看本機版並決定是否部署；正式成績需要沒看過的真實文件與核准的付費盲測。
>
> CA-116（2026-12-25）：規則版與 AI 版在真實文件都未達實用程度；等 Owner 決定「身分不明的數值」是否改為顯示給人選擇。
>
> CA-112（2026-12-24）：已上線；等 Owner 在正式網站確認材料儲存。
>
> CA-109（2026-12-24）：等 Owner 核准部署與開啟登入（stage 34 §7）。
>
> CA-108（2026-12-24）：等 Owner 測試真實登入；Codex 標記 24 份公開文件後，經 Owner 核准用 0.5.0 評分一次。

> CA-107（2026-12-24）：等 Owner 建立 Google 登入代號，並決定是否改進讀取規則（M3 發現）。

> CA-106（2026-12-24）：等 Owner 審核登入提案、決定 `ZZ_TEST`、提供公開背板規格書（M3）。

> CA-105（2026-12-24）：材料設定 M2 完成。下一步 M3（用背板實測）；須先由 Owner 核准付費上限，並決定是否刪除兩筆 `ZZ_TEST`。

> CA-104（2026-12-24）：材料設定 M1 完成。下一步 M2（四步驟新增材料、試用模式、名稱確認）；付費 AI 呼叫前須由 Owner 核准上限。

> CA-101（2026-12-24）：RAG R2 完成。下一步由 Owner 決定是否核准 R4（付費；建議先比「整份範圍直接讀」與「檢索」），並檢視 SpecGuard 新版畫面。

> CA-094（2026-12-23）：即時 AI 已公開。下一步：Codex 重做獨立測試集樣品，審查通過後製作，再評估凍結的現行版本（付費須核准）。
>
> CA-092（2026-12-23）：網站已公開。下一步由 Owner 測試 AI 密碼流程，並決定舊網址的處理方式（stage 30 §7）。以下為上線前的紀錄。

> CA-077 已在本機完成規則版與 AI 版預覽。Owner 檢視並調整需求後，才準備部署（容器映像、Cloud Run、Cloudflare 設定、費用上限），每一步都須核准。AI 版（步驟 5，stage 29）離線部分已完成；V7／V8 通過，60 份試驗未達停止條件（CA-080）；核對已改為兩級並排除掃描檔（CA-081、CA-082），盲測已通過（CA-083），AI 頁面已在本機以重播模式串接（CA-084），待 Owner 檢視。擷取器 0.4.0 維持凍結（ADR-039）。

## E. 每次 Agent 結束時的標準回報
1. 實際完成與未完成項目。
2. 新增、修改、刪除檔案清單。
3. 測試／驗證命令與結果；未執行也需說明。
4. Git diff 摘要與未提交變更。
5. 風險、假設與待 Owner 決策事項。
6. 建議下一個最小可執行任務。
