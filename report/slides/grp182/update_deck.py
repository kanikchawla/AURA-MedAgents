"""Update btp_ppt_182.pptx to match Grp182_ProjectReport.pdf, keeping the deck's own styling.

Text is replaced inside the existing paragraphs and runs, so fonts, sizes and colours stay
as they were. New slides are built by copying shapes from the deck's own slides.
Every number comes from the report (Grp182_ProjectReport.pdf).
"""
import copy
import sys
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.util import Emu, Inches

HERE = Path(__file__).resolve().parent
FIGS = HERE.parent.parent.parent / "results" / "figures"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS = {"a": A, "p": P}
DARK, BODY = "241E4E", "3B3568"

prs = Presentation(HERE / "btp_ppt_182.pptx")
S = list(prs.slides)


def shp(slide, name):
    for s in slide.shapes:
        if s.name == name:
            return s
    raise KeyError(name)


def _run(template_r, text, bold=None, color=None):
    if template_r is not None:
        r = copy.deepcopy(template_r)
    else:
        r = etree.Element(f"{{{A}}}r"); etree.SubElement(r, f"{{{A}}}rPr"); etree.SubElement(r, f"{{{A}}}t")
    if r.find(f"{{{A}}}rPr") is None:
        r.insert(0, etree.Element(f"{{{A}}}rPr"))
    rpr = r.find(f"{{{A}}}rPr")
    rpr.attrib.pop("err", None)
    if bold is not None:
        rpr.set("b", "1" if bold else "0")
        if bold and color:
            for f in rpr.findall(f"{{{A}}}solidFill"):
                rpr.remove(f)
            sf = etree.Element(f"{{{A}}}solidFill")
            etree.SubElement(sf, f"{{{A}}}srgbClr", val=color)
            rpr.insert(0, sf)
    r.find(f"{{{A}}}t").text = text
    return r


def set_text(shape_or_tf, items, templates=None):
    """items: list of paragraphs; each a str or a list of (text, bold) segments.
    templates: list of indexes into the existing paragraphs to use for each new paragraph
    (default: same index, clamped to the last one)."""
    tf = shape_or_tf.text_frame if hasattr(shape_or_tf, "text_frame") else shape_or_tf
    body = tf._txBody
    old = body.findall(f"{{{A}}}p")
    tmpl = [copy.deepcopy(p) for p in old]
    for p in old:
        body.remove(p)
    for i, item in enumerate(items):
        k = templates[i] if templates else min(i, len(tmpl) - 1)
        p = copy.deepcopy(tmpl[k])
        runs = p.findall(f"{{{A}}}r")
        # prefer a run without an explicit bold for normal text, keep the first for bold
        base = runs[-1] if runs else None
        first = runs[0] if runs else None
        for ch in list(p):
            if ch.tag in (f"{{{A}}}r", f"{{{A}}}br", f"{{{A}}}fld"):
                p.remove(ch)
        end = p.find(f"{{{A}}}endParaRPr")
        segs = [(item, None)] if isinstance(item, str) else item
        for text, bold in segs:
            src = first if bold else base
            r = _run(src, text, bold=bold, color=DARK if bold else None)
            if not bold and bold is not None:
                rpr = r.find(f"{{{A}}}rPr")
                rpr.attrib.pop("b", None)
                for f in rpr.findall(f"{{{A}}}solidFill"):
                    rpr.remove(f)
            if end is not None:
                end.addprevious(r)
            else:
                p.append(r)
        body.append(p)


def space_after(shape, pts=500):
    for pPr in shape._element.iter(f"{{{A}}}pPr"):
        for old in pPr.findall(f"{{{A}}}spcAft"):
            pPr.remove(old)
        sa = etree.Element(f"{{{A}}}spcAft"); etree.SubElement(sa, f"{{{A}}}spcPts", val=str(pts))
        pPr.insert(0, sa)


def move(shape, x=None, y=None, w=None, h=None):
    if x is not None: shape.left = Inches(x)
    if y is not None: shape.top = Inches(y)
    if w is not None: shape.width = Inches(w)
    if h is not None: shape.height = Inches(h)


def footer(slide, num):
    for s in slide.shapes:
        if s.has_text_frame and s.text_frame.text.strip().isdigit() and s.top > Inches(7):
            set_text(s, [f"{num:02d}"])


def title(slide, text):
    for s in slide.shapes:
        if s.has_text_frame and s.top < Inches(0.4) and s.name.startswith("TextBox 2"):
            set_text(s, [text])
            return
    raise KeyError("title")


def remove(shape):
    el = shape._element
    el.getparent().remove(el)


# ---------------------------------------------------------------- table helper
def fill_table(gf, header, rows, widths_in, highlight_last=True, font_sizes=None):
    tbl = gf._element.find(".//a:tbl", NS)
    grid = tbl.find("a:tblGrid", NS)
    trs = tbl.findall("a:tr", NS)
    t_head, t_white, t_tint, t_high = trs[0], trs[1], trs[2], trs[-1]
    ncol = len(header)
    # rebuild grid
    gcols = grid.findall("a:gridCol", NS)
    for g in gcols:
        grid.remove(g)
    for j in range(ncol):
        g = copy.deepcopy(gcols[min(j, len(gcols) - 1)])
        g.set("w", str(int(Inches(widths_in[j]))))
        ext = g.find(".//{http://schemas.microsoft.com/office/drawing/2014/main}colId")
        if ext is not None:
            ext.set("val", str(30000 + j))
        grid.append(g)
    for tr in trs:
        tbl.remove(tr)

    def make_row(tmpl, cells, idx):
        tr = copy.deepcopy(tmpl)
        tcs = tr.findall("a:tc", NS)
        for tc in tcs:
            tr.remove(tc)
        ext = tr.find("a:extLst", NS)
        for j, val in enumerate(cells):
            tc = copy.deepcopy(tcs[min(j, len(tcs) - 1)] if j == 0 else tcs[min(max(j, 1), len(tcs) - 1)])
            tf_body = tc.find("a:txBody", NS)

            class _TF:  # tiny adapter for set_text
                _txBody = tf_body
            set_text(_TF, [val])
            if font_sizes:
                for d in tc.iter(f"{{{A}}}defRPr"):
                    d.set("sz", str(font_sizes[0] if tmpl is t_head else font_sizes[1]))
            if ext is not None:
                ext.addprevious(tc)
            else:
                tr.append(tc)
        if ext is not None:
            rid = ext.find(".//{http://schemas.microsoft.com/office/drawing/2014/main}rowId")
            if rid is not None:
                rid.set("val", str(40000 + idx))
        return tr

    tbl.append(make_row(t_head, header, 0))
    for i, r in enumerate(rows, 1):
        if highlight_last and i == len(rows):
            t = t_high
        else:
            t = t_white if i % 2 == 1 else t_tint
        tbl.append(make_row(t, r, i))
    gf.width = Inches(sum(widths_in))


def row_heights(gf, h_head, h_row):
    for i, tr in enumerate(gf._element.findall(".//a:tr", NS)):
        tr.set("h", str(int(Inches(h_head if i == 0 else h_row))))


# ---------------------------------------------------------------- new-slide helper
def clone_slide(src, keep_names):
    """New slide at the end, with copies of the named shapes of `src` (no pictures)."""
    new = prs.slides.add_slide(src.slide_layout)
    for ph in list(new.placeholders):
        remove(ph)
    bg = src._element.find("p:cSld/p:bg", NS)
    if bg is not None:
        new._element.find("p:cSld", NS).insert(0, copy.deepcopy(bg))
    tree = new.shapes._spTree
    for s in src.shapes:
        if s.name in keep_names:
            tree.append(copy.deepcopy(s._element))
    return new


def dup(slide, name, new_name=None):
    s = shp(slide, name)
    el = copy.deepcopy(s._element)
    slide.shapes._spTree.append(el)
    new = slide.shapes[-1]
    if new_name:
        new.name = new_name
    return new


# ================================================================= slide 1: title
s1 = S[0]
set_text(shp(s1, "TextBox 2"), ["AURA-MedAgents: Confidence-Gated Multi-Agent"])
set_text(shp(s1, "TextBox 3"), ["Clinical Decision-Making with Indian Large Language Models"])

# ================================================================= slide 2: motivation
s2 = S[1]
set_text(shp(s2, "Row1Head"), ["Escalation Mirrors Real Clinical Practice"])
set_text(shp(s2, "Row1Body"), ["A primary-care physician resolves routine cases alone and escalates only "
                              "uncertain ones to a team. The MAC base paper shows that a moderated "
                              "conversation between LLM doctor agents can improve diagnosis."])
set_text(shp(s2, "Row2Head"), ["Western-Only, English-Only, Today"])
set_text(shp(s2, "Row2Body"), ["MAC, MDAgents, the Catfish Agent and TeamMedAgents are built and validated "
                              "on Western LLMs (GPT-4, Claude, Gemini) and clean English text."])
set_text(shp(s2, "Row3Head"), ["Our First Port Was Costlier and Worse"])
set_text(shp(s2, "Row3Body"), ["Porting MDAgents + Catfish to Sarvam-105B cost 20–300× a single call and "
                              "scored lower (65.0% vs 95.0% for one call on the same 40 MedQA questions); "
                              "free-text outputs crashed, especially in Hindi. A new design was needed."])
set_text(shp(s2, "ImpactBody"), ["• Domestically hosted Indian LLMs cut cost and keep patient data in India.",
                                "• Hindi-capable second-opinion and triage tool for tele-health.",
                                "• Supports, not replaces, clinicians."])

# ================================================================= slide 3: problem
s3 = S[2]
set_text(shp(s3, "ProblemBody"), ["Multi-agent clinical LLM frameworks have been validated almost only with Western "
                                 "backbones on English text, and our own first transfer of them to an Indian "
                                 "backbone was both costlier and less accurate than a single model."])
set_text(shp(s3, "GapPanel1Head"), ["The Transfer Gap"])
set_text(shp(s3, "GapPanel1Body"), ["Nobody has tested whether a team of LLM doctors still helps with an Indian "
                                   "LLM, with Hindi questions, and against a modern reasoning model as the "
                                   "single-model baseline."])
set_text(shp(s3, "GapPanel2Head"), ["The Cost & Reliability Gap"])
set_text(shp(s3, "GapPanel2Body"), ["Long debates on every case cost 20–300× one call, free-text answers break "
                                   "parsers (22 of 150 Hindi answers lost), and an always-on critic breaks as "
                                   "many right answers as it fixes."])
set_text(shp(s3, "GoalBody"), ["Design a multi-agent system that runs on an Indian LLM, handles Hindi, is at least as "
                              "accurate and reliable as a single strong model, and costs close to a single call."])

# ================================================================= slide 4: gaps / positioning
s4 = S[3]
title(s4, "3. Research Gaps & Positioning")
fill_table(shp(s4, "GapsTable"),
           ["Framework", "Backbone", "When is a team used?", "Dissent Check", "RAG", "Indian Language"],
           [["MAC [1] (base paper)", "GPT-3.5, GPT-4", "Always", "No", "No", "No"],
            ["MDAgents [2]", "GPT-4(V), Gemini", "Moderator-rated complexity", "No", "No", "No"],
            ["Catfish Agent [3]", "o3-mini, GPT-4o", "Inherited", "Always on", "No", "No"],
            ["Our first architecture", "Sarvam-105B, Claude Haiku 5.5", "Moderator-rated complexity", "Always on", "No", "Hindi (IndicTrans2)"],
            ["AURA-MedAgents (this project)", "Sarvam-105B (3 configurations)", "Low self-reported confidence", "Only on disagreement", "Yes (BM25, 18 textbooks)", "Hindi: direct and translated"]],
           [2.35, 2.35, 2.25, 1.75, 1.6, 1.64])
row_heights(shp(s4, "GapsTable"), 0.5, 0.66)
set_text(shp(s4, "SynthesisBody"), ["No prior framework combines an Indian-LLM backbone and Hindi input with a team used "
                                   "only when needed, dissent only on disagreement and textbook retrieval, and none "
                                   "checks whether the team still beats a modern reasoning model alone."])

# ================================================================= slide 5: literature
s5 = S[4]
set_text(shp(s5, "TextBox 7"), ["MAC (Base Paper)"])
set_text(shp(s5, "TextBox 8"), ["• Chen et al., npj Digital Medicine 2025.",
                               "• Supervisor + 2–5 doctor agents converse until consensus (≤13 rounds).",
                               "• GPT-4: 19.65% → 34.11% on 302 rare-disease cases.",
                               "• More rounds add tokens, not accuracy.",
                               "• Western, English-only; full team on every case."])
set_text(shp(s5, "TextBox 10"), ["MDAgents & Catfish"])
set_text(shp(s5, "TextBox 11"), ["• MDAgents: routes cases to PCC, MDT or ICT by complexity.",
                                "• Its code was the base of our first architecture.",
                                "• Catfish: names silent agreement; adds a dissent agent.",
                                "• We keep it as Selective Catfish (only on disagreement)."])
set_text(shp(s5, "TextBox 13"), ["TeamMed & RAG"])
set_text(shp(s5, "TextBox 14"), ["• TeamMedAgents: teamwork theory, matches MDAgents at 2.1–7.6× fewer tokens.",
                                "• MedRAG/MIRAGE: RAG for medical QA; 18 textbooks; BM25.",
                                "• Self-Consistency: majority vote over reasoning paths."])
set_text(shp(s5, "TextBox 16"), ["Indic Stack"])
set_text(shp(s5, "TextBox 17"), ["• Sarvam-105B (reasoning) and 105b-conversations.",
                                "• Krutrim: planned, not available.",
                                "• IndicTrans2: 22 languages.",
                                "• MedQA, MedMCQA, MILU, Indic-QA."])

# ================================================================= slide 6: RQs + objectives
s6 = S[5]
title(s6, "5. Research Questions & Project Objectives")
set_text(shp(s6, "TextBox 6"), ["RQ1: Confidence-Gated Escalation",
                               "Does escalating low-confidence questions to two role-specialised agents with a "
                               "majority vote beat a single Sarvam-105B call, in English and in Hindi?"])
set_text(shp(s6, "TextBox 8"), ["RQ2: Selective Catfish",
                               "Does a critic that adjudicates only on disagreement improve accuracy?"])
set_text(shp(s6, "TextBox 10"), ["RQ3: Retrieval (RAG)",
                                "Does giving the guideline reviewer BM25 passages from medical textbooks help?"])
set_text(shp(s6, "TextBox 12"), ["RQ4: Input Language",
                                "For Hindi, read it directly or translate it back to English? How much is lost vs "
                                "the original English?"])
set_text(shp(s6, "TextBox 14"), ["Primary Objectives",
                                "Build a confidence-gated multi-agent pipeline on Sarvam with role-specialised agents, majority voting and Selective Catfish.",
                                "Add textbook retrieval (RAG) for the guideline reviewer and measure whether it helps.",
                                "Evaluate on English MedQA and Hindi MedMCQA vs single models and our earlier architecture (RQ5).",
                                "Strict protocol: dev-only tuning, frozen code, logged deviations, Rs. 1,000 budget."])

# ================================================================= slide 7: earlier architecture + lessons
s7 = S[6]
t7 = shp(s7, "TextBox 2")
set_text(t7, ["Phase 1: Earlier Architecture"])
move(t7, x=0.55, y=0.95, w=4.7)
les = dup(s5, "TextBox 8")  # bullet style from the literature slide
s7.shapes._spTree.append(les._element)
lessons = [
    "• MDAgents routing + always-on Catfish + IndicTrans2, on Sarvam-105B and Claude Haiku 5.5.",
    "• Teams did not beat one call: Sarvam 82.5% (MDAgents) and 65.0% (+ Catfish) vs 95.0% zero-shot (same 40 MedQA questions).",
    "• Cost exploded: about 61k–139k tokens per question vs about 1.3k for one call.",
    "• Free-text output crashed the recruiter and lost many Hindi answers.",
    "• Always-on dissent broke about as many right answers as it fixed.",
    "• Lessons → design rules: one cheap agent first; a team only when unsure; strict JSON; dissent only on disagreement.",
]
set_text(les, lessons)
move(les, x=0.6, y=2.15, w=4.5, h=4.8)
for d in les._element.iter(f"{{{A}}}defRPr"):
    d.set("sz", "1300")
pic7 = shp(s7, "Picture 4")

# ================================================================= slide 8 (new): AURA architecture
s_arch = clone_slide(s7, {"Rectangle 1", "TextBox 2"})
set_text(shp(s_arch, "TextBox 2"), ["AURA-MedAgents", "Architecture"], templates=[0, 0])
move(shp(s_arch, "TextBox 2"), x=0.67, y=1.0, w=4.6)
arch_h = 7.0
arch_w = arch_h * 1280 / 1720
s_arch.shapes.add_picture(str(HERE / "arch_new.png"), Inches(13.333 - arch_w - 0.35), Inches(0.25), height=Inches(arch_h))
desc = dup(s5, "TextBox 8")
s_arch.shapes._spTree.append(desc._element)
set_text(desc, ["• Stage 1 (Sarvam-105B, low effort) answers every question with a confidence.",
                "• Valid and confidence ≥ 0.92 → accept (about 4 in 5 English questions).",
                "• Otherwise Agent A (differential diagnosis) and Agent B (guideline reviewer) answer independently.",
                "• Majority vote; Selective Catfish adjudicates only disagreements.",
                "• All agents return JSON; RAG modes give Agent B top-3 textbook passages."])
move(desc, x=0.75, y=2.35, w=4.9, h=4.4)
for d in desc._element.iter(f"{{{A}}}defRPr"):
    d.set("sz", "1400")

# ================================================================= slide 9: input language conditions
s8 = S[7]
title(s8, "7. Input Language Conditions")
set_text(shp(s8, "TextBox 6"), ["A. Original English (Control)", "Real MedMCQA English question.",
                               "Best case, no translation.", "Measures the loss from the Hindi round trip."])
set_text(shp(s8, "TextBox 8"), ["B. Hindi → English", "English → Hindi → English with IndicTrans2.",
                               "What a translation layer would hand to an English-reasoning system."])
set_text(shp(s8, "TextBox 10"), ["C. Direct Hindi", "Hindi question sent straight to Sarvam.",
                                "No pre-translation.", "Tests the backbone’s own Hindi ability."])
set_text(shp(s8, "TextBox 12"), ["Controlled Evaluation Procedure",
                                "The same 150 MedMCQA questions are used in all three forms, so every comparison is paired.",
                                "IndicTrans2 distilled 200M (beam 5) translated each question and option offline; round-trip chrF++ was 68.65.",
                                "Sarvam kept JSON keys and option letters in English when reading Hindi, so every multi-agent answer was parsed."])

# ================================================================= slide 10: agents, vote, catfish
s9 = S[8]
title(s9, "8. Agents, Majority Vote & Selective Catfish")
set_text(shp(s9, "TextBox 6"), ["Stage 1: Independent Assessment", "Sarvam-105B, low reasoning effort.",
                               "Answers every question in JSON.", "Accepted if valid and confidence ≥ 0.92."])
set_text(shp(s9, "TextBox 8"), ["Agent A: Differential Diagnosis", "Sarvam-105B, medium effort.",
                               "Rules each option in or out.", "Answers without seeing stage 1."])
set_text(shp(s9, "TextBox 10"), ["Agent B: Guideline Reviewer", "sarvam-105b-conversations (non-reasoning).",
                                "Checks against guidelines.", "RAG modes: top-3 BM25 textbook passages."])
set_text(shp(s9, "TextBox 12"), ["Majority Vote", "Combines the three valid answers.",
                                "Ties: Agent A > stage 1 > Agent B.", "Independent opinions: less correlated errors than a debate.",
                                "Used directly in adaptive and rag modes."])
set_text(shp(s9, "TextBox 14"), ["Purpose of Selective Catfish", "Runs only when the three disagree or one failed.",
                                "Sees every opinion with role, confidence and explanation.",
                                "Challenges competing diagnoses and picks the final answer.",
                                "Silent when the team agrees: cannot overturn a unanimous answer."])

# ================================================================= slide 11: workflow
s10 = S[9]
steps = ["Read the question: English, direct Hindi, or Hindi→English (IndicTrans2).",
         "Stage 1 returns JSON: answer, confidence, explanation.",
         "Gate: valid and confidence ≥ 0.92 → accept the answer and stop.",
         "Otherwise escalate: Agents A and B answer independently (B gets passages in RAG modes).",
         "Majority vote over stage 1, A and B (ties A > stage 1 > B).",
         "If they disagree or one failed, Selective Catfish adjudicates (Catfish modes).",
         "Output JSON: answer, confidence, explanation, evidence IDs, source agent.",
         "Log every call, tokens and rupee cost; reuse identical calls from a cache."]
for k, name in enumerate(["TextBox 6", "TextBox 8", "TextBox 10", "TextBox 12", "TextBox 14", "TextBox 16", "TextBox 18", "TextBox 20"]):
    set_text(shp(s10, name), [f"Step {k + 1}", steps[k]])

# ================================================================= slide 12: datasets & design
s11 = S[10]
set_text(shp(s11, "TextBox 7"), ["• US licensing-exam MCQs, 4 options.",
                                "• 150 test questions (the same 150 as the earlier architecture) + 30 dev questions."])
set_text(shp(s11, "TextBox 10"), ["• Indian AIIMS / NEET-PG MCQs (194k in total).",
                                 "• 150 test + 30 dev questions, each in original English, Hindi and Hindi→English."])
set_text(shp(s11, "TextBox 13"), ["• Sarvam-105B, low / medium effort",
                                 "• sarvam-105b-conversations",
                                 "• Sarvam-30B, Krutrim unavailable"])
set_text(shp(s11, "TextBox 16"), ["• Original English", "• Hindi → English", "• Direct Hindi"])
set_text(shp(s11, "TextBox 19"), ["• 3 single-model baselines", "• adaptive (gate + vote)",
                                 "• vs earlier MDAgents runs"])
set_text(shp(s11, "TextBox 21"), ["Catfish & RAG"])
set_text(shp(s11, "TextBox 22"), ["• full_norag: + Catfish", "• rag: + BM25 passages", "• full: both (7 modes)"])

# ================================================================= slide 13: metrics
s12 = S[11]
set_text(shp(s12, "Card 1 Text"), ["Diagnostic Accuracy", "Accuracy with 95% Wilson intervals; an invalid answer counts as wrong."])
set_text(shp(s12, "Card 2 Text"), ["Paired Significance", "Exact McNemar test on identical questions, incl. old vs new."])
set_text(shp(s12, "Card 3 Text"), ["Escalation & Catfish", "Escalation rate, agent agreement; Catfish ran / fixed / broke."])
set_text(shp(s12, "Card 4 Text"), ["Language Impact", "Same 150 questions: English vs Hindi→English vs direct Hindi."])
set_text(shp(s12, "Card 5 Text"), ["Efficiency", "Calls, tokens (incl. hidden reasoning) and Rs. per question."])

# ================================================================= RESULTS slides (new)
base_keep = {"Rectangle 1", "TextBox 2", "Rectangle 4", "TextBox 5"}


def results_slide(ttl):
    s = clone_slide(s4, base_keep)
    title(s, ttl)
    return s


# --- R1: accuracy table
r1 = results_slide("13. Results: Accuracy on 150 Test Questions")
gf = copy.deepcopy(shp(s4, "GapsTable")._element)
r1.shapes._spTree.append(gf)
tbl1 = r1.shapes[-1]
fill_table(tbl1, ["Mode", "MedQA (English)", "MedMCQA Hindi→English", "MedMCQA Direct Hindi"],
           [["s105low (stage 1 alone)", "89.3 [83.4, 93.3]", "70.7 [62.9, 77.4]*", "76.0 [68.6, 82.1]*"],
            ["sarvam105 (single, medium)", "89.3 [83.4, 93.3]", "70.0 [62.2, 76.8]", "70.7 [62.9, 77.4]"],
            ["s105conv (single, non-reasoning)", "72.0 [64.3, 78.6]", "–", "–"],
            ["adaptive", "90.0 [84.2, 93.8]", "71.3 [63.6, 78.0]", "76.7 [69.3, 82.7]"],
            ["rag", "90.0 [84.2, 93.8]", "71.3 [63.6, 78.0]", "–"],
            ["full", "90.0 [84.2, 93.8]", "72.7 [65.0, 79.2]", "–"],
            ["full_norag (+ Selective Catfish)", "90.0 [84.2, 93.8]", "73.3 [65.7, 79.8]", "76.7 [69.3, 82.7]"]],
           [3.6, 2.78, 2.78, 2.78], font_sizes=(1200, 1150))
move(tbl1, x=0.7, y=1.1)
row_heights(tbl1, 0.45, 0.43)
note = dup(s4, "SynthesisLabel")
r1.shapes._spTree.append(note._element)
set_text(note, ["Accuracy % [95% Wilson CI]. *Stage-1 calls of the adaptive run. – = not run. Original-English MedMCQA (sarvam105): 75.3%."])
move(note, x=0.7, y=4.75, w=9.5)
for d in note._element.iter(f"{{{A}}}defRPr"):
    d.set("sz", "1000"); d.set("b", "0")
# key findings panel (copy GoalPanel style from slide 3)
for nm in ("GoalPanel", "GoalLabel", "GoalBody"):
    r1.shapes._spTree.append(copy.deepcopy(shp(s3, nm)._element))
move(shp(r1, "GoalPanel"), x=0.7, y=5.15, w=11.94, h=1.8)
move(shp(r1, "GoalLabel"), x=0.9, y=5.25)
set_text(shp(r1, "GoalLabel"), ["RQ1: KEY FINDINGS"])
gb = shp(r1, "GoalBody")
move(gb, x=0.9, y=5.6, w=11.5, h=1.3)
set_text(gb, ["English: 135/150 vs 134/150 for the best single model (5 wins / 4 losses vs sarvam105, p = 1.0); 27 / 0 vs s105conv (p < 0.0001). Only 20.7% of questions escalated.",
              "Direct Hindi: 115 vs 106 for sarvam105 (17 / 8, p = 0.11), but stage 1 alone already scored 114. Hindi→English: 110 vs 105 (p = 0.30).",
              "Every multi-agent run gave a valid answer on all 150 questions; single models left 2–3 unanswered. No gain over one model is significant at n = 150."],
         templates=[0, 0, 0])
for d in gb._element.iter(f"{{{A}}}defRPr"):
    d.set("sz", "1200")
space_after(gb, 400)

# --- R2: escalation + Catfish + RAG
r2 = results_slide("14. Results: Escalation, Selective Catfish & RAG")
r2.shapes.add_picture(str(FIGS / "escalation_breakdown.png"), Inches(0.6), Inches(1.05), width=Inches(6.3))
gf2 = copy.deepcopy(shp(s4, "GapsTable")._element)
r2.shapes._spTree.append(gf2)
tbl2 = r2.shapes[-1]
fill_table(tbl2, ["Test set", "Catfish ran", "Fixed", "Broke", "p"],
           [["MedQA", "14 / 150 (9.3%)", "0", "0", "1.0"],
            ["Hindi→English", "39 / 150 (26.0%)", "4", "1", "0.38"],
            ["Direct Hindi", "26 / 150 (17.3%)", "1", "1", "1.0"]],
           [1.6, 1.75, 0.75, 0.75, 0.75], highlight_last=False, font_sizes=(1200, 1150))
move(tbl2, x=7.2, y=1.1)
row_heights(tbl2, 0.45, 0.45)
for nm in ("GapPanel1", "GapPanel1Tag", "GapPanel1Head", "GapPanel1Body", "GapPanel2", "GapPanel2Tag", "GapPanel2Head", "GapPanel2Body"):
    r2.shapes._spTree.append(copy.deepcopy(shp(s3, nm)._element))
# panel 1: escalation (under the figure); panel 2: RAG (under the table)
for nm, (x, y) in {"GapPanel1": (0.7, 3.75), "GapPanel1Tag": (0.88, 3.87), "GapPanel1Head": (0.88, 4.27), "GapPanel1Body": (0.88, 4.65),
                   "GapPanel2": (7.2, 3.25), "GapPanel2Tag": (7.38, 3.37), "GapPanel2Head": (7.38, 3.77), "GapPanel2Body": (7.38, 4.15)}.items():
    move(shp(r2, nm), x=x, y=y)
move(shp(r2, "GapPanel1"), w=6.2, h=2.6)
move(shp(r2, "GapPanel1Body"), w=5.85, h=1.3)
move(shp(r2, "GapPanel2"), w=5.45, h=3.1)
move(shp(r2, "GapPanel2Head"), w=5.1)
move(shp(r2, "GapPanel2Body"), w=5.1, h=2.7)
set_text(shp(r2, "GapPanel1Tag"), ["ESCALATION"])
set_text(shp(r2, "GapPanel1Head"), ["Adapts to Difficulty"])
set_text(shp(r2, "GapPanel1Body"), ["Escalated 20.7% of English, 28.7% of direct-Hindi and 46.0% of Hindi→English questions: the noisier the input, the less confident stage 1 and the more the agents disagreed."])
set_text(shp(r2, "GapPanel2Tag"), ["RQ2 + RQ3"])
set_text(shp(r2, "GapPanel2Head"), ["Catfish Helps a Little; RAG Does Not"])
set_text(shp(r2, "GapPanel2Body"), ["Catfish fixed 4 and broke 1 on Hindi→English (not significant), and changed nothing in net elsewhere; it can no longer overturn a unanimous answer.",
                                   "RAG: identical answers on MedQA; 1 / 1 and 2 / 3 on Hindi→English. Agent B never cited a passage (25 of 69 right with passages vs 30 of 69 without)."],
         templates=[0, 0])
for nm in ("GapPanel1Body", "GapPanel2Body"):
    for d in shp(r2, nm)._element.iter(f"{{{A}}}defRPr"):
        d.set("sz", "1300")
    space_after(shp(r2, nm), 500)

# --- R3: language + cost
r3 = results_slide("15. Results: Hindi Input & Cost")
gf3 = copy.deepcopy(shp(s4, "GapsTable")._element)
r3.shapes._spTree.append(gf3)
tbl3 = r3.shapes[-1]
fill_table(tbl3, ["Mode", "Original English", "Hindi→English", "Direct Hindi", "Paired tests (wins / losses, p)"],
           [["s105low", "–", "106", "114", "direct vs translated 16 / 8, p = 0.15"],
            ["sarvam105", "113", "105", "106", "English vs translated 15 / 7, p = 0.13"],
            ["full_norag", "–", "110", "115", "direct vs translated 14 / 9, p = 0.40"]],
           [1.9, 1.75, 1.75, 1.6, 4.9], font_sizes=(1200, 1200))
move(tbl3, x=0.7, y=1.1)
row_heights(tbl3, 0.45, 0.45)
cap3 = dup(s4, "SynthesisLabel")
r3.shapes._spTree.append(cap3._element)
set_text(cap3, ["Correct answers out of the same 150 MedMCQA questions read in three forms."])
move(cap3, x=0.7, y=3.0, w=9)
for d in cap3._element.iter(f"{{{A}}}defRPr"):
    d.set("sz", "1000"); d.set("b", "0")
# three findings rows using the numbered-circle style of slide 2
rows3 = [("Direct Hindi ≥ Translating Back", "Reading Hindi directly was as good as or better than Hindi→English in every mode (not significant)."),
         ("The Round Trip Costs ~5 Points", "113 → 105 for sarvam105 vs the original English; e.g. “batwing sign” became “batting sign”."),
         ("Dental Is the Weak Spot", "15/33 dental vs 98/117 other subjects (original English); full_norag on direct Hindi did best (19/33).")]
for k, (h, b) in enumerate(rows3):
    y = 3.5 + k * 1.15
    for nm, nn in (("NumCircle1", f"N{k}"), ("Row1Head", f"H{k}"), ("Row1Body", f"B{k}")):
        el = copy.deepcopy(shp(s2, nm)._element)
        r3.shapes._spTree.append(el)
        r3.shapes[-1].name = nn
    move(shp(r3, f"N{k}"), x=0.7, y=y)
    move(shp(r3, f"H{k}"), x=1.37, y=y)
    move(shp(r3, f"B{k}"), x=1.37, y=y + 0.36, w=6.8)
    set_text(shp(r3, f"N{k}"), [str(k + 1)])
    set_text(shp(r3, f"H{k}"), [h])
    set_text(shp(r3, f"B{k}"), [b])
for nm in ("StatPanel", "Stat1Num", "Stat1Label", "Divider1", "Stat2Num", "Stat2Label", "Divider2", "ImpactHead", "ImpactBody"):
    r3.shapes._spTree.append(copy.deepcopy(shp(s2, nm)._element))
dy = 3.35 - 0.81
for nm in ("StatPanel", "Stat1Num", "Stat1Label", "Divider1", "Stat2Num", "Stat2Label", "Divider2", "ImpactHead", "ImpactBody"):
    sh = shp(r3, nm)
    sh.top = sh.top + Inches(dy) - Inches(0.0)
move(shp(r3, "StatPanel"), h=3.65)
move(shp(r3, "Stat1Num"), y=3.45)
move(shp(r3, "Stat1Label"), y=4.25)
move(shp(r3, "Divider1"), y=4.72)
move(shp(r3, "Stat2Num"), y=4.8)
move(shp(r3, "Stat2Label"), y=5.6)
remove(shp(r3, "Divider2")); remove(shp(r3, "ImpactHead")); remove(shp(r3, "ImpactBody"))
set_text(shp(r3, "Stat1Num"), ["Rs. 0.13–0.20"])
set_text(shp(r3, "Stat1Label"), ["per question: 1.5–2.2× one Sarvam call"])
set_text(shp(r3, "Stat2Num"), ["Rs. 157.20"])
set_text(shp(r3, "Stat2Label"), ["whole project, 1,933 API calls (cap Rs. 1,000)"])
for nm in ("Stat1Num", "Stat2Num"):
    for d in shp(r3, nm)._element.iter(f"{{{A}}}defRPr"):
        d.set("sz", "3200")

# --- R4: old vs new
r4 = results_slide("16. Results: Earlier vs New Architecture (RQ5)")
r4.shapes.add_picture(str(FIGS / "old_vs_new.png"), Inches(0.6), Inches(1.0), width=Inches(6.6))
gf4 = copy.deepcopy(shp(s4, "GapsTable")._element)
r4.shapes._spTree.append(gf4)
tbl4 = r4.shapes[-1]
fill_table(tbl4, ["New full_norag vs earlier run", "n", "New / old", "W / L", "p"],
           [["Sarvam MDAgents + Catfish", "40", "39 / 26", "14 / 1", "0.001"],
            ["Sarvam MDAgents", "40", "39 / 33", "7 / 1", "0.070"],
            ["Sarvam zero-shot", "150", "135 / 133", "6 / 4", "0.75"],
            ["Haiku MDAgents + Catfish", "150", "135 / 124", "16 / 5", "0.027"],
            ["Haiku MDAgents", "150", "135 / 126", "16 / 7", "0.093"],
            ["Haiku zero-shot", "150", "135 / 130", "10 / 5", "0.30"]],
           [2.25, 0.55, 1.05, 0.8, 0.7], highlight_last=False, font_sizes=(1100, 1050))
move(tbl4, x=7.45, y=1.05)
row_heights(tbl4, 0.42, 0.38)
for nm in ("GoalPanel", "GoalLabel", "GoalBody"):
    r4.shapes._spTree.append(copy.deepcopy(shp(s3, nm)._element))
move(shp(r4, "GoalPanel"), x=0.7, y=4.75, w=11.94, h=1.65)
move(shp(r4, "GoalLabel"), x=0.9, y=4.85)
set_text(shp(r4, "GoalLabel"), ["WHAT CHANGED"])
g4 = shp(r4, "GoalBody")
move(g4, x=0.9, y=5.2, w=11.5, h=1.6)
set_text(g4, ["Accuracy: significantly better than the earlier full system with both backbones (p = 0.027 and 0.001).",
              "Cost: 2,577–2,918 tokens per question vs 60,858–291,800 (1/20 to 1/100); Rs. 0.15 vs Rs. 2.04–4.24.",
              "Reliability: a valid answer on every question; the earlier system lost answers to crashes and Hindi-script labels."],
         templates=[0, 0, 0])
for d in g4._element.iter(f"{{{A}}}defRPr"):
    d.set("sz", "1250")
space_after(g4, 400)
cap4 = dup(s4, "SynthesisLabel")
r4.shapes._spTree.append(cap4._element)
set_text(cap4, ["Same 150 English MedQA questions. Hatched: earlier Sarvam team runs covered only the first 40."])
move(cap4, x=0.7, y=4.25, w=6.5)
for d in cap4._element.iter(f"{{{A}}}defRPr"):
    d.set("sz", "1000"); d.set("b", "0")

# ================================================================= platform & limitations
s13 = S[12]
title(s13, "17. Development Platform, Scope & Limitations")
set_text(shp(s13, "TextBox 6"), ["Development Stack", "Python 3.12, Apple M1 (8 GB)",
                                "~160 lines of plain Python",
                                "Sarvam API: 105b, 105b-conv.",
                                "IndicTrans2 200M on CPU"])
set_text(shp(s13, "TextBox 8"), ["Evaluation Stack", "Wilson CIs, exact McNemar tests",
                                "JSON parser with fallbacks and retries",
                                "Call cache, cost ledger, Rs. 1,000 cap",
                                "Code freeze by SHA-256 (c5b25da4…)"])
set_text(shp(s13, "TextBox 10"), ["Scope & Limitations", "Text-only MCQs, 150 per set",
                                 "Sarvam-only agents",
                                 "Machine-translated Hindi",
                                 "One run each; prices provisional"])

# ================================================================= conclusion
s14 = S[13]
title(s14, "18. Conclusion & Future Work")
set_text(shp(s14, "Conclusion Text"), [
    [("Conclusion:", None)],
    [("Lessons applied. ", True), ("The first port (MDAgents + Catfish) was costly and less accurate; AURA-MedAgents uses the team sparingly with JSON outputs.", False)],
    [("Accuracy. ", True), ("90.0% English, 76.7% direct Hindi, 73.3% Hindi→English: matches or slightly beats the best single model, valid answer every time.", False)],
    [("Old vs new. ", True), ("Significantly better than the earlier system at 1/20–1/100 of its tokens; whole project Rs. 157.20.", False)],
    [("Honest negatives. ", True), ("RAG and translating to English did not help; no gain over one model was significant at n = 150.", False)]])
set_text(shp(s14, "Future Work Text"), ["Future Work",
                                       "01  Larger test sets (500–1,000), repeated runs",
                                       "02  A second Indian LLM (e.g. Krutrim) for Agent B",
                                       "03  Better retrieval: hybrid, ICMR guidelines",
                                       "04  Confidence + agreement as a referral signal",
                                       "05  Clinician-written Hindi, more languages, speech",
                                       "06  Open-ended diagnosis; clinician evaluation"])
set_text(shp(s14, "Takeaway Text"), ["FINAL TAKEAWAY",
                                    "A cheap, confidence-gated design that reads Hindi directly and knows when to ask for a second opinion is a better foundation for Indian-language clinical decision support than large, always-on agent teams."])

# ================================================================= references
s15 = S[14]
title(s15, "19. References")
refs = [
    "[1] X. Chen et al., “Enhancing diagnostic capability with multi-agents conversational large language models,” npj Digital Medicine, vol. 8, art. 159, 2025. (Base paper)",
    "[2] Y. Kim et al., “MDAgents: An Adaptive Collaboration of LLMs for Medical Decision-Making,” NeurIPS, vol. 37, 2024.",
    "[3] Y. Wang et al., “Silence is Not Consensus: Disrupting Agreement Bias in Multi-Agent LLMs via Catfish Agent for Clinical Decision Making,” arXiv:2505.21503, 2025.",
    "[4] P. Mishra, M. Arvan and M. Zalake, “TeamMedAgents: Pareto-Efficient Multi-Agent Medical Reasoning Through Teamwork Theory,” arXiv:2508.08115, 2026.",
    "[5] X. Tang et al., “MedAgents: LLMs as Collaborators for Zero-shot Medical Reasoning,” Findings of ACL, 2024.",
    "[6] X. Wang et al., “Self-Consistency Improves Chain of Thought Reasoning in Language Models,” ICLR, 2023.",
    "[7] G. Xiong et al., “Benchmarking Retrieval-Augmented Generation for Medicine,” Findings of ACL, 2024.",
    "[8] S. Robertson and H. Zaragoza, “The Probabilistic Relevance Framework: BM25 and Beyond,” FnTIR, 2009.",
    "[9] Q. Wu et al., “AutoGen: Enabling Next-Gen LLM Applications via Multi-Agent Conversation,” arXiv:2308.08155, 2023.",
    "[10] D. Jin et al., “What Disease Does This Patient Have? …,” Applied Sciences, 11(14), 6421, 2021.",
    "[11] A. Pal et al., “MedMCQA: A Large-Scale Multi-Subject Multi-Choice Dataset for Medical Domain QA,” CHIL, 2022.",
    "[12] J. Gala et al., “IndicTrans2: Towards High-Quality and Accessible MT Models for all 22 Scheduled Indian Languages,” arXiv:2305.16307, 2023.",
    "[13] Sarvam AI, “Sarvam-1: A 2B Parameter Language Model for 10 Indian Languages,” Technical Blog, 2024.",
    "[14] Krutrim AI Labs, “Krutrim LLM: Multilingual Foundational Model for over a Billion People,” arXiv:2502.09642, 2025.",
    "[15] S. Verma et al., “MILU: A Multi-task Indic Language Understanding Benchmark,” NAACL, 2025.",
    "[16] T. Shang et al., “DynamiCare: A Dynamic Multi-Agent Framework for Interactive and Open-Ended Medical Decision-Making,” arXiv:2507.02616, 2025.",
    "[17] Z. Ge et al., “ClinicalAgents: Multi-Agent Orchestration for Clinical Decision Making with Dual-Memory,” ACM SIGKDD, 2026.",
    "[18] B. Al Jorf and F. E. Shamout, “AgentRx: A Benchmark Study of LLM Agents for Multimodal Clinical Prediction Tasks,” CHIL, 2026.",
    "[19] A. K. Singh et al., “Indic QA Benchmark …,” Findings of NAACL, 2025.",
    "[20] Sarvam AI, “Sarvam API documentation: chat completions,” docs.sarvam.ai, accessed Dec. 2026.",
    "[21] M. Popović, “chrF++: words helping character n-grams,” WMT, 2017.",
    "[22] Q. McNemar, “Note on the sampling error of the difference between correlated proportions or percentages,” Psychometrika, 1947.",
    "[23] E. B. Wilson, “Probable inference, the law of succession, and statistical inference,” JASA, 1927.",
]
set_text(shp(s15, "TextBox 6"), refs[:11], templates=[0] * 11)
set_text(shp(s15, "TextBox 8"), refs[11:], templates=[0] * 12)
for nm in ("TextBox 6", "TextBox 8"):
    for el in shp(s15, nm)._element.iter():
        if el.tag in (f"{{{A}}}defRPr", f"{{{A}}}rPr") and el.get("sz"):
            el.set("sz", "1000")

# ================================================================= order + footers
ids = prs.slides._sldIdLst
items = list(ids)
# current order: 0..15 original, then 16 arch, 17 r1, 18 r2, 19 r3, 20 r4
order = [0, 1, 2, 3, 4, 5, 16, 7, 8, 9, 10, 11, 17, 18, 19, 20, 12, 13, 14, 15]  # slide 6 (Phase 1 earlier architecture) dropped
for el in items:
    ids.remove(el)
for k in order:
    ids.append(items[k])
prs.part.drop_rel(items[6].get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"))

slides = list(prs.slides)
for n, s in enumerate(slides, 1):
    footer(s, n)
# renumber titles "N. ..." as (slide number - 1), so the two picture slides count too
for n, s_ in enumerate(slides, 1):
    for sh in s_.shapes:
        if sh.has_text_frame and sh.name == "TextBox 2" and sh.top < Inches(0.4):
            t = sh.text_frame.text.strip()
            if t.split(".")[0].isdigit():
                set_text(sh, [f"{n - 1}. {t.split('. ', 1)[1]}"])
            break
# unique shape ids per slide (copied shapes keep their source ids)
for s_ in slides:
    for k, c in enumerate(s_._element.iter(f"{{{P}}}cNvPr"), 2):
        c.set("id", str(k))

out = HERE / "btp_ppt_182_updated.pptx"
prs.save(out)
print("saved", out, len(slides), "slides")
