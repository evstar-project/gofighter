"""Базовые структуры: точки на доске и сама доска."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

EMPTY = 0
BLACK = 1
WHITE = 2


def other(color: int) -> int:
    """Вернуть противоположный цвет."""
    return BLACK + WHITE - color


@dataclass(frozen=True, order=True)
class Point:
    """Пересечение: row — строка сверху (0), col — столбец слева (0)."""

    row: int
    col: int

    def __str__(self) -> str:
        return f"{self.row},{self.col}"


class Board:
    """Доска размера size×size. Клетки хранятся в плоском списке."""

    def __init__(self, size: int):
        if size < 2 or size > 25:
            raise ValueError(f"недопустимый размер доски: {size}")
        self.size = size
        self.cells: list[int] = [EMPTY] * (size * size)

    def index(self, point: Point) -> int:
        return point.row * self.size + point.col

    def point(self, idx: int) -> Point:
        row, col = divmod(idx, self.size)
        return Point(row, col)

    def on_board(self, point: Point) -> bool:
        return 0 <= point.row < self.size and 0 <= point.col < self.size

    def get(self, point: Point) -> int:
        return self.cells[self.index(point)]

    def neighbors(self, idx: int) -> Iterator[int]:
        """Индексы соседних пересечений (до 4-х)."""
        size = self.size
        row, col = divmod(idx, size)
        if row > 0:
            yield idx - size
        if row < size - 1:
            yield idx + size
        if col > 0:
            yield idx - 1
        if col < size - 1:
            yield idx + 1

    def group_at(self, idx: int) -> tuple[set[int], set[int]]:
        """Вернуть (камни группы, свободы группы) для клетки idx.
        Клетка должна быть непустой."""
        color = self.cells[idx]
        stones = {idx}
        liberties: set[int] = set()
        stack = [idx]
        while stack:
            cur = stack.pop()
            for nb in self.neighbors(cur):
                value = self.cells[nb]
                if value == EMPTY:
                    liberties.add(nb)
                elif value == color and nb not in stones:
                    stones.add(nb)
                    stack.append(nb)
        return stones, liberties

    def count(self, color: int) -> int:
        return self.cells.count(color)

    def snapshot(self) -> tuple[int, ...]:
        return tuple(self.cells)

    def load(self, cells: list[int] | tuple[int, ...]) -> None:
        if len(cells) != len(self.cells):
            raise ValueError("размер позиции не совпадает с доской")
        self.cells[:] = cells

    def __str__(self) -> str:
        char = {EMPTY: ".", BLACK: "X", WHITE: "O"}
        return "\n".join(
            "".join(char[c] for c in self.cells[r * self.size : (r + 1) * self.size])
            for r in range(self.size)
        )
