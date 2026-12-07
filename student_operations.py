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

def _clear_keys(keys) -> None:
    for key in keys:
        st.session_state.pop(key, None)


def _clear_update_fields() -> None:
    """Remove per-student edit fields so a new selection reloads from SQLite."""
    for key in list(st.session_state.keys()):
        if isinstance(key, str) and key.startswith("update_field_"):
            st.session_state.pop(key, None)


def _clear_update_roll_keys() -> None:
    for key in list(st.session_state.keys()):
        if isinstance(key, str) and key.startswith("update_roll_"):
            st.session_state.pop(key, None)


def _bump_epoch(name: str) -> None:
    """Advance a widget generation so recreated widgets start empty."""
    st.session_state[name] = st.session_state.get(name, 0) + 1


def _reset_update_selection() -> None:
    """Class changed: forget the roll number and every typed edit value."""
    _bump_epoch("update_epoch")
    _clear_update_roll_keys()
    _clear_update_fields()


def _clear_delete_roll_keys() -> None:
    for key in list(st.session_state.keys()):
        if isinstance(key, str) and key.startswith("delete_roll_"):
            st.session_state.pop(key, None)


def _reset_delete_selection() -> None:
    """Class changed: forget any roll number selected for deletion."""
    _bump_epoch("delete_epoch")
    _clear_delete_roll_keys()


def _apply_pending_update_selection() -> None:
    """Restore the saved student after an update rerun, before widgets exist."""
    pending = st.session_state.pop("_pending_update_selection", None)
    if not pending:
        return
    _clear_update_roll_keys()
    st.session_state["update_class"] = pending["class_name"]
    epoch = st.session_state.get("update_epoch", 0)
    st.session_state[f"update_roll_{epoch}"] = pending["roll_label"]
    _clear_update_fields()


def _apply_pending_delete_reset() -> None:
    """Recreate the delete roll dropdown empty after cancel or deletion."""
    if st.session_state.pop("_pending_delete_reset", False):
        _bump_epoch("delete_epoch")
        _clear_delete_roll_keys()


def _detail_value(student, key: str, fallback: str = "Not provided") -> str:
    try:
        raw = student[key]
    except Exception:
        raw = None
    text = str(raw).strip() if raw is not None else ""
    return text or fallback


def _student_details_grid(student) -> None:
    """Read-only record summary shown before editing or confirming deletion."""
    dob = student["dob"]
    details = [
        ("Roll Number", _detail_value(student, "roll_number")),
        ("Student Name", _detail_value(student, "student_name")),
        ("Class", _detail_value(student, "class_name")),
        ("Date of Birth", format_date(dob) if dob else "Not provided"),
        ("Gender", _detail_value(student, "gender")),
        ("Parent / Guardian", _detail_value(student, "parent_name")),
        ("Contact Number", _detail_value(student, "phone")),
        ("Email", _detail_value(student, "email")),
        ("Address", _detail_value(student, "address")),
    ]
    rows = "".join(
        "<tr>"
        f"<th>{html.escape(label)}</th>"
        f"<td>{html.escape(value)}</td>"
        "</tr>"
        for label, value in details
    )
    render_html(
        f"""
        <div class="sh-profile sh-detail-table-wrap">
            <table class="sh-profile-table sh-detail-table">
                <tbody>{rows}</tbody>
            </table>
        </div>
        """
    )


# ---------------------------------------------------------------------------
# Directory search
# ---------------------------------------------------------------------------

def _student_profile(student) -> None:
    """Render one student's full record as a clean, readable profile card."""
    name = _detail_value(student, "student_name")
    initials = "".join(
        part[0] for part in name.replace(".", " ").split()[:2]
    ).upper() or "SH"
    dob = student["dob"]
    age = calculate_age(dob) if dob else None
    roll = _detail_value(student, "roll_number")
    class_name = _detail_value(student, "class_name")

    rows = [
        ("Class", class_name),
        ("Roll Number", roll),
        ("Student Name", name),
        ("Date of Birth", format_date(dob) if dob else "Not provided"),
        ("Age", str(age) if age is not None else "Not provided"),
        ("Gender", _detail_value(student, "gender")),
        ("Parent / Guardian Name", _detail_value(student, "parent_name")),
        ("Parent Email", _detail_value(student, "email")),
        ("Parent Contact Number", _detail_value(student, "phone")),
        ("Address", _detail_value(student, "address")),
    ]
    rows_html = "".join(
        "<tr>"
        f"<th>{html.escape(label)}</th>"
        f"<td>{html.escape(value)}</td>"
        "</tr>"
        for label, value in rows
    )

    render_html(
        f"""
        <div class="sh-profile">
            <div class="sh-profile-head">
                <div class="sh-profile-copy">
                    <span class="sh-profile-eyebrow">Student record</span>
                    <h3>{html.escape(name)}</h3>
                    <div class="sh-profile-badges">
                        <span>{html.escape(class_name)}</span>
                        <span>Roll {html.escape(roll)}</span>
                    </div>
                </div>
            </div>
            <table class="sh-profile-table">
                <tbody>{rows_html}</tbody>
            </table>
        </div>
        """
    )


def _render_directory_search(class_options, class_names) -> None:
    section_heading(
        "STUDENT LOOKUP",
        "Search a student",
        "Choose a class, then enter a roll number or name to open that student's record.",
    )

    filter_col1, filter_col2 = st.columns(
        [1, 2.2], vertical_alignment="bottom"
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
            "Roll Number or Name",
            placeholder="e.g. 101 or Alice Sharma",
            key="directory_search",
        )

    query = (search_text or "").strip()

    if not query:
        return

    students = get_all_students(query, selected_class_id)

    if not students:
        empty_state(
            "🔎",
            "No student matches your search",
            "Check the roll number or name, or try a different class.",
        )
        return

    if len(students) > 1:
        options = {
            f"{row['roll_number']} · {row['student_name']} ({row['class_name']})": row
            for row in students
        }
        selected_label = st.selectbox(
            "Matching student",
            list(options.keys()),
            key="directory_match",
        )
        student = options[selected_label]
    else:
        student = students[0]

    _student_profile(student)


# ---------------------------------------------------------------------------
# Add student
# ---------------------------------------------------------------------------

def _render_add_student(class_options, class_names) -> None:
    section_heading(
        "NEW ADMISSION",
        "Register a new student",
        "Enter the details in order. Roll number must be unique within the selected class.",
    )

    with st.container(key="add-student-panel"):
        row_one = st.columns([1, 1], gap="medium")
        with row_one[0]:
            add_class = st.selectbox(
                "Class *",
                class_names,
                key="add_class",
            )
        with row_one[1]:
            roll_number = st.text_input(
                "Roll Number *",
                placeholder="e.g. 101",
                key="add_roll",
            )

        row_two = st.columns([1, 1], gap="medium")
        with row_two[0]:
            student_name = st.text_input(
                "Student Name *",
                placeholder="Enter full name",
                key="add_name",
            )
        with row_two[1]:
            dob = st.date_input(
                "Date of Birth *",
                value=None,
                min_value=date(1990, 1, 1),
                max_value=date.today(),
                format="DD/MM/YYYY",
                key="add_dob",
            )

        row_three = st.columns([1, 1], gap="medium")
        age = calculate_age(dob) if dob else None
        with row_three[0]:
            st.text_input(
                "Age (calculated)",
                value=str(age) if age is not None else "Select date of birth",
                disabled=True,
                key="add_age_display",
            )
        with row_three[1]:
            parent_name = st.text_input(
                "Parent / Guardian Name",
                placeholder="Enter parent or guardian name",
                key="add_parent",
            )

        row_four = st.columns([1, 1], gap="medium")
        with row_four[0]:
            email = st.text_input(
                "Parent Email",
                placeholder="parent@example.com",
                key="add_email",
            )
        with row_four[1]:
            phone = st.text_input(
                "Parent Contact Number",
                placeholder="10-digit contact number",
                max_chars=10,
                key="add_phone",
            )

        address = st.text_area(
            "Address",
            placeholder="Optional residential address",
            height=68,
            key="add_address",
        )

        gender = st.selectbox(
            "Gender *",
            ["Select Gender"] + GENDER_OPTIONS,
            key="add_gender",
        )

    add_class_id = class_options[add_class]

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


# ---------------------------------------------------------------------------
# Update student (Class -> Roll Number -> Details -> Edit -> Save)
# ---------------------------------------------------------------------------

def _render_update_student(class_options, class_names) -> None:
    section_heading(
        "EDIT RECORD",
        "Update student details",
        "Select the class, then the roll number. The saved record loads before "
        "you edit it.",
    )

    _apply_pending_update_selection()

    selected_class = st.selectbox(
        "Select Class",
        class_names,
        index=None,
        placeholder="Select a class",
        key="update_class",
        on_change=_reset_update_selection,
    )

    if not selected_class:
        st.info("Select a class to see its roll numbers.")
        return

    class_id = class_options[selected_class]
    students = get_all_students(class_id=class_id)

    if not students:
        empty_state(
            "📝",
            "No students in this class",
            "Choose another class or add a student first.",
        )
        return

    roll_options = {
        f"{row['roll_number']} · {row['student_name']}": row
        for row in students
    }

    selected_label = st.selectbox(
        "Select Roll Number",
        list(roll_options.keys()),
        index=None,
        placeholder="Select a roll number",
        key=f"update_roll_{st.session_state.get('update_epoch', 0)}",
        on_change=_clear_update_fields,
    )

    if not selected_label:
        st.info("Select a roll number to load that student's details.")
        return

    selected = roll_options[selected_label]
    student_id = selected["id"]
    _student_details_grid(selected)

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

    with st.container(border=True):
        with st.form(f"update_student_form_{student_id}"):
            form_col1, form_col2, form_col3 = st.columns(3, gap="medium")

            with form_col1:
                new_roll = st.text_input(
                    "Roll Number *",
                    value=str(selected["roll_number"]),
                    key=f"update_field_roll_{student_id}",
                )
                new_name = st.text_input(
                    "Student Name *",
                    value=selected["student_name"],
                    key=f"update_field_name_{student_id}",
                )
                new_dob = st.date_input(
                    "Date of Birth *",
                    value=dob_value,
                    min_value=date(1990, 1, 1),
                    max_value=date.today(),
                    format="DD/MM/YYYY",
                    key=f"update_field_dob_{student_id}",
                )
                new_gender = st.selectbox(
                    "Gender *",
                    gender_options,
                    index=gender_index,
                    key=f"update_field_gender_{student_id}",
                )

            with form_col2:
                new_class = st.selectbox(
                    "Class *",
                    class_names,
                    index=class_index,
                    key=f"update_field_class_{student_id}",
                )
                new_class_id = class_options[new_class]
                new_parent = st.text_input(
                    "Parent / Guardian Name",
                    value=selected["parent_name"] or "",
                    key=f"update_field_parent_{student_id}",
                )
                new_phone = st.text_input(
                    "Parent Contact Number",
                    value=selected["phone"] or "",
                    max_chars=10,
                    key=f"update_field_phone_{student_id}",
                )

            with form_col3:
                new_email = st.text_input(
                    "Student / Parent Email",
                    value=selected["email"] or "",
                    key=f"update_field_email_{student_id}",
                )
                new_address = st.text_area(
                    "Address",
                    value=selected["address"] or "",
                    height=64,
                    key=f"update_field_address_{student_id}",
                )

            update_submitted = st.form_submit_button(
                "Save Changes",
                type="primary",
                width="stretch",
            )

            if update_submitted:
                success, message = update_student(
                    student_id,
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
                    # Keep the same student on screen after the rerun, but read
                    # the refreshed values from SQLite rather than stale state.
                    st.session_state["_pending_update_selection"] = {
                        "class_name": new_class,
                        "roll_label": (
                            f"{(new_roll or '').strip()} · "
                            f"{(new_name or '').strip()}"
                        ),
                    }
                    flash(message)
                    st.rerun()
                else:
                    st.error(message)


# ---------------------------------------------------------------------------
# Delete student (Class -> Roll Number -> Details -> Confirm / Cancel)
# ---------------------------------------------------------------------------

def _render_delete_student(class_options, class_names) -> None:
    section_heading(
        "REMOVE RECORD",
        "Delete a student",
        "Select the class, then the roll number. Nothing is deleted until you "
        "confirm.",
    )

    _apply_pending_delete_reset()

    selected_class = st.selectbox(
        "Select Class",
        class_names,
        index=None,
        placeholder="Select a class",
        key="delete_class",
        on_change=_reset_delete_selection,
    )

    if not selected_class:
        st.info("Select a class to see its roll numbers.")
        return

    class_id = class_options[selected_class]
    students = get_all_students(class_id=class_id)

    if not students:
        empty_state(
            "🗑️",
            "No students in this class",
            "There is nothing to delete in this class.",
        )
        return

    roll_options = {
        f"{row['roll_number']} · {row['student_name']}": row
        for row in students
    }

    selected_label = st.selectbox(
        "Select Roll Number",
        list(roll_options.keys()),
        index=None,
        placeholder="Select a roll number",
        key=f"delete_roll_{st.session_state.get('delete_epoch', 0)}",
    )

    if not selected_label:
        st.info("Select a roll number to review the student before deleting.")
        return

    selected = roll_options[selected_label]
    _student_details_grid(selected)

    mark_count = get_student_mark_count(selected["id"])
    if mark_count:
        st.caption(
            f"{mark_count} linked mark record(s) will also be deleted by the "
            "existing database cascade."
        )
    else:
        st.caption("No marks are linked to this student.")

    st.warning("Are you sure you want to permanently delete this student?")

    confirm_delete = st.checkbox(
        "I confirm I want to permanently delete this student.",
        key=f"confirm_delete_{selected['id']}",
    )

    action_col, cancel_col = st.columns(2, gap="medium")

    with action_col:
        if st.button(
            "Delete Student",
            type="primary",
            width="stretch",
            key="delete_student_submit",
            disabled=not confirm_delete,
        ):
            success, message = delete_student(selected["id"])
            if success:
                st.session_state["_pending_delete_reset"] = True
                flash(message)
                st.rerun()
            else:
                st.error(message)

    with cancel_col:
        if st.button(
            "Cancel",
            width="stretch",
            key="cancel_student_delete",
        ):
            st.session_state["_pending_delete_reset"] = True
            flash("Deletion cancelled. No records were changed.", kind="info")
            st.rerun()


# ---------------------------------------------------------------------------
# Student Directory page
# ---------------------------------------------------------------------------

def show_student_directory() -> None:
    classes = get_classes()
    class_options = {row["class_name"]: row["id"] for row in classes}
    class_names = list(class_options.keys())

    page_header(
        "STUDENT DIRECTORY",
        "Student Directory",
        "View, add, update and delete student records from one workspace.",
        "TOTAL STUDENTS",
        str(get_student_count()),
    )

    show_flash()

    if not class_names:
        empty_state("🏫", "No classes found", "Please initialise the database first.")
        return

    # Migrate a section value persisted by the previous tab name.
    if st.session_state.get("student_directory_section") == "Directory":
        st.session_state["student_directory_section"] = "Search Student"

    section = st.segmented_control(
        "Student Directory section",
        ["Search Student", "Add Student", "Update Student", "Delete Student"],
        default="Search Student",
        required=True,
        key="student_directory_section",
        label_visibility="collapsed",
        width="stretch",
    )

    if section == "Add Student":
        _render_add_student(class_options, class_names)
    elif section == "Update Student":
        _render_update_student(class_options, class_names)
    elif section == "Delete Student":
        _render_delete_student(class_options, class_names)
    else:
        _render_directory_search(class_options, class_names)
