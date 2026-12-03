"""
analytics.py
============
Read-only aggregate queries used by the dashboard and reports.
"""

from __future__ import annotations

from database import get_connection
from utils import grade_distribution


def _student_filters(class_id=None, section=None, alias="s"):
    clauses = []
    params: list = []

    if class_id is not None:
        clauses.append(f"{alias}.class_id = ?")
        params.append(class_id)

    if section and section != "All Sections":
        clauses.append(f"{alias}.section = ?")
        params.append(section)

    return clauses, params


def get_dashboard_stats(class_id=None, section=None) -> dict:
    filters, params = _student_filters(class_id, section)

    where_students = " AND ".join(["1 = 1"] + filters)
    where_marks = " AND ".join(["1 = 1"] + filters)

    conn = get_connection()
    try:
        total_students = conn.execute(
            f"SELECT COUNT(*) FROM students s WHERE {where_students}",
            params,
        ).fetchone()[0]

        average = conn.execute(
            f"""
            SELECT AVG(
                m.marks_obtained * 100.0 / NULLIF(sub.max_marks, 0)
            )
            FROM marks m
            JOIN students s ON s.id = m.student_id
            JOIN subjects sub ON sub.id = m.subject_id
            WHERE {where_marks} AND sub.class_id = s.class_id
            """,
            params,
        ).fetchone()[0]

        student_average_sql = f"""
            SELECT
                s.id,
                AVG(
                    m.marks_obtained * 100.0 / NULLIF(sub.max_marks, 0)
                ) AS student_average
            FROM students s
            JOIN marks m ON m.student_id = s.id
            JOIN subjects sub ON sub.id = m.subject_id
            WHERE {where_marks} AND sub.class_id = s.class_id
            GROUP BY s.id
        """

        assessed = conn.execute(
            f"SELECT COUNT(*) FROM ({student_average_sql})",
            params,
        ).fetchone()[0]

        at_risk = conn.execute(
            f"""
            SELECT COUNT(*)
            FROM ({student_average_sql})
            WHERE student_average < 60
            """,
            params,
        ).fetchone()[0]

        passed = conn.execute(
            f"""
            SELECT COUNT(*)
            FROM ({student_average_sql})
            WHERE student_average >= 40
            """,
            params,
        ).fetchone()[0]

        marks_recorded = conn.execute(
            f"""
            SELECT COUNT(*)
            FROM marks m
            JOIN students s ON s.id = m.student_id
            JOIN subjects sub ON sub.id = m.subject_id
            WHERE {where_marks} AND sub.class_id = s.class_id
            """,
            params,
        ).fetchone()[0]

        if class_id is not None:
            total_subjects = conn.execute(
                "SELECT COUNT(*) FROM subjects WHERE class_id = ?",
                (class_id,),
            ).fetchone()[0]
        else:
            total_subjects = conn.execute(
                "SELECT COUNT(*) FROM subjects"
            ).fetchone()[0]

        top_performer = conn.execute(
            f"""
            SELECT
                s.admission_no AS roll_number,
                s.student_name,
                c.class_name,
                s.section,
                AVG(
                    m.marks_obtained * 100.0 / NULLIF(sub.max_marks, 0)
                ) AS percentage
            FROM students s
            JOIN classes c ON c.id = s.class_id
            JOIN marks m ON m.student_id = s.id
            JOIN subjects sub ON sub.id = m.subject_id
            WHERE {where_marks} AND sub.class_id = s.class_id
            GROUP BY s.id
            ORDER BY percentage DESC
            LIMIT 1
            """,
            params,
        ).fetchone()

        total_teachers = conn.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'teacher'"
        ).fetchone()[0]

    finally:
        conn.close()

    pass_rate = round((passed * 100.0 / assessed), 2) if assessed else 0.0

    return {
        "total_students": total_students,
        "average": round(average, 2) if average is not None else 0.0,
        "at_risk": at_risk,
        "pass_rate": pass_rate,
        "assessed": assessed,
        "without_marks": max(total_students - assessed, 0),
        "marks_recorded": marks_recorded,
        "total_subjects": total_subjects,
        "total_teachers": total_teachers,
        "top_performer": dict(top_performer) if top_performer else None,
    }


def get_subject_averages(class_id=None, section=None):
    filters, params = _student_filters(class_id, section)
    where = " AND ".join(["1 = 1"] + filters)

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
                COUNT(DISTINCT s.id) AS students
            FROM marks m
            JOIN students s ON s.id = m.student_id
            JOIN subjects sub ON sub.id = m.subject_id
            WHERE {where} AND sub.class_id = s.class_id
            GROUP BY sub.subject_name
            ORDER BY average DESC
            """,
            params,
        ).fetchall()
    finally:
        conn.close()


def get_student_averages(class_id=None, section=None):
    """One row per assessed student, sorted by percentage descending."""
    filters, params = _student_filters(class_id, section)
    where = " AND ".join(["1 = 1"] + filters)

    conn = get_connection()
    try:
        return conn.execute(
            f"""
            SELECT
                s.id,
                s.admission_no AS roll_number,
                s.student_name,
                c.class_name,
                s.section,
                s.phone,
                COUNT(m.id) AS subjects_count,
                ROUND(
                    AVG(
                        m.marks_obtained * 100.0 /
                        NULLIF(sub.max_marks, 0)
                    ),
                    2
                ) AS percentage
            FROM students s
            JOIN classes c ON c.id = s.class_id
            JOIN marks m ON m.student_id = s.id
            JOIN subjects sub ON sub.id = m.subject_id
            WHERE {where} AND sub.class_id = s.class_id
            GROUP BY s.id
            ORDER BY percentage DESC, s.student_name
            """,
            params,
        ).fetchall()
    finally:
        conn.close()


def get_grade_distribution(class_id=None, section=None):
    rows = get_student_averages(class_id, section)
    return grade_distribution([row["percentage"] for row in rows])


def get_class_enrolment(section=None):
    section_clause = ""
    params: list = []
    if section and section != "All Sections":
        section_clause = " AND s.section = ?"
        params.append(section)

    conn = get_connection()
    try:
        return conn.execute(
            f"""
            SELECT
                c.class_name,
                COUNT(s.id) AS students
            FROM classes c
            LEFT JOIN students s
                ON s.class_id = c.id{section_clause}
            GROUP BY c.id
            ORDER BY c.id
            """,
            params,
        ).fetchall()
    finally:
        conn.close()


def get_class_averages(section=None):
    section_clause = ""
    params: list = []
    if section and section != "All Sections":
        section_clause = " AND s.section = ?"
        params.append(section)

    conn = get_connection()
    try:
        return conn.execute(
            f"""
            SELECT
                c.class_name,
                ROUND(
                    AVG(
                        m.marks_obtained * 100.0 /
                        NULLIF(sub.max_marks, 0)
                    ),
                    2
                ) AS average
            FROM classes c
            LEFT JOIN students s
                ON s.class_id = c.id{section_clause}
            LEFT JOIN marks m ON m.student_id = s.id
            LEFT JOIN subjects sub
                ON sub.id = m.subject_id AND sub.class_id = c.id
            GROUP BY c.id
            ORDER BY c.id
            """,
            params,
        ).fetchall()
    finally:
        conn.close()
