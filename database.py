
"""
Student Hub - Database Configuration
SQLite database, tables, migration and reference helpers.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path


# ==================================================
# DATABASE LOCATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent

DB_PATH = Path(
    os.environ.get(
        "STUDENT_HUB_DB",
        str(BASE_DIR / "student_hub.db")
    )
).expanduser()

# Relative override paths are anchored to the project folder so every module
# resolves the same file regardless of the process working directory.
if not DB_PATH.is_absolute():
    DB_PATH = (BASE_DIR / DB_PATH).resolve()

# NOTE: On Streamlit Community Cloud the container filesystem is ephemeral.
# This SQLite file is recreated on each restart, so it is suitable for local
# development and demos only. Production cloud storage needs a database
# service (for example PostgreSQL); no migration is performed here.


DEFAULT_EXAMS = [
    "Unit Test 1",
    "Unit Test 2",
    "Mid Term",
    "Final Exam"
]


# ==================================================
# DATABASE CONNECTION
# ==================================================

def get_connection():
    """Return the one connection configuration used by every module."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH, timeout=30)

    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON")

    conn.execute("PRAGMA busy_timeout = 30000")

    return conn


# ==================================================
# MIGRATE ROLL NUMBER UNIQUENESS
# ==================================================

STUDENT_COLUMNS = [
    "id",
    "admission_no",
    "student_name",
    "dob",
    "gender",
    "class_id",
    "section",
    "parent_name",
    "phone",
    "email",
    "address",
]


def _unique_index_columns(conn, table: str) -> list:
    """Return the column list of every UNIQUE index on a table."""
    unique_indexes = []

    for index in conn.execute(
        f'PRAGMA index_list("{table}")'
    ).fetchall():

        if len(index) < 3 or index[2] != 1:
            continue

        index_name = str(index[1]).replace('"', '""')

        info = conn.execute(
            f'PRAGMA index_info("{index_name}")'
        ).fetchall()

        unique_indexes.append(
            [column[2] for column in info]
        )

    return unique_indexes


def _backup_before_migration() -> Path:
    """Write a consistent copy of the database before migrating."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")

    backup_path = DB_PATH.with_name(
        f"{DB_PATH.name}.pre-class-roll-{stamp}.bak"
    )

    source = sqlite3.connect(DB_PATH)

    try:

        target = sqlite3.connect(backup_path)

        try:
            source.backup(target)
        finally:
            target.close()

    finally:
        source.close()

    return backup_path


def migrate_student_roll_numbers():
    """
    Change roll number uniqueness from school-wide to class-wise.

    Old rule:
        UNIQUE(admission_no)

    New rule:
        UNIQUE(class_id, admission_no)

    A verified backup is written first. Existing student IDs, records,
    marks and foreign key relationships are preserved.
    """

    if not DB_PATH.exists():
        return

    conn = sqlite3.connect(DB_PATH)

    try:

        table_exists = conn.execute(
            """
            SELECT 1
            FROM sqlite_master
            WHERE type = 'table' AND name = 'students'
            """
        ).fetchone()

        if table_exists is None:
            return

        unique_indexes = _unique_index_columns(conn, "students")

        has_class_unique = ["class_id", "admission_no"] in unique_indexes
        has_global_unique = ["admission_no"] in unique_indexes

        # Already migrated: composite unique exists and no global unique.
        if has_class_unique and not has_global_unique:
            return

        supported_indexes = [
            ["admission_no"],
            ["class_id", "admission_no"],
        ]

        unsupported_indexes = [
            columns
            for columns in unique_indexes
            if columns not in supported_indexes
        ]

        if unsupported_indexes:
            raise RuntimeError(
                "Student table migration stopped because unexpected "
                f"UNIQUE indexes were found: {unsupported_indexes}. "
                "No data was changed."
            )

        table_columns = [
            row[1]
            for row in conn.execute('PRAGMA table_info("students")')
        ]

        missing = [
            column
            for column in STUDENT_COLUMNS
            if column not in table_columns
        ]

        unexpected = [
            column
            for column in table_columns
            if column not in STUDENT_COLUMNS
        ]

        if missing or unexpected:
            raise RuntimeError(
                "Student table migration stopped because the table "
                "structure is unexpected. "
                f"Missing: {missing or 'none'}; "
                f"unexpected: {unexpected or 'none'}."
            )

        duplicates = conn.execute(
            """
            SELECT class_id, admission_no, COUNT(*)
            FROM students
            GROUP BY class_id, admission_no
            HAVING COUNT(*) > 1
            """
        ).fetchall()

        if duplicates:
            details = ", ".join(
                f"class {row[0]} / roll {row[1]} ({row[2]} records)"
                for row in duplicates
            )
            raise RuntimeError(
                "Cannot migrate student roll numbers because duplicates "
                f"already exist within a class: {details}. Resolve these "
                "duplicates and run the app again."
            )

        _backup_before_migration()

        # Foreign keys must be disabled before the table swap.
        conn.execute("PRAGMA foreign_keys = OFF")

        try:

            conn.execute("BEGIN IMMEDIATE")

            conn.execute(
                "DROP TABLE IF EXISTS students_migrating"
            )

            conn.execute("""
                CREATE TABLE students_migrating (

                    id INTEGER PRIMARY KEY AUTOINCREMENT,

                    admission_no TEXT NOT NULL,

                    student_name TEXT NOT NULL,

                    dob TEXT,

                    gender TEXT,

                    class_id INTEGER NOT NULL,

                    section TEXT DEFAULT '',

                    parent_name TEXT,

                    phone TEXT,

                    email TEXT,

                    address TEXT,

                    FOREIGN KEY (class_id)
                        REFERENCES classes(id),

                    UNIQUE(class_id, admission_no)
                )
            """)

            conn.execute("""
                INSERT INTO students_migrating (
                    id,
                    admission_no,
                    student_name,
                    dob,
                    gender,
                    class_id,
                    section,
                    parent_name,
                    phone,
                    email,
                    address
                )
                SELECT
                    id,
                    admission_no,
                    student_name,
                    dob,
                    gender,
                    class_id,
                    section,
                    parent_name,
                    phone,
                    email,
                    address
                FROM students
            """)

            old_count = conn.execute(
                "SELECT COUNT(*) FROM students"
            ).fetchone()[0]

            new_count = conn.execute(
                "SELECT COUNT(*) FROM students_migrating"
            ).fetchone()[0]

            if old_count != new_count:
                raise RuntimeError(
                    "Student migration row count mismatch: "
                    f"{old_count} source rows, {new_count} copied rows."
                )

            # Replace the old table, keeping copied IDs intact.
            conn.execute("DROP TABLE students")

            conn.execute("""
                ALTER TABLE students_migrating
                RENAME TO students
            """)

            violations = conn.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            if violations:
                raise RuntimeError(
                    "Student migration stopped because foreign key "
                    f"violations were found: {violations}"
                )

            conn.commit()

        except Exception:

            conn.rollback()

            raise

        finally:

            conn.execute("PRAGMA foreign_keys = ON")

    finally:

        conn.close()


# ==================================================
# CREATE TABLES
# ==================================================

def create_tables():

    conn = get_connection()

    try:

        cursor = conn.cursor()

        # ------------------------------------------
        # TEACHER LOGIN TABLE
        # ------------------------------------------

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                username TEXT UNIQUE NOT NULL,

                password_hash TEXT NOT NULL,

                role TEXT DEFAULT 'teacher'
            )
        """)

        # ------------------------------------------
        # CLASSES TABLE
        # ------------------------------------------

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS classes (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                class_name TEXT UNIQUE NOT NULL
            )
        """)

        # ------------------------------------------
        # STUDENTS TABLE
        # ------------------------------------------

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS students (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                admission_no TEXT NOT NULL,

                student_name TEXT NOT NULL,

                dob TEXT,

                gender TEXT,

                class_id INTEGER NOT NULL,

                section TEXT DEFAULT '',

                parent_name TEXT,

                phone TEXT,

                email TEXT,

                address TEXT,

                FOREIGN KEY (class_id)
                    REFERENCES classes(id),

                UNIQUE(class_id, admission_no)
            )
        """)

        # ------------------------------------------
        # SUBJECTS TABLE
        # ------------------------------------------

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS subjects (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                class_id INTEGER NOT NULL,

                subject_name TEXT NOT NULL,

                max_marks INTEGER DEFAULT 100,

                FOREIGN KEY (class_id)
                    REFERENCES classes(id),

                UNIQUE(class_id, subject_name)
            )
        """)

        # ------------------------------------------
        # MARKS TABLE
        # ------------------------------------------

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS marks (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                student_id INTEGER NOT NULL,

                subject_id INTEGER NOT NULL,

                exam_name TEXT NOT NULL,

                academic_year TEXT NOT NULL,

                marks_obtained REAL NOT NULL,

                FOREIGN KEY (student_id)
                    REFERENCES students(id)
                    ON DELETE CASCADE,

                FOREIGN KEY (subject_id)
                    REFERENCES subjects(id),

                UNIQUE(
                    student_id,
                    subject_id,
                    exam_name,
                    academic_year
                )
            )
        """)

        # ------------------------------------------
        # INSERT CLASSES 1 TO 10
        # ------------------------------------------

        for number in range(1, 11):

            cursor.execute("""
                INSERT OR IGNORE INTO classes (class_name)
                VALUES (?)
            """, (f"Class {number}",))

        conn.commit()

        # ------------------------------------------
        # CLASS-WISE SUBJECTS
        # ------------------------------------------

        subject_structure = {

            1: [
                "Kannada",
                "English",
                "Mathematics",
                "EVS"
            ],

            2: [
                "Kannada",
                "English",
                "Mathematics",
                "EVS"
            ],

            3: [
                "Kannada",
                "English",
                "Hindi",
                "Mathematics",
                "EVS"
            ],

            4: [
                "Kannada",
                "English",
                "Hindi",
                "Mathematics",
                "EVS"
            ],

            5: [
                "Kannada",
                "English",
                "Hindi",
                "Mathematics",
                "EVS"
            ],

            6: [
                "Kannada",
                "English",
                "Hindi",
                "Mathematics",
                "Science",
                "Social Science"
            ],

            7: [
                "Kannada",
                "English",
                "Hindi",
                "Mathematics",
                "Science",
                "Social Science"
            ],

            8: [
                "Kannada",
                "English",
                "Hindi",
                "Mathematics",
                "Science",
                "Social Science"
            ],

            9: [
                "Kannada",
                "English",
                "Hindi",
                "Mathematics",
                "Science",
                "Social Science"
            ],

            10: [
                "Kannada",
                "English",
                "Hindi",
                "Mathematics",
                "Science",
                "Social Science"
            ]
        }

        for class_number, subjects in subject_structure.items():

            row = cursor.execute("""
                SELECT id
                FROM classes
                WHERE class_name = ?
            """, (f"Class {class_number}",)).fetchone()

            if row is None:
                continue

            class_id = row["id"]

            for subject in subjects:

                cursor.execute("""
                    INSERT OR IGNORE INTO subjects (
                        class_id,
                        subject_name,
                        max_marks
                    )
                    VALUES (?, ?, 100)
                """, (class_id, subject))

        conn.commit()

    finally:

        conn.close()

    # ------------------------------------------
    # MIGRATE OLD STUDENT TABLE IF NECESSARY
    # ------------------------------------------

    migrate_student_roll_numbers()

    # ------------------------------------------
    # CREATE INDEXES AFTER MIGRATION
    # ------------------------------------------

    conn = get_connection()

    try:

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_students_class
            ON students(class_id)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_students_section
            ON students(section)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_marks_student
            ON marks(student_id)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_marks_exam
            ON marks(exam_name, academic_year)
        """)

        violations = conn.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise RuntimeError(
                "Database foreign key check failed. No records were changed."
            )

        conn.commit()

    finally:

        conn.close()


# ==================================================
# CLASS HELPERS
# ==================================================

def get_classes():

    conn = get_connection()

    try:

        return conn.execute("""
            SELECT id, class_name
            FROM classes
            ORDER BY id
        """).fetchall()

    finally:

        conn.close()


def get_class_by_id(class_id):

    conn = get_connection()

    try:

        return conn.execute("""
            SELECT id, class_name
            FROM classes
            WHERE id = ?
        """, (class_id,)).fetchone()

    finally:

        conn.close()


def get_class_options():

    return {
        row["class_name"]: row["id"]
        for row in get_classes()
    }


# ==================================================
# SUBJECT HELPERS
# ==================================================

def get_subjects(class_id):

    conn = get_connection()

    try:

        return conn.execute("""
            SELECT
                id,
                class_id,
                subject_name,
                max_marks
            FROM subjects
            WHERE class_id = ?
            ORDER BY id
        """, (class_id,)).fetchall()

    finally:

        conn.close()


def get_subject_by_id(subject_id):

    conn = get_connection()

    try:

        return conn.execute("""
            SELECT
                id,
                class_id,
                subject_name,
                max_marks
            FROM subjects
            WHERE id = ?
        """, (subject_id,)).fetchone()

    finally:

        conn.close()


# ==================================================
# RUN DATABASE SETUP
# ==================================================

if __name__ == "__main__":

    create_tables()

    print("Student Hub database is ready.")

    print(f"Database location: {DB_PATH}")
