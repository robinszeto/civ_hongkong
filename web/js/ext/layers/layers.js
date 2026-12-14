// Static map layers for the map art, as factories over a model (model.js) and a switch state, so the app
// (index.js) and the art gallery (web/dev/gallery.js) draw exactly the same thing.
//
//   makeLayers(model, on, {tips}) → [layer, …]   on = {roads, rail, ferries, border, hubs, hospitals,
//   fire_stations, police_stations, wonders} (booleans, read live)
//
// z slots (render/map.js Z): roads 55 and rail 56 (above rivers and borders, under city tiles), ferry routes 58,
// protected land 57 (國家公園 hatching on hexes), public services 64, ports & airports 65, border posts 66,
// wonders 67 (above city tiles, under the fog), name plates 68 (clear of city banners and City View plaques).
// Everything is drawn into the cached static map; nothing animates.
import { drawRoads, drawRail, drawFerries, drawPort, drawAirport, drawBorderPost,
         ROAD_MIN_RPX, RAIL_MIN_RPX, FERRY_MIN_RPX } from "../../render/art/improvements.js";
import { drawHospital, drawFireStation, drawPoliceStation } from "../../render/art/services.js";
import { drawProtected, drawWonder, drawPlaque } from "../../render/art/sites.js";
import { visibleSites, siteSize, hitSites } from "./model.js";
import { esc } from "../../format.js";

const inVp = (it, vp, padKm) => it.x > vp.x0 - padKm && it.x < vp.x1 + padKm && it.y > vp.y0 - padKm && it.y < vp.y1 + padKm;

/** The station dot under (x, y) km within ~9 css px, or null. */
function hitStation(stations, x, y, Rpx, grid) {
  if (!stations?.length) return null;
  const s = Rpx / grid.R;
  const r = 9 / s;
  let best = null, bd = r * r;
  for (const p of stations) {
    const d = (p.x - x) ** 2 + (p.y - y) ** 2;
    if (d <= bd) { bd = d; best = p; }
  }
  return best;
}

/** Draw a list of sites with their painter (world transform, sizes from css px). */
function drawSites(ctx, vp, o, list, paint) {
  const s = vp.s;
  const pad = 90 / s;
  for (const it of list) {
    if (!inVp(it, vp, pad)) continue;
    const size = siteSize(it, o.Rpx) / s;
    if (it.dim) ctx.globalAlpha = 0.5;
    paint(it, size);
    ctx.globalAlpha = 1;
  }
}

export function makeLayers(model, on, { tips = {}, app = null } = {}) {
  const m = model;
  // A site moved off its city tile says so under its tooltip (the numbers are always the true site's).
  const moved = (it, html) => {
    if (!html || !it.nudged || typeof html !== "string") return html;
    const city = m.w.cityByCell.get(it.cell);
    const where = city ? `${esc(city.name)}的城市地塊` : "城市地塊";
    return `${html}<br><span class="muted">為避免被遮擋，畫在相鄰地塊上；實際位置在${where}內。</span>`;
  };
  const ver = () => `v${m.version}`;
  const grid = () => m.w.grid;
  // While a lens colours the map, roads and rail fade so the data stays readable.
  const lensAlpha = (o) => (o.lens ? 0.55 : 1);

  const roads = {
    id: "roads", z: 55, minRpx: ROAD_MIN_RPX,
    visible: () => !!on.roads && !!m.net,
    sig: ver,
    draw(ctx, vp, w, o) {
      ctx.globalAlpha = lensAlpha(o);
      drawRoads(ctx, m.net, vp, o);
    },
  };
  const rail = {
    id: "rail", z: 56, minRpx: RAIL_MIN_RPX, // high-speed rail shows from further out than conventional rail
    visible: () => !!on.rail && !!m.net,
    sig: ver,
    draw(ctx, vp, w, o) {
      ctx.globalAlpha = lensAlpha(o);
      drawRail(ctx, m.net, vp, o);
    },
    hit: (x, y, Rpx) => hitStation(m.net?.stations, x, y, Rpx, m.w.grid),
    tooltip: (it) => it
      ? `${esc(it.name_en || it.name || "車站")}${it.line ? `<br><span class="muted">${esc(it.line)}</span>` : ""}`
      : null,
  };
  const ferries = {
    id: "ferries", z: 58, minRpx: FERRY_MIN_RPX,
    visible: () => !!on.ferries && (m.data.infrastructure?.ferries || []).length > 0,
    sig: ver,
    draw(ctx, vp, w, o) {
      ctx.globalAlpha = lensAlpha(o);
      drawFerries(ctx, m.net, vp, o);
    },
  };
  const border = {
    id: "border", z: 66, minRpx: 3,
    visible: () => !!on.border && m.borders.length > 0,
    sig: ver,
    list: (Rpx) => visibleSites(m, "border", m.borders, Rpx),
    draw(ctx, vp, w, o) {
      drawSites(ctx, vp, o, border.list(o.Rpx), (it, size) => drawBorderPost(ctx, it.x, it.y, size));
    },
    warm(ctx, vp, w, o) { border.draw(ctx, vp, w, o); },
    hit: (x, y, Rpx) => hitSites(border.list(Rpx), x, y, Rpx, grid()),
    tooltip: (it) => moved(it, tips.border?.(it.data, m) ?? null),
  };
  // Public services: one layer per type, so 醫院 / 消防局 / 警署 each have their own switch. Sites share the
  // placement/decluttering machinery (model.js) and are drawn as small painted buildings.
  const serviceLayer = (id, stype, paint) => {
    const layer = {
      id, z: 64, minRpx: 0,
      visible: () => !!on[id] && m.services.some((s) => s.stype === stype),
      sig: ver,
      list: (Rpx) => visibleSites(m, id, m.services.filter((s) => s.stype === stype), Rpx),
      draw(ctx, vp, w, o) {
        drawSites(ctx, vp, o, layer.list(o.Rpx), (it, size) => paint(ctx, it.x, it.y, size));
      },
      warm(ctx, vp, w, o) { layer.draw(ctx, vp, w, o); },
      hit: (x, y, Rpx) => hitSites(layer.list(Rpx), x, y, Rpx, grid()),
      tooltip: (it) => moved(it, tips.service?.(it.data, m) ?? null),
    };
    return layer;
  };
  const hospitals = serviceLayer("hospitals", "hospital", drawHospital);
  const fireStations = serviceLayer("fire_stations", "fire_station", drawFireStation);
  const policeStations = serviceLayer("police_stations", "police_station", drawPoliceStation);
  const protectedLand = {
    id: "protected", z: 57, minRpx: 3,
    visible: () => !!on.wonders && m.parks.length > 0,    sig: ver,
    draw(ctx, vp, w, o) {
      if (o.lens) return; // a lens owns the hex colours
      drawProtected(ctx, m.parks, vp, o);
    },
  };
  const hubs = {
    id: "hubs", z: 65, minRpx: 5.5,
    visible: () => !!on.hubs && (m.ports.length > 0 || m.airports.length > 0),
    sig: ver,
    list: (Rpx) => visibleSites(m, "hubs", [...m.ports, ...m.airports], Rpx),
    draw(ctx, vp, w, o) {
      drawSites(ctx, vp, o, hubs.list(o.Rpx), (it, size) => {
        if (it.kind === "port") drawPort(ctx, it.x, it.y, size, { tier: it.tier, type: it.data.type });
        else drawAirport(ctx, it.x, it.y, size, { tier: it.tier });
      });
    },
    warm(ctx, vp, w, o) { hubs.draw(ctx, vp, w, o); },
    hit: (x, y, Rpx) => hitSites(hubs.list(Rpx), x, y, Rpx, grid()),
    tooltip: (it) => moved(it, (it.kind === "port" ? tips.port?.(it.data, m) : tips.airport?.(it.data, m)) ?? null),
  };
  const wonders = {
    id: "wonders", z: 67, minRpx: 2.4,
    visible: () => !!on.wonders && m.wonders.length > 0,
    sig: ver,
    list: (Rpx) => visibleSites(m, "wonders", m.wonders, Rpx),
    draw(ctx, vp, w, o) {
      drawSites(ctx, vp, o, wonders.list(o.Rpx), (it, size) => {
        drawWonder(ctx, it.wkind, it.x, it.y, size, { variant: it.variant, motif: it.motif, rank: it.data.rank });
      });
    },
    warm(ctx, vp, w, o) { wonders.draw(ctx, vp, w, o); },
    hit: (x, y, Rpx) => hitSites(wonders.list(Rpx), x, y, Rpx, grid()),
    tooltip: (it) => moved(it, tips.wonder?.(it.data, m) ?? null),
  };
  // Name plates under the wonders, laid out in one pass (by rank), so no two overlap; each keeps clear of where city banners stand and, in the City View, of the hexes that
  // hold a district plaque.
  const cvKey = () => {
    const cv = app?.cityView;
    const city = cv?.city;
    if (!city) return "";
    const mm = cv.model;
    return `${city.id}:${(mm?.placed || []).length}:${(mm?.inCity || []).length}`;
  };
  const plates = {
    id: "plates", z: 68, minRpx: 30,
    visible: () => !!on.wonders && m.wonders.length > 0,
    sig: () => `v${m.version}|${on.wonders ? 1 : 0}|${cvKey()}`,
    draw(ctx, vp, w, o) {
      const list = on.wonders ? wonders.list(o.Rpx) : [];
      if (list.length) plaques(ctx, vp, o, list);
    },
  };

  // Screen rects (css px) where banner plates stand: a box above each sizeable city tile. Banners are drawn over the
  // static map every frame and depend on hover, so this is a conservative stand-in rather than their exact boxes.
  function bannerRects(o, vp) {
    const out = [];
    const floor = o.Rpx < 40 ? 1e5 : o.Rpx < 70 ? 4e4 : 0;
    const pad = 2 * m.w.grid.R;
    for (const [cell, city] of m.w.cityByCell) {
      if (!((city.drawPop ?? city.sizePop ?? city.population) >= floor) && floor > 0) continue;
      const x = m.w.grid.cx(cell), y = m.w.grid.cy(cell);
      if (x < vp.x0 - pad || x > vp.x1 + pad || y < vp.y0 - pad || y > vp.y1 + pad) continue;
      const [sx, sy] = o.toScreen(x, y);
      const half = Math.min(110, 40 + [...String(city.name || "")].length * 7);
      out.push([sx - half, sy - o.Rpx * 0.75 - (o.Rpx > 24 ? 52 : 30), sx + half, sy - o.Rpx * 0.35]);
    }
    return out;
  }

  function districtCells() {
    const mm = app?.cityView?.city ? app.cityView.model : null;
    const out = new Set();
    if (!mm) return out;
    for (const d of mm.placed || []) if (d && d.cell != null) out.add(d.cell);
    if ((mm.inCity || []).length && mm.city?.cell != null) out.add(mm.city.cell);
    return out;
  }

  // Name plates under the sites (screen space), skipping any that would overlap one already placed or a banner.
  function plaques(ctx, vp, o, list) {
    o.screen();
    const busy = districtCells();
    const placed = bannerRects(o, vp);
    // In the City View, the open metro's hexes carry district plaques, yield chips and site labels (drawn over the
    // map each frame), so no fort or wonder plate may stand on them: the dock lists those sites instead.
    const mm = app?.cityView?.city ? app.cityView.model : null;
    for (const t of mm?.tiles || []) {
      if (t?.x == null || t?.y == null) continue;
      const [hx, hy] = o.toScreen(t.x, t.y);
      placed.push([hx - o.Rpx * 0.95, hy - o.Rpx, hx + o.Rpx * 0.95, hy + o.Rpx * 1.05]);
    }
    const scale = Math.min(1.2, 0.85 + o.Rpx / 200);
    const g = m.w.grid;
    for (const it of list) {
      if (!inVp(it, vp, 0)) continue;
      if (busy.size && (busy.has(it.drawCell) || busy.has(g.cellAt(it.x, it.y)))) continue;
      const [sx, sy] = o.toScreen(it.x, it.y);
      const size = siteSize(it, o.Rpx);
      const text = it.data.short || it.data.name || "";
      if (!text) continue;
      const kind = it.wkind;
      const y = sy + size * 0.42;
      const box = drawPlaque(ctx, text, sx, y, { kind, scale, measureOnly: true });
      if (placed.some((p) => box[0] < p[2] && p[0] < box[2] && box[1] < p[3] && p[1] < box[3])) continue;
      placed.push(box);
      drawPlaque(ctx, text, sx, y, { kind, scale });
    }
    o.world();
  }

  return [roads, rail, ferries, protectedLand, hubs, border, hospitals, fireStations, policeStations, wonders, plates];
}
