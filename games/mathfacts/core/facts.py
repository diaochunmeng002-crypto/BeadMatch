"""串珠算术的固定组合池。

每个组合只保留第一个加数不大于第二个加数的一种写法，并且两数之和不超过
10。第 1 组专门练习凑 10；其余按第一个加数分组，从 1+x 到 4+x，
共 5 组 25 个组合。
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

LEVEL_NAMES = {
    1: "凑10",
    2: "1 + x",
    3: "2 + x",
    4: "3 + x",
    5: "4 + x",
}

# 先学凑 10，再把其余组合按第一个加数分组。
# 原来的 5+x 只有 5+5 一道，抽进“凑10”后不再单独成组。
LEVELS: Dict[int, List[Tuple[int, int]]] = {
    1: [(1, 9), (2, 8), (3, 7), (4, 6), (5, 5)],
    2: [(1, second) for second in range(1, 9)],
    3: [(2, second) for second in range(2, 8)],
    4: [(3, second) for second in range(3, 7)],
    5: [(4, 4), (4, 5)],
}


@dataclass(frozen=True)
class Fact:
    """一个无序加法组合；固定红色作第一堆、黄色作第二堆。"""

    level: int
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
    def total(self) -> int:
        return self.left + self.right


def all_facts() -> List[Fact]:
    out: List[Fact] = []
    for level in sorted(LEVELS):
        for left, right in LEVELS[level]:
            out.append(Fact(level, left, right))
    return out


def facts_for_level(level: int) -> List[Fact]:
    if level not in LEVELS:
        raise LookupError("没有第 %s 难度" % level)
    return [Fact(level, left, right) for left, right in LEVELS[level]]


def list_levels() -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    for level in sorted(LEVELS):
        pairs = LEVELS[level]
        span = "、".join("%d+%d" % pair for pair in pairs)
        rows.append({
            "level": level,
            "name": LEVEL_NAMES[level],
            "range": span,
            "count": len(pairs),
        })
    return rows


def load_fact(fact_id: str) -> Fact:
    try:
        left, right = (int(part) for part in fact_id.split("-", 1))
    except (TypeError, ValueError):
        raise LookupError("没有这个组合：%s" % fact_id)
    for level, pairs in LEVELS.items():
        if (left, right) in pairs:
            return Fact(level, left, right)
    raise LookupError("没有这个组合：%s" % fact_id)


def fact_payload(fact: Fact) -> Dict[str, object]:
    """只给珠子数量和最简单的问法，不添加故事或角色。"""
    return {
        "id": fact.id,
        "level": fact.level,
        "level_name": LEVEL_NAMES[fact.level],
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
