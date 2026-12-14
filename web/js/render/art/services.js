// Public-service glyphs: hospitals, fire stations and police stations, drawn in code as small strategy-map
// buildings. Each is painted once into a sprite (sized in css px by the site rules in ext/layers/model.js) and
// then blitted into the cached static map, like the port and airport glyphs.
//
// Exports
//   drawHospital(ctx, x, y, size)
//   drawFireStation(ctx, x, y, size)
//   drawPoliceStation(ctx, x, y, size)
import { bucketPx, deviceScale, getSprite, drawSprite } from "./sprites.js";

const BOX = { x0: -1.25, y0: -1.25, x1: 1.25, y1: 1.25 };

function stamp(ctx, key, x, y, size, paint) {
  const k = size / 2;
  const upx = bucketPx(deviceScale(ctx) * k, { min: 3, max: 200 });
  const spr = getSprite(key, upx, BOX, paint);
  drawSprite(ctx, spr, x, y, k);
}

function shadow(g, y = 0.9, rx = 0.9, ry = 0.2, a = 0.3) {
  g.fillStyle = `rgba(20,14,6,${a})`;
  g.beginPath();
  g.ellipse(0, y, rx, ry, 0, 0, Math.PI * 2);
  g.fill();
}

function ink(g, upx, w = 1) {
  g.lineWidth = w / upx;
  g.strokeStyle = "rgba(28,20,10,.9)";
  g.stroke();
}

export function drawHospital(ctx, x, y, size) {
  stamp(ctx, "svc:hospital", x, y, size, paintHospital);
}

function paintHospital(g, upx) {
  shadow(g, 0.92, 0.98, 0.2);
  // pale stone hospital with a central block
  g.fillStyle = "#ded6c2";
  g.beginPath();
  g.rect(-1.0, -0.45, 2.0, 1.25);
  g.fill();
  ink(g, upx, 1);
  g.fillStyle = "#c9bfa8";
  g.beginPath();
  g.rect(-0.45, -0.82, 0.9, 0.37);
  g.fill();
  ink(g, upx, 0.9);
  // entrance canopy
  g.fillStyle = "#8d6a4a";
  g.beginPath();
  g.rect(-0.34, 0.55, 0.68, 0.24);
  g.fill();
  // windows
  g.fillStyle = "#526b74";
  for (const x of [-0.78, -0.56, 0.56, 0.78]) {
    g.beginPath();
    g.rect(x - 0.07, -0.06, 0.14, 0.28);
    g.fill();
  }
  // red cross sign on the roof
  g.fillStyle = "#f4efe2";
  g.beginPath();
  g.rect(-0.27, -1.08, 0.54, 0.38);
  g.fill();
  ink(g, upx, 0.8);
  g.fillStyle = "#b52b2b";
  g.beginPath();
  g.rect(-0.055, -1.02, 0.11, 0.26);
  g.rect(-0.13, -0.945, 0.26, 0.11);
  g.fill();
}

export function drawFireStation(ctx, x, y, size) {
  stamp(ctx, "svc:fire", x, y, size, paintFireStation);
}

function paintFireStation(g, upx) {
  shadow(g, 0.92, 0.98, 0.2);
  // red brick engine house
  g.fillStyle = "#b4472f";
  g.beginPath();
  g.rect(-0.98, -0.58, 1.96, 1.35);
  g.fill();
  ink(g, upx, 1);
  // roof band
  g.fillStyle = "#6f2a22";
  g.beginPath();
  g.rect(-1.05, -0.72, 2.1, 0.2);
  g.fill();
  ink(g, upx, 0.8);
  // two apparatus bay doors
  g.fillStyle = "#3c3d3a";
  for (const x of [-0.62, 0.12]) {
    g.beginPath();
    g.rect(x, 0.03, 0.5, 0.7);
    g.fill();
    ink(g, upx, 0.8);
    g.strokeStyle = "rgba(230,220,190,.45)";
    g.lineWidth = 0.7 / upx;
    g.beginPath();
    for (let y = 0.15; y < 0.7; y += 0.13) { g.moveTo(x + 0.03, y); g.lineTo(x + 0.47, y); }
    g.stroke();
  }
  // hose tower / flame sign
  g.fillStyle = "#e8d7ae";
  g.beginPath();
  g.rect(-0.22, -1.08, 0.44, 0.36);
  g.fill();
  ink(g, upx, 0.8);
  g.fillStyle = "#e8662a";
  g.beginPath();
  g.moveTo(0, -1.02);
  g.quadraticCurveTo(0.17, -0.92, 0.08, -0.82);
  g.quadraticCurveTo(0.04, -0.88, 0, -0.86);
  g.quadraticCurveTo(-0.15, -0.92, 0, -1.02);
  g.fill();
}

export function drawPoliceStation(ctx, x, y, size) {
  stamp(ctx, "svc:police", x, y, size, paintPoliceStation);
}

function paintPoliceStation(g, upx) {
  shadow(g, 0.92, 0.98, 0.2);
  // pale blue station
  g.fillStyle = "#d7dce2";
  g.beginPath();
  g.rect(-0.98, -0.45, 1.96, 1.22);
  g.fill();
  ink(g, upx, 1);
  // dark blue roof and entrance
  g.fillStyle = "#2f4f7e";
  g.beginPath();
  g.rect(-1.04, -0.62, 2.08, 0.2);
  g.fill();
  ink(g, upx, 0.8);
  g.fillStyle = "#2f4f7e";
  g.beginPath();
  g.rect(-0.3, 0.35, 0.6, 0.4);
  g.fill();
  // windows
  g.fillStyle = "#516b86";
  for (const x of [-0.78, -0.56, 0.56, 0.78]) {
    g.beginPath();
    g.rect(x - 0.07, -0.12, 0.14, 0.26);
    g.fill();
  }
  // shield sign with a star
  g.fillStyle = "#f1ead9";
  g.beginPath();
  g.moveTo(0, -1.12);
  g.lineTo(0.28, -1.02);
  g.lineTo(0.24, -0.78);
  g.quadraticCurveTo(0.18, -0.66, 0, -0.58);
  g.quadraticCurveTo(-0.18, -0.66, -0.24, -0.78);
  g.lineTo(-0.28, -1.02);
  g.closePath();
  g.fill();
  ink(g, upx, 0.8);
  g.fillStyle = "#2f4f7e";
  g.beginPath();
  for (let i = 0; i < 5; i++) {
    const a = -Math.PI / 2 + (i * 2 * Math.PI) / 5;
    const b = a + Math.PI / 5;
    const x1 = Math.cos(a) * 0.12, y1 = -0.86 + Math.sin(a) * 0.12;
    const x2 = Math.cos(b) * 0.05, y2 = -0.86 + Math.sin(b) * 0.05;
    if (i === 0) g.moveTo(x1, y1); else g.lineTo(x1, y1);
    g.lineTo(x2, y2);
  }
  g.closePath();
  g.fill();
}
