"""Analytics page — I6 index, I1 lag heatmap, I4 anomalies, ETL audit, and live SQL."""

from __future__ import annotations

import db_client as db
import pandas as pd
import streamlit as st
import style

filters: db.GlobalFilters = st.session_state["ns_active_filters"]
prov_df: pd.DataFrame = st.session_state["ns_prov_df"]

tab_i6, tab_i1, tab_i4, tab_etl, tab_sql = st.tabs(
    ["Sustainability (I6)", "Lag correlation (I1)", "Anomalies (I4)", "ETL", "SQL"],
    on_change="rerun",
)

with tab_i6:
    with st.container(border=True):
        style.render_card_header(
            "District sustainability index (I6)",
            right_text="5 equal pillars (PERCENT_RANK over 6 districts)",
        )
        i6_df = db.get_i6_sustainability_index(filters.district_ids)
        if i6_df.empty:
            style.render_empty_state("No I6 sustainability index records found.")
        else:
            p_df = (
                pd.DataFrame(
                    {
                        "district_name": i6_df["district_name"],
                        "sustainability_index": i6_df["sustainability_index"],
                        "Air quality": i6_df["air_quality_score"] * 0.20,
                        "Sensor uptime": i6_df["sensor_uptime_score"] * 0.20,
                        "Predictive maint.": i6_df["predictive_maintenance_score"] * 0.20,
                        "Fleet CO2": i6_df["fleet_co2_score"] * 0.20,
                        "Citizen engagement": i6_df["citizen_engagement_score"] * 0.20,
                    }
                )
                .sort_values("sustainability_index", ascending=True)
                .drop(columns=["sustainability_index"])
            )
            p_cols = [
                ("Air quality", "Air quality", style.PALETTE["primary"]),
                ("Sensor uptime", "Sensor uptime", style.PALETTE["blue"]),
                ("Predictive maint.", "Predictive maint.", style.PALETTE["amber"]),
                ("Fleet CO2", "Fleet CO2", "#0891B2"),
                ("Citizen engagement", "Citizen engagement", style.PALETTE["slate"]),
            ]
            spec_i6 = style.echarts_bar(
                p_df,
                x_col="district_name",
                y_series=p_cols,
                horizontal=True,
                stacked=True,
                y_name="Score (0–100)",
                y_max=105,
            )
            st.echarts_chart(
                spec_i6,
                height=300,
                alt=(
                    "Stacked bar chart decomposing each district I6 sustainability score "
                    "into five equal pillars"
                ),
            )
            st.caption(
                "View v_i6_district_sustainability_index anchors on PostgreSQL now() "
                "(7d AQ, 30d SLA) and credits cross-district trips to both endpoint districts."
            )
            st.dataframe(
                i6_df,
                hide_index=True,
                width="stretch",
                alt="I6 composite district sustainability index and pillar scores",
            )
            st.download_button(
                "Export CSV",
                data=i6_df.to_csv(index=False).encode("utf-8"),
                file_name="i6_district_sustainability_index.csv",
                mime="text/csv",
                size="small",
                key="dl_i6_csv",
            )

with tab_i1:
    with st.container(border=True):
        h_l, h_r = st.columns([2.2, 1.0], vertical_alignment="center")
        with h_l:
            style.render_card_header(
                "Traffic-to-pollution lag correlation (I1)",
                right_text="Pearson r(flow t−lag, pollutant t)",
            )
        with h_r:
            poll_choice = st.segmented_control(
                "Pollutant",
                options=["NO2", "PM2.5"],
                default="NO2",
                required=True,
                key="i1_poll_choice",
                label_visibility="collapsed",
                width="stretch",
            )
        i1_df = db.get_i1_traffic_pollution_lag(filters.district_ids)
        if i1_df.empty:
            style.render_empty_state("No I1 lag correlation data available.")
        else:
            y_col = "corr_flow_no2" if poll_choice == "NO2" else "corr_flow_pm25"
            piv = i1_df.pivot(index="district_name", columns="lag_hours", values=y_col)
            x_labels = [f"{c} h" for c in piv.columns.tolist()]
            y_labels = piv.index.tolist()
            triples = []
            for yi, dname in enumerate(y_labels):
                for xi, lag_c in enumerate(piv.columns.tolist()):
                    val = piv.loc[dname, lag_c]
                    num = round(float(val), 3) if pd.notna(val) else 0.0
                    triples.append(
                        {
                            "value": [xi, yi, num],
                            "label": {
                                "show": True,
                                "formatter": f"{num:+.3f}" if pd.notna(val) else "—",
                                "color": "#FFFFFF" if abs(num) >= 0.55 else style.PALETTE["ink"],
                                "fontSize": 12,
                                "fontWeight": 600,
                            },
                        }
                    )
            hm_spec = style.echarts_heatmap(
                x_labels=x_labels,
                y_labels=y_labels,
                triples=triples,
                vmin=-1.0,
                vmax=1.0,
                colors=["#1D4ED8", "#F1F5F9", "#DC2626"],
            )
            st.echarts_chart(
                hm_spec,
                height=max(260, 44 * len(y_labels) + 56),
                alt=(
                    "Heatmap of Pearson correlation between lagged traffic flow and "
                    f"{poll_choice} by district"
                ),
            )
            st.caption(
                "Regional CAMS dispersion (~11–40 km grid): NO2 peaks positively at lag 1 h, "
                "while coastal PM2.5 tracks regional meteorology."
            )
            st.dataframe(
                i1_df,
                hide_index=True,
                width="stretch",
                alt="I1 traffic-pollution lag correlation table by district and lag hour",
            )

with tab_i4:
    cnt_df = db.get_i4_anomaly_counts(filters.district_ids)
    frozen_cnt = (
        int(cnt_df.loc[cnt_df["anomaly_type"] == "frozen_sensor", "anomaly_count"].sum())
        if not cnt_df.empty
        else 0
    )
    high_cnt = (
        int(cnt_df.loc[cnt_df["anomaly_type"] == "high_spike", "anomaly_count"].sum())
        if not cnt_df.empty
        else 0
    )
    low_cnt = (
        int(cnt_df.loc[cnt_df["anomaly_type"] == "low_spike", "anomaly_count"].sum())
        if not cnt_df.empty
        else 0
    )
    total_anom = frozen_cnt + high_cnt + low_cnt

    style.render_kpi_row(
        [
            {
                "label": "Frozen sensor alerts",
                "value": f"{frozen_cnt:,}",
                "note": "STDDEV = 0 flatline check",
                "tone": "bad" if frozen_cnt > 0 else "good",
            },
            {
                "label": "High spikes (z > +3)",
                "value": f"{high_cnt:,}",
                "note": "Rolling 7d baseline",
                "tone": "warn" if high_cnt > 0 else "good",
            },
            {
                "label": "Low spikes (z < −3)",
                "value": f"{low_cnt:,}",
                "note": "Rolling 7d baseline",
            },
        ]
    )
    st.space("small")

    with st.container(border=True):
        all_types = sorted(cnt_df["anomaly_type"].unique().tolist()) if not cnt_df.empty else []
        selected_types = st.pills(
            "Filter anomaly type",
            options=all_types or ["high_spike", "low_spike", "frozen_sensor"],
            default=all_types or None,
            selection_mode="multi",
            key="i4_type_pills",
        )
        anom_df = db.get_i4_sensor_anomalies(
            filters.district_ids,
            anomaly_types=tuple(selected_types) if selected_types else None,
            limit=400,
        )
        matching_total = (
            int(cnt_df.loc[cnt_df["anomaly_type"].isin(selected_types), "anomaly_count"].sum())
            if selected_types and not cnt_df.empty
            else total_anom
        )
        if anom_df.empty:
            style.render_empty_state("No anomalies match the selected districts and types.")
        else:
            st.caption(
                f"Newest {len(anom_df):,} of {matching_total:,} matching anomalies "
                "(90 days ending now(); estimated lighting proxy excluded)."
            )
            st.dataframe(
                anom_df,
                hide_index=True,
                width="stretch",
                height=360,
                alt="Detected sensor Z-score spikes and frozen sensor anomalies",
                column_config={
                    "bucket": st.column_config.DatetimeColumn(
                        "Hour (Tunis)", format="YYYY-MM-DD HH:mm", timezone="Africa/Tunis"
                    ),
                    "z_score": st.column_config.NumberColumn("Z-score", format="%.2f"),
                },
            )
            st.download_button(
                "Export CSV",
                data=anom_df.to_csv(index=False).encode("utf-8"),
                file_name="i4_sensor_anomalies_slice.csv",
                mime="text/csv",
                size="small",
                key="dl_i4_csv",
            )

with tab_etl:
    with st.container(border=True):
        style.render_card_header("ETL runs and reconciliation", right_text="ops.etl_run")
        runs_df = db.get_etl_runs()
        if runs_df.empty:
            style.render_empty_state("No ETL runs recorded.")
        else:
            st.dataframe(
                runs_df,
                hide_index=True,
                width="stretch",
                height=260,
                alt=(
                    "ETL execution runs showing rows read, loaded, rejected, duplicated, "
                    "and reconciliation status"
                ),
                column_config={
                    "started_at": st.column_config.DatetimeColumn(
                        "Started (Tunis)", format="YYYY-MM-DD HH:mm", timezone="Africa/Tunis"
                    ),
                    "finished_at": st.column_config.DatetimeColumn(
                        "Finished (Tunis)", format="YYYY-MM-DD HH:mm", timezone="Africa/Tunis"
                    ),
                },
            )

    st.space("small")

    with st.container(border=True):
        style.render_card_header("Quarantined rejects summary", right_text="ops.etl_reject")
        rej_sum = db.get_etl_reject_summary()
        if rej_sum.empty:
            style.render_empty_state("No quarantined rejects recorded.")
        else:
            piv_r = rej_sum.pivot_table(
                index="rule_code",
                columns="source_file",
                values="reject_count",
                aggfunc="sum",
                fill_value=0,
            ).reset_index()
            file_cols = [c for c in piv_r.columns if c != "rule_code"]
            r_series = [
                (col, col, style.SERIES_COLORS[i % len(style.SERIES_COLORS)])
                for i, col in enumerate(file_cols)
            ]
            spec_r = style.echarts_bar(
                piv_r,
                x_col="rule_code",
                y_series=r_series,
                stacked=True,
                y_name="Rejected rows",
            )
            st.echarts_chart(
                spec_r,
                height=300,
                alt="Stacked bar chart of ETL reject counts by rule code and source file",
            )
            with st.expander(
                "Inspect non-citizen reject payloads (PII excluded and redacted)",
                on_change="rerun",
            ) as exp_rej:
                if exp_rej.open:
                    rej_sample = db.get_etl_rejects_safe(limit=150)
                    if rej_sample.empty:
                        style.render_empty_state("No non-citizen reject payloads found.")
                    else:
                        st.dataframe(
                            rej_sample,
                            hide_index=True,
                            width="stretch",
                            height=260,
                            alt=(
                                "Sample quarantined ETL reject records with citizen PII "
                                "excluded and redacted"
                            ),
                            column_config={
                                "created_at": st.column_config.DatetimeColumn(
                                    "Created (Tunis)",
                                    format="YYYY-MM-DD HH:mm",
                                    timezone="Africa/Tunis",
                                ),
                            },
                        )

with tab_sql:
    with st.container(border=True):
        style.render_card_header(
            "Live PostgreSQL definitions", right_text="pg_views, pg_matviews, pg_proc"
        )
        defs_df = db.get_sql_view_definitions()
        if defs_df.empty:
            style.render_empty_state("No views or functions returned.")
        else:
            defs_df = defs_df.copy()
            defs_df["label"] = (
                defs_df["schema_name"]
                + "."
                + defs_df["object_name"]
                + " ["
                + defs_df["object_type"]
                + "]"
            )
            chosen = st.selectbox(
                "Database object",
                options=defs_df["label"].tolist(),
                key="sql_object_select",
            )
            row = defs_df[defs_df["label"] == chosen].iloc[0]
            st.code(str(row["definition"]), language="sql")

style.render_provenance_caption(prov_df)
