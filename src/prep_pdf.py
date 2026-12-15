"""Render a saved MCP sheet in memory, without invoking a model or tracing text."""
import json
from html import escape
from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer



NAVY = "#143148"
TEAL = "#08695F"


def render_pdf(sheet: bytes) -> bytes:
    data = json.loads(sheet)
    gap = data["gap"]
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=46, rightMargin=46,
                            topMargin=85, bottomMargin=55, title="SkillAlign AI | Interview preparation")
    story = []

    def frame(canvas, _doc):
        canvas.saveState()
        canvas.setFillColor(NAVY)
        canvas.rect(0, 775, A4[0], 68, fill=1, stroke=0)
        canvas.setFillColor("#87E2CE")
        canvas.setFont("Helvetica-Bold", 17)
        canvas.drawString(52, 801, "SkillAlign AI")
        canvas.setFillColor("#FFFFFF")
        canvas.setFont("Helvetica-Bold", 10)
        canvas.drawRightString(543, 802, "INTERVIEW PREPARATION")
        canvas.setFillColor("#526879")
        canvas.setFont("Helvetica", 9)
        canvas.drawString(52, 32, "SkillAlign AI    /    Personal practice sheet")
        canvas.drawRightString(543, 32, f"PAGE   {canvas.getPageNumber():02d}")
        canvas.restoreState()

    def para(text, size=11, color=NAVY, bold=False, **options):
        style = ParagraphStyle("item", fontName="Helvetica-Bold" if bold else "Helvetica",
                               fontSize=size, leading=size*1.4, textColor=color,
                               spaceAfter=6, **options)
        return Paragraph(escape(text), style)

    role = data.get("role", {})
    if role:
        story.append(para(" / ".join(filter(None, (role["title"], role["company"]))), 17, NAVY, True))
    for warning in data.get("warnings", []):
        story.append(para(warning, 10, "#92400E", True))
    score = gap["coverage_percentage"]
    score_text = f"{score:g}% coverage" if score is not None else "Unscorable"
    if gap.get("status") == "incomplete":
        score_text = "Incomplete / score withheld"
    story.append(para(f"{score_text}   /   {gap['matched_count']} of {gap['required_count']} skills matched",
                      14, TEAL, True))
    if gap["missing_skills"]:
        story.append(para("Not evidenced in CV: " + ", ".join(gap["missing_skills"])))
    if data.get("message"):
        story.append(para(data["message"]))
    evidence = data.get("matched_evidence", [])
    if evidence:
        story.extend([Spacer(1, 6), para("RESUME EVIDENCE", 10, TEAL, True)])
        for quote in dict.fromkeys(e["evidence"] for e in evidence):
            labels = ", ".join(e["skill"] for e in evidence if e["evidence"] == quote)
            story.append(KeepTogether([para(labels, 11, NAVY, True),
                                       para(quote, 10, "#425669", leftIndent=10)]))
    for index, (skill, suggestion) in enumerate(data.get("suggestions", {}).items()):
        if index and gap["missing_skills"]:
            story.append(PageBreak())
        story.extend([Spacer(1, 9), para(skill, 20, NAVY, True, keepWithNext=True),
                      para("Practice task: " + suggestion, 11, TEAL, True,
                           backColor="#E5F5F1", borderPadding=6, spaceBefore=6), Spacer(1, 9)])
        for q in data["questions"]:
            if q["skill"] != skill:
                continue
            block = [para((q.get("difficulty") or "Experience").upper(), 9, TEAL, True),
                     para(q["question"], 12, NAVY, True), para("Suggested answer points", 10, TEAL)]
            block.extend(para(point, 11, "#364F62", bulletText="•", leftIndent=14)
                         for point in q["answer_points"])
            story.append(KeepTogether(block + [Spacer(1, 14)]))
    doc.build(story, onFirstPage=frame, onLaterPages=frame)
    return buffer.getvalue()
