"""Page 4 — Citizens Engagement & Eco-Mobility (Q3 — Strictly Pseudonymized)."""

from __future__ import annotations

import sys
from pathlib import Path

import plotly.express as px
import streamlit as st

_DASH_DIR = str(Path(__file__).resolve().parent.parent)
if _DASH_DIR not in sys.path:
    sys.path.insert(0, _DASH_DIR)

import db_client as db  # noqa: E402
import style  # noqa: E402

st.set_page_config(
    page_title="Citizens & Mobility | Neo-Sousse 2030",
    page_icon="🌿",
    layout="wide",
)

style.inject_global_css()
identity = db.get_db_identity()
style.render_sidebar_brand(identity.get("db_user"))
filters = db.render_global_filters()
style.render_sidebar_footer()

style.render_page_header(
    "Citizens & Eco-Mobility (Q3)",
    "Strictly pseudonymized eco-citizen leaderboard, mobility preferences, eco-actions, "
    "and public consultation trends.",
    meta=(
        "View: smartcity.v_q3_top_eco_citizens (analytic_pseudonym ONLY — "
        "zero names/emails/phones/addresses; Law 2004-63 / Option A)"
    ),
)
style.render_provenance_strip(db.get_data_provenance_summary())

q3_df = db.get_q3_top_eco_citizens(filters.district_ids)
consent_df = db.get_citizen_consent_summary(filters.district_ids)
mob_df = db.get_mobility_preferences_agg()
consult_df = db.get_consultation_participation_agg(filters.district_ids)
eco_df = db.get_eco_actions_breakdown()

consented_cnt = int(consent_df["consented_citizens"].sum()) if not consent_df.empty else 0
total_cit = int(consent_df["total_citizens"].sum()) if not consent_df.empty else 0
consent_rate = (100.0 * consented_cnt / total_cit) if total_cit > 0 else None
total_co2 = float(q3_df["total_co2_saved_kg"].sum()) if not q3_df.empty else 0.0
total_pts = int(q3_df["total_engagement_score"].sum()) if not q3_df.empty else 0
total_part = int(consult_df["participation_count"].sum()) if not consult_df.empty else 0

style.render_kpi_row(
    [
        {
            "label": "Consented Citizens",
            "value": f"{consented_cnt:,}",
            "delta": f"{style.fmt_pct(consent_rate, 1)} of {total_cit:,}",
            "delta_tone": "good",
        },
        {
            "label": "Eco-Action CO2 Saved",
            "value": style.fmt_num(total_co2, 1, " kg"),
            "delta": "Selected districts",
            "delta_tone": "good",
        },
        {
            "label": "Engagement Points",
            "value": f"{total_pts:,}",
            "delta": "Actions + consultations + prefs",
        },
        {
            "label": "Consultation Votes",
            "value": f"{total_part:,}",
            "delta": "Inside valid windows",
        },
    ]
)

tab_lb, tab_mob, tab_con = st.tabs(["Leaderboard (Q3)", "Mobility & Eco-Actions", "Consultations"])

with tab_lb:
    style.render_section("Top Eco-Citizens Leaderboard (Pseudonymized)")
    top_n = st.slider("Top-N displayed", min_value=10, max_value=100, value=25, step=5)
    if q3_df.empty:
        style.render_empty_state("No consented citizen engagement records found.")
    else:
        safe_cols = [
            "engagement_rank",
            "analytic_pseudonym",
            "district_name",
            "total_co2_saved_kg",
            "total_engagement_score",
            "engagement_score_normalized",
            "eco_actions_count",
            "consultations_attended",
            "low_carbon_pref_count",
        ]
        st.dataframe(q3_df[safe_cols].head(top_n), width="stretch", hide_index=True, height=380)

with tab_mob:
    c1, c2 = st.columns(2)
    with c1:
        style.render_section("Mobility Preferences")
        if mob_df.empty:
            style.render_empty_state("No mobility preferences found.")
        else:
            mob_plot = mob_df.copy()
            mob_plot["Profile"] = mob_plot["is_low_carbon"].apply(
                lambda x: "Low-Carbon" if bool(x) else "Conventional"
            )
            fig_mob = px.bar(
                mob_plot.sort_values("preference_count", ascending=True),
                x="preference_count",
                y="mobility_label",
                color="Profile",
                color_discrete_map={
                    "Low-Carbon": style.PALETTE["teal"],
                    "Conventional": style.PALETTE["slate"],
                },
                orientation="h",
                labels={"preference_count": "Selections", "mobility_label": ""},
            )
            style.apply_plotly_theme(fig_mob, height=330, xaxis_title="Citizen Selections")
            st.plotly_chart(fig_mob, width="stretch")

    with c2:
        style.render_section("Eco-Action CO2 Savings")
        if eco_df.empty:
            style.render_empty_state("No eco-actions recorded.")
        else:
            eco_by_type = (
                eco_df.groupby("action_type", as_index=False)
                .agg(
                    total_co2_saved_kg=("total_co2_saved_kg", "sum"),
                    action_count=("action_count", "sum"),
                )
                .sort_values("total_co2_saved_kg", ascending=True)
            )
            fig_eco = px.bar(
                eco_by_type,
                x="total_co2_saved_kg",
                y="action_type",
                orientation="h",
                color_discrete_sequence=[style.PALETTE["teal"]],
                labels={"total_co2_saved_kg": "CO2 Saved (kg)", "action_type": ""},
            )
            style.apply_plotly_theme(
                fig_eco, height=330, xaxis_title="CO2 Saved (kg)", show_legend=False
            )
            st.plotly_chart(fig_eco, width="stretch")

with tab_con:
    style.render_section("Weekly Consultation Participation")
    if consult_df.empty or consult_df["participation_count"].sum() == 0:
        style.render_empty_state("No consultation participation data available.")
    else:
        weekly = (
            consult_df.dropna(subset=["week_start"])
            .groupby(["week_start", "theme"], as_index=False)["participation_count"]
            .sum()
        )
        fig_wk = px.bar(
            weekly,
            x="week_start",
            y="participation_count",
            color="theme",
            color_discrete_sequence=style.SERIES_COLORS,
            barmode="stack",
            labels={"week_start": "Week", "participation_count": "Votes", "theme": "Theme"},
        )
        style.apply_plotly_theme(fig_wk, height=320, yaxis_title="Participations")
        st.plotly_chart(fig_wk, width="stretch")

        by_ch = (
            consult_df.dropna(subset=["channel"])
            .groupby("channel", as_index=False)["participation_count"]
            .sum()
            .sort_values("participation_count", ascending=False)
        )
        st.dataframe(by_ch, width="stretch", hide_index=True)
