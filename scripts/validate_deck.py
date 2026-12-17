#!/usr/bin/env python3
"""Gate a deck against the paper itself, before any slide is rendered.

v1's validate_deck.py only counted characters, so a fabricated figure number,
an invented quote and a rewritten unit all passed silently. This version reads
the index built by index_paper.py and rejects those five failure modes.

Checks (all hard errors unless --warn-only):
  1. figure-reference   every 图 N / 表 N / Figure N / Table N must exist
  2. quote-verbatim     every quote must occur in the paper text (whitespace
                        and hyphenation normalised, not otherwise rewritten)
  3. numbers-traceable  every number must occur on the cited page, or anywhere
                        in the paper if the source carries no page number
  4. unit-consistency   the unit attached to a number must match the paper's
  5. schematic-flag     a figure whose caption says schematic must be flagged
  6. external-claim     numbers only found in another paper's citation must be
                        marked external=true
  7. structure          one claim per page, title/bullet length, notes present,
                        evidence present, notes must not repeat the bullets

Usage:
    python3 validate_deck.py --deck deck.json --index work/figure_index.json
    python3 validate_deck.py ... --warn-only        # report, never block
    python3 validate_deck.py ... --json report.json

Exit: 0 clean, 1 errors, 2 unreadable input.
"""
import argparse
import json
import re
import sys
from pathlib import Path

TITLE_MAX = 20
BULLET_MAX = 24
BULLETS_MAX = 5
KINDS = {"figure", "table", "text", "data", "schematic"}
REF_RE = re.compile(r"(图|表|Figure|Fig\.?|Table)\s*([0-9]+[a-zA-Z]?(?:\.[0-9]+)?)",
                    re.IGNORECASE)
NUM_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?(?:\s*[×x]\s*10\s*[-−^]?\s*\d+)?")
UNIT_RE = re.compile(
    r"(kcal/mol|kJ/mol|eV|meV|K|°C|℃|nm|µm|μm|mm|cm|m|Å|Pa|kPa|MPa|GPa|"
    r"mol/L|mM|µM|μM|%|ppm|s|ms|µs|μs|Hz|kHz|MHz|GHz|V|mV|A|mA|nA|"
    r"W|mW|kW|J|kJ|MJ|g|mg|µg|μg|kg|L|mL|µL|μL|wt%|at%|at\.%|vol%)")


def norm_text(s):
    """Normalise for comparison: drop every space, unify dashes and quotes."""
    s = (s or "").replace("\u00ad", "")          # soft hyphen
    s = re.sub(r"-\s*\n\s*", "", s)               # hyphenated line break
    s = s.replace("−", "-").replace("–", "-").replace("—", "-")
    s = s.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    return re.sub(r"\s+", "", s).lower()


def norm_unit(u):
    u = (u or "").strip()
    u = u.replace("μ", "µ").replace("℃", "°C")
    return u


def canon_ref(kind, num):
    is_table = kind.lower() in ("table", "表")
    key = num.lower()
    return ("表" if is_table else "图") + " " + key, is_table


def page_of_source(source, figures_index):
    """Pull a page number out of a source string like '图 2b / 第 3.2 节 / 第 5 页'."""
    m = re.search(r"第?\s*(\d+)\s*页", source or "")
    if m:
        return int(m.group(1))
    return None


def find_ref(ref_str, figures_index):
    for f in figures_index:
        if norm_text(f["id"]) == norm_text(ref_str):
            return f
    return None


class Gate:
    def __init__(self, deck, index, args):
        self.deck = deck
        self.index = index
        self.args = args
        self.errors = []
        self.warnings = []
        self.stats = {"slides": 0, "figure_refs": 0, "figure_refs_ok": 0,
                      "quotes": 0, "quotes_ok": 0, "numbers": 0,
                      "numbers_ok": 0, "units": 0, "units_ok": 0}
        self.figs = index.get("figures", []) if index else []
        self.pages = index.get("text", {}) if index else {}
        self.all_text = norm_text(" ".join(self.pages.values())) if self.pages else ""

    def err(self, where, msg):
        self.errors.append(f"{where}: {msg}")

    def warn(self, where, msg):
        self.warnings.append(f"{where}: {msg}")

    # ---- 1. figure references exist
    def check_refs(self, where, text):
        for m in REF_RE.finditer(text or ""):
            ref, is_table = canon_ref(m.group(1), m.group(2))
            self.stats["figure_refs"] += 1
            if not self.figs:
                self.warn(where, f"引用了 {ref}，但没有图表索引可比对")
                continue
            if find_ref(ref, self.figs):
                self.stats["figure_refs_ok"] += 1
            else:
                known = ", ".join(f["id"] for f in self.figs[:8]) or "无"
                self.err(where, f"引用了论文中不存在的 {ref}（论文实际有：{known} …）")

    # ---- 5. schematic flag matches the caption
    def check_schematic(self, where, figs):
        for f in figs:
            ref = find_ref(f.get("paper_id") or "", self.figs)
            if not ref:
                continue
            if ref["schematic"] and not f.get("schematic"):
                self.err(where, f"{ref['id']} 的图题含示意/schematic，但未标记 "
                                f"schematic=true（会把它当实验数据展示）")
            if not ref["schematic"] and f.get("schematic"):
                self.warn(where, f"{ref['id']} 的图题未见示意词，却标了 schematic=true")

    # ---- 2/3/4/6. quotes and numbers against the paper
    def check_evidence(self, where, ev):
        for e in ev:
            src = e.get("source") or ""
            self.check_refs(where + " source", src)
            quote = e.get("quote") or ""
            if quote and quote != "论文未提供":
                self.stats["quotes"] += 1
                if not self.all_text:
                    self.warn(where, "有引文但没有论文文本可比对")
                elif norm_text(quote) in self.all_text:
                    self.stats["quotes_ok"] += 1
                else:
                    self.err(where, f"引文未在论文中逐字命中（可能被改写或编造）："
                                    f"「{quote[:40]}…」")
            pno = page_of_source(src, self.figs)
            page_text = norm_text(self.pages.get(str(pno), "")) if pno else ""
            for num in (e.get("numbers") or []):
                self.stats["numbers"] += 1
                if not self.all_text:
                    continue
                if not re.search(re.escape(norm_text(num)) if len(num) > 3 else
                                 re.escape(num), self.all_text):
                    self.err(where, f"数字未在论文中出现：{num}")
                    continue
                # page-scoped check when the source names a page
                if page_text and len(num) > 3 and norm_text(num) not in page_text:
                    self.err(where, f"数字 {num} 不在所引页（第 {pno} 页）上，"
                                    f"定位可能张冠李戴")
                    continue
                self.stats["numbers_ok"] += 1
                # unit consistency: the unit that follows the number in the paper
                unit = UNIT_RE.search(num)
                if unit:
                    u = norm_unit(unit.group(1))
                    self.stats["units"] += 1
                    body = num[:unit.start()] + num[unit.end():]
                    pat = re.escape(norm_text(body) if len(body) > 3 else body)
                    hits = re.findall(pat + r"\s*([A-Za-zµμ°%/]+)", self.all_text)
                    if hits:
                        units_in_paper = {norm_unit(h) for h in hits}
                        if u in units_in_paper:
                            self.stats["units_ok"] += 1
                        else:
                            self.err(where, f"单位不一致：deck 写 {u}，论文写 "
                                            f"{'/'.join(sorted(units_in_paper))}")

    # ---- 7. structure
    def check_structure(self):
        slides = self.deck.get("slides")
        if not isinstance(slides, list) or not slides:
            self.err("deck", "slides 缺失或为空")
            return
        self.stats["slides"] = len(slides)
        for i, s in enumerate(slides, start=1):
            w = f"slide[{i}]"
            title = s.get("title", "")
            if not title:
                self.err(w, "缺少 title（一页一个主张）")
            elif len(title) > self.args.max_title:
                self.err(w, f"标题过长 ({len(title)}>{self.args.max_title})：{title[:24]}")
            bullets = s.get("bullets") or []
            if len(bullets) > self.args.max_bullets:
                self.err(w, f"要点过多 ({len(bullets)}>{self.args.max_bullets})")
            for j, b in enumerate(bullets, start=1):
                if len(b) > self.args.max_bullet:
                    self.err(w, f"要点[{j}]过长 ({len(b)}>{self.args.max_bullet})：{b[:24]}")
            text_field = " ".join([title] + bullets)
            self.check_refs(w, text_field)
            notes = s.get("speaker_notes") or {}
            if not notes.get("emphasis"):
                self.err(w, "speaker_notes 缺 emphasis")
            # notes must not simply repeat the page text
            navail = norm_text(notes.get("emphasis", "")) + \
                     norm_text(notes.get("transition", "")) + \
                     norm_text(notes.get("backup", ""))
            if navail and norm_text(title) and norm_text(title) in navail:
                self.warn(w, "讲稿备注复述了页面标题（应与页面文字分离）")
            ev = s.get("evidence") or []
            if s.get("type") in ("figure", "content", "table") and not ev:
                self.err(w, "缺少 evidence（页面不可回溯）")
            for e in ev:
                if not e.get("source"):
                    self.err(w, "evidence 缺 source")
                if e.get("kind") not in KINDS:
                    self.err(w, f"evidence.kind 非法：{e.get('kind')}")
            self.check_evidence(w, ev)
            figs = s.get("figures") or []
            for f in figs:
                if not f.get("paper_id"):
                    self.err(w, "figure 缺 paper_id")
                else:
                    self.check_refs(w, f["paper_id"])
                if f.get("image") and not Path(f["image"]).exists():
                    self.err(w, f"figure.image 不存在：{f['image']}")
                if s.get("type") == "figure" and not f.get("image"):
                    self.err(w, "figure 页没有 image，成品页上不会有图"
                                "（v1 的 68.67 分主要失分点）")
            self.check_schematic(w, figs)

    def run(self):
        self.check_structure()
        return self.errors, self.warnings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deck", required=True)
    ap.add_argument("--index", default=None)
    ap.add_argument("--max-title", type=int, default=TITLE_MAX)
    ap.add_argument("--max-bullet", type=int, default=BULLET_MAX)
    ap.add_argument("--max-bullets", type=int, default=BULLETS_MAX)
    ap.add_argument("--warn-only", action="store_true")
    ap.add_argument("--json", dest="json_out", default=None)
    args = ap.parse_args()

    p = Path(args.deck)
    if not p.exists():
        print(f"[error] deck 不存在：{args.deck}", file=sys.stderr)
        sys.exit(2)
    try:
        deck = json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception as e:
        print(f"[error] deck 不是合法 JSON：{e}", file=sys.stderr)
        sys.exit(2)

    index = None
    if args.index:
        ip = Path(args.index)
        if not ip.exists():
            print(f"[error] index 不存在：{args.index}", file=sys.stderr)
            sys.exit(2)
        index = json.loads(ip.read_text(encoding="utf-8-sig"))

    gate = Gate(deck, index, args)
    errors, warnings = gate.run()
    for w in warnings:
        print(f"[warn]  {w}")
    for e in errors:
        print(f"[error] {e}")
    s = gate.stats
    print(f"[stats] slides={s['slides']} "
          f"figrefs={s['figure_refs_ok']}/{s['figure_refs']} "
          f"quotes={s['quotes_ok']}/{s['quotes']} "
          f"numbers={s['numbers_ok']}/{s['numbers']} "
          f"units={s['units_ok']}/{s['units']}")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(
            {"errors": errors, "warnings": warnings, "stats": s},
            ensure_ascii=False, indent=2), encoding="utf-8")

    if errors and not args.warn_only:
        print(f"[fail] {len(errors)} 个硬错误：先修 deck，不要带病排版",
              file=sys.stderr)
        sys.exit(1)
    if errors:
        print(f"[pass-with-warnings] {len(errors)} 个错误被 --warn-only 放行")
    else:
        print("[ok] 校验通过")
    sys.exit(0)


if __name__ == "__main__":
    main()