"""Page 3 — Predictive Maintenance, Reliability ROI & AI Audit (Q4, I2, I3)."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

_DASH_DIR = str(Path(__file__).resolve().parent.parent)
if _DASH_DIR not in sys.path:
    sys.path.insert(0, _DASH_DIR)

import db_client as db  # noqa: E402
import style  # noqa: E402

st.set_page_config(
    page_title="Maintenance & AI | Neo-Sousse 2030",
    page_icon="🛠️",
    layout="wide",
)

style.inject_global_css()
identity = db.get_db_identity()
style.render_sidebar_brand(identity.get("db_user"))
filters = db.render_global_filters()
style.render_sidebar_footer()

style.render_page_header(
    "Maintenance & AI Validation (Q4, I2, I3)",
    "Monthly predictive savings against curative baselines, MTBF/MTTR reliability metrics, "
    "and AI-vs-human validation confusion matrix.",
    meta=(
        "Views: fn_q4_predictive_interventions · v_i2_maintenance_mtbf_roi · "
        "v_i3_ai_validation_audit"
    ),
)
style.render_provenance_strip(db.get_data_provenance_summary())

q4_df = db.get_q4_predictive_summary(filters.ref_ts)
monthly_df = db.get_q4_predictive_monthly()
interv_df = db.get_interventions_enriched(filters.district_ids)
i2_df = db.get_i2_maintenance_mtbf_roi()
i3_df = db.get_i3_ai_validation_audit()

pred_cnt = int(q4_df.iloc[0]["predictive_count"]) if not q4_df.empty else 0
val_cnt = int(q4_df.iloc[0]["validated_count"]) if not q4_df.empty else 0
savings_tnd = float(q4_df.iloc[0]["total_savings_tnd"]) if not q4_df.empty else 0.0
savings_pct = (
    float(q4_df.iloc[0]["avg_savings_pct"])
    if not q4_df.empty and pd.notna(q4_df.iloc[0]["avg_savings_pct"])
    else None
)
co2_saved_kg = float(q4_df.iloc[0]["total_co2_saved_kg"]) if not q4_df.empty else 0.0
month_lbl = (
    pd.Timestamp(q4_df.iloc[0]["month_start_tunis"]).strftime("%B %Y")
    if not q4_df.empty and pd.notna(q4_df.iloc[0]["month_start_tunis"])
    else "Current Month"
)

tp = int(i3_df["true_positives"].sum()) if not i3_df.empty else 0
tn = int(i3_df["true_negatives"].sum()) if not i3_df.empty else 0
fp = int(i3_df["false_positives"].sum()) if not i3_df.empty else 0
fn = int(i3_df["false_negatives"].sum()) if not i3_df.empty else 0
decisive = tp + tn + fp + fn
agreement_pct = (100.0 * (tp + tn) / decisive) if decisive > 0 else None

style.render_kpi_row(
    [
        {
            "label": f"Predictive Ops ({month_lbl})",
            "value": f"{pred_cnt}",
            "delta": f"{val_cnt} validated",
            "delta_tone": "good" if pred_cnt > 0 else "muted",
        },
        {
            "label": "Avoided Cost Savings (Q4)",
            "value": style.fmt_tnd(savings_tnd, 0),
            "delta": (
                f"{style.fmt_pct(savings_pct, 1)} vs curative ref"
                if savings_pct is not None
                else "Africa/Tunis month"
            ),
            "delta_tone": "good" if savings_tnd >= 0 else "bad",
        },
        {
            "label": "Net CO2 Avoided (Q4)",
            "value": style.fmt_num(co2_saved_kg, 1, " kg"),
            "delta": "Curative baseline minus actual",
            "delta_tone": "good" if co2_saved_kg >= 0 else "warn",
        },
        {
            "label": "AI-Human Agreement (I3)",
            "value": style.fmt_pct(agreement_pct, 1),
            "delta": f"{decisive} decisive cases",
            "delta_tone": "good" if (agreement_pct or 0) >= 75 else "warn",
        },
    ]
)

tab_q4, tab_i3 = st.tabs(["Q4 Savings & I2 Reliability", "I3 AI Validation Audit"])

# ---------------------------------------------------------------------------
# Tab 1: 1 primary chart + 1 concise reliability table
# ---------------------------------------------------------------------------
with tab_q4:
    style.render_section("Monthly Predictive Cost & Savings vs Curative Baseline (Q4)")
    if monthly_df.empty:
        style.render_empty_state("No monthly predictive maintenance data available.")
    else:
        mdf = monthly_df.copy()
        mdf["month_label"] = pd.to_datetime(mdf["month_start_tunis"]).dt.strftime("%Y-%m")
        fig_m = go.Figure()
        fig_m.add_trace(
            go.Bar(
                name="Actual Cost (TND)",
                x=mdf["month_label"],
                y=mdf["total_actual_cost_tnd"],
                marker_color=style.PALETTE["steel"],
            )
        )
        fig_m.add_trace(
            go.Bar(
                name="Avoided Savings (TND)",
                x=mdf["month_label"],
                y=mdf["total_savings_tnd"],
                marker_color=style.PALETTE["teal"],
            )
        )
        fig_m.add_trace(
            go.Scatter(
                name="Curative Ref Baseline (TND)",
                x=mdf["month_label"],
                y=mdf["total_curative_ref_cost_tnd"],
                mode="lines+markers",
                line=dict(color=style.PALETTE["alert"], dash="dash", width=2),
            )
        )
        fig_m.update_layout(barmode="stack")
        style.apply_plotly_theme(fig_m, height=330, yaxis_title="TND")
        st.plotly_chart(fig_m, width="stretch")

    style.render_section("Reliability & ROI Summary by Sensor Type and Nature (I2)")
    if i2_df.empty:
        style.render_empty_state("No I2 maintenance ROI metrics available.")
    else:
        st.dataframe(i2_df, width="stretch", hide_index=True)

    with st.expander("Recent Interventions Log (Dual-Technician Verified)", expanded=False):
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
            st.dataframe(interv_df[cols].head(100), width="stretch", hide_index=True, height=300)

# ---------------------------------------------------------------------------
# Tab 2: Confusion matrix + confidence calibration side-by-side
# ---------------------------------------------------------------------------
with tab_i3:
    style.render_section("AI Verdict vs Human Validator (I3)")
    if i3_df.empty:
        style.render_empty_state("No AI validation audit records available.")
    else:
        model_names = ["All AI Models"] + sorted(
            (i3_df["model_name"] + " v" + i3_df["model_version"]).unique().tolist()
        )
        selected_model = st.selectbox("AI Model", options=model_names)
        i3_sub = (
            i3_df[(i3_df["model_name"] + " v" + i3_df["model_version"]) == selected_model]
            if selected_model != "All AI Models"
            else i3_df
        )

        a1, a2 = st.columns([1.0, 1.2])
        with a1:
            sub_tp = int(i3_sub["true_positives"].sum())
            sub_tn = int(i3_sub["true_negatives"].sum())
            sub_fp = int(i3_sub["false_positives"].sum())
            sub_fn = int(i3_sub["false_negatives"].sum())
            fig_cm = go.Figure(
                data=go.Heatmap(
                    z=[[sub_tp, sub_fn], [sub_fp, sub_tn]],
                    x=["AI: Approved", "AI: Rejected"],
                    y=["Human: Approved", "Human: Rejected"],
                    colorscale=[[0, "#F1F5F9"], [1, "#0F766E"]],
                    text=[[f"TP: {sub_tp}", f"FN: {sub_fn}"], [f"FP: {sub_fp}", f"TN: {sub_tn}"]],
                    texttemplate="%{text}",
                    textfont=dict(size=14, color=style.PALETTE["ink"]),
                    showscale=False,
                )
            )
            style.apply_plotly_theme(
                fig_cm, height=300, title="Confusion Matrix", show_legend=False
            )
            st.plotly_chart(fig_cm, width="stretch")

        with a2:
            cal = i3_sub.groupby("confidence_bucket", as_index=False).agg(
                true_positives=("true_positives", "sum"),
                true_negatives=("true_negatives", "sum"),
                false_positives=("false_positives", "sum"),
                false_negatives=("false_negatives", "sum"),
                avg_confidence=("avg_confidence", "mean"),
            )
            cal["decisive"] = (
                cal["true_positives"]
                + cal["true_negatives"]
                + cal["false_positives"]
                + cal["false_negatives"]
            )
            cal["agreement_pct"] = cal.apply(
                lambda r: (
                    round(100.0 * (r["true_positives"] + r["true_negatives"]) / r["decisive"], 1)
                    if r["decisive"] > 0
                    else None
                ),
                axis=1,
            )
            fig_cal = go.Figure()
            fig_cal.add_trace(
                go.Bar(
                    name="Observed Agreement (%)",
                    x=cal["confidence_bucket"],
                    y=cal["agreement_pct"],
                    marker_color=style.PALETTE["teal"],
                )
            )
            fig_cal.add_trace(
                go.Scatter(
                    name="Mean Confidence (%)",
                    x=cal["confidence_bucket"],
                    y=cal["avg_confidence"] * 100.0,
                    mode="lines+markers",
                    line=dict(color=style.PALETTE["slate"], dash="dot", width=2),
                )
            )
            style.apply_plotly_theme(
                fig_cal,
                height=300,
                title="Calibration by Confidence Bucket",
                xaxis_title="Bucket",
                yaxis_title="%",
            )
            fig_cal.update_yaxes(range=[0, 112])
            st.plotly_chart(fig_cal, width="stretch")

        st.dataframe(i3_sub, width="stretch", hide_index=True)
