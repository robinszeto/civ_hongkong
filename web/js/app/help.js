// Keyboard & mouse cheat-sheet.
import { icon } from "../ui/icon.js";

const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");
const MOD = isMac ? "⌘" : "Ctrl";

const ROWS = [
  ["移動", [
    [["拖動", "←↑→↓", "WASD"], "平移地圖"],
    [["滾輪", "+", "–"], "放大、縮小"],
    [["雙擊"], "放大該處"],
    [["雙指"], "捏合縮放、拖動平移（觸屏）"],
    [["小地圖"], "點擊或拖動以跳轉"],
  ]],
  ["探索", [
    [["點擊分區旗標"], "打開城市界面"],
    [["點擊陸地"], "打開該區"],
    [["/", `${MOD} K`], "搜索分區"],
    [["R"], "顯示或隱藏資源"],
  ]],
  ["面板", [
    [["?"], "本幫助"],
    [["Esc"], "依次關閉幫助、搜索、百科和面板"],
  ]],
];

// The compliance notice (world.json `notice`, docs/HK_PLAN.md §2.3); the fixed text is used when the data has none.
export const NOTICE_TEXT = "本地圖僅供個人學習、研究使用。行政邊界依據民政事務總署開放數據「區界」檔案繪製；交通與水文線形取自 OpenStreetMap（© OpenStreetMap contributors，ODbL 1.0），僅作地圖示意。";
export const ATTRIBUTION = "本項目改編自 Andrej Karpathy 的 usaciv（MIT 許可證），並沿用 chinaciv 的架構與手繪代碼美術。";

export function noticeHtml(notice, { long = false } = {}) {
  const text = notice?.text ? String(notice.text) : "";
  const parts = [NOTICE_TEXT];
  if (text && !NOTICE_TEXT.startsWith(text.replace(/。$/, ""))) parts.push(text);
  if (long && notice?.boundary) parts.push(String(notice.boundary));
  return parts.map((t) => t.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c])).join(" ");
}

export function initHelp({ notice = null } = {}) {
  const modal = document.getElementById("help");
  if (!modal) return { open() {}, close() {}, get isOpen() { return false; } };
  const card = modal.querySelector(".help-card");
  let restore = null;
  card.innerHTML = `
    <button class="icon-btn help-close" data-close aria-label="關閉幫助">${icon("close", "✕", { size: 13 })}</button>
    <h2 id="help-title">${icon("help", "?", { size: 22 })}<span>操作說明</span></h2>
    <div class="help-cols">${ROWS.map(([title, rows]) => `
      <section><h3>${title}</h3>${rows.map(([keys, what]) => `
        <div class="help-row"><span class="keys">${keys.map((k) => `<kbd>${k}</kbd>`).join("")}</span><span>${what}</span></div>`).join("")}
      </section>`).join("")}</div>
    <p class="help-foot">每個數字都可追溯到公開數據：打開<b>百科</b>查看數據來源。地址欄中的鏈接總能重新打開當前視圖。</p>
    <p class="help-foot help-notice"><b>地圖說明：</b>${noticeHtml(notice, { long: true })}</p>
    <p class="help-foot">${ATTRIBUTION}源代碼：<a href="hkciv-source.zip" download>hkciv-source.zip</a>（MIT 許可證；用 uv 運行，見其中的 README）。</p>`;

  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restore && document.contains(restore)) restore.focus();
    restore = null;
  };
  modal.addEventListener("click", (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  });
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    e.preventDefault(); // the only focusable control is the close button
    card.querySelector("[data-close]").focus();
  });

  return {
    open() {
      if (!modal.hidden) return;
      restore = document.activeElement;
      modal.hidden = false;
      card.querySelector("[data-close]").focus();
    },
    close,
    toggle() { modal.hidden ? this.open() : close(); },
    get isOpen() { return !modal.hidden; },
  };
}
