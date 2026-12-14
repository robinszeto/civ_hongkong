// Time slider: the 2002–2025 mid-year population series (per district) and the territory GDP series.
//
// Moving the slider rewrites the population drawn on every district banner (cities.json pop_series) and the
// growth chevron (year on year) for that year, and updates the top bar's 回合 line with the territory
// population and GDP. The underlying stats-year fields (city.population, city.growth) are left untouched;
// the slider writes the optional draw* fields that the banner renderer prefers, so returning to the latest
// year restores the published 2020→2025 growth unchanged.
//
// Why the data is there: C&SD 110-02001 publishes district mid-year estimates 2002–2025 and 310-34102
// publishes territory GDP 2000–2025. District GDP does not exist, so the slider never shows one.
import { money, popShort, esc } from "../format.js";
import { clearBannerCaches } from "../render/banners.js";

const LATEST_NOTE = "最新"; // shown when the slider is back at the stats year

export function initTimeline({ nation, cities, app, onChange }) {
  const el = document.getElementById("timeline");
  const range = document.getElementById("tl-range");
  const yearEl = document.getElementById("tl-year");
  const popEl = document.getElementById("tl-pop");
  const gdpEl = document.getElementById("tl-gdp");
  const resetBtn = document.getElementById("tl-reset");
  const toggle = document.getElementById("tl-toggle");
  const body = document.getElementById("tl-body");
  const turnEl = document.getElementById("turn");
  const announceEl = document.getElementById("announce");
  if (!el || !range || !yearEl || !popEl || !gdpEl || !turnEl) return null;

  const popSeries = (nation?.nation || nation)?.pop_series || {};
  const gdpSeries = (nation?.nation || nation)?.gdp_series || {};
  const years = Object.keys(popSeries).map(Number).filter(Number.isFinite).sort((a, b) => a - b);
  if (years.length < 2) {
    el.hidden = true;
    return null;
  }
  const min = years[0], max = years[years.length - 1];
  range.min = String(min);
  range.max = String(max);
  range.step = "1";
  range.value = String(max);
  range.setAttribute("aria-valuemin", String(min));
  range.setAttribute("aria-valuemax", String(max));

  // The top bar line rendered by ui/topbar.js; restored verbatim at the latest year.
  const baseTurn = turnEl.innerHTML;
  const original = new Map(cities.map((c) => [c.id, { sizePop: c.sizePop, sizeFromCensus: c.sizeFromCensus }]));
  let year = max;

  function updateLabels() {
    const pop = popSeries[String(year)];
    const gdp = gdpSeries[String(year)];
    yearEl.textContent = String(year);
    popEl.textContent = `${pop == null ? "–" : popShort(pop)}`;
    gdpEl.textContent = `${gdp == null ? "–" : money(gdp)}`;
    range.setAttribute("aria-valuetext", `${year} 年，全港人口 ${pop == null ? "不詳" : popShort(pop)}，本地生產總值 ${gdp == null ? "不詳" : money(gdp)}`);
    el.classList.toggle("active", year !== max);
    if (resetBtn) {
      resetBtn.hidden = year === max;
      resetBtn.setAttribute("aria-label", `回到 ${max} 年`);
    }
    turnEl.innerHTML = year === max
      ? baseTurn
      : `回合 <b>${esc(year)}</b> · 人口 ${esc(popShort(pop))}${gdp == null ? "" : ` · GDP ${esc(money(gdp))}`}`;
  }

  function setYear(next, { announce = false } = {}) {
    year = Math.max(min, Math.min(max, Math.round(Number(next) || max)));
    range.value = String(year);
    const latest = year === max;
    for (const c of cities) {
      // Reset to what prepareWorld() computed from the stats year (population, else 2021 census).
      if (latest) {
        const o = original.get(c.id);
        if (o) {
          c.sizePop = o.sizePop;
          c.sizeFromCensus = o.sizeFromCensus;
        }
        delete c.drawPop;
        delete c.drawYear;
        delete c.drawGrowth;
        continue;
      }
      const series = c.pop_series || {};
      const v = series[String(year)];
      const prev = series[String(year - 1)];
      if (v == null) {
        // No figure for this district-year: keep the stats-year banner rather than inventing one.
        delete c.drawPop;
        delete c.drawYear;
        delete c.drawGrowth;
        continue;
      }
      c.sizePop = v;
      c.sizeFromCensus = false;
      c.drawPop = v;
      c.drawYear = year;
      c.drawGrowth = prev > 0 && v > 0 ? v / prev - 1 : null;
    }
    clearBannerCaches();
    updateLabels();
    app?.requestDraw?.();
    onChange?.({ year, latest });
    if (announce && announceEl) {
      const pop = popSeries[String(year)];
      announceEl.textContent = `${year} 年，全港人口 ${pop == null ? "不詳" : popShort(pop)}。`;
    }
  }

  range.addEventListener("input", () => setYear(range.value, { announce: true }));
  resetBtn?.addEventListener("click", () => {
    setYear(max);
    range.focus();
  });
  if (toggle && body) {
    const setOpen = (open) => {
      body.hidden = !open;
      toggle.setAttribute("aria-expanded", String(open));
      el.classList.toggle("collapsed", !open);
    };
    toggle.addEventListener("click", () => setOpen(body.hidden));
    // Phones start with the body folded so the map keeps the space; the header still shows the year.
    if (typeof matchMedia === "function" && matchMedia("(max-width: 700px)").matches) setOpen(false);
  }

  updateLabels();
  return {
    get year() { return year; },
    get latest() { return max; },
    years,
    setYear,
    note: LATEST_NOTE,
    element: el,
  };
}
