"""串珠算术的固定组合池。

每个组合只保留第一个加数不大于第二个加数的一种写法，并且两数之和不超过
10。第 1 组专门练习凑 10，第 2 组练习相同加数；其余按第一个加数分组，
从 1+x 到 4+x，共 6 组 26 个题目位置。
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
    2: "相同加数",
    3: "1 + x",
    4: "2 + x",
    5: "3 + x",
    6: "4 + x",
}

# 5+5 同时属于“凑10”和“相同加数”。
LEVELS: Dict[int, List[Tuple[int, int]]] = {
    1: [(1, 9), (2, 8), (3, 7), (4, 6), (5, 5)],
    2: [(1, 1), (2, 2), (3, 3), (4, 4), (5, 5)],
    3: [(1, second) for second in range(2, 9)],
    4: [(2, second) for second in range(3, 8)],
    5: [(3, second) for second in range(4, 7)],
    6: [(4, 5)],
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
        base = "%d-%d" % (self.left, self.right)
        first_level = next(
            level for level in sorted(LEVELS)
            if (self.left, self.right) in LEVELS[level]
        )
        return base if self.level == first_level else "%s-%d" % (base, self.level)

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
        parts = [int(part) for part in fact_id.split("-")]
    except (TypeError, ValueError):
        raise LookupError("没有这个组合：%s" % fact_id)
    if len(parts) == 2:
        left, right = parts
        for level, pairs in LEVELS.items():
            if (left, right) in pairs:
                return Fact(level, left, right)
    elif len(parts) == 3:
        left, right, level = parts
        if (left, right) in LEVELS.get(level, []):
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
