"""
auth.py
=======
Teacher authentication.

Password storage remains PBKDF2-HMAC-SHA256 with a per-user random salt, so
existing teacher accounts continue to work unchanged.
"""

from __future__ import annotations

import hashlib
import secrets
import sqlite3

from database import get_connection
from utils import valid_email

PBKDF2_ITERATIONS = 600_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    ).hex()
    return f"{salt}${password_hash}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, original_hash = stored_hash.split("$")
        new_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            PBKDF2_ITERATIONS,
        ).hex()
        return secrets.compare_digest(new_hash, original_hash)
    except (ValueError, AttributeError, TypeError):
        return False


def create_teacher(email: str, password: str) -> tuple[bool, str]:
    email = (email or "").strip().lower()

    if not valid_email(email):
        return False, "Enter a valid email address."

    if len(password or "") < 8:
        return False, "Password must contain at least 8 characters."

    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO users (username, password_hash, role)
            VALUES (?, ?, 'teacher')
            """,
            (email, hash_password(password)),
        )
        conn.commit()
        return True, "Teacher account created successfully!"
    except sqlite3.IntegrityError:
        return False, "This email is already registered."
    finally:
        conn.close()


def login_teacher(email: str, password: str) -> tuple[bool, int | None]:
    email = (email or "").strip().lower()

    conn = get_connection()
    try:
        teacher = conn.execute(
            """
            SELECT id, username, password_hash
            FROM users
            WHERE LOWER(username) = ? AND role = 'teacher'
            """,
            (email,),
        ).fetchone()

        if teacher and verify_password(password, teacher["password_hash"]):
            return True, teacher["id"]

        return False, None
    finally:
        conn.close()


def get_teacher(teacher_id: int):
    conn = get_connection()
    try:
        return conn.execute(
            """
            SELECT id, username
            FROM users
            WHERE id = ? AND role = 'teacher'
            """,
            (teacher_id,),
        ).fetchone()
    finally:
        conn.close()


def has_teacher_account() -> bool:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT 1 FROM users WHERE role = 'teacher' LIMIT 1"
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def ensure_initial_teacher(email: str, password: str) -> None:
    email = (email or "").strip().lower()
    password = password or ""
    if not email or not password:
        return
    if has_teacher_account():
        return
    create_teacher(email, password)
