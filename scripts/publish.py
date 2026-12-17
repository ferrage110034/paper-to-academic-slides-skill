#!/usr/bin/env python3
"""Publish /app/output and write result.json from the case's output_contract.

v1 shipped only a result-template.json placeholder, so every required
output_contract field had to be copied by hand and a missing field was silent.
Here the contract is read from /input/case.json, mapped recursively onto the
real artifacts, and a missing required field is an error.

Usage:
    python3 publish.py --case /input/case.json --work /app/work \
        --out /app/output [--slides slides.pptx] [--pdf slides.pdf] \
        [--evidence evidence_map.md] [--status success|partial|failed] \
        [--limits TEXT] [--compare comparison.json]

Writes:
    OUTPUT/result.json, OUTPUT/contract_check.json, OUTPUT/output_manifest.json
    OUTPUT/evidence_map.md, OUTPUT/slides.pptx, OUTPUT/slides.pdf, OUTPUT/preview/
"""
import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

# contract key -> artifact picker. Keys are matched case-insensitively.
KEY_ROLES = {
    "editable_slides": ("file", "slides.pptx"),
    "slides": ("file", "slides.pptx"),
    "pptx": ("file", "slides.pptx"),
    "presentation": ("file", "slides.pptx"),
    "deck": ("file", "slides.pptx"),
    "rendered_pdf": ("file", "slides.pdf"),
    "pdf": ("file", "slides.pdf"),
    "export": ("file", "slides.pdf"),
    "rendered_preview": ("dir", "preview"),
    "previews": ("dir", "preview"),
    "png": ("dir", "preview"),
    "evidence_map": ("file", "evidence_map.md"),
    "evidence": ("file", "evidence_map.md"),
    "citations": ("file", "evidence_map.md"),
    "sources": ("file", "sources.json"),
    "change_log": ("file", "change_log.json"),
    "version_record": ("file", "version_record.json"),
    "render_report": ("file", "render_report.json"),
    "build_report": ("file", "build_report.json"),
    "validation_report": ("file", "validation.json"),
    "comparison": ("file", "comparison.json"),
}


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pick(out, key):
    k = key.lower()
    if k in KEY_ROLES:
        kind, name = KEY_ROLES[k]
        target = out / name
        if target.exists():
            return str(target.relative_to(out)) if sort_of_dir(target) else target.name
    # fuzzy: a contract key like "slide_pdf" / "source_map" matches by substring
    for role, (kind, name) in KEY_ROLES.items():
        if role in k or k in role:
            target = out / name
            if target.exists():
                return target.name
    return None


def sort_of_dir(p):
    return p.is_dir()


ARTIFACTS = ("slides.pptx", "slides.pdf", "deck.json", "build_report.json",
             "render_report.json", "validation.json", "comparison.json",
             "change_log.json", "version_record.json", "figure_index.json",
             "mainline.md")


def stage(work, out):
    """Copy the real artifacts from the work dir into /app/output.

    v1 shipped a result template only; publishing has to move the actual files,
    otherwise the contract resolves against an empty directory.
    """
    copied = []
    for name in ARTIFACTS:
        src = Path(work) / name
        if src.exists():
            dst = out / name
            shutil.copy2(src, dst)
            copied.append(name)
    pv_src = Path(work) / "preview"
    if pv_src.is_dir():
        pv_dst = out / "preview"
        if pv_dst.exists():
            shutil.rmtree(pv_dst)
        shutil.copytree(pv_src, pv_dst)
        copied.append(f"preview/ ({len(list(pv_dst.glob('*.png')))} png)")
    return copied


def fill_contract(contract, out, status, path="", missing=None):
    """Recursively satisfy the contract; record what could not be mapped."""
    if missing is None:
        missing = []
    if isinstance(contract, dict):
        return {k: fill_contract(v, out, status,
                                 f"{path}.{k}" if path else k, missing)
                for k, v in contract.items()}
    if isinstance(contract, list):
        return [fill_contract(v, out, status, f"{path}[{i}]", missing)
                for i, v in enumerate(contract)]
    leaf = path.split(".")[-1].lower()
    # scalar contract values describe the result itself, not an artifact
    if leaf in ("status", "state"):
        return status
    if isinstance(contract, str) and contract in ("success", "partial", "failed"):
        return status
    if isinstance(contract, (int, float)) and not isinstance(contract, bool):
        return contract
    got = pick(out, leaf)
    if got is None:
        missing.append(path)
        # a boolean requirement is never reported as satisfied on its own
        return False if isinstance(contract, bool) else None
    return True if isinstance(contract, bool) else got


def write_evidence_map(out, deck_path):
    """Generate evidence_map.md from deck.json so the contract field is real."""
    deck = json.loads(Path(deck_path).read_text(encoding="utf-8-sig"))
    rows = ["| page | claim | source | kind | quote | numbers | verified | rendered |",
            "|---|---|---|---|---|---|---|---|"]
    for i, s in enumerate(deck.get("slides", []), start=1):
        ev = s.get("evidence") or [{}]
        for e in ev:
            src = (e.get("source") or "论文未提供").replace("|", "\\|")
            quote = (e.get("quote") or "论文未提供").replace("|", "\\|")
            nums = " / ".join(e.get("numbers") or []) or "—"
            verified = "yes" if e.get("verified", True) else "no"
            rows.append(
                f"| {i} | {s.get('title','')} | {src} | "
                f"{e.get('kind','text')} | {quote} | {nums} | {verified} | "
                f"page-{i:02d}.png |")
    body = ("# 页级证据映射\n\n"
            "> 由 scripts/publish.py 依据 deck.json 生成；每页一行，可回溯到论文的\n"
            "> 图、表、章节或页码。\n\n" + "\n".join(rows) + "\n\n"
            "## 自检\n\n"
            "- [ ] 每个图/表编号都在 figure_index.json 里真实存在\n"
            "- [ ] 示意图已标 schematic，未与数据图混用\n"
            "- [ ] numbers 与论文逐字一致（含单位与有效位数）\n"
            "- [ ] verified=no 的条目已在 result.json 的 uncertainty 说明\n")
    (out / "evidence_map.md").write_text(body, encoding="utf-8")
    return out / "evidence_map.md"


def build_evidence(deck):
    """Page-level evidence records, mirrored from the deck into result.json."""
    rows = []
    for i, s in enumerate((deck or {}).get("slides", []), start=1):
        for e in (s.get("evidence") or []):
            rows.append({
                "page": i,
                "claim": s.get("title", ""),
                "source": e.get("source"),
                "kind": e.get("kind"),
                "quote": e.get("quote"),
                "numbers": e.get("numbers") or [],
                "verified": e.get("verified", True),
            })
    return rows


def build_rendering(out, work):
    rr = None
    for d in (work, out):
        p = d / "render_report.json"
        if p.exists():
            rr = json.loads(p.read_text(encoding="utf-8-sig"))
            break
    pv = out / "preview"
    previews = sorted(f"preview/{p.name}" for p in pv.glob("*.png")) if pv.is_dir() else []
    if not rr:
        return {"ok": False, "backend": None, "pdf": None, "previews": previews,
                "pages": 0, "errors": ["render_report.json 缺失：未做渲染核对"]}
    ok = bool(rr.get("rendered")) and not rr.get("errors")
    return {
        "ok": ok,
        "backend": rr.get("renderer"),
        "pdf": "slides.pdf" if (out / "slides.pdf").exists() else None,
        "previews": previews,
        "pages": rr.get("png_pages", len(previews)),
        "errors": rr.get("errors") or [],
        "warnings": rr.get("warnings") or [],
        "issues": rr.get("issues") or [],
    }


def build_notes(deck):
    slides = (deck or {}).get("slides", [])
    with_notes = [s for s in slides
                  if (s.get("speaker_notes") or {}).get("emphasis")]
    total_chars = sum(len(v) for s in slides
                      for v in (s.get("speaker_notes") or {}).values()
                      if isinstance(v, str))
    return {
        "presenter_notes_pages": len(with_notes),
        "slides": len(slides),
        "total_chars": total_chars,
        "location": "slides.pptx / notes_slide（备注页）",
    }


def build_provenance(case_path, case, tools):
    return {
        "skill": "paper-to-academic-slides",
        "version": "4.0",
        "pipeline": ["index_paper.py", "crop_figures.py", "validate_deck.py",
                     "build_pptx.py", "render_check.py", "publish.py"],
        "inputs": {
            "case": str(case_path),
            "paper": case.get("paper") or case.get("input") or case.get("pdf"),
            "template": cfg_template(case),
        },
        "tools": tools,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--status", default="success",
                    choices=["success", "partial", "failed"])
    ap.add_argument("--limits", default="无")
    ap.add_argument("--compare", default=None,
                    help="comparison.json produced by compare_arms.py")
    ap.add_argument("--uncertainty", action="append", default=[])
    ap.add_argument("--now", default=None)
    args = ap.parse_args()

    case_p = Path(args.case)
    case = {}
    if case_p.exists():
        case = json.loads(case_p.read_text(encoding="utf-8-sig"))
    else:
        print(f"[warn] case.json 不存在（{case_p}），output_contract 只能留空并报错",
              file=sys.stderr)

    out = Path(args.out)
    work = Path(args.work)
    out.mkdir(parents=True, exist_ok=True)
    staged = stage(work, out)
    if staged:
        print(f"staged {len(staged)} artifact(s) into {out}: {', '.join(staged)}")
    # evidence_map.md is a real deliverable, generated from the deck
    deck_path = work / "deck.json"
    if deck_path.exists() and not (out / "evidence_map.md").exists():
        write_evidence_map(out, deck_path)
        print("evidence_map.md generated from deck.json")
    deck = {}
    if deck_path.exists():
        try:
            deck = json.loads(deck_path.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            print(f"[warn] deck.json 不可解析: {exc}", file=sys.stderr)

    contract = case.get("output_contract", {}) or {}
    # The platform may express the contract as {"required_fields": [...]}:
    # those names must appear as top-level fields of result.json.
    required_names = []
    other_contract = contract
    if isinstance(contract, dict) and isinstance(contract.get("required_fields"), list):
        required_names = [str(x) for x in contract["required_fields"]]
        other_contract = {k: v for k, v in contract.items() if k != "required_fields"}
    missing = []
    resolved = fill_contract(other_contract, out, args.status, missing=missing) \
        if other_contract else {}

    now = args.now or datetime.now(timezone.utc).isoformat()
    result = {
        "case_id": case.get("case_id"),
        "status": args.status,
        "output_contract": resolved,
        "deliverables": {},
        "sources": {},
        "uncertainty": args.uncertainty,
        "change_log": [],
        "limits": args.limits,
        "generated_at": now,
    }
    for name in ("slides.pptx", "slides.pdf", "evidence_map.md",
                 "build_report.json", "render_report.json", "validation.json",
                 "comparison.json", "change_log.json"):
        p = out / name
        if p.exists():
            result["deliverables"][name] = {"path": name, "sha256": sha256(p),
                                            "bytes": p.stat().st_size}
    pv = out / "preview"
    if pv.is_dir():
        pngs = sorted(pv.glob("*.png"))
        result["deliverables"]["preview"] = {
            "path": "preview", "pages": len(pngs),
            "files": [p.name for p in pngs],
        }
    tools = {}
    for d in (work, out):
        rr = d / "render_report.json"
        if rr.exists():
            r = json.loads(rr.read_text(encoding="utf-8-sig"))
            tools["renderer"] = r.get("renderer")
            tools["rendered"] = r.get("rendered")
    br = out / "build_report.json"
    b = {}
    if br.exists():
        b = json.loads(br.read_text(encoding="utf-8-sig"))
        result["sources"].update({"mode": b.get("mode"),
                                  "template": b.get("template"),
                                  "slides": b.get("slides")})
        result["change_log"] = build_change_log(b)
    result["main_result"] = {
        "deck": "slides.pptx",
        "slides": b.get("slides", len(deck.get("slides", []))),
        "titles": [s.get("title", "") for s in deck.get("slides", [])],
        "figure_pages": sum(1 for s in deck.get("slides", [])
                            if any(f.get("image") for f in (s.get("figures") or []))),
        "table_pages": sum(1 for s in deck.get("slides", []) if s.get("table")),
    }
    if case:
        result["sources"].update({
            "case": str(case_p),
            "paper": case.get("paper") or case.get("input") or case.get("pdf"),
            "template": cfg_template(case),
        })
    result["sources"]["tools"] = tools
    result["evidence"] = build_evidence(deck)
    result["rendering"] = build_rendering(out, work)
    result["notes"] = build_notes(deck)
    result["provenance"] = build_provenance(case_p, case, tools)
    if args.compare and Path(args.compare).exists():
        cmp_data = json.loads(Path(args.compare).read_text(encoding="utf-8-sig"))
        d = out / "comparison.json"
        d.write_text(json.dumps(cmp_data, ensure_ascii=False, indent=2),
                     encoding="utf-8")
        result["deliverables"]["comparison.json"] = {
            "path": "comparison.json", "sha256": sha256(d),
            "bytes": d.stat().st_size}
        result["comparison"] = cmp_data.get("summary")

    if required_names:
        resolved = dict(resolved) if isinstance(resolved, dict) else {}
        rf = {}
        for name in required_names:
            if name in result and result[name] is not None:
                rf[name] = True
            else:
                rf[name] = False
                missing.append(f"required_fields.{name}")
        resolved["required_fields"] = rf
        result["output_contract"] = resolved

    (out / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    check = {
        "required": sorted(set(list(flatten(contract)) + required_names)),
        "missing": sorted(missing),
        "satisfied": not missing,
        "contract": contract,
        "resolved": result.get("output_contract", resolved),
    }
    (out / "contract_check.json").write_text(
        json.dumps(check, ensure_ascii=False, indent=2), encoding="utf-8")

    manifest = {"generated_at": now,
                "files": [{"path": p.name, "sha256": sha256(p),
                           "bytes": p.stat().st_size}
                          for p in sorted(out.iterdir()) if p.is_file()]}
    (out / "output_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"result.json -> {out / 'result.json'} (status={args.status})")
    if missing:
        print(f"[error] output_contract 有 {len(missing)} 个字段无法映射到实物："
              f"{', '.join(sorted(set(missing)))}", file=sys.stderr)
        sys.exit(1)
    print(f"[ok] output_contract 全部满足（{len(check['required'])} 个字段）")


def cfg_template(case):
    t = case.get("template")
    if t:
        return t
    files = case.get("files") or {}
    if isinstance(files, dict):
        for k, v in files.items():
            if "template" in k.lower() or "deck" in k.lower():
                return v
    return None


def flatten(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from flatten(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from flatten(v, f"{path}[{i}]")
    else:
        yield path


def build_change_log(b):
    log = []
    if b.get("stripped_from_template"):
        log.append(f"清理起始稿 {b['stripped_from_template']} 页，成品页数符合案例规定")
    for k, v in (b.get("per_slide") or {}).items():
        parts = [f"P{k}"]
        if v.get("action"):
            parts.append(f"action={v['action']}")
        if v.get("figures_placed"):
            parts.append(f"插图 {v['figures_placed']}")
        if v.get("table_shape_id"):
            parts.append("原生表格")
        if v.get("overflow_risk"):
            parts.append("标记溢出风险")
        if v.get("outside_slide"):
            parts.append("有图形越界")
        if v.get("missing_images"):
            parts.append("缺图")
        if len(parts) > 1:
            log.append("，".join(parts))
    return log


if __name__ == "__main__":
    main()