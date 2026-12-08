# India GIS Data Portal

A web GIS portal for exploring **crop, rainfall, weather and population** data across India's
administrative hierarchy — **State → District → Block → Gram Panchayat → Village** — with
live data pulled automatically from public APIs. Built in Python (FastAPI) with a Leaflet map
client, designed for **Windows** deployment (runs as a Windows service; optional IIS front end).

Full design, data sources and API reference: [`docs/India_GIS_Portal_Approach_and_API.docx`](docs/India_GIS_Portal_Approach_and_API.docx).
Interactive API documentation is served by the app at `http://<server>:8080/docs`.

## Features
- Choropleth map at any level, drilling down by click, dropdown, breadcrumb or search (name / LGD code)
- Parameters: population (Census), crop area/production/yield by crop and season, rainfall
  (daily, 30-day, annual, normal, departure), live weather and 7-day forecast
- Live data: Open-Meteo (weather, forecast, past rainfall), NASA POWER (satellite rainfall),
  data.gov.in OGD datasets (crop, rainfall, census) — scheduled refresh plus on-demand fetch with caching
- Automatic roll-up of village values to GP, block, district and state
- Ranking table, CSV export, reverse lookup of a lat/lon to its village
- REST API for integration: read endpoints for other systems, keyed push endpoints for partners
- Importers for LGD directory CSVs, boundary GeoJSON/Shapefiles and bulk indicator CSVs

## Quick start (Windows)
```bat
git clone https://github.com/bohiteshmisra/India_GIS.git
cd India_GIS
windows\install.bat --demo      REM venv + dependencies + database + demo data
windows\run.bat                 REM http://localhost:8080
```
Run as a service (elevated PowerShell): `.\windows\install_service.ps1 -OpenFirewall`

> The `--demo` data is **synthetic** (rectangular placeholder boundaries, random values, source
> `DEMO`). Live weather/rainfall for it is real because it uses real coordinates. Remove it with
> `python scripts\seed_demo.py --clear` before loading production data.

## Loading real data
```bat
.venv\Scripts\activate
REM 1. Admin hierarchy + LGD codes (lgdirectory.gov.in > Download Directory, CSV)
python scripts\import_lgd.py lgd_up_village_gp_block_mapping.csv
REM 2. Boundaries (WGS84 GeoJSON or Shapefile, one level at a time)
python scripts\import_boundaries.py districts.shp --level district --code-field LGD_CODE
python scripts\import_boundaries.py villages.geojson --level village --code-field lgd_code
REM 3. Indicators (Census PCA, crop statistics ...) then roll up
python scripts\import_observations.py census_pca_villages.csv --wide --level village --code-col town_village_code ^
   --match census --parameter population --period 2011 --map total=TOT_P male=TOT_M female=TOT_F households=No_HH --rollup
REM 4. data.gov.in: set DATAGOV_API_KEY in .env, map resource IDs in data\datagov_datasets.json
curl -X POST -H "X-API-Key: <ADMIN_API_KEY>" http://localhost:8080/api/v1/refresh/datagov
```

## Configuration
Copy `.env.example` to `.env` (the installer does this). Key settings: `ADMIN_API_KEY`,
`DATAGOV_API_KEY`, `DATABASE_URL` (SQLite default; PostgreSQL supported), refresh intervals,
`SCHEDULED_LEVELS`, `HTTP_PROXY` for corporate networks, optional `WMS_OVERLAY_*` layer.

## API at a glance
| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/meta` | Levels, parameters, metrics, sources |
| GET | `/api/v1/units?level=&parent_id=&q=` | List / search admin units |
| GET | `/api/v1/units/{id}` · `/units/by-code/{level}/{code}` | Unit detail + breadcrumb |
| GET | `/api/v1/geojson?level=&parent_id=&parameter=&metric=` | Map layer with values |
| GET | `/api/v1/data/{id}/summary` · `/data/{id}/timeseries` | Indicators for a unit |
| GET | `/api/v1/compare` · `/api/v1/export.csv` | Ranked table / CSV |
| GET | `/api/v1/live/weather/{id}` · `/live/rainfall/{id}` | Live weather, forecast, rainfall |
| GET | `/api/v1/locate?lat=&lon=` | Point → State…Village |
| POST | `/api/v1/ingest/units` · `/ingest/observations` | Push data (X-API-Key) |
| POST | `/api/v1/refresh/{weather\|rainfall\|datagov\|rollup}` | Run a job now (X-API-Key) |

## Project layout
```
app/            FastAPI app: config, models, API routes, connectors, services (live jobs, scheduler)
static/         Map client (HTML/CSS/JS) + vendored Leaflet and Chart.js (works offline on intranets)
scripts/        seed_demo, import_lgd, import_boundaries, import_observations
data/           datagov_datasets.json (dataset mapping), SQLite database
windows/        install.bat, run.bat, install_service.ps1, uninstall_service.ps1, web.config (IIS), backup_db.bat
tests/          pytest suite (python -m pytest)
docs/           Approach and integration API document (Word)
```

## Tests
```bat
.venv\Scripts\python -m pytest -q
```

## Data sources and licences
Open-Meteo (CC BY 4.0), NASA POWER (public, acknowledgement requested), OGD Platform India
(Government Open Data Licence – India), LGD (Ministry of Panchayati Raj), Census of India.
Boundary data must come from a source you are licensed to use (Survey of India, state GIS
cells, Bhuvan, or open community datasets); check terms before publishing maps.
