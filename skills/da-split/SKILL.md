---
name: da-split
description: '实验分组打平。基于样本数据将用户分为实验组和对照组，支持随机/分层/PSM 方法，产出分组结果和均衡性检验报告。分组完成后可直接衔接实验上线或 /da-process 做实验分析。'
argument-hint: "[分组要求描述，如"按城市和用户等级打平，5:5分组"]"
user-invocable: true
---

# 实验分组

将样本数据按要求分为实验组和对照组，确保分组均衡可比。

## 输入

<split_requirement> #$ARGUMENTS </split_requirement>

## 平台交互规则

提问时优先使用平台阻塞式工具（Claude Code: `AskUserQuestion`, Codex: `request_user_input`, Gemini: `ask_user`）。若工具不可用或调用报错，回退到 chat 中展示编号选项并等待用户回复。不因工具不可用跳过问题。

## 参考文档

执行分组时，遵循以下参考文档中的方法论和代码模板：

- `{skill_dir}/references/split-framework.md` — 分组策略选择、方法实现、均衡性检验、输出规范

其中 `{skill_dir}` 为当前 Skill 目录路径（`skills/da-split/`）。

## 执行流程

### 项目根目录发现

参见 `{project_root}/.references/procedure/project-root-discovery.md`

### Phase 0: 任务发现

参见 `{project_root}/.references/procedure/task-discovery.md`

**taskNum = 0 时 — 自动创建：**
- type 固定为 `exp-design`
- 运行脚本自动创建：
  ```bash
  python3 "$SCRIPT" discover-task \
    --project-root {project_root} \
    --create \
    --type exp-design \
    --name "实验分组"
  ```

记录 `task_dir`，确保 `{task_dir}/processed/`、`{task_dir}/scripts/` 存在。

参见 `{project_root}/.references/schema/task-schema.md`

### Phase 1: 数据和需求确认

#### 1.1 检查样本数据

检查 `{task_dir}/data/` 目录：

- **为空** → 报错：
  ```
  data/ 目录为空。请先：
  1. 通过 /da-sql 编写取样 SQL
  2. 在查数平台执行并下载样本数据到 {task_dir}/data/
  ```

- **有文件** → 读取数据探查：
  ```
  样本数据：
  - 文件：data/{filename} ({rows} 行, {cols} 列)
  - 唯一标识：{推断的 ID 列，如 user_id}
  - 可用维度：{列出所有列名和类型}
  ```

#### 1.2 确认分组需求

若 `<split_requirement>` 已明确（包含分组数、打平维度、比例）→ 展示确认后进入 Phase 2。

若不够明确 → 通过 AskUserQuestion 逐步确认：

**Step 1: 分几组**

question: "需要分几个组？"
options:
- label: "2 组（实验/对照）"
  description: "标准 AB 实验"
- label: "多组"
  description: "3 组或更多（如 A/B/C 多变体）"

**Step 2: 分组比例**

question: "各组样本比例？"
options:
- label: "均等分配"
  description: "如 2 组各 50%，3 组各 33%"
- label: "自定义比例"
  description: "如实验组 30%、对照组 70%"

**Step 3: 打平维度**

question: "需要在哪些维度上保证均衡？"
options:
- label: "自动推荐"
  description: "根据数据中的分类列和数值列自动推荐打平维度"
- label: "我来指定"
  description: "我知道需要打平哪些维度"
- label: "不需要打平"
  description: "简单随机分组即可"

若选"自动推荐"：
- 从数据中识别分类列（unique 值 < 20 的列）和数值列
- 推荐候选维度（排除 ID 列和日期列）
- 让用户确认：
  ```
  推荐打平维度：
  ✓ city (分类, 12 个值)
  ✓ user_level (分类, 5 个值)
  ✓ avg_order_amount (连续)
  ○ gender (分类, 3 个值) — 可选
  
  确认？可增删。
  ```

**高基数分类变量处理**：

若某分类维度的 unique 值 > 20（如城市有 300 个值）：
- 不适合直接分层（层数太多，每层样本不足）
- 处理方式：
  - **聚合为大区**：将城市聚合为一线/二线/三线等大类后分层
  - **改用 PSM**：将高基数变量作为 PSM 的协变量而非分层变量
  - **Top-N 分层**：只对 Top-10 大城市分层，其余归为"其他"
- 在推荐维度展示中标注：`⚠️ city (分类, 300 个值 — 建议聚合为大区或改用 PSM)`

**Step 4: 分组方法**

基于打平维度数量和类型自动推荐：
- 0 个维度 → 推荐简单随机化
- 1-5 个低基数分类维度（每个 unique ≤ 20）→ 推荐分层随机化
- 含高基数分类变量（unique > 20）或含连续变量 → 推荐 PSM
- >5 个维度 → 推荐 PSM

使用 AskUserQuestion 确认：
question: "推荐使用 {推荐方法}，因为 {理由}。确认？"
options:
- label: "{推荐方法}（推荐）"
- label: "换其他方法"
  description: "我想用 {备选方法}"

### Phase 2: 生成分组脚本

基于确认的分组配置，生成 Python 脚本。

严格遵循 `references/split-framework.md` 中的代码模板：

1. **选择对应方法的代码模板**（简单随机化 / 分层随机化 / PSM）
2. **填入实际参数**：
   - 数据文件路径
   - 分组数、比例
   - 打平维度列名
   - 唯一标识列名
   - 随机种子（默认 42，用户可指定）
3. **添加均衡性检验代码**（使用框架中的 `balance_check` 实现）
4. **添加结果保存代码**：
   - `processed/group_assignment.csv`
   - `processed/balance_check.md`

### Phase 3: 执行与验证

1. **写入脚本** → `{task_dir}/scripts/split_groups.py`
2. **执行脚本**：
   ```bash
   cd {task_dir} && python scripts/split_groups.py
   ```
3. **验证产出**：
   - `processed/group_assignment.csv` 存在且行数与原始数据匹配
   - `processed/balance_check.md` 存在
   - 各组样本量符合预设比例（误差 < 1%）

4. **读取均衡性检验结果**，判断质量：

   **全部均衡（所有维度通过）**→ 继续 Phase 4

   **部分不均衡** → 使用 AskUserQuestion：
   question: "均衡性检验发现 {N} 个维度不均衡：{dims}。如何处理？"
   options:
   - label: "换种子重试"
     description: "用新的随机种子重新分组（最多 5 次）"
   - label: "接受当前结果"
     description: "在后续分析中用协变量调整补偿"
   - label: "调整分组方法"
     description: "切换到更精细的方法（如 PSM）"

   若选"换种子重试"→ 修改脚本中的 seed 参数，重新执行（最多 5 次循环）

5. **更新 task.yaml**：
   ```yaml
   phases:
     split:
       - run: {N}
         status: completed
         outputs:
           - scripts/split_groups.py    # script_type: experiment-split
           - processed/group_assignment.csv
           - processed/balance_check.md
         note: "方法: {method}, 种子: {seed}, 均衡性: {pass/partial}"
   ```
6. 更新 README.md（如果存在）：
   - 将 split 阶段标记为 ✓
   - 添加分组结果和均衡性报告到产出清单
7. 更新 `{project_root}/outputs/.active-task`

### Phase 4: 展示结果与建议

```
✓ 实验分组完成

  方法：{method}（随机种子 {seed}）
  分组结果：
  - 实验组：{n1} 人（{ratio1}%）
  - 对照组：{n2} 人（{ratio2}%）

  均衡性检验：
  | 维度 | 状态 | SMD/p值 |
  |------|------|---------|
  | city | ✓ | p=0.85 |
  | user_level | ✓ | SMD=0.03 |
  | avg_amount | ✓ | SMD=0.07 |

  产出：
  - processed/group_assignment.csv — 分组结果（{id_col} + group）
  - processed/balance_check.md — 均衡性检验报告
  - scripts/split_groups.py — 可独立运行

  建议下一步：
  1. 将 group_assignment.csv 上传到实验平台，配置分流
  2. 实验结束后，下载实验数据到新任务的 data/ 下
  3. 运行 /da-analyze "实验效果分析" → /da-sql → /da-process → /da-report 完成分析
```

## 特殊场景

### 与实验分析的衔接

分组（`exp-design`）和分析（`exp-analysis`）是两个独立任务：

```
任务 A: exp-design/2026-05-13-homepage-rec/    ← /da-split 产出分组
  → 用户上传分组到实验平台
  → 实验运行 N 天
任务 B: exp-analysis/2026-05-20-homepage-rec/  ← /da-analyze 分析实验效果
  → depends_on: [exp-design/2026-05-13-homepage-rec]
```

在任务 B 创建时，可通过 task.yaml 的 `depends_on` 关联任务 A，/da-analyze 会读取任务 A 的分组信息作为实验背景。

**反向链接维护**：任务 B 创建时，自动在任务 A 的 task.yaml 中更新 `depended_by`：
```yaml
# 任务 A 的 task.yaml
depended_by:
  - exp-analysis/2026-05-20-homepage-rec
```

### 已有分组结果时的更新

若 `processed/group_assignment.csv` 已存在：
- 使用 AskUserQuestion：
  question: "已有分组结果，如何处理？"
  options:
  - label: "覆盖重做"
    description: "重新分组，替换现有结果"
  - label: "查看当前结果"
    description: "展示现有分组的均衡性报告"

### 大样本优化

样本量 > 100 万行时：
- 提示用户："大样本（{N} 万行），简单随机化通常即可保证均衡"
- 推荐简单随机化（PSM 在大样本上计算开销大且增益小）
- 均衡性检验时使用抽样验证（随机抽 10 万行做检验）
