"""Automated daily air quality report generator for Neo-Sousse 2030.

Produces standalone Markdown, styled HTML, and JSON reports into `data/reports/`
and records report metadata in `ops.periodic_report`.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from jinja2 import Template
from psycopg.types.json import Jsonb

from neosousse.config import REPORTS_DIR, TUNIS_TZ
from neosousse.db import fetch_all_dicts, get_connection

logger = logging.getLogger(__name__)

DISCLAIMER = (
    "Data Provenance Notice (Tier 1 Hybrid): Air quality uses unmodified Copernicus "
    "CAMS hourly model data via Open-Meteo (~11-40 km grid, not street-level sensors); "
    "boundaries/stations use OpenStreetMap Nominatim; emission factors cite Ember/ADEME; "
    "lighting uses an Open-Meteo solar irradiance proxy; citizens, technicians, fleet, "
    "traffic, energy, and waste domains are synthetically generated."
)

HTML_TEMPLATE = Template(
    """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Neo-Sousse 2030 — Daily Air Quality Report ({{ report_date }})</title>
<style>
  :root {
    --bg: #f4f7fa;
    --surface: #ffffff;
    --ink: #162436;
    --muted: #5a6c7d;
    --accent: #0f62fe;
    --teal: #007d79;
    --warn: #d97706;
    --crit: #b91c1c;
    --border: #d8e1eb;
  }
  * { box-sizing: border-box; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--ink);
    margin: 0;
    padding: 32px 20px;
    line-height: 1.5;
  }
  .container { max-width: 1080px; margin: 0 auto; }
  header {
    background: linear-gradient(135deg, #0d2b45 0%, #0f62fe 100%);
    color: #fff;
    padding: 28px 32px;
    border-radius: 12px;
    margin-bottom: 20px;
  }
  header h1 { margin: 0 0 6px; font-size: 1.75rem; }
  header p { margin: 0; opacity: 0.9; font-size: 0.95rem; }
  .banner {
    background: #fff8e1;
    border-left: 4px solid var(--warn);
    padding: 12px 16px;
    border-radius: 6px;
    font-size: 0.88rem;
    margin-bottom: 20px;
  }
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
    gap: 14px;
    margin-bottom: 22px;
  }
  .kpi {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px 18px;
  }
  .kpi .label { font-size: 0.78rem; color: var(--muted); text-transform: uppercase; }
  .kpi .value { font-size: 1.55rem; font-weight: 700; margin-top: 4px; color: var(--ink); }
  .kpi .sub { font-size: 0.82rem; color: var(--muted); margin-top: 2px; }
  section {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 20px 24px;
    margin-bottom: 18px;
  }
  section h2 { margin: 0 0 12px; font-size: 1.15rem; color: #0d2b45; }
  table { width: 100%; border-collapse: collapse; font-size: 0.86rem; }
  th, td { padding: 8px 10px; text-align: left; border-bottom: 1px solid var(--border); }
  th { background: #f0f4f8; font-weight: 600; color: #243b53; }
  .badge-warn {
    background: #fef3c7; color: #92400e; padding: 2px 8px; border-radius: 99px; font-size: 0.75rem;
  }
  .badge-crit {
    background: #fee2e2; color: #991b1b; padding: 2px 8px; border-radius: 99px; font-size: 0.75rem;
  }
  .badge-frozen {
    background: #e0e7ff; color: #3730a3; padding: 2px 8px; border-radius: 99px; font-size: 0.75rem;
  }
  footer { text-align: center; color: var(--muted); font-size: 0.8rem; margin-top: 20px; }
</style>
</head>
<body>
<div class="container">
  <header>
    <h1>Neo-Sousse 2030 — Daily Air Quality Report</h1>
    <p>
      Reporting window: {{ period_start }} to {{ period_end }} (Africa/Tunis)
      &middot; Generated {{ generated_at }}
    </p>
  </header>
  <div class="banner">{{ disclaimer }}</div>

  <div class="kpi-grid">
    <div class="kpi">
      <div class="label">Worst District (24h AQI)</div>
      <div class="value">{{ worst_24h.district_name if worst_24h else "N/A" }}</div>
      <div class="sub">
        Avg AQI {{ worst_24h.avg_aqi if worst_24h else "-" }}
        &middot; PM2.5 {{ worst_24h.avg_pm25 if worst_24h else "-" }} ug/m3
      </div>
    </div>
    <div class="kpi">
      <div class="label">Cleanest District (24h AQI)</div>
      <div class="value">{{ best_24h.district_name if best_24h else "N/A" }}</div>
      <div class="sub">
        Avg AQI {{ best_24h.avg_aqi if best_24h else "-" }}
        &middot; PM2.5 {{ best_24h.avg_pm25 if best_24h else "-" }} ug/m3
      </div>
    </div>
    <div class="kpi">
      <div class="label">Frozen Sensors (I4)</div>
      <div class="value">{{ frozen_sensor_count }}</div>
      <div class="sub">{{ spike_count }} high/low Z-score spikes (last 7d)</div>
    </div>
    <div class="kpi">
      <div class="label">Predictive Maint. (Month)</div>
      <div class="value">{{ maint.predictive_count if maint else 0 }}</div>
      <div class="sub">
        Savings {{ maint.total_savings_tnd if maint else 0 }} TND
        &middot; CO2 {{ maint.total_co2_saved_kg if maint else 0 }} kg
      </div>
    </div>
  </div>

  <section>
    <h2>1. District Air Quality Ranking: Last 24h vs 7-Day Baseline (Q1)</h2>
    <table>
      <thead>
        <tr>
          <th>Rank</th><th>District</th><th>24h Avg AQI</th><th>7d Avg AQI</th>
          <th>Delta</th><th>24h PM2.5</th><th>24h NO2</th><th>Exceedance Hrs</th>
        </tr>
      </thead>
      <tbody>
        {% for row in district_comparison %}
        <tr>
          <td>{{ row.rank_24h }}</td>
          <td>
            {{ row.district_name }}{% if row.is_metro_extension %}
            <small>(metro ext.)</small>{% endif %}
          </td>
          <td>{{ row.aqi_24h }}</td>
          <td>{{ row.aqi_7d }}</td>
          <td>{{ "%+.2f"|format(row.aqi_delta) if row.aqi_delta is not none else "-" }}</td>
          <td>{{ row.pm25_24h }}</td>
          <td>{{ row.no2_24h }}</td>
          <td>{{ row.exceedance_hours_24h }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
  </section>

  <section>
    <h2>2. Threshold Exceedances (Last 24h)</h2>
    {% if exceedances %}
    <table>
      <thead>
        <tr>
          <th>District</th><th>Metric</th><th>Readings &ge; Warn</th>
          <th>Readings &ge; Crit</th><th>Max Value</th><th>Severity</th>
        </tr>
      </thead>
      <tbody>
        {% for ex in exceedances %}
        <tr>
          <td>{{ ex.district_name }}</td>
          <td>{{ ex.metric_code }} ({{ ex.unit }})</td>
          <td>{{ ex.warn_count }}</td>
          <td>{{ ex.crit_count }}</td>
          <td>{{ ex.max_value }}</td>
          <td>
            {% if ex.crit_count > 0 %}<span class="badge-crit">CRITICAL</span>
            {% else %}<span class="badge-warn">WARNING</span>{% endif %}
          </td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
    {% else %}
    <p>No threshold exceedances recorded in the last 24 hours.</p>
    {% endif %}
  </section>

  <section>
    <h2>3. Anomalous &amp; Stuck/Frozen Sensors (I4 — Last 7 Days)</h2>
    {% if anomalies %}
    <table>
      <thead>
        <tr>
          <th>Bucket (UTC)</th><th>District</th><th>Metric</th>
          <th>Type</th><th>Value</th><th>Z-Score</th>
        </tr>
      </thead>
      <tbody>
        {% for an in anomalies %}
        <tr>
          <td>{{ an.bucket }}</td>
          <td>{{ an.district_name }}</td>
          <td>{{ an.metric_code }}</td>
          <td>
            {% if an.anomaly_type == 'frozen_sensor' %}
            <span class="badge-frozen">frozen_sensor</span>
            {% else %}<span class="badge-warn">{{ an.anomaly_type }}</span>{% endif %}
          </td>
          <td>{{ an.value }} {{ an.unit }}</td>
          <td>{{ an.z_score if an.z_score is not none else "N/A" }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
    {% else %}
    <p>No anomalies detected in the last 7 days.</p>
    {% endif %}
  </section>

  <section>
    <h2>4. Predictive Maintenance Alerts &amp; Current-Month ROI (Q4)</h2>
    {% if recent_predictive %}
    <table>
      <thead>
        <tr>
          <th>Started (Tunis)</th><th>District</th><th>Sensor Type</th>
          <th>Status</th><th>Cost (TND)</th><th>Savings (TND)</th>
        </tr>
      </thead>
      <tbody>
        {% for m in recent_predictive %}
        <tr>
          <td>{{ m.started_at_tunis }}</td>
          <td>{{ m.district_name }}</td>
          <td>{{ m.sensor_type_code }}</td>
          <td>{{ m.status }}</td>
          <td>{{ m.cost_tnd }}</td>
          <td>{{ m.savings_tnd }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
    {% else %}
    <p>No predictive interventions logged in the current period.</p>
    {% endif %}
  </section>

  <section>
    <h2>5. ETL Data Quality &amp; Provenance Summary</h2>
    {% if provenance %}
    <table>
      <thead><tr><th>Pipeline</th><th>Kind</th><th>Loaded</th><th>Rejected</th><th>Source</th></tr></thead>
      <tbody>
        {% for p in provenance %}
        <tr>
          <td>{{ p.pipeline_name }}</td>
          <td>{{ p.source_kind }}</td>
          <td>{{ p.cumulative_rows_loaded }}</td>
          <td>{{ p.cumulative_rows_rejected }}</td>
          <td>{{ p.source_url or "local synthetic" }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
    {% endif %}
    {% if latest_etl %}
    <p>
      Latest ETL Run #{{ latest_etl.etl_run_id }}
      &middot; Status: <strong>{{ latest_etl.status }}</strong> &middot;
    Read: {{ latest_etl.rows_read }} | Loaded: {{ latest_etl.rows_loaded }} |
    Rejected: {{ latest_etl.rows_rejected }} | Duplicated: {{ latest_etl.rows_duplicated }}</p>
    {% if reject_summary %}
    <table>
      <thead><tr><th>Rule Code</th><th>Source File</th><th>Rejected Count</th></tr></thead>
      <tbody>
        {% for r in reject_summary %}
        <tr><td>{{ r.rule_code }}</td><td>{{ r.source_file }}</td><td>{{ r.reject_count }}</td></tr>
        {% endfor %}
      </tbody>
    </table>
    {% endif %}
    {% else %}
    <p>No ETL runs recorded.</p>
    {% endif %}
  </section>

  <footer>Neo-Sousse 2030 Smart City Analytics Platform &middot; Automated Report Engine</footer>
</div>
</body>
</html>
"""
)


def _json_default(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    return str(obj)


def _to_float(val: Any) -> float | None:
    if val is None:
        return None
    return float(val)


def _render_markdown(payload: dict[str, Any]) -> str:
    lines: list[str] = [
        f"# Neo-Sousse 2030 — Daily Air Quality Report ({payload['report_date']})",
        "",
        f"> **{payload['disclaimer']}**",
        "",
        f"- **Reporting window (Africa/Tunis):** "
        f"`{payload['period_start']}` → `{payload['period_end']}`",
        f"- **Generated at (UTC):** `{payload['generated_at']}`",
        "",
        "## 1. District Air Quality Ranking: 24h vs 7d (Q1)",
        "",
        "| Rank | District | 24h Avg AQI | 7d Avg AQI | Delta "
        "| 24h PM2.5 | 24h NO2 | Exceedance Hrs |",
        "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in payload["district_comparison"]:
        delta_s = f"{r['aqi_delta']:+.2f}" if r["aqi_delta"] is not None else "-"
        ext = " *(metro ext.)*" if r["is_metro_extension"] else ""
        lines.append(
            f"| {r['rank_24h']} | {r['district_name']}{ext} | {r['aqi_24h']} | {r['aqi_7d']} | "
            f"{delta_s} | {r['pm25_24h']} | {r['no2_24h']} | {r['exceedance_hours_24h']} |"
        )

    lines.extend(["", "## 2. Threshold Exceedances (Last 24h)", ""])
    if payload["exceedances"]:
        lines.append("| District | Metric | Warn Count | Crit Count | Max Value |")
        lines.append("| --- | --- | ---: | ---: | ---: |")
        for ex in payload["exceedances"]:
            lines.append(
                f"| {ex['district_name']} | `{ex['metric_code']}` ({ex['unit']}) | "
                f"{ex['warn_count']} | {ex['crit_count']} | {ex['max_value']} |"
            )
    else:
        lines.append("No threshold exceedances recorded in the last 24 hours.")

    lines.extend(
        [
            "",
            "## 3. Anomalous & Stuck/Frozen Sensors (I4 — Last 7 Days)",
            "",
            f"- Distinct frozen sensors detected: **{payload['frozen_sensor_count']}**",
            f"- High/low Z-score spikes detected: **{payload['spike_count']}**",
            "",
        ]
    )
    if payload["anomalies"]:
        lines.append("| Bucket (UTC) | District | Metric | Type | Value | Z-Score |")
        lines.append("| --- | --- | --- | --- | ---: | ---: |")
        for an in payload["anomalies"][:20]:
            z_s = f"{an['z_score']:.2f}" if an["z_score"] is not None else "N/A"
            lines.append(
                f"| `{an['bucket']}` | {an['district_name']} | `{an['metric_code']}` | "
                f"`{an['anomaly_type']}` | {an['value']} {an['unit']} | {z_s} |"
            )

    lines.extend(["", "## 4. Predictive Maintenance Summary (Q4 — Current Month)", ""])
    m = payload["predictive_maintenance"]
    if m:
        lines.extend(
            [
                f"- Predictive interventions: **{m['predictive_count']}** "
                f"(validated: **{m['validated_count']}**)",
                f"- Total avoided-cost savings: **{m['total_savings_tnd']} TND** "
                f"({m['avg_savings_pct']}% vs curative baseline)",
                f"- Total CO2 saved vs failure baseline: **{m['total_co2_saved_kg']} kg**",
                "",
            ]
        )

    lines.extend(["## 5. ETL Data Quality Summary", ""])
    etl = payload["latest_etl"]
    if etl:
        lines.append(
            f"- Latest Run `#{etl['etl_run_id']}` (`{etl['status']}`): "
            f"read `{etl['rows_read']}`, loaded `{etl['rows_loaded']}`, "
            f"rejected `{etl['rows_rejected']}`, duplicated `{etl['rows_duplicated']}`."
        )
        if payload["reject_summary"]:
            lines.extend(["", "| Rule Code | Source File | Count |", "| --- | --- | ---: |"])
            for r in payload["reject_summary"]:
                lines.append(f"| `{r['rule_code']}` | `{r['source_file']}` | {r['reject_count']} |")
    return "\n".join(lines) + "\n"


def generate_daily_air_quality_report(
    *,
    output_dir: Path = REPORTS_DIR,
    ref_ts: datetime | None = None,
) -> dict[str, Any]:
    """Generate MD, HTML, and JSON daily air quality reports and log to `ops.periodic_report`."""
    output_dir.mkdir(parents=True, exist_ok=True)
    now_utc = (ref_ts or datetime.now(UTC)).astimezone(UTC)
    now_tunis = now_utc.astimezone(TUNIS_TZ)
    period_start_utc = now_utc - timedelta(hours=24)
    report_date = now_tunis.strftime("%Y%m%d")

    # Query analytics strictly via read-only dashboard role (zero citizen PII exposure!)
    with get_connection("dashboard", autocommit=True) as conn:
        q1_24h = fetch_all_dicts(
            conn, "SELECT * FROM smartcity.fn_q1_polluted_zones(%s, 24)", (now_utc,)
        )
        q1_7d = fetch_all_dicts(
            conn, "SELECT * FROM smartcity.fn_q1_polluted_zones(%s, 168)", (now_utc,)
        )

        exceedances = fetch_all_dicts(
            conn,
            """
            SELECT
                d.name AS district_name,
                mt.code AS metric_code,
                mt.unit,
                COUNT(*) FILTER (
                    WHERE mt.warn_threshold IS NOT NULL AND sr.value >= mt.warn_threshold
                )::integer AS warn_count,
                COUNT(*) FILTER (
                    WHERE mt.crit_threshold IS NOT NULL AND sr.value >= mt.crit_threshold
                )::integer AS crit_count,
                ROUND(MAX(sr.value)::numeric, 2) AS max_value
            FROM smartcity.sensor_reading sr
            JOIN smartcity.sensor s       ON s.sensor_id = sr.sensor_id
            JOIN smartcity.sensor_type st ON st.sensor_type_id = s.sensor_type_id
            JOIN smartcity.metric_type mt ON mt.metric_type_id = sr.metric_type_id
            JOIN smartcity.district d     ON d.district_id = s.district_id
            WHERE st.code = 'air_quality'
              AND sr.data_quality IN ('valid', 'recalibrated')
              AND sr.ts >= %s
              AND sr.ts <= %s
              AND mt.warn_threshold IS NOT NULL
              AND sr.value >= mt.warn_threshold
            GROUP BY d.name, mt.code, mt.unit
            ORDER BY crit_count DESC, warn_count DESC, d.name
            """,
            (period_start_utc, now_utc),
        )

        frozen_distinct = fetch_all_dicts(
            conn,
            """
            SELECT COUNT(DISTINCT (sensor_id, metric_code))::integer AS cnt
            FROM smartcity.v_i4_sensor_anomalies
            WHERE anomaly_type = 'frozen_sensor'
              AND bucket >= %s
            """,
            (now_utc - timedelta(days=7),),
        )
        spike_distinct = fetch_all_dicts(
            conn,
            """
            SELECT COUNT(*)::integer AS cnt
            FROM smartcity.v_i4_sensor_anomalies
            WHERE anomaly_type IN ('high_spike', 'low_spike')
              AND bucket >= %s
            """,
            (now_utc - timedelta(days=7),),
        )
        anomalies_frozen = fetch_all_dicts(
            conn,
            """
            SELECT DISTINCT ON (sensor_id, metric_code)
                bucket::text AS bucket,
                sensor_id::text AS sensor_id,
                district_name,
                metric_code,
                unit,
                anomaly_type,
                value,
                z_score
            FROM smartcity.v_i4_sensor_anomalies
            WHERE anomaly_type = 'frozen_sensor'
              AND bucket >= %s
            ORDER BY sensor_id, metric_code, bucket DESC
            """,
            (now_utc - timedelta(days=7),),
        )
        anomalies_spikes = fetch_all_dicts(
            conn,
            """
            SELECT
                bucket::text AS bucket,
                sensor_id::text AS sensor_id,
                district_name,
                metric_code,
                unit,
                anomaly_type,
                value,
                z_score
            FROM smartcity.v_i4_sensor_anomalies
            WHERE anomaly_type IN ('high_spike', 'low_spike')
              AND bucket >= %s
            ORDER BY bucket DESC, ABS(COALESCE(z_score, 0)) DESC
            LIMIT 12
            """,
            (now_utc - timedelta(days=7),),
        )

        q4_rows = fetch_all_dicts(
            conn, "SELECT * FROM smartcity.fn_q4_predictive_interventions(%s)", (now_utc,)
        )
        recent_predictive = fetch_all_dicts(
            conn,
            """
            SELECT
                to_char(started_at_tunis, 'YYYY-MM-DD HH24:MI') AS started_at_tunis,
                district_name,
                sensor_type_code,
                status,
                cost_tnd,
                savings_tnd
            FROM smartcity.v_intervention_enriched
            WHERE nature = 'predictive'
              AND status <> 'cancelled'
            ORDER BY started_at DESC
            LIMIT 10
            """,
        )

        latest_etl_rows = fetch_all_dicts(
            conn,
            """
            SELECT etl_run_id, pipeline_name, source_kind, status, rows_read,
                   rows_loaded, rows_rejected, rows_duplicated, source_checksum, finished_at
            FROM ops.etl_run
            WHERE rows_rejected > 0 OR pipeline_name = 'neosousse_synthetic_private'
            ORDER BY etl_run_id DESC
            LIMIT 1
            """,
        )
        provenance_rows = fetch_all_dicts(
            conn,
            """
            SELECT pipeline_name, source_kind, cumulative_rows_loaded,
                   cumulative_rows_rejected, source_url, source_note, finished_at
            FROM ops.v_data_provenance_summary
            ORDER BY etl_run_id
            """,
        )
        latest_etl = latest_etl_rows[0] if latest_etl_rows else None
        reject_summary: list[dict[str, Any]] = []
        if latest_etl:
            reject_summary = fetch_all_dicts(
                conn,
                """
                SELECT rule_code, source_file, COUNT(*)::integer AS reject_count
                FROM ops.etl_reject
                WHERE etl_run_id = %s
                GROUP BY rule_code, source_file
                ORDER BY reject_count DESC
                """,
                (latest_etl["etl_run_id"],),
            )

    q7_by_code = {r["district_code"]: r for r in q1_7d}
    district_comparison: list[dict[str, Any]] = []
    for r in q1_24h:
        r7 = q7_by_code.get(r["district_code"], {})
        a24 = _to_float(r.get("avg_aqi"))
        a7 = _to_float(r7.get("avg_aqi"))
        district_comparison.append(
            {
                "rank_24h": int(r["pollution_rank"]),
                "district_code": r["district_code"],
                "district_name": r["district_name"],
                "is_metro_extension": bool(r["is_metro_extension"]),
                "aqi_24h": round(a24, 2) if a24 is not None else None,
                "aqi_7d": round(a7, 2) if a7 is not None else None,
                "aqi_delta": round(a24 - a7, 2) if (a24 is not None and a7 is not None) else None,
                "pm25_24h": _to_float(r.get("avg_pm25")),
                "no2_24h": _to_float(r.get("avg_no2")),
                "exceedance_hours_24h": int(r["exceedance_hours"]),
            }
        )

    worst_24h = q1_24h[0] if q1_24h else None
    best_24h = q1_24h[-1] if q1_24h else None
    anomalies_combined = anomalies_frozen + anomalies_spikes

    payload: dict[str, Any] = {
        "report_type": "daily_air_quality",
        "report_date": report_date,
        "period_start": period_start_utc.astimezone(TUNIS_TZ).isoformat(),
        "period_end": now_tunis.isoformat(),
        "generated_at": now_utc.isoformat(),
        "disclaimer": DISCLAIMER,
        "worst_24h": worst_24h,
        "best_24h": best_24h,
        "district_comparison": district_comparison,
        "exceedances": exceedances,
        "frozen_sensor_count": frozen_distinct[0]["cnt"] if frozen_distinct else 0,
        "spike_count": spike_distinct[0]["cnt"] if spike_distinct else 0,
        "anomalies": anomalies_combined,
        "predictive_maintenance": q4_rows[0] if q4_rows else None,
        "recent_predictive": recent_predictive,
        "latest_etl": latest_etl,
        "provenance": provenance_rows,
        "reject_summary": reject_summary,
    }

    md_text = _render_markdown(payload)
    html_text = HTML_TEMPLATE.render(
        report_date=report_date,
        period_start=payload["period_start"],
        period_end=payload["period_end"],
        generated_at=payload["generated_at"],
        disclaimer=DISCLAIMER,
        worst_24h=worst_24h,
        best_24h=best_24h,
        frozen_sensor_count=payload["frozen_sensor_count"],
        spike_count=payload["spike_count"],
        maint=payload["predictive_maintenance"],
        district_comparison=district_comparison,
        exceedances=exceedances,
        anomalies=anomalies_combined,
        recent_predictive=recent_predictive,
        latest_etl=latest_etl,
        provenance=provenance_rows,
        reject_summary=reject_summary,
    )
    json_text = json.dumps(payload, indent=2, default=_json_default)

    md_path = output_dir / f"daily_air_quality_{report_date}.md"
    html_path = output_dir / f"daily_air_quality_{report_date}.html"
    json_path = output_dir / f"daily_air_quality_{report_date}.json"

    md_path.write_text(md_text, encoding="utf-8")
    html_path.write_text(html_text, encoding="utf-8")
    json_path.write_text(json_text, encoding="utf-8")

    # Stable latest aliases for dashboard & compliance viewer
    (output_dir / "daily_air_quality_latest.md").write_text(md_text, encoding="utf-8")
    (output_dir / "daily_air_quality_latest.html").write_text(html_text, encoding="utf-8")
    (output_dir / "daily_air_quality_latest.json").write_text(json_text, encoding="utf-8")

    # Persist metadata in ops.periodic_report via ETL role
    summary_json = json.loads(
        json.dumps(
            {
                "report_date": report_date,
                "worst_district_24h": worst_24h["district_name"] if worst_24h else None,
                "worst_aqi_24h": worst_24h["avg_aqi"] if worst_24h else None,
                "best_district_24h": best_24h["district_name"] if best_24h else None,
                "best_aqi_24h": best_24h["avg_aqi"] if best_24h else None,
                "exceedance_groups": len(exceedances),
                "frozen_sensor_count": payload["frozen_sensor_count"],
                "spike_count": payload["spike_count"],
                "artifacts": {
                    "markdown": str(md_path),
                    "html": str(html_path),
                    "json": str(json_path),
                },
            },
            default=_json_default,
        )
    )
    etl_run_id = latest_etl["etl_run_id"] if latest_etl else None
    with get_connection("etl", autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO ops.periodic_report (
                    report_type, period_start, period_end, generated_at,
                    artifact_path, summary_json, etl_run_id
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING report_id
                """,
                (
                    "daily_air_quality",
                    period_start_utc,
                    now_utc,
                    now_utc,
                    str(html_path),
                    Jsonb(summary_json),
                    etl_run_id,
                ),
            )
            report_id = int(cur.fetchone()[0])

    logger.info("Generated daily air quality report #%d -> %s", report_id, html_path)
    return {
        "report_id": report_id,
        "markdown_path": str(md_path),
        "html_path": str(html_path),
        "json_path": str(json_path),
        "summary": summary_json,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate the daily Neo-Sousse air quality report."
    )
    parser.add_argument("--once", action="store_true", help="Run once immediately and exit.")
    parser.add_argument("--output-dir", type=Path, default=REPORTS_DIR)
    parser.add_argument(
        "--ref-ts", type=str, default=None, help="Optional ISO-8601 reference timestamp."
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    ref_dt = datetime.fromisoformat(args.ref_ts.replace("Z", "+00:00")) if args.ref_ts else None
    result = generate_daily_air_quality_report(output_dir=args.output_dir, ref_ts=ref_dt)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
