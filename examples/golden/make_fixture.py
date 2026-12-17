"""Regenerate the golden example's local fixture (no binaries are shipped).

The submission package may contain text files only, so the synthetic paper, the
zh-CN template and the figure PNG are produced here instead of being committed.

Usage: python3 examples/golden/make_fixture.py
Writes: examples/golden/fixture/{paper.pdf,template.pptx,fig2b.png}
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIX = HERE / "fixture"
ROOT = HERE.parent.parent


def make_pdf():
    subprocess.run([sys.executable, str(ROOT / "tests" / "make_pdf.py"),
                    str(FIX / "paper.pdf")], check=True)


def make_template():
    from pptx import Presentation
    from pptx.util import Inches
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    for lay, name in zip(prs.slide_layouts,
                         ["标题幻灯片", "标题和内容", "节标题",
                          "两栏内容", "仅标题", "空白"]):
        lay.name = name
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = "【起始稿】模板示例页"
    s.placeholders[1].text = "单位 / 会议页脚"
    s2 = prs.slides.add_slide(prs.slide_layouts[1])
    s2.shapes.title.text = "【起始稿】第二页"
    s2.placeholders[1].text = "起始稿正文，应在改编时替换。"
    prs.save(FIX / "template.pptx")


def make_figure():
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1400, 900), "white")
    d = ImageDraw.Draw(im)
    for i in range(7):
        d.rectangle([110 + i * 175, 760 - i * 70, 165 + i * 175, 760],
                    fill=(40, 70, 140))
    d.text((120, 830), "Reaction coordinate", fill="black")
    im.save(FIX / "fig2b.png")


if __name__ == "__main__":
    FIX.mkdir(parents=True, exist_ok=True)
    make_pdf()
    make_template()
    make_figure()
    print(f"fixture regenerated in {FIX}")
    print("  paper.pdf, template.pptx, fig2b.png")