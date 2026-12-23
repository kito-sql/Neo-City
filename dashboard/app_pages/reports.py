"""Reports page — provenance, live RBAC audit, EN 13306 terms, and daily air reports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import db_client as db
import pandas as pd
import streamlit as st
import style

prov_df: pd.DataFrame = st.session_state["ns_prov_df"]
identity: dict[str, str] = st.session_state["ns_db_identity"]

with st.container(border=True):
    session_lbl = f"{identity.get('db_user', '—')} (read_only={identity.get('read_only', 'on')})"
    style.render_card_header("Data provenance summary", right_text=session_lbl)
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
        st.dataframe(
            disp_prov,
            hide_index=True,
            width="stretch",
            alt="Tier 1 data provenance table listing loaded rows, rejects, URLs, and limitations",
            column_config={
                "pipeline_name": st.column_config.TextColumn("Pipeline"),
                "source_kind": st.column_config.TextColumn("Source kind"),
                "status": st.column_config.TextColumn("Status"),
                "cumulative_rows_loaded": st.column_config.NumberColumn("Loaded", format="%d"),
                "cumulative_rows_rejected": st.column_config.NumberColumn("Rejected", format="%d"),
                "total_runs": st.column_config.NumberColumn("Runs", format="%d"),
                "finished_at": st.column_config.DatetimeColumn(
                    "Finished (Tunis)", format="YYYY-MM-DD HH:mm", timezone="Africa/Tunis"
                ),
                "source_url": st.column_config.LinkColumn("Source URL"),
                "source_note": st.column_config.TextColumn("Note"),
            },
        )

st.space("small")

c_rbac, c_en = st.columns([1.25, 1.0], gap="medium")

with c_rbac:
    with st.container(border=True, height="stretch"):
        style.render_card_header("RBAC and privacy matrix", right_text="Law No. 2004-63 / INPDP")
        rbac_df = pd.DataFrame(
            [
                {
                    "Role": "role_admin (ns_admin)",
                    "Scope": "DDL, migrations, DBA",
                    "smartcity.citizen": "Full",
                    "Write": "DDL + DML",
                },
                {
                    "Role": "role_etl (ns_etl)",
                    "Scope": "Ingestion and reports",
                    "smartcity.citizen": "Staging / load",
                    "Write": "DML",
                },
                {
                    "Role": "role_analyst (ns_analyst)",
                    "Scope": "SQL research",
                    "smartcity.citizen": "Revoked",
                    "Write": "Read-only",
                },
                {
                    "Role": "role_dashboard (ns_dashboard)",
                    "Scope": "Dashboard",
                    "smartcity.citizen": "Revoked",
                    "Write": "Read-only",
                },
            ]
        )
        st.dataframe(
            rbac_df,
            hide_index=True,
            width="stretch",
            alt="Role-based access control matrix summarizing write and citizen PII privileges",
        )
        with st.expander(
            "Live privilege audit (information_schema)", on_change="rerun"
        ) as exp_priv:
            if exp_priv.open:
                priv_df = db.get_accessible_relations()
                if priv_df.empty:
                    style.render_empty_state("No accessible relations returned.")
                else:
                    cit_row = priv_df[priv_df["table_name"] == "citizen"]
                    if cit_row.empty or not bool(cit_row.iloc[0]["can_select"]):
                        st.success(
                            "Verified: current_user has no direct SELECT on smartcity.citizen.",
                            icon=":material/check_circle:",
                        )
                    else:
                        st.warning("Direct SELECT on smartcity.citizen is visible.")
                    rej_row = priv_df[
                        (priv_df["table_schema"] == "ops") & (priv_df["table_name"] == "etl_reject")
                    ]
                    if not rej_row.empty and bool(rej_row.iloc[0]["can_select"]):
                        st.warning(
                            "Hardening note: ops.etl_reject is still selectable at DB level; "
                            "this UI excludes citizen rows and redacts PII keys defensively.",
                            icon=":material/info:",
                        )
                    st.dataframe(
                        priv_df,
                        hide_index=True,
                        width="stretch",
                        height=280,
                        alt="Live PostgreSQL privileges for the active read-only role",
                    )

with c_en:
    with st.container(border=True, height="stretch"):
        style.render_card_header("Maintenance terminology", right_text="EN 13306")
        en_df = pd.DataFrame(
            [
                {
                    "nature": "predictive",
                    "Class": "Predictive",
                    "Definition": "ML / alert action before failure.",
                },
                {
                    "nature": "corrective",
                    "Class": "Palliative",
                    "Definition": "Temporary fix after alert.",
                },
                {
                    "nature": "curative",
                    "Class": "Curative",
                    "Definition": "Root-cause repair (Q4 baseline).",
                },
            ]
        )
        st.dataframe(
            en_df,
            hide_index=True,
            width="stretch",
            alt="EN 13306 maintenance taxonomy mapping enum values to standard classes",
        )

st.space("small")


def _discover_report_artifacts(reports_dir: Path) -> list[dict[str, str]]:
    if not reports_dir.exists():
        return []
    root = reports_dir.resolve()
    groups: dict[str, dict[str, str]] = {}
    for path in sorted(reports_dir.iterdir(), reverse=True):
        resolved = path.resolve()
        if (
            resolved.is_relative_to(root)
            and resolved.is_file()
            and resolved.suffix.lower() in {".html", ".md", ".json"}
        ):
            entry = groups.setdefault(resolved.stem, {"stem": resolved.stem})
            entry[resolved.suffix.lower().lstrip(".")] = str(resolved)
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
    return paths


with st.container(border=True):
    style.render_card_header("Daily air quality report archive")
    reports_db = db.get_periodic_reports()
    selected_files: dict[str, Path] = {}
    selected_summary: dict[str, Any] | None = None

    if not reports_db.empty:
        labels = [
            f"#{row['report_id']} · {row['report_type']} · "
            f"{pd.Timestamp(row['generated_at']).strftime('%Y-%m-%d %H:%M')}"
            for _idx, row in reports_db.iterrows()
        ]
        chosen_idx = st.selectbox(
            "Report (ops.periodic_report)",
            options=range(len(labels)),
            format_func=lambda i: labels[i],
            key="reports_db_select",
        )
        chosen_row = reports_db.iloc[chosen_idx]
        selected_files = _resolve_companion_paths(str(chosen_row["artifact_path"] or ""))
        if selected_files:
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
                key="reports_disk_select",
            )
            for ext in ("html", "md", "json"):
                if ext in disk_groups[disk_idx]:
                    selected_files[ext] = Path(disk_groups[disk_idx][ext])
            if "json" in selected_files:
                try:
                    selected_summary = json.loads(
                        selected_files["json"].read_text(encoding="utf-8")
                    )
                except (OSError, json.JSONDecodeError):
                    selected_summary = None

    if selected_files or selected_summary:
        dl_cols = st.columns(3, gap="small")
        for col, (ext, label, mime) in zip(
            dl_cols,
            [
                ("html", "Download HTML", "text/html"),
                ("md", "Download Markdown", "text/markdown"),
                ("json", "Download JSON", "application/json"),
            ],
            strict=False,
        ):
            with col:
                if ext in selected_files:
                    st.download_button(
                        label,
                        data=selected_files[ext].read_bytes(),
                        file_name=selected_files[ext].name,
                        mime=mime,
                        width="stretch",
                        key=f"dl_report_{ext}",
                    )
                elif ext == "json" and selected_summary is not None:
                    st.download_button(
                        label,
                        data=json.dumps(selected_summary, indent=2, default=str).encode("utf-8"),
                        file_name="daily_air_quality_summary.json",
                        mime=mime,
                        width="stretch",
                        key="dl_report_json_fallback",
                    )

        tab_md, tab_json = st.tabs(["Preview (Markdown)", "Structured JSON"], on_change="rerun")
        with tab_md:
            st.caption(
                "Previewed as Markdown to avoid executing unescaped HTML from report artifacts; "
                "use Download HTML for the print layout."
            )
            if "md" in selected_files:
                st.markdown(selected_files["md"].read_text(encoding="utf-8", errors="replace"))
            else:
                style.render_empty_state("No Markdown artifact available for this report.")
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
