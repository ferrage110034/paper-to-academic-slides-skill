---
name: paper-to-academic-slides
description: 把科研论文或研究材料转换成结构清楚、证据可追溯到图/表原文、可在给定模板内编辑并已渲染核对过的学术演示（PPTX + PDF + 逐页 PNG + 页级证据映射 + result.json）。适用于"论文转 PPT""组会/答辩/会议汇报""按单位模板做学术幻灯片""把论文图表放上页面并保留出处"。自带图表索引、页级校验门禁、模板版式自适应、排版与渲染脚本；不负责论文结论本身的对错判断，也不负责科研绘图的设计美化。
---

# 论文转学术 PPT

## 0. 三条不可让步的原则

1. **证据页必须放论文里那张图本身。** 页面上写"图 2b"却不放图 2b，等于没有证据。
   （上一版提交在这一点上失分最多：脚本从不插图，证据页整页空白。）
2. **跑出来的东西才是交付物。** 文档承诺的每项能力，都必须有一个脚本能执行、有一个报告能证明。
3. **不许猜。** 论文没写就写"论文未提供"；渲染器缺失就写 `rendered=false`；
   数字找不到出处就进 `uncertainty`。宁可交 partial，不可交假 success。

## 1. 触发与边界

- **触发**：给定论文 PDF/材料 + 约束（听众、时长、页数、模板），要求产出学术演示。
- **不触发**：只要论文精读结论、只要文字润色、只要科研绘图美化。
- 本 Skill 只负责"论文内容 → 可讲、可核验、可编辑的幻灯片"这一段转换。

## 2. 运行契约（先读，决定后面所有路径）

| 位置 | 含义 |
|---|---|
| `/input/case.json` | 案例描述；`output_contract` 是输出字段的**唯一来源** |
| `/input/task.md` | 听众、时长、页数上限、模板要求 |
| `/app/work` | 中间产物（索引、裁图、deck、报告） |
| `/app/output` | 最终交付物（pptx/pdf/preview/evidence_map/result.json） |

预算：64 次模型请求、900 秒、单次响应 16384 tokens。**每一层做完就落盘**（见 §9）。

开工前把这几项记进 `work/intake.json`，缺项写"未提供"：论文路径、模板路径、
听众、时长、页数上限、语言、`output_contract` 全字段。

**判断 build 还是 edit**（这一步决定用哪个模式，做错就白做）：

- 案例给了"起始稿 / starting deck / 需要改编的现有稿" → **edit 模式**（§7B）
- 案例只给模板母版 → **build 模式**（§7A）
- 分不清就看 `task.md` 里有没有 "starting deck / edit / adapt / 改编" 字样；
  两者都要求时，先 build 再按 edit 计划改编。

## 3. 第一步：建图表索引（**在做任何页面之前**）

```bash
python3 scripts/index_paper.py --paper /input/paper.pdf \
    --out work/figure_index.json --text-out work/paper_text.json
```

产出 `work/figure_index.json`：论文里每张图/表的**编号、图题、所在页、是否示意图**，
以及**逐页全文**。这份索引是后面所有校验的基准。

- 索引里没有的编号，后面一律不许写。
- 图题含 schematic/示意/illustration/sketch 的，`schematic=true`，页面上必须标注
  "示意图，非实验数据"。
- PDF 加密 / 扫描件：先记 `uncertainty`，OCR 兜底（见 §10）。索引不全就降低
  证据页的野心，把该页标 partial，**不要编造图号**。

## 4. 第二步：裁出真图

```bash
python3 scripts/crop_figures.py --paper /input/paper.pdf \
    --index work/figure_index.json --out work/figs --dpi 200
```

每张图裁成一个 PNG，文件名即图号（`图2b.png`）。裁完**打开看一张**：
裁歪了就用手工框 `--image page.png --box l,t,r,b` 重裁。图是证据页的主体，
裁错等于证据错。

## 5. 第三步：主线（先写论证链，再谈页面）

写 4–6 句，存 `work/mainline.md`：

1. **研究问题**：要解决什么，为什么重要（1 句）
2. **现有缺口**：已有方法差在哪（1 句，只写论文说过的）
3. **本文做法**：核心方法/机制，写清方法名（1–2 句）
4. **关键证据**：支撑结论的是哪几张图/表，给了什么数字（保留单位）
5. **结论与限制**：论文自己承认的边界（1 句）

**自检**：如果这条链的顺序等于论文摘要的顺序，说明还在切片，重排成
"问题—做法—证据—结论"。

## 6. 第四步：页结构与证据（deck.json）

一页一个主张。标题就是主张的短句（≤20 字，动词开头）。正文 3–5 条，每条 ≤24 字。
结构见 `templates/deck-spec.json`，**关键字段**：

```json
{"type": "figure",
 "title": "活性位点在反应中重构",
 "bullets": ["结合能 3.2 kcal/mol", "与文献基准一致"],
 "figures": [{"paper_id": "图 2b", "caption": "原位 STEM 序列",
             "image": "work/figs/图2b.png", "schematic": false}],
 "speaker_notes": {"transition": "…", "emphasis": "…", "backup": "…"},
 "evidence": [{"source": "图 2b / 第 3.2 节", "kind": "figure",
               "quote": "论文原句", "numbers": ["3.2 kcal/mol"]}]}
```

硬规则：

1. **`figures[].image` 必填**（图/表页）。没有 image 的图页会被校验判失败，
   因为成品页上不会出现任何图——这正是上一版的主要失分点。
2. `paper_id` 必须是索引里存在的编号，`表 N` 与 `图 N` 不可互替。
3. `quote` 逐字摘录，≤80 字，允许省略号但不许改写。
4. `numbers` 逐字搬运：不改有效位数、不换单位、不加四舍五入。
5. 示意图 `schematic=true`；他人结果 `external=true` 并在页面标注出处。
6. 讲稿三段式（过渡/强调/备答），**不得复述页面文字**，≤120 字/页。

## 7A. 第五步（build）：在模板母版里生成

```bash
python3 scripts/validate_deck.py --deck work/deck.json \
    --index work/figure_index.json --json work/validation.json
python3 scripts/build_pptx.py --deck work/deck.json --out work/slides.pptx \
    --template /input/template.pptx --max-slides 12 \
    --report work/build_report.json
```

**先校验、后排版**：校验不过就改 deck，不要带着结构性问题去排版。

脚本行为（对照上一版的缺陷）：

| 缺陷（v1） | 现在 |
|---|---|
| 追加到模板，起始稿留在成品里 | 默认剥离起始稿；`--keep-existing` 才保留 |
| 按英文版式名查找，中文模板全塌成一页 | 按**占位符结构**选版式；拒绝标题在下半部的版式 |
| 硬编码 11.5 英寸，4:3 溢出画布 | 几何全部从 `slide_width/height` 推导 |
| 从不插图，证据页空白 | `figures[].image` 真插图，保持长宽比，图注+示意图标记 |
| 不支持表格 | 原生可编辑表格 |
| 无机器可读报告 | `build_report.json`：逐页版式/图数/越界/溢出估算 |

页数上限是硬约束：`--max-slides` 超了**直接报错**，删内容而不是加页。

## 7B. 第五步（edit）：改编起始稿

起始稿不是用来当草稿的，是要在**保留母版与版式**的前提下改编。写
`work/edit_plan.json`：

```json
{"slides": [
  {"action": "keep"},
  {"action": "edit", "title": "新主张", "bullets": ["…"],
   "figures": [{"paper_id": "图 2b", "image": "work/figs/图2b.png"}],
   "evidence": [{"source": "图 2b / 第 3.2 节"}]},
  {"action": "delete"},
  {"action": "insert-after", "type": "figure", "title": "…", "…": "…"}
]}
```

```bash
python3 scripts/build_pptx.py --edit-plan work/edit_plan.json \
    --template /input/starting_deck.pptx --out work/slides.pptx \
    --report work/build_report.json
```

- `keep` 原样保留（并在 change_log 记一笔）；
- `edit` 只改占位符内容，**母版、版式、配色、页脚不动**；
- `delete` 删页；`insert-after` 在第 i 页后插一页；
- 每一页都在 `build_report.json` 里留下 action，供复核"哪些页改过"。

## 8. 第六步：渲染核对（**必须做，且必须由脚本做**）

```bash
python3 scripts/render_check.py --pptx work/slides.pptx --outdir work \
    --expect-slides 12 --json work/render_report.json
```

脚本会：优先 LibreOffice 导出 PDF，失败退 PowerPoint COM；PDF 转逐页 PNG；
再读回 PPTX 复核页数、图片数、表格数、备注非空、字号下限、越界形状。
产出 `work/render_report.json`（`rendered`、`renderer`、`png_pages`、`issues`）。

**读到 `rendered=false` 就不是合格交付**：要么装渲染器，要么在 `result.json`
写 `status=partial` 并把"未渲染核对"写进 `limits`。不许写 success。

逐页看一眼 PNG（至少证据页和最长的一页）：图在不在、有没有压字、字号是否过小。

## 9. 第七步：发布与 result.json

```bash
python3 scripts/publish.py --case /input/case.json --work work --out /app/output \
    --status success --limits "无"
```

`publish.py` 把 `output_contract` 递归映射到实物，**缺字段直接报错退出**，
并写 `result.json` / `contract_check.json` / `output_manifest.json`。

`result.json` 必含：`case_id`、`output_contract`（全部字段）、`status`、
`sources`（论文/模板/工具版本）、`uncertainty`、`change_log`、`limits`，
以及可核验顶层字段 `main_result` / `evidence` / `rendering` / `notes` / `provenance`：

| 字段 | 内容 |
|---|---|
| `main_result` | 页数、各页标题、含图页数与含表页数 |
| `evidence` | 逐页 `page/claim/source/kind/quote/numbers/verified` |
| `rendering` | `ok`、`backend`、`pdf`、`previews[]`、`pages`、`issues` |
| `notes` | 备注页数、总字数、存放位置 |
| `provenance` | 技能版本、流水线步骤、输入路径、工具版本 |

**契约有两种形态**，`publish.py` 都支持：

1. 对象形式：`{"editable_slides": true, "rendered_pdf": true, ...}` → 映射到实物路径；
2. 字段名形式：`{"required_fields": ["case_id", "status", "evidence", ...]}`
   → 逐项检查 `result.json` 是否存在该顶层字段，缺一项即报错退出。

不要自己编字段清单：契约永远从 `/input/case.json` 读，平台换契约就跟着换。

**预算受限时的落盘顺序**（每完成一层就写盘）：

1. `work/figure_index.json`（索引，永远先做）
2. `work/mainline.md`（论证链，几句话也有价值）
3. `work/deck.json`（页级主张 + 证据，即使没有 pptx 也可复核）
4. `work/slides.pptx` + `build_report.json`
5. `work/slides.pdf` + `preview/` + `render_report.json`
6. `/app/output/result.json`

第 3 层就耗尽预算时，交 `status=partial`，`limits` 写明缺哪层，**不要交空壳**。

## 10. 异常处理

| 情况 | 处置 |
|---|---|
| PDF 加密 | 记 uncertainty，OCR 兜底；仍失败 `status=failed` 并写明 |
| 扫描件/OCR 质量差 | 关键数字标 `verified=no` 进 uncertainty，不猜 |
| 公式是图片 | 保留原图或写"见原论文式 (n)"，不手抄公式 |
| 图表裁不出来 | 页面用原页截图占位 + 证据定位照写，`uncertainty` 说明"裁图失败" |
| 图表在附录 | 证据定位写实际位置（附录图 A1），不重编号 |
| 表格跨页 | 证据映射标"续表"，保留完整表号 |
| 模板占位符不足 | 新建文本框但沿用模板配色字体，`change_log` 注明 |
| 模板只读/受保护 | 尽量沿用途版式；无法保留母版时写明，不强行破坏 |
| 字体缺失 | 用 `font-discovery` 找替代，记进 `sources.tools` |
| 页数超限 | 删背景/次要点下沉备注，不压字号；`--max-slides` 会直接拦 |
| 没有渲染器 | `rendered=false` + `status=partial` + limits，**不假装渲染过** |
| 输入 JSON 带 UTF-8 BOM | 各脚本用 `utf-8-sig` 读；`GITHUB_URL.txt` 必须写无 BOM |
| 需要可复跑 | `build_pptx.py` 归一封包时间戳，`render_check.py` 归一 PDF 时间戳，两次运行哈希一致 |
| 找不到论文/模板 | 停下，`status=failed`，写明缺什么，不臆造 |

## 11. 交付前自查（逐项打勾，机器能查的已由脚本查）

- [ ] `figure_index.json` 存在，所有图号都在索引里
- [ ] 每个图/表页的 `figures[].image` 存在且已人工看过一眼
- [ ] `validate_deck.py` 返回 `[ok]`（或残留错误已进 uncertainty）
- [ ] 页数 = 案例规定页数（`render_check.py --expect-slides` 会核）
- [ ] `build_report.json` 无 `outside_slide`、无未处理 `overflow_risk`
- [ ] `render_report.json` `rendered=true`，PDF 页数 = deck 页数
- [ ] 证据页 PNG 里**看得见图**，不是一片空白
- [ ] 每页有 evidence（source/kind/quote/numbers）
- [ ] 讲稿不含页面原句
- [ ] `contract_check.json` 的 `satisfied=true`
- [ ] `result.json` 的 status 与实际相符（渲染失败就不是 success）

## 12. 增益对照（可选但强烈建议，直接影响 25 分）

```bash
python3 scripts/compare_arms.py \
    --baseline runs/baseline --skill runs/skill \
    --index work/figure_index.json --out runs/comparison.json \
    --template-version "school-2026" --tool-version "python-pptx 1.0.2" \
    --baseline-seconds 610 --skill-seconds 480 \
    --baseline-edited-pages 9 --skill-edited-pages 3
```

同一篇论文、同一模板、同一页数上限、同一工具版本，各跑一次，
两臂各留 `deck.json` 与 `build_report.json`。脚本按 4 项页级指标打分，
输出 `page_accuracy` / `mainline_hits` / `layout_compliance` 与差值。
缺 `deck.json` 的臂记为 failed，**不填猜数**。

`publish.py --compare runs/comparison.json` 会把结论写进 `result.json`。

## 13. 文件清单

```text
SKILL.md                     本文件（主指令）
README.md                    使用说明、依赖、版本、限制、维护
SUBMISSION.md                好任务 / 好作品 / 好效果
ITERATIONS.md                本版相对 68.67 分那一版的逐项改动与实测
GITHUB_URL.txt               GitHub 公开作品链接（首行，无 BOM）
SELF_EVAL.md                    按官方五维的可复核自评（不含 GitHub 加分）
references/method-notes.md   主线提取、失败模式、信息密度、创新边界
references/comparison-protocol.md  公平对照协议（字段与判定）
examples/minimal-call.md     最小调用示例（示意，非案例结果）
examples/golden/run.py       一条命令复跑金标准示例
examples/golden/make_fixture.py  现场生成夹具（提交包不含二进制）
examples/golden/deck.json    6 页金标准 deck
examples/golden/README.md    金标准说明与"你应该看到什么"
examples/golden/evidence_map.md  金标准证据映射 + 门禁实测输出
templates/deck-spec.json     deck 结构模板
templates/edit-plan.json     edit 模式计划模板
templates/evidence-map.md    页级证据映射表模板
templates/result-template.json  result.json 模板
scripts/index_paper.py       建图表索引 + 逐页文本
scripts/crop_figures.py      裁出论文里的真图
scripts/validate_deck.py     拿论文原文做门禁（图号/引文/数字/单位/示意图）
scripts/build_pptx.py        生成 pptx（build / edit 双模式，插图，自适应版式，可复跑）
scripts/render_check.py      渲染 PDF+PNG 并读回复核（PDF 时间戳归一化）
scripts/compare_arms.py      两臂对照打分
scripts/publish.py           搬产物、映射 output_contract（含 required_fields）、写 result.json
tests/run_all.py             回归测试（36 项，覆盖上一版全部失分点）
tests/make_pdf.py            无第三方依赖生成可抽取文本的 PDF
tests/make_fixture.py        生成模板 + 起始稿 + 图
```

依赖：`python-pptx`、`pillow`、`pypdf`（必需）；`pymupdf` 或 `pdf2image`
（裁图/PNG，缺则降级并在 limits 说明）；`LibreOffice` 或
Windows PowerPoint（渲染，缺则 `rendered=false`）。