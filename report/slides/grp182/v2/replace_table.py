"""Slide 16 of Grp182_PPT.pptx: replace the paired table with Table 4.5 of the report."""
from pathlib import Path
HERE = Path(__file__).resolve().parent
src = (HERE.parent / "update_deck.py").read_text()
helpers = src[: src.index("# ================================================================= slide 1")]
g = {"__file__": str(HERE.parent / "update_deck.py")}
exec(helpers, g)  # loads helper functions (set_text, fill_table, row_heights, move, shp, ...)
from pptx import Presentation
from pptx.util import Inches
prs = Presentation(HERE / "Grp182_PPT.pptx")
s = prs.slides[15]
tbl = g["shp"](s, "GapsTable")
g["fill_table"](tbl,
    ["Arch.", "System", "n", "Accuracy [95% CI]", "Tokens/q", "Rs./q"],
    [["Earlier", "Sarvam-105B zero-shot", "150", "88.7 [82.6, 92.8]", "1,278", "0.07"],
     ["Earlier", "Sarvam-105B MDAgents", "40", "82.5 [68.0, 91.3]", "60,858", "2.04"],
     ["Earlier", "Sarvam-105B MDAgents + Catfish", "40", "65.0 [49.5, 77.9]", "139,420", "4.24"],
     ["Earlier", "Claude Haiku 5.5 zero-shot", "150", "86.7 [80.3, 91.2]", "952", "–"],
     ["Earlier", "Claude Haiku 5.5 MDAgents", "150", "84.0 [77.3, 89.0]", "28,088", "–"],
     ["Earlier", "Claude Haiku 5.5 MDAgents + Catfish", "150", "82.7 [75.8, 87.9]", "291,800", "–"],
     ["New", "s105low (stage 1 alone)", "150", "89.3 [83.4, 93.3]", "1,724", "0.09"],
     ["New", "adaptive", "150", "90.0 [84.2, 93.8]", "2,577", "0.13"],
     ["New", "full_norag (+ Selective Catfish)", "150", "90.0 [84.2, 93.8]", "2,918", "0.15"]],
    [0.62, 1.93, 0.42, 1.2, 0.68, 0.5], font_sizes=(900, 850))
g["move"](tbl, x=7.45, y=1.0)
g["row_heights"](tbl, 0.3, 0.3)
prs.save(HERE / "Grp182_PPT_updated.pptx")
print("saved")
