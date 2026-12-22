"""Minimal, restrained civic-analytics theme and helpers for Neo-Sousse 2030.

Design principle: calm typography, flat hairline cards, generous whitespace,
2-3 muted colors plus one restrained alert accent — no decorative clutter.
"""

from __future__ import annotations

import html
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

DASHBOARD_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = DASHBOARD_DIR.parent


def ensure_dashboard_path() -> None:
    """Ensure dashboard/ is importable when pages run directly or via AppTest."""
    dash_str = str(DASHBOARD_DIR)
    if dash_str not in sys.path:
        sys.path.insert(0, dash_str)


# Restrained palette: neutral slate + muted teal + 1 alert accent
PALETTE = {
    "ink": "#0F172A",
    "slate": "#334155",
    "muted": "#64748B",
    "border": "#E2E8F0",
    "surface": "#FFFFFF",
    "canvas": "#F8FAFC",
    "sidebar": "#F1F5F9",
    "teal": "#0F766E",
    "steel": "#3B6B8C",
    "amber": "#B45309",
    "alert": "#B91C1C",
    "sage": "#3F6212",
}

# Muted, colorblind-friendly series palette
SERIES_COLORS = [
    "#0F766E",
    "#3B6B8C",
    "#64748B",
    "#B45309",
    "#B91C1C",
    "#475569",
    "#0D9488",
    "#94A3B8",
]

DISTRICT_COLORS = {
    "Sousse Medina": "#3B6B8C",
    "Sousse Jawhara": "#0F766E",
    "Sousse Riadh": "#475569",
    "Sousse Sidi Abdelhamid": "#B91C1C",
    "Hammam Sousse": "#64748B",
    "Akouda": "#B45309",
}

STATUS_COLORS = {
    "active": "#0F766E",
    "maintenance": "#B45309",
    "out_of_service": "#B91C1C",
    "in_service": "#0F766E",
    "charging": "#3B6B8C",
}

NATURE_COLORS = {
    "predictive": "#0F766E",
    "corrective": "#B45309",
    "curative": "#B91C1C",
}

SOURCE_KIND_LABELS = {
    "real_api": "Real API",
    "modeled_cams": "Modeled (CAMS)",
    "real_open_data": "Open Data",
    "hybrid_proxy": "Hybrid Proxy",
    "synthetic_private": "Synthetic (Private)",
}


def rgb_tuple(hex_color: str, alpha: int = 190) -> list[int]:
    """Convert #RRGGBB hex string to [R, G, B, A] list for PyDeck."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return [15, 118, 110, alpha]
    return [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha]


def inject_global_css() -> None:
    """Apply flat, understated civic/academic CSS across all pages."""
    st.markdown(
        f"""
        <style>
        .stApp {{
            background-color: {PALETTE["canvas"]};
            color: {PALETTE["ink"]};
        }}
        .block-container {{
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
            max-width: 1320px;
        }}
        /* Calm light sidebar with subtle right border */
        section[data-testid="stSidebar"] {{
            background-color: {PALETTE["sidebar"]};
            border-right: 1px solid {PALETTE["border"]};
        }}
        section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"] {{
            border-radius: 6px;
            margin: 1px 0;
        }}
        section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"][aria-current="page"] {{
            background-color: #E2E8F0;
            font-weight: 600;
        }}
        /* Flat typographic header */
        .ns-header {{
            padding: 0 0 0.75rem 0;
            margin-bottom: 0.75rem;
            border-bottom: 1px solid {PALETTE["border"]};
        }}
        .ns-header-title {{
            font-size: 1.55rem;
            font-weight: 700;
            color: {PALETTE["ink"]};
            margin: 0 0 0.2rem 0;
            letter-spacing: -0.015em;
        }}
        .ns-header-subtitle {{
            font-size: 0.9rem;
            color: {PALETTE["muted"]};
            margin: 0;
            line-height: 1.45;
        }}
        .ns-header-meta {{
            font-size: 0.75rem;
            color: {PALETTE["slate"]};
            margin-top: 0.4rem;
        }}
        /* Single understated provenance strip */
        .ns-provenance-strip {{
            background: {PALETTE["surface"]};
            border: 1px solid {PALETTE["border"]};
            border-left: 3px solid {PALETTE["teal"]};
            color: {PALETTE["slate"]};
            border-radius: 6px;
            padding: 0.45rem 0.85rem;
            font-size: 0.78rem;
            margin-bottom: 1.1rem;
            line-height: 1.4;
        }}
        /* Flat hairline KPI card */
        .ns-kpi-card {{
            background: {PALETTE["surface"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 8px;
            padding: 0.85rem 1rem;
            height: 100%;
        }}
        .ns-kpi-label {{
            font-size: 0.72rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: {PALETTE["muted"]};
            margin-bottom: 0.3rem;
        }}
        .ns-kpi-value {{
            font-size: 1.45rem;
            font-weight: 700;
            color: {PALETTE["ink"]};
            line-height: 1.15;
            margin-bottom: 0.2rem;
        }}
        .ns-kpi-delta {{
            font-size: 0.76rem;
            color: {PALETTE["muted"]};
        }}
        .ns-kpi-delta.good {{ color: {PALETTE["teal"]}; }}
        .ns-kpi-delta.warn {{ color: {PALETTE["amber"]}; }}
        .ns-kpi-delta.bad {{ color: {PALETTE["alert"]}; }}
        /* Section headers */
        .ns-section {{
            font-size: 1.0rem;
            font-weight: 600;
            color: {PALETTE["ink"]};
            margin: 1.35rem 0 0.5rem 0;
            padding-bottom: 0.25rem;
            border-bottom: 1px solid {PALETTE["border"]};
        }}
        footer {{ visibility: hidden; }}
        .stDeployButton {{ display: none; }}
        div[data-testid="stDataFrame"] {{
            border-radius: 8px;
            border: 1px solid {PALETTE["border"]};
            overflow: hidden;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(
    title: str,
    subtitle: str,
    meta: str | None = None,
) -> None:
    """Render a clean, typographic page header without decorative banners or badges."""
    meta_html = f'<div class="ns-header-meta">{html.escape(meta)}</div>' if meta else ""
    st.markdown(
        f"""
        <div class="ns-header">
            <div class="ns-header-title">{html.escape(title)}</div>
            <div class="ns-header-subtitle">{html.escape(subtitle)}</div>
            {meta_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_provenance_strip(prov_df: pd.DataFrame | None = None) -> None:
    """Render a single understated line summarizing live data provenance."""
    if prov_df is not None and not prov_df.empty and "source_kind" in prov_df.columns:
        parts = []
        row_col = next(
            (
                c
                for c in (
                    "cumulative_rows_loaded",
                    "rows_loaded",
                    "total_rows",
                )
                if c in prov_df.columns
            ),
            None,
        )
        grouped = prov_df.groupby("source_kind", dropna=True)
        for kind, sub in grouped:
            label = SOURCE_KIND_LABELS.get(str(kind), str(kind))
            if row_col is not None:
                n_rows = int(pd.to_numeric(sub[row_col], errors="coerce").fillna(0).sum())
                parts.append(
                    f"<strong>{html.escape(label)}</strong> ({len(sub)} feed(s), {n_rows:,} rows)"
                )
            else:
                parts.append(f"<strong>{html.escape(label)}</strong> ({len(sub)} feed(s))")
        summary_html = " &middot; ".join(parts)
        st.markdown(
            f'<div class="ns-provenance-strip">Data Provenance: {summary_html} '
            "&mdash; Read-only session (<code>role_dashboard</code>, no citizen PII).</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="ns-provenance-strip">'
            "Data Provenance: Mixed public open data &amp; synthetic private datasets &mdash; "
            "Read-only session (<code>role_dashboard</code>, no citizen PII). "
            "See Compliance &amp; Reports for per-feed citations.</div>",
            unsafe_allow_html=True,
        )


def render_section(title: str) -> None:
    """Render a quiet section heading with hairline divider."""
    st.markdown(f'<div class="ns-section">{html.escape(title)}</div>', unsafe_allow_html=True)


def render_kpi_card(
    label: str,
    value: str,
    delta: str | None = None,
    delta_tone: str = "muted",
) -> str:
    """Return HTML markup for a flat hairline KPI card."""
    cls = {
        "good": "ns-kpi-delta good",
        "warn": "ns-kpi-delta warn",
        "bad": "ns-kpi-delta bad",
    }.get(delta_tone, "ns-kpi-delta")
    delta_html = f'<div class="{cls}">{html.escape(delta)}</div>' if delta else ""
    return (
        '<div class="ns-kpi-card">'
        f'<div class="ns-kpi-label">{html.escape(label)}</div>'
        f'<div class="ns-kpi-value">{html.escape(value)}</div>'
        f"{delta_html}"
        "</div>"
    )


def render_kpi_row(cards: list[dict[str, Any]]) -> None:
    """Render a horizontal row of flat KPI cards."""
    if not cards:
        return
    cols = st.columns(len(cards))
    for col, card in zip(cols, cards, strict=False):
        with col:
            st.markdown(
                render_kpi_card(
                    label=str(card.get("label", "")),
                    value=str(card.get("value", "—")),
                    delta=card.get("delta"),
                    delta_tone=str(card.get("delta_tone", "muted")),
                ),
                unsafe_allow_html=True,
            )


def apply_plotly_theme(
    fig: go.Figure,
    height: int = 340,
    title: str | None = None,
    xaxis_title: str | None = None,
    yaxis_title: str | None = None,
    show_legend: bool = True,
) -> go.Figure:
    """Apply clean, publication-grade styling to Plotly figures."""
    fig.update_layout(
        height=height,
        title=dict(text=title, font=dict(size=13, color=PALETTE["ink"])) if title else None,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Inter, Segoe UI, system-ui, sans-serif", size=12, color=PALETTE["slate"]),
        margin=dict(l=12, r=12, t=42 if title else 22, b=16),
        colorway=SERIES_COLORS,
        showlegend=show_legend,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            bgcolor="rgba(0,0,0,0)",
            font=dict(size=11),
        )
        if show_legend
        else None,
        hoverlabel=dict(bgcolor=PALETTE["ink"], font_color="#FFFFFF", font_size=12),
    )
    fig.update_xaxes(
        title=xaxis_title,
        showgrid=False,
        linecolor=PALETTE["border"],
        tickfont=dict(color=PALETTE["muted"], size=11),
    )
    fig.update_yaxes(
        title=yaxis_title,
        gridcolor="#F1F5F9",
        zerolinecolor=PALETTE["border"],
        tickfont=dict(color=PALETTE["muted"], size=11),
    )
    return fig


def render_empty_state(message: str) -> None:
    """Display a quiet empty-state message."""
    st.info(message)


def render_sidebar_brand(db_role: str | None = None) -> None:
    """Render minimal sidebar title and active role line."""
    role_line = (
        f'<div style="font-size:0.72rem; color:#475569; margin-top:0.25rem;">'
        f"Role: <code>{html.escape(db_role)}</code> (read-only)</div>"
        if db_role
        else ""
    )
    st.sidebar.markdown(
        f"""
        <div style="padding-bottom:0.65rem; border-bottom:1px solid #CBD5E1;
                    margin-bottom:0.75rem;">
            <div style="font-size:1.08rem; font-weight:700; color:#0F172A;">Neo-Sousse 2030</div>
            <div style="font-size:0.74rem; color:#64748B;">
                Smart City Analytics &bull; ENISo IA2
            </div>
            {role_line}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar_footer() -> None:
    """Render subtle sidebar metadata footer."""
    st.sidebar.markdown("---")
    st.sidebar.caption("Timezone: `Africa/Tunis` (UTC+1)  \nPrivacy: Law No. 2004-63 / INPDP")


def fmt_num(value: Any, decimals: int = 0, suffix: str = "") -> str:
    """Format numeric values safely without raising on None/NaN."""
    if value is None:
        return "—"
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "—"
    if v != v:
        return "—"
    if decimals == 0:
        return f"{v:,.0f}{suffix}"
    return f"{v:,.{decimals}f}{suffix}"


def fmt_pct(value: Any, decimals: int = 1) -> str:
    """Format percentage value safely."""
    return fmt_num(value, decimals=decimals, suffix="%")


def fmt_tnd(value: Any, decimals: int = 0) -> str:
    """Format Tunisian Dinar currency value safely."""
    return fmt_num(value, decimals=decimals, suffix=" TND")


def aqi_category(aqi: float | None) -> tuple[str, str]:
    """Return concise AQI label and KPI tone."""
    if aqi is None or aqi != aqi:
        return ("No data", "muted")
    if aqi <= 50:
        return ("Good", "good")
    if aqi <= 100:
        return ("Moderate", "warn")
    if aqi <= 150:
        return ("Unhealthy (Sensitive)", "warn")
    return ("Alert", "bad")
