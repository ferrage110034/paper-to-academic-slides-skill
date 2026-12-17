# 页级证据映射表（模板）

> 交付时命名为 `evidence_map.md`，与演示文件同目录。每页一行，可回溯到论文的
> 图、表、章节或页码；引用必须准确，不得改写事实。

## 填写规则

- `source`：`图 2b / 表 1 / 第 3.2 节 / 第 5 页`（多个用 `/` 分隔）；必填。
- `kind`：`figure`（数据图）/ `table` / `text` / `data`（数值）/ `schematic`（示意图）。
- `quote`：论文原句，逐字摘录，≤80 字；论文没有就写"论文未提供"。
- `numbers`：本页出现的所有数字与单位，逐一与论文核对。
- `verified`：`yes` 已回论文核对；`no` 未找到/属推断，必须同时写进
  `result.json` 的 `uncertainty`。
- `rendered`：填该页 PNG 文件名，证明这一页真的被渲染看过。

| page | claim | source | kind | quote | numbers | verified | rendered |
|---|---|---|---|---|---|---|---|
| 1 | 论文题目与作者 | 题名页 | text | 论文未提供 | — | yes | page-01.png |
| 2 | 研究问题与缺口 | 第 1 节 / 第 1 页 | text | （论文原句） | — | yes | page-02.png |
| 3 | 关键结果一 | 图 2b / 第 3.2 节 / 第 5 页 | figure | （论文原句） | 3.2 kcal/mol | yes | page-03.png |
| 4 | 条件对比 | 表 1 / 第 6 页 | table | （论文原句） | 3.2 / 5.1 | yes | page-04.png |
| 5 | 讨论与限制 | 讨论节 | text | （论文原句） | — | yes | page-05.png |
| 6 | 结论 | 结论节 | text | （论文原句） | — | yes | page-06.png |

## 自检

- [ ] 每页恰好一行，无空页、无重复页
- [ ] 每个图/表编号都在 `figure_index.json` 里真实存在
- [ ] 示意图标了 `schematic`，未与数据图混用
- [ ] `numbers` 与论文逐字一致（含单位、符号、有效位数）
- [ ] `verified=no` 的条目已在 `result.json` 的 `uncertainty` 说明
- [ ] `rendered` 列的文件在 `preview/` 里真实存在