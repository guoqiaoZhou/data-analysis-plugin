---
name: da-sql
description: '基于分析计划或直接需求编写 HiveSQL。检索知识库中的表元信息、SQL 模板和指标口径，生成可执行的 SQL 文件。用于任何需要写 SQL 查数的场景：周报取数、专题分析、实验数据、一次性查询等。'
argument-hint: "[查数需求描述，或留空自动读取当前任务的 analysis-plan]"
user-invocable: true
---

# SQL 编写

基于知识库生成可执行的 HiveSQL。支持两种输入模式：从 analysis-plan 读取数据需求，或直接根据用户描述编写。

## 输入

<user_requirement> #$ARGUMENTS </user_requirement>

## 平台交互规则

提问时优先使用平台阻塞式工具（Claude Code: `AskUserQuestion`, Codex: `request_user_input`, Gemini: `ask_user`）。若工具不可用或调用报错，回退到 chat 中展示编号选项并等待用户回复。不因工具不可用跳过问题。

## 执行流程

### 项目根目录发现

参见 `{project_root}/.references/procedure/project-root-discovery.md`

### Phase 0: 任务发现

参见 `{project_root}/.references/procedure/task-discovery.md`

**taskNum = 0 时 — 自动创建：**
- 从 `<user_requirement>` 推断 type：
  - 含"周报"或"weekly" → `weekly`
  - 含"实验"或"分组"或"AB" → `exp-design` 或 `exp-analysis`
  - 有明确分析上下文（多维度、多指标） → `adhoc`
  - 其他 → `query`
- 运行脚本自动创建：
  ```bash
  python3 "$SCRIPT" discover-task \
    --project-root {project_root} \
    --create \
    --user-input "<user_requirement>"
  ```

记录 `task_dir` 为当前工作目录，确保 `{task_dir}/sql/draft/` 目录存在。

参见 `{project_root}/.references/schema/task-schema.md`

### Phase 1: 输入分析

判断数据需求的来源，按优先级依次检查：

**路径 A：有 analysis-plan.md（优先）**

检查 `{task_dir}/analysis-plan.md` 是否存在：
- 存在 → 读取其"数据需求清单"部分
- 提取每条需求的：编号、描述、涉及表、指标
- 若 `<user_requirement>` 非空，判断是否与 plan 中某条需求匹配：
  - 匹配 → 只编写该条 SQL（不是全部）
  - 不匹配 → 视为 plan 外的追加需求，编号从 plan 最大编号 +1 开始
- 若 `<user_requirement>` 为空，编写 plan 中所有需求的 SQL
- 使用 AskUserQuestion 确认：

  question: "基于分析计划，将编写以下 SQL，确认？"
  options:
  - label: "确认，全部编写"
    description: "{N} 条 SQL：query-01 {desc}, query-02 {desc}, ..."
  - label: "只写部分"
    description: "我来指定需要哪几条"
  - label: "有修改"
    description: "需求有变化，我来补充说明"

**路径 B：无 analysis-plan，有用户描述**

`<user_requirement>` 非空且 analysis-plan 不存在：
- 将用户描述作为单条数据需求
- 编号为 query-{NN}（NN = 当前 task 中已有 query 的最大编号 +1，若无则从 01 开始）
- slug 从描述提取关键词

**路径 C：无输入**

`<user_requirement>` 为空且无 analysis-plan：
- 使用 AskUserQuestion 获取需求：

  question: "请描述你需要查什么数据"
  options:
  - label: "查指标趋势"
    description: "如：查近 7 天的 DAU 趋势"
  - label: "查明细数据"
    description: "如：导出昨天活跃用户的明细"
  - label: "查对比数据"
    description: "如：对比新老用户的转化率"

  用户选择后继续追问具体内容（指标、时间范围、筛选条件），直到需求明确

### Phase 2: 调度 da-sql-writer Agent

使用 Agent 工具调度 da-sql-writer，传入以下 prompt：

```
<task_name>
{当前任务的 name 字段，用于 SQL 文件头部注释}
</task_name>

<data_requirements>
{Phase 1 整理好的数据需求列表，每条包含：编号、描述、涉及表、指标}
如果是周报且有上期 SQL 模板，附加：
<previous_sql>
{上期 SQL 内容}
</previous_sql>
如果是修复性重跑，附加：
<fix_context>
上轮验证问题：{validate 的 failed note}
</fix_context>
</data_requirements>

<knowledge_base_path>
{project_root}/.da-knowledge/
</knowledge_base_path>

<task_dir>
{task_dir}
</task_dir>
```

**Agent 返回处理：**
- Agent 返回 SQL 内容 → 继续 Phase 3
- Agent 标注了 `[待确认字段]` → 在 Phase 4 中提示用户确认这些字段
- Agent 标注"知识库未找到相关信息" → 在 Phase 4 中提示知识库不足

### Phase 3: 写入产出

1. **写入 SQL 文件**：按 `--- FILE: query-{NN}-{slug}.sql ---` 分隔符拆分 Agent 返回的内容，将每条 SQL 写入 `{task_dir}/sql/draft/`
   - 文件名：`query-{NN}-{slug}.sql`
   - 确定 NN：读取 draft/ 下已有文件，新文件从 max(NN)+1 开始
   - 确定修改版：若 query-{NN}-{slug}.sql 已存在
     - 计算该编号已有的版本数 → 新文件命名为 `query-{NN}-{slug}-r{M}.sql`
     - M = 当前该编号的修改次数 + 1
     - 同时修改 SQL 内部注释头为 `-- Query: query-{NN}-{slug}-r{M}`，确保文件名与注释名一致

2. **更新 task.yaml**：
   - 读取当前 task.yaml
   - 计算 run 编号 = `len(phases.sql) + 1`（若 phases.sql 不存在则为 1）
   - 追加 run 条目：
     ```yaml
     phases:
       sql:
         - run: {N}
           status: completed
           outputs:
             - sql/draft/query-01-{slug}.sql
             - sql/draft/query-02-{slug}.sql
           note: "{可选，修复场景下记录修复原因}"
     ```
   - 写回 task.yaml

3. **更新 README.md**（如果存在）：
   - 将 sql 阶段标记为 ✓
   - 添加 SQL 文件到产出清单

4. **更新指针文件**：将 `{type}/{date}-{slug}` 写入 `{project_root}/outputs/.active-task`（若本次创建了新任务或指针文件为空）

4. **文件写入失败处理**：
   - 若目录创建失败 → 报错并提示用户检查权限
   - 若 SQL 内容为空（Agent 返回空） → 标记 status: failed，note: "Agent 未返回有效 SQL"

### Phase 4: 展示结果与建议

**展示 SQL 摘要**（不输出完整 SQL，只展示关键信息）：

```
✓ SQL 编写完成（{N} 条查询，run {M}）

  任务：{task_name}
  产出：
  - sql/draft/query-01-{slug}.sql — {description}（表：{tables}）
  - sql/draft/query-02-{slug}.sql — {description}（表：{tables}）
```

**如有待确认项，追加警告：**

```
  ⚠️ 注意：
  - query-01 中 {field_name} 字段未在知识库中找到，标记为 [待确认字段]，请人工核实
  - 知识库表元信息不足（当前 {N} 张表），SQL 基于通用语法编写
```

**展示下一步建议：**

```
  建议下一步：
  1. /da-validate — 验证 SQL 逻辑正确性（推荐，需配置查数工具）
  2. 直接在查数平台执行（适用于简单查询或已验证过的模板）
  3. /da-sql "补充需求" — 追加新的查询
```

## 特殊场景处理

### 周报场景（type: weekly）

检测到 task.yaml 中 `type: weekly` 且 `previous` 字段存在时：
1. 读取 `{previous}/sql/final/` 下的 SQL 文件
2. 将上期 SQL 作为模板传给 Agent（附加在 data_requirements 后）
3. 提示 Agent："基于上期模板，调整日期参数为本期范围"

### 修复性重跑

当用户在 `/da-validate` 失败后重新触发 `/da-sql` 时：
1. 检查 task.yaml 中 `phases.validate` 最后一个 run
2. 若 status=failed 且有 note → 将 note 作为修改提示传给 Agent
3. 展示："上轮验证发现问题：{note}，本次 SQL 将针对此问题修改"

### 追加新查询

用户在已有 SQL 的任务中再次触发 `/da-sql`：
1. 读取已有的 query 编号，新查询从 max+1 开始编号
2. 新 SQL 追加写入 draft/，不覆盖已有文件
3. task.yaml 追加新 run

## 知识库冷启动

若 `{project_root}/.da-knowledge/index.yaml` 不存在或 tables/ 文件数 < 3：
- 警告："知识库表元信息不足（当前 {N} 张表），SQL 质量可能不稳定。建议先运行 /da-setup 初始化知识库。"
- 不阻塞执行，Agent 将基于 Hive 通用语法编写
