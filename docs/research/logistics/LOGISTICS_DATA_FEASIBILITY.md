# Technical Feasibility Assessment：Maritime & Inbound ETA Data Strategy

- 產品：Material Supply Assurance Platform
- 評估日期：2026-12-15
- 範圍：只做研究、架構評估與技術可行性分析。沒有實作、沒有建立 Collector、沒有修改既有架構，也沒有任何付費或註冊操作。
- 前置文件：
  - [../docs/FINDINGS.md](../docs/FINDINGS.md)：AISstream 調查（服務 2026-12-31 關閉）
  - [../docs/AIS_SOURCE_RESEARCH.md](../docs/AIS_SOURCE_RESEARCH.md)：AIS 來源、台灣港務資料、授權分級、成本

**證據等級**

| 標示 | 意義 |
|---|---|
| **[V] Verified** | 已讀官方頁面或論文摘要原文 |
| **[P] Partially Verified** | 二手引用、搜尋摘要，或廠商自述但沒有方法說明 |
| **[U] Unverified / Unknown** | 找不到公開證據，不做推測 |

**本報告的限制**：目前工作目錄只有空的 `ais-collector` repo，看不到 Material Supply Assurance Platform 的既有程式與資料。關於既有架構與內部資料的描述，都依照 Owner 提供的任務說明。

---

## 0. Executive Summary

### 0.1 九個核心問題

**Q1. ETA Prediction 真正需要哪些物流資料？**

依重要性排列：

1. **內部交易與作業紀錄（最重要）**
   - PO／PO Line、供應商承諾交期、出貨通知（ASN）、B/L 或 booking 號碼
   - Forwarder／Supplier 提供的里程碑：裝船、開航、到港
   - 工廠收貨、IQC、QA 放行時間戳
   - 「收貨 → 放行」與「到港 → 到廠」兩段時間，**外部資料完全無法取代**，而 Available-to-Use ETA 這個主要 KPI 正是由這兩段決定。
2. **到港事件（台灣港口）**：實際到港、靠泊、離港時間，用來校正海運段與量測港口等待時間。
3. **船期**：計畫開航與到港時間（ETD／ETA）。
4. **AIS 航跡**：非必要，只能作為選配的增強特徵（見 Q2）。

**Q2. AIS 是否必要？**

**不必要。** 理由如下：

- AIS 只改善「船已開航、距到港 3 天以上」的海運段 vessel ETA。
- 對出發前、通關、內陸、收貨與 IQC／QA 段沒有幫助。
- 要用 AIS 預測某一批貨，前提是能確定 Shipment 在哪一艘船上（必須有 B/L → vessel／voyage 的對應），而這在轉運與甩櫃時經常出錯。

可替代的資料：

- 歷史 lead time（依供應商 × 航線 × 季節）
- Forwarder／carrier 里程碑
- 台灣港務的進港預報與實際到港紀錄（免費）
- 船公司的 carrier ETA

**Q3. 哪些來源實際支援台灣相關航線？**

| 狀態 | 來源 |
|---|---|
| **Verified** | 台灣港務公司 XML（高雄、基隆、台中；進港預報、實際靠泊與離港、前一港、代理、進港目的）；航港局 99641 月報（2020 年起實際進出港，含 MMSI、IMO） |
| **Partially Verified** | AISHub 在台灣有 9 個站；Terminal49 列出長榮、陽明、萬海的追蹤支援（偏重北美市場） |
| **Unverified** | 所有宣稱全球覆蓋的商業 AIS 與貨櫃追蹤服務，在台灣進口航線上的實際覆蓋 |

**Q4. 哪些來源有足夠歷史資料，可以建立 ETA Model？**

- **免費且已驗證**：
  - 航港局 99641：2020-01 起的實際進出港紀錄。
  - 你們自己的歷史 PO、Shipment 與收貨紀錄（需盤點）。
- **付費**：
  - Kpler／MarineTraffic：AIS 自 2010 或 2015 年起，port calls 自 2015 年起。
  - VesselFinder 歷史：2009 年起，需詢價。
  - Datalastic：2021-08 起。
  - MyShipTracking：最近 2 年。
- **貨櫃追蹤 API**：能否回查已完成的 shipment，**未驗證**（Vizion 宣稱可以，屬 [P]）。
- **台灣港務 XML 本身沒有歷史資料**，只能從開始收集那天起累積。

**Q5. 如何把物流資料正確關聯到 Shipment／Shipment Line？**

- 主鍵鏈：PO Line → Shipment Line → **B/L／booking／container 號碼**（由 ASN 或 forwarder 提供）→ carrier 的 vessel／voyage → 船舶 IMO → 港口事件（以 IMO 或呼號比對）。
- **最脆弱的環節是「B/L → 實際承運船舶」。** 轉運、甩櫃與換船都會讓這個對應失效，必須以事件為準持續更新，不能只在訂艙時記錄一次。
- 詳見第 3 節。

**Q6. 相較於 Non-AIS 資料，AIS 是否帶來可量化的改善？**

- 文獻中**沒有**直接比較「AIS」與「Non-AIS」的研究。
- 船舶層級：AIS 加 port data 的 ML 模型，比船報 ETA 的 MAE 降低約 20–55%（香港、鹿特丹研究，[V]／[P]）。
- 但距到港 3 天內，船長回報的 ETA 與 ML 模型相當，甚至更好（[P]）。
- Shipment 層級：MIT 與 Maersk 的研究顯示，開航後 ML 與歷史航線平均的 MAE 都是 2.1 天（[V]），而且該研究沒有使用 AIS。
- **對本專案的實際改善幅度只能由 Spike 4 量測，不能預設。**

**Q7. 最合理且符合低成本策略的資料架構是什麼？**

**Strategy D（Data-driven Modular）**，具體做法：

- 以標準化的 Logistics Event Schema 為核心。
- 第一階段只接三類來源：內部紀錄、Forwarder／Supplier 里程碑（人工或 CSV 匯入）、台灣港務開放資料。
- AIS 只作為可插拔的 Provider，**不預先實作**。

**Q8. 下一步最值得做的三個 Technical Spikes**

1. **Spike 3（Shipment Association）與內部資料盤點**：確認歷史 PO、Shipment 與收貨紀錄的完整度，以及 B/L 號碼的可得性。
2. **Spike 2（Taiwan Route Coverage）**：免費。用港務 XML 加 99641，驗證代表性航線與原物料船的可觀測性。
3. **Spike 4（ETA Predictive Value）**：先只比較 Baseline、Model B 與 Model C。Model D（AIS）要等前三個模型的誤差分解顯示「海運段是主要誤差來源」才做。

**Q9. 原先的 AIS Collector 應保留、改名或取消？**

- **取消 `ais-collector` 這個定位。**
- 改為 **`logistics-data-collector`**（或 `inbound-event-ingestor`），作為 Provider-agnostic 的資料整合層。
- 第一個 Provider 是台灣港務 XML。它只保留 24 小時，越早收集，損失越少。
- AIS 改為未來可選的 Provider。

### 0.2 建議摘要

**Recommended Strategy**

採用 Strategy D。

- 以內部紀錄與 Forwarder 里程碑為主。
- 台灣港務開放資料作為 Public Proxy，同時用來量測港口段。
- 歷史 lead time 加上 Monte Carlo 作為 Baseline。
- AIS 在 Spike 4 證明有效之前不引入。

**Supporting Evidence**

- Available-to-Use ETA 的後半段（通關、內陸、收貨、IQC、QA）沒有任何外部資料能提供。
- AIS 的價值集中在「開航後、距到港 3 天以上」這一段。
- Shipment 與 vessel 的關聯經常因轉運、甩櫃而失效：甩櫃率高峰期曾達 37–39%（[V]／[P]，屬疫情期間極端值）。
- 台灣港務資料免費、可商用、可公開展示，而且是每 10 分鐘更新的「真實」到港紀錄。
- 所有 AIS 與貨櫃追蹤商業服務都沒有免費且可長期使用的 API。授權大多限制 ML 訓練或公開展示，與 US$0 固定支出及公開 Demo 的限制衝突。

**Known Limitations**

- 港務 XML 沒有 MMSI 與 B/L，也沒有歷史資料。
- 99641 沒有港口欄位。
- 散裝原物料沒有公開的里程碑資料（NOR、SOF 都屬私人文件）。
- 貨櫃追蹤的免費額度極小。
- 文獻中的改善幅度多來自歐洲或香港的船舶層級研究，不能直接套用到本專案。

**Unverified Assumptions**

- 內部是否有足夠的歷史 PO、Shipment 與收貨紀錄（本報告無法存取）。
- Forwarder 是否願意提供 B/L 與里程碑。
- 原物料以貨櫃或散裝運送的比例。
- 商業服務在台灣航線上的實際覆蓋。

**Required Owner Decisions**：見第 10 節。

**Next Three Actions**

1. 盤點內部資料（PO、Shipment、收貨、IQC、QA 時間戳），並抽樣 20 筆 Shipment 檢查 B/L 與船名是否齊全。
2. 核准開發最小版的港務 XML 收集器（免費），解決 24 小時資料流失的問題。
3. 用 99641 與內部歷史資料執行 Spike 4 的 Baseline 與 Model B。

---

## 1. 業務需求重新定義：ETA 需要哪些資訊

分類代碼：

- **M**：必要
- **H**：有幫助但非必要
- **D**：可由其他資料推導
- **L**：初期可以不納入

影響欄：

- **PA**：Physical Arrival ETA
- **AU**：Available-to-Use ETA

| 資訊 | 分類 | 可能來源 | 替代資料 | 缺少時能否建立 Baseline | 影響 |
|---|---|---|---|---|---|
| Supplier Manufacturing Lead Time | **M**（出貨前預測） | 內部 PO 歷史、供應商承諾交期 | 歷史「PO → 出貨」間隔分布 | 可以，用歷史分布 | PA、AU 的出發前段，通常是最大不確定來源 |
| Production Completion Date | H | 供應商回報 | 由出貨日反推 | 可以 | 改善出貨前段 |
| Shipment Booking Date | H | Forwarder、carrier booking | 出貨通知日 | 可以 | 提早鎖定航次 |
| Vessel／Flight Schedule | H | Carrier schedule（DCSA Commercial Schedules；Maersk 等 API [P]）、forwarder | 歷史航線運輸時間 | 可以 | PA 海運段 |
| Actual Departure Time | **M**（里程碑觸發） | Forwarder、carrier tracking、B/L 簽發日 | AIS 離港（需先知道是哪艘船） | 可以，但不確定性較大 | 觸發重算的關鍵里程碑 |
| Port of Loading | **M** | PO 或 Shipment 主檔、B/L | — | 不行（航線分組所需） | 決定航線分布 |
| Port of Discharge | **M** | 同上 | — | 不行 | 決定港口與內陸段 |
| Vessel Arrival Time | H→M（到港前） | 台灣港務 XML、carrier ETA、99641 | 歷史運輸時間 | 可以 | PA 到港段 |
| Port Call Events | H | 台灣港務 XML（靠泊、離港、過信號台）[V] | Carrier 事件 | 可以 | 量測港口等待、壅塞 |
| Vessel Position／AIS | **L** | 商業 AIS、AISHub | Carrier ETA、港務進港預報 | 可以 | 只改善開航後的海運段 PA |
| Customs Clearance | **M**（AU） | 報關行、關務署（公開 API 未驗證） | 歷史通關時間分布 | 可以，用歷史分布 | PA（貨物何時可提領）與 AU |
| Inland Transportation | H | 內部收貨、貨運商 | 歷史「到港 → 到廠」分布 | 可以 | PA |
| Warehouse Receiving | **M**（AU 起點、PA 真值） | 內部 ERP／WMS | — | 不行（這就是 Ground Truth） | PA 標籤 |
| IQC Processing Time | **M**（AU） | 內部 QMS | 依料號、供應商的歷史分布 | 不行 | AU |
| QA Release Time | **M**（AU 真值） | 內部 QMS | — | 不行 | AU 標籤 |

**結論**：

- 決定 Available-to-Use ETA 的必要資料，**幾乎全部是內部資料**。
- 外部資料（港口、船期、AIS）只影響 Physical Arrival 的海運與港口段。
- 外部文獻沒有 IQC／QA 的通用基準：倉儲 dock-to-stock 以小時計，受法規管制的品質放行以天計，兩者差一個數量級（[P]），只能用自家資料建模。

---

## 2. AIS 必要性評估

### 2.1 分階段價值

| 階段 | AIS 能提供什麼 | 一般船期或里程碑能否取代 | 評估 |
|---|---|---|---|
| **Pre-departure** | 無（貨尚未上船）。頂多能觀察裝貨港壅塞 | 歷史 lead time、booking 資料。MIT／Maersk：歷史航線平均 MAE 4.3 天，ML 3.74 天（[V]） | **價值近乎 0** |
| **At-sea Transit** | 實際航速、偏航、繞行、延誤的早期訊號 | Carrier ETA（會延遲更新） | **有價值，但有條件**：距到港超過 3 天時 ML 優於船報 ETA（[P]）；前提是 Shipment 已正確對應到該船 |
| **Port Arrival** | 錨地等待、進港排隊 | **台灣港務進港預報、過信號台、實際靠泊（免費 [V]）** 可直接觀察；最後 3 天船長 ETA 同樣準確（[P]） | **價值低**：港務資料已涵蓋大部分 |

### 2.2 逐項回答

| 問題 | 回答 | 證據 |
|---|---|---|
| 能改善 Vessel Arrival ETA 嗎？ | 船舶層級可以，MAE 降 20–55% | Chu et al. 2024 [V]；TR-C stacked ensemble [P] |
| 能提前辨識航程延誤嗎？ | 開航後可以 | Pellemans et al. 2025 [P] |
| 能改善港口壅塞預測嗎？ | 可以，但台灣港務的進港預報與錨泊資料可以直接觀察壅塞 | 港務 XML type 3／4／5 [V] |
| 能識別航線偏差嗎？ | 可以，這是 AIS 獨有的能力 | — |
| 能提供船期資料沒有的資訊嗎？ | 即時位置與速度、偏航、未公告的停靠 | — |
| 值得承擔成本、維護與授權風險嗎？ | **目前不值得**：免費來源不涵蓋台灣遠洋航線；商業來源需付費，而且 ML 訓練授權需另訂合約（Kpler cl.4.5 預設禁止）| AIS_SOURCE_RESEARCH.md §F |

### 2.3 不可忽略的限制

- **AIS 的資料量不等於預測價值。** 文獻中，船報 ETA 本身常是最重要的特徵之一。
- AIS 的 destination 欄位品質差：散裝船近 40% 填寫錯誤（Yang et al. 2021，[V]）；Lloyd's List 指稱 36% 的訊息沒有填 destination（[P]）。
- **Vessel Position ≠ Shipment Position**：見第 3 節。

---

## 3. 識別碼關聯與資料粒度

```
PO ──< PO Line ──< Shipment Line >── Shipment
                                       │  (ASN / Forwarder)
                                       ├── B/L No. ─┐
                                       ├── Booking No.
                                       └── Container No.(s) ── (carrier tracking) ── Vessel / Voyage (可能多段)
                                                                                      │
                                                                         IMO ─── MMSI (AIS)
                                                                          │
                                                       Port Call (港務 XML: IMO / 呼號 / 船名)
                                                                          │
                                         Physical Arrival (內部收貨) ── IQC ── QA Release ── Available-to-Use
```

| 關聯 | 能否取得 | 方法 | 風險 |
|---|---|---|---|
| PO Line → Shipment Line | ✅ 內部 | ERP | 分批出貨需拆行 |
| Shipment → B/L、booking、container | ⚠️ 依 forwarder | ASN、forwarder 回傳 | **沒有這個對應，所有外部資料都無法對到 Shipment** |
| Container／B/L → Vessel／Voyage | ⚠️ 只能透過 carrier 或追蹤 API | Carrier tracking | 轉運、甩櫃會改變對應。Tradlinx：carrier ETA 缺漏中 87% 涉及轉運（[P]） |
| Vessel → IMO → MMSI | ✅ | 99641（同時有 MMSI 與 IMO [V]）、AIS msg 5 | 換旗後 MMSI 會變，需記錄有效期間 |
| IMO → 台灣港口 Port Call | ✅ | 港務 XML 的 IMO 或呼號 | IMO 偶有空白或 `#`，需用呼號與船名備援 |
| 散裝 Shipment → 船舶 | ⚠️ | 租船確認、供應商通知船名 | 沒有 container 或 B/L 追蹤 API；只能人工取得船名或 IMO |
| Port Call → 工廠到貨 | ✅ 內部 | 時間窗比對 | 需定義港口到工廠的運輸時間分布 |

**結論**：

- 如果沒有「Shipment → B/L／container → 實際承運船」的可靠對應，AIS 對該 Shipment 的預測價值就會大幅受限。
- 這個對應來自 forwarder 與 carrier，不是來自 AIS。
- 散裝原物料需要供應商或 forwarder 提供船名或 IMO，之後才能用港務資料追蹤到港。

---

## 4. 資料來源研究

### A. Vessel／Maritime（AIS）

詳見 [AIS_SOURCE_RESEARCH.md](../docs/AIS_SOURCE_RESEARCH.md)。本表只摘錄重點。

| 來源 | 資料 | 歷史 | 台灣覆蓋 | 指定船舶 | API | 費用 | 商用與 Demo 授權 | 適合度 |
|---|---|---|---|---|---|---|---|---|
| Kpler／MarineTraffic | AIS（衛星＋陸基）、port calls、predictive ETA | AIS 2010／2015 起；port calls 2015 起 [V] | 宣稱全球，台灣 [U] | ✅ MMSI／IMO | REST、Kafka | 需詢價 | 預設禁止 ML 訓練與公開散布 [V] | 低（成本與授權） |
| VesselFinder | 陸基 AIS、port calls | API 無歷史；另售 2009 年起資料 | [U] | ✅ | REST | 5,000 credits €175 [V] | 僅內部使用 | 低 |
| Datalastic | AIS、歷史 | 2021-08 起 [V] | [U] | ✅ | REST | 未確認 | 禁止 derivative databases [V] | 低 |
| MyShipTracking | 陸基 AIS、port calls | 2 年 [V] | 近岸 [U] | ✅ | REST | €90／月起 [V] | 僅內部使用，終止時須銷毀資料 | 低 |
| AISHub | 陸基 AIS 快照 | 無 | 9 站 [V] | ✅ | REST，每分鐘 1 次 | 免費，但須貢獻接收站 | 可商用，禁止轉散布原始資料 [V] | 低（須自建站） |
| AIS Trail | 歐美 AIS；台灣只有港務 port calls | 依方案 7 天至 24 個月 | 台灣：只有 port calls，2026-11 起 [V] | ✅ | REST、MCP | 免費 500 credits／月；$29／月起 [V] | 依各來源授權，需署名 [V] | 低（台灣部分可直接從港務取得） |

### B. Port／Shipping

| 來源 | 資料 | 更新頻率 | 歷史 | 台灣 | 指定船舶或 Shipment | API／格式 | 費用 | 授權 | 適合度 |
|---|---|---|---|---|---|---|---|---|---|
| **台灣港務公司 XML**（data.gov.tw 8157、16826、17017 等） | 進港預報、船席、錨泊、24 小時實際進出港；前一港、代理、進港目的 | 高雄每 10 分鐘；部分每日 [V] | **無**（滾動視窗） | ✅ 高雄、基隆、台中 [V] | 船舶：IMO、呼號 ✅；Shipment ❌ | XML（Big5） | 免費 | 政府資料開放授權第 1 版：可商用、可公開，**必須署名** [V] | **高** |
| **航港局 99641 月報** | 國際商港實際進出港，含 MMSI、IMO、出發港、目的港 | 每月 [V] | **2020-01 起** [V] | ✅（**沒有港口欄位**） | 船舶 ✅ | CSV | 免費 | 同上 [V] | **高**（歷史與 ID 對照） |
| Carrier schedules（DCSA Commercial Schedules） | 點對點、港口、船舶的**預估**時刻 | 依 carrier | 只有預估時間，沒有實際時間 [V] | 依 carrier | 航次 | REST | 依 carrier [U] | [U] | 中 |
| Container tracking API（下節） | 貨櫃里程碑 | 每日數次 | [U] | 長榮、陽明、萬海部分支援 [P] | ✅ container／B/L | REST | 見下節 | 多數限制公開展示 | 中（依預算） |

### C. Public／Government／International

（公開與國際資料研究完成後補入：IMF PortWatch、UNCTADstat、UN Comtrade、關務署、鄰近港口、Sea-Intelligence）

### D. Commercial APIs：Container／Shipment Tracking

| 來源 | 資料 | 識別碼 | 台灣 carrier 支援 | 更新頻率 | 歷史 | 免費額度 | 付費 | 授權（ML、Demo） | 適合度 |
|---|---|---|---|---|---|---|---|---|---|
| Terminal49 | B/L、booking、vessel ETA、里程碑 | container、B/L、booking | 長榮（僅 container）、陽明、萬海 ✅ [V] | [U] | [U]（只提供最新資料） | 10 個 active container；**讀取 API 需試用或付費** [V] | 需詢價 | 條款禁止 display、publish，以及超出服務範圍的商業使用 [V] | 低至中 |
| Vizion | 60 至 75 個標準化里程碑 | container、MBL、booking | [U] | ≤6 小時 [V] | 宣稱可查過去的 shipment [V]，可回溯期間 [U] | BoxTrack 14 天試用 [V]；免費 10 container [P] | 需詢價；$175／$300 每月 [P] | [U] | 中 |
| ShipsGo | 追蹤 | container、B/L、booking | 萬海頁面 [P] | [U] | [U] | 3 credits [P] | [U] | [U] | 低 |
| SeaRates | 追蹤 | [U] | 宣稱 97% 全球覆蓋 [P] | [U] | [U] | 試用 [P] | 依 container 計價 [P] | [U] | 低 |
| Portcast | 里程碑、ML ETA | container、booking、B/L | 宣稱 220+ carriers [V] | 每日至少 2 次 [V] | [U] | 無 | 需詢價 | [U] | 低（成本） |
| project44 | 貨櫃層級追蹤 | [U] | [U] | 即時 [V] | [U] | [U] | 企業級 | [U] | 低 |
| GoComet | 網頁追蹤 | B/L、container | 長榮 ✅ [V] | [U] | [U] | 每月 6 筆，僅網頁 [V] | API 需詢價 | [U] | 低（只適合人工抽查） |
| JSONCargo | Container、B/L、Vessel API | container、B/L | 長榮、陽明 ✅ [V] | [U] | [U] | 無；試用期 €9–39 [V] | €99–349／月 [V] | [U] | 低至中 |
| Maersk API | Schedules、Track & Trace | booking、B/L、container | 僅 Maersk | — | [U] | 「部分 API 免費」[V] | — | API License Terms 無法讀取 [U] | 中（若使用 Maersk） |
| Hapag-Lloyd、CMA CGM | DCSA T&T、Schedules | 同上 | 各自 | — | [U] | 需申請 [P] | [U] | [U] | 中（若使用該 carrier） |
| 長榮、陽明、萬海 | 網頁追蹤 | — | — | — | — | 只有網頁；**沒有自助 API** [P] | 長榮需透過業務窗口 [P] | 不可爬取 | 低 |

**散裝原物料**：

- 上述貨櫃追蹤服務都**不涵蓋散裝貨**。
- NOR、SOF、laytime 屬於租船與代理的私人文件。
- 商業 line-up（Marcura、LSEG、AXSMarine、Kpler dry bulk）都需要詢價。
- **台灣港務的進港預報與實際靠泊**，等於免費的台灣到港 line-up [V]。

### E. Non-AIS Alternatives

| 方案 | 提供 | 成本 | 評估 |
|---|---|---|---|
| **歷史 Shipment lead time**（內部） | 依供應商 × 航線 × 季節的分布，可直接作為 Monte Carlo 抽樣來源 | 0 | **Baseline 核心** |
| **Supplier／Forwarder 里程碑** | 出貨、裝船、開航、到港、提領 | 0（流程與合約要求） | **最高價值且免費**；需要建立匯入流程（email、CSV、portal） |
| 台灣港務實際到港紀錄 | 港口段的實際時間、壅塞 | 0 | 高 |
| Carrier 公布的船期 | 計畫 ETD／ETA | 0（網頁或部分 API） | 中；沒有實際時間的歷史，準點率低 |
| 航線歷史運輸時間 | 由 99641 的出發港、目的港與時間推算 | 0 | 中（需確認是否含進港前的停靠） |
| Container tracking API | 自動化里程碑 | 免費額度極小 | 只有需要自動化時才考慮付費 |

---

## 5. 評估矩陣（依本專案實際業務價值排序）

評分 1–5，5 為最佳；「成本」項中 5 代表最便宜。

| 排名 | 來源 | Relevance | History | TW Coverage | Granularity | Update | Quality | API | Cost | Licensing | Integration | Maintenance |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 內部 PO、Shipment、收貨、IQC、QA | 5 | ?（待盤點） | 5 | 5（Shipment Line） | 依流程 | ? | 內部 | 5 | 5 | 4 | 4 |
| 2 | Forwarder／Supplier 里程碑 | 5 | ?（待確認） | 5 | 5 | 每日到每週 | 3 | 低 | 5 | 5（自有合約） | 3 | 3 |
| 3 | 台灣港務 XML | 4 | 1（需自建） | 5 | 2（船舶層級） | 5 | 4 | 4 | 5 | 5（署名） | 4 | 4 |
| 4 | 航港局 99641 | 3 | 5 | 4（沒有港口欄位） | 2 | 2 | 3 | 3（CSV） | 5 | 5 | 4 | 5 |
| 5 | Carrier 船期（DCSA） | 3 | 1 | 3 | 3（航次） | 3 | 2 | 3 | 4 | ? | 3 | 3 |
| 6 | Container tracking API | 4 | 2 | 3 | 5（貨櫃） | 4 | 4 | 5 | 2 | 2 | 4 | 4 |
| 7 | 公開國際資料（PortWatch 等） | 2 | 4 | ? | 1（港口彙總） | 3 | 3 | 4 | 5 | ? | 4 | 4 |
| 8 | 商業 AIS（Kpler 等） | 2 | 5 | ? | 2（船舶層級） | 5 | 4 | 5 | 1 | 1 | 2 | 2 |
| 9 | AISHub 與自建 SDR | 1 | 1 | 2 | 2 | 4 | 2 | 2 | 4 | 3 | 2 | 1 |

`?` 表示待驗證。排名依據是「對 Available-to-Use ETA 的貢獻 × 可取得性 ÷ 成本與授權風險」，不是依知名度。

---

## 6. 策略比較

| 面向 | A：AIS-centric | B：Non-AIS-centric | C：Hybrid | **D：Data-driven Modular** |
|---|---|---|---|---|
| 預測能力 | 只改善海運段；AU 後半段無幫助 | 涵蓋全程；海運段精度中等 | 最高（理論上） | 與 B 或 C 相同，依 Spike 結果逐步加入 Provider |
| 資料可取得性 | 低（台灣遠洋需付費） | 高（內部與免費港務資料） | 中 | 高 |
| 成本 | 高（月費或詢價） | ≈ US$0 | 中至高 | ≈ US$0 起 |
| 開發難度 | 高（串流、降採樣、關聯） | 中 | 最高 | 中（先建 Schema 與少數 adapter） |
| 長期維護 | 高 | 低 | 高 | 低至中 |
| 可擴充性 | 低（綁定 AIS） | 中 | 中 | **高**（新增 Provider 不需重寫預測引擎） |
| Demo 可行性 | 授權限制公開展示 | 高（港務資料可公開，內部資料可去識別化或改用合成資料） | 中 | 高（每筆事件帶 provenance，標示 Real／Proxy／Synthetic） |

**選擇 Strategy D。** 第一階段內容實際上等於 Strategy B。差別在於事件 Schema 預留了 provenance 與 Provider 擴充點，所以 AIS 或付費追蹤服務只有在 Spike 4 證明有效時才需要加入。

---

## 7. Technical Spike 設計

### Spike 1：Data Availability

- **Hypothesis**：內部系統與免費公開來源，足以重建至少 12 個月、≥200 筆進口 Shipment 的完整里程碑。
- **Required Data**：ERP 的 PO 與 Shipment、收貨、IQC 與 QA 時間戳；99641 月報；港務 XML 樣本。
- **Experiment**：統計各里程碑欄位的填寫率與時間戳一致性。
- **Success**：關鍵里程碑（出貨、到廠、放行）填寫率 ≥80%。
- **Failure**：填寫率 <50%，或沒有 B/L 與船名。
- **Effort**：2–3 人日。
- **Alternative**：改從今天起前瞻收集，歷史缺口用公開代理資料補，並明確標示。

### Spike 2：Taiwan Route Coverage

- **Hypothesis**：港務 XML 加 99641 能觀察到代表性原物料航線（例如日本、韓國、東南亞、澳洲往高雄或台中）≥90% 的到港事件。
- **Required Data**：5–10 條代表航線、對應的船名或 IMO（取自內部 Shipment）、7 天港務 XML 輪詢樣本、99641 歷史資料。
- **Experiment**：比對內部已知的到港事件，看是否能在公開資料中找到，並量測時間差。
- **Success**：匹配率 ≥90%，時間差中位數 <6 小時。
- **Failure**：匹配率 <70%，例如 IMO 缺漏，或 99641 不含目標港。
- **Effort**：2 人日加 7 天輪詢（輪詢可人工或用一次性腳本，需 Owner 核准）。
- **Alternative**：向航港局詢問港口欄位，或改用 forwarder 回報的到港時間。

### Spike 3：Shipment Association

- **Hypothesis**：≥80% 的 Shipment 可透過 B/L、container 或船名，關聯到唯一的 vessel 與 port call。
- **Required Data**：20–50 筆歷史 Shipment 的 B/L、container、船名；港務與 99641 資料；必要時使用 GoComet 免費網頁追蹤人工抽查（每月 6 筆）。
- **Experiment**：建立關聯鏈，記錄失敗原因（缺 B/L、轉運、甩櫃、散裝無編號）。
- **Success**：≥80% 成功關聯，轉運或甩櫃的比例可量化。
- **Failure**：<60%。這代表任何 vessel-level 資料（包括 AIS）都難以用在 Shipment 預測。
- **Effort**：3 人日。
- **Alternative**：要求 forwarder 在 ASN 中提供船名、IMO 與航次。

### Spike 4：ETA Predictive Value

- **Hypothesis**：每多加一層資料，P50 MAE 會明顯下降，而且 P80 校準維持在 75–85%。

**模型**：

| 模型 | 使用資料 |
|---|---|
| Baseline | 歷史 lead time（依供應商、航線、月份）+ Monte Carlo |
| Model B | Baseline + 船期（計畫 ETD／ETA） |
| Model C | Model B + 港口事件（港務實際到港、錨泊、壅塞代理） |
| Model D | Model C + AIS（**只有在 C 的誤差分解顯示海運段占主要誤差時才做**） |

**評估指標**：分別針對 PA 與 AU，並分預測時點（出發前、開航後、到港前 72 小時）計算：

- MAE
- P80 coverage
- P10–P90 區間寬度

**防止資料洩漏**：

- 採用 **Group + Chronological Split**：依 Shipment 分組，以時間切分，測試集全部晚於訓練集。
- 特徵只能使用預測時點當下已知的資訊（as-of join）。
- 已完成的階段不重新抽樣。

**判定標準**：

- **Success**：某一層的 MAE 降幅 ≥10%（或 ≥0.5 天）且校準不變差，才把該資料層納入。
- **Failure**：降幅 <5%，或只在 <72 小時的時點有改善。這時不採用該資料層。

- **Effort**：Baseline 到 Model C 約 5–8 人日；Model D 另計，且需要付費歷史 AIS。
- **Alternative**：資料不足時，先以合成資料驗證流程，但**不得把合成資料的結果當成真實成效**。

### Spike 5：Cost & Licensing

- **Hypothesis**：MVP 可在 US$0 固定支出下完成，所有公開 Demo 資料都有明確授權。
- **Required Data**：各來源的條款（已在本報告與 AIS_SOURCE_RESEARCH.md 整理）。
- **Experiment**：建立「來源 × 用途（內部研究、ML 訓練、公開 Demo、轉散布）」矩陣；未確認項目向供應商書面詢問（需 Owner 核准）。
- **Success**：MVP 使用的每個來源，在每個用途上都是 🟢 或已取得書面同意。
- **Failure**：主要來源在 ML 或 Demo 用途上是 🔴 或 🟡。這時 Demo 改用 Synthetic 或 Public Proxy，並明確標示。
- **Effort**：1–2 人日，加上供應商回覆時間。
- **Alternative**：只使用政府開放資料與內部資料。

---

## 8. 架構原則：`logistics-data-collector`

```
Data Providers
  ├─ internal_erp (CSV/DB export)      ← 第一優先
  ├─ forwarder_milestones (CSV/email)  ← 第一優先
  ├─ twport_xml (港務 XML 輪詢)         ← 第一個自動化 Provider（資料只保留 24h）
  ├─ mpb_monthly (99641 CSV 月批次)
  ├─ carrier_api / container_tracking  ← 選配（需付費或憑證）
  └─ ais_provider                      ← 選配（Spike 4 證明有效後）
        ↓ Provider Adapters
Normalized Logistics Events
  (event_id, shipment_ref?, vessel_ref?, event_type, event_time, time_kind[PLN/EST/ACT],
   location(UN/LOCODE), provider, provider_record_id, fetched_at, license_tag, data_class[Real/Proxy/Synthetic])
        ↓ Validation / Dedup (idempotent key = provider + provider_record_id + event_type + event_time)
PostgreSQL (Neon Free)
        ↓
ETA Prediction Engine (Monte Carlo, P50/P80/P90) → Risk Engine
```

| 能力 | 是否需要 | 理由 |
|---|---|---|
| Provider-specific Adapter | ✅ | 各來源格式不同（Big5 XML、CSV、JSON） |
| Standardized Event Schema | ✅ | 核心；事件類型對齊 DCSA 的 PLN／EST／ACT 分類 |
| Source Provenance | ✅ **必要** | 公開 Demo 必須區分 Real／Proxy／Synthetic；授權追蹤 |
| Event Deduplication／Idempotency | ✅ | 港務 XML 每 10 分鐘重複回傳 24 小時內的資料 |
| Data Freshness | ✅ | 記錄各 Provider 最後成功抓取時間，偵測缺口 |
| Data Quality Monitoring | ✅（輕量） | 每日筆數、欄位缺漏率、輪詢失敗時段 |
| Retry／Rate Limit Handling | ✅ | 指數退避；遵守各來源限制 |
| Historical Backfill | ⚠️ | 99641 可回補到 2020 年；港務 XML 無法回補 |

**部署（待 Owner 決策）**：

- Cloud Run 適合以 **Cloud Scheduler 觸發的批次輪詢**（每 10–30 分鐘一次），不適合長連線串流。這也是放棄 AIS 串流的另一個理由。
- Cloud Scheduler 與 Cloud Run 的免費額度未在本次查證，標為 [U]，需 Owner 確認。
- 資料量：港務 XML 每日約數百筆事件，遠低於 Neon Free 的容量限制（容量限制本次未查證，[U]）。

---

## 9. 成本與資源

| 項目 | 免費方案 | 付費選項 | 付費後增加的能力 | 免費替代 | 是否值得 |
|---|---|---|---|---|---|
| 港口事件 | 港務 XML、99641 | — | — | — | 免費已足夠 |
| 貨櫃里程碑 | Forwarder 提供；GoComet 網頁（每月 6 筆） | Terminal49、Vizion、JSONCargo（€99／月起） | 自動化追蹤、轉運事件 | 要求 forwarder 提供 | **暫不需要**；等 Spike 3 證明人工方式不可行時再評估 |
| 歷史船舶軌跡 | 無（台灣） | Kpler、MarineTraffic、Datalastic | 海運段特徵 | 歷史 lead time | **不建議訂閱**；若 Spike 4 需要，**優先選一次性購買歷史資料** |
| 即時 AIS | AISHub（須自建站） | MyShipTracking €90／月起 | 開航後的位置 | Carrier ETA、港務進港預報 | 目前不值得 |
| LLM（Event Intelligence） | — | OpenAI 約 US$5 | — | — | 不在本報告範圍 |

**結論**：MVP 的固定支出可以維持 **US$0**。唯一可能值得付費的是「Spike 4 證明 AIS 有效後，一次性購買歷史 AIS」，金額需要詢價。

---

## 10. Required Owner Decisions

1. 確認內部資料的存取範圍：ERP、WMS、QMS 的歷史 PO、Shipment、收貨、IQC 與 QA 紀錄，是否能用於 Spike 與模型訓練。
2. 是否要求 forwarder 或 supplier 在 ASN 中提供 B/L、container、船名、IMO 與航次。
3. 原物料的運輸型態比例（貨櫃、散裝、空運）。這會決定是否值得評估 container tracking。
4. 核准開發最小版的 `logistics-data-collector`，第一個 Provider 是港務 XML。部署方式：Cloud Run 搭配 Scheduler，或暫時在本機執行。
5. 將 repo 從 `ais-collector` 改名為 `logistics-data-collector`（或其他名稱）。
6. 公開 Demo 的資料分級規則，以及政府開放資料的署名格式。
7. 到港 Ground Truth 的定義：抵達錨地、過信號台或實際靠泊（港口段）；到廠收貨（PA）。
8. 是否向航港局詢問 99641 的港口欄位（免費，需以 Owner 名義聯繫）。

## 11. Next Three Actions

1. **內部資料盤點與 Spike 1、Spike 3**：抽樣 20–50 筆 Shipment，確認里程碑與 B/L 的完整度。
2. **開始收集港務 XML**（需 Owner 核准）：資料每天流失；這是最低成本、最高確定性的外部資料。
3. **Spike 4 的 Baseline 與 Model B／C**：以內部歷史資料與 99641 建立，取得 MAE 與 P80 的基準，作為日後評估 AIS 等付費來源的判斷依據。

---

## 附錄：主要來源（查證日期 2026-12-15）

**AIS、港務與授權**

- 詳見 [docs/AIS_SOURCE_RESEARCH.md](../docs/AIS_SOURCE_RESEARCH.md) 附錄。

**AIS 價值文獻**

- Chu, Yan, Wang (2024), *Maritime Policy & Management* 51(6)：https://ira.lib.polyu.edu.hk/handle/10397/106814 [V]
- Chu, Yan, Wang, *Transportation Research Part C*（stacked ensemble）：https://research.polyu.edu.hk/en/publications/vessel-arrival-time-to-port-prediction-via-a-stacked-ensemble-app/ [P]
- Pellemans, Slik, Bhulai (2025), *Machine Learning with Applications* 22:100751：https://www.math.vu.nl/~sbhulai/publications/mlwa2025b.pdf [P]
- Yan et al. (2024), *Advanced Engineering Informatics* 62:102718：https://ira.lib.polyu.edu.hk/handle/10397/113383 [V]
- Liu et al. (2026), arXiv 2601.08013：https://arxiv.org/html/2601.08013v2 [V]
- Yang, Wu, Wang (2021), *Transportation Research Part E* 149:102308：https://ira.lib.polyu.edu.hk/handle/10397/90710 [V]
- Jonquais & Krempl (2019), MIT SCM（Maersk）：https://dspace.mit.edu/handle/1721.1/121280 [V]
- Tradlinx（廠商自述）：https://www.tradlinx.com/blog/posts/what-is-ai-eta [P]
- Lloyd's List Intelligence（廠商自述）：https://www.lloydslistintelligence.com/thought-leadership/blogs/inaccurate-vessel-eta-marine-maritime-business [P]
- 甩櫃率 37%：https://www.maritimegateway.com/37-per-cent-of-all-boxes-are-rolled-over/ [V]

**貨櫃與船公司**

- Terminal49
  - https://terminal49.com/pricing
  - https://terminal49.com/docs/coverage/ocean-carriers
  - https://terminal49.com/terms
- Vizion
  - https://vizionapi.com/boxtrack
- Portcast
  - https://portcast.io/real-time-container-tracking
- project44
  - https://developers.project44.com/guides/shippers/visibility/ocean
- GoComet
  - https://gocomet.com/online-container-tracking
- JSONCargo
  - https://jsoncargo.com/pricing/
- Kpler
  - https://www.kpler.com/solutions/fundamental-intelligence/container-tracking
- DCSA
  - https://dcsa.org/standards/commercial-schedules
  - https://reference.dcsa.org/content/standards/releases/
- Maersk
  - https://www.maersk.com/support/faqs/do-i-need-to-pay-to-use-your-api
- AIS Trail
  - https://aistrail.com/pricing
  - https://aistrail.com/docs/sources/
  - https://aistrail.com/legal/terms/

**台灣**

- data.gov.tw 資料集
  - https://data.gov.tw/dataset/99641
  - https://data.gov.tw/en/datasets/8157
- 授權條款
  - https://data.gov.tw/license
- 港務公司 XML 端點
  - https://tpnet.twport.com.tw/IFAWeb/Reports/OpenData/GetOpenData
