"""Geometry helpers built on shapely (pure-pip, works on Windows without GDAL)."""
from math import cos, radians

from shapely.geometry import Point, mapping, shape
from shapely.geometry.base import BaseGeometry


def geometry_stats(geom: dict | None) -> dict:
    """Centroid, bbox and approximate area (sq km) of a GeoJSON geometry."""
    if not geom:
        return {}
    g = shape(geom)
    if g.is_empty:
        return {}
    c = g.representative_point() if g.geom_type in ("Polygon", "MultiPolygon") else g.centroid
    minx, miny, maxx, maxy = g.bounds
    # equirectangular approximation, good enough for display/density
    km_per_deg_lat = 110.574
    km_per_deg_lon = 111.320 * cos(radians(c.y))
    area = g.area * km_per_deg_lat * km_per_deg_lon
    return {"centroid_lat": round(c.y, 6), "centroid_lon": round(c.x, 6),
            "min_lon": minx, "min_lat": miny, "max_lon": maxx, "max_lat": maxy,
            "area_sq_km": round(area, 3)}


def simplify(geom: dict | None, tolerance: float) -> dict | None:
    if not geom or tolerance <= 0:
        return geom
    g: BaseGeometry = shape(geom).simplify(tolerance, preserve_topology=True)
    return mapping(g)


def contains(geom: dict | None, lat: float, lon: float) -> bool:
    if not geom:
        return False
    return shape(geom).contains(Point(lon, lat))


def tolerance_for_level(level: str) -> float:
    """Default simplification (degrees) per level to keep map payloads small."""
    return {"state": 0.01, "district": 0.004, "block": 0.002, "gp": 0.0008, "village": 0.0}.get(level, 0.0)
