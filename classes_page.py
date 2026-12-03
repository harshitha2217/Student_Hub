"""
classes_page.py
===============
Class management page, including class-wise subject administration.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from class_operations import (
    add_subject,
    delete_subject,
    get_class_detail,
    get_class_overview,
    get_subject_rows,
    get_subject_usage,
    update_subject,
)
from database import get_classes
from ui import (
    empty_state,
    flash,
    metric_card,
    page_header,
    render_html,
    section_heading,
    show_flash,
)


def show_classes_page() -> None:
    if st.session_state.pop("_reset_subject_delete", False):
        st.session_state["confirm_subject_delete"] = False

    page_header(
        "CLASSES & SUBJECTS",
        "Classes & Subjects",
        "Manage Class 1 to Class 10 and their class-wise subject structure.",
        "ACADEMIC STRUCTURE",
        "1 – 10",
    )

    show_flash()

    classes = get_classes()
    if not classes:
        empty_state("🏫", "No classes found", "Initialise the database to create Class 1–10.")
        return

    overview = get_class_overview()
    class_options = {row["class_name"]: row["id"] for row in classes}

    total_subjects = sum(row["subjects"] for row in overview)
    total_students = sum(row["students"] for row in overview)

    metric_cols = st.columns(3)
    cards = [
        ("Classes", str(len(classes)), "Class 1 through Class 10", "purple"),
        ("Subjects", str(total_subjects), "Across all classes", "green"),
        ("Students", str(total_students), "All student records", "amber"),
    ]
    for column, card in zip(metric_cols, cards):
        with column:
            render_html(metric_card(*card))

    section_heading(
        "CLASS OVERVIEW",
        "Student strength by class",
        "Subjects are maintained separately for each class.",
    )

    overview_df = pd.DataFrame(
        [
            {
                "Class": row["class_name"],
                "Students": row["students"],
                "Subjects": row["subjects"],
            }
            for row in overview
        ]
    )
    st.dataframe(
        overview_df,
        width="stretch",
        hide_index=True,
        height=min(420, 38 * len(overview_df) + 40),
        row_height=34,
        column_config={
            "Students": st.column_config.NumberColumn("Students", width="small"),
            "Subjects": st.column_config.NumberColumn("Subjects", width="small"),
        },
    )

    section_heading(
        "CLASS WORKSPACE",
        "Manage class subjects",
        "Select a class to inspect its subject list and marks usage.",
    )

    selected_class = st.selectbox(
        "Select Class",
        list(class_options.keys()),
        key="classes_selected_class",
    )
    class_id = class_options[selected_class]
    detail = get_class_detail(class_id)

    detail_cols = st.columns(3)
    detail_cards = [
        ("Students", str(detail["students"]), "Enrolled in this class", "purple"),
        ("Subjects", str(detail["subjects"]), "Configured for this class", "green"),
        ("Marks recorded", str(detail["marks_count"]), "Assessment entries", "amber"),
    ]
    for column, card in zip(detail_cols, detail_cards):
        with column:
            render_html(metric_card(*card))

    subject_tab, add_tab, edit_tab = st.tabs(
        ["Subjects", "Add Subject", "Edit / Delete Subject"]
    )

    # ------------------------------------------------------------------
    # Subject list
    # ------------------------------------------------------------------
    with subject_tab:
        subject_rows = get_subject_rows(class_id)

        st.markdown("#### Subjects")
        if subject_rows:
            subject_df = pd.DataFrame(
                [
                    {
                        "Subject": row["subject_name"],
                        "Maximum Marks": row["max_marks"],
                        "Students Assessed": row["students_count"],
                        "Marks Records": row["marks_count"],
                    }
                    for row in subject_rows
                ]
            )
            st.dataframe(
                subject_df,
                width="stretch",
                hide_index=True,
                height=min(420, 38 * len(subject_df) + 40),
                row_height=34,
                column_config={
                    "Maximum Marks": st.column_config.NumberColumn(
                        "Maximum Marks", width="small"
                    ),
                    "Students Assessed": st.column_config.NumberColumn(
                        "Students Assessed", width="small"
                    ),
                    "Marks Records": st.column_config.NumberColumn(
                        "Marks Records", width="small"
                    ),
                },
            )
            st.download_button(
                f"Download {selected_class} subjects (CSV)",
                data=subject_df.to_csv(index=False).encode("utf-8"),
                file_name=f"{selected_class.lower().replace(' ', '_')}_subjects.csv",
                mime="text/csv",
                key="download_subjects",
            )
        else:
            empty_state(
                "📚",
                "No subjects configured",
                "Add a subject using the Add Subject tab.",
            )

    # ------------------------------------------------------------------
    # Add subject
    # ------------------------------------------------------------------
    with add_tab:
        section_heading(
            "CURRICULUM",
            f"Add a subject to {selected_class}",
            "Subject names must be unique within a class.",
        )

        with st.form("add_subject_form"):
            form_col1, form_col2 = st.columns([1.6, 0.7])
            with form_col1:
                subject_name = st.text_input(
                    "Subject Name *",
                    placeholder="e.g. Computer Science",
                    key="new_subject_name",
                )
            with form_col2:
                max_marks = st.number_input(
                    "Maximum Marks *",
                    min_value=1,
                    max_value=1000,
                    value=100,
                    step=5,
                    key="new_subject_max_marks",
                )

            submitted = st.form_submit_button(
                "Add Subject",
                type="primary",
                width="stretch",
            )

            if submitted:
                success, message = add_subject(class_id, subject_name, max_marks)
                if success:
                    flash(message)
                    st.rerun()
                else:
                    st.error(message)

    # ------------------------------------------------------------------
    # Edit / delete subject
    # ------------------------------------------------------------------
    with edit_tab:
        subject_rows = get_subject_rows(class_id)

        if not subject_rows:
            empty_state("✏️", "No subjects to edit", "Add a subject first.")
        else:
            subject_options = {
                f"{row['subject_name']} (max {row['max_marks']})": row
                for row in subject_rows
            }
            selected_subject_label = st.selectbox(
                "Select Subject",
                list(subject_options.keys()),
                key="edit_subject_select",
            )
            selected_subject = subject_options[selected_subject_label]
            usage = get_subject_usage(selected_subject["id"])

            section_heading(
                "EDIT SUBJECT",
                selected_subject["subject_name"],
                f"Used by {usage} mark record(s).",
            )

            with st.form(f"edit_subject_form_{selected_subject['id']}"):
                edit_col1, edit_col2 = st.columns([1.6, 0.7])
                with edit_col1:
                    new_name = st.text_input(
                        "Subject Name *",
                        value=selected_subject["subject_name"],
                        key=f"edit_subject_name_{selected_subject['id']}",
                    )
                with edit_col2:
                    new_max = st.number_input(
                        "Maximum Marks *",
                        min_value=1,
                        max_value=1000,
                        value=int(selected_subject["max_marks"]),
                        step=5,
                        key=f"edit_subject_max_{selected_subject['id']}",
                    )

                save_subject = st.form_submit_button(
                    "Save Subject",
                    type="primary",
                    width="stretch",
                )

                if save_subject:
                    success, message = update_subject(
                        selected_subject["id"], new_name, new_max
                    )
                    if success:
                        flash(message)
                        st.rerun()
                    else:
                        st.error(message)

            with st.expander("Delete this subject"):
                st.warning(
                    "Subjects with recorded marks cannot be deleted. "
                    "Clear the related marks first to protect academic history."
                )
                confirm_subject_delete = st.checkbox(
                    "I confirm that I want to delete this subject.",
                    key="confirm_subject_delete",
                )
                if st.button(
                    "Delete Subject",
                    type="primary",
                    disabled=not confirm_subject_delete or usage > 0,
                    width="stretch",
                    key="delete_subject_submit",
                ):
                    success, message = delete_subject(selected_subject["id"])
                    if success:
                        st.session_state["_reset_subject_delete"] = True
                        flash(message)
                        st.rerun()
                    else:
                        st.error(message)
