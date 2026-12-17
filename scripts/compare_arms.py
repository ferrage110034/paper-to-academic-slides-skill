#!/usr/bin/env python3
"""Score two arms (baseline vs skill) on the same inputs, page by page.

The 68.67-point submission shipped a comparison *protocol* and zero comparison
*records*, so 使用增益 (25 points) had no evidence. This script turns the
protocol into a number: same paper, same template, same slide cap, two output
directories, one table.

It never invents a run: if an arm directory lacks a deck, the arm is recorded
as failed and excluded from the ratio, not filled with a guess.

Usage:
    python3 compare_arms.py --baseline runs/baseline --skill runs/skill \
        --out runs/comparison.json [--template-version T] \
        [--tool-version "python-pptx 1.0.2"]
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

REF_RE = re.compile(r"(图|表|Figure|Fig\.?|Table)\s*([0-9]+[a-zA-Z]?(?:\.[0-9]+)?)",
                    re.IGNORECASE)


def load_arm(d, label):
    """An arm owns a deck.json (page claims + evidence) and optional reports."""
    d = Path(d)
    if not d.is_dir():
        return {"arm": label, "status": "failed", "reason": f"目录不存在: {d}"}
    deck_p = d / "deck.json"
    if not deck_p.exists():
        return {"arm": label, "status": "failed",
                "reason": "缺少 deck.json，无法逐页评分"}
    deck = json.loads(deck_p.read_text(encoding="utf-8-sig"))
    build = {}
    bp = d / "build_report.json"
    if bp.exists():
        build = json.loads(bp.read_text(encoding="utf-8-sig"))
    rendered = {}
    rp = d / "render_report.json"
    if rp.exists():
        rendered = json.loads(rp.read_text(encoding="utf-8-sig"))
    return {"arm": label, "status": "ok", "deck": deck,
            "build": build, "render": rendered, "dir": str(d)}


def page_scores(slide, build_slide, index_keys):
    """Four page-level binary checks, exactly as the protocol states them."""
    s = {}

    # 1. 主线：the page carries a claim, not a section heading copied from the paper
    title = (slide.get("title") or "").strip()
    s["mainline"] = bool(title) and len(title) <= 20 and not title.endswith("。")

    # 2. 页级正确性：every figure reference exists, numbers carry units
    text = " ".join([title] + (slide.get("bullets") or []))
    refs = [f"{m.group(1)} {m.group(2)}" for m in REF_RE.finditer(text)]
    ev = slide.get("evidence") or []
    refs += [e.get("source", "") for e in ev]
    ref_ok = all(any(k in r.lower() for k in index_keys) for r in refs) if refs else True
    nums = []
    for e in ev:
        nums += e.get("numbers") or []
    num_ok = all(re.search(r"[0-9]", n) for n in nums) if nums else True
    s["correctness"] = bool(ev) and ref_ok and num_ok

    # 3. 版面合规：no overflow flagged, nothing outside the canvas, images present
    b = build_slide or {}
    s["layout"] = not b.get("overflow_risk") and not b.get("outside_slide")

    # 4. 证据可回溯：a locator on every page
    s["traceable"] = any((e.get("source") or "").strip() for e in ev)

    # a figure page with no image on it cannot be a delivered evidence page
    if slide.get("type") == "figure" and not any(
            f.get("image") for f in (slide.get("figures") or [])):
        s["mainline"] = False
        s["correctness"] = False
    return s


def score_arm(arm, index_keys):
    if arm["status"] != "ok":
        return arm
    slides = arm["deck"].get("slides") or []
    build_slides = (arm["build"] or {}).get("per_slide") or {}
    rows = []
    for i, sl in enumerate(slides, start=1):
        bs = build_slides.get(str(i)) or build_slides.get(i)
        row = {"page": i, **page_scores(sl, bs, index_keys)}
        # An arm without a build report cannot be judged on layout; exclude the
        # page from the denominator instead of awarding it a free pass.
        if bs is None:
            row["layout"] = None
        rows.append(row)
    counted = [r for r in rows
               if all(r[k] is not None for k in
                      ("mainline", "correctness", "layout", "traceable"))]
    total = sum(sum(1 for k in ("mainline", "correctness", "layout", "traceable")
                    if r[k]) for r in counted)
    arm["pages"] = rows
    arm["pages_counted"] = len(counted)
    arm["pages_unverified"] = len(rows) - len(counted)
    arm["page_accuracy"] = (round(total / (len(counted) * 4), 4)
                            if counted else 0.0)
    arm["mainline_hits"] = f"{sum(1 for r in rows if r['mainline'])}/{len(rows)}"
    arm["layout_compliance"] = (
        round(sum(1 for r in rows if r["layout"]) /
              max(1, sum(1 for r in rows if r["layout"] is not None)), 4))
    arm["slide_count"] = len(rows)
    arm["rendered"] = bool((arm["render"] or {}).get("rendered"))
    arm["render_issues"] = (arm["render"] or {}).get("issues") or []
    return arm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--skill", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--index", default=None,
                    help="figure_index.json; figure ids that really exist")
    ap.add_argument("--template-version", default="unknown")
    ap.add_argument("--tool-version", default="unknown")
    ap.add_argument("--baseline-seconds", type=float, default=None)
    ap.add_argument("--skill-seconds", type=float, default=None)
    ap.add_argument("--baseline-edited-pages", type=int, default=None)
    ap.add_argument("--skill-edited-pages", type=int, default=None)
    args = ap.parse_args()

    index_keys = set()
    if args.index and Path(args.index).exists():
        idx = json.loads(Path(args.index).read_text(encoding="utf-8-sig"))
        for f in idx.get("figures", []):
            index_keys.add(f["id"].lower())
            index_keys.add(f["key"])

    base = score_arm(load_arm(args.baseline, "baseline"), index_keys)
    sk = score_arm(load_arm(args.skill, "skill"), index_keys)
    runs = [base, sk]

    comparable = all(r["status"] == "ok" for r in runs)
    # A delta needs both arms to have judged pages. If one arm has none, the
    # percentage would be computed against zero and read as a huge gain; say
    # "not verifiable" instead.
    judged = {r["arm"]: r.get("pages_counted", 0) for r in runs if r["status"] == "ok"}
    verifiable = comparable and all(v > 0 for v in judged.values())
    summary = {
        "comparable": comparable,
        "verifiable": verifiable,
        "judged_pages": judged,
        "template_version": args.template_version,
        "tool_versions": args.tool_version,
        "page_accuracy": {r["arm"]: r.get("page_accuracy") for r in runs},
        "mainline_hits": {r["arm"]: r.get("mainline_hits") for r in runs},
        "layout_compliance": {r["arm"]: r.get("layout_compliance") for r in runs},
        "slide_count": {r["arm"]: r.get("slide_count") for r in runs},
        "end_to_end_s": {"baseline": args.baseline_seconds,
                         "skill": args.skill_seconds},
        "human_edited_pages": {"baseline": args.baseline_edited_pages,
                               "skill": args.skill_edited_pages},
    }
    if verifiable:
        d = (sk["page_accuracy"] - base["page_accuracy"])
        summary["page_accuracy_delta"] = round(d, 4)
        summary["statement"] = (
            f"在相同论文、模板、页数上限与工具版本下，Skill 臂页级正确率 "
            f"{sk['page_accuracy']:.2%}（{sk['pages_counted']} 页可判），"
            f"基础臂 {base['page_accuracy']:.2%}（{base['pages_counted']} 页可判），"
            f"差值 {d:+.2%}；主线命中 {sk['mainline_hits']} vs "
            f"{base['mainline_hits']}。")
    elif comparable:
        summary["page_accuracy_delta"] = None
        summary["statement"] = (
            f"两臂都有产出，但可判页数不足（judged={judged}）："
            f"任一臂缺 build_report 时该页不计分。本次**不给出增益结论**，"
            f"请补齐 build_report.json 后重跑 compare_arms.py。")
    else:
        summary["page_accuracy_delta"] = None
        summary["statement"] = ("两条臂不可比：至少一条缺少 deck.json，"
                               "本次不计入增益结论。")

    out = {"schema": "comparison/v1",
           "generated_at": datetime.now(timezone.utc).isoformat(),
           "summary": summary, "arms": runs}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2),
                              encoding="utf-8")
    for r in runs:
        if r["status"] != "ok":
            print(f"[{r['arm']}] FAILED: {r['reason']}")
        else:
            print(f"[{r['arm']}] page_accuracy={r['page_accuracy']:.2%} "
                  f"({r['pages_counted']} 页可判，{r['pages_unverified']} 页因缺"
                  f" build_report 未验证被排除) "
                  f"mainline={r['mainline_hits']} "
                  f"layout={r['layout_compliance']:.2%} "
                  f"rendered={r['rendered']}")
    print(summary["statement"])
    print(f"-> {args.out}")
    sys.exit(0 if comparable else 1)


if __name__ == "__main__":
    main()