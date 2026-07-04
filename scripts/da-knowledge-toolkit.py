#!/usr/bin/env python3
"""
da-knowledge-toolkit.py

知识库确定性操作工具。
职责：提供知识库 CRUD 的脚本化操作，作为 da-knowledge-indexer Agent 的底层工具。

所有操作返回结构化 JSON 到 stdout，便于 Agent 解析。
"""

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# YAML-like helpers (no external deps)
# ---------------------------------------------------------------------------


def _yaml_load(path: str) -> Dict[str, Any]:
    """Minimal YAML loader for index.yaml — handles our specific schema."""
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    result: Dict[str, Any] = {}
    current_list_key: Optional[str] = None
    current_items: List[Dict[str, Any]] = []
    current_item: Optional[Dict[str, Any]] = None

    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue

        # Top-level key: "tables:", "metrics:" etc.
        if stripped.endswith(":") and (len(line) - len(line.lstrip())) == 0:
            # Flush current item before switching sections
            if current_item is not None:
                current_items.append(current_item)
                current_item = None
            if current_list_key is not None and current_items:
                result[current_list_key] = current_items
            current_list_key = stripped[:-1]
            current_items = []
            i += 1
            continue

        # List item start: "  - file: xxx"
        if stripped.startswith("- "):
            if current_item is not None:
                current_items.append(current_item)
            current_item = {}
            rest = stripped[2:].strip()
            if ":" in rest:
                key, val = rest.split(":", 1)
                current_item[key.strip()] = _yaml_val(val.strip())
            i += 1
            continue

        # Key-value inside list item: "    key: value"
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
    # Try JSON first (handles nested dicts/lists)
    if val.startswith("[") or val.startswith("{"):
        try:
            return json.loads(val)
        except json.JSONDecodeError:
            pass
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


def _yaml_val_dump(val: Any) -> str:
    """Dump a Python value to YAML scalar string."""
    if isinstance(val, dict):
        return json.dumps(val, ensure_ascii=False)
    if isinstance(val, list):
        inner = ", ".join(_yaml_val_dump(v) for v in val)
        return f"[{inner}]"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if val is None:
        return ""
    return str(val)


def _yaml_dump(data: Dict[str, Any], path: str) -> None:
    """Minimal YAML dumper for index.yaml — produces human-readable output."""
    lines = ["# Data Analysis Knowledge Base Index", "# 由 da-knowledge-toolkit 维护", ""]

    for section, items in data.items():
        lines.append(f"{section}:")
        if not items:
            lines.append("")
            continue
        for item in items:
            first = True
            for key, val in item.items():
                val_str = _yaml_val_dump(val)
                if first:
                    lines.append(f"  - {key}: {val_str}")
                    first = False
                else:
                    lines.append(f"    {key}: {val_str}")
            lines.append("")

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


# ---------------------------------------------------------------------------
# Template renderers
# ---------------------------------------------------------------------------


def _render_template_a(data: Dict[str, Any]) -> str:
    """Template A: 表元信息 (tables/*.md)"""
    fields = data.get("fields", [])
    if fields:
        fields_md = "\n".join(
            f"| {f.get('name','')} | {f.get('type','')} | {f.get('description','')} | {f.get('example','')} |"
            for f in fields
        )
    else:
        fields_md = "| 字段 | 类型 | 说明 | 示例值 |\n|------|------|------|--------|"

    filters = data.get("filters", [])
    filters_md = "\n".join(f"- {c}" for c in filters) if filters else "- 待补充"

    relations = data.get("relations", [])
    relations_md = "\n".join(f"- {r}" for r in relations) if relations else "- 待补充"

    notes = data.get("notes", [])
    notes_md = "\n".join(f"- {n}" for n in notes) if notes else "- 待补充"

    # 数据特征 section（由 da-table-profiler 生成）
    profile = data.get("profile", {})
    if profile:
        # 数据量级
        scale = profile.get("scale", {})
        scale_md = ""
        if scale:
            scale_items = []
            if "total_rows" in scale:
                scale_items.append(f"- 总行数：{scale['total_rows']}")
            if "daily_increment" in scale:
                scale_items.append(f"- 日均增量：{scale['daily_increment']}")
            if "partition_granularity" in scale:
                scale_items.append(f"- 分区粒度：{scale['partition_granularity']}")
            if "earliest_partition" in scale:
                scale_items.append(f"- 最早分区：{scale['earliest_partition']}")
            if "partition_completeness" in scale:
                scale_items.append(f"- 分区完整性：{scale['partition_completeness']}")
            scale_md = "\n".join(scale_items) if scale_items else "- 待补充"
        else:
            scale_md = "- 待补充"

        # 字段基数
        cardinality = profile.get("cardinality", [])
        if cardinality:
            card_md = "\n".join(
                f"| {c.get('field','')} | {c.get('distinct_count','')} | {c.get('type','')} | {c.get('note','')} |"
                for c in cardinality
            )
        else:
            card_md = "| 字段 | 去重值数量 | 类型 | 说明 |\n|------|-----------|------|------|"

        # NULL 率
        null_rates = profile.get("null_rates", [])
        if null_rates:
            null_md = "\n".join(
                f"| {n.get('field','')} | {n.get('rate','')} | {n.get('note','')} |"
                for n in null_rates
            )
        else:
            null_md = "| 字段 | NULL 率 | 说明 |\n|------|---------|------|"

        # 特殊值
        special_values = profile.get("special_values", [])
        if special_values:
            special_md = "\n".join(
                f"| {s.get('field','')} | {s.get('value','')} | {s.get('meaning','')} | {s.get('suggestion','')} |"
                for s in special_values
            )
        else:
            special_md = "| 字段 | 特殊值 | 含义 | 处理建议 |\n|------|--------|------|----------|"

        # 典型值分布
        distributions = profile.get("distributions", [])
        if distributions:
            dist_md = "\n".join(
                f"| {d.get('field','')} | {d.get('pattern','')} | {d.get('impact','')} |"
                for d in distributions
            )
        else:
            dist_md = "| 字段 | 分布特征 | 影响 |\n|------|----------|------|"

        # 时效性
        timeliness = profile.get("timeliness", {})
        if timeliness:
            time_items = []
            if "latency" in timeliness:
                time_items.append(f"- 产出延迟：{timeliness['latency']}")
            if "ready_time" in timeliness:
                time_items.append(f"- 就绪时间：{timeliness['ready_time']}")
            time_md = "\n".join(time_items) if time_items else "- 待补充"
        else:
            time_md = "- 待补充"

        profile_section = f"""
## 数据特征（由 da-table-profiler 生成）

> 数据来源：实际查询，非 DDL 推断。最后更新：{profile.get('last_updated', _today())}

### 数据量级
{scale_md}

### 字段基数
| 字段 | 去重值数量 | 类型 | 说明 |
|------|-----------|------|------|
{card_md}

### NULL 率
| 字段 | NULL 率 | 说明 |
|------|---------|------|
{null_md}

### 特殊值
| 字段 | 特殊值 | 含义 | 处理建议 |
|------|--------|------|----------|
{special_md}

### 典型值分布
| 字段 | 分布特征 | 影响 |
|------|----------|------|
{dist_md}

### 时效性
{time_md}
"""
    else:
        profile_section = ""

    return f"""---
# === Required ===
table: {data.get('table', '')}
database: {data.get('database', '')}
description: {data.get('description', '')}
tags: {json.dumps(data.get('tags', []), ensure_ascii=False)}
key_fields: {json.dumps(data.get('key_fields', []), ensure_ascii=False)}
partition: {data.get('partition', '')}
# === Optional ===
update_frequency: {data.get('update_frequency', 'daily')}
owner: {data.get('owner', '')}
row_count_estimate: {data.get('row_count_estimate', '')}
last_verified: {data.get('last_verified', _today())}
related_tables: {json.dumps(data.get('related_tables', []), ensure_ascii=False)}
# === Version（自动维护） ===
version: {data.get('version', 1)}
deprecated: false
changelog: {json.dumps(data.get('changelog', []), ensure_ascii=False)}
---

## 字段说明
| 字段 | 类型 | 说明 | 示例值 |
|------|------|------|--------|
{fields_md}

## 常用筛选条件
{filters_md}

## 关联关系
{relations_md}

## 使用注意
{notes_md}
{profile_section}
"""


def _render_template_b(data: Dict[str, Any]) -> str:
    """Template B: SQL 模板 (sql-patterns/*.sql)"""
    sql_body = data.get("sql", "SELECT\n    *\nFROM table\nWHERE dt = '${dt}'")

    # SQL 解读 section（带 JOIN 的推荐包含）
    interpretation = data.get("interpretation", {})
    if interpretation:
        problem = interpretation.get("problem", "")
        join_analysis = interpretation.get("join_analysis", "")
        risks = interpretation.get("risks", [])
        scenarios = interpretation.get("scenarios", [])
        variants = interpretation.get("variants", [])

        risks_md = "\n".join(f"- {r}" for r in risks) if risks else "- 暂无"
        scenarios_md = "\n".join(f"- {s}" for s in scenarios) if scenarios else "- 暂无"
        variants_md = "\n".join(f"- {v}" for v in variants) if variants else "- 暂无"

        interp_section = f"""
/*
## SQL 解读

### 解决什么问题
{problem if problem else '<待补充>'}

### JOIN 关系分析
{join_analysis if join_analysis else '<待补充>'}

### 潜在风险
{risks_md}

### 适用场景
{scenarios_md}

### 变体建议
{variants_md}
*/
"""
    else:
        interp_section = ""

    return f"""-- ---
-- name: {data.get('name', '')}
-- description: {data.get('description', '')}
-- tags: {json.dumps(data.get('tags', []), ensure_ascii=False)}
-- depends_on: {json.dumps(data.get('depends_on', []), ensure_ascii=False)}
-- params: {json.dumps(data.get('params', []), ensure_ascii=False)}
-- output_fields: {json.dumps(data.get('output_fields', []), ensure_ascii=False)}
-- level: {data.get('level', 'L3')}
-- has_interpretation: {json.dumps(bool(interpretation))}
-- last_verified: {data.get('last_verified', _today())}
-- version: {data.get('version', 1)}
-- ---
{interp_section}
{sql_body}
"""


def _render_template_c(data: Dict[str, Any]) -> str:
    """Template C: 指标口径 (metrics/*.md)"""
    sql_impl = data.get("sql_implementation", "")
    py_impl = data.get("python_implementation", "")
    usage_records = data.get("usage_records", [])

    if sql_impl:
        sql_section = f"### SQL 实现（可选）\n{sql_impl}"
    else:
        sql_section = "### SQL 实现（可选）\n<待补充>"

    py_section = f"### Python 实现（可选）\n{py_impl}\n" if py_impl else ""

    if usage_records:
        usage_section = "\n".join(
            f"- [{u.get('case')}](cases/{u.get('file')}) — {u.get('note', '')}"
            for u in usage_records
        )
    else:
        usage_section = "- 暂无"

    notes = data.get("notes", [])
    notes_md = "\n".join(f"- {n}" for n in notes) if notes else "- 待补充"

    return f"""---
metric: {data.get('metric', '')}
name: {data.get('name', '')}
description: {data.get('description', '')}
tags: {json.dumps(data.get('tags', []), ensure_ascii=False)}
granularity: {data.get('granularity', 'day')}
dimensions: {json.dumps(data.get('dimensions', []), ensure_ascii=False)}
related_tables: {json.dumps(data.get('related_tables', []), ensure_ascii=False)}
version: {data.get('version', 1)}
last_verified: {data.get('last_verified', _today())}
deprecated: false
---

## 业务口径
{data.get('business_definition', '<待补充>')}

## 计算逻辑
{data.get('calculation_logic', '<待补充>')}

## 实现参考

{sql_section}

{py_section}
## 使用记录
{usage_section}

## 注意事项
{notes_md}
"""


def _render_template_d(data: Dict[str, Any]) -> str:
    """Template D: 分析框架模板 (analysis-templates/*.md)"""
    dims = data.get("typical_dimensions", [])
    dims_md = "\n".join(f"- {d}" for d in dims) if dims else "- 待补充"

    metrics = data.get("typical_metrics", [])
    metrics_md = "\n".join(f"- {m}" for m in metrics) if metrics else "- 待补充"

    case_refs = data.get("case_references", [])
    if case_refs:
        cases_md = "\n".join(f"- [{c.get('name', '')}](cases/{c.get('file', '')})" for c in case_refs)
    else:
        cases_md = "- 待补充"

    return f"""---
name: {data.get('name', '')}
description: {data.get('description', '')}
tags: {json.dumps(data.get('tags', []), ensure_ascii=False)}
type: {data.get('type', 'adhoc')}
typical_metrics: {json.dumps(data.get('typical_metrics', []), ensure_ascii=False)}
typical_dimensions: {json.dumps(data.get('typical_dimensions', []), ensure_ascii=False)}
last_verified: {data.get('last_verified', _today())}
version: {data.get('version', 1)}
---

## 分析框架

### 核心问题
{data.get('core_questions', '<待补充>')}

### 分析维度
{dims_md}

### 指标体系
{metrics_md}

### 报告结构
{data.get('report_structure', '<待补充>')}

## 历史案例参考
{cases_md}
"""


def _render_template_e(data: Dict[str, Any]) -> str:
    """Template E: 分析案例 (cases/*.md)"""
    reusable = data.get("reusable_assets", [])
    if reusable:
        reusable_md = "\n".join(f"- {r.get('type', '资产')}: {r.get('name', '')}" for r in reusable)
    else:
        reusable_md = "- 暂无"

    findings = data.get("key_findings", [])
    findings_md = "\n".join(f"- {f}" for f in findings) if findings else "- 待补充"

    key_data = data.get("key_data", [])
    data_md = "\n".join(f"- {d}" for d in key_data) if key_data else "- 待补充"

    suggestions = data.get("business_suggestions", [])
    sugg_md = "\n".join(f"- {s}" for s in suggestions) if suggestions else "- 待补充"

    pitfalls = data.get("pitfalls", [])
    pit_md = "\n".join(f"- {p}" for p in pitfalls) if pitfalls else "- 暂无"

    return f"""---
case: {data.get('case', '')}
name: {data.get('name', '')}
description: {data.get('description', '')}
type: {data.get('type', 'adhoc')}
tags: {json.dumps(data.get('tags', []), ensure_ascii=False)}
related_task: {data.get('related_task', '')}
metrics_used: {json.dumps(data.get('metrics_used', []), ensure_ascii=False)}
tables_used: {json.dumps(data.get('tables_used', []), ensure_ascii=False)}
analysis_period: {data.get('analysis_period', '')}
created: {data.get('created', _today())}
version: {data.get('version', 1)}
---

## 背景
{data.get('background', '<待补充>')}

## 核心问题
{data.get('core_questions', '<待补充>')}

## 分析方法
{data.get('analysis_method', '<待补充>')}

## 核心发现
{findings_md}

## 关键数据
{data_md}

## 业务建议
{sugg_md}

## 踩坑记录
{pit_md}

## 可复用资产
{reusable_md}
"""


def _render_template_g(data: Dict[str, Any]) -> str:
    """Template G: 领域知识 (domain-knowledge/*.md)"""
    rules = data.get("rules", [])
    rules_md = "\n".join(f"- {r}" for r in rules) if rules else "- 待补充"

    intuitions = data.get("intuitions", [])
    intuitions_md = "\n".join(f"- {i}" for i in intuitions) if intuitions else "- 待补充"

    related_entities = data.get("related_entities", [])
    entities_md = "\n".join(f"- {e}" for e in related_entities) if related_entities else "- 待补充"

    return f"""---
name: {data.get('name', '')}
description: {data.get('description', '')}
tags: {json.dumps(data.get('tags', []), ensure_ascii=False)}
last_verified: {data.get('last_verified', _today())}
version: {data.get('version', 1)}
---

## 业务规则
{rules_md}

## 分析直觉
{intuitions_md}

## 关联实体
{entities_md}
"""


def _render_template_f(data: Dict[str, Any]) -> str:
    """Template F: 错题本 (anti-patterns/*.md)"""
    wrong = data.get("wrong_behavior", "")
    correct = data.get("correct_behavior", "")
    detection = data.get("detection_method", "")
    related_cases = data.get("related_cases", [])

    wrong_md = wrong if wrong else "<待补充>"
    correct_md = correct if correct else "<待补充>"
    detection_md = detection if detection else "<待补充>"

    if related_cases:
        cases_md = "\n".join(f"- [{c.get('name', '')}](cases/{c.get('file', '')})" for c in related_cases)
    else:
        cases_md = "- 暂无"

    return f"""---
pattern: {data.get('pattern', '')}
severity: {data.get('severity', 'medium')}
tags: {json.dumps(data.get('tags', []), ensure_ascii=False)}
related_metrics: {json.dumps(data.get('related_metrics', []), ensure_ascii=False)}
related_cases: {json.dumps(data.get('related_cases', []), ensure_ascii=False)}
last_verified: {data.get('last_verified', _today())}
version: {data.get('version', 1)}
---

## 错误表现
{wrong_md}

## 正确做法
{correct_md}

## 检测方法
{detection_md}

## 相关案例
{cases_md}
"""


def _render_template_h(data: Dict[str, Any]) -> str:
    """Template H: JOIN 关联模式 (join-patterns/*.md)"""
    risks = data.get("risks", [])
    risks_md = "\n".join(f"- {r}" for r in risks) if risks else "- 暂无"

    return f"""---
name: {data.get('name', '')}
left_table: {data.get('left_table', '')}
right_table: {data.get('right_table', '')}
join_key: {data.get('join_key', '')}
cardinality: {data.get('cardinality', '')}
verified: {json.dumps(data.get('verified', False))}
verification_method: {data.get('verification_method', '')}
recommended_join_type: {data.get('recommended_join_type', 'LEFT JOIN')}
last_verified: {data.get('last_verified', _today())}
version: {data.get('version', 1)}
---

## 关联说明
{data.get('note', '<待补充>')}

## 验证记录

| 验证项 | 结果 | 说明 |
|--------|------|------|
| 左表 JOIN 键唯一性 | {data.get('left_key_unique', '待验证')} | {data.get('left_key_note', '')} |
| 右表 JOIN 键唯一性 | {data.get('right_key_unique', '待验证')} | {data.get('right_key_note', '')} |
| 关联匹配率 | {data.get('match_rate', '待验证')} | {data.get('match_rate_note', '')} |

## 风险与建议
{risks_md}

## SQL 参考

```sql
-- 推荐写法
SELECT
    a.*,
    b.{data.get('join_key', 'key')}
FROM {data.get('left_table', 'left_table')} a
{data.get('recommended_join_type', 'LEFT JOIN')} {data.get('right_table', 'right_table')} b
    ON a.{data.get('join_key', 'key')} = b.{data.get('join_key', 'key')}
WHERE a.dt = '${{dt}}'
```

{data.get('sql_note', '')}
"""


RENDERERS = {
    "table": _render_template_a,
    "sql": _render_template_b,
    "metric": _render_template_c,
    "template": _render_template_d,
    "case": _render_template_e,
    "anti-pattern": _render_template_f,
    "domain-knowledge": _render_template_g,
    "join-pattern": _render_template_h,
}

TYPE_TO_DIR = {
    "table": "tables",
    "sql": "sql-patterns",
    "join-pattern": "join-patterns",
    "metric": "metrics",
    "template": "analysis-templates",
    "case": "cases",
    "anti-pattern": "anti-patterns",
    "domain-knowledge": "domain-knowledge",
}

TYPE_TO_INDEX_KEY = {
    "table": "tables",
    "sql": "sql-patterns",
    "join-pattern": "join-patterns",
    "metric": "metrics",
    "template": "analysis-templates",
    "case": "cases",
    "anti-pattern": "anti-patterns",
    "domain-knowledge": "domain-knowledge",
}

TYPE_TO_KEY_FIELD = {
    "table": "table",
    "sql": "name",
    "join-pattern": "name",
    "metric": "metric",
    "template": "name",
    "case": "case",
    "anti-pattern": "pattern",
    "domain-knowledge": "name",
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _ok(result: Dict[str, Any]) -> None:
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0)


def _err(message: str) -> None:
    print(json.dumps({"error": message}, ensure_ascii=False, indent=2), file=sys.stderr)
    sys.exit(1)


def _ensure_dirs(base: str) -> None:
    for sub in ["tables", "sql-patterns", "join-patterns", "metrics", "analysis-templates", "cases",
                "anti-patterns", "domain-knowledge", "inbox", "inbox/.archived"]:
        os.makedirs(os.path.join(base, sub), exist_ok=True)


def _index_path(base: str) -> str:
    return os.path.join(base, "index.yaml")


def _git_commit(base: str, message: str) -> Optional[str]:
    git_dir = os.path.join(base, ".git")
    if not os.path.exists(git_dir):
        return None
    try:
        subprocess.run(["git", "-C", base, "add", "-A"], check=True, capture_output=True)
        # Check if there are changes to commit
        status_res = subprocess.run(
            ["git", "-C", base, "status", "--porcelain"],
            check=True, capture_output=True, text=True
        )
        if not status_res.stdout.strip():
            # Nothing to commit, return current HEAD
            hash_res = subprocess.run(
                ["git", "-C", base, "rev-parse", "--short", "HEAD"],
                check=True, capture_output=True, text=True
            )
            return hash_res.stdout.strip()
        subprocess.run(
            ["git", "-C", base, "commit", "-m", message],
            check=True, capture_output=True, text=True
        )
        hash_res = subprocess.run(
            ["git", "-C", base, "rev-parse", "--short", "HEAD"],
            check=True, capture_output=True, text=True
        )
        return hash_res.stdout.strip()
    except subprocess.CalledProcessError:
        return None


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def cmd_init(args: argparse.Namespace) -> None:
    base = args.base
    _ensure_dirs(base)
    idx_path = _index_path(base)
    if not os.path.exists(idx_path):
        _yaml_dump({}, idx_path)
    git_dir = os.path.join(base, ".git")
    if not os.path.exists(git_dir):
        try:
            subprocess.run(["git", "init", base], check=True, capture_output=True)
            gitignore = os.path.join(base, ".gitignore")
            with open(gitignore, "w", encoding="utf-8") as f:
                f.write("inbox/\n*.tmp\n.archived/\n")
            subprocess.run(["git", "-C", base, "add", ".gitignore"], check=True, capture_output=True)
            subprocess.run(["git", "-C", base, "commit", "-m", "init: knowledge base version control"],
                           check=True, capture_output=True)
        except subprocess.CalledProcessError:
            pass
    _ok({"status": "initialized", "base": base})


def cmd_check_duplicate(args: argparse.Namespace) -> None:
    base = args.base
    typ = args.type
    key = args.key
    idx_path = _index_path(base)
    index = _yaml_load(idx_path)
    section = TYPE_TO_INDEX_KEY.get(typ)
    if not section:
        _err(f"Unknown type: {typ}")
    key_field = TYPE_TO_KEY_FIELD.get(typ, "name")
    items = index.get(section, [])
    for item in items:
        if item.get(key_field) == key:
            file_path = os.path.join(base, item.get("file", ""))
            preview = ""
            if os.path.exists(file_path):
                with open(file_path, "r", encoding="utf-8") as f:
                    preview = f.read()[:500]
            _ok({
                "exists": True,
                "file": item.get("file"),
                "version": item.get("version", 1),
                "content_preview": preview,
            })
    _ok({"exists": False})


def cmd_render_template(args: argparse.Namespace) -> None:
    base = args.base
    typ = args.type
    try:
        data = json.loads(args.data)
    except json.JSONDecodeError as e:
        _err(f"Invalid JSON data: {e}")
    renderer = RENDERERS.get(typ)
    if not renderer:
        _err(f"Unknown type: {typ}")
    print(renderer(data))


def cmd_write_entry(args: argparse.Namespace) -> None:
    base = args.base
    typ = args.type
    try:
        data = json.loads(args.data)
    except json.JSONDecodeError as e:
        _err(f"Invalid JSON data: {e}")
    source = args.source or "unknown"
    dry_run = args.dry_run

    renderer = RENDERERS.get(typ)
    if not renderer:
        _err(f"Unknown type: {typ}")

    dir_name = TYPE_TO_DIR.get(typ)
    section = TYPE_TO_INDEX_KEY.get(typ)
    key_field = TYPE_TO_KEY_FIELD.get(typ, "name")
    key_value = data.get(key_field, "")

    # join-pattern 自动生成 name（基于 left_table 和 right_table）
    if typ == "join-pattern" and not key_value:
        left = data.get("left_table", "unknown")
        right = data.get("right_table", "unknown")
        key_value = f"{left}-join-{right}"
        data[key_field] = key_value

    if not key_value:
        _err(f"Missing key field '{key_field}' in data")

    if typ == "sql":
        filename = f"{key_value}.sql"
    else:
        filename = f"{key_value}.md"

    file_path = os.path.join(base, dir_name, filename)
    rel_path = f"{dir_name}/{filename}"

    existing = False
    old_version = 0
    idx_path = _index_path(base)
    index = _yaml_load(idx_path)
    items = index.get(section, [])
    for item in items:
        if item.get(key_field) == key_value:
            existing = True
            old_version = item.get("version", 1)
            break

    if existing:
        new_version = old_version + 1
        data["version"] = new_version
        changelog_entry = f"{source}: updated at {_today()}"
        data["changelog"] = data.get("changelog", [])
        if isinstance(data["changelog"], list):
            data["changelog"].append(changelog_entry)
        action = "updated"
    else:
        data["version"] = data.get("version", 1)
        data["changelog"] = [f"{source}: created at {_today()}"]
        action = "created"

    content = renderer(data)

    if dry_run:
        _ok({
            "action": action,
            "file": rel_path,
            "version": data.get("version"),
            "dry_run": True,
            "content_preview": content[:500],
        })

    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)

    new_entry = {
        "file": filename,
        key_field: key_value,
        "last_verified": data.get("last_verified", _today()),
        "version": data.get("version", 1),
        "deprecated": data.get("deprecated", False),
        "changelog_count": len(data.get("changelog", [])),
    }
    # 通用字段：大部分类型都有 description 和 tags
    if typ != "join-pattern":
        new_entry["description"] = data.get("description", "")
    if typ != "join-pattern":
        new_entry["tags"] = data.get("tags", [])
    if typ == "table":
        new_entry["database"] = data.get("database", "")
        new_entry["key_fields"] = data.get("key_fields", [])
        new_entry["partition"] = data.get("partition", "")
        new_entry["related_tables"] = data.get("related_tables", [])
    elif typ == "sql":
        new_entry["depends_on"] = data.get("depends_on", [])
        new_entry["params"] = data.get("params", [])
        new_entry["output_fields"] = data.get("output_fields", [])
        new_entry["level"] = data.get("level", "L3")
        new_entry["has_interpretation"] = bool(data.get("interpretation"))
    elif typ == "join-pattern":
        new_entry["name"] = data.get("name", "")
        new_entry["left_table"] = data.get("left_table", "")
        new_entry["right_table"] = data.get("right_table", "")
        new_entry["join_key"] = data.get("join_key", "")
        new_entry["cardinality"] = data.get("cardinality", "")
        new_entry["verified"] = data.get("verified", False)
        new_entry["verification_method"] = data.get("verification_method", "")
        new_entry["risks"] = data.get("risks", [])
        new_entry["recommended_join_type"] = data.get("recommended_join_type", "LEFT JOIN")
        new_entry["note"] = data.get("note", "")
    elif typ == "metric":
        new_entry["name"] = data.get("name", "")
        new_entry["granularity"] = data.get("granularity", "day")
        new_entry["dimensions"] = data.get("dimensions", [])
        new_entry["related_tables"] = data.get("related_tables", [])
        new_entry["cases"] = data.get("cases", [])
    elif typ == "template":
        new_entry["type"] = data.get("type", "adhoc")
        new_entry["typical_metrics"] = data.get("typical_metrics", [])
        new_entry["typical_dimensions"] = data.get("typical_dimensions", [])
    elif typ == "case":
        new_entry["type"] = data.get("type", "adhoc")
        new_entry["name"] = data.get("name", "")
        new_entry["metrics_used"] = data.get("metrics_used", [])
        new_entry["tables_used"] = data.get("tables_used", [])
        new_entry["related_task"] = data.get("related_task", "")
        new_entry["key_findings"] = data.get("key_findings", [])[:3]
    elif typ == "anti-pattern":
        new_entry["severity"] = data.get("severity", "medium")
        new_entry["related_metrics"] = data.get("related_metrics", [])
        new_entry["related_cases"] = data.get("related_cases", [])
    elif typ == "domain-knowledge":
        new_entry["name"] = data.get("name", "")
        new_entry["description"] = data.get("description", "")
        new_entry["tags"] = data.get("tags", [])
        new_entry["category"] = data.get("category", "")

    found = False
    for i, item in enumerate(items):
        if item.get(key_field) == key_value:
            items[i] = new_entry
            found = True
            break
    if not found:
        items.append(new_entry)

    index[section] = items
    _yaml_dump(index, idx_path)

    commit_hash = _git_commit(base, f"{source}: {action} {key_value} (v{data.get('version', 1)})")

    _ok({
        "action": action,
        "file": rel_path,
        "version": data.get("version", 1),
        "commit": commit_hash,
    })


def cmd_update_entry(args: argparse.Namespace) -> None:
    base = args.base
    file_rel = args.file
    try:
        data = json.loads(args.data)
    except json.JSONDecodeError as e:
        _err(f"Invalid JSON data: {e}")
    source = args.source or "unknown"

    file_path = os.path.join(base, file_rel)
    if not os.path.exists(file_path):
        _err(f"File not found: {file_rel}")

    with open(file_path, "r", encoding="utf-8") as f:
        old_content = f.read()

    fm_match = re.match(r'^---\n(.*?)\n---\n', old_content, re.DOTALL)
    if not fm_match:
        _err("Cannot parse frontmatter from existing file")

    old_fm_text = fm_match.group(1)
    old_data: Dict[str, Any] = {}
    for line in old_fm_text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" in line:
            k, v = line.split(":", 1)
            old_data[k.strip()] = _yaml_val(v.strip())

    merged = dict(old_data)
    merged.update(data)

    old_version = merged.get("version", 1)
    if isinstance(old_version, int):
        merged["version"] = old_version + 1
    else:
        merged["version"] = 2

    changelog = merged.get("changelog", [])
    if not isinstance(changelog, list):
        changelog = []
    changelog.append(f"{source}: updated at {_today()}")
    merged["changelog"] = changelog

    dir_part = file_rel.split("/")[0]
    type_map = {v: k for k, v in TYPE_TO_DIR.items()}
    typ = type_map.get(dir_part)
    if not typ:
        _err(f"Cannot determine type from path: {file_rel}")

    renderer = RENDERERS.get(typ)
    if not renderer:
        _err(f"No renderer for type: {typ}")

    new_content = renderer(merged)

    # 提取新 frontmatter 和 body
    new_fm_match = re.match(r'^---\n(.*?)\n---\n', new_content, re.DOTALL)
    if new_fm_match:
        new_body = new_content[new_fm_match.end():]
    else:
        new_body = new_content

    # 保存旧 body（frontmatter 之后的内容）
    old_body = old_content[fm_match.end():]

    # 对于 table 类型：如果 data 中有 profile，保留旧 body 并替换 profile section
    if typ == "table" and "profile" in data:
        # 从新 body 中提取 profile section
        profile_match = re.search(r'(?:\n|^)## 数据特征.*?(?=(?:\n## |$))', new_body, re.DOTALL)
        if profile_match:
            new_profile = profile_match.group(0)
            # 从旧 body 中删除旧的 profile section
            old_body = re.sub(r'(?:\n|^)## 数据特征.*?(?=(?:\n## |$))', '', old_body, flags=re.DOTALL)
            # 追加新的 profile section 到 body 末尾
            old_body = old_body.rstrip() + "\n\n" + new_profile + "\n"

    # 拼接：新 frontmatter + 保留的 body
    if new_fm_match:
        final_content = new_content[:new_fm_match.end()] + old_body
    else:
        final_content = new_content

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(final_content)

    section = TYPE_TO_INDEX_KEY.get(typ)
    key_field = TYPE_TO_KEY_FIELD.get(typ)
    idx_path = _index_path(base)
    index = _yaml_load(idx_path)
    items = index.get(section, [])
    for item in items:
        if item.get("file") == os.path.basename(file_rel):
            item["version"] = merged["version"]
            item["last_verified"] = _today()
            item["changelog_count"] = len(merged.get("changelog", []))
            if "deprecated" in data:
                item["deprecated"] = data["deprecated"]
            if "description" in data:
                item["description"] = data["description"]
            if "tags" in data:
                item["tags"] = data["tags"]
            break
    index[section] = items
    _yaml_dump(index, idx_path)

    commit_hash = _git_commit(base, f"{source}: update {merged.get(key_field, '')} (v{merged['version']})")

    _ok({
        "action": "updated",
        "file": file_rel,
        "version": merged["version"],
        "commit": commit_hash,
    })


def cmd_git_commit(args: argparse.Namespace) -> None:
    base = args.base
    message = args.message
    commit_hash = _git_commit(base, message)
    if commit_hash:
        _ok({"committed": True, "hash": commit_hash})
    else:
        _ok({"committed": False, "reason": "no git repository"})


def cmd_list(args: argparse.Namespace) -> None:
    base = args.base
    typ = args.type
    idx_path = _index_path(base)
    index = _yaml_load(idx_path)
    if typ:
        section = TYPE_TO_INDEX_KEY.get(typ)
        if section:
            _ok({"type": typ, "items": index.get(section, [])})
        else:
            _err(f"Unknown type: {typ}")
    else:
        result = {}
        for section in ["tables", "sql-patterns", "join-patterns", "metrics", "analysis-templates", "cases", "anti-patterns", "domain-knowledge"]:
            result[section] = index.get(section, [])
        _ok(result)


def cmd_show(args: argparse.Namespace) -> None:
    base = args.base
    file_rel = args.file
    file_path = os.path.join(base, file_rel)
    if not os.path.exists(file_path):
        _err(f"File not found: {file_rel}")
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()
    _ok({"file": file_rel, "content": content})


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description="Data Analysis Knowledge Base Toolkit")
    parser.add_argument("--base", default=os.getcwd(), help="Knowledge base root path")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("init", help="Initialize knowledge base directories and index.yaml")

    p_dup = sub.add_parser("check-duplicate", help="Check if an entry already exists")
    p_dup.add_argument("--type", required=True, choices=list(TYPE_TO_DIR.keys()))
    p_dup.add_argument("--key", required=True, help="Key value to check")

    p_render = sub.add_parser("render-template", help="Render a template from structured data")
    p_render.add_argument("--type", required=True, choices=list(TYPE_TO_DIR.keys()))
    p_render.add_argument("--data", required=True, help="JSON string of template data")

    p_write = sub.add_parser("write-entry", help="Write a new or updated entry")
    p_write.add_argument("--type", required=True, choices=list(TYPE_TO_DIR.keys()))
    p_write.add_argument("--data", required=True, help="JSON string of entry data")
    p_write.add_argument("--source", default="unknown", help="Source for changelog")
    p_write.add_argument("--dry-run", action="store_true", help="Preview without writing")

    p_update = sub.add_parser("update-entry", help="Update an existing entry by merging data")
    p_update.add_argument("--file", required=True, help="Relative path to entry file")
    p_update.add_argument("--data", required=True, help="JSON string of update data")
    p_update.add_argument("--source", default="unknown")

    p_git = sub.add_parser("git-commit", help="Git add and commit")
    p_git.add_argument("--message", required=True)

    p_list = sub.add_parser("list", help="List knowledge base entries")
    p_list.add_argument("--type", choices=list(TYPE_TO_DIR.keys()))

    p_show = sub.add_parser("show", help="Show a knowledge file content")
    p_show.add_argument("--file", required=True)

    args = parser.parse_args()

    if args.command == "init":
        cmd_init(args)
    elif args.command == "check-duplicate":
        cmd_check_duplicate(args)
    elif args.command == "render-template":
        cmd_render_template(args)
    elif args.command == "write-entry":
        cmd_write_entry(args)
    elif args.command == "update-entry":
        cmd_update_entry(args)
    elif args.command == "git-commit":
        cmd_git_commit(args)
    elif args.command == "list":
        cmd_list(args)
    elif args.command == "show":
        cmd_show(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
