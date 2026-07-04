## 任务发现

### 脚本定位

脚本本身遵循"就近查找"原则：

```bash
SCRIPT="./.scripts/da-task-toolkit.py"
if [ ! -f "$SCRIPT" ]; then
  SCRIPT="$HOME/.da-plugins/data-analysis/scripts/da-task-toolkit.py"
fi
```

### 执行脚本发现活跃任务

```bash
python3 "$SCRIPT" discover-task --project-root {project_root}
```

解析 JSON 输出，根据 `status` 字段处理：

**status = "single_active_task"**：
- 展示任务信息
- 使用 AskUserQuestion 让用户确认：
  - label: "继续这个任务"
  - label: "开始新任务"
- 若选"开始新任务"：
  - 将当前任务的 status 改为 `archived`
  - 清空 `{project_root}/outputs/.active-task`
  - 回到"0 个 active task"的流程

**status = "multiple_active_tasks"**：
- 使用 AskUserQuestion，每个 task 作为一个选项：
  - label: `{name}`
  - description: `{type} | 创建于 {created} | 最后 phase: {last_phase}`
- 如果选项超过 4 个，在 chat 中列出编号列表让用户选择

**status = "no_active_tasks"**：
- [Skill-specific behavior：自动创建 / 报错退出 / 引导选择历史任务]

**status = "created"**：
- 脚本已自动创建新任务，直接使用 `task` 字段

### 脚本执行失败的兜底方案

如果脚本无法执行（Python 环境缺失、脚本损坏等），按以下方式手动执行：

#### 步骤 1：定位 project_root

参见 `{project_root}/.references/procedure/project-root-discovery.md`

#### 步骤 2：读取活跃任务指针

```bash
cat {project_root}/outputs/.active-task
```

- 有内容 → 拼接路径 `{project_root}/outputs/{内容}/task.yaml`，验证 `status: active`
  - 验证通过 → 直接使用
  - 验证失败 → 清空 `.active-task`，进入步骤 3
- 无内容或文件不存在 → 进入步骤 3

#### 步骤 3：回退扫描

扫描 `{project_root}/outputs/**/task.yaml`，筛选 `status: active`。

#### 步骤 4：匹配结果处理

**0 个 active task**：
- 按 Skill 的 0-task 行为处理（自动创建 / 报错退出 / 引导选择历史任务）

**1 个 active task**：
- 展示任务信息，使用 AskUserQuestion 确认（同上）

**N 个 active task**：
- 使用 AskUserQuestion 选择（同上）
