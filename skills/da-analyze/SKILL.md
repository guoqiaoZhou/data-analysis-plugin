---
name: da-analyze
description: '制定数据分析方案：通过对话明确分析目标，选择合适的分析方法和指标体系，产出 analysis-plan.md。为后续 /da-sql、/da-process、/da-report 提供执行依据。适用于周报、专题分析、实验分析等需要系统性规划的场景。'
argument-hint: "[分析需求描述，如"分析X功能上线效果"或"本周周报"]"
user-invocable: true
---

# 分析方案制定

通过与用户对话明确分析目标、选择方法、设计指标体系，产出结构化的 analysis-plan.md。这是数据分析工作流的"大脑"——确保分析有方向、有方法、有依据。

## 输入

<user_requirement> #$ARGUMENTS </user_requirement>

## 平台交互规则

提问时优先使用平台阻塞式工具（Claude Code: `AskUserQuestion`, Codex: `request_user_input`, Gemini: `ask_user`）。若工具不可用或调用报错，回退到 chat 中展示编号选项并等待用户回复。不因工具不可用跳过问题。

## 参考文档

执行分析方案制定时，遵循以下参考文档中的方法论：

- `{skill_dir}/references/analysis-framework.md` — 问题拆解、方法选择、指标体系、维度设计、避坑自检

其中 `{skill_dir}` 为当前 Skill 目录路径（`skills/da-analyze/`）。

## 执行流程

### 项目根目录发现

参见 `{project_root}/.references/procedure/project-root-discovery.md`

### Phase 0: 任务发现

参见 `{project_root}/.references/procedure/task-discovery.md`

**taskNum = 0 时 — 自动创建：**
- 从 `<user_requirement>` 推断 type：
  - 含"周报"或"weekly" → `weekly`
  - 含"实验"或"AB"或"效果评估" → `exp-analysis`
  - 其他 → `adhoc`
- 运行脚本自动创建：
  ```bash
  python3 "$SCRIPT" discover-task \
    --project-root {project_root} \
    --create \
    --user-input "<user_requirement>"
  ```

记录 `task_dir`，检查 `{task_dir}/analysis-plan.md` 是否已存在：
- 已存在 → Phase 1 中作为"更新模式"处理
- 不存在 → 正常新建

参见 `{project_root}/.references/schema/task-schema.md`

### Phase 1: 需求理解（对话式）

**如果已有 analysis-plan.md（更新模式）**：

1. 读取现有 plan，展示摘要
2. **检查已有加工结果**（迭代循环支持）：
   - 若 `{task_dir}/figures/` 或 `{task_dir}/processed/` 非空 → 说明已经做过至少一轮加工
   - 读取 processed/ 下的 CSV 文件摘要（列名、行数、关键统计值）
   - 读取 figures/ 下的图表文件名列表
   - 将这些信息组装为"上一轮分析发现"摘要
3. 使用 AskUserQuestion：
   question: "已有分析方案{如果有加工结果：'，且已有一轮加工结果'}。你想怎么处理？"
   options:
   - label: "深入分析"
     description: "基于已有结果，追加新维度/新指标/新方法{仅有加工结果时展示}"
   - label: "调整方案"
     description: "保留现有框架，修改部分内容"
   - label: "重新制定"
     description: "从头开始，覆盖现有方案"
   - label: "只看看"
     description: "展示当前方案内容，不修改"

**若选"深入分析"**：
- 基于现有 plan + 加工结果摘要，分析进一步方向：
  - 哪些维度需要下探（如"新用户 DAU 下降，是否需要按渠道拆分"）
  - 哪些指标需要补充（如"转化率变化不明显，是否需要看漏斗各环节"）
  - 是否需要换方法（如"描述性分析已完成，是否需要做归因"）
- 在更新后的 plan 中标注"迭代轮次"和"本轮新增需求"
- 新增的数据需求编号从上轮最大值 +1 继续

**正常新建流程**：

通过 AskUserQuestion 与用户逐步明确需求。一次只问一个问题。

**Step 1: 明确核心问题**

若 `<user_requirement>` 已足够清晰（包含明确的分析对象和目标），跳到 Step 2。

否则使用 AskUserQuestion：
question: "你这次分析要回答的核心问题是什么？"
options:
- label: "某功能/策略的效果"
  description: "如：X功能上线后效果如何"
- label: "指标变化的原因"
  description: "如：为什么上周DAU下降了"
- label: "人群/场景的差异"
  description: "如：新老用户的行为有什么不同"
- label: "趋势和现状"
  description: "如：核心指标近期的走势如何"

用户选择后追问具体细节（对象、时间范围、对比基准）。

**Step 2: 确认分析类型和范围**

基于 Step 1 的信息，使用 AskUserQuestion：
question: "这次分析的范围和深度是？"
options:
- label: "快速看数"
  description: "1-2个核心指标，1-2个维度，产出简要结论"
- label: "标准分析"
  description: "多指标多维度，有对比有归因，产出完整报告"
- label: "深度研究"
  description: "需要因果推断/建模，方法论要求高，产出深度报告"

**Step 3: 确认关键约束**

使用 AskUserQuestion（根据场景选择适用的）：

对于实验分析（type=exp-analysis）：
- 先检查 task.yaml 的 `depends_on` 字段：
  - 若指向一个 exp-design 任务 → 自动读取该任务的 `processed/balance_check.md` 和 `scripts/split_groups.py`，提取分组信息（方法、维度、样本量）作为实验背景
  - 若为空 → 继续正常问答
- 然后使用 AskUserQuestion：
  question: "实验的基本信息"
  options:
  - label: "我来描述实验设置"
    description: "分流方式、实验周期、样本量等"
  - label: "从关联的分组任务读取"
    description: "自动读取 depends_on 中的实验设计信息"（仅 depends_on 非空时展示此选项）

对于周报：
question: "本周有什么特别需要关注的点？"
options:
- label: "常规分析即可"
  description: "按上周框架执行"
- label: "有重点关注项"
  description: "我来补充说明本周重点"

**退出条件**：累积了以下信息后进入 Phase 2：
- 核心问题明确
- 分析类型和深度确定
- 关键约束或背景已知
- 时间范围确定

### Phase 2: 知识检索

在制定分析方案前，检索知识库获取参考信息：

**Step 1: 读取知识索引**

读取 `{project_root}/.da-knowledge/index.yaml`。

**Step 2: 检索历史模板**

在 index.yaml 的 `analysis-templates` 部分匹配：
- 按 type 字段匹配（weekly/adhoc/experiment）
- 按 tags 匹配业务关键词
- 命中则读取模板全文作为框架参考

**Step 3: 检索相关指标**

在 index.yaml 的 `metrics` 部分匹配：
- 按需求中提到的指标名或业务关键词匹配
- 命中的指标直接引用其口径定义（不重新发明）
- 未命中但需求中提到了某个指标 → 标注"口径待确认"

**Step 4: 检索相关表**

在 index.yaml 的 `tables` 部分匹配：
- 按指标的 depends_on 或需求中的表名匹配
- 了解可用的数据维度和字段

**Step 5: 周报场景 — 读取上期方案**

若 `type=weekly` 且 task.yaml 的 `previous` 字段存在：
- 读取上期 analysis-plan.md
- 提取其分析框架、指标体系、维度结构
- 作为本期的基线框架（可微调，不从零开始）

**Step 6: 读取领域知识**

1. 读取 `index.yaml` 的 `domain-knowledge` 数组
2. 按 `tags`、`category`、`description` 匹配当前分析主题（如指标名、业务场景关键词）
3. 由于领域知识条目数量通常较少（<20），**读取所有匹配条目的完整内容**
4. 将其中与当前分析相关的业务规则、关联关系、下探优先级整合到方案中

**Step 7: 检索错题本**

用 `grep` 在 `{project_root}/.da-knowledge/anti-patterns/` 中搜索与当前分析相关的关键词（指标名、方法名、场景关键词）。

匹配到条目 → 全文读取，整合到方案的"分析注意事项"。
`severity: high` 的条目必须在方案中显式标注 ⚠️。

### Phase 3: 方案制定

基于 Phase 1 的需求信息和 Phase 2 的知识检索结果，制定分析方案。

严格遵循 `references/analysis-framework.md` 中的方法论：

1. **问题拆解** — 将业务问题翻译为可量化、可验证的分析问题
2. **方法选择** — 从数据条件出发选择方法（参见框架中的决策树）
3. **指标体系** — 三层架构，每个指标精确到表+字段+聚合+筛选
4. **维度设计** — ≤4 个维度，预判 Simpson 悖论风险
5. **避坑自检** — 通用检查清单 + 知识库错题本
6. **数据需求清单** — 编号连续，每条可直接传给 /da-sql

**迭代分析模式**（更新模式中的"深入分析"）：
- 保留原有框架，新增"迭代 N"section
- 标注本轮新增的维度/指标/方法
- 新增的数据需求编号从 existing plan 最大值 +1 继续
- 在"分析注意事项"中追加基于上一轮发现的自检项

### Phase 4: 方案确认

展示摘要供用户确认（不展示全文，展示关键决策点）：

```
📋 分析方案摘要

  核心问题：{一句话}
  分析方法：{方法名} — {选择理由简述}
  
  指标体系：
  - 核心：{指标1}、{指标2}
  - 辅助：{指标3}、{指标4}
  
  分析维度：{维度1} × {维度2} × {维度3}
  
  数据需求：{N} 条 SQL
  避坑提示：{M} 条自检项
  
  方法前提条件：
  - {条件1}（需要在数据中验证）
  - {条件2}
```

使用 AskUserQuestion：
question: "分析方案是否合适？"
options:
- label: "确认，写入"
  description: "保存方案，后续可直接 /da-sql 取数"
- label: "需要调整"
  description: "我对某些部分有修改意见"
- label: "换个方向"
  description: "方法/维度/指标不太对，重新讨论"

**若用户需要调整**：获取调整意见，修改方案后重新展示，直到确认。

### Phase 5: 写入产出

1. 将确认后的 analysis-plan.md 写入 `{task_dir}/analysis-plan.md`
   - 遵循 `references/analysis-framework.md` 中的输出模板
   - 根据 task_type 裁剪（weekly 简化、exp-analysis 追加实验设计回顾）

2. **生成任务级 README.md**（如果是新创建的任务）：
   ```markdown
   # {任务名}

   - 类型：{type}
   - 创建：{YYYY-MM-DD}
   - 状态：active
   - 核心问题：{一句话}

   ## 产出清单

   | 阶段 | 产出 | 状态 |
   |------|------|------|
   | 分析方案 | analysis-plan.md | ✓ |
   | SQL | — | 待执行 |
   | 验证 | — | 待执行 |
   | 加工 | — | 待执行 |
   | 报告 | — | 待执行 |

   ## 快速导航

   - 查看方案：`cat analysis-plan.md`
   - 查看任务状态：`cat task.yaml`
   ```
3. 更新 task.yaml：
   ```yaml
   phases:
     analyze:
       - run: {N}
         status: completed
         outputs:
           - analysis-plan.md
           - README.md
   ```
4. 更新 `{project_root}/outputs/.active-task`（若新创建了任务）

### Phase 6: 展示结果与建议

```
✓ 分析方案已写入

  产出：{task_dir}/analysis-plan.md

  方案包含 {N} 条数据需求，建议下一步：
  1. /da-sql — 基于方案编写 SQL 取数
  2. 修改方案 — 再次运行 /da-analyze 调整
  3. 直接执行 — 如果你已有 SQL 或数据，可跳过取数直接 /da-process
```

## 特殊场景

### 周报连续性

检测到 `type: weekly` + task.yaml 的 `series` 和 `previous` 字段：
1. 读取 `{previous}/analysis-plan.md` 作为基线框架
2. 以上期框架为基础，标注本期差异
3. Phase 1 简化——不需要重新问核心问题和分析类型，直接问"本周重点"

### 快速模式

若 Phase 1 Step 2 用户选择"快速看数"：
- 产出简化版 plan（只有核心指标 + 1-2 个维度 + 数据需求）
- 跳过方法选择和避坑自检
- 适合"快速查个数看看"的场景

### 已有 /da-sql 产出时的补充方案

若 task.yaml 显示 sql phase 已有产出但 analyze phase 为空：
- 说明用户是先写了 SQL 再补方案
- 读取已有 SQL 的头部注释，推断分析意图
- 基于已有 SQL 反推出 plan（不是从零开始）

## 知识库冷启动

若知识库为空或不足：
- `analysis-templates/` 为空 → 使用内置通用框架，不报错
- `metrics/` 为空 → 指标体系中标注"口径待确认"，提示用户后续可通过 /da-ingest-sql 沉淀
- `tables/` 不足 → 数据需求清单中表名标注 `[待确认]`
