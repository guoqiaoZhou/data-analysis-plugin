---
name: da-ideate
description: '需求澄清：在执行分析、写 SQL 或加工数据之前，通过对话确保需求清晰。结合知识库中的表、指标和历史分析框架，帮助用户把模糊想法变成可执行的需求。不产出文件，只引导明确需求并建议下一步。'
argument-hint: "[模糊的需求描述，如"看看用户情况"或"分析一下效果"]"
user-invocable: true
---

# 需求澄清

在动手之前，先把需求搞清楚。结合知识库中已有的业务知识，通过 3-5 个问题将模糊的"想法"变成可执行的"需求描述"。

**核心原则**：
- 不产出任何文件，不调度任何 Agent，不自动开始工作
- 唯一的产出是一段清晰的需求描述 + 下一步建议
- 利用知识库让问题选项更具体、更贴近业务实际

## 平台交互规则

提问时优先使用平台阻塞式工具（Claude Code: `AskUserQuestion`, Codex: `request_user_input`, Gemini: `ask_user`）。若工具不可用或调用报错，回退到 chat 中展示编号选项并等待用户回复。不因工具不可用跳过问题。

## 输入

<raw_idea> #$ARGUMENTS </raw_idea>

## 执行流程

### 项目根目录发现

参见 `{project_root}/.references/procedure/project-root-discovery.md`

### Phase 0: 加载业务上下文

读取 `{project_root}/.da-knowledge/index.yaml`（如果存在）：

- 提取所有 `tables` 条目的 table + description → 了解有哪些可用数据
- 提取所有 `metrics` 条目的 metric + name + description → 了解有哪些已定义指标
- 提取所有 `analysis-templates` 条目的 name + description + type → 了解有哪些历史分析框架

将这些信息缓存为"业务词汇表"，在后续提问中用于：
- 将通用选项替换为业务具体选项（如"看指标"→"看 DAU / 留存率 / 转化率"）
- 发现用户描述中隐含的表名或指标名
- 推荐与用户需求匹配的历史分析框架

**如果 `{project_root}/.da-knowledge/index.yaml` 不存在或为空**：使用通用选项，不阻塞流程。在 Phase 3 中提示"知识库为空，建议先 /da-setup 初始化"。

### Phase 1: 判断是否需要澄清

读取 `<raw_idea>`，结合 Phase 0 的业务上下文判断清晰度：

**已经清晰的需求**（满足以下至少 3 项）：
- 有明确的分析对象（能对应到知识库中的表或业务领域）
- 有明确的目标（看趋势/找原因/评估效果/做预测）
- 有时间范围或可推断的时间范围
- 有至少一个具体指标（能对应到知识库中的 metrics）或维度

若已清晰 → 跳到 Phase 3，直接建议下一步。

**需要澄清的需求**：
- 对象不明确（"看看数据"、"分析一下"）
- 目标不明确（"看看情况"、"了解一下"）
- 无法推断时间范围
- 无任何具体指标或维度

若需要澄清 → 进入 Phase 2。

### Phase 2: 逐步引导（一次一个问题）

每次只问一个问题。根据前一个回答决定下一个问题。

**选项设计原则**：
- 如果知识库中有相关信息 → 用具体的业务名词替换通用描述
- 如果知识库为空 → 用通用分类引导
- 每个选项的 description 用一句话说明"选了之后意味着什么"

#### Step 1: 分析对象

先检查 `<raw_idea>` 中是否提到了知识库中已有的表名或业务关键词。

**知识库有匹配**（如用户说"用户"，index 中有 dwd_user_active_di）：

question: "你提到了"{关键词}"，具体想看哪方面？"
options:（从知识库匹配结果生成，最多 4 个）
- label: "{table_description_1}"
  description: "涉及表：{table_name_1}"
- label: "{table_description_2}"
  description: "涉及表：{table_name_2}"
- ...

**知识库无匹配**：

question: "你想分析什么？"
options:
- label: "某个功能/产品"
  description: "如：搜索、推荐、某次活动"
- label: "某类用户"
  description: "如：新用户、流失用户"
- label: "某个指标"
  description: "如：DAU 变化、转化率波动"
- label: "某次实验"
  description: "如：AB 实验效果"

#### Step 2: 分析目标

question: "你想回答什么问题？"
options:
- label: "看现状和趋势"
  description: "了解当前水平和变化方向"
- label: "找变化原因"
  description: "某个指标变了，想知道为什么"
- label: "评估效果"
  description: "某个动作做了，想看有没有效果"
- label: "做对比"
  description: "不同人群/渠道/时段的差异"

#### Step 3: 核心指标

**知识库有 metrics**：

question: "你最关注哪个指标？"
options:（从知识库 metrics 中匹配，最多 3 个 + 1 个自定义）
- label: "{metric_name_1}"
  description: "{metric_description_1}"
- label: "{metric_name_2}"
  description: "{metric_description_2}"
- label: "{metric_name_3}"
  description: "{metric_description_3}"
（如果匹配不到足够多的 metrics，填充通用选项如"我来描述"）

**知识库无 metrics**：

question: "你关注什么指标？请描述"
（纯文本输入，不用选项）

#### Step 4: 时间范围和维度（可选）

若前面的回答已足够具体（分析对象 + 目标 + 指标都明确）→ 跳过此步。

question: "分析的时间范围？"
options:
- label: "最近一周"
- label: "最近一个月"
- label: "特定时间段"
  description: "我来指定"

#### Step 5: 历史框架推荐（可选）

若知识库中有匹配的 analysis-templates：

question: "发现一个相似的历史分析框架："{template_name}"（{template_description}）。要参考它吗？"
options:
- label: "参考这个框架"
  description: "在此基础上调整"
- label: "不需要"
  description: "这次分析方向不同"

**退出条件**：收集到以下信息中的至少 3 项：
- 分析对象
- 分析目标/核心问题
- 核心指标
- 时间范围

### Phase 3: 输出清晰需求 + 建议下一步

将收集到的信息整理为结构化的需求描述。

```
✓ 需求已明确

  分析对象：{对象}
  核心问题：{一句话}
  核心指标：{指标1、指标2}（{是否有知识库口径支撑}）
  时间范围：{start ~ end}
  关注维度：{维度1、维度2}
  参考框架：{template_name}（来自知识库）/ 无

  建议下一步：
```

**路由建议**（基于需求特征选择最匹配的 1-2 个）：

| 需求特征 | 推荐 | 命令示例 |
|----------|------|---------|
| 需要方法论、多指标多维度 | `/da-analyze` | `/da-analyze "{一句话需求}"` |
| 只需查一两个指标 | `/da-sql` | `/da-sql "{一句话需求}"` |
| 需要实验分组 | `/da-split` | `/da-split "{分组要求}"` |
| 已有数据需要加工 | `/da-process` | `/da-process` |

展示推荐时附带完整的命令示例，用户可以直接复制执行。

**知识库状态提示**（如有缺口）：

```
  💡 知识库提示：
  - 你提到的指标 "{metric}" 尚未在知识库中定义，SQL 编写时可能需要人工确认口径
  - 建议后续通过 /da-compound 沉淀本次分析的指标定义
```

## 禁止事项

- 不产出任何文件（不写 analysis-plan.md、不写 SQL、不创建 task）
- 不调度任何 Agent
- 不修改 task.yaml 或 .active-task
- 不在用户确认前自动跳转到下游 Skill
- 不替用户做分析决策——只帮助澄清需求，决策权在用户
