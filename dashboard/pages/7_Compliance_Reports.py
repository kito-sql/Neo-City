"""Page 7 — Data Provenance, Compliance, EN 13306 & Daily Reports Viewer."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

_DASH_DIR = str(Path(__file__).resolve().parent.parent)
if _DASH_DIR not in sys.path:
    sys.path.insert(0, _DASH_DIR)

import db_client as db  # noqa: E402
import style  # noqa: E402

st.set_page_config(
    page_title="Provenance & Reports | Neo-Sousse 2030",
    page_icon="🛡️",
    layout="wide",
)

style.inject_global_css()
identity = db.get_db_identity()
style.render_sidebar_brand(identity.get("db_user"))
db.render_global_filters()
style.render_sidebar_footer()

style.render_page_header(
    "Data Provenance, Compliance & Reports",
    "Per-source provenance table (open data, modeled CAMS, hybrid proxies, synthetic private), "
    "RBAC privacy controls (Law 2004-63 / INPDP), EN 13306 definitions, and daily report viewer.",
    meta=(
        f"Active session: {identity.get('db_user', '—')}  ·  "
        f"read_only={identity.get('read_only', '—')}"
    ),
)

# ---------------------------------------------------------------------------
# 1. Live Data Provenance Table
# ---------------------------------------------------------------------------
style.render_section("1. Live Data Provenance (ops.v_data_provenance_summary)")
prov_df = db.get_data_provenance_summary()
if prov_df.empty:
    style.render_empty_state("No provenance rows found in ops.v_data_provenance_summary.")
else:
    disp_prov = prov_df[
        [
            "pipeline_name",
            "source_kind",
            "status",
            "cumulative_rows_loaded",
            "cumulative_rows_rejected",
            "total_runs",
            "finished_at",
            "source_url",
            "source_note",
        ]
    ].copy()
    disp_prov["source_kind"] = disp_prov["source_kind"].map(
        lambda k: style.SOURCE_KIND_LABELS.get(str(k), str(k))
    )
    st.dataframe(disp_prov, width="stretch", hide_index=True)

# ---------------------------------------------------------------------------
# 2. Privacy & RBAC Matrix
# ---------------------------------------------------------------------------
style.render_section("2. Privacy-by-Design (Tunisia Law No. 2004-63 / INPDP)")
rbac_df = pd.DataFrame(
    [
        {
            "Role": "role_admin (ns_admin)",
            "Purpose": "DDL, migrations & administration",
            "Citizen PII": "Full (DBA only)",
            "Write": "DDL + DML",
        },
        {
            "Role": "role_etl (ns_etl)",
            "Purpose": "Idempotent ingestion & report generation",
            "Citizen PII": "Staging / load only",
            "Write": "DML on smartcity & ops",
        },
        {
            "Role": "role_analyst (ns_analyst)",
            "Purpose": "SQL analytics & research",
            "Citizen PII": "REVOKED (pseudonymized views)",
            "Write": "None (read-only)",
        },
        {
            "Role": "role_dashboard (ns_dashboard)",
            "Purpose": "Streamlit dashboard (this app)",
            "Citizen PII": "REVOKED (pseudonymized views)",
            "Write": "None (read-only session)",
        },
    ]
)
st.dataframe(rbac_df, width="stretch", hide_index=True)

with st.expander("Live Privilege Audit (information_schema)", expanded=False):
    priv_df = db.get_accessible_relations()
    if priv_df.empty:
        style.render_empty_state("No accessible relations returned.")
    else:
        citizen_row = priv_df[priv_df["table_name"] == "citizen"]
        if citizen_row.empty or not bool(citizen_row.iloc[0]["can_select"]):
            st.success(
                "Verified: current_user has NO direct SELECT privilege on smartcity.citizen "
                "(PII table is completely hidden / revoked for role_dashboard)."
            )
        else:
            st.warning("Direct SELECT on smartcity.citizen is visible; check column privileges.")
        st.dataframe(priv_df, width="stretch", hide_index=True, height=300)

# ---------------------------------------------------------------------------
# 3. EN 13306 Maintenance Terminology
# ---------------------------------------------------------------------------
style.render_section("3. Maintenance Terminology (EN 13306)")
en_df = pd.DataFrame(
    [
        {
            "Enum (nature)": "predictive",
            "EN 13306 Class": "Condition-based / Predictive preventive",
            "Definition": "Proactive action triggered by ML/anomaly alerts before failure.",
        },
        {
            "Enum (nature)": "corrective",
            "EN 13306 Class": "Palliative / Deferred corrective",
            "Definition": "Temporary restoration or recalibration after degradation alert.",
        },
        {
            "Enum (nature)": "curative",
            "EN 13306 Class": "Curative corrective",
            "Definition": "Permanent root-cause repair after outage (Q4 savings baseline).",
        },
    ]
)
st.dataframe(en_df, width="stretch", hide_index=True)

# ---------------------------------------------------------------------------
# 4. Daily Air Quality Report Viewer
# ---------------------------------------------------------------------------
style.render_section("4. Daily Air Quality Report")


def _discover_report_artifacts(reports_dir: Path) -> list[dict[str, str]]:
    if not reports_dir.exists():
        return []
    groups: dict[str, dict[str, str]] = {}
    for path in sorted(reports_dir.iterdir(), reverse=True):
        if path.is_file() and path.suffix.lower() in {".html", ".md", ".json"}:
            entry = groups.setdefault(path.stem, {"stem": path.stem})
            entry[path.suffix.lower().lstrip(".")] = str(path)
    return list(groups.values())


def _resolve_companion_paths(artifact_path_str: str | None) -> dict[str, Path]:
    paths: dict[str, Path] = {}
    if not artifact_path_str:
        return paths
    reports_root = db.DATA_REPORTS_DIR.resolve()
    p = Path(artifact_path_str)
    if not p.is_absolute():
        p = db.PROJECT_ROOT / p
    stem_base = p.parent / p.stem
    for ext in ("html", "md", "json"):
        candidate = Path(f"{stem_base}.{ext}").resolve()
        if candidate.is_relative_to(reports_root) and candidate.is_file():
            paths[ext] = candidate
    p_resolved = p.resolve()
    if (
        p_resolved.is_relative_to(reports_root)
        and p_resolved.is_file()
        and p_resolved.suffix.lower().lstrip(".") in {"html", "md", "json"}
    ):
        paths[p_resolved.suffix.lower().lstrip(".")] = p_resolved
    return paths


reports_db = db.get_periodic_reports()
selected_files: dict[str, Path] = {}
selected_summary: dict | None = None

if not reports_db.empty:
    labels = [
        f"#{row['report_id']} | {row['report_type']} | "
        f"{pd.Timestamp(row['generated_at']).strftime('%Y-%m-%d %H:%M')}"
        for _idx, row in reports_db.iterrows()
    ]
    chosen_idx = st.selectbox(
        "Report (ops.periodic_report)",
        options=range(len(labels)),
        format_func=lambda i: labels[i],
    )
    chosen_row = reports_db.iloc[chosen_idx]
    selected_files = _resolve_companion_paths(str(chosen_row["artifact_path"] or ""))
    raw_sum = chosen_row["summary_json"]
    if isinstance(raw_sum, str):
        try:
            selected_summary = json.loads(raw_sum)
        except json.JSONDecodeError:
            selected_summary = None
    elif isinstance(raw_sum, dict):
        selected_summary = raw_sum

if not selected_files:
    disk_groups = _discover_report_artifacts(db.DATA_REPORTS_DIR)
    if disk_groups:
        disk_idx = st.selectbox(
            "Report artifact (data/reports/)",
            options=range(len(disk_groups)),
            format_func=lambda i: disk_groups[i]["stem"],
        )
        for ext in ("html", "md", "json"):
            if ext in disk_groups[disk_idx]:
                selected_files[ext] = Path(disk_groups[disk_idx][ext])
        if selected_summary is None and "json" in selected_files:
            try:
                selected_summary = json.loads(selected_files["json"].read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                selected_summary = None

if selected_files or selected_summary:
    dl_cols = st.columns(3)
    if "html" in selected_files:
        with dl_cols[0]:
            st.download_button(
                "Download HTML",
                data=selected_files["html"].read_bytes(),
                file_name=selected_files["html"].name,
                mime="text/html",
                width="stretch",
            )
    if "md" in selected_files:
        with dl_cols[1]:
            st.download_button(
                "Download Markdown",
                data=selected_files["md"].read_bytes(),
                file_name=selected_files["md"].name,
                mime="text/markdown",
                width="stretch",
            )
    if "json" in selected_files:
        with dl_cols[2]:
            st.download_button(
                "Download JSON",
                data=selected_files["json"].read_bytes(),
                file_name=selected_files["json"].name,
                mime="application/json",
                width="stretch",
            )
    elif selected_summary is not None:
        with dl_cols[2]:
            st.download_button(
                "Download JSON",
                data=json.dumps(selected_summary, indent=2, default=str).encode("utf-8"),
                file_name="daily_air_quality_summary.json",
                mime="application/json",
                width="stretch",
            )

    tab_html, tab_md, tab_json = st.tabs(["HTML Preview", "Markdown", "JSON"])
    with tab_html:
        if "html" in selected_files:
            st.iframe(
                selected_files["html"].read_text(encoding="utf-8", errors="replace"),
                height=720,
                width="stretch",
            )
        else:
            style.render_empty_state("No HTML artifact available.")
    with tab_md:
        if "md" in selected_files:
            st.markdown(selected_files["md"].read_text(encoding="utf-8", errors="replace"))
        else:
            style.render_empty_state("No Markdown artifact available.")
    with tab_json:
        if selected_summary is not None:
            st.json(selected_summary)
        elif "json" in selected_files:
            st.code(
                selected_files["json"].read_text(encoding="utf-8", errors="replace"),
                language="json",
            )
        else:
            style.render_empty_state("No JSON summary available.")
else:
    style.render_empty_state("No daily air quality report found.")
