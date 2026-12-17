#!/usr/bin/env python3
"""Extract paper text and build a figure/table index for later verification.

This is the step that makes "evidence is traceable" machine-checkable instead
of a promise: every later 图 N / 表 N reference is checked against this index,
and every quote against the extracted page text.

Usage:
    python3 index_paper.py --paper paper.pdf --out work/figure_index.json \
        [--text-out work/paper_text.json] [--figs-out work/figs]

Output figure_index.json:
    {"paper": str, "pages": N,
     "figures": [{"id": "图 2b", "key": "2b", "type": "figure|table",
                  "caption": str, "page": N, "schematic": bool}],
     "text": {"p3": "...", ...}}
"""
import argparse
import json
import re
import sys
from pathlib import Path

try:
    from pypdf import PdfReader
except ImportError:  # pragma: no cover
    sys.stderr.write("pypdf is required: pip install pypdf\n")
    sys.exit(2)

# Caption openers seen in real papers. Latin and CJK, both orders.
CAP_RE = re.compile(
    r"^\s*(?P<kind>Figure|Fig\.?|FIGURE|Table|TABLE|图|表)\s*"
    r"(?P<num>[0-9]+[a-zA-Z]?(?:\.[0-9]+)?)"
    r"\s*[.．:：|]?\s*(?P<cap>.*)$"
)
SCHEMATIC_WORDS = ("schematic", "illustration", "示意", "图意", "图示",
                   "sketch", "cartoon", "conceptual")


def norm(s):
    return re.sub(r"\s+", "", s or "")


def canon(kind, num):
    is_table = kind.lower() in ("table", "表")
    base = re.match(r"([0-9]+)([a-zA-Z]?)(?:\.([0-9]+))?", num)
    if not base:
        return None
    key = num.lower()
    prefix = "表" if is_table else "图"
    return key, f"{prefix} {key}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--text-out", default=None)
    ap.add_argument("--figs-out", default=None)
    args = ap.parse_args()

    reader = PdfReader(args.paper)
    pages = {}
    for i, page in enumerate(reader.pages, start=1):
        try:
            pages[str(i)] = page.extract_text() or ""
        except Exception as e:  # a broken page must not kill the index
            pages[str(i)] = ""
            print(f"[warn] page {i} text extraction failed: {e}", file=sys.stderr)

    figures = []
    seen = set()
    for pno, text in pages.items():
        for line in text.splitlines():
            m = CAP_RE.match(line)
            if not m:
                continue
            got = canon(m.group("kind"), m.group("num"))
            if not got:
                continue
            key, fid = got
            if key in seen:
                continue
            seen.add(key)
            cap = m.group("cap").strip()[:300]
            low = (cap + " " + line).lower()
            figures.append({
                "id": fid, "key": key,
                "type": "table" if m.group("kind").lower() in ("table", "表") else "figure",
                "caption": cap, "page": int(pno),
                "schematic": any(w in low for w in SCHEMATIC_WORDS),
            })

    out = {"paper": str(Path(args.paper).resolve()), "pages": len(pages),
           "figures": figures, "text": {p: t for p, t in pages.items()}}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2),
                              encoding="utf-8")
    if args.text_out:
        Path(args.text_out).write_text(
            json.dumps({"paper": out["paper"], "text": pages},
                       ensure_ascii=False, indent=2), encoding="utf-8")
    if args.figs_out:
        Path(args.figs_out).mkdir(parents=True, exist_ok=True)
    print(f"indexed {len(figures)} figures/tables over {len(pages)} pages "
          f"-> {args.out}")
    for f in figures:
        print(f"  {f['id']:<8} p{f['page']:<3} "
              f"{'[schematic]' if f['schematic'] else ''} {f['caption'][:50]}")


if __name__ == "__main__":
    main()