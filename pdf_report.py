"""
pdf_report.py
=============
Individual report card and overall academic report PDFs built with ReportLab.

The generator only reads existing records. Student details come from the
``students`` / ``classes`` tables, exam marks come from
``academic_operations.get_student_report`` and consolidated marks come from
``academic_operations.get_student_overall_report``. Nothing is invented or
written back to the database.
"""

from __future__ import annotations

from datetime import date
from io import BytesIO
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from academic_operations import get_student_overall_report, get_student_report
from database import BASE_DIR
from student_operations import get_student
from utils import calculate_age, format_date


# The project does not store a separate school name, so the existing product
# name is used instead of inventing one. Change these two constants if the
# report should carry a different school name.
SCHOOL_NAME = "STUDENT HUB"
SCHOOL_SUBTITLE = "School Management System"
REPORT_TITLE = "STUDENT REPORT CARD"
OVERALL_REPORT_TITLE = "OVERALL ACADEMIC REPORT"

LOGO_PATH = BASE_DIR / "static" / "student_hub_logo.png"

PAGE_WIDTH = A4[0]
MARGIN_X = 16 * mm
MARGIN_TOP = 13 * mm
MARGIN_BOTTOM = 18 * mm
CONTENT_WIDTH = PAGE_WIDTH - (2 * MARGIN_X)

# Brand palette shared with the application.
PURPLE_DARK = colors.HexColor("#3F1D6B")
PURPLE = colors.HexColor("#6D3FC0")
PURPLE_LIGHT = colors.HexColor("#F3EDFB")
PURPLE_PALE = colors.HexColor("#E7DBF8")
PURPLE_BORDER = colors.HexColor("#D8C8EF")
INK = colors.HexColor("#2C2140")
MUTED = colors.HexColor("#6F657D")
WHITE = colors.white
PASS_COLOR = "#1F7A5C"
FAIL_COLOR = "#B23A48"


def _number(value) -> str:
    """Format a mark without trailing ``.0`` while keeping decimals."""
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return escape(str(value))
    if number.is_integer():
        return str(int(number))
    return f"{number:.2f}".rstrip("0").rstrip(".")


def _text(value) -> str:
    value = "" if value is None else str(value).strip()
    return escape(value) if value else "—"


def _styles() -> dict:
    base = getSampleStyleSheet()
    return {
        "school": ParagraphStyle(
            "School",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=23,
            textColor=PURPLE_DARK,
        ),
        "school_sub": ParagraphStyle(
            "SchoolSub",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=10,
            textColor=MUTED,
        ),
        "report_meta": ParagraphStyle(
            "ReportMeta",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=7.5,
            leading=10,
            textColor=MUTED,
            alignment=TA_RIGHT,
        ),
        "section": ParagraphStyle(
            "Section",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=10,
            textColor=PURPLE_DARK,
        ),
        "label": ParagraphStyle(
            "Label",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=7,
            leading=9,
            textColor=PURPLE_DARK,
        ),
        "value": ParagraphStyle(
            "Value",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=11.5,
            textColor=INK,
        ),
        "table_head": ParagraphStyle(
            "TableHead",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=WHITE,
            alignment=TA_CENTER,
        ),
        "table_head_left": ParagraphStyle(
            "TableHeadLeft",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=WHITE,
        ),
        "table_body": ParagraphStyle(
            "TableBody",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.8,
            leading=11,
            textColor=INK,
        ),
        "summary": ParagraphStyle(
            "Summary",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=12.5,
            leading=14.5,
            textColor=PURPLE_DARK,
            alignment=TA_CENTER,
        ),
        "remarks": ParagraphStyle(
            "Remarks",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=13,
            textColor=INK,
        ),
        "remarks_empty": ParagraphStyle(
            "RemarksEmpty",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=8.5,
            leading=12,
            textColor=MUTED,
        ),
        "signature": ParagraphStyle(
            "Signature",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=10,
            textColor=MUTED,
            alignment=TA_CENTER,
        ),
    }


def _section_bar(title: str, styles: dict) -> Table:
    bar = Table(
        [[Paragraph(escape(title.upper()), styles["section"])]],
        colWidths=[CONTENT_WIDTH],
    )
    bar.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), PURPLE_LIGHT),
                ("LINEBEFORE", (0, 0), (0, -1), 2.4, PURPLE),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    return bar


def _header(
    styles: dict,
    academy_year: str,
    generated: date,
    title: str = REPORT_TITLE,
) -> Table:
    if LOGO_PATH.exists():
        # Embed a small copy of the logo so the PDF stays easy to share.
        with PILImage.open(LOGO_PATH) as source:
            source.thumbnail((360, 360), PILImage.LANCZOS)
            logo_buffer = BytesIO()
            source.save(logo_buffer, format="PNG", optimize=True)
        logo_buffer.seek(0)
        logo = Image(logo_buffer)
        aspect = logo.imageWidth / logo.imageHeight
        logo.drawHeight = 17 * mm
        logo.drawWidth = logo.drawHeight * aspect
        logo.hAlign = "LEFT"
        logo.vAlign = "MIDDLE"
    else:
        logo = Paragraph(
            "<b>SH</b>",
            ParagraphStyle(
                "LogoFallback",
                fontName="Helvetica-Bold",
                fontSize=18,
                textColor=PURPLE,
                alignment=TA_CENTER,
            ),
        )

    identity = [
        Paragraph(SCHOOL_NAME, styles["school"]),
        Spacer(1, 1 * mm),
        Paragraph(escape(SCHOOL_SUBTITLE), styles["school_sub"]),
    ]

    report_meta = Paragraph(
        f"{escape(title)}<br/>"
        f"Academic Year {escape(academy_year)}<br/>"
        f"Generated: {escape(format_date(generated))}",
        styles["report_meta"],
    )

    header = Table(
        [[logo, identity, report_meta]],
        colWidths=[30 * mm, 96 * mm, 52 * mm],
    )
    header.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return header


def _student_information(
    student: dict,
    exam_name: str,
    academy_year: str,
    styles: dict,
) -> Table:
    age = calculate_age(student.get("dob"))
    age_text = f"{age} years" if age is not None else "—"

    cells = [
        (
            "Student Name",
            _text(student.get("student_name")),
            "Roll Number",
            _text(student.get("roll_number")),
        ),
        (
            "Class",
            _text(student.get("class_name")),
            "Date of Birth",
            escape(format_date(student.get("dob"))),
        ),
        ("Age", age_text, "Gender", _text(student.get("gender"))),
        (
            "Parent / Guardian",
            _text(student.get("parent_name")),
            "Contact Number",
            _text(student.get("phone")),
        ),
        (
            "Examination",
            _text(exam_name),
            "Academic Year",
            _text(academy_year),
        ),
    ]

    data = []
    for label_a, value_a, label_b, value_b in cells:
        data.append(
            [
                Paragraph(escape(label_a.upper()), styles["label"]),
                Paragraph(value_a, styles["value"]),
                Paragraph(escape(label_b.upper()), styles["label"]),
                Paragraph(value_b, styles["value"]),
            ]
        )

    table = Table(data, colWidths=[31 * mm, 58 * mm, 31 * mm, 58 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), PURPLE_LIGHT),
                ("BACKGROUND", (0, 0), (0, -1), PURPLE_PALE),
                ("BACKGROUND", (2, 0), (2, -1), PURPLE_PALE),
                ("GRID", (0, 0), (-1, -1), 0.4, PURPLE_BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def _marks_table(report: dict, styles: dict) -> Table:
    data = [
        [
            Paragraph("#", styles["table_head"]),
            Paragraph("Subject", styles["table_head_left"]),
            Paragraph("Max Marks", styles["table_head"]),
            Paragraph("Marks Obtained", styles["table_head"]),
            Paragraph("Percentage", styles["table_head"]),
            Paragraph("Grade", styles["table_head"]),
        ]
    ]

    for index, row in enumerate(report["rows"], start=1):
        obtained = row.get("marks_obtained")
        percentage = row.get("percentage")
        data.append(
            [
                str(index),
                Paragraph(
                    escape(str(row.get("subject_name") or "—")),
                    styles["table_body"],
                ),
                _number(row.get("max_marks")),
                _number(obtained) if obtained is not None else "—",
                f"{percentage:.1f}%" if percentage is not None else "—",
                str(row.get("grade") or "—"),
            ]
        )

    table = Table(
        data,
        colWidths=[10 * mm, 64 * mm, 26 * mm, 30 * mm, 26 * mm, 22 * mm],
        repeatRows=1,
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), PURPLE_DARK),
                ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 1), (-1, -1), 8.8),
                ("TEXTCOLOR", (0, 1), (-1, -1), INK),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PURPLE_LIGHT]),
                ("GRID", (0, 0), (-1, -1), 0.4, PURPLE_BORDER),
                ("ALIGN", (0, 0), (0, -1), "CENTER"),
                ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                ("ALIGN", (2, 1), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 1), (-1, -1), 5),
                ("RIGHTPADDING", (0, 1), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    return table


def _summary_band(report: dict, styles: dict) -> Table:
    percentage = report.get("percentage")
    percentage_text = f"{percentage:.1f}%" if percentage is not None else "—"
    result = "PASS" if percentage is not None and percentage >= 40 else "FAIL"
    result_color = PASS_COLOR if result == "PASS" else FAIL_COLOR

    total_text = (
        f"{_number(report.get('total_obtained'))} / "
        f"{_number(report.get('total_max'))}"
    )

    label = 'size="7.5" color="#6F657D"'
    grade = escape(str(report.get("grade") or "—"))
    data = [
        [
            Paragraph(
                f"<font {label}>TOTAL MARKS</font><br/>"
                f"{escape(total_text)}",
                styles["summary"],
            ),
            Paragraph(
                f"<font {label}>PERCENTAGE</font><br/>"
                f"{escape(percentage_text)}",
                styles["summary"],
            ),
            Paragraph(
                f"<font {label}>OVERALL GRADE</font><br/>{grade}",
                styles["summary"],
            ),
            Paragraph(
                f'<font {label}>RESULT</font><br/>'
                f'<font color="{result_color}">{result}</font>',
                styles["summary"],
            ),
        ]
    ]

    table = Table(data, colWidths=[44.5 * mm] * 4)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), PURPLE_LIGHT),
                ("BOX", (0, 0), (-1, -1), 0.6, PURPLE_BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, PURPLE_BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def _remarks_box(remarks: str, styles: dict) -> Table:
    cleaned = str(remarks or "").strip()
    if cleaned:
        content = Paragraph(escape(cleaned).replace("\n", "<br/>"), styles["remarks"])
    else:
        content = Paragraph("No remarks recorded.", styles["remarks_empty"])

    table = Table([[content]], colWidths=[CONTENT_WIDTH])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), PURPLE_LIGHT),
                ("BOX", (0, 0), (-1, -1), 0.5, PURPLE_BORDER),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table


def _signatures(styles: dict) -> Table:
    table = Table(
        [
            ["", "", ""],
            [
                Paragraph("Class Teacher", styles["signature"]),
                "",
                Paragraph("Principal", styles["signature"]),
            ],
        ],
        colWidths=[78 * mm, 22 * mm, 78 * mm],
        rowHeights=[14 * mm, 6 * mm],
    )
    table.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (0, 0), 0.8, PURPLE_DARK),
                ("LINEBELOW", (2, 0), (2, 0), 0.8, PURPLE_DARK),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 1), (-1, 1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return table


def _draw_footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setStrokeColor(PURPLE_BORDER)
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN_X, 13 * mm, PAGE_WIDTH - MARGIN_X, 13 * mm)
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(
        MARGIN_X,
        9.5 * mm,
        f"Generated on {format_date(date.today())}",
    )
    canvas.drawCentredString(
        PAGE_WIDTH / 2,
        9.5 * mm,
        "Computer-generated report card",
    )
    canvas.drawRightString(
        PAGE_WIDTH - MARGIN_X,
        9.5 * mm,
        f"Page {canvas.getPageNumber()}",
    )
    canvas.restoreState()


def _overall_exam_table(report: dict, styles: dict) -> Table:
    data = [
        [
            Paragraph("#", styles["table_head"]),
            Paragraph("Examination", styles["table_head_left"]),
            Paragraph("Year", styles["table_head"]),
            Paragraph("Subj.", styles["table_head"]),
            Paragraph("Obtained", styles["table_head"]),
            Paragraph("Max", styles["table_head"]),
            Paragraph("Percent", styles["table_head"]),
            Paragraph("Grade", styles["table_head"]),
            Paragraph("Result", styles["table_head"]),
        ]
    ]

    for index, row in enumerate(report["exams"], start=1):
        percentage = row.get("percentage")
        data.append(
            [
                str(index),
                Paragraph(
                    escape(str(row.get("exam_name") or "—")),
                    styles["table_body"],
                ),
                Paragraph(
                    escape(str(row.get("academic_year") or "—")),
                    styles["table_body"],
                ),
                str(row.get("subjects_count") or 0),
                _number(row.get("total_obtained")),
                _number(row.get("total_max")),
                f"{percentage:.1f}%" if percentage is not None else "—",
                str(row.get("grade") or "—"),
                str(row.get("result") or "—"),
            ]
        )

    table = Table(
        data,
        colWidths=[
            8 * mm,
            40 * mm,
            20 * mm,
            14 * mm,
            20 * mm,
            18 * mm,
            21 * mm,
            17 * mm,
            20 * mm,
        ],
        repeatRows=1,
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), PURPLE_DARK),
                ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 1), (-1, -1), 8.3),
                ("TEXTCOLOR", (0, 1), (-1, -1), INK),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PURPLE_LIGHT]),
                ("GRID", (0, 0), (-1, -1), 0.4, PURPLE_BORDER),
                ("ALIGN", (0, 0), (0, -1), "CENTER"),
                ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                ("ALIGN", (3, 1), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 1), (-1, -1), 4),
                ("RIGHTPADDING", (0, 1), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    return table


def _overall_subject_table(report: dict, styles: dict) -> Table:
    data = [
        [
            Paragraph("#", styles["table_head"]),
            Paragraph("Subject", styles["table_head_left"]),
            Paragraph("Exams", styles["table_head"]),
            Paragraph("Obtained", styles["table_head"]),
            Paragraph("Max", styles["table_head"]),
            Paragraph("Percent", styles["table_head"]),
            Paragraph("Grade", styles["table_head"]),
        ]
    ]

    for index, row in enumerate(report["subjects"], start=1):
        percentage = row.get("percentage")
        data.append(
            [
                str(index),
                Paragraph(
                    escape(str(row.get("subject_name") or "—")),
                    styles["table_body"],
                ),
                str(row.get("exams_count") or 0),
                _number(row.get("total_obtained")),
                _number(row.get("total_max")),
                f"{percentage:.1f}%" if percentage is not None else "—",
                str(row.get("grade") or "—"),
            ]
        )

    table = Table(
        data,
        colWidths=[
            10 * mm,
            58 * mm,
            18 * mm,
            28 * mm,
            24 * mm,
            22 * mm,
            18 * mm,
        ],
        repeatRows=1,
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), PURPLE_DARK),
                ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 1), (-1, -1), 8.5),
                ("TEXTCOLOR", (0, 1), (-1, -1), INK),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PURPLE_LIGHT]),
                ("GRID", (0, 0), (-1, -1), 0.4, PURPLE_BORDER),
                ("ALIGN", (0, 0), (0, -1), "CENTER"),
                ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                ("ALIGN", (2, 1), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 1), (-1, -1), 5),
                ("RIGHTPADDING", (0, 1), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    return table


def build_student_overall_report_pdf(
    student_id: int,
    academic_year: str | None = None,
    remarks: str = "",
) -> bytes:
    """Return a consolidated A4 PDF across every recorded examination.

    ``academic_year`` limits the report to one year; ``None`` includes every
    year that has marks. Only saved records are used.
    """
    report = get_student_overall_report(int(student_id), academic_year)
    if report is None:
        raise ValueError("Student record could not be loaded.")
    if not report["has_marks"]:
        raise ValueError("No marks are recorded for this student.")

    detail = get_student(int(student_id))
    if detail is None:
        raise ValueError("Student record could not be loaded.")

    student = dict(detail)
    student.update(dict(report["student"]))
    student["roll_number"] = (
        student.get("roll_number") or student.get("admission_no")
    )

    year_label = academic_year or "All years"
    styles = _styles()
    generated = date.today()

    story = [
        _header(
            styles,
            year_label,
            generated,
            title=OVERALL_REPORT_TITLE,
        ),
        HRFlowable(
            width="100%",
            thickness=1.3,
            color=PURPLE,
            spaceBefore=3 * mm,
            spaceAfter=4 * mm,
        ),
        _section_bar("Student Information", styles),
        Spacer(1, 1.5 * mm),
        _student_information(
            student,
            "All recorded examinations",
            year_label,
            styles,
        ),
        Spacer(1, 4.5 * mm),
        _section_bar("Exam-wise Performance", styles),
        Spacer(1, 1.5 * mm),
        _overall_exam_table(report, styles),
        Spacer(1, 4.5 * mm),
        _section_bar("Subject-wise Consolidated Performance", styles),
        Spacer(1, 1.5 * mm),
        _overall_subject_table(report, styles),
        Spacer(1, 1.5 * mm),
        Paragraph(
            "Subject percentages aggregate every recorded examination for "
            "that subject.",
            styles["remarks_empty"],
        ),
        Spacer(1, 4.5 * mm),
        _section_bar("Overall Result Summary", styles),
        Spacer(1, 1.5 * mm),
        _summary_band(report, styles),
        Spacer(1, 5 * mm),
        _section_bar("Teacher Remarks", styles),
        Spacer(1, 1.5 * mm),
        _remarks_box(remarks, styles),
        Spacer(1, 8 * mm),
        _signatures(styles),
    ]

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN_X,
        rightMargin=MARGIN_X,
        topMargin=MARGIN_TOP,
        bottomMargin=MARGIN_BOTTOM,
        title=(
            "Overall Academic Report - "
            f"{student.get('student_name') or 'Student'}"
        ),
        author=SCHOOL_NAME,
        subject=f"Overall Academic Report ({year_label})",
    )
    document.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
    return buffer.getvalue()


def build_student_report_pdf(
    student_id: int,
    exam_name: str,
    academic_year: str,
    remarks: str = "",
) -> bytes:
    """Return a print-ready A4 PDF for one student's saved exam results.

    Raises ``ValueError`` when the student cannot be found or has no saved
    marks for the selected exam and academic year.
    """
    report = get_student_report(int(student_id), exam_name, academic_year)
    if report is None:
        raise ValueError("Student record could not be loaded.")
    if not report["has_marks"]:
        raise ValueError(
            "No marks are recorded for this exam and academic year."
        )

    detail = get_student(int(student_id))
    if detail is None:
        raise ValueError("Student record could not be loaded.")

    student = dict(detail)
    student.update(dict(report["student"]))
    student["roll_number"] = (
        student.get("roll_number") or student.get("admission_no")
    )

    styles = _styles()
    generated = date.today()

    story = [
        _header(styles, academic_year, generated),
        HRFlowable(
            width="100%",
            thickness=1.3,
            color=PURPLE,
            spaceBefore=3 * mm,
            spaceAfter=4 * mm,
        ),
        _section_bar("Student Information", styles),
        Spacer(1, 1.5 * mm),
        _student_information(student, exam_name, academic_year, styles),
        Spacer(1, 4.5 * mm),
        _section_bar("Subject-wise Marks", styles),
        Spacer(1, 1.5 * mm),
        _marks_table(report, styles),
    ]

    if any(row.get("marks_obtained") is None for row in report["rows"]):
        story.extend(
            [
                Spacer(1, 1.5 * mm),
                Paragraph(
                    "— indicates that no mark is recorded for the subject.",
                    styles["remarks_empty"],
                ),
            ]
        )

    story.extend(
        [
            Spacer(1, 4.5 * mm),
            _section_bar("Result Summary", styles),
            Spacer(1, 1.5 * mm),
            _summary_band(report, styles),
            Spacer(1, 5 * mm),
            _section_bar("Teacher Remarks", styles),
            Spacer(1, 1.5 * mm),
            _remarks_box(remarks, styles),
            Spacer(1, 8 * mm),
            _signatures(styles),
        ]
    )

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN_X,
        rightMargin=MARGIN_X,
        topMargin=MARGIN_TOP,
        bottomMargin=MARGIN_BOTTOM,
        title=f"Student Report Card - {student.get('student_name') or 'Student'}",
        author=SCHOOL_NAME,
        subject=f"{exam_name} ({academic_year})",
    )
    document.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
    return buffer.getvalue()
