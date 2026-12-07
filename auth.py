"""
auth.py
=======
Teacher-only authentication and first-run teacher provisioning.

Password storage uses PBKDF2-HMAC-SHA256 with a unique random salt per
account, so existing teacher passwords remain valid. A teacher account can
be created once from Streamlit Secrets; existing accounts are never changed
during application startup.
"""

from __future__ import annotations

import hashlib
import secrets
import sqlite3

import streamlit as st

from database import get_connection
from utils import valid_email

PBKDF2_ITERATIONS = 600_000
MIN_PASSWORD_LENGTH = 8

_SECRET_SECTIONS = ("teacher", "auth")
_EMAIL_KEYS = ("TEACHER_EMAIL", "teacher_email", "EMAIL", "email")
_PASSWORD_KEYS = ("TEACHER_PASSWORD", "teacher_password", "PASSWORD", "password")


# ---------------------------------------------------------------------------
# PASSWORD HASHING
# ---------------------------------------------------------------------------

def hash_password(password: str) -> str:
    """Return a salted PBKDF2-HMAC-SHA256 hash in 'salt$hash' format."""
    salt = secrets.token_hex(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    ).hex()
    return f"{salt}${password_hash}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Compare a password with a stored hash without leaking timing data."""
    try:
        salt, original_hash = str(stored_hash).split("$", 1)
        new_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            PBKDF2_ITERATIONS,
        ).hex()
        return secrets.compare_digest(new_hash, original_hash)
    except (ValueError, AttributeError, TypeError):
        return False


# ---------------------------------------------------------------------------
# TEACHER ACCOUNTS
# ---------------------------------------------------------------------------

def create_teacher(email: str, password: str) -> tuple[bool, str]:
    """Create one teacher account. Duplicate emails are rejected."""
    email = (email or "").strip().lower()

    if not valid_email(email):
        return False, "Enter a valid email address."

    if len(password or "") < MIN_PASSWORD_LENGTH:
        return False, (
            f"Password must contain at least {MIN_PASSWORD_LENGTH} characters."
        )

    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT 1 FROM users WHERE LOWER(username) = ?",
            (email,),
        ).fetchone()

        if existing:
            return False, "This email is already registered."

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
    """Authenticate a teacher only. Email is normalised before lookup."""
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
    """Return a teacher only when the id is present and the role is teacher."""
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
    """True when at least one teacher account exists."""
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT 1 FROM users WHERE role = 'teacher' LIMIT 1"
        ).fetchone() is not None
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# FIRST-RUN PROVISIONING FROM STREAMLIT SECRETS
# ---------------------------------------------------------------------------

def _secrets_mapping():
    """Return parsed st.secrets, or an empty mapping when no file is present."""
    try:
        mapping = st.secrets
        # Force Streamlit to parse the file now: without this, a missing
        # secrets.toml raises on the first key lookup instead of here.
        mapping.to_dict()
        return mapping
    except Exception:
        return {}


def _secret_value(keys: tuple[str, ...], *, strip: bool = True) -> str | None:
    """Look up a secret in top-level keys or a [teacher]/[auth] section."""
    mapping = _secrets_mapping()

    def read(source, candidates):
        for key in candidates:
            try:
                if key in source:
                    value = source[key]
                    if value is None:
                        return None
                    text = str(value)
                    return text.strip() if strip else text
            except Exception:
                continue
        return None

    found = read(mapping, keys)
    if found:
        return found

    for section_name in _SECRET_SECTIONS:
        try:
            section = mapping[section_name]
        except Exception:
            continue
        found = read(section, keys)
        if found:
            return found

    return None


def _bootstrap_credentials() -> tuple[str, str] | None:
    """Return valid Secrets credentials, or None when setup is incomplete."""
    email = _secret_value(_EMAIL_KEYS)
    password = _secret_value(_PASSWORD_KEYS, strip=False)

    if not email or not password or not password.strip():
        return None

    email = email.strip().lower()
    if not valid_email(email) or len(password) < MIN_PASSWORD_LENGTH:
        return None

    return email, password


def ensure_initial_teacher() -> bool:
    """
    Create the configured teacher once, without ever changing an existing one.

    Safe to call on every Streamlit rerun: the UNIQUE constraint on users.username
    prevents duplicates even if two sessions start at the same time. Missing or
    invalid Secrets are ignored, and no credential is written to logs.
    """
    credentials = _bootstrap_credentials()
    if credentials is None:
        return False

    email, password = credentials

    conn = get_connection()
    try:
        exists = conn.execute(
            """
            SELECT 1
            FROM users
            WHERE LOWER(username) = ? AND role = 'teacher'
            """,
            (email,),
        ).fetchone()
    finally:
        conn.close()

    if exists:
        return False

    created, _ = create_teacher(email, password)
    return created
