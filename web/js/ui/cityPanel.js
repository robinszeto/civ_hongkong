import { css } from "../color.js";
import { esc, int } from "../format.js";
import { isCapital } from "../world.js";
import { yieldGrid, amenities, industries, gdpRow, sectors, popLine, growthSpan, districtProfile, education, showPanel, hidePanel } from "./infoPanel.js";

// A district's "states": cities.json `states` holds the district's own code (a district is its own state).
export function provinceIndex(w, ref) {
  return w.raw.states.findIndex((s) => s.fips === ref || s.abbr === ref);
}

/**
 * ctx: {w, nation, onClose, onPedia, onState(stateIndex)}
 */
export function openCityPanel(city, ctx) {
  const { w, nation } = ctx;
  const n = nation?.nation || {};
  const owner = city.cell != null ? w.raw.owner[city.cell] : -1;
  const col = css(w.stateColor[owner] || [190, 190, 190]);

  // The district's own state chip (links to the state panel of the same district).
  const states = (city.states || [])
    .map((ref) => ({ ref, i: provinceIndex(w, ref) }))
    .map(({ ref, i }) => {
      const st = i >= 0 ? w.raw.states[i] : null;
      const label = st ? st.full || st.name : ref;
      return st && ctx.onState
        ? `<button class="chip" data-state="${i}" title="打開${esc(st.full || st.name)}">${esc(label)}</button>`
        : `<span class="chip">${esc(label)}</span>`;
    })
    .join("");

  const growth = growthSpan(city, n);
  const econ = gdpRow(city) + amenities(city, n);
  const sec = sectors(city);
  const eduHtml = education(city, n);
  const srcs = [nation.vintage, nation.gdp_vintage && nation.gdp_vintage !== nation.vintage ? `GDP：${nation.gdp_vintage}` : ""].filter(Boolean);

  showPanel({
    kind: "city",
    kindLabel: city.kind_label || "區議會分區",
    stripe: col,
    title: city.name,
    titleHtml: `${isCapital(city) ? `<span class="cap" title="政府所在地">★</span> ` : ""}${esc(city.name)}${city.name_en ? ` <span class="muted">${esc(city.name_en)}</span>` : ""}`,
    sub: states ? `<div class="chips">${states}</div>` : "",
    headExtra: city.population != null
      ? popLine(city, growth)
      : city.pop_census_2021 != null
        ? `<div class="cp-pop">人口（${esc(nation.census_year || 2021)} 年人口普查）<b>${int(city.pop_census_2021)}</b><span class="muted"> ${esc(nation.year || "")} 年數據暫缺</span></div>`
        : `<div class="cp-pop muted">人口：無數據</div>`,
    sections: [
      { title: "產出", html: `<div class="yield-grid">${yieldGrid(nation, city.yields)}</div>` },
      econ && { title: "經濟", html: econ },
      city.education && { title: `教育程度 · 15 歲及以上（${city.education.year}）`, html: eduHtml },
      sec && { title: "三次產業", html: sec },
      city.jobs && { title: "就業結構 · 各行業從業人員", html: industries(city, nation) },
      districtProfile(city, n) && { title: "分區檔案", html: districtProfile(city, n) },
      city.note && { title: "數據說明", html: `<p class="muted">${esc(city.note)}</p>` },
    ],
    foot: `來源：${esc(srcs.join("；"))}。${city.jobs ? "綠色 ×N 表示該行業就業佔比為全港的 N 倍。" : ""}`,
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire(panel) {
      panel.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => ctx.onState(+b.dataset.state)));
    },
  });
}

export const closeCityPanel = hidePanel;