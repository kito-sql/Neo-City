"""Maintenance and AI page — Q4 savings, I2 MTBF/ROI, and I3 validation audit."""

from __future__ import annotations

import db_client as db
import pandas as pd
import streamlit as st
import style

filters: db.GlobalFilters = st.session_state["ns_active_filters"]
prov_df: pd.DataFrame = st.session_state["ns_prov_df"]

q4_df = db.get_q4_predictive_summary(filters.ref_ts)
q4_status_df = db.get_q4_predictive_breakdown(filters.ref_ts, filters.district_ids)
monthly_df = db.get_q4_predictive_monthly(filters.district_ids)
interv_df = db.get_interventions_enriched(filters.district_ids, limit=150)
i2_df = db.get_i2_maintenance_mtbf_roi()
i3_df = db.get_i3_ai_validation_audit()

pred_cnt = int(q4_status_df["ops_count"].sum()) if not q4_status_df.empty else 0
val_row = (
    q4_status_df[q4_status_df["status"] == "validated"]
    if not q4_status_df.empty
    else pd.DataFrame()
)
val_cnt = int(val_row["ops_count"].sum()) if not val_row.empty else 0
val_savings = float(val_row["savings_tnd"].sum()) if not val_row.empty else 0.0
total_savings = float(q4_status_df["savings_tnd"].sum()) if not q4_status_df.empty else 0.0
total_co2_saved = float(q4_status_df["co2_saved_kg"].sum()) if not q4_status_df.empty else 0.0
month_lbl = (
    pd.Timestamp(q4_df.iloc[0]["month_start_tunis"]).strftime("%b %Y")
    if not q4_df.empty and pd.notna(q4_df.iloc[0]["month_start_tunis"])
    else "Current month"
)

tp = int(i3_df["true_positives"].sum()) if not i3_df.empty else 0
tn = int(i3_df["true_negatives"].sum()) if not i3_df.empty else 0
fp = int(i3_df["false_positives"].sum()) if not i3_df.empty else 0
fn = int(i3_df["false_negatives"].sum()) if not i3_df.empty else 0
manual_cnt = int(i3_df["manual_review_count"].sum()) if not i3_df.empty else 0
decisive = tp + tn + fp + fn
agreement_pct = (100.0 * (tp + tn) / decisive) if decisive > 0 else None

style.render_kpi_row(
    [
        {
            "label": f"Predictive ops ({month_lbl})",
            "value": f"{pred_cnt}",
            "note": f"{val_cnt} validated",
            "tone": "good" if val_cnt > 0 else "muted",
        },
        {
            "label": "Validated savings (Q4)",
            "value": style.fmt_tnd(val_savings, 0),
            "note": f"{style.fmt_tnd(total_savings, 0)} all non-cancelled",
            "tone": "good" if val_savings >= 0 else "warn",
        },
        {
            "label": "Net CO2 avoided (Q4)",
            "value": style.fmt_num(total_co2_saved, 1, " kg"),
            "note": "vs curative baseline",
            "tone": "good" if total_co2_saved >= 0 else "warn",
        },
        {
            "label": "AI–human agreement (I3)",
            "value": style.fmt_pct(agreement_pct, 1),
            "note": f"{decisive} decisive, {manual_cnt} manual review",
            "tone": "good" if (agreement_pct or 0) >= 75 else "warn",
        },
    ]
)

st.space("small")

tab_q4, tab_i3 = st.tabs(
    ["Savings and reliability (Q4, I2)", "AI validation audit (I3)"],
    on_change="rerun",
)

with tab_q4:
    c_left, c_right = st.columns([1.3, 1.0], gap="medium")
    with c_left:
        with st.container(border=True, height="stretch"):
            style.render_card_header(
                "Monthly predictive cost vs curative baseline", right_text="Selected districts"
            )
            if monthly_df.empty:
                style.render_empty_state("No monthly predictive maintenance data available.")
            else:
                mdf = monthly_df.copy()
                mdf["month_label"] = pd.to_datetime(mdf["month_start_tunis"]).dt.strftime("%Y-%m")
                spec_m = style.echarts_bar(
                    mdf[
                        [
                            "month_label",
                            "total_actual_cost_tnd",
                            "total_savings_tnd",
                            "total_curative_ref_cost_tnd",
                        ]
                    ],
                    x_col="month_label",
                    y_series=[
                        ("total_actual_cost_tnd", "Actual cost (TND)", style.PALETTE["blue"]),
                        ("total_savings_tnd", "Avoided savings (TND)", style.PALETTE["primary"]),
                    ],
                    stacked=False,
                    y_name="TND",
                    line_overlay=(
                        "total_curative_ref_cost_tnd",
                        "Curative ref baseline",
                        style.PALETTE["red"],
                    ),
                )
                st.echarts_chart(
                    spec_m,
                    height=310,
                    alt=(
                        "Monthly predictive maintenance cost and savings versus "
                        "curative reference baseline"
                    ),
                )
                st.caption(
                    "fn_q4_predictive_interventions includes all non-cancelled entries; "
                    "KPI 2 isolates validated savings."
                )

    with c_right:
        with st.container(border=True, height="stretch"):
            style.render_card_header("ROI % by sensor type (I2)", right_text="All districts")
            if i2_df.empty:
                style.render_empty_state("No I2 maintenance ROI metrics available.")
            else:
                short_type = {
                    "Air Quality Station": "Air quality",
                    "Traffic Loop & Radar": "Traffic",
                    "Smart Grid Meter": "Energy",
                    "Smart Waste Bin Sensor": "Waste",
                    "Smart Streetlight Node": "Lighting",
                }
                i2_work = i2_df.copy()
                i2_work["type_short"] = i2_work["sensor_type_label"].map(
                    lambda x: short_type.get(str(x), str(x))
                )
                piv_i2 = i2_work.pivot_table(
                    index="type_short",
                    columns="nature",
                    values="roi_pct",
                    aggfunc="mean",
                    fill_value=0,
                ).reset_index()
                n_series = [
                    (col, lbl, colr)
                    for col, lbl, colr in [
                        ("predictive", "Predictive", style.PALETTE["primary"]),
                        ("corrective", "Corrective", style.PALETTE["amber"]),
                        ("curative", "Curative", style.PALETTE["red"]),
                    ]
                    if col in piv_i2.columns
                ]
                spec_i2 = style.echarts_bar(
                    piv_i2,
                    x_col="type_short",
                    y_series=n_series,
                    y_name="ROI %",
                )
                st.echarts_chart(
                    spec_i2,
                    height=310,
                    alt="ROI percentage by sensor type and maintenance nature",
                )

    st.space("small")

    with st.container(border=True):
        h_l, h_r = st.columns([3.0, 1.0], vertical_alignment="center")
        with h_l:
            style.render_card_header(
                "MTBF, MTTR, recurrence, and ROI (I2)", right_text="EN 13306 · citywide"
            )
        if not i2_df.empty:
            with h_r:
                st.download_button(
                    "Export CSV",
                    data=i2_df.to_csv(index=False).encode("utf-8"),
                    file_name="i2_maintenance_mtbf_roi.csv",
                    mime="text/csv",
                    size="small",
                    width="stretch",
                    key="dl_i2_csv",
                )
            st.dataframe(
                i2_df,
                hide_index=True,
                width="stretch",
                alt="I2 maintenance MTBF, MTTR, 30-day recurrence rate, and ROI table",
            )

    with st.expander(
        "Recent interventions log (dual-technician verified, latest 150)", on_change="rerun"
    ) as exp_int:
        if exp_int.open:
            if interv_df.empty:
                style.render_empty_state("No interventions match the selected districts.")
            else:
                cols = [
                    "started_at_tunis",
                    "district_name",
                    "sensor_type_label",
                    "nature",
                    "status",
                    "cost_tnd",
                    "savings_tnd",
                    "performer_count",
                    "validator_count",
                    "ai_verdict",
                ]
                st.dataframe(
                    interv_df[cols],
                    hide_index=True,
                    width="stretch",
                    height=300,
                    alt="Recent maintenance interventions with dual techs and AI verdict",
                    column_config={
                        "started_at_tunis": st.column_config.DatetimeColumn(
                            "Started (Tunis)", format="YYYY-MM-DD HH:mm"
                        ),
                        "cost_tnd": st.column_config.NumberColumn("Cost (TND)", format="%.2f"),
                        "savings_tnd": st.column_config.NumberColumn(
                            "Savings (TND)", format="%.2f"
                        ),
                    },
                )

with tab_i3:
    if i3_df.empty:
        style.render_empty_state("No AI validation audit records available.")
    else:
        model_names = ["All AI models"] + sorted(
            (i3_df["model_name"] + " v" + i3_df["model_version"]).unique().tolist()
        )
        selected_model = st.selectbox(
            "AI model",
            options=model_names,
            key="maint_ai_model",
            label_visibility="collapsed",
            width=260,
        )
        i3_sub = (
            i3_df[(i3_df["model_name"] + " v" + i3_df["model_version"]) == selected_model]
            if selected_model != "All AI models"
            else i3_df
        )

        a1, a2 = st.columns([1.0, 1.25], gap="medium")
        with a1:
            with st.container(border=True, height="stretch"):
                sub_tp = int(i3_sub["true_positives"].sum())
                sub_tn = int(i3_sub["true_negatives"].sum())
                sub_fp = int(i3_sub["false_positives"].sum())
                sub_fn = int(i3_sub["false_negatives"].sum())
                sub_man = int(i3_sub["manual_review_count"].sum())
                style.render_card_header("Confusion matrix", right_text=f"{sub_man} manual review")
                max_cell = max(sub_tp, sub_tn, sub_fp, sub_fn, 1)

                def _cell(xi: int, yi: int, val: int, tag: str) -> dict:
                    is_dark = (val / max_cell) > 0.45
                    return {
                        "value": [xi, yi, val],
                        "label": {
                            "show": True,
                            "formatter": f"{tag}: {val}",
                            "color": "#FFFFFF" if is_dark else style.PALETTE["ink"],
                            "fontSize": 13,
                            "fontWeight": 600,
                        },
                    }

                cm_spec = style.echarts_heatmap(
                    x_labels=["AI: Approved", "AI: Rejected"],
                    y_labels=["Human: Rejected", "Human: Approved"],
                    triples=[
                        _cell(0, 1, sub_tp, "TP"),
                        _cell(1, 1, sub_fn, "FN"),
                        _cell(0, 0, sub_fp, "FP"),
                        _cell(1, 0, sub_tn, "TN"),
                    ],
                    vmin=0,
                    vmax=max_cell,
                    colors=["#F1F5F9", "#CCFBF1", "#0B7D67"],
                )
                st.echarts_chart(
                    cm_spec,
                    height=290,
                    alt=(
                        f"AI vs human confusion matrix: TP {sub_tp}, FN {sub_fn}, "
                        f"FP {sub_fp}, TN {sub_tn}"
                    ),
                )

        with a2:
            with st.container(border=True, height="stretch"):
                style.render_card_header("Confidence calibration", right_text="Evaluation-weighted")
                tmp = i3_sub.copy()
                tmp["conf_weighted_num"] = tmp["avg_confidence"].fillna(0) * tmp[
                    "total_evaluations"
                ].fillna(0)
                cal = tmp.groupby("confidence_bucket", as_index=False).agg(
                    total_evals=("total_evaluations", "sum"),
                    conf_num=("conf_weighted_num", "sum"),
                    true_positives=("true_positives", "sum"),
                    true_negatives=("true_negatives", "sum"),
                    false_positives=("false_positives", "sum"),
                    false_negatives=("false_negatives", "sum"),
                    manual_review=("manual_review_count", "sum"),
                )
                cal["decisive"] = (
                    cal["true_positives"]
                    + cal["true_negatives"]
                    + cal["false_positives"]
                    + cal["false_negatives"]
                )
                cal["agreement_pct"] = cal.apply(
                    lambda r: (
                        round(
                            100.0 * (r["true_positives"] + r["true_negatives"]) / r["decisive"], 1
                        )
                        if r["decisive"] > 0
                        else 0.0
                    ),
                    axis=1,
                )
                cal["mean_conf_pct"] = cal.apply(
                    lambda r: (
                        round(100.0 * r["conf_num"] / r["total_evals"], 1)
                        if r["total_evals"] > 0
                        else 0.0
                    ),
                    axis=1,
                )
                cal_spec = style.echarts_bar(
                    cal[["confidence_bucket", "agreement_pct", "mean_conf_pct"]],
                    x_col="confidence_bucket",
                    y_series=[
                        ("agreement_pct", "Observed agreement (%)", style.PALETTE["primary"])
                    ],
                    y_name="%",
                    y_max=108,
                    line_overlay=(
                        "mean_conf_pct",
                        "Weighted mean confidence (%)",
                        style.PALETTE["blue"],
                    ),
                )
                st.echarts_chart(
                    cal_spec,
                    height=290,
                    alt=(
                        "Confidence calibration chart comparing weighted confidence "
                        "against observed agreement"
                    ),
                )

        st.space("small")
        with st.container(border=True):
            st.dataframe(
                i3_sub,
                hide_index=True,
                width="stretch",
                alt="AI validation audit summary including manual review deferrals",
            )

style.render_provenance_caption(prov_df)
