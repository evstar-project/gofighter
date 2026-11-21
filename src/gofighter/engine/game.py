"""Партия в Го: правила захвата, ко, подсчёт очков.

Используются правила площади (китайский подсчёт): очки = камни +
окружённая пустота. Позиционное суперко: запрещён ход, воссоздающий
любую предыдущую позицию.
"""

from __future__ import annotations

from dataclasses import dataclass

from .core import BLACK, EMPTY, WHITE, Board, Point, other


class IllegalMoveError(Exception):
    """Поднимается при попытке сделать недопустимый ход."""


@dataclass
class MoveRecord:
    """Запись хода — достаточно данных для отката (undo)."""

    point: Point | None  # None — пас
    color: int
    captured: list[int]  # индексы снятых камней
    cells_before: tuple[int, ...]
    turn_before: int
    passes_before: int
    captures_before: tuple[int, int]


class Game:
    def __init__(self, size: int = 19, komi: float = 6.5):
        self.size = size
        self.komi = float(komi)
        self.board = Board(size)
        self.turn = BLACK
        self.records: list[MoveRecord] = []
        self._seen: set[tuple[int, ...]] = {self.board.snapshot()}
        self.captures: dict[int, int] = {BLACK: 0, WHITE: 0}
        self.consecutive_passes = 0
        self.is_over = False
        self.result: str | None = None

    # ------------------------------------------------------------------ ходы

    def analyze_move(self, point: Point) -> list[int] | None:
        """Проверить легальность хода, ничего не меняя.

        Возвращает список индексов камней, которые были бы сняты,
        или None, если ход недопустим (занято, самоубийство, ко).
        """
        if self.is_over:
            return None
        board = self.board
        if not board.on_board(point):
            return None
        idx = board.index(point)
        if board.cells[idx] != EMPTY:
            return None
        color = self.turn
        enemy = other(color)
        board.cells[idx] = color
        captured: list[int] = []
        for nb in board.neighbors(idx):
            if board.cells[nb] == enemy:
                stones, libs = board.group_at(nb)
                if not libs:
                    for s in stones:
                        board.cells[s] = EMPTY
                    captured.extend(stones)
        _, own_libs = board.group_at(idx)
        legal = bool(captured) or bool(own_libs)
        if legal and tuple(board.cells) in self._seen:
            legal = False  # позиционное суперко
        for s in captured:
            board.cells[s] = enemy
        board.cells[idx] = EMPTY
        return captured if legal else None

    def is_legal(self, point: Point) -> bool:
        return self.analyze_move(point) is not None

    def legal_moves(self) -> list[Point]:
        """Все легальные ходы (без паса)."""
        return [
            Point(r, c)
            for r in range(self.size)
            for c in range(self.size)
            if self.board.cells[r * self.size + c] == EMPTY and self.is_legal(Point(r, c))
        ]

    def play(self, point: Point | None) -> list[int]:
        """Сделать ход (None — пас). Возвращает список снятых камней."""
        if self.is_over:
            raise IllegalMoveError("партия уже завершена")
        if point is None:
            return self._do_pass()
        captured = self.analyze_move(point)
        if captured is None:
            raise IllegalMoveError(f"ход {point} недопустим")
        board = self.board
        idx = board.index(point)
        self._push_record(point, captured)
        color = self.turn
        board.cells[idx] = color
        for s in captured:
            board.cells[s] = EMPTY
        self.captures[color] += len(captured)
        self._finish_move()
        return captured

    def _do_pass(self) -> list[int]:
        self._push_record(None, [])
        self.consecutive_passes += 1
        if self.consecutive_passes >= 2:
            self.is_over = True
            self.result = self._format_result()
        self._finish_move()
        return []

    def _push_record(self, point: Point | None, captured: list[int]) -> None:
        self.records.append(
            MoveRecord(
                point=point,
                color=self.turn,
                captured=captured,
                cells_before=self.board.snapshot(),
                turn_before=self.turn,
                passes_before=self.consecutive_passes,
                captures_before=(self.captures[BLACK], self.captures[WHITE]),
            )
        )

    def _finish_move(self) -> None:
        self._seen.add(self.board.snapshot())
        self.turn = other(self.turn)

    def undo(self) -> bool:
        """Откатить последний ход. Возвращает False, если откатывать нечего."""
        if not self.records:
            return False
        rec = self.records.pop()
        self._seen.discard(self.board.snapshot())
        self.board.load(rec.cells_before)
        self.turn = rec.turn_before
        self.consecutive_passes = rec.passes_before
        self.captures[BLACK], self.captures[WHITE] = rec.captures_before
        self.is_over = False
        self.result = None
        return True

    # --------------------------------------------------------------- подсчёт

    def score(self) -> dict[int, float]:
        """Очки по правилам площади. Белым добавляется коми."""
        board = self.board
        black = white = 0
        visited: set[int] = set()
        for idx, value in enumerate(board.cells):
            if value == BLACK:
                black += 1
            elif value == WHITE:
                white += 1
            elif idx not in visited:
                region, borders = self._empty_region(idx, visited)
                if borders == {BLACK}:
                    black += len(region)
                elif borders == {WHITE}:
                    white += len(region)
        return {BLACK: float(black), WHITE: float(white) + self.komi}

    def _empty_region(self, idx: int, visited: set[int]) -> tuple[set[int], set[int]]:
        board = self.board
        region = {idx}
        borders: set[int] = set()
        visited.add(idx)
        stack = [idx]
        while stack:
            cur = stack.pop()
            for nb in board.neighbors(cur):
                value = board.cells[nb]
                if value == EMPTY and nb not in visited:
                    visited.add(nb)
                    region.add(nb)
                    stack.append(nb)
                elif value in (BLACK, WHITE):
                    borders.add(value)
        return region, borders

    def _format_result(self) -> str:
        scores = self.score()
        diff = scores[BLACK] - scores[WHITE]
        if abs(diff) < 1e-9:
            return "0"
        winner = "B" if diff > 0 else "W"
        return f"{winner}+{abs(diff):g}"

    def resign(self, color: int) -> None:
        """Сдаться: победа противника по досрочному итогу."""
        if self.is_over:
            raise IllegalMoveError("партия уже завершена")
        self.is_over = True
        self.result = f"{'W' if color == BLACK else 'B'}+R"

    def lose_on_time(self, color: int) -> None:
        """Проигрыш по времени."""
        if not self.is_over:
            self.is_over = True
            self.result = f"{'W' if color == BLACK else 'B'}+T"

    # ----------------------------------------------------------------- прочее

    @property
    def move_number(self) -> int:
        return len(self.records) + 1

    def handicap_setup(self, points: list[Point]) -> None:
        """Постановка форовых камней до начала партии (чёрные)."""
        self.apply_setup(points, [])

    def apply_setup(self, black: list[Point], white: list[Point]) -> None:
        """Установочные камни (фора или загрузка из SGF) до первого хода."""
        if self.records:
            raise IllegalMoveError("установка камней возможна до первого хода")
        for p in black:
            self.board.cells[self.board.index(p)] = BLACK
        for p in white:
            self.board.cells[self.board.index(p)] = WHITE
        self._seen = {self.board.snapshot()}
