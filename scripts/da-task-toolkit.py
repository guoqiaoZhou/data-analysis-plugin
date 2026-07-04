#!/usr/bin/env python3
"""
da-task-toolkit.py

任务和项目根目录的确定性操作工具。
职责：提供 project_root 定位和任务发现的脚本化操作，供所有 Skill 的 Phase 0 使用。

所有操作返回结构化 JSON 到 stdout，便于 Agent 解析。
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# YAML-like helpers (no external deps) — 与 da-knowledge-toolkit.py 保持一致
# ---------------------------------------------------------------------------


def _yaml_load(path: str) -> Dict[str, Any]:
    """Minimal YAML loader — handles both flat (task.yaml) and list (index.yaml) schemas."""
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    result: Dict[str, Any] = {}
    current_list_key: Optional[str] = None
    current_items: List[Dict[str, Any]] = []
    current_item: Optional[Dict[str, Any]] = None
    in_flat_mode = False  # True when we see top-level key: value (not ending with :)

    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue

        indent = len(line) - len(line.lstrip())

        # Top-level key ending with ":" -> list section (index.yaml style)
        if stripped.endswith(":") and indent == 0:
            in_flat_mode = False
            if current_item is not None:
                current_items.append(current_item)
                current_item = None
            if current_list_key is not None and current_items:
                result[current_list_key] = current_items
            current_list_key = stripped[:-1]
            current_items = []
            i += 1
            continue

        # Top-level key: value (no trailing :) -> flat mode (task.yaml style)
        if indent == 0 and ":" in stripped and not stripped.endswith(":"):
            in_flat_mode = True
            key, val = stripped.split(":", 1)
            result[key.strip()] = _yaml_val(val.strip())
            i += 1
            continue

        # List item start: "  - key: value"
        if stripped.startswith("- "):
            in_flat_mode = False
            if current_item is not None:
                current_items.append(current_item)
            current_item = {}
            rest = stripped[2:].strip()
            if ":" in rest:
                key, val = rest.split(":", 1)
                current_item[key.strip()] = _yaml_val(val.strip())
            i += 1
            continue

        # Key-value inside list item
        if current_item is not None and ":" in stripped:
            key, val = stripped.split(":", 1)
            key = key.strip()
            val = val.strip()
            current_item[key] = _yaml_val(val)
            i += 1
            continue

        i += 1

    if current_list_key is not None:
        if current_item is not None:
            current_items.append(current_item)
        if current_items:
            result[current_list_key] = current_items

    return result


def _yaml_val(val: str) -> Any:
    """Parse a YAML scalar value."""
    if val == "true":
        return True
    if val == "false":
        return False
    if val == "":
        return ""
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        parts = []
        for p in inner.split(","):
            p = p.strip().strip('"').strip("'")
            if p:
                parts.append(p)
        return parts
    if val.startswith('"') and val.endswith('"'):
        return val[1:-1]
    if val.startswith("'") and val.endswith("'"):
        return val[1:-1]
    try:
        return int(val)
    except ValueError:
        pass
    try:
        return float(val)
    except ValueError:
        pass
    return val


def _yaml_dump(data: Dict[str, Any], path: str) -> None:
    """Minimal YAML dumper for task.yaml — produces human-readable output."""
    lines = ["# Task metadata", ""]

    for key, val in data.items():
        if isinstance(val, list):
            val_str = "[" + ", ".join(f'"{v}"' for v in val) + "]"
        elif isinstance(val, bool):
            val_str = "true" if val else "false"
        elif isinstance(val, int):
            val_str = str(val)
        elif isinstance(val, dict):
            val_str = json.dumps(val, ensure_ascii=False)
        else:
            val_str = str(val) if val is not None else ""
        lines.append(f"{key}: {val_str}")

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


# ---------------------------------------------------------------------------
# JSON output helpers
# ---------------------------------------------------------------------------


def _ok(data: Dict[str, Any]) -> None:
    """Print success JSON to stdout."""
    print(json.dumps(data, ensure_ascii=False, indent=2))
    sys.exit(0)


def _err(message: str) -> None:
    """Print error JSON to stderr and exit with code 1."""
    print(json.dumps({"error": message}, ensure_ascii=False), file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _slugify(text: str) -> str:
    """Convert text to kebab-case slug."""
    # Extract Chinese and alphanumeric characters
    text = re.sub(r"[^\u4e00-\u9fa5a-zA-Z0-9\s]", " ", text)
    # If mostly Chinese, extract first 2-4 meaningful characters
    chinese_chars = re.findall(r"[\u4e00-\u9fa5]", text)
    if len(chinese_chars) >= 2:
        # Use first 2-4 Chinese chars as slug base
        base = "".join(chinese_chars[:4])
        # Pinyin-like romanization is too complex for stdlib-only,
        # so we use a hash-based approach for Chinese-only names
        if not re.search(r"[a-zA-Z]", text):
            import hashlib
            h = hashlib.md5(base.encode("utf-8")).hexdigest()[:6]
            return f"task-{h}"
    # Standard kebab-case
    words = re.findall(r"[a-zA-Z0-9]+", text.lower())
    if words:
        return "-".join(words[:4])
    # Fallback
    import hashlib
    h = hashlib.md5(text.encode("utf-8")).hexdigest()[:6]
    return f"task-{h}"


def _generate_task_name(user_input: str) -> str:
    """Generate a Chinese task name from user input."""
    # Extract first sentence or first 20 chars
    text = user_input.strip()
    if not text:
        return "未命名任务"
    # Try to find a meaningful phrase
    # Remove common prefixes
    text = re.sub(r"^(分析|查看|统计|计算|查询|写|做|来|请|帮我)", "", text)
    text = text.strip()
    if len(text) <= 20:
        return text
    # Truncate at first punctuation or space
    for delim in "，,。.;；!?！? \n":
        if delim in text:
            return text.split(delim)[0].strip()[:20]
    return text[:20]


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------

MARKERS = [".da-knowledge", ".da-config.yaml", "outputs"]


def find_project_root(start_dir: str, max_depth: int = 5) -> Dict[str, Any]:
    """Locate project_root by searching for marker files/directories."""
    current = os.path.abspath(start_dir)
    depth = 0

    while depth <= max_depth:
        markers_found = []
        for marker in MARKERS:
            marker_path = os.path.join(current, marker)
            if os.path.exists(marker_path):
                markers_found.append(marker)

        if markers_found:
            return {
                "found": True,
                "project_root": current,
                "markers_found": markers_found,
                "depth": depth,
            }

        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
        depth += 1

    return {
        "found": False,
        "project_root": os.path.abspath(start_dir),
        "reason": f"no markers found within max_depth={max_depth}",
        "markers_checked": MARKERS,
    }


def _scan_tasks(project_root: str) -> List[Dict[str, Any]]:
    """Scan all tasks under outputs/."""
    outputs_dir = os.path.join(project_root, "outputs")
    if not os.path.exists(outputs_dir):
        return []

    tasks = []
    for root, dirs, files in os.walk(outputs_dir):
        if "task.yaml" in files:
            task_yaml_path = os.path.join(root, "task.yaml")
            try:
                data = _yaml_load(task_yaml_path)
                if data.get("name"):
                    tasks.append({
                        "name": data.get("name", ""),
                        "type": data.get("type", "adhoc"),
                        "slug": data.get("slug", ""),
                        "status": data.get("status", "active"),
                        "created": data.get("created", ""),
                        "task_dir": root,
                    })
            except Exception:
                pass
    return tasks


def _read_active_pointer(project_root: str) -> Optional[str]:
    """Read the .active-task pointer file. Returns the content or None."""
    pointer_path = os.path.join(project_root, "outputs", ".active-task")
    if not os.path.exists(pointer_path):
        return None
    with open(pointer_path, "r", encoding="utf-8") as f:
        content = f.read().strip()
    return content if content else None


def _write_active_pointer(project_root: str, task_rel_path: str) -> None:
    """Write the .active-task pointer file."""
    pointer_path = os.path.join(project_root, "outputs", ".active-task")
    os.makedirs(os.path.dirname(pointer_path), exist_ok=True)
    with open(pointer_path, "w", encoding="utf-8") as f:
        f.write(task_rel_path + "\n")


def _clear_active_pointer(project_root: str) -> None:
    """Clear the .active-task pointer file (remove it entirely)."""
    pointer_path = os.path.join(project_root, "outputs", ".active-task")
    if os.path.exists(pointer_path):
        os.remove(pointer_path)


def discover_task(
    project_root: str,
    auto_create: bool = False,
    create_type: Optional[str] = None,
    create_name: Optional[str] = None,
    create_slug: Optional[str] = None,
    user_input: Optional[str] = None,
) -> Dict[str, Any]:
    """Discover the active task using pointer-first, scan-fallback strategy."""
    all_tasks = _scan_tasks(project_root)
    active_tasks = [t for t in all_tasks if t.get("status") == "active"]

    # Check pointer file
    pointer_content = _read_active_pointer(project_root)
    if pointer_content:
        pointer_task_dir = os.path.join(project_root, "outputs", pointer_content)
        pointer_yaml = os.path.join(pointer_task_dir, "task.yaml")
        if os.path.exists(pointer_yaml):
            data = _yaml_load(pointer_yaml)
            if data.get("status") == "active":
                task = {
                    "name": data.get("name", ""),
                    "type": data.get("type", "adhoc"),
                    "slug": data.get("slug", ""),
                    "task_dir": pointer_task_dir,
                    "created": data.get("created", ""),
                    "status": "active",
                }
                return {
                    "status": "single_active_task",
                    "project_root": project_root,
                    "task": task,
                    "source": "pointer",
                }
        # Invalid pointer — clear it and fall through to scan
        _clear_active_pointer(project_root)
        # Fall through to active_tasks check below

    # No pointer — check active tasks
    if len(active_tasks) == 0:
        if auto_create and create_type and create_name:
            return create_task(project_root, create_type, create_name, create_slug)
        return {
            "status": "no_active_tasks",
            "project_root": project_root,
            "active_tasks": [],
            "all_tasks": all_tasks,
        }

    if len(active_tasks) == 1:
        return {
            "status": "single_active_task",
            "project_root": project_root,
            "task": active_tasks[0],
            "source": "scan",
        }

    return {
        "status": "multiple_active_tasks",
        "project_root": project_root,
        "tasks": active_tasks,
    }


def _archive_task(task_dir: str) -> None:
    """Archive a task by setting its status to archived."""
    yaml_path = os.path.join(task_dir, "task.yaml")
    if os.path.exists(yaml_path):
        data = _yaml_load(yaml_path)
        data["status"] = "archived"
        data["archived_at"] = _today()
        _yaml_dump(data, yaml_path)


def create_task(
    project_root: str,
    task_type: str,
    task_name: str,
    task_slug: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a new task directory and initialize task.yaml."""
    # Auto-archive existing active tasks
    for existing in _scan_tasks(project_root):
        if existing.get("status") == "active":
            _archive_task(existing["task_dir"])

    slug = task_slug or _slugify(task_name)
    today = _today()
    task_dir_name = f"{today}-{slug}"
    task_dir = os.path.join(project_root, "outputs", task_type, task_dir_name)

    # Ensure unique directory
    counter = 1
    original_task_dir = task_dir
    while os.path.exists(task_dir):
        task_dir = f"{original_task_dir}-{counter}"
        counter += 1

    os.makedirs(task_dir, exist_ok=True)

    # Create subdirectories
    for subdir in ["data", "sql/draft", "sql/final", "scripts", "figures", "processed", "report"]:
        os.makedirs(os.path.join(task_dir, subdir), exist_ok=True)

    # Create task.yaml
    task_yaml = {
        "name": task_name,
        "slug": slug,
        "type": task_type,
        "created": today,
        "status": "active",
        "phases": {},
        "tags": [],
    }
    yaml_path = os.path.join(task_dir, "task.yaml")
    _yaml_dump(task_yaml, yaml_path)

    # Create README.md
    readme_path = os.path.join(task_dir, "README.md")
    readme_content = f"""# {task_name}

- **类型**: {task_type}
- **创建**: {today}
- **目录**: `{os.path.basename(task_dir)}`

## 任务目录结构

```
.
├── task.yaml           # 任务元信息
├── analysis-plan.md    # 分析方案
├── sql/
│   ├── draft/          # 初版 SQL
│   └── final/          # 验证通过的 SQL
├── data/               # 下载的原始数据
├── scripts/            # Python 脚本
├── figures/            # 图表
├── processed/          # 加工后数据
└── report/             # 分析报告
```
"""
    with open(readme_path, "w", encoding="utf-8") as f:
        f.write(readme_content)

    # Update pointer
    rel_path = os.path.relpath(task_dir, os.path.join(project_root, "outputs"))
    _write_active_pointer(project_root, rel_path)

    return {
        "status": "created",
        "project_root": project_root,
        "task": {
            "name": task_name,
            "type": task_type,
            "slug": slug,
            "task_dir": task_dir,
            "created": today,
            "status": "active",
        },
        "created": True,
    }


# ---------------------------------------------------------------------------
# CLI commands
# ---------------------------------------------------------------------------


def cmd_find_root(args: argparse.Namespace) -> None:
    start_dir = args.start_dir or os.getcwd()
    max_depth = args.max_depth
    result = find_project_root(start_dir, max_depth)
    _ok(result)


def cmd_discover_task(args: argparse.Namespace) -> None:
    project_root = args.project_root
    if not project_root:
        root_result = find_project_root(os.getcwd())
        project_root = root_result["project_root"]

    auto_create = args.create
    create_type = args.type
    create_name = args.name
    create_slug = args.slug
    user_input = args.user_input

    # Infer name/type from user_input if not provided
    if auto_create and not create_name and user_input:
        create_name = _generate_task_name(user_input)
    if auto_create and not create_type and user_input:
        if "周报" in user_input or "weekly" in user_input.lower():
            create_type = "weekly"
        elif "分组" in user_input or "打平" in user_input or "split" in user_input.lower():
            create_type = "exp-design"
        elif "查数" in user_input or "query" in user_input.lower() or "sql" in user_input.lower():
            create_type = "query"
        elif "实验" in user_input or "AB" in user_input or "效果评估" in user_input:
            create_type = "exp-analysis"
        else:
            create_type = "adhoc"

    result = discover_task(
        project_root,
        auto_create=auto_create,
        create_type=create_type,
        create_name=create_name,
        create_slug=create_slug,
        user_input=user_input,
    )
    _ok(result)


def cmd_create_task(args: argparse.Namespace) -> None:
    project_root = args.project_root
    if not project_root:
        root_result = find_project_root(os.getcwd())
        project_root = root_result["project_root"]

    task_type = args.type
    task_name = args.name
    task_slug = args.slug

    if not task_type or not task_name:
        _err("--type and --name are required for create-task")

    result = create_task(project_root, task_type, task_name, task_slug)
    _ok(result)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description="Data Analysis Task Toolkit")
    parser.add_argument("--base", default=os.getcwd(), help="Base directory")
    sub = parser.add_subparsers(dest="command")

    # find-root
    p_find = sub.add_parser("find-root", help="Locate project_root")
    p_find.add_argument("--start-dir", default=None, help="Starting directory (default: cwd)")
    p_find.add_argument("--max-depth", type=int, default=5, help="Max parent levels to search")

    # discover-task
    p_disc = sub.add_parser("discover-task", help="Discover active task")
    p_disc.add_argument("--project-root", default=None, help="Project root path")
    p_disc.add_argument("--create", action="store_true", help="Auto-create if no active tasks")
    p_disc.add_argument("--type", default=None, help="Task type for auto-create")
    p_disc.add_argument("--name", default=None, help="Task name for auto-create")
    p_disc.add_argument("--slug", default=None, help="Task slug for auto-create")
    p_disc.add_argument("--user-input", default=None, help="Original user input for inference")

    # create-task
    p_create = sub.add_parser("create-task", help="Create a new task")
    p_create.add_argument("--project-root", default=None, help="Project root path")
    p_create.add_argument("--type", required=True, help="Task type")
    p_create.add_argument("--name", required=True, help="Task name")
    p_create.add_argument("--slug", default=None, help="Task slug")

    args = parser.parse_args()

    if args.command == "find-root":
        cmd_find_root(args)
    elif args.command == "discover-task":
        cmd_discover_task(args)
    elif args.command == "create-task":
        cmd_create_task(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
