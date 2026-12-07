"""
ui.py
=====
Reusable presentation helpers: banners, cards, empty states, flash messages
and purple-themed Altair charts.
"""

from __future__ import annotations

import html
import textwrap

import altair as alt
import pandas as pd
import streamlit as st

PURPLE = "#4A90D9"
PURPLE_DARK = "#245D96"
PURPLE_MID = "#8CB9E8"
PURPLE_LIGHT = "#EDF5FC"
PURPLE_GRID = "#E3EDF7"
TEXT_MUTED = "#5E7185"
GREEN = "#4FA37A"
AMBER = "#D4A24C"
RED = "#D97A7A"

GRADE_COLORS = ["#245D96", "#3B82C4", "#5A9BD5", "#8CB9E8", "#B7D6F2", "#D8EAF8", "#EEF5FB"]


def render_html(content: str) -> None:
    """Render trusted HTML fragments produced by the UI helpers."""
    st.html(textwrap.dedent(content).strip())


def section_heading(eyebrow: str, title: str, subtitle: str = "") -> None:
    safe_eyebrow = html.escape(eyebrow)
    safe_title = html.escape(title)
    safe_subtitle = html.escape(subtitle)
    render_html(
        f"""
        <div class="sh-section-heading">
            <div class="sh-section-label">{safe_eyebrow}</div>
            <h2>{safe_title}</h2>
            {f"<p>{safe_subtitle}</p>" if safe_subtitle else ""}
        </div>
        """
    )


def page_header(
    eyebrow: str,
    title: str,
    subtitle: str,
    chip_label: str | None = None,
    chip_value: str | None = None,
) -> None:
    safe = {
        "eyebrow": html.escape(eyebrow),
        "title": html.escape(title),
        "subtitle": html.escape(subtitle),
        "chip_label": html.escape(chip_label or ""),
        "chip_value": html.escape(chip_value or ""),
    }
    chip = ""
    if chip_label and chip_value:
        chip = f"""
            <div class="sh-page-chip">
                <span>{safe['chip_label']}</span>
                <strong>{safe['chip_value']}</strong>
            </div>
        """
    render_html(
        f"""
        <div class="sh-page-header">
            <div class="sh-page-header-copy">
                <div class="sh-eyebrow">{safe['eyebrow']}</div>
                <h1>{safe['title']}</h1>
                <p>{safe['subtitle']}</p>
            </div>
            {chip}
        </div>
        """
    )


def metric_card(
    title: str,
    value: str,
    note: str = "",
    accent: str = "purple",
    tag: str = "",
) -> str:
    """Return HTML for a clean summary card used across the app."""
    if accent not in {"purple", "green", "amber", "red"}:
        accent = "purple"
    tag_html = (
        f'<span class="sh-stat-tag">{html.escape(tag)}</span>' if tag else ""
    )
    return f"""
        <div class="sh-stat accent-{accent}">
            <div class="sh-stat-head">
                <span class="sh-stat-title">{html.escape(title)}</span>
                {tag_html}
            </div>
            <div class="sh-stat-value">{html.escape(str(value))}</div>
            <div class="sh-stat-note">{html.escape(note)}</div>
        </div>
    """


def empty_state(icon: str, title: str, message: str) -> None:
    """Render a calm, icon-free empty state.

    The ``icon`` argument is kept for backwards compatibility; decorative
    emoji are intentionally ignored so the interface stays professional.
    """
    render_html(
        f"""
        <div class="sh-empty">
            <div class="sh-empty-mark" aria-hidden="true"></div>
            <strong>{html.escape(title)}</strong>
            <p>{html.escape(message)}</p>
        </div>
        """
    )


def flash(message: str, kind: str = "success") -> None:
    """Store a message that survives the next st.rerun()."""
    st.session_state["_sh_flash"] = {"message": message, "kind": kind}


def show_flash() -> None:
    data = st.session_state.pop("_sh_flash", None)
    if not data:
        return
    message = data.get("message", "")
    kind = data.get("kind", "success")
    if kind == "success":
        st.success(message, icon=":material/check_circle:")
    elif kind == "warning":
        st.warning(message, icon=":material/warning:")
    elif kind == "error":
        st.error(message, icon=":material/error:")
    else:
        st.info(message, icon=":material/info:")


def grade_pill(grade: str) -> str:
    mapping = {
        "A+": "grade-a-plus",
        "A": "grade-a",
        "B+": "grade-b-plus",
        "B": "grade-b",
        "C": "grade-c",
        "D": "grade-d",
        "F": "grade-f",
    }
    css = mapping.get(grade, "grade-none")
    return f'<span class="sh-grade {css}">{html.escape(grade or "—")}</span>'


def grade_breakdown(
    rows,
    empty_message: str = "Grade information will appear after marks are entered.",
) -> None:
    """Render a compact, chart-free grade distribution using HTML bars."""
    normalized = [
        row if isinstance(row, dict) else dict(row) for row in (rows or [])
    ]
    clean_rows = [
        row for row in normalized if int(row.get("students") or 0) > 0
    ]
    if not clean_rows:
        st.info(empty_message)
        return

    total = sum(int(row.get("students") or 0) for row in clean_rows)
    max_count = max(int(row.get("students") or 0) for row in clean_rows)
    mapping = {
        "A+": "grade-a-plus",
        "A": "grade-a",
        "B+": "grade-b-plus",
        "B": "grade-b",
        "C": "grade-c",
        "D": "grade-d",
        "F": "grade-f",
    }

    items = []
    for row in clean_rows:
        grade = str(row.get("grade") or "—")
        count = int(row.get("students") or 0)
        css = mapping.get(grade, "grade-none")
        width = max(8, round(count * 100 / max_count))
        share = round(count * 100 / total) if total else 0
        items.append(
            f"""
            <div class="sh-grade-row">
                <span class="sh-grade {css}">{html.escape(grade)}</span>
                <div class="sh-grade-track">
                    <span class="sh-grade-fill" style="width:{width}%"></span>
                </div>
                <span class="sh-grade-count">{count}</span>
                <span class="sh-grade-share">{share}%</span>
            </div>
            """
        )

    render_html(
        f'<div class="sh-grade-breakdown">{"".join(items)}</div>'
    )


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------

def _empty_chart(message: str, height: int = 260) -> None:
    st.info(message)


def _configure(chart: alt.Chart) -> alt.Chart:
    return (
        chart.configure_view(strokeWidth=0, fill="#FFFFFF")
        .configure_axis(
            labelColor=TEXT_MUTED,
            titleColor=TEXT_MUTED,
            gridColor=PURPLE_GRID,
            domainColor="#D9CCEA",
            tickColor="#D9CCEA",
            labelFontSize=11,
            titleFontSize=11,
        )
        .configure_legend(
            labelColor=TEXT_MUTED,
            titleColor=TEXT_MUTED,
            labelFontSize=11,
            titleFontSize=11,
        )
        .properties(background="#FFFFFF")
    )


def horizontal_bar_chart(
    data: pd.DataFrame,
    category: str,
    value: str,
    category_title: str = "",
    value_title: str = "Average (%)",
    height: int = 300,
    max_value: float | None = 100,
) -> None:
    if data is None or data.empty:
        _empty_chart("No data available for this chart yet.")
        return

    base = alt.Chart(data).mark_bar(cornerRadiusEnd=6, color=PURPLE)
    x_kwargs = {"title": value_title}
    if max_value is not None:
        x_kwargs["scale"] = alt.Scale(domain=[0, max_value])

    chart = base.encode(
        x=alt.X(f"{value}:Q", **x_kwargs),
        y=alt.Y(f"{category}:N", sort="-x", title=category_title),
        tooltip=[
            alt.Tooltip(f"{category}:N", title=category_title or category),
            alt.Tooltip(f"{value}:Q", title=value_title, format=".1f"),
        ],
    )

    labels = base.mark_text(
        align="left",
        baseline="middle",
        dx=6,
        color=PURPLE_DARK,
        fontSize=10,
    ).encode(
        x=alt.X(f"{value}:Q"),
        y=alt.Y(f"{category}:N", sort="-x"),
        text=alt.Text(f"{value}:Q", format=".1f"),
    )

    st.altair_chart(
        _configure((chart + labels).properties(height=height)),
        width="stretch",
        theme=None,
    )


def vertical_bar_chart(
    data: pd.DataFrame,
    category: str,
    value: str,
    category_title: str = "",
    value_title: str = "Students",
    height: int = 300,
    max_value: float | None = None,
) -> None:
    if data is None or data.empty:
        _empty_chart("No data available for this chart yet.")
        return

    y_kwargs = {"title": value_title}
    if max_value is not None:
        y_kwargs["scale"] = alt.Scale(domain=[0, max_value])

    base = alt.Chart(data).mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6, color=PURPLE)
    chart = base.encode(
        x=alt.X(f"{category}:N", sort=None, title=category_title),
        y=alt.Y(f"{value}:Q", **y_kwargs),
        tooltip=[
            alt.Tooltip(f"{category}:N", title=category_title or category),
            alt.Tooltip(f"{value}:Q", title=value_title, format=".1f"),
        ],
    )

    labels = base.mark_text(
        align="center",
        baseline="bottom",
        dy=-5,
        color=PURPLE_DARK,
        fontSize=10,
    ).encode(
        x=alt.X(f"{category}:N", sort=None),
        y=alt.Y(f"{value}:Q"),
        text=alt.Text(f"{value}:Q", format=".0f"),
    )

    st.altair_chart(
        _configure((chart + labels).properties(height=height)),
        width="stretch",
        theme=None,
    )


def donut_chart(
    data: pd.DataFrame,
    category: str,
    value: str,
    height: int = 300,
) -> None:
    if data is None or data.empty or float(data[value].sum()) <= 0:
        _empty_chart("Grade information will appear after marks are entered.")
        return

    chart = (
        alt.Chart(data)
        .mark_arc(innerRadius=62, outerRadius=100, cornerRadius=5, padAngle=2)
        .encode(
            theta=alt.Theta(f"{value}:Q"),
            color=alt.Color(
                f"{category}:N",
                scale=alt.Scale(range=GRADE_COLORS[: len(data)]),
                legend=alt.Legend(title=None, orient="bottom", columns=4),
            ),
            tooltip=[
                alt.Tooltip(f"{category}:N", title="Grade"),
                alt.Tooltip(f"{value}:Q", title="Students"),
            ],
        )
        .properties(height=height)
    )

    st.altair_chart(_configure(chart), width="stretch", theme=None)


def line_chart(
    data: pd.DataFrame,
    x: str,
    y: str,
    x_title: str = "",
    y_title: str = "",
    height: int = 300,
) -> None:
    if data is None or data.empty:
        _empty_chart("No progress data available yet.")
        return

    chart = (
        alt.Chart(data)
        .mark_line(point=alt.OverlayMarkDef(color=PURPLE, size=55), color=PURPLE, strokeWidth=3)
        .encode(
            x=alt.X(f"{x}:O", title=x_title, sort=None),
            y=alt.Y(f"{y}:Q", title=y_title, scale=alt.Scale(domain=[0, 100])),
            tooltip=[
                alt.Tooltip(f"{x}:N", title=x_title or x),
                alt.Tooltip(f"{y}:Q", title=y_title or y, format=".1f"),
            ],
        )
        .properties(height=height)
    )
    st.altair_chart(_configure(chart), width="stretch", theme=None)
