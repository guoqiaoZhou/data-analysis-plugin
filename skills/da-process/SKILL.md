---
name: da-process
description: '数据加工与可视化。读取下载的原始数据，调度 da-processor Agent 生成并自调试 Python 脚本，产出清洗后的数据和图表。自动匹配 download-manifest 中的文件映射。'
argument-hint: "[留空自动处理当前任务的 data/，或指定文件路径]"
user-invocable: true
---

# 数据加工

将下载的原始数据加工为结构化数据和可视化图表。产出的 Python 脚本可独立运行，不依赖插件环境。

## 输入

<process_target> #$ARGUMENTS </process_target>

## 平台交互规则

提问时优先使用平台阻塞式工具（Claude Code: `AskUserQuestion`, Codex: `request_user_input`, Gemini: `ask_user`）。若工具不可用或调用报错，回退到 chat 中展示编号选项并等待用户回复。不因工具不可用跳过问题。

## 执行流程

### 项目根目录发现

参见 `{project_root}/.references/procedure/project-root-discovery.md`

### Phase 0: 任务发现

参见 `{project_root}/.references/procedure/task-discovery.md`

**taskNum = 0 时 — 报错退出：**
- 展示："/da-process 需要已有任务和数据文件。请先通过 /da-sql 取数并下载数据。"

记录 `task_dir`，确保 `{task_dir}/scripts/`、`{task_dir}/figures/`、`{task_dir}/processed/` 存在。

参见 `{project_root}/.references/schema/task-schema.md`

### Phase 1: 数据文件检测

#### 1.1 扫描数据文件

检查 `{task_dir}/data/` 目录：
- **为空** → 报错：
  ```
  data/ 目录为空，没有数据文件可加工。

  请先完成以下步骤：
  1. 运行 /da-validate 获取验证通过的 SQL
  2. 在查数平台执行 SQL
  3. 将下载的数据文件放入 {task_dir}/data/
  ```
- **有文件** → 列出文件信息（文件名、大小、行数预览）

#### 1.2 文件匹配

检查 `{task_dir}/sql/final/download-manifest.yaml` 是否存在：

**有 manifest**：
- 逐条匹配 manifest 中的 queries 与 data/ 下的文件
- 匹配策略：filename_hint 精确匹配 → 文件名包含 query ID → 列名匹配
- 展示匹配结果：
  ```
  数据文件匹配：
  ✓ query-01 (DAU趋势) → data/query-01-dau-trend.csv (2,450 行)
  ✓ query-02 (留存矩阵) → data/query-02-retention.csv (210 行)
  ✗ query-03 (转化漏斗) → 未找到匹配文件
  ? data/extra_data.csv → 不在 manifest 中
  ```
- 未匹配的 query → 提示用户补充或跳过
- 多余的文件 → 提示用户确认是否纳入加工

**无 manifest**：
- 列出 data/ 下所有文件，使用 AskUserQuestion 让用户说明每个文件的用途
- 或直接基于 analysis-plan（如有）推断文件对应关系

#### 1.3 数据校验

对每个匹配的文件执行快速校验：
- 读取前 5 行确认格式正常
- 检查列名是否与 manifest 的 key_columns 一致
- 检查行数量级是否与 expected_rows 大致匹配
- 检查是否有明显的编码问题（乱码）

校验结果异常 → 使用 AskUserQuestion：
  question: "{filename} 的列名与预期不符，{actual_cols} vs {expected_cols}。如何处理？"
  options:
  - label: "继续处理"
    description: "列名可能只是大小写或空格差异，继续"
  - label: "跳过此文件"
    description: "等重新下载后再处理"

### Phase 2: 确定加工计划

**有 analysis-plan**：
- 读取 plan 的指标体系、维度结构、对比方式
- 展示加工计划摘要：
  ```
  加工计划（基于分析方案）：
  1. 计算 DAU 趋势（按天 × 新老用户），生成折线图
  2. 计算留存矩阵（7日留存），生成热力图
  3. 计算转化漏斗（各环节转化率），生成漏斗图
  ```

**无 analysis-plan**：
- 基于数据文件内容自动推断加工方向
- 使用 AskUserQuestion 确认：
  question: "没有分析方案，我基于数据内容推荐以下加工：\n{推荐列表}\n是否合适？"
  options:
  - label: "确认"
  - label: "我来指定"
    description: "我来描述需要什么样的加工"

### Phase 3: 调度 da-processor Agent

将以下参数传给 da-processor agent：

```
<data_files>
{匹配后的数据文件路径列表，相对于 task_dir}
</data_files>

<manifest>
{download-manifest.yaml 的内容（JSON 格式）}
{如无 manifest，省略此标签}
</manifest>

<analysis_plan_path>
{analysis-plan.md 路径}
{如无 plan，省略此标签}
</analysis_plan_path>

<processing_plan>
{Phase 2 确认后的加工计划摘要（JSON 格式）}
[
  {"name": "DAU趋势", "method": "折线图", "data_files": ["query-01-dau-trend.csv"]},
  {"name": "留存矩阵", "method": "热力图", "data_files": ["query-02-retention.csv"]}
]
</processing_plan>

<task_dir>
{task_dir}
</task_dir>

<task_type>
{task_type}
</task_type>

<error_info>
{错误堆栈 + 当前脚本内容}
{仅在二次调用时传入，首次调用省略此标签}
</error_info>
```

**Agent 职责**：
- 生成 Python 脚本
- **自行执行并调试**，直到脚本正确运行
- 返回最终可运行的脚本内容 + 调试记录

**Agent 返回格式**（结构化 JSON）：
```json
{
  "scripts": [
    {
      "filename": "process_dau_trend.py",
      "content": "# 完整 Python 代码...",
      "description": "DAU 趋势加工：生成折线图和日报数据"
    }
  ],
  "final_outputs": [
    "processed/dau-daily-summary.csv",
    "figures/dau-trend-by-user-type.png"
  ],
  "exploration_summary": "数据探查摘要...",
  "debug_log": ["Round 1: ...", "Round 2: ..."]
}
```

> **说明**：
> - `scripts`：脚本列表（支持多脚本），每个包含文件名、完整代码、描述
> - `final_outputs`：Agent 明确标注的"最终产出"文件路径列表
> - `exploration_summary`：数据探查摘要
> - `debug_log`：调试记录（如有）

**Agent 返回异常处理**：
- Agent 返回空内容或缺少 `scripts` → 标记 process phase status: failed，提示"Agent 未生成有效脚本，请检查数据文件格式或补充加工需求描述"
- Agent 单次调用最多自调试 5 轮，5 轮后仍失败 → 标记 failed，展示调试记录，提示用户检查数据或手动处理

### Phase 4: 写入与重新执行

Agent 返回后：

1. **写入脚本**：遍历 `scripts` 列表，将每个脚本写入 `{task_dir}/scripts/{filename}`
2. **清理测试产物**：
   - Agent 在调试过程中可能在 processed/ 和 figures/ 中留下了测试文件
   - Agent 也可能在 `{task_dir}/.tmp/` 中存放了临时文件
   - 只保留 `final_outputs` 中明确列出的文件，清理其余文件
   - 如果 `final_outputs` 为空，则保留所有非空文件
3. **重新执行脚本**（遍历所有脚本）：
   ```bash
   cd {task_dir}
   for script in scripts/*.py; do
     python "$script"
   done
   ```
4. **验证产出**：
   - figures/ 下是否生成了预期的图表文件
   - processed/ 下是否生成了加工数据
   - 产出文件是否非空
5. **执行失败处理**（重新执行时）：
   - 读取错误信息 → 若问题明确，直接修正脚本后重试
   - 若问题复杂 → **二次调用 da-processor agent**：
     ```
     <data_files>{原 data_files}</data_files>
     <manifest>{原 manifest}</manifest>
     <analysis_plan_path>{原 analysis_plan_path}</analysis_plan_path>
     <processing_plan>{原 processing_plan}</processing_plan>
     <task_dir>{task_dir}</task_dir>
     <task_type>{task_type}</task_type>
     <error_info>
     {错误堆栈 + 当前脚本内容 + 失败时执行的脚本文件名}
     </error_info>
     ```
   - 最多额外 2 次（即 Skill 最多调用 Agent 3 次：首次 + 2 次重试）
   - 总调试次数上限 = 3 次调用 × 5 轮 = 15 轮

6. **更新 task.yaml**：
   ```yaml
   phases:
     process:
       - run: {N}
         status: completed
         outputs:
           - scripts/{script1}.py    # script_type: processing
           - scripts/{script2}.py    # script_type: processing
           - figures/{fig1}.png
           - processed/{data1}.csv
   ```
7. 更新 README.md（如果存在）：
   - 将 process 阶段标记为 ✓
   - 添加脚本、图表、加工数据到产出清单
8. 更新 `{project_root}/outputs/.active-task`

### Phase 5: 展示结果与建议

```
✓ 数据加工完成

  脚本：
  - scripts/process_dau_trend.py
  - scripts/process_retention.py

  图表：
  - figures/dau-trend-by-user-type.png
  - figures/retention-heatmap.png

  加工数据：
  - processed/dau-daily-summary.csv
  - processed/retention-matrix.csv

  所有脚本可独立运行：cd {task_dir} && python scripts/{name}.py

  建议下一步：
  1. /da-report — 基于加工结果撰写分析报告
  2. /da-analyze "深入分析" — 根据本轮发现调整分析方案，追加新维度或新指标
  3. /da-sql "补充查询" — 直接追加新的取数需求
  4. /da-process "补充加工" — 对已有数据追加新的加工维度
```

## 特殊场景

### 已有 scripts/ 产出

若 scripts/ 下已有文件（之前加工过）：
- 使用 AskUserQuestion：
  question: "scripts/ 下已有加工脚本，如何处理？"
  options:
  - label: "追加新脚本"
    description: "保留已有脚本，新增加工"
  - label: "全部重新生成"
    description: "覆盖已有脚本"

### 大文件处理

若 data/ 中有超过 100MB 的文件：
- 提示用户："检测到大文件 {filename}（{size}MB），加工可能较慢"
- 脚本中使用 chunksize 分块读取
