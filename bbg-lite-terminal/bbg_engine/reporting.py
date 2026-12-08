"""Institutional-style PDF report helpers."""
from __future__ import annotations
from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

def executive_pdf(title: str, ticker: str, summary: str, key_points: list[str], metrics=None) -> bytes:
    buf=BytesIO()
    doc=SimpleDocTemplate(buf,pagesize=A4,rightMargin=18*mm,leftMargin=18*mm,topMargin=18*mm,bottomMargin=18*mm)
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name="BBGTitle",parent=styles["Title"],textColor=colors.HexColor("#17476b"),fontSize=20,spaceAfter=8))
    styles.add(ParagraphStyle(name="BBGBody",parent=styles["BodyText"],leading=15,spaceAfter=7))
    story=[Paragraph("BBG-LITE · INSTITUTIONAL RESEARCH",styles["Heading2"]),Paragraph(title,styles["BBGTitle"]),
           Paragraph(f"Security: {ticker or 'N/A'} · Prepared in research workspace · Human review required",styles["Italic"]),Spacer(1,8),
           Paragraph("Executive Summary",styles["Heading2"]),Paragraph((summary or "No executive summary supplied.").replace("&","&amp;").replace("<","&lt;").replace(">","&gt;").replace("\n","<br/>"),styles["BBGBody"])]
    if key_points:
        story.append(Paragraph("Key Findings",styles["Heading2"]))
        for point in key_points: story.append(Paragraph("• "+str(point).replace("&","&amp;").replace("<","&lt;").replace(">","&gt;"),styles["BBGBody"]))
    if metrics:
        story.append(Paragraph("Selected Metrics",styles["Heading2"]))
        data=[["Metric","Value"]]+[[str(k),str(v)] for k,v in metrics.items()]
        table=Table(data,hAlign="LEFT",colWidths=[70*mm,90*mm])
        table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#123b60")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),0.35,colors.HexColor("#b7cbd8")),("PADDING",(0,0),(-1,-1),6)]))
        story.append(table)
    story += [Spacer(1,12),Paragraph("Methodology & Governance",styles["Heading2"]),
              Paragraph("This report is decision-support material. Data classification, source provenance, valuation assumptions and model limitations must be independently reviewed. It is not investment advice and does not authorize trade execution.",styles["BBGBody"])]
    doc.build(story)
    return buf.getvalue()
