# Data contracts (hkciv phase 1)

> hkciv 是 usaciv（Andrej Karpathy，MIT）經 chinaciv 架構再改編的香港版。本文是管線与瀏覽器之間的
> **數據契約**；設計決定与决策日志見 [HK_PLAN.md](HK_PLAN.md)。
>
> * **投影／框架**：等距圓柱投影（原點 114.158°E、22.35°N；`core/geo.py`：`hk_projection()`，92 × 69 地圖公里，
>   0.5 公里六邊形 → 108 × 93 格；0.375 公里曾試過並回退——該尺度下六邊形的七個投票點落入單一 500 米 MODIS 像素，一次誤判（或 maritime 分區多邊形）即決定整格，曾堵死東部航道並吞沒灣仔–中環海濱）。world.json 版本 **1**，發布 `projection`（`min_x, max_y, margin, lon0, lat0`）。
>   沒有南海諸島附圖、斷續線、島嶼標注（world.json 無 `inset`/`dash_line`/`islands` 鍵）。
> * **Id**：分區＝官方一字母區議會分區代號（A–T，無 I/O；沿用 legacy 鍵名 `fips`/`state`/`cbsa`）；
>   **沒有县級**（world.json 無 `county`/`counties`；站點 `county` 一律 null）。金額單位為**港元（HKD）**。
> * **檔案**：world, cities, nation, states（即時加載）, resources, infrastructure, wonders, services, sources, lenses。
>   仍不發布 counties.json / citizens.json / districts.json / trade.json / military.json / disasters.json，
>   瀏覽器不請求它們。

管線（Python）与瀏覽器（web/js）在 `web/data/` 就這些檔案達成一致。改契約先改本文，再改兩邊。所有座標為
**地圖公里**：等距圓柱投影，原點左上，y **向下**（見 `pipeline/core/geo.py`）。逐格陣列長度為
`grid.cols * grid.rows`，索引 `row * cols + col`（pointy-top、odd-r，見 `pipeline/core/hexgrid.py` ⇄
`web/js/hex.js`）。`null` 永遠表示「無數據」，从不以 `0` 代替。

## 管線約定

* **Sources**（`pipeline/sources/*.py`）自動髮現：任何带 `info = SourceInfo(...)` 的 `Source` 子类。
  `process()` 回傳 dict，可含 `"vintage"`（str）与 `"_files"`（實際用到的 raw 檔案路徑；百科只引用這些）。
* **Builders**（`pipeline/build/*.py`）自動髮現：带 `REQUIRES`、`PRODUCES` 与 `build()` 的模組；按依賴排序運行。
  Builder 产生的 interim 以 `_` 开头。無 `build()` 的輔助模組（如 `yields.py`）可以存在。
* **`_world` interim**（由 `world` 产生）含：`grid`、`projection`（`MapProjection` kwargs：`min_x, max_y, margin,
  lon0, lat0`）、`owner`、`states`（分區代號，与 world.json states 同序）、`water`、`cover`、`pct`。
  需要知道格子是否為本港陸地的 builder 必須用 `owner[cell] >= 0`。經緯度→格子用 `build/locate.py` 的 `Locator`。
* Python **只用標準库**。下載经 `Source.download()`（或 `download_prefix()`），缓存并在 `data/raw/<id>/manifest.json`
  記錄來源（url、sha256、bytes、retrieved）；`Source.discard(rel_path)` 丢弃緩存中壞掉的檔案。
* `--offline`（`core.fetch.OFFLINE`、`Source.offline`）下 sources 跳過 discovery 請求、只用最新完整緩存；
  下載未缓存的檔案 raise `OfflineError`。
* **Builder checks**：`pipeline/build/` 下任何模組可定義 `check(web_dir: Path) -> list[(level, message)]`，
  level 為 `PASS`、`NOTE`、`WARN`、`FAIL`。`pipeline check` 在自身檢查後髮現并運行它們（每行以模組名开头）。
  規則：只讀 `web_dir`；輸出缺失報 **NOTE**（永不 WARN/FAIL）；raise 的 check 報 FAIL。

## world.json

版本 1（HK；`pipeline/build/world.py`，HK_PLAN §2、§5.1）。

```jsonc
{
  "version": 1,
  "grid": {"radius": 0.5, "cols": 108, "rows": 93},
  "width": 92.0, "height": 69.0, "margin": 10,
  "projection": {"min_x": -36.0, "max_y": 25.0, "margin": 10.0, "lon0": 114.158, "lat0": 22.35},  // 等距圓柱；讀它，別硬編碼
  "owner":  [int],   // -1 水域，-2 境外陸地（內地海岸，Natural Earth），>=0 為 states 索引（18 區）
  "elev":   [int],   // 米。陸地：DTM 陸地採樣均值；水域：GEBCO 水下採樣均值（水深 ≤ 0）；無採樣 -4000
  "elev_max": [int], // 米，格內最高陸地採樣（水域為 0，上限 9000）；美術用于積雪
  "water":  [int],   // 0 陸地，1 遠海（不鄰陸地），2 近海（鄰陸地的陸棚），3 水塘／湖泊
  "depth":  [int],   // 海面水深分帶 0..3（0–10／10–20／20–50／50 米以上），陸地與湖泊 -1
  "shade":  [int],   // 陸地山體暈渲 -100..100（DTM 坡度×坡向，西北 45° 光源；0 = 平地或水域）
  "relief": [int],   // 0 平原，1 丘陵，2 山地，3 高山。水域為 0。谷底放寬規則見 tables.notes.relief
  "cover":  [int],   // 土地覆蓋 id（見 tables.cover），本港与境外陸地都有；0 = 無（水域、無採樣）
  "pct": {           // 格內陸地採樣占比，0..100 整數（只給本港陸地格；其他為 0）
    "forest": [int], "crop": [int], "pasture": [int], "grass": [int], "shrub": [int],
    "wetland": [int], "developed": [int]
  },
  "tables": {        // 名称与規則（繁中；百科／圖例直接打印）
    "water":  [{"id": 0, "name": "陸地", "rule": "..."}, {"id": 1, "name": "遠海", "color": "#1b4266", "rule": "..."}, ...],
    "depth":  [{"id": 0, "name": "淺海 0–10 米", "color": "#4a8fb8", "rule": "..."}, ...],
    "relief": [{"id": 0, "name": "平原", "rule": "..."}, ...],
    "cover":  [{"id": 1, "key": "forest_deciduous", "name": "落葉林", "color": "#4f7a35", "groups": ["forest_deciduous"], "rule": "..."}, ...],
    "notes":  {"water": "...", "relief": "...", "cover": "..."}
  },
  "states":   [{"fips": "A", "abbr": "中西區", "name": "中西區", "full": "中西區", "name_en": "Central and Western",
                "region": "HK", "kind": "district", "kind_label": "區議會分區"}],  // 18 區，按代號排序
  "rivers":   [{"name": "城門河" | null, "name_en": "Shing Mun River" | null, "rank": 1, "pts": [x0, y0, ...]}],
  "lakes":    [{"name": "船灣淡水湖", "name_en": "...", "x": ..., "y": ..., "cells": 3}],  // 水塘標注錨点
  "boundary": {"undefined": [], "sections": [], "note": "…"},   // 本港与內地的陸路邊境＝分區陸地格与境外格相鄰的邊
  "notice": {"text": "本地圖僅供個人學習、研究使用。", "boundary": "…", "sources": ["hk_boundaries", "natural_earth", "hk_osm"]}
}
```

屬主：每格 7 個採樣點（中心 + 6 個向角 60% 处）。每點依次判：水塘／湖泊（hk_osm）→ **MODIS 非水**前提下
分區（民政處區界；分區多邊形含境內水域，故以 MODIS 水體掩膜剔除）→ 境外（Natural Earth，同样剔水）→ 海；
多数決（中心點破平）。不足半格的水域修正与潮汐海灣規則見 `tables.notes.water`。

覆蓋 id（固定）：0 無 · 1 落葉林 · 2 常綠林 · 3 混交林 · 4 灌叢與荒草 · 5 草原 · 6 農林鑲嵌 · 7 耕地 ·
8 湿地 · 9 城鎮 · 10 裸地 · 11 冰雪。每格優勢覆蓋＝MODIS MCD12Q1 IGBP 2024（0.005°≈500 米，经 NASA GIBS）
格內 12 個格點採樣中最大類；`developed` 占比 ≥ 20% 即為城鎮（阈值与 chinaciv 相同，构建时按實際分布校準）。

## cities.json

旗標城市（`pipeline/build/cities.py`，HK_PLAN §5.2）：**18 個區議會分區**，按人口（統計年）降序、null 在後；
同分按代號。一區同时是 state 与 city，故 `states` 為 [自身代號]。

```jsonc
{
  "id": "S",                       // 官方區議會分區代號（legacy 鍵：城市 id = cbsa）
  "name": "葵青", "full": "葵青", "name_en": "Kwai Tsing", "region": "NT",
  "kind": "district", "kind_label": "區議會分區",
  "states": ["S"],
  "metro": true,                  // 恒 true（legacy 鍵）
  "capital": false,               // 全 false：香港沒有首都城市（政府總部位於中西區，見 note）
  "province_capital": false, "capital_label": null,
  "x": 45.2, "y": 38.1,           // 旗標錨点：分區陸地格的 pole of inaccessibility，地圖公里
  "cell": 5123,                   // 旗標格：本港陸地（owner >= 0），各區唯一
  "population": 131200 | null, "population_year": 2025 | null,   // 年中地面人口估计（110-02001）
  "pop_census_2021": 130000 | null,                              // 2021 年人口普查（DC_21C t_pop）
  "pop_series": {"2002": …, …, "2025": …},                      // 110-02001 年度序列（人）
  "employed": 147000 | null,       // 業務機構統計從業人數（215-16002，統計年年平均）
  "yields": {"food": null, "production": … | null, "gold": … | null, "science": null, "culture": null},
  "jobs": {"Total": …, "B": …, …, "S": …} | null,   // BESS 行業主類從業人數，或 null
  "gdp": null, "gdp_year": null, "currency": "HKD",  // 分區 GDP 官方不發布→全 null（note 說明）
  "gdp_by_industry": null,
  "growth": 0.0123 | null, "growth_years": [2020, 2025],   // 年中估计 2020→2025
  "counties": [],                 // 無县級
  "footprint": [5123, …],         // 排序；分區的全部陸地格（owner == 本區）
  "ranks": {"population": 5, "gdp": null, "gdp_per_capita": null, "growth": 3, "food": null,
            "production": 4, "gold": 6, "science": null, "culture": null},
  "peers": ["R", …],              // 5 個人口最接近的分區
  "note": "政府統計處沒有發布分區 GDP…",
  // --- HK 附加欄位（城市面板／城市界面渲染）---
  "area_km2": 15.24 | null, "density": 86000 | null,        // 110-02001（2025 年）
  "dep_ratio": 418 | null, "dep_ratio_year": 2025 | null,   // 110-06833（每千名 15–64 歲人口）
  "establishments": 12000 | null, "bess_year": 2025 | null, // 215-16002 機構單位數目
  "education": {"year": 2025,                                // 110-06812（15 歲及以上；家庭住戶統計調查）
                "share": {"primary_below": …, "lower_secondary": …, "upper_secondary": …,
                          "post_secondary": …, "post_secondary_non_degree": …, "post_secondary_degree": …},
                "count": {"primary_below": …, …}},           // 人（發布的千人 ×1000）
  "income": {"year": 2025, "median": 45000},                 // 130-06806 家庭住戶每月收入中位數（HK$）
  "age": {"year": 2025, "median": 44,                       // 110-06831 人口年齡中位數（歲）
          "share": {"age_0_14": …, "age_15_24": …, …, "age_65_plus": 21.4}},  // 110-06811 年齡組別（%）
  "tenure": {"year": 2025, "share": {"owner": 53.2, "tenant": 40.6, "other": 6.1},  // 130-06803
             "count": {"owner": …, "tenant": …, "other": …}}, // 住戶數（發布的千人 ×1000）
  "census21": {"t_pop": …, "t_ma": …, "ma_hh": …, …} | null // 2021 普查選定指標（DC_21C）
}
```

* **旗標格**：按人口降序放置；錨点為分區陸地格的 pole of inaccessibility（BFS 離邊界最深格）。
* **`footprint`**：owner == 本區的全部格子（分區即州，無需採樣投票）。自身 `cell` 必在其中。
* **yields**：見 nation.json `yields`（HK_PLAN §4.1、`build/yields.py`）。金币＝從業人數（BESS，公務員除外）；
  生产力＝製造（C）＋建築地盤（F）從業人數；糧食／科研／文化無分區官方指標→全 null。
* **`ranks`**：全体分區间，1 = 最大；無值為 null；非 null 排名為 1..N 的排列。
* **`peers`**：2025 年人口 |log 比| 最小的 5 個分區。
* **`education`**：每區 15 歲及以上人口的最高教育程度（110-06812，統計年）。`share` 為百分比，`count` 為人數；
  七個發布程度中 `post_secondary` 已包含其非學位／學位兩個子項，故城市面板只用五個不重疊的組別繪圖
  （小學及以下、初中、高中、專上非學位、學位），五者相加約為 100%。
* **`income`／`age`**：統計年的家庭住戶每月收入中位數（130-06806，HK$）、人口年齡中位數（110-06831，歲）、
  七個不重疊年齡組別的比例（110-06811，%）與 65 歲及以上比例；城市面板的經濟／分區檔案會優先顯示這些
  年度數字，2021 年普查值只在缺少年度值時作後備。
* **`tenure`**：統計年的住戶居住權（130-06803）：自置居所、租住（包括公營租住房屋）與其他。`share` 為
  百分比，`count` 為住戶數；三者相加約為 100%。

**增長**（cities、states、`nation.nation`）：`growth = pop(2025) / pop(2020) − 1`，`growth_years = [2020, 2025]`
（均為 110-02001 年中估计）。缺一年或 |增長| > 25% 時為 null。見 `build/growth.py`。

**時間滑桿**（`web/js/ui/timeline.js`）：僅在前端寫入選填欄位 `city.drawPop`（該年人口）、`city.drawYear` 與
`city.drawGrowth`（按年變化），旗標與城市懸停提示優先讀它們；`population`、`growth` 等統計年欄位不變。
回到最新年份時刪除這些欄位，恢復 2020→2025 的官方增長。

## states.json

18 區（`pipeline/build/states.py`，HK_PLAN §5.4），与 world.json `states` 同序（代號 A–T）。每區一行：

```jsonc
{
  "fips": "S", "abbr": "葵青", "name": "葵青", "full": "葵青", "name_en": "Kwai Tsing", "region": "NT",
  "kind": "district", "kind_label": "區議會分區",
  "population": … | null, "population_year": … | null, "pop_census_2021": … | null,
  "employed": … | null, "yields": {…}, "jobs": {…} | null,
  "gdp": null, "gdp_year": null, "currency": "HKD", "gdp_by_industry": null,
  "growth": … | null, "growth_years": [2020, 2025] | null,
  "ranks": {"food": null, …},                    // 在各 yield 有数据的分區间，1 = 最大
  "label": {"x": …, "y": …, "angle": 0, "size": 4.5} | null,  // 大字區名錨点；size 為建議字高（地圖公里，2–12）
  "land": {"forest": 0.42, …} | null,            // 土地覆蓋占比（0..1 小数；本區有覆蓋採样的格的 pct 均值）
  "energy": {"unit": "MW", "total": …, "by_type": {…}, "sites": {…}, "note": "…"} | null,  // resources.json 中本區的发电廠
  "area_km2": … | null, "density": … | null, "dep_ratio": … | null, "dep_ratio_year": … | null,
  "education": {"year": 2025, "share": {…}, "count": {…}},   // 同 cities.json（110-06812）
  "age": {"year": 2025, "median": …, "share": {…}}, "tenure": {"year": 2025, "share": {…}, "count": {…}},  // 同 cities.json
  "note": "…" | null
}
```

## nation.json

```jsonc
{
  "vintage": "中期人口估计 2025 年；教育程度 2025 年；2021 年人口普查；2025 年本地生產總值", "year": 2025, "census_year": 2021,
  "gdp_vintage": "政府統計處統計表 310-34102（2025 年，按當期市場價格）；三次產業：310-34101（基本價格增加值）",
  "industry_vintage": "政府統計處統計表 215-16002 業務機構統計（2025 年月度年平均）",
  "currency": "HKD",
  "scope": "中華人民共和國香港特別行政區（18 個區議會分區）",
  "nation": { /* 与城市相同的經濟形状（110-02001 Total 列、DC_21C 陸上總計、110-06812／130-06806／110-06831／110-06811／130-06803 Total 列、215-16002 Total、310-34102/34101） */ },
  "yields": [{"key": "food", "icon": "y-food", "emoji": "🌾", "label": "糧食", "color": "#7fbf3f",
              "unit": "persons", "industries": [], "basis": null, "coverage": null,
              "description": "…暫缺原因…"}],
  "industries": {"Total": "總計", "B": "採礦及採石", …, "S": "其他服務"},   // BESS 行業主類（繁中）
  "rule": "…"                                  // 繁中：城市＝18 區、口徑、null 原則
}
```

`nation.gdp`＝310-34102 CUR（當期市場價格，港元）；`nation.gdp_by_industry`＝310-34101 基本價格增加值的
第一／二／三次產業（港元；与 Total 核對，誤差 < 2%）。`nation.nation.pop_series` 為全港年中人口序列
（110-02001 Total，2002–2025，人）；`nation.nation.gdp_series` 為全港 GDP 序列（310-34102 CUR，2000–2025，
港元）；`nation.nation.gdp_by_industry_series` 為三次產業的對應序列（310-34101，港元）。時間滑桿
（`web/js/ui/timeline.js`）讀這三個序列；分區人口序列在 `cities.json` 的 `pop_series`。

## resources.json

由 `pipeline/build/resources.py` 从 `hk_energy` interim（GEM GIPT，CC BY 4.0；country-area1 = Hong Kong，
運行中机组）生成，用 `locate.Locator` 定位。

```jsonc
{
  "vintage": "Global Energy Monitor Global Integrated Power Tracker（…版地圖數據）",
  "rule": "发电廠為 GEM 追踪的全部運行中机组…本港沒有商業礦山與油氣田…",
  "sources": ["hk_energy"],
  "types": [{"id": "coal_plant", "name": "煤電廠", "category": "energy", "emoji": "🏭", "icon": "r-coal_plant",
             "color": "#8a8378", "unit": "MW", "description": "…", "source": "hk_energy"}],
  "items": [{"type": "gas_plant", "name": "Lamma Power Station", "name_en": "…", "x": …, "y": …, "cell": 9830,
             "value": 2000, "detail": "投產 1982；中華电力", "state": "T", "county": null, "cbsa": "T"}],
  "summary": {"note": "…", "national": {"gas_plant": {"count": 2, "value": 4000, "unit": "MW"}},
              "states": {"T": {"gas_plant": {"count": 1, "value": 2000, "unit": "MW"}}}}
}
```

* `state`＝站點所在分區代號；`county` 恒 null；`cbsa`＝分區代號。
* `value` 單位：MW（铭牌容量，運行中机组合計）。無值為 null，从不為 0。
* 只有有站點的類型才列入 `types`。本階段只有发电廠（無礦山、無油氣田——rule 已說明）。

## 可選地圖層檔案

以下檔案皆為**可選**：應用与 `check` 沒有它們也能運行，各自 owning builder 的 `check(web_dir)` 校驗自己的檔案。
共同規則：

* 頂層总有的鍵：`"version"`、`"vintage"`（字串或 `{part: 字串}`）、`"sources"`（sources.json 的 id）。
* `cell`＝world.json 格索引（pointy-top odd-r，`row * cols + col`）；站點的 `cell` 為本港陸地格（`owner >= 0`），
  特別注明者除外。`x`、`y`＝地圖公里。`county` 恒 null；`cbsa`＝cities.json 的分區代號；`state`＝分區代號。
* 金額為**港元**；占比為 0..1 小数；`null`＝未知，从不為 0。
* 選取規則以文字發布在檔案内（`rule`/`rules`），供 UI 与百科引用。
* **加載**（瀏覽器）：`infrastructure`、`wonders` 与 `services` 在首幀後立即加載（各保持 **< ~400 kB**；
  infrastructure 加入第五級 tertiary／tertiary_link 後約 378 kB——該級以 0.4 km 簡化以控制體積）。

### infrastructure.json（即時加載）

地塊改良（HK，HK_PLAN §5.5）：铁路与道路以折線原形保留（v2），加上機場、港口、渡輪與邊境管制站站點。
由 `pipeline/build/infrastructure.py` 从 `hk_osm`（OpenStreetMap via Overpass，ODbL，裁剪到區界）生成。

```jsonc
{
  "version": 1,
  "vintage": {"roads": "OpenStreetMap contributors, Overpass extract …", "rail": "…", "ports": "…", "airports": "…",
              "ferries": "…", "border_control": "…"},
  "sources": ["hk_osm", "hk_td_roads"],
  "rules": {"roads": "…", "rail": "…", "ports": "…", "airports": "…",
            "ferries": "OSM route=ferry 航線…", "border_control": "八個陸路邊境管制站…"},   // 繁中選取規則，UI 引用
  "notes": {"airports": "AAHK 統計無開放檔案…", "ports": "吞吐量無官方匯總…",
            "ferries": "航線僅示意；沒有班次、票價或載客量…", "border_control": "位置取自 OSM 地物中心…"},
  "units": {"passengers": "人次", "cargo_t": "吨", "teu": "标准箱（TEU）", "movements": "架次"},
  "road_classes": [{"id": "motorway", "name": "高速公路"}, {"id": "trunk", "name": "主幹路"},
                   {"id": "tertiary", "name": "三級道路（含 link）"},
                   {"id": "primary", "name": "主要道路"}, {"id": "secondary", "name": "次要道路"},
                   {"id": "crossing", "name": "隧道／橋樑（虛線示意）"}],
  "rail_tiers": [{"id": "heavy_rail", "name": "重型鐵路（港鐵、東鐵、西鐵）"},
                 {"id": "light_rail", "name": "輕鐵（含機場 APM）"}, {"id": "tram", "name": "電車"},
                 {"id": "crossing", "name": "隧道／橋樑（虛線示意）"}],
  "hubs": {},
  "port_types": {"coastal": "海岸港口／貨櫃碼頭"},
  "coord_scale": 0.05,                        // v2：折線座標為整數，單位＝coord_scale 公里（50 米網格）
  "roads": [[0, "青沙公路", [823, 704, 826, 710, …]]],  // v2：[級索引, 路線名或 null, 折線座標（整數）]
  "rail":  [[0, "港鐵屯馬綫", [920, 761, 923, 766, …]]], // v2：[tier, 線名或 null, 折線座標（整數）]；
  "stations": [{"name": "金鐘", "name_en": "Admiralty", "x": 46.3, "y": 42.8,   // 地圖 km；
                "line": "港鐵島綫 Island Line", "tier": 0}],                      // 所屬線與 tier（重型 0／輕鐵 1）
  // v1（舊檔）為六角連線 [格a, 格b, 級索引, 名]，前端仍相容；v2 把 OSM 線形以 0.2 km 簡化後串成連續折線，
  // 不再柵格化到六角，地圖按級別粗細與虛線（crossing）繪製。
  "ports": [{"id": "port-1", "name": "葵青貨櫃碼頭", "label": "…", "type": "coastal", "rank": 1,
             "cargo_t": null, "foreign_t": null, "teu": null, "year": null,
             "x": …, "y": …, "cell": 9830, "county": null, "cbsa": "S", "state": "S"}],
  "airports": [{"id": "HKG", "name": "香港國際機場", "name_en": "…", "city": null, "hub": "L",
                "passengers": null, "passengers_prev": null, "cargo_t": null, "movements": null,
                "year": null, "rank": 1, "x": …, "y": …, "cell": …, "county": null, "cbsa": "T", "state": "T"}],
  "ferries": [["中環—長洲 Central - Cheung Chau", [923, 771, 918, 766, …]]],  // [航線名, 折線座標（整數，coord_scale km）]
  "border_control": [{"id": "lo_wu", "name": "羅湖管制站", "name_en": "Lo Wu Control Point",
                      "x": …, "y": …, "cell": 2208, "county": null, "cbsa": "N", "state": "N",
                      "osm_type": "way", "osm_id": 222611816}]  // 8 個陸路管制站，各一代表點
}
```

* **連線**相鄰格，至少一端為本港陸地（`owner >= 0`），兩端都非境外（`owner != -2`）。線每 0.25 公里採樣，
  缺口以六邊形線走補，只擦角的格丢弃。同一對只出現一次，取最高級／級。
* **crossing 級**：橫跨水面聯絡兩陸的線（港口隧道、橋樑，如屯門－赤鱲角隧道、港珠澳大橋連接路、海底鐵路隧道）
  以 `crossing` 級／tier 輸出，地圖以虛線示意；識別依據為運輸處道路網（第二代）中線之 ELEVATION（負＝地下，
  按街名／頂點邻近對應）或連續三個頂點落於開闊水域（水六邊形的陸地相鄰中位數 ≤ 1.5）、或該段六成以上頂點落於水域。僅擦過海岸六角
  centre 的道路仍為路面級；陸地上的高架橋亦不虛線化。
* **stations**：OSM railway=station／halt 節點（獨立可選的 Overpass chunk，鏡像故障時缺漏不影響線形），
  投影到地圖 km 並吸附到最近的重型／輕鐵線形（0.45 km 內）；地圖以圓點繪製、懸停顯示站名與所屬線。
* **铁路級**：見 `rail_tiers`（OSM railway=rail / light_rail / tram；排除 service/disused）。
  **道路級**：見 `road_classes`（OSM highway=motorway/trunk/primary/secondary/tertiary/tertiary_link；tertiary 為第五級，以 0.4 km 簡化、最細線寬、自中縮放（MINOR_MIN_RPX=12）才顯示）。
* **機場**：HKIA 一座；旅客吞吐量 null（AAHK 無開放檔案，notes 說明）；`hub: "L"` 為編輯判断（公開事实）。
* **港口**：OSM 暫無香港的 landuse=port 用地面，本版不顯示港口數置；吞吐量 null（notes 說明）。
* **ferries**：OSM `route=ferry` 航線（Overpass 全框查詢）。原線先裁剪到地圖框，兩端吸附到最近的連通水域
  （優先最大水域），再以 A* 沿水域格重新計算——加入陸地鄰接與轉向懲罰，令航線離開海岸、繞過島嶼；最後以
  水域可見性簡化並在量化後覆核。只走水面，於碼頭對開海面結束；沒有連通水域的航線會被略去，從不畫成跨陸
  直線。跨境航線只保留香港範圍內的一段。`route=ferry` 但屬主題公園筏子的航線已排除；班次／票價／載客量為 null。
* **border_control**：八個陸路邊境管制站（羅湖、落馬洲、落馬洲支線、文錦渡、沙頭角、深圳灣、香園圍、港珠澳大橋
  香港口岸）。自 OSM `border_control=yes` 及名稱含「管制站」／「港珠澳大橋香港口岸」的地物，過濾巴士／小巴路線後，
  每個管制站按關係＞路徑＞節點取一個代表點（地物中心）。深圳灣管制站港方口岸區在 18 區邊界外，因此其格為海格
  （`state` 為 null）；地圖仍按座標繪製。

### wonders.json（即時加載）

由 `pipeline/build/wonders.py` 从 `hk_osm`（OSM boundary=national_park，重心在境內）与 `hk_ugc`
（教資會開放數據）生成；`cities.json`（如存在）用于 `cbsa`。版本 **1**（HK）。

```jsonc
{
  "version": 1,
  "vintage": {"parks": "OpenStreetMap contributors, Overpass extract …", "universities": "教資會…"},
  "sources": ["hk_osm", "hk_ugc"],
  "rules": [{"id": "country_park", "kind": "natural", "kinds": ["natural"], "year": null, "text": "全部郊野公園…"},
            {"id": "special_area", …}, {"id": "marine_park", …}, {"id": "geopark", …},
            {"id": "restricted_area", …}, {"id": "nature_park", …}, {"id": "sssi", …},
            {"id": "university", "kind": "university", "kinds": ["university"], "year": null, "text": "…"}],
  "national": {"country_park": 24, "special_area": 7, "marine_park": 8, "geopark": 1, …, "university": 8},
  "wonders": [{"id": "osm-q7675776", "name": "大欖郊野公園 Tai Lam Country Park", "short": "大欖",
               "name_en": "Tai Lam Country Park",
               "kind": "natural", "rule": "country_park", "rank": 1,
               "metrics": {"area_km2": 32.9, "districts": ["T", "L"], "operator": "漁農自然護理署…", "wikidata": "Q7675776"},
               "desc": "郊野公園（…）。面積約 32.9 平方公里，涵蓋 2 個區…",
               "x": …, "y": …, "cell": …, "cells": [5123, …],   // 公園覆蓋的格（保護地暈线用）；大學為 null
               "county": null, "cbsa": "T", "state": "T", "curated": false, "geo": "osm", "approx": false}],
  "unplaced": [{"rule": "…", "name": "…", "reason": "…"}]
}
```

* 規則（全部為公開清單，無手工挑選）：
  * `country_park` / `special_area` / `marine_park` / `geopark` / `restricted_area` / `nature_park` / `sssi`：
    OSM `boundary=national_park` 且重心在境內的關係，按名稱归类；面積由環計算（平方公里），覆蓋分區由格計算。
  * `university`：教資會資助院校全部八所（官方座標）。
* 數個奇觀可共享同一格；讀者不應假设一格一奇觀。
* `cells`：公園的陸地＋水域格（供「保護地」暈线層）；大學為 null。

## services.json（即時加載）

由 `pipeline/build/services.py` 从 `hk_services` interim（醫院管理局、衞生署、消防處、香港警務處的
data.gov.hk／CSDI 官方名冊）生成，用 `locate.Locator` 定位。版本 **1**（HK）。

```jsonc
{
  "version": 1,
  "vintage": "data.gov.hk 官方名冊（醫院管理局、衞生署、消防處、香港警務處）",
  "sources": ["hk_services"],
  "rules": {"hospital": "…", "fire_station": "…", "police_station": "…"},
  "notes": {"hospital": "官方沒有逐間醫院的急症室／病床／人手…", "fire_station": "…", "police_station": "…"},
  "types": [{"id": "hospital", "name": "醫院", "name_en": "Hospital", "icon": "fac-hospital",
             "color": "#b43a3a", "description": "…"}],
  "items": [{"id": "hospital-1", "type": "hospital", "name": "瑪麗醫院", "name_en": "Queen Mary Hospital",
             "address": "香港薄扶林道102號", "address_en": "102 Pok Fu Lam Road",
             "operator": "醫院管理局（香港島醫院聯網）", "operator_en": "Hospital Authority (Hong Kong Island Cluster)",
             "telephone": null, "beds": null, "ae": true,
             "x": …, "y": …, "cell": …, "county": null, "cbsa": "A", "state": "A", "source": "ha"}],
  "counts": {"hospital": 53, "fire_station": 84, "police_station": 38},
  "unplaced": [{"type": "fire_station", "name": "深圳灣消防局", "lon": …, "lat": …,
                "reason": "沒有本港陸地格（深圳灣港方口岸區在 18 區界外）"}],
  "states": {"A": {"hospital": 4, "fire_station": 2, "police_station": 2}}   // 每區各類數量
}
```

* **hospital**：醫院管理局《醫院／機構目錄》中名稱含「醫院」／Hospital 的醫院（39），加衞生署持牌私營醫院（14）；
  不包括診所、日間醫療中心、護養院及輸血服務中心。`ae` 為官方急症室標記（私營醫院為 null）；`beds` 只在私營
  醫院名單有提供。
* **fire_station**：消防處消防局名單共 85 個；剔除滅火輪消防局、海上救援局、滅火輪基地及舊大澳消防局後，
  84 個可放在本港陸地。深圳灣消防局位於深圳灣港方口岸區（18 區界外），本圖沒有該處陸地格，列入 `unplaced`
  而不畫在海面。
* **police_station**：警務處區／分區警署（38）；剔除兩個 sub-division（赤柱、山頂）。
* 座標取官方 WGS-84。設施以 `Locator.place(..., rings=2)` 吸附到最近的**本港陸地格**：機場北／東、赤鱲角南北、
  港珠澳大橋等官方座標落在 500 米土地覆蓋判為水域的填海地，會移到機場島／口岸的陸地格，不會畫在海面。
  同一類別、同名、250 米內只保留一筆。
* 公開名冊沒有逐站的人手、消防車、警力或回應時間，因此不顯示（缺席，不是 0）。



清單：`{id, title, publisher, homepage, license, description, used_for, vintage, files: [{file, url, retrieved,
sha256, bytes}], used_by}`。只列地图實際使用的 sources（builder REQUIRES 它，或它有 processed interim）；
`used_by` 列出讀它的 builder。`vintage` 為字串（逐清單的 vintage dict 以「；」連接）。`files` 只列最新
`process()` 用到的檔案（`_files`），若無則列全部 manifest 項。

## 瀏覽器模組边界（web/js）

* `world.js`：`prepareWorld(world, cities, extras) → w`，含 `w.grid`、`w.raw`、`w.stateColor[]`、
  `w.cityByCell: Map<cell, city>`；`applyLens(w, lens, band = null)` 設 `w.colors`/`w.rgb`；
  导出 `WATER = -1`、`FOREIGN = -2`。
* `camera.js`：`Camera`，含 `fit()`、`toScreen()`、`toWorld()`、`zoomAt()`、`panBy()`、`centerOn()`、
  `flyTo(x, y, scale, ms)`、`step(dt)`、`view()`。
* `render/*`：地图繪制与旗標。`main.js` 持有輸入、狀態与接線。`ui/*` 持有 DOM 面板。
* `state` 物件（`main.js` 持有，`render/*` 讀）：`cities`、`lens`、`band`、`hoverCell`、`selectedCity`、
  `selectedState`、`showResources`。
* `render/snapshot.js`：`renderToCanvas(target, cam, w, state, nation, opts)` 離屏繪制完整幀（分享圖、OG 卡）。

## 瀏覽器扩展 API（window.__app；main.js「extension API」、app/api.js）

扩展位于 `web/js/ext/<name>/index.js`，导出 `install(app)`；`ext/index.js` 加載 `cityView` 与 `layers`。
API（静态層注冊、hover/click、地圖開關、URL hash、可選狀態与调试把手）与 chinaciv 相同，見
`docs/DATA_CONTRACTS.md`（chinaciv 版）§「瀏覽器扩展 API」；hkciv 的差異：

* 層 id：`rail`（三級）、`roads`（四級）、`ferries`（渡輪航線）、`hubs`、`border`（邊境管制站）、
  `hospitals`、`fire_stations`、`police_stations`、`wonders`（＋`protected` 暈线、`plates` 牌子）。
* `MOTIF_BY_WORD`（ext/layers/model.js）按繁中名稱匹配奇觀母題（郊野公園→forest、海岸公園→coast、地質公園→canyon）。
* URL：`#city=<分區代號>&view=city` 打開某區的城市界面；`#state=<分區代號或名稱>`。

## 透镜（Lenses）

`lenses.json`（由 `pipeline/build/lenses.py` 產生，`REQUIRES = ["_world", "cities.json", "hk_censd_pop",
"hk_censd_econ", "hk_censd_edu", "hk_censd_income", "hk_censd_age", "hk_censd_tenure"]`）沿用 usaciv 的形状：

```jsonc
{
  "vintage": "政府統計處 2025 年中期人口估計、業務機構統計、教育程度、住戶收入、年齡、居住權及人口增長統計（110-02001、215-16002、110-06812、130-06806、110-06831、110-06811、130-06803）",
  "groups": [{"id": "population", "name": "人口"}, {"id": "economy", "name": "經濟"},
             {"id": "education", "name": "教育"}, {"id": "housing", "name": "房屋"}],
  "lenses": [{
    "id": "pop_density", "name": "人口密度", "group": "population", "emoji": "👥",
    "unit": "人/km²", "format": "int", "scale": "log", "ramp": ["#f5eed9", …, "#5a2024"],
    "domain": [1000, 100000], "values": [null, 59371, …, null],  // 逐格：陸地格＝所屬分區值，水／境外＝null
    "description": "…", "source": "hk_censd_pop"
  }]
}
```

* 目前九個透鏡：`pop_density`（人口 ÷ 區面積）、`emp_density`（從業人數 ÷ 區面積），均為 2025 年、對數色階；
  `edu_degree`（15 歲及以上人口中學位持有人的比例，110-06812）、`income_median`（家庭住戶每月收入中位數，
  130-06806）、`age_median`（人口年齡中位數，110-06831）、`pop_growth`（2020→2025 人口變化率，110-02001）、
  `old_age_share`（65 歲及以上比例，110-06811）、`owner_occupier`（自置居所住戶比例，130-06803）與
  `finance_professional`（金融及保險＋專業／科學／技術行業就業比例，215-16002），均為 2025 年、線性色階。
  `format: "pct"` 的值為 0..1 的分數（圖例顯示百分比；`pop_growth` 可為負）；`income_median` 為
  `format: "money"`（HK$），`age_median` 為 `format: "int"`（歲）。
* `values` 長度＝world 格數；同一分區的全部陸地格取同一值；`null` 表示無值（非 0）。
* 樓價／租金（差餉物業估價署）與交通流量沒有開放的區級數據，本版不造假；透鏡坞與「透鏡」百科頁現在會顯示。