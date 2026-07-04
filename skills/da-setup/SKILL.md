---
name: da-setup
description: '冷启动引导：检测知识库和配置状态，引导用户配置查数工具、录入核心表/指标/SQL 模板，初始化 index.yaml。首次使用 data-analysis 插件时运行。'
argument-hint: ""
user-invocable: true
---

# 冷启动引导

检测当前工作区的知识库和配置状态，通过对话引导用户完成初始化。首次使用插件或知识库不足时运行。

## 平台交互规则

提问时优先使用平台阻塞式工具（Claude Code: `AskUserQuestion`, Codex: `request_user_input`, Gemini: `ask_user`）。若工具不可用或调用报错，回退到 chat 中展示编号选项并等待用户回复。不因工具不可用跳过问题。

## 执行流程

### 项目根目录发现

所有项目级路径基于 `project_root`：

1. 检查当前目录下是否存在 `.da-knowledge/` 或 `.da-config.yaml` 或 `outputs/`
   - 存在 → 当前目录即为 `project_root`
2. 向上遍历父目录（最多 5 层），检查是否存在上述标记
   - 找到 → 该目录为 `project_root`
3. 未找到 → 当前目录即为 `project_root`（首次使用，后续将创建标记目录）

项目级路径（基于 `project_root`）：
- `{project_root}/.da-knowledge/`
- `{project_root}/.da-config.yaml`
- `{project_root}/outputs/`

### Phase 0: 状态检测

扫描当前工作区，检测以下文件/目录是否存在：

| 检测项 | 路径 | 状态 |
|--------|------|------|
| 配置文件 | `{project_root}/.da-config.yaml` | 存在/不存在 |
| 知识库目录 | `{project_root}/.da-knowledge/` | 存在/不存在 |
| 知识索引 | `{project_root}/.da-knowledge/index.yaml` | 存在/不存在 |
| 表元信息 | `{project_root}/.da-knowledge/tables/*.md` | {N} 个文件 |
| 指标定义 | `{project_root}/.da-knowledge/metrics/*.md` | {N} 个文件 |
| SQL 模板 | `{project_root}/.da-knowledge/sql-patterns/*.sql` | {N} 个文件 |
| 分析模板 | `{project_root}/.da-knowledge/analysis-templates/*.md` | {N} 个文件 |
| 分析案例 | `{project_root}/.da-knowledge/cases/*.md` | {N} 个文件 |
| 错题本 | `{project_root}/.da-knowledge/anti-patterns/*.md` | {N} 个文件 |
| 领域知识 | `{project_root}/.da-knowledge/domain-knowledge/*.md` | {N} 个文件 |
| 产出目录 | `{project_root}/outputs/` | 存在/不存在 |
| inbox 目录 | `{project_root}/.da-knowledge/inbox/` | 存在/不存在 |

展示检测结果：

```
📊 Data Analysis 插件状态检测

  配置文件：      {✓ 已配置 / ✗ 未配置}
  知识库：         {✓ 已初始化 / ✗ 未初始化}
  表元信息：      {N} 张表 {N < 3 ? "⚠️ 不足" : "✓"}
  指标定义：      {N} 个指标 {N == 0 ? "⚠️ 空" : "✓"}
  SQL 模板：      {N} 个模板
  分析模板：      {N} 个模板
  错题本：        {N} 个条目
  领域知识：      {N} 个文件
  JOIN 模式：     {N} 个文件
```

根据检测结果决定需要执行哪些 Phase：
- 全部就绪 → 提示"知识库状态良好"，询问用户是否仍要执行 setup
- 部分缺失 → 只执行缺失部分的步骤（Phase 内按子步骤粒度判断，如 `.scripts/` 缺失只补 1.4，`.references/` 缺失只补 1.5）
- 全部缺失 → 执行完整 Phase 1-5

### Phase 1: 目录结构初始化

#### 1.1 初始化知识库目录结构

创建缺失的目录：

```
{project_root}/.da-knowledge/
├── inbox/
│   ├── tables/
│   ├── sql/
│   ├── cases/
│   └── .archived/
├── tables/
├── sql-patterns/
├── metrics/
├── analysis-templates/
├── cases/
├── anti-patterns/
├── domain-knowledge/
├── join-patterns/
└── scripts/

{project_root}/outputs/
```

> 注：`.scripts/` 和 `.references/` 分别在 1.4 和 1.5 中通过 `mkdir -p` 创建；`.da-knowledge/scripts/` 在 1.3 中创建。

#### 1.2 初始化知识库版本控制

在 `{project_root}/.da-knowledge/` 下初始化 Git 仓库（如果不存在）：

```bash
cd {project_root}/.da-knowledge && git init
```

配置 Git 忽略规则（创建 `.gitignore`）：

```
# 忽略 inbox 暂存区（原始文件不需要版本控制）
inbox/
```

**如果 `.git` 已存在**：跳过初始化，展示当前提交数：
```
知识库版本控制已启用（{N} 次历史提交）
```

初始化空的 `index.yaml`（如果不存在）：

```yaml
# Data Analysis Knowledge Base Index
# 由 da-knowledge-toolkit 维护，请勿手动编辑
tables: []
sql-patterns: []
metrics: []
analysis-templates: []
cases: []
anti-patterns: []
domain-knowledge: []
join-patterns: []
```

#### 1.3 初始化知识库操作脚本

将插件自带的 `da-knowledge-toolkit.py` 复制到 `{project_root}/.da-knowledge/scripts/`：

```bash
mkdir -p {project_root}/.da-knowledge/scripts
cp {plugin_root}/scripts/da-knowledge-toolkit.py {project_root}/.da-knowledge/scripts/
chmod +x {project_root}/.da-knowledge/scripts/da-knowledge-toolkit.py
```

**如果脚本已存在**：跳过，展示版本信息：
```
知识库操作脚本已就绪（da-knowledge-toolkit.py）
```

脚本职责：知识库确定性操作（初始化、去重检测、模板渲染、写入/更新条目、版本管理、查询等）。

#### 1.4 初始化任务操作脚本

将插件自带的 `da-task-toolkit.py` 复制到两个位置：

**位置 A：项目本地（优先使用）**
```bash
mkdir -p {project_root}/.scripts
cp {plugin_root}/scripts/da-task-toolkit.py {project_root}/.scripts/
chmod +x {project_root}/.scripts/da-task-toolkit.py
```

**位置 B：全局目录（fallback，供首次使用或未 setup 的项目）**
```bash
mkdir -p ~/.da-plugins/data-analysis/scripts
cp {plugin_root}/scripts/da-task-toolkit.py ~/.da-plugins/data-analysis/scripts/
chmod +x ~/.da-plugins/data-analysis/scripts/da-task-toolkit.py
```

**如果脚本已存在**：覆盖

脚本职责：任务和项目根目录操作（定位 project_root、发现活跃任务、创建新任务等），所有操作返回结构化 JSON 供 Agent 解析。

**调用约定**：
- Skill 中优先调用 `{project_root}/.scripts/da-task-toolkit.py`
- 如果项目本地脚本不存在（setup 尚未执行），fallback 到 `~/.da-plugins/data-analysis/scripts/da-task-toolkit.py`
- 这样即使项目未 setup，Skill 也能正确定位 project_root 和发现任务

#### 1.5 初始化共用引用文档

将插件自带的 `references/` 下的文档复制到两个位置：

**位置 A：项目本地（优先使用）**
```bash
mkdir -p {project_root}/.references
cp -r {plugin_root}/references/* {project_root}/.references/
```

**位置 B：全局目录（fallback）**
```bash
mkdir -p ~/.da-plugins/data-analysis/references
cp -r {plugin_root}/references/* ~/.da-plugins/data-analysis/references/
```

**如果文档已存在**：覆盖

引用文档按主题组织：
- `schema/` — 结构契约（目录结构、YAML 契约、管理规则）
- `procedure/` — 执行步骤（项目根目录发现、任务发现等所有 Skill 共用逻辑）

### Phase 2: 配置查数工具

若 `{project_root}/.da-config.yaml` 不存在或缺少 `query-tool`：

使用 AskUserQuestion：

question: "请配置你的查数工具（用于 /da-validate 验数时执行 SQL）"
options:
- label: "输入 Skill 名称"
  description: "如果你已安装了查数平台的 Skill（如 meituan-query）"
- label: "暂时跳过"
  description: "之后可手动编辑 {project_root}/.da-config.yaml 或在 /da-validate 时引导配置"

**若用户选择输入**：追问 Skill 名称，写入 `{project_root}/.da-config.yaml`：

```yaml
# Data Analysis Plugin 配置
# 查数工具：用于 /da-validate 验数时执行 SQL
query-tool:
  skill: "{用户输入的 Skill 名称}"
  description: "查数平台"

# Python 虚拟环境路径（可选）
python:
  venv-path: ".venv"
```

**若 `.da-config.yaml` 已存在且已配置 query-tool**：
展示当前配置：
```
查数工具已配置：{skill 名称}
是否修改？
```
- 用户选择修改 → 重新询问 Skill 名称，更新配置
- 用户选择不修改 → 跳过 Phase 2

**若用户跳过**：创建不含 query-tool 的 `{project_root}/.da-config.yaml`（只有注释模板），继续。

### Phase 3: 录入核心表

使用 AskUserQuestion：

question: "接下来录入核心表的元信息。你最常用的 3-5 张表是什么？"
options:
- label: "粘贴 DDL / DESCRIBE 输出"
  description: "我有建表语句或字段描述"
- label: "口头描述"
  description: "我来描述表名和主要字段"
- label: "跳过"
  description: "之后通过 /da-ingest-table 录入"

**若用户选择录入**：

进入录入循环，每次处理一张表：

1. 获取用户输入（DDL、DESCRIBE 输出、或口头描述）
2. 调度 da-knowledge-indexer agent：
   ```
   <action>ingest-table</action>
   <source_files>{用户输入的内容}</source_files>
   <knowledge_base_path>{project_root}/.da-knowledge/</knowledge_base_path>
   ```
3. Agent 自主调用脚本完成去重检测和模板渲染，展示解析结果：
   ```
   解析结果：
   - 表名：dwd_user_active_di
   - 库名：dw
   - 字段：user_id (bigint), event_type (string), dt (string)
   - 分区：dt
   - 推断 tags：[用户, 活跃, 事件]

   是否正确？
   ```
4. Skill 使用 AskUserQuestion 获取用户确认，确认后再次调用 Agent（`confirmed: true`）执行写入，询问是否继续录入下一张表

**循环退出条件**：用户明确说"够了"、"不了"、录入 ≥ 5 张表、或跳过。

### Phase 4: 定义核心指标

使用 AskUserQuestion：

question: "接下来定义核心指标口径。你最常关注的指标是什么？"
options:
- label: "从常见指标选择"
  description: "DAU、留存率、转化率、GMV 等常见指标"
- label: "自定义描述"
  description: "我来描述指标定义和 SQL 口径"
- label: "跳过"
  description: "之后在分析过程中逐步积累"

**若用户选择"从常见指标选择"**：

展示常见数据分析指标模板列表，使用 AskUserQuestion（multiSelect: true）：

question: "选择需要定义的指标（可多选）"
options:
- label: "DAU（日活跃用户数）"
- label: "留存率（N 日留存）"
- label: "转化率（漏斗转化）"
- label: "自定义指标"

对每个选中的指标，追问具体口径：
- 使用哪张表？（如果 Phase 3 已录入表，列为选项）
- 筛选条件是什么？
- 聚合方式？（COUNT DISTINCT / SUM / AVG）
- 有什么需要注意的口径说明？

收集完信息后调度 da-knowledge-indexer Agent，Agent 自主调用脚本写入。

**若用户选择"自定义描述"**：直接获取用户输入，解析后确认写入。

### Phase 5: 提供 SQL 模板种子

使用 AskUserQuestion：

question: "最后，如果你有常用的 SQL 查询，可以作为模板种子录入"
options:
- label: "粘贴 SQL"
  description: "我有现成的 SQL 可以作为模板"
- label: "跳过"
  description: "之后通过 /da-ingest-sql 录入"

**若用户选择录入**：

1. 获取用户粘贴的 SQL
2. 调度 da-knowledge-indexer Agent（action: ingest-sql）
3. Agent 自主调用脚本完成去重检测和模板渲染，展示解析结果
4. Skill 使用 AskUserQuestion 获取用户确认，确认后再次调用 Agent（`confirmed: true`）执行写入
5. 询问是否继续录入更多 SQL

### Phase 6: 完成报告

展示初始化结果：

```
✓ Data Analysis 插件初始化完成

  知识库状态：
  - 表元信息：{N} 张表
  - 指标定义：{M} 个指标
  - SQL 模板：{K} 个模板
  - 领域知识：{已录入 / 未录入}
  - 查数工具：{已配置 "{skill}" / 未配置}

  你可以开始使用了：
  - /da-sql "查数需求" — 编写 SQL
  - /da-analyze "分析需求" — 制定分析框架
  - /da-ingest-table — 继续录入更多表
  - /da-ingest-sql — 继续录入更多 SQL 模板
  - /da-ingest-domain — 录入业务规则和分析直觉
```

**知识库健康度评估**（基于冷启动阈值）：

| 指标 | 当前 | 建议 | 状态 |
|------|------|------|------|
| 表元信息 | {N} | ≥ 3 | {✓ / ⚠️ 建议补充} |
| 指标定义 | {M} | ≥ 1 | {✓ / ⚠️ /da-analyze 将无法锁定口径} |
| SQL 模板 | {K} | ≥ 1（可选） | {✓ / — 不阻塞使用} |
| 领域知识 | {N} | 建议 ≥ 1 | {✓ / — 不阻塞使用} |

> 注：分析模板和错题本在冷启动阶段不强制录入，后续通过 /da-ingest-* 或分析过程中自然积累。

## 幂等性

`/da-setup` 可重复运行：
- 已存在的目录不重建
- 已存在的 index.yaml 不覆盖
- 已配置的查数工具不覆盖（展示当前配置，询问是否要修改）
- 已录入的知识不删除（只追加或更新）
