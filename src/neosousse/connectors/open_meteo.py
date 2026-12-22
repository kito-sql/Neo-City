"""Open-Meteo Copernicus CAMS Air Quality & Weather/Solar connector (Tier 1).

1. Air Quality API (`source_kind='modeled_cams'`):
   Fetches real hourly Copernicus CAMS modeled concentrations (`pm10`, `pm2_5`,
   `nitrogen_dioxide`, `ozone`, `carbon_monoxide`, `european_aqi`) for all 6
   Sousse district centroids (`past_days=90`, `timezone=UTC`, filtered `ts <= now`).
   Converts CO from API unit `ug/m3` to DB unit `mg/m3` (`/ 1000.0`). Zero fake
   stuck sensors or synthetic perturbations are injected.

2. Weather / Solar API (`source_kind='hybrid_proxy'`):
   Fetches real hourly `shortwave_radiation` (`W/m2`), `is_day`, `cloud_cover` (`%`),
   and `temperature_2m` (`C`) and derives `lighting` sensor proxy metrics:
     - `illuminance_lux = round(shortwave_radiation * 100.0, 1)` (~100 lm/W daylight)
     - `consumption_w = round(180*(1 - is_day) + 6*is_day + 0.3*cloud_cover*is_day, 1)`
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from neosousse.config import DATA_DIR

logger = logging.getLogger(__name__)

REAL_RAW_DIR = DATA_DIR / "raw" / "real"
USER_AGENT = "NeoSousse2030-Academic/1.0 (ENISo IA2 research project)"
AQ_ENDPOINT = "https://air-quality-api.open-meteo.com/v1/air-quality"
WX_ENDPOINT = "https://api.open-meteo.com/v1/forecast"

AQ_METRIC_MAP: list[tuple[str, str, float]] = [
    ("pm2_5", "pm25", 1.0),
    ("pm10", "pm10", 1.0),
    ("nitrogen_dioxide", "no2", 1.0),
    ("ozone", "o3", 1.0),
    ("carbon_monoxide", "co", 0.001),  # Open-Meteo ug/m3 -> DB mg/m3
    ("european_aqi", "aqi", 1.0),
]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _http_get_json(url: str, *, timeout: int = 30) -> tuple[int, dict[str, Any]]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return int(resp.status), json.loads(resp.read().decode("utf-8"))


def _load_district_centroids(districts_csv: Path) -> list[dict[str, Any]]:
    with districts_csv.open("r", encoding="utf-8", newline="") as fh:
        return [
            {
                "code": r["code"].strip(),
                "name": r["name"].strip(),
                "lat": float(r["center_lat"]),
                "lon": float(r["center_lon"]),
            }
            for r in csv.DictReader(fh)
        ]


def fetch_open_meteo_all(
    output_dir: Path = REAL_RAW_DIR,
    *,
    districts_csv: Path | None = None,
    past_days: int = 90,
    use_cache: bool = False,
) -> dict[str, Any]:
    """Fetch real Open-Meteo CAMS air-quality and solar/weather time series."""
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "open_meteo_manifest.json"
    aq_jsonl = output_dir / "cams_air_quality_by_district.jsonl"
    wx_jsonl = output_dir / "open_meteo_lighting_proxy_by_district.jsonl"

    if use_cache and manifest_path.exists() and aq_jsonl.exists() and wx_jsonl.exists():
        logger.info("Using cached Open-Meteo CAMS & Weather files from %s", output_dir)
        return json.loads(manifest_path.read_text(encoding="utf-8"))

    d_csv = districts_csv or (output_dir / "districts_osm.csv")
    if not d_csv.exists():
        raise FileNotFoundError(
            f"District centroids CSV missing: {d_csv}. Run osm_geo connector first."
        )
    centroids = _load_district_centroids(d_csv)
    now_utc = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)

    aq_audit: list[dict[str, Any]] = []
    wx_audit: list[dict[str, Any]] = []
    aq_rows = 0
    wx_rows = 0
    min_ts: str | None = None
    max_ts: str | None = None
    distinct_pm25_signatures: set[str] = set()

    with (
        aq_jsonl.open("w", encoding="utf-8", newline="\n") as aq_fh,
        wx_jsonl.open("w", encoding="utf-8", newline="\n") as wx_fh,
    ):
        for d in centroids:
            d_code = d["code"]
            lat, lon = d["lat"], d["lon"]

            # 1) Copernicus CAMS Air Quality API (modeled_cams)
            aq_url = (
                f"{AQ_ENDPOINT}?latitude={lat:.6f}&longitude={lon:.6f}"
                "&hourly=pm10,pm2_5,nitrogen_dioxide,ozone,carbon_monoxide,european_aqi"
                f"&past_days={past_days}&forecast_days=1&timezone=UTC"
            )
            aq_status, aq_json = _http_get_json(aq_url)
            raw_aq_path = output_dir / f"open_meteo_aq_{d_code}.json"
            raw_aq_path.write_text(json.dumps(aq_json), encoding="utf-8")

            hourly = aq_json.get("hourly", {})
            times = hourly.get("time", [])
            pm_sig = hashlib.sha256(json.dumps(hourly.get("pm2_5", [])[-72:]).encode()).hexdigest()
            distinct_pm25_signatures.add(pm_sig[:12])

            d_aq_rows = 0
            for idx, t_str in enumerate(times):
                dt = datetime.fromisoformat(t_str).replace(tzinfo=UTC)
                if dt > now_utc:
                    continue
                ts_iso = dt.isoformat().replace("+00:00", "Z")
                if min_ts is None or ts_iso < min_ts:
                    min_ts = ts_iso
                if max_ts is None or ts_iso > max_ts:
                    max_ts = ts_iso
                for api_key, db_code, scale in AQ_METRIC_MAP:
                    series = hourly.get(api_key, [])
                    val = series[idx] if idx < len(series) else None
                    if val is None:
                        continue
                    rec = {
                        "district_code": d_code,
                        "ts": ts_iso,
                        "metric_code": db_code,
                        "value": round(float(val) * scale, 4),
                        "data_quality": "valid",
                    }
                    aq_fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
                    aq_rows += 1
                    d_aq_rows += 1

            aq_audit.append(
                {
                    "district_code": d_code,
                    "requested_lat": lat,
                    "requested_lon": lon,
                    "grid_lat": aq_json.get("latitude"),
                    "grid_lon": aq_json.get("longitude"),
                    "http_status": aq_status,
                    "url": aq_url,
                    "raw_sha256": _sha256_file(raw_aq_path),
                    "rows": d_aq_rows,
                }
            )

            # 2) Open-Meteo Weather / Solar API -> lighting proxy (hybrid_proxy)
            wx_url = (
                f"{WX_ENDPOINT}?latitude={lat:.6f}&longitude={lon:.6f}"
                "&hourly=temperature_2m,shortwave_radiation,is_day,cloud_cover"
                f"&past_days={past_days}&forecast_days=1&timezone=UTC"
            )
            wx_status, wx_json = _http_get_json(wx_url)
            raw_wx_path = output_dir / f"open_meteo_wx_{d_code}.json"
            raw_wx_path.write_text(json.dumps(wx_json), encoding="utf-8")

            wh = wx_json.get("hourly", {})
            w_times = wh.get("time", [])
            d_wx_rows = 0
            for idx, t_str in enumerate(w_times):
                dt = datetime.fromisoformat(t_str).replace(tzinfo=UTC)
                if dt > now_utc:
                    continue
                ts_iso = dt.isoformat().replace("+00:00", "Z")
                rad = wh.get("shortwave_radiation", [])[idx]
                is_day = wh.get("is_day", [])[idx]
                cloud = wh.get("cloud_cover", [])[idx]
                if rad is not None:
                    lux = min(100000.0, max(0.0, round(float(rad) * 100.0, 1)))
                    wx_fh.write(
                        json.dumps(
                            {
                                "district_code": d_code,
                                "ts": ts_iso,
                                "metric_code": "illuminance_lux",
                                "value": lux,
                                "data_quality": "estimated",
                            },
                            separators=(",", ":"),
                        )
                        + "\n"
                    )
                    wx_rows += 1
                    d_wx_rows += 1
                if is_day is not None and cloud is not None:
                    watt = round(
                        180.0 * (1.0 - float(is_day))
                        + 6.0 * float(is_day)
                        + 0.3 * float(cloud) * float(is_day),
                        1,
                    )
                    wx_fh.write(
                        json.dumps(
                            {
                                "district_code": d_code,
                                "ts": ts_iso,
                                "metric_code": "consumption_w",
                                "value": watt,
                                "data_quality": "estimated",
                            },
                            separators=(",", ":"),
                        )
                        + "\n"
                    )
                    wx_rows += 1
                    d_wx_rows += 1

            wx_audit.append(
                {
                    "district_code": d_code,
                    "requested_lat": lat,
                    "requested_lon": lon,
                    "grid_lat": wx_json.get("latitude"),
                    "grid_lon": wx_json.get("longitude"),
                    "http_status": wx_status,
                    "url": wx_url,
                    "raw_sha256": _sha256_file(raw_wx_path),
                    "rows": d_wx_rows,
                }
            )

    manifest = {
        "fetched_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "past_days": past_days,
        "time_range_utc": {"start": min_ts, "end": max_ts},
        "air_quality": {
            "source_kind": "modeled_cams",
            "endpoint": AQ_ENDPOINT,
            "total_rows": aq_rows,
            "distinct_pm25_grid_signatures": len(distinct_pm25_signatures),
            "jsonl_sha256": _sha256_file(aq_jsonl),
            "districts": aq_audit,
            "note": (
                "Unmodified Copernicus CAMS hourly atmospheric model data via Open-Meteo "
                "(~11-40 km spatial grid resolution, NOT street-level ground sensors). "
                "CO converted from ug/m3 to mg/m3 (/ 1000). No synthetic stuck sensors "
                "or traffic-lag distortion injected."
            ),
        },
        "lighting_proxy": {
            "source_kind": "hybrid_proxy",
            "endpoint": WX_ENDPOINT,
            "total_rows": wx_rows,
            "jsonl_sha256": _sha256_file(wx_jsonl),
            "districts": wx_audit,
            "formula": (
                "illuminance_lux = shortwave_radiation_W_m2 * 100.0; "
                "consumption_w = 180*(1-is_day) + 6*is_day + 0.3*cloud_cover*is_day"
            ),
            "note": (
                "Derived streetlight proxy from real Open-Meteo hourly solar irradiance, "
                "daylight flag, and cloud cover. Tagged data_quality='estimated'."
            ),
        },
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    logger.info(
        "Fetched Open-Meteo CAMS (%d rows, %d distinct PM2.5 cells) + lighting proxy (%d rows)",
        aq_rows,
        len(distinct_pm25_signatures),
        wx_rows,
    )
    return manifest


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    m = fetch_open_meteo_all()
    print(
        json.dumps(
            {
                "time_range_utc": m["time_range_utc"],
                "aq_total_rows": m["air_quality"]["total_rows"],
                "distinct_pm25_grid_signatures": m["air_quality"]["distinct_pm25_grid_signatures"],
                "lighting_proxy_rows": m["lighting_proxy"]["total_rows"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
