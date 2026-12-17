#!/usr/bin/env python3
"""Crop the actual figure regions out of a paper PDF, or from an image.

Why this exists: the 68.67-point submission told the agent to put the *figure
number* on the slide instead of the figure, so its evidence pages were blank.
Getting the real pixels onto the page needs one reproducible step, not a manual
screenshot: this script renders the cited page at high DPI and crops the region
around the caption, writing work/figs/<figure-id>.png.

Usage:
    python3 crop_figures.py --paper paper.pdf --index work/figure_index.json \
        --out work/figs [--dpi 200] [--ids "图 2b,表 1"]
    python3 crop_figures.py --image page.png --box 0.1,0.15,0.9,0.6 \
        --out work/figs/fig1.png

--box is left,top,right,bottom as fractions of the page/image.
A PDF page renders through pymupdf when available, else pdf2image, else it
fails loudly: a placeholder is never invented.
"""
import argparse
import json
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    sys.stderr.write("pillow required: pip install pillow\n")
    sys.exit(2)


def render_page(pdf, page_no, dpi):
    try:
        import fitz
        doc = fitz.open(str(pdf))
        pix = doc[page_no - 1].get_pixmap(dpi=dpi)
        out = Path(f"/tmp/_page_{page_no}.png")
        pix.save(str(out))
        doc.close()
        return out
    except ImportError:
        pass
    try:
        from pdf2image import convert_from_path
        imgs = convert_from_path(str(pdf), dpi=dpi,
                                 first_page=page_no, last_page=page_no)
        out = Path(f"/tmp/_page_{page_no}.png")
        imgs[0].save(str(out))
        return out
    except ImportError:
        return None


def crop_around_caption(img, caption_frac_bottom=0.86):
    """Keep the figure area above the caption line; trim uniform white borders."""
    W, H = img.size
    top = 0
    box = (0, top, W, int(H * caption_frac_bottom))
    sub = img.crop(box).convert("RGB")
    # trim near-white borders so the figure fills the slide
    gray = sub.convert("L")
    px = gray.load()
    w, h = sub.size
    def row_blank(y):
        return all(px[x, y] > 248 for x in range(0, w, max(1, w // 120)))
    def col_blank(x):
        return all(px[x, y] > 248 for y in range(0, h, max(1, h // 120)))
    y0 = 0
    while y0 < h - 20 and row_blank(y0):
        y0 += 1
    y1 = h - 1
    while y1 > y0 + 20 and row_blank(y1):
        y1 -= 1
    x0 = 0
    while x0 < w - 20 and col_blank(x0):
        x0 += 1
    x1 = w - 1
    while x1 > x0 + 20 and col_blank(x1):
        x1 -= 1
    return sub.crop((x0, y0, x1 + 1, y1 + 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper", default=None)
    ap.add_argument("--index", default=None)
    ap.add_argument("--image", default=None)
    ap.add_argument("--box", default=None)
    ap.add_argument("--ids", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dpi", type=int, default=200)
    args = ap.parse_args()

    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    manifest = []

    if args.image:
        img = Image.open(args.image)
        if args.box:
            l, t, r, b = [float(x) for x in args.box.split(",")]
            W, H = img.size
            img = img.crop((int(l * W), int(t * H), int(r * W), int(b * H)))
        dest = outdir / (Path(args.image).stem + "_crop.png")
        img.save(dest)
        print(f"cropped -> {dest} ({img.size[0]}x{img.size[1]})")
        return

    if not args.paper or not args.index:
        ap.error("give --paper and --index (batch), or --image (single crop)")

    index = json.loads(Path(args.index).read_text(encoding="utf-8-sig"))
    wanted = None
    if args.ids:
        wanted = {s.strip().lower() for s in args.ids.split(",") if s.strip()}

    for f in index.get("figures", []):
        if wanted and f["id"].lower() not in wanted and f["key"] not in wanted:
            continue
        page = render_page(args.paper, f["page"], args.dpi)
        if page is None:
            print(f"[error] 没有可用的 PDF 渲染器（需要 pymupdf 或 pdf2image），"
                  f"无法裁出 {f['id']}", file=sys.stderr)
            sys.exit(1)
        img = Image.open(page)
        if f["type"] == "table":
            # a table usually fills most of the page area
            crop = crop_around_caption(img, caption_frac_bottom=0.92)
        else:
            crop = crop_around_caption(img)
        name = f["id"].replace(" ", "").replace(".", "_") + ".png"
        dest = outdir / name
        crop.save(dest)
        manifest.append({"paper_id": f["id"], "path": str(dest),
                         "page": f["page"], "schematic": f["schematic"],
                         "size": [crop.size[0], crop.size[1]]})
        print(f"  {f['id']:<8} p{f['page']:<3} -> {dest.name} "
              f"({crop.size[0]}x{crop.size[1]})")

    (outdir / "figs_manifest.json").write_text(
        json.dumps({"figs": manifest}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print(f"[ok] {len(manifest)} 张图写入 {outdir}")


if __name__ == "__main__":
    main()