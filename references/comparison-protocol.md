# 公平对照协议（使用增益的证据）

用途：在**同论文、同模板、同软件版本、同页数上限**下比较"基础 Agent"与
"加载本 Skill 的 Agent"，把 25 分的"使用增益"变成可复核的数字。

**协议本身不给分。** 评审要的是**跑过的记录**：`runs/comparison.json`。

## 1. 固定条件（四同，任一不同则不可比）

- 同一论文 PDF、同一 `case.json` / `task.md`
- 同一模板 PPTX（记 `template_version`）
- 同一工具版本（`python-pptx`、渲染器版本，记 `tool_versions`）
- 同一页数上限、时长、听众

## 2. 两条臂

| 臂 | 做法 | 目录 |
|---|---|---|
| baseline | 不加载 Skill，Agent 直接按 `task.md` 做 | `runs/baseline/` |
| skill | 加载本 Skill | `runs/skill/` |

每臂至少留两件东西：`deck.json`（页级主张+证据）与 `build_report.json`。
缺 `deck.json` 的臂记为 failed，**不计入结论**，也不许事后补写。

## 3. 页级指标（4 项，每项 0/1）

| 指标 | 判定 |
|---|---|
| 主线清晰度 | 该页有主张式标题（≤20 字、非论文小节名直搬），且图页真带图 |
| 页级正确性 | 有 evidence；图号在索引里存在；数字带单位 |
| 版面合规 | `build_report` 里该页无 `overflow_risk`、无 `outside_slide` |
| 证据可回溯 | 该页 evidence 有非空 `source` 定位 |

页级正确率 = 通过项 / (页数 × 4)。

## 4. 效率指标

- `end_to_end_s`：拿到论文 → 可讲 PPT 的秒数
- `human_edited_pages`：交付后仍需人工改动的页数

## 5. 执行

```bash
python3 scripts/compare_arms.py \
    --baseline runs/baseline --skill runs/skill \
    --index work/figure_index.json --out runs/comparison.json \
    --template-version "school-2026" --tool-version "python-pptx 1.0.2" \
    --baseline-seconds 610 --skill-seconds 480 \
    --baseline-edited-pages 9 --skill-edited-pages 3
```

## 6. 结论写法

只陈述数字：`page_accuracy` 两臂、差值与主线命中。不许写"显著优于""大幅提升"
这类没有数字支撑的形容词。若两臂不可比，就写不可比，**不要凑一个结论**。

失败的一次也要留在记录里，不进"成功"统计。