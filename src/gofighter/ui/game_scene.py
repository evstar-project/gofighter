"""Игровая сцена: доска, панель, взаимодействие с игрой, ботом и сетью.

Оформление — неон/киберпанк, как в меню: фон, рамка доски и сетка
предвычисляются один раз, по кадру дорисовываются камни (кэш), hover
и подсказка.
"""

from __future__ import annotations

import random
from datetime import datetime

import pygame

from .. import sgf
from ..bot import choose_move, hint
from ..engine.core import BLACK, WHITE, Point, other
from ..engine.game import Game, IllegalMoveError
from ..timer import MatchTimer
from . import chiptune, menu_art, samurai, theme
from .common import SAVES_DIR, GameConfig
from .i18n import tr
from .menu import load_settings, save_settings
from .widgets import Button

HOSHI = {
    9: [(2, 2), (2, 6), (6, 2), (6, 6), (4, 4)],
    13: [(3, 3), (3, 9), (9, 3), (9, 9), (6, 6)],
    19: [(r, c) for r in (3, 9, 15) for c in (3, 9, 15)],
}

# отступы панели-дашборда: статус сверху, полоса игроков, блок кнопок
PANEL_PAD = 20
TILE_GAP = 52


def _icon_pass(surf, cx, cy, color) -> None:
    """Двойная стрелка вправо — пропуск хода."""
    for dx in (-4, 5):
        pygame.draw.polygon(surf, color,
                            [(cx + dx - 4, cy - 8), (cx + dx - 4, cy + 8),
                             (cx + dx + 5, cy)])


def _icon_undo(surf, cx, cy, color) -> None:
    """Стрелка назад с загибом — отмена хода."""
    pygame.draw.lines(surf, color, False,
                      [(cx + 10, cy + 7), (cx + 10, cy - 3), (cx - 7, cy - 3)], 2)
    pygame.draw.polygon(surf, color,
                        [(cx - 12, cy - 3), (cx - 5, cy - 8), (cx - 5, cy + 2)])


def _icon_hint(surf, cx, cy, color) -> None:
    """Лампочка — подсказка хода."""
    pygame.draw.circle(surf, color, (cx, cy - 3), 8, 2)
    pygame.draw.rect(surf, color, (cx - 4, cy + 6, 8, 3))
    pygame.draw.line(surf, color, (cx - 3, cy + 11), (cx + 3, cy + 11), 2)
    pygame.draw.line(surf, color, (cx, cy - 6), (cx, cy - 1), 1)  # нить накала


def _icon_save(surf, cx, cy, color) -> None:
    """Дискета — сохранение партии."""
    pygame.draw.rect(surf, color, (cx - 10, cy - 10, 20, 20), 2, border_radius=2)
    pygame.draw.rect(surf, color, (cx + 2, cy - 9, 7, 5))  # затвор
    pygame.draw.rect(surf, color, (cx - 6, cy + 2, 12, 5), 1)  # окно метки


def _icon_resign(surf, cx, cy, color) -> None:
    """Белый флаг на древке — сдача."""
    pygame.draw.line(surf, color, (cx - 8, cy - 11), (cx - 8, cy + 11), 2)
    pygame.draw.polygon(surf, color,
                        [(cx - 8, cy - 11), (cx + 10, cy - 7), (cx - 8, cy - 2)])


def _icon_menu(surf, cx, cy, color) -> None:
    """Дом — возврат в главное меню."""
    pygame.draw.polygon(surf, color,
                        [(cx - 11, cy - 1), (cx, cy - 11), (cx + 11, cy - 1)])
    pygame.draw.rect(surf, color, (cx - 7, cy - 1, 14, 11), 2)
    pygame.draw.rect(surf, color, (cx - 2, cy + 3, 4, 5))  # дверь


BUTTON_ICONS = {
    "pass": _icon_pass,
    "undo": _icon_undo,
    "hint": _icon_hint,
    "save": _icon_save,
    "resign": _icon_resign,
    "menu": _icon_menu,
}


def _captives_caption(n: int, lang: str = "ru") -> str:
    """Подпись счёта пленных: 1 пленный, 2 и далее — пленных (en: captive/s)."""
    if lang != "ru":
        return tr(lang, "captives.one" if n == 1 else "captives.many")
    return tr(lang, "captives.one") if n % 10 == 1 and n % 100 != 11 \
        else tr(lang, "captives.many")


class _IconButton:
    """Неоновая кнопка-пиктограмма: иконка из примитивов + короткая подпись.

    Тот же контракт, что у widgets.Button: handle(event), set_enabled, draw.
    """

    def __init__(self, key: str, rect, label: str):
        self.key = key
        self.rect = pygame.Rect(rect)
        self.label = label
        self.show_label = True  # False — иконка по центру без подписи
        self.enabled = True
        self.hovered = False

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled

    def handle(self, event) -> bool:
        """Вернуть True, если кликнули по включённой кнопке."""
        return (
            self.enabled
            and event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and self.rect.collidepoint(event.pos)
        )

    def draw(self, surf) -> None:
        rect = self.rect
        hover = self.enabled and self.hovered
        fill = (24, 27, 44) if hover else (14, 16, 30)
        pygame.draw.rect(surf, fill, rect, border_radius=9)
        if hover:  # мягкий неоновый ореол вокруг ячейки
            halo = pygame.Surface((rect.width + 28, rect.height + 28),
                                  pygame.SRCALPHA)
            cc = (halo.get_width() // 2, halo.get_height() // 2)
            pygame.draw.rect(halo, (*theme.NEON_CYAN, 34),
                             halo.get_rect().inflate(-8, -8), 3,
                             border_radius=12)
            pygame.draw.rect(halo, (*theme.NEON_CYAN, 16),
                             halo.get_rect(), 2, border_radius=14)
            surf.blit(halo, (rect.centerx - cc[0], rect.centery - cc[1]))
            pygame.draw.rect(surf, theme.NEON_CYAN, rect, 2, border_radius=9)
        else:
            pygame.draw.rect(surf, theme.BORDER, rect, 1, border_radius=9)
        color = theme.NEON_CYAN if self.enabled else (96, 100, 116)
        if not self.show_label:
            # без подписи иконка — строго по центру ячейки (оверлей конца)
            BUTTON_ICONS[self.key](surf, rect.centerx, rect.centery, color)
            return
        # иконка — по центру ячейки (в зоне над подписью), подпись — по низу
        BUTTON_ICONS[self.key](surf, rect.centerx,
                               rect.top + max(11, (rect.height - 26) // 2),
                               color)
        lcolor = theme.TEXT if self.enabled else theme.TEXT_DIM
        img = theme.font(12).render(self.label, True, lcolor)
        surf.blit(img, img.get_rect(centerx=rect.centerx,
                                    bottom=rect.bottom - 7))


class GameScene:
    def __init__(self, config: GameConfig, peer=None, net_role: str | None = None,
                 loaded: sgf.SgfGame | None = None):
        self.config = config
        self.game = Game(config.size, config.komi)
        self.peer = peer
        self.net_role = net_role  # "host" | "guest" | None
        self.my_color = BLACK if net_role == "host" else WHITE
        # язык и музыка — общие с меню настройки из settings.json
        saved = load_settings()
        self.lang = saved["lang"]
        if config.mode == "net":
            if net_role == "host":
                config.black_name = tr(self.lang, "net.you")
                config.white_name = tr(self.lang, "net.opponent")
            else:
                config.black_name = tr(self.lang, "net.opponent")
                config.white_name = tr(self.lang, "net.you")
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
        self.message = tr(self.lang, "status.start")
        self.disconnected = False
        # включённая в меню тема продолжает играть в партии
        self.music_on = saved["music_on"]
        self.melody = saved["melody"]
        chiptune.set_muted(not self.music_on)
        if self.music_on:
            chiptune.play_theme()
        self.music_hover = False
        self.melody_hover = False
        self.fs_hover = False
        if loaded is not None:
            self._apply_loaded(loaded)
        self._relayout()

    def _apply_loaded(self, loaded: sgf.SgfGame) -> None:
        """Продолжение сохранённой партии: за одним ПК, без часов.

        Чей сейчас ход и позиция уже восстановлены sgf.load; SGF не хранит
        настройки таймера и режима, поэтому партия продолжается как hotseat.
        """
        self.game = loaded.game
        self.config.size = loaded.game.size
        self.config.komi = loaded.game.komi
        self.config.mode = "hotseat"
        self.config.clock = None
        self.timer = None
        if loaded.black_name:
            self.config.black_name = loaded.black_name
        if loaded.white_name:
            self.config.white_name = loaded.white_name
        if loaded.result and not self.game.is_over:
            # в файле зафиксирован итог (сдача/время), позиция не доиграна
            self.game.is_over = True
            self.game.result = loaded.result
        self._update_status()

    def _relayout(self) -> None:
        """Пересчитать геометрию и кэши после смены размера окна."""
        self._build_buttons()
        self._bg = self._make_background()
        self._board_frame, self._board_static = self._make_board_static()
        # паддинг на ореол (1.40 * r > body): крайние камни не клиппятся
        self._stones_pad = int(0.65 * self._cell()) + 2
        self._stones_key = None
        self._stones_surf = pygame.Surface(
            self._board_rect().inflate(self._stones_pad * 2,
                                       self._stones_pad * 2).size,
            pygame.SRCALPHA)
        # самураи по бокам верхней части доски; флаг конца сбрасываем —
        # после релэйаута (и у загруженной завершённой партии) позы сыграют заново
        h = int(min(self._board_rect().height * 0.26,
                    self._board_rect().left * 1.3))
        self._samurai = {BLACK: samurai.Samurai(BLACK, h),
                         WHITE: samurai.Samurai(WHITE, h)}
        self._end_reacted = False

    # ------------------------------------------------------------- кнопки

    def _build_buttons(self) -> None:
        x = theme.WINDOW_W - theme.PANEL_W + PANEL_PAD
        w = theme.PANEL_W - 2 * PANEL_PAD  # 280
        # дашборд сверху вниз: статус, полоса игроков; пульт — в самом низу
        self.status_rect = pygame.Rect(x, 20, w, 80)
        tile_w = (w - 12) // 2
        self.player_rects = {
            BLACK: pygame.Rect(x, self.status_rect.bottom + TILE_GAP,
                               tile_w, 160),
            WHITE: pygame.Rect(x + tile_w + 12,
                               self.status_rect.bottom + TILE_GAP,
                               tile_w, 160),
        }
        # музыка и мелодия — как в меню, правый нижний угол панели
        s = 36
        self.music_rect = pygame.Rect(theme.WINDOW_W - 18 - s,
                                      theme.WINDOW_H - 18 - s, s, s)
        self.melody_rect = self.music_rect.move(-(s + 12), 0)
        # блок-пульт — над иконками музыки/мелодии, у нижнего края
        self.button_block_rect = pygame.Rect(
            x, self.music_rect.top - 12 - 226, w, 226)
        specs = [
            ("pass", tr(self.lang, "btn.pass")),
            ("undo", tr(self.lang, "btn.undo")),
            ("hint", tr(self.lang, "btn.hint")),
            ("save", tr(self.lang, "btn.save")),
            ("resign", tr(self.lang, "btn.resign")),
            ("menu", tr(self.lang, "btn.menu")),
        ]
        self.buttons = {}
        # ячейки 3×2, сетка отцентрована внутри блока по вертикали
        inner_x = self.button_block_rect.left + 16
        cw, ch, gap = 76, 86, 10
        grid_h = 2 * ch + 14
        inner_y = self.button_block_rect.top \
            + (self.button_block_rect.height - grid_h) // 2
        for i, (key, label) in enumerate(specs):
            col, row = i % 3, i // 3
            rect = pygame.Rect(inner_x + col * (cw + gap),
                               inner_y + row * (ch + 14), cw, ch)
            self.buttons[key] = _IconButton(key, rect, label)
        # Alt+Enter — в свободной полосе между тайлами игроков и пультом
        fsw = 14 + 24 + 8 + theme.font(16).size("Alt+Enter")[0] + 14
        self.fs_rect = pygame.Rect(0, 0, fsw, 36)
        self.fs_rect.centerx = x + w // 2
        band = self.button_block_rect.top - self.player_rects[BLACK].bottom
        self.fs_rect.top = self.player_rects[BLACK].bottom + (band - 36) // 2

    # ------------------------------------------------------ музыка (как в меню)

    def _toggle_music(self) -> None:
        self.music_on = not self.music_on
        chiptune.set_muted(not self.music_on)
        if self.music_on:
            chiptune.play_theme()
        self._save_music_settings()

    def _next_melody(self) -> None:
        self.melody = (self.melody + 1) % chiptune.theme_count()
        chiptune.select_theme(self.melody)
        self._save_music_settings()

    def _save_music_settings(self) -> None:
        """Писать только музыкальные ключи — остальное не трогаем."""
        settings = load_settings()
        settings["music_on"] = self.music_on
        settings["melody"] = self.melody
        save_settings(settings)

    # ------------------------------------------------------------- геометрия

    def _board_rect(self) -> pygame.Rect:
        side = min(theme.WINDOW_H - 60, theme.WINDOW_W - theme.PANEL_W - 50)
        if self.game.size == 9:
            side = int(side * 0.85)  # 9×9 — компактнее: камни мельче
        x = (theme.WINDOW_W - theme.PANEL_W - side) // 2
        return pygame.Rect(x, (theme.WINDOW_H - side) // 2, side, side)

    def _cell(self) -> float:
        # шаг сетки: (размер - 1) клеток между линиями + поля по краям.
        # У 9×9 камни крупные, полуклеточного поля мало — они касались
        # магентового контура рамки, поэтому поле там целая клетка.
        rect = self._board_rect()
        size = self.game.size
        return rect.width / (size + 1 if size == 9 else size)

    def _margin(self) -> float:
        return self._cell() if self.game.size == 9 else self._cell() / 2

    def _point_center(self, p: Point) -> tuple[float, float]:
        rect = self._board_rect()
        cell = self._cell()
        m = self._margin()
        return (rect.left + m + p.col * cell, rect.top + m + p.row * cell)

    def _pixel_to_point(self, pos) -> Point | None:
        rect = self._board_rect()
        cell = self._cell()
        m = self._margin()
        col = round((pos[0] - rect.left - m) / cell)
        row = round((pos[1] - rect.top - m) / cell)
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
            self.message = tr(self.lang, "status.illegal")
            self._samurai[color].play("stop")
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
        self._react(color)
        if self.game.is_over:
            return
        if self.config.mode == "bot" and self.game.turn == self.config.bot_color:
            self.bot_pending = True
            self.bot_at = self.time + 0.4
            self.message = tr(self.lang, "status.bot")

    # ------------------------------------------------------- реакции самураев

    def _react(self, color: int) -> None:
        """Анимации по записи последнего хода: пас / взятие / атари / ход."""
        rec = self.game.records[-1]
        me = self._samurai[color]
        foe = self._samurai[other(color)]
        if rec.point is None:
            me.play("pass")
        elif rec.captured:
            me.play("combo" if len(rec.captured) >= 3 else "attack")
            foe.play("defense")
        elif self._gives_atari(rec):
            me.play("thrust")
            foe.play("dodge")
        else:
            me.play("step")

    def _gives_atari(self, rec) -> bool:
        """Ход оставил чужую группу с одной свободой (атари без взятия)."""
        board = self.game.board
        foe = other(rec.color)
        for nb in board.neighbors(board.index(rec.point)):
            if board.cells[nb] == foe:
                _, liberties = board.group_at(nb)
                if len(liberties) == 1:
                    return True
        return False

    def _react_undo(self) -> None:
        for sam in self._samurai.values():
            sam.play("rewind")

    def _react_end(self) -> None:
        res = self.game.result or ""
        winner = {"B": BLACK, "W": WHITE}.get(res[:1])
        for color, sam in self._samurai.items():
            if winner is None:  # ничья — оба кланяются
                sam.play("pass")
            else:
                sam.play("victory" if color == winner else "defeat")

    def _samurai_pos(self, color: int) -> tuple[int, int]:
        """Точка пола под самураем: полоса сбоку, верхняя часть доски."""
        rect = self._board_rect()
        if color == BLACK:
            x = rect.left // 2
        else:
            x = (rect.right + theme.WINDOW_W - theme.PANEL_W) // 2
        return x, rect.top + int(rect.height * 0.30)

    def _update_status(self) -> None:
        if self.game.is_over:
            self.message = tr(self.lang, "status.over")
        elif not self.disconnected and not self.bot_pending:
            who = tr(self.lang,
                     "side.black" if self.game.turn == BLACK else "side.white")
            self.message = tr(self.lang, "status.move", who=who,
                              n=self.game.move_number)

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
        self._react_undo()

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
                    self.message = tr(self.lang, "status.desync")
                    continue
                self._after_move(other(self.game.turn))
            elif mtype == "undo_req":
                self.undo_prompt = True
            elif mtype == "undo_ok":
                self.game.undo()
                self.message = tr(self.lang, "status.undo_ok")
                self._update_status()
                self._react_undo()
            elif mtype == "undo_no":
                self.message = tr(self.lang, "status.undo_no")
            elif mtype == "resign":
                self.game.resign(other(self.my_color))
            elif mtype == "timeout":
                self.game.lose_on_time(other(self.my_color))
        if self.peer.closed and not self.disconnected:
            self.disconnected = True
            self.message = tr(self.lang, "status.disconnected")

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
                self.message = tr(self.lang, "status.timeout")
        if self.config.mode == "bot" and not self.bot_pending and not self.game.is_over:
            if self.game.turn == self.config.bot_color:
                self.bot_pending = True
                self.bot_at = self.time + 0.4
        # самураи: тик анимаций, медитация думающего бота, финал партии
        bot_color = self.config.bot_color if self.config.mode == "bot" else None
        for color, sam in self._samurai.items():
            sam.set_base("meditate"
                         if self.bot_pending and color == bot_color
                         else "idle")
            sam.update(dt)
        if self.game.is_over and not self._end_reacted:
            self._end_reacted = True
            self._react_end()

    def _handle_event(self, event) -> None:
        if event.type == pygame.MOUSEMOTION:
            point = self._pixel_to_point(event.pos)
            self.hover = point if point and self._human_turn() else None
            for btn in self.buttons.values():
                btn.hovered = btn.rect.collidepoint(event.pos)
            self.music_hover = self.music_rect.collidepoint(event.pos)
            self.melody_hover = self.melody_rect.collidepoint(event.pos)
            self.fs_hover = self.fs_rect.collidepoint(event.pos)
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
        if self.music_rect.collidepoint(event.pos):
            self._toggle_music()
            return
        if self.melody_rect.collidepoint(event.pos):
            self._next_melody()
            return
        if self.fs_rect.collidepoint(event.pos):
            # тот же путь, что и физический Alt+Enter: переключение делает
            # только app.py, поэтому шлём ему синтетический KEYDOWN
            pygame.event.post(pygame.event.Event(
                pygame.KEYDOWN, {"key": pygame.K_RETURN,
                                 "mod": pygame.KMOD_ALT}))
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
                    self.message = tr(self.lang, "status.undo_sent")
            elif self.game.records and not self.bot_pending:
                self._undo_local()
        elif key == "hint":
            if self._human_turn():
                move = hint(self.game, rng=self.rng)
                if move is None:
                    self.message = tr(self.lang, "status.no_moves")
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
                self.message = tr(self.lang, "status.over")
        elif key == "menu":
            self.next = _menu_scene()

    def _handle_undo_prompt(self, event) -> None:
        if self._undo_yes.handle(event):
            self.undo_prompt = False
            self.game.undo()
            self.peer.send({"t": "undo_ok"})
            self._update_status()
            self._react_undo()
        elif self._undo_no.handle(event):
            self.undo_prompt = False
            self.peer.send({"t": "undo_no"})

    def _save_game(self) -> None:
        if not self.game.records:
            self.message = tr(self.lang, "status.empty")
            return
        SAVES_DIR.mkdir(exist_ok=True)
        path = SAVES_DIR / f"go-{datetime.now():%Y%m%d-%H%M%S}.sgf"
        sgf.save(self.game, path, self.config.black_name, self.config.white_name)
        self.message = tr(self.lang, "status.saved", path=path)

    def on_leave(self) -> None:
        if self.peer:
            self.peer.close()

    # ------------------------------------------------------------- отрисовка

    def draw(self, surf) -> None:
        surf.blit(self._bg, (0, 0))
        self._draw_board(surf)
        for color, sam in self._samurai.items():
            sam.draw(surf, *self._samurai_pos(color))
        self._draw_panel(surf)
        if self.game.is_over:
            self._draw_end_overlay(surf)
        if self.undo_prompt:
            self._draw_undo_prompt(surf)

    def _make_background(self) -> pygame.Surface:
        w, h = theme.WINDOW_W, theme.WINDOW_H
        surf = pygame.Surface((w, h))
        menu_art.vgrad(surf, theme.MENU_BG_TOP, theme.MENU_BG_BOTTOM)
        fx = pygame.Surface((w, h), pygame.SRCALPHA)
        rng = random.Random(7)
        for _ in range(70):
            x, y = rng.uniform(0, w), rng.uniform(0, h)
            c = theme.NEON_CYAN if rng.random() < 0.2 else (210, 216, 255)
            pygame.draw.circle(fx, (*c, 120), (int(x), int(y)),
                               rng.randint(1, 2))
        for y in range(0, h, 4):  # сканлайны, как в меню
            pygame.draw.line(fx, (0, 0, 0, 14), (0, y), (w, y))
        surf.blit(fx, (0, 0))
        return surf

    def _make_board_static(self) -> tuple[pygame.Rect, pygame.Surface]:
        """Рамка, сетка и хоси не меняются — рисуем один раз."""
        rect = self._board_rect()
        cell = self._cell()
        m = self._margin()
        frame = pygame.Rect(rect.left - 16, rect.top - 16,
                            rect.width + 32, rect.height + 32)
        surf = pygame.Surface(frame.size, pygame.SRCALPHA)
        body = rect.move(-frame.left, -frame.top)
        grid = pygame.Rect(body.left + m, body.top + m,
                           body.width - 2 * m, body.height - 2 * m)
        for i in range(3):  # мягкое внешнее свечение, как у иконки
            grow = 8 + i * 6
            pygame.draw.rect(surf, (*theme.NEON_CYAN, 24 - i * 7),
                             body.inflate(grow * 2, grow * 2), 2,
                             border_radius=10 + grow)
        pygame.draw.rect(surf, (11, 9, 26, 255), body, border_radius=8)
        pygame.draw.rect(surf, (*theme.NEON_CYAN, 235), body, 2,
                         border_radius=8)
        # магента-акцент — внутренний контур, вписан в слои окантовки
        inner = body.inflate(-12, -12)
        pygame.draw.rect(surf, (*theme.NEON_MAGENTA, 140), inner, 1,
                         border_radius=6)
        for i in range(self.game.size):
            p = round(grid.left + i * cell)
            q = round(grid.top + i * cell)
            pygame.draw.line(surf, (*theme.NEON_CYAN, 110), (p, grid.top),
                             (p, grid.bottom))
            pygame.draw.line(surf, (*theme.NEON_CYAN, 110), (grid.left, q),
                             (grid.right, q))
        for r, c in HOSHI.get(self.game.size, []):
            x, y = self._point_center(Point(r, c))
            pygame.draw.circle(surf, (*theme.NEON_AMBER, 220),
                               (round(x - frame.left), round(y - frame.top)),
                               max(3, int(cell * 0.09)))
        return frame, surf

    def _draw_board(self, surf) -> None:
        surf.blit(self._board_static, self._board_frame.topleft)
        cell = self._cell()
        self._draw_stones(surf)
        if self.game.records:
            last = self.game.records[-1]
            if last.point is not None:
                x, y = self._point_center(last.point)
                r = max(3, int(cell * 0.12))
                pygame.draw.circle(surf, theme.NEON_AMBER, (int(x), int(y)), r)
                pygame.draw.circle(surf, (30, 18, 6), (int(x), int(y)), r, 1)
        if self.hint_point:
            x, y = self._point_center(self.hint_point)
            pygame.draw.circle(surf, theme.NEON_AMBER, (int(x), int(y)),
                               int(cell * 0.46), 3)
        if self.hover and self.game.board.get(self.hover) == 0:
            self._draw_hover(surf)

    def _draw_hover(self, surf) -> None:
        x, y = self._point_center(self.hover)
        glow = theme.NEON_CYAN if self.game.turn == BLACK \
            else theme.NEON_MAGENTA
        r = int(self._cell() * 0.46)
        img = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
        pygame.draw.circle(img, (*glow, 60), (r + 2, r + 2), r)
        pygame.draw.circle(img, (*glow, 170), (r + 2, r + 2), r, 2)
        surf.blit(img, (int(x) - r - 2, int(y) - r - 2))

    def _draw_stones(self, surf) -> None:
        # доска меняется только после хода — кэшируем, неон не бесплатен
        key = tuple(self.game.board.cells)
        if key != self._stones_key:
            self._stones_key = key
            self._stones_surf.fill((0, 0, 0, 0))
            rect = self._board_rect()
            pad = self._stones_pad
            cell = self._cell()
            board = self.game.board
            stones = []
            for idx, value in enumerate(board.cells):
                if value:
                    x, y = self._point_center(board.point(idx))
                    stones.append((x - rect.left + pad, y - rect.top + pad,
                                   value))
            # сначала все ореолы, затем все тела — иначе ореол позднего
            # камня наезжает на тело соседа
            for x, y, value in stones:
                menu_art.draw_stone_glow(self._stones_surf, x, y,
                                         cell * 0.46,
                                         0 if value == BLACK else 1, 46)
            for x, y, value in stones:
                menu_art.draw_stone_body(self._stones_surf, x, y,
                                         cell * 0.46,
                                         0 if value == BLACK else 1)
        rect = self._board_rect()
        # свечение крайних камней обрезаем телом доски (с зазором от рамки),
        # иначе ореол на большой клетке (9×9) залезает на неоновое обрамление
        surf.set_clip(rect.inflate(-4, -4))
        surf.blit(self._stones_surf,
                  (rect.left - self._stones_pad, rect.top - self._stones_pad))
        surf.set_clip(None)

    def _draw_panel(self, surf) -> None:
        x = theme.WINDOW_W - theme.PANEL_W
        pygame.draw.rect(surf, theme.MENU_PANEL,
                         (x, 0, theme.PANEL_W, theme.WINDOW_H))
        pygame.draw.line(surf, theme.NEON_CYAN, (x + 1, 0),
                         (x + 1, theme.WINDOW_H), 2)
        pygame.draw.line(surf, (10, 40, 46), (x + 3, 0),
                         (x + 3, theme.WINDOW_H))
        self._draw_status_tile(surf, self.status_rect)
        self._draw_player_tile(surf, BLACK, self.player_rects[BLACK])
        self._draw_player_tile(surf, WHITE, self.player_rects[WHITE])
        self._draw_button_block(surf)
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
        menu_art.draw_music_icon(surf, self.music_rect, self.music_on,
                                 self.music_hover)
        menu_art.draw_melody_icon(surf, self.melody_rect, self.melody,
                                  self.melody_hover)
        menu_art.draw_fs_button(surf, self.fs_rect, self.fs_hover)

    def _draw_button_block(self, surf) -> None:
        """Отдельная плитка-пульт под сеткой кнопок-пиктограмм 3×2."""
        rect = self.button_block_rect
        pygame.draw.rect(surf, (12, 14, 26), rect, border_radius=12)
        pygame.draw.rect(surf, theme.BORDER, rect, 1, border_radius=12)

    def _draw_player_tile(self, surf, color, rect) -> None:
        """Тайл игрока в полосе из двух: камень, счёт пленных.

        Чей ход — подсвечен неоновой рамкой цвета камня; без текстовых
        подписей — роль играют сам камень и цвет свечения. Часы (если
        заданы) рисуются отдельно, над тайлом.
        """
        rect = pygame.Rect(rect)
        active = self.game.turn == color and not self.game.is_over
        glow = theme.NEON_CYAN if color == BLACK else theme.NEON_MAGENTA
        pygame.draw.rect(surf, (26, 29, 48) if active else (14, 16, 30),
                         rect, border_radius=10)
        pygame.draw.rect(surf, glow if active else theme.BORDER, rect,
                         2 if active else 1, border_radius=10)
        menu_art.draw_stone(surf, rect.centerx, rect.top + 44, 17,
                            0 if color == BLACK else 1,
                            glow_alpha=50 if active else 0)
        # большое число пленных камней, под ним — подпись со склонением;
        # оба прижаты к нижней кромке тайла
        n = self.game.captures[color]
        theme.draw_text(surf, str(n), (rect.centerx, rect.bottom - 52), 30,
                        glow, bold=True, center=True)
        theme.draw_text(surf, _captives_caption(n, self.lang),
                        (rect.centerx, rect.bottom - 20), 12, theme.TEXT_DIM,
                        center=True)
        if self.timer:
            # часы — над тайлом игрока; без таймера в конфиге не рисуются
            clock = self.timer.clocks[color]
            tcolor = theme.NEON_AMBER if clock.in_byo_yomi else theme.TEXT
            img = theme.font(18, True).render(clock.format(), True, tcolor)
            surf.blit(img, img.get_rect(centerx=rect.centerx,
                                        bottom=rect.top - 8))

    def _draw_status_tile(self, surf, rect) -> None:
        """Верхний тайл панели: рамка-«линия» магентой, как разделитель.

        Сообщение о ходе отцентровано (до двух строк); при завершении
        партии рамка становится янтарной.
        """
        rect = pygame.Rect(rect)
        pygame.draw.rect(surf, (14, 16, 30), rect, border_radius=10)
        border = theme.NEON_AMBER if self.game.is_over else theme.NEON_MAGENTA
        pygame.draw.rect(surf, border, rect, 2, border_radius=10)
        color = theme.TEXT if not self.game.is_over else theme.NEON_AMBER
        lines = self._message_lines(self.message, rect.width - 32)
        # первая строка — всегда на одном уровне с однострочными сообщениями
        y = rect.top + 30
        for line in lines:
            theme.draw_text(surf, line, (rect.centerx, y), 16, color,
                            center=True)
            y += 20

    def _message_lines(self, text: str, width: int) -> list[str]:
        """Разбить на строки: явный \\n, затем перенос по словам (максимум две)."""
        f = theme.font(16)
        lines: list[str] = []
        for segment in text.split("\n"):
            if f.size(segment)[0] <= width:
                lines.append(segment)
                continue
            cur = ""
            for word in segment.split():
                trial = f"{cur} {word}".strip()
                if cur and f.size(trial)[0] > width:
                    lines.append(cur)
                    cur = word
                else:
                    cur = trial
            if cur:
                lines.append(cur)
        return lines[:2]

    def _result_text(self) -> str:
        res = self.game.result or "?"
        winner = tr(self.lang,
                    {"B": "side.black", "W": "side.white"}.get(res[0], "?"))
        if "+R" in res:
            return tr(self.lang, "end.resign", winner=winner)
        if "+T" in res:
            return tr(self.lang, "end.time", winner=winner)
        if res == "0":
            return tr(self.lang, "end.draw")
        return tr(self.lang, "end.score", winner=winner,
                  margin=res.split("+")[1])

    def _draw_end_overlay(self, surf) -> None:
        w, h = 460, 260
        rect = pygame.Rect(0, 0, w, h)
        rect.center = (theme.WINDOW_W // 2 - 60, theme.WINDOW_H // 2)
        overlay = pygame.Surface((theme.WINDOW_W, theme.WINDOW_H), pygame.SRCALPHA)
        overlay.fill((4, 6, 14, 170))
        surf.blit(overlay, (0, 0))
        pygame.draw.rect(surf, theme.MENU_PANEL, rect, border_radius=12)
        pygame.draw.rect(surf, theme.NEON_CYAN, rect, 2, border_radius=12)
        theme.draw_glow(surf, tr(self.lang, "status.over"),
                        (rect.centerx, rect.top + 40), 26, theme.NEON_CYAN,
                        center=True)
        theme.draw_text(surf, self._result_text(), (rect.centerx, rect.top + 92),
                        24, theme.NEON_AMBER, center=True)
        if self.game.result and "+" in self.game.result and "R" not in self.game.result \
                and "T" not in self.game.result:
            scores = self.game.score()
            theme.draw_text(
                surf,
                tr(self.lang, "end.scores", b=f"{scores[BLACK]:g}",
                   w=f"{scores[WHITE]:g}"),
                (rect.centerx, rect.top + 130), 19, theme.TEXT_DIM, center=True,
            )
        self.buttons["menu"].rect = pygame.Rect(0, 0, 220, 48)
        self.buttons["menu"].rect.center = (rect.centerx, rect.bottom - 52)
        self.buttons["menu"].show_label = False  # только домик, по центру
        self.buttons["menu"].draw(surf)

    def _draw_undo_prompt(self, surf) -> None:
        w, h = 440, 190
        rect = pygame.Rect(0, 0, w, h)
        rect.center = (theme.WINDOW_W // 2 - 60, theme.WINDOW_H // 2)
        pygame.draw.rect(surf, theme.MENU_PANEL, rect, border_radius=12)
        pygame.draw.rect(surf, theme.NEON_CYAN, rect, 2, border_radius=12)
        theme.draw_text(surf, tr(self.lang, "undo.ask"),
                        (rect.centerx, rect.top + 46), 21, theme.TEXT, center=True)
        theme.draw_text(surf, tr(self.lang, "undo.accept"),
                        (rect.centerx, rect.top + 80), 19, theme.TEXT_DIM, center=True)
        self._undo_yes = Button((rect.centerx - 150, rect.bottom - 64, 130, 44),
                                tr(self.lang, "undo.yes"), 20)
        self._undo_no = Button((rect.centerx + 20, rect.bottom - 64, 130, 44),
                               tr(self.lang, "undo.no"), 20)
        self._undo_yes.draw(surf)
        self._undo_no.draw(surf)


def _menu_scene():
    from .menu import MenuScene

    return MenuScene()
