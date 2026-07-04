---
name: da-compound
description: '知识沉淀：从已完成的分析任务中提取可复用的 SQL 模板、指标口径、分析框架，归档到知识库。让每次分析都为下次积累经验。在任务完成后触发。'
argument-hint: "[留空自动扫描当前任务产出，或指定要沉淀的具体文件]"
user-invocable: true
---

# 知识沉淀

从已完成的分析任务中提取可复用知识，归档到 `{project_root}/.da-knowledge/`。每次分析的产出都可能包含值得沉淀的 SQL 模板、指标定义或分析框架——compound 让这些经验不丢失。

**核心理念**：第一次分析需要从零构建。沉淀后，下一次同类分析可以直接复用。知识复利。

## 输入

<compound_target> #$ARGUMENTS </compound_target>

## 平台交互规则

提问时优先使用平台阻塞式工具（Claude Code: `AskUserQuestion`, Codex: `request_user_input`, Gemini: `ask_user`）。若工具不可用或调用报错，回退到 chat 中展示编号选项并等待用户回复。不因工具不可用跳过问题。

## 执行流程

### 项目根目录发现

参见 `{project_root}/.references/procedure/project-root-discovery.md`

### Phase 0: 任务发现

参见 `{project_root}/.references/procedure/task-discovery.md`

**taskNum = 0 时 — 引导选择历史任务：**
- 使用 AskUserQuestion：
  question: "没有活跃任务。你想从哪个已完成的任务中沉淀知识？"
  options:
  - label: "选择历史任务"
    description: "列出最近完成的任务"
  - label: "指定目录"
    description: "我来输入任务目录路径"

- 若选"选择历史任务"→ 扫描 `{project_root}/outputs/**/task.yaml`，筛选 `status: completed | active`，按创建日期倒序展示

记录 `task_dir`。

参见 `{project_root}/.references/schema/task-schema.md`

### Phase 1: 产出扫描

扫描 `{task_dir}/` 下的所有产出，识别可沉淀的内容：

| 扫描目标 | 文件位置 | 可能提取的知识 |
|----------|----------|---------------|
| 最终 SQL | `sql/final/*.sql` | → sql-patterns/（可复用的子查询逻辑） |
| 分析方案 | `analysis-plan.md` | → analysis-templates/（可复用的分析框架） |
| 指标定义 | analysis-plan.md 中的指标体系 | → metrics/（新指标口径） |
| 实验分组 | `processed/balance_check.md` + `scripts/split_groups.py` | → analysis-templates/（分组策略和均衡性标准） |
| 实验结论 | `report/report.md` 中的实验结论 | → analysis-templates/（效果判定标准、效应量基准） |
| 加工脚本 | `scripts/*.py` | → 参考，但通常不沉淀（太 task-specific） |
| 分析案例 | `task.yaml` + `analysis-plan.md` + `report/report.md` | → cases/（完整分析案例） |
| 踩坑记录 | `report/report.md` 中的"教训"、"踩坑"section | → anti-patterns/（错题本条目） |

**扫描逻辑**：

1. **SQL 扫描**：读取 `sql/final/` 下每个 SQL 文件
   - 提取子查询中可复用的逻辑（如留存计算、分群逻辑、漏斗计算）
   - 判断标准：该逻辑是否可参数化后应用于其他场景

2. **分析框架扫描**：读取 `analysis-plan.md`
   - 提取分析维度和指标体系组合
   - 判断标准：该框架是否可作为同类分析的模板

3. **指标扫描**：从 analysis-plan 中提取指标定义
   - 对比 `{project_root}/.da-knowledge/metrics/` 中已有的指标
   - 识别新定义的指标（知识库中不存在的）

4. **实验知识扫描**（当 task_type 为 exp-design 或 exp-analysis 时）：

   **实验分组经验（exp-design）**：
   - 读取 `processed/balance_check.md` → 提取分组方法、打平维度、均衡性标准
   - 读取 `scripts/split_groups.py` → 提取分组参数（样本量、比例、种子策略）
   - 沉淀为 analysis-templates/：记录"对于 {业务场景}，{打平维度} + {分组方法} 效果良好"
   - 如果均衡性检验中有调整（如换种子、换方法），记录调整过程作为经验

   **实验分析经验（exp-analysis）**：
   - 读取 `report/report.md` → 提取：
     - 检验方法和参数选择（如用了 CUPED、用了什么协变量）
     - 效应量基准（如"该品类 DAU 提升 2% 即有业务价值"）
     - 踩过的坑（如"新奇效应导致首周数据虚高"、"SRM 检测发现分流不均"）
   - 读取 `analysis-plan.md` → 提取实验分析框架（指标选择、对比方式、统计方法）
   - 沉淀为 analysis-templates/：标记 type=experiment，包含实验特有的检查项

   **anti-pattern 提取**：
   - 从 `report/report.md` 的"踩坑记录"、"教训"、"注意事项"section 中提取
   - 从实验分析中的"错误归因"、"方法误用"等描述中提取
   - 生成 Template F 格式，写入 anti-patterns/ 目录
   - 判断 severity：high（导致错误结论）/ medium（遗漏信息）/ low（建议注意）

5. **案例扫描**：
   - 读取 `task.yaml` 获取任务元信息（name, type, created, 关联的 phases）
   - 读取 `analysis-plan.md` 提取核心问题和分析方法
   - 读取 `report/report.md` 提取核心发现、关键数据、业务建议
   - 汇总为 Template E 格式的案例内容
   - 收集本任务使用的 metrics 和 tables 列表

6. **去重检查**：对每个候选知识条目，在 `{project_root}/.da-knowledge/index.yaml` 中检查是否已存在
   - 已存在且内容相同 → 跳过
   - 已存在但内容有更新 → 标记为"更新"
   - 不存在 → 标记为"新增"

### Phase 2: 展示候选与确认

将扫描结果展示给用户，按类型分组：

```
📋 可沉淀的知识（来自任务：{task_name}）

  SQL 模板（可复用子查询）：
  ✦ user-cohort-by-date — 按日期划分用户群组（新增）
  ✦ retention-n-day — N日留存矩阵计算（更新 v2→v3）
  ○ funnel-conversion — 转化漏斗（已存在，内容相同，跳过）

  指标口径：
  ✦ feature-conversion-rate — 功能转化率（新增）
  ○ dau — 日活跃用户数（已存在，无变化）

  分析框架模板：
  ✦ launch-effect-analysis — 上线效果分析框架（新增）

  分析案例：
  ✦ {case_name} — 完整分析案例（新增）

  错题本：
  ✦ 忽略新奇效应 — 首周数据虚高（新增）

  ✦ = 待沉淀  ○ = 已存在/跳过
```

使用 AskUserQuestion：
question: "以上 {N} 个知识条目待沉淀，如何处理？"
options:
- label: "全部沉淀"
  description: "将 {N} 个新增/更新条目写入知识库"
- label: "逐条确认"
  description: "我来选择哪些值得沉淀"
- label: "跳过"
  description: "这次不沉淀"

**若选"逐条确认"**：
对每个待沉淀条目使用 AskUserQuestion：
  question: "{name} — {description}。是否沉淀？"
  options:
  - label: "沉淀"
  - label: "跳过"
  - label: "修改后沉淀"
    description: "我来调整名称/标签/描述"

### Phase 3: 调度 da-knowledge-indexer Agent

对用户确认要沉淀的条目，按类型分批调度 Agent：

```
<action>compound</action>
<source_files>
{任务产出文件内容（SQL + plan + 报告 + 实验产出）}
</source_files>
<knowledge_base_path>{project_root}/.da-knowledge/</knowledge_base_path>
```

Agent 自主完成：
1. 语义解析（从任务产出中提取结构化知识）
2. 对用户确认的每个条目，调用脚本 `check-duplicate` 检测
3. 调用脚本 `render-template` 生成标准模板
4. Skill 使用 AskUserQuestion 逐个展示并获取确认
5. 用户确认后，再次调用 indexer（保持 action + 增加 `<confirmed>true</confirmed>`）执行批量写入

compound action 与 ingest-* 的区别：compound 从任务产出中同时提取多种类型的知识（metrics + analysis-templates + cases），由 Agent 自动分类到对应目录。

### Phase 4: 展示结果

Agent 返回操作摘要后，Skill 展示给用户：

```
✓ 知识沉淀完成

  新增：
  - sql-patterns/user-cohort-by-date.sql（v1，commit: abc1234）
  - metrics/feature-conversion-rate.md（v1，commit: def5678）
  - analysis-templates/launch-effect-analysis.md（v1，commit: 9abc012）
  - cases/{case_name}.md — 分析案例（v1，commit: 3456789）
  - anti-patterns/novelty-effect-ignored.md — 忽略新奇效应（v1，commit: 7890abc）

  更新：
  - sql-patterns/retention-n-day.sql（v2 → v3，commit: 0123456）

  index.yaml 已更新（新增 5 条，更新 1 条）

  任务 "{task_name}" 已标记为 completed。
  知识库当前：{N} 张表、{M} 个指标、{K} 个 SQL 模板、{J} 个分析框架、{L} 个案例、{P} 个 anti-patterns。
```

### Phase 5: 任务状态更新

1. 将 task.yaml 的 status 改为 `completed`
2. 更新 task.yaml 的 compound phase：
   ```yaml
   phases:
     compound:
       - run: 1
         status: completed
         outputs:
           - sql-patterns/xxx.sql
           - metrics/xxx.md
           - anti-patterns/xxx.md
         note: "从本任务提取 {N} 条知识录入知识库"
   ```
3. 更新 README.md（如果存在）：
   - 将 compound 阶段标记为 ✓
   - 添加知识沉淀摘要到产出清单
4. 清空 `{project_root}/outputs/.active-task` 指针文件

### Phase 6: 任务归档

**自动归档**：
- 将任务目录移动到归档位置：
  ```bash
  mv {task_dir} {project_root}/outputs/.archived/{type}/{date}-{slug}/
  ```
- 更新 task.yaml：
  ```yaml
  status: archived
  archived_at: {YYYY-MM-DD}
  ```
- 更新 README.md（如果存在）：状态改为 archived

**归档后保留的内容**：
- analysis-plan.md、sql/final/、report/、processed/（保留核心产出）
- data/ 下的大文件可手动清理（已标注在 README.md 中）

**归档后访问方式**：
- 通过 `/da-knowledge-history` 查看历史任务
- 通过 `{project_root}/outputs/.archived/` 直接浏览

## 特殊场景

### 任务未完成时触发

若 task.yaml 的 phases 中有 failed 或 pending 状态：
- 提示："任务尚未完成（{phase} 状态为 {status}）。是否仍要提取当前已有产出的知识？"
- 用户确认后正常执行，但不将 task status 改为 completed

### 无可沉淀内容

若扫描后所有条目都"已存在且无变化"：
- 展示："本次分析的知识已在知识库中，无新增内容需要沉淀。"
- 仍提供将 task status 改为 completed 的选项

### 周报场景的框架更新

若 task_type = weekly 且本期 analysis-plan 与 knowledge 中的 weekly-template 有差异：
- 使用 AskUserQuestion：
  question: "本期周报的分析框架与模板有差异，是否更新周报模板？"
  options:
  - label: "更新模板"
    description: "用本期框架覆盖 analysis-templates/weekly-template.md"
  - label: "保持原模板"
    description: "本期的差异是一次性调整，不影响模板"

### 指定文件沉淀

若 `<compound_target>` 非空且是文件路径：
- 直接对指定文件做沉淀（跳过 Phase 1 的全面扫描）
- 适用于用户想单独沉淀某个 SQL 或某份报告的场景
