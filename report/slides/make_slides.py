"""Build the B.Tech end-semester presentation for AURA-MedAgents.

Usage:  .venv/bin/python report/slides/make_slides.py
Writes report/slides/AURA-MedAgents_EndSem.pptx. Every number is copied from
results/evaluation.json and results/old_vs_new.json (see the report, Chapter 4).
"""
from __future__ import annotations

from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
FIGS = ROOT / "report" / "overleaf" / "figs"
OUT = ROOT / "report" / "slides" / "AURA-MedAgents_EndSem.pptx"

# palette: deep teal (clinical) dominant, saffron accent (India), slate for old/baselines
NAVY = RGBColor(0x0B, 0x2A, 0x3C)
TEAL = RGBColor(0x0E, 0x6B, 0x73)
TEAL_L = RGBColor(0xE3, 0xF1, 0xF2)
SAFF = RGBColor(0xE8, 0x83, 0x2A)
SAFF_L = RGBColor(0xFD, 0xEE, 0xE0)
SLATE = RGBColor(0x9A, 0xA5, 0xAB)
SLATE_L = RGBColor(0xEE, 0xF1, 0xF3)
INK = RGBColor(0x1B, 0x28, 0x30)
MUTED = RGBColor(0x5E, 0x6E, 0x76)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
ICE = RGBColor(0xC9, 0xE4, 0xE7)
HEAD, BODY = "Cambria", "Calibri"
HEX = {"teal": "0E6B73", "saff": "E8832A", "slate": "9AA5AB", "ink": "1B2830", "grid": "E3E8EB", "muted": "5E6E76"}

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
N = {"n": 0}


# ------------------------------------------------------------------ helpers
def slide(dark: bool = False, notes: str = ""):
    s = prs.slides.add_slide(BLANK)
    N["n"] += 1
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = NAVY if dark else WHITE
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    if not dark and N["n"] > 1:
        text(s, 0.6, 7.0, 8, 0.3, "AURA-MedAgents  ·  B.Tech Project  ·  CSE, NSUT", 10, MUTED)
        text(s, 11.9, 7.0, 0.85, 0.3, str(N["n"]), 10, MUTED, align=PP_ALIGN.RIGHT)
    return s


def text(s, x, y, w, h, content, size=16, color=INK, bold=False, font=BODY, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, italic=False, space_after=0, name=None):
    """content: str, or list of paragraphs; a paragraph is a str or a list of (text, {opts}) runs."""
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    paras = content if isinstance(content, list) else [content]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        if space_after:
            p.space_after = Pt(space_after)
        runs = para if isinstance(para, list) else [(para, {})]
        for t, o in runs:
            r = p.add_run()
            r.text = t
            f = r.font
            f.name = o.get("font", font)
            f.size = Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.italic = o.get("italic", italic)
            f.color.rgb = o.get("color", color)
    return tb


def bullets(s, x, y, w, h, items, size=16, color=INK, gap=8):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        pPr = p._p.get_or_add_pPr()
        pPr.set("marL", str(Inches(0.25)))
        pPr.set("indent", str(-Inches(0.25)))
        bu = etree.SubElement(pPr, qn("a:buChar"))
        bu.set("char", "•")
        runs = it if isinstance(it, list) else [(it, {})]
        for t, o in runs:
            r = p.add_run()
            r.text = t
            r.font.name = BODY
            r.font.size = Pt(o.get("size", size))
            r.font.bold = o.get("bold", False)
            r.font.color.rgb = o.get("color", color)
    return tb


def title(s, t, sub=None, dark=False):
    text(s, 0.6, 0.38, 12.1, 0.75, t, 32, WHITE if dark else NAVY, bold=True, font=HEAD, name="Title")
    if sub:
        text(s, 0.6, 1.08, 12.1, 0.4, sub, 16, ICE if dark else MUTED, italic=True)


def box(s, x, y, w, h, fill, line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08, name=None):
    sh = s.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        sh.name = name
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill
    if line is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = line
        sh.line.width = Pt(1.25)
    sh.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        sh.adjustments[0] = radius
    sh.text_frame.margin_left = sh.text_frame.margin_right = Inches(0.08)
    return sh


def label_box(s, x, y, w, h, fill, lines, size=13, color=INK, line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE):
    sh = box(s, x, y, w, h, fill, line, shape)
    tf = sh.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    for i, para in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.CENTER
        runs = para if isinstance(para, list) else [(para, {})]
        for t, o in runs:
            r = p.add_run()
            r.text = t
            r.font.name = BODY
            r.font.size = Pt(o.get("size", size))
            r.font.bold = o.get("bold", False)
            r.font.italic = o.get("italic", False)
            r.font.color.rgb = o.get("color", color)
    return sh


def badge(s, x, y, d, label, fill=SAFF, color=WHITE, size=16):
    """Numbered circle: the deck's recurring motif."""
    return label_box(s, x, y, d, d, fill, [[(label, {"bold": True, "size": size, "color": color})]], shape=MSO_SHAPE.OVAL)


def arrow(s, x1, y1, x2, y2, color=TEAL, dashed=False, width=2.0):
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(width)
    if dashed:
        c.line.dash_style = MSO_LINE.DASH
    ln = c.line._get_or_add_ln()
    tail = etree.SubElement(ln, qn("a:tailEnd"))
    tail.set("type", "triangle")
    tail.set("w", "med")
    tail.set("len", "med")
    return c


def stat(s, x, y, w, big, small, color=TEAL, big_size=40, small_size=13, small_color=MUTED):
    text(s, x, y, w, 0.75, big, big_size, color, bold=True, font=HEAD)
    text(s, x, y + 0.8, w, 0.6, small, small_size, small_color)


def style_chart(ch, legend=False, size=12):
    ch.font.name = BODY
    ch.font.size = Pt(size)
    ch.font.color.rgb = INK
    ch.has_legend = legend
    ch.has_title = False
    if legend:
        ch.legend.position = XL_LEGEND_POSITION.BOTTOM
        ch.legend.include_in_layout = False
        ch.legend.font.size = Pt(size)
    va = ch.value_axis
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = RGBColor(0xE3, 0xE8, 0xEB)
    va.format.line.fill.background()
    va.tick_labels.font.color.rgb = MUTED
    va.tick_labels.font.size = Pt(size - 1)
    ca = ch.category_axis
    ca.format.line.color.rgb = RGBColor(0xC8, 0xD0, 0xD4)
    ca.tick_labels.font.color.rgb = INK
    ca.tick_labels.font.size = Pt(size)
    ca.has_major_gridlines = False


def labels(plot, fmt="0.0", size=12, pos=XL_LABEL_POSITION.OUTSIDE_END, color=INK):
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format = fmt
    dl.number_format_is_linked = False
    dl.font.size = Pt(size)
    dl.font.color.rgb = color
    dl.position = pos


def color_points(series, colors):
    for i, c in enumerate(colors):
        pt = series.points[i]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = c


def log_axis(axis):
    scaling = axis._element.find(qn("c:scaling"))
    lb = etree.Element(qn("c:logBase"))
    lb.set("val", "10")
    scaling.insert(0, lb)


def table(s, x, y, w, rows, col_w, size=13, header_fill=TEAL, row_h=0.42, bold_rows=(), highlight_rows=()):
    nr, nc = len(rows), len(rows[0])
    gt = s.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(row_h * nr))
    t = gt.table
    tblPr = t._tbl.tblPr
    style = tblPr.find(qn("a:tableStyleId"))
    if style is None:
        style = etree.SubElement(tblPr, qn("a:tableStyleId"))
    style.text = "{5940675A-B579-460E-94D1-54222C63F5DA}"  # No Style, Table Grid; we colour cells ourselves
    for j, cw in enumerate(col_w):
        t.columns[j].width = Inches(cw)
    for i, row in enumerate(rows):
        t.rows[i].height = Inches(row_h)
        for j, val in enumerate(row):
            c = t.cell(i, j)
            c.margin_left = c.margin_right = Inches(0.08)
            c.margin_top = c.margin_bottom = Inches(0.03)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            c.fill.solid()
            if i == 0:
                c.fill.fore_color.rgb = header_fill
            elif i in highlight_rows:
                c.fill.fore_color.rgb = SAFF_L
            else:
                c.fill.fore_color.rgb = WHITE if i % 2 else SLATE_L
            tf = c.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER
            r = p.add_run()
            r.text = str(val)
            r.font.name = BODY
            r.font.size = Pt(size)
            r.font.bold = i == 0 or i in bold_rows
            r.font.color.rgb = WHITE if i == 0 else INK
    return gt


# ------------------------------------------------------------------ 1. title
s = slide(dark=True, notes="Introduce the team and the project. One line: we built a confidence-gated multi-agent "
          "system on an Indian LLM (Sarvam) and compared it with our earlier MDAgents-based design.")
text(s, 0.8, 1.05, 8.6, 0.5, "B.TECH PROJECT  ·  END-SEMESTER PRESENTATION", 14, SAFF, bold=True)
text(s, 0.8, 1.6, 8.6, 1.0, "AURA-MedAgents", 54, WHITE, bold=True, font=HEAD)
text(s, 0.8, 2.65, 8.4, 1.1, "Confidence-Gated Multi-Agent Clinical Decision-Making with Indian LLMs", 24, ICE,
     font=HEAD)
text(s, 0.8, 4.2, 5.2, 1.6, [[("Presented by", {"color": SAFF, "bold": True, "size": 14})],
                              "Kanik Chawla  ·  2023UCM2303", "Shubham  ·  2023UCA1814",
                              "Vaibhav Kumar Rajput  ·  2023UCA1801"], 16, WHITE, space_after=4)
text(s, 6.2, 4.2, 3.4, 1.2, [[("Supervisor", {"color": SAFF, "bold": True, "size": 14})],
                              "Prof M.P.S Bhatia"], 16, WHITE, space_after=4)
text(s, 0.8, 6.35, 9, 0.4, "Department of Computer Science and Engineering, NSUT  ·  December 2026", 13, ICE)
label_box(s, 10.15, 2.0, 2.5, 2.5, WHITE, [""], shape=MSO_SHAPE.OVAL)
s.shapes.add_picture(str(FIGS / "nsut_logo.png"), Inches(10.65), Inches(2.6), Inches(1.5))

# ------------------------------------------------------------------ 2. outline
s = slide(notes="Roadmap of the talk.")
title(s, "Outline")
items = [("Motivation and objectives", "Why clinical multi-agent AI for India"),
         ("Base paper and literature", "MAC (Chen et al., 2025) and related work"),
         ("Earlier architecture", "What our first design taught us"),
         ("AURA-MedAgents", "The new confidence-gated architecture"),
         ("Experimental setup", "Data, models and a frozen protocol"),
         ("Results", "English, Hindi, Catfish, RAG, cost"),
         ("Old vs new", "Same questions, paired tests"),
         ("Conclusion", "Findings, limitations, future work")]
for i, (h, d) in enumerate(items):
    col, row = i % 2, i // 2
    x, y = 0.8 + col * 6.1, 1.55 + row * 1.32
    box(s, x, y, 5.7, 1.1, SLATE_L if col else TEAL_L)
    badge(s, x + 0.25, y + 0.2, 0.7, str(i + 1), SAFF if i in (3, 6) else TEAL)
    text(s, x + 1.2, y + 0.17, 4.3, 0.45, h, 18, NAVY, bold=True)
    text(s, x + 1.2, y + 0.6, 4.3, 0.4, d, 14, MUTED)

# ------------------------------------------------------------------ 3. motivation
s = slide(notes="Three motivations: real clinical practice is team-based; India needs Hindi and Indian models; "
          "systems must be cheap enough to run on every question.")
title(s, "Motivation", "Clinical decisions are team decisions, but AI research has been English-only")
cards = [("Team reasoning", "Doctors escalate uncertain cases to colleagues. Multi-agent LLMs imitate this and "
          "report gains over a single model.", "1"),
         ("Indian languages", "Patients describe symptoms in Hindi and regional languages. Existing frameworks were "
          "built for GPT-4 and English text.", "2"),
         ("Cost and reliability", "A decision-support tool must be cheap enough to run on every question and must "
          "always return a usable answer.", "3")]
for i, (h, d, n) in enumerate(cards):
    x = 0.6 + i * 4.1
    box(s, x, 1.75, 3.8, 3.0, TEAL_L)
    badge(s, x + 0.3, 2.0, 0.7, n)
    text(s, x + 0.3, 2.9, 3.3, 0.5, h, 20, NAVY, bold=True)
    text(s, x + 0.3, 3.45, 3.3, 1.3, d, 15, INK)
stat(s, 0.8, 5.05, 3.6, "1.4 billion", "people in India", SAFF)
stat(s, 4.9, 5.05, 3.6, "22", "scheduled languages", SAFF)
stat(s, 9.0, 5.05, 3.8, "Sarvam-105B", "Indian reasoning LLM used here", SAFF, big_size=34)

# ------------------------------------------------------------------ 4. objectives
s = slide(notes="Five objectives; the core is objective 1, the new architecture.")
title(s, "Objectives")
objs = [("Design AURA-MedAgents", "A confidence-gated multi-agent pipeline on an Indian LLM: role-specialised agents, "
         "majority vote, Selective Catfish"),
        ("Add retrieval (RAG)", "BM25 passages from 18 medical textbooks for the guideline-reviewer agent"),
        ("Evaluate in English and Hindi", "MedQA (English) and MedMCQA read directly in Hindi or translated back "
         "to English, against single models, with paired tests"),
        ("Compare old vs new", "Same 150 MedQA questions as our earlier MDAgents + Catfish system"),
        ("Rigorous protocol", "Tune on dev only, freeze code before testing, log every deviation, Rs 1,000 budget")]
for i, (h, d) in enumerate(objs):
    y = 1.4 + i * 1.08
    badge(s, 0.8, y + 0.08, 0.65, str(i + 1), SAFF if i == 0 else TEAL)
    text(s, 1.75, y, 4.0, 0.8, h, 19, NAVY, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 5.7, y, 7.0, 0.8, d, 15, INK, anchor=MSO_ANCHOR.MIDDLE)

# ------------------------------------------------------------------ 5. base paper
s = slide(notes="Base paper: Chen et al., npj Digital Medicine 2025. Admin agent presents the case, a supervisor "
          "moderates, doctor agents discuss until consensus. Big gains with GPT-4 on rare diseases.")
title(s, "Base paper: Multi-Agent Conversation (MAC)",
      "Chen et al., “Enhancing diagnostic capability with multi-agents conversational LLMs”, npj Digital Medicine 8:159, 2025")
label_box(s, 0.8, 1.85, 2.4, 0.9, SLATE_L, [[("Admin agent", {"bold": True})], "presents the case"], 14)
label_box(s, 0.8, 3.25, 2.4, 0.9, TEAL, [[("Supervisor", {"bold": True, "color": WHITE})],
                                          [("moderates, ends on consensus", {"color": WHITE, "size": 12})]], 14)
for i in range(4):
    label_box(s, 0.55 + i * 0.75, 4.7, 0.65, 0.65, TEAL_L, [[(f"Dr{i + 1}", {"bold": True, "size": 12})]],
              shape=MSO_SHAPE.OVAL)
arrow(s, 2.0, 2.75, 2.0, 3.25)
arrow(s, 2.0, 4.15, 2.0, 4.7)
text(s, 0.6, 5.5, 3.4, 0.5, "up to 13 rounds of discussion", 12, MUTED, italic=True, align=PP_ALIGN.CENTER)
stat(s, 4.4, 1.75, 4.0, "19.65% → 34.11%", "most-likely diagnosis, GPT-4 alone vs MAC (302 rare-disease cases)",
     SAFF, big_size=30)
stat(s, 4.4, 3.35, 4.0, "4 doctors", "best team size; removing the supervisor hurt accuracy", TEAL, big_size=30)
text(s, 8.8, 1.75, 4.0, 0.45, "Gaps we address", 20, NAVY, bold=True)
bullets(s, 8.8, 2.3, 4.0, 3.5, ["Western, non-reasoning models only (GPT-3.5, GPT-4)",
                               "English text only",
                               "Every case gets the full team: costly",
                               "Untested against a modern reasoning model as the single-model baseline"], 15)

box(s, 4.4, 5.0, 8.35, 1.6, SAFF_L)
text(s, 4.7, 5.15, 7.8, 1.35, [[("What we keep: ", {"bold": True, "color": NAVY}),
                                ("several doctor agents with different viewpoints, combined into one answer.", {})],
                               [("What we change: ", {"bold": True, "color": NAVY}),
                                ("when the team is called, how the doctors answer, and how disagreement is settled.", {})]],
     16, space_after=6, anchor=MSO_ANCHOR.MIDDLE)

# ------------------------------------------------------------------ 6. literature positioning
s = slide(notes="Positioning: MAC always uses the team, MDAgents routes by complexity, Catfish always dissents. "
          "Ours uses a team only on low confidence, dissent only on disagreement, adds RAG and Hindi.")
title(s, "Related work and positioning")
rows = [["Framework", "Backbone", "When is a team used?", "Dissent", "RAG", "Indian language"],
        ["MAC (base paper)", "GPT-3.5, GPT-4", "Always", "No", "No", "No"],
        ["MDAgents (NeurIPS 2024)", "GPT-4, Gemini", "Moderator-rated complexity", "No", "No", "No"],
        ["Catfish Agent (2025)", "o3-mini, GPT-4o", "Inherited", "Always on", "No", "No"],
        ["MedRAG (ACL 2024)", "Various", "Single model", "No", "Yes", "No"],
        ["Our earlier architecture", "Sarvam-105B, Haiku 5.5", "Moderator-rated complexity", "Always on", "No", "Hindi"],
        ["AURA-MedAgents (ours)", "Sarvam-105B (3 configs)", "Low self-reported confidence", "Only on disagreement",
         "Yes", "Hindi, direct + translated"]]
table(s, 0.6, 1.5, 12.1, rows, [2.7, 2.3, 2.6, 1.8, 0.8, 1.9], size=14, row_h=0.58, bold_rows=(6,),
      highlight_rows=(6,))
text(s, 0.6, 5.85, 12.1, 0.8, "Other work used: TeamMedAgents (2026), MedAgents (2024), Self-Consistency (2023), "
     "IndicTrans2 (2023), MILU (2025), MedQA (2021), MedMCQA (2022).", 13, MUTED)

# ------------------------------------------------------------------ 7. problem statement
s = slide(notes="Problem statement and five research questions; results are organised by these RQs.")
title(s, "Problem statement")
box(s, 0.6, 1.4, 12.1, 1.35, TEAL_L)
text(s, 0.9, 1.55, 11.5, 1.1, "Design a multi-agent clinical decision system that runs on an Indian LLM, handles "
     "Hindi questions, is at least as accurate and reliable as a strong single model, and costs close to a single "
     "call.", 18, NAVY, anchor=MSO_ANCHOR.MIDDLE)
rqs = [("RQ1", "Does confidence-gated escalation beat a single Sarvam-105B call?"),
       ("RQ2", "Does a Catfish critic that speaks only on disagreement help?"),
       ("RQ3", "Do textbook passages (RAG) help the guideline reviewer?"),
       ("RQ4", "Hindi: read directly, or translate back to English first?"),
       ("RQ5", "How does the new design compare with our earlier one?")]
for i, (k, q) in enumerate(rqs):
    y = 3.05 + i * 0.75
    label_box(s, 0.8, y, 1.0, 0.55, SAFF if k == "RQ5" else TEAL, [[(k, {"bold": True, "color": WHITE})]], 14)
    text(s, 2.05, y, 10.5, 0.55, q, 17, INK, anchor=MSO_ANCHOR.MIDDLE)

# ------------------------------------------------------------------ 8. earlier architecture
s = slide(notes="Phase 1: official MDAgents code + Catfish + IndicTrans2. On MedQA it lost to a single call and "
          "used 20-300x the tokens. Sarvam multi-agent runs covered the first 40 questions because of cost.")
title(s, "Earlier architecture (phase 1) and what it taught us")
s.shapes.add_picture(str(FIGS / "old_architecture.jpg"), Inches(0.6), Inches(1.4), height=Inches(5.4))
text(s, 6.6, 1.4, 6.2, 0.6, "MDAgents routing (PCC / MDT debate / ICT) + always-on Catfish + IndicTrans2", 15, MUTED,
     italic=True)
stat(s, 6.6, 2.05, 3.0, "65.0%", "Sarvam + Catfish on 40 MedQA questions (single call: 95.0%)", SAFF, big_size=36)
stat(s, 9.8, 2.05, 3.0, "139k", "tokens per question with Catfish (single call: 1.3k)", SAFF, big_size=36)
bullets(s, 6.6, 3.8, 6.2, 3.0, ["Teams never beat one call (Haiku: 86.7% → 84.0% → 82.7%)",
                               "Free-text parsing crashed: up to 6 of 40 questions lost",
                               "Always-on dissent broke as many answers as it fixed",
                               "Most questions were easy and needed no team"], 15)

# ------------------------------------------------------------------ 9. design principles
s = slide(notes="Each lesson became a design rule of the new architecture.")
title(s, "From lessons to design rules")
pairs = [("Teams did not beat one call", "One cheap agent answers first"),
         ("Cost exploded on every hard case", "Call a team only when that agent is unsure"),
         ("Long debates, correlated errors", "Short, independent opinions, then a vote"),
         ("Free-text answers crashed or were lost", "Strict JSON output with a robust parser"),
         ("Always-on dissent broke right answers", "Critic only when the team disagrees")]
text(s, 0.8, 1.35, 5.0, 0.4, "Earlier architecture", 16, MUTED, bold=True)
text(s, 7.3, 1.35, 5.0, 0.4, "AURA-MedAgents", 16, TEAL, bold=True)
for i, (a, b) in enumerate(pairs):
    y = 1.85 + i * 0.98
    label_box(s, 0.8, y, 5.2, 0.75, SLATE_L, [a], 15)
    arrow(s, 6.15, y + 0.375, 7.15, y + 0.375, SAFF, width=2.5)
    label_box(s, 7.3, y, 5.3, 0.75, TEAL_L, [[(b, {"bold": True, "color": NAVY})]], 15)

# ------------------------------------------------------------------ 10. new architecture
s = slide(notes="Walk through left to right. Stage 1 answers every question with a confidence. If confidence >= 0.92 "
          "and the reply is valid, accept. Otherwise Agents A and B answer independently, majority vote; if they "
          "disagree, Selective Catfish adjudicates. RAG feeds Agent B in the rag/full modes.")
title(s, "AURA-MedAgents architecture")
label_box(s, 0.45, 3.35, 1.75, 1.25, SLATE_L, [[("Clinical MCQ", {"bold": True})],
                                               [("English, Hindi, or Hindi→English", {"size": 11})]], 14)
label_box(s, 2.55, 3.35, 2.0, 1.25, TEAL, [[("Stage 1", {"bold": True, "color": WHITE})],
                                           [("Sarvam-105B, low effort", {"size": 11, "color": WHITE})],
                                           [("answer + confidence", {"size": 11, "color": WHITE})]], 14)
label_box(s, 4.85, 3.2, 1.75, 1.55, SAFF_L, [[("conf ≥ 0.92", {"bold": True, "size": 12})],
                                             [("and valid?", {"size": 12})]], 12, line=SAFF, shape=MSO_SHAPE.DIAMOND)
label_box(s, 4.7, 1.45, 2.05, 0.95, TEAL_L, [[("Accept stage-1", {"bold": True})], [("~80% of English Qs", {"size": 11})]], 13)
label_box(s, 7.15, 2.45, 2.2, 1.05, TEAL_L, [[("Agent A", {"bold": True})],
                                             [("Sarvam-105B, medium", {"size": 11})],
                                             [("differential diagnosis", {"size": 11})]], 13)
label_box(s, 7.15, 4.45, 2.2, 1.05, TEAL_L, [[("Agent B", {"bold": True})],
                                             [("105B-conversations", {"size": 11})],
                                             [("guideline reviewer", {"size": 11})]], 13)
label_box(s, 7.15, 5.95, 2.2, 0.85, SLATE_L, [[("BM25 retriever", {"bold": True, "size": 12})],
                                              [("18 textbooks, top-3", {"size": 11})]], 12)
label_box(s, 9.7, 3.45, 1.35, 1.05, TEAL, [[("Majority", {"bold": True, "color": WHITE})],
                                           [("vote", {"bold": True, "color": WHITE})]], 13)
label_box(s, 11.3, 3.45, 1.6, 1.05, SAFF, [[("Selective Catfish", {"bold": True, "color": WHITE})],
                                           [("only if agents disagree", {"color": WHITE, "size": 11})]], 13)
label_box(s, 10.55, 1.45, 2.35, 0.95, NAVY, [[("Final answer (JSON)", {"bold": True, "color": WHITE, "size": 13})],
                                             [("answer, confidence, why", {"color": ICE, "size": 11})]], 13)
arrow(s, 2.2, 3.975, 2.55, 3.975)
arrow(s, 4.55, 3.975, 4.85, 3.975)
arrow(s, 5.725, 3.2, 5.725, 2.4)
arrow(s, 6.6, 3.975, 7.15, 2.975)
arrow(s, 6.6, 3.975, 7.15, 4.975)
arrow(s, 8.25, 5.95, 8.25, 5.5, SLATE, dashed=True)
arrow(s, 9.35, 2.975, 9.7, 3.7)
arrow(s, 9.35, 4.975, 9.7, 4.25)
arrow(s, 11.05, 3.975, 11.3, 3.975)
arrow(s, 6.75, 1.925, 10.55, 1.925)
arrow(s, 12.1, 3.45, 12.1, 2.4)
arrow(s, 10.375, 3.45, 10.9, 2.4)
text(s, 5.85, 2.7, 0.6, 0.3, "yes", 12, TEAL, bold=True)
text(s, 6.55, 4.3, 0.6, 0.3, "no", 12, SAFF, bold=True)
text(s, 9.45, 2.75, 1.3, 0.3, "all agree", 11, TEAL, bold=True)
text(s, 9.45, 5.95, 3.4, 0.85, "Modes: adaptive (vote), full_norag (+ Catfish), rag / full (+ BM25 passages)", 12,
     MUTED, italic=True)

# ------------------------------------------------------------------ 11. MAC mapping
s = slide(notes="How each MAC component appears in our design.")
title(s, "How AURA-MedAgents realises the base paper")
rows = [["MAC component", "In MAC (Chen et al., 2025)", "In AURA-MedAgents"],
        ["Admin agent", "Presents the patient case", "Question in English, Hindi or Hindi→English"],
        ["Doctor agents", "2–5 doctors, same model, converse", "3 doctors: different effort, model and role; independent"],
        ["Supervisor", "Moderates, decides consensus", "Confidence gate + majority vote + Selective Catfish"],
        ["Rounds", "Up to 13 rounds", "One round + at most one adjudication call"],
        ["Which cases", "Every case", "Only when stage 1 is unsure or invalid"],
        ["Output", "Free-text diagnosis", "JSON: answer, confidence, explanation, evidence"],
        ["Knowledge", "Model's own", "Optional BM25 passages from 18 textbooks"]]
table(s, 0.6, 1.45, 12.1, rows, [2.4, 4.2, 5.5], size=15, row_h=0.6)

# ------------------------------------------------------------------ 12. setup
s = slide(notes="Same 150 MedQA questions as phase 1. MedMCQA 150 questions in three forms. Dev-only tuning, "
          "threshold 0.92, code frozen by SHA-256 before test runs. Total spend Rs 157.20.")
title(s, "Experimental setup")
cols = [("Data", ["MedQA-USMLE: 150 test Qs (same as phase 1) + 30 dev",
                  "MedMCQA: 150 test Qs in original English, Hindi, and Hindi→English (IndicTrans2)",
                  "MedRAG textbooks: 125,847 snippets"]),
        ("Models", ["sarvam-105b (low / medium reasoning effort)",
                    "sarvam-105b-conversations (non-reasoning)",
                    "IndicTrans2 200M, run locally"]),
        ("Protocol", ["Threshold 0.92 chosen on dev only",
                      "Code frozen (SHA-256) before test runs",
                      "Paired exact McNemar tests, Wilson 95% CIs",
                      "Every run logged; no result edited"])]
for i, (h, its) in enumerate(cols):
    x = 0.6 + i * 4.1
    box(s, x, 1.45, 3.8, 4.15, TEAL_L if i != 2 else SAFF_L)
    text(s, x + 0.3, 1.65, 3.3, 0.5, h, 20, NAVY, bold=True)
    bullets(s, x + 0.3, 2.25, 3.3, 3.3, its, 15)
stat(s, 0.8, 5.8, 3.5, "Rs 157.20", "total spend, 1,933 API calls", SAFF, big_size=30, small_size=12)
stat(s, 4.9, 5.8, 3.5, "7 modes", "3 single models + 4 multi-agent", TEAL, big_size=30, small_size=12)
stat(s, 9.0, 5.8, 3.8, "3 test sets", "150 questions each", TEAL, big_size=30, small_size=12)

# ------------------------------------------------------------------ 13. results MedQA
s = slide(notes="English MedQA: every multi-agent mode 135/150 vs 134/150 for the best single model. Not "
          "significant (5 wins, 4 losses vs medium; 1/0 vs stage 1). Valid answer on all 150 questions.")
title(s, "RQ1: English MedQA results", "Accuracy (%) on 150 questions; axis starts at 0")
cd = CategoryChartData()
cats = ["105B low", "105B medium", "105B-conv", "adaptive", "full_norag", "rag", "full"]
cd.categories = cats
cd.add_series("Accuracy", (89.3, 89.3, 72.0, 90.0, 90.0, 90.0, 90.0))
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.5), Inches(1.5), Inches(7.6), Inches(5.3), cd)
ch = gf.chart
style_chart(ch)
ch.value_axis.minimum_scale, ch.value_axis.maximum_scale = 0, 100
ch.value_axis.major_unit = 20
ch.plots[0].gap_width = 60
labels(ch.plots[0])
color_points(ch.series[0], [SLATE] * 3 + [TEAL] * 4)
stat(s, 8.6, 1.55, 4.2, "90.0%", "every multi-agent mode (135/150)", TEAL)
stat(s, 8.6, 2.95, 4.2, "100%", "valid answers (single models: 98.0–98.7%)", TEAL)
stat(s, 8.6, 4.35, 4.2, "20.7%", "of questions escalated to the team", SAFF)
text(s, 8.6, 5.75, 4.2, 1.0, "vs best single model: 5 wins / 4 losses, p = 1.0. vs non-reasoning model: 27 / 0, "
     "p < 0.0001.", 13, MUTED)

# ------------------------------------------------------------------ 14. results Hindi
s = slide(notes="Hindi MedMCQA. Direct Hindi: 115/150 vs 106 for 105B medium (17 wins / 8 losses, p = 0.11). "
          "Hindi to English: 110 vs 105 (p = 0.30). Most of the direct-Hindi gain comes from stage 1 (low effort).")
title(s, "RQ1: Hindi MedMCQA results", "Accuracy (%) on the same 150 questions, read two ways")
cd = CategoryChartData()
cd.categories = ["105B low (stage 1)", "105B medium", "adaptive", "full_norag"]
cd.add_series("Hindi→English", (70.7, 70.0, 71.3, 73.3))
cd.add_series("Direct Hindi", (76.0, 70.7, 76.7, 76.7))
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.5), Inches(1.5), Inches(7.6), Inches(5.3), cd)
ch = gf.chart
style_chart(ch, legend=True)
ch.value_axis.minimum_scale, ch.value_axis.maximum_scale = 0, 100
ch.value_axis.major_unit = 20
ch.plots[0].gap_width = 70
ch.plots[0].overlap = -10
labels(ch.plots[0], size=11)
for ser, c in zip(ch.series, (SLATE, TEAL)):
    ser.format.fill.solid()
    ser.format.fill.fore_color.rgb = c
stat(s, 8.6, 1.55, 4.2, "76.7%", "direct Hindi, multi-agent (115/150)", TEAL)
stat(s, 8.6, 2.95, 4.2, "+9 Qs", "vs 105B medium: 17 wins / 8 losses, p = 0.11", SAFF)
stat(s, 8.6, 4.35, 4.2, "75.3%", "same questions in original English (105B medium)", SLATE)
text(s, 8.6, 5.75, 4.2, 1.0, "Hindi→English: 73.3% vs 70.0% (p = 0.30). No gain over a single model is "
     "significant with 150 questions.", 13, MUTED)

# ------------------------------------------------------------------ 15. escalation and catfish
s = slide(notes="Escalation adapts to difficulty: 21% English, 29% direct Hindi, 46% back-translated. Catfish runs "
          "only on disagreement; it fixed 4 and broke 1 on Hindi to English, net zero elsewhere.")
title(s, "RQ2: Escalation and Selective Catfish", "What happened to each question (full_norag run)")
cd = CategoryChartData()
cd.categories = ["MedQA (English)", "MedMCQA Hindi→English", "MedMCQA direct Hindi"]
cd.add_series("Stage 1 confident", (119, 81, 107))
cd.add_series("Escalated, all agree", (17, 30, 17))
cd.add_series("Escalated, disagree → Catfish", (14, 39, 26))
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_STACKED, Inches(0.5), Inches(1.5), Inches(7.8), Inches(4.4), cd)
ch = gf.chart
style_chart(ch, legend=True)
ch.category_axis.reverse_order = True
ch.value_axis.minimum_scale, ch.value_axis.maximum_scale = 0, 150
ch.value_axis.major_unit = 25
ch.plots[0].gap_width = 55
labels(ch.plots[0], fmt="0", size=12, pos=XL_LABEL_POSITION.CENTER, color=WHITE)
for ser, c in zip(ch.series, (TEAL, SLATE, SAFF)):
    ser.format.fill.solid()
    ser.format.fill.fore_color.rgb = c
rows = [["Test set", "Catfish ran", "Fixed", "Broke"],
        ["MedQA", "9.3%", "0", "0"],
        ["Hindi→English", "26.0%", "4", "1"],
        ["Direct Hindi", "17.3%", "1", "1"]]
table(s, 8.7, 1.6, 4.1, rows, [1.75, 1.05, 0.65, 0.65], size=14, row_h=0.5)
text(s, 8.7, 3.85, 4.1, 2.0, [[("Catfish never overturns a unanimous answer, ", {"bold": True, "color": NAVY}),
                               ("so it cannot break the easy cases the old always-on critic broke.", {})]], 15)
text(s, 0.6, 6.05, 7.6, 0.7, "Escalation: 20.7% English, 28.7% direct Hindi, 46.0% Hindi→English; noisier input "
     "means lower confidence.", 13, MUTED)

# ------------------------------------------------------------------ 16. RAG and language
s = slide(notes="RAG: identical answers on English; 1/1 and 2/3 on Hindi; agent B never cited a passage. "
          "Language: direct Hindi as good as or better than back-translation; round trip costs ~5 points.")
title(s, "RQ3 and RQ4: Retrieval and input language")
box(s, 0.6, 1.45, 5.9, 5.25, SLATE_L)
text(s, 0.9, 1.65, 5.3, 0.5, "RAG did not help", 22, NAVY, bold=True)
stat(s, 0.9, 2.3, 2.5, "0 / 0", "wins / losses vs no-RAG, English", SAFF, big_size=34)
stat(s, 3.5, 2.3, 2.8, "2 / 3", "full vs full_norag, Hindi→English", SAFF, big_size=34)
bullets(s, 0.9, 3.85, 5.3, 2.8, ["Agent B never cited a retrieved passage",
                               "Agent B right on 25/69 escalated Hindi Qs with passages, 30/69 without",
                               "Keyword search on whole question stems found off-topic pages"], 15)
box(s, 6.85, 1.45, 5.9, 5.25, TEAL_L)
text(s, 7.15, 1.65, 5.3, 0.5, "Read Hindi directly", 22, NAVY, bold=True)
rows = [["Mode", "English", "Hi→En", "Direct Hi"],
        ["105B low", "–", "106", "114"],
        ["105B medium", "113", "105", "106"],
        ["full_norag", "–", "110", "115"]]
table(s, 7.15, 2.3, 5.3, rows, [1.85, 1.1, 1.1, 1.25], size=14, row_h=0.48, highlight_rows=(3,))
bullets(s, 7.15, 4.45, 5.3, 2.2, ["Direct Hindi ≥ back-translation in every mode (not significant)",
                                 "The Hindi round trip costs ~5 points vs original English",
                                 "JSON keys stayed in English: every Hindi answer parsed"], 15)

# ------------------------------------------------------------------ 17. old vs new
s = slide(notes="Same 150 MedQA questions. Old Sarvam multi-agent runs covered only the first 40 because of cost. "
          "New full_norag beats old MDAgents + Catfish: 135 vs 124 with Haiku (p = 0.027), 39 vs 26 of 40 with "
          "Sarvam (p = 0.001), using 1/20 to 1/100 of the tokens.")
title(s, "RQ5: Earlier vs new architecture", "English MedQA, same questions (* old Sarvam team runs: first 40 only)")
cd = CategoryChartData()
oc = ["Old Sarvam zero-shot", "Old Sarvam MDAgents*", "Old Sarvam +Catfish*", "Old Haiku zero-shot",
      "Old Haiku MDAgents", "Old Haiku +Catfish", "New adaptive", "New full_norag"]
cd.categories = oc
cd.add_series("Accuracy", (88.7, 82.5, 65.0, 86.7, 84.0, 82.7, 90.0, 90.0))
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.4), Inches(1.5), Inches(6.3), Inches(5.3), cd)
ch = gf.chart
style_chart(ch, size=11)
ch.category_axis.reverse_order = True
ch.value_axis.minimum_scale, ch.value_axis.maximum_scale = 0, 100
ch.value_axis.major_unit = 25
ch.plots[0].gap_width = 45
labels(ch.plots[0], size=11)
color_points(ch.series[0], [SLATE] * 6 + [TEAL] * 2)
ch.has_title = True
ch.chart_title.text_frame.text = "Accuracy (%)"
ch.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(13)
ch.chart_title.text_frame.paragraphs[0].runs[0].font.bold = True
cd = CategoryChartData()
cd.categories = oc
cd.add_series("Tokens", (1278, 60858, 139420, 952, 28088, 291800, 2577, 2918))
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(6.8), Inches(1.5), Inches(3.4), Inches(5.3), cd)
ch = gf.chart
style_chart(ch, size=11)
ch.category_axis.reverse_order = True
ch.category_axis.tick_labels.font.size = Pt(1)
ch.category_axis.tick_labels.font.color.rgb = WHITE
ch.category_axis.visible = False
log_axis(ch.value_axis)
ch.value_axis.minimum_scale, ch.value_axis.maximum_scale = 100, 1000000
from pptx.enum.chart import XL_TICK_LABEL_POSITION
ch.value_axis.tick_label_position = XL_TICK_LABEL_POSITION.NONE
ch.value_axis.tick_labels.number_format = '#,##0'
ch.value_axis.tick_labels.number_format_is_linked = False
ch.plots[0].gap_width = 45
labels(ch.plots[0], fmt="#,##0", size=10)
color_points(ch.series[0], [SLATE] * 6 + [TEAL] * 2)
ch.has_title = True
ch.chart_title.text_frame.text = "Tokens / question (log)"
ch.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(13)
ch.chart_title.text_frame.paragraphs[0].runs[0].font.bold = True
stat(s, 10.35, 1.6, 2.75, "p = 0.027", "135 vs 124 vs old Haiku + Catfish (150 Qs)", SAFF, big_size=28, small_size=12)
stat(s, 10.35, 3.2, 2.75, "p = 0.001", "39 vs 26 vs old Sarvam + Catfish (40 Qs)", SAFF, big_size=28, small_size=12)
stat(s, 10.35, 4.8, 2.75, "1/20–1/100", "of the tokens of the old team systems", TEAL, big_size=28, small_size=12)

# ------------------------------------------------------------------ 18. cost
s = slide(notes="Cost per 150 questions; multi-agent costs 1.5-2.2x a single call, vs Rs 2-4 per question for "
          "the old team systems.")
title(s, "Cost: close to a single call", "Rupees per question, English MedQA (same Sarvam prices for old and new)")
cd = CategoryChartData()
cd.categories = ["Old Sarvam MDAgents", "Old Sarvam + Catfish", "New 105B low", "New adaptive", "New full_norag"]
cd.add_series("Rs per question", (2.04, 4.24, 0.09, 0.13, 0.15))
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.5), Inches(1.6), Inches(7.6), Inches(5.1), cd)
ch = gf.chart
style_chart(ch)
ch.value_axis.minimum_scale, ch.value_axis.maximum_scale = 0, 5
ch.value_axis.tick_labels.number_format = '0.0'
ch.value_axis.tick_labels.number_format_is_linked = False
ch.plots[0].gap_width = 60
labels(ch.plots[0], fmt="0.00")
color_points(ch.series[0], [SLATE, SLATE, TEAL, TEAL, SAFF])
stat(s, 8.6, 1.65, 4.2, "Rs 0.15", "per question, full system on MedQA", TEAL)
stat(s, 8.6, 3.05, 4.2, "1.5–2.2×", "a single Sarvam-105B call", TEAL)
stat(s, 8.6, 4.45, 4.2, "Rs 157.20", "whole project (cap Rs 1,000)", SAFF)
text(s, 8.6, 5.85, 4.2, 0.8, "Prices are provisional (Rs 15 / 60 per million tokens); token counts are exact.", 12,
     MUTED, italic=True)

# ------------------------------------------------------------------ 19. limitations
s = slide(notes="Be upfront about limitations.")
title(s, "Limitations")
lims = [("Small test sets", "150 Qs per set: ±5–7 point intervals; 2–3 point gaps need 500–1,000 Qs"),
        ("One model family", "All agents are Sarvam models (Sarvam-30B deprecated, Krutrim unavailable)"),
        ("Machine-translated Hindi", "IndicTrans2 output, not Hindi written by clinicians"),
        ("Single run per mode", "Run-to-run variation of the API not measured"),
        ("Missing baselines", "No self-consistency (3 samples + vote) or always-escalate run on test"),
        ("Old Sarvam team runs", "Covered only the first 40 MedQA questions (cost)")]
for i, (h, d) in enumerate(lims):
    col, row = i % 2, i // 2
    x, y = 0.6 + col * 6.15, 1.45 + row * 1.75
    box(s, x, y, 5.95, 1.5, SLATE_L)
    badge(s, x + 0.25, y + 0.4, 0.65, "!", SAFF, size=18)
    text(s, x + 1.15, y + 0.2, 4.6, 0.45, h, 18, NAVY, bold=True)
    text(s, x + 1.15, y + 0.68, 4.6, 0.75, d, 14, INK)

# ------------------------------------------------------------------ 20. conclusion
s = slide(dark=True, notes="Key takeaways and future work.")
title(s, "Conclusion", dark=True)
take = [("Matches or beats the best single model", "90.0% English, 76.7% direct Hindi; valid answer on every question"),
        ("Significantly better than our earlier design", "p = 0.027 (150 Qs) and p = 0.001 (40 Qs), at 1/20–1/100 of the tokens"),
        ("A team only when needed", "Escalation 21–46%, cost 1.5–2.2× one call"),
        ("Honest negatives", "RAG gave no gain; no gain over one model is significant with 150 Qs")]
for i, (h, d) in enumerate(take):
    y = 1.45 + i * 1.02
    badge(s, 0.7, y + 0.1, 0.6, str(i + 1), SAFF)
    text(s, 1.55, y, 6.2, 0.45, h, 18, WHITE, bold=True)
    text(s, 1.55, y + 0.45, 6.2, 0.5, d, 14, ICE)
box(s, 8.2, 1.45, 4.55, 4.75, RGBColor(0x14, 0x3D, 0x52))
text(s, 8.5, 1.65, 4.0, 0.5, "Future work", 20, SAFF, bold=True)
bullets(s, 8.5, 2.25, 4.0, 3.9, ["Self-consistency and always-escalate baselines",
                                "Larger test sets and repeated runs",
                                "A second Indian LLM as Agent B",
                                "Indian guidelines (ICMR) and better retrieval",
                                "Clinician-written Hindi and more languages",
                                "Confidence as a refer-to-doctor signal"], 15, WHITE, gap=6)

# ------------------------------------------------------------------ 21. references
s = slide(notes="Key references.")
title(s, "Key references")
refs = ["X. Chen et al., “Enhancing diagnostic capability with multi-agents conversational large language models,” "
        "npj Digital Medicine, vol. 8, art. 159, 2025. (Base paper)",
        "Y. Kim et al., “MDAgents: An Adaptive Collaboration of LLMs for Medical Decision-Making,” NeurIPS, 2024.",
        "Y. Wang et al., “Silence is Not Consensus: Disrupting Agreement Bias in Multi-Agent LLMs via Catfish Agent,” "
        "arXiv:2505.21503, 2025.",
        "G. Xiong et al., “Benchmarking Retrieval-Augmented Generation for Medicine,” Findings of ACL, 2024.",
        "J. Gala et al., “IndicTrans2: Towards High-Quality and Accessible Machine Translation Models for all 22 "
        "Scheduled Indian Languages,” arXiv:2305.16307, 2023.",
        "D. Jin et al., “What Disease Does This Patient Have? (MedQA),” Applied Sciences, 2021;  A. Pal et al., "
        "“MedMCQA,” Proc. CHIL, 2022.",
        "X. Wang et al., “Self-Consistency Improves Chain of Thought Reasoning in Language Models,” ICLR, 2023."]
for i, r in enumerate(refs):
    y = 1.45 + i * 0.77
    label_box(s, 0.6, y + 0.06, 0.5, 0.5, TEAL if i else SAFF, [[(str(i + 1), {"bold": True, "color": WHITE, "size": 13})]],
              shape=MSO_SHAPE.OVAL)
    text(s, 1.35, y, 11.4, 0.7, r, 14, INK, anchor=MSO_ANCHOR.MIDDLE)

# ------------------------------------------------------------------ 22. thank you
s = slide(dark=True, notes="Invite questions.")
text(s, 0.8, 2.3, 11.7, 1.1, "Thank you", 54, WHITE, bold=True, font=HEAD, align=PP_ALIGN.CENTER)
text(s, 0.8, 3.5, 11.7, 0.6, "Questions?", 26, SAFF, font=HEAD, align=PP_ALIGN.CENTER)
text(s, 0.8, 4.6, 11.7, 0.9, "Kanik Chawla  ·  Shubham  ·  Vaibhav Kumar Rajput\nSupervisor: Prof M.P.S Bhatia  ·  "
     "Department of CSE, NSUT", 16, ICE, align=PP_ALIGN.CENTER)

prs.core_properties.title = "AURA-MedAgents: End-Semester Presentation"
prs.core_properties.author = "Kanik Chawla, Shubham, Vaibhav Kumar Rajput"
prs.save(OUT)
print(OUT, N["n"], "slides")
