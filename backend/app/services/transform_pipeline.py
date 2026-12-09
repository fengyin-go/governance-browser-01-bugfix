"""转换流水线 DAG 图服务：生成节点、边示例结构与流转规则。

图的依赖关系有两个来源：

1. 步骤登记时填写的「依赖步骤」（可以是步骤 id、步骤序号或步骤名称，支持
   逗号/顿号/分号/空白分隔，也兼容「步骤三」这类中文数字）；
2. 没有可解析的显式依赖时，按登记顺序把相邻步骤串成链，保证流水线
   「上一步 -> 下一步」的完整依赖始终可见。

关系清单导出以这里构建的图为唯一口径，冻结后不再随后续登记变化。
"""
from __future__ import annotations

import re
from typing import Any

from app.store import store

MODULE = "transform_pipeline"
LIST_FIELDS = ["步骤序号", "步骤名称", "输入字段", "转换逻辑", "输出字段", "依赖步骤", "失败策略"]
REQUIRED_FIELDS = ["步骤序号", "步骤名称", "输入字段"]
STATUS_ORDER = ["草稿", "已测试", "已生效", "已废弃"]

# 动作 -> 目标状态。测试与启用是一条真实生命周期：
# 登记后为草稿；测试通过进入已测试；启用后进入已生效；废弃后进入已废弃。
ACTION_RULES = {
    "测试步骤": "已测试",
    "启用步骤": "已生效",
    "废弃步骤": "已废弃",
}
# 允许的状态流转；重复执行同一动作时给出可读说明而不是静默改状态。
ACTION_TRANSITIONS: dict[str, set[str]] = {
    "测试步骤": {"草稿", "已测试"},
    "启用步骤": {"草稿", "已测试"},
    "废弃步骤": {"草稿", "已测试", "已生效"},
}
NEGATIVE_ACTIONS = []

_CN_NUM = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
           "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
_SPLIT_RE = re.compile(r"[,，、;；\s/|]+")
_INT_RE = re.compile(r"\d+")


def csv_cell(value: Any) -> str:
    text = str(value) if value is not None else ""
    if text and text[0] in "=+-@":
        text = "'" + text
    return '"' + text.replace('"', '""') + '"'


def _cn_number(token: str) -> int | None:
    token = token.strip()
    if token in _CN_NUM:
        return _CN_NUM[token]
    if token.startswith("十"):
        rest = token[1:]
        return 10 + (_CN_NUM.get(rest, 0) if rest else 0)
    if "十" in token:
        left, _, right = token.partition("十")
        tens = _CN_NUM.get(left, 1)
        ones = _CN_NUM.get(right, 0) if right else 0
        return tens * 10 + ones
    return None


def _reference_ids(raw: Any, rows_by_id: dict[int, dict[str, Any]],
                   by_serial: dict[str, int], by_name: dict[str, int]) -> list[int]:
    """把「依赖步骤」文本解析成已存在的其它步骤 id，去重保序。"""
    if raw is None:
        return []
    text = str(raw).strip()
    if not text:
        return []
    resolved: list[int] = []
    seen: set[int] = set()

    def add(nid: int | None) -> None:
        if nid is None or nid not in rows_by_id or nid in seen:
            return
        seen.add(nid)
        resolved.append(nid)

    for token in _SPLIT_RE.split(text):
        if not token:
            continue
        # 精确匹配步骤序号 / 步骤名称（如「转换流水线样例3」）。
        if token in by_serial:
            add(by_serial[token])
            continue
        if token in by_name:
            add(by_name[token])
            continue
        cn = _cn_number(token)
        if cn is not None:
            add(cn)
        # 抽取阿拉伯数字：兼容「3」「STEP-3」「步骤3」「样例3」等写法。
        numbers = _INT_RE.findall(token)
        if numbers:
            add(int(numbers[-1]))
    return resolved


def build_graph(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """根据模块行构建 {nodes, edges}，边包含顺序链与显式依赖。"""
    nodes: list[dict[str, Any]] = []
    rows_by_id: dict[int, dict[str, Any]] = {}
    by_serial: dict[str, int] = {}
    by_name: dict[str, int] = {}

    for i, row in enumerate(rows):
        nid = int(row.get("id", i + 1))
        rows_by_id[nid] = row
        serial = str(row.get("步骤序号") or "").strip()
        name = str(row.get("步骤名称") or serial or f"转换步骤 {nid}").strip()
        if serial:
            by_serial.setdefault(serial, nid)
        if name:
            by_name.setdefault(name, nid)
        node = {
            "id": nid,
            "name": name,
            "status": str(row.get("status", STATUS_ORDER[0])),
            "依赖步骤原文": str(row.get("依赖步骤", "") or ""),
        }
        for key, value in row.items():
            if key not in ("id", "status", "pending", "abnormal"):
                node[key] = value if value is not None else ""
        nodes.append(node)

    edges: list[dict[str, Any]] = []
    edge_keys: set[tuple[int, int]] = set()

    def add_edge(source: int, target: int, label: str = "依赖", source_kind: str = "chain") -> None:
        if source == target:
            return
        key = (source, target)
        if key in edge_keys:
            return
        edge_keys.add(key)
        edges.append({"from": source, "to": target, "label": label, "source": source_kind})

    # 基线：按登记顺序的相邻依赖链，保证完整流水线依赖不断链。
    for prev, nxt in zip(nodes, nodes[1:]):
        add_edge(prev["id"], nxt["id"], "依赖", "chain")

    # 叠加显式声明的依赖（解析不到或指向自身的引用忽略）。
    for node in nodes:
        row = rows_by_id[node["id"]]
        for dep_id in _reference_ids(row.get("依赖步骤"), rows_by_id, by_serial, by_name):
            add_edge(dep_id, node["id"], "依赖", "explicit")

    return {"nodes": nodes, "edges": edges}


class TransformPipelineService:
    def get_graph(self) -> dict[str, Any]:
        return build_graph(store.rows(MODULE))

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(MODULE, entry_id)

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [f for f in REQUIRED_FIELDS if not str(values.get(f) or "").strip()]
        if missing:
            return None, missing
        rows = store.rows(MODULE)
        entry = {"id": max((int(r.get("id", 0)) for r in rows), default=0) + 1}
        # 持久化全部流水线字段，依赖步骤等字段才能参与图构建与清单快照。
        for field in LIST_FIELDS:
            entry[field] = str(values.get(field) or "").strip()
        entry["status"] = STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(MODULE, entry_id)
        if entry is None:
            return None, f"转换步骤 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于转换流水线可执行范围"
        current = str(entry.get("status", STATUS_ORDER[0]))
        target = ACTION_RULES[action]
        allowed = ACTION_TRANSITIONS.get(action, set(STATUS_ORDER))
        if current == target:
            return entry, f"转换步骤已处于「{target}」状态，无需重复{action}"
        if current not in allowed:
            return None, f"转换步骤当前状态为「{current}」，不能执行「{action}」（需先到达 {'、'.join(sorted(allowed))}）"
        entry["status"] = target
        entry["pending"] = target not in ("已生效", "已废弃")
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        return entry, f"转换步骤已{action}，当前状态：{target}"

    def raw_data(self) -> tuple[list[dict], list[dict]]:
        g = self.get_graph()
        return g["nodes"], g["edges"]


service = TransformPipelineService()
