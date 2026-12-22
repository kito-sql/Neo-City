"""Cited real-world emission factor reference dataset (Tier 1 Open Data).

Sources verified from public carbon-accounting datasets:
- Tunisia electricity grid intensity: Ember Yearly Electricity Data (via Our World
  in Data / ICN / africa-api): 548 gCO2e/kWh (2024), 545 gCO2e/kWh (2025; ~92%
  natural gas, ~7% renewables). 2026 carries forward the latest published 2025
  value until Ember publishes full-year 2026 figures.
- Thermal passenger car baseline: ADEME Base Empreinte / Impact CO2 operational
  well-to-wheel range (178-220 gCO2e/km); conservative 178.0 gCO2e/km used here.
  (Note: full cradle-to-grave LCA incl. manufacturing is ~142 gCO2e/km avg, while
  operational fuel+upstream is higher.)
- Vehicle energy consumption assumption: 0.22 kWh/km for compact urban EV shuttles.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from neosousse.config import DATA_DIR, TUNIS_TZ

logger = logging.getLogger(__name__)

REAL_RAW_DIR = DATA_DIR / "raw" / "real"

SOURCE_URLS = {
    "ember_tunisia_grid": "https://ember-energy.org/data/yearly-electricity-data/",
    "ademe_base_empreinte": "https://base-empreinte.ademe.fr/",
}

# Explicit gCO2e/km derivation using Tunisia grid carbon intensity (gCO2e/kWh)
# EV shuttle assumption: 0.22 kWh/km; PHEV assumption: 50% EV / 50% thermal WTW;
# Solar PV lifecycle: ~55 gCO2e/kWh * 0.22 kWh/km = 12.1 gCO2e/km;
# Electrolytic green H2 (PV/wind): ~32.0 gCO2e/km (conservative well-to-wheel).
TUNISIA_GRID_G_PER_KWH = {
    2024: 548.0,
    2025: 545.0,
    2026: 545.0,  # Latest published Ember annual figure carried forward
}
EV_KWH_PER_KM = 0.22
THERMAL_BASELINE_G_PER_KM = 178.0
SOLAR_PV_LCA_G_PER_KWH = 55.0
HYDROGEN_GREEN_G_PER_KM = 32.0


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_cited_rows(years: list[int]) -> list[dict[str, Any]]:
    """Build cited emission factor rows matching `smartcity.emission_factor`."""
    rows: list[dict[str, Any]] = []
    for y in years:
        grid_g = TUNISIA_GRID_G_PER_KWH.get(y, TUNISIA_GRID_G_PER_KWH[2026])
        ev_g = round(grid_g * EV_KWH_PER_KM, 3)
        solar_g = round(SOLAR_PV_LCA_G_PER_KWH * EV_KWH_PER_KM, 3)
        hybrid_g = round(0.5 * ev_g + 0.5 * THERMAL_BASELINE_G_PER_KM, 3)
        year_tag = "2025 grid carried" if y >= 2026 else f"{y} grid"
        rows.extend(
            [
                {
                    "energy_type_code": "thermal_reference",
                    "valid_year": y,
                    "g_co2_per_km": THERMAL_BASELINE_G_PER_KM,
                    "source": (
                        "ADEME Base Empreinte WTW thermal baseline (178 gCO2e/km conservative)"
                    ),
                },
                {
                    "energy_type_code": "electric",
                    "valid_year": y,
                    "g_co2_per_km": ev_g,
                    "source": (
                        f"Ember TN grid {grid_g:.0f} g/kWh ({year_tag}) x {EV_KWH_PER_KM} kWh/km"
                    ),
                },
                {
                    "energy_type_code": "hybrid",
                    "valid_year": y,
                    "g_co2_per_km": hybrid_g,
                    "source": (
                        f"50% TN grid EV ({ev_g:.1f}) + 50% ADEME ICE ({THERMAL_BASELINE_G_PER_KM})"
                    ),
                },
                {
                    "energy_type_code": "solar_electric",
                    "valid_year": y,
                    "g_co2_per_km": solar_g,
                    "source": (
                        f"PV LCA {SOLAR_PV_LCA_G_PER_KWH:.0f} g/kWh x {EV_KWH_PER_KM} kWh/km (est.)"
                    ),
                },
                {
                    "energy_type_code": "hydrogen",
                    "valid_year": y,
                    "g_co2_per_km": HYDROGEN_GREEN_G_PER_KM,
                    "source": "Green electrolytic H2 WTW benchmark (~32 gCO2e/km, ADEME/IEA range)",
                },
            ]
        )
    return rows


def write_cited_emission_factors(
    output_dir: Path = REAL_RAW_DIR,
    *,
    years: list[int] | None = None,
) -> dict[str, Any]:
    """Write `emission_factors_cited.csv` and provenance manifest."""
    output_dir.mkdir(parents=True, exist_ok=True)
    current_year = datetime.now(TUNIS_TZ).year
    target_years = sorted(years or {2025, 2026, current_year - 1, current_year})
    rows = build_cited_rows(target_years)

    csv_path = output_dir / "emission_factors_cited.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh, fieldnames=["energy_type_code", "valid_year", "g_co2_per_km", "source"]
        )
        writer.writeheader()
        writer.writerows(rows)

    manifest = {
        "source_kind": "real_open_data",
        "fetched_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "source_urls": SOURCE_URLS,
        "years": target_years,
        "row_count": len(rows),
        "sha256": _sha256_file(csv_path),
        "assumptions": {
            "tunisia_grid_gco2e_per_kwh": TUNISIA_GRID_G_PER_KWH,
            "ev_kwh_per_km": EV_KWH_PER_KM,
            "thermal_baseline_wtw_gco2e_per_km": THERMAL_BASELINE_G_PER_KM,
            "solar_pv_lca_gco2e_per_kwh": SOLAR_PV_LCA_G_PER_KWH,
            "hydrogen_green_wtw_gco2e_per_km": HYDROGEN_GREEN_G_PER_KM,
        },
        "note": (
            "Tunisia electricity grid intensity (Ember: 548 gCO2e/kWh in 2024, "
            "545 gCO2e/kWh in 2025; ~92% natural gas, ~7% renewables) yields ~119.9 gCO2/km "
            "for grid-charged EVs vs 178 gCO2/km ADEME WTW thermal baseline (33% reduction). "
            "Solar-charged EVs reach ~12.1 gCO2/km. Note: 2026 carries forward 2025 Ember factor."
        ),
    }
    manifest_path = output_dir / "reference_factors_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    logger.info("Wrote %d cited emission factors -> %s", len(rows), csv_path)
    return manifest


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    print(json.dumps(write_cited_emission_factors(), indent=2))


if __name__ == "__main__":
    main()
