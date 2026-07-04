## 项目根目录发现

### 脚本定位


```bash
# 1. 先检查当前目录下是否有项目本地脚本
SCRIPT="./.scripts/da-task-toolkit.py"

# 2. 找不到则使用全局脚本
if [ ! -f "$SCRIPT" ]; then
  SCRIPT="$HOME/.da-plugins/data-analysis/scripts/da-task-toolkit.py"
fi

python3 "$SCRIPT" find-root
```

### 执行脚本定位 project_root

```bash
python3 "$SCRIPT" find-root
```

解析 JSON 输出：
- `found: true` → 使用 `project_root` 字段
- `found: false` → 当前目录作为 project_root（首次使用，后续将创建标记目录）

### 项目级路径（基于 `project_root`）

- `{project_root}/.da-knowledge/`
- `{project_root}/.da-config.yaml`
- `{project_root}/outputs/`
