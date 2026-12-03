"""
Student Hub — Student Management System
=======================================
Main Streamlit entry point: configuration, theme loading, teacher login,
sidebar navigation and page routing.

The login page markup and styling are intentionally preserved.
"""

from __future__ import annotations

import html

import streamlit as st

from auth import get_teacher, login_teacher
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

create_tables()


# ==========================================
# LOAD CSS
# ==========================================

CSS_FILES = [
    BASE_DIR / "static" / "style.css",   # base + login design (preserved)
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
            if st.button(
                page_name,
                key=f"sidebar_nav_{page_key}",
                type="primary" if is_selected else "secondary",
                width="stretch",
            ):
                st.session_state.selected_page = page_name
                st.rerun()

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

        left, right = st.columns(
            [1.12, 0.88],
            gap="medium",
            vertical_alignment="center",
        )

        with left:

            logo_path = BASE_DIR / "static" / "student_hub_logo.webp"
            if not logo_path.exists():
                logo_path = BASE_DIR / "static" / "student_hub_logo.png"

            if logo_path.exists():
                st.image(str(logo_path), width=190)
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

                    <div class="brand-small">
                        SCHOOL MANAGEMENT MADE SIMPLE
                    </div>

                    <h1>
                        Every student.<br>
                        Every achievement.<br>
                        All in one place.
                    </h1>

                    <p>
                        Manage student details, class information
                        and academic performance through one
                        organized school management workspace.
                    </p>

                </div>
                """
            )

            render_html(
                """
                <div class="education-scene">

                    <div class="scene-circle"></div>

                    <div class="book-stack">
                        <div class="book book-one"></div>
                        <div class="book book-two"></div>
                        <div class="book book-three"></div>
                    </div>

                    <div class="scene-laptop">

                        <div class="laptop-screen">
                            <div class="screen-title"></div>
                            <div class="screen-line"></div>
                            <div class="screen-line short"></div>
                            <div class="screen-line medium"></div>

                            <div class="screen-graph">
                                <span></span>
                                <span></span>
                                <span></span>
                                <span></span>
                                <span></span>
                            </div>
                        </div>

                        <div class="laptop-bottom"></div>
                    </div>

                    <div class="scene-cap">
                        <div class="cap-diamond"></div>
                        <div class="cap-body"></div>
                        <div class="cap-hanging"></div>
                    </div>

                    <div class="scene-star star-one"></div>
                    <div class="scene-star star-two"></div>
                    <div class="scene-star star-three"></div>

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

                    <p>
                        Access your school management workspace.
                    </p>

                </div>
                """
            )

            with st.container(key="login-card"):

                render_html(
                    """
                    <div class="login-card-heading">
                        LOGIN
                    </div>
                    """
                )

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

                        if not email.strip() or not password:
                            st.error("Please enter your email and password.")
                        else:
                            success, teacher_id = login_teacher(
                                email.strip(), password
                            )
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

                <div class="login-footer">
                    <strong>© 2026 STUDENT HUB</strong>
                    <span>School Management System</span>
                </div>
                """
            )
