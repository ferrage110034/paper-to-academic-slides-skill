# 页级证据映射

> 由 scripts/publish.py 依据 deck.json 生成。演示为 `_out/output/slides.pptx`（6 页，
> 13.33×7.5in），渲染件为同目录 `slides.pdf` 与 `preview/page-01..06.png`。
> 本文件对应 `examples/golden/` 里的示例论文（示意论文，非任何正式案例）。

| page | claim | source | kind | quote | numbers | verified | rendered |
|---|---|---|---|---|---|---|---|
| 1 | 活性位点在反应中直接观测 | 题名页 | text | 论文未提供 | — | yes | page-01.png |
| 2 | 现有模型预测的是平坦位点 | 第 1 节 / 第 1 页 | text | Existing models predict a flat active site. | — | yes | page-02.png |
| 3 | 位点在反应中重构 | 图 2b / 第 2 页 | figure | The binding energy is 3.2 kcal/mol | 3.2 kcal/mol | yes | page-03.png |
| 4 | 两种条件的能垒对比 | 表 1 / 第 3 页 | table | under condition B it is 5.1 kcal/mol | 3.2 kcal/mol / 5.1 kcal/mol | yes | page-04.png |
| 5 | 刚性基底假设是主要限制 | 讨论节 / 第 3 页 | text | We assume a rigid substrate throughout. | — | yes | page-05.png |
| 6 | 重构是活性来源 | 结论节 / 第 3 页 | text | Catalytic site reconstruction governs activity | — | yes | page-06.png |

## 这一版为什么能过门禁

`scripts/validate_deck.py --index work/figure_index.json` 的实测输出：

```text
[stats] slides=6 figrefs=3/3 quotes=5/5 numbers=3/3 units=3/3
[ok] 校验通过
```

同一支门禁对"造假 deck"的实测输出（上一版全部静默通过的情况）：

```text
[error] slide[1] source: 引用了论文中不存在的 图 9z（论文实际有：图 2b, 表 1 …）
[error] slide[1]: 引文未在论文中逐字命中（可能被改写或编造）
[error] slide[1]: figure 页没有 image，成品页上不会有图
[error] slide[2]: 数字未在论文中出现：3.2 kJ/mol          ← 单位被改写
[fail] 6 个硬错误：先修 deck，不要带病排版
```

## 自检

- [x] 每个图/表编号都在 `figure_index.json` 里真实存在（图 2b、表 1）
- [x] 示意图标记：本例两张均为数据图，`schematic=false` 与图题一致
- [x] `numbers` 与论文逐字一致（3.2 kcal/mol、5.1 kcal/mol）
- [x] 无 `verified=no` 条目
- [x] `preview/page-NN.png` 全部存在，且证据页上真的看得见图

## 已知限制（如实记录）

- 示例论文的图是脚本画的示意图块，不是真实论文插图；`crop_figures.py` 在本机
  因缺 `pymupdf` 未执行，图由测试夹具直接提供。真实案例中这一步必须跑。
- 中文图题（"图 2b 原位 STEM 序列"）的解析依赖 `index_paper.py` 的
  `CAP_RE`；本例实测通过，但纯图片扫描件仍需先 OCR。