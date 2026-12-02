"""Render a question paper (and optional answer key) to PDF with ReportLab."""
from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from xml.sax.saxutils import escape


def question_paper_pdf(paper, with_answer_key=False):
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=paper.title)
    styles = getSampleStyleSheet()
    h = ParagraphStyle("h", parent=styles["Title"], fontSize=16)
    sub = ParagraphStyle("sub", parent=styles["Normal"], alignment=1, spaceAfter=6)
    sec = ParagraphStyle("sec", parent=styles["Heading2"], fontSize=12, spaceBefore=10)
    q = ParagraphStyle("q", parent=styles["Normal"], fontSize=10.5, leading=14, spaceBefore=6)
    opt = ParagraphStyle("opt", parent=q, leftIndent=14, spaceBefore=1)
    ans = ParagraphStyle("ans", parent=q, leftIndent=14, textColor="#1f5f3a", spaceBefore=2)

    story = [
        Paragraph(escape(paper.title), h),
        Paragraph(f"{escape(paper.subject.code)} &middot; {escape(paper.subject.name)}", sub),
        Paragraph(f"Maximum marks: {paper.total_marks}", sub),
    ]
    if with_answer_key:
        story.append(Paragraph("<b>ANSWER KEY</b>", sub))
    story.append(Spacer(1, 6))

    n = 0
    for section in (paper.content or {}).get("sections", []):
        story.append(Paragraph(escape(section.get("title", "")), sec))
        for question in section.get("questions", []):
            n += 1
            marks = question.get("marks", "")
            story.append(Paragraph(f"<b>Q{n}.</b> {escape(str(question.get('text', '')))} <i>[{marks}]</i>", q))
            for i, o in enumerate(question.get("options") or []):
                story.append(Paragraph(f"({chr(97 + i)}) {escape(str(o))}", opt))
            if with_answer_key and question.get("answer"):
                story.append(Paragraph(f"<b>Answer:</b> {escape(str(question['answer']))}", ans))
    doc.build(story)
    return buf.getvalue()
