"""Эвристический бот без поиска вглубь.

Каждый легальный ход оценивается по простым признакам:
снятые камни, спасение своих групп в атари, атари чужим
группам, количество свобод у своей группы, самоаты,
близость к существующим камням. На старте партии добавляется
бонус за углы и боковые линии. Уровни сложности отличаются
шумом в оценке и шириной выбора.
"""

from __future__ import annotations

import random

from ..engine.core import EMPTY, Point, other
from ..engine.game import Game

LEVELS: dict[str, dict] = {
    "easy": {"noise": 8.0, "top": 6},
    "medium": {"noise": 2.0, "top": 3},
    "hard": {"noise": 0.2, "top": 1},
}


def choose_move(
    game: Game,
    level: str = "medium",
    rng: random.Random | None = None,
) -> Point | None:
    """Выбрать ход для game.turn. None — пас (нет легальных ходов)."""
    rng = rng or random
    cfg = LEVELS.get(level, LEVELS["medium"])
    scored: list[tuple[float, Point]] = []
    for point in _candidates(game):
        captured = game.analyze_move(point)
        if captured is None:
            continue
        score = _evaluate(game, point, captured)
        score += rng.uniform(0.0, cfg["noise"])
        scored.append((score, point))
    if not scored:
        return None
    scored.sort(key=lambda item: item[0], reverse=True)
    top = scored[: cfg["top"]]
    return rng.choice(top)[1]


def hint(game: Game, rng: random.Random | None = None) -> Point | None:
    """Ход-подсказка для текущего игрока (точная оценка, без шума)."""
    return choose_move(game, level="hard", rng=rng)


def _candidates(game: Game) -> list[Point]:
    size = game.size
    return [
        Point(r, c)
        for r in range(size)
        for c in range(size)
        if game.board.cells[r * size + c] == EMPTY
    ]


def _evaluate(game: Game, point: Point, captured: list[int]) -> float:
    board = game.board
    idx = board.index(point)
    color = game.turn
    enemy = other(color)
    score = 15.0 * len(captured)

    saved_atari = False
    for nb in board.neighbors(idx):
        if board.cells[nb] == color:
            _, libs = board.group_at(nb)
            if len(libs) == 1:
                saved_atari = True

    # симуляция хода, чтобы посмотреть на результат и откатить его
    board.cells[idx] = color
    for s in captured:
        board.cells[s] = EMPTY
    _, own_libs = board.group_at(idx)
    enemy_libs: dict[frozenset[int], int] = {}
    for nb in board.neighbors(idx):
        if board.cells[nb] == enemy:
            stones, libs = board.group_at(nb)
            enemy_libs[frozenset(stones)] = len(libs)
    for s in captured:
        board.cells[s] = enemy
    board.cells[idx] = EMPTY

    if saved_atari:
        score += 12.0
    score += min(len(own_libs), 5) * 0.8
    if len(own_libs) == 1 and not captured:
        score -= 20.0  # самоаты
    for libs in enemy_libs.values():
        if libs == 1:
            score += 6.0  # атари противнику
    score += 1.5 if _near_stones(board, idx, radius=2) else -1.0
    if len(game.records) < 10:
        score += _opening_bonus(board.size, point)
    return score


def _near_stones(board, idx: int, radius: int) -> bool:
    size = board.size
    row, col = divmod(idx, size)
    for r in range(max(0, row - radius), min(size, row + radius + 1)):
        for c in range(max(0, col - radius), min(size, col + radius + 1)):
            if board.cells[r * size + c] != EMPTY:
                return True
    return False


def _opening_bonus(size: int, point: Point) -> float:
    r, c = point.row, point.col
    bonus = 0.0
    edge = min(r, c, size - 1 - r, size - 1 - c)
    if 2 <= edge <= 4:
        bonus += 1.0  # третья-четвёртая линия
    star = 2 if size <= 9 else 3
    for s in (star, size - 1 - star):
        if abs(r - s) <= 1 and abs(c - s) <= 1:
            bonus += 1.0  # район звёздной точки
    return bonus
