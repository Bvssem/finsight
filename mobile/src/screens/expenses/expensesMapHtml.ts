/**
 * Inline HTML for the expenses map (Task 10): Leaflet + OpenStreetMap
 * rendered inside a react-native-webview.
 *
 * Leaflet 1.9.4 and the OSM raster tiles are loaded from their public,
 * key-free CDNs at runtime — no API key, no secret and no paid tile
 * provider is embedded in the app bundle. Both need network: offline the
 * canvas stays blank while the pins keep their positions (same honest
 * limitation as the branch map). Markers are vector circle markers (no
 * image assets), colored by category; tapping one shows a Leaflet popup
 * and posts the id back to React Native for the detail card.
 */

/** One geolocated expense drawn on the map. */
export interface ExpensePin {
  id: string;
  lat: number;
  lng: number;
  /** Category colour (theme-independent, from the category document). */
  color: string;
  /** Popup title: the note, or the category name. */
  title: string;
  /** Formatted TND amount, e.g. "125,500 TND". */
  amount: string;
  /** Formatted French date, e.g. "01/12/2026". */
  date: string;
}

/** Fallback map centre (Tunis) used when no pin exists to fit on. */
export interface MapStart {
  lat: number;
  lng: number;
}

/** Pinned Leaflet version — the official unpkg distribution URLs. */
const LEAFLET_CSS = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css";
const LEAFLET_JS = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js";

/** Escapes a value so it can be embedded inside a <script> block. */
function scriptSafe(value: string): string {
  return value.replace(/</g, "\\u003c");
}

/** Builds the self-contained Leaflet map document for the given pins. */
export function expensesMapHtml(pins: ExpensePin[], start: MapStart): string {
  const pinsJson = scriptSafe(JSON.stringify(pins));
  const startJson = scriptSafe(JSON.stringify(start));
  return `<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no" />
<link rel="stylesheet" href="${LEAFLET_CSS}" />
<style>
  html, body { margin: 0; padding: 0; height: 100%; overflow: hidden; }
  #map { height: 100%; }
  .expense-popup { font-family: -apple-system, "Segoe UI", Roboto, sans-serif; }
  .expense-popup .amount { font-weight: 700; }
  .expense-popup .date { color: #5f6368; font-size: 12px; }
</style>
</head>
<body>
<div id="map"></div>
<script src="${LEAFLET_JS}"></script>
<script>
"use strict";
var PINS = ${pinsJson};
var START = ${startJson};
var TILE = "https://tile.openstreetmap.org";
var TILE_ATTR = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';

var map = L.map("map", { zoomControl: true }).setView([START.lat, START.lng], 11);
L.tileLayer(TILE + "/{z}/{x}/{y}.png", { maxZoom: 19, attribution: TILE_ATTR }).addTo(map);

function esc(value) {
  return String(value).replace(/[&<>"']/g, function (character) {
    return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[character];
  });
}

var markers = [];
for (var i = 0; i < PINS.length; i++) {
  var pin = PINS[i];
  var marker = L.circleMarker([pin.lat, pin.lng], {
    radius: 9,
    color: "#ffffff",
    weight: 2,
    fillColor: pin.color,
    fillOpacity: 0.95
  });
  marker.bindPopup(
    '<div class="expense-popup">' +
      '<div>' + esc(pin.title) + '</div>' +
      '<div class="amount">' + esc(pin.amount) + '</div>' +
      '<div class="date">' + esc(pin.date) + '</div>' +
    '</div>'
  );
  marker.on("click", (function (pinId) {
    return function () {
      if (window.ReactNativeWebView) {
        window.ReactNativeWebView.postMessage(JSON.stringify({ type: "select", id: pinId }));
      }
    };
  })(pin.id));
  marker.addTo(map);
  markers.push(marker);
}
if (markers.length > 0) {
  var group = L.featureGroup(markers);
  map.fitBounds(group.getBounds().pad(0.25));
}
</script>
</body>
</html>`;
}
