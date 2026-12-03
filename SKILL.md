---
name: weekly-skill
description: "Layout-aware scientific PDF document parser and evidence-anchored reading skill. Use whenever a task requires parsing academic/scientific PDFs (multi-column layouts, complex or booktabs tables, section hierarchy, formulas and super/subscripts, footnotes, references, or scanned pages via OCR), extracting structured fields, or answering reading questions with block-level page/bbox evidence verification."
---

# 文献文档解析 Skill（Layout-Aware Scientific PDF Parser）

本 Skill 用于科研 PDF 的高精度结构化解析与证据可追溯阅读，重点解决**提得全、排得对、拆得清、核得回**四大问题：
- **确定性脚本先解析**（0 次模型请求）：span 级提取、x 占用率栏缝检测 + 共享基线双栏行切割、横带分栏排序、页眉页脚跨页重复识别、章节三级信号融合（字号/编号/内嵌 TOC）、三策略表格重建（边框线 → 空白 → booktabs 混合）并给出显式拒绝原因、公式区域化 + 上下标 `^{...}`/`_{...}` 恢复、跨页段落续接标注（`continues_to`/`continued_from`）、扫描页 OCR 兜底、字符收支审计（含图内文字单列）、质量告警页自动渲染 PNG。
- **区块级证据锚点**：输出统一契约 `doc.json`、带 `[pN-bM]` 锚点的阅读视图 `document.md`、`tables/table-NN.{md,html,csv}`；所有结论经 `pdfread.py verify` 做页码/区块/引文逐字反幻觉核验。
- **自适应输出契约**：`make_result.py` 读取 `/input/case.json` 的 `output_contract` 先落盘 `partial` 骨架；finalize 后**每个契约字段是 result.json 顶层键、直接值**；未跑核验绝不升级 `success`。

## 路径与预算（64 请求 / 900 秒 / 16384 token）

- Skill 目录：`SKILL_DIR=${SKILL_DIR:-/skills/weekly-skill}`
- 输入：`/input/case.json`、`/input/task.md` 及实际 PDF（**以实际文件内容为事实依据，不按文件名/标签脑补**）
- 工作目录 `/app/work`（parse 产物）；输出目录 `/app/output`（`result.json` 是答案，其余是证据）
- 解析本地完成、0 请求（15 页约 2–4 秒），预算留给阅读与组织答案

## 7 步执行流程

### 第 1 步：读取任务边界并初始化骨架（预算 ≤ 4 次请求）
```bash
SKILL_DIR=${SKILL_DIR:-/skills/weekly-skill}
mkdir -p /app/work /app/output
python3 "$SKILL_DIR/scripts/pdfread.py" info /input/paper.pdf > /app/work/triage.json
python3 "$SKILL_DIR/scripts/make_result.py" init --case /input/case.json --out /app/output/result.json
```
读 `/input/task.md` 与 `/input/case.json`：确认 `case_id`、输入 PDF、任务目标、`output_contract` 字段与格式约束。

### 第 2 步：确定性全量解析（预算 ≤ 3 次请求）
```bash
python3 "$SKILL_DIR/scripts/pdfread.py" parse /input/paper.pdf -o /app/work --case /input/case.json
```
读打印摘要（`status/pages/blocks/tables/chars_ratio/order_warnings`）。退出码 `2` = 打不开（加密）；`quality.json` 的 `flagged_pages` 对应 `flags/page_N.png`，**不可忽略告警**：`no_text` 页需设 `PDFLENS_OCR_CMD` 或如实声明读不出。

### 第 3 步：读结构索引，按节定向阅读（预算 ≤ 12 次请求）
不要把整篇 `document.md` 塞进上下文——先查索引、按需检索：
```bash
python3 "$SKILL_DIR/scripts/pdfread.py" find /app/work --query "learning rate warmup" --top-k 5
python3 "$SKILL_DIR/scripts/pdfread.py" find /app/work --query "Table 3 ablation" --role table
python3 "$SKILL_DIR/scripts/pdfread.py" search /app/work/doc.json --q "limitation"
```
- 阅读视图 `/app/work/document.md` 每段带 `[pN-bM]` 锚点；
- 结构化表格直接读 `tables/table-NN.{md,csv}`；跨页段落沿 `continues_to` 拼接，保留各页锚点。

### 第 4 步：组织答案 `/app/work/answers.json`（预算 ≤ 15 次请求）
**逐一覆盖 `output_contract` 的所有键**，顶层键 = 字段名，值为直接答案；关键结论附证据：
```json
{"mask_ratio": {"value": "15% of WordPiece tokens",
                "evidence": [{"page": 4, "block": "p4-b10", "section": "Methods",
                              "quote": "mask 15% of all WordPiece tokens"}]}}
```
- `quote` 从 blocks 原样复制（保留数字、单位、符号）；
- 原文未提及 → 记入 `not_reported`；原文内部矛盾 → `conflicts`；OCR 低置信/乱码 → `uncertainty`；
- 任务要求交付解析产物时，把 `doc.json`、`document.md`、`tables/` 复制到 `/app/output/`。

### 第 5 步：反幻觉证据核验（预算 ≤ 10 次请求，最多回炉 2 轮）
```bash
python3 "$SKILL_DIR/scripts/pdfread.py" verify /app/work --quote "mask 15% of all WordPiece tokens" --page 4
```
`verbatim` → 引用；`near_match` → 措辞有差异，改 quote；`page_mismatch` → 词是真的但页错，`suggested_block` 指出正确位置；`not_found` → 不得引用。把通过的证据列表存入 `/app/work/verify.json`（`{"stats": {...}, "errors": []}`），供 finalize 记录 `evidence_verification`。

### 第 6 步：合并生成最终 `result.json` 并校验（预算 ≤ 4 次请求）
```bash
python3 "$SKILL_DIR/scripts/make_result.py" finalize --case /input/case.json \
  --work /app/work --answers /app/work/answers.json --verify /app/work/verify.json \
  --out /app/output/result.json

python3 "$SKILL_DIR/scripts/make_result.py" validate --case /input/case.json --result /app/output/result.json
```
finalize 自动：机器可推导字段（title/authors/abstract/sections/tables/figures/…）从 parse 产物填值；你的 answers 覆盖其余字段；写 `parser_report`/`evidence_verification`/`artifacts`/`change_log`；任何字段为 null 且未列入 `not_reported` 会被 `validate` 拦截（退出码 1）。**validate 不过的运行不算完成。**

### 第 7 步：交付前自查清单
- `/app/output/result.json` 合法 JSON，含 `case_id` 与全部 `output_contract` 字段（顶层直接值），`validate: true`；
- 无 `TODO`/`TBD` 占位符；`status` 只有在核验通过后才可为 `success`；
- 关键结论的 `evidence[]` 已过 `verify`；解析告警（扫描页/乱码/页数截断）已如实进入 `uncertainty`。

## 不可协商的规则
1. **永不编造页码、数值、表格单元格或公式内容**——不在 `blocks.jsonl` 里的就不算论文里有的。
2. **`not_reported` 是合法答案**——空字段胜过猜的字段。
3. **告警是答案的一部分**——引用被 `quality.json` 标记的页时，在答案旁说明。
4. **一块一断言**——同一段落支撑两条结论需要两个锚点。

## 参考文档与示例
- 数据契约（doc.json / result.json / blocks.jsonl）：`references/result_schema.md`
- 算法与边界对比：`references/method.md`
- 异常识别与处置：`references/failure_modes.md`
- 实测基准：`references/benchmark_results.md`
- 自测：`python3 scripts/selftest.py`（18 项，含对抗夹具）
