# mathfacts —— 串珠算术

新的基础口算模块。题目不使用故事，只显示两种颜色的珠子数量，例如：

> 红色 2 颗 + 蓝色 3 颗，一共有几颗？

## 组合分组

每个“第一个数”是一组，只保留两数之和不超过 10 的组合：

| 组 | 组合 | 题数 |
| --- | --- | --- |
| 1 + x | 1+1 ～ 1+9 | 9 |
| 2 + x | 2+2 ～ 2+8 | 7 |
| 3 + x | 3+3 ～ 3+7 | 5 |
| 4 + x | 4+4 ～ 4+6 | 3 |
| 5 + x | 5+5 | 1 |

共 25 个无序组合。交换加数（如 `3+5` 与 `5+3`）不重复出题。

页面的组合下拉框显示 `1 + x`、`2 + x` … `5 + x`，并标出每组题数。
每组题目固定用红色珠子表示第一个数、黄色珠子表示第二个数。

页面的主按钮是“下一题”：在当前组内按顺序前进，最后一题之后回到第一题。
通用 `/random` 接口仍然保留；顺序播放由模块自己的 `/next` 接口负责。

## 接口与端口

单独运行：

```bash
python -m games.mathfacts.api
```

默认端口为 `8080`。接口包括：

- `GET /api/mathfacts/levels`
- `GET /api/mathfacts/puzzles?level=1`
- `GET /api/mathfacts/puzzles/{id}`
- `GET /api/mathfacts/random?level=1&exclude=1-2`
- `GET /api/mathfacts/next?level=1&after=1-2`
