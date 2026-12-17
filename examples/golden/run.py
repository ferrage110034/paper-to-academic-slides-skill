"""Reproduce the golden example end to end (cross-platform, no shell needed).

    python3 examples/golden/run.py

Steps: regenerate fixture (text-only package ships no binaries) -> index ->
gate -> build -> render -> publish. Output lands in examples/golden/_out/.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SCRIPTS = ROOT / "scripts"
FIX = HERE / "fixture"
OUT = HERE / "_out"
WORK = OUT / "work"


def vendor_paths():
    """Pick up locally vendored deps so no env setup is required."""
    for cand in (ROOT.parent / "_vendor", ROOT / "_vendor",
                 ROOT / "_run" / "pylibs"):
        if cand.is_dir():
            yield str(cand)


def run(args, expect=None):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    extra = list(vendor_paths())
    if extra:
        env["PYTHONPATH"] = os.pathsep.join(extra + [env.get("PYTHONPATH", "")])
    r = subprocess.run([sys.executable] + [str(a) for a in args],
                       capture_output=True, text=True, encoding="utf-8", env=env)
    print(r.stdout.rstrip())
    if r.stderr.strip():
        print(r.stderr.rstrip(), file=sys.stderr)
    if expect is not None and r.returncode != expect:
        print(f"[stop] rc={r.returncode}: {' '.join(map(str, args))}")
        sys.exit(1)
    return r


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    WORK.mkdir(parents=True)

    # 0. binaries are not shipped: regenerate them from text
    if not (FIX / "paper.pdf").exists() or not (FIX / "template.pptx").exists():
        print("== 0/6 regenerate text-only fixture")
        run([HERE / "make_fixture.py"], expect=0)

    # 1. index
    print("== 1/6 index the paper")
    run([SCRIPTS / "index_paper.py", "--paper", FIX / "paper.pdf",
         "--out", WORK / "figure_index.json"], expect=0)

    # 2. point the deck at a real cropped figure
    print("== 2/6 stage the figure")
    (WORK / "figs").mkdir(parents=True, exist_ok=True)
    shutil.copy(FIX / "fig2b.png", WORK / "figs" / "图2b.png")
    deck = json.loads((HERE / "deck.json").read_text(encoding="utf-8"))
    for s in deck["slides"]:
        for f in s.get("figures", []):
            img = f.get("image")
            if img:
                f["image"] = str((WORK / "figs" / Path(img).name).resolve())
    (WORK / "deck.json").write_text(json.dumps(deck, ensure_ascii=False, indent=2),
                                    encoding="utf-8")

    # 3. gate
    print("== 3/6 gate the deck against the paper")
    run([SCRIPTS / "validate_deck.py", "--deck", WORK / "deck.json",
         "--index", WORK / "figure_index.json",
         "--json", WORK / "validation.json"], expect=0)

    # 4. build
    print("== 4/6 build the pptx")
    run([SCRIPTS / "build_pptx.py", "--deck", WORK / "deck.json",
         "--out", WORK / "slides.pptx", "--template", FIX / "template.pptx",
         "--max-slides", "6", "--report", WORK / "build_report.json"], expect=0)

    # 5. render
    print("== 5/6 render and inspect")
    r = run([SCRIPTS / "render_check.py", "--pptx", WORK / "slides.pptx",
             "--outdir", WORK, "--expect-slides", "6",
             "--json", WORK / "render_report.json"])
    rendered = json.loads(
        (WORK / "render_report.json").read_text(encoding="utf-8")).get("rendered")
    if not rendered:
        print("[note] no renderer: publishing as partial, not success")

    # 6. publish
    print("== 6/6 publish")
    case = {"case_id": "golden-example",
            "paper": str(FIX / "paper.pdf"),
            "template": str(FIX / "template.pptx"),
            "output_contract": {"editable_slides": True, "rendered_pdf": True,
                                "rendered_preview": True, "evidence_map": True,
                                "status": "success"}}
    (WORK / "case.json").write_text(json.dumps(case, ensure_ascii=False,
                                               indent=2), encoding="utf-8")
    shutil.copy(WORK / "slides.pptx", WORK.parent / "slides_tmp.pptx")
    (WORK.parent / "slides_tmp.pptx").unlink()
    run([SCRIPTS / "publish.py", "--case", WORK / "case.json",
         "--work", WORK, "--out", OUT / "output",
         "--status", "success" if rendered else "partial",
         "--limits", "无" if rendered else "未渲染核对：没有可用的渲染器"],
        expect=0)

    print()
    print(f"done -> {OUT / 'output'}")
    print(f"  open {OUT / 'output' / 'slides.pptx'}")
    if rendered:
        print(f"  look at {OUT / 'output' / 'preview' / 'page-03.png'}"
              f"  <- the evidence page must show the figure")


if __name__ == "__main__":
    main()