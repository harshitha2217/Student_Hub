"""
academics_page.py
=================
Academic Performance workspace: marks entry, individual report cards and
class-level performance reports.
"""

from __future__ import annotations

import html
import re
from datetime import date

import pandas as pd
import streamlit as st

from academic_operations import (
    clear_exam_marks,
    get_class_performance,
    get_class_subject_averages,
    get_exam_options,
    get_marks_map,
    get_student_history,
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
from student_operations import get_all_students
from ui import (
    empty_state,
    flash,
    horizontal_bar_chart,
    line_chart,
    metric_card,
    page_header,
    render_html,
    section_heading,
    show_flash,
)
from utils import current_academic_year, grade_for


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", str(text)).strip("_")


def _reset_pdf_student() -> None:
    """Clear the chosen PDF student when the class filter changes."""
    st.session_state.pop("pdf_student", None)


def _clear_mark_entry_state() -> None:
    """Drop in-progress mark values when the marks selection changes.

    Widget state is keyed per student/exam/year, but clearing it explicitly
    makes sure a newly selected student never inherits the previous
    student's typed values.
    """
    for key in list(st.session_state.keys()):
        if isinstance(key, str) and key.startswith("mark_input_"):
            st.session_state.pop(key, None)


def _student_selector(class_id, key_prefix, on_change=None):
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
        key=f"{key_prefix}_student",
        on_change=on_change,
    )
    return options[label], students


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


def show_academics_page() -> None:
    if st.session_state.pop("_reset_clear_marks", False):
        st.session_state["confirm_clear_marks"] = False

    page_header(
        "ACADEMIC PERFORMANCE",
        "Academic Performance",
        "Enter marks, generate report cards and review class-level results.",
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

    tabs = st.tabs(
        [
            "Marks Entry",
            "Student Report Card",
            "Class Performance",
            "PDF Report",
        ],
        key="academics_tabs",
        on_change="rerun",
    )

    # ==================================================================
    # MARKS ENTRY
    # ==================================================================
    with tabs[0]:
        section_heading(
            "ASSESSMENT",
            "Enter or update marks",
            "Choose a class, student, exam and academic year, then record subject marks.",
        )

        config_cols = st.columns([1, 1.7, 1.1, 0.9])

        with config_cols[0]:
            marks_class = st.selectbox(
                "Class", class_names, key="marks_class"
            )
        marks_class_id = class_options[marks_class]

        with config_cols[1]:
            selected_student, students = _student_selector(
                marks_class_id, "marks", on_change=_clear_mark_entry_state
            )

        with config_cols[2]:
            marks_exam = st.selectbox("Exam", exam_options, key="marks_exam")

        with config_cols[3]:
            marks_year = st.selectbox("Academic Year", year_options, key="marks_year")

        if selected_student is None:
            empty_state(
                "🎓",
                "No students in this selection",
                "Add a student to this class first.",
            )
        else:
            subjects = get_subjects(marks_class_id)
            if not subjects:
                empty_state(
                    "📚",
                    "No subjects configured",
                    "Add subjects for this class in Classes & Subjects.",
                )
            else:
                student_id = selected_student["id"]
                existing = get_marks_map(student_id, marks_exam, marks_year)

                reset_context = (student_id, marks_exam, marks_year)
                reset_entry = (
                    st.session_state.get("_reset_mark_inputs") == reset_context
                )

                entered = sum(
                    1 for subject in subjects if subject["id"] in existing
                )
                saved_total = sum(
                    float(existing[subject["id"]])
                    for subject in subjects
                    if subject["id"] in existing
                )
                saved_max = sum(
                    float(subject["max_marks"])
                    for subject in subjects
                    if subject["id"] in existing
                )
                saved_percentage = (
                    saved_total * 100.0 / saved_max if saved_max else 0.0
                )

                _student_banner(selected_student)

                summary_cols = st.columns(4)
                summary_cards = [
                    (
                        "Subjects entered",
                        f"{entered} / {len(subjects)}",
                        marks_exam,
                        "purple",
                    ),
                    (
                        "Saved total",
                        f"{saved_total:g} / {saved_max:g}",
                        marks_year,
                        "green",
                    ),
                    (
                        "Current average",
                        f"{saved_percentage:.1f}%",
                        "Based on saved marks",
                        "amber",
                    ),
                    (
                        "Current grade",
                        grade_for(saved_percentage) if saved_max else "—",
                        "Auto-calculated",
                        "red",
                    ),
                ]
                for column, card in zip(summary_cols, summary_cards):
                    with column:
                        render_html(metric_card(*card))

                st.markdown("#### Subject marks")
                st.caption(
                    "Leave a field blank to clear that subject's saved mark. "
                    "Fields clear after saving. Marks are saved per exam and "
                    "academic year."
                )

                form_key = (
                    f"marks_form_{student_id}_{_slug(marks_exam)}_{_slug(marks_year)}"
                )
                with st.form(form_key):
                    mark_values = {}
                    mark_col1, mark_col2 = st.columns(2, gap="large")

                    for index, subject in enumerate(subjects):
                        column = mark_col1 if index % 2 == 0 else mark_col2
                        input_key = (
                            f"mark_input_{student_id}_{subject['id']}_"
                            f"{_slug(marks_exam)}_{_slug(marks_year)}"
                        )
                        if reset_entry:
                            st.session_state[input_key] = None
                        with column:
                            mark_values[subject["id"]] = st.number_input(
                                f"{subject['subject_name']} (max {subject['max_marks']})",
                                min_value=0.0,
                                max_value=float(subject["max_marks"]),
                                value=(
                                    None
                                    if reset_entry
                                    else (
                                        float(existing[subject["id"]])
                                        if subject["id"] in existing
                                        else None
                                    )
                                ),
                                step=0.5,
                                format="%.1f",
                                placeholder="Not entered",
                                key=input_key,
                            )

                    if reset_entry:
                        st.session_state.pop("_reset_mark_inputs", None)

                    save_submitted = st.form_submit_button(
                        "Save Marks",
                        type="primary",
                        width="stretch",
                    )

                    if save_submitted:
                        success, message = save_marks(
                            student_id,
                            marks_exam,
                            marks_year,
                            mark_values,
                        )
                        if success:
                            # Clear the entry fields once the marks are saved.
                            st.session_state["_reset_mark_inputs"] = reset_context
                            flash(message)
                            st.rerun()
                        else:
                            st.error(message)

                with st.expander("Clear all marks for this exam"):
                    st.warning(
                        "This removes every subject mark for "
                        f"{selected_student['student_name']} in "
                        f"{marks_exam} ({marks_year})."
                    )
                    confirm_clear = st.checkbox(
                        "I understand and want to clear these marks.",
                        key="confirm_clear_marks",
                    )
                    if st.button(
                        "Clear Marks for This Exam",
                        type="primary",
                        disabled=not confirm_clear or not existing,
                        width="stretch",
                        key="clear_marks_submit",
                    ):
                        success, message = clear_exam_marks(
                            student_id, marks_exam, marks_year
                        )
                        if success:
                            st.session_state["_reset_clear_marks"] = True
                            flash(message)
                            st.rerun()
                        else:
                            st.error(message)

    # ==================================================================
    # STUDENT REPORT CARD
    # ==================================================================
    with tabs[1]:
        section_heading(
            "REPORT CARD",
            "Individual academic report",
            "Review subject results, totals, grade and class rank.",
        )

        report_cols = st.columns([1, 1.7, 1.1, 0.9])

        with report_cols[0]:
            report_class = st.selectbox(
                "Class", class_names, key="report_class"
            )
        report_class_id = class_options[report_class]

        with report_cols[1]:
            report_student, report_students = _student_selector(
                report_class_id, "report"
            )

        with report_cols[2]:
            report_exam = st.selectbox("Exam", exam_options, key="report_exam")

        with report_cols[3]:
            report_year = st.selectbox("Academic Year", year_options, key="report_year")

        if report_student is None:
            empty_state(
                "📄",
                "No student selected",
                "Choose a class that contains students.",
            )
        else:
            report = get_student_report(
                report_student["id"], report_exam, report_year
            )

            if report is None:
                st.error("Student record could not be loaded.")
            elif not report["has_marks"]:
                empty_state(
                    "📝",
                    "No marks recorded",
                    f"No marks are saved for {report_exam} ({report_year}). "
                    "Use the Marks Entry tab to add them.",
                )
            else:
                student = report["student"]
                _student_banner(student)

                total_display = f"{report['total_obtained']:g} / {report['total_max']:g}"
                percentage_display = (
                    f"{report['percentage']:.1f}%"
                    if report["percentage"] is not None
                    else "—"
                )
                rank_display = (
                    f"{report['rank']} / {report['class_size']}"
                    if report["rank"]
                    else "—"
                )

                summary_cols = st.columns(4)
                cards = [
                    (
                        "Total marks",
                        total_display,
                        f"{report_exam} · {report_year}",
                        "purple",
                    ),
                    (
                        "Percentage",
                        percentage_display,
                        "Across entered subjects",
                        "green",
                    ),
                    (
                        "Grade",
                        report["grade"],
                        "School grading scale",
                        "amber",
                    ),
                    (
                        "Class rank",
                        rank_display,
                        f"{report['class_size']} assessed student(s) in class",
                        "red",
                    ),
                ]
                for column, card in zip(summary_cols, cards):
                    with column:
                        render_html(metric_card(*card))

                with st.container(border=True):
                    st.markdown("### Subject Results")

                    report_df = pd.DataFrame(
                        [
                            {
                                "Subject": row["subject_name"],
                                "Max Marks": row["max_marks"],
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

                    st.download_button(
                        "Download Report Card (CSV)",
                        data=report_df.to_csv(index=False).encode("utf-8"),
                        file_name=(
                            f"report_{student['roll_number']}_"
                            f"{_slug(report_exam)}_{report_year}.csv"
                        ),
                        mime="text/csv",
                        key="download_report_card",
                    )

                history = get_student_history(student["id"])
                if history:
                    with st.container(border=True):
                        st.markdown("### Progress Across Exams")
                        history_df = pd.DataFrame(
                            [
                                {
                                    "Exam": row["label"],
                                    "Percentage": round(row["percentage"] or 0, 1),
                                }
                                for row in history
                            ]
                        )
                        line_chart(
                            history_df,
                            "Exam",
                            "Percentage",
                            x_title="Exam",
                            y_title="Percentage (%)",
                            height=280,
                        )

    # ==================================================================
    # CLASS PERFORMANCE
    # ==================================================================
    with tabs[2]:
        section_heading(
            "CLASS REPORT",
            "Class performance report",
            "Compare student totals, percentages, grades and subject averages.",
        )

        class_cols = st.columns([1, 1.4, 1])

        with class_cols[0]:
            perf_class = st.selectbox(
                "Class", class_names, key="performance_class"
            )
        perf_class_id = class_options[perf_class]

        with class_cols[1]:
            perf_exam = st.selectbox("Exam", exam_options, key="performance_exam")

        with class_cols[2]:
            perf_year = st.selectbox("Academic Year", year_options, key="performance_year")

        performance_rows = get_class_performance(
            perf_class_id, exam_name=perf_exam, academic_year=perf_year
        )
        all_students = get_students_for_class(perf_class_id)

        if not performance_rows:
            empty_state(
                "📊",
                "No assessment data",
                f"No marks are recorded for {perf_class} in {perf_exam} ({perf_year}).",
            )
        else:
            assessed = len(performance_rows)
            total_obtained = sum(row["total_obtained"] for row in performance_rows)
            total_max = sum(row["total_max"] for row in performance_rows)
            class_average = (
                total_obtained * 100.0 / total_max if total_max else 0.0
            )
            pass_count = sum(
                1 for row in performance_rows if (row["percentage"] or 0) >= 40
            )
            pass_rate = pass_count * 100.0 / assessed if assessed else 0.0
            topper = performance_rows[0]

            summary_cols = st.columns(4)
            cards = [
                (
                    "Students assessed",
                    f"{assessed} / {len(all_students)}",
                    perf_class,
                    "purple",
                ),
                (
                    "Class average",
                    f"{class_average:.1f}%",
                    "Weighted across entered marks",
                    "green",
                ),
                (
                    "Pass rate",
                    f"{pass_rate:.0f}%",
                    "Students scoring 40% or above",
                    "amber",
                ),
                (
                    "Top student",
                    topper["student_name"],
                    f"Roll {topper['roll_number']} · {topper['percentage']:.1f}%",
                    "red",
                ),
            ]
            for column, card in zip(summary_cols, cards):
                with column:
                    render_html(metric_card(*card))

            report_table = pd.DataFrame(
                [
                    {
                        "Rank": row["rank"],
                        "Roll": row["roll_number"],
                        "Student Name": row["student_name"],
                        "Subjects": row["subjects_count"],
                        "Total": f"{row['total_obtained']:g} / {row['total_max']:g}",
                        "Percentage (%)": round(row["percentage"] or 0, 1),
                        "Grade": row["grade"],
                    }
                    for row in performance_rows
                ]
            )

            with st.container(border=True):
                st.markdown("### Subject Averages")
                subject_rows = get_class_subject_averages(
                    perf_class_id,
                    exam_name=perf_exam,
                    academic_year=perf_year,
                )
                if subject_rows:
                    subject_df = pd.DataFrame(
                        [
                            {
                                "Subject": row["subject_name"],
                                "Average (%)": round(row["average"] or 0, 1),
                            }
                            for row in subject_rows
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
                    st.info("No subject averages available.")

            st.markdown("### Student Results")
            st.dataframe(
                report_table,
                width="stretch",
                hide_index=True,
                column_config={
                    "Percentage (%)": st.column_config.ProgressColumn(
                        "Percentage (%)",
                        min_value=0,
                        max_value=100,
                        format="%.1f%%",
                    )
                },
            )
            st.download_button(
                "Download Class Performance (CSV)",
                data=report_table.to_csv(index=False).encode("utf-8"),
                file_name=(
                    f"class_performance_{perf_class.lower().replace(' ', '_')}_"
                    f"{_slug(perf_exam)}_{perf_year}.csv"
                ),
                mime="text/csv",
                key="download_class_report",
            )

    # ==================================================================
    # PDF REPORT
    # ==================================================================
    with tabs[3]:
        section_heading(
            "PDF REPORT",
            "Student academic report",
            "Download an exam report card or a consolidated overall academic "
            "report based on every recorded examination.",
        )

        pdf_filter_cols = st.columns([1, 1.25, 1.75, 1.05, 1.05])

        with pdf_filter_cols[0]:
            pdf_class = st.selectbox(
                "Class",
                class_names,
                key="pdf_class",
                on_change=_reset_pdf_student,
            )
        pdf_class_id = class_options[pdf_class]

        with pdf_filter_cols[1]:
            pdf_report_type = st.selectbox(
                "Report type",
                ["Exam report card", "Overall academic report"],
                key="pdf_report_type",
            )

        is_overall = pdf_report_type == "Overall academic report"

        with pdf_filter_cols[2]:
            pdf_search = st.text_input(
                "Search by roll number or student name",
                key="pdf_search",
                placeholder="e.g. 14 or Meera Iyer",
            )

        all_years_label = "All Academic Years"
        overall_year_options = [all_years_label]
        for year in year_options:
            if year not in overall_year_options:
                overall_year_options.append(year)

        if is_overall:
            with pdf_filter_cols[3]:
                pdf_overall_year = st.selectbox(
                    "Academic Year",
                    overall_year_options,
                    key="pdf_overall_year",
                )
        else:
            with pdf_filter_cols[3]:
                pdf_exam = st.selectbox("Exam", exam_options, key="pdf_exam")

            with pdf_filter_cols[4]:
                pdf_year = st.selectbox(
                    "Academic Year", year_options, key="pdf_year"
                )

        pdf_matches = get_all_students(pdf_search, pdf_class_id)

        if not pdf_matches:
            empty_state(
                "🔎",
                "No matching students",
                "No students in this class match the search. Choose a "
                "different class or clear the search.",
            )
        else:
            if (pdf_search or "").strip():
                st.caption(
                    f"{len(pdf_matches)} matching student(s) in {pdf_class}. "
                    "Choose the student to include in the report."
                )
            else:
                st.caption(
                    f"Showing all {len(pdf_matches)} students in {pdf_class}. "
                    "Type a roll number or name to narrow the list."
                )

            pdf_options = {
                (
                    f"{row['roll_number']} · {row['student_name']} · "
                    f"{row['class_name']}"
                ): dict(row)
                for row in pdf_matches
            }

            pdf_label = st.selectbox(
                "Select student",
                list(pdf_options.keys()),
                key="pdf_student",
            )
            pdf_student = pdf_options[pdf_label]

            if is_overall:
                pdf_report_year = (
                    None
                    if pdf_overall_year == all_years_label
                    else pdf_overall_year
                )
                pdf_report = get_student_overall_report(
                    pdf_student["id"], pdf_report_year
                )
                report_year_label = (
                    "All academic years"
                    if pdf_report_year is None
                    else pdf_report_year
                )
                report_context = report_year_label
                if pdf_report is not None:
                    report_context = (
                        f"{pdf_report['exam_count']} exam(s) · "
                        f"{report_year_label}"
                    )
            else:
                pdf_report = get_student_report(
                    pdf_student["id"], pdf_exam, pdf_year
                )
                report_year_label = pdf_year
                report_context = f"{pdf_exam} · {pdf_year}"

            if pdf_report is None:
                st.error("Student record could not be loaded.")
            else:
                _student_banner(pdf_student)

                if not pdf_report["has_marks"]:
                    if is_overall:
                        empty_state(
                            "📝",
                            "No marks recorded",
                            "No marks are saved for this student yet. "
                            "Add them in the Marks Entry tab before "
                            "downloading an overall academic report.",
                        )
                    else:
                        empty_state(
                            "📝",
                            "No marks recorded",
                            f"No marks are saved for {pdf_exam} ({pdf_year}). "
                            "Add them in the Marks Entry tab before downloading "
                            "a report card.",
                        )
                else:
                    percentage = pdf_report["percentage"]
                    percentage_text = (
                        f"{percentage:.1f}%"
                        if percentage is not None
                        else "—"
                    )
                    result = (
                        "Pass"
                        if percentage is not None and percentage >= 40
                        else "Fail"
                    )

                    preview_cols = st.columns(4)
                    preview_cards = [
                        (
                            "Total marks",
                            f"{pdf_report['total_obtained']:g} / "
                            f"{pdf_report['total_max']:g}",
                            report_context,
                            "purple",
                        ),
                        (
                            "Percentage",
                            percentage_text,
                            (
                                "Across all recorded exams"
                                if is_overall
                                else "Across entered subjects"
                            ),
                            "green",
                        ),
                        (
                            "Grade",
                            pdf_report["grade"],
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
                    for column, card in zip(preview_cols, preview_cards):
                        with column:
                            render_html(metric_card(*card))

                    if is_overall:
                        with st.expander("View overall calculation"):
                            st.markdown("**Exam-wise totals**")
                            exam_table = pd.DataFrame(
                                [
                                    {
                                        "Exam": row["exam_name"],
                                        "Academic Year": row["academic_year"],
                                        "Subjects": row["subjects_count"],
                                        "Obtained": row["total_obtained"],
                                        "Max Marks": row["total_max"],
                                        "Percentage": (
                                            f"{row['percentage']:.1f}%"
                                            if row["percentage"] is not None
                                            else "—"
                                        ),
                                        "Grade": row["grade"],
                                        "Result": row["result"],
                                    }
                                    for row in pdf_report["exams"]
                                ]
                            )
                            st.dataframe(
                                exam_table,
                                hide_index=True,
                                width="stretch",
                            )

                            st.markdown(
                                "**Subject-wise totals across all exams**"
                            )
                            subject_table = pd.DataFrame(
                                [
                                    {
                                        "Subject": row["subject_name"],
                                        "Exams": row["exams_count"],
                                        "Obtained": row["total_obtained"],
                                        "Max Marks": row["total_max"],
                                        "Percentage": (
                                            f"{row['percentage']:.1f}%"
                                            if row["percentage"] is not None
                                            else "—"
                                        ),
                                        "Grade": row["grade"],
                                    }
                                    for row in pdf_report["subjects"]
                                ]
                            )
                            st.dataframe(
                                subject_table,
                                hide_index=True,
                                width="stretch",
                            )

                    report_scope = (
                        f"overall-{_slug(report_year_label)}"
                        if is_overall
                        else f"exam-{_slug(pdf_exam)}-{_slug(pdf_year)}"
                    )
                    remarks_key = (
                        f"pdf_remarks_{pdf_student['id']}_{report_scope}"
                    )
                    saved_remarks_key = (
                        f"pdf_saved_remarks_{pdf_student['id']}_"
                        f"{report_scope}"
                    )
                    remarks = st.session_state.get(saved_remarks_key, "")
                    report_signature = (
                        pdf_student["id"],
                        report_scope,
                        str(remarks).strip(),
                    )
                    report_ready = (
                        st.session_state.get("pdf_ready_signature")
                        == report_signature
                    )

                    with st.container(border=True):
                        st.markdown("### Download report")

                        if report_ready:
                            remarks = st.session_state.get(
                                saved_remarks_key, ""
                            )
                            st.caption(
                                "Report generated with the remarks below."
                            )
                            st.caption(
                                "Teacher remarks: "
                                f"{str(remarks).strip() or 'None'}"
                            )

                            try:
                                if is_overall:
                                    pdf_bytes = build_student_overall_report_pdf(
                                        pdf_student["id"],
                                        (
                                            None
                                            if pdf_overall_year
                                            == all_years_label
                                            else pdf_overall_year
                                        ),
                                        remarks=remarks,
                                    )
                                else:
                                    pdf_bytes = build_student_report_pdf(
                                        pdf_student["id"],
                                        pdf_exam,
                                        pdf_year,
                                        remarks=remarks,
                                    )
                            except Exception:
                                st.error(
                                    "The report could not be generated. "
                                    "Please check the student and marks "
                                    "details and try again."
                                )
                            else:
                                if is_overall:
                                    report_file = (
                                        "overall_report_"
                                        f"{_slug(pdf_student['roll_number']) or 'student'}_"
                                        f"{_slug(report_year_label)}.pdf"
                                    )
                                    download_label = (
                                        "Download Overall Report (PDF)"
                                    )
                                else:
                                    report_file = (
                                        "report_card_"
                                        f"{_slug(pdf_student['roll_number']) or 'student'}_"
                                        f"{_slug(pdf_exam)}_{pdf_year}.pdf"
                                    )
                                    download_label = (
                                        "Download Report Card (PDF)"
                                    )

                                st.download_button(
                                    download_label,
                                    data=pdf_bytes,
                                    file_name=report_file,
                                    mime="application/pdf",
                                    type="primary",
                                    key="download_pdf_report",
                                )

                            if st.button(
                                "Edit remarks / regenerate",
                                key="pdf_edit_remarks",
                            ):
                                st.session_state.pop(
                                    "pdf_ready_signature", None
                                )
                                st.rerun()
                        else:
                            remarks = st.text_area(
                                "Teacher remarks (optional)",
                                value=st.session_state.get(
                                    saved_remarks_key, ""
                                ),
                                key=remarks_key,
                                height=90,
                                max_chars=500,
                                placeholder=(
                                    "Add a short comment for the parent "
                                    "or guardian."
                                ),
                            )

                            if st.button(
                                "Generate Report",
                                type="primary",
                                key="pdf_generate_report",
                            ):
                                cleaned_remarks = str(remarks).strip()
                                st.session_state[saved_remarks_key] = (
                                    cleaned_remarks
                                )
                                st.session_state["pdf_ready_signature"] = (
                                    pdf_student["id"],
                                    report_scope,
                                    cleaned_remarks,
                                )
                                st.rerun()

                            if is_overall:
                                st.caption(
                                    "A4 portrait PDF · School header, student "
                                    "details, exam-wise totals, subject-wise "
                                    "consolidated marks, overall result, "
                                    "teacher remarks and signature spaces."
                                )
                            else:
                                st.caption(
                                    "A4 portrait PDF · School header, student "
                                    "details, subject marks, result, teacher "
                                    "remarks and signature spaces."
                                )
