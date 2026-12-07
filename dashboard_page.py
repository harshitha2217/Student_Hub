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


def _initials(name: str) -> str:
    parts = [part for part in str(name or "").replace(".", " ").split() if part]
    return ("".join(part[0] for part in parts[:2]) or "SH").upper()


def _all_class_toppers() -> None:
    """Show the highest-scoring student from every class in one view."""
    rows = get_student_averages()
    toppers: dict[str, object] = {}
    for row in rows:
        toppers.setdefault(row["class_name"], row)

    if not toppers:
        st.info("Toppers will appear once marks are recorded for your classes.")
        return

    ordered = sorted(
        toppers.items(),
        key=lambda item: float(item[1]["percentage"] or 0),
        reverse=True,
    )

    body = "".join(
        "<tr>"
        f"<td>{rank}</td>"
        f"<td>{html.escape(str(class_name))}</td>"
        f"<td>{html.escape(str(row['roll_number']))}</td>"
        f"<td>{html.escape(str(row['student_name']))}</td>"
        f"<td><span class=\"sh-score-pill\">{float(row['percentage'] or 0):.1f}%</span></td>"
        "</tr>"
        for rank, (class_name, row) in enumerate(ordered, start=1)
    )

    render_html(
        f"""
        <div class="sh-support-panel">
            <table class="sh-support-table sh-academic-table">
                <thead>
                    <tr>
                        <th>#</th>
                        <th>Class</th>
                        <th>Roll No.</th>
                        <th>Student Name</th>
                        <th>Average</th>
                    </tr>
                </thead>
                <tbody>{body}</tbody>
            </table>
        </div>
        """
    )


def _all_class_support() -> None:
    """Show every assessed student below 60%, across all classes."""
    rows = [
        row
        for row in get_student_averages()
        if (row["percentage"] or 0) < 60
    ]

    if not rows:
        st.success(
            "No assessed student currently falls below 60% across any class."
        )
        return

    body = "".join(
        f"""
        <tr>
            <td><span class="sh-class-pill">{html.escape(str(row['class_name']))}</span></td>
            <td>{html.escape(str(row['roll_number']))}</td>
            <td><strong>{html.escape(str(row['student_name']))}</strong></td>
            <td><span class="sh-support-score">{float(row['percentage'] or 0):.1f}%</span></td>
        </tr>
        """
        for row in rows
    )

    render_html(
        f"""
        <div class="sh-support-panel">
            <table class="sh-support-table">
                <thead>
                    <tr>
                        <th>Class</th>
                        <th>Roll</th>
                        <th>Student</th>
                        <th>Average</th>
                    </tr>
                </thead>
                <tbody>{body}</tbody>
            </table>
        </div>
        """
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

            # class note removed
    card_cols = st.columns(3, gap="medium")
    cards = [
        (
            "Total students",
            str(stats["total_students"]),
            # f"{stats['assessed']} assessed · {stats['without_marks']} awaiting marks",
            # "purple",
        ),
        (
            "Classes",
            str(len(classes)),
            # f"Class 1 through Class {classes[-1]['class_name'].split()[-1]}",
            # "purple",
        ),
        (
            "Subjects",
            str(stats["total_subjects"]),
            # "purple",
        ),
    ]
    for column, card in zip(card_cols, cards):
        with column:
            render_html(metric_card(*card))



    # ------------------------------------------------------------------
    # School overview and student support
    # ------------------------------------------------------------------
    section_heading(
        "SCHOOL OVERVIEW",
        "Class overview",
        "Enrolment and average performance across every class.",
    )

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

    # ------------------------------------------------------------------
    # Whole-school quick actions
    # ------------------------------------------------------------------
    section_heading(
        "WHOLE SCHOOL",
        "Across all classes",
        "Open a school-wide view of class toppers or students who need support.",
    )

    current_view = st.session_state.get("dash_all_view")
    action_left, action_right = st.columns(2, gap="medium")

    with action_left:
        if st.button(
            "Academic Excellence\nCelebrate student achievements.",
            type="primary" if current_view == "toppers" else "secondary",
            width="stretch",
            key="dash_toppers_button",
        ):
            st.session_state["dash_all_view"] = (
                None if current_view == "toppers" else "toppers"
            )
            st.rerun()

    with action_right:
        if st.button(
            "Learning Support\nSupport learning at every level.",
            type="primary" if current_view == "support" else "secondary",
            width="stretch",
            key="dash_support_button",
        ):
            st.session_state["dash_all_view"] = (
                None if current_view == "support" else "support"
            )
            st.rerun()

    if current_view == "toppers":
        _all_class_toppers()
    elif current_view == "support":
        _all_class_support()
