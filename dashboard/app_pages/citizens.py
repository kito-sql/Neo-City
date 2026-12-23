"""Citizens page — strictly pseudonymized and consented eco-engagement (Q3)."""

from __future__ import annotations

import db_client as db
import pandas as pd
import streamlit as st
import style

filters: db.GlobalFilters = st.session_state["ns_active_filters"]
prov_df: pd.DataFrame = st.session_state["ns_prov_df"]

q3_df = db.get_q3_top_eco_citizens(filters.district_ids)
consent_df = db.get_citizen_consent_summary(filters.district_ids)
mob_df = db.get_mobility_preferences_agg(filters.district_ids)
consult_df = db.get_consultation_participation_agg(filters.district_ids)
eco_df = db.get_eco_actions_breakdown(filters.district_ids)

consented_cnt = int(consent_df["consented_citizens"].sum()) if not consent_df.empty else 0
total_cit = int(consent_df["total_citizens"].sum()) if not consent_df.empty else 0
consent_rate = (100.0 * consented_cnt / total_cit) if total_cit > 0 else 0.0
total_co2 = float(q3_df["total_co2_saved_kg"].sum()) if not q3_df.empty else 0.0
total_pts = int(q3_df["total_engagement_score"].sum()) if not q3_df.empty else 0
total_part = int(consult_df["participation_count"].sum()) if not consult_df.empty else 0

style.render_kpi_row(
    [
        {
            "label": "Consented citizens",
            "value": f"{consented_cnt:,}",
            "note": f"{consent_rate:.1f}% of {total_cit:,}",
            "tone": "good" if consent_rate >= 75 else "warn",
        },
        {
            "label": "Eco-action CO2 saved",
            "value": style.fmt_num(total_co2, 1, " kg"),
            "note": "Consented citizens only",
            "tone": "good",
        },
        {
            "label": "Engagement points",
            "value": f"{total_pts:,}",
            "note": "Actions, votes, preferences",
        },
        {
            "label": "Consultation votes",
            "value": f"{total_part:,}",
            "note": "Consented, valid windows",
        },
    ]
)

st.caption(
    "All tabs expose pseudonymized, consented records only (data_consent = TRUE via "
    "v_citizen_public_profile; zero direct PII; Law No. 2004-63 / Option A)."
)

tab_lb, tab_mob, tab_con = st.tabs(
    ["Leaderboard (Q3)", "Mobility and eco-actions", "Consultations"],
    on_change="rerun",
)

with tab_lb:
    with st.container(border=True):
        h_l, h_r = st.columns([2.2, 1.0], vertical_alignment="center")
        with h_l:
            style.render_card_header(
                "Top eco-citizens (pseudonymized)", right_text="Selected districts"
            )
        with h_r:
            top_n = st.slider(
                "Rows displayed",
                min_value=10,
                max_value=100,
                value=25,
                step=5,
                key="citizens_top_n",
            )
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
            q3_disp = q3_df[safe_cols].head(top_n)
            st.dataframe(
                q3_disp,
                hide_index=True,
                width="stretch",
                height=380,
                alt="Pseudonymized top eco-citizens leaderboard ranked by CO2 saved and score",
                column_config={
                    "engagement_rank": st.column_config.NumberColumn("Rank", format="%d"),
                    "analytic_pseudonym": st.column_config.TextColumn("Pseudonym"),
                    "district_name": st.column_config.TextColumn("District"),
                    "total_co2_saved_kg": st.column_config.NumberColumn(
                        "CO2 saved (kg)", format="%.2f"
                    ),
                    "total_engagement_score": st.column_config.NumberColumn("Score", format="%d"),
                    "engagement_score_normalized": st.column_config.ProgressColumn(
                        "Percentile", min_value=0, max_value=100, format="%.0f%%"
                    ),
                    "eco_actions_count": st.column_config.NumberColumn("Actions", format="%d"),
                    "consultations_attended": st.column_config.NumberColumn("Votes", format="%d"),
                    "low_carbon_pref_count": st.column_config.NumberColumn("Low-C", format="%d"),
                },
            )
            st.download_button(
                "Export CSV",
                data=q3_disp.to_csv(index=False).encode("utf-8"),
                file_name="q3_top_eco_citizens_pseudonymized.csv",
                mime="text/csv",
                size="small",
                key="dl_q3_csv",
            )

with tab_mob:
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        with st.container(border=True, height="stretch"):
            style.render_card_header("Mobility preferences", right_text="Consented only")
            if mob_df.empty:
                style.render_empty_state("No consented mobility preferences found.")
            else:
                piv_m = (
                    mob_df.assign(
                        mode=mob_df["is_low_carbon"].apply(
                            lambda x: "low_carbon" if bool(x) else "conventional"
                        )
                    )
                    .pivot_table(
                        index="mobility_label",
                        columns="mode",
                        values="preference_count",
                        aggfunc="sum",
                        fill_value=0,
                    )
                    .reset_index()
                )
                piv_m["_tot"] = piv_m.drop(columns=["mobility_label"]).sum(axis=1)
                piv_m = piv_m.sort_values("_tot", ascending=True).drop(columns=["_tot"])
                m_series = [
                    (col, lbl, colr)
                    for col, lbl, colr in [
                        ("low_carbon", "Low-carbon", style.PALETTE["primary"]),
                        ("conventional", "Conventional", style.PALETTE["slate"]),
                    ]
                    if col in piv_m.columns
                ]
                spec_m = style.echarts_bar(
                    piv_m,
                    x_col="mobility_label",
                    y_series=m_series,
                    horizontal=True,
                    stacked=True,
                    y_name="Selections",
                )
                st.echarts_chart(
                    spec_m,
                    height=320,
                    alt=(
                        "Horizontal bar chart of consented citizen mobility preferences "
                        "by low-carbon status"
                    ),
                )

    with c2:
        with st.container(border=True, height="stretch"):
            style.render_card_header("Eco-action CO2 savings", right_text="Consented only")
            if eco_df.empty:
                style.render_empty_state("No consented eco-actions recorded.")
            else:
                eco_by_type = (
                    eco_df.groupby("action_type", as_index=False)
                    .agg(total_co2_saved_kg=("total_co2_saved_kg", "sum"))
                    .sort_values("total_co2_saved_kg", ascending=True)
                )
                eco_by_type["label"] = (
                    eco_by_type["action_type"].str.replace("_", " ").str.capitalize()
                )
                spec_e = style.echarts_bar(
                    eco_by_type[["label", "total_co2_saved_kg"]],
                    x_col="label",
                    y_series=[("total_co2_saved_kg", "CO2 saved (kg)", style.PALETTE["primary"])],
                    horizontal=True,
                    y_name="kg CO2",
                    show_legend=False,
                )
                st.echarts_chart(
                    spec_e,
                    height=320,
                    alt="Horizontal bar chart of CO2 saved by eco-action type (consented)",
                )

with tab_con:
    with st.container(border=True):
        style.render_card_header("Weekly consultation participation", right_text="Africa/Tunis")
        if consult_df.empty or consult_df["participation_count"].sum() == 0:
            style.render_empty_state("No consented consultation participations found.")
        else:
            piv_w = (
                consult_df.dropna(subset=["week_start"])
                .pivot_table(
                    index="week_start",
                    columns="theme",
                    values="participation_count",
                    aggfunc="sum",
                    fill_value=0,
                )
                .reset_index()
                .sort_values("week_start")
            )
            piv_w["week_label"] = piv_w["week_start"].astype(str)
            theme_cols = [c for c in piv_w.columns if c not in ("week_start", "week_label")]
            t_series = [
                (
                    col,
                    col.replace("_", " ").capitalize(),
                    style.SERIES_COLORS[i % len(style.SERIES_COLORS)],
                )
                for i, col in enumerate(theme_cols)
            ]
            spec_w = style.echarts_bar(
                piv_w[["week_label"] + theme_cols],
                x_col="week_label",
                y_series=t_series,
                stacked=True,
                y_name="Votes",
            )
            st.echarts_chart(
                spec_w,
                height=310,
                alt="Stacked weekly bar chart of consented consultation votes by theme",
            )
            by_ch = (
                consult_df.dropna(subset=["channel"])
                .groupby("channel", as_index=False)["participation_count"]
                .sum()
                .sort_values("participation_count", ascending=False)
            )
            st.dataframe(
                by_ch,
                hide_index=True,
                width="stretch",
                alt="Consultation participation totals by submission channel",
            )

style.render_provenance_caption(prov_df)
