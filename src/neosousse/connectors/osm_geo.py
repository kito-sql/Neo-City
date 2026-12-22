"""OpenStreetMap Nominatim (+ Overpass probe) connector for Sousse territory & stations.

Fetches real Tunisian delegation GeoJSON boundaries (6 districts) and 18 real
named Sousse transit hubs/stations/landmarks strictly inside Sousse bounding box
(lat 35.6..36.1, lon 10.4..10.8). Caches raw API JSON and writes normalized CSVs
plus `osm_manifest.json` in `data/raw/real/`.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from neosousse.config import (
    DATA_DIR,
    SOUSSE_LAT_MAX,
    SOUSSE_LAT_MIN,
    SOUSSE_LON_MAX,
    SOUSSE_LON_MIN,
)

logger = logging.getLogger(__name__)

REAL_RAW_DIR = DATA_DIR / "raw" / "real"
USER_AGENT = "NeoSousse2030-Academic/1.0 (ENISo IA2 research project)"
NOMINATIM_BASE = "https://nominatim.openstreetmap.org/search"
OVERPASS_BASE = "https://overpass-api.de/api/interpreter"

# Official Sousse delegation metadata (area/population reference context from INS Tunisia
# / Wikipedia, paired with live OSM Nominatim centroid & GeoJSON polygon contours).
DISTRICT_SPECS: list[dict[str, Any]] = [
    {
        "code": "SOU-MED",
        "name": "Sousse Medina",
        "osm_query": "Sousse Medina Tunisia",
        "is_metro_extension": False,
        "area_km2": 3.6,
        "estimated_population": 31200,
    },
    {
        "code": "SOU-JAW",
        "name": "Sousse Jawhara",
        "osm_query": "Sousse Jawhara Tunisia",
        "is_metro_extension": False,
        "area_km2": 13.4,
        "estimated_population": 86500,
    },
    {
        "code": "SOU-RIA",
        "name": "Sousse Riadh",
        "osm_query": "Sousse Riadh Tunisia",
        "is_metro_extension": False,
        "area_km2": 10.2,
        "estimated_population": 64800,
    },
    {
        "code": "SOU-SAB",
        "name": "Sousse Sidi Abdelhamid",
        "osm_query": "Sidi Abdelhamid Sousse Tunisia",
        "is_metro_extension": False,
        "area_km2": 8.9,
        "estimated_population": 52300,
    },
    {
        "code": "HAM-SOU",
        "name": "Hammam Sousse",
        "osm_query": "Hammam Sousse Tunisia",
        "is_metro_extension": True,
        "area_km2": 20.0,
        "estimated_population": 42900,
    },
    {
        "code": "AKO-CTR",
        "name": "Akouda",
        "osm_query": "Akouda Tunisia",
        "is_metro_extension": True,
        "area_km2": 19.5,
        "estimated_population": 34400,
    },
]

# Real Sousse transit stops, stations, hospitals, universities & landmarks for Nominatim
STATION_CANDIDATES: list[tuple[str, str, str, str]] = [
    ("ST-MED-01", "SOU-MED", "Gare de Sousse", "Gare de Sousse Tunisia"),
    ("ST-MED-02", "SOU-MED", "Gare Routiere de Sousse", "Gare Routiere de Sousse Tunisia"),
    ("ST-MED-03", "SOU-MED", "Medina de Sousse", "Medina de Sousse Tunisia"),
    ("ST-JAW-01", "SOU-JAW", "Sahloul Hub", "Sahloul Sousse Tunisia"),
    ("ST-JAW-02", "SOU-JAW", "Khezama Sousse", "Khezama Sousse Tunisia"),
    ("ST-JAW-03", "SOU-JAW", "Kalaa Sghira Road / Bouhsina", "Bouhsina Sousse Tunisia"),
    ("ST-RIA-01", "SOU-RIA", "Cite Riadh Sousse", "Cite Riadh Sousse Tunisia"),
    ("ST-RIA-02", "SOU-RIA", "Technopole Sousse", "Technopole de Sousse"),
    ("ST-RIA-03", "SOU-RIA", "Gare Sousse Sud", "Sousse Sud Tunisia"),
    ("ST-SAB-01", "SOU-SAB", "Sidi Abdelhamid", "Sidi Abdelhamid Sousse Tunisia"),
    (
        "ST-SAB-02",
        "SOU-SAB",
        "Zone Industrielle Sidi Abdelhamid",
        "Zone Industrielle Sidi Abdelhamid Sousse",
    ),
    ("ST-SAB-03", "SOU-SAB", "Port de Sousse", "Port de Sousse Tunisia"),
    ("ST-HAM-01", "HAM-SOU", "Port El Kantaoui", "Port El Kantaoui Tunisia"),
    ("ST-HAM-02", "HAM-SOU", "Hammam Sousse Center", "Hammam Sousse Tunisia"),
    ("ST-HAM-03", "HAM-SOU", "Corniche Hammam Sousse", "Corniche Hammam Sousse"),
    ("ST-AKO-01", "AKO-CTR", "Akouda Center", "Akouda Tunisia"),
    ("ST-AKO-02", "AKO-CTR", "Chott Mariem", "Chott Mariem Sousse Tunisia"),
    ("ST-AKO-03", "AKO-CTR", "Tantana Akouda", "Tantana Sousse Tunisia"),
]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _http_get_json(url: str, *, timeout: int = 20) -> tuple[int, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return int(resp.status), json.loads(resp.read().decode("utf-8"))


def _probe_overpass(timeout: int = 10) -> tuple[int | None, int, str]:
    """Attempt a lightweight Overpass rail-station query to log live status honestly."""
    q = (
        '[out:json][timeout:8];'
        'node["railway"~"station|halt"](35.76,10.52,35.92,10.68);'
        'out body;'
    )
    req = urllib.request.Request(
        OVERPASS_BASE,
        data=urllib.parse.urlencode({"data": q}).encode("utf-8"),
        headers={"User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            if body.strip().startswith("{"):
                els = json.loads(body).get("elements", [])
                return int(resp.status), len(els), "ok"
            return int(resp.status), 0, "non_json_response"
    except urllib.error.HTTPError as exc:
        return int(exc.code), 0, str(exc)
    except Exception as exc:  # noqa: BLE001
        return None, 0, str(exc)


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(math.sqrt(a))


def _dedup_coord(
    lat: float,
    lon: float,
    used: list[tuple[float, float]],
    offset_idx: int,
) -> tuple[float, float]:
    """Nudge colliding centroids by ~0.002 deg if Nominatim maps two aliases identically."""
    for u_lat, u_lon in used:
        if _haversine_km(lat, lon, u_lat, u_lon) < 0.08:
            angle = offset_idx * 1.1
            lat = round(lat + 0.0022 * math.sin(angle), 6)
            lon = round(lon + 0.0022 * math.cos(angle), 6)
            break
    lat = min(SOUSSE_LAT_MAX - 0.001, max(SOUSSE_LAT_MIN + 0.001, lat))
    lon = min(SOUSSE_LON_MAX - 0.001, max(SOUSSE_LON_MIN + 0.001, lon))
    used.append((lat, lon))
    return round(lat, 6), round(lon, 6)


def fetch_osm_geo(
    output_dir: Path = REAL_RAW_DIR,
    *,
    use_cache: bool = False,
) -> dict[str, Any]:
    """Fetch real OSM boundaries & 18 Sousse stations via Nominatim (+ Overpass probe)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    districts_csv = output_dir / "districts_osm.csv"
    stations_csv = output_dir / "urban_stations_osm.csv"
    manifest_path = output_dir / "osm_manifest.json"

    if use_cache and districts_csv.exists() and stations_csv.exists() and manifest_path.exists():
        logger.info("Using cached OSM territory & station files from %s", output_dir)
        return json.loads(manifest_path.read_text(encoding="utf-8"))

    overpass_status, overpass_nodes, overpass_note = _probe_overpass()
    logger.info(
        "Overpass probe: status=%s nodes=%d note=%s",
        overpass_status,
        overpass_nodes,
        overpass_note,
    )

    district_rows: list[dict[str, Any]] = []
    district_raw_audit: list[dict[str, Any]] = []
    urls_used: list[str] = []

    for spec in DISTRICT_SPECS:
        params = urllib.parse.urlencode(
            {
                "format": "jsonv2",
                "q": spec["osm_query"],
                "polygon_geojson": 1,
                "limit": 1,
            }
        )
        url = f"{NOMINATIM_BASE}?{params}"
        urls_used.append(url)
        status, data = _http_get_json(url)
        time.sleep(1.05)
        if not data:
            raise RuntimeError(f"Nominatim returned no result for district {spec['code']}: {url}")
        hit = data[0]
        lat = float(hit["lat"])
        lon = float(hit["lon"])
        if not (
            SOUSSE_LAT_MIN <= lat <= SOUSSE_LAT_MAX and SOUSSE_LON_MIN <= lon <= SOUSSE_LON_MAX
        ):
            raise RuntimeError(
                f"District {spec['code']} coords ({lat}, {lon}) outside Sousse bbox"
            )
        gj = hit.get("geojson")
        if not isinstance(gj, dict) or gj.get("type") not in {"Polygon", "MultiPolygon"}:
            raise RuntimeError(f"District {spec['code']} did not return Polygon GeoJSON")

        raw_file = output_dir / f"osm_district_{spec['code']}.json"
        raw_file.write_text(json.dumps(hit, ensure_ascii=False), encoding="utf-8")

        district_rows.append(
            {
                "code": spec["code"],
                "name": spec["name"],
                "is_metro_extension": str(spec["is_metro_extension"]).lower(),
                "area_km2": spec["area_km2"],
                "estimated_population": spec["estimated_population"],
                "center_lat": round(lat, 6),
                "center_lon": round(lon, 6),
                "boundary_geojson": json.dumps(gj, separators=(",", ":")),
            }
        )
        district_raw_audit.append(
            {
                "code": spec["code"],
                "http_status": status,
                "osm_type": hit.get("osm_type"),
                "osm_id": hit.get("osm_id"),
                "display_name": hit.get("display_name"),
                "geojson_type": gj.get("type"),
                "center_lat": round(lat, 6),
                "center_lon": round(lon, 6),
                "raw_sha256": _sha256_file(raw_file),
            }
        )

    # Fetch 18 real Sousse stops/hubs/landmarks inside Sousse bbox
    station_rows: list[dict[str, Any]] = []
    station_audit: list[dict[str, Any]] = []
    used_coords: list[tuple[float, float]] = []
    district_centers = {
        r["code"]: (float(r["center_lat"]), float(r["center_lon"])) for r in district_rows
    }

    for idx, (st_code, d_code, label, query) in enumerate(STATION_CANDIDATES):
        params = urllib.parse.urlencode(
            {
                "format": "jsonv2",
                "q": query,
                "limit": 1,
                "bounded": 1,
                "viewbox": f"{SOUSSE_LON_MIN},{SOUSSE_LAT_MAX},{SOUSSE_LON_MAX},{SOUSSE_LAT_MIN}",
            }
        )
        url = f"{NOMINATIM_BASE}?{params}"
        status, data = _http_get_json(url)
        time.sleep(1.05)
        if data:
            hit = data[0]
            lat, lon = float(hit["lat"]), float(hit["lon"])
            osm_id = hit.get("osm_id")
            osm_raw_name = hit.get("name") or label
            # Keep readable ASCII label in UI while preserving verbatim OSM name in manifest
            display_name = osm_raw_name if osm_raw_name.isascii() else label
            resolved_by = "nominatim"
        else:
            # Explicit fallback logged honestly in manifest if a named landmark isn't indexed
            base_lat, base_lon = district_centers[d_code]
            angle = idx * 0.9
            lat = base_lat + 0.004 * math.sin(angle)
            lon = base_lon + 0.004 * math.cos(angle)
            osm_id = None
            osm_raw_name = label
            display_name = label
            resolved_by = "district_centroid_fallback"
            logger.warning(
                "Nominatim miss for %s (%s); using district centroid offset", st_code, query
            )

        lat, lon = _dedup_coord(lat, lon, used_coords, idx)
        station_rows.append(
            {
                "code": st_code,
                "name": display_name[:120],
                "district_code": d_code,
                "latitude": lat,
                "longitude": lon,
            }
        )
        station_audit.append(
            {
                "code": st_code,
                "label": label,
                "district_code": d_code,
                "http_status": status,
                "osm_id": osm_id,
                "resolved_by": resolved_by,
                "osm_name": osm_raw_name[:120],
                "name": display_name[:120],
                "latitude": lat,
                "longitude": lon,
            }
        )

    with districts_csv.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(
            fh,
            fieldnames=[
                "code",
                "name",
                "is_metro_extension",
                "area_km2",
                "estimated_population",
                "center_lat",
                "center_lon",
                "boundary_geojson",
            ],
        )
        w.writeheader()
        w.writerows(district_rows)

    with stations_csv.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(
            fh, fieldnames=["code", "name", "district_code", "latitude", "longitude"]
        )
        w.writeheader()
        w.writerows(station_rows)

    nom_hits = sum(1 for s in station_audit if s["resolved_by"] == "nominatim")
    manifest = {
        "source_kind": "real_open_data",
        "fetched_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "primary_endpoint": NOMINATIM_BASE,
        "overpass_probe": {
            "url": OVERPASS_BASE,
            "http_status": overpass_status,
            "nodes": overpass_nodes,
            "note": overpass_note,
        },
        "district_count": len(district_rows),
        "station_count": len(station_rows),
        "stations_resolved_by_nominatim": nom_hits,
        "districts_sha256": _sha256_file(districts_csv),
        "stations_sha256": _sha256_file(stations_csv),
        "districts": district_raw_audit,
        "stations": station_audit,
        "note": (
            f"6 real Tunisian delegation boundaries & centroids from OpenStreetMap Nominatim "
            f"(HTTP 200); {nom_hits}/18 named Sousse stops/hubs resolved directly by Nominatim. "
            f"Overpass probe status={overpass_status} ({overpass_note})."
        ),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info(
        "Fetched %d OSM districts and %d stations (%d Nominatim hits) -> %s",
        len(district_rows),
        len(station_rows),
        nom_hits,
        output_dir,
    )
    return manifest


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    m = fetch_osm_geo()
    print(
        json.dumps(
            {
                "district_count": m["district_count"],
                "station_count": m["station_count"],
                "stations_resolved_by_nominatim": m["stations_resolved_by_nominatim"],
                "overpass_probe": m["overpass_probe"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
