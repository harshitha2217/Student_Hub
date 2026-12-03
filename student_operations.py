"""
student_operations.py
=====================
Student CRUD operations and the Student Directory page.

Roll number (`students.admission_no`) is unique within each class.
The same roll number may be used by students in different classes.
"""

from __future__ import annotations

import html
import sqlite3
from datetime import date

import pandas as pd
import streamlit as st

from database import (
    get_classes,
    get_connection,
)
from ui import (
    empty_state,
    flash,
    page_header,
    render_html,
    section_heading,
    show_flash,
)
from utils import (
    calculate_age,
    format_date,
    valid_email,
    validate_person_name,
    validate_phone,
)

GENDER_OPTIONS = ["Male", "Female", "Other"]


# ---------------------------------------------------------------------------
# Database operations
# ---------------------------------------------------------------------------

def get_all_students(search: str = "", class_id=None):
    """Return students filtered by search text and class."""
    where = ["1 = 1"]
    params: list = []

    if class_id is not None:
        where.append("s.class_id = ?")
        params.append(class_id)

    search = (search or "").strip()
    if search:
        like = f"%{search.lower()}%"
        where.append(
            "("
            "LOWER(s.admission_no) LIKE ? OR "
            "LOWER(s.student_name) LIKE ? OR "
            "LOWER(COALESCE(s.parent_name, '')) LIKE ? OR "
            "COALESCE(s.phone, '') LIKE ? OR "
            "LOWER(COALESCE(s.email, '')) LIKE ?"
            ")"
        )
        params.extend([like, like, like, f"%{search}%", like])

    conn = get_connection()
    try:
        select_sql = """
            SELECT
                s.id,
                s.admission_no AS roll_number,
                s.student_name,
                s.dob,
                s.gender,
                s.class_id,
                c.class_name,
                s.parent_name,
                s.phone,
                s.email,
                s.address
            FROM students s
            JOIN classes c ON c.id = s.class_id
        """

        # An exact roll-number match takes priority. This prevents a short
        # roll number (e.g. "3") from also matching phone numbers.
        if search:
            exact_conditions = ["LOWER(s.admission_no) = LOWER(?)"]
            exact_params: list = [search]

            if class_id is not None:
                exact_conditions.append("s.class_id = ?")
                exact_params.append(class_id)

            exact_rows = conn.execute(
                select_sql
                + f"""
                WHERE {' AND '.join(exact_conditions)}
                ORDER BY c.id, s.admission_no COLLATE NOCASE
                """,
                exact_params,
            ).fetchall()
            if exact_rows:
                return exact_rows

        return conn.execute(
            select_sql
            + f"""
            WHERE {' AND '.join(where)}
            ORDER BY
                c.id,
                CAST(s.admission_no AS INTEGER),
                s.admission_no COLLATE NOCASE
            """,
            params,
        ).fetchall()
    finally:
        conn.close()


def get_student(student_id: int):
    conn = get_connection()
    try:
        return conn.execute(
            """
            SELECT
                s.*,
                c.class_name
            FROM students s
            JOIN classes c ON c.id = s.class_id
            WHERE s.id = ?
            """,
            (student_id,),
        ).fetchone()
    finally:
        conn.close()


def get_student_count() -> int:
    conn = get_connection()
    try:
        return conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
    finally:
        conn.close()


def get_student_mark_count(student_id: int) -> int:
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM marks WHERE student_id = ?",
            (student_id,),
        ).fetchone()[0]
    finally:
        conn.close()


def _validate_student(
    roll_number: str,
    name: str,
    dob,
    gender: str,
    class_id,
    phone: str,
    email: str,
) -> tuple[bool, str]:
    if not (roll_number or "").strip():
        return False, "Roll number is required."

    if len((roll_number or "").strip()) > 30:
        return False, "Roll number cannot be longer than 30 characters."

    ok, message = validate_person_name(name)
    if not ok:
        return False, message

    if dob is None:
        return False, "Please select the student's date of birth."

    if gender not in GENDER_OPTIONS:
        return False, "Please select a valid gender."

    if class_id is None:
        return False, "Please select a class."

    ok, message = validate_phone(phone)
    if not ok:
        return False, message

    email = (email or "").strip()
    if email and not valid_email(email):
        return False, "Please enter a valid email address."

    return True, ""


def _roll_number_taken(
    conn,
    roll_number: str,
    class_id,
    exclude_id=None,
) -> bool:
    """Return True when the roll number is used in the same class."""
    if exclude_id is None:
        row = conn.execute(
            """
            SELECT id
            FROM students
            WHERE class_id = ? AND admission_no = ?
            """,
            (class_id, roll_number),
        ).fetchone()
    else:
        row = conn.execute(
            """
            SELECT id
            FROM students
            WHERE class_id = ? AND admission_no = ? AND id <> ?
            """,
            (class_id, roll_number, exclude_id),
        ).fetchone()
    return row is not None


def _duplicate_roll_message(class_name: str) -> str:
    return (
        f"This Roll Number already exists in {class_name}. "
        "Please enter a different Roll Number."
    )


def add_student(
    roll_number,
    name,
    dob,
    gender,
    class_id,
    parent_name,
    phone,
    email="",
    address="",
) -> tuple[bool, str]:
    roll_number = (roll_number or "").strip()
    name = (name or "").strip()

    ok, message = _validate_student(
        roll_number, name, dob, gender, class_id, phone, email
    )
    if not ok:
        return False, message

    conn = get_connection()
    try:
        class_row = conn.execute(
            "SELECT id, class_name FROM classes WHERE id = ?", (class_id,)
        ).fetchone()
        if class_row is None:
            return False, "The selected class does not exist."

        if _roll_number_taken(conn, roll_number, class_id):
            return False, _duplicate_roll_message(class_row["class_name"])

        conn.execute(
            """
            INSERT INTO students (
                admission_no, student_name, dob, gender, class_id, section,
                parent_name, phone, email, address
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                roll_number,
                name,
                dob.isoformat() if hasattr(dob, "isoformat") else dob,
                gender,
                class_id,
                "",
                (parent_name or "").strip(),
                (phone or "").strip(),
                (email or "").strip(),
                (address or "").strip(),
            ),
        )
        conn.commit()
        return True, f"Student '{name}' added successfully."
    except sqlite3.IntegrityError:
        return False, _duplicate_roll_message(class_row["class_name"])
    except sqlite3.Error as exc:
        return False, f"Unable to add student: {exc}"
    finally:
        conn.close()


def update_student(
    student_id,
    roll_number,
    name,
    dob,
    gender,
    class_id,
    parent_name,
    phone,
    email="",
    address="",
) -> tuple[bool, str]:
    roll_number = (roll_number or "").strip()
    name = (name or "").strip()

    ok, message = _validate_student(
        roll_number, name, dob, gender, class_id, phone, email
    )
    if not ok:
        return False, message

    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT id, class_id FROM students WHERE id = ?", (student_id,)
        ).fetchone()
        if existing is None:
            return False, "Student record not found."

        class_row = conn.execute(
            "SELECT id, class_name FROM classes WHERE id = ?", (class_id,)
        ).fetchone()
        if class_row is None:
            return False, "The selected class does not exist."

        if _roll_number_taken(
            conn, roll_number, class_id, exclude_id=student_id
        ):
            return False, _duplicate_roll_message(class_row["class_name"])

        conn.execute(
            """
            UPDATE students
            SET admission_no = ?,
                student_name = ?,
                dob = ?,
                gender = ?,
                class_id = ?,
                parent_name = ?,
                phone = ?,
                email = ?,
                address = ?
            WHERE id = ?
            """,
            (
                roll_number,
                name,
                dob.isoformat() if hasattr(dob, "isoformat") else dob,
                gender,
                class_id,
                (parent_name or "").strip(),
                (phone or "").strip(),
                (email or "").strip(),
                (address or "").strip(),
                student_id,
            ),
        )
        conn.commit()

        if existing["class_id"] != class_id:
            return (
                True,
                "Student updated. Historical marks are preserved, and new "
                "marks will use the new class subjects.",
            )
        return True, f"Student '{name}' updated successfully."
    except sqlite3.IntegrityError:
        return False, _duplicate_roll_message(class_row["class_name"])
    except sqlite3.Error as exc:
        return False, f"Unable to update student: {exc}"
    finally:
        conn.close()


def delete_student(student_id: int) -> tuple[bool, str]:
    conn = get_connection()
    try:
        student = conn.execute(
            "SELECT student_name FROM students WHERE id = ?", (student_id,)
        ).fetchone()
        if student is None:
            return False, "Student record not found."

        conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
        conn.commit()
        return True, f"Student '{student['student_name']}' and linked marks deleted."
    except sqlite3.Error as exc:
        return False, f"Unable to delete student: {exc}"
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Page helpers
# ---------------------------------------------------------------------------

def _student_detail_card(student) -> None:
    roll = (
        student["roll_number"]
        if "roll_number" in student.keys()
        else student["admission_no"]
    )
    raw_name = str(student["student_name"] or "")
    name = html.escape(raw_name)
    avatar = html.escape(raw_name[:1].upper() or "?")
    roll_text = html.escape(str(roll or "—"))
    class_name = html.escape(str(student["class_name"] or ""))
    parent = html.escape(str(student["parent_name"] or "Not provided"))
    phone = html.escape(str(student["phone"] or "Not provided"))

    render_html(
        f"""
        <div class="sh-student-card">
            <div class="sh-student-avatar">{avatar}</div>
            <div class="sh-student-copy">
                <strong>{name}</strong>
                <span>Roll No. {roll_text} · {class_name}</span>
                <small>Parent: {parent} · Contact: {phone}</small>
            </div>
        </div>
        """
    )


def _clear_keys(keys) -> None:
    for key in keys:
        st.session_state.pop(key, None)


# ---------------------------------------------------------------------------
# Student Directory page
# ---------------------------------------------------------------------------

def show_student_directory() -> None:
    # Reset the delete confirmation before the checkbox is created. A widget's
    # session-state value cannot be changed after that widget is instantiated.
    if st.session_state.pop("_reset_delete_confirm", False):
        st.session_state["confirm_student_delete"] = False

    classes = get_classes()
    class_options = {row["class_name"]: row["id"] for row in classes}
    class_names = list(class_options.keys())

    page_header(
        "STUDENT DIRECTORY",
        "Student Directory",
        "Add, update, search and manage every student record from one place.",
        "TOTAL STUDENTS",
        str(get_student_count()),
    )

    show_flash()

    if not class_names:
        empty_state("🏫", "No classes found", "Please initialise the database first.")
        return

    tabs = st.tabs(
        ["Search Directory", "Add Student", "Update Student", "Delete Student"],
        key="student_directory_tabs",
        on_change="rerun",
    )

    # ------------------------------------------------------------------
    # Search directory
    # ------------------------------------------------------------------
    with tabs[0]:
        section_heading(
            "SEARCH & REPORTS",
            "Find a student",
            "Search by roll number, name, parent, phone or email.",
        )

        filter_col1, filter_col2, filter_col3 = st.columns(
            [1, 1.75, 0.7], vertical_alignment="bottom"
        )

        with filter_col1:
            report_class = st.selectbox(
                "Class",
                ["All Classes"] + class_names,
                key="directory_class_filter",
            )

        selected_class_id = class_options.get(report_class)

        with filter_col2:
            search_text = st.text_input(
                "Search",
                placeholder="Roll number, name, parent, phone or email",
                key="directory_search",
            )

        students = get_all_students(search_text, selected_class_id)

        male_count = sum(1 for row in students if row["gender"] == "Male")
        female_count = sum(1 for row in students if row["gender"] == "Female")

        metric_col1, metric_col2, metric_col3 = st.columns(3)
        with metric_col1:
            render_html(
                f'<div class="sh-mini-metric"><span>Students found</span><strong>{len(students)}</strong></div>'
            )
        with metric_col2:
            render_html(
                f'<div class="sh-mini-metric"><span>Male</span><strong>{male_count}</strong></div>'
            )
        with metric_col3:
            render_html(
                f'<div class="sh-mini-metric"><span>Female</span><strong>{female_count}</strong></div>'
            )

        report_df = pd.DataFrame(
            [
                {
                    "Roll Number": student["roll_number"],
                    "Student Name": student["student_name"],
                    "Age": calculate_age(student["dob"]),
                    "Class": student["class_name"],
                    "Gender": student["gender"] or "—",
                    "Date of Birth": format_date(student["dob"]),
                    "Parent Name": student["parent_name"] or "—",
                    "Contact Number": student["phone"] or "—",
                    "Email": student["email"] or "—",
                }
                for student in students
            ]
        )

        with filter_col3:
            st.download_button(
                "Download CSV",
                data=report_df.to_csv(index=False).encode("utf-8"),
                file_name="student_report.csv",
                mime="text/csv",
                key="download_student_report",
                disabled=not students,
                width="stretch",
            )

        if not students:
            empty_state(
                "🔎",
                "No students match your search",
                "Try a different class or search term.",
            )
        else:
            st.dataframe(
                report_df,
                width="stretch",
                hide_index=True,
                column_config={
                    "Roll Number": st.column_config.TextColumn("Roll Number", width="small"),
                    "Student Name": st.column_config.TextColumn("Student Name", width="medium"),
                    "Age": st.column_config.NumberColumn("Age", width="small", format="%d"),
                    "Class": st.column_config.TextColumn("Class", width="small"),
                    "Gender": st.column_config.TextColumn("Gender", width="small"),
                    "Date of Birth": st.column_config.TextColumn("Date of Birth", width="small"),
                    "Parent Name": st.column_config.TextColumn("Parent Name", width="medium"),
                    "Contact Number": st.column_config.TextColumn("Contact", width="small"),
                    "Email": st.column_config.TextColumn("Email", width="medium"),
                },
            )

    # ------------------------------------------------------------------
    # Add student
    # ------------------------------------------------------------------
    with tabs[1]:
        section_heading(
            "NEW ADMISSION",
            "Register a new student",
            "Roll number must be unique within the selected class.",
        )

        add_col1, add_col2, add_col3 = st.columns(3, gap="medium")

        with add_col1:
            roll_number = st.text_input(
                "Roll Number *",
                placeholder="e.g. 101",
                key="add_roll",
            )
            student_name = st.text_input(
                "Student Name *",
                placeholder="Enter full name",
                key="add_name",
            )
            dob = st.date_input(
                "Date of Birth *",
                value=None,
                min_value=date(1990, 1, 1),
                max_value=date.today(),
                format="DD/MM/YYYY",
                key="add_dob",
            )
            age = calculate_age(dob) if dob else None
            st.text_input(
                "Age (calculated)",
                value=str(age) if age is not None else "Select date of birth",
                disabled=True,
                key="add_age_display",
            )
            gender = st.selectbox(
                "Gender *",
                ["Select Gender"] + GENDER_OPTIONS,
                key="add_gender",
            )

        with add_col2:
            add_class = st.selectbox(
                "Class *",
                class_names,
                key="add_class",
            )
            add_class_id = class_options[add_class]
            parent_name = st.text_input(
                "Parent / Guardian Name",
                placeholder="Enter parent or guardian name",
                key="add_parent",
            )
            phone = st.text_input(
                "Parent Contact Number",
                placeholder="10-digit contact number",
                max_chars=10,
                key="add_phone",
            )

        with add_col3:
            email = st.text_input(
                "Student / Parent Email",
                placeholder="name@example.com",
                key="add_email",
            )
            address = st.text_area(
                "Address",
                placeholder="Optional residential address",
                height=64,
                key="add_address",
            )

        if st.button(
            "Add Student",
            type="primary",
            width="stretch",
            key="add_student_submit",
        ):
            success, message = add_student(
                roll_number,
                student_name,
                dob,
                gender,
                add_class_id,
                parent_name,
                phone,
                email,
                address,
            )

            if success:
                _clear_keys(
                    [
                        "add_roll",
                        "add_name",
                        "add_dob",
                        "add_age_display",
                        "add_gender",
                        "add_parent",
                        "add_phone",
                        "add_email",
                        "add_address",
                    ]
                )
                flash(message)
                st.rerun()
            else:
                st.error(message)

    # ------------------------------------------------------------------
    # Update student
    # ------------------------------------------------------------------
    with tabs[2]:
        section_heading(
            "EDIT RECORD",
            "Update student details",
            "Change class, roll number, contact information or any other field.",
        )

        all_students = get_all_students()

        if not all_students:
            empty_state("📝", "No student records", "Add a student before editing records.")
        else:
            search_col, select_col = st.columns(
                [1, 1.5], gap="medium", vertical_alignment="bottom"
            )

            with search_col:
                update_search = st.text_input(
                    "Find student to update",
                    placeholder="Type a roll number or name",
                    key="update_search",
                )
            term = update_search.strip().lower()
            filtered = [
                student
                for student in all_students
                if not term
                or term in str(student["roll_number"]).lower()
                or term in str(student["student_name"]).lower()
            ]

            if not filtered:
                st.info("No matching student found.")
            else:
                update_options = {
                    f"{student['roll_number']} · {student['student_name']} · "
                    f"{student['class_name']}": student
                    for student in filtered
                }
                with select_col:
                    update_label = st.selectbox(
                        "Select Student",
                        list(update_options.keys()),
                        key="update_student_select",
                    )
                selected = update_options[update_label]

                try:
                    dob_value = (
                        date.fromisoformat(selected["dob"]) if selected["dob"] else None
                    )
                except (ValueError, TypeError):
                    dob_value = None

                gender_options = list(GENDER_OPTIONS)
                if selected["gender"] and selected["gender"] not in gender_options:
                    gender_options.append(selected["gender"])
                gender_index = (
                    gender_options.index(selected["gender"])
                    if selected["gender"] in gender_options
                    else 0
                )

                class_index = (
                    class_names.index(selected["class_name"])
                    if selected["class_name"] in class_names
                    else 0
                )
                with st.form(f"update_student_form_{selected['id']}"):
                    form_col1, form_col2, form_col3 = st.columns(
                        3, gap="medium"
                    )

                    with form_col1:
                        new_roll = st.text_input(
                            "Roll Number *",
                            value=str(selected["roll_number"]),
                            key=f"update_roll_{selected['id']}",
                        )
                        new_name = st.text_input(
                            "Student Name *",
                            value=selected["student_name"],
                            key=f"update_name_{selected['id']}",
                        )
                        new_dob = st.date_input(
                            "Date of Birth *",
                            value=dob_value,
                            min_value=date(1990, 1, 1),
                            max_value=date.today(),
                            format="DD/MM/YYYY",
                            key=f"update_dob_{selected['id']}",
                        )
                        new_gender = st.selectbox(
                            "Gender *",
                            gender_options,
                            index=gender_index,
                            key=f"update_gender_{selected['id']}",
                        )

                    with form_col2:
                        new_class = st.selectbox(
                            "Class *",
                            class_names,
                            index=class_index,
                            key=f"update_class_{selected['id']}",
                        )
                        new_class_id = class_options[new_class]
                        new_parent = st.text_input(
                            "Parent / Guardian Name",
                            value=selected["parent_name"] or "",
                            key=f"update_parent_{selected['id']}",
                        )
                        new_phone = st.text_input(
                            "Parent Contact Number",
                            value=selected["phone"] or "",
                            max_chars=10,
                            key=f"update_phone_{selected['id']}",
                        )

                    with form_col3:
                        new_email = st.text_input(
                            "Student / Parent Email",
                            value=selected["email"] or "",
                            key=f"update_email_{selected['id']}",
                        )
                        new_address = st.text_area(
                            "Address",
                            value=selected["address"] or "",
                            height=64,
                            key=f"update_address_{selected['id']}",
                        )

                    update_submitted = st.form_submit_button(
                        "Save Changes",
                        type="primary",
                        width="stretch",
                    )

                    if update_submitted:
                        success, message = update_student(
                            selected["id"],
                            new_roll,
                            new_name,
                            new_dob,
                            new_gender,
                            new_class_id,
                            new_parent,
                            new_phone,
                            new_email,
                            new_address,
                        )
                        if success:
                            flash(message)
                            st.rerun()
                        else:
                            st.error(message)

    # ------------------------------------------------------------------
    # Delete student
    # ------------------------------------------------------------------
    with tabs[3]:
        section_heading(
            "REMOVE RECORD",
            "Delete a student",
            "This action permanently removes the student and their marks.",
        )

        all_students = get_all_students()

        if not all_students:
            empty_state("🗑️", "No student records", "There is nothing to delete.")
        else:
            delete_search = st.text_input(
                "Find student to delete",
                placeholder="Type a roll number or name",
                key="delete_search",
            )
            term = delete_search.strip().lower()
            filtered = [
                student
                for student in all_students
                if not term
                or term in str(student["roll_number"]).lower()
                or term in str(student["student_name"]).lower()
            ]

            if not filtered:
                st.info("No matching student found.")
            else:
                delete_options = {
                    f"{student['roll_number']} · {student['student_name']} · "
                    f"{student['class_name']}": student
                    for student in filtered
                }
                delete_label = st.selectbox(
                    "Select Student to Delete",
                    list(delete_options.keys()),
                    key="delete_student_select",
                )
                selected = delete_options[delete_label]
                _student_detail_card(selected)

                mark_count = get_student_mark_count(selected["id"])
                st.warning(
                    f"This will delete {mark_count} recorded mark(s) linked to this student."
                )

                confirm = st.checkbox(
                    "I confirm that I want to permanently delete this student.",
                    key="confirm_student_delete",
                )
                if st.button(
                    "Delete Student",
                    type="primary",
                    disabled=not confirm,
                    width="stretch",
                    key="delete_student_submit",
                ):
                    success, message = delete_student(selected["id"])
                    if success:
                        st.session_state["_reset_delete_confirm"] = True
                        flash(message)
                        st.rerun()
                    else:
                        st.error(message)
