// The city screen: a docked dashboard (a bottom sheet on phones) with the header, Overview (population and the
// district's hexes), Economy (yields and employment — HK publishes no district GDP), Workforce (jobs by BESS
// industry section), Transport & wonders (the airport, ports and wonders in the district), Resources and Compare
// (peer districts). Plain HTML strings + inline SVG charts; render(el, model, handlers) fills `el`.
import { esc, int, pct, isMoneyUnit } from "../../format.js";
import { compact, money, popShort, yieldValue } from "./fmt.js";
import { icon, glyph } from "../../ui/icon.js";
import { css } from "../../color.js";
import { isCapital } from "../../world.js";
import { sparkline, meter, bar } from "./charts.js";
import { popSeries, rankCount, resourceValue, LAND } from "./model.js";

const TABS = [
  ["overview", "概況", "pop"],
  ["economy", "經濟", "y-gold"],
  ["workforce", "就業", "y-production"],
  ["hubs", "交通與奇觀", "d-harbor"],
  ["resources", "資源", "resources"],
  ["compare", "比較", "layers"],
];

const signed = (g, d = 1) => (g == null ? "–" : `${g >= 0 ? "+" : "−"}${Math.abs(g * 100).toFixed(d)}%`);
const rankCache = new WeakMap();
function countOf(cities, key) {
  let m = rankCache.get(cities);
  if (!m) rankCache.set(cities, (m = new Map()));
  if (!m.has(key)) m.set(key, rankCount(cities, key));
  return m.get(key);
}

function rankBadge(rank, of, label, tip) {
  if (rank == null) return "";
  const tier = rank <= 6 ? "gold" : rank <= 12 ? "silver" : "bronze";
  return `<div class="cv-rank ${tier}" title="${esc(tip || `${label}：在 ${of} 個分區中排第 ${rank} 位（1 為最高）`)}">
    <span class="cv-medal">${rank}</span><span class="cv-rank-l">${esc(label)}</span></div>`;
}

function lqBadge(lq) {
  if (lq == null) return "";
  const tip = `區位商：該比重為全港的 ${lq.toFixed(2)} 倍`;
  const cls = lq >= 1.25 ? "hi" : lq <= 0.75 ? "lo" : "mid";
  return `<span class="cv-lq ${cls}" title="${esc(tip)}">×${lq.toFixed(1)}</span>`;
}

function medallion(id, fallback, bg, size = 18) {
  return `<span class="cv-med" style="--bg:${esc(bg)}">${icon(id, fallback, { size })}</span>`;
}

// --- header --------------------------------------------------------------------------------------------------------
function header(m) {
  const c = m.city, n = m.nation.nation;
  const cities = m.cityList;
  const col = css(m.stateRGB);
  const chips = m.states.map((s) => (s.index >= 0
    ? `<button class="chip" data-state="${s.index}" title="打開${esc(s.name)}">${esc(s.name)}</button>`
    : `<span class="chip">${esc(s.name)}</span>`)).join("");
  const g = Number.isFinite(c.growth) ? c.growth : null;
  const yrs = Array.isArray(c.growth_years) ? c.growth_years : null;
  const growth = g == null ? "" : `<span class="cv-growth ${g >= 0 ? "good" : "bad"}" title="${yrs ? `${yrs[0]}–${yrs[1]} 年` : ""}人口變化。全港：${signed(n.growth)}">${g >= 0 ? "▲" : "▼"} ${Math.abs(g * 100).toFixed(1)}%${yrs ? ` <small>較 ${yrs[0]} 年</small>` : ""}</span>`;
  const r = c.ranks || {};
  const N = (k) => countOf(cities, k);
  return `
  <div class="sheet-grip cv-grip" aria-hidden="true"></div>
  <header class="cv-head" style="--sc:${col}">
    <div class="cv-ribbon" aria-hidden="true"></div>
    <button class="icon-btn cv-close" data-close aria-label="關閉城市界面（Esc）" title="回到地圖（Esc）">${icon("close", "✕", { size: 13 })}</button>
    <div class="cv-kind">城市界面 · ${esc(c.kind_label || "區議會分區")}</div>
    <div class="cv-title">
      <div class="cv-crest" aria-hidden="true"><span>${esc(popShort(c.population))}</span></div>
      <div class="cv-tt">
        <h2 class="cv-name" tabindex="-1">${isCapital(c) ? `<span class="cv-cap" title="政府所在地">★</span> ` : ""}${esc(c.name)}</h2>
        <div class="cv-full">${esc(c.name_en || "")}</div>
        ${chips ? `<div class="chips">${chips}</div>` : ""}
      </div>
    </div>
    <div class="cv-headline">
      <div class="cv-big"><span class="lbl">${icon("pop", "👥", { size: 13 })} 人口${c.population_year ? ` ${c.population_year}` : ""}</span><b>${int(c.population)}</b>${growth}</div>
      <div class="cv-big"><span class="lbl">${icon("y-gold", "💰", { size: 13 })} 從業人數${c.bess_year ? ` ${c.bess_year}` : ""}</span><b>${int(c.employed)}</b>${
        c.yields?.gold != null && c.population ? `<span class="cv-sub">佔人口 ${pct(c.employed / c.population)}</span>` : ""}</div>
    </div>
    <div class="cv-ranks" aria-label="在 ${cities.length} 個分區中的排名">
      ${rankBadge(r.population, N("population"), "人口")}
      ${rankBadge(r.gold, N("gold"), "就業")}
      ${rankBadge(r.production, N("production"), "製造建築")}
      ${rankBadge(r.growth, N("growth"), "人口增長", r.growth != null ? `人口增長：在 ${N("growth")} 個分區中排第 ${r.growth} 位（1 為最快）` : "")}
    </div>
  </header>
  <nav class="cv-tabs" aria-label="城市界面分區">
    ${TABS.filter(([id]) => id !== "workforce" || m.inds.length).map(([id, label, ic]) => `<button type="button" data-tab="${id}">${icon(ic, "•", { size: 14 })}<span>${label}</span></button>`).join("")}
  </nav>`;
}

// --- overview ------------------------------------------------------------------------------------------------------
function overview(m) {
  const c = m.city, n = m.nation.nation;
  const series = popSeries(c);
  const ch = series.length >= 2 ? series.at(-1).value / series[0].value - 1 : null;
  const row = (ic, fb, label, v, nat, fmt, better, max, sub = nat != null ? `全港 ${fmt(nat)}` : "", tick = nat) => v == null ? "" : `
    <div class="cv-stat">
      <div class="cv-stat-top"><span class="sl">${icon(ic, fb, { size: 14 })}${esc(label)}</span>
        <span class="sv"><b>${fmt(v)}</b>${sub ? `<small>${sub}</small>` : ""}</span></div>
      ${meter(v, tick, max ?? Math.max(v || 0, nat || 0) * 1.35, better)}
    </div>`;
  const popShare = c.population != null && n.population > 0 ? c.population / n.population : null;
  const empShare = c.employed != null && c.population > 0 ? c.employed / c.population : null;
  const empShareNat = n.yields?.gold != null && n.employed ? n.yields.gold / n.employed : null;
  const multi = m.tiles.length > 1;
  const area = m.tiles.length * m.hexArea;
  const tilesNote = multi
    ? `地圖上該區佔 <b>${m.tiles.length}</b> 個六邊形（約 ${compact(area)} km²）：分區邊界內的全部陸地格子。${
      m.residentsSum > 0 ? `各格標注的 ≈ 人口為人口密度 × 六邊形面積的估算值，合計約 ${compact(m.residentsSum)} 人。` : ""}`
    : `該區在地圖上只佔一個六邊形（約 ${compact(m.hexArea)} km²），與城市圖標畫在一起。`;
  const census = c.pop_census_2021;
  return `
  <section class="cv-sec" id="cv-overview" data-sec="overview" aria-labelledby="cv-h-overview">
    <h3 id="cv-h-overview">${icon("pop", "👥", { size: 15 })}概況</h3>
    ${series.length >= 2 ? `<div class="cv-card">
      <div class="cv-card-h"><span>人口（年中估計） ${series[0].year}–${series.at(-1).year}</span>${
        ch != null ? `<span class="${ch >= 0 ? "good" : "bad"}">${signed(ch)}</span>` : ""}</div>
      ${sparkline(series, { fmt: (v) => popShort(v), title: `${c.name}歷年人口（年中估計）` })}
    </div>` : ""}
    <div class="cv-stats">
      ${row("pop", "👥", "人口（年中估計）", c.population, null, int, null, n.population ? Math.max(c.population || 0, 1.5e6) : null,
        popShare != null ? `佔全港 ${pct(popShare, 2)}` : "")}
      ${row("pop", "👥", "2021 年人口普查", census, null, int, null, Math.max(census || 0, 1.5e6), "政府統計處人口普查")}
      ${row("y-gold", "💰", "從業人數", c.employed, null, int, null, c.population, empShare != null ? `佔人口 ${pct(empShare)}` : "")}
      ${row(null, "🏢", "機構單位數目", c.establishments, null, int, null, null, "")}
    </div>
    ${c.note ? `<p class="cv-note">${esc(c.note)}</p>` : ""}
    <div class="cv-legend-tiles">${tileLegend(m)}<p>${tilesNote}</p></div>
  </section>`;
}

function tileLegend(m) {
  const counts = new Map();
  for (const t of m.tiles) if (t.land) counts.set(t.land.key, (counts.get(t.land.key) || 0) + 1);
  return `<div class="cv-tl">${LAND.filter((g) => counts.has(g.key)).map((g) =>
    `<span class="cv-tl-i"><i style="background:${esc(m.landColor(g.key))}"></i>${esc(g.label)} <small>${counts.get(g.key)}</small></span>`).join("")}</div>`;
}

// --- economy -------------------------------------------------------------------------------------------------------
function economy(m) {
  const c = m.city, nat = m.nation || {}, n = nat.nation || {};
  const r = c.ranks || {};
  const cities = m.cityList;
  const yields = (nat.yields || []).map((y) => {
    const v = c.yields?.[y.key];
    const rk = r[y.key];
    return `<div class="cv-yield" style="--yc:${esc(y.color)}" title="${esc(y.label)}：${esc(y.description || "")}">
      <div class="ico">${glyph(y, 20)}</div><div class="val">${yieldValue(y, v)}</div>
      <div class="lbl">${esc(y.label)}</div>
      ${rk != null ? `<div class="rk">第 ${rk} <small>/ ${countOf(cities, y.key)}</small></div>` : ""}</div>`;
  }).join("");
  const empShare = c.employed != null && c.population > 0 ? c.employed / c.population : null;
  const natEmpShare = n.yields?.gold != null && n.population > 0 ? n.yields.gold / n.population : null;
  return `
  <section class="cv-sec" id="cv-economy" data-sec="economy" aria-labelledby="cv-h-economy">
    <h3 id="cv-h-economy">${icon("y-gold", "💰", { size: 15 })}經濟</h3>
    <p class="cv-lead">政府統計處沒有發布分區 GDP（國家賬目只按全港編製），本區以<b>從業人數</b>（業務機構統計，
      ${esc(c.bess_year || "")} 年，公務員除外）為經濟活動指標。</p>
    <div class="cv-gdp">
      <div><span class="lbl">從業人數${c.bess_year ? `（${c.bess_year}）` : ""}</span><b>${int(c.employed)}</b>${r.gold != null ? `<small>第 ${r.gold} / ${countOf(cities, "gold")} 位</small>` : ""}</div>
      <div><span class="lbl">佔人口比重</span><b>${empShare != null ? pct(empShare) : "–"}</b>${
        natEmpShare ? `<small class="${empShare >= natEmpShare ? "good" : "bad"}">全港 ${pct(natEmpShare)}</small>` : ""}</div>
      <div><span class="lbl">機構單位數目</span><b>${c.establishments != null ? int(c.establishments) : "–"}</b><small>${esc(c.bess_year || "")} 年</small></div>
    </div>
    <h4 class="cv-h4">產出 <span class="muted">在全部分區中的排名</span></h4>
    <div class="cv-yields">${yields}</div>
    <p class="cv-note">${esc(nat.industry_vintage || nat.vintage || "")}。全港 GDP（${nat.nation?.gdp_year || ""} 年，按當期市場價格）：${
      nat.nation?.gdp != null ? money(nat.nation.gdp) : "–"}；分區面板不顯示分區 GDP。</p>
  </section>`;
}

// --- workforce -----------------------------------------------------------------------------------------------------
function workforce(m) {
  if (!m.inds.length) return "";
  const cards = m.inds.map((d) => {
    const spec = d.lq != null && d.lq >= 1.25;
    return `<div class="cv-bld${spec ? " spec" : ""}" title="${esc(d.label)}：${int(d.jobs)} 人（${pct(d.share)}；全港 ${pct(d.natShare)}）">
      ${medallion(d.icon, "•", d.color, 17)}
      <div class="cv-bld-t"><span class="cv-bld-n">${esc(d.short)}</span>
        <span class="cv-bld-v">${compact(d.jobs)} <small>${pct(d.share, 1)}</small></span></div>
      ${lqBadge(d.lq)}
    </div>`;
  }).join("");
  return `
  <section class="cv-sec" id="cv-workforce" data-sec="workforce" aria-labelledby="cv-h-workforce">
    <h3 id="cv-h-workforce">${icon("y-production", "⚙️", { size: 15 })}就業</h3>
    <p class="cv-lead">${m.city.employed != null ? `本區 ${int(m.city.employed)} 名從業人員` : "本區從業人員"}按行業主類的分布。<span class="cv-lq hi">×N</span> 表示該行業就業佔比為全港的 N 倍。</p>
    <div class="cv-blds">${cards}</div>
    <p class="cv-note">${esc(m.nation.industry_vintage || m.nation.vintage || "")}。行業按業務機構統計的行業主類（政府統計處統計表 215-16002）；建築地盤只包括地盤手工工人，農業、漁業不在調查範圍。</p>
  </section>`;
}

// --- transport and wonders -----------------------------------------------------------------------------------------
const WONDER_RULE_LABELS = {
  country_park: "郊野公園", special_area: "特別地區", marine_park: "海岸公園", geopark: "世界地質公園",
  restricted_area: "限制地區", nature_park: "自然生態公園", sssi: "具特殊科學價值地點", university: "教資會資助院校",
};
function hubs(m) {
  const rows = [
    ...m.hubs.map((h) => {
      const it = h.item;
      const air = h.kind === "airport";
      const val = air ? it.passengers : it.cargo_t;
      const what = air ? "國際機場" : it.type === "inland" ? "內河港口" : "海岸港口／貨櫃碼頭";
      return { icon: air ? "d-aerodrome" : "d-harbor", fb: air ? "✈️" : "⚓", name: it.name, what,
        val: val != null ? `${compact(val)} ${air ? "人次" : "噸"}` : "", cell: it.cell };
    }),
    ...m.wonders.map((x) => ({ icon: x.kind === "university" ? "w-university" : x.kind === "natural" ? "w-park" : "w-landmark", fb: "🏛️",
      name: x.name, what: WONDER_RULE_LABELS[x.rule] || (x.kind === "university" ? "大專院校" : "奇觀"),
      val: x.metrics?.area_km2 != null ? `${x.metrics.area_km2} km²` : "", cell: x.cell })),
  ];
  const list = rows.map((r) => `<div class="cv-site cv-hub">
      <span class="cv-med" style="--bg:#3a4a5e">${icon(r.icon, r.fb, { size: 16 })}</span>
      <span class="cv-site-t"><b>${esc(r.name)}</b><small>${esc(r.what)}</small></span>
      <span class="cv-site-v">${esc(r.val)}</span></div>`).join("");
  return `
  <section class="cv-sec" id="cv-hubs" data-sec="hubs" aria-labelledby="cv-h-hubs">
    <h3 id="cv-h-hubs">${icon("d-harbor", "⚓", { size: 15 })}交通與奇觀</h3>
    ${rows.length ? `<div class="cv-sites">${list}</div>
      <p class="cv-note">地圖上標出的機場、港口和奇觀中，位於本區內的。</p>`
      : `<p class="muted cv-note">本區沒有地圖上標出的主要機場、港口或奇觀（或相應數據尚未加載）。</p>`}
  </section>`;
}

// --- resources -----------------------------------------------------------------------------------------------------
function resources(m) {
  const list = m.sites.map((s, k) => {
    const t = s.type;
    const val = resourceValue(s.item, t, compact);
    return `<button type="button" class="cv-site" data-site="${k}" title="飛到${esc(s.item.name || "")}">
      <span class="cv-med" style="--bg:${esc(t?.color || "#3a4a5e")}">${glyph(t, 16)}</span>
      <span class="cv-site-t"><b>${esc(s.item.name || t?.name || "")}</b><small>${esc(t?.name || s.item.type)}</small>
        ${s.item.detail ? `<small class="cv-site-d">${esc(s.item.detail)}</small>` : ""}</span>
      <span class="cv-site-v">${esc(val)}<i aria-hidden="true">›</i></span>
    </button>`;
  }).join("");
  const mw = m.sites.filter((s) => s.type?.unit === "MW").reduce((a, s) => a + (s.item.value || 0), 0);
  const summary = m.sites.length
    ? `<p class="cv-lead">地圖上標出 ${m.sites.length} 處${
      mw ? ` · 發電裝機 ${mw >= 1000 ? `${(mw / 1000).toFixed(1)} GW` : `${Math.round(mw)} MW`}` : ""}。點擊可飛到該處。</p>`
    : `<p class="muted cv-note">本區沒有地圖上標出的資源點（發電廠見 Global Energy Monitor 追蹤，見百科）。</p>`;
  return `
  <section class="cv-sec" id="cv-resources" data-sec="resources" aria-labelledby="cv-h-resources">
    <h3 id="cv-h-resources">${icon("resources", "⛏️", { size: 15 })}資源</h3>
    ${summary}
    <div class="cv-sites">${list}</div>
    ${m.sites.length ? `<p class="cv-note">位於本區內的站點；本港沒有商業礦山與油氣田，資源層只有發電廠。</p>` : ""}
  </section>`;
}

// --- compare -------------------------------------------------------------------------------------------------------
const COMPARE = {
  size: [
    ["人口", (c) => c.population, (v) => popShort(v)],
    ["從業人數", (c) => c.employed ?? null, (v) => compact(v)],
    ["人口密度", (c) => (c.density != null ? c.density : null), (v) => `${int(v)} 人/km²`],
    ["人口增長", (c) => (Number.isFinite(c.growth) ? c.growth : null), (v) => signed(v)],
  ],
};
function share(c, k) {
  const g = c.gdp_by_industry;
  if (!g || !Number.isFinite(g[k])) return null;
  const tot = (g.primary || 0) + (g.secondary || 0) + (g.tertiary || 0);
  return tot > 0 ? g[k] / tot : null;
}

export function compareTable(m, set = "size") {
  const rows = [m.city, ...m.peers];
  const cols = COMPARE[set] || COMPARE.size;
  const max = cols.map(([, f]) => Math.max(...rows.map((c) => Math.abs(f(c) ?? 0))) || 1);
  return `<div class="cv-cmp" role="table" aria-label="${esc(m.city.name)}與相近分區">
    <div class="cv-cmp-r cv-cmp-h" role="row"><span role="columnheader">分區</span>${cols.map(([l]) => `<span role="columnheader">${esc(l)}</span>`).join("")}</div>
    ${rows.map((c, k) => `<div class="cv-cmp-r${k === 0 ? " me" : ""}" role="row">
      <span role="cell">${k === 0 ? `<b class="cv-cmp-n">${esc(c.name)}</b>` : `<button type="button" class="cv-cmp-n" data-peer="${esc(c.id)}" title="在城市界面中打開${esc(c.full || c.name)}">${esc(c.name)}</button>`}</span>
      ${cols.map(([, f, fmt], j) => {
        const v = f(c);
        const col = v != null && v < 0 ? "#f08a6a" : k === 0 ? "#ecd08e" : "#8fa6bd";
        return `<span role="cell"><em>${v == null ? "–" : esc(fmt(v))}</em>${bar(v == null ? 0 : Math.abs(v) / max[j], col)}</span>`;
      }).join("")}
    </div>`).join("")}
  </div>`;
}

function compare(m) {
  return `
  <section class="cv-sec" id="cv-compare" data-sec="compare" aria-labelledby="cv-h-compare">
    <h3 id="cv-h-compare">${icon("layers", "⚖️", { size: 15 })}比較</h3>
    ${m.peers.length ? `<p class="cv-lead">人口規模最接近的 ${m.peers.length} 個分區。點擊可打開。</p>` : `<p class="muted cv-note">沒有可比較的分區。</p>`}
    <div data-compare>${compareTable(m, "size")}</div>
  </section>`;
}

function footer(m) {
  const nat = m.nation;
  return `<div class="cv-foot">來源：${esc(nat.vintage || "")}${nat.gdp_vintage ? `；GDP：${esc(nat.gdp_vintage)}` : ""}；資源、交通與奇觀見百科各頁。
    排名在地圖上全部 ${m.cityList.length} 個分區之間比較。
    <a href="#" data-pedia>百科 ›</a></div>`;
}

/**
 * Scrolls the dock to a section (its tab id, e.g. "economy"), re-aligned as the heights above settle, for up to 4 s
 * or until the user scrolls themselves.
 */
export function goToSection(el, id) {
  const sec = el?.querySelector(`[data-sec="${id}"]`);
  if (!sec) return false;
  const align = () => {
    const nav = el.querySelector(".cv-tabs");
    el.scrollTop = Math.max(0, sec.offsetTop - (nav?.offsetHeight || 0) - 4);
    el.onscroll?.(); // the tab spy (a scroll event is not always sent for a programmatic jump)
  };
  align();
  let ro = null;
  const stop = () => {
    if (ro) ro.disconnect();
    ro = null;
    for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.removeEventListener(t, stop);
  };
  for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.addEventListener(t, stop, { passive: true });
  if (typeof ResizeObserver === "function") {
    ro = new ResizeObserver(() => { if (sec.isConnected) align(); else stop(); });
    for (const c of el.children) ro.observe(c);
  }
  setTimeout(stop, 4000);
  return true;
}

/**
 * Fill the dock. handlers: {onClose, onState(idx), onPeer(id), onSite(site), onSiteHover(site|null), onPedia}.
 */
export function render(el, m, h) {
  el.classList.add("cv-dock");
  el.style.setProperty("--sc", css(m.stateRGB));
  el.innerHTML = header(m) + overview(m) + economy(m) + workforce(m) + hubs(m) + resources(m) + compare(m) + footer(m);
  el.scrollTop = 0;

  el.querySelector("[data-close]").onclick = () => h.onClose();
  el.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => h.onState(+b.dataset.state)));
  el.querySelector("[data-pedia]").onclick = (e) => { e.preventDefault(); h.onPedia(); };

  // Sites: hover lights the hex on the map, click flies there.
  el.querySelectorAll("[data-site]").forEach((b) => {
    const s = m.sites[+b.dataset.site];
    b.onclick = () => h.onSite(s);
    b.onmouseenter = b.onfocus = () => h.onSiteHover(s);
    b.onmouseleave = b.onblur = () => h.onSiteHover(null);
  });

  // Compare: peer links (delegated, the table is re-rendered).
  const cmp = el.querySelector("[data-compare]");
  cmp.addEventListener("click", (e) => {
    const b = e.target.closest("[data-peer]");
    if (b) h.onPeer(b.dataset.peer);
  });

  // Tabs scroll to their section; the active tab follows the scroll position.
  const nav = el.querySelector(".cv-tabs");
  const tabs = [...el.querySelectorAll("[data-tab]")];
  const secs = tabs.map((t) => el.querySelector(`[data-sec="${t.dataset.tab}"]`));
  tabs.forEach((t, k) => (t.onclick = () => {
    const top = secs[k].offsetTop - nav.offsetHeight - 4;
    el.scrollTo({ top, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }));
  const spy = () => {
    const y = el.scrollTop + nav.offsetHeight + 24;
    let k = 0;
    secs.forEach((s, j) => { if (s.offsetTop <= y) k = j; });
    if (el.scrollTop + el.clientHeight >= el.scrollHeight - 4) k = secs.length - 1;
    tabs.forEach((t, j) => t.classList.toggle("on", j === k));
  };
  el.onscroll = spy;
  spy();
}