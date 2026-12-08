"""Catalogue of parameters and metrics shown in the portal.

`agg` tells the roll-up job how to derive a parent value from its children
(sum for counts/volumes, mean for intensities, none when it must not be derived).
`live` marks metrics refreshed automatically from live APIs.
"""

PARAMETERS: dict[str, dict] = {
    "population": {
        "label": "Population (Census)",
        "metrics": {
            "total": {"label": "Total population", "unit": "persons", "agg": "sum"},
            "male": {"label": "Male", "unit": "persons", "agg": "sum"},
            "female": {"label": "Female", "unit": "persons", "agg": "sum"},
            "households": {"label": "Households", "unit": "count", "agg": "sum"},
            "sc": {"label": "Scheduled Castes", "unit": "persons", "agg": "sum"},
            "st": {"label": "Scheduled Tribes", "unit": "persons", "agg": "sum"},
            "literates": {"label": "Literates", "unit": "persons", "agg": "sum"},
            "literacy_rate": {"label": "Literacy rate", "unit": "%", "agg": "none"},
            "sex_ratio": {"label": "Sex ratio (F per 1000 M)", "unit": "ratio", "agg": "none"},
            "density": {"label": "Density", "unit": "per sq km", "agg": "none"},
        },
    },
    "crop": {
        "label": "Crop production",
        "dimension_label": "Crop | Season",
        "metrics": {
            "area_ha": {"label": "Area", "unit": "ha", "agg": "sum"},
            "production_tonnes": {"label": "Production", "unit": "tonnes", "agg": "sum"},
            "yield_t_ha": {"label": "Yield", "unit": "t/ha", "agg": "none"},
        },
    },
    "rainfall": {
        "label": "Rainfall",
        "metrics": {
            "last_30d_mm": {"label": "Rainfall, last 30 days", "unit": "mm", "agg": "mean", "live": True},
            "daily_mm": {"label": "Daily rainfall", "unit": "mm", "agg": "mean", "live": True},
            "monthly_mm": {"label": "Monthly rainfall", "unit": "mm", "agg": "mean"},
            "annual_mm": {"label": "Annual rainfall", "unit": "mm", "agg": "mean"},
            "normal_mm": {"label": "Normal (LPA) rainfall", "unit": "mm", "agg": "mean"},
            "departure_pct": {"label": "Departure from normal", "unit": "%", "agg": "none"},
        },
    },
    "weather": {
        "label": "Weather (live)",
        "metrics": {
            "temp_c": {"label": "Temperature", "unit": "°C", "agg": "mean", "live": True},
            "humidity_pct": {"label": "Relative humidity", "unit": "%", "agg": "mean", "live": True},
            "wind_kmh": {"label": "Wind speed", "unit": "km/h", "agg": "mean", "live": True},
            "precip_mm": {"label": "Precipitation (now)", "unit": "mm", "agg": "mean", "live": True},
            "forecast_tmax_c": {"label": "Forecast max temp", "unit": "°C", "agg": "mean", "live": True},
            "forecast_tmin_c": {"label": "Forecast min temp", "unit": "°C", "agg": "mean", "live": True},
            "forecast_precip_mm": {"label": "Forecast rain", "unit": "mm", "agg": "mean", "live": True},
            "forecast_precip_prob": {"label": "Forecast rain probability", "unit": "%", "agg": "mean", "live": True},
        },
    },
}

SOURCES = {
    "LGD": "Local Government Directory, MoPR (lgdirectory.gov.in) - admin hierarchy & codes",
    "OPEN_METEO": "Open-Meteo forecast API - live weather, 7-day forecast, past rainfall",
    "NASA_POWER": "NASA POWER daily API (AG community) - satellite rainfall/temperature",
    "DATAGOV": "OGD Platform India (api.data.gov.in) - crop, rainfall, census datasets",
    "CENSUS_2011": "Census of India 2011 - PCA / village directory (CSV import)",
    "IMPORT": "Bulk file import (CSV / GeoJSON / Shapefile)",
    "PUSH": "Pushed by an external system via POST /api/v1/ingest/observations",
    "ROLLUP": "Derived by aggregating child units",
    "DEMO": "Synthetic demonstration data - replace before production use",
}


def metric_meta(parameter: str, metric: str) -> dict:
    return PARAMETERS.get(parameter, {}).get("metrics", {}).get(metric, {})
