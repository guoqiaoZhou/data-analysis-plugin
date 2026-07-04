---
name: da-ingest-table
description: '录入表元信息到知识库。扫描 inbox/tables/ 下的文件（DDL、DESCRIBE 输出、自由描述），解析为标准模板，可选调度 da-table-profiler 进行数据特征摸排，归档原始文件。也支持直接粘贴内容录入。'
argument-hint: "[留空扫描 inbox，或直接粘贴 DDL/描述内容]"
user-invocable: true
---

# 表元信息录入

将非结构化的表描述（DDL、DESCRIBE 输出、口头描述）解析为标准化的知识文件，录入到 `{project_root}/.da-knowledge/tables/`。

**新增能力**：录入 DDL 后，可选调度 `da-table-profiler` Agent 进行单表数据特征摸排，将数据特征补充到表元信息中。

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

`<ingest_input>` 非空 → 将内容作为待处理的表描述，跳到 Phase 2。

**路径 B：扫描 inbox**

`<ingest_input>` 为空 → 扫描 `{project_root}/.da-knowledge/inbox/tables/` 目录：

- **有文件** → 列出文件让用户确认：
  ```
  在 inbox/tables/ 中发现以下文件：
  1. create_dwd_user_active_di.sql (2.1KB)
  2. table_description.txt (0.8KB)

  全部处理？
  ```

  使用 AskUserQuestion：
  - label: "全部处理"
  - label: "只处理部分"（追问哪几个）

- **无文件** → 使用 AskUserQuestion 引导：

  question: "inbox/tables/ 为空。你想怎么录入表信息？"
  options:
  - label: "粘贴 DDL"
    description: "粘贴 CREATE TABLE 语句"
  - label: "粘贴 DESCRIBE 输出"
    description: "粘贴 DESCRIBE TABLE 的结果"
  - label: "口头描述"
    description: "我来描述表名和主要字段"

  获取用户输入后进入 Phase 2。

### Phase 1: 知识库前置检查

确保以下目录存在，不存在则创建：
- `{project_root}/.da-knowledge/tables/`
- `{project_root}/.da-knowledge/inbox/.archived/`
- `{project_root}/.da-knowledge/index.yaml`（空则初始化）
- `{project_root}/.da-knowledge/scripts/da-knowledge-toolkit.py`（不存在则提示运行 /da-setup）

### Phase 2: 调度 da-knowledge-indexer Agent（解析 DDL）

对每个待处理的输入，调度 da-knowledge-indexer：

```
<action>ingest-table</action>
<source_files>
{待处理的内容（文件路径或文本）}
</source_files>
<knowledge_base_path>{project_root}/.da-knowledge/</knowledge_base_path>
```

Agent 自主完成：
1. 语义解析（提取表名、字段、tags 等）
2. 调用脚本 `check-duplicate` 检测是否已存在
3. 调用脚本 `render-template` 生成标准模板
4. **返回解析结果给 Skill**（不直接 AskUserQuestion）

Skill 接收解析结果后：
- 展示给用户
- 使用 AskUserQuestion 确认
- 用户确认后，再次调用 indexer 执行写入：
  ```
  <action>ingest-table</action>
  <structured_data>
  {Agent 首次返回的解析结果中的完整结构化数据}
  </structured_data>
  <knowledge_base_path>{project_root}/.da-knowledge/</knowledge_base_path>
  <confirmed>true</confirmed>
  ```

> **校验失败时的处理**：如果 Agent 首次返回 `valid=false`（如 required 字段缺失），展示 missing 列表给用户，引导补充。补充后重新调用 indexer。如果某些 optional 字段确实无法提供，可在 structured_data 中传入 `"__allow_empty": true`。

### Phase 3: 可选 — 数据特征摸排

**前置检查**：先读取 `{project_root}/.da-config.yaml` 的 `query-tool.skill`：
- **未配置** → 跳过摸排，不在报告中展示"数据特征"section
- **已配置** → 表元信息写入后，询问用户是否进行数据特征摸排：

```
✓ 表元信息已录入：tables/{表名}.md

是否进行数据特征摸排？这将执行若干探查 SQL 来了解：
- 数据量级（总行数、日均增量）
- 字段基数（是否有高基数字段需要避免 COUNT(DISTINCT)）
- NULL 率（哪些字段有大量缺失值）
- 特殊值（如 -1、0 的业务含义）
- 分区覆盖和时效性
```

使用 AskUserQuestion：
question: "是否对 {表名} 进行数据特征摸排？"
options:
- label: "是，开始摸排"
  description: "执行探查 SQL，补充数据特征到表元信息中（需要配置查数工具）"
- label: "跳过"
  description: "只保留 DDL 信息，后续可在 /da-ingest-table 时补充摸排"

**若选择"开始摸排"**：

#### Phase 3.1: 调度 da-table-profiler Agent

```
<table_name>
{表名}
</table_name>

<ddl_info>
{Phase 2 解析出的字段信息}
</ddl_info>

<existing_profile>
无
</existing_profile>

<query_tool_skill>
{已配置的查数工具 Skill 名称}
</query_tool_skill>

<knowledge_base_path>
{project_root}/.da-knowledge/
</knowledge_base_path>

<round>
1
</round>

<previous_results>
{}
</previous_results>
```

#### Phase 3.2: 执行探查 SQL（multi-turn）

Agent 返回 Round 1 的探查计划后：
1. Skill 按顺序执行每条探查 SQL（通过外部查数工具）
2. 收集执行结果
3. 将结果组装为 `previous_results` 反馈给 Agent，请求 Round 2：
   ```
   <previous_results>
   {
     "executed_sql": [
       {
         "sql": "SELECT COUNT(*) FROM ...",
         "result": {"cnt": 1234567}
       }
     ],
     "findings": [
       {
         "dimension": "null_rates",
         "field": "user_id",
         "finding": "NULL 率 0.3%，低于阈值 1%"
       }
     ]
   }
   </previous_results>
   ```
4. Agent 分析结果，决定：
   - 无异常 → 输出最终 table profile
   - 有异常 → 生成深入探查 SQL，继续 Round 2+

**终止条件**：
- Agent 输出"探查完成"标记
- 或达到最大轮次（建议 3 轮）

#### Phase 3.3: 写入数据特征

Agent 返回最终 table profile（JSON 格式）后：

1. Skill 调用 knowledge-toolkit 的 `update-entry` 或自定义逻辑，将 profile 数据追加到 `tables/{表名}.md` 的 `## 数据特征` section
2. 更新 index.yaml 中的 `last_verified`
3. 展示结果：

```
✓ 数据特征摸排完成

  表：{表名}
  数据量级：{total_rows} 行，日均 {daily_increment}
  关键发现：
  - {发现 1}
  - {发现 2}
  - ...

  已补充到：tables/{表名}.md ## 数据特征
```

### Phase 4: 展示结果

indexer 写入完成后（Phase 2），Skill 展示写入结果：

```
✓ 表元信息录入完成

  新增：
  - tables/dwd_user_active_di.md（v1，commit: abc1234）
    {如有摸排} 含数据特征（7 个维度）

  更新：
  - tables/dwd_order_di.md（v2 → v3，commit: def5678）

  index.yaml 已更新（新增 1 条，更新 1 条）
```

**如果输入来自 inbox/**：
```
  原始文件已归档到 inbox/.archived/
```

**后续建议：**
```
  继续录入：
  1. /da-ingest-table — 继续录入更多表
  2. /da-ingest-sql — 录入 SQL 模板
  3. 将文件放入 {project_root}/.da-knowledge/inbox/tables/ 后再次运行本命令
```

## 批量处理

当 inbox 中有多个文件时：
- **每个文件发起独立的 indexer 调用**（非单次调用传入多个文件）
- 如果某个文件的 indexer 调用返回校验失败：
  - 记录失败原因（missing 列表或解析错误）
  - **跳过该文件，继续处理下一个文件**（发起新的 indexer 调用）
  - 在最终汇总中标记为"失败 J 个"
- 每个表独立决定是否进行数据特征摸排
- 最终汇总展示：成功 N 个、更新 M 个、跳过 K 个、失败 J 个

## 去重行为

- 脚本检测到已有同名表 → 展示新旧内容对比，让用户决定是否更新
- 更新时 version +1，changelog 记录变更内容
- 不自动合并——用户必须确认后才写入
- 数据特征摸排可独立更新（不影响 DDL 部分的版本）
