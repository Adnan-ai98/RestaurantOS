"""PDF export for tabular reports using ReportLab (no Django dependency, so it is unit-testable)."""
from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer


def render_table_pdf(title, headers, rows, subtitle="", right_align_from=1):
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4) if len(headers) > 6 else A4, title=title,
                            leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=28)
    st = getSampleStyleSheet()
    story = [Paragraph(title, st["Title"])]
    if subtitle:
        story += [Paragraph(subtitle, st["Normal"]), Spacer(1, 8)]
    data = [list(map(str, headers))] + [[str(c) for c in r] for r in rows]
    t = Table(data, repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1b1e26")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
             ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 8),
             ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f4f6")]),
             ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d0d3d9")), ("ALIGN", (right_align_from, 1), (-1, -1), "RIGHT")]
    t.setStyle(TableStyle(style))
    story.append(t)
    doc.build(story)
    return buf.getvalue()
