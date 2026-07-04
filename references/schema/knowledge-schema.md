# 知识库 Schema

本文档定义 data-analysis 插件的知识库目录结构、index.yaml 契约、读取方法。所有 Agent 在检索知识库时必须遵循此契约。

## 1. 目录结构

```
{project_root}/.da-knowledge/
├── index.yaml              # 知识索引（核心入口，由 toolkit 自动维护）
├── inbox/                  # 暂存区（原始材料放入此处）
│   ├── tables/             # 待录入的表描述文件
│   ├── sql/                # 待录入的 SQL 文件
│   ├── cases/              # 待录入的分析报告/案例
│   └── .archived/          # 已处理归档的原始文件
├── tables/                 # 表元信息 (*.md)
├── sql-patterns/           # SQL 模板 (*.sql)
├── join-patterns/          # JOIN 关联模式 (*.md) — 记录表间关联验证结果
├── metrics/                # 指标口径 (*.md)
├── analysis-templates/     # 分析框架 (*.md)
├── cases/                  # 分析案例 (*.md)
├── anti-patterns/          # 错题本 (*.md)
├── domain-knowledge/       # 领域知识 (*.md，每个主题独立文件)
└── scripts/
    └── da-knowledge-toolkit.py   # 知识库确定性操作脚本
```

## 2. index.yaml Schema

```yaml
# Data Analysis Knowledge Base Index
# 由 da-knowledge-toolkit 维护，请勿手动编辑

# === tables 条目 ===
tables:
  - file: {filename}              # 文件名（如 dwd_user_active_di.md）
    table: {表名}                  # 表名（如 dwd_user_active_di）
    database: {库名}               # 库名（如 dw）
    description: {一句话描述}
    tags: [<tag1>, <tag2>, ...]    # 业务标签，3-6 个
    key_fields: [<核心字段名>]      # 最关键的几个字段
    partition: {分区字段和说明}      # 如 "dt（日期分区）"
    related_tables: [<关联表名>]    # 常一起使用的表
    last_verified: {YYYY-MM-DD}    # 上次验证时间
    version: {N}                   # 版本号

# === sql-patterns 条目 ===
sql-patterns:
  - file: {filename}              # 文件名（如 user-cohort.sql）
    name: {模板名}                 # 模板名称（如 user-cohort）
    description: {一句话描述}
    tags: [<tag1>, <tag2>, ...]
    depends_on: [<涉及的表名>]     # 该 SQL 依赖的表
    params: [<参数列表>]           # 如 [start_date, end_date]
    output_fields: [<产出字段>]    # SQL 产出的主要字段
    level: {L1|L2|L3|L4}          # 提取层级
    has_interpretation: {true|false}  # 是否包含 SQL 解读（带 JOIN 的推荐为 true）
    last_verified: {YYYY-MM-DD}
    version: {N}

# === join-patterns 条目 ===
join-patterns:
  - file: {filename}              # 文件名（如 dwd_user_active_di-join-dim_user_info.md）
    name: {关联名称}               # 唯一标识，如 dwd_user_active_di-join-dim_user_info
    left_table: {左表名}           # 如 dwd_user_active_di
    right_table: {右表名}          # 如 dim_user_info
    join_key: {关联字段}            # 如 user_id
    cardinality: {1:1|1:N|M:N}    # 关联 cardinality（经验值）
    verified: {true|false}        # 是否经过实际数据验证
    verification_method: {验证方法描述}  # 如 "COUNT 对比 + DISTINCT 消除"
    risks: [<风险描述>]            # 如 ["右表存在重复，需去重"]
    recommended_join_type: {JOIN类型}  # 如 "LEFT JOIN" / "INNER JOIN"
    note: {补充说明}
    last_verified: {YYYY-MM-DD}
    version: {N}

# === metrics 条目 ===
metrics:
  - file: {filename}              # 文件名（如 dau.md）
    metric: {指标英文标识}          # 如 dau
    name: {指标中文名}              # 如日活跃用户数
    description: {一句话业务定义}
    tags: [<tag1>, <tag2>, ...]
    granularity: {day|hour|event}  # 粒度
    dimensions: [<可拆分维度>]      # 如 [城市, 平台, 新老用户]
    related_tables: [<可能涉及的表>]
    cases: [<使用该指标的案例文件>]
    usage_records: [{"case": "案例名", "file": "案例文件.md", "note": "使用说明"}]  # 使用记录
    last_verified: {YYYY-MM-DD}
    version: {N}

# === analysis-templates 条目 ===
analysis-templates:
  - file: {filename}
    name: {模板名}
    description: {适用场景}
    type: {weekly|adhoc|experiment|launch}
    tags: [<tag1>, <tag2>, ...]
    typical_metrics: [<常用指标>]
    typical_dimensions: [<常用维度>]
    last_verified: {YYYY-MM-DD}
    version: {N}

# === cases 条目 ===
cases:
  - file: {filename}
    case: {案例标识}                # 案例标识（如 weekly-2024-w12）
    name: {案例名称}
    description: {一句话描述}
    type: {weekly|adhoc|experiment|launch|custom}
    tags: [<tag1>, <tag2>, ...]
    metrics_used: [<使用的指标>]     # 案例中使用的指标
    tables_used: [<涉及的表>]        # 案例中涉及的表
    related_task: {任务目录路径}     # 关联的分析任务
    key_findings: [<核心发现摘要>]   # 最多保留 3 条核心发现
    last_verified: {YYYY-MM-DD}
    version: {N}
    deprecated: {true|false}
    changelog_count: {N}

# === anti-patterns 条目 ===
anti-patterns:
  - file: {filename}
    pattern: {坑的描述}
    severity: {high|medium|low}
    tags: [<tag1>, <tag2>, ...]
    related_metrics: [<相关指标>]
    related_cases: [{"name": "案例名", "file": "案例文件.md"}, ...]  # 相关案例引用
    last_verified: {YYYY-MM-DD}
    version: {N}
    deprecated: {true|false}
    changelog_count: {N}

# === domain-knowledge 条目 ===
domain-knowledge:
  - file: {filename}              # 文件名（如 user-active-relations.md）
    name: {知识主题名}             # 如 "user-active-relations"
    description: {一句话描述}
    tags: [<tag1>, <tag2>, ...]
    category: {实体关联关系|分析直觉|业务规则}  # 分类标签，用于检索时快速筛选
    last_verified: {YYYY-MM-DD}
    version: {N}
    deprecated: {true|false}
    changelog_count: {N}
```

## 3. 知识库读取方法

### 3.1 三级漏斗检索

Agent 检索知识库时应遵循"索引 → 文件 → 内容"的三级漏斗：

1. **索引层**：读取 `index.yaml`，按类型筛选条目
   - 快速了解知识库有哪些类型的知识、各有多少条
   - 通过 `tags` 初步过滤相关条目

2. **文件层**：读取具体知识文件（*.md / *.sql）
   - 获取完整的知识内容
   - 了解字段定义、SQL 逻辑、分析框架等

3. **内容层**：在文件内搜索特定信息
   - 使用 grep 在知识库目录内搜索关键词
   - 适用于查找特定表名、指标名、方法名

### 3.2 各 Agent 读取策略

| Agent | 检索目标 | 读取方式 |
|-------|----------|----------|
| **da-analyze Skill** | analysis-templates/ + metrics/ + tables/ + domain-knowledge/ + anti-patterns/ | 索引层筛选 → 文件层读取 |
| | domain-knowledge/ | **索引层筛选 tags/category → 读取全部匹配文件的完整内容**（条目数量通常 <20，可全量加载） |
| | anti-patterns/ | **grep 关键词检索**（按分析场景搜索相关坑） |
| **da-sql-writer** | tables/ + sql-patterns/ + join-patterns/ + metrics/ | 索引层筛选 → 文件层读取 |
| **da-sql-validator** | metrics/ + join-patterns/ | 索引层筛选 → 文件层读取 |
| | anti-patterns/ | **grep 关键词检索** |
| **da-knowledge-indexer** | 全库 | 读取全库做去重检测 |

### 3.3 版本管理规则

- 每个知识条目必须有 `version` 字段（新建 = 1）
- `last_verified` 记录上次验证时间，建议定期回顾更新
- `deprecated: true` 标记废弃条目（保留但不再推荐使用），index 条目同步维护
- `changelog` 记录变更历史（由 toolkit 自动维护），index 中以 `changelog_count` 反映变更次数
- Git 版本控制：`.da-knowledge/.git/` 自动维护，每次写入自动 commit

## 4. 知识录入流程

```
用户提供原始材料
       ↓
放入 inbox/ 对应子目录（tables/ / sql/ / cases/）
       ↓
Skill 调度 da-knowledge-indexer Agent 解析
       ↓
Agent 调用 da-knowledge-toolkit.py：
  1. check-inbox — 检查 inbox/ 中是否已有同名/同 key 的待处理文件（Agent 自行检查文件名）
  2. check-duplicate — 检查 index 中是否已存在（只扫描已入库条目）
  3. render-template — 渲染标准模板
  4. Skill 使用 AskUserQuestion — 展示解析结果，获取用户确认
  5. write-entry — 写入知识文件 + 更新 index.yaml + git commit
       ↓
原始文件归档到 inbox/.archived/
```

## 5. SQL-Patterns 分层策略（L1-L4）

| 层级 | 粒度 | 示例 | 提取策略 |
|------|------|------|----------|
| L1 原子操作 | 单表筛选/聚合 | `WHERE dt >= '${start}'` | 不单独沉淀，作为 L2/L3 组成部分 |
| L2 子查询 | 可复用的 CTE | 用户分群 CTE、日期维度表 | 识别独立 CTE 块，判断是否跨查询复用 |
| L3 计算模式 | 标准分析结构 | 留存矩阵、漏斗转化、同期群 | **优先提取**：跨任务复用价值最高 |
| L4 完整查询 | 面向业务的完整 SQL | 周报 DAU 查询、实验效果查询 | 只在非常通用场景沉淀 |

### SQL 解读（Interpretation）

带 JOIN 的 SQL（尤其是 L3/L4）推荐包含 `## SQL 解读` section，帮助使用者理解：
- 这个 SQL 解决了什么问题
- JOIN 关系是什么、为什么这样 JOIN
- 潜在风险和注意事项
- 适用场景和变体建议

这降低了"复制粘贴但不理解"的风险，提升知识复用质量。

## 6. Join-Patterns 设计

### 6.1 目的

记录表间关联的验证结果和经验，供 SQL 编写和验证时参考：
- 避免重复验证同一对表的 JOIN 关系
- 将验证经验沉淀为可复用知识
- 指导 SQL 编写时选择正确的 JOIN 类型和去重策略

### 6.2 生成时机

- **首次**：`da-sql-validator` 验证某对表的 JOIN 时，生成 join-pattern
- **更新**：后续验证同一对表时，更新验证结果和备注
- **手动**：`da-ingest-table` 录入表时，若用户已知关联关系，可手动录入

### 6.3 文件命名规范

```
{left_table}-join-{right_table}.md
```

左表按字母序排在前面，确保唯一性。例如：
- `dwd_user_active_di-join-dim_user_info.md`
- `dwd_order_di-join-dim_product.md`

## 7. 脚本接口

知识库操作通过 `da-knowledge-toolkit.py` 完成：

```bash
python3 {project_root}/.da-knowledge/scripts/da-knowledge-toolkit.py \
  --base {project_root}/.da-knowledge \
  <command> [options]
```

支持的命令：
- `init` — 初始化目录结构和 index.yaml
- `check-duplicate` — 去重检测
- `render-template` — 模板渲染
- `write-entry` — 写入条目
- `update-entry` — 更新条目
- `list` / `show` — 查询
- `git-commit` — 手动提交
