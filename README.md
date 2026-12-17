# paper-to-academic-slides

把科研论文转换成**主线成立、证据可追到图/表原文、可在给定模板内编辑、且已渲染核对过**的
学术演示（PPTX + PDF + 逐页 PNG + 页级证据映射 + result.json）。

GitHub 公开作品：<https://github.com/ferrage110034/paper-to-academic-slides-skill>

## 它解决的具体问题

通用做法（包括本 Skill 的上一版）最容易在同一个地方塌掉：**证据页上只有"图 2b"几个字，
没有图 2b 本身**。页面上没有图，评审就无法核验"这个结论有没有被论文的图支持"，
于是"任务完成度"和"结果可核验性"一起失分。

本 Skill 把这件事做成一条可执行的链：

```text
论文 PDF ──index_paper.py──► figure_index.json（图号/图题/页码/是否示意图 + 逐页全文）
                             │
                             ├──crop_figures.py──► work/figs/图2b.png（真图）
                             │
       deck.json（页级主张+证据）│
                             ├──validate_deck.py──► 拿论文原文做门禁（图号/引文/数字/单位）
                             │
                             ├──build_pptx.py──► slides.pptx + build_report.json
                             │
                             ├──render_check.py──► slides.pdf + preview/*.png + render_report.json
                             │
                             └──publish.py──► /app/output/result.json（契约全字段）
```

## 与上一版（平台 68.67 分）的差别

| 上一版 | 现在 |
|---|---|
| 脚本从不插图，证据页空白 | `figures[].image` 真插图，保持长宽比 + 图注 + 示意图标记 |
| 追加到模板，起始稿留在成品里 | build 默认剥离起始稿；edit 模式改编起始稿（keep/edit/delete/insert） |
| 按英文版式名查找，中文模板全塌成一页 | 按占位符结构选版式，并拒绝标题在页面下半部的版式 |
| 硬编码 11.5 英寸，4:3 溢出画布 | 几何从画布推导，越界写进 `outside_slide` |
| `validate_deck.py` 只数字数（`numbers` 校验是 `pass`） | 图号存在性、引文逐字命中、数字回源、单位一致、示意图标记 |
| 无渲染脚本，靠人工点 | `render_check.py` 一步导出 PDF+PNG 并读回 PPTX 复核 |
| 只有 result 模板，靠手抄 | `publish.py` 递归映射 `output_contract`（含 `required_fields` 形态），缺字段报错 |
| result.json 缺可核验字段 | 顶层输出 `main_result` / `evidence` / `rendering` / `notes` / `provenance` |
| 重跑结果不一致 | build 归一封包时间戳、render 归一 PDF 时间戳，两次运行哈希一致 |
| Windows 下 JSON 带 BOM 读不了 | 所有 JSON 输入按 `utf-8-sig` 读取；`GITHUB_URL.txt` 无 BOM |
| 只有对照协议，零对照记录 | `compare_arms.py` 产出 `comparison.json`（真实数字） |
| 文档引用了不存在的 `ITERATIONS.md` | 文件清单与实物一致（见 §文件清单） |

## 依赖与版本

必需：

```bash
pip install python-pptx pillow pypdf
```

可选（缺了会降级并在 `limits` 说明，不会假装成功）：

| 用途 | 包 | 缺失后果 |
|---|---|---|
| 论文页面渲染/裁图 | `pymupdf`（推荐）或 `pdf2image` | `crop_figures.py` 报错退出，用原页截图占位 |
| PPTX→PDF | `LibreOffice`（跨平台）或 Windows `pywin32` + PowerPoint | `render_check.py` 写 `rendered=false`，status 必须是 partial |
| PDF→PNG | `pymupdf` | 只出 PDF，`preview/` 为空并在 limits 说明 |

本 Skill 在以下环境实测通过：Windows 11 / Python 3.12 / python-pptx 1.0.2 /
Pillow 12.3.0 / pypdf 7.x / PowerPoint 16.0（COM 渲染）。

## 调用方式

标准输入（评估环境提供）：

| 路径 | 内容 |
|---|---|
| `/input/case.json` | 案例描述；`output_contract` 是输出字段的唯一来源 |
| `/input/task.md` | 听众、时长、页数上限、模板要求 |
| 论文 PDF | 实际路径在 case.json 里 |
| 模板 / 起始稿 | 同上 |

输出写入 `/app/output/`：`slides.pptx`、`slides.pdf`、`preview/`、`evidence_map.md`、
`result.json`、`contract_check.json`、`output_manifest.json`。

## 使用步骤

1. **建索引**（必做，先于一切）

```bash
python3 scripts/index_paper.py --paper /input/paper.pdf \
    --out work/figure_index.json --text-out work/paper_text.json
```

2. **裁真图**

```bash
python3 scripts/crop_figures.py --paper /input/paper.pdf \
    --index work/figure_index.json --out work/figs --dpi 200
```

3. **写论证链**（4–6 句，`work/mainline.md`），再写 `work/deck.json`
   （结构见 `templates/deck-spec.json`）。

4. **门禁**（不过就改 deck，不要带病排版）

```bash
python3 scripts/validate_deck.py --deck work/deck.json \
    --index work/figure_index.json --json work/validation.json
```

5. **生成**（build 或 edit，二选一）

```bash
# build：从模板母版新建，默认剥离起始稿
python3 scripts/build_pptx.py --deck work/deck.json --out work/slides.pptx \
    --template /input/template.pptx --max-slides 12 \
    --report work/build_report.json

# edit：改编起始稿
python3 scripts/build_pptx.py --edit-plan work/edit_plan.json \
    --template /input/starting_deck.pptx --out work/slides.pptx \
    --report work/build_report.json
```

6. **渲染核对**

```bash
python3 scripts/render_check.py --pptx work/slides.pptx --outdir work \
    --expect-slides 12 --json work/render_report.json
```

7. **发布**

```bash
python3 scripts/publish.py --case /input/case.json --work work --out /app/output \
    --status success --limits "无" --compare runs/comparison.json
```

## 命令行速查

| 脚本 | 作用 | 关键参数 |
|---|---|---|
| `index_paper.py` | 建图表索引 + 逐页全文 | `--paper --out --text-out` |
| `crop_figures.py` | 裁出论文里的真图 | `--paper --index --out --dpi --ids`；单张用 `--image --box` |
| `validate_deck.py` | 拿论文原文做门禁 | `--deck --index --warn-only --json` |
| `build_pptx.py` | 生成 pptx（build/edit） | `--deck`/`--edit-plan`、`--template`、`--max-slides`、`--report` |
| `render_check.py` | 渲染 PDF+PNG 并读回复核 | `--pptx --outdir --expect-slides --json` |
| `compare_arms.py` | 两臂对照打分 | `--baseline --skill --index --out` |
| `publish.py` | 映射契约并写 result.json | `--case --work --out --status --compare` |

## 异常处理（速查）

PDF 加密 → 记 uncertainty + OCR 兜底；扫描件 OCR 差 → 关键数字标 `verified=no`；
公式为图片 → 保留原图或写"见式(n)"；图裁不出 → 原页截图占位 + uncertainty；
模板占位符不足 → 新建文本框但沿用配色字体 + change_log；模板只读 → 尽量沿用途版式；
字体缺失 → font-discovery 找替代并记 tools；页数超限 → `--max-slides` 直接拦，
删内容不压字号；无渲染器 → `rendered=false` + `status=partial`；
缺论文/模板 → `status=failed` 并写明，不臆造。完整表见 `SKILL.md` §10。

## 自查

机器能查的都已由脚本查（`validate_deck.py` / `build_report.json` /
`render_report.json` / `contract_check.json`）。人工只需两步：

1. 打开证据页 PNG，**确认图上真的有图**（不是一片空白）；
2. 打开最长的那一页，确认没有压字、字号没有过小。

然后再对 `SKILL.md` §11 的清单逐项打勾。

## 限制

- 不判断论文结论本身的对错，只保证"转述与排版可核验"。
- 图表索引依赖 PDF 文本层里的图题；纯图片扫描件需要先 OCR，索引可能不全，
  此时会把相关页标 partial，不会编造图号。
- 多栏排版、跨页表格、矢量图嵌套的裁图可能偏；`crop_figures.py` 有白边裁剪
  与手工框两条路，但极端版面仍需人工框一次。
- 文本适配是启发式估算（按字宽与框宽算行数），最终以 `render_check.py`
  读回的字号与越界检查为准；不做逐像素视觉比对。
- 不支持动画、宏、嵌入字体、公式对象；这些写进 `limits`。

## 维护信息

- 版本：`v4`（v3 的提交稳定性修正：确定性产物、BOM 兼容、契约 `required_fields`、
  `result.json` 可核验顶层字段、GitHub 链接）。改动点见本文"与上一版的差别"。
- 修改本 Skill 时同步更新 `SKILL.md` §13 文件清单、`SUBMISSION.md` 与
  `references/comparison-protocol.md`，保持三者一致。
- 回归测试：`tests/run_all.py`（36 项：夹具 → 索引 → 门禁 → 生成 → 渲染 → 发布 → 对照）。