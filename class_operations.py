"""
class_operations.py
===================
Class overview and class-wise subject management operations.
"""

from __future__ import annotations

import sqlite3

from database import get_connection


def get_class_overview():
    conn = get_connection()
    try:
        return conn.execute(
            """
            SELECT
                c.id,
                c.class_name,
                (
                    SELECT COUNT(*)
                    FROM students s
                    WHERE s.class_id = c.id
                ) AS students,
                (
                    SELECT COUNT(*)
                    FROM subjects sub
                    WHERE sub.class_id = c.id
                ) AS subjects
            FROM classes c
            ORDER BY c.id
            """
        ).fetchall()
    finally:
        conn.close()


def get_subject_rows(class_id):
    conn = get_connection()
    try:
        return conn.execute(
            """
            SELECT
                sub.id,
                sub.class_id,
                sub.subject_name,
                sub.max_marks,
                (
                    SELECT COUNT(*)
                    FROM marks m
                    WHERE m.subject_id = sub.id
                ) AS marks_count,
                (
                    SELECT COUNT(DISTINCT m.student_id)
                    FROM marks m
                    WHERE m.subject_id = sub.id
                ) AS students_count
            FROM subjects sub
            WHERE sub.class_id = ?
            ORDER BY sub.id
            """,
            (class_id,),
        ).fetchall()
    finally:
        conn.close()


def get_class_detail(class_id):
    conn = get_connection()
    try:
        return conn.execute(
            """
            SELECT
                c.id,
                c.class_name,
                (SELECT COUNT(*) FROM students s WHERE s.class_id = c.id) AS students,
                (SELECT COUNT(*) FROM subjects sub WHERE sub.class_id = c.id) AS subjects,
                (
                    SELECT COUNT(*)
                    FROM marks m
                    JOIN students s ON s.id = m.student_id
                    WHERE s.class_id = c.id
                ) AS marks_count
            FROM classes c
            WHERE c.id = ?
            """,
            (class_id,),
        ).fetchone()
    finally:
        conn.close()


def _subject_name_taken(conn, class_id, name, exclude_id=None):
    if exclude_id is None:
        row = conn.execute(
            """
            SELECT id FROM subjects
            WHERE class_id = ? AND LOWER(subject_name) = LOWER(?)
            """,
            (class_id, name),
        ).fetchone()
    else:
        row = conn.execute(
            """
            SELECT id FROM subjects
            WHERE class_id = ? AND LOWER(subject_name) = LOWER(?) AND id <> ?
            """,
            (class_id, name, exclude_id),
        ).fetchone()
    return row is not None


def _validate_subject(class_id, subject_name, max_marks):
    subject_name = (subject_name or "").strip()

    if not subject_name:
        return False, "Subject name is required.", 0

    if len(subject_name) < 2:
        return False, "Subject name must be at least 2 characters.", 0

    try:
        max_marks = int(max_marks)
    except (TypeError, ValueError):
        return False, "Maximum marks must be a whole number.", 0

    if max_marks < 1 or max_marks > 1000:
        return False, "Maximum marks must be between 1 and 1000.", 0

    if class_id is None:
        return False, "Please select a class.", 0

    return True, "", max_marks


def add_subject(class_id, subject_name, max_marks) -> tuple[bool, str]:
    ok, message, max_marks = _validate_subject(class_id, subject_name, max_marks)
    if not ok:
        return False, message

    subject_name = subject_name.strip()

    conn = get_connection()
    try:
        if conn.execute(
            "SELECT id FROM classes WHERE id = ?", (class_id,)
        ).fetchone() is None:
            return False, "The selected class does not exist."

        if _subject_name_taken(conn, class_id, subject_name):
            return False, "This subject already exists for the selected class."

        conn.execute(
            """
            INSERT INTO subjects (class_id, subject_name, max_marks)
            VALUES (?, ?, ?)
            """,
            (class_id, subject_name, max_marks),
        )
        conn.commit()
        return True, f"Subject '{subject_name}' added successfully."
    except sqlite3.IntegrityError:
        return False, "This subject already exists for the selected class."
    except sqlite3.Error as exc:
        return False, f"Unable to add subject: {exc}"
    finally:
        conn.close()


def update_subject(subject_id, subject_name, max_marks) -> tuple[bool, str]:
    subject_name = (subject_name or "").strip()

    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT * FROM subjects WHERE id = ?", (subject_id,)
        ).fetchone()
        if existing is None:
            return False, "Subject not found."

        ok, message, max_marks = _validate_subject(
            existing["class_id"], subject_name, max_marks
        )
        if not ok:
            return False, message

        if _subject_name_taken(
            conn, existing["class_id"], subject_name, exclude_id=subject_id
        ):
            return False, "Another subject in this class already uses that name."

        highest = conn.execute(
            "SELECT MAX(marks_obtained) FROM marks WHERE subject_id = ?",
            (subject_id,),
        ).fetchone()[0]

        if highest is not None and float(highest) > float(max_marks):
            return (
                False,
                f"Maximum marks cannot be lower than the highest recorded mark "
                f"({float(highest):g}).",
            )

        conn.execute(
            """
            UPDATE subjects
            SET subject_name = ?, max_marks = ?
            WHERE id = ?
            """,
            (subject_name, int(max_marks), subject_id),
        )
        conn.commit()
        return True, f"Subject '{subject_name}' updated successfully."
    except sqlite3.IntegrityError:
        return False, "Another subject in this class already uses that name."
    except sqlite3.Error as exc:
        return False, f"Unable to update subject: {exc}"
    finally:
        conn.close()


def get_subject_usage(subject_id) -> int:
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM marks WHERE subject_id = ?",
            (subject_id,),
        ).fetchone()[0]
    finally:
        conn.close()


def delete_subject(subject_id) -> tuple[bool, str]:
    conn = get_connection()
    try:
        subject = conn.execute(
            "SELECT subject_name FROM subjects WHERE id = ?", (subject_id,)
        ).fetchone()
        if subject is None:
            return False, "Subject not found."

        marks_count = conn.execute(
            "SELECT COUNT(*) FROM marks WHERE subject_id = ?",
            (subject_id,),
        ).fetchone()[0]

        if marks_count:
            return (
                False,
                f"Cannot delete '{subject['subject_name']}' because "
                f"{marks_count} mark record(s) use it. Clear those marks first.",
            )

        conn.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))
        conn.commit()
        return True, f"Subject '{subject['subject_name']}' deleted."
    except sqlite3.Error as exc:
        return False, f"Unable to delete subject: {exc}"
    finally:
        conn.close()
