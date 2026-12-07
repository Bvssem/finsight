/**
 * Inline HTML for the branch map (Phase 5): a minimal dependency-free
 * slippy map rendered inside a react-native-webview.
 *
 * Why hand-rolled: react-native-webview is already a project dependency
 * and a full mapping library would add one; this document implements just
 * what the locator needs — OpenStreetMap raster tiles in Web Mercator
 * projection, drag-to-pan, +/- zoom buttons (levels 6-16) and tappable
 * pins that post their id back to React Native. Tiles require network;
 * offline the canvas stays blank while pins keep their positions (the
 * branch list itself is served from the offline cache).
 */

export interface MapPin {
  id: string;
  lat: number;
  lng: number;
  /** Pin colour by branch type (set by the caller from the theme). */
  color: string;
}

export interface MapStart {
  lat: number;
  lng: number;
}

/** Escapes a value so it can be embedded inside a <script> block. */
function scriptSafe(value: string): string {
  return value.replace(/</g, "\\u003c");
}

/** Builds the self-contained map document for the given pins and centre. */
export function branchMapHtml(pins: MapPin[], start: MapStart): string {
  const pinsJson = scriptSafe(JSON.stringify(pins));
  const startJson = scriptSafe(JSON.stringify(start));
  return `<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no" />
<style>
  html, body { margin: 0; padding: 0; height: 100%; overflow: hidden; background: #d8dce3;
               font-family: -apple-system, "Segoe UI", Roboto, sans-serif; }
  #map { position: relative; width: 100%; height: 100%; overflow: hidden; touch-action: none; }
  .tile { position: absolute; width: 256px; height: 256px; }
  .pin { position: absolute; width: 24px; height: 24px; border-radius: 50% 50% 50% 0;
         transform: translate(-50%, -100%) rotate(-45deg); border: 2px solid #ffffff;
         box-shadow: 0 1px 3px rgba(0,0,0,0.45); cursor: pointer; }
  .pin:focus { outline: 2px solid #1f6feb; }
  #zoom { position: absolute; top: 10px; right: 10px; display: flex; flex-direction: column;
          gap: 6px; z-index: 10; }
  #zoom button { width: 36px; height: 36px; border: none; border-radius: 8px;
                 background: #1f6feb; color: #ffffff; font-size: 20px; font-weight: 700; }
</style>
</head>
<body>
<div id="map"></div>
<div id="zoom">
  <button id="zin" aria-label="Zoom in">+</button>
  <button id="zout" aria-label="Zoom out">&minus;</button>
</div>
<script>
"use strict";
var PINS = ${pinsJson};
var START = ${startJson};
var TILE = "https://tile.openstreetmap.org";
var MIN_Z = 6, MAX_Z = 16;
var z = 11;
var cx = START.lng, cy = START.lat;
var map = document.getElementById("map");
var vw = window.innerWidth, vh = window.innerHeight;

function worldSize() { return 256 * Math.pow(2, z); }
function lngToX(lng) { return ((lng + 180) / 360) * worldSize(); }
function latToY(lat) {
  var s = Math.sin((lat * Math.PI) / 180);
  return (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * worldSize();
}
function xToLng(x) { return (x / worldSize()) * 360 - 180; }
function yToLat(y) {
  var n = Math.PI - (2 * Math.PI * y) / worldSize();
  return (180 / Math.PI) * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n)));
}

function render() {
  while (map.firstChild) { map.removeChild(map.firstChild); }
  var ox = lngToX(cx) - vw / 2;
  var oy = latToY(cy) - vh / 2;
  var max = Math.pow(2, z);
  var tx0 = Math.floor(ox / 256), tx1 = Math.floor((ox + vw) / 256);
  var ty0 = Math.floor(oy / 256), ty1 = Math.floor((oy + vh) / 256);
  for (var tx = tx0; tx <= tx1; tx++) {
    for (var ty = ty0; ty <= ty1; ty++) {
      if (ty < 0 || ty >= max) { continue; }
      var wrapped = ((tx % max) + max) % max;
      var img = document.createElement("img");
      img.className = "tile";
      img.alt = "";
      img.draggable = false;
      img.src = TILE + "/" + z + "/" + wrapped + "/" + ty + ".png";
      img.style.left = tx * 256 - ox + "px";
      img.style.top = ty * 256 - oy + "px";
      map.appendChild(img);
    }
  }
  for (var i = 0; i < PINS.length; i++) {
    var pin = PINS[i];
    var px = lngToX(pin.lng) - ox;
    var py = latToY(pin.lat) - oy;
    if (px < -40 || px > vw + 40 || py < -40 || py > vh + 40) { continue; }
    var el = document.createElement("div");
    el.className = "pin";
    el.tabIndex = 0;
    el.style.left = px + "px";
    el.style.top = py + "px";
    el.style.background = pin.color;
    el.setAttribute("role", "button");
    el.setAttribute("aria-label", "pin " + pin.id);
    el.addEventListener("click", function (event) {
      event.stopPropagation();
      var id = this.getAttribute("data-id");
      if (window.ReactNativeWebView && id !== null) {
        window.ReactNativeWebView.postMessage(JSON.stringify({ type: "select", id: id }));
      }
    });
    el.setAttribute("data-id", pin.id);
    map.appendChild(el);
  }
}

function clampCenter() {
  if (cy > 85) { cy = 85; }
  if (cy < -85) { cy = -85; }
  while (cx > 180) { cx -= 360; }
  while (cx < -180) { cx += 360; }
}

var drag = null;
map.addEventListener("pointerdown", function (event) {
  drag = { x: event.clientX, y: event.clientY };
});
map.addEventListener("pointermove", function (event) {
  if (drag === null) { return; }
  var dx = event.clientX - drag.x;
  var dy = event.clientY - drag.y;
  drag = { x: event.clientX, y: event.clientY };
  cx = xToLng(lngToX(cx) - dx);
  cy = yToLat(latToY(cy) - dy);
  clampCenter();
  render();
});
window.addEventListener("pointerup", function () { drag = null; });
window.addEventListener("pointercancel", function () { drag = null; });

document.getElementById("zin").addEventListener("click", function () {
  if (z < MAX_Z) { z += 1; render(); }
});
document.getElementById("zout").addEventListener("click", function () {
  if (z > MIN_Z) { z -= 1; render(); }
});
window.addEventListener("resize", function () {
  vw = window.innerWidth;
  vh = window.innerHeight;
  render();
});

render();
</script>
</body>
</html>`;
}
