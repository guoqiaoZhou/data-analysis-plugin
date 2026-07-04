---
name: da-help
description: '查看 Data Analysis 插件的功能概览、Skill 用法和工作区目录说明。快速了解插件能做什么、怎么用。'
argument-hint: "[留空看全览，或输入 skill 名称看具体用法]"
user-invocable: true
---

# Data Analysis 插件帮助

<help_query> #$ARGUMENTS </help_query>

## 执行逻辑

若 `<help_query>` 为空 → 展示全览。
若 `<help_query>` 包含某个 Skill 名称 → 展示该 Skill 的详细用法。

---

## 全览模式

展示以下内容：

```
📊 Data Analysis Plugin v0.1.0

━━━ 工作流 Skill ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  /da-ideate    需求澄清（将模糊想法变成可执行需求）
  /da-analyze   制定分析方案（方法选择、指标定义、框架设计）
  /da-sql       编写 HiveSQL（基于知识库，支持周报复用）
  /da-validate  验证 SQL 逻辑（实际执行局部查询，6 步验证）
  /da-process   数据加工 + 可视化（生成可独立运行的 Python 脚本）
  /da-report    撰写分析报告（Markdown + Excel）
  /da-split     实验分组打平（随机/分层/PSM + 均衡性检验）
  /da-compound  知识沉淀（从任务产出提取可复用知识）

━━━ 知识管理 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  /da-ingest-table       录入表元信息（DDL/DESCRIBE → 标准模板）
  /da-ingest-sql         录入 SQL 模板（提取子查询逻辑）
  /da-ingest-case        录入分析案例（从报告提取分析框架）
  /da-knowledge-history  查看知识库版本历史、对比差异、回滚版本
  /da-setup              冷启动引导（初始化知识库和配置）

━━━ 知识库目录 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  {project_root}/.da-knowledge/
  ├── .git/             版本控制（自动维护）
  ├── inbox/            录入暂存区
  ├── tables/           表元信息
  ├── sql-patterns/     SQL 模板（L1-L4 分层）
  ├── metrics/          指标口径（业务定义 + 实现参考）
  ├── analysis-templates/ 分析框架模板
  ├── cases/            分析案例（反向链接任务和指标）
  ├── anti-patterns/    常见踩坑记录
  ├── domain-knowledge/ 业务规则和领域知识
  └── join-patterns/    JOIN 验证记录

━━━ 帮助 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  /da-help          你正在看的这个
  /da-help <skill>  查看具体 Skill 的详细用法

━━━ 典型流程 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  需求尚不清晰：  /da-ideate "模糊想法" → /da-analyze → ...
  单次查数：     /da-sql "查数需求"
  周报：         /da-analyze → /da-sql → 下载 → /da-process → /da-report
  专题分析：     /da-analyze → /da-sql → /da-validate → 下载 → /da-process → /da-report → /da-compound
  实验分组：     /da-sql → 下载 → /da-split
  实验分析：     /da-analyze → /da-sql → 下载 → /da-process → /da-report

━━━ 工作区目录 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  {project_root}/.da-knowledge/     知识库（表/SQL模板/指标/分析框架）
  {project_root}/.da-config.yaml    配置文件（查数工具等）
  {project_root}/outputs/           任务产出（按类型和日期组织）
  {project_root}/outputs/.active-task  当前活跃任务指针

━━━ 首次使用？━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  运行 /da-setup 开始初始化！
```

## 具体 Skill 帮助模式

当 `<help_query>` 匹配某个 Skill 时，展示该 Skill 的：
1. 一句话描述
2. 用法示例（2-3 个）
3. 输入/产出
4. 与其他 Skill 的衔接关系

### 各 Skill 速查

**da-ideate**：
```
用法：
  /da-ideate "看看用户情况"     — 将模糊想法澄清为可执行需求
  /da-ideate                    — 无参数时对话引导

产出：无文件，只输出结构化需求描述 + 下一步建议
下一步：/da-analyze（或 /da-sql，视需求复杂度而定）
```

**da-analyze**：
```
用法：
  /da-analyze "X功能上线效果"   — 专题分析
  /da-analyze "本周周报"        — 周报（复用上期框架）
  /da-analyze                   — 无参数时对话引导

产出：{task_dir}/analysis-plan.md
下一步：/da-sql
```

**da-sql**：
```
用法：
  /da-sql                        — 基于 analysis-plan 编写所有 SQL
  /da-sql "查昨天的DAU"          — 直接描述需求，单条 SQL
  /da-sql "补充：按城市拆分"      — 追加新查询到已有任务

产出：{task_dir}/sql/draft/query-{NN}-{slug}.sql
下一步：/da-validate 或直接在查数平台执行
```

**da-validate**：
```
用法：
  /da-validate                   — 验证当前任务所有 draft SQL
  /da-validate query-01          — 只验证 query-01

依赖：{project_root}/.da-config.yaml 中配置了查数工具
产出：sql/final/*.sql + download-manifest.yaml + validate-report.md
下一步：在查数平台执行 SQL，下载数据到 {task_dir}/data/
```

**da-process**：
```
用法：
  /da-process                    — 加工当前任务 data/ 下的数据

前提：data/ 下有已下载的数据文件
产出：scripts/*.py + figures/*.png + processed/*.csv
下一步：/da-report
```

**da-report**：
```
用法：
  /da-report                     — 基于加工结果撰写报告
  /da-report "重点突出留存"       — 指定报告侧重点

前提：figures/ 或 processed/ 下有加工产出
产出：report/report.md + report/report.xlsx
下一步：/da-compound（沉淀知识）
```

**da-split**：
```
用法：
  /da-split "按城市和等级打平，5:5分组"
  /da-split                      — 对话引导确认分组需求

前提：data/ 下有样本数据
产出：processed/group_assignment.csv + processed/balance_check.md
下一步：上传分组到实验平台
```

**da-compound**：
```
用法：
  /da-compound                   — 扫描当前任务产出，提取可沉淀知识

产出：写入 {project_root}/.da-knowledge/ 对应目录 + 更新 index.yaml
效果：task 标记为 completed，.active-task 清空
```

**da-setup**：
```
用法：
  /da-setup                      — 检测状态 + 引导初始化

产出：{project_root}/.da-knowledge/ 目录结构 + {project_root}/.da-config.yaml + 种子知识
可重复运行（幂等）
```

**da-ingest-table / da-ingest-sql / da-ingest-case**：
```
用法：
  /da-ingest-table               — 扫描 inbox/tables/ 或粘贴 DDL
  /da-ingest-sql                 — 扫描 inbox/sql/ 或粘贴 SQL
  /da-ingest-case                — 扫描 inbox/cases/ 或粘贴报告

产出：写入 {project_root}/.da-knowledge/ 正式目录 + 更新 index.yaml
```
