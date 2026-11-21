"""Главное меню: выбор режима, размера доски, сложности, таймера."""

from __future__ import annotations

import random

from ..engine.core import BLACK, WHITE
from ..timer import ClockSettings
from . import theme
from .common import GameConfig
from .widgets import Button

TIMER_PRESETS = [
    ("5 мин", ClockSettings(main_time=300, periods=3, period_time=30)),
    ("10 мин", ClockSettings(main_time=600, periods=3, period_time=30)),
    ("20 мин", ClockSettings(main_time=1200, periods=3, period_time=30)),
]

MODE_NAMES = {"bot": "С роботом", "hotseat": "Два игрока", "net": "По сети"}
DIFF_NAMES = {"easy": "Лёгкий", "medium": "Средний", "hard": "Сложный"}
COLOR_NAMES = {BLACK: "Чёрные", WHITE: "Белые", "random": "Случайно"}


class MenuScene:
    def __init__(self):
        self.next = None
        self.size = 9
        self.mode = "bot"
        self.difficulty = "medium"
        self.player_color: int | str = BLACK
        self.timer_on = True
        self.timer_preset = 1
        self.rows: list[tuple[str, list[Button]]] = []
        self._build()

    # ------------------------------------------------------------- построение

    def _build(self) -> None:
        cx = theme.WINDOW_W // 2
        y = 225
        self.rows = []

        def row(caption: str, options: list[tuple[str, Button]]):
            nonlocal y
            self.rows.append((caption, [b for _, b in options]))
            x = cx - (len(options) * 130 - 20) // 2
            for text, btn in options:
                btn.rect.topleft = (x, y)
                x += 130
            y += 78

        row(
            "Размер доски",
            [
                (str(s), Button((0, 0, 116, 40), f"{s}×{s}", 20,
                                active=self.size == s))
                for s in (9, 13, 19)
            ],
        )
        row(
            "Режим",
            [
                (key, Button((0, 0, 116, 40), MODE_NAMES[key], 20,
                             active=self.mode == key))
                for key in ("bot", "hotseat", "net")
            ],
        )
        row(
            "Сложность робота",
            [
                (key, Button((0, 0, 116, 40), DIFF_NAMES[key], 20,
                             active=self.difficulty == key))
                for key in ("easy", "medium", "hard")
            ],
        )
        row(
            "Ваш цвет (против робота)",
            [
                (key, Button((0, 0, 116, 40), COLOR_NAMES[key], 20,
                             active=self.player_color == key))
                for key in (BLACK, WHITE, "random")
            ],
        )
        row(
            "Таймер (бёёми 3×30)",
            [
                ("on", Button((0, 0, 116, 40),
                              "Включён" if self.timer_on else "Выключен", 20,
                              active=self.timer_on)),
                *[
                    (i, Button((0, 0, 116, 40), label, 20,
                               enabled=self.timer_on, active=self.timer_preset == i))
                    for i, (label, _) in enumerate(TIMER_PRESETS)
                ],
            ],
        )

        start = Button((cx - 130, y + 24, 260, 54), "Начать партию", 26)
        quit_ = Button((cx - 130, y + 94, 260, 44), "Выход", 22)
        self.rows.append(("", [start, quit_]))
        self._actions = self._collect_actions()

    def _collect_actions(self):
        size_row = self.rows[0][1]
        mode_row = self.rows[1][1]
        diff_row = self.rows[2][1]
        color_row = self.rows[3][1]
        timer_row = self.rows[4][1]
        start, quit_ = self.rows[5][1]

        actions = {}
        for btn, size in zip(size_row, (9, 13, 19)):
            actions[id(btn)] = lambda size=size: self._set("size", size)
        for btn, key in zip(mode_row, ("bot", "hotseat", "net")):
            actions[id(btn)] = lambda key=key: self._set("mode", key)
        for btn, key in zip(diff_row, ("easy", "medium", "hard")):
            actions[id(btn)] = lambda key=key: self._set("difficulty", key)
        for btn, key in zip(color_row, (BLACK, WHITE, "random")):
            actions[id(btn)] = lambda key=key: self._set("player_color", key)
        actions[id(timer_row[0])] = self._toggle_timer
        for i, btn in enumerate(timer_row[1:]):
            actions[id(btn)] = lambda i=i: self._set("timer_preset", i)
        actions[id(start)] = self._start
        actions[id(quit_)] = self._quit
        return actions

    def _set(self, attr: str, value) -> None:
        setattr(self, attr, value)
        self._build()

    def _toggle_timer(self) -> None:
        self.timer_on = not self.timer_on
        self._build()

    # ---------------------------------------------------------------- события

    def handle(self, events, dt) -> None:
        for event in events:
            for _, buttons in self.rows:
                for btn in buttons:
                    if btn.handle(event):
                        self._actions[id(btn)]()
                        return

    def _make_config(self) -> GameConfig:
        player = self.player_color
        if player == "random":
            player = random.choice([BLACK, WHITE])
        clock = TIMER_PRESETS[self.timer_preset][1] if self.timer_on else None
        return GameConfig(
            size=self.size,
            mode=self.mode,
            difficulty=self.difficulty,
            bot_color=WHITE if player == BLACK else BLACK,
            clock=clock,
        )

    def _start(self) -> None:
        config = self._make_config()
        if config.mode == "net":
            from .net_scene import NetSetupScene

            self.next = NetSetupScene(config)
        else:
            from .game_scene import GameScene

            self.next = GameScene(config)

    def _quit(self) -> None:
        import pygame

        pygame.event.post(pygame.event.Event(pygame.QUIT))

    # ------------------------------------------------------------------ отрисовка

    def draw(self, surf) -> None:
        surf.fill(theme.BG)
        theme.draw_text(surf, "ГО-ТРЕНАЖЁР", (theme.WINDOW_W // 2, 120),
                        64, theme.ACCENT, bold=True, center=True)
        theme.draw_text(surf, "gofighter — учитесь игре в Го", (theme.WINDOW_W // 2, 170),
                        22, theme.TEXT_DIM, center=True)
        for caption, buttons in self.rows:
            if caption:
                theme.draw_text(surf, caption, (theme.WINDOW_W // 2, buttons[0].rect.top - 24),
                                18, theme.TEXT_DIM, center=True)
            for btn in buttons:
                btn.draw(surf)
