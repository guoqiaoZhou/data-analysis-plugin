# Agent 开发指引

> 本文档面向插件开发者，解释 data-analysis 插件的架构设计哲学、Agent 职责边界和开发约定。
> 如果你只想使用插件，请参阅 `README.md`。

---

## 设计哲学

### 1. Skill 是导演，Agent 是演员

| 角色 | 职责 | 为什么 |
|------|------|--------|
| **Skill**（mainAgent）| 流程编排、用户交互、文件操作、知识库检索、错误处理 | 需要持久上下文、多轮对话、复杂状态管理 |
| **Agent**（subAgent）| 专业领域的"思考"工作：SQL 编写、验证方案设计、Python 脚本生成、报告撰写 | 隔离专业领域的复杂推理，降低主 Agent 上下文压力 |

**关键洞察**：不要把"流程控制"交给 subAgent。Claude Code 的 subAgent 没有持久上下文、不能调用 Skill、不能 AskUserQuestion。需要这些能力的职责必须由 Skill 直接执行。

### 2. Agent 不是越多越好

我们经历过"每个功能配一个 Agent"的阶段（da-analyst、da-experiment-splitter），后来发现：

- **分析方案制定**需要大量知识检索 + 多轮用户对话 → 由 Skill 直接执行更高效
- **实验分组**需要逐步确认分组需求 + 换种子重试 → 由 Skill 直接执行更灵活

最终保留下来的 Agent 都符合一个标准：**上下文相对较小、职责单一、不需要与用户直接交互**。

### 3. 确定性操作脚本化

Agent 不应该直接操作文件系统（写入知识库、创建任务目录等）。所有确定性操作都有专门的 Python 脚本：

- `da-knowledge-toolkit.py` — 知识库 CRUD、模板渲染、去重检测、index.yaml 更新、Git commit
- `da-task-toolkit.py` — 项目根目录发现、任务创建/发现/归档、README 生成

Agent 只做"语义"工作（解析、设计、生成），脚本做"确定性"工作（写入、更新、校验）。

### 4. 上下文隔离与"返回而非写入"

大部分 Agent（writer/validator/profiler）**不直接写入文件**，而是将内容返回给 Skill，由 Skill 决定何时写入。这带来两个好处：

1. **Skill 可以做 double-check**：验证 Agent 返回的内容格式是否正确
2. **Skill 可以拼接上下文**：将 Agent 返回的 SQL 与分析计划关联，生成带注释的文件头

例外：`da-processor` 和 `da-reporter` 在调试/产出阶段需要写入文件（因为中间产物多，往返成本高）。

### 5. 知识驱动，越用越聪明

插件的核心竞争力不是"生成 SQL 的能力"，而是**基于积累的知识生成更准确的 SQL**。

- 知识库检索由 Agent 自动完成，Skill 不干预检索细节
- 三级漏斗检索（index → frontmatter → full content）确保知识库增长后不会拖垮上下文
- 每次分析任务完成后，`da-compound` 提取可复用知识，形成复利

---

## Agent 职责边界

| Agent | 可写文件 | 知识库检索 | 保留理由 |
|-------|----------|-----------|----------|
| `da-sql-writer` | ❌ 不写（返回 SQL） | ✅ 自由检索 tables/sql-patterns/join-patterns/metrics | 检索+编写耦合度高，降低 mainAgent 上下文 |
| `da-sql-validator` | ❌ 不写（返回验证方案） | ✅ 检索 metrics + join-patterns + anti-patterns | 验证方案生成器，mainAgent 按方案执行并记录 |
| `da-knowledge-indexer` | ⚠️ **调用脚本写入**（解析 → 脚本 check-duplicate → 脚本 render-template → 调用方确认后 → 脚本 write-entry） | ✅ 读取全库做去重 | 知识库写入的唯一技术对接方，Agent 不直接操作文件 |
| `da-table-profiler` | ❌ 不写（返回探查计划） | ❌ 不检索 | 单表数据特征摸排，multi-turn 与 Skill 协作 |
| `da-processor` | ✅ 写 scripts/figures/processed（自调试至正确后返回） | ❌ 不检索 | 脚本生成+自调试，隔离过程数据污染 |
| `da-reporter` | ✅ 写 report/ + scripts/ | ❌ 不检索 | 隔离过程数据污染，与 mainAgent 形成 double check |
| `da-challenger` | ❌ 不写（返回结构化审查结论） | ❌ 不检索 | 对报告做批判性检查，只提有证据支持、值得返工的问题 |

**已移除的 Agent**（能力内化到 Skill）：
- `da-analyst` → `skills/da-analyze/` + `references/analysis-framework.md`
- `da-experiment-splitter` → `skills/da-split/` + `references/split-framework.md`

---

## 开发约定

### 命名规范

- 所有 Skill 和 Agent 使用 `da-` 前缀
- Skill 目录：`skills/da-<name>/SKILL.md`
- Agent 文件：`agents/da-<name>.agent.md`
- 共享引用文档：`references/schema/`（结构契约）和 `references/procedure/`（执行步骤）
- Skill 自有引用：`skills/da-<name>/references/`（Skill-specific 参考材料）

### 脚本调用约定

- 优先使用 `{project_root}/.scripts/da-task-toolkit.py`
- Fallback：`~/.da-plugins/data-analysis/scripts/da-task-toolkit.py`
- 脚本输出结构化 JSON，供 Agent 解析

### 生成的 Python 脚本

遵循 **D8 原则**（可独立运行）：
- 不依赖插件环境
- 包含所有必要的 import
- 输入/输出路径通过常量或 argparse 配置
- 注释清晰，可直接作为交付物

### Skill Phase 0 统一化

所有 Skill 的 Phase 0 遵循同一套任务发现逻辑：
1. 调用 `da-task-toolkit.py find-root` 定位项目根目录
2. 调用 `da-task-toolkit.py discover-task` 发现或创建当前任务
3. 统一引用 `.references/procedure/task-discovery.md` 和 `.references/schema/task-schema.md`

### 修改后的同步原则

修改 Agent/Skill 后，需要确认以下文件与实现一致：
- 该 Skill/Agent 自身文件中的接口描述
- `references/schema/` 中相关的 schema 定义
- `references/procedure/` 中相关的执行步骤

> **不需要同步 CONTRACTS.md**。接口契约以 Skill/Agent 自描述 + references/ 目录为准。废除总汇总式契约文档的原因是：维护成本远高于价值，且实践中难以保持同步。

---

## 架构速查

```
┌─────────────────────────────────────────────────────────────┐
│  User                                                        │
│  └── 通过自然语言与 Skill（mainAgent）交互                      │
└──────────────────────┬──────────────────────────────────────┘
                       │
         ┌─────────────┼─────────────┐
         │             │             │
    ┌────▼────┐  ┌────▼────┐  ┌────▼────┐
    │  Skill   │  │  Skill   │  │  Skill   │
    │da-analyze│  │ da-sql   │  │da-validate│ ...
    └────┬────┘  └────┬────┘  └────┬────┘
         │            │             │
         │      ┌─────▼─────┐       │
         │      │  Agent     │       │
         │      │da-sql-writer│     │
         │      └───────────┘       │
         │                          │
         │      ┌───────────┐       │
         └──────┤  Knowledge │◄──────┘
                │   Base     │
                └───────────┘
```

- **Skill** = 流程编排者 + 用户交互者 + 文件操作者
- **Agent** = 专业思考者（返回内容，通常不直接写入）
- **Knowledge Base** = 插件核心竞争力（让 Agent 基于积累工作）
- **Scripts** = 确定性操作工具（让 Agent 不直接碰文件系统）
