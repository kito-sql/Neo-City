"""Restrained civic operations design system for Neo-Sousse 2030.

Principles:
- Dark slate-navy sidebar + crisp cool-gray canvas + flat hairline white cards.
- Every visual element encodes data: no decorative icon bubbles, no arbitrary
  progress bars on counts, no clipart silhouettes, no template chrome.
- Consistent radii (10px cards, 6px inner controls, 999px status pills),
  tabular numerals, visible focus rings, and @media (hover: hover) guards.
"""

from __future__ import annotations

import html
from datetime import datetime
from typing import Any

import pandas as pd
import streamlit as st

PALETTE = {
    "sidebar": "#112232",
    "sidebar_hover": "#1A3044",
    "sidebar_border": "#1F364C",
    "sidebar_muted": "#93AEC4",
    "primary": "#0B7D67",
    "teal": "#0D9488",
    "teal_soft": "#E6F4F1",
    "teal_text": "#065F46",
    "blue": "#2563EB",
    "blue_soft": "#EFF6FF",
    "blue_text": "#1D4ED8",
    "amber": "#D97706",
    "amber_soft": "#FEF3C7",
    "amber_text": "#92400E",
    "red": "#DC2626",
    "red_soft": "#FEE2E2",
    "red_text": "#991B1B",
    "slate": "#475569",
    "slate_soft": "#F1F5F9",
    "slate_text": "#334155",
    "ink": "#0F172A",
    "body": "#334155",
    "muted": "#526071",
    "border": "#E2E8F0",
    "canvas": "#F5F7FA",
    "surface": "#FFFFFF",
}

SERIES_COLORS = [
    "#0B7D67",
    "#2563EB",
    "#D97706",
    "#DC2626",
    "#475569",
    "#0891B2",
    "#64748B",
    "#0F172A",
]

DISTRICT_COLORS = {
    "Sousse Medina": "#2563EB",
    "Sousse Jawhara": "#0B7D67",
    "Sousse Riadh": "#475569",
    "Sousse Sidi Abdelhamid": "#DC2626",
    "Hammam Sousse": "#0891B2",
    "Akouda": "#D97706",
}

STATUS_MAP: dict[str, tuple[str, str, str, str]] = {
    "active": ("Active", PALETTE["teal_soft"], PALETTE["teal_text"], PALETTE["teal"]),
    "in_service": ("Active", PALETTE["teal_soft"], PALETTE["teal_text"], PALETTE["teal"]),
    "validated": ("Validated", PALETTE["teal_soft"], PALETTE["teal_text"], PALETTE["teal"]),
    "charging": ("Charging", PALETTE["blue_soft"], PALETTE["blue_text"], PALETTE["blue"]),
    "maintenance": ("Maintenance", PALETTE["amber_soft"], PALETTE["amber_text"], PALETTE["amber"]),
    "pending_validation": (
        "Pending",
        PALETTE["amber_soft"],
        PALETTE["amber_text"],
        PALETTE["amber"],
    ),
    "in_progress": ("In progress", PALETTE["blue_soft"], PALETTE["blue_text"], PALETTE["blue"]),
    "planned": ("Planned", PALETTE["slate_soft"], PALETTE["slate_text"], PALETTE["slate"]),
    "out_of_service": ("Offline", PALETTE["red_soft"], PALETTE["red_text"], PALETTE["red"]),
    "rejected": ("Rejected", PALETTE["red_soft"], PALETTE["red_text"], PALETTE["red"]),
    "retired": ("Retired", PALETTE["slate_soft"], PALETTE["slate_text"], PALETTE["slate"]),
    "cancelled": ("Cancelled", PALETTE["slate_soft"], PALETTE["slate_text"], PALETTE["slate"]),
}

STATUS_HEX = {
    "active": PALETTE["primary"],
    "in_service": PALETTE["primary"],
    "charging": PALETTE["blue"],
    "maintenance": PALETTE["amber"],
    "out_of_service": PALETTE["red"],
    "retired": "#94A3B8",
}

SOURCE_KIND_LABELS = {
    "real_api": "Real API",
    "modeled_cams": "Modeled (CAMS)",
    "real_open_data": "Open data",
    "hybrid_proxy": "Hybrid proxy",
    "synthetic_private": "Synthetic (private)",
}


def rgb_tuple(hex_color: str, alpha: int = 215) -> list[int]:
    """Convert #RRGGBB hex string to [R, G, B, A] list for PyDeck."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return [11, 125, 103, alpha]
    return [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha]


def inject_global_css() -> None:
    """Apply minimal, structured CSS complementing .streamlit/config.toml."""
    st.html(
        f"""
        <style>
        .stMainBlockContainer {{
            max-width: 1400px;
            padding-left: 1.75rem;
            padding-right: 1.75rem;
        }}

        /* Dark slate-navy sidebar */
        section[data-testid="stSidebar"] {{
            background-color: {PALETTE["sidebar"]};
            box-shadow: 1px 0 0 {PALETTE["sidebar_border"]};
        }}
        section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] {{
            padding: 1.15rem 1.1rem 0.65rem 1.1rem;
        }}
        section[data-testid="stSidebar"] [data-testid="stSidebarNavSeparator"] {{
            border-color: {PALETTE["sidebar_border"]};
            margin: 0.55rem 0.9rem;
        }}
        section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] {{
            border-radius: 6px;
            margin: 2px 0.75rem;
            padding: 0.5rem 0.85rem;
            color: #CBD5E1;
            font-size: 0.9rem;
            font-weight: 500;
            -webkit-tap-highlight-color: transparent;
        }}
        @media (hover: hover) {{
            section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"]:hover {{
                background-color: {PALETTE["sidebar_hover"]};
                color: #FFFFFF;
            }}
        }}
        section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"] {{
            background-color: {PALETTE["primary"]};
            color: #FFFFFF;
            font-weight: 600;
        }}
        section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] span {{
            color: inherit;
        }}
        section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] {{
            color: {PALETTE["sidebar_muted"]};
            font-size: 0.72rem;
            font-weight: 600;
            letter-spacing: 0.06em;
            text-transform: uppercase;
            padding-left: 1.1rem;
        }}
        section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"]:focus-visible {{
            outline: 2px solid #5EEAD4;
            outline-offset: 1px;
        }}

        /* Page heading */
        .ns-page-title {{
            font-size: 1.55rem;
            font-weight: 700;
            color: {PALETTE["ink"]};
            letter-spacing: -0.02em;
            line-height: 1.2;
            margin: 0;
        }}
        .ns-page-subtitle {{
            font-size: 0.88rem;
            color: {PALETTE["muted"]};
            margin: 0.2rem 0 0 0;
            line-height: 1.45;
            max-width: 72ch;
        }}

        /* Flat hairline cards (border for structure, subtle depth shadow) */
        div[data-testid="stVerticalBlockBorderWrapper"] {{
            background-color: {PALETTE["surface"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 10px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
        }}

        /* Scroll containment inside modal dialogs / popovers */
        div[role="dialog"], div[data-baseweb="popover"] {{
            overscroll-behavior: contain;
        }}

        /* Clean typographic KPI card (no decorative icons or arbitrary bars) */
        .ns-kpi {{
            background: {PALETTE["surface"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 10px;
            padding: 0.95rem 1.1rem;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
            min-height: 98px;
            height: 100%;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            gap: 0.35rem;
        }}
        .ns-kpi-label {{
            font-size: 0.78rem;
            font-weight: 500;
            color: {PALETTE["muted"]};
            line-height: 1.3;
        }}
        .ns-kpi-value {{
            font-size: 1.58rem;
            font-weight: 700;
            color: {PALETTE["ink"]};
            letter-spacing: -0.02em;
            line-height: 1.15;
            font-variant-numeric: tabular-nums;
        }}
        .ns-kpi-note {{
            font-size: 0.76rem;
            font-weight: 500;
            color: {PALETTE["muted"]};
            line-height: 1.3;
            font-variant-numeric: tabular-nums;
        }}
        .ns-kpi-note.good {{ color: {PALETTE["primary"]}; }}
        .ns-kpi-note.warn {{ color: {PALETTE["amber_text"]}; }}
        .ns-kpi-note.bad {{ color: {PALETTE["red_text"]}; }}

        /* Plain typographic card header */
        .ns-card-hdr {{
            display: flex;
            align-items: baseline;
            justify-content: space-between;
            gap: 0.65rem;
            margin-bottom: 0.5rem;
        }}
        .ns-card-title {{
            font-size: 0.95rem;
            font-weight: 600;
            color: {PALETTE["ink"]};
            line-height: 1.3;
        }}
        .ns-card-meta {{
            font-size: 0.76rem;
            color: {PALETTE["muted"]};
            white-space: nowrap;
        }}

        /* Map legend */
        .ns-legend {{
            display: inline-flex;
            align-items: center;
            gap: 0.9rem;
            flex-wrap: wrap;
            font-size: 0.76rem;
            font-weight: 500;
            color: {PALETTE["body"]};
            margin-top: 0.4rem;
        }}
        .ns-legend-item {{
            display: inline-flex;
            align-items: center;
            gap: 0.35rem;
        }}
        .ns-dot {{
            width: 8px;
            height: 8px;
            border-radius: 50%;
            display: inline-block;
            flex-shrink: 0;
        }}

        /* Data-bearing sensor uptime bars (0–100% real SLA) */
        .ns-prog-list {{
            display: flex;
            flex-direction: column;
            gap: 0.82rem;
            padding: 0.25rem 0 0.1rem 0;
        }}
        .ns-prog-row {{
            display: grid;
            grid-template-columns: 78px 1fr 40px;
            align-items: center;
            gap: 0.7rem;
        }}
        .ns-prog-name {{
            font-size: 0.83rem;
            font-weight: 500;
            color: {PALETTE["body"]};
            white-space: nowrap;
        }}
        .ns-prog-track {{
            height: 7px;
            width: 100%;
            background: #EDF1F6;
            border-radius: 999px;
            overflow: hidden;
        }}
        .ns-prog-fill {{
            height: 100%;
            border-radius: 999px;
        }}
        .ns-prog-val {{
            text-align: right;
            font-size: 0.82rem;
            font-weight: 600;
            color: {PALETTE["ink"]};
            font-variant-numeric: tabular-nums;
        }}

        /* Activity feed */
        .ns-act-list {{
            display: flex;
            flex-direction: column;
        }}
        .ns-act-row {{
            display: grid;
            grid-template-columns: 10px 1fr auto;
            gap: 0.6rem;
            align-items: start;
            padding: 0.56rem 0;
            border-bottom: 1px solid #F1F5F9;
        }}
        .ns-act-row:last-child {{
            border-bottom: none;
            padding-bottom: 0.1rem;
        }}
        .ns-act-dot {{
            width: 7px;
            height: 7px;
            border-radius: 50%;
            margin-top: 0.38rem;
        }}
        .ns-act-title {{
            font-size: 0.82rem;
            font-weight: 600;
            color: {PALETTE["ink"]};
            line-height: 1.3;
        }}
        .ns-act-detail {{
            font-size: 0.76rem;
            color: {PALETTE["muted"]};
            line-height: 1.3;
            margin-top: 0.1rem;
        }}
        .ns-act-time {{
            font-size: 0.74rem;
            color: {PALETTE["muted"]};
            white-space: nowrap;
            font-variant-numeric: tabular-nums;
        }}

        /* Fleet snapshot table */
        .ns-tbl {{
            width: 100%;
            border-collapse: collapse;
            font-size: 0.82rem;
        }}
        .ns-tbl th {{
            text-align: left;
            font-size: 0.73rem;
            font-weight: 600;
            color: {PALETTE["muted"]};
            padding: 0.44rem 0.45rem;
            border-bottom: 1px solid {PALETTE["border"]};
            background: #F8FAFC;
        }}
        .ns-tbl td {{
            padding: 0.56rem 0.45rem;
            border-bottom: 1px solid #F1F5F9;
            color: {PALETTE["body"]};
            vertical-align: middle;
            white-space: nowrap;
            font-variant-numeric: tabular-nums;
        }}
        .ns-tbl tr:last-child td {{
            border-bottom: none;
        }}
        .ns-plate {{
            font-weight: 600;
            color: {PALETTE["ink"]};
        }}
        .ns-pill {{
            display: inline-block;
            padding: 0.15rem 0.52rem;
            border-radius: 999px;
            font-size: 0.72rem;
            font-weight: 600;
            line-height: 1.25;
            white-space: nowrap;
        }}

        /* Utilitarian sidebar footer */
        .ns-side-footer {{
            margin-top: 0.9rem;
            padding: 0.75rem 0.55rem 0.25rem 0.55rem;
            font-size: 0.72rem;
            color: {PALETTE["sidebar_muted"]};
            line-height: 1.55;
        }}
        .ns-side-footer strong {{
            color: #CBD5E1;
            font-weight: 600;
        }}

        /* Quiet provenance line */
        .ns-prov-caption {{
            font-size: 0.75rem;
            color: {PALETTE["muted"]};
            margin-top: 0.6rem;
            line-height: 1.45;
        }}

        /* Table radius matching outer card hierarchy */
        div[data-testid="stDataFrame"] {{
            border-radius: 6px;
            overflow: hidden;
        }}
        </style>
        """
    )


def render_sidebar_footer(db_user: str | None = None, anchor_label: str = "") -> None:
    """Render concise operational metadata at the bottom of the sidebar."""
    role = html.escape(db_user) if db_user else "role_dashboard"
    anchor = f"<br/>Anchor: {html.escape(anchor_label)} UTC+1" if anchor_label else ""
    st.sidebar.html(
        f"""
        <div class="ns-side-footer">
            <strong>{role}</strong> (read-only){anchor}<br/>
            Africa/Tunis &bull; Law 2004-63
        </div>
        """
    )


def render_page_heading(title: str, subtitle: str) -> None:
    """Render clean heading and short subtitle with zero breadcrumb chrome."""
    st.html(
        f"""
        <div>
            <h1 class="ns-page-title">{html.escape(title)}</h1>
            <p class="ns-page-subtitle">{html.escape(subtitle)}</p>
        </div>
        """
    )


def render_card_header(title: str, right_text: str | None = None) -> None:
    """Render a plain, icon-free card header with optional right-aligned note."""
    meta_html = f'<span class="ns-card-meta">{html.escape(right_text)}</span>' if right_text else ""
    st.html(
        f"""
        <div class="ns-card-hdr">
            <span class="ns-card-title">{html.escape(title)}</span>
            {meta_html}
        </div>
        """
    )


def render_kpi_row(cards: list[dict[str, Any]]) -> None:
    """Render equal-height typographic KPI cards without decorative icons or fake bars."""
    if not cards:
        return
    cols = st.columns(len(cards), gap="medium")
    for col, card in zip(cols, cards, strict=False):
        label = html.escape(str(card.get("label", "")))
        value = html.escape(str(card.get("value", "—")))
        note = card.get("note") or card.get("delta")
        tone = str(card.get("tone") or card.get("delta_tone") or "muted")
        cls = f"ns-kpi-note {tone}" if tone in {"good", "warn", "bad"} else "ns-kpi-note"
        note_html = f'<div class="{cls}">{html.escape(str(note))}</div>' if note else ""
        with col:
            st.html(
                '<div class="ns-kpi">'
                f'<div class="ns-kpi-label">{label}</div>'
                f'<div class="ns-kpi-value">{value}</div>'
                f"{note_html}"
                "</div>"
            )


def render_status_legend(items: list[tuple[str, str]]) -> None:
    """Render compact map legend pairing dots with explicit status text."""
    parts = [
        f'<span class="ns-legend-item">'
        f'<span class="ns-dot" style="background:{color};"></span>'
        f"{html.escape(label)}</span>"
        for label, color in items
    ]
    st.html(f'<div class="ns-legend">{"".join(parts)}</div>')


def render_progress_rows(rows: list[dict[str, Any]]) -> None:
    """Render real 0–100% SLA uptime bars with restrained semantic coloring."""
    items_html = []
    for row in rows:
        pct = max(0.0, min(100.0, float(row.get("pct") or 0.0)))
        if pct >= 95:
            bar_color = PALETTE["primary"]
        elif pct >= 85:
            bar_color = PALETTE["blue"]
        else:
            bar_color = PALETTE["amber"]
        label = html.escape(str(row.get("label", "")))
        items_html.append(
            '<div class="ns-prog-row">'
            f'<span class="ns-prog-name">{label}</span>'
            f'<div class="ns-prog-track"><div class="ns-prog-fill" '
            f'style="width:{pct:.1f}%;background:{bar_color};"></div></div>'
            f'<span class="ns-prog-val">{pct:.0f}%</span>'
            "</div>"
        )
    st.html(f'<div class="ns-prog-list">{"".join(items_html)}</div>')


def render_activity_feed(items: list[dict[str, str]]) -> None:
    """Render concise operational events with status dot and relative timestamp."""
    tone_hex = {
        "good": PALETTE["primary"],
        "warn": PALETTE["amber"],
        "bad": PALETTE["red"],
        "info": PALETTE["blue"],
    }
    rows_html = []
    for item in items:
        dot = tone_hex.get(item.get("tone", "info"), PALETTE["blue"])
        rows_html.append(
            '<div class="ns-act-row">'
            f'<span class="ns-act-dot" style="background:{dot};"></span>'
            "<div>"
            f'<div class="ns-act-title">{html.escape(item.get("title", ""))}</div>'
            f'<div class="ns-act-detail">{html.escape(item.get("detail", ""))}</div>'
            "</div>"
            f'<span class="ns-act-time">{html.escape(item.get("time_label", ""))}</span>'
            "</div>"
        )
    st.html(f'<div class="ns-act-list">{"".join(rows_html)}</div>')


def render_fleet_table(rows: list[dict[str, str]]) -> None:
    """Render compact fleet snapshot table with semantic status pills."""
    body_html = []
    for row in rows:
        raw_status = str(row.get("status", "planned"))
        label, bg, fg, _dot = STATUS_MAP.get(
            raw_status, (raw_status.replace("_", " ").title(), "#F1F5F9", "#334155", "#64748B")
        )
        body_html.append(
            "<tr>"
            f'<td class="ns-plate">{html.escape(str(row.get("vehicle", "")))}</td>'
            f'<td><span class="ns-pill" style="background:{bg};color:{fg};">'
            f"{html.escape(label)}</span></td>"
            f"<td>{html.escape(str(row.get('route', '—')))}</td>"
            "</tr>"
        )
    st.html(
        '<table class="ns-tbl">'
        "<thead><tr><th>Vehicle</th><th>Status</th><th>Latest corridor</th></tr></thead>"
        f"<tbody>{''.join(body_html)}</tbody></table>"
    )


def render_provenance_caption(prov_df: pd.DataFrame | None = None) -> None:
    """Render quiet single-line source provenance footer."""
    if prov_df is not None and not prov_df.empty and "source_kind" in prov_df.columns:
        parts = []
        row_col = "cumulative_rows_loaded" if "cumulative_rows_loaded" in prov_df.columns else None
        for kind, sub in prov_df.groupby("source_kind", dropna=True):
            label = SOURCE_KIND_LABELS.get(str(kind), str(kind))
            if row_col:
                n_rows = int(pd.to_numeric(sub[row_col], errors="coerce").fillna(0).sum())
                parts.append(f"{label} ({n_rows:,})")
            else:
                parts.append(f"{label} ({len(sub)})")
        text = ", ".join(parts)
        st.html(
            f'<div class="ns-prov-caption">Data sources: {html.escape(text)}. '
            "Read-only session; pseudonymized citizen views only.</div>"
        )


def render_empty_state(message: str) -> None:
    st.info(message, icon=":material/info:")


# ---------------------------------------------------------------------------
# Apache ECharts 6.1 helper builders
# ---------------------------------------------------------------------------


def _base_grid(top: int = 30, bottom: int = 58, left: int = 14, right: int = 18) -> dict[str, Any]:
    return {"top": top, "bottom": bottom, "left": left, "right": right, "containLabel": True}


def echarts_line(
    df: pd.DataFrame,
    x_col: str,
    y_cols: list[tuple[str, str, str]],
    *,
    y_unit: str = "",
    area: bool = False,
    smooth: bool = True,
    y_min: float | None = None,
    y_max: float | None = None,
    mark_lines: list[tuple[float, str, str]] | None = None,
) -> dict[str, Any]:
    """Build a clean ECharts line spec from a wide DataFrame."""
    series: list[dict[str, Any]] = []
    for idx, (col, label, color) in enumerate(y_cols):
        item: dict[str, Any] = {
            "name": label,
            "type": "line",
            "smooth": smooth,
            "showSymbol": False,
            "symbolSize": 5,
            "lineStyle": {"width": 2, "color": color},
            "itemStyle": {"color": color},
            "encode": {"x": x_col, "y": col},
        }
        if area:
            item["areaStyle"] = {"opacity": 0.06, "color": color}
        if idx == 0 and mark_lines:
            item["markLine"] = {
                "symbol": "none",
                "silent": True,
                "label": {"position": "insideEndTop", "fontSize": 11},
                "data": [
                    {
                        "yAxis": val,
                        "name": lbl,
                        "lineStyle": {"type": "dashed", "color": colr, "width": 1.3},
                        "label": {"formatter": lbl},
                    }
                    for val, lbl, colr in mark_lines
                ],
            }
        series.append(item)

    y_axis: dict[str, Any] = {
        "type": "value",
        "name": y_unit,
        "nameTextStyle": {"fontSize": 11, "color": PALETTE["muted"], "padding": [0, 0, 0, 4]},
        "splitLine": {"lineStyle": {"color": "#EEF2F6"}},
        "axisLabel": {"fontSize": 11, "color": PALETTE["muted"]},
    }
    if y_min is not None:
        y_axis["min"] = y_min
    if y_max is not None:
        y_axis["max"] = y_max

    return {
        "tooltip": {"trigger": "axis"},
        "legend": {
            "bottom": 0,
            "icon": "circle",
            "itemWidth": 8,
            "itemHeight": 8,
            "itemGap": 14,
            "textStyle": {"fontSize": 11.5, "color": PALETTE["body"]},
        },
        "grid": _base_grid(top=32, bottom=62, left=14, right=18),
        "dataset": {"source": df},
        "xAxis": {
            "type": "category",
            "boundaryGap": False,
            "axisLine": {"lineStyle": {"color": PALETTE["border"]}},
            "axisTick": {"show": False},
            "axisLabel": {"fontSize": 11, "color": PALETTE["muted"], "margin": 10},
        },
        "yAxis": y_axis,
        "series": series,
    }


def echarts_bar(
    df: pd.DataFrame,
    x_col: str,
    y_series: list[tuple[str, str, str]],
    *,
    horizontal: bool = False,
    stacked: bool = False,
    y_name: str = "",
    y_max: float | None = None,
    show_legend: bool = True,
    line_overlay: tuple[str, str, str] | None = None,
) -> dict[str, Any]:
    """Build a clean ECharts bar, grouped, or stacked chart spec."""
    series: list[dict[str, Any]] = []
    for col, label, color in y_series:
        s: dict[str, Any] = {
            "name": label,
            "type": "bar",
            "barMaxWidth": 32,
            "itemStyle": {"color": color, "borderRadius": 0 if stacked else [3, 3, 0, 0]},
            "encode": {"x": col, "y": x_col} if horizontal else {"x": x_col, "y": col},
        }
        if horizontal and not stacked:
            s["itemStyle"]["borderRadius"] = [0, 3, 3, 0]
        if stacked:
            s["stack"] = "total"
            s["stackStrategy"] = "all"
        series.append(s)

    if line_overlay is not None and not horizontal:
        l_col, l_label, l_color = line_overlay
        series.append(
            {
                "name": l_label,
                "type": "line",
                "smooth": False,
                "symbolSize": 5,
                "lineStyle": {"width": 1.8, "type": "dashed", "color": l_color},
                "itemStyle": {"color": l_color},
                "encode": {"x": x_col, "y": l_col},
            }
        )

    cat_axis = {
        "type": "category",
        "axisLine": {"lineStyle": {"color": PALETTE["border"]}},
        "axisTick": {"show": False},
        "axisLabel": {
            "fontSize": 11,
            "color": PALETTE["body"],
            "interval": 0,
            "width": 84,
            "overflow": "break",
        },
    }
    val_axis: dict[str, Any] = {
        "type": "value",
        "name": y_name,
        "nameLocation": "middle" if horizontal else "end",
        "nameGap": 26 if horizontal else 10,
        "nameTextStyle": {"fontSize": 11, "color": PALETTE["muted"]},
        "splitLine": {"lineStyle": {"color": "#EEF2F6"}},
        "axisLabel": {"fontSize": 11, "color": PALETTE["muted"]},
    }
    if y_max is not None:
        val_axis["max"] = y_max

    bottom_pad = (66 if horizontal else 56) if show_legend else (40 if horizontal else 22)
    spec: dict[str, Any] = {
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "grid": _base_grid(top=32, bottom=bottom_pad, left=14, right=22),
        "dataset": {"source": df},
        "xAxis": val_axis if horizontal else cat_axis,
        "yAxis": cat_axis if horizontal else val_axis,
        "series": series,
    }
    if show_legend:
        spec["legend"] = {
            "bottom": 0,
            "icon": "circle",
            "itemWidth": 8,
            "itemHeight": 8,
            "itemGap": 16,
            "textStyle": {"fontSize": 11.5, "color": PALETTE["body"]},
        }
    return spec


def echarts_heatmap(
    x_labels: list[str],
    y_labels: list[str],
    triples: list[Any],
    *,
    vmin: float,
    vmax: float,
    colors: list[str],
    unit_suffix: str = "",
) -> dict[str, Any]:
    """Build a clean ECharts heatmap spec."""
    return {
        "tooltip": {"position": "top", "formatter": f"{{c}}{unit_suffix}"},
        "grid": {"top": 12, "bottom": 34, "left": 18, "right": 18, "containLabel": True},
        "xAxis": {
            "type": "category",
            "data": x_labels,
            "axisLine": {"show": False},
            "axisTick": {"show": False},
            "axisLabel": {"fontSize": 12, "color": PALETTE["body"]},
        },
        "yAxis": {
            "type": "category",
            "data": y_labels,
            "axisLine": {"show": False},
            "axisTick": {"show": False},
            "axisLabel": {"fontSize": 12, "color": PALETTE["body"]},
        },
        "visualMap": {"min": vmin, "max": vmax, "show": False, "inRange": {"color": colors}},
        "series": [
            {
                "type": "heatmap",
                "data": triples,
                "label": {"show": True, "fontSize": 12, "fontWeight": 600},
                "itemStyle": {"borderColor": "#FFFFFF", "borderWidth": 2, "borderRadius": 5},
            }
        ],
    }


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------


def fmt_num(value: Any, decimals: int = 0, suffix: str = "") -> str:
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
    return fmt_num(value, decimals=decimals, suffix="%")


def fmt_tnd(value: Any, decimals: int = 0) -> str:
    return fmt_num(value, decimals=decimals, suffix=" TND")


def aqi_category(aqi: float | None) -> tuple[str, str]:
    """Return AQI label and tone aligned with DB >=100 / >=150 warning/critical thresholds."""
    if aqi is None or aqi != aqi:
        return ("No data", "muted")
    if aqi < 50:
        return ("Good", "good")
    if aqi < 100:
        return ("Moderate", "warn")
    if aqi < 150:
        return ("Unhealthy", "warn")
    return ("Critical", "bad")


def relative_time_label(event_ts: Any, ref_ts: datetime) -> str:
    """Format timestamp relative to the active reference anchor."""
    if event_ts is None or pd.isna(event_ts):
        return "—"
    try:
        ev = pd.Timestamp(event_ts)
        if ev.tzinfo is None:
            ev = ev.tz_localize("UTC")
        ev_utc = ev.to_pydatetime().astimezone(pd.Timestamp(ref_ts).tzinfo or ev.tzinfo)
        delta_s = max(0, int((ref_ts - ev_utc).total_seconds()))
    except (TypeError, ValueError):
        return "—"
    if delta_s < 60:
        return "just now"
    if delta_s < 3600:
        return f"{delta_s // 60}m ago"
    if delta_s < 86400:
        return f"{delta_s // 3600}h ago"
    return f"{delta_s // 86400}d ago"
