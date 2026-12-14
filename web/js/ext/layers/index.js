// Map-art extension: tile improvements (high-speed rail, conventional rail, expressways, the busiest airports and the
// principal ports) and wonders with protected land (國家公園), each as a static layer drawn into the cached map
// (nothing animates; an idle map draws no frames), with a switch in the "圖層" menu.
//
// Data: infrastructure.json, wonders.json and services.json (loaded eagerly by main.js right after the first
// frame; app.loadData returns the same promise). A missing file (null) leaves its layers off and their switches
// harmless. Defaults: all on (each layer has its own zoom threshold: see model.js SITE_RULES). Phase 1 has no
// military or trade layers.
import { createModel } from "./model.js";
import { makeLayers } from "./layers.js";
import { tips } from "./tips.js";

const TOGGLES = [
  { id: "rail", label: "鐵路", icon: "t-rail", def: true, title: "重型鐵路、輕鐵與電車（OpenStreetMap，作為地圖裝飾）", layers: ["rail"] },
  { id: "roads", label: "道路", icon: "t-road", def: true, title: "快速公路、主幹路與主要道路（OpenStreetMap，作為地圖裝飾）", layers: ["roads"] },
  { id: "ferries", label: "渡輪", icon: "d-harbor", def: true, title: "渡輪航線（OpenStreetMap route=ferry；班次與載客量不在資料內）", layers: ["ferries"] },
  { id: "hubs", label: "港口與機場", icon: "d-harbor", def: true, title: "香港國際機場與葵青貨櫃碼頭（OpenStreetMap；吞吐量官方彙總未開放，見百科）", layers: ["hubs"] },
  { id: "border", label: "邊境管制站", icon: "m-fort", def: true, title: "八個陸路邊境管制站（OpenStreetMap；位置示意，不含出入境人次）", layers: ["border"] },
  { id: "hospitals", label: "醫院", icon: "fac-hospital", def: true, title: "醫院管理局醫院及衞生署持牌私營醫院（data.gov.hk 官方名冊）", layers: ["hospitals"] },
  { id: "fire_stations", label: "消防局", icon: "fac-fire", def: true, title: "消防處消防局（data.gov.hk／空間數據共享平台；不計滅火輪及海上救援局）", layers: ["fire_stations"] },
  { id: "police_stations", label: "警署", icon: "fac-police", def: true, title: "警務處區／分區警署（data.gov.hk／空間數據共享平台；不計兩個 sub-division）", layers: ["police_stations"] },
  { id: "wonders", label: "奇觀", icon: "w-landmark", def: true, title: "郊野公園、特別地區、海岸公園、世界地質公園與教資會資助院校（按公開規則選取）", layers: ["wonders", "protected", "plates"] },
];
const FILES = ["infrastructure", "wonders", "services"];

export function install(app) {
  const model = createModel(app.w);
  const on = Object.fromEntries(TOGGLES.map((t) => [t.id, t.def]));
  const layers = makeLayers(model, on, { tips, app });
  for (const l of layers) app.registerStaticLayer(l);

  for (const t of TOGGLES) {
    app.ui.addMapToggle({
      id: t.id, label: t.label, icon: t.icon, title: t.title, default: t.def,
      get: () => on[t.id],
      set: (v) => {
        on[t.id] = !!v;
        app.requestDraw();
      },
    });
  }

  const apply = (name, data) => {
    model.setData(name, data);
    app.requestDraw();
  };
  for (const name of FILES) {
    if (app.data[name] !== undefined) apply(name, app.data[name]);
    else app.loadData(name).then((d) => apply(name, d), (err) => console.warn(`map layers: ${name} failed to load`, err));
  }

  // For debugging and the gallery: the model and switches.
  app.mapArt = { model, on, layers };
}
