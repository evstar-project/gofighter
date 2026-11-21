"""Игровая сцена: доска, панель, взаимодействие с игрой, ботом и сетью."""

from __future__ import annotations

import random
from datetime import datetime
from pathlib import Path

import pygame

from .. import sgf
from ..bot import choose_move, hint
from ..engine.core import BLACK, WHITE, Point, other
from ..engine.game import Game, IllegalMoveError
from ..timer import MatchTimer
from . import theme
from .common import GameConfig
from .widgets import Button

HOSHI = {
    9: [(2, 2), (2, 6), (6, 2), (6, 6), (4, 4)],
    13: [(3, 3), (3, 9), (9, 3), (9, 9), (6, 6)],
    19: [(r, c) for r in (3, 9, 15) for c in (3, 9, 15)],
}
COORD_LETTERS = "ABCDEFGHJKLMNOPQRST"
SAVES_DIR = Path("saves")


class GameScene:
    def __init__(self, config: GameConfig, peer=None, net_role: str | None = None):
        self.config = config
        self.game = Game(config.size, config.komi)
        self.peer = peer
        self.net_role = net_role  # "host" | "guest" | None
        self.my_color = BLACK if net_role == "host" else WHITE
        if config.mode == "net":
            if net_role == "host":
                config.black_name, config.white_name = "Вы", "Соперник"
            else:
                config.black_name, config.white_name = "Соперник", "Вы"
        self.timer = MatchTimer(config.clock) if config.clock else None
        self.rng = random.Random()

        self.next = None
        self.time = 0.0
        self.hover: Point | None = None
        self.hint_point: Point | None = None
        self.hint_until = 0.0
        self.bot_pending = False
        self.bot_at = 0.0
        self.undo_prompt = False
        self.message = "Чёрные ходят"
        self.disconnected = False
        self._build_buttons()

    # ------------------------------------------------------------- кнопки

    def _build_buttons(self) -> None:
        x = theme.WINDOW_W - theme.PANEL_W + 34
        w = theme.PANEL_W - 68
        y = theme.WINDOW_H - 316
        specs = [
            ("pass", "Пас"),
            ("undo", "Отмена"),
            ("hint", "Подсказка"),
            ("save", "Сохранить"),
            ("resign", "Сдаться"),
            ("menu", "В меню"),
        ]
        self.buttons = {}
        for key, label in specs:
            self.buttons[key] = Button((x, y, w, 42), label, 21)
            y += 50

    # ------------------------------------------------------------- геометрия

    def _board_rect(self) -> pygame.Rect:
        side = min(theme.WINDOW_H - 60, theme.WINDOW_W - theme.PANEL_W - 50)
        return pygame.Rect(28, 30, side, side)

    def _cell(self) -> float:
        rect = self._board_rect()
        return rect.width / (self.game.size - 1)

    def _point_center(self, p: Point) -> tuple[float, float]:
        rect = self._board_rect()
        cell = self._cell()
        return (rect.left + p.col * cell, rect.top + p.row * cell)

    def _pixel_to_point(self, pos) -> Point | None:
        rect = self._board_rect()
        if not rect.inflate(self._cell(), self._cell()).collidepoint(pos):
            return None
        cell = self._cell()
        col = round((pos[0] - rect.left) / cell)
        row = round((pos[1] - rect.top) / cell)
        if not (0 <= row < self.game.size and 0 <= col < self.game.size):
            return None
        x, y = self._point_center(Point(row, col))
        if abs(pos[0] - x) > cell * 0.48 or abs(pos[1] - y) > cell * 0.48:
            return None
        return Point(row, col)

    # ------------------------------------------------------------- логика

    def _human_turn(self) -> bool:
        if self.game.is_over or self.bot_pending or self.undo_prompt:
            return False
        if self.disconnected:
            return False
        if self.config.mode == "bot":
            return self.game.turn != self.config.bot_color
        if self.config.mode == "net":
            return self.game.turn == self.my_color
        return True

    def _try_local_play(self, point: Point | None) -> None:
        color = self.game.turn
        try:
            self.game.play(point)
        except IllegalMoveError:
            self.message = "Ход недопустим (занято, самоубийство или ко)"
            return
        if self.config.mode == "net":
            payload = {"t": "move", "p": [point.row, point.col] if point else None}
            self.peer.send(payload)
        self._after_move(color)

    def _after_move(self, color: int) -> None:
        if self.timer:
            self.timer.on_move(color)
        self.hint_point = None
        self._update_status()
        if self.game.is_over:
            return
        if self.config.mode == "bot" and self.game.turn == self.config.bot_color:
            self.bot_pending = True
            self.bot_at = self.time + 0.4
            self.message = "Робот думает…"

    def _update_status(self) -> None:
        if self.game.is_over:
            self.message = "Партия завершена"
        elif not self.disconnected and not self.bot_pending:
            who = "чёрных" if self.game.turn == BLACK else "белых"
            self.message = f"Ход {who} ({self.game.move_number})"

    def _bot_move(self) -> None:
        move = choose_move(self.game, self.config.difficulty, rng=self.rng)
        color = self.game.turn
        try:
            self.game.play(move)
        except IllegalMoveError:
            self.game.play(None)  # бот не нашёл ходов — пас
        self._after_move(color)

    def _undo_local(self) -> None:
        """Отмена: в hotseat — один полуход, против робота — пару."""
        if self.game.undo() and self.config.mode == "bot":
            if self.game.turn == self.config.bot_color and self.game.records:
                self.game.undo()
        self.hint_point = None
        self._update_status()

    # ------------------------------------------------------------- сеть

    def _poll_peer(self) -> None:
        if not self.peer:
            return
        for msg in self.peer.drain():
            mtype = msg.get("t")
            if mtype == "move" and not self.game.is_over:
                p = msg.get("p")
                point = Point(*p) if p else None
                try:
                    self.game.play(point)
                except IllegalMoveError:
                    self.message = "Рассинхронизация с соперником"
                    continue
                self._after_move(other(self.game.turn))
            elif mtype == "undo_req":
                self.undo_prompt = True
            elif mtype == "undo_ok":
                self.game.undo()
                self.message = "Ход отменён по договорённости"
                self._update_status()
            elif mtype == "undo_no":
                self.message = "Соперник отклонил отмену"
            elif mtype == "resign":
                self.game.resign(other(self.my_color))
            elif mtype == "timeout":
                self.game.lose_on_time(other(self.my_color))
        if self.peer.closed and not self.disconnected:
            self.disconnected = True
            self.message = "Соединение разорвано"

    def _send_resign(self) -> None:
        self.game.resign(self.my_color)
        if self.peer:
            self.peer.send({"t": "resign"})

    # ------------------------------------------------------------- события

    def handle(self, events, dt) -> None:
        self.time += dt
        self._poll_peer()
        self._update(dt)
        for event in events:
            self._handle_event(event)

    def _update(self, dt) -> None:
        if self.bot_pending and self.time >= self.bot_at and not self.game.is_over:
            self.bot_pending = False
            self._bot_move()
        if self.hint_point and self.time > self.hint_until:
            self.hint_point = None
        if self.timer and not self.game.is_over and not self.undo_prompt:
            if self.timer.tick(dt, self.game.turn):
                loser = self.game.turn
                self.game.lose_on_time(loser)
                if self.peer:
                    self.peer.send({"t": "timeout"})
                self.message = "Время вышло"
        if self.config.mode == "bot" and not self.bot_pending and not self.game.is_over:
            if self.game.turn == self.config.bot_color:
                self.bot_pending = True
                self.bot_at = self.time + 0.4

    def _handle_event(self, event) -> None:
        if event.type == pygame.MOUSEMOTION:
            point = self._pixel_to_point(event.pos)
            self.hover = point if point and self._human_turn() else None
            return
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return
        if self.undo_prompt:
            self._handle_undo_prompt(event)
            return
        for key, btn in self.buttons.items():
            if btn.handle(event):
                self._on_button(key)
                return
        if self._human_turn():
            point = self._pixel_to_point(event.pos)
            if point is not None:
                self._try_local_play(point)

    def _on_button(self, key: str) -> None:
        if key == "pass":
            if self._human_turn():
                self._try_local_play(None)
        elif key == "undo":
            if self.config.mode == "net":
                if self.game.records and not self.game.is_over:
                    self.peer.send({"t": "undo_req"})
                    self.message = "Запрос на отмену отправлен"
            elif self.game.records and not self.bot_pending:
                self._undo_local()
        elif key == "hint":
            if self._human_turn():
                move = hint(self.game, rng=self.rng)
                if move is None:
                    self.message = "Легальных ходов нет — пас"
                else:
                    self.hint_point = move
                    self.hint_until = self.time + 4.0
        elif key == "save":
            self._save_game()
        elif key == "resign":
            if self.game.is_over:
                return
            if self.config.mode == "net":
                if self.game.turn == self.my_color:
                    self._send_resign()
            else:
                self.game.resign(self.game.turn)
                self.message = "Партия завершена"
        elif key == "menu":
            self.next = _menu_scene()

    def _handle_undo_prompt(self, event) -> None:
        if self._undo_yes.handle(event):
            self.undo_prompt = False
            self.game.undo()
            self.peer.send({"t": "undo_ok"})
            self._update_status()
        elif self._undo_no.handle(event):
            self.undo_prompt = False
            self.peer.send({"t": "undo_no"})

    def _save_game(self) -> None:
        if not self.game.records:
            self.message = "Партия пуста — нечего сохранять"
            return
        SAVES_DIR.mkdir(exist_ok=True)
        path = SAVES_DIR / f"go-{datetime.now():%Y%m%d-%H%M%S}.sgf"
        sgf.save(self.game, path, self.config.black_name, self.config.white_name)
        self.message = f"Сохранено: {path}"

    def on_leave(self) -> None:
        if self.peer:
            self.peer.close()

    # ------------------------------------------------------------- отрисовка

    def draw(self, surf) -> None:
        surf.fill(theme.BG)
        self._draw_board(surf)
        self._draw_panel(surf)
        if self.game.is_over:
            self._draw_end_overlay(surf)
        if self.undo_prompt:
            self._draw_undo_prompt(surf)

    def _draw_board(self, surf) -> None:
        rect = self._board_rect()
        cell = self._cell()
        pygame.draw.rect(surf, theme.BOARD_WOOD_DARK, rect.inflate(14, 14), border_radius=8)
        pygame.draw.rect(surf, theme.BOARD_WOOD, rect, border_radius=4)
        for i in range(self.game.size):
            pos = rect.left + i * cell
            pygame.draw.line(surf, theme.BOARD_LINE, (pos, rect.top), (pos, rect.bottom))
            pos = rect.top + i * cell
            pygame.draw.line(surf, theme.BOARD_LINE, (rect.left, pos), (rect.right, pos))
        for r, c in HOSHI.get(self.game.size, []):
            pygame.draw.circle(surf, theme.BOARD_LINE,
                               self._point_center(Point(r, c)), max(3, int(cell * 0.09)))
        self._draw_coordinates(surf, rect, cell)
        if self.hover and self.game.board.get(self.hover) == 0:
            self._draw_stone(surf, self.hover, self.game.turn, alpha=110)
        self._draw_stones(surf)
        if self.hint_point:
            x, y = self._point_center(self.hint_point)
            pygame.draw.circle(surf, theme.HINT, (int(x), int(y)), int(cell * 0.46), 3)

    def _draw_coordinates(self, surf, rect, cell) -> None:
        f = theme.font(14)
        size = self.game.size
        for i in range(size):
            img = f.render(COORD_LETTERS[i], True, theme.BOARD_LINE)
            surf.blit(img, img.get_rect(center=(rect.left + i * cell, rect.bottom + 16)))
            img = f.render(str(size - i), True, theme.BOARD_LINE)
            surf.blit(img, img.get_rect(center=(rect.right + 16, rect.top + i * cell)))

    def _draw_stones(self, surf) -> None:
        board = self.game.board
        for idx, value in enumerate(board.cells):
            if value:
                self._draw_stone(surf, board.point(idx), value)
        if self.game.records:
            last = self.game.records[-1]
            if last.point is not None:
                x, y = self._point_center(last.point)
                color = (255, 255, 255) if last.color == BLACK else (40, 40, 44)
                pygame.draw.circle(surf, color, (int(x), int(y)), max(3, int(self._cell() * 0.12)))

    def _draw_stone(self, surf, point: Point, color: int, alpha: int = 255) -> None:
        x, y = self._point_center(point)
        radius = int(self._cell() * 0.46)
        img = pygame.Surface((radius * 2 + 4, radius * 2 + 4), pygame.SRCALPHA)
        base = theme.STONE_BLACK if color == BLACK else theme.STONE_WHITE
        pygame.draw.circle(img, (*base, alpha), (radius + 2, radius + 2), radius)
        edge = (12, 12, 14) if color == BLACK else (180, 178, 172)
        pygame.draw.circle(img, (*edge, alpha), (radius + 2, radius + 2), radius, 1)
        hl = (70, 70, 78) if color == BLACK else (255, 255, 255)
        pygame.draw.circle(img, (*hl, alpha),
                           (radius + 2 - radius // 3, radius + 2 - radius // 3),
                           max(2, radius // 3))
        surf.blit(img, (int(x) - radius - 2, int(y) - radius - 2))

    def _draw_panel(self, surf) -> None:
        x = theme.WINDOW_W - theme.PANEL_W
        pygame.draw.rect(surf, theme.PANEL, (x, 0, theme.PANEL_W, theme.WINDOW_H))
        pygame.draw.line(surf, theme.BORDER, (x, 0), (x, theme.WINDOW_H))
        cx = x + theme.PANEL_W // 2
        theme.draw_text(surf, f"{self.game.size}×{self.game.size}, коми {self.game.komi:g}",
                        (cx, 22), 19, theme.TEXT_DIM, center=True)
        self._draw_player_card(surf, BLACK, (x + 20, 56, theme.PANEL_W - 40, 88))
        self._draw_player_card(surf, WHITE, (x + 20, 152, theme.PANEL_W - 40, 88))
        status_color = theme.TEXT if not self.game.is_over else theme.ACCENT
        theme.draw_text(surf, self.message, (cx, 256), 18, status_color, center=True)
        self.buttons["save"].set_enabled(bool(self.game.records))
        self.buttons["resign"].set_enabled(not self.game.is_over)
        self.buttons["pass"].set_enabled(self._human_turn())
        self.buttons["undo"].set_enabled(
            bool(self.game.records)
            and not self.bot_pending
            and (self.config.mode != "net" or self.peer is not None)
            and not self.game.is_over
        )
        self.buttons["hint"].set_enabled(self._human_turn())
        for btn in self.buttons.values():
            btn.draw(surf)

    def _draw_player_card(self, surf, color, rect) -> None:
        rect = pygame.Rect(rect)
        pygame.draw.rect(surf, theme.PANEL_LIGHT, rect, border_radius=8)
        if self.game.turn == color and not self.game.is_over:
            pygame.draw.rect(surf, theme.ACCENT, rect, 2, border_radius=8)
        name = self.config.black_name if color == BLACK else self.config.white_name
        theme.draw_text(surf, name, (rect.left + 46, rect.top + 12), 20, theme.TEXT)
        stone_color = theme.STONE_BLACK if color == BLACK else theme.STONE_WHITE
        pygame.draw.circle(surf, stone_color, (rect.left + 24, rect.top + 24), 12)
        pygame.draw.circle(surf, (120, 120, 126), (rect.left + 24, rect.top + 24), 12, 1)
        theme.draw_text(surf, f"Снято: {self.game.captures[color]}",
                        (rect.left + 46, rect.top + 46), 17, theme.TEXT_DIM)
        if self.timer:
            clock = self.timer.clocks[color]
            tcolor = theme.BAD if clock.in_byo_yomi else theme.TEXT
            img = theme.font(22, True).render(clock.format(), True, tcolor)
            surf.blit(img, img.get_rect(topright=(rect.right - 14, rect.top + 12)))

    def _result_text(self) -> str:
        res = self.game.result or "?"
        winner = {"B": "чёрных", "W": "белых"}.get(res[0], "")
        if "+R" in res:
            return f"Победа {winner} — сдача"
        if "+T" in res:
            return f"Победа {winner} — время вышло"
        if res == "0":
            return "Ничья"
        return f"Победа {winner} ({res.split('+')[1]})"

    def _draw_end_overlay(self, surf) -> None:
        w, h = 460, 260
        rect = pygame.Rect(0, 0, w, h)
        rect.center = (theme.WINDOW_W // 2 - 60, theme.WINDOW_H // 2)
        overlay = pygame.Surface((theme.WINDOW_W, theme.WINDOW_H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 160))
        surf.blit(overlay, (0, 0))
        pygame.draw.rect(surf, theme.PANEL, rect, border_radius=12)
        pygame.draw.rect(surf, theme.ACCENT, rect, 2, border_radius=12)
        theme.draw_text(surf, "Партия завершена", (rect.centerx, rect.top + 40),
                        26, theme.TEXT, bold=True, center=True)
        theme.draw_text(surf, self._result_text(), (rect.centerx, rect.top + 86),
                        24, theme.ACCENT, center=True)
        if self.game.result and "+" in self.game.result and "R" not in self.game.result \
                and "T" not in self.game.result:
            scores = self.game.score()
            theme.draw_text(
                surf,
                f"Чёрные: {scores[BLACK]:g}   Белые: {scores[WHITE]:g} (с коми)",
                (rect.centerx, rect.top + 130), 19, theme.TEXT_DIM, center=True,
            )
        self.buttons["menu"].rect = pygame.Rect(0, 0, 220, 48)
        self.buttons["menu"].rect.center = (rect.centerx, rect.bottom - 52)
        self.buttons["menu"].draw(surf)

    def _draw_undo_prompt(self, surf) -> None:
        w, h = 440, 190
        rect = pygame.Rect(0, 0, w, h)
        rect.center = (theme.WINDOW_W // 2 - 60, theme.WINDOW_H // 2)
        pygame.draw.rect(surf, theme.PANEL, rect, border_radius=12)
        pygame.draw.rect(surf, theme.ACCENT, rect, 2, border_radius=12)
        theme.draw_text(surf, "Соперник просит отменить ход.",
                        (rect.centerx, rect.top + 46), 21, theme.TEXT, center=True)
        theme.draw_text(surf, "Принять?",
                        (rect.centerx, rect.top + 80), 19, theme.TEXT_DIM, center=True)
        self._undo_yes = Button((rect.centerx - 150, rect.bottom - 64, 130, 44), "Да", 20)
        self._undo_no = Button((rect.centerx + 20, rect.bottom - 64, 130, 44), "Нет", 20)
        self._undo_yes.draw(surf)
        self._undo_no.draw(surf)


def _menu_scene():
    from .menu import MenuScene

    return MenuScene()
