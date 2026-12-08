const fs = require("fs");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType,
  HeadingLevel, AlignmentType, LevelFormat, PageBreak, ImageRun, Footer, Header, PageNumber,
  TableOfContents, BorderStyle,
} = require("docx");

const FONT = "Calibri";
const MONO = "Consolas";
const ACCENT = "1F6F4A";
const W = 9360; // content width DXA (A4 with 1" margins ~ 9026; use letter-ish safe width below)
const CW = 9026;

const p = (text, opts = {}) => new Paragraph({ spacing: { after: 120 }, ...opts, children: runs(text) });
function runs(text) {
  // **bold** support
  if (Array.isArray(text)) return text;
  const parts = String(text).split(/(\*\*[^*]+\*\*|`[^`]+`)/g).filter(Boolean);
  return parts.map((s) => s.startsWith("**") ? new TextRun({ text: s.slice(2, -2), bold: true })
    : s.startsWith("`") ? new TextRun({ text: s.slice(1, -1), font: MONO, size: 20 }) : new TextRun(s));
}
const h1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(t)] });
const h2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] });
const h3 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun(t)] });
const bullet = (t, level = 0) => new Paragraph({ numbering: { reference: "bullets", level }, spacing: { after: 60 }, children: runs(t) });
const num = (t, ref = "steps") => new Paragraph({ numbering: { reference: ref, level: 0 }, spacing: { after: 60 }, children: runs(t) });
const code = (lines) => lines.split("\n").map((l, i, a) => new Paragraph({
  shading: { type: ShadingType.CLEAR, fill: "F3F3EF", color: "auto" },
  spacing: { after: i === a.length - 1 ? 160 : 0, line: 260 }, keepNext: i < a.length - 1, keepLines: true,
  indent: { left: 120, right: 120 },
  children: [new TextRun({ text: l || " ", font: MONO, size: 18 })],
}));

const border = { style: BorderStyle.SINGLE, size: 4, color: "C9C5BA" };
const borders = { top: border, bottom: border, left: border, right: border };
function table(headers, rows, widths) {
  const total = widths.reduce((a, b) => a + b, 0);
  const mk = (txt, i, head) => new TableCell({
    width: { size: widths[i], type: WidthType.DXA }, borders,
    shading: head ? { type: ShadingType.CLEAR, fill: ACCENT, color: "auto" } : undefined,
    margins: { top: 60, bottom: 60, left: 100, right: 100 },
    children: String(txt).split("\n").map((line) => new Paragraph({ spacing: { after: 0 },
      children: head ? [new TextRun({ text: line, bold: true, color: "FFFFFF", size: 19 })]
        : runs(line).map((r) => r) })),
  });
  return new Table({
    width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    rows: [new TableRow({ tableHeader: true, children: headers.map((h, i) => mk(h, i, true)) }),
      ...rows.map((r) => new TableRow({ children: r.map((c, i) => mk(c, i, false)) }))],
  });
}
const gap = () => new Paragraph({ spacing: { after: 120 }, children: [] });
const caption = (t) => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 200 },
  children: [new TextRun({ text: t, italics: true, size: 18, color: "5F6B64" })] });

// ------------------------------------------------------------------ content
const C = [];

// Title page
C.push(new Paragraph({ spacing: { before: 2400, after: 200 }, children: [new TextRun({ text: "India GIS Data Portal", bold: true, size: 56, color: ACCENT })] }));
C.push(new Paragraph({ spacing: { after: 600 }, children: [new TextRun({ text: "Approach Document and Integration API Specification", size: 32 })] }));
C.push(new Paragraph({ spacing: { after: 120 }, children: [new TextRun({ text: "GIS access to crop, rainfall, weather and population data for States, Districts, Blocks, Gram Panchayats and Villages, integrated with live data sources", size: 24, color: "5F6B64" })] }));
C.push(gap());
C.push(table(["Item", "Detail"], [
  ["Document version", "1.0"],
  ["Date", "8 December 2026"],
  ["Prepared by", "Bohitesh Misra"],
  ["Code repository", "github.com/bohiteshmisra/India_GIS"],
  ["Technology", "Python 3.10+, FastAPI, SQLAlchemy, Shapely, APScheduler, Leaflet, Chart.js"],
  ["Deployment target", "Windows Server 2019/2022 or Windows 10/11 (service via NSSM, optional IIS reverse proxy)"],
], [2600, 6426]));
C.push(new Paragraph({ children: [new PageBreak()] }));

C.push(new Paragraph({ children: [new TextRun({ text: "Contents", bold: true, size: 32, color: ACCENT })], spacing: { after: 200 } }));
C.push(new TableOfContents("Contents", { hyperlink: true, headingStyleRange: "1-2" }));
C.push(new Paragraph({ children: [new PageBreak()] }));

// 1
C.push(h1("1. Executive summary"));
C.push(p("The India GIS Data Portal gives planners, field officers, analysts and partner systems one place to see agricultural, climatic and demographic indicators on a map, at every level of India's administrative hierarchy, from a State down to an individual village. It combines official reference data (Local Government Directory codes, Census of India, OGD Platform datasets) with live feeds (current weather, 7-day forecast and daily rainfall) that refresh automatically."));
C.push(p("The solution is a Python web application. A FastAPI backend stores the hierarchy and all indicator values in a single, extensible data model and exposes them through a documented REST API. A browser map client lets users drill down by clicking, searching or choosing from cascading lists, compare units through choropleth shading and ranking tables, and download data as CSV. The application is packaged for Windows: a one-step installer, a Windows service with automatic restart, an optional IIS front end for HTTPS, and a daily database backup script."));
C.push(p("**What is delivered in this release:**"));
[
  "Working portal code (backend, map UI, connectors, scheduler) with an automated test suite of 17 tests",
  "Live connectors for Open-Meteo (weather, forecast, past rainfall), NASA POWER (satellite rainfall) and data.gov.in (crop, rainfall and census datasets, mapped by configuration)",
  "Importers for LGD directory downloads, boundary files (GeoJSON / Shapefile) and bulk indicator CSVs",
  "Integration API: 19 endpoints covering discovery, map layers, data, live data, inbound push and job control",
  "Windows deployment scripts and this approach document",
].forEach((t) => C.push(bullet(t)));
C.push(p("A synthetic demonstration dataset (10 states, 770 units) is included so the portal can be evaluated immediately; it is clearly labelled `DEMO` and is replaced by official LGD, boundary and Census data during roll-out (Section 10)."));

// 2
C.push(h1("2. Objectives and scope"));
C.push(h2("2.1 Objectives"));
[
  "Provide map-based access to data for States, Districts, Blocks, Gram Panchayats and Villages using a single, consistent code system (LGD).",
  "Cover four parameter families: crop (area, production, yield by crop and season), rainfall (daily, 30-day, annual, normal, departure), weather (current conditions and 7-day forecast) and population (Census indicators).",
  "Keep data current by integrating with live public APIs on a schedule and on demand.",
  "Expose everything through a stable REST API so other systems (dashboards, decision-support tools, mobile apps, MIS) can consume or contribute data.",
  "Run on Windows infrastructure with minimal prerequisites and low operating effort.",
].forEach((t) => C.push(bullet(t)));
C.push(h2("2.2 In scope"));
C.push(table(["Area", "Included"], [
  ["Geography", "All States/UTs, Districts, Development Blocks, Gram Panchayats and Villages present in LGD; boundaries where licensed boundary files are supplied"],
  ["Parameters", "Population, crop production, rainfall, weather; new parameters added through configuration (catalogue) without schema change"],
  ["Users", "Internal analysts and officers (browser), partner systems (API)"],
  ["Functions", "Map exploration, drill-down, search, choropleth, ranking, unit profile, charts, CSV export, point lookup, data push, scheduled refresh"],
  ["Platform", "Windows server, SQLite (pilot) or PostgreSQL (production)"],
], [2200, 6826]));
C.push(h2("2.3 Out of scope for this release"));
["Remote-sensing image analysis (for example crop classification from satellite imagery); planned as a later module", "User accounts and role-based access for the browser UI (API write access is key-protected; SSO is on the roadmap)", "Editing of boundaries inside the portal (boundaries are maintained in a desktop GIS such as QGIS and imported)"].forEach((t) => C.push(bullet(t)));

// 3
C.push(h1("3. Approach and methodology"));
C.push(p("The portal is built around three principles. **One location key:** every record is tied to an LGD code, the Government of India standard location code, so data from different departments joins reliably. **Configuration over code:** data sources, dataset column mappings, parameters and refresh intervals live in configuration files, so new datasets are added without programming. **Live where it matters, stored where it counts:** fast-changing data (weather, rainfall) is fetched live and cached; slow-changing statistics (Census, crop estimates) are imported, versioned by period and audited."));
C.push(h2("3.1 Delivery phases"));
C.push(table(["Phase", "Activities", "Output"], [
  ["1. Foundation", "Set up server; install portal; load LGD hierarchy for pilot state(s); configure API keys", "Running portal with full hierarchy"],
  ["2. Spatial layer", "Obtain licensed boundaries (State to Village); reproject to WGS84; import and validate code matches", "Choropleth maps at all levels"],
  ["3. Reference data", "Import Census 2011 PCA (village level) and crop statistics; map data.gov.in datasets; run roll-up", "Population and crop layers"],
  ["4. Live integration", "Enable scheduler; tune refresh levels and intervals; verify Open-Meteo and NASA POWER feeds through the corporate proxy", "Live weather, forecast and rainfall"],
  ["5. Integration", "Issue API keys to partner systems; connect consumers (dashboards, DSS) and producers (field apps, MIS)", "Two-way data exchange"],
  ["6. Scale-out", "Move to PostgreSQL; add states; add IMD / Bhuvan / state SDI layers; add SSO", "National coverage"],
], [1700, 4826, 2500]));
C.push(h2("3.2 Data flow"));
[
  "**Acquire:** connectors call external APIs (scheduled or when a user opens an area); importers load official files.",
  "**Standardise:** values are converted to the portal catalogue (parameter, metric, unit, period) and place names are normalised and matched to LGD units.",
  "**Store:** each value is written once per unit, parameter, metric, dimension, period and source (idempotent upsert), with fetch time and an audit log entry.",
  "**Aggregate:** a roll-up job derives Gram Panchayat, Block, District and State values from villages (sum for counts, mean for intensities), never overwriting directly sourced values.",
  "**Serve:** the API returns GeoJSON layers, tables, time series and profiles to the map client and to external systems.",
].forEach((t) => C.push(num(t)));

// 4
C.push(h1("4. Solution architecture"));
C.push(h2("4.1 Logical layers"));
C.push(table(["Layer", "Components", "Responsibility"], [
  ["Presentation", "Map client: HTML/CSS/JavaScript, Leaflet 1.9, Chart.js 4 (bundled locally, no CDN dependency)", "Map, drill-down, search, legend, ranking, unit profile, charts, CSV export"],
  ["API", "FastAPI (REST, OpenAPI/Swagger at /docs), GZip, CORS", "Read, write, live and job endpoints; validation; API-key security"],
  ["Services", "Repository, geometry (Shapely), live jobs, roll-up, catalogue", "Business logic, matching, aggregation, caching"],
  ["Integration", "Connectors: Open-Meteo, NASA POWER, data.gov.in; importers: LGD, boundaries, CSV", "External data acquisition with retry, timeout and proxy support"],
  ["Scheduling", "APScheduler (in-process)", "Periodic refresh of weather, rainfall and OGD datasets"],
  ["Data", "SQLAlchemy 2 over SQLite (WAL) or PostgreSQL", "Admin units with geometry, observations, ingest audit log"],
  ["Platform", "Windows service (NSSM), optional IIS + ARR reverse proxy, Windows Firewall, Task Scheduler backups", "Availability, HTTPS, operations"],
], [1600, 3926, 3500]));
C.push(h2("4.2 Physical deployment"));
C.push(p("A single Windows server hosts the Python service on port 8080. For production, IIS terminates HTTPS on port 443 and forwards to the service (sample `web.config` provided). Outbound HTTPS from the server to the live data hosts must be allowed, directly or through the configured proxy. PostgreSQL can run on the same server for pilots or on a separate database server for production."));
C.push(...code(`Browser users ---HTTPS 443---> IIS (URL Rewrite + ARR)
Partner systems -HTTPS + X-API-Key---^         |
                                               v
                          Python service :8080 (FastAPI + scheduler)
                              |                         |
                              v                         v
                   SQLite file / PostgreSQL     Outbound HTTPS (via proxy):
                                                  api.open-meteo.com
                                                  power.larc.nasa.gov
                                                  api.data.gov.in`));
C.push(h2("4.3 Technology choices"));
C.push(table(["Choice", "Reason"], [
  ["Python + FastAPI", "Fast, typed, auto-generated OpenAPI documentation; strong data and GIS ecosystem"],
  ["Shapely + pyshp (no GDAL)", "Pure pip install on Windows; handles point-in-polygon, simplification, area and centroids"],
  ["SQLite default, PostgreSQL supported", "Zero-install pilot; switch by changing DATABASE_URL for concurrency and scale"],
  ["Leaflet + vendored libraries", "Lightweight, proven; works on intranets with no internet access to CDNs"],
  ["Long ('tidy') observation table", "New parameters or metrics need no database change"],
  ["NSSM Windows service", "Auto-start, restart on failure, log rotation without code changes"],
], [3000, 6026]));
C.push(h2("4.4 User interface"));
if (fs.existsSync(__dirname + "/portal_screenshot.png")) {
  C.push(new Paragraph({ alignment: AlignmentType.CENTER, children: [new ImageRun({ type: "png", data: fs.readFileSync(__dirname + "/portal_screenshot.png"), transformation: { width: 600, height: 360 } })] }));
  C.push(caption("Figure 1 - Portal at Gram Panchayat level: cascading area selector, population choropleth of villages, live weather, forecast and rainfall panel (synthetic demo data; base map not shown in test environment)"));
}
[
  "**Area panel:** breadcrumb (India > State > District > Block > GP) and five cascading lists; selecting any level redraws the map with its sub-units.",
  "**Parameter panel:** tabs for Population, Crop, Rainfall and Weather; metric, crop/season and period selectors; quantile legend; CSV export; live refresh.",
  "**Map:** street or satellite base map, optional WMS overlay (for example a Bhuvan or state SDI layer), hover tooltip with value, period and source; click to drill down.",
  "**Ranking:** top 50 units for the current metric; click a row to open its profile.",
  "**Unit profile:** codes, area and coordinates; live weather; 7-day forecast chart; 30-day rainfall chart (Open-Meteo or NASA POWER); every stored indicator with period and source.",
].forEach((t) => C.push(bullet(t)));

// 5
C.push(h1("5. Data model"));
C.push(h2("5.1 Administrative hierarchy"));
C.push(p("The hierarchy follows the Local Government Directory (LGD) of the Ministry of Panchayati Raj, which assigns a unique code to every land region and local body and maintains village-to-Gram Panchayat and Block mappings. Levels used: `state`, `district`, `block`, `gp`, `village`. Census 2011 codes are stored alongside LGD codes so Census tables join directly."));
C.push(table(["Table", "Key fields", "Purpose"], [
  ["admin_units", "id, level, code (LGD), census_code, name, name_local, parent_id, state_name, district_name, geometry (GeoJSON), centroid, bbox, area_sq_km, source", "One row per administrative unit with its boundary"],
  ["observations", "unit_id, parameter, metric, dimension, period, value, unit, source, extra (JSON), fetched_at; unique on (unit, parameter, metric, dimension, period, source)", "Every indicator value, from every source, for every period"],
  ["ingest_runs", "job, started_at, finished_at, status, records, message", "Audit log of each fetch, import and roll-up"],
], [1700, 4826, 2500]));
C.push(h2("5.2 Parameter catalogue"));
C.push(table(["Parameter", "Metrics (unit)", "Period format", "Roll-up"], [
  ["population", "total, male, female, households, sc, st, literates (persons); literacy_rate (%); sex_ratio; density", "2011", "sum (rates not rolled up)"],
  ["crop", "area_ha (ha), production_tonnes (t), yield_t_ha (t/ha); dimension = Crop|Season", "2023-24", "sum (yield not rolled up)"],
  ["rainfall", "daily_mm, last_30d_mm, monthly_mm, annual_mm, normal_mm (mm); departure_pct (%)", "YYYY-MM-DD, YYYY-MM, YYYY, current", "mean"],
  ["weather", "temp_c, humidity_pct, wind_kmh, precip_mm (current); forecast_tmax_c, forecast_tmin_c, forecast_precip_mm, forecast_precip_prob (per day)", "current, YYYY-MM-DD", "mean"],
], [1400, 4126, 1900, 1600]));
C.push(p("The catalogue is defined in `app/services/catalog.py`. Adding a metric (for example soil moisture or groundwater level) means adding one entry; no database migration is needed."));

// 6
C.push(h1("6. Data sources and live integration"));
C.push(table(["Source", "Data", "Levels", "Refresh", "Access", "Method"], [
  ["Local Government Directory (lgdirectory.gov.in)", "Hierarchy, LGD codes, village-GP-block mapping, Census codes", "All", "Monthly download", "Public", "CSV import (import_lgd.py)"],
  ["Open-Meteo forecast API", "Current weather, 7-day forecast, past 30 days daily rainfall", "Any (centroid)", "Hourly + on demand", "Free, no key", "Live REST, up to 50 points per call"],
  ["NASA POWER daily API (AG community)", "Bias-corrected daily rainfall, temperature, humidity since 1981", "Any (centroid)", "12-hourly", "Public, no key", "Live REST, one call per point"],
  ["OGD Platform India (api.data.gov.in)", "Crop production, rainfall, census and other ministry datasets", "As published (usually State/District)", "Daily", "Free API key", "Live REST, paged; mapped in datagov_datasets.json"],
  ["Census of India 2011", "Primary Census Abstract, village directory", "Village up", "Static", "Public", "CSV import (import_observations.py)"],
  ["Boundary datasets", "Polygons State to Village", "All", "On change", "Licence dependent", "GeoJSON / Shapefile import"],
  ["Partner systems", "Any catalogue parameter", "Any", "Real time", "API key", "POST /api/v1/ingest/*"],
], [1700, 1900, 1100, 1100, 1100, 2126]));
C.push(h2("6.1 Live refresh strategy"));
[
  "**Scheduled:** the in-process scheduler refreshes weather every 60 minutes, NASA POWER rainfall every 12 hours and data.gov.in datasets every 24 hours (configurable) for the levels in `SCHEDULED_LEVELS` (default state and district).",
  "**On demand:** when a user opens a Block, GP or village, or switches to the weather layer, the portal fetches live data for the units shown if the cached value is older than `LIVE_CACHE_MINUTES` (default 30). Open-Meteo calls are batched, so a GP's villages are fetched in one request.",
  "**Concurrency-safe:** writes are serialised per process and protected by a unique constraint; a re-check inside the lock prevents duplicate fetches when several users open the same area.",
  "**Resilient:** every call has a timeout and up to three retries with back-off on network errors, HTTP 429 and 5xx; client errors fail fast. A failed fetch never breaks the page; the last stored value remains visible with its timestamp.",
  "**Auditable:** every run is logged in `ingest_runs` (GET /api/v1/ingest/runs).",
].forEach((t) => C.push(bullet(t)));
C.push(h2("6.2 Mapping a data.gov.in dataset"));
C.push(p("Each ministry publishes different column names, so datasets are mapped in `data/datagov_datasets.json` rather than coded. To add one: find the dataset on data.gov.in, copy its resource ID and column names from a sample API response, add an entry and set `enabled` to true."));
C.push(...code(`{
  "key": "crop_production_district",
  "enabled": true,
  "resource_id": "<resource id from data.gov.in>",
  "parameter": "crop",
  "level": "district",
  "fields": {"state": "state_name", "district": "district_name", "period": "crop_year",
             "crop": "crop", "season": "season"},
  "metrics": {"area_ha": {"field": "area_", "unit": "ha"},
              "production_tonnes": {"field": "production_", "unit": "tonnes"}},
  "filters": {"state_name": "Uttar Pradesh"}
}`));
C.push(p("Place names are normalised before matching (case, spaces, punctuation, bracketed alternates, '&' versus 'and'), and the state is used to disambiguate duplicate district names. Unmatched names are reported in the run log so an alias can be added."));

// 7 API
C.push(h1("7. Integration API specification"));
C.push(h2("7.1 Conventions"));
C.push(table(["Aspect", "Specification"], [
  ["Base URL", "https://<server>/api/v1   (development: http://localhost:8080/api/v1)"],
  ["Format", "JSON (UTF-8); map layers as GeoJSON FeatureCollection; CSV for export"],
  ["Interactive docs", "/docs (Swagger UI) and /openapi.json (machine-readable OpenAPI 3 specification)"],
  ["Authentication", "Read endpoints: open within the network (protect at IIS / firewall if required). Write endpoints (/ingest/*, /refresh/*): header X-API-Key: <ADMIN_API_KEY>"],
  ["Unit identity", "Internal id (integer) or the pair level + code (LGD code), e.g. district/162"],
  ["Levels", "state | district | block | gp | village"],
  ["Parameters", "population | crop | rainfall | weather (metrics per Section 5.2; GET /meta returns the live list)"],
  ["Errors", "400 bad parameter, 401 missing/invalid key, 404 unit not found, 413 too many features (add parent_id), 422 validation error (body lists fields), 500 server error"],
  ["Compression", "GZip for responses over 1 KB"],
], [2000, 7026]));
C.push(h2("7.2 Endpoint summary"));
C.push(table(["Method", "Path", "Purpose"], [
  ["GET", "/health", "Service status, record counts, next scheduled runs"],
  ["GET", "/meta", "Levels with counts, parameter catalogue, sources, crop dimensions, WMS overlay"],
  ["GET", "/periods", "Periods available for a parameter/metric (optionally per level and dimension)"],
  ["GET", "/units", "List or search units (level, parent_id, q, limit, offset)"],
  ["GET", "/units/{id}", "Unit detail with breadcrumb, child level and child count (geometry=true for boundary)"],
  ["GET", "/units/by-code/{level}/{code}", "Unit detail by LGD code"],
  ["GET", "/units/{id}/children", "Immediate sub-units"],
  ["GET", "/locate", "Units containing a lat/lon, from State to Village"],
  ["GET", "/geojson", "Map layer with selected metric values (choropleth-ready)"],
  ["GET", "/data/{id}/summary", "Latest value of every indicator for a unit"],
  ["GET", "/data/{id}/timeseries", "Time series of one metric for a unit"],
  ["GET", "/compare", "Ranked list of units for one metric"],
  ["GET", "/export.csv", "Ranked list as CSV download"],
  ["GET", "/live/weather/{id}", "Current weather and 7-day forecast (live, cached)"],
  ["GET", "/live/rainfall/{id}", "Daily rainfall series, Open-Meteo or NASA POWER (live)"],
  ["POST", "/ingest/units", "Create or update units (key required)"],
  ["POST", "/ingest/observations", "Push indicator values (key required)"],
  ["POST", "/refresh/{job}", "Run weather | rainfall | datagov | rollup now (key required)"],
  ["GET", "/ingest/runs", "Recent job and import log"],
], [900, 3000, 5126]));

const ep = (title, desc, params, req, resp) => {
  C.push(h3(title));
  C.push(p(desc));
  if (params) C.push(table(["Parameter", "Type", "Description"], params, [2000, 1300, 5726]));
  if (params) C.push(gap());
  if (req) { C.push(p("**Request**")); C.push(...code(req)); }
  if (resp) { C.push(p("**Response (abridged)**")); C.push(...code(resp)); }
};
C.push(h2("7.3 Endpoint reference"));
ep("GET /units", "Lists or searches administrative units. Use it to populate selectors or resolve a name to an id.",
  [["level", "string", "Filter by level"], ["parent_id", "integer", "Only children of this unit"], ["q", "string", "Name contains q, or exact LGD / Census code"], ["limit / offset", "integer", "Paging (limit up to 5000, default 500)"]],
  `GET /api/v1/units?level=district&q=Lucknow`,
  `[{"id": 162, "level": "district", "level_label": "District", "code": "162",
   "census_code": "157", "name": "Lucknow", "parent_id": 9, "state": "Uttar Pradesh",
   "district": "Lucknow", "lat": 26.84, "lon": 80.95,
   "bbox": [80.57, 26.53, 81.22, 27.13], "area_sq_km": 2528.0, "source": "LGD"}]`);
ep("GET /geojson", "Returns the units at a level (inside a parent if given) as a GeoJSON FeatureCollection, each feature carrying the selected metric value, period and source. Selecting the weather parameter triggers a live refresh for stale units.",
  [["level", "string", "Level of the features (default state)"], ["parent_id", "integer", "Restrict to children of this unit (required above 5000 features)"], ["parameter, metric", "string", "Indicator to attach"], ["period", "string", "Specific period; omitted = latest per unit"], ["dimension", "string", "Crop|Season for crop metrics, e.g. Rice|Kharif"], ["simplify_tolerance", "float", "Override geometry simplification (degrees)"], ["live_refresh", "boolean", "Allow live fetch for weather (default true)"]],
  `GET /api/v1/geojson?level=district&parent_id=9&parameter=crop&metric=production_tonnes&dimension=Rice|Kharif`,
  `{"type": "FeatureCollection",
 "features": [{"type": "Feature", "id": 162, "geometry": {"type": "MultiPolygon", ...},
   "properties": {"id": 162, "name": "Lucknow", "code": "162", "level": "district",
     "value": 118430.0, "period": "2023-24", "source": "DATAGOV",
     "fetched_at": "2026-12-08T03:30:11"}}],
 "meta": {"label": "Production", "unit": "tonnes", "min": 21004.0, "max": 912330.0,
          "count_with_value": 75, "live_refresh": null}}`);
ep("GET /data/{id}/timeseries", "Returns one metric over time for a unit, for charts and trend analysis.",
  [["parameter, metric", "string", "Indicator (required)"], ["dimension", "string", "Crop|Season where applicable"], ["source", "string", "Restrict to one source (e.g. NASA_POWER)"], ["start, end", "string", "Period range, inclusive (ISO dates or years)"]],
  `GET /api/v1/data/162/timeseries?parameter=rainfall&metric=annual_mm&start=2015`,
  `[{"period": "2015", "value": 712.0, "unit": "mm", "source": "DATAGOV"},
 {"period": "2016", "value": 948.0, "unit": "mm", "source": "DATAGOV"}]`);
ep("GET /live/weather/{id}", "Current conditions and the next seven days at the unit's centroid from Open-Meteo. Cached for LIVE_CACHE_MINUTES; refresh=true forces a new call.",
  [["refresh", "boolean", "Bypass the cache"]],
  `GET /api/v1/live/weather/162`,
  `{"unit": {...},
 "current": {"temp_c": 24.6, "humidity_pct": 55, "wind_kmh": 7.9, "precip_mm": 0.0,
             "condition": "Partly cloudy", "observed_at": "2026-12-08T13:15"},
 "forecast": [{"date": "2026-12-08", "tmax": 27.9, "tmin": 11.8, "precip_mm": 0.0,
               "precip_prob": 3}, ...],
 "source": "OPEN_METEO"}`);
ep("GET /live/rainfall/{id}", "Daily rainfall for the last N days with total. Open-Meteo is near real time; NASA POWER has a lag of a few days but a long consistent record suited to comparisons.",
  [["source", "string", "OPEN_METEO (default) or NASA_POWER"], ["days", "integer", "1-366 (default 30)"], ["refresh", "boolean", "Force a new fetch"]],
  `GET /api/v1/live/rainfall/162?source=NASA_POWER&days=30`,
  `{"source": "NASA_POWER", "days": 30, "total_mm": 18.4,
 "series": [{"period": "2026-11-06", "value": 0.0, "unit": "mm", "source": "NASA_POWER"}, ...]}`);
ep("GET /locate", "Resolves a point (for example a farmer's GPS location from a mobile app) to the units containing it.",
  [["lat, lon", "float", "WGS84 coordinates"]],
  `GET /api/v1/locate?lat=26.85&lon=80.95`,
  `[{"level": "state", "name": "Uttar Pradesh", ...}, {"level": "district", "name": "Lucknow", ...},
 {"level": "block", ...}, {"level": "gp", ...}, {"level": "village", ...}]`);
ep("POST /ingest/observations", "Lets a partner system push values (for example rain-gauge readings from an AWS network, crop-cutting experiment results or scheme data). Units are identified by level + LGD code. Re-sending the same key updates the value (idempotent).",
  [["level, code", "string", "Unit identity (required)"], ["parameter, metric, period", "string", "Catalogue keys (required)"], ["value", "number | null", "Value"], ["unit, dimension", "string", "Optional; unit defaults from catalogue"], ["source", "string", "Source tag (default PUSH)"], ["extra", "object", "Any metadata (station id, method, remarks)"]],
  `POST /api/v1/ingest/observations
X-API-Key: <key>
Content-Type: application/json

[{"level": "village", "code": "123456", "parameter": "rainfall", "metric": "daily_mm",
  "period": "2026-12-07", "value": 12.5, "source": "AWS_NETWORK",
  "extra": {"station": "AWS-UP-0412"}}]`,
  `{"upserted": 1, "errors": []}`);
ep("POST /ingest/units", "Creates or updates units, e.g. new villages notified in LGD, optionally with geometry or a point location.",
  null,
  `[{"level": "village", "code": "654321", "name": "New Village", "parent_level": "gp",
  "parent_code": "98765", "census_code": null, "lat": 26.91, "lon": 81.02}]`,
  `{"upserted": 1, "errors": []}`);
ep("POST /refresh/{job}", "Runs a job immediately. Optional level and parent_id restrict weather / rainfall jobs to an area.",
  [["job", "path", "weather | rainfall | datagov | rollup"], ["level", "string", "Level to refresh (weather, rainfall)"], ["parent_id", "integer", "Only children of this unit"]],
  `POST /api/v1/refresh/weather?level=village&parent_id=4521
X-API-Key: <key>`,
  `{"job": "weather", "units": 14, "records": 714, "status": "ok", "errors": []}`);

C.push(h2("7.4 Integration patterns"));
C.push(table(["Pattern", "How", "Typical use"], [
  ["Consume layers", "GET /geojson into Leaflet, OpenLayers, QGIS (add as GeoJSON URL) or Power BI", "Embedding maps in other portals and dashboards"],
  ["Consume tables", "GET /compare, /data/{id}/timeseries, /export.csv", "Reports, analytics, Agri decision-support models"],
  ["Location context", "GET /locate then /data/{id}/summary", "Mobile advisory: farmer location to village profile and forecast"],
  ["Push data", "POST /ingest/observations in batches of up to a few thousand rows", "Sensor networks, MIS, field survey apps"],
  ["Orchestrate", "POST /refresh/* from an external scheduler", "Refresh right after an upstream publication"],
  ["Code generation", "Generate a client from /openapi.json (openapi-generator for C#, Java, Python, JS)", "Rapid integration by partner developers"],
], [1800, 4026, 3200]));
C.push(h3("Example client (Python)"));
C.push(...code(`import requests
BASE = "https://gis.example.gov.in/api/v1"
d = requests.get(f"{BASE}/units/by-code/district/162").json()
layer = requests.get(f"{BASE}/geojson", params={"level": "block", "parent_id": d["id"],
                     "parameter": "rainfall", "metric": "last_30d_mm"}).json()
wx = requests.get(f"{BASE}/live/weather/{d['id']}").json()
requests.post(f"{BASE}/ingest/observations", headers={"X-API-Key": "<key>"},
              json=[{"level": "district", "code": "162", "parameter": "crop",
                     "metric": "production_tonnes", "dimension": "Wheat|Rabi",
                     "period": "2025-26", "value": 412000}])`));

// 8 Deployment
C.push(h1("8. Windows deployment"));
C.push(h2("8.1 Prerequisites and sizing"));
C.push(table(["Item", "Pilot (1-3 states)", "National"], [
  ["OS", "Windows 10/11 or Server 2019/2022", "Windows Server 2022"],
  ["CPU / RAM", "4 vCPU / 8 GB", "8+ vCPU / 32 GB"],
  ["Disk", "50 GB SSD", "500 GB SSD (village boundaries ~6 lakh polygons + history)"],
  ["Python", "3.10 or later (python.org, 'Add to PATH')", "Same"],
  ["Database", "SQLite (bundled)", "PostgreSQL 15+ (psycopg driver)"],
  ["Network", "Outbound HTTPS to api.open-meteo.com, power.larc.nasa.gov, api.data.gov.in (and nssm.cc once); inbound 8080 or 443", "Same, via proxy if required"],
], [1800, 3600, 3626]));
C.push(h2("8.2 Installation steps"));
[
  "Clone or copy the repository to the server, e.g. `C:\\IndiaGIS` (`git clone https://github.com/bohiteshmisra/India_GIS.git`).",
  "Run `windows\\install.bat` (add `--demo` to load demonstration data). It creates a virtual environment, installs dependencies, creates `.env` from `.env.example` and initialises the database.",
  "Edit `.env`: set a strong `ADMIN_API_KEY`, the `DATAGOV_API_KEY`, `HTTP_PROXY` if the server uses a proxy, and `DATABASE_URL` for PostgreSQL.",
  "Load data (Section 10): LGD hierarchy, boundaries, Census and crop statistics, data.gov.in mappings.",
  "Test in the foreground with `windows\\run.bat` and open http://localhost:8080 and http://localhost:8080/docs.",
  "Install the service from an elevated PowerShell: `.\\windows\\install_service.ps1 -OpenFirewall`. The service 'IndiaGISPortal' starts automatically with Windows and restarts on failure; logs rotate in `logs\\`.",
  "Optional HTTPS: install IIS, URL Rewrite and ARR, enable proxy in ARR, create a site with your certificate and copy `windows\\web.config` into it.",
  "Schedule `windows\\backup_db.bat` daily in Task Scheduler (SQLite) or use pg_dump (PostgreSQL).",
].forEach((t) => C.push(num(t, "install")));
C.push(h2("8.3 Configuration reference"));
C.push(table(["Setting (.env)", "Default", "Meaning"], [
  ["PORT / HOST", "8080 / 0.0.0.0", "Listening address of the service"],
  ["DATABASE_URL", "sqlite:///data/gisportal.db", "Database connection (PostgreSQL: postgresql+psycopg://user:pass@host/db)"],
  ["ADMIN_API_KEY", "change-me", "Key for write endpoints; must be changed"],
  ["DATAGOV_API_KEY", "(blank)", "data.gov.in API key"],
  ["SCHEDULER_ENABLED", "true", "Run scheduled refresh jobs"],
  ["WEATHER_REFRESH_MINUTES", "60", "Open-Meteo refresh interval"],
  ["RAINFALL_REFRESH_HOURS", "12", "NASA POWER refresh interval"],
  ["DATAGOV_REFRESH_HOURS", "24", "data.gov.in refresh interval"],
  ["SCHEDULED_LEVELS", "state,district", "Levels refreshed by the scheduler (lower levels on demand)"],
  ["LIVE_CACHE_MINUTES", "30", "Age after which an on-demand request fetches again"],
  ["HTTP_PROXY", "(blank)", "Outbound proxy for live APIs"],
  ["WMS_OVERLAY_URL / _LAYERS / _NAME", "(blank)", "Optional WMS layer shown in the layer switcher"],
], [3000, 2400, 3626]));
C.push(h2("8.4 Operations"));
[
  "Health: GET /api/v1/health (suitable for uptime monitoring); job history: GET /api/v1/ingest/runs.",
  "Logs: `logs\\service.out.log` and `logs\\service.err.log` (rotated at 10 MB).",
  "Upgrade: stop service, `git pull`, `.venv\\Scripts\\pip install -r requirements.txt`, start service.",
  "Tests: `.venv\\Scripts\\python -m pytest -q` (17 automated tests: API, roll-up, connectors with recorded responses, importers, concurrency).",
].forEach((t) => C.push(bullet(t)));

// 9 Security
C.push(h1("9. Security and data governance"));
[
  "Write operations require the X-API-Key header; keys are stored only in `.env`, which is excluded from the repository.",
  "HTTPS through IIS; restrict read access to the intranet or VPN by IIS IP restrictions or firewall where data is not public.",
  "Only aggregate, non-personal indicators are stored; no personal data of farmers or residents is held.",
  "Every value carries its source and fetch time, and every job is logged, giving full lineage for audit.",
  "Third-party terms: Open-Meteo data is CC BY 4.0 (attribution shown); NASA POWER requests acknowledgement; OGD data is under the Government Open Data Licence - India; boundary layers must be used within their licence (Survey of India / state / Bhuvan terms).",
  "Synthetic demonstration data is tagged DEMO and removed with one command before go-live.",
].forEach((t) => C.push(bullet(t)));

// 10 Data loading
C.push(h1("10. Loading production data"));
C.push(table(["Step", "Command", "Source"], [
  ["Hierarchy", "python scripts\\import_lgd.py <lgd.csv>", "LGD > Download Directory > 'Subdistrict, Village, Development Block and GPs Mapping' (CSV, per state); columns are auto-detected"],
  ["Boundaries", "python scripts\\import_boundaries.py <file> --level <level> --code-field <field> [--match code|census|name]", "Licensed GeoJSON/Shapefile in WGS84 (reproject in QGIS if needed)"],
  ["Census", "python scripts\\import_observations.py pca.csv --wide --level village --code-col <col> --match census --parameter population --period 2011 --map total=TOT_P ... --rollup", "Census 2011 Primary Census Abstract"],
  ["Crop / other CSV", "python scripts\\import_observations.py stats.csv --rollup", "Long format: level, code, parameter, metric, period, value[, unit, dimension, source]"],
  ["OGD datasets", "Edit data\\datagov_datasets.json, then POST /api/v1/refresh/datagov", "api.data.gov.in"],
  ["Remove demo", "python scripts\\seed_demo.py --clear", "-"],
], [1500, 4126, 3400]));

// 11 Risks
C.push(h1("11. Risks and mitigations"));
C.push(table(["Risk", "Impact", "Mitigation"], [
  ["Boundary availability or licence at GP/village level", "Lower levels shown as points, not polygons", "Use official state/Bhuvan layers under agreement; portal works with centroids until polygons are available"],
  ["Name mismatches between departments", "Values not attached to units", "LGD codes as key; normalised name matching; unmatched list in run log; alias corrections"],
  ["External API outage or rate limits", "Stale live data", "Caching, retries with back-off, last value shown with timestamp, alternate rainfall source"],
  ["Model-based weather at village scale", "Values approximate local conditions", "Label source on every value; integrate IMD / state AWS stations through the push API for ground truth"],
  ["Growth beyond SQLite capacity", "Slower responses under load", "Switch DATABASE_URL to PostgreSQL; simplification of geometries per level"],
  ["Corporate proxy blocks outbound calls", "No live data", "HTTP_PROXY setting; whitelist the three API hosts"],
], [2600, 2400, 4026]));

// 12 Roadmap
C.push(h1("12. Roadmap"));
[
  "PostGIS spatial indexes and vector tiles for national village-level maps",
  "IMD district rainfall and gridded data, and state AWS/ARG networks through the push API",
  "Bhuvan and state SDI thematic layers (land use, soil, groundwater) as WMS overlays",
  "Satellite indices (NDVI) and crop-condition layers; integration with the Agriculture Decision Support System",
  "Single sign-on (Azure AD / LDAP) and role-based access; per-partner API keys with usage metering",
  "Hindi and regional-language UI using LGD local names; mobile-friendly field view and offline caching",
  "Alerts: threshold rules (heavy rain forecast, dry spell, heat) with SMS/e-mail notification by GP",
].forEach((t) => C.push(bullet(t)));

// ------------------------------------------------------------------ document
const doc = new Document({
  features: { updateFields: true },
  creator: "Bohitesh Misra",
  title: "India GIS Data Portal - Approach and Integration API",
  styles: {
    default: { document: { run: { font: FONT, size: 22 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 32, bold: true, color: ACCENT }, paragraph: { spacing: { before: 360, after: 160 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 26, bold: true, color: "1D2A24" }, paragraph: { spacing: { before: 240, after: 120 }, keepNext: true, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 23, bold: true, color: ACCENT }, paragraph: { spacing: { before: 200, after: 80 }, keepNext: true, outlineLevel: 2 } },
    ],
  },
  numbering: { config: [
    { reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "\u2022", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 270 } } } },
                                     { level: 1, format: LevelFormat.BULLET, text: "\u2013", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 1080, hanging: 270 } } } }] },
    { reference: "steps", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] },
    { reference: "install", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] },
  ] },
  sections: [{
    properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 } } },
    headers: { default: new Header({ children: [new Paragraph({ alignment: AlignmentType.RIGHT, children: [new TextRun({ text: "India GIS Data Portal - Approach and Integration API", size: 16, color: "8A938D" })] })] }) },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: "Page ", size: 16, color: "8A938D" }), new TextRun({ children: [PageNumber.CURRENT], size: 16, color: "8A938D" })] })] }) },
    children: C,
  }],
});
Packer.toBuffer(doc).then((b) => { fs.writeFileSync(process.argv[2], b); console.log("written"); });
