// The Almanac: what every number means and exactly where it comes from.
import { resolveTables } from "../terrain.js";
import { esc } from "../format.js";
import { parseHex, luminance } from "../color.js";
import { icon, glyph } from "./icon.js";
import { noticeHtml, ATTRIBUTION } from "../app/help.js";

// A short SVG sample of a line symbol for the map legend: dash pattern in px ("" = solid), colour, width, and the
// casing under it (a pale halo for boundaries).
const legendLine = (dash, color, width = 2, casing = "rgba(255,232,160,.55)", dashedCase = false) => {
  const da = dash ? ` stroke-dasharray="${dash}"` : "";
  return `<svg width="44" height="10" viewBox="0 0 44 10" aria-hidden="true" style="vertical-align:middle"><line x1="1" y1="5" x2="43" y2="5" stroke="${casing}" stroke-width="${width + 2}"${dashedCase ? da : ""}/><line x1="1" y1="5" x2="43" y2="5" stroke="${color}" stroke-width="${width}"${da}/></svg>`;
};

// Chinese headings of the wonder rule ids in wonders.json (used when a rule carries no `name`).
const WONDER_RULE_NAMES = {
  country_park: "郊野公園", special_area: "特別地區", marine_park: "海岸公園／保護區", geopark: "世界地質公園",
  restricted_area: "限制地區", nature_park: "自然生態公園", sssi: "具特殊科學價值地點", university: "教資會資助院校",
};

const COVER_ICON = { forest_deciduous: "l-forest", forest_evergreen: "l-forest", forest_mixed: "l-forest", cropland: "l-farmland", pasture: "l-farmland", urban: "l-developed" };
// Glyph colour that reads on a resource medallion (dark on light faces such as nuclear yellow or silver).
const inkOn = (hex) => {
  try { return /^#[0-9a-f]{6}$/i.test(hex || "") && luminance(parseHex(hex)) > 0.4 ? "#1c1710" : "#f8f0d8"; } catch { return "#f8f0d8"; }
};
const CATEGORY = { energy: "能源", mineral: "礦產", agri: "農業" };
const fmtNum = (v) => (Number.isFinite(v) ? v.toLocaleString("zh-HK") : "–");

/**
 * data: {world, nation, lenses, sources, w, resources, states, getData(name) → app.data[name] (infrastructure,
 * wonders, services: loaded after the first frame, so read when a page opens)}
 */
export function initPedia(data) {
  const modal = document.getElementById("pedia");
  const card = modal.querySelector(".modal-card");
  const nav = document.getElementById("pedia-nav");
  const body = document.getElementById("pedia-body");
  const srcName = (id) => data.sources?.find((s) => s.id === id)?.title || id || "";
  const later = (name) => (typeof data.getData === "function" ? data.getData(name) : null) || null;
  let restoreFocus = null;

  const h2 = (ic, fb, text) => `<h2>${icon(ic, fb, { size: 24 })}<span>${esc(text)}</span></h2>`;
  const g = data.world.grid || {};
  const notice = data.world.notice || null;
  const hasLenses = (data.lenses?.lenses || []).length > 0;
  const nScope = data.nation?.scope ? `<p class="muted">${esc(data.nation.scope)}</p>` : "";

  // Page ids (stable: other modules open pages by id) → [title, render].
  const pages = {
    about: ["關於本圖", () => `
      ${h2("pedia", "📖", "關於本圖")}
      <p>這是用策略遊戲風格繪製的真實香港。地圖上沒有虛構內容：每一塊地形、每一個分區和每一個數字都來自公開數據，
      出處列在<i>數據來源</i>中。</p>
      <p class="pedia-notice">${noticeHtml(notice)}</p>
      <h4>制作方法</h4>
      <p>全圖採用等距圓柱投影（中央經線 ${esc(data.world.projection?.lon0 ?? 114.158)}°E、原點緯線 ${esc(data.world.projection?.lat0 ?? 22.35)}°N；
      在本圖約 90 公里的範圍內，其形變遠小於一個六邊形），切分為 ${fmtNum(g.cols)}×${fmtNum(g.rows)} 個六邊形，每格對角寬
      ${fmtNum((g.radius || 0.5) * 2)} 公里。每個六邊形歸屬於其中心所在的區議會分區。地形來自格內的地政總署
      DTM 高程採樣（鄰地為 SRTM）與 MODIS 土地覆蓋數據。</p>
      <p><b>分區</b>即 18 個區議會分區（民政事務總署區界檔案），既是地圖的著色分區，也是城市旗標：
      分區的數字覆蓋整個行政區（含離島與新界鄉郊），旗標標在分區陸地範圍最深處。</p>
      <p><b>邊境</b>：本圖唯一的陸地邊境是與內地的界線（深圳河、深圳灣及邊境管制站一帶）；海上邊界不在本圖繪製。</p>
      <h4>操作</h4>
      <p>拖動或方向鍵 / WASD 平移 · 滾輪、+/– 或雙擊縮放 · 點擊分區旗標或陸地打開詳情 · / 或 ⌘K 搜索 ·${hasLenses ? " L 切換透鏡 ·" : ""}
      R 顯示或隱藏資源 · ? 查看全部快捷鍵 · Esc 關閉。</p>
      <p>地址欄中始終保存著當前視圖（${hasLenses ? "透鏡、" : ""}選中對象和視角）的鏈接；用<i>分享</i>複製鏈接或下載圖片。</p>
      <h4>致謝</h4>
      <p>${esc(ATTRIBUTION)}</p>`],
    notice: ["地圖說明", () => `
      ${h2("terrain", "🗺️", "地圖說明")}
      <p class="pedia-notice"><b>${noticeHtml(notice)}</b></p>
      ${notice?.boundary ? `<h4>邊界數據</h4><p>${esc(notice.boundary)}</p>` : ""}
      ${(notice?.sources || []).length ? `<p class="muted">對應數據來源：${notice.sources.map((id) => esc(srcName(id))).join("、")}</p>` : ""}
      <h4>疆域</h4>
      <p>行政邊界（全港輪廓與 18 個區議會分區）只採用民政事務總署開放數據「區界」檔案。內地的海岸輪廓取自 Natural Earth，
      僅作背景（霧化顯示）。本圖不繪製海上邊界；維多利亞港、LP 等水域按 OpenStreetMap 的水塘／湖泊與海洋數據分類。</p>
      <h4>圖例</h4>
      <p class="pedia-legend">${legendLine("11 3 2.5 3", "#7a184a", 2.2)} 邊境 ${
        legendLine("", "rgba(15,10,5,.6)", 1.4)} 區界 ${legendLine("", "rgba(120,160,200,.8)", 1.4)} 海岸線</p>
      ${data.world.boundary?.note ? `<p class="muted">${esc(data.world.boundary.note)}</p>` : ""}
      <h4>統計口徑</h4>
      <p>全港合計與各分區數字取自政府統計處的開放統計表（人口：中期人口估計 110-02001；就業：業務機構統計 215-16002；
      GDP：310-34102，只按全港發布）。分區沒有官方 GDP，留空（顯示為“–”），而不是記為 0。無法取得時一律留空。</p>
      <p class="muted">本圖僅供個人學習、研究使用，不含任何軍事內容。</p>`],
    yields: ["產出", () => `
      ${h2("y-production", "⚙️", "產出")}
      <p>把《文明》的產出對應到真實指標。<b>香港的官方統計沒有分區 GDP</b>（政府統計處的國家賬目只按全港編製），
      因此<b>金幣＝各區從業人數</b>（業務機構統計，公務員除外）——這是最完整、覆蓋全部 18 區的官方分區經濟指標。
      其餘產出的口徑見下表（每項對所有分區使用同一口徑；沒有數據的分區留空）。</p>
      <table>${(data.nation?.yields || []).map((y) => `<tr><td class="ic" style="color:${esc(y.color)}">${glyph(y, 26)}</td><td><b style="color:${esc(y.color)}">${esc(y.label)}</b><br>${esc(y.description)}</td></tr>`).join("")}</table>
      ${nScope}`],
    states: ["分區", () => `
      ${h2("terrain", "🗺️", "分區")}
      <p>點擊陸地六邊形即可打開所在的區議會分區（18 區：港島 4 區、九龍 5 區、新界 9 區）。分區的數字取自政府統計處的
      分區統計表（${esc(data.nation?.vintage || "")}），人口為年中估計，就業為業務機構統計的從業人數。</p>
      <p><b>排名</b>（“第 3 / 18 位”）在有數據的區議會分區之間比較，1 為最大；缺少數據的分區不參與排名。</p>
      ${data.states ? "" : `<p class="muted">本次數據構建沒有 states.json，分區面板只顯示名稱。</p>`}`],
    terrain: ["地形", () => {
      const t = data.w?.tables || resolveTables(data.world.tables);
      const hasCover = Array.isArray(data.world.cover);
      const row = (x) => `<tr><td class="nm">${x.color ? `<span class="swatch" style="background:${esc(x.color)}"></span>` : ""}${
        COVER_ICON[x.key] ? icon(COVER_ICON[x.key], "", { size: 15 }) + " " : ""}<b>${esc(x.name)}</b></td><td>${esc(x.rule || "")}</td></tr>`;
      return `
      ${h2("terrain", "🗺️", "地形")}
      <p>每個六邊形取格內地政總署 5 米數碼地形模型（DTM，約每 100 米一個採樣點）的平均值；鄰地與 DTM 無覆蓋處
      改用 SRTM 30 米。地勢由平均高程和起伏度（採樣的標準差）決定；
      山體暈渲由 DTM 的坡面（坡度與坡向）計算，光線來自西北 45°，所以向光的山脊較亮、背光的山坡較暗。
      海洋深度取自 GEBCO（15 角秒），底色再按水深分四帶。本港最高點為大帽山（957 米），
      大嶼山、西貢與新界東部的山地構成郊野公園的主體。</p>
      <h4>${icon("l-forest", "🌲", { size: 16 })} 土地覆蓋</h4>
      ${hasCover
        ? `<p>每個六邊形的底色是格內陸地採樣中佔比最大的土地覆蓋類型（MODIS 500 米）。小符號顯示混合情況：樹木隨森林比例增減，
           田塊、蘆葦、灌叢和草叢分別表示耕地、濕地、灌木和草地。郊野公園的山林地帶以森林為主，城市地區以建成區為主。</p>
           <table>${t.cover.filter((x) => x.id > 0).map(row).join("")}</table>`
        : `<p class="muted">本次數據構建還沒有土地覆蓋圖層，陸地按高程著色。</p>`}
      <h4>地勢</h4>
      <table>${t.relief.map(row).join("")}</table>
      <h4>${icon("r-hydro", "💧", { size: 16 })} 水域</h4>
      <table>${t.water.filter((x) => x.id > 0).map(row).join("")}</table>
      ${(t.depth || []).length ? `<h4>水深分帶</h4>
      <p>海洋底色按 GEBCO 水深分帶，愈深愈暗，所以維港航道、吐露港與外海可以分辨。</p>
      <table>${t.depth.map(row).join("")}</table>` : ""}
      <h4>內地</h4>
      <p class="muted">邊境以外的內地國土覆蓋一層淡霧：僅作為背景顯示，不作詳細繪製。</p>`;
    }],
    lenses: ["透鏡", () => `
      ${h2("layers", "▤", "透鏡")}
      <p>透鏡按某一項指標給地圖重新著色（${esc(data.lenses.vintage || "")}）。圖例顯示各取值上有多少個六邊形；
      在圖例上懸停或拖動，地圖只顯示該區間。</p>
      ${data.lenses.lenses.length ? "" : `<p class="muted">本次數據構建沒有透鏡（lenses.json）。</p>`}
      ${(data.lenses.groups || [{ id: null, name: "" }]).map((gr) => {
        const ls = data.lenses.lenses.filter((l) => !gr.id || l.group === gr.id);
        if (!ls.length) return "";
        return `${gr.name ? `<h3 class="grp">${icon(`g-${gr.id}`, "", { size: 16 })} ${esc(gr.name)}</h3>` : ""}${ls.map((l) => `
          <div class="lens-entry"><div class="le-ic">${glyph(l, 26)}</div><div>
          <h4>${esc(l.name)}</h4><p>${esc(l.description)}<br>
          <i class="le-ramp" style="background:linear-gradient(90deg, ${(l.ramp || []).map(esc).join(",")})"></i>
          <span class="muted">刻度：${l.scale === "log" ? "對數" : "線性"}，${fmtNum(l.domain?.[0])}–${fmtNum(l.domain?.[1])} ${esc(l.unit || "")}${
            l.higher_is === "good" ? " · 越高越好" : l.higher_is === "bad" ? " · 越高越差" : ""}${l.source ? " · " + esc(srcName(l.source)) : ""}</span></p></div></div>`).join("")}`;
      }).join("")}`],
    resources: ["資源", () => {
      const r = data.resources;
      if (!r?.types?.length) return `${h2("resources", "⛏️", "資源")}<p class="muted">本次數據構建沒有資源圖層。</p>`;
      const count = new Map();
      for (const it of r.items || []) count.set(it.type, (count.get(it.type) || 0) + 1);
      const cats = [...new Set(r.types.map((t) => t.category || "other"))];
      return `
      ${h2("resources", "⛏️", "資源")}
      <p>資源標出發電廠所在的地塊。本港沒有商業礦山與油氣田，因此此層只有發電廠（GEM 追蹤的運行中機組，按廠雲彙總）。
      縮小時每個六邊形只顯示排位最高的資源，放大可看到更多。按 <b>R</b> 顯示或隱藏。</p>
      ${cats.map((c) => `<h4>${esc(CATEGORY[c] || c)}</h4><table class="res-table">
        <tr><th></th><th>類型</th><th>入選條件</th><th>站點數</th></tr>
        ${r.types.filter((t) => (t.category || "other") === c).map((t) => `<tr>
          <td class="ic"><span class="res-ic" style="background:${esc(t.color || "#24384f")};color:${inkOn(t.color)}">${glyph(t, 20)}</span></td>
          <td class="nm"><b>${esc(t.name)}</b>${t.unit ? `<br><span class="muted">單位：${esc(t.unit)}</span>` : ""}</td>
          <td>${esc(t.description || "")}<br><span class="muted">來源：${esc(srcName(t.source))}</span></td>
          <td class="num">${count.get(t.id) || 0}</td></tr>`).join("")}</table>`).join("")}`;
    }],
    improvements: ["地塊改良", () => {
      const inf = later("infrastructure");
      const rules = inf?.rules || {};
      const names = { roads: "道路", rail: "鐵路", ports: "港口", airports: "機場",
                    ferries: "渡輪航線", border_control: "邊境管制站" };
      const ruleRows = Object.entries(rules).map(([k, v]) => `<tr><td class="nm"><b>${esc(names[k] || k)}</b></td><td>${esc(v)}</td></tr>`).join("");
      const tierNames = (inf?.rail_tiers || []).map((t) => t.name).join("、");
      const classNames = (inf?.road_classes || []).map((c) => c.name).join("、");
      return `
      ${h2("t-rail", "🚄", "地塊改良")}
      <p>鐵路和道路畫成相鄰六邊形中心之間的連線：<b>鐵路</b>分三級（${esc(tierNames || "重型鐵路、輕鐵、電車")}），
      <b>道路</b>分級（${esc(classNames || "主幹路、主要道路")}）。機場與港口按規模排名，規模越大圖標越大，越早出現。
      在“圖層”菜單中可分別開關。</p>
      ${inf ? `${ruleRows ? `<table>${ruleRows}</table>` : ""}
        <p class="muted">${(inf.airports || []).length} 個機場 · ${(inf.ports || []).length} 個港口${inf.vintage ? ` · ${esc(typeof inf.vintage === "string" ? inf.vintage : Object.values(inf.vintage).join("；"))}` : ""}</p>
        ${(inf.sources || []).length ? `<p class="muted">來源：${inf.sources.map((id) => esc(srcName(id))).join("、")}</p>` : ""}`
        : `<p class="muted">交通數據（infrastructure.json）尚未加載或未構建。</p>`}`;
    }],
    services: ["公共服務", () => {
      const sv = later("services");
      const counts = sv?.counts || {};
      const types = sv?.types || [];
      const rules = sv?.rules || {};
      const notes = sv?.notes || {};
      return `
      ${h2("i-health", "🏥", "公共服務")}
      <p>醫院、消防局與警署取政府部門的官方名冊，而不是憑印象挑選：醫院來自醫院管理局及衞生署，
      消防局來自消防處，警署來自香港警務處；名稱、地址與座標均為官方發布。</p>
      ${sv ? `<table>${types.map((t) => `<tr>
        <td class="nm"><b>${esc(t.name)}</b><br><span class="muted">${counts[t.id] || 0} 處</span></td>
        <td>${esc(t.description || "")}<br><span class="muted">選取規則：${esc(rules[t.id] || "")}</span><br>
        <span class="muted">${esc(notes[t.id] || "")}</span></td></tr>`).join("")}</table>
        ${(sv.unplaced || []).length ? `<p class="muted">未放置：${sv.unplaced.map((u) => `${esc(u.name)}（${esc(u.reason || "")}）`).join("、")}</p>` : ""}
        <p class="muted">${esc(sv.vintage || "")}${(sv.sources || []).length ? ` · 來源：${sv.sources.map((id) => esc(srcName(id))).join("、")}` : ""}</p>`
        : `<p class="muted">公共服務數據（services.json）尚未加載或未構建。</p>`}`;
    }],
    wonders: ["奇觀", () => {
      const won = later("wonders");
      const list = won?.wonders || [];
      const per = new Map();
      for (const x of list) per.set(x.rule, (per.get(x.rule) || 0) + 1);
      return `
      ${h2("w-landmark", "🏛️", "奇觀")}
      <p>奇觀按公開的規則選取，而不是憑印象挑選：郊野公園體系（約佔全港四成土地）、海岸公園、世界地質公園、
      限制地區和教資會資助院校。規則原文如下。</p>
      ${won ? `<table>${(won.rules || []).map((r) => `<tr><td class="nm"><b>${esc(r.name || WONDER_RULE_NAMES[r.id] || r.id)}</b><br><span class="muted">${per.get(r.id) || 0} 處</span></td><td>${esc(r.text || "")}</td></tr>`).join("")}</table>
        ${(won.sources || []).length ? `<p class="muted">來源：${won.sources.map((id) => esc(srcName(id))).join("、")}</p>` : ""}`
        : `<p class="muted">奇觀數據（wonders.json）尚未加載或未構建。</p>`}`;
    }],
    sources: ["數據來源", () => `
      ${h2("pedia", "📖", "數據來源")}
      <p class="pedia-notice">${noticeHtml(notice, { long: true })}</p>
      ${(data.sources || []).length ? "" : `<p class="muted">本次數據構建沒有 sources.json。</p>`}
      ${(data.sources || []).map((s) => `
        <h4>${esc(s.title)}</h4>
        <p>${esc(s.description || "")}${s.used_for ? `<br><span class="muted">用途：${esc(s.used_for)}</span>` : ""}<br>
        <span class="muted">${esc(s.publisher || "")} · ${esc(s.license || "")}${s.vintage ? " · " + esc(s.vintage) : ""}${
          s.homepage ? ` · <a href="${esc(s.homepage)}" target="_blank" rel="noopener">主頁</a>` : ""}</span></p>
        ${fileTable(s.files || [])}`).join("")}
      <h4>致謝</h4><p>${esc(ATTRIBUTION)}</p>`],
  };
  // A source's raw files: the first few inline, the rest (Overpass tiles, SRTM) folded away.
  const FILES_SHOWN = 6;
  const fileRow = (f) => `<tr><td><code>${esc(f.url)}</code></td><td class="muted" style="white-space:nowrap">${esc((f.retrieved || "").slice(0, 10))}<br>${((f.bytes || 0) / 1e6).toFixed(1)} MB</td></tr>`;
  const fileTable = (files) => `<table>${files.slice(0, FILES_SHOWN).map(fileRow).join("")}</table>${files.length > FILES_SHOWN
    ? `<details><summary class="muted">另有 ${files.length - FILES_SHOWN} 個文件</summary><table>${files.slice(FILES_SHOWN).map(fileRow).join("")}</table></details>` : ""}`;
  // No lenses.json (an older build): no empty 透鏡 page then. lenses.json is published by build/lenses.py.
  if (!hasLenses) delete pages.lenses;
  // Old English page names (links, other modules) still open the right page.
  const ALIAS = { "About this map": "about", Yields: "yields", States: "states", Terrain: "terrain", Lenses: "lenses", Resources: "resources", Sources: "wonders" };
  ALIAS["Sources"] = "sources";
  ALIAS["Wonders"] = "wonders";

  const show = (name) => {
    name = ALIAS[name] || name;
    if (!pages[name]) name = "about";
    body.innerHTML = pages[name][1]();
    body.scrollTop = 0;
    nav.querySelectorAll("button").forEach((b) => {
      const on = b.dataset.page === name;
      b.classList.toggle("active", on);
      b.setAttribute("aria-current", on ? "page" : "false");
    });
  };
  nav.innerHTML = `<div class="hd">百科</div>` + Object.entries(pages).map(([p, [title]]) => `<button data-page="${esc(p)}">${esc(title)}</button>`).join("");
  nav.onclick = (e) => {
    const b = e.target.closest("button[data-page]");
    if (b) show(b.dataset.page);
  };
  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restoreFocus && document.contains(restoreFocus)) restoreFocus.focus();
    restoreFocus = null;
  };
  modal.onclick = (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  };
  // Keep Tab inside the dialog.
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = [...card.querySelectorAll("button, a[href], [tabindex]:not([tabindex='-1'])")].filter((x) => x.offsetParent);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  return {
    open(page = "about") {
      if (modal.hidden) restoreFocus = document.activeElement;
      show(page);
      modal.hidden = false;
      (nav.querySelector("button.active") || card.querySelector("[data-close]"))?.focus();
    },
    close,
    get isOpen() {
      return !modal.hidden;
    },
  };
}