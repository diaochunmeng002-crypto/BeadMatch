"""串珠算术的固定组合池。

每个组合只保留第一个加数不大于第二个加数的一种写法，并且两数之和不超过
10。第一加数相同的一组就是同一个练习组：从 1+x 到 5+x，共 5 组 25 个组合。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

COLOR_NAMES = {
    "R": "红色",
    "Y": "黄色",
}
COLOR_EMOJI = {
    "R": "🔴",
    "Y": "🟡",
}

LEVELS: Dict[int, List[Tuple[int, int]]] = {
    first: [(first, second) for second in range(first, 11 - first)]
    for first in range(1, 6)
}


@dataclass(frozen=True)
class Fact:
    """一个无序加法组合；固定红色作第一堆、黄色作第二堆。"""

    left: int
    right: int

    @property
    def first_color(self) -> str:
        return "R"

    @property
    def second_color(self) -> str:
        return "Y"

    @property
    def id(self) -> str:
        return "%d-%d" % (self.left, self.right)

    @property
    def level(self) -> int:
        return self.left

    @property
    def total(self) -> int:
        return self.left + self.right


def all_facts() -> List[Fact]:
    out: List[Fact] = []
    for first in range(1, 6):
        for left, right in LEVELS[first]:
            out.append(Fact(left, right))
    return out


def facts_for_level(level: int) -> List[Fact]:
    if level not in LEVELS:
        raise LookupError("没有 %s 开头的组合" % level)
    return [Fact(left, right) for left, right in LEVELS[level]]


def list_levels() -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    for first in range(1, 6):
        last = max(right for _, right in LEVELS[first])
        span = ("%d+%d" % (first, first)
                if first == last
                else "%d+%d～%d+%d" % (first, first, first, last))
        rows.append({
            "level": first,
            "name": "%d + x" % first,
            "range": span,
            "count": len(LEVELS[first]),
        })
    return rows


def load_fact(fact_id: str) -> Fact:
    try:
        left, right = (int(part) for part in fact_id.split("-", 1))
    except (TypeError, ValueError):
        raise LookupError("没有这个组合：%s" % fact_id)
    if left not in LEVELS or (left, right) not in LEVELS[left]:
        raise LookupError("没有这个组合：%s" % fact_id)
    return Fact(left, right)


def fact_payload(fact: Fact) -> Dict[str, object]:
    """只给珠子数量和最简单的问法，不添加故事或角色。"""
    return {
        "id": fact.id,
        "level": fact.level,
        "level_name": "%d + x" % fact.level,
        "left": fact.left,
        "right": fact.right,
        "task": "add",
        "task_cn": "合起来",
        "participants": [
            {
                "color": fact.first_color,
                "name": COLOR_NAMES[fact.first_color],
                "cn": COLOR_NAMES[fact.first_color][0],
                "emoji": COLOR_EMOJI[fact.first_color],
                "count": fact.left,
            },
            {
                "color": fact.second_color,
                "name": COLOR_NAMES[fact.second_color],
                "cn": COLOR_NAMES[fact.second_color][0],
                "emoji": COLOR_EMOJI[fact.second_color],
                "count": fact.right,
            },
        ],
        "beads": fact.total,
        "colors": 2,
        "rule": "%s %d 颗 + %s %d 颗，一共有几颗？" % (
            COLOR_NAMES[fact.first_color],
            fact.left,
            COLOR_NAMES[fact.second_color],
            fact.right,
        ),
        "answer": str(fact.total),
        "answer_value": fact.total,
    }
