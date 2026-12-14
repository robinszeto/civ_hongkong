// Hover tooltips for the map-art layers (HTML strings; every data value is escaped). Each says where the number
// comes from and the caveat that matters for it. Field names follow docs/HK_PLAN.md §5.5 / §5.7 (hkciv); the
// chinaciv/usaciv names (cargo_t, passengers, enplanements, tons) still read when present.
import { esc, compact, int, money } from "../../format.js";
import { WONDER_KINDS } from "../../render/art/sites.js";

const muted = (s) => `<span class="muted">${s}</span>`;
const num = (n) => (n == null || !Number.isFinite(n) ? "–" : compact(n));
const sign = (x) => (x > 0 ? "+" : x < 0 ? "−" : "±");

// District name for a site row's `state` (a district code; usaciv: a postal code).
function provinceName(m, ref) {
  if (ref == null || ref === "") return "";
  const st = (m?.w?.raw?.states || []).find((s) => s.fips === ref || s.abbr === ref);
  return st ? st.full || st.name : String(ref);
}

const PORT_TYPE = { coastal: "海岸港口／貨櫃碼頭", inland: "內河港口", great_lakes: "湖港" };
const WONDER_KIND_NAME = { natural: "自然奇觀", monument: "文化奇觀", landmark: "名勝", university: "教資會資助院校" };
const WONDER_RULE_NAME = {
  country_park: "郊野公園", special_area: "特別地區", marine_park: "海岸公園／保護區", geopark: "世界地質公園",
  restricted_area: "限制地區", nature_park: "自然生態公園", sssi: "具特殊科學價值地點", university: "教資會資助院校",
};

export const tips = {
  port(p, m) {
    const yr = p.year ?? "";
    const where = [PORT_TYPE[p.type] || "港口", provinceName(m, p.state)].filter(Boolean).join(" · ");
    const lines = [`<b>${esc(p.name)}</b> ${muted(esc(where))}`];
    if (p.cargo_t != null || p.tons == null) {
      if (p.cargo_t != null || p.teu != null) {
        lines.push(`貨物吞吐量第 ${esc(p.rank ?? "–")} 位 · <b>${num(p.cargo_t)}</b> 噸（${esc(yr)} 年）`);
        const extra = [p.foreign_t != null ? `外貿 ${num(p.foreign_t)} 噸` : "", p.teu != null ? `集裝箱 ${num(p.teu)} 標箱` : ""].filter(Boolean);
        if (extra.length) lines.push(extra.join(" · "));
        lines.push(muted("標在港區中心（位置為近似）。"));
      } else {
        lines.push(muted("貨櫃碼頭吞吐量由各經營公司公布，沒有官方的開放匯總檔案，本圖不顯示吞吐量（見百科）。"));
      }
    } else {
      lines.push(`#${esc(p.rank)} · <b>${num(p.tons)}</b> 短噸（${esc(yr)}）`);
    }
    return lines.join("<br>");
  },
  airport(a, m) {
    const where = [a.city, provinceName(m, a.state)].filter(Boolean).join(" · ");
    const lines = [`<b>${esc(a.name)}</b> ${muted(esc([a.id, where].filter(Boolean).join(" · ")))}`];
    if (a.hub) lines.push(esc(a.hub));
    const pax = a.passengers ?? a.enplanements;
    const prev = a.passengers != null ? a.passengers_prev : a.enplanements_prev;
    if (pax != null) {
      let ch = "";
      if (prev > 0 && Number.isFinite(a.year)) {
        const r = pax / prev - 1;
        ch = `（比 ${a.year - 1} 年 ${sign(r)}${Math.abs(r * 100).toFixed(1)}%）`;
      }
      const rank = a.rank != null ? `第 ${esc(a.rank)} 位 · ` : "";
      lines.push(`${rank}旅客吞吐量 <b>${num(pax)}</b> 人次（${esc(a.year ?? "")} 年）${ch}`);
    }
    const more = [a.cargo_t != null ? `貨郵 ${num(a.cargo_t)} 噸` : "", a.movements != null ? `起降 ${num(a.movements)} 架次` : ""].filter(Boolean);
    if (more.length) lines.push(more.join(" · "));
    lines.push(muted(a.passengers != null ? "機場管理局（AAHK）官方統計。" :
      "機場管理局的官方統計沒有開放檔案下載，本圖不顯示旅客吞吐量（見百科；詳見 AAHK 年報）。"));
    return lines.join("<br>");
  },
  border(b, m) {
    const where = provinceName(m, b.state);
    const lines = [`<b>${esc(b.name || b.name_en || "管制站")}</b> ${muted(esc(["邊境管制站", where].filter(Boolean).join(" · ")))}`];
    lines.push(muted("位置取自 OpenStreetMap 的管制站地物中心；政府沒有分管制站的開放出入境人次序列，因此不顯示數字。"));
    return lines.join("<br>");
  },
  service(s, m) {
    const type = { hospital: "醫院", fire_station: "消防局", police_station: "警署" }[s.type] || "公共設施";
    const where = provinceName(m, s.state);
    const lines = [`<b>${esc(s.name)}</b> ${muted(esc([type, where].filter(Boolean).join(" · ")))}`];
    if (s.address) lines.push(esc(s.address));
    if (s.operator) lines.push(muted(esc(s.operator)));
    const bits = [];
    if (s.telephone) bits.push(`電話 ${esc(s.telephone)}`);
    if (s.beds != null) bits.push(`病床 ${int(s.beds)} 張`);
    if (s.ae === true) bits.push("設急症室");
    else if (s.ae === false) bits.push("不設急症室");
    if (bits.length) lines.push(bits.join(" · "));
    lines.push(muted("官方名冊位置；不含醫療人手、消防車、警力或回應時間。"));
    return lines.join("<br>");
  },
  wonder(x, m) {
    const k = WONDER_KIND_NAME[x.kind] || WONDER_KINDS[x.kind]?.name || "奇觀";
    const rule = m.data.wonders?.rules?.find((r) => r.id === x.rule);
    const mt = x.metrics || {};
    const lines = [`<b>${esc(x.name)}</b> ${muted(esc(provinceName(m, x.state)))}`];
    const ruleName = WONDER_RULE_NAME[x.rule] || (rule?.name ?? "");
    if (ruleName) lines.push(esc(ruleName));
    if (mt.area_km2 != null) lines.push(`面積 ${int(mt.area_km2)} km²`);
    if (Array.isArray(mt.districts) && mt.districts.length) {
      lines.push(muted(`涵蓋 ${mt.districts.length} 個區：${esc(mt.districts.slice(0, 6).join("、"))}${mt.districts.length > 6 ? "…" : ""}`));
    }
    if (mt.operator) lines.push(muted(`管理：${esc(mt.operator)}`));
    if (x.rule === "university" || x.kind === "university") {
      if (mt.address) lines.push(muted(esc(mt.address)));
      if (mt.website) lines.push(muted(esc(mt.website)));
    }
    if (xwikidataNote(x)) lines.push(xwikidataNote(x));
    if (rule?.text) lines.push(muted(esc(rule.text)));
    return lines.join("<br>");
  },
};

function xwikidataNote(x) {
  return x.wikidata ? muted(`Wikidata：${esc(x.wikidata)}`) : "";
}