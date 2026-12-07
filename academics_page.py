"""
academics_page.py
=================
Academic Performance workspace with two clear sections: Marks Entry and
Generate Report.

Marks are entered on one page using the class-wise subjects already stored in
SQLite. The report section previews the selected exam and produces a single A4
PDF report card. No class analytics, rankings or duplicate report downloads
are calculated here.
"""

from __future__ import annotations

import html
import re

import pandas as pd
import streamlit as st

from academic_operations import (
    get_exam_options,
    get_marks_map,
    get_student_overall_report,
    get_student_report,
    get_students_for_class,
    get_year_options,
    save_marks,
)
from database import get_classes, get_subjects
from pdf_report import (
    build_student_overall_report_pdf,
    build_student_report_pdf,
)
from ui import (
    empty_state,
    flash,
    metric_card,
    page_header,
    render_html,
    section_heading,
    show_flash,
)
from utils import current_academic_year


OVERALL_EXAM_LABEL = "Overall (All Exams)"


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", str(text)).strip("_")


def _clear_mark_entry_state() -> None:
    """Drop in-progress mark values when the marks selection changes."""
    for key in list(st.session_state.keys()):
        if isinstance(key, str) and key.startswith("mark_input_"):
            st.session_state.pop(key, None)


def _clear_student_keys(prefix: str) -> None:
    for key in list(st.session_state.keys()):
        if isinstance(key, str) and key.startswith(prefix):
            st.session_state.pop(key, None)


def _bump_epoch(name: str) -> None:
    """Advance a widget generation so recreated widgets start empty."""
    st.session_state[name] = st.session_state.get(name, 0) + 1


def _reset_marks_selection() -> None:
    """Changing class must not carry the previous student's marks across."""
    _bump_epoch("marks_epoch")
    _clear_student_keys("marks_student")
    _clear_mark_entry_state()


def _reset_report_selection() -> None:
    """Changing class must not carry the previous report student across."""
    _bump_epoch("report_epoch")
    _clear_student_keys("report_student")


def _student_selector(class_id, key_prefix, epoch):
    """Student dropdown with an explicit empty state (no auto-selection)."""
    students = get_students_for_class(class_id)

    if not students:
        return None, students

    options = {
        f"{row['roll_number']} · {row['student_name']}": dict(row)
        for row in students
    }
    label = st.selectbox(
        "Student",
        list(options.keys()),
        index=None,
        placeholder="Select roll number / student",
        key=f"{key_prefix}_student_{epoch}",
    )
    return (options[label] if label else None), students


def _student_banner(student) -> None:
    render_html(
        f"""
        <div class="sh-student-card">
            <div class="sh-student-avatar">{html.escape(str(student['student_name'])[:1].upper())}</div>
            <div class="sh-student-copy">
                <strong>{html.escape(str(student['student_name']))}</strong>
                <span>Roll No. {html.escape(str(student['roll_number']))} ·
                      {html.escape(str(student['class_name']))}</span>
                <small>Parent: {html.escape(str(student.get('parent_name') or 'Not provided'))} ·
                       Contact: {html.escape(str(student.get('phone') or 'Not provided'))}</small>
            </div>
        </div>
        """
    )


def _result_label(percentage) -> str:
    if percentage is None:
        return "—"
    return "Pass" if percentage >= 40 else "Fail"


# ---------------------------------------------------------------------------
# Marks entry
# ---------------------------------------------------------------------------

def _apply_pending_marks_reset() -> None:
    if not st.session_state.pop("_pending_marks_reset", False):
        return
    _bump_epoch("marks_epoch")
    _clear_student_keys("marks_student")
    _clear_mark_entry_state()
    for key in ("marks_class", "marks_exam", "marks_year"):
        st.session_state.pop(key, None)


def _render_marks_entry(class_names, class_options, exam_options, year_options) -> None:
    section_heading(
        "ASSESSMENT",
        "Enter or update marks",
        "Choose the class, student, exam and academic year, then record every "
        "subject mark on this page.",
    )

    _apply_pending_marks_reset()

    selection_cols = st.columns([1, 1.7])

    with selection_cols[0]:
        marks_class = st.selectbox(
            "Class",
            class_names,
            key="marks_class",
            on_change=_reset_marks_selection,
        )
    marks_class_id = class_options[marks_class]

    with selection_cols[1]:
        selected_student, students = _student_selector(
            marks_class_id,
            "marks",
            st.session_state.get("marks_epoch", 0),
        )

    exam_cols = st.columns([1.3, 1.0])
    with exam_cols[0]:
        marks_exam = st.selectbox(
            "Exam",
            exam_options,
            key="marks_exam",
            on_change=_clear_mark_entry_state,
        )

    with exam_cols[1]:
        marks_year = st.selectbox(
            "Academic Year",
            year_options,
            key="marks_year",
            on_change=_clear_mark_entry_state,
        )

    if selected_student is None:
        empty_state(
            "🎓",
            "Select a student",
            "Choose a student to enter or update subject marks.",
        )
        return

    subjects = get_subjects(marks_class_id)
    if not subjects:
        empty_state(
            "📚",
            "No subjects configured",
            "Add subjects for this class in Classes & Subjects.",
        )
        return

    student_id = selected_student["id"]
    context = (student_id, marks_exam, marks_year)

    # After a successful save the entry fields are cleared once, before the
    # number inputs are created. Saved marks remain untouched in SQLite.
    reset_entry = st.session_state.pop("_reset_mark_inputs", None) == context
    if reset_entry:
        _clear_mark_entry_state()
    entry_epoch = st.session_state.get("mark_entry_epoch", 0)

    existing = get_marks_map(student_id, marks_exam, marks_year)
    _student_banner(selected_student)

    st.markdown("#### Subject marks")
    st.caption(
        "Marks must be between 0 and the maximum shown. Leave a subject blank "
        "to leave it unrecorded. All input fields clear after a successful "
        "save; saved marks stay in SQLite."
    )

    heading_cols = st.columns([2.4, 1.0, 1.4], vertical_alignment="bottom")
    heading_cols[0].markdown("**Subject**")
    heading_cols[1].markdown("**Maximum Marks**")
    heading_cols[2].markdown("**Marks Obtained**")

    mark_values: dict[int, float | None] = {}

    for subject in subjects:
        subject_id = subject["id"]
        row = st.columns([2.4, 1.0, 1.4], vertical_alignment="center")
        row[0].markdown(html.escape(str(subject["subject_name"])))
        row[1].markdown(f"{subject['max_marks']:g}")

        input_key = (
            f"mark_input_{student_id}_{subject_id}_"
            f"{_slug(marks_exam)}_{_slug(marks_year)}_{entry_epoch}"
        )
        default_value = (
            None
            if reset_entry
            else (
                float(existing[subject_id])
                if subject_id in existing
                else None
            )
        )

        with row[2]:
            mark_values[subject_id] = st.number_input(
                f"Marks obtained for {subject['subject_name']}",
                min_value=0.0,
                max_value=float(subject["max_marks"] or 0),
                value=default_value,
                step=0.5,
                format="%.1f",
                placeholder="Not entered",
                key=input_key,
                label_visibility="collapsed",
            )

    if st.button(
        "Save Marks",
        type="primary",
        width="stretch",
        key="save_marks_submit",
    ):
        success, message = save_marks(
            student_id,
            marks_exam,
            marks_year,
            mark_values,
        )
        if success:
            st.session_state["_reset_mark_inputs"] = context
            st.session_state["_pending_marks_reset"] = True
            _bump_epoch("mark_entry_epoch")
            flash(message)
            st.rerun()
        else:
            st.error(message)

    # Saved marks are always read from SQLite so the summary is reliable.
    saved = get_marks_map(student_id, marks_exam, marks_year)
    saved_rows = [
        {
            "Subject": subject["subject_name"],
            "Maximum Marks": subject["max_marks"],
            "Saved Marks": (
                round(float(saved[subject["id"]]), 1)
                if subject["id"] in saved
                else None
            ),
        }
        for subject in subjects
    ]

    st.markdown("#### Saved marks")
    if not saved:
        st.info(
            "No marks are saved for this student, exam and academic year yet."
        )
        return

    st.dataframe(
        pd.DataFrame(saved_rows),
        width="stretch",
        hide_index=True,
    )


# ---------------------------------------------------------------------------
# Generate report
# ---------------------------------------------------------------------------

def _render_generate_report(class_names, class_options, exam_options, year_options) -> None:
    section_heading(
        "REPORT CARD",
        "Generate report",
        "Select the class, student, exam and academic year. Choose "
        f"“{OVERALL_EXAM_LABEL}” for the whole academic year, "
        "then generate one A4 PDF report card.",
    )

    report_cols = st.columns([1, 1.7, 1.1, 0.9])

    with report_cols[0]:
        report_class = st.selectbox(
            "Class",
            class_names,
            key="report_class",
            on_change=_reset_report_selection,
        )
    report_class_id = class_options[report_class]

    with report_cols[1]:
        report_student, students = _student_selector(
            report_class_id,
            "report",
            st.session_state.get("report_epoch", 0),
        )

    with report_cols[2]:
        report_exam = st.selectbox(
            "Exam",
            [OVERALL_EXAM_LABEL] + list(exam_options),
            key="report_exam",
        )

    with report_cols[3]:
        report_year = st.selectbox(
            "Academic Year", year_options, key="report_year"
        )

    if report_student is None:
        empty_state(
            "📄",
            "Select a student",
            "Choose a student to preview the report card.",
        )
        return

    is_overall = report_exam == OVERALL_EXAM_LABEL
    if is_overall:
        report = get_student_overall_report(
            report_student["id"], report_year
        )
    else:
        report = get_student_report(
            report_student["id"], report_exam, report_year
        )

    if report is None:
        st.error("Student record could not be loaded.")
        return

    if not report["has_marks"]:
        empty_state(
            "📝",
            "No marks recorded",
            (
                f"No marks are saved for {report_year}. "
                "Use Marks Entry to add them."
                if is_overall
                else f"No marks are saved for {report_exam} ({report_year}). "
                "Use Marks Entry to add them."
            ),
        )
        return

    student = report["student"]
    _student_banner(student)

    percentage = report["percentage"]
    result = _result_label(percentage)
    percentage_text = (
        f"{percentage:.1f}%" if percentage is not None else "—"
    )

    scope_note = (
        f"All recorded exams · {report_year}"
        if is_overall
        else f"{report_exam} · {report_year}"
    )
    summary_cols = st.columns(4)
    cards = [
        (
            "Total marks",
            f"{report['total_obtained']:g} / {report['total_max']:g}",
            scope_note,
            "purple",
        ),
        (
            "Percentage",
            percentage_text,
            "Across recorded marks",
            "green",
        ),
        (
            "Grade",
            report["grade"],
            "School grading scale",
            "amber",
        ),
        (
            "Result",
            result,
            "40% pass mark",
            "green" if result == "Pass" else "red",
        ),
    ]
    for column, card in zip(summary_cols, cards):
        with column:
            render_html(metric_card(*card))

    if is_overall:
        st.markdown("#### Exam-wise performance")
        exam_df = pd.DataFrame(
            [
                {
                    "Examination": row["exam_name"],
                    "Academic Year": row["academic_year"],
                    "Subjects": row["subjects_count"],
                    "Marks Obtained": round(float(row["total_obtained"]), 1),
                    "Maximum Marks": round(float(row["total_max"]), 1),
                    "Percentage": (
                        round(row["percentage"], 1)
                        if row["percentage"] is not None
                        else None
                    ),
                    "Grade": row["grade"],
                    "Result": row["result"],
                }
                for row in report["exams"]
            ]
        )
        st.dataframe(
            exam_df,
            width="stretch",
            hide_index=True,
            column_config={
                "Percentage": st.column_config.NumberColumn(
                    "Percentage", format="%.1f%%"
                ),
            },
        )

        st.markdown("#### Subject-wise overall performance")
        subject_df = pd.DataFrame(
            [
                {
                    "Subject": row["subject_name"],
                    "Exams": row["exams_count"],
                    "Marks Obtained": round(float(row["total_obtained"]), 1),
                    "Maximum Marks": round(float(row["total_max"]), 1),
                    "Percentage": (
                        round(row["percentage"], 1)
                        if row["percentage"] is not None
                        else None
                    ),
                    "Grade": row["grade"],
                }
                for row in report["subjects"]
            ]
        )
        st.dataframe(
            subject_df,
            width="stretch",
            hide_index=True,
            column_config={
                "Percentage": st.column_config.NumberColumn(
                    "Percentage", format="%.1f%%"
                ),
            },
        )
    else:
        st.markdown("#### Subject-wise marks")
        report_df = pd.DataFrame(
            [
                {
                    "Subject": row["subject_name"],
                    "Maximum Marks": row["max_marks"],
                    "Marks Obtained": (
                        round(float(row["marks_obtained"]), 1)
                        if row["marks_obtained"] is not None
                        else None
                    ),
                    "Percentage": (
                        round(row["percentage"], 1)
                        if row["percentage"] is not None
                        else None
                    ),
                    "Grade": row["grade"],
                }
                for row in report["rows"]
            ]
        )
        st.dataframe(
            report_df,
            width="stretch",
            hide_index=True,
            column_config={
                "Percentage": st.column_config.NumberColumn(
                    "Percentage", format="%.1f%%"
                ),
            },
        )

    st.markdown("#### Teacher remarks")
    remarks = st.text_area(
        "Teacher remarks (optional)",
        key=(
            f"report_remarks_{report_student['id']}_"
            f"{_slug(report_exam)}_{_slug(report_year)}"
        ),
        height=90,
        max_chars=500,
        placeholder="Add a short comment for the parent or guardian.",
        label_visibility="collapsed",
    )

    file_name = (
        f"report_card_{_slug(report_student['roll_number']) or 'student'}_"
        f"{_slug(report_exam)}_{report_year}.pdf"
    )
    context = (
        report_student["id"],
        report_exam,
        report_year,
    )

    if st.button(
        "Generate PDF Report",
        type="primary",
        width="stretch",
        key="generate_report_pdf",
    ):
        try:
            if is_overall:
                pdf_bytes = build_student_overall_report_pdf(
                    report_student["id"],
                    report_year,
                    remarks=remarks,
                )
            else:
                pdf_bytes = build_student_report_pdf(
                    report_student["id"],
                    report_exam,
                    report_year,
                    remarks=remarks,
                )
        except Exception:
            st.error(
                "The report could not be generated. Check the student and marks "
                "details and try again."
            )
        else:
            st.session_state["report_card_pdf"] = {
                "context": context,
                "remarks": remarks,
                "bytes": pdf_bytes,
                "file_name": file_name,
            }

    generated = st.session_state.get("report_card_pdf")
    if generated and generated["context"] == context:
        if generated["remarks"] != remarks:
            st.info(
                "Remarks have changed. Generate the PDF report again to include the "
                "latest remarks."
            )
        else:
            st.download_button(
                "Download PDF Report",
                data=generated["bytes"],
                file_name=generated["file_name"],
                mime="application/pdf",
                type="primary",
                width="stretch",
                key="download_report_pdf",
            )


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------

def show_academics_page() -> None:
    page_header(
        "ACADEMIC PERFORMANCE",
        "Academic Performance",
        "Enter marks and generate one clear report card.",
        "ACADEMIC YEAR",
        current_academic_year(),
    )

    show_flash()

    classes = get_classes()
    if not classes:
        empty_state("🏫", "No classes found", "Initialise the database first.")
        return

    class_options = {row["class_name"]: row["id"] for row in classes}
    class_names = list(class_options.keys())
    exam_options = get_exam_options()
    year_options = get_year_options()

    section = st.segmented_control(
        "Academic Performance section",
        ["Marks Entry", "Generate Report"],
        default="Marks Entry",
        required=True,
        key="academics_section",
        label_visibility="collapsed",
        width="stretch",
    )

    if section == "Generate Report":
        _render_generate_report(
            class_names, class_options, exam_options, year_options
        )
    else:
        _render_marks_entry(
            class_names, class_options, exam_options, year_options
        )
