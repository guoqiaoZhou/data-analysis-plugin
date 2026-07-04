---
name: da-ingest-sql
description: '录入 SQL 模板到知识库。扫描 inbox/sql/ 下的 .sql 文件，提取子查询逻辑和指标口径，转为标准模板。支持 JOIN 分析和 SQL 解读准备。也支持直接粘贴 SQL 录入。'
argument-hint: "[留空扫描 inbox，或直接粘贴 SQL 内容]"
user-invocable: true
---

# SQL 模板录入

将 SQL 文件解析为标准化的知识模板，录入到 `{project_root}/.da-knowledge/sql-patterns/`。自动提取涉及的表名、参数、输出字段，推断 tags 和描述。

**关键原则**：Skill 是"信息准备者"，负责在调度 indexer 前准备好完整的结构化信息（包括 JOIN 分析和 SQL 解读）。indexer 只做技术执行，不会反向追问。

## 输入

<ingest_input> #$ARGUMENTS </ingest_input>

## 平台交互规则

提问时优先使用平台阻塞式工具（Claude Code: `AskUserQuestion`, Codex: `request_user_input`, Gemini: `ask_user`）。若工具不可用或调用报错，回退到 chat 中展示编号选项并等待用户回复。不因工具不可用跳过问题。

## 执行流程

### 项目根目录发现

参见 `{project_root}/.references/procedure/project-root-discovery.md`

### Phase 0: 确定输入来源

判断 `<ingest_input>`：

**路径 A：有直接输入**

`<ingest_input>` 非空 → 将内容作为待处理的 SQL，跳到 Phase 2。

**路径 B：扫描 inbox**

`<ingest_input>` 为空 → 扫描 `{project_root}/.da-knowledge/inbox/sql/` 目录：

- **有 .sql 文件** → 列出文件让用户确认：
  ```
  在 inbox/sql/ 中发现以下文件：
  1. user_cohort_analysis.sql (1.5KB)
  2. daily_retention.sql (2.3KB)
  3. conversion_funnel.sql (1.8KB)

  全部处理？
  ```

  使用 AskUserQuestion：
  - label: "全部处理"
  - label: "只处理部分"（追问哪几个）

- **无文件** → 使用 AskUserQuestion 引导：

  question: "inbox/sql/ 为空。你想怎么录入 SQL 模板？"
  options:
  - label: "粘贴 SQL"
    description: "我来粘贴一段 SQL"
  - label: "从任务产出中提取"
    description: "从 {project_root}/outputs/ 下已完成任务的 SQL 中提取可复用的模板"

  **若选"从任务产出中提取"**：
  - 扫描 `{project_root}/outputs/**/sql/final/*.sql`
  - 读取 `{project_root}/.da-knowledge/index.yaml`，过滤掉已在 sql-patterns/ 中的 SQL（按文件内容 hash 或 depends_on 交集判断）
  - 标注已有的：`query-01-dau-trend.sql ← 已在知识库中，跳过`
  - 列出未录入的候选文件让用户选择
  - 选中的文件进入 Phase 2 处理

### Phase 1: 知识库前置检查

确保以下目录存在：
- `{project_root}/.da-knowledge/sql-patterns/`
- `{project_root}/.da-knowledge/join-patterns/`（用于记录 JOIN 验证结果）
- `{project_root}/.da-knowledge/inbox/.archived/`
- `{project_root}/.da-knowledge/index.yaml`（空则初始化）
- `{project_root}/.da-knowledge/scripts/da-knowledge-toolkit.py`（不存在则提示运行 /da-setup）

### Phase 2: SQL 解析（Skill 执行）

**Skill 自行解析 SQL，不调度 Agent**。解析目标：

1. **提取基本信息**：
   - SQL 内容（完整文本）
   - 涉及的表名（FROM/JOIN 中识别）
   - JOIN 关系（哪些表 JOIN、ON 什么字段、JOIN 类型）
   - 参数占位符（${...} 识别）
   - 输出字段（SELECT 列）
   - CTE 块（WITH AS）

2. **判断 level**（L1-L4）：
   - 单表筛选/聚合 → L1（不推荐单独录入）
   - 可复用 CTE/子查询 → L2
   - 标准计算模式（留存、漏斗、同期群）→ L3
   - 完整业务查询 → L4

3. **检查知识库依赖**：
   - 涉及的表是否已在 `tables/` 中？
     - 是 → 读取表元信息，辅助后续 JOIN 分析
     - 否 → 标记"建议先 /da-ingest-table 录入表信息"
   - JOIN 组合是否已有 `join-patterns/` 记录？
     - 是 → 读取已有验证结果
     - 否 → 标记"该 JOIN 组合尚未验证"

4. **生成初步结构化数据**：
   ```json
   {
     "name": "从 SQL 头部注释或文件名推断",
     "description": "从 SQL 逻辑推断一句话描述",
     "tags": ["从表名和业务逻辑推断"],
     "depends_on": ["涉及的表名"],
     "params": ["参数列表"],
     "output_fields": ["输出字段"],
     "level": "L2|L3|L4",
     "sql": "完整 SQL 内容"
   }
   ```

**L1 处理**：
- 若判断为 L1 → 提示用户："该 SQL 为单表原子操作（L1），复用价值较低，建议作为 L2/L3 的组成部分录入。是否继续？"
- 用户确认继续 → 进入 Phase 3
- 用户取消 → 跳过

### Phase 3: JOIN 分析与 SQL 解读准备（Skill 引导用户）

**仅当 SQL 包含 JOIN 时执行此 Phase**。纯单表 SQL 跳过。

Skill 展示解析结果：

```
📋 SQL 解析结果

  SQL：{name}
  层级：{level}
  涉及表：{表 A}, {表 B}, {表 C}
  
  JOIN 关系：
  - {表 A} {JOIN 类型} {表 B} ON {字段}
  - {表 B} {JOIN 类型} {表 C} ON {字段}
  
  {如果有 join-patterns 记录}
  已有验证记录：
  - {表 A}-{表 B}：{cardinality}，{风险摘要}
  
  {如果有表缺失}
  ⚠️ {表名} 尚未录入知识库，建议先运行 /da-ingest-table
```

**Step 3.1: 收集 SQL 解读信息**

使用 AskUserQuestion 或连续提问，收集以下信息（一次问一个）：

**问题 1: 这个 SQL 解决了什么问题？**
- 如果 SQL 头部注释中有描述 → 提取并展示，询问"描述是否准确？"
- 如果没有 → 让用户描述

**问题 2: JOIN 关系确认**

对每个 JOIN 组合，确认 cardinality：

```
{表 A}.{字段} 与 {表 B}.{字段} 的关联关系：

{如果有 join-patterns 记录}
知识库已有记录：{cardinality}（{验证日期}）
是否更新或确认？

{如果没有记录}
请确认：
- 左表 JOIN 键是否唯一？（是/否/不确定）
- 右表 JOIN 键是否唯一？（是/否/不确定）
- 实际关联比例大约是多少？（如 1:1 / 1:N / M:N）
```

**问题 3: 潜在风险**

```
这个 SQL 有什么需要注意的风险？

常见风险（可多选）：
- [ ] JOIN 键存在重复，可能导致数据膨胀
- [ ] 大基数去重（COUNT DISTINCT），性能风险
- [ ] 未限定分区，可能全表扫描
- [ ] 其他：{用户补充}
- [ ] 无明显风险
```

**问题 4: 适用场景和变体**

```
这个 SQL 模板适用于什么场景？有什么常见变体？

适用场景（如："新功能上线后的留存追踪"）：
变体建议（如："可按首次购买日期替代首次活跃日期"）：
```

**Step 3.2: 组装 interpretation 数据**

将用户回答组装为结构化数据：

```json
{
  "interpretation": {
    "problem": "用户回答的问题 1",
    "join_analysis": "JOIN 关系总结（含 cardinality）",
    "risks": ["风险 1", "风险 2"],
    "scenarios": ["场景 1", "场景 2"],
    "variants": ["变体 1", "变体 2"]
  }
}
```

**Step 3.3: 生成 join-pattern 数据（如有新 JOIN 组合）**

对每个尚未验证的 JOIN 组合，生成 join-pattern 数据：

```json
{
  "left_table": "表 A",
  "right_table": "表 B",
  "join_key": "字段",
  "cardinality": "1:N",
  "verified": false,
  "note": "用户提供的关联说明",
  "risks": ["风险 1"]
}
```

> **注意**：`verified: false` 表示尚未经过实际数据验证。后续 `da-sql-validator` 验证时会更新为 `verified: true` 并补充验证细节。

### Phase 4: 调度 da-knowledge-indexer Agent

将**完整准备好的结构化数据**传给 indexer：

```
<action>ingest-sql</action>
<source_files>
{SQL 文件路径或文本}
</source_files>

<structured_data>
{Phase 2 和 Phase 3 准备好的完整 JSON 数据，包括 interpretation}
</structured_data>

<knowledge_base_path>{project_root}/.da-knowledge/</knowledge_base_path>
```

**Agent 职责**：
1. 语义解析（与 Skill 提供的结构化数据交叉验证）
2. 调用脚本 `check-duplicate` 检测是否已存在
3. 调用脚本 `render-template` 生成标准模板（使用 Skill 提供的 interpretation）
4. **返回解析结果给 Skill**

**信息不足时的处理**：
- 如果 Agent 发现 Skill 提供的信息有缺失（如 interpretation 为空但 SQL 含 JOIN）
- **不硬着写 `[待补充]`**
- 返回明确的缺失项列表给 Skill：
  ```json
  {"missing": ["interpretation.problem", "interpretation.join_analysis"]}
  ```
- Skill 收到后重新引导用户补充，再传给 Agent
- 如果用户确认某些 optional 字段确实无法提供，可在重新调用时传入 `"__allow_empty": true`

### Phase 5: 用户确认与写入

Skill 展示 Agent 返回的渲染结果：

```
📋 SQL 模板预览

  名称：{name}
  层级：{level}
  涉及表：{depends_on}
  
  {如果有 interpretation}
  SQL 解读：
  - 解决问题：{problem}
  - JOIN 分析：{join_analysis}
  - 风险：{risks}
  - 适用场景：{scenarios}
  - 变体建议：{variants}
  
  {如果有 join-pattern 待录入}
  关联记录：
  - {表 A}-{表 B}：{cardinality}（待验证）
```

使用 AskUserQuestion 确认：
- label: "确认录入"
- label: "需要修改"（追问修改项）
- label: "跳过"

**用户确认后**：
1. 再次调用 indexer（`<action>ingest-sql</action>` + `<confirmed>true</confirmed>`）写入 sql-patterns/
2. 如果有新的 join-pattern 数据 → 再次调用 indexer（`<action>ingest-join-pattern</action>` + `<confirmed>true</confirmed>`）写入 join-patterns/
3. 更新 task.yaml（如有）

### Phase 6: 展示结果

```
✓ SQL 模板录入完成

  新增：
  - sql-patterns/{name}.sql — {description}（v1，commit: abc1234）
  
  {如果有 join-pattern}
  关联记录：
  - join-patterns/{表A}-join-{表B}.md — {cardinality}（待验证）

  index.yaml 已更新
```

**附带指标提取提示**：如果 SQL 中包含指标定义逻辑：
```
  💡 检测到以下指标口径可能值得单独录入到 metrics/：
  - DAU: COUNT(DISTINCT user_id) WHERE event_type='active'
  运行 /da-ingest-sql 时附加指标信息，或手动创建 metrics/ 文件。
```

**后续建议：**
```
  继续录入：
  1. /da-ingest-sql — 继续录入更多 SQL 模板
  2. /da-ingest-table — 录入缺失的表元信息
  3. /da-validate — 验证 SQL 并生成 join-pattern 验证记录
```

## 批量处理

当 inbox 中有多个文件时：
- 逐个处理，每个 SQL 独立执行 Phase 2-5
- 如果某个 SQL 无法解析（非 SELECT 语句等），跳过并报告
- 最终汇总展示：成功 N 个、更新 M 个、跳过 K 个、失败 J 个

## 去重行为

- 脚本检测到 name 相同的 SQL 模板 → 展示新旧 SQL 对比摘要
- depends_on 交集 > 80% 且逻辑相似 → 标记"疑似重复"让用户决定
- 更新时 version +1，changelog 记录变更内容

## SQL 分类

Skill 自动判断 SQL 的类型：
- **可复用子查询**（如用户分群、留存计算） → 录入 sql-patterns/
- **完整分析查询**（包含业务特定逻辑） → 建议录入 analysis-templates/ 或直接作为任务参考
- **DDL/DML 语句**（CREATE、INSERT 等） → 跳过，提示"SQL 模板只收录 SELECT 查询"
