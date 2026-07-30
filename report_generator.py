from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

PAGE_SIZE = landscape(letter)
BRAND_BLUE = colors.HexColor("#1F4E78")
LIGHT_BLUE = colors.HexColor("#DCEAF7")
DARK_TEXT = colors.HexColor("#1F2937")
MUTED_TEXT = colors.HexColor("#5B6472")
LIGHT_GRAY = colors.HexColor("#F3F4F6")
GREEN = colors.HexColor("#2E7D32")
ORANGE = colors.HexColor("#C76A00")
RED = colors.HexColor("#B3261E")


def money(value: float | int) -> str:
    return f"${float(value):,.2f}"


def _page_header_footer(canvas: Any, doc: Any) -> None:
    width, height = PAGE_SIZE
    canvas.saveState()
    canvas.setStrokeColor(BRAND_BLUE)
    canvas.setLineWidth(1.5)
    canvas.line(0.45 * inch, height - 0.42 * inch, width - 0.45 * inch, height - 0.42 * inch)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED_TEXT)
    canvas.drawString(0.45 * inch, 0.3 * inch, "FlyRank - SQL-backed PDF report")
    canvas.drawRightString(width - 0.45 * inch, 0.3 * inch, f"Page {doc.page}")
    canvas.restoreState()


def _summary_cards(summary: dict[str, Any], styles: Any) -> Table:
    cards = [
        ("Orders", f"{int(summary.get('order_count', 0)):,}"),
        ("Total revenue", money(summary.get("total_revenue", 0))),
        ("Average order", money(summary.get("average_order_value", 0))),
        ("Completed", f"{int(summary.get('completed_count', 0)):,}"),
    ]
    cells = []
    for label, value in cards:
        cells.append(
            Paragraph(
                f"<font size='8' color='#5B6472'>{label.upper()}</font><br/>"
                f"<font size='16' color='#1F4E78'><b>{value}</b></font>",
                styles["card"],
            )
        )
    table = Table([cells], colWidths=[2.35 * inch] * 4, rowHeights=[0.72 * inch])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), LIGHT_GRAY),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.white),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    return table


def _category_chart(categories: list[dict[str, Any]]) -> Drawing:
    width = 690
    height = 145
    drawing = Drawing(width, height)
    values = [float(row.get("revenue", 0)) for row in categories]
    maximum = max(values, default=1.0)
    bar_area_width = width - 190
    bar_height = 24
    y = height - 32

    drawing.add(String(0, height - 12, "Revenue by category", fontName="Helvetica-Bold", fontSize=11, fillColor=DARK_TEXT))
    for row, value in zip(categories, values):
        category = str(row.get("category", "Unknown"))
        drawing.add(String(0, y + 5, category, fontName="Helvetica", fontSize=9, fillColor=DARK_TEXT))
        drawing.add(Rect(105, y, bar_area_width, bar_height, fillColor=LIGHT_GRAY, strokeColor=None))
        filled = 0 if maximum == 0 else bar_area_width * value / maximum
        drawing.add(Rect(105, y, filled, bar_height, fillColor=BRAND_BLUE, strokeColor=None))
        drawing.add(String(115 + filled, y + 5, money(value), fontName="Helvetica-Bold", fontSize=8, fillColor=DARK_TEXT))
        y -= 36
    return drawing


def _category_table(categories: list[dict[str, Any]]) -> Table:
    rows = [["Category", "Orders", "Revenue", "Average order"]]
    rows.extend(
        [
            str(row.get("category", "")),
            str(int(row.get("order_count", 0))),
            money(row.get("revenue", 0)),
            money(row.get("average_order_value", 0)),
        ]
        for row in categories
    )
    table = Table(rows, colWidths=[2.3 * inch, 1.2 * inch, 1.8 * inch, 1.8 * inch], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), BRAND_BLUE),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D1D5DB")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_GRAY]),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def _orders_table(orders: list[dict[str, Any]]) -> Table:
    rows = [["ID", "Date", "Customer", "Category", "Status", "Amount"]]
    rows.extend(
        [
            str(row.get("id", "")),
            str(row.get("order_date", "")),
            str(row.get("customer_name", "")),
            str(row.get("category", "")),
            str(row.get("status", "")).title(),
            money(row.get("amount", 0)),
        ]
        for row in orders
    )
    table = Table(
        rows,
        colWidths=[0.5 * inch, 1.0 * inch, 2.45 * inch, 1.25 * inch, 1.2 * inch, 1.15 * inch],
        repeatRows=1,
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), BRAND_BLUE),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("ALIGN", (0, 1), (1, -1), "CENTER"),
                ("ALIGN", (-1, 1), (-1, -1), "RIGHT"),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D1D5DB")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_GRAY]),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def generate_report_pdf(
    *,
    output_path: str | Path,
    title: str,
    report_id: str,
    start_date: str | None,
    end_date: str | None,
    data: dict[str, Any],
) -> Path:
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="ReportTitle",
            parent=styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=22,
            leading=26,
            textColor=BRAND_BLUE,
            alignment=TA_LEFT,
            spaceAfter=8,
        )
    )
    styles.add(
        ParagraphStyle(
            name="Meta",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=12,
            textColor=MUTED_TEXT,
        )
    )
    styles.add(
        ParagraphStyle(
            name="Section",
            parent=styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=13,
            leading=16,
            textColor=DARK_TEXT,
            spaceBefore=8,
            spaceAfter=7,
        )
    )
    styles.add(
        ParagraphStyle(
            name="card",
            parent=styles["Normal"],
            alignment=TA_CENTER,
            leading=19,
        )
    )

    doc = SimpleDocTemplate(
        str(destination),
        pagesize=PAGE_SIZE,
        rightMargin=0.45 * inch,
        leftMargin=0.45 * inch,
        topMargin=0.58 * inch,
        bottomMargin=0.52 * inch,
        title=title,
        author="FlyRank Backend AI Engineering",
        subject="SQL-backed background PDF report",
    )

    period = "All available data"
    if start_date or end_date:
        period = f"{start_date or 'earliest'} through {end_date or 'latest'}"
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    story: list[Any] = [
        Paragraph(title, styles["ReportTitle"]),
        Paragraph(
            f"Report ID: {report_id}<br/>Reporting period: {period}<br/>Generated: {generated_at}",
            styles["Meta"],
        ),
        Spacer(1, 0.16 * inch),
        _summary_cards(data.get("summary", {}), styles),
        Spacer(1, 0.15 * inch),
        KeepTogether(
            [
                Paragraph("Performance overview", styles["Section"]),
                _category_chart(data.get("categories", [])),
            ]
        ),
        Spacer(1, 0.05 * inch),
        Paragraph("Category breakdown", styles["Section"]),
        _category_table(data.get("categories", [])),
        PageBreak(),
        Paragraph("Order detail", styles["Section"]),
        Paragraph(
            "The rows below are queried from PostgreSQL when the worker executes the report job.",
            styles["Meta"],
        ),
        Spacer(1, 0.1 * inch),
        _orders_table(data.get("orders", [])),
    ]

    doc.build(story, onFirstPage=_page_header_footer, onLaterPages=_page_header_footer)
    return destination
