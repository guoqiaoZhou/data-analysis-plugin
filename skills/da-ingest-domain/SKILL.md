---
name: da-ingest-domain
description: '录入业务领域知识到知识库。通过对话收集业务规则、关联关系、分析直觉，写入 domain-knowledge/ 下的独立文件。支持直接粘贴或对话式引导。'
argument-hint: "[留空进入对话模式，或粘贴业务规则描述]"
user-invocable: true
---

# 领域知识录入

将业务上的隐性规则、关联关系、分析直觉录入到 `{project_root}/.da-knowledge/domain-knowledge/`。

领域知识的特点是**难以结构化**——它不像表或指标那样有明确的字段和格式，而是业务上的"经验法则"。采用**独立文件**方式，每个主题一个文件（`domain-knowledge/{name}.md`），便于独立检索和版本管理。

**关键原则**：Skill 负责对话收集和用户确认，indexer 负责整理格式、渲染模板和执行写入。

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

`<ingest_input>` 非空 → 将内容作为待处理的领域知识，跳到 Phase 2。

**路径 B：对话式引导**

`<ingest_input>` 为空 → 进入对话模式：

使用 AskUserQuestion：

```
question: "你想录入哪类领域知识？"
options:
- label: "实体关联关系"
  description: "如：DAU 波动时应关注哪些指标、GMV 的拆解方式"
- label: "分析直觉/经验"
  description: "如：什么情况下容易踩坑、下探的优先级顺序"
- label: "业务规则"
  description: "如：节假日处理规则、新用户定义变更历史"
- label: "粘贴已有内容"
  description: "直接粘贴一段整理好的领域知识"
```

根据用户选择，继续追问具体内容。

### Phase 1: 知识库前置检查

确保以下存在，不存在则提示运行 /da-setup：
- `{project_root}/.da-knowledge/domain-knowledge/` 目录
- `{project_root}/.da-knowledge/scripts/da-knowledge-toolkit.py`
- `{project_root}/.da-knowledge/index.yaml`

### Phase 2: 收集内容（Skill 执行）

**Skill 通过对话收集领域知识，不调度 Agent**。

根据 Phase 0 的选择，针对性提问：

**实体关联关系**：
- "当 {指标 A} 波动时，你通常会关注哪些指标？"
- "这些指标之间的关联顺序是什么？"
- "有没有特定的阈值或规则？（如下降超过 X% 时才关注 Y）"

**分析直觉/经验**：
- "在什么场景下容易得出错误的分析结论？"
- "下探分析时的优先级顺序是什么？"
- "有没有'一看就知道有问题'的信号？"

**业务规则**：
- "这个规则的具体内容是什么？"
- "适用的时间范围或场景？"
- "有没有例外情况？"

收集到的内容整理为结构化数据：

```json
{
  "name": "{主题名的英文 slug，如 'user-active-relations'}",
  "description": "{主题的一句话描述}",
  "tags": ["从 category 和内容推断的 3-6 个标签"],
  "rules": ["如果是业务规则，将内容拆分为规则列表"],
  "intuitions": ["如果是分析直觉，将内容拆分为直觉列表"],
  "category": "{实体关联关系|分析直觉|业务规则}",
  "source": "{用户名称或来源}"
}
```

> **字段映射**：
> - `name`：使用主题名的英文 slug（小写，空格/中文转连字符），作为文件名
> - `description`：主题的一句话概括
> - `tags`：根据 category 和内容推断 3-6 个标签
> - `rules` / `intuitions`：根据 category 选择填充。业务规则 → rules；分析直觉/关联关系 → intuitions
> - `category` 和 `source` 保留在数据中但不写入模板（用于追溯）

### Phase 3: 调度 da-knowledge-indexer Agent（整理格式）

将收集到的结构化数据传给 indexer：

```
<action>ingest-domain</action>
<structured_data>
{
  "name": "user-active-relations",
  "description": "用户活跃波动时的关联指标检查顺序",
  "tags": ["用户活跃", "DAU", "关联分析", "排查顺序"],
  "rules": [],
  "intuitions": [
    "DAU 波动 → 优先检查：新增用户量、回流用户量、沉默唤醒量",
    "DAU 下降 → 下探维度：城市层级、平台、版本号"
  ],
  "category": "实体关联关系",
  "source": "业务方"
}
</structured_data>
<knowledge_base_path>{project_root}/.da-knowledge/</knowledge_base_path>
```

**indexer 职责**：
1. 按 `ingest-domain / domain-knowledge` schema 校验数据完整性
2. 调用脚本 `check-duplicate` 检测是否已存在同名条目
3. 调用脚本 `render-template` 生成标准模板
4. **返回渲染结果预览给 Skill**（不 AskUserQuestion）

### Phase 4: Skill 确认

Skill 展示 indexer 返回的渲染结果：

```
📋 领域知识录入预览

  文件：domain-knowledge/user-active-relations.md
  名称：user-active-relations
  描述：用户活跃波动时的关联指标检查顺序
  
  内容预览：
  ---
  name: user-active-relations
  description: 用户活跃波动时的关联指标检查顺序
  tags: ["用户活跃", "DAU", "关联分析", "排查顺序"]
  ...
  ---

  ## 业务规则
  - 待补充

  ## 分析直觉
  - DAU 波动 → 优先检查：新增用户量、回流用户量、沉默唤醒量
  - DAU 下降 → 下探维度：城市层级、平台、版本号
```

使用 AskUserQuestion：
question: "录入预览是否合适？"
options:
- label: "确认录入"
  description: "写入到 domain-knowledge/ 目录"
- label: "修改内容"
  description: "我来补充或修正"
- label: "取消"
  description: "不录入本次内容"

### Phase 5: 写入执行（Skill 执行）

用户确认后，**再次调用 indexer 执行写入**：

```
<action>ingest-domain</action>
<structured_data>
{Phase 3 相同的完整 JSON 数据}
</structured_data>
<knowledge_base_path>{project_root}/.da-knowledge/</knowledge_base_path>
<confirmed>true</confirmed>
```

> **校验失败时的处理**：如果 Agent 返回 `valid=false`（如 required 字段缺失），展示 missing 列表给用户，引导补充。补充后重新调用 indexer。如果某些 optional 字段确实无法提供，可在 structured_data 中传入 `"__allow_empty": true`。

indexer 调用 `write-entry` 完成写入，返回 JSON：
```json
{
  "action": "created|updated",
  "file": "domain-knowledge/user-active-relations.md",
  "version": 1,
  "commit": "abc1234"
}
```

**展示格式**：

```
✓ 领域知识已录入

  文件：domain-knowledge/user-active-relations.md
  名称：user-active-relations
  描述：用户活跃波动时的关联指标检查顺序
  版本：v1
  commit: {hash}
```

### Phase 6: 引导继续录入

使用 AskUserQuestion：

```
question: "还有其他领域知识要录入吗？"
options:
- label: "继续录入"
  description: "追加更多业务规则或分析直觉"
- label: "查看全文"
  description: "查看当前 domain-knowledge 目录的完整内容"
- label: "完成"
  description: "结束本次录入"
```

选择"继续录入" → 回到 Phase 0（对话模式）
选择"查看全文" → 调用 toolkit `show` 命令展示内容，然后回到 AskUserQuestion
选择"完成" → 结束

## 冷启动处理

如果知识库未初始化（`.da-knowledge/` 不存在）：

```
知识库未初始化。请先运行 /da-setup 完成初始化，再录入领域知识。
```

如果 domain-knowledge 目录为空但知识库已初始化：
- 自动创建文件和 index.yaml 条目（Phase 1）
- 不阻塞流程
