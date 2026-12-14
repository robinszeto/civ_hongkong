// Shared building blocks for the city and state panels (both render into #city-panel).
import { compact, dollars, esc, int, money, pct, yieldValue } from "../format.js";
import { icon, glyph } from "./icon.js";

// Industry → a "district" glyph: SVG icons i-<key> from icons.js; these emoji are only the fallback.
export const DISTRICT_ICON = {
  agriculture: "🌾", mining: "⛏️", construction: "🏗️", manufacturing: "🏭", wholesale: "📦", retail: "🛍️",
  transportation: "🚢", utilities: "⚡", information: "📡", finance: "🏦", real_estate: "🏘️", professional: "🔬",
  management: "🏢", admin: "🗂️", education: "🎓", health: "🏥", arts: "🎭", accommodation: "🍽️", other: "🔧",
  public_admin: "🏛️",
};

// BESS industry sections (hkciv jobs keys B–S + Total, C&SD table 215-16002) → the district glyph of the
// closest usaciv industry. (chinaciv mapped GB/T 4754 sections; HK's Business Establishments Statistics uses
// its own section codes — B mining, C manufacturing, D electricity/gas, E sewerage/waste, F construction
// sites, G import/export/wholesale/retail, H transport, I accommodation/food, J information, K finance,
// L real estate, M professional/scientific/technical, N administrative/support, P education, Q health,
// R arts/entertainment/recreation, S other services.)
export const SECTION_ICON = {
  B: "mining", C: "manufacturing", D: "utilities", E: "other", F: "construction", G: "wholesale",
  H: "transportation", I: "accommodation", J: "information", K: "finance", L: "real_estate", M: "professional",
  N: "admin", P: "education", Q: "health", R: "arts", S: "other",
};
export const industryIconKey = (k) => SECTION_ICON[k] || k;
// The three-sector GDP split (cities.json / states.json gdp_by_industry).
export const SECTOR_LABEL = { primary: "第一產業", secondary: "第二產業", tertiary: "第三產業" };
export const SECTOR_ICON = { primary: ["y-food", "🌾"], secondary: ["y-production", "⚙️"], tertiary: ["y-gold", "💰"] };

const panelEl = () => document.getElementById("city-panel");

// Yield tiles; `ranks` (optional) adds "第 3 / 18 位" under each.
export function yieldGrid(nation, yields, ranks = null, rankOf = 0) {
  return (nation?.yields || [])
    .map((y) => {
      const v = yields?.[y.key];
      const r = ranks?.[y.key];
      return `<div class="yield-tile" title="${esc(y.label)}：${esc(y.description || "")}">
        <div class="ico" style="color:${esc(y.color)}">${glyph(y, 20)}</div>
        <div class="val" style="color:${esc(y.color)}">${yieldValue(y, v)}</div>
        <div class="lbl">${esc(y.label)}</div>
        ${r ? `<div class="rank" title="在 ${rankOf} 個區議會分區中的排名（1 為最大）">第 ${r} / ${rankOf} 位</div>` : ""}</div>`;
    })
    .join("");
}

// One "value ▲ national value" row. higherIsGood: true / false / null (neutral). No row when the value is unknown.
export function statRow(ic, fallback, label, v, nv, fmt, higherIsGood) {
  if (v == null) return "";
  let cmp = "";
  if (v != null && nv != null && nv !== 0) {
    const ratio = v / nv;
    const cls = Math.abs(ratio - 1) < 0.03 || higherIsGood == null ? "" : (higherIsGood ? ratio >= 1 : ratio <= 1) ? "good" : "bad";
    // Within 3% of the national value reads as level: no arrow, no colour (the colour uses the same band).
    const arrow = Math.abs(ratio - 1) < 0.03 ? "≈" : ratio > 1 ? "▲" : "▼";
    cmp = `<span class="cmp ${cls}">${arrow} 全港 ${fmt(nv)}</span>`;
  }
  return `<div class="stat-row"><span class="sl">${icon(ic, fallback, { size: 14 })}${esc(label)}</span><span><b>${fmt(v)}</b>${cmp}</span></div>`;
}

// Five non-overlapping bands of the C&SD educational attainment table (110-06812), light → dark blue.
const EDU_BANDS = [
  ["primary_below", "小學及以下", "#b9a98c"],
  ["lower_secondary", "初中", "#c9a45c"],
  ["upper_secondary", "高中", "#8fbccc"],
  ["post_secondary_non_degree", "專上（非學位）", "#5596b3"],
  ["post_secondary_degree", "學位", "#2d6f95"],
];

// Educational attainment of the population aged 15+ (cities.json `education`, GHS table 110-06812, latest year):
// a degree-share row compared with the territory, then the five bands as a small stacked-profile list.
export function education(o, n = null) {
  const e = o.education;
  const share = e?.share;
  if (!share) return "";
  const degree = share.post_secondary_degree;
  const nat = n?.education?.share?.post_secondary_degree;
  const rows = EDU_BANDS.map(([key, label, color]) => {
    const v = share[key];
    if (!Number.isFinite(v)) return "";
    const count = e.count?.[key];
    const tip = count == null ? `${label}：${pct(v / 100, 1)}` : `${label}：${pct(v / 100, 1)}（${int(count)} 人）`;
    return `<div class="ind" title="${esc(tip)}"><span aria-hidden="true"></span>
      <span>${esc(label)}</span><span class="n">${pct(v / 100, 1)}</span>
      <div class="bar"><i style="width:${v}%;background:${color}"></i></div></div>`;
  }).join("");
  return `${statRow("l-degrees", "🎓", "學位程度人口比例", degree, nat, (x) => pct(x / 100, 1), null)}${rows}`;
}

// Living-standard rows from the 2021 census district profiles (census21): household income median, rent
// median, rent-to-income ratio. Rows simply do not appear when the field is missing.
export function amenities(o, n) {
  const c = o.census21 || {};
  const income = o.income?.median ?? o.median_income ?? c.ma_hh;
  const natIncome = n.income?.median ?? n.median_income;
  const rent = o.median_rent ?? c.dm_r;
  const burden = o.rent_burden ?? c.dmr_ir;
  const incomeLabel = `家庭住戶每月收入中位數${o.income?.year ? `（${o.income.year}）` : ""}`;
  return `
    ${statRow("unemployment", "😐", "失業率", o.unemployment, n.unemployment, (x) => pct(x), false)}
    ${statRow("l-income", "💵", incomeLabel, income, natIncome, dollars, true)}
    ${statRow("l-homeownership", "🏠", "每月租金中位數", rent, n.median_rent, dollars, false)}
    ${statRow(null, "⚖️", "租金 ÷ 收入", burden, n.rent_burden, (x) => pct(x), false)}`.trim();
}

// GDP by the three sectors (gdp_by_industry {primary, secondary, tertiary}) as share bars; "" when absent.
export function sectors(o) {
  const g = o.gdp_by_industry;
  if (!g || !Object.keys(SECTOR_LABEL).some((k) => Number.isFinite(g[k]))) return "";
  const tot = Object.keys(SECTOR_LABEL).reduce((a, k) => a + (Number.isFinite(g[k]) ? g[k] : 0), 0) || 1;
  return Object.entries(SECTOR_LABEL).map(([k, label]) => {
    const v = g[k];
    if (!Number.isFinite(v)) return "";
    const share = v / tot;
    return `<div class="ind"><span aria-hidden="true">${icon(SECTOR_ICON[k][0], SECTOR_ICON[k][1])}</span>
      <span>${label}增加值</span><span class="n">${money(v)} · ${pct(share, 0)}</span>
      <div class="bar"><i style="width:${share * 100}%;background:#c9a45c"></i></div></div>`;
  }).join("");
}

// Workforce by industry with location quotients vs. the territory ("specialisation"). limit = max rows (0 = all).
export function industries(o, nation, limit = 0) {
  const n = nation.nation;
  const total = o.employed || 1;
  const nTotal = n.employed || 1;
  let rows = Object.entries(o.jobs || {})
    .filter(([k, v]) => k !== "Total" && v > 0)
    .sort((a, b) => b[1] - a[1]);
  if (limit) rows = rows.slice(0, limit);
  if (!rows.length) return `<p class="muted">沒有分行業數據。</p>`;
  const maxShare = rows[0][1] / total;
  return rows
    .map(([k, v]) => {
      const share = v / total;
      const nShare = (n.jobs?.[k] || 0) / nTotal;
      const lq = nShare > 0 ? share / nShare : 1;
      const tip = `該行業就業佔比為全港的 ${lq.toFixed(1)} 倍`;
      const badge = lq >= 1.3 ? `<span class="lq hi" title="${tip}">×${lq.toFixed(1)}</span>`
        : lq <= 0.6 ? `<span class="lq lo" title="${tip}">×${lq.toFixed(1)}</span>` : "";
      const ik = industryIconKey(k);
      return `<div class="ind"><span aria-hidden="true">${icon(`i-${ik}`, DISTRICT_ICON[ik] || "•")}</span>
        <span>${esc(nation.industries?.[k] || k)}${badge}</span><span class="n">${compact(v)} · ${pct(share, 0)}</span>
        <div class="bar"><i style="width:${(share / maxShare) * 100}%;background:${lq >= 1.3 ? "#9fd76a" : "#c9a45c"}"></i></div></div>`;
    })
    .join("");
}

export const gdpRow = (o) =>
  o.gdp != null
    ? `<div class="stat-row"><span class="sl">${icon("y-gold", "💰", { size: 14 })}地區生產總值${o.gdp_year ? `（${o.gdp_year}）` : ""}</span><span><b>${money(o.gdp)}</b>${
        o.population ? `<span class="cmp">人均 ${money(o.gdp / o.population)}</span>` : ""}</span></div>`
    : "";

// District profile: the HK additions from cities.json / states.json (area, density, dependency ratio, BESS
// establishment count) plus selected 2021 census indicators. No territory comparison (null national values).
export function districtProfile(o, n = null) {
  const c = o.census21 || {};
  const sqkm = (x) => (x == null ? "–" : `${Number(x).toFixed(1)} 平方公里`);
  const perSqkm = (x) => (x == null ? "–" : `${int(x)} 人／平方公里`);
  const medAge = o.age?.median ?? c.t_ma;
  const ageLabel = `年齡中位數${o.age?.year ? `（${o.age.year}）` : ""}`;
  const old = o.age?.share?.age_65_plus;
  const owner = o.tenure?.share?.owner;
  const rows = [
    statRow(null, "🗺️", "土地面積", o.area_km2, null, sqkm, null),
    statRow(null, "👥", "人口密度", o.density, null, perSqkm, null),
    statRow(null, "⚖️", "扶養比（每千人）", o.dep_ratio, null, (x) => (x == null ? "–" : int(x)), null),
    statRow(null, "🏢", "機構單位數目", o.establishments, null, int, null),
    statRow(null, "🎂", ageLabel, medAge, null, (x) => (x == null ? "–" : `${x} 歲`), null),
    statRow(null, "🧓", "65 歲及以上比例", old, n?.age?.share?.age_65_plus, (x) => pct(x / 100, 1), null),
    statRow(null, "🏠", "自置居所住戶比例", owner, n?.tenure?.share?.owner, (x) => pct(x / 100, 1), null),
    statRow(null, "⚥", "性別比率（男／千女）", c.sr, null, int, null),
    statRow(null, "👨‍👩‍👧", "平均住戶人數", c.adhz, null, (x) => (x == null ? "–" : `${x} 人`), null),
    statRow(null, "🏠", "家庭住戶數目", c.dh, null, int, null),
    statRow(null, "📐", "居所樓面面積中位數", c.fa_m, null, (x) => (x == null ? "–" : `${x} 平方米`), null),
    statRow(null, "🚶", "同區工作人口", c.plw_same, null, int, null),
  ].filter(Boolean);
  return rows.length ? rows.join("") : "";
}

// " · ▲ 3.4% 較 2020" from growth / growth_years (cities and districts), compared with the territory in the tooltip.
// Empty when growth is missing (null means "not measured", never zero).
export function growthSpan(o, n = null) {
  if (!Number.isFinite(o?.growth)) return "";
  const yrs = Array.isArray(o.growth_years) && o.growth_years.length === 2 ? o.growth_years : null;
  const p = (g) => `${g >= 0 ? "+" : "−"}${Math.abs(g * 100).toFixed(1)}%`;
  const period = yrs ? `${yrs[0]}–${yrs[1]} 年` : "近五年";
  const us = Number.isFinite(n?.growth) ? `（全港 ${p(n.growth)}）` : "";
  const tip = `${period}人口變化：${p(o.growth)}${us}`;
  const cls = o.growth >= 0 ? "good" : "bad";
  return ` · <span class="growth ${cls}" title="${esc(tip)}">${o.growth >= 0 ? "▲" : "▼"} ${Math.abs(o.growth * 100).toFixed(1)}%${
    yrs ? ` <span class="since">較 ${yrs[0]} 年</span>` : ""}</span>`;
}

export const popLine = (o, extra = "") =>
  `<div class="cp-pop">${icon("pop", "👥", { size: 16 })} 人口 <b>${int(o.population)}</b>${o.population_year ? `（${o.population_year} 年中期估計）` : ""}${
    o.employed != null ? ` · 從業 ${int(o.employed)}` : ""}${extra}</div>`;

/**
 * Fill and show the panel.
 * spec: {kind: "city"|"state", stripe, title, sub, headExtra, sections: [{title, html}], foot, onClose, onPedia, wire(panel)}
 */
export function showPanel(spec) {
  const panel = panelEl();
  panel.dataset.kind = spec.kind;
  panel.setAttribute("aria-label", `${spec.kind === "state" ? "區議會分區" : "分區"}：${spec.title}`);
  panel.innerHTML = `
    <div class="sheet-grip" aria-hidden="true"></div>
    <div class="cp-head">
      <div class="stripe" style="background:${spec.stripe}"></div>
      <button class="icon-btn cp-close" aria-label="關閉面板（Esc）" title="關閉（Esc）">${icon("close", "✕", { size: 13 })}</button>
      <div class="cp-kind">${esc(spec.kindLabel || (spec.kind === "state" ? "區議會分區" : "分區"))}</div>
      <h2 class="cp-name">${spec.titleHtml ?? esc(spec.title)}</h2>
      ${spec.sub ? `<div class="cp-full">${spec.sub}</div>` : ""}
      ${spec.headExtra || ""}
    </div>
    ${spec.sections.filter(Boolean).map((s) => `<section class="cp-section"><h3>${s.title}</h3>${s.html}</section>`).join("")}
    <div class="cp-foot">${spec.foot || ""} <a href="#" data-pedia>百科 ›</a></div>`;
  panel.hidden = false;
  panel.scrollTop = 0;
  panel.classList.remove("dragging-sheet");
  panel.style.transform = "";
  document.body.classList.add("panel-open");
  panel.querySelector(".cp-close").onclick = spec.onClose;
  panel.querySelector("[data-pedia]").onclick = (e) => {
    e.preventDefault();
    spec.onPedia?.();
  };
  spec.wire?.(panel);
}

export function hidePanel() {
  const panel = panelEl();
  panel.hidden = true;
  panel.innerHTML = "";
  delete panel.dataset.kind;
  document.body.classList.remove("panel-open");
}

// Bottom-sheet swipe-down to close (mobile). Installed once.
export function installSheetSwipe(onClose) {
  const panel = panelEl();
  let start = null;
  panel.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" || !matchMedia("(max-width: 700px)").matches) return;
    // Only from the grip/head, or anywhere while the sheet is scrolled to the top.
    const fromHead = e.target.closest(".sheet-grip, .cp-head");
    if (!fromHead && panel.scrollTop > 0) return;
    if (e.target.closest("button, a, input")) return;
    start = { y: e.clientY, id: e.pointerId, dy: 0, head: !!fromHead };
  });
  panel.addEventListener("pointermove", (e) => {
    if (!start || e.pointerId !== start.id) return;
    start.dy = Math.max(0, e.clientY - start.y);
    if (start.dy > 6 && (start.head || panel.scrollTop <= 0)) {
      panel.classList.add("dragging-sheet");
      panel.style.transform = `translateY(${start.dy}px)`;
    }
  });
  const end = (e) => {
    if (!start || e.pointerId !== start.id) return;
    const dy = start.dy;
    start = null;
    panel.classList.remove("dragging-sheet");
    panel.style.transform = "";
    if (dy > 80) onClose();
  };
  panel.addEventListener("pointerup", end);
  panel.addEventListener("pointercancel", end);
}
