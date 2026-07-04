# data-analysis

[English](README.md) | **简体中文**

> 为数据分析师打造的 AI 工作流插件。覆盖从需求澄清到报告产出的全流程，同时自动沉淀可复用的领域知识——**越用越聪明**。

## 解决什么问题

大多数 AI 数据分析工具的问题是：**每次分析都从一张白纸开始**。表结构要重新解释、口径要重新定义、踩过的坑要重新踩。

这个插件的核心设计是 **"知识驱动的工作流"**：

- 你教它一次表结构和业务规则，它永远记得
- 你沉淀一个 SQL 模板，下次直接复用
- 你记录一个踩坑经验，下次分析自动提醒
- 每次任务完成后，自动提取可复用知识，形成**复利**

## 安装

### Marketplace 安装（推荐）

在 Claude Code 内执行：

```
/plugin marketplace add guoqiaoZhou/data-analysis-plugin
/plugin install data-analysis
```

### 本地开发 / 免安装试用

```bash
claude --plugin-dir /path/to/data-analysis-cc
```

然后运行 `/da-help` 验证插件已加载。

## 命令清单（15 个）

> 不知道用哪个？直接运行 **`/da-help`**，它会根据你想做的事推荐命令。

**核心工作流**

| 命令 | 用法 | 作用 |
|------|------|------|
| `/da-ideate` | `[需求描述]` | 把模糊想法澄清为可执行需求 |
| `/da-analyze` | `[分析主题]` | 制定分析方案（框架、指标、维度） |
| `/da-sql` | `[查数需求]` | 基于知识库生成 HiveSQL |
| `/da-validate` | `[文件提示]` | 执行局部查询验证 SQL 逻辑 |
| `/da-process` | `[文件提示]` | 加工原始数据 + 生成图表（自调试 Python 脚本） |
| `/da-report` | `[重点提示]` | 产出 Markdown 报告 + Excel（数据来源可溯源） |
| `/da-compound` | `[文件提示]` | 从任务产出中提取可复用知识 |

**知识管理**

| 命令 | 用法 | 作用 |
|------|------|------|
| `/da-setup` | — | 冷启动引导：配置查数工具、初始化知识库 |
| `/da-ingest-table` | `[DDL 或描述]` | 录入表元信息 |
| `/da-ingest-sql` | `[SQL 或文件]` | 录入 SQL 模板 |
| `/da-ingest-case` | `[报告或文件]` | 录入分析案例和框架 |
| `/da-ingest-domain` | `[规则或描述]` | 录入业务领域知识 |
| `/da-knowledge-history` | `[文件路径]` | 查看知识库 Git 历史和差异 |

**实验工具**

| 命令 | 用法 | 作用 |
|------|------|------|
| `/da-split` | `[分组要求]` | 样本分组打平（随机/分层/PSM）+ 均衡性检验 |

## 典型流程

**单次查数**

```bash
/da-sql "查昨天各城市的 DAU"
```

**周报**

```bash
/da-analyze "本周周报"
/da-sql
# 下载数据，CSV 放入 {task_dir}/data/
/da-process
/da-report
```

**专题分析**

```bash
/da-ideate "想分析一下用户情况"
/da-analyze "新功能上线效果分析"
/da-sql
/da-validate
# 下载数据，CSV 放入 {task_dir}/data/
/da-process
/da-report
/da-compound
```

**实验分组**

```bash
/da-sql
# 下载样本数据，CSV 放入 {task_dir}/data/
/da-split "按城市和用户等级打平，5:5分组"
```

## 数据存储

用户数据存放在当前工作目录：

```
{project_root}/
├── .da-knowledge/          # 知识库（表、SQL 模板、指标、案例、业务规则）
├── .da-config.yaml         # 查数工具配置
└── outputs/                # 任务产出（按类型和日期组织）
    └── .active-task        # 当前活跃任务指针
```

每个任务是独立目录：

```
outputs/adhoc/2026-05-24-dau-trend/
├── task.yaml
├── README.md
├── analysis-plan.md
├── sql/draft/
├── sql/final/
├── data/
├── scripts/
├── figures/
├── processed/
└── report/
```

## 工作原理

- **Skill 是导演，Agent 是演员**：Skill 负责流程编排、用户交互、文件操作和知识库检索；Agent 负责专业领域的思考工作（SQL 编写、验证方案设计、Python 脚本生成、报告撰写）。
- **知识优先**：写 SQL 之前，Agent 会自动检索相关表元信息、SQL 模板、指标口径和 JOIN 验证记录。
- **数据可溯源**：报告中的每个数据点必须标注来源文件，禁止编造数据。
- **脚本可独立运行**：生成的 Python 脚本遵循 **D8 原则**，包含完整 import 和清晰注释，不依赖插件环境即可运行。

## 许可证

MIT
