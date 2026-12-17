"""End-to-end regression test for the v3 skill package.

Runs the real scripts in order on a synthetic paper + zh-CN template with a
starting deck, and asserts the behaviours that the 68.67-point submission
lacked. Every assertion maps to a defect measured on the old package.

Usage:
    python tests/run_all.py [--workdir DIR]

Exit 0 = all checks pass. Exit 1 = at least one defect reproduced.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
PY = sys.executable
CHECKS = []


def check(name, cond, detail=""):
    CHECKS.append((name, bool(cond), detail))
    mark = "PASS" if cond else "FAIL"
    print(f"[{mark}] {name}" + (f"  ({detail})" if detail else ""))


def vendor_paths():
    """Add any locally vendored deps so the suite runs without env setup.

    Looks for ../_vendor and ../_run/pylibs next to the package; neither is
    part of the submission, they just make local runs reproducible.
    """
    for cand in (ROOT.parent / "_vendor", ROOT / "_vendor",
                 ROOT / "_run" / "pylibs"):
        if cand.is_dir():
            sys.path.insert(0, str(cand))


def run(args, expect=0):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    parts = [str(ROOT.parent / "_vendor"), str(ROOT / "_vendor"),
             str(ROOT / "_run" / "pylibs")]
    parts = [p for p in parts if Path(p).is_dir()]
    if parts:
        env["PYTHONPATH"] = os.pathsep.join(parts + [env.get("PYTHONPATH", "")])
    r = subprocess.run([PY] + [str(a) for a in args], capture_output=True,
                       text=True, encoding="utf-8", env=env)
    if expect is not None and r.returncode != expect:
        print(f"  cmd failed rc={r.returncode}: {' '.join(map(str, args))}")
        print(f"  stdout: {r.stdout[-800:]}")
        print(f"  stderr: {r.stderr[-800:]}")
    return r


def make_fixture(work):
    work.mkdir(parents=True, exist_ok=True)
    run([ROOT / "tests" / "make_pdf.py", work / "paper.pdf"])
    # template + starting deck, zh-CN layout names
    from pptx import Presentation
    from pptx.util import Inches
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    for lay, name in zip(prs.slide_layouts,
                         ["标题幻灯片", "标题和内容", "节标题", "两栏内容", "仅标题", "空白"]):
        lay.name = name
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = "【起始稿】模板示例页"
    s.placeholders[1].text = "单位 / 页脚"
    s2 = prs.slides.add_slide(prs.slide_layouts[1])
    s2.shapes.title.text = "【起始稿】第二页"
    s2.placeholders[1].text = "起始稿正文"
    prs.save(work / "template.pptx")
    # a figure image
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1200, 800), "white")
    d = ImageDraw.Draw(im)
    for i in range(6):
        d.rectangle([100 + i * 160, 700 - i * 70, 160 + i * 160, 700],
                    fill=(40, 70, 140))
    (work / "fig2b.png").parent.mkdir(parents=True, exist_ok=True)
    im.save(work / "fig2b.png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=str(ROOT / "_test"))
    args = ap.parse_args()
    work = Path(args.workdir)
    if work.exists():
        shutil.rmtree(work)
    make_fixture(work)
    (work / "figs").mkdir(exist_ok=True)
    shutil.copy(work / "fig2b.png", work / "figs" / "图2b.png")

    # ---- 1. index
    r = run([SCRIPTS / "index_paper.py", "--paper", work / "paper.pdf",
             "--out", work / "figure_index.json"])
    idx = json.loads((work / "figure_index.json").read_text(encoding="utf-8"))
    ids = {f["id"] for f in idx["figures"]}
    check("index 抽到图 2b 与 表 1", {"图 2b", "表 1"} <= ids, str(sorted(ids)))
    check("index 记录到逐页文本", idx.get("pages", 0) >= 3)

    deck = {"slides": [
        {"type": "figure", "title": "位点在反应中重构",
         "bullets": ["结合能 3.2 kcal/mol", "与文献基准一致"],
         "figures": [{"paper_id": "图 2b", "caption": "Operando STEM sequence",
                      "image": str(work / "figs" / "图2b.png"),
                      "schematic": False}],
         "speaker_notes": {"transition": "从缺口到证据", "emphasis": "3.2 一致",
                           "backup": "见图 3"},
         "evidence": [{"source": "图 2b / 第 2 页", "kind": "figure",
                       "quote": "The binding energy is 3.2 kcal/mol",
                       "numbers": ["3.2 kcal/mol"]}]},
        {"type": "table", "title": "两种条件的能垒对比",
         "bullets": ["数据见下表"],
         "table": [["条件", "E_a (kcal/mol)"], ["A", "3.2"], ["B", "5.1"]],
         "speaker_notes": {"transition": "扩到两条件", "emphasis": "B 更高",
                           "backup": "表 1"},
         "evidence": [{"source": "表 1 / 第 3 页", "kind": "table",
                       "quote": "under condition B it is 5.1 kcal/mol",
                       "numbers": ["5.1 kcal/mol"]}]},
    ]}
    (work / "deck.json").write_text(json.dumps(deck, ensure_ascii=False),
                                    encoding="utf-8")

    # ---- 2. gate accepts a clean deck
    r = run([SCRIPTS / "validate_deck.py", "--deck", work / "deck.json",
             "--index", work / "figure_index.json"], expect=0)
    check("门禁放行干净 deck", r.returncode == 0, r.stdout.strip()[:80])

    # ---- 3. gate rejects exactly what v1 let through
    bad = json.loads(json.dumps(deck))
    bad["slides"][0]["figures"][0]["paper_id"] = "图 9z"
    bad["slides"][0]["evidence"][0]["source"] = "图 9z / 第 2 页"
    bad["slides"][0]["evidence"][0]["quote"] = "这句引文是编造的，论文里没有"
    bad["slides"][1]["evidence"][0]["numbers"] = ["3.2 kJ/mol"]
    bad["slides"][1]["evidence"][0]["source"] = "第 2 页"
    (work / "deck_bad.json").write_text(json.dumps(bad, ensure_ascii=False),
                                        encoding="utf-8")
    r = run([SCRIPTS / "validate_deck.py", "--deck", work / "deck_bad.json",
             "--index", work / "figure_index.json"], expect=1)
    out = r.stdout + r.stderr
    check("门禁拦下不存在的图号", "图 9z" in out and "不存在" in out)
    check("门禁拦下编造的引文", "逐字命中" in out)
    check("门禁拦下被改写的单位", "3.2 kJ/mol" in out)

    # ---- 4. build: strips starting deck, picks localized layouts, inserts picture
    r = run([SCRIPTS / "build_pptx.py", "--deck", work / "deck.json",
             "--out", work / "slides.pptx", "--template", work / "template.pptx",
             "--report", work / "build_report.json"])
    rep = json.loads((work / "build_report.json").read_text(encoding="utf-8"))
    check("build 剥离了起始稿", rep["stripped_from_template"] == 2,
          f"stripped={rep['stripped_from_template']}")
    check("build 输出页数 = deck 页数", rep["slides"] == 2)
    check("图页真的插了图",
          rep["per_slide"]["1"].get("figures_placed") == 1)
    check("中文模板版式未塌陷",
          rep["per_slide"]["1"]["layout"] == "空白",
          rep["per_slide"]["1"]["layout"])
    check("表页插入了原生表格",
          "table_shape_id" in rep["per_slide"]["2"])
    check("无形状越界",
          not any(v.get("outside_slide") for v in rep["per_slide"].values()))

    from pptx import Presentation
    prs = Presentation(work / "slides.pptx")
    check("PPTX 里确实存在图片形状",
          sum(1 for s in prs.slides for sh in s.shapes if sh.shape_type == 13) == 1)
    check("PPTX 里确实存在表格形状",
          sum(1 for s in prs.slides for sh in s.shapes if sh.has_table) == 1)

    # ---- 4b. the same inputs must produce byte-identical pptx (reproducible)
    run([SCRIPTS / "build_pptx.py", "--deck", work / "deck.json",
         "--out", work / "slides_twice.pptx", "--template", work / "template.pptx"])
    check("同一输入两次 build 字节一致（可复跑）",
          (work / "slides.pptx").read_bytes() == (work / "slides_twice.pptx").read_bytes())

    # ---- 5. 4:3 fallback must not overflow
    r = run([SCRIPTS / "build_pptx.py", "--deck", work / "deck.json",
             "--out", work / "slides_43.pptx",
             "--report", work / "build_report_43.json"])
    rep43 = json.loads((work / "build_report_43.json").read_text(encoding="utf-8"))
    check("4:3 无模板时无越界",
          not any(v.get("outside_slide") for v in rep43["per_slide"].values()),
          f"canvas={rep43['slides']}")

    # ---- 6. edit mode keeps the master and edits placeholders
    plan = {"slides": [
        {"action": "edit", "title": "改写后的第一页", "bullets": ["要点"]},
        {"action": "delete"},
        {"action": "insert-after", "type": "figure", "title": "新增图页",
         "bullets": ["数字 3.2 kcal/mol"],
         "figures": [{"paper_id": "图 2b", "image": str(work / "figs" / "图2b.png"),
                      "caption": "STEM"}],
         "evidence": [{"source": "图 2b / 第 2 页", "kind": "figure",
                       "quote": "The binding energy is 3.2 kcal/mol",
                       "numbers": ["3.2 kcal/mol"]}]},
    ]}
    (work / "edit_plan.json").write_text(json.dumps(plan, ensure_ascii=False),
                                         encoding="utf-8")
    r = run([SCRIPTS / "build_pptx.py", "--edit-plan", work / "edit_plan.json",
             "--template", work / "template.pptx",
             "--out", work / "slides_edit.pptx",
             "--report", work / "build_report_edit.json"])
    erep = json.loads((work / "build_report_edit.json").read_text(encoding="utf-8"))
    check("edit 模式识别起始稿页数", erep["starting_deck_slides"] == 2)
    check("edit 模式执行了 delete", 2 in erep.get("deleted", []),
          f"deleted={erep.get('deleted')}")
    check("edit 模式执行了 insert-after",
          any(v.get("action") == "insert-after" for v in erep["per_slide"].values()))
    check("edit 模式插图成功",
          any(v.get("figures_placed") for v in erep["per_slide"].values()))
    eprs = Presentation(work / "slides_edit.pptx")
    check("edit 保留了起始稿母版（版式名仍是中文）",
          eprs.slides[0].slide_layout.name in ("标题幻灯片", "Title Slide"),
          eprs.slides[0].slide_layout.name)

    # ---- 7. render check reports honestly
    r = run([SCRIPTS / "render_check.py", "--pptx", work / "slides.pptx",
             "--outdir", work, "--expect-slides", "2",
             "--json", work / "render_report.json"], expect=None)
    rr = json.loads((work / "render_report.json").read_text(encoding="utf-8"))
    check("render_report 有 rendered 字段", "rendered" in rr)
    if rr["rendered"]:
        check("渲染出了 PDF", bool(rr.get("pdf")))
        check("PNG 页数 = deck 页数", rr.get("png_pages") == 2,
              f"png={rr.get('png_pages')}")
    else:
        check("无渲染器时如实报 rendered=false（不假装成功）", True)

    # ---- 8. publish maps the contract or fails loudly
    # contract resolves against artifacts that publish must STAGE from work/
    case = {"case_id": "t-1", "paper": "paper.pdf",
            "output_contract": {"editable_slides": True, "rendered_pdf": True,
                                "evidence_map": True, "status": "success"}}
    (work / "case.json").write_text(json.dumps(case, ensure_ascii=False),
                                    encoding="utf-8")
    out = work / "output"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    # deliberately leave `out` EMPTY: publish must copy from work itself
    r = run([SCRIPTS / "publish.py", "--case", work / "case.json",
             "--work", work, "--out", out, "--status", "success",
             "--limits", "无"], expect=None)
    res_p = out / "result.json"
    check("publish 写出 result.json", res_p.exists())
    if res_p.exists():
        res = json.loads(res_p.read_text(encoding="utf-8"))
        check("result.json 含 case_id", res.get("case_id") == "t-1")
        check("result.json 的 status 字段是字符串", res.get("status") == "success")
        check("evidence_map.md 被真实生成", (out / "evidence_map.md").exists())
        check("有 contract_check.json", (out / "contract_check.json").exists())
        # the real regression: artifacts must be copied into /app/output
        check("publish 把 slides.pptx 搬进了 output", (out / "slides.pptx").exists())
        check("publish 的契约布尔字段为 true（不是静默 false）",
              res["output_contract"].get("editable_slides") is True,
              str(res["output_contract"]))
        check("publish 未把缺字段报成满足",
              json.loads((out / "contract_check.json").read_text(encoding="utf-8")
                         )["satisfied"] is True)
        check("result.json 含可核验顶层字段",
              all(k in res for k in ("rendering", "evidence", "notes",
                                     "provenance", "main_result")),
              str([k for k in ("rendering", "evidence", "notes", "provenance",
                               "main_result") if k not in res]))
        check("rendering.ok 为 true 且带逐页预览",
              bool((res.get("rendering") or {}).get("ok"))
              and bool((res.get("rendering") or {}).get("previews")))

    # ---- 9. comparison refuses to invent a delta against zero pages
    (work / "runs" / "base").mkdir(parents=True, exist_ok=True)
    (work / "runs" / "base" / "deck.json").write_text(
        json.dumps({"slides": [{"type": "content", "title": "普通页",
                                "bullets": ["要点"], "evidence": []}]},
                   ensure_ascii=False), encoding="utf-8")
    (work / "runs" / "skill").mkdir(parents=True, exist_ok=True)
    shutil.copy(work / "deck.json", work / "runs" / "skill" / "deck.json")
    shutil.copy(work / "build_report.json", work / "runs" / "skill" / "build_report.json")
    r = run([SCRIPTS / "compare_arms.py",
             "--baseline", work / "runs" / "base",
             "--skill", work / "runs" / "skill",
             "--index", work / "figure_index.json",
             "--out", work / "runs" / "comparison.json"], expect=None)
    cmp = json.loads((work / "runs" / "comparison.json").read_text(encoding="utf-8"))
    check("对照：缺 build_report 的臂不被算作满分",
          cmp["summary"].get("verifiable") is False,
          f"judged={cmp['summary'].get('judged_pages')}")
    check("对照：无证据时不给出增益数字",
          cmp["summary"].get("page_accuracy_delta") is None)

    # ---- summary
    passed = sum(1 for _, ok, _ in CHECKS if ok)
    print(f"\n=== {passed}/{len(CHECKS)} checks passed ===")
    fails = [n for n, ok, _ in CHECKS if not ok]
    if fails:
        print("failed:", ", ".join(fails))
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()