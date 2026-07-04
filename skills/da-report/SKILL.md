---
name: da-report
description: '撰写分析报告。基于加工数据和图表产出 Markdown 报告 + Excel 文件。遵循金字塔原理，结论先行。周报场景自动包含趋势对比。'
argument-hint: "[留空自动基于当前任务产出撰写，或指定报告类型/重点]"
user-invocable: true
---

# 报告撰写

将加工后的数据和图表组装成可交付的分析报告（Markdown + Excel）。

## 输入

<report_instruction> #$ARGUMENTS </report_instruction>

## 平台交互规则

提问时优先使用平台阻塞式工具（Claude Code: `AskUserQuestion`, Codex: `request_user_input`, Gemini: `ask_user`）。若工具不可用或调用报错，回退到 chat 中展示编号选项并等待用户回复。不因工具不可用跳过问题。

## 执行流程

### 项目根目录发现

参见 `{project_root}/.references/procedure/project-root-discovery.md`

### Phase 0: 任务发现

参见 `{project_root}/.references/procedure/task-discovery.md`

**taskNum = 0 时 — 报错退出：**
- 展示："/da-report 需要已有任务的加工产出。请先完成数据加工（/da-process）。"

记录 `task_dir`，确保 `{task_dir}/report/` 存在。

参见 `{project_root}/.references/schema/task-schema.md`

### Phase 1: 材料检查

#### 1.1 检查必要产出

- `{task_dir}/figures/` — 图表文件（如有）
- `{task_dir}/processed/` — 加工数据（如有）
- 两个目录均为空时，报错并引导：
  ```
  figures/ 和 processed/ 均为空，没有材料可撰写报告。

  报告中的所有数据必须来自加工产出（processed/ 或 figures/），不允许编造。
  请先准备数据：

  1. 如果已有 SQL 但未执行 → 在查数平台执行 SQL，下载数据到 data/，然后运行 /da-process
  2. 如果已有原始数据但未加工 → 运行 /da-process 完成数据加工和可视化
  3. 如果缺少数据 → 运行 /da-sql 补充查询，或 /da-analyze 调整分析方案
  4. 如果只需要文字分析框架（无数据）→ 建议直接查看 analysis-plan.md，不需要运行 /da-report
  ```

#### 1.2 读取 analysis-plan

检查 `{task_dir}/analysis-plan.md`：
- 存在 → 读取，提取报告结构预设
- 不存在 → 基于 figures/ 和 processed/ 的文件名推断报告结构

#### 1.3 周报：读取前期报告

若 task.yaml 中 `type: weekly` 且 `previous` 字段存在：
- 读取 `{previous}/report/report.md`
- 提取上期核心结论和关键数据
- 用于本期的趋势对比描述

### Phase 2: 报告规划

展示报告大纲供用户确认：

```
报告大纲（基于分析方案）：

  1. 核心结论（3-5 条要点）
  2. DAU 趋势分析
     - 图表：dau-trend-by-user-type.png
     - 数据：dau-daily-summary.csv
  3. 留存分析
     - 图表：retention-heatmap.png
     - 数据：retention-matrix.csv
  4. 方法说明
  5. 局限性与建议
```

使用 AskUserQuestion：
question: "报告大纲是否合适？"
options:
- label: "确认，开始撰写"
  description: "按此结构撰写报告"
- label: "调整结构"
  description: "我想增删或调整章节顺序"
- label: "指定重点"
  description: "我来说明报告的侧重点"

若 `<report_instruction>` 非空，作为额外的撰写指导传给 Agent（如"重点突出实验效果"）。

### Phase 3: 调度 da-reporter Agent

```
<analysis_plan_path>
{plan 路径}
{如无 plan，省略此标签}
</analysis_plan_path>

<figures>
{figures/ 下的文件列表}
</figures>

<processed_data>
{processed/ 下的文件列表}
</processed_data>

<previous_reports>
{前 N 期报告路径，或空}
</previous_reports>

<task_dir>
{task_dir}
</task_dir>

<task_type>
{weekly | adhoc | exp-analysis | query}
</task_type>
```

附加指导（如有）：
```
<report_focus>
{用户在 Phase 2 中补充的侧重点或 report_instruction 内容}
</report_focus>
```

挑战返工指导（仅在第 2 轮及以后传入）：
```
<challenger_fixes>
{上一轮 da-challenger 发现的需要修正的问题清单，XML 格式}
</challenger_fixes>
```

### Phase 4: Agent 写入与 Skill 验证

**Agent 职责**：Agent 自行读取数据、撰写报告、写入文件：
- `{task_dir}/report/report.md`
- `{task_dir}/report/report.xlsx`（task_type = query 时可能不生成）
- `{task_dir}/scripts/generate_excel.py`（task_type = query 时可能不生成）

**Agent 返回格式**：
```json
{
  "report_md": "report/report.md",
  "report_xlsx": "report/report.xlsx",
  "excel_script": "scripts/generate_excel.py",
  "core_findings": [
    "结论 1...",
    "结论 2...",
    "结论 3..."
  ]
}
```

**Agent 返回异常处理**：
- Agent 返回缺少文件路径或文件不存在 → 标记 report phase status: failed，提示"Agent 未成功生成报告，请检查是否有足够的 figures/processed 数据"
- 报告内容无核心结论（全是模板占位符）→ 提示用户"报告缺少核心发现，可能需要补充加工数据或指定分析重点"

**Skill 验证产出**：
1. report.md 存在且非空
2. report.xlsx 存在且可正常打开（文件大小 > 0）（task_type = query 时跳过）
3. scripts/generate_excel.py 存在（task_type = query 时跳过）
4. **更新 README.md**（如果存在）：
   - 将 report 阶段标记为 ✓
   - 添加报告文件到产出清单

### Phase 5: 数据真实性验证（关键）

**目的**：校验报告中引用的数据是否真实存在于 processed/ 和 figures/ 中，识别编造嫌疑。

**验证流程**：

#### 5.1 提取报告中的数据声明

读取 `{task_dir}/report/report.md`，提取所有：
- 具体数值（百分比、绝对值、统计量）
- 数据来源标注（如"来源：processed/xxx.csv.列名"）
- 图表引用（如"![描述](../figures/xxx.png)"）

#### 5.2 比对 processed/ 数据

读取 `{task_dir}/processed/` 下所有 CSV 文件：
- 提取所有数值型数据
- 建立「数值 → 文件 → 字段」映射表

**比对规则**：

| 报告中的数值 | processed/ 中是否存在 | 判定 |
|-------------|---------------------|------|
| 精确匹配 | 是 | ✓ 通过 |
| 四舍五入差异（<1%） | 是 | ⚠️ 警告（需标注"经四舍五入"） |
| 未找到 | 否 | ✗ 失败（编造嫌疑） |

#### 5.3 比对 figures/ 图表

检查 report.md 中引用的每张图表：
- `../figures/{name}.png` 是否存在于 `{task_dir}/figures/`？
- 是 → ✓ 通过
- 否 → ✗ 失败（引用不存在的图表）

#### 5.4 检查数据来源标注

验证报告中每个章节末尾的「数据来源」标注：
- 标注的文件名是否存在于 processed/？
- 标注的字段名是否存在于该文件中？
- 是 → ✓ 通过
- 否 → ✗ 失败（虚假来源标注）

#### 5.5 生成验证报告

```
📋 数据真实性验证报告

✓ 通过项：{N} 个
  - 核心结论数据均能在 processed/summary.csv 中找到
  - 所有引用的图表均存在于 figures/

⚠️ 警告项：{N} 个
  - 留存率 35.2% 在 processed/retention.csv 中实际为 35.23%，差异 <1%，建议标注"经四舍五入"

✗ 失败项（编造嫌疑）：{N} 个
  - 报告中"实验组转化率 23.5%"未在 processed/ 任何文件中找到对应数据
    → 建议：删除该数据或补充加工步骤产出该指标
  - 报告中引用了不存在的图表 "../figures/gmv-by-city.png"
    → 建议：删除图表引用或运行 /da-process 生成该图表
```

**处理策略**：

- **✗ 失败项 > 0**：
  - 不将 task.yaml 标记为 completed
  - 使用 AskUserQuestion：
    ```
    question: "验证发现 {N} 个数据/图表无真实来源，可能存在编造。如何处理？"
    options:
    - label: "删除可疑内容后通过"
      description: "自动删除报告中无来源的数据和图表引用"
    - label: "补充加工数据"
      description: "回到 /da-process 补充缺失的数据/图表"
    - label: "强制通过（不推荐）"
      description: "保留当前报告内容，但我已知悉风险"
    ```
  - 若选"删除可疑内容"→ Skill 自动编辑 report.md，删除无来源的数据和图表引用，重新验证（最多循环 2 次，仍有问题则强制进入 AskUserQuestion）
  - 若选"补充加工数据"→ 提示用户运行 /da-process，report phase 保持 pending
  - 若选"强制通过"→ 在 report.md 头部追加 ⚠️ 警告："本报告部分数据未经加工验证"

- **只有 ✓ 和 ⚠️**：
  - 更新 task.yaml 为 completed
  - 展示验证报告，⚠️ 项提醒用户注意

#### 5.6 写入 data-provenance.md

将验证结果写入 `{task_dir}/report/data-provenance.md`：

```markdown
# 数据溯源与真实性验证报告

> 生成时间：{YYYY-MM-DD HH:MM}
> 验证范围：report.md 中的所有数据声明

## 验证摘要

| 类别 | 数量 |
|------|------|
| ✓ 通过 | {N} |
| ⚠️ 警告 | {N} |
| ✗ 失败 | {N} |

## 详细清单

| 报告中数据 | 来源文件 | 来源字段 | 匹配方式 | 状态 |
|-----------|----------|----------|----------|------|
| DAU 100万 | processed/summary.csv | dau | 精确匹配 | ✓ |
| 留存率 35.2% | processed/retention.csv | retention_rate | 四舍五入（原值 35.23%） | ⚠️ |
| 转化率 23.5% | — | — | 未找到 | ✗ |

## 图表引用验证

| 引用路径 | 实际存在 | 状态 |
|----------|----------|------|
| ../figures/dau-trend.png | 是 | ✓ |
| ../figures/gmv-by-city.png | 否 | ✗ |

## 处理记录

- {如果有删除操作}：已删除无来源的数据和图表引用
- {如果有强制通过}：用户选择强制通过，report.md 头部已追加警告
```

### Phase 5.5: 报告挑战检查（可选）

**目的**：在数据真实性验证通过后，由 `da-challenger` 对报告结论进行批判性审查，识别证据、因果、假设、计划对齐或可执行性方面的隐患。只提出有具体证据支持、值得返工的问题。

**触发条件**：
- Phase 5 数据真实性验证无 ✗ 失败项（仅 ✓ 通过和 ⚠️ 警告可进入）
- 用户主动选择"运行挑战检查"

#### 5.5.1 询问用户是否运行挑战检查

使用 AskUserQuestion：
```
报告数据真实性验证已通过。

可选：运行一次批判性检查，由 da-challenger 从五个维度审查报告结论，仅标记值得返工的问题。

question: "是否需要对报告进行批判性挑战检查？"
options:
- label: "运行挑战检查"
  description: "让 da-challenger 检查报告，发现证据、因果、假设、计划对齐或可执行性方面的隐患"
- label: "跳过，直接完成"
  description: "信任当前报告，直接进入 task.yaml 更新和结果展示"
```

若用户选择"跳过，直接完成" → 跳过本阶段，进入 Phase 6。

#### 5.5.2 调度 da-challenger Agent

**Agent 输入**：

```xml
<task_dir>
{task_dir}
</task_dir>

<report_path>
{task_dir}/report/report.md
</report_path>

<data_provenance_path>
{task_dir}/report/data-provenance.md
</data_provenance_path>

<analysis_plan_path>
{task_dir}/analysis-plan.md
</analysis_plan_path>

<processed_data>
{processed/ 下的文件列表，每行一个绝对路径}
</processed_data>

<figures>
{figures/ 下的文件列表，每行一个绝对路径}
</figures>

<previous_reports>
{previous}/report/report.md 或空
</previous_reports>

<task_type>
{weekly | adhoc | exp-analysis | query}
</task_type>

<report_focus>
{用户在 Phase 2 中补充的侧重点或 report_instruction 内容}
</report_focus>

<challenge_round>
{当前挑战轮次：1 或 2}
</challenge_round>
```

#### 5.5.3 处理 Agent 返回结果

**Agent 返回格式**：

```json
{
  "schema_version": "1.0",
  "challenge_round": 1,
  "summary": {
    "total_findings": 5,
    "critical": 1,
    "major": 2,
    "minor": 1,
    "note": 1,
    "overall_assessment": "...",
    "should_rework": true
  },
  "findings": [
    {
      "id": "F-001",
      "dimension": "evidence-fidelity",
      "severity": "critical",
      "confidence": 0.95,
      "location": { "file": "report/report.md", "section": "...", "quote": "..." },
      "evidence": { "source_file": "...", "source_field": "...", "actual_value": "...", "expected_value": "...", "reasoning": "..." },
      "impact": "...",
      "suggestion": "...",
      "autofix_class": "auto"
    }
  ]
}
```

**Skill 处理逻辑**：

1. 验证 JSON 结构是否完整。
2. 应用守门规则：
   - 仅保留 `confidence >= 0.7` 的 finding
   - `minor` / `note` 级别的 finding 写入 `challenge-report.md`，但不触发返工
   - 只有 `critical` / `major` 级别的 finding 才提供"返工修改报告"选项
3. 将结果写入 `{task_dir}/report/challenge-report.md`。
4. 向用户展示挑战摘要：

```
🔍 报告挑战检查完成（第 {round} 轮）

总体评估：{overall_assessment}

| 严重程度 | 数量 |
|----------|------|
| 🔴 critical | {N} |
| 🟠 major    | {N} |
| 🟡 minor    | {N} |
| 🔵 note     | {N} |

{如果有关键发现，列出前 3 条的标题和影响}
```

#### 5.5.4 询问用户如何处理

使用 AskUserQuestion：
```
question: "挑战检查发现 {N} 项需要关注的问题。如何处理？"
options:
- label: "返工修改报告"
  description: "将问题清单附加给 da-reporter，重新生成报告（最多再挑战 1 轮）"
- label: "接受并记录已知局限"
  description: "保留当前报告，把挑战结论写入 challenge-report.md 作为已知局限"
- label: "进一步调查数据"
  description: "回到 /da-sql 或 /da-process 补充数据后再重新挑战"
```

**选项处理**：

- **返工修改报告**：
  - 若当前是第 1 轮 → 构造 `<challenger_fixes>` 块，回到 Phase 3 重新调度 `da-reporter`，然后自动重新运行 Phase 5 和 Phase 5.5（第 2 轮）。
  - 若当前是第 2 轮 → 该选项不出现，仅显示"接受并记录已知局限"和"进一步调查数据"。

- **接受并记录已知局限**：
  - 在 `challenge-report.md` 顶部追加"用户确认接受"标记
  - 进入 Phase 6，task.yaml note 记录"挑战检查发现 N 项问题，用户接受并记录为已知局限"

- **进一步调查数据**：
  - 提示用户运行 `/da-sql` 或 `/da-process` 补充数据
  - report phase 保持 pending，不更新为 completed

#### 5.5.5 构造 challenger_fixes 块

当用户选择返工时，将 `critical` / `major` findings 转换为 XML 块，附加到下一轮 `da-reporter` 的输入中：

```xml
<challenger_fixes>
  <finding id="F-001" severity="critical" autofix="auto">
    <location>核心结论</location>
    <quote>实验组转化率 23.5%，较对照组提升 5.2%</quote>
    <issue>与 processed/exp_result.csv 中 conversion_rate 实际值 21.3% 不符。</issue>
    <instruction>将实验组转化率修正为 21.3%，并重新计算相对提升幅度。</instruction>
  </finding>
  ...
</challenger_fixes>
```

#### 5.5.6 写入 challenge-report.md

无论用户如何处理，挑战结果都应写入 `{task_dir}/report/challenge-report.md`：

```markdown
# 报告批判性审查报告

> 生成时间：{YYYY-MM-DD HH:MM}
> 审查轮次：第 {round} 轮
> 总体评估：{overall_assessment}

## 摘要

| 严重程度 | 数量 |
|----------|------|
| 🔴 critical | {N} |
| 🟠 major    | {N} |
| 🟡 minor    | {N} |
| 🔵 note     | {N} |

## 详细发现

### F-001 [critical] evidence-fidelity

**位置**：核心结论

**原文引用**：
> 实验组转化率 23.5%，较对照组提升 5.2%

**问题**：
报告中实验组转化率 23.5% 与 processed/exp_result.csv 中 conversion_rate 实际值 21.3% 不符。

**影响**：
如果按 23.5% 汇报，可能夸大实验效果，导致错误的上线决策。

**建议**：
将实验组转化率修正为 21.3%，并基于正确数值重新计算相对提升幅度和统计显著性。

**置信度**：0.95

---

## 处理记录

- 用户选择：返工修改报告 / 接受并记录已知局限 / 进一步调查数据
- 备注：...
```

### Phase 6: 更新 task.yaml 与展示结果

**验证通过后**（含挑战检查通过/接受/跳过）：

```yaml
phases:
  report:
    - run: {N}
      status: completed
      outputs:
        - report/report.md
        - report/report.xlsx
        - report/data-provenance.md
        - report/challenge-report.md  # 若运行了挑战检查
        - scripts/generate_excel.py
      note: "数据验证：通过 {N} 项，警告 {N} 项；挑战检查：{N} 项 critical/major，用户选择 {返工/接受/跳过}"
```

**验证未通过且用户选择强制通过**：

```yaml
phases:
  report:
    - run: {N}
      status: completed
      outputs:
        - report/report.md
        - report/report.xlsx
        - report/data-provenance.md
        - report/challenge-report.md  # 若运行了挑战检查
        - scripts/generate_excel.py
      note: "数据验证发现 {N} 个无来源项，已强制通过；挑战检查：{N} 项 critical/major"
```

**展示报告核心结论预览**：

```
✓ 报告撰写完成

  产出：
  - report/report.md — Markdown 分析报告
  - report/report.xlsx — Excel 数据文件（{N} 个 sheet）
  - report/data-provenance.md — 数据溯源与验证报告
  - report/challenge-report.md — 批判性审查报告（如运行挑战检查）
  - scripts/generate_excel.py — Excel 生成脚本（可独立运行）

  数据验证：
  ✓ 通过 {N} 项 | ⚠️ 警告 {N} 项 | ✗ 失败 {N} 项

  挑战检查（如运行）：
  🔴 critical {N} 项 | 🟠 major {N} 项 | 🟡 minor {N} 项 | 🔵 note {N} 项

  核心结论预览（来自 Agent 返回的 core_findings）：
  1. {结论1}
  2. {结论2}
  3. {结论3}

  建议下一步：
  1. 查看报告确认内容和措辞
  2. /da-compound — 沉淀本次分析中可复用的知识
  3. 任务完成，可归档
```

**如果是任务的最后一步**：

```
  📌 分析任务流程已全部完成：
  analyze → sql → validate → 下载 → process → report ✓

  运行 /da-compound 可将本次分析中有价值的 SQL、指标、框架沉淀到知识库。
```

## 特殊场景

### 已有 report/

若 report/ 下已有报告文件：
- 使用 AskUserQuestion：
  question: "report/ 下已有报告文件，如何处理？"
  options:
  - label: "覆盖重写"
    description: "用新报告替换已有的"
  - label: "保留旧版本"
    description: "旧报告改名为 report-v1.md，新报告写入 report.md"

### 无 figures 只有 processed

若 figures/ 为空但 processed/ 有数据：
- 报告中不含图表引用，只用数据表格呈现
- 提示："本报告无可视化图表。如需图表，可先运行 /da-process 补充可视化。"

### 数据缺失场景（关键）

若 analysis-plan 中规划的指标/维度在 processed/ 中缺失：

**在 Phase 2 报告规划时识别**：
- 对比 analysis-plan 中的指标体系与 processed/ 中的实际数据
- 识别缺失的指标/维度，展示给用户：
  ```
  ⚠️ 数据缺口检测：

  analysis-plan 中规划了以下指标，但 processed/ 中未找到对应数据：
  - 新用户留存率（plan 中列为核心指标，但加工结果中无此字段）
  - 分城市 GMV（plan 中要求按城市拆分，但加工结果只有整体数据）

  建议：
  1. /da-sql "补充新用户留存查询" → 取数 → /da-process 加工
  2. /da-process "补充城市维度" → 基于现有数据追加加工
  3. 调整报告范围 — 在报告中标注"[数据缺失：{指标名}]"并跳过该部分
  ```

**使用 AskUserQuestion**：
```
question: "analysis-plan 中的 {N} 个指标缺少数据支撑，如何处理？"
options:
- label: "补充数据"
  description: "运行 /da-sql 补充查询，然后 /da-process 加工"
- label: "调整报告范围"
  description: "跳过缺失指标，只报告有数据支撑的部分"
- label: "标注缺失后继续"
  description: "在报告中明确标注数据缺失，不展开分析"
```

**若选"补充数据"**：
- 提示用户运行 /da-sql（提供缺失指标的具体查询建议）
- report phase 保持 pending，不生成报告

**若选"调整报告范围"或"标注缺失后继续"**：
- 将缺失指标列表传给 Agent，Agent 在报告中：
  - 不撰写该指标的分析 section
  - 在「数据来源总览」中标注"[数据缺失：{指标名}]"
  - 在「局限性与建议」中说明"由于数据未加工，{指标名} 未纳入本次分析"

### 快速模式

若 task_type = query 且 processed/ 只有 1-2 个简单文件：
- 跳过正式的报告结构
- 产出简化版报告（只有核心结论 + 数据表格，不含方法说明和局限性）
- 不生成 Excel

## 知识库冷启动

若无 analysis-plan 且无 analysis-templates：
- 使用内置通用报告结构（结论→分析→方法→建议）
- 不阻塞执行
