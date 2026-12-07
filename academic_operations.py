"""
academic_operations.py
======================
Marks entry, report cards, class performance and academic history.
"""

from __future__ import annotations

import math
import sqlite3

from database import DEFAULT_EXAMS, get_connection
from utils import (
    academic_year_options,
    current_academic_year,
    grade_for,
    rank_rows,
    safe_percentage,
)


# ---------------------------------------------------------------------------
# Options and lookups
# ---------------------------------------------------------------------------

def get_exam_options():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT DISTINCT exam_name
            FROM marks
            WHERE exam_name IS NOT NULL AND TRIM(exam_name) <> ''
            ORDER BY exam_name
            """
        ).fetchall()
    finally:
        conn.close()

    names = list(DEFAULT_EXAMS)
    for row in rows:
        if row["exam_name"] not in names:
            names.append(row["exam_name"])
    return names


def get_year_options():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT DISTINCT academic_year
            FROM marks
            WHERE academic_year IS NOT NULL AND TRIM(academic_year) <> ''
            ORDER BY academic_year
            """
        ).fetchall()
    finally:
        conn.close()

    return academic_year_options([row["academic_year"] for row in rows])


def get_students_for_class(class_id, section=None):
    where = ["s.class_id = ?"]
    params: list = [class_id]

    if section and section != "All Sections":
        where.append("s.section = ?")
        params.append(section)

    conn = get_connection()
    try:
        return conn.execute(
            f"""
            SELECT
                s.id,
                s.admission_no AS roll_number,
                s.student_name,
                s.section,
                s.gender,
                s.parent_name,
                s.phone,
                c.class_name
            FROM students s
            JOIN classes c ON c.id = s.class_id
            WHERE {' AND '.join(where)}
            ORDER BY
                s.section,
                CAST(s.admission_no AS INTEGER),
                s.admission_no COLLATE NOCASE
            """,
            params,
        ).fetchall()
    finally:
        conn.close()


def get_marks_map(student_id, exam_name, academic_year) -> dict[int, float]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT subject_id, marks_obtained
            FROM marks
            WHERE student_id = ?
              AND exam_name = ?
              AND academic_year = ?
            """,
            (student_id, exam_name, academic_year),
        ).fetchall()
        return {row["subject_id"]: row["marks_obtained"] for row in rows}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Marks entry
# ---------------------------------------------------------------------------

def save_marks(
    student_id,
    exam_name,
    academic_year,
    marks_by_subject: dict,
) -> tuple[bool, str]:
    exam_name = (exam_name or "").strip()
    academic_year = (academic_year or "").strip()

    if not exam_name:
        return False, "Exam name is required."

    if not academic_year:
        return False, "Academic year is required."

    conn = get_connection()
    try:
        student = conn.execute(
            "SELECT id, class_id FROM students WHERE id = ?",
            (student_id,),
        ).fetchone()
        if student is None:
            return False, "Student record not found."

        subject_rows = conn.execute(
            """
            SELECT id, subject_name, max_marks
            FROM subjects
            WHERE class_id = ?
            """,
            (student["class_id"],),
        ).fetchall()
        subject_map = {row["id"]: row for row in subject_rows}

        if not subject_map:
            return False, "This class has no subjects configured."

        cleaned = {}
        for subject_id, value in (marks_by_subject or {}).items():
            try:
                subject_id = int(subject_id)
            except (TypeError, ValueError):
                continue

            if subject_id not in subject_map:
                continue

            if value is None or value == "":
                cleaned[subject_id] = None
                continue

            try:
                value = float(value)
            except (TypeError, ValueError):
                return False, "Marks must be numeric."

            if math.isnan(value) or math.isinf(value):
                return False, "Marks must be valid numbers."

            maximum = float(subject_map[subject_id]["max_marks"] or 0)
            if value < 0:
                return False, "Marks cannot be negative."

            if value > maximum:
                return (
                    False,
                    f"Marks for {subject_map[subject_id]['subject_name']} cannot "
                    f"exceed {maximum:g}.",
                )

            cleaned[subject_id] = value

        if not cleaned:
            return False, "No marks were supplied."

        if all(value is None for value in cleaned.values()):
            return (
                False,
                "Enter at least one mark. To remove every mark for this exam, "
                "use Clear all marks.",
            )

        saved = 0
        cleared = 0

        with conn:
            for subject_id, value in cleaned.items():
                if value is None:
                    conn.execute(
                        """
                        DELETE FROM marks
                        WHERE student_id = ? AND subject_id = ?
                          AND exam_name = ? AND academic_year = ?
                        """,
                        (student_id, subject_id, exam_name, academic_year),
                    )
                    cleared += 1
                else:
                    conn.execute(
                        """
                        INSERT INTO marks (
                            student_id, subject_id, exam_name,
                            academic_year, marks_obtained
                        )
                        VALUES (?, ?, ?, ?, ?)
                        ON CONFLICT(student_id, subject_id, exam_name, academic_year)
                        DO UPDATE SET marks_obtained = excluded.marks_obtained
                        """,
                        (student_id, subject_id, exam_name, academic_year, value),
                    )
                    saved += 1

        parts = []
        if saved:
            parts.append(f"{saved} subject(s) saved")
        if cleared:
            parts.append(f"{cleared} blank mark(s) cleared")

        return True, "Marks updated: " + ", ".join(parts) + "."

    except sqlite3.Error as exc:
        return False, f"Unable to save marks: {exc}"
    finally:
        conn.close()


def clear_exam_marks(student_id, exam_name, academic_year) -> tuple[bool, str]:
    conn = get_connection()
    try:
        cursor = conn.execute(
            """
            DELETE FROM marks
            WHERE student_id = ? AND exam_name = ? AND academic_year = ?
            """,
            (student_id, exam_name, academic_year),
        )
        conn.commit()
        if cursor.rowcount:
            return True, f"Cleared {cursor.rowcount} mark record(s)."
        return False, "No marks found for this exam and academic year."
    except sqlite3.Error as exc:
        return False, f"Unable to clear marks: {exc}"
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

def get_class_performance(class_id, section=None, exam_name=None, academic_year=None):
    """Per-student totals for one exam, ranked highest percentage first."""
    where = ["s.class_id = ?"]
    params: list = [exam_name, academic_year, class_id]

    if section and section != "All Sections":
        where.append("s.section = ?")
        params.append(section)

    conn = get_connection()
    try:
        rows = conn.execute(
            f"""
            SELECT
                s.id,
                s.admission_no AS roll_number,
                s.student_name,
                s.section,
                COUNT(m.id) AS subjects_count,
                COALESCE(SUM(m.marks_obtained), 0) AS total_obtained,
                COALESCE(
                    SUM(
                        CASE WHEN m.id IS NOT NULL
                             THEN sub.max_marks ELSE 0 END
                    ),
                    0
                ) AS total_max
            FROM students s
            JOIN subjects sub ON sub.class_id = s.class_id
            LEFT JOIN marks m
                ON m.student_id = s.id
               AND m.subject_id = sub.id
               AND m.exam_name = ?
               AND m.academic_year = ?
            WHERE {' AND '.join(where)}
            GROUP BY s.id
            HAVING COUNT(m.id) > 0
            """,
            params,
        ).fetchall()
    finally:
        conn.close()

    results = []
    for row in rows:
        percentage = safe_percentage(row["total_obtained"], row["total_max"])
        results.append(
            {
                "id": row["id"],
                "roll_number": row["roll_number"],
                "student_name": row["student_name"],
                "section": row["section"],
                "subjects_count": row["subjects_count"],
                "total_obtained": round(float(row["total_obtained"]), 2),
                "total_max": round(float(row["total_max"]), 2),
                "percentage": percentage,
                "grade": grade_for(percentage),
            }
        )

    results.sort(key=lambda item: (-(item["percentage"] or 0), item["student_name"]))
    return rank_rows(results, "percentage")


def get_student_report(student_id, exam_name, academic_year):
    conn = get_connection()
    try:
        student = conn.execute(
            """
            SELECT
                s.id,
                s.admission_no AS roll_number,
                s.student_name,
                s.section,
                s.parent_name,
                s.phone,
                c.class_name,
                s.class_id
            FROM students s
            JOIN classes c ON c.id = s.class_id
            WHERE s.id = ?
            """,
            (student_id,),
        ).fetchone()

        if student is None:
            return None

        subject_rows = conn.execute(
            """
            SELECT
                sub.id,
                sub.subject_name,
                sub.max_marks,
                m.marks_obtained
            FROM subjects sub
            LEFT JOIN marks m
                ON m.subject_id = sub.id
               AND m.student_id = ?
               AND m.exam_name = ?
               AND m.academic_year = ?
            WHERE sub.class_id = ?
               OR m.id IS NOT NULL
            ORDER BY
                CASE WHEN sub.class_id = ? THEN 0 ELSE 1 END,
                sub.id
            """,
            (
                student_id,
                exam_name,
                academic_year,
                student["class_id"],
                student["class_id"],
            ),
        ).fetchall()
    finally:
        conn.close()

    rows = []
    total_obtained = 0.0
    total_max = 0.0

    for row in subject_rows:
        obtained = row["marks_obtained"]
        percentage = (
            safe_percentage(obtained, row["max_marks"])
            if obtained is not None
            else None
        )
        rows.append(
            {
                "subject_id": row["id"],
                "subject_name": row["subject_name"],
                "max_marks": row["max_marks"],
                "marks_obtained": obtained,
                "percentage": percentage,
                "grade": grade_for(percentage) if obtained is not None else "—",
            }
        )
        if obtained is not None:
            total_obtained += float(obtained)
            total_max += float(row["max_marks"] or 0)

    percentage = safe_percentage(total_obtained, total_max) if total_max else None
    grade = grade_for(percentage) if percentage is not None else "—"

    class_rows = get_class_performance(
        student["class_id"], exam_name=exam_name, academic_year=academic_year
    )
    rank = None
    class_size = len(class_rows)
    for row in class_rows:
        if row["id"] == student_id:
            rank = row["rank"]
            break



    return {
        "student": dict(student),
        "rows": rows,
        "total_obtained": round(total_obtained, 2),
        "total_max": round(total_max, 2),
        "percentage": percentage,
        "grade": grade,
        "rank": rank,
        "class_size": class_size,
        "has_marks": any(row["marks_obtained"] is not None for row in rows),
    }


def get_student_overall_report(student_id, academic_year=None):
    """Consolidated academic performance across all recorded exams.

    When ``academic_year`` is omitted, every saved academic year is included.
    Percentages are calculated from the actual totals of recorded marks.
    """
    where = ["m.student_id = ?"]
    params: list = [student_id]

    if academic_year:
        where.append("m.academic_year = ?")
        params.append(academic_year)

    conn = get_connection()
    try:
        student = conn.execute(
            """
            SELECT
                s.id,
                s.admission_no AS roll_number,
                s.student_name,
                s.section,
                s.parent_name,
                s.phone,
                c.class_name,
                s.class_id
            FROM students s
            JOIN classes c ON c.id = s.class_id
            WHERE s.id = ?
            """,
            (student_id,),
        ).fetchone()

        if student is None:
            return None

        exam_rows = conn.execute(
            f"""
            SELECT
                m.exam_name,
                m.academic_year,
                COUNT(m.id) AS subjects_count,
                SUM(m.marks_obtained) AS total_obtained,
                SUM(sub.max_marks) AS total_max
            FROM marks m
            JOIN subjects sub ON sub.id = m.subject_id
            WHERE {' AND '.join(where)}
            GROUP BY m.exam_name, m.academic_year
            """,
            params,
        ).fetchall()

        subject_rows = conn.execute(
            f"""
            SELECT
                sub.subject_name,
                COUNT(m.id) AS exams_count,
                SUM(m.marks_obtained) AS total_obtained,
                SUM(sub.max_marks) AS total_max,
                MIN(sub.id) AS sort_id
            FROM marks m
            JOIN subjects sub ON sub.id = m.subject_id
            WHERE {' AND '.join(where)}
            GROUP BY sub.subject_name
            ORDER BY sort_id
            """,
            params,
        ).fetchall()
    finally:
        conn.close()

    exam_order = {
        name: index for index, name in enumerate(DEFAULT_EXAMS)
    }

    exams = []
    for row in sorted(
        exam_rows,
        key=lambda item: (
            item["academic_year"] or "",
            exam_order.get(
                item["exam_name"], len(DEFAULT_EXAMS)
            ),
            item["exam_name"] or "",
        ),
    ):
        obtained = float(row["total_obtained"] or 0)
        maximum = float(row["total_max"] or 0)
        percentage = safe_percentage(obtained, maximum)
        exams.append(
            {
                "exam_name": row["exam_name"],
                "academic_year": row["academic_year"],
                "subjects_count": int(row["subjects_count"] or 0),
                "total_obtained": round(obtained, 2),
                "total_max": round(maximum, 2),
                "percentage": percentage,
                "grade": grade_for(percentage),
                "result": (
                    "Pass"
                    if percentage is not None and percentage >= 40
                    else "Fail"
                ),
            }
        )

    subjects = []
    for row in subject_rows:
        obtained = float(row["total_obtained"] or 0)
        maximum = float(row["total_max"] or 0)
        percentage = safe_percentage(obtained, maximum)
        subjects.append(
            {
                "subject_name": row["subject_name"],
                "exams_count": int(row["exams_count"] or 0),
                "total_obtained": round(obtained, 2),
                "total_max": round(maximum, 2),
                "percentage": percentage,
                "grade": grade_for(percentage),
            }
        )

    total_obtained = sum(item["total_obtained"] for item in exams)
    total_max = sum(item["total_max"] for item in exams)
    percentage = (
        safe_percentage(total_obtained, total_max) if total_max else None
    )

    return {
        "student": dict(student),
        "exams": exams,
        "subjects": subjects,
        "total_obtained": round(total_obtained, 2),
        "total_max": round(total_max, 2),
        "percentage": percentage,
        "grade": grade_for(percentage),
        "result": (
            "Pass"
            if percentage is not None and percentage >= 40
            else "Fail"
        ),
        "exam_count": len(exams),
        "subject_count": len(subjects),
        "year_count": len(
            {
                row["academic_year"]
                for row in exams
                if row["academic_year"]
            }
        ),
        "years": sorted(
            {
                row["academic_year"]
                for row in exams
                if row["academic_year"]
            }
        ),
        "academic_year": academic_year,
        "has_marks": bool(exams),
    }


def get_class_subject_averages(class_id, section=None, exam_name=None, academic_year=None):
    where = [
        "sub.class_id = ?",
        "m.exam_name = ?",
        "m.academic_year = ?",
        "s.class_id = sub.class_id",
    ]
    params: list = [class_id, exam_name, academic_year]

    if section and section != "All Sections":
        where.append("s.section = ?")
        params.append(section)

    conn = get_connection()
    try:
        return conn.execute(
            f"""
            SELECT
                sub.subject_name,
                ROUND(
                    AVG(
                        m.marks_obtained * 100.0 /
                        NULLIF(sub.max_marks, 0)
                    ),
                    2
                ) AS average,
                COUNT(m.id) AS entries
            FROM marks m
            JOIN subjects sub ON sub.id = m.subject_id
            JOIN students s ON s.id = m.student_id
            WHERE {' AND '.join(where)}
            GROUP BY sub.id, sub.subject_name
            ORDER BY sub.id
            """,
            params,
        ).fetchall()
    finally:
        conn.close()


def get_student_history(student_id):
    conn = get_connection()
    try:
        return conn.execute(
            """
            SELECT
                m.exam_name || ' (' || m.academic_year || ')' AS label,
                ROUND(
                    SUM(m.marks_obtained) * 100.0 /
                    NULLIF(SUM(sub.max_marks), 0),
                    2
                ) AS percentage
            FROM marks m
            JOIN subjects sub ON sub.id = m.subject_id
            WHERE m.student_id = ?
            GROUP BY m.exam_name, m.academic_year
            ORDER BY m.academic_year, m.exam_name
            """,
            (student_id,),
        ).fetchall()
    finally:
        conn.close()
