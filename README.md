# hkciv（文明香城）：用真實數據畫成策略遊戲地圖的香城

> **本地圖僅供個人學習、研究使用。** 行政邊界依據民政事務總署開放數據「區界」檔案繪製；
> 交通與水文線形取自 OpenStreetMap（© OpenStreetMap contributors，ODbL 1.0）；
> 地形取自地政總署 5 米數碼地形模型（DTM）；海洋深度取自 GEBCO（15 角秒）；土地覆蓋取自 MODIS（NASA）；
> 發電廠數據來自 Global Energy Monitor（CC BY 4.0）；醫院、消防局與警署取自 data.gov.hk／空間數據共享平台的政府部門名冊。

hkciv 是一個**視覺化作品（不是遊戲）**：把真實的中華人民共和國香港特別行政區畫成回合制 4X 策略遊戲
（《文明》風格）的六邊形地圖。地形來自真實高程與土地覆蓋；18 個區議會分區各有一面旗標，上面的人口與產出
來自政府統計處的官方統計；鐵路、道路、渡輪、機場、港口、邊境管制站、發電廠、醫院、消防局、警署和郊野公園
都畫在它們所在的地塊上。每一個數字都能在應用內的**百科 → 數據來源**裡追溯到出處（檔案 URL、sha256、下載日期）。

<!-- Screenshots: 1600×900, WebP q90. -->
<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/terrain-hong-kong-island.webp" alt="地形：維港兩岸（港島、九龍與新界）" width="100%"></td>
    <td width="50%"><img src="docs/screenshots/terrain-new-territories-west.webp" alt="地形：新界西（屯門、元朗）" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub>地形 · 維港兩岸</sub></td>
    <td align="center"><sub>地形 · 新界西（屯門、元朗）</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/lens-population-growth.webp" alt="人口增長透鏡（2020–2025）" width="100%"></td>
    <td width="50%"><img src="docs/screenshots/lens-old-age-share.webp" alt="65 歲及以上比例透鏡" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub>透鏡 · 人口增長（2020–2025）</sub></td>
    <td align="center"><sub>透鏡 · 65 歲及以上比例</sub></td>
  </tr>
</table>

本項目改編自 Andrej Karpathy 的 [usaciv](https://karpathy.ai/usaciv)（MIT 許可證），沿用 chinaciv 的架構與
全部手繪代碼美術，把數據管線和介面改成香港版、繁體中文。

它是一個靜態網站：原生 ES 模組 + Canvas 2D，沒有框架、沒有 npm、沒有建構步驟。數據由一個只用 Python 標準庫
的小管線從公開下載生成，不需要任何 API 密鑰。

## 第一階段包含什麼

- **地圖**：0.5 公里六邊形網格（等距圓柱投影，原點 114.158°E / 22.35°N，108×93 格，約 1,850 個本港陸地格）。
  地形取地政總署 5 米數碼地形模型（DTM，每 20 格取 1，約 100 米網格）與 MODIS 土地覆蓋（MCD12Q1 IGBP 2024，500 米），
  畫出森林、耕地、草地、灌叢、濕地、城鎮與裸地；主要河流（城門河、梧桐河等）與水塘（船灣淡水湖、萬宜水庫等）
  取自 OpenStreetMap；分區按顏色區分並標註繁體中文名。
- **疆域**：按民政事務總署區界檔案繪製 18 個區議會分區（港島 4 區、九龍 5 區、新界 9 區）；本圖唯一的陸地
  邊境是與內地的界線（深圳河、深圳灣及邊境管制站一帶）；內地海岸以霧化背景顯示；海上邊界不繪製。
- **分區（旗標與面板）**：18 面旗標——每區一面，標在分區陸地範圍最深處。分區數字覆蓋整個行政區（含離島與
  新界鄉郊），不只是市區。
- **產出（頂欄與旗標）**：
  | 產出 | 對應的真實指標 | 覆蓋 |
  |---|---|---|
  | 💰 就業 | 從業人數（業務機構統計，公務員除外，2025 年月度年平均） | 18/18 區 |
  | ⚙️ 製造建築 | 製造業（C）＋建築地盤（F，只包括地盤手工工人）從業人數 | 18/18 區 |
  | 🌾 糧食 | 暫缺：官方統計沒有分區的第一級產業指標 | – |
  | 🔬 科研 | 暫缺：沒有分區的研發統計 | – |
  | 🎭 文化 | 暫缺：沒有分區的文化產業統計 | – |

  香港的官方統計**沒有分區 GDP**（政府統計處的國家帳目只按全港編製），因此金幣產出以就業人數為經濟活動
  指標；全港 GDP（2025 年，按當時市場價格，3.33 萬億港元）與三次產業在 nation.json 與全港報告裡。
  每項產出對所有分區使用同一口徑，且該口徑須覆蓋至少 75% 的分區，否則整項留空；沒有數據的分區一律為空
  （顯示「–」），從不記為 0。映射規則寫在 `pipeline/build/yields.py`，也發布在 nation.json 和百科的「產出」頁。
- **分區檔案（城市介面）**：點擊分區開啟，含人口（年中估計 2002–2025 序列）、2021 年人口普查對照、面積、
  密度、撫養比、從業人數與行業結構（17 個行業主類）、2021 年普查檔案（年齡中位數、性別比率、教育程度、
  家庭住戶收入中位數、租金中位數、樓面面積、同區工作人口等）、交通與奇觀、資源和同規模分區比較
  （如 `#city=S&view=city` 打開葵青）。
- **地塊改良**：鐵路三級（重型鐵路／輕鐵／電車）、道路四級（快速公路／主幹路／主要道路／次要道路，
  OpenStreetMap）、渡輪航線（OSM `route=ferry`，經水域 A* 重新計算、只走海面，虛線示意）、八個陸路邊境管制站
  （羅湖、落馬洲、落馬洲支線、文錦渡、沙頭角、深圳灣、香園圍、港珠澳大橋香港口岸；位置取自 OSM 地物中心，
  不含出入境人次）；赤鱲角機場（AAHK 官方客運統計無開放檔案，吞吐量留空並註明）；葵青貨櫃碼頭等港口用地
  （吞吐量同理）。
- **資源**：發電廠（Global Energy Monitor GIPT 追蹤的 HK 運行中機組：青山、南丫等，按銘牌容量）。
  本港沒有商業礦山與油氣田——應用內明說，而不是留一個無解釋的空層。
- **公共服務**（`services.json`）：三個獨立圖層——**醫院**（醫院管理局 39 間醫院＋衞生署 14 間持牌私營醫院，共 53 間）、
  **消防局**（消防處 85 間陸上消防局；84 間繪於本港陸地，深圳灣港方口岸區 1 間因在 18 區界外列為未放置）、
  **警署**（警務處 38 個區／分區警署，不計赤柱及山頂兩個 sub-division）。名稱、地址、座標與（私營醫院）病床數取
  data.gov.hk／空間數據共享平台的官方名冊；不含人手、車輛或回應時間。醫院由區級視圖開始顯示，消防局與警署在放大後出現。
- **透鏡**：人口密度與就業密度（對數色階）；人口增長、65 歲及以上比例、年齡中位數、學位人口比例、
  住戶收入中位數、自置居所住戶比例與金融及專業服務就業比例（線性色階）。`lenses.json` 按區設定數值，
  套用到該區全部陸地六邊形。
- **時間滑桿**：2002–2025 年人口序列（每區 `pop_series`）與 2000–2025 年全港 GDP 序列（310-34102）。
  拖動年份會把旗標人口與按年增長改成該年，並在頂欄顯示該年全港人口與 GDP；分區 GDP 官方不發布，維持「–」。
- **奇觀**（按公開規則選取）：全部郊野公園、特別地區、海岸公園／保護區、世界地質公園、限制地區、
  自然生態公園（OSM boundary=national_park，附漁農自然護理署運營者標註與 Wikidata 編號，面積由邊界計算）
  與全部八所教資會資助院校（官方座標）。
- **百科（Almanac）**：關於本圖、地圖說明（邊界來源與統計口徑）、產出、分區、地形、資源、地塊改良、透鏡、公共服務、奇觀、
  數據來源（每個來源的發布者、許可、所用文件的 URL 與下載日期）。
- **分享與導覽**：地址欄始終保存當前視圖；`/` 搜尋分區（支援中英文），`?` 查看快捷鍵；手機可用。

## 快速開始

需要 [uv](https://docs.astral.sh/uv/)（會自動準備 Python 3.11+），無需安裝其他東西。

```bash
./start.sh                 # 後台啟動並開啟瀏覽器（自動找空閒端口：8765 起）；./start.sh --no-open 只啟動
./stop.sh                  # 停止後台伺服器
```

macOS 上也可以直接雙擊 `play.command`。想在前台執行、看即時日誌，用：

```bash
uv run python -m pipeline serve        # http://127.0.0.1:8765
uv run python main.py                  # 同上，自動選 8765–8965 的第一個空閒端口
```

`main.py` 只綁定 127.0.0.1，適合在本機預覽。若設置了 `PORT`（例如托管平台或反向代理），
它會改為監聽 `0.0.0.0:$PORT`；`PORT=9000 uv run python main.py` 可模擬這種部署方式。

`web/data/` 已生成好，直接執行即可；`web/` 是一個自包含的靜態網站。

從原始發布者重新生成數據：

```bash
uv run python -m pipeline all          # 下載（有快取）→ 處理 → 生成 web/data/*.json → 校驗
uv run python -m pipeline all --offline   # 只用已快取的下載，不連網
uv run python -m unittest discover -s tests
```

首次完整執行會向 `data/raw/` 下載約 300 MB（地政總署 DTM、GEBCO 子集、SRTM 瓦片、GEM 電力追蹤 CSV、BESS 統計表、Natural Earth、
Overpass 提取，以及 data.gov.hk 的醫院、消防局與警署名冊等），之後重用快取。

**Overpass 鏡像說明**：鐵路／道路／河流／渡輪航線／郊野公園邊界來自公共 Overpass API（無密鑰），鏡像依序嘗試
maps.mail.ru、overpass.osm.ch、private.coffee、kumi.systems（overpass-api.de 封鎖本網絡）。公共鏡像經常過載
（maps.mail.ru 504，節點查詢尤其如此）或維護（資料庫錯誤），管線按四象限分塊並多輪重試
（`pipeline/sources/hk_osm.py`）；車站節點、渡輪航線與邊境管制站是獨立的可選 chunk，鏡像故障只影響該層、
不影響線形。若 `fetch hk_osm` 失敗，其餘數據不受影響；鏡像恢復後
重新執行 `uv run python -m pipeline fetch hk_osm && uv run python -m pipeline process hk_osm &&
uv run python -m pipeline build world infrastructure wonders` 即可補全交通、渡輪、管制站與公園圖層。
maps.mail.ru 在 macOS 上可能需要把 `SSL_CERT_FILE` 指向系統根證書：
`security find-certificate -a -p /System/Library/Keychains/SystemRootCertificates.keychain > roots.pem`。

### 命令

```bash
uv run python -m pipeline list                        # 數據源與建構器（按建構順序）
uv run python -m pipeline fetch [source …]            # 下載原始文件（有快取；--force 重新下載）
uv run python -m pipeline process [source …]          # 原始文件 → data/interim/<source>.json
uv run python -m pipeline build [builder …]           # interim → web/data；已是最新的會跳過（--deps 連同上游）
uv run python -m pipeline check                       # 校驗 web/data 並輸出數據品質報告（有 FAIL 時退出碼 1）
uv run python -m pipeline serve [--port 8765]         # 本地服務 web/
uv run python -m pipeline package                     # hkciv.zip：可上傳的網站，內含原始碼 hkciv-source.zip
```

## 運作原理

```
pipeline/
  core/       公共部件：帶來源清單的快取下載（fetch.py）、Source 基類、港版等距圓柱投影（geo.py）、
              六邊形網格（hexgrid.py）、分區表（hk.py）
  sources/    每個發布者（或一組同類官方名冊）一個模組：fetch() 下載原始文件，process() → data/interim/<id>.json
  build/      建構器：把數據放到六邊形地圖上 → web/data/*.json（world, cities, states, infrastructure,
              resources, services, wonders, lenses, catalog）；locate.py 負責經緯度 → 格子/分區；
              searoute.py 以水域格 A* 重算渡輪航線
  check.py    按 docs/DATA_CONTRACTS.md 校驗 web/data，輸出數據品質報告
tests/        unittest 測試（僅標準庫）
web/          靜態網站：js/（地圖渲染、分區旗標、面板、百科）、js/render/（地形與美術）、
              js/ext/（城市介面、地圖圖層兩個擴充）、data/（生成的 JSON）、dev/（美術樣張）
docs/         DATA_CONTRACTS.md（每個數據文件的格式，管線與瀏覽器共同遵守）、HK_PLAN.md（設計決定與決策日誌）
```

流程始終是 **數據源 → interim → 建構器 → web/data**。`catalog` 根據各數據源的下載清單生成 `sources.json`
（每個文件的 URL、sha256、大小和日期），這就是百科裡的參考文獻；`check` 是最後的關口。

編號約定：分區用官方一字母區議會分區代號（A–T，無 I/O；沿用 legacy 鍵名 `fips`/`state`/`cbsa`）；
**沒有縣級**。金額單位為港元（HKD）。統計年＝2025（中期人口估計），普查年＝2021。

## 數據來源

全部公開，均無需 API 密鑰。百科的「數據來源」頁列出了實際使用的每個文件。
醫院、消防局與警署透過 data.gov.hk 及空間數據共享平台取得：醫院管理局與衞生署提供 JSON／CSV，
消防處與香港警務處則透過 CSDI 的 ArcGIS REST 服務；名冊與座標均為政府部門發布。

| 數據 | 發布者 / 出處 | 用途 |
|---|---|---|
| 區議會分區邊界 | 民政事務總署開放數據「區界」（data.gov.hk） | territory 輪廓、18 區分區、邊境、查找 |
| 人口／面積／密度 | 政府統計處統計表 110-02001（api/get.php 開放 JSON） | 分區人口（年中估計 2002–2025）、面積、密度、增長 |
| 撫養比 | 政府統計處統計表 110-06833 | 分區撫養比（2001–2025） |
| 教育程度 | 政府統計處統計表 110-06812（年度 2001–2025） | 分區 15 歲及以上人口的教育程度、學位人口比例透鏡 |
| 住戶收入 | 政府統計處統計表 130-06806（年度 2001–2025） | 分區家庭住戶每月收入中位數、收入透鏡 |
| 年齡 | 政府統計處統計表 110-06831、110-06811（年度 2001–2025） | 分區人口年齡中位數、年齡結構與 65 歲及以上比例；年齡及長者比例透鏡 |
| 居住權 | 政府統計處統計表 130-06803（年度 2001–2025） | 分區住戶自置／租住比例、自置居所比例透鏡 |
| 就業／行業結構 | 政府統計處統計表 215-16002 業務機構統計 | 金幣／生產力產出、就業結構（2025 年月度年平均） |
| GDP／三次產業 | 政府統計處統計表 310-34102、310-34101 | 全港 GDP（2025）與三次產業 |
| 人口普查檔案 | 2021 年人口普查分區數據 DC_21C.CSV（census2021.gov.hk） | 城市介面的分區檔案（約 109 項指標） |
| 郊野公園統計 | 漁農自然護理署 countrypark_statistic CSV | 百科背景數字 |
| 大學 | 教資會 UGC-Funded-Institutions CSV | 奇觀：八所資助院校（官方座標） |
| 醫院 | 醫院管理局《醫院／機構目錄》、衞生署持牌私營醫院名單（data.gov.hk：`hospital-hadata-health-care-facilities`、`hk-dh-dh_hq-dh-orphf-phl`） | 醫院圖層（名稱、地址、座標、急症室；私營醫院有病床） |
| 消防局 | 消防處消防局名單（data.gov.hk `hk-fsd-fsd1-fsdfirestation`／空間數據共享平台 ArcGIS REST） | 消防局圖層（84 間繪於本港陸地；深圳灣港方口岸區 1 間列為未放置） |
| 警署 | 香港警務處區／分區警署名單（data.gov.hk `hk-hkpf-asdp-locations-of-police-stations`／空間數據共享平台 ArcGIS REST） | 警署圖層（38 個區／分區警署） |
| 地形 | 地政總署 5 米數碼地形模型（DTM，EPSG:2326／HKPD），經 data.gov.hk | 陸地高程、山體暈渲（坡度×坡向） |
| 海洋深度 | GEBCO 2026 全球 15 角秒地形（download.gebco.net 子集服務） | 水深分帶底色（0–10／10–20／20–50／50 米以上）、水深 |
| 土地覆蓋 | MODIS MCD12Q1 v061 IGBP 2024（NASA GIBS WMS） | 地表類型與佔比 |
| 鐵路／道路／河流／水塘／山峰／跑道／郊野公園邊界／渡輪航線／邊境管制站 | OpenStreetMap（Overpass API 提取） | 地塊改良、奇觀邊界、河流水塘、渡輪（水域重算）、管制站 |
| 發電廠 | Global Energy Monitor GIPT（CC BY 4.0） | 資源層（發電廠） |
| 鄰地（內地海岸） | Natural Earth 1:10m（標準版） | 境外霧化背景 |

### 如何正確理解這張圖

- **產出只是給真實數字起的遊戲名字。** 就業就是從業人數；製造建築就是製造＋建築地盤從業人數。
  糧食、科研、文化沒有分區官方指標，留空並說明原因。
- **統計年份統一為 2025 年**（中期人口估計、業務機構統計、GDP）。某分區沒有該年數據時留空，不用其他年份
  替代；旗標上暗色顯示的人口為 2021 年人口普查數字，分區面板會註明。
- **教育程度、收入、年齡與居住權是家庭住戶統計調查的估計。** 教育程度為 15 歲及以上人口（110-06812）；
  收入為家庭住戶每月收入中位數（130-06806）；年齡為人口年齡中位數與 65 歲及以上比例（110-06831、110-06811）；
  居住權為住戶自置／租住比例（130-06803，租住包括公營租住房屋）。小區抽樣誤差較大，人數四捨五入至最接近
  一百；灣仔與東區 2016 年起分界改變，跨 2015 年比較須謹慎。
- **分區 GDP 不存在**：政府統計處沒有發布分區 GDP，顯示「–」而不是 0；全港 GDP 見 nation.json 與全港報告。
- **公共服務只是一個位置。** 醫院、消防局與警署取官方名冊的名稱、地址和座標；沒有逐站的人手、消防車、
  警力或回應時間開放數據，因此不顯示這些數字（缺席，不是 0）。
- **渡輪航線只走水面。** OSM 的 ferry way 往往只是兩個碼頭之間的直線；本圖以水域 A* 重新計算，繞過陸地，
  並在碼頭對開的海面結束。沒有連接水域的航線會被略去，不會畫成跨陸直線；班次、票價與載客量不在資料內。
- **位置是示意性的，公共服務除外。** 每個六邊形約 0.65 平方公里；港口放在其主要港區；鐵路與道路為概括線形
  （主要道路 0.2 公里、第五級道路 0.4 公里簡化），里程為近似值，不是官方統計。醫院、消防局與警署則以官方名冊的
  WGS-84 座標定位（必要時畫在相鄰格，以免遮住城市旗標；tooltip 會註明）。
- **入選靠規則而非印象。** 機場、港口、資源、公共服務和奇觀的入選規則都寫在數據文件裡，並在應用中展示。
- **座標系：** 各發布者的原發布座標（按 WGS-84 理解），未作轉換；500 米格下任何基座差異可忽略。

### 合規說明

- 本地圖僅供個人學習、研究使用，不含任何軍事內容。
- 行政邊界只採用民政事務總署開放數據；內地海岸輪廓取自 Natural Earth，僅作背景。
- OpenStreetMap 數據遵循 ODbL 1.0（需署名「© OpenStreetMap contributors」）；GEM 數據遵循 CC BY 4.0；
  Wikidata CC0；Natural Earth 公有領域；MODIS 為美國政府作品（公有領域）；地政總署 DTM 依 DATA.GOV.HK
  使用條款使用（須標明來源並承認政府知識產權）；GEBCO 依其使用條款（須註明 GEBCO Compilation Group）；
  醫院、消防局與警署名冊依 data.gov.hk 及相關部門（醫院管理局、衞生署、消防處、香港警務處）的使用條款使用。
- 上述說明同時顯示在應用的「幫助」（`?`）與「百科 → 地圖說明 / 數據來源」中。

### 致謝與許可

代碼採用 MIT 許可證（見 [LICENSE](LICENSE)），源自 Andrej Karpathy 的 usaciv（© 2026 Andrej Karpathy，MIT），
並經 chinaciv 架構改編。許可只覆蓋代碼，不覆蓋數據：各數據集遵循其發布者的條款。重新使用時請保留相應署名。

外觀受回合制 4X 策略遊戲啟發，但所有圖標、紋理和圖形都由代碼繪製；本項目與任何遊戲發行商無關。

## 第二階段設想

- 分區層級的更細數據：TPU／選區（DCCA）邊界與普查數據（CSDI 已有 ArcGIS REST API，但仍需找到對應的選區／TPU 開放圖層）。
- 古蹟與歷史建築（AMO 宣布 monuments／graded buildings）、紅樹林、魚類養殖區（CSDI 若有開放圖層）。
- 透鏡：樓價／租金（差餉物業估價署）、交通流量（人口密度、就業密度、人口增長、65 歲及以上比例、年齡中位數、
  學位人口比例、住戶收入中位數、自置居所住戶比例與金融及專業服務就業比例已完成）。
- 時間滑桿：加入更多序列，並把年份寫入 URL 以分享（人口與 GDP 已完成）。
- 行車隧道／橋樑獨立圖層（現以道路／鐵路的「隧道／橋樑」虛線級呈現）。
- 顧問儀表板（usaciv advisors）的中文版。

已完成並移出本清單：人口密度／就業密度透鏡、2002–2025 人口與 2000–2025 GDP 時間滑桿、渡輪航線與
八個陸路邊境管制站、醫院／消防局／警署三個官方名冊圖層。

歡迎分叉與實驗。
