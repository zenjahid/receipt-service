"""Render a receipt as a PDF.

The PDF is built from the Word file the service has just written, not from the
context a second time. The template therefore stays the only place where the
wording of a receipt lives: whatever the .docx says, the PDF says. Values are
escaped before they reach ReportLab, for the same reason the Word template is
rendered with autoescape — a donor named "A & B" must not break the document.
"""

from pathlib import Path
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.table import Table as DocxTable
from docx.text.paragraph import Paragraph as DocxParagraph
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from reportlab.platypus import Table as PdfTable
from reportlab.platypus import TableStyle

BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=14)
TITLE = ParagraphStyle(
    "title", parent=BODY, fontName="Helvetica-Bold", fontSize=17, leading=21
)
CENTER = ParagraphStyle("center", parent=BODY, alignment=TA_CENTER)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=9, leading=11)
CELL_RIGHT = ParagraphStyle("cell_right", parent=CELL, alignment=TA_RIGHT)
CELL_HEAD = ParagraphStyle("cell_head", parent=CELL, fontName="Helvetica-Bold")
CELL_TOTAL = ParagraphStyle("cell_total", parent=CELL_RIGHT, fontName="Helvetica-Bold")

COLUMN_WIDTHS = [80 * mm, 18 * mm, 36 * mm, 36 * mm]


def _table_flowable(table):
    """Lay a Word table out as a ReportLab table, header and totals in bold."""
    rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
    if not rows:
        return None
    last = len(rows) - 1
    data = []
    for index, row in enumerate(rows):
        cells = []
        for column, value in enumerate(row):
            if index == 0:
                style = CELL_HEAD
            elif index == last:
                style = CELL_TOTAL if column else CELL_HEAD
            elif column == 0:
                style = CELL
            else:
                style = CELL_RIGHT
            cells.append(Paragraph(escape(value), style))
        data.append(cells)
    flowable = PdfTable(data, colWidths=COLUMN_WIDTHS, hAlign="LEFT")
    flowable.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFEFEF")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#999999")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return flowable


def render_receipt_pdf(docx_path, pdf_path):
    """Write ``docx_path`` to ``pdf_path`` as a PDF and return the new path."""
    document = Document(str(docx_path))
    story = []
    for item in document.iter_inner_content():
        if isinstance(item, DocxParagraph):
            text = item.text.strip()
            if not text:
                story.append(Spacer(1, 5))
                continue
            if item.style.name.startswith("Heading"):
                style = TITLE
            elif item.alignment == WD_ALIGN_PARAGRAPH.CENTER:
                style = CENTER
            else:
                style = BODY
            story.append(Paragraph(escape(text), style))
        elif isinstance(item, DocxTable):
            flowable = _table_flowable(item)
            if flowable is not None:
                story.append(Spacer(1, 5))
                story.append(flowable)

    pdf_path = Path(pdf_path)
    SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Donation Receipt {pdf_path.stem}",
        author="Youth Advancement Sontek Society (YASONTEC)",
    ).build(story)
    return pdf_path
