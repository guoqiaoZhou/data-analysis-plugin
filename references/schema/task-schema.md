# 任务 Schema

本文档定义 data-analysis 插件的任务目录结构、task.yaml 契约、多任务管理规则。所有 Skill 和 Agent 在操作任务时必须遵循此契约。

## 1. 目录结构

```
{task_dir}/
├── task.yaml              # 任务元信息（契约核心）
├── README.md              # 任务自描述（创建时自动生成）
├── analysis-plan.md       # 分析方案（da-analyze 产出）
├── sql/
│   ├── draft/             # 初版 SQL（da-sql 产出）
│   └── final/             # 验证通过的 SQL + download-manifest.yaml（da-validate 产出）
├── data/                  # 下载的原始数据（手动放入）
├── scripts/               # Python 脚本（da-process / da-report / da-split 产出）
├── figures/               # 图表（da-process 产出）
├── processed/             # 加工后数据（da-process / da-split 产出）
└── report/                # 报告（da-report 产出）
    ├── report.md
    ├── report.xlsx
    ├── data-provenance.md      # 数据溯源与真实性验证报告
    ├── challenge-report.md     # 报告批判性审查结果（da-challenger 产出）
    └── validate-report.md      # SQL 验证报告
```

## 2. task.yaml Schema

```yaml
name: <任务中文名>
slug: <kebab-case 标识>
type: <weekly|adhoc|exp-analysis|exp-design|query>
created: <YYYY-MM-DD>
status: <active|archived|completed>
archived_at: <YYYY-MM-DD>                    # 归档时间（status=archived 时必填）
series: <系列标识，weekly 场景用于关联多期>  # 可选
previous: <上期任务目录相对路径>              # 可选
depends_on: [<依赖任务目录相对路径>]           # 可选
depended_by: [<被依赖任务目录相对路径>]        # 可选，反向链接
tags: [<tag1>, <tag2>]
phases:
  analyze:           # da-analyze
    - run: 1
      status: <completed|failed|pending>
      outputs:
        - analysis-plan.md
        - README.md
      note: <可选备注>
  sql:               # da-sql
    - run: 1
      status: completed
      outputs:
        - sql/draft/query-01-xxx.sql
  validate:          # da-validate
    - run: 1
      status: completed
      outputs:
        - sql/final/query-01-xxx.sql
        - sql/final/download-manifest.yaml
        - report/validate-report.md
  process:           # da-process
    - run: 1
      status: completed
      outputs:
        - scripts/process_xxx.py    # script_type: processing
        - figures/xxx.png
        - processed/xxx.csv
  report:            # da-report
    - run: 1
      status: completed
      outputs:
        - report/report.md
        - report/report.xlsx
        - report/data-provenance.md
        - report/challenge-report.md  # 可选，仅当运行挑战检查时生成
        - scripts/generate_excel.py  # script_type: report-generation
      note: <数据验证结果摘要；若运行挑战检查，包含挑战结果摘要>
  challenge:         # da-challenger（嵌入在 da-report 中运行）
    - run: 1
      status: completed
      outputs:
        - report/challenge-report.md
      note: "发现 {N} 项问题（critical/major/minor/note），用户选择返工/接受/调查"
  split:             # da-split
    - run: 1
      status: completed
      outputs:
        - scripts/split_groups.py    # script_type: experiment-split
        - processed/group_assignment.csv
        - processed/balance_check.md
      note: "方法: stratified, 种子: 42, 均衡性: pass"
  compound:          # da-compound（知识沉淀）
    - run: 1
      status: completed
      outputs:
        - sql-patterns/xxx.sql
        - metrics/xxx.md
        - anti-patterns/xxx.md
      note: "从本任务提取 N 条知识录入知识库"
```

## 3. 多任务管理规则

### 3.1 任务生命周期

| 状态 | 含义 | 转换条件 |
|------|------|----------|
| `active` | 当前正在进行的任务 | 创建时默认状态 |
| `archived` | 已归档，不再活跃但保留产出 | 用户选择"开始新任务"时自动归档 |
| `completed` | 已完成，知识已沉淀到知识库 | /da-compound 成功后标记 |

### 3.2 活跃任务指针

- 位置：`{project_root}/outputs/.active-task`
- 内容：相对路径，如 `adhoc/2026-05-24-dau-trend`
- 维护者：`da-task-toolkit.py` 自动维护
- 规则：
  - 创建新任务时自动写入
  - 任务归档时自动清空
  - 指针失效时（目标 task.yaml 不存在或 status != active）自动清理

### 3.3 多任务切换规则

- **同时只能有 1 个活跃任务**（由指针机制保证）
- 创建新任务时，旧任务自动将 status 改为 `archived`
- 用户可以在多个已归档/已完成的任务间切换回顾
- 任务间可以通过 `depends_on` / `depended_by` 建立依赖关系（如实验分析任务依赖实验分组任务）

### 3.4 任务命名规范

- **目录名**：`{date}-{slug}`，如 `2026-05-24-dau-trend`
- **slug 规则**：
  - kebab-case（短横线连接）
  - 2-4 个关键词
  - 英文优先，中文内容使用 hash 或拼音化简
- **task.yaml 中的 `name`**：中文任务名，简洁明了，20 字以内
- **示例**：
  - 目录：`2026-05-24-dau-trend`
  - name：`DAU趋势分析`
  - slug：`dau-trend`

## 4. 脚本类型标注

产出到 `scripts/` 的 Python 脚本应在文件头部标注 `script_type`，便于后续识别和管理：

```python
# script_type: processing
# 说明：数据加工脚本（da-process 产出）

# script_type: report-generation
# 说明：报告生成脚本（da-report 产出）

# script_type: experiment-split
# 说明：实验分组脚本（da-split 产出）
```

## 5. download-manifest.yaml Schema

```yaml
queries:
  - id: query-{NN}
    file: {final 中的文件名}
    description: "{从 SQL 头部注释提取}"
    expected_output:
      filename_hint: "{query-NN-slug}.csv"
      key_columns: [{从 SELECT 字段提取核心列}]
      expected_rows: "{从边界验证的 date_count × 维度数估算}"
      format: csv
```

## 6. 任务发现方法

参见 `{project_root}/.references/procedure/task-discovery.md`
