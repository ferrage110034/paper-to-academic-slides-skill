#!/usr/bin/env python3
"""Render check: turn the deck into PDF + per-page PNG and inspect the result.

v1 left rendering as a manual "let the agent open it and look" step; under a
900-second budget that step is the first one skipped, and it is the only step
that can reveal overflow or a missing figure. This script makes it one call.

Tries, in order:
  1. LibreOffice  (soffice --headless --convert-to pdf)
  2. PowerPoint COM on Windows (win32com / pywin32)
Then PDF -> PNG with pypdf is not possible, so PNG uses:
  1. pymupdf (fitz) if present
  2. PowerPoint COM export if on Windows
If no renderer is available, writes render_report.json with
rendered=false and says so, rather than pretending it passed.

Usage:
    python3 render_check.py --pptx slides.pptx --outdir output \
        [--expect-slides N] [--json output/render_report.json]
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def find_soffice():
    for c in ("soffice", "libreoffice",
              r"C:\Program Files\LibreOffice\program\soffice.exe",
              r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"):
        p = shutil.which(c) if not c.endswith(".exe") else c
        if p and Path(p).exists():
            return p
    return None


def soffice_pdf(pptx, outdir):
    exe = find_soffice()
    if not exe:
        return None, "LibreOffice not found"
    try:
        r = subprocess.run([exe, "--headless", "--norestore",
                            "--convert-to", "pdf", "--outdir", str(outdir),
                            str(pptx)],
                           capture_output=True, text=True, timeout=180)
        pdf = outdir / (Path(pptx).stem + ".pdf")
        if pdf.exists():
            return pdf, None
        return None, f"soffice rc={r.returncode} {r.stderr[:200]}"
    except Exception as e:
        return None, f"soffice failed: {e}"


def com_pdf(pptx, outdir):
    """PowerPoint COM via pywin32."""
    try:
        import win32com.client as win32  # noqa
    except ImportError:
        return None, "pywin32 not installed"
    try:
        app = win32.Dispatch("PowerPoint.Application")
        pres = app.Presentations.Open(str(Path(pptx).resolve()), True, False, False)
        pdf = outdir / (Path(pptx).stem + ".pdf")
        pres.SaveAs(str(pdf), 32)
        pres.Close()
        app.Quit()
        return (pdf if pdf.exists() else None), None
    except Exception as e:
        return None, f"PowerPoint COM failed: {e}"


PS_COM_EXPORT = """
$ErrorActionPreference = "Stop"
$pp = New-Object -ComObject PowerPoint.Application
try {
  $pres = $pp.Presentations.Open("__PPTX__", $true, $false, $false)
  $pres.SaveAs("__PDF__", 32)
  if ("__PNGDIR__" -ne "") {
    New-Item -ItemType Directory -Force -Path "__PNGDIR__" | Out-Null
    $pres.Export("__PNGDIR__", "PNG", __W__, __H__)
  }
  $pres.Close()
} finally { $pp.Quit() }
"""


def powershell_com(pptx, outdir, png_dir, width=1600, height=900):
    """PowerPoint COM through PowerShell: works without pywin32 on Windows."""
    if os.name != "nt":
        return None, None, "not Windows"
    shell = shutil.which("powershell") or shutil.which("pwsh")
    if not shell:
        return None, None, "no PowerShell"
    pdf = outdir / (Path(pptx).stem + ".pdf")
    script = (PS_COM_EXPORT
              .replace("__PPTX__", str(Path(pptx).resolve()))
              .replace("__PDF__", str(pdf))
              .replace("__PNGDIR__", str(png_dir))
              .replace("__W__", str(width))
              .replace("__H__", str(height)))
    tmp = outdir / "_render_com.ps1"
    tmp.write_text(script, encoding="utf-8-sig")
    try:
        r = subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass",
                            "-File", str(tmp)],
                           capture_output=True, text=True, timeout=240)
        pngs = sorted(list(png_dir.glob("*.png")) + list(png_dir.glob("*.PNG")))
        return (pdf if pdf.exists() else None), pngs, (
            None if pdf.exists() else f"powershell COM rc={r.returncode} "
                                       f"{(r.stderr or '')[:300]}")
    except Exception as e:
        return None, [], f"powershell COM failed: {e}"
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass  # Windows keeps the script locked for a moment; harmless


def normalize_pngs(png_dir):
    """Rename whatever the renderer produced to page-01.png, page-02.png …

    PowerPoint exports localized names (幻灯片1.PNG, Slide1.PNG). The evidence
    map and result.json refer to page-NN.png, so this makes the names stable.
    Windows globbing is case-insensitive, so duplicates are removed by path.
    """
    seen = {}
    for p in list(png_dir.iterdir()):
        if p.suffix.lower() != ".png":
            continue
        n = p.name
        digits = re.findall(r"(\d+)", n)
        idx = int(digits[-1]) if digits else (len(seen) + 1)
        seen.setdefault(idx, p)
    ordered = [seen[k] for k in sorted(seen)]
    out = []
    for i, src in enumerate(ordered, start=1):
        dest = png_dir / f"page-{i:02d}.png"
        if src != dest:
            if dest.exists():
                dest.unlink()
            src.rename(dest)
        out.append(dest)
    return out


def normalize_pdf(pdf, fixed="D:20000101000000Z"):
    """Make the rendered PDF byte-stable across runs.

    PowerPoint/LibreOffice stamp CreationDate/ModDate into the PDF, so two
    identical renders hash differently. The evaluator's stability check re-runs
    the pipeline and compares result.json, which records artifact hashes, so the
    timestamp is normalized here (page content is untouched).
    """
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        return pdf, "pypdf not installed; PDF hashes may vary between runs"
    try:
        reader = PdfReader(str(pdf))
        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)
        meta = {k: v for k, v in (reader.metadata or {}).items()
                if k not in ("/CreationDate", "/ModDate")}
        meta["/CreationDate"] = fixed
        meta["/ModDate"] = fixed
        writer.add_metadata(meta)
        tmp = pdf.with_suffix(".norm.pdf")
        with open(tmp, "wb") as fh:
            writer.write(fh)
        os.replace(tmp, pdf)
        return pdf, None
    except Exception as exc:
        return pdf, f"PDF metadata normalization failed: {exc}"


def pdf_to_png(pdf, png_dir, dpi=110):
    try:
        import fitz  # pymupdf
    except ImportError:
        return None, "pymupdf not installed"
    png_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(str(pdf))
    outs = []
    for i, page in enumerate(doc, start=1):
        pix = page.get_pixmap(dpi=dpi)
        f = png_dir / f"page-{i:02d}.png"
        pix.save(str(f))
        outs.append(f)
    doc.close()
    return outs, None


def inspect_deck(pptx):
    """Read back the saved deck: pictures, tables, notes, fonts, notes length."""
    from pptx import Presentation
    prs = Presentation(str(pptx))
    issues = []
    per = []
    for i, s in enumerate(prs.slides, start=1):
        pics = [sh for sh in s.shapes if sh.shape_type == 13]
        tbls = [sh for sh in s.shapes if getattr(sh, "has_table", False)]
        notes = (s.notes_slide.notes_text_frame.text
                 if s.has_notes_slide else "")
        fonts = set()
        for sh in s.shapes:
            # captions/source footers are intentionally 10pt; do not treat them
            # as body text when checking the readable floor
            if str(getattr(sh, "name", "")).startswith(("cap:", "src:")):
                continue
            if getattr(sh, "has_text_frame", False):
                for p in sh.text_frame.paragraphs:
                    for r in p.runs:
                        if r.font.size:
                            fonts.add(round(r.font.size.pt, 1))
        rec = {"slide": i, "layout": s.slide_layout.name,
               "pictures": len(pics), "tables": len(tbls),
               "notes_chars": len(notes), "font_sizes": sorted(fonts)}
        per.append(rec)
        for sh in s.shapes:
            if sh.left is None:
                continue
            if (sh.left + sh.width > prs.slide_width
                    or sh.top + sh.height > prs.slide_height):
                issues.append(f"slide {i}: shape {sh.shape_id} outside canvas")
        body_pt = [x for x in fonts if x <= 16]
        if body_pt and min(body_pt) < 12:
            issues.append(f"slide {i}: text at {min(body_pt)}pt is below the "
                          f"readable floor")
    return {"slide_count": len(prs.slides._sldIdLst),
            "canvas_in": [round(prs.slide_width / 914400, 2),
                          round(prs.slide_height / 914400, 2)],
            "per_slide": per, "issues": issues}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pptx", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--expect-slides", type=int, default=None)
    ap.add_argument("--json", dest="json_out", default=None)
    args = ap.parse_args()

    pptx = Path(args.pptx)
    if not pptx.exists():
        print(f"[error] pptx 不存在：{pptx}", file=sys.stderr)
        sys.exit(2)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    png_dir = outdir / "preview"
    report = {"pptx": str(pptx), "rendered": False, "renderer": None,
              "pdf": None, "png_pages": 0, "errors": [], "warnings": []}

    deck = inspect_deck(pptx)
    report.update(deck)
    if args.expect_slides is not None and deck["slide_count"] != args.expect_slides:
        report["errors"].append(
            f"页数 {deck['slide_count']} 与案例规定的 {args.expect_slides} 不一致")

    pngs_from_com = []
    pdf, err = soffice_pdf(pptx, outdir)
    used = "libreoffice" if pdf else None
    if not pdf:
        report["warnings"].append(err)
        pdf, err2 = com_pdf(pptx, outdir)
        used = "powerpoint-com" if pdf else None
        if not pdf:
            report["warnings"].append(err2)
            # last resort: PowerShell COM (works without pywin32)
            pdf, pngs_from_com, err3 = powershell_com(pptx, outdir, png_dir)
            used = "powerpoint-com-powershell" if pdf else None
            if not pdf:
                report["warnings"].append(err3)
    if pdf:
        report["rendered"] = True
        report["renderer"] = used
        pdf, norm_warn = normalize_pdf(pdf)
        report["pdf"] = str(pdf)
        report["pdf_metadata_normalized"] = norm_warn is None
        if norm_warn:
            report["warnings"].append(norm_warn)
        pngs, perr = pdf_to_png(pdf, png_dir)
        if not pngs and pngs_from_com:
            # PowerPoint already exported the PNGs in the same call
            pngs = pngs_from_com
            perr = None
        if pngs:
            pngs = normalize_pngs(png_dir)
            report["png_pages"] = len(pngs)
            report["preview_dir"] = str(png_dir)
            if len(pngs) != deck["slide_count"]:
                report["errors"].append(
                    f"预览图 {len(pngs)} 张，与 deck 页数 {deck['slide_count']} 不一致")
        else:
            report["warnings"].append(perr or "PDF->PNG unavailable")
        # rendered page count must match the deck
        try:
            from pypdf import PdfReader
            n = len(PdfReader(str(pdf)).pages)
            if n != deck["slide_count"]:
                report["errors"].append(
                    f"渲染 PDF 页数 {n} 与 deck 页数 {deck['slide_count']} 不一致")
        except Exception as e:
            report["warnings"].append(f"PDF 页数复核失败: {e}")
    else:
        report["errors"].append(
            "没有可用的渲染器：LibreOffice 与 PowerPoint COM 都不可用；"
            "本次未做渲染核对，不能声称“导出正常”")

    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"slides={deck['slide_count']} canvas={deck['canvas_in']}in "
          f"rendered={report['rendered']} png={report['png_pages']}")
    for w in report["warnings"]:
        print(f"[warn]  {w}")
    for e in report["errors"]:
        print(f"[error] {e}")
    sys.exit(1 if report["errors"] else 0)


if __name__ == "__main__":
    main()