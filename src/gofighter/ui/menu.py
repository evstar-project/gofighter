"""Главное меню: слева список пунктов с выпадающими настройками, справа арт.

Настройки сохраняются в JSON и подхватываются при возврате в меню
и при следующем запуске приложения.
"""

from __future__ import annotations

import json
import math
import os
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pygame

from ..engine.core import BLACK, WHITE
from ..timer import ClockSettings
from . import chiptune, menu_art, theme
from .common import GameConfig

TIMER_PRESETS = [
    ("5 мин", ClockSettings(main_time=300, periods=3, period_time=30)),
    ("10 мин", ClockSettings(main_time=600, periods=3, period_time=30)),
    ("20 мин", ClockSettings(main_time=1200, periods=3, period_time=30)),
]

MODE_NAMES = {"bot": "С роботом", "hotseat": "Два игрока", "net": "По сети"}
DIFF_NAMES = {"easy": "Лёгкий", "medium": "Средний", "hard": "Сложный"}
COLOR_NAMES = {BLACK: "Чёрные", WHITE: "Белые", "random": "Случайно"}

SIDE_GAP = 28  # отступ от края окна до колонки и от колонки до линии
MENU_X = SIDE_GAP
MENU_W = 400
ITEMS_Y = 180
ITEM_H = 56
ITEM_GAP = 12
DIVIDER_X = MENU_X + MENU_W + SIDE_GAP  # 512
ART_X = DIVIDER_X + 2  # арт вплотную к линии — она замыкает границу фона
FLYOUT_W = 300
FLYOUT_ROW_H = 46
OPTION = tuple[str, bool, Callable[[], None]]  # подпись, активна?, применить


def _config_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home()))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "gofighter"


def load_settings() -> dict:
    """Настройки меню из JSON; битый или отсутствующий файл — дефолты."""
    defaults = {
        "size": 9,
        "mode": "bot",
        "difficulty": "medium",
        "player_color": BLACK,
        "timer_on": True,
        "timer_preset": 1,
        "music_on": True,
    }
    try:
        raw = json.loads((_config_dir() / "settings.json").read_text("utf-8"))
        if not isinstance(raw, dict):
            return defaults
    except (OSError, ValueError):
        return defaults
    settings = defaults | {k: raw[k] for k in defaults if k in raw}
    if settings["size"] not in (9, 13, 19):
        settings["size"] = defaults["size"]
    if settings["mode"] not in MODE_NAMES:
        settings["mode"] = defaults["mode"]
    if settings["difficulty"] not in DIFF_NAMES:
        settings["difficulty"] = defaults["difficulty"]
    if settings["player_color"] not in COLOR_NAMES:
        settings["player_color"] = defaults["player_color"]
    if not isinstance(settings["timer_on"], bool):
        settings["timer_on"] = defaults["timer_on"]
    if not isinstance(settings["timer_preset"], int) \
            or not 0 <= settings["timer_preset"] < len(TIMER_PRESETS):
        settings["timer_preset"] = defaults["timer_preset"]
    if not isinstance(settings["music_on"], bool):
        settings["music_on"] = defaults["music_on"]
    return settings


def save_settings(settings: dict) -> None:
    """Записать настройки; сбой молча игнорируем (нет прав на каталог и т.п.)."""
    try:
        path = _config_dir() / "settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(settings, ensure_ascii=False, indent=2),
                        "utf-8")
    except OSError:
        pass


@dataclass
class _Item:
    key: str
    caption: str
    value: str
    rect: pygame.Rect = field(default_factory=pygame.Rect)


class MenuScene:
    def __init__(self):
        self.next = None
        saved = load_settings()
        self.size = saved["size"]
        self.mode = saved["mode"]
        self.difficulty = saved["difficulty"]
        self.player_color: int | str = saved["player_color"]
        self.timer_on = saved["timer_on"]
        self.timer_preset = saved["timer_preset"]
        self.music_on = saved["music_on"]
        self.lang = "ru"  # заготовка переключателя языка (перевод не подключён)
        self.time = 0.0
        self.open_group: str | None = None
        self.fly_anim = 0.0  # 0..1, ход выезда панели настроек
        self.hover_item: str | None = None
        self.hover_option: int | None = None
        self.mouse: tuple[int, int] = (0, 0)
        art_x = ART_X
        self.art = menu_art.MenuArt(
            pygame.Rect(art_x, 0, theme.WINDOW_W - art_x, theme.WINDOW_H)
        )
        self._build()
        chiptune.set_muted(not self.music_on)
        chiptune.play_theme()

    def on_leave(self) -> None:
        chiptune.stop_theme()

    # ------------------------------------------------------------- построение

    def _build(self) -> None:
        # любое изменение настройки проходит через _build — сохраняем здесь
        save_settings(self._settings_dict())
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
        # кнопки прижаты к низу; отступ от края = отступ заголовка сверху (30)
        gap = 18
        bottom = theme.WINDOW_H - 30
        self.quit_rect = pygame.Rect(MENU_X, bottom - ITEM_H, MENU_W, ITEM_H)
        self.start_rect = pygame.Rect(MENU_X, bottom - 2 * ITEM_H - gap,
                                      MENU_W, ITEM_H)
        # угол экрана: переключатель языка и кнопка музыки
        s = 36
        self.music_rect = pygame.Rect(theme.WINDOW_W - SIDE_GAP - s,
                                      theme.WINDOW_H - SIDE_GAP - s, s, s)
        self.lang_rect = self.music_rect.move(-(s + 12), 0)

    def _settings_dict(self) -> dict:
        return {
            "size": self.size,
            "mode": self.mode,
            "difficulty": self.difficulty,
            "player_color": self.player_color,
            "timer_on": self.timer_on,
            "timer_preset": self.timer_preset,
            "music_on": self.music_on,
        }

    def _timer_text(self) -> str:
        if not self.timer_on:
            return "Выключен"
        return f"Вкл · {TIMER_PRESETS[self.timer_preset][0]}"

    def _relayout(self) -> None:
        """Пересчитать геометрию после смены логического размера окна."""
        art_x = ART_X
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
        self.music_hover = self.music_rect.collidepoint(self.mouse)
        self.lang_hover = self.lang_rect.collidepoint(self.mouse)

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
        if self.music_rect.collidepoint(pos):
            self._toggle_music()
            return
        if self.lang_rect.collidepoint(pos):
            self.lang = "en" if self.lang == "ru" else "ru"
            return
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

    def _toggle_music(self) -> None:
        self.music_on = not self.music_on
        chiptune.set_muted(not self.music_on)
        save_settings(self._settings_dict())

    # ------------------------------------------------------------------ отрисовка

    def draw(self, surf) -> None:
        surf.fill(theme.BG)
        self.art.draw(surf, self.time)
        self._draw_divider(surf)
        self._draw_header(surf)
        self._draw_items(surf)
        self._draw_start_quit(surf)
        self._draw_music_button(surf)
        self._draw_lang_button(surf)
        if self.open_group and self.fly_anim > 0.0:
            self._draw_flyout(surf)

    def _glow_text(self, surf, text: str, pos, size: int, color, bold=True):
        return theme.draw_glow(surf, text, pos, size, color, bold)

    def _draw_header(self, surf) -> None:
        rect = self._glow_text(surf, "ГО-ТРЕНАЖЁР", (MENU_X, 30), 46,
                               theme.NEON_CYAN)
        bar = pygame.Rect(MENU_X, rect.bottom + 14, 170, 3)
        pygame.draw.rect(surf, theme.NEON_MAGENTA, bar, border_radius=2)
        pygame.draw.rect(surf, theme.NEON_CYAN,
                         (bar.left, bar.top, bar.width // 2, bar.height),
                         border_radius=2)
        theme.draw_text(surf, "учитесь игре в Го",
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

    def _draw_music_button(self, surf) -> None:
        """Динамик с волнами / перечёркнутый — переключатель темы.
        Границы и подложка видны только при наведении."""
        rect = self.music_rect
        hovered = getattr(self, "music_hover", False)
        if hovered:
            pygame.draw.rect(surf, theme.MENU_PANEL, rect, border_radius=9)
            pygame.draw.rect(surf, theme.NEON_MAGENTA, rect, 1,
                             border_radius=9)
        cx, cy = rect.center
        color = theme.NEON_CYAN if self.music_on else theme.TEXT_DIM
        # корпус: кубик слева + раструб
        pygame.draw.rect(surf, color, (cx - 10, cy - 3, 4, 6))
        pygame.draw.polygon(surf, color,
                            [(cx - 6, cy - 5), (cx - 6, cy + 5),
                             (cx + 1, cy + 9), (cx + 1, cy - 9)])
        if self.music_on:
            # две волны справа
            pygame.draw.arc(surf, color, (cx + 4, cy - 4, 7, 8),
                            -math.pi / 2, math.pi / 2, 1)
            pygame.draw.arc(surf, color, (cx + 5, cy - 7, 11, 14),
                            -math.pi / 2, math.pi / 2, 1)
        else:
            # крест поверх места волн
            pygame.draw.line(surf, theme.NEON_MAGENTA,
                             (cx + 5, cy - 6), (cx + 15, cy + 6), 2)
            pygame.draw.line(surf, theme.NEON_MAGENTA,
                             (cx + 15, cy - 6), (cx + 5, cy + 6), 2)

    def _draw_lang_button(self, surf) -> None:
        """Заготовка переключателя языка: по клику меняет Ru/En.
        Границы и подложка видны только при наведении."""
        rect = self.lang_rect
        hovered = getattr(self, "lang_hover", False)
        if hovered:
            pygame.draw.rect(surf, theme.MENU_PANEL, rect, border_radius=9)
            pygame.draw.rect(surf, theme.NEON_MAGENTA, rect, 1,
                             border_radius=9)
        label = "Ru" if self.lang == "ru" else "En"
        theme.draw_text(surf, label, rect.center, 15, theme.NEON_CYAN,
                        bold=True, center=True)

    def _draw_divider(self, surf) -> None:
        h = theme.WINDOW_H
        strip = pygame.Surface((2, h), pygame.SRCALPHA)
        pygame.draw.line(strip, (*theme.NEON_CYAN, 60), (0, 0), (0, h))
        pygame.draw.line(strip, (*theme.BORDER, 160), (1, 0), (1, h))
        surf.blit(strip, (DIVIDER_X, 0))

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
