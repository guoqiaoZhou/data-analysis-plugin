---
name: da-validate
description: '通过实际执行局部查询验证 SQL 逻辑正确性。与 da-sql-validator Agent 协作：Agent 设计验证方案，Skill 自主执行验证 SQL 并反馈结果。验证通过的 SQL 输出到 final/ 并生成下载 manifest。'
argument-hint: "[留空验证当前任务所有 draft SQL，或指定文件路径验证单个]"
user-invocable: true
---

# SQL 验证

与 `da-sql-validator` Agent 协作完成 SQL 验证。Agent 是**验证方案设计师**，Skill 是**验证执行者**。

**协作模式**：
- Round 1: Agent 设计验证方案（含子查询验证 + 最终验证 + 性能风险）
- Skill 接收方案，自主执行验证 SQL（可调整分区、抽样方式等）
- Skill 记录执行结果 + 额外发现，反馈给 Agent
- Round 2+: Agent 基于反馈调整方案，直到验证完成

## 输入

<validate_target> #$ARGUMENTS </validate_target>

## 平台交互规则

提问时优先使用平台阻塞式工具（Claude Code: `AskUserQuestion`, Codex: `request_user_input`, Gemini: `ask_user`）。若工具不可用或调用报错，回退到 chat 中展示编号选项并等待用户回复。不因工具不可用跳过问题。

## 执行流程

### 项目根目录发现

参见 `{project_root}/.references/procedure/project-root-discovery.md`

### Phase 0: 任务发现

参见 `{project_root}/.references/procedure/task-discovery.md`

**taskNum = 0 时 — 报错退出：**
- 展示："没有找到活跃任务。/da-validate 需要验证已有的 SQL，请先通过 /da-sql 编写 SQL。"
- 不自动创建任务（validate 必须有上游 SQL）

记录 `task_dir`，确保 `{task_dir}/sql/final/`、`{task_dir}/report/` 目录存在。

### Phase 1: 前置检查

#### 1.1 检查查数工具配置

读取 `{project_root}/.da-config.yaml`：

- **已配置且可用** → 继续
- **未配置** → 引导配置（AskUserQuestion）
- **不可用** → 报错退出

#### 1.2 确定验证目标

判断 `<validate_target>`：
- 非空且是文件路径 → 只验证指定 SQL
- 非空且是关键词 → 在 `sql/draft/` 中匹配
- 为空 → 验证 `sql/draft/` 下所有 SQL

确认后展示将要验证的文件列表，AskUserQuestion 确认。

#### 1.3 读取分析方案

检查 `{task_dir}/analysis-plan.md`：
- 存在 → 读取对应的数据需求描述（与 SQL 编号匹配）
- 不存在 → 标记"无需求描述可对比"

#### 1.4 参数替换准备

SQL 中的 `${start_date}`、`${end_date}` 等参数：
- 默认替换：`${start_date}` → 当前日期 - 7 天，`${end_date}` → 昨天
- 若 task.yaml 或 analysis-plan 中有时间范围 → 使用指定范围
- **替换仅用于验证执行**，不修改源文件

### Phase 2: 读取知识库信息（为 Agent 准备上下文）

对每个待验证的 SQL 文件，读取相关知识库信息：

#### 2.1 识别涉及的表

解析 SQL 中的 FROM/JOIN 表名。

#### 2.2 读取表元信息

对每个涉及的表，读取 `{project_root}/.da-knowledge/tables/{表名}.md`：
- 表结构、字段类型、分区信息
- 数据特征（profile）：基数、NULL 率、特殊值、典型分布
- 关联关系

#### 2.3 读取指标口径

从 SQL 头部注释提取 `Metrics:` 字段，读取对应的 `{project_root}/.da-knowledge/metrics/{指标名}.md`。

#### 2.4 读取 JOIN 验证记录

对每个 JOIN 组合，读取 `{project_root}/.da-knowledge/join-patterns/{左表}-join-{右表}.md`。

#### 2.5 读取相关案例

用 grep 在 `{project_root}/.da-knowledge/cases/` 中搜索涉及的表名/指标名，读取匹配的案例。

#### 2.6 汇总知识库上下文

将以上信息组装为结构化数据，传给 Agent：

```json
{
  "tables_info": {
    "dwd_user_active_di": {
      "fields": [...],
      "profile": {
        "cardinality": [...],
        "null_rates": [...],
        "special_values": [...]
      }
    }
  },
  "metrics_info": {
    "dau": { "business_definition": "...", "calculation_logic": "..." }
  },
  "join_patterns_info": {
    "dwd_user_active_di-join-dim_user_info": { "cardinality": "1:N", "verified": true }
  },
  "cases_info": [...]
}
```

### Phase 3: 调度 da-sql-validator Agent（Round 1：设计验证方案）

对每个 SQL 文件，调度 Agent：

```
<sql_file>
{文件路径}
</sql_file>

<sql_content>
{SQL 完整内容（参数已替换）}
</sql_content>

<analysis_plan>
{对应的数据需求描述}
{如无对应需求描述，省略此标签}
</analysis_plan>

<tables_info>
{Phase 2 读取的表元信息}
</tables_info>

<metrics_info>
{Phase 2 读取的指标口径}
</metrics_info>

<join_patterns_info>
{Phase 2 读取的 JOIN 记录}
</join_patterns_info>

<cases_info>
{Phase 2 读取的相关案例}
</cases_info>

<round>
1
</round>

<previous_results>
{}
</previous_results>
```

Agent 返回验证方案（JSON 格式）。

### Phase 4: 自主执行验证

接收 Agent 的验证方案后，Skill 自主执行验证。

**执行原则**：
- Agent 的 `suggested_sql` 是**建议**，Skill 可以调整
- 但必须回答 `intention` 中的问题
- 所有调整必须记录原因

#### 4.1 执行子查询验证

对每个 `sub_query` 的 `validations`：

**执行 `suggested_approach.suggested_sql`**：
- 分区条件合理
- LIMIT 足够小
- 执行时间可接受

**需要调整的情况**：
- 原 SQL 未限定分区 → 加一个合理的分区条件
- 随机抽样在大表上慢 → 改为按值抽样或限定分区后抽样
- 需要额外信息 → 增加一个查询

**调整示例**：

```
Agent 建议：
  SELECT user_id, first_active_dt FROM cohort ORDER BY rand() LIMIT 5

Skill 调整：
  SELECT user_id, first_active_dt FROM cohort WHERE dt = '2026-05-24' ORDER BY rand() LIMIT 10
  
调整原因：
  - 原建议未限定分区，可能触发全表扫描
  - 限定最近分区后执行更快
  - 增加样本量到 10 个以提高置信度
```

#### 4.2 执行 follow-up 验证

如果 Agent 提供了 `follow_up`（如先抽查再对比），Skill 按顺序执行。

#### 4.3 自主探索（额外发现）

执行 Agent 建议的验证时，Skill 可以主动做额外检查：

```
Agent 建议验证：first_active_dt 是否等于 MIN(dt)
Skill 执行抽查后发现：
  - 大部分一致
  - 但有一个 user 的 first_active_dt 比 MIN(dt) 晚
  
Skill 自主深入：
  - 查该 user 的所有记录
  - 发现 MIN(dt) 在另一个分区（早于 start_date）
  
额外发现：
  "CTE 的 WHERE dt >= start_date 过滤掉了更早的数据，导致'首活'是'查询窗口内的首活'"
```

**所有额外发现必须记录**，并反馈给 Agent。

#### 4.4 记录执行日志

每个验证项记录：

```json
{
  "validation_id": "V1-2",
  "status": "executed|executed_with_adjustment|skipped|failed_to_execute",
  "original_suggestion": "...",
  "actual_executed": "...",
  "adjustment_reason": "...",
  "execution_time_ms": 1234,
  "result": { "数据结果" },
  "conclusion": "通过|不通过|需进一步验证",
  "extra_findings": [
    {
      "description": "CTE 的 WHERE dt >= start_date 过滤掉了更早的数据",
      "impact": "导致'首活'是'查询窗口内的首活'而非历史首活",
      "severity": "medium"
    }
  ]
}
```

> **字段说明**：
> - `validation_id`：对应 Agent 返回的 `id`（Skill 将 Agent 的 `id` 映射为 `validation_id`）
> - `conclusion`：单项验证结论，枚举为 `通过` | `不通过` | `需进一步验证`
> - `extra_findings`：对象数组，每个元素包含 `description`（发现描述）、`impact`（影响说明）、`severity`（low|medium|high）。此字段位于每个 executed_validation 条目内部，记录该验证项执行时的额外发现。

### Phase 5: 反馈结果给 Agent（Round 2+）

将所有执行结果组装为 `previous_results`，再次调度 Agent：

```
<round>
2
</round>

<previous_results>
{
  "executed_validations": [...],
  "extra_findings": [...],
  "user_adjustments": [
    {
      "validation_id": "V1-2",
      "adjustment_reason": "原建议未限定分区，可能触发全表扫描",
      "original_suggestion": "SELECT ...",
      "actual_executed": "SELECT ... WHERE dt = '2026-05-24'"
    }
  ]
}
</previous_results>

> **注意**：
> - `user_adjustments`：记录 Skill 对 Agent 建议的调整，供 Agent Round 2+ 分析时参考
> - `extra_findings`：全局汇总数组，由所有 `executed_validations` 中的 `extra_findings` 扁平化聚合而成，供 Agent 快速识别跨验证项的共性问题
> - `adjustments` 处理：Agent Round 2+ 返回 `adjustments` 时，Skill 将其展开为新的验证项追加到当前轮次的验证列表中执行
```

Agent 分析后返回：
- `status: adjusted` → 有新的验证项需要执行，回到 Phase 4
- `status: completed` → 验证完成，进入 Phase 6

**循环终止条件**：
- Agent 返回 `status: completed`
- 或达到最大轮次（默认 3 轮）
- 或用户选择"强制结束"

### Phase 6: 写入验证报告

验证完成后，写入 `{task_dir}/report/validate-report.md`。

#### 报告格式

```markdown
# SQL 验证报告

> 任务：{task_name}
> 验证时间：{timestamp}
> 查数工具：{skill_name}
> 验证轮次：{N} 轮

## 验证摘要

| SQL 文件 | 结论 | Blocking | Warnings | 性能风险 |
|---------|------|----------|----------|----------|
| query-01-dau-trend.sql | ✓ 通过 | 0 | 1 | 0 |
| query-02-retention.sql | ⚠️ 有条件通过 | 0 | 2 | 1 |

---

## query-01-dau-trend.sql

### 验证结论

**总体：✓ 通过**

### 子查询验证

#### CTE-1: daily_active

| # | 验证项 | 意图 | 状态 | 执行 SQL | 结果 | 调整说明 |
|---|--------|------|------|---------|------|----------|
| V1-1 | 存在性 | 确认结果非空 | ✓ | `SELECT COUNT(*) FROM ...` | 12345 行 | 按建议执行 |
| V1-2 | 基数检查 | 确认 DAU 合理 | ✓ | `SELECT COUNT(DISTINCT user_id) ...` | 4500 万 | 加了分区条件 |

#### 最终验证

| # | 验证项 | 意图 | 状态 | 结果 |
|---|--------|------|------|------|
| VF-1 | 范围检查 | DAU 在合理范围 | ✓ | MIN=100万, MAX=150万，符合预期 |

### 性能风险

无

---

## query-02-retention.sql

### 验证结论

**总体：⚠️ 有条件通过**

**Warnings**：
1. CTE-1 的 first_active_dt 为查询窗口内的首次，非历史首次（已在报告中标注口径限制）
2. 留存率计算口径与 metrics/retention_rate.md 有差异（SQL 使用查询窗口首活，标准口径使用历史首活）

**性能风险**：
1. CTE-1 COUNT(DISTINCT user_id) 高基数（5000万），建议生产环境关注执行时间

### 子查询验证

#### CTE-1: user_cohort

| # | 验证项 | 意图 | 状态 | 执行 SQL | 结果 | 调整说明 |
|---|--------|------|------|---------|------|----------|
| V1-1 | 存在性 | 确认结果非空 | ✓ | `SELECT COUNT(*) FROM ...` | 1000 万 | 按建议执行 |
| V1-2 | 首活日期 | 确认计算正确 | ✓ | 抽查 10 个 user | 9/10 一致 | 加了分区条件 |
| V1-3 | 口径确认 | 首活定义 | ⚠️ | `SELECT MIN(dt) FROM ... WHERE user_id = '...'` | 历史首活早于查询首活 | **发现口径偏差** |

#### CTE-2: daily_retention

| # | 验证项 | 意图 | 状态 | 执行 SQL | 结果 |
|---|--------|------|------|---------|------|
| V2-1 | JOIN 膨胀 | 确认无异常膨胀 | ✓ | 对比行数 | JOIN 后行数 = 预期 |

#### 最终验证

| # | 验证项 | 意图 | 状态 | 结果 |
|---|--------|------|------|------|
| VF-1 | 留存率范围 | 确认在 [0,1] | ✓ | MIN=0.05, MAX=0.85 |
| VF-2 | 口径一致性 | 对比标准口径 | ⚠️ | 与 metrics/retention_rate.md 有差异 |

### 验证历史

| 轮次 | 调整原因 |
|------|----------|
| 1 | 首轮验证方案 |
| 2 | Skill 发现口径偏差，Agent 追加口径确认验证 |

---

## 问题清单

### Blocking（必须修复）

无

### Warnings（建议关注）

1. **query-02: 口径偏差**
   - 问题：SQL 的 first_active_dt 为查询窗口内的首次，标准口径为历史首次
   - 影响：留存率计算结果可能偏高（查询窗口内的用户比历史用户"更新"）
   - 建议：确认需求是否接受此口径，或在报告中明确标注
   - 验证 SQL：`SELECT MIN(dt) as historical_first FROM dwd_user_active_di WHERE user_id = 'xxx'`

### 性能风险

1. **query-02: COUNT(DISTINCT user_id) 高基数**
   - 位置：CTE-1
   - 建议：生产环境关注执行时间，如超过 5 分钟建议改用 GROUP BY 子查询
```

### 报告内容要点

1. **每个 SQL 的完整验证过程**：验证项、意图、执行 SQL、结果、调整说明
2. **验证历史**：轮次、每轮的调整原因
3. **问题清单**：blocking、warnings、性能风险，每个问题含影响分析和建议
4. **执行日志**：实际执行的 SQL（不是 Agent 建议的），方便审计

### Phase 7: 处理最终结论

根据 Agent 的 `conclusion.overall`：

**通过**：
- 复制 SQL 到 `sql/final/`（去掉 `-rN` 后缀）
- 生成 `download-manifest.yaml`
- 更新 task.yaml `status: completed`

**有条件通过**（有 warnings 无 blocking）：
- 同上，但在展示时标注 warnings
- 使用 AskUserQuestion："验证完成，有 {N} 个风险提示。是否继续？"
  - 继续 → 标记 completed
  - 查看详情 → 展示报告中的 warnings

**未通过**（有 blocking）：
- 通过的 SQL 仍复制到 `sql/final/`
- 未通过的不复制
- task.yaml `status: failed`，note 记录失败原因
- 展示失败详情和修复建议

### Phase 8: 生成 join-patterns（如有新 JOIN 验证）

如果验证过程中发现了新的 JOIN 组合验证结果：
- 生成 join-pattern 数据
- 调度 da-knowledge-indexer 写入 `join-patterns/`

### Phase 9: 展示结果

```
✓ SQL 验证完成

  通过：{N} 条
  有条件通过：{M} 条（{W} 个 warnings）
  未通过：{K} 条

  产出：
  - report/validate-report.md
  - sql/final/query-01-dau-trend.sql
  - sql/final/query-02-retention.sql
  - sql/final/download-manifest.yaml
  
  {如果有新 join-pattern}
  关联记录：
  - join-patterns/xxx-join-yyy.md（已更新验证状态）

  下一步：
  1. 在查数平台执行 SQL，下载数据到 {task_dir}/data/
  2. /da-process 开始数据加工
  3. 如有未通过的 SQL，/da-sql 修复后重新验证
```

## 特殊场景

### 无查数工具

无法执行验证 SQL 时：
- 跳过所有需要执行的验证
- Agent 只进行静态分析（SQL 结构、口径文本比对）
- 报告中标注"未经过数据验证"
- 仍生成 final/ 和 manifest

### 验证执行超时

某条验证 SQL 执行超时：
- 标记该验证项为 `timeout`
- 尝试简化 SQL（如进一步缩小分区范围、减少 LIMIT）
- 仍失败 → 在报告中标注"验证未完成（超时）"
- 不阻断其他验证项

### 用户干预

验证过程中，用户可以随时：
- "跳过这个验证项" → 标记 skipped，继续
- "我觉得这里没问题" → 标记用户确认，继续
- "停止验证" → 保存当前进度，退出

## 知识库冷启动

知识库为空时：
- Agent 仍可利用硬性约束（数学规则、业务常识）设计验证
- 口径一致性验证跳过
- 报告中标注"知识库未初始化，部分验证基于通用规则"
