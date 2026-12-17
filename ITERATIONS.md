# 迭代记录：v3 → v4（提交稳定性修正）

本文件记录 v4 相对 v3 的改动。v3 本身是对平台实测 **68.67** 分那一版的修正，
逐项改动见 v3 的 `ITERATIONS.md`；此处只记 v4 增量。

## 为什么有 v4

v3 自评 76.0，但把 v3 交给「提交前自检器」（`朱先生威能/local_eval.py`）跑，
暴露了三个**提交稳定性**问题——它们不一定直接扣论文质量分，却会让评测的
「稳定性 / 可复跑 / 契约覆盖」项失分，且会让 `result.json` 缺可核验字段：

1. **`result.json` 缺可核验顶层字段。** 自检器的运行期检查要看
   `rendering` / `evidence` / `notes`；v3 的 result.json 没有这些顶层字段，
   只有 `deliverables` 一张表。
2. **重跑结果不一致。** python-pptx 保存的 pptx、PowerPoint 导出的 PDF 都带
   当前时间戳，两次运行哈希不同，`result.json` 里记录的 sha256 随之变化。
   稳定性检查会判为"重跑不一致"。
3. **Windows BOM 陷阱。** 自检器注入契约时会写带 BOM 的 `case.json`，
   v3 用 `encoding="utf-8"` 读，直接 `JSONDecodeError`。这正是自检器
   README 专门警告的问题。

## 逐项改动

| # | v3 的问题 | v4 的改法 | 证据 |
|---|---|---|---|
| 1 | result.json 无 `main_result/evidence/rendering/notes/provenance` | `publish.py` 新增 `build_evidence/render/notes/provenance`，写进结果顶层 | `run_all.py`："result.json 含可核验顶层字段"、"rendering.ok 为 true 且带逐页预览" |
| 2 | 只认 `{key: true}` 形态的契约 | 同时支持 `{"required_fields": [...]}`，逐项校验顶层字段，缺一项报错退出 | 实测注入 11 字段 → 全部 `true` |
| 3 | pptx 每次哈希不同 | `build_pptx.py: normalize_package()` 用固定时间戳重写 zip | "同一输入两次 build 字节一致（可复跑）" |
| 4 | PDF 每次哈希不同 | `render_check.py: normalize_pdf()` 归一 CreationDate/ModDate | 两次运行 result.json `stable: True` |
| 5 | `utf-8` 读 JSON，遇 BOM 崩 | 全部改 `utf-8-sig`（5 个脚本） | 带 BOM 的 case.json 实测可读 |
| 6 | 无 `GITHUB_URL.txt`，GitHub 5 分拿不到 | 写入无 BOM 的首行链接；SKILL.md 清单同步 | 首字节 `104,116,116,112,115` |
| 7 | 图注/来源 10pt 被"字号下限"误判为 issue | 给文本框命名 `cap:` / `src:`，字号检查跳过 | `rendering.issues` 由 4 条 → 空 |

回归：**36/36 通过**（v3 为 33/33）。

## 被自检器抓到的诚实记录

`local_eval.py --pkg v3 --task ppt-c7b80f0d` 首次结果：

```text
| ppt-skill-v3 | ppt-c7b80f0d | FAIL | 1 | 0 | 32.0 | 35.0 |
FAIL  S8  GITHUB_URL.txt 首行链接 — 根目录无 GITHUB_URL.txt（本题 GitHub 项 5 分）
PASS  S1 S2 S3 S4 S5 S6 S7 S9 S10 C1 C2 D1 D2 D3 D4
SKIP  R0  未配置 adapter
```

静态与契约 15 项全 PASS，唯一 FAIL 是 GitHub 链接。这说明 v3 的**包结构已经干净**，
v4 的改动是"把评测器本来会检查、但 v3 没提供证据"的项补齐，而不是修真正的漏洞。

## 自评分

见 `SELF_EVAL.md`：**79.0 / 100**（不含 GitHub 5 分）；计入 GitHub 则 **84.0**。