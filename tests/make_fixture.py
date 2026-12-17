"""Create a realistic fixture: a small paper PDF with real captions, a zh-CN
template with a starting deck, and a figure image."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.util import Inches, Pt

work = Path(sys.argv[1])
work.mkdir(parents=True, exist_ok=True)

# ---------- 1. figure image ----------
img = work / "fig2b.png"
im = Image.new("RGB", (1400, 900), "white")
d = ImageDraw.Draw(im)
for i in range(7):
    d.rectangle([110 + i * 175, 760 - i * 70, 165 + i * 175, 760],
                fill=(40, 70, 140))
d.text((120, 820), "Reaction coordinate", fill="black")
im.save(img)

# ---------- 2. paper PDF with captions ----------
try:
    import fitz  # pymupdf
except ImportError:
    fitz = None

pages_text = [
    ("Introduction", "",
     "Catalytic site reconstruction governs activity but is rarely observed "
     "directly. Existing models predict a flat active site."),
    ("Results: operando imaging", "图 2b 原位 STEM 序列显示活性位点在反应中重构",
     "The binding energy is 3.2 kcal/mol, consistent with the literature "
     "benchmark of 3.2 kcal/mol. Panel (b) shows the operando sequence."),
    ("Table and discussion", "表 1 三种条件下的活化能",
     "Under condition A the barrier is 3.2 kcal/mol; under condition B it is "
     "5.1 kcal/mol. We assume a rigid substrate throughout."),
]
pdf_path = work / "paper.pdf"
if fitz:
    doc = fitz.open()
    for head, cap, body in pages_text:
        page = doc.new_page()
        y = 72
        page.insert_text((72, y), head, fontsize=16)
        y += 40
        for line in [cap] if cap else []:
            page.insert_text((72, y), line, fontsize=11)
            y += 24
        for i in range(0, len(body), 70):
            page.insert_text((72, y), body[i:i + 70], fontsize=11)
            y += 18
        # a visible "figure" block on page 2
        if "图 2b" in (cap or ""):
            page.draw_rect(fitz.Rect(72, 180, 520, 420), color=(0.2, 0.3, 0.6),
                           fill=(0.85, 0.9, 0.98))
            page.insert_text((90, 300), "figure artwork area", fontsize=12)
    doc.save(str(pdf_path))
    doc.close()
    print("pdf:", pdf_path, "pages:", len(pages_text))
else:
    print("pymupdf missing: no fixture pdf")

# ---------- 3. zh-CN template with starting deck ----------
tpl = work / "template.pptx"
prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
names = ["标题幻灯片", "标题和内容", "节标题", "两栏内容", "仅标题", "空白"]
for lay, name in zip(prs.slide_layouts, names):
    lay.name = name
s = prs.slides.add_slide(prs.slide_layouts[0])
s.shapes.title.text = "【起始稿】模板示例页"
s.placeholders[1].text = "单位 / 会议页脚"
s2 = prs.slides.add_slide(prs.slide_layouts[1])
s2.shapes.title.text = "【起始稿】第二页"
s2.placeholders[1].text = "起始稿正文，应在改编时替换。"
prs.save(tpl)
print("template:", tpl, "starting slides: 2")
print("OK")