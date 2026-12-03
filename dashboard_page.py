"""
dashboard_page.py
=================
School dashboard: summary cards, academic insights, class overview and a
focused student-support list.
"""

from __future__ import annotations

import html
from datetime import date

import pandas as pd
import streamlit as st

from analytics import (
    get_class_averages,
    get_dashboard_stats,
    get_student_averages,
    get_subject_averages,
)
from class_operations import get_class_overview
from database import get_classes
from ui import (
    horizontal_bar_chart,
    metric_card,
    page_header,
    render_html,
    section_heading,
)


def _insight_bar(stats: dict, classes_assessed: int) -> None:
    render_html(
        f"""
        <div class="sh-insight-bar">
            <div class="sh-insight">
                <span>Pass rate</span>
                <strong>{stats['pass_rate']:.0f}%</strong>
                <small>Assessed students scoring 40% or above</small>
            </div>
            <div class="sh-insight">
                <span>Students below 60%</span>
                <strong>{stats['at_risk']}</strong>
                <small>Students who may need academic support</small>
            </div>
            <div class="sh-insight">
                <span>Classes assessed</span>
                <strong>{classes_assessed}</strong>
                <small>Classes with at least one recorded mark</small>
            </div>
        </div>
        """
    )


def _support_table(student_averages) -> None:
    low_students = [
        row for row in student_averages if (row["percentage"] or 0) < 60
    ][:5]

    if not low_students:
        st.success("No assessed student currently falls below 60%.")
        return

    low_df = pd.DataFrame(
        [
            {
                "Roll": student["roll_number"],
                "Student": student["student_name"],
                "Average (%)": round(student["percentage"] or 0, 1),
            }
            for student in low_students
        ]
    )
    st.dataframe(
        low_df,
        width="stretch",
        hide_index=True,
        height=min(250, 34 * len(low_df) + 38),
        row_height=34,
        column_config={
            "Roll": st.column_config.TextColumn("Roll", width="small"),
            "Average (%)": st.column_config.ProgressColumn(
                "Average (%)",
                min_value=0,
                max_value=100,
                format="%.1f%%",
            ),
        },
    )


def show_dashboard(teacher_email: str) -> None:
    classes = get_classes()
    class_options = {"All Classes": None}
    for item in classes:
        class_options[item["class_name"]] = item["id"]

    page_header(
        "OVERVIEW",
        "Good day, Teacher",
        "A snapshot of your school's students, classes and academic performance.",
        "TODAY",
        date.today().strftime("%d %b %Y"),
    )

    with st.container(key="dash-filters"):
        filter_col, note_col = st.columns([1, 2.4], vertical_alignment="bottom")

        with filter_col:
            selected_class = st.selectbox(
                "Class",
                list(class_options.keys()),
                key="dash_class_filter",
            )

        selected_class_id = class_options[selected_class]
        stats = get_dashboard_stats(selected_class_id)
        student_averages = get_student_averages(selected_class_id)

        with note_col:
            render_html(
                f"""
                <div class="sh-filter-note">
                    Showing <strong>{html.escape(selected_class)}</strong>
                    · {stats['total_students']} students
                    · {stats['marks_recorded']} recorded marks
                </div>
                """
            )

    card_cols = st.columns(4, gap="medium")
    cards = [
        (
            "Total students",
            str(stats["total_students"]),
            f"{stats['assessed']} assessed · {stats['without_marks']} awaiting marks",
            "purple",
        ),
        (
            "Classes",
            str(len(classes)),
            f"Class 1 through Class {classes[-1]['class_name'].split()[-1]}",
            "purple",
        ),
        (
            "Subjects",
            str(stats["total_subjects"]),
            "Active subjects in this view",
            "purple",
        ),
        (
            "Overall average",
            f"{stats['average']:.1f}%",
            f"From {stats['marks_recorded']} recorded marks",
            "green",
        ),
    ]
    for column, card in zip(card_cols, cards):
        with column:
            render_html(metric_card(*card))

    _insight_bar(stats, len(get_class_averages()))

    # ------------------------------------------------------------------
    # Academic insights
    # ------------------------------------------------------------------
    section_heading(
        "ACADEMIC PERFORMANCE",
        "Subject performance",
        "Average score by subject for the current selection.",
    )

    subject_data = get_subject_averages(selected_class_id)

    academic_left, academic_right = st.columns([1.55, 1], gap="large")

    with academic_left:
        with st.container(border=True):
            if subject_data:
                subject_df = pd.DataFrame(
                    [
                        {
                            "Subject": row["subject_name"],
                            "Average (%)": round(row["average"] or 0, 1),
                        }
                        for row in subject_data
                    ]
                )
                horizontal_bar_chart(
                    subject_df,
                    "Subject",
                    "Average (%)",
                    category_title="Subject",
                    value_title="Average (%)",
                    height=240,
                )
            else:
                st.info("Subject performance will appear when marks are entered.")

    with academic_right:
        with st.container(border=True):
            st.markdown("#### Top performer")
            top = stats.get("top_performer")
            if top:
                render_html(
                    f"""
                    <div class="sh-top-performer">
                        <span>HIGHEST AVERAGE</span>
                        <strong>{html.escape(str(top['student_name']))}</strong>
                        <small>
                            Roll {html.escape(str(top['roll_number']))} ·
                            {html.escape(str(top['class_name']))} ·
                            {float(top['percentage'] or 0):.1f}%
                        </small>
                    </div>
                    """
                )
            else:
                st.info("Top performers will appear after marks entry.")

    # ------------------------------------------------------------------
    # School overview and student support
    # ------------------------------------------------------------------
    section_heading(
        "SCHOOL OVERVIEW",
        "Class overview",
        "Enrolment and average performance across every class.",
    )

    overview_left, overview_right = st.columns([1.35, 1], gap="large")

    with overview_left:
        overview_rows = get_class_overview()
        average_by_class = {
            row["class_name"]: row["average"] for row in get_class_averages()
        }

        overview_df = pd.DataFrame(
            [
                {
                    "Class": row["class_name"],
                    "Students": row["students"],
                    "Subjects": row["subjects"],
                    "Average (%)": (
                        round(average_by_class.get(row["class_name"]), 1)
                        if average_by_class.get(row["class_name"]) is not None
                        else None
                    ),
                }
                for row in overview_rows
            ]
        )

        st.dataframe(
            overview_df,
            width="stretch",
            hide_index=True,
            height=min(390, 34 * len(overview_df) + 38),
            row_height=34,
            column_config={
                "Students": st.column_config.NumberColumn("Students", width="small"),
                "Subjects": st.column_config.NumberColumn("Subjects", width="small"),
                "Average (%)": st.column_config.ProgressColumn(
                    "Average (%)", min_value=0, max_value=100, format="%.1f%%"
                ),
            },
        )
        st.caption(
            "Class averages stay blank until marks are recorded for that class."
        )

    with overview_right:
        with st.container(border=True):
            st.markdown("#### Students needing support")
            st.caption("Assessed students with an average below 60%.")
            _support_table(student_averages)
