/* India GIS Data Portal - map client (Leaflet + Chart.js, no build step) */
(() => {
  "use strict";
  const API = "/api/v1";
  const LEVELS = ["state", "district", "block", "gp", "village"];
  const LABEL = { state: "State", district: "District", block: "Block", gp: "Gram Panchayat", village: "Village" };
  const PALETTES = {
    population: ["#f2f0f7", "#cbc9e2", "#9e9ac8", "#756bb1", "#54278f"],
    crop: ["#edf8e9", "#bae4b3", "#74c476", "#31a354", "#006d2c"],
    rainfall: ["#eff3ff", "#bdd7e7", "#6baed6", "#3182bd", "#08519c"],
    weather: ["#fef0d9", "#fdcc8a", "#fc8d59", "#e34a33", "#b30000"],
  };
  const NODATA = "#e6e3da";

  const S = { meta: null, param: "population", metric: "total", dim: "", period: "",
              focus: null, layer: null, breaks: [], features: [], charts: {} };
  const $ = (id) => document.getElementById(id);
  const fmt = (v, d = 1) => v == null ? "–" : Number(v).toLocaleString("en-IN", { maximumFractionDigits: d });

  async function get(path, params = {}) {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v != null));
    const r = await fetch(`${API}${path}${q.toString() ? "?" + q : ""}`);
    if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
    return r.json();
  }
  function status(msg, err = false) { const el = $("status"); el.textContent = msg || ""; el.classList.toggle("err", err); }
  function busy(on) { $("loading").hidden = !on; }

  // ------------------------------------------------------------------ map
  const map = L.map("map", { zoomControl: true, preferCanvas: true }).setView([22.5, 80], 5);
  const osm = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
    { maxZoom: 18, attribution: "&copy; OpenStreetMap contributors" }).addTo(map);
  const sat = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    { maxZoom: 18, attribution: "Imagery &copy; Esri" });
  const layerCtl = L.control.layers({ "Street map": osm, "Satellite": sat }, {}, { position: "topright" }).addTo(map);
  L.control.scale({ imperial: false }).addTo(map);

  function colorFor(v) {
    if (v == null) return NODATA;
    const pal = PALETTES[S.param] || PALETTES.crop;
    let i = 0;
    while (i < S.breaks.length && v > S.breaks[i]) i++;
    return pal[Math.min(i, pal.length - 1)];
  }

  function quantileBreaks(values, k = 5) {
    const v = values.filter((x) => x != null).sort((a, b) => a - b);
    if (!v.length) return [];
    const out = [];
    for (let i = 1; i < k; i++) out.push(v[Math.min(v.length - 1, Math.floor((i * v.length) / k))]);
    return [...new Set(out)];
  }

  function currentLevel() {
    if (!S.focus) return "state";
    const i = LEVELS.indexOf(S.focus.level);
    return i < LEVELS.length - 1 ? LEVELS[i + 1] : S.focus.level;
  }

  async function loadLayer() {
    const level = currentLevel();
    const parent = S.focus && S.focus.level !== "village" ? S.focus.id : (S.focus ? S.focus.parent_id : null);
    busy(true); status("");
    try {
      const fc = await get("/geojson", { level, parent_id: parent, parameter: S.param, metric: S.metric,
                                        period: S.period, dimension: S.dim });
      S.features = fc.features;
      S.breaks = quantileBreaks(fc.features.map((f) => f.properties.value));
      if (S.layer) map.removeLayer(S.layer);
      S.layer = L.geoJSON(fc, {
        style: (f) => ({ color: "#4a554f", weight: level === "village" ? 0.6 : 1, fillOpacity: 0.78,
                         fillColor: colorFor(f.properties.value) }),
        pointToLayer: (f, ll) => L.circleMarker(ll, { radius: 7 }),
        onEachFeature: (f, lyr) => {
          const p = f.properties;
          lyr.bindTooltip(`<b>${p.name}</b><br>${fc.meta.label || ""}: ${fmt(p.value)} ${fc.meta.unit || ""}` +
                          (p.period ? `<br><small>${p.period} · ${p.source}</small>` : ""), { className: "unit-tip", sticky: true });
          lyr.on({
            mouseover: (e) => e.target.setStyle({ weight: 2.5, color: "#111" }),
            mouseout: (e) => S.layer.resetStyle(e.target),
            click: () => selectUnit(p.id, true),
          });
        },
      }).addTo(map);
      const b = S.layer.getBounds();
      if (b.isValid()) map.fitBounds(b, { padding: [20, 20], maxZoom: 13 });
      drawLegend(fc.meta);
      drawRanking(fc.meta, level);
      const lr = fc.meta.live_refresh;
      status(`${fc.meta.count_with_value}/${fc.features.length} ${LABEL[level]} units with data` +
             (lr ? ` · live fetch ${lr.status}${lr.errors && lr.errors.length ? ": " + lr.errors[0] : ""}` : ""),
             lr && lr.status === "failed");
    } catch (e) { status("Could not load map layer: " + e.message, true); }
    finally { busy(false); }
  }

  function drawLegend(meta) {
    const pal = PALETTES[S.param] || PALETTES.crop;
    if (meta.min == null) { $("legend").innerHTML = `<div class="nodata"><i></i>No data for this selection</div>`; return; }
    const ticks = [meta.min, ...S.breaks, meta.max];
    $("legend").innerHTML = `<div><b>${meta.label}</b> (${meta.unit || ""})</div>
      <div class="bar">${pal.slice(0, S.breaks.length + 1).map((c) => `<span style="background:${c}"></span>`).join("")}</div>
      <div class="ticks">${[ticks[0], ticks[Math.floor(ticks.length / 2)], ticks[ticks.length - 1]].map((t) => `<span>${fmt(t, 0)}</span>`).join("")}</div>
      <div class="nodata"><i></i>No data</div>`;
  }

  function drawRanking(meta, level) {
    const rows = S.features.filter((f) => f.properties.value != null)
      .sort((a, b) => b.properties.value - a.properties.value);
    $("rankLabel").textContent = `${LABEL[level]} · ${meta.label || ""}`;
    $("rankBody").innerHTML = rows.slice(0, 50).map((f, i) =>
      `<tr data-id="${f.properties.id}"><td>${i + 1}</td><td>${f.properties.name}</td><td class="num">${fmt(f.properties.value)}</td></tr>`).join("")
      || `<tr><td colspan="3" class="muted">No values</td></tr>`;
  }
  $("rankBody").addEventListener("click", (e) => { const tr = e.target.closest("tr[data-id]"); if (tr) selectUnit(+tr.dataset.id, false); });

  // ------------------------------------------------------------------ cascading selects
  async function fillSelect(level, parentId, selectedId) {
    const sel = $(`sel-${level}`);
    if (level !== "state" && !parentId) { sel.innerHTML = ""; sel.disabled = true; return; }
    const units = await get("/units", { level, parent_id: parentId, limit: 5000 });
    sel.innerHTML = `<option value="">— All ${LABEL[level]}s —</option>` +
      units.map((u) => `<option value="${u.id}"${u.id === selectedId ? " selected" : ""}>${u.name}</option>`).join("");
    sel.disabled = units.length === 0;
  }

  async function syncSelects() {
    const trail = S.focus ? S.focus.breadcrumb : [];
    const idAt = (lv) => (trail.find((t) => t.level === lv) || {}).id;
    let parent = null;
    for (const lv of LEVELS) {
      await fillSelect(lv, lv === "state" ? null : parent, idAt(lv));
      parent = idAt(lv);
      if (!parent) { LEVELS.slice(LEVELS.indexOf(lv) + 1).forEach((l) => { $(`sel-${l}`).innerHTML = ""; $(`sel-${l}`).disabled = true; }); break; }
    }
    $("breadcrumb").innerHTML = `<a data-id="">India</a>` +
      trail.map((t) => `<span class="sep">›</span><a data-id="${t.id}">${t.name}</a>`).join("");
  }

  LEVELS.forEach((lv) => $(`sel-${lv}`).addEventListener("change", (e) => {
    const id = e.target.value;
    if (id) return selectUnit(+id, true);
    const i = LEVELS.indexOf(lv);
    const parentSel = i > 0 ? $(`sel-${LEVELS[i - 1]}`).value : "";
    parentSel ? selectUnit(+parentSel, true) : resetToIndia();
  }));
  $("breadcrumb").addEventListener("click", (e) => {
    const a = e.target.closest("a"); if (!a) return;
    a.dataset.id ? selectUnit(+a.dataset.id, true) : resetToIndia();
  });

  async function resetToIndia() { S.focus = null; $("detail").hidden = true; await syncSelects(); await refreshPeriods(); loadLayer(); }

  async function selectUnit(id, drill) {
    const u = await get(`/units/${id}`);
    if (drill || u.level === "village") {
      S.focus = u;
      await syncSelects();
      await refreshPeriods();
      await loadLayer();
    }
    showDetail(u);
  }

  // ------------------------------------------------------------------ parameter controls
  function buildParamTabs() {
    const P = S.meta.parameters;
    $("paramTabs").innerHTML = Object.entries(P).map(([k, v]) =>
      `<button role="tab" data-p="${k}" aria-selected="${k === S.param}">${v.label.replace(" (Census)", "").replace(" (live)", "")}</button>`).join("");
    $("paramTabs").onclick = async (e) => {
      const b = e.target.closest("button"); if (!b) return;
      S.param = b.dataset.p;
      [...$("paramTabs").children].forEach((x) => x.setAttribute("aria-selected", x.dataset.p === S.param));
      buildMetricSelect(); await refreshPeriods(); loadLayer();
    };
    buildMetricSelect();
  }
  function buildMetricSelect() {
    const P = S.meta.parameters[S.param];
    const defaults = { population: "total", crop: "production_tonnes", rainfall: "last_30d_mm", weather: "temp_c" };
    S.metric = defaults[S.param] || Object.keys(P.metrics)[0];
    $("sel-metric").innerHTML = Object.entries(P.metrics).map(([k, m]) =>
      `<option value="${k}"${k === S.metric ? " selected" : ""}>${m.label} (${m.unit})</option>`).join("");
    const dims = (S.meta.dimensions || {})[S.param] || [];
    $("dimField").hidden = !dims.length;
    S.dim = dims.length ? dims[0] : "";
    $("sel-dim").innerHTML = dims.map((d) => `<option>${d}</option>`).join("");
  }
  async function refreshPeriods() {
    let periods = [];
    try { periods = await get("/periods", { parameter: S.param, metric: S.metric, level: currentLevel(), dimension: S.dim }); } catch (_) {}
    S.period = "";
    $("sel-period").innerHTML = `<option value="">Latest available</option>` +
      periods.filter((p) => p !== "current").slice(0, 60).map((p) => `<option>${p}</option>`).join("");
  }
  $("sel-metric").onchange = async (e) => { S.metric = e.target.value; await refreshPeriods(); loadLayer(); };
  $("sel-dim").onchange = async (e) => { S.dim = e.target.value; await refreshPeriods(); loadLayer(); };
  $("sel-period").onchange = (e) => { S.period = e.target.value; loadLayer(); };

  $("btnExport").onclick = () => {
    const level = currentLevel();
    const parent = S.focus && S.focus.level !== "village" ? S.focus.id : "";
    const q = new URLSearchParams({ level, parameter: S.param, metric: S.metric, dimension: S.dim, period: S.period });
    if (parent) q.set("parent_id", parent);
    window.location = `${API}/export.csv?${q}`;
  };
  $("btnRefresh").onclick = async () => {
    status("Fetching live weather and rainfall…");
    if (S.focus) { try { await get(`/live/weather/${S.focus.id}`, { refresh: true }); } catch (e) { status(e.message, true); } }
    if (S.param !== "weather") { S.param = "weather"; buildParamTabs(); }
    loadLayer();
  };

  // ------------------------------------------------------------------ detail panel
  async function showDetail(u) {
    const wasHidden = $("detail").hidden;
    $("detail").hidden = false;
    if (wasHidden) {  // map area just got narrower: resize and re-fit
      map.invalidateSize();
      if (S.layer && S.layer.getBounds().isValid()) map.fitBounds(S.layer.getBounds(), { padding: [20, 20], maxZoom: 13 });
    }
    $("dLevel").textContent = LABEL[u.level];
    $("dName").textContent = u.name;
    $("dCodes").textContent = [`LGD ${u.code}`, u.census_code && `Census ${u.census_code}`,
      u.area_sq_km && `${fmt(u.area_sq_km, 0)} sq km`, u.lat && `${u.lat.toFixed(3)}, ${u.lon.toFixed(3)}`].filter(Boolean).join(" · ");
    $("btnDrill").hidden = !u.child_level || !u.children_count || (S.focus && S.focus.id === u.id);
    $("btnDrill").textContent = `Show ${u.children_count} ${LABEL[u.child_level] || ""} units on map`;
    $("btnDrill").onclick = () => selectUnit(u.id, true);
    $("dWeather").innerHTML = `<p class="muted">Fetching live weather…</p>`;
    loadWeather(u.id);
    loadRain(u.id);
    loadSummary(u.id);
  }
  $("closeDetail").onclick = () => { $("detail").hidden = true; map.invalidateSize(); };
  new ResizeObserver(() => map.invalidateSize()).observe($("map"));

  async function loadWeather(id) {
    try {
      const w = await get(`/live/weather/${id}`);
      const c = w.current || {};
      if (c.temp_c == null) throw new Error((w.refresh && w.refresh.errors && w.refresh.errors[0]) || "no live data");
      $("dWeather").innerHTML = `
        <div class="big"><b>${fmt(c.temp_c)}°C</b><span>${c.condition || ""}</span></div>
        <div class="tile"><span>Humidity</span><b>${fmt(c.humidity_pct, 0)}%</b></div>
        <div class="tile"><span>Wind</span><b>${fmt(c.wind_kmh)} km/h</b></div>
        <div class="tile"><span>Rain now</span><b>${fmt(c.precip_mm)} mm</b></div>
        <div class="tile"><span>Updated</span><b>${(c.observed_at || "").replace("T", " ")}</b></div>`;
      chart("chartForecast", "bar", w.forecast.map((d) => d.date.slice(5)), [
        { type: "line", label: "Max °C", data: w.forecast.map((d) => d.tmax), borderColor: "#e34a33", yAxisID: "t", tension: .3 },
        { type: "line", label: "Min °C", data: w.forecast.map((d) => d.tmin), borderColor: "#fd8d3c", yAxisID: "t", tension: .3 },
        { label: "Rain mm", data: w.forecast.map((d) => d.precip_mm), backgroundColor: "#6baed6", yAxisID: "r" },
      ], { t: { position: "left" }, r: { position: "right", grid: { drawOnChartArea: false }, beginAtZero: true } });
    } catch (e) {
      $("dWeather").innerHTML = `<p class="muted">Live weather unavailable: ${e.message}</p>`;
      chart("chartForecast", "bar", [], []);
    }
  }
  async function loadRain(id) {
    try {
      const r = await get(`/live/rainfall/${id}`, { source: $("rainSource").value, days: 30 });
      $("rainTotal").textContent = r.series.length ? `Total ${fmt(r.total_mm)} mm over ${r.days} days (${r.source})` : "No rainfall series available";
      chart("chartRain", "bar", r.series.map((d) => d.period.slice(5)),
        [{ label: "mm", data: r.series.map((d) => d.value), backgroundColor: "#3182bd" }], { y: { beginAtZero: true } });
    } catch (e) { $("rainTotal").textContent = "Rainfall unavailable: " + e.message; chart("chartRain", "bar", [], []); }
  }
  $("rainSource").onchange = () => { const id = S.detailId; if (id) loadRain(id); };

  async function loadSummary(id) {
    S.detailId = id;
    const s = await get(`/data/${id}/summary`);
    const names = S.meta.parameters;
    $("dSummary").innerHTML = Object.entries(s).map(([p, rows]) => `
      <div class="summary-group"><h4>${(names[p] || {}).label || p}</h4><table>
      ${rows.slice(0, 24).map((r) => `<tr><td>${r.label}${r.dimension ? ` <small>(${r.dimension})</small>` : ""}</td>
        <td class="num">${fmt(r.value)} ${r.unit || ""}</td><td class="src">${r.period} · ${r.source}</td></tr>`).join("")}
      </table></div>`).join("") || `<p class="muted">No indicators loaded for this unit yet.</p>`;
  }

  function chart(id, type, labels, datasets, scales = {}) {
    if (S.charts[id]) S.charts[id].destroy();
    S.charts[id] = new Chart($(id), { type, data: { labels, datasets },
      options: { responsive: true, animation: false, plugins: { legend: { display: datasets.length > 1, labels: { boxWidth: 10, font: { size: 11 } } } },
                 scales: Object.keys(scales).length ? scales : undefined } });
  }

  // ------------------------------------------------------------------ search
  let tSearch;
  $("search").addEventListener("input", (e) => {
    clearTimeout(tSearch);
    const q = e.target.value.trim();
    if (q.length < 2) { $("searchResults").hidden = true; return; }
    tSearch = setTimeout(async () => {
      const res = await get("/units", { q, limit: 20 });
      $("searchResults").innerHTML = res.map((u) =>
        `<li data-id="${u.id}">${u.name} <small>${LABEL[u.level]}${u.district ? " · " + u.district : ""}${u.state && u.level !== "state" ? " · " + u.state : ""}</small></li>`).join("")
        || `<li><small>No matches</small></li>`;
      $("searchResults").hidden = false;
    }, 250);
  });
  $("searchResults").addEventListener("click", (e) => {
    const li = e.target.closest("li[data-id]"); if (!li) return;
    $("searchResults").hidden = true; $("search").value = "";
    selectUnit(+li.dataset.id, true);
  });
  document.addEventListener("click", (e) => { if (!e.target.closest(".search")) $("searchResults").hidden = true; });

  // ------------------------------------------------------------------ boot
  (async function init() {
    try {
      S.meta = await get("/meta");
      if (S.meta.wms) {
        layerCtl.addOverlay(L.tileLayer.wms(S.meta.wms.url, { layers: S.meta.wms.layers, format: "image/png",
          transparent: true, opacity: 0.7 }), S.meta.wms.name);
      }
      buildParamTabs();
      await syncSelects();
      await refreshPeriods();
      await loadLayer();
      if (!S.meta.levels[0].count) status("No admin units loaded yet. Run scripts\\seed_demo.py or import LGD data.", true);
    } catch (e) { status("Portal API not reachable: " + e.message, true); }
  })();
})();
