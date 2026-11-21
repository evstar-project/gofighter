"""Главное меню: слева список пунктов с выпадающими настройками, справа арт."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field

import pygame

from ..engine.core import BLACK, WHITE
from ..timer import ClockSettings
from . import menu_art, theme
from .common import GameConfig

TIMER_PRESETS = [
    ("5 мин", ClockSettings(main_time=300, periods=3, period_time=30)),
    ("10 мин", ClockSettings(main_time=600, periods=3, period_time=30)),
    ("20 мин", ClockSettings(main_time=1200, periods=3, period_time=30)),
]

MODE_NAMES = {"bot": "С роботом", "hotseat": "Два игрока", "net": "По сети"}
DIFF_NAMES = {"easy": "Лёгкий", "medium": "Средний", "hard": "Сложный"}
COLOR_NAMES = {BLACK: "Чёрные", WHITE: "Белые", "random": "Случайно"}

MENU_X = 56
MENU_W = 400
ITEMS_Y = 196
ITEM_H = 56
ITEM_GAP = 12
FLYOUT_W = 300
FLYOUT_ROW_H = 46
OPTION = tuple[str, bool, Callable[[], None]]  # подпись, активна?, применить


@dataclass
class _Item:
    key: str
    caption: str
    value: str
    rect: pygame.Rect = field(default_factory=pygame.Rect)


class MenuScene:
    def __init__(self):
        self.next = None
        self.size = 9
        self.mode = "bot"
        self.difficulty = "medium"
        self.player_color: int | str = BLACK
        self.timer_on = True
        self.timer_preset = 1
        self.time = 0.0
        self.open_group: str | None = None
        self.fly_anim = 0.0  # 0..1, ход выезда панели настроек
        self.hover_item: str | None = None
        self.hover_option: int | None = None
        self.mouse: tuple[int, int] = (0, 0)
        art_x = MENU_X + MENU_W + 30
        self.art = menu_art.MenuArt(
            pygame.Rect(art_x, 0, theme.WINDOW_W - art_x, theme.WINDOW_H)
        )
        self._build()

    # ------------------------------------------------------------- построение

    def _build(self) -> None:
        specs: list[tuple[str, str, str]] = [
            ("size", "Размер доски", f"{self.size}×{self.size}"),
            ("mode", "Режим", MODE_NAMES[self.mode]),
        ]
        if self.mode == "bot":
            specs.append(("difficulty", "Сложность робота",
                          DIFF_NAMES[self.difficulty]))
            specs.append(("color", "Ваш цвет", COLOR_NAMES[self.player_color]))
        specs.append(("timer", "Таймер", self._timer_text()))
        self._items: list[_Item] = []
        y = ITEMS_Y
        for key, caption, value in specs:
            self._items.append(
                _Item(key, caption, value,
                      pygame.Rect(MENU_X, y, MENU_W, ITEM_H))
            )
            y += ITEM_H + ITEM_GAP
        # обе кнопки одинакового размера у нижнего края; отступ от низа
        # равен отступу от верха до заголовка (60)
        gap = 18
        bottom = theme.WINDOW_H - 60
        self.quit_rect = pygame.Rect(MENU_X, bottom - ITEM_H, MENU_W, ITEM_H)
        self.start_rect = pygame.Rect(MENU_X, bottom - 2 * ITEM_H - gap,
                                      MENU_W, ITEM_H)

    def _timer_text(self) -> str:
        if not self.timer_on:
            return "Выключен"
        return f"Вкл · {TIMER_PRESETS[self.timer_preset][0]}"

    def _relayout(self) -> None:
        """Пересчитать геометрию после смены логического размера окна."""
        art_x = MENU_X + MENU_W + 30
        self.art = menu_art.MenuArt(
            pygame.Rect(art_x, 0, theme.WINDOW_W - art_x, theme.WINDOW_H)
        )
        self._build()

    def _group_options(self) -> list[OPTION]:
        g = self.open_group
        if g == "size":
            return [(f"{s}×{s}", self.size == s,
                     lambda s=s: self._set("size", s)) for s in (9, 13, 19)]
        if g == "mode":
            return [(MODE_NAMES[k], self.mode == k,
                     lambda k=k: self._set("mode", k))
                    for k in ("bot", "hotseat", "net")]
        if g == "difficulty":
            return [(DIFF_NAMES[k], self.difficulty == k,
                     lambda k=k: self._set("difficulty", k))
                    for k in ("easy", "medium", "hard")]
        if g == "color":
            return [(COLOR_NAMES[k], self.player_color == k,
                     lambda k=k: self._set("player_color", k))
                    for k in (BLACK, WHITE, "random")]
        if g == "timer":
            opts: list[OPTION] = [
                ("Включён", self.timer_on, self._timer_enable),
                ("Выключен", not self.timer_on, self._timer_disable),
            ]
            opts += [
                (f"{label} (3×30)", self.timer_on and self.timer_preset == i,
                 lambda i=i: self._timer_preset_set(i))
                for i, (label, _) in enumerate(TIMER_PRESETS)
            ]
            return opts
        return []

    def _set(self, attr: str, value) -> None:
        setattr(self, attr, value)
        self._build()

    def _timer_enable(self) -> None:
        self.timer_on = True
        self._build()

    def _timer_disable(self) -> None:
        self.timer_on = False
        self._build()

    def _timer_preset_set(self, i: int) -> None:
        self.timer_on = True
        self.timer_preset = i
        self._build()

    # ---------------------------------------------------------------- события

    def handle(self, events, dt) -> None:
        self.time += dt
        target = 1.0 if self.open_group else 0.0
        self.fly_anim = max(0.0, min(1.0,
                                     self.fly_anim + (6 if target else -10) * dt))
        for event in events:
            if event.type == pygame.MOUSEMOTION:
                self.mouse = event.pos
                self._update_hover()
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:
                    self._click(event.pos)
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE and self.open_group:
                    self.open_group = None

    def _update_hover(self) -> None:
        self.hover_item = next(
            (i.key for i in self._items if i.rect.collidepoint(self.mouse)),
            None,
        )
        self.hover_option = None
        if self.open_group:
            for idx, rect in enumerate(self._flyout_rows()):
                if rect.collidepoint(self.mouse):
                    self.hover_option = idx
                    break
        self.start_hover = self.start_rect.collidepoint(self.mouse)
        self.quit_hover = self.quit_rect.collidepoint(self.mouse)

    def _flyout_anchor(self) -> _Item | None:
        return next((i for i in self._items if i.key == self.open_group), None)

    def _flyout_rows(self) -> list[pygame.Rect]:
        anchor = self._flyout_anchor()
        if anchor is None:
            return []
        x = MENU_X + MENU_W + 20 - int((1 - self.fly_anim) * 26)
        top = anchor.rect.top - 8
        return [
            pygame.Rect(x, top + 10 + i * FLYOUT_ROW_H,
                        FLYOUT_W, FLYOUT_ROW_H)
            for i in range(len(self._group_options()))
        ]

    def _click(self, pos: tuple[int, int]) -> None:
        for item in self._items:
            if item.rect.collidepoint(pos):
                # повторный клик по открытому пункту закрывает панель
                self.open_group = None if self.open_group == item.key else item.key
                self.fly_anim = min(self.fly_anim, 0.35)
                return
        for idx, rect in enumerate(self._flyout_rows()):
            if rect.collidepoint(pos):
                self._group_options()[idx][2]()
                self.open_group = None
                return
        if self.start_rect.collidepoint(pos):
            self._start()
            return
        if self.quit_rect.collidepoint(pos):
            self._quit()
            return
        self.open_group = None  # клик мимо — закрыть панель

    # ---------------------------------------------------------------- запуск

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
        pygame.event.post(pygame.event.Event(pygame.QUIT))

    # ------------------------------------------------------------------ отрисовка

    def draw(self, surf) -> None:
        surf.fill(theme.BG)
        self.art.draw(surf, self.time)
        self._draw_divider(surf)
        self._draw_header(surf)
        self._draw_items(surf)
        self._draw_start_quit(surf)
        if self.open_group and self.fly_anim > 0.0:
            self._draw_flyout(surf)

    def _glow_text(self, surf, text: str, pos, size: int, color, bold=True):
        return theme.draw_glow(surf, text, pos, size, color, bold)

    def _draw_header(self, surf) -> None:
        rect = self._glow_text(surf, "ГО-ТРЕНАЖЁР", (MENU_X, 60), 46,
                               theme.NEON_CYAN)
        bar = pygame.Rect(MENU_X, rect.bottom + 14, 170, 3)
        pygame.draw.rect(surf, theme.NEON_MAGENTA, bar, border_radius=2)
        pygame.draw.rect(surf, theme.NEON_CYAN,
                         (bar.left, bar.top, bar.width // 2, bar.height),
                         border_radius=2)
        theme.draw_text(surf, "gofighter — учитесь игре в Го",
                        (MENU_X, rect.bottom + 30), 18, theme.TEXT_DIM)

    def _draw_items(self, surf) -> None:
        for item in self._items:
            hovered = self.hover_item == item.key
            opened = self.open_group == item.key
            fill = (34, 38, 56) if hovered else theme.MENU_PANEL
            border = theme.NEON_CYAN if opened else (
                theme.NEON_MAGENTA if hovered else theme.BORDER)
            pygame.draw.rect(surf, fill, item.rect, border_radius=10)
            pygame.draw.rect(surf, border, item.rect, 1, border_radius=10)
            cy = item.rect.centery
            img = theme.font(21).render(item.caption, True, theme.TEXT)
            surf.blit(img, img.get_rect(left=item.rect.left + 20, centery=cy))
            value_color = theme.NEON_CYAN if opened else theme.TEXT_DIM
            img = theme.font(17).render(item.value, True, value_color)
            surf.blit(img, img.get_rect(right=item.rect.right - 20,
                                        centery=cy))
            if opened:
                pygame.draw.circle(surf, theme.NEON_CYAN,
                                   (item.rect.right - 14, item.rect.top + 14), 3)

    def _draw_start_quit(self, surf) -> None:
        hovered = getattr(self, "start_hover", False)
        fill = (16, 44, 52) if hovered else (12, 26, 34)
        pygame.draw.rect(surf, fill, self.start_rect, border_radius=10)
        pygame.draw.rect(surf, theme.NEON_CYAN, self.start_rect, 2,
                         border_radius=10)
        theme.draw_text(surf, "Начать партию", self.start_rect.center,
                        26, theme.NEON_CYAN if hovered else theme.TEXT,
                        bold=True, center=True)
        q_fill = (34, 38, 56) if getattr(self, "quit_hover", False) else theme.MENU_PANEL
        pygame.draw.rect(surf, q_fill, self.quit_rect, border_radius=10)
        pygame.draw.rect(surf, theme.BORDER, self.quit_rect, 1, border_radius=10)
        theme.draw_text(surf, "Выход", self.quit_rect.center,
                        20, theme.TEXT, center=True)

    def _draw_divider(self, surf) -> None:
        x = MENU_X + MENU_W + 30 - 14
        h = theme.WINDOW_H - 120
        strip = pygame.Surface((2, h), pygame.SRCALPHA)
        pygame.draw.line(strip, (*theme.NEON_CYAN, 60), (0, 0), (0, h))
        pygame.draw.line(strip, (*theme.BORDER, 160), (1, 0), (1, h))
        surf.blit(strip, (x, 60))

    def _draw_flyout(self, surf) -> None:
        options = self._group_options()
        rows = self._flyout_rows()
        if not rows:
            return
        # затемнение арта за открытой панелью
        dim = pygame.Surface(self.art.rect.size, pygame.SRCALPHA)
        dim.fill((4, 6, 14, int(110 * self.fly_anim)))
        surf.blit(dim, self.art.rect)
        # панель и пункты — на прозрачной поверхности, иначе альфа цветов
        # на обычном экране молча отбрасывается
        panel = pygame.Rect(rows[0].left - 10, rows[0].top - 10,
                            FLYOUT_W + 20,
                            FLYOUT_ROW_H * len(rows) + 20)
        overlay = pygame.Surface(panel.size, pygame.SRCALPHA)
        pygame.draw.rect(overlay, (*theme.MENU_PANEL, 250), overlay.get_rect(),
                         border_radius=12)
        pygame.draw.rect(overlay, (*theme.NEON_CYAN, 210), overlay.get_rect(),
                         1, border_radius=12)
        for idx, ((label, active, _), rect) in enumerate(zip(options, rows)):
            local = rect.move(-panel.left, -panel.top)
            if idx == self.hover_option and not active:
                pygame.draw.rect(overlay, (255, 255, 255, 16), local,
                                 border_radius=8)
            if active:
                pygame.draw.rect(overlay, (*theme.NEON_MAGENTA, 70),
                                 local.inflate(0, -6), border_radius=8)
                pygame.draw.rect(overlay, (*theme.NEON_MAGENTA, 220),
                                 local.inflate(0, -6), 1, border_radius=8)
            color = theme.TEXT if active else theme.TEXT_DIM
            img = theme.font(19).render(label, True, color)
            overlay.blit(img, img.get_rect(left=local.left + 16,
                                           centery=local.centery))
            if active:
                pygame.draw.circle(overlay, theme.NEON_MAGENTA,
                                   (local.right - 16, local.centery), 4)
        surf.blit(overlay, panel)
