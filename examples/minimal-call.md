# 最小调用示例（示意，非正式案例结果）

> 本文件只说明接口与完整流程，所有数值与图号均为示意，**不冒充正式案例结果**。
> 正式案例由平台提供，脚本运行逻辑与此完全一致。

## 1. 输入（示意）

`/input/case.json`：

```json
{
  "case_id": "demo-001",
  "paper": "/input/paper.pdf",
  "template": "/input/template.pptx",
  "audience": "同行科研人员",
  "time_min": 10,
  "max_slides": 6,
  "output_contract": {
    "editable_slides": true,
    "rendered_pdf": true,
    "rendered_preview": true,
    "evidence_map": true,
    "status": "success"
  }
}
```

`/input/task.md`（示意）：把论文做成 10 分钟组会汇报，页数 ≤ 6，使用给定模板。

## 2. 执行

### 2.1 建索引

```bash
$ python3 scripts/index_paper.py --paper /input/paper.pdf \
      --out work/figure_index.json --text-out work/paper_text.json
indexed 2 figures/tables over 3 pages -> work/figure_index.json
  图 2b    p2    原位 STEM 序列显示活性位点在反应中重构
  表 1     p3    三种条件下的活化能
```

### 2.2 裁真图

```bash
$ python3 scripts/crop_figures.py --paper /input/paper.pdf \
      --index work/figure_index.json --out work/figs --dpi 200
  图 2b    p2   -> 图2b.png (1693x1131)
  表 1     p3   -> 表1.png (1693x1233)
[ok] 2 张图写入 work/figs
```

### 2.3 写 deck（片段）

```json
{"slides": [
  {"type": "figure", "title": "活性位点在反应中重构",
   "bullets": ["结合能 3.2 kcal/mol", "与文献基准一致"],
   "figures": [{"paper_id": "图 2b", "caption": "原位 STEM 序列",
                "image": "work/figs/图2b.png", "schematic": false}],
   "speaker_notes": {"transition": "从缺口转到证据",
                     "emphasis": "3.2 与基准一致，说明重构真实存在",
                     "backup": "图 3 给出温度依赖"},
   "evidence": [{"source": "图 2b / 第 3.2 节 / 第 5 页", "kind": "figure",
                 "quote": "The binding energy is 3.2 kcal/mol",
                 "numbers": ["3.2 kcal/mol"]}]}
]}
```

### 2.4 门禁

```bash
$ python3 scripts/validate_deck.py --deck work/deck.json \
      --index work/figure_index.json --json work/validation.json
[stats] slides=6 figrefs=2/2 quotes=3/3 numbers=2/2 units=2/2
[ok] 校验通过
```

若把 `图 2b` 改成 `图 9z`、或把 quote 改写成"意思差不多"的句子：

```bash
[error] slide[3]: 引用了论文中不存在的 图 9z（论文实际有：图 2b, 表 1）
[error] slide[3]: 引文未在论文中逐字命中（可能被改写或编造）：「结合能为3.2…」
[fail] 2 个硬错误：先修 deck，不要带病排版
```

### 2.5 生成

```bash
$ python3 scripts/build_pptx.py --deck work/deck.json \
      --out work/slides.pptx --template /input/template.pptx \
      --max-slides 6 --report work/build_report.json
wrote work/slides.pptx with 6 slides (build mode)
stripped 2 starting-deck slides
report -> work/build_report.json
```

### 2.6 渲染核对

```bash
$ python3 scripts/render_check.py --pptx work/slides.pptx --outdir work \
      --expect-slides 6 --json work/render_report.json
slides=6 canvas=[13.33, 7.5]in rendered=True png=6
```

### 2.7 发布

```bash
$ python3 scripts/publish.py --case /input/case.json --work work \
      --out /app/output --status success --limits "无"
result.json -> /app/output/result.json (status=success)
[ok] output_contract 全部满足（5 个字段）
```

## 3. 示意输出

```text
/app/output/
  slides.pptx                可编辑演示（6 页，含 2 张论文原图 + 1 张原生表格）
  slides.pdf                 渲染件（6 页）
  preview/page-01..06.png    逐页预览
  evidence_map.md            页级证据定位（6 行）
  result.json                {case_id, output_contract, status, sources,
                              uncertainty, change_log, limits}
  contract_check.json        契约字段逐项对照
  output_manifest.json       产物清单 + sha256
```

`result.json` 片段（示意）：

```json
{
  "case_id": "demo-001",
  "status": "success",
  "output_contract": {
    "editable_slides": "slides.pptx",
    "rendered_pdf": "slides.pdf",
    "rendered_preview": "preview",
    "evidence_map": "evidence_map.md",
    "status": "success"
  },
  "sources": {"mode": "build", "template": "/input/template.pptx",
              "tools": {"renderer": "powerpoint-com", "rendered": true}},
  "uncertainty": ["表 1 为跨页续表，引用时保留完整表号"],
  "change_log": ["清理起始稿 2 页，成品页数符合案例规定",
                 "P3，插图 1"],
  "limits": "无"
}
```