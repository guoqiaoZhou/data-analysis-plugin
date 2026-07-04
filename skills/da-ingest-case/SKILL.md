---
name: da-ingest-case
description: '录入分析案例到知识库。从分析报告中提取可复用的分析框架和指标定义，转为标准模板。支持扫描 inbox/cases/ 或直接粘贴内容。'
argument-hint: "[留空扫描 inbox，或直接粘贴分析报告内容]"
user-invocable: true
---

# 分析案例录入

将分析报告、竞品分析、行业报告等文档解析为可复用的分析框架模板和指标定义，录入到 `{project_root}/.da-knowledge/`。

**关键原则**：Skill 是"信息准备者"，负责在调度 indexer 前准备好完整的结构化信息。indexer 只做模板校验、渲染和执行写入，不会反向追问。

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

`<ingest_input>` 非空 → 将内容作为待处理的案例文本，跳到 Phase 2。

**路径 B：扫描 inbox**

`<ingest_input>` 为空 → 扫描 `{project_root}/.da-knowledge/inbox/cases/` 目录：

- **有文件** → 列出文件信息：
  ```
  在 inbox/cases/ 中发现以下文件：
  1. 搜索场景分析报告.md (15KB)
  2. Q1增长复盘.txt (8KB)
  3. 竞品留存对比.md (12KB)

  全部处理？
  ```

  使用 AskUserQuestion：
  - label: "全部处理"
  - label: "只处理部分"

- **无文件** → 使用 AskUserQuestion 引导：

  question: "inbox/cases/ 为空。你想怎么录入分析案例？"
  options:
  - label: "粘贴分析报告"
    description: "我来粘贴一份分析报告的内容"
  - label: "从任务产出中提取"
    description: "从 {project_root}/outputs/ 下已完成任务的报告中提取"
  - label: "描述分析框架"
    description: "我来口头描述一个分析框架"

  **若选"从任务产出中提取"**：
  - 扫描 `{project_root}/outputs/**/report/report.md` + `{project_root}/outputs/**/analysis-plan.md`
  - 过滤掉已在 analysis-templates/ 中沉淀过的（通过 `{project_root}/.da-knowledge/index.yaml` 比对）
  - 列出候选让用户选择

### Phase 1: 知识库前置检查

确保以下目录存在：
- `{project_root}/.da-knowledge/analysis-templates/`
- `{project_root}/.da-knowledge/metrics/`（案例中可能提取指标）
- `{project_root}/.da-knowledge/anti-patterns/`（案例中可能提取踩坑记录）
- `{project_root}/.da-knowledge/inbox/.archived/`
- `{project_root}/.da-knowledge/index.yaml`（空则初始化）
- `{project_root}/.da-knowledge/scripts/da-knowledge-toolkit.py`（不存在则提示运行 /da-setup）

### Phase 2: 内容预分析（Skill 执行）

**Skill 自行读取并分析输入内容，不调度 Agent**。识别可能的知识类型：

**分析框架信号**：
- 包含"分析维度"、"指标体系"、"分析思路"等结构性章节
- 有明确的分析对象和对比逻辑
- 有可泛化的分析结构

**指标定义信号**：
- 包含指标名 + 计算公式/口径描述
- 包含 SQL 查询中的聚合逻辑
- 包含指标的业务含义解释

**anti-pattern 信号**：
- 包含"踩坑"、"教训"、"错误归因"、"不应该"等关键词
- 描述了错误的分析方式及其后果
- 有明确的"正确做法"或"检测方法"

**domain-knowledge 信号**：
- 包含业务实体间的关联关系
- 包含下探维度或优先级顺序
- 包含难以结构化的隐性业务知识

展示预分析结果：

```
📋 预分析结果：

  输入文件：搜索场景分析报告.md (15KB)

  可提取的知识：
  1. [分析框架] 搜索场景分析框架
     - 维度：query 类型 × 城市 × 时段
     - 指标：搜索量、点击率、转化率、无结果率
  2. [指标定义] 搜索转化率
     - 口径：点击商品数/搜索请求数
  3. [指标定义] 无结果率
     - 口径：无结果搜索次数/总搜索次数
  4. [错题本] 忽略搜索无结果率的影响
     - 错误：只看转化率，忽略无结果率上升对用户体验的影响
     - severity: medium
  5. [领域知识] 搜索场景关联关系
     - 搜索量下降 → 优先检查：query 覆盖率、搜索结果质量、竞品动态

  将生成：1 个分析框架模板 + 2 个指标定义 + 1 个 anti-pattern（如有）+ 1 个 domain-knowledge section（如有）
```

使用 AskUserQuestion：
question: "预分析结果是否合理？"
options:
- label: "确认，继续提取"
- label: "调整范围"
  description: "我来指定只提取哪些"
- label: "不对，我补充说明"
  description: "预分析有误，我来补充上下文"

### Phase 3: 逐个类型引导确认并准备结构化数据

**核心原则**：每个知识类型独立处理，Skill 准备好完整结构化数据后再调度 indexer。

#### 3.1 分析框架（analysis-templates）

如果预分析识别到分析框架：

**Step A: Skill 展示提取的分析框架摘要**

```
📋 分析框架提取：

  名称：搜索场景分析框架
  类型：adhoc
  维度：query 类型 × 城市 × 时段
  指标：搜索量、点击率、转化率、无结果率
  报告结构：{从报告中提取的章节结构}
```

**Step B: 引导用户补充或确认**

使用 AskUserQuestion：
question: "分析框架提取是否正确？"
options:
- label: "确认"
  description: "框架正确，继续"
- label: "需要修改"
  description: "我来补充或修正"
- label: "跳过此项"
  description: "不录入这个框架"

**若选"需要修改"**：
- 追问具体修改内容
- 更新结构化数据
- 再次确认

**Step C: 组装 analysis-template 结构化数据**

```json
{
  "name": "搜索场景分析框架",
  "description": "搜索功能的综合分析框架，覆盖 query 质量、结果质量、用户转化",
  "type": "adhoc",
  "tags": ["搜索", "query", "转化率", "用户体验"],
  "typical_metrics": ["搜索量", "点击率", "转化率", "无结果率"],
  "typical_dimensions": ["query类型", "城市", "时段"],
  "core_questions": "搜索功能的健康度和优化方向",
  "report_structure": "1. 核心结论 2. 搜索量分析 3. 结果质量分析 4. 转化分析 5. 建议"
}
```

> **注意**：`description` 必填，不超过 100 字。

**Step D: 调度 indexer 写入**

传入完整结构化数据，indexer 校验 → 渲染 → 返回预览 → Skill 确认 → indexer 写入。

#### 3.2 指标定义（metrics）

对每个识别到的指标，重复上述流程：

**Step A: 展示指标摘要**
```
📋 指标提取：搜索转化率

  口径：点击商品数/搜索请求数
  涉及表：dwd_search_log, dwd_click_log
```

**Step B: 引导用户确认**
- 名称是否正确？
- 口径是否准确？
- 是否有其他维度可拆分？

**Step C: 组装 metric 结构化数据**
```json
{
  "metric": "search_conversion_rate",
  "name": "搜索转化率",
  "description": "搜索请求中有多少产生了商品点击",
  "tags": ["搜索", "转化率", "用户体验"],
  "granularity": "day",
  "dimensions": ["query类型", "城市", "时段"],
  "business_definition": "点击商品的去重搜索请求数 / 总搜索请求数",
  "calculation_logic": "COUNT(DISTINCT CASE WHEN click_cnt > 0 THEN search_id END) / COUNT(DISTINCT search_id)",
  "related_tables": ["dwd_search_log", "dwd_click_log"]
}
```

> **注意**：`tags` 为必填字段，需 3-6 个标签。

**Step D: 调度 indexer 写入**

#### 3.3 错题本（anti-patterns）

如果识别到踩坑记录：

**Step A: 展示 anti-pattern 摘要**
```
📋 踩坑记录提取：

  问题：忽略搜索无结果率的影响
  严重程度：medium
  错误表现：只看转化率，忽略无结果率上升
  正确做法：同时监控无结果率和转化率，综合评估搜索体验
```

**Step B: 引导用户确认**
- severity 是否准确？
- 检测方法是否明确？

**Step C: 组装 anti-pattern 结构化数据**
```json
{
  "pattern": "忽略搜索无结果率的影响",
  "severity": "medium",
  "tags": ["搜索", "无结果率", "用户体验"],
  "wrong_behavior": "分析搜索功能时只看转化率，忽略无结果率上升对用户体验的影响",
  "correct_behavior": "同时监控无结果率和转化率，当无结果率上升时优先优化搜索召回",
  "detection_method": "检查分析报告是否包含无结果率指标，或是否对高无结果率 query 做了归因"
}
```

**Step D: 调度 indexer 写入**

#### 3.4 领域知识（domain-knowledge）

如果识别到领域知识：

**Step A: 展示领域知识摘要**
```
📋 领域知识提取：

  主题：搜索场景关联关系
  内容：搜索量下降时的排查优先级
```

**Step B: 引导用户确认**
- 关联关系是否准确？
- 是否有遗漏的排查项？

**Step C: 组装 domain-knowledge 数据**
```json
{
  "name": "search-scenario-relations",
  "description": "搜索量下降时的排查优先级和关联指标",
  "tags": ["搜索", "排查顺序", "关联分析"],
  "intuitions": [
    "搜索量下降 → 优先检查：query 覆盖率、搜索结果质量、竞品动态"
  ],
  "category": "实体关联关系",
  "source": "搜索场景分析报告"
}
```

> **注意**：domain-knowledge 作为独立文件录入（`domain-knowledge/{name}.md`），使用 `ingest-domain` action。

**Step D: 调度 indexer 写入**

调用 indexer，`<action>ingest-domain</action>`。

### Phase 4: 调度 da-knowledge-indexer Agent

对每个已确认的知识条目，调度 indexer：

```
<action>{ingest-template|ingest-metric|ingest-anti-pattern|ingest-domain}</action>
<structured_data>
{Phase 3 准备好的完整 JSON 数据}
</structured_data>
<knowledge_base_path>{project_root}/.da-knowledge/</knowledge_base_path>
```

> **action 映射**：
> - analysis-template → `ingest-template`
> - metric → `ingest-metric`
> - anti-pattern → `ingest-anti-pattern`
> - domain-knowledge → `ingest-domain`

**indexer 职责**：
1. 模板校验（按 schema 检查 required/optional 字段）
2. 去重检测
3. 渲染模板
4. **返回渲染结果给 Skill**（不 AskUserQuestion）

**indexer 返回校验失败时**：
- Skill 收到 missing 列表
- 展示给用户，引导补充
- 补充后重新调度 indexer
- 如果用户确认某些 optional 字段确实无法提供，可在重新调用时传入 `"__allow_empty": true`

### Phase 5: 用户确认与写入

Skill 展示 indexer 返回的渲染结果，使用 AskUserQuestion 确认。

用户确认后，**再次调用 indexer**，保持 `<action>` 不变，增加 `<confirmed>true</confirmed>`：

```
<action>{同上}</action>
<structured_data>
{Phase 3 相同的完整 JSON 数据}
</structured_data>
<knowledge_base_path>{project_root}/.da-knowledge/</knowledge_base_path>
<confirmed>true</confirmed>
```

### Phase 6: 展示结果

```
✓ 分析案例录入完成

  新增：
  - analysis-templates/search-scenario-analysis.md — 搜索场景分析框架（v1，commit: abc1234）
  - metrics/search-conversion-rate.md — 搜索转化率（v1，commit: def5678）
  - metrics/no-result-rate.md — 无结果率（v1，commit: 9abc012）
  - anti-patterns/ignore-no-result-rate.md — 忽略无结果率的影响（v1，commit: xyz7890）
  - domain-knowledge/search-scenario-relations.md — 搜索场景关联关系（v1，commit: uvw1234）

  index.yaml 已更新（新增 4 条，更新 1 条）

  继续录入：
  1. /da-ingest-case — 继续录入更多案例
  2. /da-ingest-table — 录入缺失的表元信息
  3. 将文件放入 {project_root}/.da-knowledge/inbox/cases/ 后再次运行
```

**关联提示**：如果提取的指标涉及知识库中未录入的表：
```
  ⚠️ 以下指标涉及的表尚未在知识库中录入：
  - dwd_search_log（被 search-conversion-rate 引用）
  - dwd_click_log（被 search-conversion-rate 引用）

  建议运行 /da-ingest-table 录入这些表的元信息。
```

## 批量处理

inbox 中有多个文件时：
- 按文件逐个处理，每个文件独立做预分析 + 确认
- 单个文件可能产出多个知识条目（framework + metrics + anti-pattern）
- 最终汇总展示所有录入结果

## 与 /da-compound 的区别

| 维度 | /da-compound | /da-ingest-case |
|------|-------------|----------------|
| 输入 | 当前任务的产出（自动扫描） | 外部文档（手动提供） |
| 触发时机 | 任务完成后 | 任何时候 |
| 来源 | 自己的分析产出 | 别人的报告、行业报告、历史报告 |
| 提取范围 | SQL + 指标 + 框架 + 案例 | 主要是框架 + 指标 |
| 任务状态 | 会标记 task 为 completed | 不影响任务状态 |

## 去重与更新

- 脚本检测到 name 相同的分析框架 → 展示新旧对比摘要
- 指标 metric 相同 → 展示口径对比，让用户决定是否更新
- 更新时 version +1，changelog 记录来源
