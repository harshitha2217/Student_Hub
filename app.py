"""
Student Hub — Student Management System
=======================================
Main Streamlit entry point: configuration, theme loading, teacher login,
sidebar navigation and page routing.

The signed-in shell and the sign-in experience each have a dedicated visual
treatment across static/style.css and static/app.css.
"""

from __future__ import annotations

import html
import logging
import sqlite3

import streamlit as st

from auth import (
    ensure_initial_teacher,
    get_teacher,
    has_teacher_account,
    login_teacher,
)
from database import BASE_DIR, create_tables
from academics_page import show_academics_page
from classes_page import show_classes_page
from dashboard_page import show_dashboard
from student_operations import show_student_directory
from ui import render_html


# ==========================================
# PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="Student Hub | School Management System",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

logger = logging.getLogger(__name__)


def bootstrap_database() -> dict:
    """Create tables and seed one teacher from Secrets on every app run."""
    status = {
        "db_ready": False,
        "db_error": None,
        "teacher_ready": False,
        "teacher_error": None,
    }
    try:
        create_tables()
        status["db_ready"] = True
    except Exception as exc:
        logger.exception("Database initialization failed")
        status["db_error"] = str(exc) or exc.__class__.__name__
        return status

    try:
        ensure_initial_teacher()
        status["teacher_ready"] = has_teacher_account()
    except Exception as exc:
        logger.exception("Teacher initialization failed")
        status["teacher_error"] = str(exc) or exc.__class__.__name__
    return status


bootstrap = bootstrap_database()


def _set_page(page_name: str) -> None:
    """Single source of truth for sidebar navigation (runs before rerun)."""
    st.session_state.selected_page = page_name


# ==========================================
# LOAD CSS
# ==========================================

CSS_FILES = [
    BASE_DIR / "static" / "style.css",   # shared base + sign-in design
    BASE_DIR / "static" / "app.css",     # signed-in application design system
]

for css_path in CSS_FILES:
    if css_path.exists():
        st.html(f"<style>{css_path.read_text(encoding='utf-8')}</style>")
    else:
        st.warning(f"Please create {css_path.name}")


# ==========================================
# SESSION STATE
# ==========================================

if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if "teacher_id" not in st.session_state:
    st.session_state.teacher_id = None

if "selected_page" not in st.session_state:
    st.session_state.selected_page = "Dashboard"


# ==========================================
# MAIN APPLICATION
# ==========================================

if st.session_state.logged_in:

    teacher = get_teacher(st.session_state.teacher_id)

    if not teacher:
        st.session_state.logged_in = False
        st.session_state.teacher_id = None
        st.rerun()

    teacher_email = teacher["username"]

    # ======================================
    # SIDEBAR
    # ======================================

    with st.sidebar:

        logo_path = BASE_DIR / "static" / "student_hub_logo.webp"
        if not logo_path.exists():
            logo_path = BASE_DIR / "static" / "student_hub_logo.png"

        with st.container(key="sidebar-brand"):
            logo_col, name_col = st.columns(
                [0.8, 2.2], vertical_alignment="center", gap="small"
            )

            with logo_col:
                if logo_path.exists():
                    st.image(str(logo_path), width=44)
                else:
                    render_html(
                        "<div class='sidebar-logo-fallback'>SH</div>"
                    )

            with name_col:
                render_html(
                    """
                    <div class="sidebar-brand-text">
                        <strong>STUDENT HUB</strong>
                        <span>School Management</span>
                    </div>
                    """
                )

        render_html('<div class="nav-heading">MENU</div>')

        menu_items = [
            ("Dashboard", "dashboard"),
            ("Student Directory", "students"),
            ("Classes & Subjects", "classes"),
            ("Academic Performance", "performance"),
        ]

        for page_name, page_key in menu_items:
            is_selected = st.session_state.selected_page == page_name
            st.button(
                page_name,
                key=f"sidebar_nav_{page_key}",
                type="primary" if is_selected else "secondary",
                width="stretch",
                on_click=_set_page,
                args=(page_name,),
            )

        selected_page = st.session_state.selected_page
        safe_teacher_email = html.escape(str(teacher_email))
        teacher_initial = html.escape(
            (teacher_email.split("@")[0][:1] or "T").upper()
        )

        with st.container(key="sidebar-footer"):

            render_html(
                f"""
                <div class="sidebar-profile">
                    <div class="profile-avatar">{teacher_initial}</div>
                    <div class="profile-copy">
                        <strong>Teacher</strong>
                        <span>{safe_teacher_email}</span>
                    </div>
                </div>
                """
            )

            if st.button(
                "Log out",
                width="stretch",
                key="sidebar_logout",
                type="secondary",
            ):
                st.session_state.clear()
                st.rerun()

    # ======================================
    # PAGE ROUTING
    # ======================================

    with st.container(key="page-shell"):

        if selected_page == "Dashboard":
            with st.container(key="dashboard-page"):
                show_dashboard(teacher_email)

        elif selected_page == "Student Directory":
            with st.container(key="student-directory-page"):
                show_student_directory()

        elif selected_page == "Classes & Subjects":
            with st.container(key="classes-page"):
                show_classes_page()

        elif selected_page == "Academic Performance":
            with st.container(key="academics-page"):
                show_academics_page()

        else:
            st.session_state.selected_page = "Dashboard"
            st.rerun()


# ==========================================
# LOGIN PAGE (DESIGN PRESERVED)
# ==========================================

else:

    with st.container(key="login-shell"):

        render_html(
            """
            <div class="login-lines" aria-hidden="true">
                <span class="login-line login-line-1"></span>
                <span class="login-line login-line-2"></span>
                <span class="login-line login-line-3"></span>
                <span class="login-line login-line-4"></span>
                <span class="login-line login-line-5"></span>
                <span class="login-line login-line-6"></span>
                <span class="login-orb login-orb-one"></span>
                <span class="login-orb login-orb-two"></span>
                <span class="login-orb login-orb-three"></span>
            </div>
            """
        )

        left, right = st.columns(
            [1.12, 0.88],
            gap="large",
            vertical_alignment="center",
        )

        with left:

            logo_path = BASE_DIR / "static" / "student_hub_logo.webp"
            if not logo_path.exists():
                logo_path = BASE_DIR / "static" / "student_hub_logo.png"

            if logo_path.exists():
                st.image(str(logo_path), width=180)
            else:
                render_html(
                    """
                    <div class="logo-fallback">
                        STUDENT HUB
                    </div>
                    """
                )

            render_html(
                """
                <div class="brand-heading">

                    <div class="brand-pill">
                        <span class="brand-dot"></span>
                        SCHOOL MANAGEMENT
                    </div>

                    <h1>
                        Every student.<br>
                        Every achievement.<br>
                        <span class="brand-gradient">All in one place.</span>
                    </h1>

                    <p>
                        Manage student records, class information and academic
                        performance through one calm, organised workspace built
                        for teachers.
                    </p>

                    <div class="brand-tags">
                        <span>Student records</span>
                        <span>Marks &amp; reports</span>
                        <span>Class insights</span>
                    </div>

                </div>
                """
            )



        with right:

            render_html(
                """
                <div class="login-intro">
                    <div class="login-subtitle">
                        WELCOME TO STUDENT HUB
                    </div>
                </div>
                """
            )

            if not bootstrap["db_ready"]:
                st.error(
                    "The database could not be initialized. Check the deployment "
                    "logs and try again."
                )
            else:
                if bootstrap["teacher_error"]:
                    st.warning(
                        "Teacher account initialization from Streamlit Secrets "
                        "could not be completed. If a teacher already exists, "
                        "you can still log in."
                    )
                elif not has_teacher_account():
                    st.info(
                        "No teacher account is configured yet. Add "
                        "`TEACHER_EMAIL` and `TEACHER_PASSWORD` in Streamlit "
                        "Secrets, then restart or redeploy the app."
                    )

            with st.container(key="login-card"):

                render_html('<div class="login-card-heading">LOGIN</div>')

                with st.form("teacher_login_form", clear_on_submit=False):
                    email = st.text_input(
                        "Email Address",
                        placeholder="Enter your registered email",
                        key="teacher_email",
                    )

                    password = st.text_input(
                        "Password",
                        placeholder="Enter your password",
                        type="password",
                        key="teacher_password",
                    )

                    submitted = st.form_submit_button(
                        "LOGIN",
                        width="stretch",
                    )

                    if submitted:

                        if not bootstrap["db_ready"]:
                            st.error("Login is unavailable because the database is not ready.")
                        elif not email.strip() or not password:
                            st.error("Please enter your email and password.")
                        else:
                            try:
                                success, teacher_id = login_teacher(
                                    email.strip(), password
                                )
                            except sqlite3.Error:
                                logger.exception("Teacher login failed")
                                st.error("Login could not be completed. Please try again.")
                            else:
                                if success:
                                    st.session_state.logged_in = True
                                    st.session_state.teacher_id = teacher_id
                                    st.session_state.selected_page = "Dashboard"
                                    st.rerun()
                                else:
                                    st.error("Invalid email address or password.")

            render_html(
                """
                <div class="login-security">
                    Your teacher account is protected by secure login.
                </div>

                                <div class="login-footer">&copy; 2026 STUDENT HUB</div>
                """
            )
