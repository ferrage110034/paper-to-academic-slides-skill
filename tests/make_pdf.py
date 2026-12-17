"""Write a minimal multi-page PDF with real text, using no third-party libs.

pymupdf/pdf2image/reportlab are unavailable in this environment, so the fixture
PDF is emitted by hand: Helvetica text with a simple content stream per page.
pypdf can extract this text, which is all index_paper.py needs.

Usage: python make_pdf.py out.pdf
"""
import sys
import zlib
from pathlib import Path

PAGES = [
    ("Introduction",
     "",
     "Catalytic site reconstruction governs activity but is rarely observed "
     "directly. Existing models predict a flat active site."),
    ("Results: operando imaging",
     "Figure 2b  Operando STEM sequence of the reconstructed active site",
     "The binding energy is 3.2 kcal/mol, consistent with the literature "
     "benchmark of 3.2 kcal/mol. Panel (b) shows the operando sequence.",
     "figure"),
    ("Table and discussion",
     "Table 1  Activation barriers under three conditions",
     "Under condition A the barrier is 3.2 kcal/mol; under condition B it is "
     "5.1 kcal/mol. We assume a rigid substrate throughout."),
]


def esc(s):
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def page_stream(head, cap, body, kind):
    lines = []
    y = 720
    def put(text, size, dy=None, x=72):
        nonlocal y
        lines.append(f"BT /F1 {size} Tf 1 0 0 1 {x} {y} Tm ({esc(text)}) Tj ET")
        y -= (dy if dy is not None else size + 6)

    put(head, 16, 28)
    if cap:
        put(cap, 11, 22)
    for i in range(0, len(body), 64):
        put(body[i:i + 64], 11, 16)
    if kind == "figure":
        # a shaded rectangle so a crop has something to keep
        lines.append("q 0.85 0.90 0.98 rg 72 200 450 240 re f Q")
        lines.append("BT /F1 12 Tf 1 0 0 1 96 320 Tm (figure artwork area) Tj ET")
    return "\n".join(lines).encode("latin-1")


def build():
    objs = {}

    def add(num, data):
        objs[num] = data

    n_pages = len(PAGES)
    page_ids = [4 + 2 * i for i in range(n_pages)]
    content_ids = [5 + 2 * i for i in range(n_pages)]

    add(1, b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{p} 0 R" for p in page_ids)
    add(2, f"<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>".encode())
    add(3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for i, (head, cap, body, *rest) in enumerate(PAGES):
        kind = rest[0] if rest else None
        pid, cid = page_ids[i], content_ids[i]
        add(pid, (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                  f"/Resources << /Font << /F1 3 0 R >> >> "
                  f"/Contents {cid} 0 R >>").encode())
        stream = page_stream(head, cap, body, kind)
        comp = zlib.compress(stream)
        add(cid, (f"<< /Length {len(comp)} /Filter /FlateDecode >>\nstream\n"
                  ).encode() + comp + b"\nendstream")

    out = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for num in sorted(objs):
        offsets[num] = len(out)
        out += f"{num} 0 obj\n".encode() + objs[num] + b"\nendobj\n"
    xref_pos = len(out)
    max_num = max(objs)
    out += f"xref\n0 {max_num + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for num in range(1, max_num + 1):
        if num in offsets:
            out += f"{offsets[num]:010d} 00000 n \n".encode()
        else:
            out += b"0000000000 65535 f \n"
    out += (f"trailer\n<< /Size {max_num + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n").encode()
    return bytes(out)


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(build())
    print(f"wrote {dest} ({dest.stat().st_size} bytes, {len(PAGES)} pages)")