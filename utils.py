"""
utils.py
========
Small, dependency-light helpers shared across the application: age and grade
calculation, academic-year defaults and input validation.
"""

from __future__ import annotations

import re
from datetime import date, datetime

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Ordered highest -> lowest. Used for report cards and charts.
GRADE_BANDS = [
    ("A+", 90.0),
    ("A", 80.0),
    ("B+", 70.0),
    ("B", 60.0),
    ("C", 50.0),
    ("D", 40.0),
    ("F", 0.0),
]

GRADE_ORDER = [name for name, _ in GRADE_BANDS]


# ---------------------------------------------------------------------------
# Dates
# ---------------------------------------------------------------------------

def calculate_age(dob):
    """Return age in completed years for a date or ISO date string."""
    if dob is None or dob == "":
        return None

    if isinstance(dob, str):
        try:
            dob = date.fromisoformat(dob)
        except ValueError:
            return None

    if not isinstance(dob, date):
        return None

    today = date.today()
    age = today.year - dob.year
    if (today.month, today.day) < (dob.month, dob.day):
        age -= 1
    return max(age, 0)


def format_date(value):
    if value is None or value == "":
        return "—"
    if isinstance(value, str):
        try:
            value = date.fromisoformat(value)
        except ValueError:
            return value
    if isinstance(value, (date, datetime)):
        return value.strftime("%d %b %Y")
    return str(value)


def current_academic_year(today: date | None = None) -> str:
    """Indian academic year (June -> April) in 2026-27 format."""
    today = today or date.today()
    start_year = today.year if today.month >= 6 else today.year - 1
    return f"{start_year}-{str(start_year + 1)[-2:]}"


def academic_year_options(extra_years=None) -> list[str]:
    current = current_academic_year()
    start = int(current.split("-")[0])
    years = [f"{year}-{str(year + 1)[-2:]}" for year in range(start, start - 4, -1)]
    for year in extra_years or []:
        if year and year not in years:
            years.append(year)
    return years


# ---------------------------------------------------------------------------
# Grades
# ---------------------------------------------------------------------------

def grade_for(percentage) -> str:
    """Grade for a percentage, or '—' when no assessment exists."""
    if percentage is None:
        return "—"
    try:
        value = float(percentage)
    except (TypeError, ValueError):
        return "—"

    for grade, minimum in GRADE_BANDS:
        if value >= minimum:
            return grade
    return "F"


def grade_css_class(grade: str) -> str:
    return {
        "A+": "grade-a-plus",
        "A": "grade-a",
        "B+": "grade-b-plus",
        "B": "grade-b",
        "C": "grade-c",
        "D": "grade-d",
        "F": "grade-f",
    }.get(grade, "grade-none")


def grade_distribution(percentages) -> list[dict]:
    """Count grades from an iterable of percentages."""
    counts = {grade: 0 for grade in GRADE_ORDER}
    for percentage in percentages:
        if percentage is None:
            continue
        counts[grade_for(percentage)] += 1
    return [
        {"grade": grade, "students": counts[grade]}
        for grade in GRADE_ORDER
        if counts[grade] > 0
    ]


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def valid_email(email: str) -> bool:
    return bool(EMAIL_PATTERN.match(email.strip()))


def validate_phone(phone: str) -> tuple[bool, str]:
    """Phone is optional; when supplied it must be exactly 10 digits."""
    phone = (phone or "").strip()
    if not phone:
        return True, ""
    if not phone.isdigit():
        return False, "Contact number must contain digits only."
    if len(phone) != 10:
        return False, "Please enter a 10-digit contact number."
    return True, ""


def validate_person_name(name: str, label: str = "Student name") -> tuple[bool, str]:
    name = (name or "").strip()
    if not name:
        return False, f"{label} is required."
    if len(name) < 2:
        return False, f"{label} must be at least 2 characters."
    return True, ""


def safe_percentage(obtained, maximum):
    if obtained is None or maximum is None:
        return None
    try:
        maximum = float(maximum)
        if maximum <= 0:
            return None
        return round(float(obtained) * 100.0 / maximum, 2)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def rank_rows(rows, key="percentage"):
    """Assign competition ranks (1, 2, 2, 4 ...) to already sorted rows."""
    previous = object()
    rank = 0
    for index, row in enumerate(rows, start=1):
        value = row.get(key)
        if value != previous:
            rank = index
            previous = value
        row["rank"] = rank
    return rows
