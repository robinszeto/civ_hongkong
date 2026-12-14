import { css } from "../color.js";
import { esc, int } from "../format.js";
import { isCapital } from "../world.js";
import { yieldGrid, amenities, industries, gdpRow, sectors, popLine, growthSpan, districtProfile, education, showPanel } from "./infoPanel.js";

/**
 * Opens the panel for state `idx` (index into world.json states / states.json). In hkciv a state IS a
 * district, so this shows the same district data as the city panel (reached by clicking land instead of a
 * banner). ctx: {w, nation, states (states.json or null), cities, onClose, onPedia, onCity(city)}
 */
export function openStatePanel(idx, ctx) {
  const { w, nation } = ctx;
  const n = nation?.nation || {};
  const geo = w.raw.states[idx] || {};
  // states.json is in the same order as world.json states; fall back to matching by fips.
  let st = ctx.states?.[idx];
  if (st && geo.fips && st.fips && st.fips !== geo.fips) st = ctx.states.find((s) => s.fips === geo.fips);
  st = st || { ...geo };
  const name = st.name || geo.name || "分區";
  const abbr = st.abbr || geo.abbr || "";
  const code = st.fips || geo.fips || "";
  // Ranks are among the districts that have a value; the denominator is the number ranked for that yield.
  const count = ctx.states?.length || w.raw.states.length;

  const hasEcon = st.population != null || st.yields;
  const full = st.full || geo.full || "";
  const kindLabel = st.kind_label || geo.kind_label || "區議會分區";
  const econ = gdpRow(st) + amenities(st, n);
  const sec = sectors(st);
  const eduHtml = education(st, n);
  const region = st.region || geo.region;
  const REGION_LABEL = { HK: "香港島", KLN: "九龍", NT: "新界" };
  showPanel({
    kind: "state",
    kindLabel,
    stripe: css(w.stateColor[idx] || [190, 190, 190]),
    title: name,
    sub: [full && full !== name ? esc(full) : "", st.name_en || geo.name_en ? esc(st.name_en || geo.name_en) : "",
          region && REGION_LABEL[region] ? REGION_LABEL[region] : "", code ? `代號 ${esc(code)}` : ""].filter(Boolean).join(" · "),
    headExtra: st.population != null
      ? popLine(st, growthSpan(st, n))
      : st.pop_census_2021 != null
        ? `<div class="cp-pop">人口（${esc(nation.census_year || 2021)} 年人口普查）<b>${int(st.pop_census_2021)}</b><span class="muted"> ${esc(nation.year || "")} 年數據暫缺</span></div>`
        : hasEcon ? `<div class="cp-pop muted">人口：無數據</div>` : "",
    sections: [
      st.yields && { title: "產出 · 全港排名", html: `<div class="yield-grid">${yieldGrid(nation, st.yields, st.ranks, count)}</div>` },
      econ && { title: "經濟", html: econ },
      st.education && { title: `教育程度 · 15 歲及以上（${st.education.year}）`, html: eduHtml },
      sec && { title: "三次產業", html: sec },
      st.jobs && { title: "主要行業 · 從業人員", html: industries(st, nation, 8) },
      districtProfile(st, n) && { title: "分區檔案", html: districtProfile(st, n) },
      st.note && { title: "數據說明", html: `<p class="muted">${esc(st.note)}</p>` },
      !hasEcon && { title: "數據", html: `<p class="muted">本次數據構建沒有分區統計（缺少 states.json）。</p>` },
    ],
    foot: `來源：${esc(nation.vintage || "")}${nation.gdp_vintage ? `；GDP：${esc(nation.gdp_vintage)}` : ""}。排名在有數據的區議會分區之間比較（1 為最大）。`,
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire() {},
  });
}