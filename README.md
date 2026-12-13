# hkciv（文明香城）：用真实数据画成策略游戏地图的香城

> **本地图仅供个人学习、研究使用。** 行政边界依据民政事务总署开放数据「区界」档案绘制；
> 交通与水文线形取自 OpenStreetMap（© OpenStreetMap contributors，ODbL 1.0）；
> 地形取自 SRTM（NASA/USG）与 ETOPO1（NOAA）；土地覆盖取自 MODIS（NASA）；发电廠数据来自 Global Energy Monitor（CC BY 4.0）。

hkciv 是一个**可视化作品（不是游戏）**：把真实的中华人民共和国香港特别行政区画成回合制 4X 策略游戏
（《文明》风格）的六边形地图。地形来自真实高程与土地覆盖；18 个区议会分区各有一面旗标，上面的人口与产出
来自政府统计处的官方统计；铁路、道路、机场、港口、发电廠和郊野公園都画在它们所在的地块上。每一个数字都能在
应用内的**百科 → 数据来源**里追溯到出处（档案 URL、sha256、下载日期）。

本项目改编自 Andrej Karpathy 的 [usaciv](https://karpathy.ai/usaciv)（MIT 许可证），沿用 chinaciv 的架构与
全部手绘代码美术，把数据管线和界面改成香港版、繁體中文。

它是一个静态网站：原生 ES 模块 + Canvas 2D，没有框架、没有 npm、没有构建步骤。数据由一个只用 Python 标准库
的小管线从公开下载生成，不需要任何 API 密钥。

## 第一階段包含什么

- **地图**：0.5 公里六边形网格（等距圆柱投影，原点 114.158°E / 22.35°N，108×93 格，约 1,850 个本港陆地格）。
  地形取自 SRTM 30 米高程（每 5 点取 1，约 150 米网格）与 MODIS 土地覆盖（MCD12Q1 IGBP 2024，500 米），
  画出森林、耕地、草地、灌丛、湿地、城镇与裸地；主要河流（城门河、梧桐河等）与水塘（船湾淡水湖、万宜水库等）
  取自 OpenStreetMap；分区按颜色区分并标注繁体中文名。
- **疆域**：按民政事务总署区界档案绘制 18 个区议会分区（港岛 4 区、九龙 5 区、新界 9 区）；本图唯一的陆地
  边境是与内地的界线（深圳河、深圳湾及边境管制站一带）；内地海岸以雾化背景显示；海上边界不绘制。
- **分区（旗标与面板）**：18 面旗标——每区一面，标在分区陆地范围最深处。分区数字覆盖整个行政区（含离岛与
  新界乡郊），不只是市区。
- **产出（顶栏与旗标）**：
  | 产出 | 对应的真实指标 | 覆盖 |
  |---|---|---|
  | 💰 就業 | 从业人数（业务机构统计，公务员除外，2025 年月度年平均） | 18/18 区 |
  | ⚙️ 製造建築 | 制造业（C）＋建筑地盘（F，只包括地盘手工工人）从业人数 | 18/18 区 |
  | 🌾 糧食 | 暂缺：官方统计没有分区的第一级产业指标 | – |
  | 🔬 科研 | 暂缺：没有分区的研发统计 | – |
  | 🎭 文化 | 暂缺：没有分的文化产业统计 | – |

  香港的官方统计**没有分区 GDP**（政府统计处的国家账目只按全港编制），因此金币产出以就业人数为经济活动
  指标；全港 GDP（2025 年，按当期市场价格，3.33 万亿港元）与三次产业在 nation.json 与全港报告里。
  每项产出对所有分区使用同一口径，且该口径须覆盖至少 75% 的分区，否则整项留空；没有数据的分区一律为空
  （显示“–”），从不记为 0。映射规则写在 `pipeline/build/yields.py`，也发布在 nation.json 和百科的“产出”页。
- **分區檔案（城市界面）**：点击分区打开，含人口（年中估计 2002–2025 序列）、2021 年人口普查对照、面积、
  密度、扶养比、从业人数与行业结构（17 个行业主类）、2021 年普查档案（年龄中位数、性别比率、教育程度、
  家庭住户收入中位数、租金中位数、楼面面积、同区工作人口等）、交通与奇观、资源和同规模分区比较
  （如 `#city=S&view=city` 打开葵青）。
- **地块改良**：铁路三级（重型铁路／轻鐵／電車）、道路四级（快速公路／主幹路／主要道路／次要道路，
  OpenStreetMap）；赤鱲角机场（AAHK 官方客运统计无开放档案，吞吐量留空并注明）；葵青货柜码头等港口用地
  （吞吐量同理）。
- **资源**：发电廠（Global Energy Monitor GIPT 追踪的 HK 运行中机组：青山、南丫等，按铭牌容量）。
  本港没有商业矿山与油气田——应用内明说，而不是留一个无解释的空层。
- **奇观**（按公开规则选取）：全部郊野公園、特別地區、海岸公園／保護區、世界地質公園、限制地區、
  自然生態公園（OSM boundary=national_park，附渔农自然护理署运营者标注与 Wikidata 编号，面积由边界计算）
  与全部八所教资会资助院校（官方座標）。
- **百科（Almanac）**：关于本图、地图说明（边界来源与统计口径）、产出、分区、地形、资源、地块改良、奇观、
  数据来源（每个来源的发布者、许可、所用文件的 URL 与下载日期）。
- **分享与导航**：地址栏始终保存当前视图；`/` 搜索分区（支持中英文），`?` 查看快捷键；手机可用。

## 快速开始

需要 [uv](https://docs.astral.sh/uv/)（会自动准备 Python 3.11+），无需安装其他东西。

```bash
./start.sh                 # 后台启动并打开浏览器（自动找空闲端口：8765 起）；./start.sh --no-open 只启动
./stop.sh                  # 停止后台服务器
```

macOS 上也可以直接双击 `play.command`。想在前台运行、看实时日志，用：

```bash
uv run python -m pipeline serve        # http://127.0.0.1:8765
```

`web/data/` 已生成好，直接运行即可；`web/` 是一个自包含的静态网站。

从原始发布者重新生成数据：

```bash
uv run python -m pipeline all          # 下载（有缓存）→ 处理 → 生成 web/data/*.json → 校验
uv run python -m pipeline all --offline   # 只用已缓存的下载，不联网
uv run python -m unittest discover -s tests
```

首次完整运行会向 `data/raw/` 下载约 150 MB（SRTM 瓦片、GEM 电力追踪 CSV、BESS 统计表、Natural Earth、
Overpass 提取等），之后复用缓存。

**Overpass 镜像说明**：铁路／道路／河流／郊野公園边界来自公共 Overpass API（无密钥），镜像依序尝试
maps.mail.ru、overpass.osm.ch、private.coffee、kumi.systems（overpass-api.de 封锁本网络）。公共镜像经常过载
（maps.mail.ru 504，节点查询尤其如此）或维护（数据库错误），管线按四象限分块并多轮重试
（`pipeline/sources/hk_osm.py`）；车站节点是独立的可选 chunk，镜像故障只影响车站圆点、不影响线形。
若 `fetch hk_osm` 失败，其余数据不受影响；镜像恢复后
重新运行 `uv run python -m pipeline fetch hk_osm && uv run python -m pipeline process hk_osm &&
uv run python -m pipeline build world infrastructure wonders` 即可补全交通与公园图层。
maps.mail.ru 在 macOS 上可能需要把 `SSL_CERT_FILE` 指向系统根证书：
`security find-certificate -a -p /System/Library/Keychains/SystemRootCertificates.keychain > roots.pem`。

### 命令

```bash
uv run python -m pipeline list                        # 数据源与构建器（按构建顺序）
uv run python -m pipeline fetch [source …]            # 下载原始文件（有缓存；--force 重新下载）
uv run python -m pipeline process [source …]          # 原始文件 → data/interim/<source>.json
uv run python -m pipeline build [builder …]           # interim → web/data；已是最新的会跳过（--deps 连同上游）
uv run python -m pipeline check                       # 校验 web/data 并输出数据质量报告（有 FAIL 时退出码 1）
uv run python -m pipeline serve [--port 8765]         # 本地服务 web/
uv run python -m pipeline package                     # hkciv.zip：可上传的网站，内含源码 hkciv-source.zip
```

## 工作原理

```
pipeline/
  core/       公共部件：带来源清单的缓存下载（fetch.py）、Source 基类、港版等距圆柱投影（geo.py）、
              六边形网格（hexgrid.py）、分区表（hk.py）
  sources/    每个发布者一个模块：fetch() 下载原始文件，process() → data/interim/<id>.json
  build/      构建器：把数据放到六边形地图上 → web/data/*.json（world, cities, states, infrastructure,
              resources, wonders, catalog）；locate.py 负责经纬度 → 格子/分区
  check.py    按 docs/DATA_CONTRACTS.md 校验 web/data，输出数据质量报告
tests/        unittest 测试（仅标准库）
web/          静态网站：js/（地图渲染、分区旗标、面板、百科）、js/render/（地形与美术）、
              js/ext/（城市界面、地图图层两个扩展）、data/（生成的 JSON）、dev/（美术样张）
docs/         DATA_CONTRACTS.md（每个数据文件的格式，管线与浏览器共同遵守）、HK_PLAN.md（设计决定与决策日志）
```

流程始终是 **数据源 → interim → 构建器 → web/data**。`catalog` 根据各数据源的下载清单生成 `sources.json`
（每个文件的 URL、sha256、大小和日期），这就是百科里的参考文献；`check` 是最后的关口。

编号约定：分区用官方一字母区议会分区代号（A–T，无 I/O；沿用 legacy 键名 `fips`/`state`/`cbsa`）；
**没有县级**。金额单位为港元（HKD）。统计年＝2025（中期人口估计），普查年＝2021。

## 数据来源

全部公开，均无需 API 密钥。百科的“数据来源”页列出了实际使用的每个文件。

| 数据 | 发布者 / 出处 | 用途 |
|---|---|---|
| 区议会分区边界 | 民政事务总署开放数据「区界」（data.gov.hk） | territory 轮廓、18 区分区、边境、查找 |
| 人口／面积／密度 | 政府统计处统计表 110-02001（api/get.php 开放 JSON） | 分区人口（年中估计 2002–2025）、面积、密度、增长 |
| 扶养比 | 政府统计处统计表 110-06833 | 分区扶养比（2001–2025） |
| 就业／行业结构 | 政府统计处统计表 215-16002 业务机构统计 | 金币／生产力产出、就业结构（2025 年月度年平均） |
| GDP／三次产业 | 政府统计处统计表 310-34102、310-34101 | 全港 GDP（2025）与三次产业 |
| 人口普查档案 | 2021 年人口普查分区数据 DC_21C.CSV（census2021.gov.hk） | 城市界面的分区档案（约 109 项指标） |
| 郊野公园统计 | 渔农自然护理署 countrypark_statistic CSV | 百科背景数字 |
| 大学 | 教资会 UGC-Funded-Institutions CSV | 奇观：八所资助院校（官方座標） |
| 地形 | SRTM 1 角秒（NASA/USG），经 Mapbox elevation-tiles-prod 公共桶 | 陆地高程、起伏晕渲 |
| 海洋深度 | ETOPO1 1 角秒（NOAA NCEI，经 ERDDAP） | 海洋／近岸着色、水深 |
| 土地覆盖 | MODIS MCD12Q1 v061 IGBP 2024（NASA GIBS WMS） | 地表类型与占比 |
| 铁路／道路／河流／水塘／山峰／跑道／郊野公園边界 | OpenStreetMap（Overpass API 提取） | 地块改良、奇观边界、河流水塘 |
| 发电廠 | Global Energy Monitor GIPT（CC BY 4.0） | 资源层（发电廠） |
| 邻地（内地海岸） | Natural Earth 1:10m（标准版） | 境外雾化背景 |

### 如何正确理解这张图

- **产出只是给真实数字起的游戏名字。** 就業就是从业人数；製造建築就是制造＋建筑地盘从业人数。
  粮食用、科研、文化没有分区官方指标，留空并说明原因。
- **统计年份统一为 2025 年**（中期人口估计、业务机构统计、GDP）。某分区没有该年数据时留空，不用其他年份
  替代；旗标上暗色显示的人口为 2021 年人口普查数字，分区面板会注明。
- **分区 GDP 不存在**：政府统计处没有发布分区 GDP，显示“–”而不是 0；全港 GDP 见 nation.json 与全港报告。
- **位置是示意性的。** 每个六边形约 0.65 平方公里；港口放在其主要港区；铁路与道路为概括线形（0.4 公里
  简化），里程为近似值，不是官方统计。
- **入选靠规则而非印象。** 机场、港口、资源和奇观的入选规则都写在数据文件里，并在应用中展示。
- **坐标系：** 各发布者的原发布座标（按 WGS-84 理解），未作转换；500 米格下任何基座差异可忽略。

### 合规说明

- 本地图仅供个人学习、研究使用，不含任何军事内容。
- 行政边界只采用民政事务总署开放数据；内地海岸轮廓取自 Natural Earth，仅作背景。
- OpenStreetMap 数据遵循 ODbL 1.0（需署名“© OpenStreetMap contributors”）；GEM 数据遵循 CC BY 4.0；
  Wikidata CC0；Natural Earth 公有领域；SRTM／ETOPO1／MODIS 为美国政府作品（公有领域）。
- 上述说明同时显示在应用的“帮助”（`?`）与“百科 → 地图说明 / 数据来源”中。

### 致谢与许可

代码采用 MIT 许可证（见 [LICENSE](LICENSE)），源自 Andrej Karpathy 的 usaciv（© 2026 Andrej Karpathy，MIT），
并经 chinaciv 架构改编。许可只覆盖代码，不覆盖数据：各数据集遵循其发布者的条款。重新使用时请保留相应署名。

外观受回合制 4X 策略游戏启发，但所有图标、纹理和图形都由代码绘制；本项目与任何游戏发行商无关。

## 第二階段设想

- 分区层级的更细数据：TPU／选区（DCCA）边界与普查数据（CSDI 门户若开放 API）。
- 古迹与历史建筑（AMO 宣布 monuments／graded buildings）、红树林、鱼类养殖区、海岸公园边界。
- 透镜（lenses.json）：人口密度、就业密度、楼价／租金（差餉物业署）、交通流量。
- 时间滑块：2002–2025 人口序列（已在 pop_series）；GDP 序列（310-34102 已有 2000–2025）。
- 渡轮航线、边界管制站、行车隧道／桥梁图层。
- 顾问仪表盘（usaciv advisors）的中文版。

欢迎分叉与实验。