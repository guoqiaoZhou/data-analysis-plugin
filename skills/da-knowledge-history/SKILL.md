---
name: da-knowledge-history
description: '查看知识库版本历史、对比版本差异、回滚到指定版本。基于 .da-knowledge/.git 的轻量级版本控制。'
argument-hint: "[留空查看最近历史，或指定知识文件路径查看该文件的历史]"
user-invocable: true
---

# 知识库版本历史

查看和管理知识库的变更历史，支持回滚到任意版本。

## 输入

<history_query> #$ARGUMENTS </history_query>

## 执行流程

### Phase 0: 项目根目录发现

参见 `{project_root}/.references/procedure/project-root-discovery.md`

### Phase 1: 确定查询目标

判断 `<history_query>`：

**为空** → 查看整体历史（最近 10 条提交）
**为文件路径** → 查看该知识文件的历史变更
**为 commit hash** → 查看该提交的详细信息
**为 "domain-knowledge"** → 查看领域知识文档的变更历史

### Phase 2: 展示历史

#### 2.1 整体历史

```bash
cd {project_root}/.da-knowledge && git log --oneline -10
```

展示格式：
```
📚 知识库版本历史（最近 10 条）

  {hash1}  compound: add 3 new entries (1 metrics, 2 sql-patterns)
  {hash2}  ingest-table: update dwd_user_active_di (v1 → v2)
  {hash3}  ingest-sql: add user-cohort (v1)
  ...
```

#### 2.2 单文件历史

```bash
cd {project_root}/.da-knowledge && git log --oneline -- {file_path}
```

展示格式：
```
📄 {file_path} 的变更历史

  {hash1}  compound: update dau metric (v2 → v3)
  {hash2}  ingest-case: add dau metric (v1)
```

### Phase 3: 版本对比（可选）

如果用户想对比两个版本：

```bash
cd {project_root}/.da-knowledge && git diff {hash_a} {hash_b} -- {file_path}
```

展示 diff 摘要（不展示完整 diff，只展示变更的字段列表）。

### Phase 4: 回滚（可选）

如果用户想回滚到某个版本：

使用 AskUserQuestion：
```
question: "确定要回滚 {file_path} 到版本 {hash}？"
options:
- label: "确认回滚"
  description: "当前版本将被覆盖，但可通过历史再次回滚"
- label: "先查看差异"
  description: "展示回滚前后的差异"
- label: "取消"
```

**回滚操作**：
```bash
cd {project_root}/.da-knowledge && git checkout {hash} -- {file_path}
git add -A && git commit -m "history: rollback {file_path} to {hash}"
```

**回滚后更新 index.yaml**：
- 读取回滚后的文件内容
- 更新 index.yaml 中对应条目的 version 和 last_verified
- 调用脚本同步：
  ```bash
  python {project_root}/.da-knowledge/scripts/da-knowledge-toolkit.py \
    --base {project_root}/.da-knowledge \
    update-entry --file {file_path} --data '{"last_verified": "YYYY-MM-DD"}' --source "history-rollback"
  ```

### Phase 5: 展示结果

```
✓ 操作完成

  {操作类型}：{file_path}
  {如果是回滚}：已回滚到版本 {hash}
  {如果是查看历史}：共 {N} 条历史记录
```

## 禁止事项

- 不删除 Git 历史（不执行 git reset --hard 或 git rebase）
- 不回滚整个知识库（只支持单文件回滚）
- 不修改 Git 配置（使用默认配置）
