# hkciv 設計決定（Hong Kong plan）

> hkciv 是 [usaciv](https://karpathy.ai/usaciv)（Andrej Karpathy，MIT）經 [chinaciv](../0008-chinaciv) 架構再改編的
> **香港版**：把真實的香港特別行政區畫成回合制 4X 策略遊戲（《文明》風格）的六邊形地圖。
> 本文記錄設計決定與決策日志；數據契約見 [DATA_CONTRACTS.md](DATA_CONTRACTS.md)。

## 1. 範圍與定位

- **可視化作品（不是遊戲）**：地圖上沒有虛構內容。每一塊地形、每一個分區、每一個數字都來自公開數據，
  並可在應用內的「百科 → 數據來源」追溯到具體檔案（sha256、下載日期）。
- **第一階段包含**：地形（地政總署 5 米 DTM）、海洋深度（GEBCO 15 角秒）、土地覆蓋（MODIS）、18 個區議會分區（著色＋旗標＋面板）、
  人口／面積／密度／扶養比（政府統計處）、就業與行業結構（業務機構統計）、2021 年人口普查檔案、
  全港 GDP 與三次產業、铁路／道路／机场／港口（OpenStreetMap）、渡輪航線與八個陸路邊境管制站、
  人口／就業密度透鏡、2002–2025 人口與 GDP 時間滑桿、醫院／消防局／警署（data.gov.hk 官方名冊）、
  发电廠（GEM）、郊野公園体系与大學（OSM＋教資會）、百科、分享與導航。
- **第一階段不包含**（见 §7 第二階段設想）：分區 GDP（官方不發布）、TPU／選區邊界、古跡／歷史建築（AMO 档案在 CSDI
  門户後，無開放下載 API）、紅樹林／魚類養殖區邊界（同上）、樓價／租金與交通流量透鏡（無開放區級數據）。

## 2. 投影与框架

- **等距圓柱投影**（equirectangular），原點 (114.158°E, 22.35°N)——香港的地理中心。在本圖約 92 × 69 公里的
  範圍內，與任何正式投影（HK1980 Grid / EPSG:2394 等）的差異遠小於一個六邊形，故取最簡單、無奇異點的投影。
  `core/geo.py`：`Equirect`、`MapProjection`、`hk_projection()`、`HK_BOUNDS`、`MAP_MARGIN_KM = 10`。
- **框架**：民政事務總處區界檔案的包圍盒（lon 113.817–114.502，lat 22.137–22.568）換算成公里後向外取整
  （-36…36，-24…25 km），加四邊 10 公里海域邊距 → 92 × 69 公里。框架固定，不隨數據移動。
- **六邊形網格**：半徑 **0.5 公里**（pointy-top，odd-r；0.375 公里曾試過並回退——MODIS 500 米像素在該尺度下獨裁整格投票，曾堵死東部航道並吞沒灣仔–中環海濱），`HexGrid.covering(92, 69, 0.5)` → 108 × 93 = 10,044 格；網絡層頂點判定另用 0.375 公里子網格（`_world.net_grid`），
  其中約 1,700 格為陸地。chinaciv 用 25 公里格覆盖全国；香港的尺度小 5,000 倍，格也相应缩小 50 倍。
- **沒有的東西**：南海諸島附圖、斷續線、島嶼標注、未定国界——全部移除（world.json v1 無 `inset`/`dash_line`/
  `islands` 鍵）。唯一的「国界」是本港与內地的陸路邊境（分區陸地格与境外格相鄰的邊）。
- **座標系**：各發布者的原發布座標（WGS-84 理解）；地政總署 DTM 是香港 1980 方格網（EPSG:2326），
  以 `core/hk80.py` 的七參數 Helmert 轉為 WGS-84（與 pyproj 對照誤差 < 1 毫米）；500 米格下其餘基座差异可忽略。

## 3. 行政層级：一級（區）

- 中國版有省（州）／县／市三級；**香港的開放機器可讀數據只有一級**：18 個區議會分區。
  因此分區同时是地图的「省份」（著色、標注、state 面板）与「城市」（旗標、city 面板、城市界面）。
- 分區代號＝官方一字母代號（A–T，無 I/O），與政府統計處統計表（110-02001 等）的 DC 欄一致；
  `core/hk.py` 的 `DISTRICTS` 表是唯一權威（代號、中文名、英文名、區域分組）。
- **沒有县級**：world.json 無 `county`/`counties` 鍵；站點的 `county` 一律 null；`cbsa`＝分區代號。
- 旗標位置：分區陸地格中「離邊界最深」的格子（pole of inaccessibility，BFS）。區議事办事処座標沒有開放
  座標档案，故用几何錨点并在契約中注明。

## 4. 數據来源（全部公開、無 API 金鑰）

| 數據 | 發布者／檔案 | 用途 |
|---|---|---|
| 區界 | 民政事務總處開放數據「區界」JSON（data.gov.hk） | territory 與 18 區輪廓、邊境、查找 |
| 人口／面積／密度 | 政府統計處統計表 110-02001（api/get.php，年度 2002–2025） | 分區人口（年中估計）、面積、密度、增長 |
| 扶養比 | 統計表 110-06833（年度 2001–2025） | 分區扶養比 |
| 就業／行業 | 統計表 215-16002 業務機構統計（月度→統計年年平均） | 金币产出（從業人數）、生产力产出（製造＋建築）、就業結構 |
| GDP／三次產業 | 統計表 310-34102（當期市場價格）、310-34101（基本價格增加值） | 全港 GDP、三次產業（分區 GDP 官方不發布→null） |
| 人口普查档案 | 2021 年人口普查區议会分區數據 DC_21C.CSV（census2021.gov.hk） | 城市界面的分區檔案（約 109 項指標） |
| 郊野公園統計 | 漁農自然護理署 countrypark_statistic_tc.csv | 百科背景數字（全港Visitor等） |
| 大學 | 教資會 UGC-Funded-Institutions_TC.csv | 奇觀：八所資助院校（官方座標） |
| 地形 | 地政總署 5 米數碼地形模型（DTM，ESRI ASCII grid，EPSG:2326／HKPD），每 20 格取 1（約 100 米） | 陸地高程、起伏、山體暈渲（坡度與坡向） |
| 海洋深度 | GEBCO 2026 全球 15 角秒（download.gebco.net 子集服務） | 水深分帶（四帶）、近海／遠海、水深 |
| 土地覆蓋 | MODIS MCD12Q1 v061 IGBP 2024（NASA GIBS WMS，0.005°≈500 米） | 地表類型与占比 |
| 铁路／道路／河流／水塘／跑道／郊野公園邊界 | OpenStreetMap（Overpass API，mail.ru 等鏡像），裁剪到區界 | 地塊改良、奇觀邊界、河流水塘 |
| 发电廠 | Global Energy Monitor GIPT（CC BY 4.0），country-area1 = Hong Kong | 資源層（发电廠） |
| 鄰地（內地海岸） | Natural Earth 1:10m（標準版，剔除 HKG） | 境外霧化背景 |

### 4.1 口徑決定

- **統計年＝2025**（110-02001 最新一期）；**普查年＝2021**（2026 年普查仍在進行中）。
- **就業口徑**：業務機構統計的「從業人數」（PE），取統計年 1–12 月月度數字的**年平均**；公務員除外。
  建築地盤（F）只包括地盤手工工人；農業、漁業不在調查範圍（無 A 組）——兩點都写进产出說明。
- **金币＝就業人数**：香港的官方統計**沒有分區 GDP**（國家賬目只按全港編製），故金币用從業人數作經濟活動
  指標（覆蓋 18/18 區）；`gdp` 欄位對所有分區為 null 并附說明，全港 GDP 在 nation.json。
- **生产力＝製造業（C）＋建築地盤（F）從業人數**。
- **糧食／科研／文化＝null**：沒有分區的第一級產業、研發、文化統計（原因写在 nation.json 的产出描述裡）。
- **人口**：年中地面人口估計（110-02001，MYPOPN_LAND，千人→人）；普查対照＝2021 年人口普查陸上総計
  （DC_21C 的 Z 列，7,411,945）。**增長**＝2020→2025 年中期估計。
- **GDP**：全港＝310-34102 CUR（當期市場價格，2025 年，百萬港元→港元）；三次產業＝310-34101 基本價格
  增加值（第一級＝「農業、漁業、採礦及採石」；第二級＝製造＋建築＋電力燃氣水廢物；第三級＝「服務」），
  与 Total 核對（誤差 < 2%）。
- **机场**：HKIA 一座；旅客吞吐量 null（AAHK 統計無開放檔案），樞紐分級 L 为編輯判断（公开事实）。
- **港口**：OSM 暫無香港的 landuse=port 用地面（way 與 relation 查詢皆無結果），本版不顯示港口數置；吞吐量 null（各經營公司自行公布，無官方匯總）。
- **铁路分級**：0 重型鐵路（railway=rail）、1 輕鐵（light_rail，含機場 APM）、2 電車（tram）；
  排除 service/disused/monorail/narrow_gauge。**道路分級**：motorway／trunk／primary／secondary。
- **郊野公園奇觀**：OSM boundary=national_park 且重心在境内的全部關係（郊野公園、特別地區、海岸公園／保護區、
  世界地質公園、限制地區、自然生態公園、SSSI），按名稱归类規則；面積由環計算，覆蓋分區由格子計算。

## 5. 构建器与產出

```
world      → _world, world.json     （網格、屬主、地形、覆蓋、河流、水塘、邊境、tables、notice）
cities     → cities.json, nation.json（18 面旗標＋全港記錄；含 pop_series、census21、BESS 結構）
states     → states.json            （18 區，world 順序；label、land、energy、ranks）
infrastructure → infrastructure.json（铁路/道路連結、机场、港口）
resources  → resources.json         （发电廠；summary 按分區）
wonders    → wonders.json           （郊野公園体系＋大學；parks 带 cells 供保護地暈线）
services   → services.json          （醫院、消防局、警署的官方名冊站點）
lenses     → lenses.json            （人口密度、就業密度；逐格值，套用分區數字）
catalog    → sources.json           （引用清單：url、sha256、bytes、retrieved）
```

- **null 原則**：空缺一律 null，从不以 0 代替；每个 null 的原因可追溯（产出描述、note、百科）。
- **同一口徑原則**：每項产出對所有分區使用同一口径，且覆蓋 ≥ 75% 的分區，否则整項留空（沿用 chinaciv 規則）。
- **check**：`pipeline check` 按 DATA_CONTRACTS.md 校驗全部輸出＋數據質量報告；构建器自帶 `check(web_dir)`。

## 6. 前端（web/）

- 原生 ES 模組＋Canvas 2D，無框架、無 npm、無构建步驟（沿用 usaciv/chinaciv 架構）。
- **繁體中文**（zh-HK）：全部界面文字、百科、面板为繁體；字體 Noto Serif TC（離線退回系統宋體）。
- 移除：render/china.js（附圖／斷續線）、minimap 附圖塊、terrain.js 的中國地理規則（黃土高原／盆地／pivot 田）。
- 保留并改造：城市界面（分區档案、就業結構、交通与奇觀、比較）、圖層開關（铁路/道路/渡輪/港口机场/邊境/
  醫院/消防局/警署/奇觀）、
  全港報告（yieldReport：分區排行榜）、百科（關於本圖／地圖說明／產出／分區／地形／資源／地塊改良／透鏡／公共服務／奇觀／數據來源）。
- 邊境符号：沿用 chinaciv 的「國界」線型，標籤改为「邊境」；區界＝分區著色分界（stateLines）。
- 数字格式：萬／億；貨幣 HK$（nation.currency = "HKD"）；人口＝compact()。

## 7. 第二階段設想

- 分區層級的更細數據：TPU／選區（DCCA）邊界與普查數據（CSDI 門戶若開放 API）。
- 古跡與歷史建築（AMO 宣布 monuments／graded buildings）、紅樹林、魚類養殖區（CSDI 門戶）。
- 透鏡：樓價／租金（差餉物業估價署）、交通流量（人口密度與就業密度已完成，見 `lenses.json`）。
- 時間滑桿：再加 GDP 以外的序列（如行業增加值），並把年份帶入 URL 分享。
- 行車隧道／橋樑獨立圖層（現以道路／鐵路的「隧道／橋樑」虛線級呈現）。
- 顧問儀表板（usaciv advisors）的中文版。

已完成並移出本清單：分區人口密度／就業密度透鏡（`build/lenses.py`）、2002–2025 人口與 2000–2025 GDP
時間滑桿（`ui/timeline.js`）、渡輪航線與八個邊境管制站（`infrastructure.json` 的 `ferries`／`border_control`）、
醫院／消防局／警署三個官方名冊圖層（`build/services.py`）。

## 8. 决策日志（選錄）

1. **2026-12-14**：投影取等距圓柱而非 HK1980 Grid——500 米格下差异可忽略，且無投影參數的実作復杂度。
2. **2026-12-14**：分區同时作 state 与 city——开放數據只有一級行政區；避免虛构二級。
3. **2026-12-14**：金币＝就業人数而非 GDP——分區 GDP 官方不發布；就業覆盖 18/18 且可分行業。
4. **2026-12-14**：郊野公園邊界用 OSM（boundary=national_park，附 AFCD 運營者標注）而非 CSDI 門户——
   後者無開放下載 API；OSM 数据可追溯（ODbL）且与 AFCD 統計 CSV 互相印証。
5. **2026-12-14**：SRTM 用 Mapbox elevation-tiles-prod 公共桶——NASA Earthdata 需要帳號；桶为公共 SRTM 分发，
   HGT 格式標準库可解析；已在百科注明来源。
6. **2026-12-14**：Overpass 鏡像順序 mail.ru → private.coffee → kumi（overpass-api.de 封鎖本網絡）；
   查詢按四象限分塊＋多輪重試（鏡像 Frequently 504/400）。
7. **2026-12-14**：HKIA 樞紐分級 L 为編輯判断（每年客運量 > 1,000 万的公開事实），吞吐量仍 null。
8. **2026-12-14**：地形改用地政總署 5 米 DTM、海深改用 GEBCO 15 角秒（見 [TERRAIN_SOURCES.md](TERRAIN_SOURCES.md)）——
   SRTM／ETOPO1 換成政府與國際海床數據；SRTM 只留作內地與 DTM 無覆蓋處的補位，ETOPO1 已刪除。
9. **2026-12-14**：鐵路查詢加入 `railway=subway`——港鐵地下路段的軌道在 OSM 是 subway 而非 rail，
   舊查詢令 8 條市區綫完全沒有線形（98 個車站中 47 個腳下無軌）。同時 `_merge_chains` 改取
   「最長的**有名**路段」命名，避免一條長無名路段令整條鏈失去綫名；`tools/verify_rail.py` 與
   `infrastructure.check()` 加入「每條綫的車站都在綫上、98 個車站都在軌道上」的回歸檢查。
10. **2026-12-14**：醫院、消防局與警署改用官方名冊，不用 OSM——醫院管理局與衞生署直接提供 JSON／CSV，
    消防處與警務處的 data.gov.hk 資源雖然只列 CSDI 門户，但其 ArcGIS REST 服務
    （`portal.csdi.gov.hk/server/rest/...`）可無密鑰查詢，且帶官方座標；OSM 只作後備。
    消防剔除滅火輪／海上救援局，警署剔除兩個 sub-division，符合「主要設施」的口徑。
11. **2026-12-14**：渡輪航線不再直接畫 OSM 的碼頭直線——那會在 79/106 條航線切過陸地。改在
    `build/searoute.py` 以水域格 A* 重新計算：兩端吸附到連通水域、繞過島嶼、量化後再以水域採樣覆核；
    沒有連通水域的航線略去，不用跨陸直線代替。`infrastructure.check()` 加入「所有航線採樣點都在水面」的回歸檢查。