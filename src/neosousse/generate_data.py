"""Deterministic synthetic Bronze data generator for Neo-Sousse 2030.

Generates 100% synthetic urban IoT, maintenance, citizen engagement, and
autonomous fleet datasets anchored dynamically near the execution date
(`Africa/Tunis`), plus ~2% realistic dirty rows to exercise ETL quarantine.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import math
import random
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from neosousse.config import (
    DEFAULT_SEED,
    RAW_DATA_DIR,
    SOUSSE_LAT_MAX,
    SOUSSE_LAT_MIN,
    SOUSSE_LON_MAX,
    SOUSSE_LON_MIN,
    TUNIS_TZ,
)

logger = logging.getLogger(__name__)

NAMESPACE = uuid.UUID("a3f07c2e-5b11-4f88-9d2a-202620270001")

# --- Reference definitions ---

DISTRICTS: list[dict[str, Any]] = [
    {
        "code": "SOU-MED",
        "name": "Sousse Medina",
        "is_metro_extension": False,
        "area_km2": 3.6,
        "estimated_population": 31200,
        "center_lat": 35.8256,
        "center_lon": 10.6369,
        "bbox": (35.817, 35.834, 10.627, 10.648),
        "pm_base": 21.0,
        "no2_base": 29.0,
        "traffic_scale": 1.18,
        "energy_scale": 1.05,
        "waste_scale": 1.12,
        "uptime_target": 0.96,
    },
    {
        "code": "SOU-JAW",
        "name": "Sousse Jawhara",
        "is_metro_extension": False,
        "area_km2": 13.4,
        "estimated_population": 86500,
        "center_lat": 35.8390,
        "center_lon": 10.6140,
        "bbox": (35.828, 35.850, 10.598, 10.631),
        "pm_base": 18.0,
        "no2_base": 25.0,
        "traffic_scale": 1.10,
        "energy_scale": 1.12,
        "waste_scale": 1.10,
        "uptime_target": 0.94,
    },
    {
        "code": "SOU-RIA",
        "name": "Sousse Riadh",
        "is_metro_extension": False,
        "area_km2": 10.2,
        "estimated_population": 64800,
        "center_lat": 35.8045,
        "center_lon": 10.5960,
        "bbox": (35.792, 35.817, 10.580, 10.614),
        "pm_base": 16.5,
        "no2_base": 22.0,
        "traffic_scale": 0.95,
        "energy_scale": 1.24,
        "waste_scale": 1.22,
        "uptime_target": 0.92,
    },
    {
        "code": "SOU-SAB",
        "name": "Sousse Sidi Abdelhamid",
        "is_metro_extension": False,
        "area_km2": 8.9,
        "estimated_population": 52300,
        "center_lat": 35.7920,
        "center_lon": 10.6360,
        "bbox": (35.778, 35.806, 10.620, 10.654),
        "pm_base": 33.5,  # Industrial zone higher baseline PM2.5/NO2
        "no2_base": 43.0,
        "traffic_scale": 1.25,
        "energy_scale": 1.35,
        "waste_scale": 1.05,
        "uptime_target": 0.89,
    },
    {
        "code": "HAM-SOU",
        "name": "Hammam Sousse",
        "is_metro_extension": True,
        "area_km2": 20.0,
        "estimated_population": 42900,
        "center_lat": 35.8608,
        "center_lon": 10.6030,
        "bbox": (35.849, 35.875, 10.585, 10.624),
        "pm_base": 13.5,
        "no2_base": 17.5,
        "traffic_scale": 0.92,
        "energy_scale": 0.96,
        "waste_scale": 0.94,
        "uptime_target": 0.97,
    },
    {
        "code": "AKO-CTR",
        "name": "Akouda",
        "is_metro_extension": True,
        "area_km2": 19.5,
        "estimated_population": 34400,
        "center_lat": 35.8710,
        "center_lon": 10.5690,
        "bbox": (35.858, 35.886, 10.548, 10.586),
        "pm_base": 11.2,
        "no2_base": 14.0,
        "traffic_scale": 0.78,
        "energy_scale": 0.85,
        "waste_scale": 0.86,
        "uptime_target": 0.98,
    },
]

STATION_NAMES_BY_DISTRICT: dict[str, list[tuple[str, str, float, float]]] = {
    "SOU-MED": [
        ("ST-MED-01", "Bab Bhar Central Hub", 35.8258, 10.6401),
        ("ST-MED-02", "Boujaafar Corniche", 35.8308, 10.6414),
        ("ST-MED-03", "Port de Sousse Gate", 35.8206, 10.6442),
    ],
    "SOU-JAW": [
        ("ST-JAW-01", "Khezama East Station", 35.8442, 10.6198),
        ("ST-JAW-02", "Sahloul Hospital Hub", 35.8364, 10.6025),
        ("ST-JAW-03", "Avenue Yasser Arafat", 35.8401, 10.6147),
    ],
    "SOU-RIA": [
        ("ST-RIA-01", "Cite Riadh Plaza", 35.8049, 10.5948),
        ("ST-RIA-02", "Enfidha Road Interchange", 35.7985, 10.5872),
        ("ST-RIA-03", "Oued Blibane Park", 35.8112, 10.6061),
    ],
    "SOU-SAB": [
        ("ST-SAB-01", "Industrial Zone North", 35.8002, 10.6318),
        ("ST-SAB-02", "Sidi Abdelhamid Rail", 35.7915, 10.6376),
        ("ST-SAB-03", "Coastal Industrial Pier", 35.7848, 10.6462),
    ],
    "HAM-SOU": [
        ("ST-HAM-01", "El Kantaoui Marina", 35.8704, 10.5992),
        ("ST-HAM-02", "Hammam Sousse Center", 35.8595, 10.6028),
        ("ST-HAM-03", "University Campus Hub", 35.8531, 10.6164),
    ],
    "AKO-CTR": [
        ("ST-AKO-01", "Akouda Municipal Square", 35.8716, 10.5695),
        ("ST-AKO-02", "Chott Mariem Approach", 35.8812, 10.5568),
        ("ST-AKO-03", "Akouda West Eco-Park", 35.8624, 10.5594),
    ],
}

SENSOR_TYPES: list[dict[str, str]] = [
    {
        "code": "air_quality",
        "label": "Air Quality Station",
        "description": (
            "Multi-pollutant urban atmospheric analyzer (PM2.5, PM10, NO2, O3, CO, AQI)."
        ),
    },
    {
        "code": "traffic",
        "label": "Traffic Loop & Radar",
        "description": (
            "Inductive and radar traffic counter measuring flow, speed, and lane occupancy."
        ),
    },
    {
        "code": "energy",
        "label": "Smart Grid Meter",
        "description": "Municipal building and feeder electrical load and energy meter.",
    },
    {
        "code": "waste",
        "label": "Smart Waste Bin Sensor",
        "description": (
            "Ultrasonic fill-level and internal temperature monitor for urban waste containers."
        ),
    },
    {
        "code": "lighting",
        "label": "Smart Streetlight Node",
        "description": "Adaptive LED streetlight photometric and power-consumption controller.",
    },
]

METRIC_TYPES: list[dict[str, Any]] = [
    {
        "sensor_type_code": "air_quality",
        "code": "pm25",
        "label": "PM2.5 Concentration",
        "unit": "ug/m3",
        "min": 0.0,
        "max": 500.0,
        "warn": 15.0,
        "crit": 35.0,
    },
    {
        "sensor_type_code": "air_quality",
        "code": "pm10",
        "label": "PM10 Concentration",
        "unit": "ug/m3",
        "min": 0.0,
        "max": 1000.0,
        "warn": 45.0,
        "crit": 75.0,
    },
    {
        "sensor_type_code": "air_quality",
        "code": "no2",
        "label": "Nitrogen Dioxide (NO2)",
        "unit": "ug/m3",
        "min": 0.0,
        "max": 400.0,
        "warn": 25.0,
        "crit": 60.0,
    },
    {
        "sensor_type_code": "air_quality",
        "code": "o3",
        "label": "Ozone (O3)",
        "unit": "ug/m3",
        "min": 0.0,
        "max": 400.0,
        "warn": 100.0,
        "crit": 160.0,
    },
    {
        "sensor_type_code": "air_quality",
        "code": "co",
        "label": "Carbon Monoxide (CO)",
        "unit": "mg/m3",
        "min": 0.0,
        "max": 50.0,
        "warn": 4.0,
        "crit": 10.0,
    },
    {
        "sensor_type_code": "air_quality",
        "code": "aqi",
        "label": "Air Quality Index (AQI)",
        "unit": "index",
        "min": 0.0,
        "max": 500.0,
        "warn": 100.0,
        "crit": 150.0,
    },
    {
        "sensor_type_code": "traffic",
        "code": "vehicle_flow_h",
        "label": "Hourly Vehicle Flow",
        "unit": "veh/h",
        "min": 0.0,
        "max": 6000.0,
        "warn": 1800.0,
        "crit": 2600.0,
    },
    {
        "sensor_type_code": "traffic",
        "code": "avg_speed_kmh",
        "label": "Average Traffic Speed",
        "unit": "km/h",
        "min": 0.0,
        "max": 130.0,
        "warn": None,
        "crit": None,
    },
    {
        "sensor_type_code": "traffic",
        "code": "occupancy_pct",
        "label": "Lane Occupancy Rate",
        "unit": "%",
        "min": 0.0,
        "max": 100.0,
        "warn": 70.0,
        "crit": 88.0,
    },
    {
        "sensor_type_code": "energy",
        "code": "power_kw",
        "label": "Active Power Load",
        "unit": "kW",
        "min": 0.0,
        "max": 5000.0,
        "warn": 850.0,
        "crit": 1200.0,
    },
    {
        "sensor_type_code": "energy",
        "code": "energy_kwh",
        "label": "Cumulative Interval Energy",
        "unit": "kWh",
        "min": 0.0,
        "max": 10000.0,
        "warn": 1500.0,
        "crit": 2200.0,
    },
    {
        "sensor_type_code": "waste",
        "code": "fill_level_pct",
        "label": "Container Fill Level",
        "unit": "%",
        "min": 0.0,
        "max": 100.0,
        "warn": 75.0,
        "crit": 90.0,
    },
    {
        "sensor_type_code": "waste",
        "code": "bin_temp_c",
        "label": "Container Internal Temp",
        "unit": "C",
        "min": -10.0,
        "max": 80.0,
        "warn": 38.0,
        "crit": 48.0,
    },
    {
        "sensor_type_code": "lighting",
        "code": "illuminance_lux",
        "label": "Ambient Illuminance",
        "unit": "lux",
        "min": 0.0,
        "max": 100000.0,
        "warn": None,
        "crit": None,
    },
    {
        "sensor_type_code": "lighting",
        "code": "consumption_w",
        "label": "Luminaire Power Draw",
        "unit": "W",
        "min": 0.0,
        "max": 2000.0,
        "warn": 350.0,
        "crit": 500.0,
    },
]

OWNERS: list[dict[str, str]] = [
    {
        "owner_type": "municipality",
        "name": "Municipality of Sousse - Smart City Office",
        "address": "Place Farhat Hached, 4000 Sousse",
        "phone": "+21673000101",
        "email": "smartcity@neosousse-demo.tn",
    },
    {
        "owner_type": "private",
        "name": "Sahel IoT Partners",
        "address": "Route de la Plage, Khezama, Sousse",
        "phone": "+21673000202",
        "email": "ops@saheliot-demo.tn",
    },
    {
        "owner_type": "private",
        "name": "Medina EcoGrid SARL",
        "address": "Zone Industrielle Sidi Abdelhamid, Sousse",
        "phone": "+21673000303",
        "email": "grid@ecogrid-demo.tn",
    },
    {
        "owner_type": "private",
        "name": "Maghreb Mobility Tech",
        "address": "Boulevard du 14 Janvier, Sahloul, Sousse",
        "phone": "+21673000404",
        "email": "telemetry@maghrebmob-demo.tn",
    },
    {
        "owner_type": "private",
        "name": "Tunisia Smart Waste SA",
        "address": "Avenue Leopold Sedar Senghor, Sousse",
        "phone": "+21673000505",
        "email": "fleet@smartwaste-demo.tn",
    },
]

SPECIALTIES: list[tuple[str, str]] = [
    ("air_quality_eng", "Atmospheric Metrology & Air Quality"),
    ("traffic_its", "Intelligent Traffic Systems"),
    ("smart_grid", "Urban Electrical & Smart Grid"),
    ("waste_iot", "IoT Waste Logistics & Telemetry"),
    ("public_lighting", "Adaptive Public Lighting"),
    ("ai_diagnostics", "Predictive Maintenance & AI Validation"),
]

# Strictly 1 unique specialty per certification_body (BCNF rule)
CERT_BODIES: list[tuple[str, str, str]] = [
    ("Maghreb Metrology Accreditation Board", "air_quality_eng", "Tunisia"),
    ("Mediterranean ITS Certifiers", "traffic_its", "Tunisia"),
    ("North Africa Grid Safety Council", "smart_grid", "Tunisia"),
    ("EuroMed EcoWaste Standards", "waste_iot", "France"),
    ("Sahel Lighting & Photometry Institute", "public_lighting", "Tunisia"),
    ("ENISo Industrial AI Certification Center", "ai_diagnostics", "Tunisia"),
]

MOBILITY_TYPES: list[tuple[str, str, bool]] = [
    ("walking", "Walking", True),
    ("cycling", "Bicycle / Bike Share", True),
    ("e_scooter", "Shared E-Scooter", True),
    ("electric_bus", "Electric Municipal Bus", True),
    ("autonomous_shuttle", "Autonomous Eco-Shuttle", True),
    ("carpooling", "Urban Carpooling", True),
    ("metro_light_rail", "Sahel Metro Light Rail", True),
    ("private_car", "Private Thermal Car", False),
]

VEHICLE_TYPES: list[tuple[str, str, int]] = [
    ("shuttle_mini", "Autonomous Mini-Shuttle", 12),
    ("shuttle_city", "Autonomous City Shuttle", 24),
    ("micro_pod", "On-Demand Micro-Pod", 4),
    ("eco_bus_auto", "Autonomous Eco-Bus", 45),
    ("utility_van", "Autonomous Service Van", 2),
]

ENERGY_TYPES: list[tuple[str, str, bool]] = [
    ("electric", "Battery Electric", True),
    ("hydrogen", "Green Hydrogen Fuel Cell", True),
    ("solar_electric", "Solar-Assisted Electric", True),
    ("hybrid", "Plug-In Hybrid", False),
    ("thermal_reference", "Thermal Gasoline/Diesel Baseline", False),
]

TUNISIAN_FIRST_NAMES = [
    "Youssef",
    "Amira",
    "Mehdi",
    "Salma",
    "Karim",
    "Nour",
    "Oussama",
    "Ines",
    "Skander",
    "Mariem",
    "Rami",
    "Cyrine",
    "Anis",
    "Hela",
    "Bilel",
    "Kenza",
    "Fares",
    "Rania",
    "Wassim",
    "Sana",
    "Aziz",
    "Eya",
    "Tarek",
    "Meriem",
    "Ahmed",
    "Dorra",
    "Khalil",
    "Yasmine",
    "Nabil",
    "Lina",
    "Hedi",
    "Farah",
]

TUNISIAN_LAST_NAMES = [
    "Ben Ali",
    "Trabelsi",
    "Khelifi",
    "Mansouri",
    "Gharbi",
    "Bouazizi",
    "Jaziri",
    "Saidi",
    "Haddad",
    "Mabrouk",
    "Ben Salem",
    "Zouari",
    "Dridi",
    "Mejri",
    "Sfar",
    "Chatti",
    "Hamdi",
    "Ayari",
    "Baccouche",
    "Ben Ammar",
    "Lajmi",
    "Ferjani",
    "Belhaj",
    "Kammoun",
]

CONSULTATION_TEMPLATES: list[tuple[str, str, str | None, int, float]] = [
    ("Pedestrianization of Bab Bhar Access Corridor", "urban_planning", "SOU-MED", 40, 1250.0),
    ("Nighttime Autonomous Shuttle Loop for Sahloul", "mobility", "SOU-JAW", 50, 2400.0),
    ("Smart Bin Collection Optimization in Cite Riadh", "waste", "SOU-RIA", 35, 890.0),
    ("Industrial Emissions Buffer & Air Alerts Plan", "environment", "SOU-SAB", 60, 3100.0),
    ("LED Adaptive Dimming Along El Kantaoui", "lighting", "HAM-SOU", 30, 740.0),
    ("Akouda Protected Cycling Network Phase 2", "mobility", "AKO-CTR", 45, 1620.0),
    ("Municipal Rooftop Solar Microgrid Charter", "energy", None, 55, 4200.0),
    ("Low-Emission Zone Around Corniche Boujaafar", "environment", "SOU-MED", 50, 2150.0),
    ("Park-and-Ride Electric Feeder Pricing", "mobility", "SOU-JAW", 35, 1480.0),
    ("Organic Composting Drop-Off Points Expansion", "waste", "SOU-RIA", 30, 960.0),
    ("Public Lighting Dark-Sky Safety Standard", "lighting", None, 25, 520.0),
    ("Zero-Idling School Zones & Air Monitors", "environment", "HAM-SOU", 40, 1340.0),
]

ACTION_SPECS: list[tuple[str, tuple[float, float], tuple[int, int]]] = [
    ("low_carbon_trip", (0.8, 5.5), (10, 35)),
    ("waste_report", (0.3, 1.8), (15, 30)),
    ("energy_challenge", (2.0, 12.0), (25, 60)),
    ("composting", (1.2, 6.4), (20, 45)),
    ("carpooling", (1.5, 8.2), (18, 45)),
]

BASE_CURATIVE_COST: dict[str, tuple[float, float]] = {
    "air_quality": (1850.0, 28.5),
    "traffic": (2200.0, 34.0),
    "energy": (2600.0, 42.0),
    "waste": (950.0, 14.5),
    "lighting": (780.0, 11.0),
}

BASE_EMISSION_FACTOR: dict[str, tuple[float, float]] = {
    "thermal_reference": (182.0, 178.0),
    "hybrid": (92.0, 86.0),
    "hydrogen": (28.0, 22.0),
    "electric": (18.5, 15.0),
    "solar_electric": (6.0, 4.8),
}


def det_uuid(tag: str) -> str:
    """Return a deterministic UUID string for a natural tag."""
    return str(uuid.uuid5(NAMESPACE, tag))


def det_pseudonym(seed: int, citizen_id: str) -> str:
    """Return a non-reversible analytic pseudonym for a citizen."""
    digest = hashlib.sha256(f"{seed}:{citizen_id}".encode()).hexdigest()[:10].upper()
    return f"NS-CIT-{digest}"


def iso(dt: datetime) -> str:
    """Format a timezone-aware datetime as ISO-8601 UTC string."""
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def make_polygon_geojson(bbox: tuple[float, float, float, float]) -> str:
    """Build a valid GeoJSON Polygon string inside Sousse bounding box."""
    lat_min, lat_max, lon_min, lon_max = bbox
    lat_min = max(SOUSSE_LAT_MIN, lat_min)
    lat_max = min(SOUSSE_LAT_MAX, lat_max)
    lon_min = max(SOUSSE_LON_MIN, lon_min)
    lon_max = min(SOUSSE_LON_MAX, lon_max)
    poly = {
        "type": "Polygon",
        "coordinates": [
            [
                [round(lon_min, 5), round(lat_min, 5)],
                [round(lon_max, 5), round(lat_min, 5)],
                [round(lon_max, 5), round(lat_max, 5)],
                [round(lon_min, 5), round(lat_max, 5)],
                [round(lon_min, 5), round(lat_min, 5)],
            ]
        ],
    }
    return json.dumps(poly, separators=(",", ":"))


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return great-circle distance in kilometers between two coordinates."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(math.sqrt(a))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return initial compass bearing in [0, 360)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def compute_aqi_vectorized(
    pm25: np.ndarray, pm10: np.ndarray, no2: np.ndarray, o3: np.ndarray, co: np.ndarray
) -> np.ndarray:
    """Compute a smooth EPA-inspired composite AQI (0..500) from pollutants."""
    si_pm25 = np.interp(
        pm25, [0, 12, 35.4, 55.4, 150.4, 250.4, 500], [0, 50, 100, 150, 200, 300, 500]
    )
    si_pm10 = np.interp(pm10, [0, 54, 154, 254, 354, 424, 604], [0, 50, 100, 150, 200, 300, 500])
    si_no2 = np.interp(no2, [0, 40, 100, 200, 360, 400], [0, 50, 100, 150, 250, 300])
    si_o3 = np.interp(o3, [0, 70, 120, 160, 240, 400], [0, 50, 100, 150, 250, 350])
    si_co = np.interp(co, [0, 4.4, 9.4, 12.4, 15.4, 30.4], [0, 50, 100, 150, 200, 300])
    return np.clip(np.maximum.reduce([si_pm25, si_pm10, si_no2, si_o3, si_co]), 0.0, 500.0)


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    """Write rows deterministically to UTF-8 CSV."""
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _applicable_years(now_tunis: datetime) -> list[int]:
    current_year = now_tunis.year
    return sorted({2025, 2026, current_year - 1, current_year})


def _build_sensor_history(
    rng: random.Random,
    sensor_id: str,
    installed_at: datetime,
    now_utc: datetime,
    retired_at: datetime | None,
    uptime_target: float,
    force_active_recent: bool,
) -> list[dict[str, Any]]:
    """Build contiguous non-overlapping status intervals starting at installed_at."""
    end_bound = retired_at if retired_at is not None else now_utc
    total_span_h = int((end_bound - installed_at).total_seconds() // 3600)
    if total_span_h < 240:
        return [
            {
                "sensor_id": sensor_id,
                "status": "out_of_service" if retired_at else "active",
                "started_at": iso(installed_at),
                "ended_at": iso(retired_at) if retired_at else "",
                "reason": "Decommissioned" if retired_at else "Initial commissioning",
            }
        ]

    # Reserve at least 11 days at the end as active for stuck sensors (I4 7-day rolling window!)
    safe_tail_h = 24 * 11 if force_active_recent else 24 * 2
    usable_h = max(48, total_span_h - safe_tail_h)

    n_incidents = rng.choice([0, 1, 1, 2, 2, 3]) if retired_at is None else rng.choice([1, 2])
    if uptime_target < 0.91:
        n_incidents += 1

    # Distribute downtime budget proportionally to (1 - uptime_target)
    desired_down_h = int(total_span_h * max(0.015, 1.0 - uptime_target))
    intervals: list[tuple[datetime, datetime | None, str, str]] = []

    if n_incidents == 0:
        if retired_at is not None:
            intervals.append(
                (installed_at, retired_at, "active", "Normal operation until retirement")
            )
        else:
            intervals.append((installed_at, None, "active", "Continuous nominal operation"))
    else:
        cursor = installed_at
        # Partition usable_h into n_incidents + 1 active slots with gaps between them
        down_per_incident = max(6, desired_down_h // n_incidents)
        down_per_incident = min(down_per_incident, usable_h // (n_incidents * 2 + 1))
        step_h = usable_h // (n_incidents + 1)

        for i in range(n_incidents):
            gap_start = installed_at + timedelta(hours=step_h * (i + 1) - down_per_incident // 2)
            gap_end = gap_start + timedelta(
                hours=max(4, rng.randint(down_per_incident // 2, down_per_incident))
            )
            if gap_start <= cursor + timedelta(hours=2):
                continue
            if gap_end >= end_bound - timedelta(hours=safe_tail_h):
                continue
            intervals.append(
                (
                    cursor,
                    gap_start,
                    "active",
                    "Nominal operation" if i > 0 else "Initial commissioning",
                )
            )
            status = "maintenance" if rng.random() < 0.48 else "out_of_service"
            reason = (
                "Scheduled sensor calibration"
                if status == "maintenance"
                else "Transient connectivity/power outage"
            )
            intervals.append((gap_start, gap_end, status, reason))
            cursor = gap_end

        if retired_at is not None:
            # Close with a short out_of_service decommissioning interval
            decomm_start = max(cursor + timedelta(hours=1), retired_at - timedelta(hours=12))
            if decomm_start < retired_at:
                intervals.append((cursor, decomm_start, "active", "Restored to service"))
                intervals.append(
                    (decomm_start, retired_at, "out_of_service", "Decommissioned / retired")
                )
            else:
                intervals.append((cursor, retired_at, "out_of_service", "Decommissioned / retired"))
        else:
            last_status = "active"
            if not force_active_recent and rng.random() < 0.06:
                last_status = rng.choice(["maintenance", "out_of_service"])
            last_reason = (
                "Active monitoring" if last_status == "active" else "Ongoing field servicing"
            )
            intervals.append((cursor, None, last_status, last_reason))

    return [
        {
            "sensor_id": sensor_id,
            "status": status,
            "started_at": iso(st),
            "ended_at": iso(en) if en is not None else "",
            "reason": reason,
        }
        for st, en, status, reason in intervals
    ]


def _is_out_of_service_mask(
    timestamps_epoch: np.ndarray,
    sensor_intervals: list[dict[str, Any]],
) -> np.ndarray:
    """Return boolean mask where sensor is out_of_service (no readings emitted)."""
    blocked = np.zeros(len(timestamps_epoch), dtype=bool)
    for iv in sensor_intervals:
        if iv["status"] != "out_of_service":
            continue
        start_ep = datetime.fromisoformat(iv["started_at"].replace("Z", "+00:00")).timestamp()
        end_ep = (
            datetime.fromisoformat(iv["ended_at"].replace("Z", "+00:00")).timestamp()
            if iv["ended_at"]
            else math.inf
        )
        blocked |= (timestamps_epoch >= start_ep) & (timestamps_epoch < end_ep)
    return blocked


def generate_all(
    output_dir: Path = RAW_DATA_DIR,
    seed: int = DEFAULT_SEED,
    *,
    tier1_real: bool = False,
    real_dir: Path | None = None,
) -> dict[str, Any]:
    """Generate deterministic synthetic Bronze data into `output_dir`.

    When `tier1_real=True`, real OSM district/station coordinates from `real_dir`
    are used as spatial anchors, synthetic `air_quality`/`lighting` readings are
    omitted (supplied by Open-Meteo CAMS & solar proxy), and zero fake stuck
    sensors are injected into air-quality sensors.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    r_dir = real_dir or (output_dir / "real")
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)

    # Anchor dynamically to the last full hour in Africa/Tunis so Q1 & Q4 are always populated
    now_tunis = datetime.now(TUNIS_TZ).replace(minute=0, second=0, microsecond=0)
    now_utc = now_tunis.astimezone(UTC)
    years = _applicable_years(now_tunis)
    month_start_tunis = now_tunis.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    month_start_utc = month_start_tunis.astimezone(UTC)

    logger.info(
        "Generating Neo-Sousse 2030 synthetic Bronze data "
        "(seed=%d, anchor=%s, tier1_real=%s)",
        seed,
        iso(now_utc),
        tier1_real,
    )

    # 1. Districts (real OSM Nominatim boundaries when tier1_real=True)
    district_rows: list[dict[str, Any]] = []
    district_by_code: dict[str, dict[str, Any]] = {}
    osm_d_csv = r_dir / "districts_osm.csv"
    if tier1_real and osm_d_csv.exists():
        with osm_d_csv.open("r", encoding="utf-8", newline="") as dfh:
            osm_d_map = {r["code"].strip(): r for r in csv.DictReader(dfh)}
        for d in DISTRICTS:
            od = osm_d_map[d["code"]]
            row = {
                "code": d["code"],
                "name": od["name"],
                "is_metro_extension": od["is_metro_extension"],
                "area_km2": float(od["area_km2"]),
                "estimated_population": int(od["estimated_population"]),
                "center_lat": float(od["center_lat"]),
                "center_lon": float(od["center_lon"]),
                "boundary_geojson": od["boundary_geojson"],
            }
            district_rows.append(row)
            district_by_code[d["code"]] = d
    else:
        for d in DISTRICTS:
            row = {
                "code": d["code"],
                "name": d["name"],
                "is_metro_extension": str(d["is_metro_extension"]).lower(),
                "area_km2": d["area_km2"],
                "estimated_population": d["estimated_population"],
                "center_lat": d["center_lat"],
                "center_lon": d["center_lon"],
                "boundary_geojson": make_polygon_geojson(d["bbox"]),
            }
            district_rows.append(row)
            district_by_code[d["code"]] = d
    write_csv(
        output_dir / "districts.csv",
        [
            "code",
            "name",
            "is_metro_extension",
            "area_km2",
            "estimated_population",
            "center_lat",
            "center_lon",
            "boundary_geojson",
        ],
        district_rows,
    )

    # 2. Urban stations (real OSM hubs when tier1_real=True)
    station_rows: list[dict[str, Any]] = []
    osm_s_csv = r_dir / "urban_stations_osm.csv"
    if tier1_real and osm_s_csv.exists():
        with osm_s_csv.open("r", encoding="utf-8", newline="") as sfh:
            for r in csv.DictReader(sfh):
                station_rows.append(
                    {
                        "code": r["code"].strip(),
                        "name": r["name"].strip(),
                        "district_code": r["district_code"].strip(),
                        "latitude": round(float(r["latitude"]), 6),
                        "longitude": round(float(r["longitude"]), 6),
                    }
                )
    else:
        for d_code, items in STATION_NAMES_BY_DISTRICT.items():
            for st_code, st_name, lat, lon in items:
                station_rows.append(
                    {
                        "code": st_code,
                        "name": st_name,
                        "district_code": d_code,
                        "latitude": round(lat, 6),
                        "longitude": round(lon, 6),
                    }
                )
    write_csv(
        output_dir / "urban_stations.csv",
        ["code", "name", "district_code", "latitude", "longitude"],
        station_rows,
    )

    # 3. Sensor types & metric types
    write_csv(output_dir / "sensor_types.csv", ["code", "label", "description"], SENSOR_TYPES)
    metric_rows = [
        {
            "sensor_type_code": m["sensor_type_code"],
            "code": m["code"],
            "label": m["label"],
            "unit": m["unit"],
            "min_valid_value": m["min"],
            "max_valid_value": m["max"],
            "warn_threshold": "" if m["warn"] is None else m["warn"],
            "crit_threshold": "" if m["crit"] is None else m["crit"],
        }
        for m in METRIC_TYPES
    ]
    write_csv(
        output_dir / "metric_types.csv",
        [
            "sensor_type_code",
            "code",
            "label",
            "unit",
            "min_valid_value",
            "max_valid_value",
            "warn_threshold",
            "crit_threshold",
        ],
        metric_rows,
    )

    # 4. Owners
    write_csv(
        output_dir / "owners.csv",
        ["owner_type", "name", "address", "phone", "email"],
        OWNERS,
    )

    # 5. Sensors (120 = 6 districts x 5 types x 4 per type) + sensor_status_history
    sensors: list[dict[str, Any]] = []
    history_rows: list[dict[str, Any]] = []
    history_by_sensor: dict[str, list[dict[str, Any]]] = {}
    stuck_targets: list[tuple[str, str, float]] = []  # (sensor_id, metric_code, frozen_value)
    retired_ids: set[str] = set()

    owner_emails = [o["email"] for o in OWNERS]
    type_codes = [t["code"] for t in SENSOR_TYPES]

    # In tier1_real mode, air_quality comes unmodified from Copernicus CAMS (no fake stuck!)
    stuck_plan = (
        {}
        if tier1_real
        else {
            ("SOU-SAB", "air_quality", 0): ("pm25", 42.3),
            ("SOU-MED", "air_quality", 0): ("no2", 38.7),
            ("SOU-JAW", "air_quality", 0): ("pm10", 61.4),
        }
    )
    # Pick 3 retired non-air/non-traffic sensors
    retired_plan = {
        ("SOU-RIA", "energy", 3),
        ("SOU-SAB", "waste", 3),
        ("HAM-SOU", "lighting", 3),
    }

    for d in DISTRICTS:
        d_code = d["code"]
        lat_min, lat_max, lon_min, lon_max = d["bbox"]
        for t_code in type_codes:
            for idx in range(4):
                tag = f"sensor:{d_code}:{t_code}:{idx:02d}"
                s_id = det_uuid(tag)
                # Municipality owns ~45% of sensors, private partners own ~55%
                owner_email = (
                    owner_emails[0] if rng.random() < 0.45 else rng.choice(owner_emails[1:])
                )
                lat = round(rng.uniform(lat_min + 0.001, lat_max - 0.001), 6)
                lon = round(rng.uniform(lon_min + 0.001, lon_max - 0.001), 6)
                installed_at = now_utc - timedelta(
                    days=rng.randint(135, 410), hours=rng.randint(0, 23)
                )
                is_retired = (d_code, t_code, idx) in retired_plan
                retired_at = (now_utc - timedelta(days=rng.randint(14, 35))) if is_retired else None
                if is_retired:
                    retired_ids.add(s_id)

                is_stuck = (d_code, t_code, idx) in stuck_plan
                if is_stuck:
                    metric_c, val = stuck_plan[(d_code, t_code, idx)]
                    stuck_targets.append((s_id, metric_c, val))

                s_row = {
                    "sensor_id": s_id,
                    "sensor_type_code": t_code,
                    "owner_email": owner_email,
                    "district_code": d_code,
                    "latitude": lat,
                    "longitude": lon,
                    "installed_at": iso(installed_at),
                    "retired_at": iso(retired_at) if retired_at else "",
                }
                sensors.append(s_row)
                ivs = _build_sensor_history(
                    rng,
                    s_id,
                    installed_at,
                    now_utc,
                    retired_at,
                    d["uptime_target"],
                    force_active_recent=is_stuck,
                )
                history_rows.extend(ivs)
                history_by_sensor[s_id] = ivs

    write_csv(
        output_dir / "sensors.csv",
        [
            "sensor_id",
            "sensor_type_code",
            "owner_email",
            "district_code",
            "latitude",
            "longitude",
            "installed_at",
            "retired_at",
        ],
        sensors,
    )
    write_csv(
        output_dir / "sensor_status_history.csv",
        ["sensor_id", "status", "started_at", "ended_at", "reason"],
        history_rows,
    )

    # 6. Sensor readings (90d vectorized; 1-2h traffic->pollution lag, 3 stuck, spikes, ~2% dirty)
    # Dense 1h grid for last 35 days (840 ticks) + 6h grid for days 35..90 (220 ticks) => 1060 ticks
    dense_hours = np.arange(35 * 24 - 1, -1, -1, dtype=np.int64)  # hours ago: 839..0
    sparse_hours = np.arange(90 * 24 - 1, 35 * 24 - 1, -6, dtype=np.int64)  # 55d * 4/d = 220 ticks
    aq_traffic_hours_ago = np.concatenate([sparse_hours, dense_hours])  # oldest -> newest
    # In tier1_real mode, give energy/waste richer cadence (3h -> 720 ticks) so TS scale stays high
    other_step = 3 if tier1_real else 6
    other_hours_ago = np.arange(90 * 24 - 1, -1, -other_step, dtype=np.int64)

    base_epoch = int(now_utc.timestamp())
    aq_epochs = base_epoch - aq_traffic_hours_ago * 3600
    other_epochs = base_epoch - other_hours_ago * 3600

    aq_ts_iso = [iso(datetime.fromtimestamp(int(ep), tz=UTC)) for ep in aq_epochs]
    other_ts_iso = [iso(datetime.fromtimestamp(int(ep), tz=UTC)) for ep in other_epochs]

    # Build a full 90-day hourly traffic driver per district so exact 1h & 2h lag correlation holds
    full_h_ago = np.arange(90 * 24 + 2, -1, -1, dtype=np.int64)  # oldest first, 2h lead buffer
    full_epochs = base_epoch - full_h_ago * 3600
    full_local_hours = np.array(
        [datetime.fromtimestamp(int(ep), tz=UTC).astimezone(TUNIS_TZ).hour for ep in full_epochs],
        dtype=float,
    )
    full_weekdays = np.array(
        [
            datetime.fromtimestamp(int(ep), tz=UTC).astimezone(TUNIS_TZ).weekday()
            for ep in full_epochs
        ],
        dtype=float,
    )
    weekend_factor = np.where(full_weekdays >= 5, 0.72, 1.0)
    diurnal_traffic = (
        0.28
        + 0.65 * np.exp(-0.5 * ((full_local_hours - 8.0) / 1.9) ** 2)
        + 0.75 * np.exp(-0.5 * ((full_local_hours - 18.0) / 2.2) ** 2)
        + 0.22 * np.exp(-0.5 * ((full_local_hours - 13.0) / 2.4) ** 2)
    ) * weekend_factor

    # Weather wave shared across city (wind clears pollution periodically)
    t_idx = np.arange(len(full_h_ago), dtype=float)
    weather_wave = (
        1.0
        + 0.22 * np.sin(2.0 * math.pi * t_idx / (24.0 * 6.5))
        + 0.12 * np.cos(2.0 * math.pi * t_idx / (24.0 * 2.7))
    )

    # Map aq_epochs into full_h_ago indices
    full_len = len(full_h_ago)
    aq_pos_in_full = (90 * 24 + 2) - aq_traffic_hours_ago
    other_local_hours = np.array(
        [datetime.fromtimestamp(int(ep), tz=UTC).astimezone(TUNIS_TZ).hour for ep in other_epochs],
        dtype=float,
    )

    district_traffic_full: dict[str, np.ndarray] = {}
    for d in DISTRICTS:
        noise = np_rng.normal(0.0, 0.08, size=full_len)
        driver = np.clip(diurnal_traffic * d["traffic_scale"] + noise, 0.08, 2.2)
        district_traffic_full[d["code"]] = driver

    stuck_map = {(sid, mc): fval for sid, mc, fval in stuck_targets}
    # Freeze for 9 full days (216h) so the 7-day rolling window in v_i4_sensor_anomalies
    # sees stddev == 0 over the most recent ~48h.
    frozen_start_epoch = base_epoch - 216 * 3600

    clean_readings_count = 0
    dirty_reading_counts = {
        "duplicate": 0,
        "range_violation": 0,
        "future_timestamp": 0,
        "metric_sensor_mismatch": 0,
        "malformed_row": 0,
        "unknown_fk": 0,
    }
    reading_path = output_dir / "sensor_reading.jsonl"
    sample_for_dups: list[dict[str, Any]] = []
    aq_sensors_ids = [s["sensor_id"] for s in sensors if s["sensor_type_code"] == "air_quality"]
    traffic_sensors_ids = [s["sensor_id"] for s in sensors if s["sensor_type_code"] == "traffic"]

    # Deterministic spike picks in recent 120h for active air quality sensors
    spike_hours_offsets = [4, 11, 19, 31, 47, 63, 78, 95, 108]

    with reading_path.open("w", encoding="utf-8", newline="\n") as fh:
        for s in sensors:
            s_id = s["sensor_id"]
            t_code = s["sensor_type_code"]
            if tier1_real and t_code in ("air_quality", "lighting"):
                # Loaded separately from Open-Meteo CAMS / Weather-Solar proxy connectors
                continue
            d_code = s["district_code"]
            d = district_by_code[d_code]
            ret_ep = (
                datetime.fromisoformat(s["retired_at"].replace("Z", "+00:00")).timestamp()
                if s["retired_at"]
                else math.inf
            )
            ivs = history_by_sensor[s_id]

            if t_code in ("air_quality", "traffic"):
                epochs = aq_epochs
                ts_list = aq_ts_iso
                oos_mask = _is_out_of_service_mask(epochs, ivs) | (epochs >= ret_ep)
                idx_now = aq_pos_in_full
                idx_lag1 = np.maximum(0, aq_pos_in_full - 1)
                idx_lag2 = np.maximum(0, aq_pos_in_full - 2)
                tr_full = district_traffic_full[d_code]
                tr_now = tr_full[idx_now]
                tr_lag = 0.58 * tr_full[idx_lag1] + 0.30 * tr_full[idx_lag2] + 0.12 * tr_now
                sensor_bias = float(np_rng.uniform(0.92, 1.09))
                w_wave = weather_wave[idx_now]

                if t_code == "air_quality":
                    local_h = full_local_hours[idx_now]
                    pm25 = np.clip(
                        (d["pm_base"] * (0.42 + 0.72 * tr_lag) * w_wave * sensor_bias)
                        + np_rng.normal(0.0, 2.1, size=len(epochs)),
                        2.5,
                        180.0,
                    )
                    pm10 = np.clip(
                        pm25 * np_rng.uniform(1.55, 1.95)
                        + np_rng.normal(0.0, 3.2, size=len(epochs)),
                        6.0,
                        320.0,
                    )
                    no2 = np.clip(
                        (d["no2_base"] * (0.38 + 0.78 * tr_lag) * w_wave * sensor_bias)
                        + np_rng.normal(0.0, 2.6, size=len(epochs)),
                        3.0,
                        190.0,
                    )
                    sun = np.maximum(0.0, np.sin(math.pi * (local_h - 6.0) / 12.0))
                    o3 = np.clip(
                        38.0 + 78.0 * sun - 0.18 * no2 + np_rng.normal(0.0, 4.5, size=len(epochs)),
                        8.0,
                        195.0,
                    )
                    co = np.clip(
                        0.35
                        + 1.35 * tr_lag * (d["pm_base"] / 18.0)
                        + np_rng.normal(0.0, 0.12, size=len(epochs)),
                        0.1,
                        14.0,
                    )

                    # Inject sharp valid-range spikes on non-stuck sensors so I4 flags |z| > 3
                    is_any_stuck = any(sid == s_id for sid, _ in stuck_map)
                    if not is_any_stuck and s_id in aq_sensors_ids[::4]:
                        for off in spike_hours_offsets[:4]:
                            pos = len(epochs) - 1 - off
                            if pos >= 0 and not oos_mask[pos]:
                                pm25[pos] = min(220.0, float(pm25[pos] * 3.4 + 42.0))
                                pm10[pos] = min(380.0, float(pm10[pos] * 2.9 + 55.0))
                                no2[pos] = min(240.0, float(no2[pos] * 2.7 + 35.0))

                    # Enforce stuck/frozen sensor flatlines over the last 72h
                    if (s_id, "pm25") in stuck_map:
                        pm25 = np.where(
                            epochs >= frozen_start_epoch, stuck_map[(s_id, "pm25")], pm25
                        )
                    if (s_id, "no2") in stuck_map:
                        no2 = np.where(epochs >= frozen_start_epoch, stuck_map[(s_id, "no2")], no2)
                    if (s_id, "pm10") in stuck_map:
                        pm10 = np.where(
                            epochs >= frozen_start_epoch, stuck_map[(s_id, "pm10")], pm10
                        )

                    aqi = compute_aqi_vectorized(pm25, pm10, no2, o3, co)
                    series = {
                        "pm25": np.round(pm25, 2),
                        "pm10": np.round(pm10, 2),
                        "no2": np.round(no2, 2),
                        "o3": np.round(o3, 2),
                        "co": np.round(co, 3),
                        "aqi": np.round(aqi, 1),
                    }
                else:
                    flow = np.clip(
                        tr_now * 1450.0 * sensor_bias + np_rng.normal(0.0, 48.0, size=len(epochs)),
                        25.0,
                        3900.0,
                    )
                    speed = np.clip(
                        64.0
                        - 24.0 * np.clip(tr_now, 0.0, 1.8)
                        + np_rng.normal(0.0, 2.8, size=len(epochs)),
                        9.0,
                        88.0,
                    )
                    occ = np.clip(
                        10.0
                        + 48.0 * np.clip(tr_now, 0.0, 1.65)
                        + np_rng.normal(0.0, 3.0, size=len(epochs)),
                        2.0,
                        98.0,
                    )
                    series = {
                        "vehicle_flow_h": np.round(flow, 1),
                        "avg_speed_kmh": np.round(speed, 1),
                        "occupancy_pct": np.round(occ, 1),
                    }
            else:
                epochs = other_epochs
                ts_list = other_ts_iso
                oos_mask = _is_out_of_service_mask(epochs, ivs) | (epochs >= ret_ep)
                sensor_bias = float(np_rng.uniform(0.90, 1.12))
                lh = other_local_hours

                if t_code == "energy":
                    load_curve = (
                        0.55
                        + 0.45 * np.exp(-0.5 * ((lh - 12.0) / 3.8) ** 2)
                        + 0.52 * np.exp(-0.5 * ((lh - 20.0) / 2.6) ** 2)
                    )
                    power = np.clip(
                        420.0 * d["energy_scale"] * sensor_bias * load_curve
                        + np_rng.normal(0.0, 24.0, size=len(epochs)),
                        40.0,
                        1850.0,
                    )
                    kwh = np.clip(
                        power * 1.0 + np_rng.normal(0.0, 15.0, size=len(epochs)), 40.0, 1950.0
                    )
                    series = {"power_kw": np.round(power, 2), "energy_kwh": np.round(kwh, 2)}
                elif t_code == "waste":
                    # Sawtooth container fill reset every 3 days (12 ticks at 6h step)
                    phase_base = rng.randint(0, 11)
                    tick = np.arange(len(epochs)) + phase_base
                    cycle_pos = tick % 12
                    fill = np.clip(
                        8.0
                        + cycle_pos * (7.2 * d["waste_scale"] * sensor_bias)
                        + np_rng.normal(0.0, 2.5, size=len(epochs)),
                        2.0,
                        99.5,
                    )
                    temp = np.clip(
                        19.0
                        + 7.5 * np.sin(math.pi * (lh - 7.0) / 12.0)
                        + np_rng.normal(0.0, 1.4, size=len(epochs)),
                        8.0,
                        52.0,
                    )
                    series = {"fill_level_pct": np.round(fill, 1), "bin_temp_c": np.round(temp, 1)}
                else:  # lighting
                    daylight = np.maximum(0.0, np.sin(math.pi * (lh - 6.0) / 12.0))
                    lux = np.clip(
                        daylight * 48000.0 * sensor_bias
                        + np_rng.normal(0.0, 35.0, size=len(epochs)),
                        0.0,
                        68000.0,
                    )
                    watt = np.where(
                        lux < 300.0,
                        np.clip(
                            190.0 * sensor_bias + np_rng.normal(0.0, 12.0, size=len(epochs)),
                            90.0,
                            360.0,
                        ),
                        np.clip(np_rng.normal(6.0, 1.2, size=len(epochs)), 0.5, 18.0),
                    )
                    series = {
                        "illuminance_lux": np.round(lux, 1),
                        "consumption_w": np.round(watt, 1),
                    }

            valid_positions = np.flatnonzero(~oos_mask)
            for m_code, vals in series.items():
                is_frozen_series = (s_id, m_code) in stuck_map
                for pos in valid_positions:
                    ep_val = int(epochs[int(pos)])
                    if is_frozen_series and ep_val >= frozen_start_epoch:
                        dq = "valid"
                    else:
                        q_roll = rng.random()
                        dq = (
                            "valid"
                            if q_roll < 0.982
                            else (
                                "recalibrated"
                                if q_roll < 0.992
                                else ("estimated" if q_roll < 0.997 else "suspect")
                            )
                        )
                    rec = {
                        "ts": ts_list[int(pos)],
                        "sensor_id": s_id,
                        "metric_code": m_code,
                        "value": float(vals[int(pos)]),
                        "data_quality": dq,
                    }
                    fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
                    clean_readings_count += 1
                    if len(sample_for_dups) < 1500 and (pos % 17 == 0):
                        sample_for_dups.append(rec)

        # Inject ~1.9% realistic dirty rows into sensor_reading.jsonl
        # 1) Exact duplicates
        for rec in sample_for_dups:
            fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
            dirty_reading_counts["duplicate"] += 1

        # 2) Out-of-range values (e.g. PM2.5 = 9999)
        for i in range(1800):
            if i % 3 == 0:
                rec = {
                    "ts": aq_ts_iso[-1 - (i % 200)],
                    "sensor_id": aq_sensors_ids[i % len(aq_sensors_ids)],
                    "metric_code": "pm25",
                    "value": 9999.0,
                    "data_quality": "valid",
                }
            elif i % 3 == 1:
                rec = {
                    "ts": aq_ts_iso[-1 - (i % 200)],
                    "sensor_id": traffic_sensors_ids[i % len(traffic_sensors_ids)],
                    "metric_code": "vehicle_flow_h",
                    "value": -55.0,
                    "data_quality": "valid",
                }
            else:
                rec = {
                    "ts": aq_ts_iso[-1 - (i % 200)],
                    "sensor_id": traffic_sensors_ids[i % len(traffic_sensors_ids)],
                    "metric_code": "occupancy_pct",
                    "value": 148.5,
                    "data_quality": "valid",
                }
            fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
            dirty_reading_counts["range_violation"] += 1

        # 3) Future timestamps
        for i in range(800):
            fut_ts = iso(now_utc + timedelta(days=5 + (i % 15), hours=i % 23))
            rec = {
                "ts": fut_ts,
                "sensor_id": aq_sensors_ids[i % len(aq_sensors_ids)],
                "metric_code": "no2",
                "value": 28.4,
                "data_quality": "valid",
            }
            fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
            dirty_reading_counts["future_timestamp"] += 1

        # 4) Wrong metric for sensor type
        for i in range(800):
            rec = {
                "ts": aq_ts_iso[-10 - (i % 150)],
                "sensor_id": aq_sensors_ids[i % len(aq_sensors_ids)],
                "metric_code": "vehicle_flow_h",
                "value": 420.0,
                "data_quality": "valid",
            }
            fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
            dirty_reading_counts["metric_sensor_mismatch"] += 1

        # 5) Unknown sensor FK
        for i in range(200):
            rec = {
                "ts": aq_ts_iso[-5 - (i % 50)],
                "sensor_id": det_uuid(f"missing-sensor-{i}"),
                "metric_code": "pm25",
                "value": 19.2,
                "data_quality": "valid",
            }
            fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
            dirty_reading_counts["unknown_fk"] += 1

        # 6) Malformed rows
        for i in range(200):
            if i % 2 == 0:
                fh.write("{corrupted-json-payload-row-" + str(i) + "\n")
            else:
                fh.write(
                    json.dumps(
                        {
                            "ts": aq_ts_iso[-1],
                            "sensor_id": aq_sensors_ids[0],
                            "metric_code": "pm25",
                        },
                        separators=(",", ":"),
                    )
                    + "\n"
                )
            dirty_reading_counts["malformed_row"] += 1

    # 7. Maintenance domain
    write_csv(
        output_dir / "specialties.csv",
        ["code", "label"],
        [{"code": c, "label": lb} for c, lb in SPECIALTIES],
    )
    write_csv(
        output_dir / "certification_bodies.csv",
        ["name", "specialty_code", "country"],
        [{"name": n, "specialty_code": sc, "country": ct} for n, sc, ct in CERT_BODIES],
    )

    tech_rows: list[dict[str, Any]] = []
    cert_rows: list[dict[str, Any]] = []
    tech_by_specialty: dict[str, list[dict[str, Any]]] = {sc: [] for sc, _ in SPECIALTIES}
    all_techs: list[dict[str, Any]] = []

    for i in range(18):
        spec_code = SPECIALTIES[i % len(SPECIALTIES)][0]
        fn = TUNISIAN_FIRST_NAMES[(i * 3) % len(TUNISIAN_FIRST_NAMES)]
        ln = TUNISIAN_LAST_NAMES[(i * 5 + 1) % len(TUNISIAN_LAST_NAMES)]
        badge = f"NS-TECH-{i + 1:03d}"
        email = f"{fn.lower()}.{ln.lower().replace(' ', '')}.{i + 1:02d}@neosousse-demo.tn"
        tech = {
            "badge_number": badge,
            "last_name": ln,
            "first_name": fn,
            "email": email,
            "phone": f"+21673100{i + 1:03d}",
            "is_active": "true" if i < 16 else "false",
        }
        tech_rows.append(tech)
        all_techs.append(tech)
        tech_by_specialty[spec_code].append(tech)

        # Valid certification covering 2 years past through 2 years ahead
        body_name = next(n for n, sc, _ in CERT_BODIES if sc == spec_code)
        cert_rows.append(
            {
                "badge_number": badge,
                "body_name": body_name,
                "certificate_number": f"CERT-{spec_code[:3].upper()}-{now_tunis.year}-{i + 1:03d}",
                "issued_at": (now_tunis - timedelta(days=730)).date().isoformat(),
                "expires_at": (now_tunis + timedelta(days=730)).date().isoformat(),
            }
        )
        # Every other technician holds a second cross-specialty valid certification
        if i % 2 == 0:
            sec_spec = SPECIALTIES[(i + 5) % len(SPECIALTIES)][0]
            sec_body = next(n for n, sc, _ in CERT_BODIES if sc == sec_spec)
            cert_rows.append(
                {
                    "badge_number": badge,
                    "body_name": sec_body,
                    "certificate_number": (
                        f"CERT-X-{sec_spec[:3].upper()}-{now_tunis.year}-{i + 1:03d}"
                    ),
                    "issued_at": (now_tunis - timedelta(days=540)).date().isoformat(),
                    "expires_at": (now_tunis + timedelta(days=540)).date().isoformat(),
                }
            )
        # Historical expired certifications (proves expired certs coexist cleanly)
        if i < 10:
            cert_rows.append(
                {
                    "badge_number": badge,
                    "body_name": body_name,
                    "certificate_number": f"CERT-EXP-{spec_code[:3].upper()}-2022-{i + 1:03d}",
                    "issued_at": "2022-01-15",
                    "expires_at": "2024-01-14",
                }
            )

    write_csv(
        output_dir / "technicians.csv",
        ["badge_number", "last_name", "first_name", "email", "phone", "is_active"],
        tech_rows,
    )
    write_csv(
        output_dir / "technician_certifications.csv",
        ["badge_number", "body_name", "certificate_number", "issued_at", "expires_at"],
        cert_rows,
    )

    cost_ref_rows: list[dict[str, Any]] = []
    for y in years:
        inflation = 1.0 + 0.035 * (y - 2025)
        for st_code, (cost_base, co2_base) in BASE_CURATIVE_COST.items():
            cost_ref_rows.append(
                {
                    "sensor_type_code": st_code,
                    "valid_year": y,
                    "avg_curative_cost_tnd": round(cost_base * inflation, 2),
                    "failure_co2_emission_kg": round(co2_base * (1.0 - 0.02 * (y - 2025)), 2),
                    "source": f"Neo-Sousse Maintenance Benchmark {y} (synthetic)",
                }
            )
    write_csv(
        output_dir / "maintenance_cost_ref.csv",
        [
            "sensor_type_code",
            "valid_year",
            "avg_curative_cost_tnd",
            "failure_co2_emission_kg",
            "source",
        ],
        cost_ref_rows,
    )

    ai_models = [
        {
            "name": "NeoValidateNet",
            "version": "1.2.0",
            "task_type": "intervention_validation",
            "deployed_at": iso(now_utc - timedelta(days=240)),
            "is_active": "false",
        },
        {
            "name": "NeoValidateNet",
            "version": "2.1.0",
            "task_type": "intervention_validation",
            "deployed_at": iso(now_utc - timedelta(days=75)),
            "is_active": "true",
        },
        {
            "name": "SoussePredictGBM",
            "version": "1.4.0",
            "task_type": "failure_prediction",
            "deployed_at": iso(now_utc - timedelta(days=120)),
            "is_active": "true",
        },
    ]
    write_csv(
        output_dir / "ai_models.csv",
        ["name", "version", "task_type", "deployed_at", "is_active"],
        ai_models,
    )

    # 180 interventions: 36 anchored inside current month (Africa/Tunis) + 144 over prior 140 days
    interventions: list[dict[str, Any]] = []
    int_techs: list[dict[str, Any]] = []
    ai_vals: list[dict[str, Any]] = []
    active_techs = [t for t in all_techs if t["is_active"] == "true"]
    cost_lookup = {(r["sensor_type_code"], r["valid_year"]): r for r in cost_ref_rows}

    elapsed_month_minutes = max(120, int((now_utc - month_start_utc).total_seconds() // 60) - 180)
    for i in range(180):
        int_id = det_uuid(f"intervention:{i:04d}")
        s = sensors[rng.randrange(len(sensors))]
        st_code = s["sensor_type_code"]

        if i < 36:
            # Current month in Africa/Tunis — rich Q4 coverage!
            offset_min = rng.randint(5, max(10, elapsed_month_minutes))
            started_at = month_start_utc + timedelta(minutes=offset_min)
            nature = rng.choices(
                ["predictive", "corrective", "curative"], weights=[0.48, 0.30, 0.22]
            )[0]
        else:
            days_back = rng.randint(1, 145)
            started_at = (
                month_start_utc - timedelta(days=days_back) + timedelta(hours=rng.randint(7, 17))
            )
            nature = rng.choices(
                ["predictive", "corrective", "curative"], weights=[0.38, 0.34, 0.28]
            )[0]

        # Clamp strictly before now_utc
        if started_at > now_utc - timedelta(hours=4):
            started_at = now_utc - timedelta(hours=rng.randint(4, 12))
        duration_min = rng.randint(35, 240) if nature == "predictive" else rng.randint(75, 420)
        ended_at = min(
            now_utc - timedelta(minutes=15), started_at + timedelta(minutes=duration_min)
        )
        if ended_at <= started_at:
            ended_at = started_at + timedelta(minutes=30)

        tunis_year = started_at.astimezone(TUNIS_TZ).year
        ref = cost_lookup[(st_code, tunis_year)]
        ref_cost = float(ref["avg_curative_cost_tnd"])
        ref_co2 = float(ref["failure_co2_emission_kg"])

        if nature == "predictive":
            # Lower direct operational cost & CO2 footprint than curative failure baseline
            cost_tnd = round(ref_cost * rng.uniform(0.30, 0.56), 2)
            co2_impact_kg = round(ref_co2 * rng.uniform(0.22, 0.46), 2)
        elif nature == "corrective":
            cost_tnd = round(ref_cost * rng.uniform(0.58, 0.86), 2)
            co2_impact_kg = round(ref_co2 * rng.uniform(0.48, 0.74), 2)
        else:
            cost_tnd = round(ref_cost * rng.uniform(0.92, 1.24), 2)
            co2_impact_kg = round(ref_co2 * rng.uniform(0.86, 1.18), 2)

        status = rng.choices(
            ["validated", "rejected", "pending_validation", "in_progress", "planned", "cancelled"],
            weights=[0.58, 0.12, 0.12, 0.06, 0.06, 0.06],
        )[0]
        if i < 36 and status in ("planned", "cancelled") and rng.random() < 0.5:
            status = "validated"

        interventions.append(
            {
                "intervention_id": int_id,
                "sensor_id": s["sensor_id"],
                "cost_ref_year": tunis_year,
                "sensor_type_code": st_code,
                "nature": nature,
                "started_at": iso(started_at),
                "ended_at": "" if status in ("planned", "in_progress") else iso(ended_at),
                "cost_tnd": cost_tnd,
                "co2_impact_kg": co2_impact_kg,
                "status": status,
                "description": (
                    f"{nature.capitalize()} {st_code.replace('_', ' ')} "
                    f"servicing in {s['district_code']}"
                ),
            }
        )

        # Assign >=1 performer and >=1 validator (distinct certified techs) if non-cancelled
        if status != "cancelled":
            pool = active_techs[:]
            rng.shuffle(pool)
            n_performers = 2 if rng.random() < 0.25 else 1
            for t in pool[:n_performers]:
                int_techs.append(
                    {
                        "intervention_id": int_id,
                        "badge_number": t["badge_number"],
                        "role": "performer",
                        "assigned_at": iso(started_at),
                        "comment": "Field execution assigned",
                    }
                )
            val_tech = pool[n_performers]
            int_techs.append(
                {
                    "intervention_id": int_id,
                    "badge_number": val_tech["badge_number"],
                    "role": "validator",
                    "assigned_at": iso(started_at + timedelta(minutes=20)),
                    "comment": "Independent technical verification",
                }
            )

        # AI validation with realistic confusion matrix & version drift (v1.2 older, v2.1 newer)
        if status in ("validated", "rejected", "pending_validation"):
            is_new_model = started_at >= (now_utc - timedelta(days=75))
            model_ver = "2.1.0" if is_new_model else "1.2.0"
            acc = 0.84 if is_new_model else 0.72
            roll = rng.random()
            if status == "validated":
                if roll < acc:
                    verdict, conf = "approved", rng.uniform(0.76, 0.98)
                    expl = "Post-maintenance telemetry stabilized within nominal thresholds."
                elif roll < acc + 0.10:
                    verdict, conf = "manual_review", rng.uniform(0.46, 0.68)
                    expl = "Borderline drift signature; flagged for senior validator review."
                else:
                    verdict, conf = "rejected", rng.uniform(0.55, 0.81)
                    expl = "Residual spike detected during calibration check (false alarm)."
            elif status == "rejected":
                if roll < acc - 0.05:
                    verdict, conf = "rejected", rng.uniform(0.74, 0.96)
                    expl = "Incomplete calibration curve and unresolved fault code."
                elif roll < acc + 0.07:
                    verdict, conf = "manual_review", rng.uniform(0.48, 0.66)
                    expl = "Ambiguous post-repair baseline; escalated to human sign-off."
                else:
                    verdict, conf = "approved", rng.uniform(0.56, 0.79)
                    expl = "Model missed subtle offset drift (false negative)."
            else:
                verdict = rng.choices(
                    ["approved", "manual_review", "rejected"], weights=[0.50, 0.32, 0.18]
                )[0]
                conf = rng.uniform(0.50, 0.92)
                expl = "Automated pre-validation awaiting human validator confirmation."

            ai_vals.append(
                {
                    "ai_validation_id": det_uuid(f"ai_val:{int_id}:{model_ver}"),
                    "intervention_id": int_id,
                    "ai_model_name": "NeoValidateNet",
                    "ai_model_version": model_ver,
                    "evaluated_at": iso(min(now_utc, ended_at + timedelta(minutes=10))),
                    "verdict": verdict,
                    "confidence_score": round(conf, 4),
                    "explanation": expl,
                }
            )

    # Inject small dirty rows into interventions.csv
    dirty_interventions = 0
    for k in range(3):
        bad = dict(interventions[k])
        bad["intervention_id"] = det_uuid(f"bad-int-cost-{k}")
        bad["cost_tnd"] = -120.50
        interventions.append(bad)
        dirty_interventions += 1
    for k in range(2):
        bad = dict(interventions[k + 3])
        bad["intervention_id"] = det_uuid(f"bad-int-time-{k}")
        bad["ended_at"] = iso(
            datetime.fromisoformat(bad["started_at"].replace("Z", "+00:00")) - timedelta(hours=2)
        )
        interventions.append(bad)
        dirty_interventions += 1

    write_csv(
        output_dir / "interventions.csv",
        [
            "intervention_id",
            "sensor_id",
            "cost_ref_year",
            "sensor_type_code",
            "nature",
            "started_at",
            "ended_at",
            "cost_tnd",
            "co2_impact_kg",
            "status",
            "description",
        ],
        interventions,
    )
    write_csv(
        output_dir / "intervention_technicians.csv",
        ["intervention_id", "badge_number", "role", "assigned_at", "comment"],
        int_techs,
    )
    with (output_dir / "ai_validations.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        for row in ai_vals:
            fh.write(json.dumps(row, separators=(",", ":")) + "\n")

    # 8. Citizens & mobility domain
    write_csv(
        output_dir / "mobility_types.csv",
        ["code", "label", "is_low_carbon"],
        [
            {"code": c, "label": lb, "is_low_carbon": str(lc).lower()}
            for c, lb, lc in MOBILITY_TYPES
        ],
    )

    citizens: list[dict[str, Any]] = []
    mob_prefs: list[dict[str, Any]] = []
    clean_citizen_ids: list[str] = []

    for i in range(400):
        c_id = det_uuid(f"citizen:{i:04d}")
        fn = TUNISIAN_FIRST_NAMES[i % len(TUNISIAN_FIRST_NAMES)]
        ln = TUNISIAN_LAST_NAMES[(i * 7 + 3) % len(TUNISIAN_LAST_NAMES)]
        d = DISTRICTS[i % len(DISTRICTS)]
        registered_at = now_utc - timedelta(days=rng.randint(45, 520), hours=rng.randint(0, 23))
        consent = rng.random() < 0.85
        consented_at = registered_at + timedelta(minutes=rng.randint(1, 180)) if consent else None
        if consented_at and consented_at > now_utc:
            consented_at = now_utc - timedelta(minutes=30)

        email = f"{fn.lower()}.{ln.lower().replace(' ', '')}.{i + 1:04d}@example.tn"
        citizens.append(
            {
                "citizen_id": c_id,
                "analytic_pseudonym": det_pseudonym(seed, c_id),
                "last_name": ln,
                "first_name": fn,
                "address": f"{10 + (i % 180)} Rue {d['name']} {i % 12 + 1}, 4000 Sousse",
                "district_code": d["code"],
                "phone": f"+2167399{i + 1:04d}",
                "email": email,
                "data_consent": str(consent).lower(),
                "consented_at": iso(consented_at) if consented_at else "",
                "registered_at": iso(registered_at),
            }
        )
        clean_citizen_ids.append(c_id)

        n_prefs = rng.randint(2, 4)
        chosen_mob = rng.sample([m[0] for m in MOBILITY_TYPES], k=n_prefs)
        for pr, m_code in enumerate(chosen_mob, start=1):
            mob_prefs.append(
                {
                    "citizen_id": c_id,
                    "mobility_type_code": m_code,
                    "priority": pr,
                    "weekly_frequency": rng.randint(1, 14),
                }
            )

    # Inject dirty citizens (invalid emails, missing consented_at, duplicates)
    dirty_citizens = 0
    for k in range(6):
        cid = det_uuid(f"bad-cit-email-{k}")
        citizens.append(
            {
                "citizen_id": cid,
                "analytic_pseudonym": det_pseudonym(seed, cid),
                "last_name": "Invalid",
                "first_name": "User",
                "address": "Synthetic Test Street",
                "district_code": "SOU-MED",
                "phone": f"+2167398000{k}",
                "email": f"not-an-email-{k}",
                "data_consent": "false",
                "consented_at": "",
                "registered_at": iso(now_utc - timedelta(days=30)),
            }
        )
        dirty_citizens += 1
    for k in range(3):
        cid = det_uuid(f"bad-cit-consent-{k}")
        citizens.append(
            {
                "citizen_id": cid,
                "analytic_pseudonym": det_pseudonym(seed, cid),
                "last_name": "ConsentGap",
                "first_name": "Test",
                "address": "Synthetic Test Street",
                "district_code": "SOU-JAW",
                "phone": f"+2167398010{k}",
                "email": f"consent.gap.{k}@example.tn",
                "data_consent": "true",
                "consented_at": "",
                "registered_at": iso(now_utc - timedelta(days=30)),
            }
        )
        dirty_citizens += 1
    for k in range(3):
        citizens.append(dict(citizens[k]))  # exact duplicate
        dirty_citizens += 1

    write_csv(
        output_dir / "citizens.csv",
        [
            "citizen_id",
            "analytic_pseudonym",
            "last_name",
            "first_name",
            "address",
            "district_code",
            "phone",
            "email",
            "data_consent",
            "consented_at",
            "registered_at",
        ],
        citizens,
    )
    write_csv(
        output_dir / "citizen_mobility_preferences.csv",
        ["citizen_id", "mobility_type_code", "priority", "weekly_frequency"],
        mob_prefs,
    )

    consultations: list[dict[str, Any]] = []
    consultation_objs: list[tuple[str, datetime, datetime]] = []
    for i, (title, theme, d_code, pts, est_co2) in enumerate(CONSULTATION_TEMPLATES):
        con_id = det_uuid(f"consultation:{i:02d}")
        opens = now_utc - timedelta(days=175 - i * 13)
        closes = opens + timedelta(days=28)
        consultations.append(
            {
                "consultation_id": con_id,
                "title": title,
                "theme": theme,
                "district_code": d_code or "",
                "opens_at": iso(opens),
                "closes_at": iso(closes),
                "engagement_points": pts,
                "estimated_co2_impact_kg": est_co2,
            }
        )
        consultation_objs.append((con_id, opens, closes))

    write_csv(
        output_dir / "consultations.csv",
        [
            "consultation_id",
            "title",
            "theme",
            "district_code",
            "opens_at",
            "closes_at",
            "engagement_points",
            "estimated_co2_impact_kg",
        ],
        consultations,
    )

    participations: list[dict[str, Any]] = []
    used_pairs: set[tuple[str, str]] = set()
    channels = ["mobile_app", "web", "in_person_workshop", "urban_kiosk"]
    opinions = [
        "Supports cleaner air corridors and reliable shuttle intervals.",
        "Requests wider shaded sidewalks near transit hubs.",
        "Favors transparent emissions dashboards for residents.",
        "Proposes evening waste pickup to curb daytime odors.",
        "Encourages safe cycling lanes connecting schools.",
    ]
    while len(participations) < 1400:
        cid = rng.choice(clean_citizen_ids)
        con_id, opens, closes = rng.choice(consultation_objs)
        if (cid, con_id) in used_pairs:
            continue
        upper = min(closes, now_utc - timedelta(hours=1))
        if upper <= opens:
            continue
        used_pairs.add((cid, con_id))
        span_s = int((upper - opens).total_seconds())
        p_at = opens + timedelta(seconds=rng.randint(60, max(120, span_s - 60)))
        participations.append(
            {
                "participation_id": det_uuid(f"part:{cid}:{con_id}"),
                "citizen_id": cid,
                "consultation_id": con_id,
                "participated_at": iso(p_at),
                "channel": rng.choices(channels, weights=[0.42, 0.30, 0.14, 0.14])[0],
                "summary_opinion": rng.choice(opinions),
            }
        )

    # Inject dirty participations (outside window + duplicates)
    dirty_participations = 0
    for k in range(12):
        con_id, opens, closes = consultation_objs[k % len(consultation_objs)]
        participations.append(
            {
                "participation_id": det_uuid(f"bad-part-win-{k}"),
                "citizen_id": clean_citizen_ids[k],
                "consultation_id": con_id,
                "participated_at": iso(opens - timedelta(days=10)),
                "channel": "web",
                "summary_opinion": "Out-of-window synthetic reject test",
            }
        )
        dirty_participations += 1
    for k in range(8):
        participations.append(dict(participations[k]))
        dirty_participations += 1

    write_csv(
        output_dir / "consultation_participations.csv",
        [
            "participation_id",
            "citizen_id",
            "consultation_id",
            "participated_at",
            "channel",
            "summary_opinion",
        ],
        participations,
    )

    # ~2500 citizen_eco_action rows with Pareto-like weights for compelling Q3 ranking
    eco_weights = [1.0 / ((idx + 3) ** 0.68) for idx in range(len(clean_citizen_ids))]
    eco_actions: list[dict[str, Any]] = []
    val_sources = ["automatic", "sensor", "moderator", "self_reported"]
    for i in range(2500):
        cid = rng.choices(clean_citizen_ids, weights=eco_weights, k=1)[0]
        a_type, (co2_lo, co2_hi), (pt_lo, pt_hi) = rng.choice(ACTION_SPECS)
        p_at = now_utc - timedelta(days=rng.randint(0, 179), hours=rng.randint(1, 22))
        eco_actions.append(
            {
                "action_id": det_uuid(f"eco_action:{i:05d}"),
                "citizen_id": cid,
                "action_type": a_type,
                "performed_at": iso(p_at),
                "co2_saved_kg": round(rng.uniform(co2_lo, co2_hi), 2),
                "awarded_points": rng.randint(pt_lo, pt_hi),
                "validation_source": rng.choices(val_sources, weights=[0.40, 0.25, 0.15, 0.20])[0],
            }
        )
    write_csv(
        output_dir / "citizen_eco_actions.csv",
        [
            "action_id",
            "citizen_id",
            "action_type",
            "performed_at",
            "co2_saved_kg",
            "awarded_points",
            "validation_source",
        ],
        eco_actions,
    )

    # 9. Autonomous fleet domain
    write_csv(
        output_dir / "vehicle_types.csv",
        ["code", "label", "passenger_capacity"],
        [{"code": c, "label": lb, "passenger_capacity": cap} for c, lb, cap in VEHICLE_TYPES],
    )
    write_csv(
        output_dir / "energy_types.csv",
        ["code", "label", "is_renewable"],
        [{"code": c, "label": lb, "is_renewable": str(ren).lower()} for c, lb, ren in ENERGY_TYPES],
    )

    ef_rows: list[dict[str, Any]] = []
    for y in years:
        for e_code, (v25, v26) in BASE_EMISSION_FACTOR.items():
            if y <= 2025:
                val = v25
            elif y == 2026:
                val = v26
            else:
                val = round(v26 * (0.94 ** (y - 2026)), 2)
            ef_rows.append(
                {
                    "energy_type_code": e_code,
                    "valid_year": y,
                    "g_co2_per_km": round(val, 2),
                    "source": f"Neo-Sousse Grid & Fleet LCA {y} (synthetic)",
                }
            )
    write_csv(
        output_dir / "emission_factors.csv",
        ["energy_type_code", "valid_year", "g_co2_per_km", "source"],
        ef_rows,
    )

    op_energies = ["electric", "hydrogen", "solar_electric", "hybrid"]
    v_cap_map = {c: cap for c, _, cap in VEHICLE_TYPES}
    vehicles: list[dict[str, Any]] = []
    for i in range(24):
        vt_code = VEHICLE_TYPES[i % len(VEHICLE_TYPES)][0]
        et_code = op_energies[i % len(op_energies)]
        status = (
            "in_service"
            if i < 16
            else ("charging" if i < 20 else ("maintenance" if i < 22 else "out_of_service"))
        )
        vehicles.append(
            {
                "license_plate": f"NS-AV-{2001 + i}",
                "vehicle_type_code": vt_code,
                "energy_type_code": et_code,
                "status": status,
                "commissioned_at": (now_tunis - timedelta(days=rng.randint(180, 720)))
                .date()
                .isoformat(),
                "range_km": round(rng.uniform(180.0, 420.0), 1),
            }
        )
    write_csv(
        output_dir / "autonomous_vehicles.csv",
        [
            "license_plate",
            "vehicle_type_code",
            "energy_type_code",
            "status",
            "commissioned_at",
            "range_km",
        ],
        vehicles,
    )

    # 4000 trips + 60000 interpolated GPS pings (15 pings/trip)
    trips: list[dict[str, Any]] = []
    st_lookup = {st["code"]: st for st in station_rows}
    st_codes = list(st_lookup.keys())
    pos_path = output_dir / "vehicle_position.jsonl"
    clean_positions = 0
    dirty_positions = {"geo_bounds": 0, "duplicate": 0, "range_violation": 0}
    dup_positions: list[dict[str, Any]] = []

    with pos_path.open("w", encoding="utf-8", newline="\n") as pfh:
        for i in range(4000):
            v = vehicles[rng.randrange(len(vehicles))]
            origin_code = rng.choice(st_codes)
            dest_code = rng.choice([c for c in st_codes if c != origin_code])
            o_st, d_st = st_lookup[origin_code], st_lookup[dest_code]

            direct_km = haversine_km(
                o_st["latitude"], o_st["longitude"], d_st["latitude"], d_st["longitude"]
            )
            distance_km = round(max(1.2, direct_km * rng.uniform(1.18, 1.42)), 3)
            avg_speed = rng.uniform(18.0, 36.0)
            dur_s = max(240, int((distance_km / avg_speed) * 3600))
            departed = now_utc - timedelta(
                days=rng.randint(0, 89), seconds=rng.randint(dur_s + 60, 86000)
            )
            arrived = departed + timedelta(seconds=dur_s)
            if arrived > now_utc:
                arrived = now_utc - timedelta(minutes=5)
                departed = arrived - timedelta(seconds=dur_s)

            tunis_year = departed.astimezone(TUNIS_TZ).year
            cap = v_cap_map[v["vehicle_type_code"]]
            pax = rng.randint(1, cap) if cap > 0 else 0
            energy_kwh = round(distance_km * rng.uniform(0.18, 0.58) * (1.0 + 0.02 * pax), 3)
            trip_id = det_uuid(f"trip:{i:05d}")

            trips.append(
                {
                    "trip_id": trip_id,
                    "license_plate": v["license_plate"],
                    "origin_station_code": origin_code,
                    "destination_station_code": dest_code,
                    "departed_at": iso(departed),
                    "arrived_at": iso(arrived),
                    "distance_km": distance_km,
                    "energy_consumed_kwh": energy_kwh,
                    "total_passengers": pax,
                    "factor_year": tunis_year,
                    "vehicle_energy_code": v["energy_type_code"],
                    "baseline_energy_code": "thermal_reference",
                }
            )

            hdg = round(
                bearing_deg(
                    o_st["latitude"], o_st["longitude"], d_st["latitude"], d_st["longitude"]
                ),
                1,
            )
            start_soc = rng.uniform(45.0, 98.0)
            for step in range(15):
                frac = step / 14.0
                # Deterministic 1s spread per trip+vehicle to minimize PK collisions
                p_ts = departed + timedelta(seconds=int(frac * dur_s))
                lat = (
                    o_st["latitude"]
                    + frac * (d_st["latitude"] - o_st["latitude"])
                    + rng.uniform(-0.0005, 0.0005)
                )
                lon = (
                    o_st["longitude"]
                    + frac * (d_st["longitude"] - o_st["longitude"])
                    + rng.uniform(-0.0005, 0.0005)
                )
                lat = round(min(SOUSSE_LAT_MAX - 0.001, max(SOUSSE_LAT_MIN + 0.001, lat)), 6)
                lon = round(min(SOUSSE_LON_MAX - 0.001, max(SOUSSE_LON_MIN + 0.001, lon)), 6)
                spd = round(
                    max(0.0, avg_speed * (0.3 if step in (0, 14) else rng.uniform(0.85, 1.2))), 1
                )
                soc = round(max(8.0, start_soc - frac * distance_km * 0.45), 1)
                rec = {
                    "ts": iso(p_ts),
                    "license_plate": v["license_plate"],
                    "latitude": lat,
                    "longitude": lon,
                    "speed_kmh": spd,
                    "heading_deg": hdg,
                    "energy_level_pct": soc,
                    "passenger_count": pax,
                }
                pfh.write(json.dumps(rec, separators=(",", ":")) + "\n")
                clean_positions += 1
                if len(dup_positions) < 250 and step == 7 and i % 10 == 0:
                    dup_positions.append(rec)

        # Inject dirty vehicle positions
        for rec in dup_positions:
            pfh.write(json.dumps(rec, separators=(",", ":")) + "\n")
            dirty_positions["duplicate"] += 1
        for k in range(200):
            pfh.write(
                json.dumps(
                    {
                        "ts": iso(now_utc - timedelta(hours=10 + k)),
                        "license_plate": vehicles[k % len(vehicles)]["license_plate"],
                        "latitude": 39.5000,
                        "longitude": 10.6000,
                        "speed_kmh": 25.0,
                        "heading_deg": 90.0,
                        "energy_level_pct": 65.0,
                        "passenger_count": 4,
                    },
                    separators=(",", ":"),
                )
                + "\n"
            )
            dirty_positions["geo_bounds"] += 1
        for k in range(100):
            pfh.write(
                json.dumps(
                    {
                        "ts": iso(now_utc - timedelta(hours=5 + k)),
                        "license_plate": vehicles[k % len(vehicles)]["license_plate"],
                        "latitude": 35.8256,
                        "longitude": 10.6369,
                        "speed_kmh": 22.0,
                        "heading_deg": 410.0,
                        "energy_level_pct": 55.0,
                        "passenger_count": 3,
                    },
                    separators=(",", ":"),
                )
                + "\n"
            )
            dirty_positions["range_violation"] += 1

    # Inject dirty trips
    dirty_trips = 0
    for k in range(20):
        bad = dict(trips[k])
        bad["trip_id"] = det_uuid(f"bad-trip-time-{k}")
        bad["arrived_at"] = bad["departed_at"]
        trips.append(bad)
        dirty_trips += 1
    for k in range(12):
        bad = dict(trips[k + 20])
        bad["trip_id"] = det_uuid(f"bad-trip-dist-{k}")
        bad["distance_km"] = -3.4
        trips.append(bad)
        dirty_trips += 1
    for k in range(5):
        bad = dict(trips[k + 32])
        bad["trip_id"] = det_uuid(f"bad-trip-same-st-{k}")
        bad["destination_station_code"] = bad["origin_station_code"]
        trips.append(bad)
        dirty_trips += 1
    for k in range(10):
        trips.append(dict(trips[k]))
        dirty_trips += 1

    write_csv(
        output_dir / "vehicle_trips.csv",
        [
            "trip_id",
            "license_plate",
            "origin_station_code",
            "destination_station_code",
            "departed_at",
            "arrived_at",
            "distance_km",
            "energy_consumed_kwh",
            "total_passengers",
            "factor_year",
            "vehicle_energy_code",
            "baseline_energy_code",
        ],
        trips,
    )

    manifest = {
        "seed": seed,
        "tier1_real": tier1_real,
        "anchor_utc": iso(now_utc),
        "anchor_tunis": now_tunis.isoformat(),
        "years_covered": years,
        "stuck_sensors": [
            {"sensor_id": sid, "metric_code": mc, "frozen_value": val}
            for sid, mc, val in stuck_targets
        ],
        "retired_sensors": sorted(retired_ids),
        "clean_counts": {
            "districts": len(district_rows),
            "urban_stations": len(station_rows),
            "sensors": len(sensors),
            "sensor_status_history": len(history_rows),
            "sensor_reading": clean_readings_count,
            "technicians": len(tech_rows),
            "technician_certifications": len(cert_rows),
            "interventions": len(interventions) - dirty_interventions,
            "intervention_technicians": len(int_techs),
            "ai_validations": len(ai_vals),
            "citizens": len(clean_citizen_ids),
            "consultations": len(consultations),
            "consultation_participations": len(participations) - dirty_participations,
            "citizen_eco_actions": len(eco_actions),
            "autonomous_vehicles": len(vehicles),
            "vehicle_trips": len(trips) - dirty_trips,
            "vehicle_positions": clean_positions,
        },
        "injected_dirty": {
            "sensor_reading": dirty_reading_counts,
            "interventions": dirty_interventions,
            "citizens": dirty_citizens,
            "consultation_participations": dirty_participations,
            "vehicle_trips": dirty_trips,
            "vehicle_positions": dirty_positions,
        },
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    logger.info(
        "Generated %d clean sensor readings + %d clean vehicle positions into %s",
        clean_readings_count,
        clean_positions,
        output_dir,
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate synthetic Neo-Sousse 2030 Bronze datasets."
    )
    parser.add_argument("--output-dir", type=Path, default=RAW_DATA_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument(
        "--tier1",
        action="store_true",
        help="Use real OSM geo and omit synthetic air_quality/lighting readings.",
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    manifest = generate_all(output_dir=args.output_dir, seed=args.seed, tier1_real=args.tier1)
    print(json.dumps(manifest["clean_counts"], indent=2))


if __name__ == "__main__":
    main()
