// Number formatting in Chinese style: 萬 (10⁴), 億 (10⁸), 萬億 (10¹²); money in HK$ unless the data says
// otherwise (setCurrency, called by main.js from nation.json `currency`).
const UNITS = [[1e12, "萬億"], [1e8, "億"], [1e4, "萬"]];

// Significant digits: 1.23萬億, 12.3億, 123億, 1234萬 (never "10000萬": a value that rounds up moves to the next unit).
function scaled(n, d, unit) {
  const v = n / d;
  const a = Math.abs(v);
  const s = a >= 1000 ? Math.round(v).toString() : a >= 100 ? v.toFixed(0) : a >= 10 ? v.toFixed(1) : v.toFixed(2);
  return s.replace(/\.0+$/, "").replace(/(\.\d*?)0+$/, "$1") + unit;
}

export function compact(n) {
  if (n == null || Number.isNaN(n)) return "–";
  const a = Math.abs(n);
  for (let k = 0; k < UNITS.length; k++) {
    const [d, unit] = UNITS[k];
    if (a >= d) {
      // 9999.6萬 would print 10000萬: hand it to the bigger unit instead.
      if (k > 0 && Math.round(a / d) >= 10000) return scaled(n, UNITS[k - 1][0], UNITS[k - 1][1]);
      if (unit === "萬" && a >= 1e6) return Math.round(n / d) + unit; // 1780萬, not 1779.89萬
      return scaled(n, d, unit);
    }
  }
  if (a >= 1000) return Math.round(n).toLocaleString("zh-HK");
  return a < 10 && a !== Math.round(a) ? n.toFixed(1).replace(/\.0$/, "") : String(Math.round(n));
}

let currency = { code: "HKD", sym: "HK$" };
const SYMBOLS = { CNY: "¥", RMB: "¥", USD: "$", HKD: "HK$", MOP: "MOP$", TWD: "NT$" };
/** Set the currency of money values (ISO code from nation.json; default HKD). */
export function setCurrency(code) {
  const c = String(code || "HKD").toUpperCase();
  currency = { code: c, sym: SYMBOLS[c] ?? "HK$" };
}
export const currencySymbol = () => currency.sym;
export const isMoneyUnit = (u) => u === "cny" || u === "usd" || u === "hkd" || u === "yuan" || u === "money";

export const money = (n) => (n == null || Number.isNaN(n) ? "–" : (n < 0 ? "−" : "") + currency.sym + compact(Math.abs(n)));
/** Full-precision money: HK$1,234,567. */
export const dollars = (n) => (n == null || Number.isNaN(n) ? "–" : currency.sym + Math.round(n).toLocaleString("zh-HK"));
export const yuan = dollars;
export const int = (n) => (n == null || Number.isNaN(n) ? "–" : Math.round(n).toLocaleString("zh-HK"));
export const pct = (x, d = 1) => (x == null || Number.isNaN(x) ? "–" : (x * 100).toFixed(d) + "%");

export function yieldValue(y, v) {
  return isMoneyUnit(y?.unit) ? money(v) : compact(v);
}

/** Short population for banners and lists: 2187萬, 1.41億, 86萬, 9.6萬. */
export function popShort(n) {
  if (n == null || Number.isNaN(n)) return "–";
  return compact(n);
}

export const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

/** Chinese serif stack for canvas and CSS (Google Fonts "Noto Serif TC" when it loaded, else the system's Song). */
export const SERIF_CN = '"Noto Serif TC", "Source Han Serif TC", "Songti TC", STSong, SimSun, serif';
/** Latin-first serif (digits and Latin from Palatino, Chinese from the Chinese serif). */
export const SERIF = `"Palatino Linotype", Palatino, "Book Antiqua", Georgia, ${SERIF_CN}`;
export const SANS = '-apple-system, system-ui, "PingFang TC", "Hiragino Sans GB", "Microsoft JhengHei", "Noto Sans TC", sans-serif';
