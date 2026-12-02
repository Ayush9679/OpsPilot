
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import (
    getSampleStyleSheet,
    ParagraphStyle
)
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer
)

from .report_adapter import prepare_report


ROOT = Path(__file__).resolve().parents[3]

REPORT_DIR = ROOT / "artifacts" / "reports"


def safe_text(value: str) -> str:

    value = (
        value.replace("₹", "INR ")
        .replace("\u202f", " ")
        .replace("\u2212", "-")
    )

    try:
        value.encode("cp1252")
    except UnicodeEncodeError:
        raise ValueError(
            "Unsupported character in report text"
        ) from None

    return escape(value).replace("\n", "<br/>")


def page_footer(canvas, doc):

    canvas.saveState()

    canvas.setStrokeColor(
        colors.HexColor("#CBD5E1")
    )

    canvas.line(45, 45, A4[0] - 45, 45)

    canvas.setFont("Helvetica", 9)

    canvas.setFillColor(
        colors.HexColor("#64748B")
    )

    canvas.drawString(
        45, 30, "OpsPilot | Business Intelligence"
    )

    canvas.drawRightString(
        A4[0] - 45,
        30,
        f"Page {doc.page}"
    )

    canvas.restoreState()


def generate_pdf_report(
    title: str,
    summary: str,
    sections: list[dict[str, str]]
) -> dict:

    # Reuse existing report validation
    report = prepare_report(
        title=title,
        summary=summary,
        sections=sections
    )

    report_id = uuid4().hex

    filename = f"report_{report_id}.pdf"

    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name="OpsTitle",
        fontName="Helvetica-Bold",
        fontSize=24,
        leading=29,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=18
    ))

    styles.add(ParagraphStyle(
        name="OpsHeading",
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=18,
        textColor=colors.HexColor("#1D4ED8"),
        spaceBefore=16,
        spaceAfter=8,
        keepWithNext=True
    ))

    styles.add(ParagraphStyle(
        name="OpsBody",
        fontName="Helvetica",
        fontSize=11,
        leading=17,
        spaceAfter=10,
        textColor=colors.HexColor("#334155")
    ))

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=45,
        leftMargin=45,
        topMargin=50,
        bottomMargin=65,
        title=report["title"],
        author="OpsPilot"
    )

    story = [
        Paragraph(
            "OPSPILOT | BUSINESS REPORT",
            styles["Normal"]
        ),

        Spacer(1, 15),

        Paragraph(
            safe_text(report["title"]),
            styles["OpsTitle"]
        ),

        Paragraph(
            safe_text(report["generated_at"]),
            styles["Normal"]
        ),

        Spacer(1, 20),

        Paragraph(
            "Executive Summary",
            styles["OpsHeading"]
        ),

        Paragraph(
            safe_text(report["summary"]),
            styles["OpsBody"]
        )
    ]

    for section in report["sections"]:

        story.append(Paragraph(
            safe_text(section["heading"]),
            styles["OpsHeading"]
        ))

        story.append(Paragraph(
            safe_text(section["content"]),
            styles["OpsBody"]
        ))

    document.build(
        story,
        onFirstPage=page_footer,
        onLaterPages=page_footer
    )

    pdf_data = buffer.getvalue()

    REPORT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    output_path = REPORT_DIR / filename

    # Exclusive creation prevents overwriting
    with output_path.open("xb") as file:
        file.write(pdf_data)

    return {
        "success": True,
        "report_id": report_id,
        "filename": filename,
        "path": f"artifacts/reports/{filename}",
        "size_bytes": len(pdf_data),
        "content_type": "application/pdf",
        "status": "generated",
        "sent": False
    }
