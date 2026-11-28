"""Главное меню: слева список пунктов с выпадающими настройками, справа арт.

Настройки сохраняются в JSON и подхватываются при возврате в меню
и при следующем запуске приложения.
"""

from __future__ import annotations

import json
import math
import os
import random
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pygame

from .. import sgf
from ..engine.core import BLACK, WHITE
from ..timer import ClockSettings
from . import chiptune, glossary, menu_art, samurai, theme
from .common import SAVES_DIR, GameConfig
from .i18n import tr

# подписи берутся из i18n по этим ключам — здесь только наборы допустимых значений
MODE_KEYS = ("bot", "hotseat", "net")
DIFF_KEYS = ("easy", "medium", "hard")
COLOR_KEYS = {BLACK: "color.black", WHITE: "color.white",
              "random": "color.random"}
TIMER_PRESETS = [  # (минуты, настройки часов) — единицы подписи из i18n
    (5, ClockSettings(main_time=300, periods=3, period_time=30)),
    (10, ClockSettings(main_time=600, periods=3, period_time=30)),
    (20, ClockSettings(main_time=1200, periods=3, period_time=30)),
]

SIDE_GAP = 28  # отступ от края окна до колонки и от колонки до линии
MENU_X = SIDE_GAP
MENU_W = 400
ITEMS_Y = 180
ITEM_H = 56
ITEM_GAP = 12
DIVIDER_X = MENU_X + MENU_W + SIDE_GAP  # 512
ART_X = DIVIDER_X + 2  # арт вплотную к линии — она замыкает границу фона
FLYOUT_W = 300
LOAD_ROW_W = 330  # строки панели загрузки шире: справа зона крестика удаления
FLYOUT_ROW_H = 46
OPTION = tuple[str, bool, Callable[[], None]]  # подпись, активна?, применить
# прямоугольник строки, подпись, активна?, действие (None — строка выключена)
FLYOUT_ROW = tuple[pygame.Rect, str, bool, Callable[[], None] | None]
LOAD_NAME_RE = re.compile(r"go-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})\d{2}\.sgf")
MAX_LOAD_ROWS = 10  # столько сохранений помещается в панель над кнопками
LIB_PANEL_W = 780  # модалка библиотеки терминов (уменьшается под малое окно)
LIB_PANEL_H = 560
LIB_LINE_H = {"term": 28, "def": 22, "gap": 12}  # высоты строк словаря
WAR_CLICKS = 5       # пасхалка: столько кликов по верхнему чёрному камню
WAR_CLICK_WINDOW = 2.0  # секунд между кликами, иначе счётчик сгорает
WAR_PANEL_W = 640
WAR_PANEL_H = 560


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
        "melody": 0,
        "lang": "ru",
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
    if settings["mode"] not in MODE_KEYS:
        settings["mode"] = defaults["mode"]
    if settings["difficulty"] not in DIFF_KEYS:
        settings["difficulty"] = defaults["difficulty"]
    if settings["player_color"] not in COLOR_KEYS:
        settings["player_color"] = defaults["player_color"]
    if not isinstance(settings["timer_on"], bool):
        settings["timer_on"] = defaults["timer_on"]
    if not isinstance(settings["timer_preset"], int) \
            or not 0 <= settings["timer_preset"] < len(TIMER_PRESETS):
        settings["timer_preset"] = defaults["timer_preset"]
    if not isinstance(settings["music_on"], bool):
        settings["music_on"] = defaults["music_on"]
    if not isinstance(settings["melody"], int) \
            or not 0 <= settings["melody"] < chiptune.theme_count():
        settings["melody"] = defaults["melody"]
    if settings["lang"] not in ("ru", "en"):
        settings["lang"] = defaults["lang"]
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


def _save_label_date(path: Path) -> str:
    """Дата и время из имени вида go-YYYYMMDD-HHMMSS.sgf → ДД.ММ.ГГ ЧЧ:ММ."""
    m = LOAD_NAME_RE.fullmatch(path.name)
    if not m:
        return path.stem
    y, mo, d, h, mi = m.groups()
    return f"{d}.{mo}.{y[2:]} {h}:{mi}"


def _wrap(font, text: str, width: int) -> list[str]:
    """Разбить текст на строки не шире width пикселей, перенос по словам."""
    lines: list[str] = []
    cur = ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and font.size(trial)[0] > width:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def _draw_item_icon(surf: pygame.Surface, key: str,
                    center: tuple[int, int], color) -> None:
    """Неоновая пиктограмма пункта меню (~24px), рисуется примитивами pygame."""
    ix, iy = center
    if key == "size":  # мини-доска с хоси
        rect = pygame.Rect(0, 0, 22, 22)
        rect.center = (ix, iy)
        pygame.draw.rect(surf, color, rect, 1, border_radius=3)
        for k in (-1, 1):
            pygame.draw.line(surf, color, (ix + k * 4, rect.top + 3),
                             (ix + k * 4, rect.bottom - 3))
            pygame.draw.line(surf, color, (rect.left + 3, iy + k * 4),
                             (rect.right - 3, iy + k * 4))
        pygame.draw.circle(surf, color, (ix, iy), 1)
    elif key == "mode":  # геймпад
        body = pygame.Rect(0, 0, 26, 14)
        body.center = (ix, iy)
        pygame.draw.rect(surf, color, body, 1, border_radius=7)
        pygame.draw.line(surf, color, (ix - 9, iy), (ix - 5, iy), 2)
        pygame.draw.line(surf, color, (ix - 7, iy - 2), (ix - 7, iy + 2), 2)
        pygame.draw.circle(surf, color, (ix + 5, iy - 2), 1)
        pygame.draw.circle(surf, color, (ix + 9, iy + 2), 1)
    elif key == "difficulty":  # три растущих столбика уровня
        for k, h in enumerate((8, 13, 18)):
            bx = ix - 10 + k * 7
            pygame.draw.line(surf, color, (bx, iy + 9), (bx, iy + 9 - h), 3)
    elif key == "timer":  # циферблат со стрелками
        pygame.draw.circle(surf, color, (ix, iy), 11, 1)
        pygame.draw.line(surf, color, (ix, iy), (ix, iy - 7), 2)
        pygame.draw.line(surf, color, (ix, iy), (ix + 5, iy + 3), 2)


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
        self.melody = saved["melody"]
        self.lang = saved["lang"]
        self.time = 0.0
        self.open_group: str | None = None
        self.fly_anim = 0.0  # 0..1, ход выезда панели настроек
        self.hover_item: str | None = None
        self.hover_option: int | None = None
        self.hover_delete = False  # мышь над крестиком строки сохранения
        self.mouse: tuple[int, int] = (0, 0)
        self.load_error: str | None = None  # сбой чтения сохранения
        self.library_open = False  # модалка библиотеки терминов
        self.lib_scroll = 0.0
        self.lib_max_scroll = 0.0  # пересчитывается при отрисовке модалки
        # пасхалка: модалка о вечной войне самурая и ронина
        self.war_open = False
        self._stone_clicks = 0
        self._stone_click_at = -WAR_CLICK_WINDOW
        self._war_samurai: dict[int, samurai.Samurai] | None = None  # лениво
        self._war_time = 0.0
        self._war_round = 0
        self._load_entries: list[tuple[Path, str]] | None = None  # ленивый кэш
        art_x = ART_X
        self.art = menu_art.MenuArt(
            pygame.Rect(art_x, 0, theme.WINDOW_W - art_x, theme.WINDOW_H)
        )
        self._build()
        chiptune.set_muted(not self.music_on)
        chiptune.select_theme(self.melody)
        chiptune.play_theme()

    def on_leave(self) -> None:
        # тему не глушим: включённая музыка продолжает играть в партии.
        # Порядок в app.py такой, что сцена создана раньше on_leave старой —
        # пауза тут навсегда гасила бы музыку при старте игры.
        pass

    # ------------------------------------------------------------- построение

    def _build(self) -> None:
        # любое изменение настройки проходит через _build — сохраняем здесь
        save_settings(self._settings_dict())
        specs: list[tuple[str, str, str]] = [
            ("size", tr(self.lang, "item.size"), f"{self.size}×{self.size}"),
            ("mode", tr(self.lang, "item.mode"),
             tr(self.lang, f"mode.{self.mode}")),
        ]
        if self.mode == "bot":
            specs.append(("difficulty", tr(self.lang, "item.difficulty"),
                          tr(self.lang, f"diff.{self.difficulty}")))
            specs.append(("color", tr(self.lang, "item.color"),
                          tr(self.lang, COLOR_KEYS[self.player_color])))
        specs.append(("timer", tr(self.lang, "item.timer"), self._timer_text()))
        self._items: list[_Item] = []
        y = ITEMS_Y
        for key, caption, value in specs:
            self._items.append(
                _Item(key, caption, value,
                      pygame.Rect(MENU_X, y, MENU_W, ITEM_H))
            )
            y += ITEM_H + ITEM_GAP
        # кнопки прижаты к низу; отступ от края = отступ заголовка сверху (30)
        gap = 12
        bottom = theme.WINDOW_H - 30
        load_w = ITEM_H  # Загрузить — квадратная кнопка-иконка
        self.start_rect = pygame.Rect(MENU_X, bottom - ITEM_H,
                                      MENU_W - load_w - gap, ITEM_H)
        self.load_rect = pygame.Rect(self.start_rect.right + gap,
                                     bottom - ITEM_H, load_w, ITEM_H)
        # угол экрана: иконка выхода справа сверху; снизу справа в ряд —
        # музыка, нота (мелодия) и язык; левее сразу за разделителем Alt+Enter
        s = 44
        self.quit_rect = pygame.Rect(theme.WINDOW_W - SIDE_GAP - s, 26, s, s)
        # библиотека — тот же верхний ряд, но у разделителя, напротив выхода
        self.library_rect = pygame.Rect(DIVIDER_X + 20, 26, s, s)
        s = 36
        self.music_rect = pygame.Rect(theme.WINDOW_W - SIDE_GAP - s,
                                      theme.WINDOW_H - SIDE_GAP - s, s, s)
        self.melody_rect = self.music_rect.move(-(s + 12), 0)
        self.lang_rect = self.melody_rect.move(-(s + 12), 0)
        # Alt+Enter: внизу сразу правее разделителя, в ряд с музыкой/языком
        h = 36
        w = 14 + 24 + 8 + theme.font(16).size("Alt+Enter")[0] + 14
        self.fs_rect = pygame.Rect(DIVIDER_X + 20,
                                   theme.WINDOW_H - SIDE_GAP - h, w, h)

    def _settings_dict(self) -> dict:
        return {
            "size": self.size,
            "mode": self.mode,
            "difficulty": self.difficulty,
            "player_color": self.player_color,
            "timer_on": self.timer_on,
            "timer_preset": self.timer_preset,
            "music_on": self.music_on,
            "melody": self.melody,
            "lang": self.lang,
        }

    def _timer_text(self) -> str:
        if not self.timer_on:
            return tr(self.lang, "timer.off")
        preset = tr(self.lang, "timer.minutes",
                    n=TIMER_PRESETS[self.timer_preset][0])
        return tr(self.lang, "timer.on_preset", preset=preset)

    def _preset_label(self, i: int) -> str:
        return tr(self.lang, "timer.minutes", n=TIMER_PRESETS[i][0])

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
            return [(tr(self.lang, f"mode.{k}"), self.mode == k,
                     lambda k=k: self._set("mode", k)) for k in MODE_KEYS]
        if g == "difficulty":
            return [(tr(self.lang, f"diff.{k}"), self.difficulty == k,
                     lambda k=k: self._set("difficulty", k))
                    for k in DIFF_KEYS]
        if g == "color":
            return [(tr(self.lang, COLOR_KEYS[k]), self.player_color == k,
                     lambda k=k: self._set("player_color", k))
                    for k in (BLACK, WHITE, "random")]
        if g == "timer":
            opts: list[OPTION] = [
                (tr(self.lang, "timer.on"), self.timer_on, self._timer_enable),
                (tr(self.lang, "timer.off"), not self.timer_on,
                 self._timer_disable),
            ]
            opts += [
                (f"{self._preset_label(i)} (3×30)",
                 self.timer_on and self.timer_preset == i,
                 lambda i=i: self._timer_preset_set(i))
                for i in range(len(TIMER_PRESETS))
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

    # -------------------------------------------------------- загрузка партии

    def _scan_saves(self) -> list[tuple[Path, str]]:
        """Сохранённые партии (путь, подпись), новые первыми; ленивый кэш.

        Битые файлы пропускаем: они не должны ломать панель загрузки.
        """
        if self._load_entries is None:
            entries: list[tuple[Path, str]] = []
            try:
                # При равном mtime (на Windows таймер ~15 мс) новее тот,
                # чьё имя с меткой времени больше.
                paths = sorted(SAVES_DIR.glob("*.sgf"),
                               key=lambda p: (p.stat().st_mtime, p.name),
                               reverse=True)
            except OSError:
                paths = []
            for path in paths:
                try:
                    loaded = sgf.load(path)
                except (OSError, ValueError, IndexError):
                    continue
                label = (f"{_save_label_date(path)} · "
                         f"{loaded.game.size}×{loaded.game.size} · "
                         f"{tr(self.lang, 'moves', n=len(loaded.game.records))}")
                entries.append((path, label))
            self._load_entries = entries
        return self._load_entries

    def _load_save(self, path: Path) -> None:
        try:
            loaded = sgf.load(path)
        except (OSError, ValueError, IndexError):
            self.load_error = tr(self.lang, "load_error")
            self.open_group = None
            return
        from .game_scene import GameScene

        config = GameConfig(
            size=loaded.game.size,
            komi=loaded.game.komi,
            mode="hotseat",
            black_name=loaded.black_name or "Чёрные",
            white_name=loaded.white_name or "Белые",
        )
        self.next = GameScene(config, loaded=loaded)

    # ---------------------------------------------------------------- события

    def handle(self, events, dt) -> None:
        self.time += dt
        target = 1.0 if self.open_group else 0.0
        self.fly_anim = max(0.0, min(1.0,
                                     self.fly_anim + (6 if target else -10) * dt))
        if self.war_open:
            self._update_war(dt)
        for event in events:
            if event.type == pygame.MOUSEMOTION:
                self.mouse = event.pos
                self._update_hover()
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:
                    self._click(event.pos)
            elif event.type == pygame.MOUSEWHEEL and self.library_open:
                self.lib_scroll = max(0.0, min(self.lib_max_scroll,
                                               self.lib_scroll
                                               - event.y * 46))
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if self.war_open:
                        self.war_open = False
                    elif self.library_open:
                        self.library_open = False
                    elif self.open_group:
                        self.open_group = None

    def _update_war(self, dt: float) -> None:
        """Дуэль в модалке: герои по очереди атакуют друг друга."""
        self._war_time += dt
        if self._war_time >= 2.6:
            self._war_time = 0.0
            self._war_round += 1
            atk, dfn = (BLACK, WHITE) if self._war_round % 2 else (WHITE, BLACK)
            self._war_samurai[atk].play("attack")
            self._war_samurai[dfn].play("defense")
        for sam in self._war_samurai.values():
            sam.update(dt)

    def _update_hover(self) -> None:
        if self.war_open:  # модалка перехватывает мышь — живёт её кнопка
            self.hover_item = None
            self.hover_option = None
            self.hover_delete = False
            self.start_hover = self.load_hover = self.quit_hover = False
            self.music_hover = self.melody_hover = self.lang_hover = False
            self.fs_hover = self.library_hover = False
            self.lib_close_hover = False
            self.war_fight_hover = \
                self._war_fight_rect().collidepoint(self.mouse)
            return
        if self.library_open:  # модалка перехватывает мышь — живёт её крестик
            self.hover_item = None
            self.hover_option = None
            self.hover_delete = False
            self.start_hover = self.load_hover = self.quit_hover = False
            self.music_hover = self.melody_hover = self.lang_hover = False
            self.fs_hover = self.library_hover = False
            self.lib_close_hover = \
                self._library_close_rect().collidepoint(self.mouse)
            return
        self.hover_item = next(
            (i.key for i in self._items if i.rect.collidepoint(self.mouse)),
            None,
        )
        self.hover_option = None
        self.hover_delete = False
        if self.open_group:
            for idx, (rect, _, _, _) in enumerate(self._flyout_rows()):
                if rect.collidepoint(self.mouse):
                    self.hover_option = idx
                    if self._is_save_row(idx):
                        self.hover_delete = \
                            self._row_del_rect(rect).collidepoint(self.mouse)
                    break
        self.start_hover = self.start_rect.collidepoint(self.mouse)
        self.load_hover = self.load_rect.collidepoint(self.mouse)
        self.quit_hover = self.quit_rect.collidepoint(self.mouse)
        self.music_hover = self.music_rect.collidepoint(self.mouse)
        self.melody_hover = self.melody_rect.collidepoint(self.mouse)
        self.lang_hover = self.lang_rect.collidepoint(self.mouse)
        self.fs_hover = self.fs_rect.collidepoint(self.mouse)
        self.library_hover = self.library_rect.collidepoint(self.mouse)

    def _flyout_anchor_rect(self) -> pygame.Rect | None:
        if self.open_group == "load":
            return self.load_rect
        anchor = next((i for i in self._items if i.key == self.open_group), None)
        return anchor.rect if anchor else None

    def _flyout_rows(self) -> list[FLYOUT_ROW]:
        anchor = self._flyout_anchor_rect()
        if anchor is None:
            return []
        x = MENU_X + MENU_W + 20 - int((1 - self.fly_anim) * 26)
        if self.open_group == "load":
            return self._load_rows(anchor, x)
        top = anchor.top - 8
        return [
            (pygame.Rect(x, top + 10 + i * FLYOUT_ROW_H,
                         FLYOUT_W, FLYOUT_ROW_H), label, active, cb)
            for i, (label, active, cb) in enumerate(self._group_options())
        ]

    def _load_rows(self, anchor: pygame.Rect, x: int) -> list[FLYOUT_ROW]:
        """Строки панели загрузки: от кнопки вверх, новые сохранения сверху."""
        saves = self._scan_saves()
        overflow = max(0, len(saves) - MAX_LOAD_ROWS)
        saves = saves[:MAX_LOAD_ROWS]
        if not saves:
            rows: list[FLYOUT_ROW] = [  # нечего загружать — одна пустая строка
                (pygame.Rect(x, anchor.top - 10 - FLYOUT_ROW_H,
                             LOAD_ROW_W, FLYOUT_ROW_H),
                 tr(self.lang, "no_saves"), False, None)
            ]
            return rows
        rows = []
        n = len(saves) + bool(overflow)
        top = anchor.top - 10 - n * FLYOUT_ROW_H
        for i, (path, label) in enumerate(saves):
            rect = pygame.Rect(x, top + i * FLYOUT_ROW_H,
                               LOAD_ROW_W, FLYOUT_ROW_H)
            rows.append((rect, label, False, self._make_loader(path)))
        if overflow:
            rect = pygame.Rect(x, top + len(saves) * FLYOUT_ROW_H,
                               LOAD_ROW_W, FLYOUT_ROW_H)
            rows.append((rect, tr(self.lang, "more_saves", n=overflow),
                         False, None))
        return rows

    def _make_loader(self, path: Path) -> Callable[[], None]:
        return lambda: self._load_save(path)

    def _is_save_row(self, idx: int) -> bool:
        """Строка сохранения в панели загрузки (у неё есть крестик)."""
        return self.open_group == "load" and idx < len(self._scan_saves())

    def _row_del_rect(self, rect: pygame.Rect) -> pygame.Rect:
        """Зона крестика удаления в правой части строки сохранения."""
        return pygame.Rect(rect.right - 34, rect.top + 9, 26, 28)

    def _delete_save(self, path: Path) -> None:
        try:
            path.unlink()
        except OSError:
            self.load_error = tr(self.lang, "del_error")
            return
        self._load_entries = None  # пересканировать при следующей отрисовке

    # ------------------------------------------------------ библиотека терминов

    def _library_rect(self) -> pygame.Rect:
        """Панель модалки по центру окна, на малых окнах — с полями."""
        w = min(LIB_PANEL_W, theme.WINDOW_W - 120)
        h = min(LIB_PANEL_H, theme.WINDOW_H - 100)
        return pygame.Rect((theme.WINDOW_W - w) // 2,
                           (theme.WINDOW_H - h) // 2, w, h)

    def _library_close_rect(self) -> pygame.Rect:
        panel = self._library_rect()
        return pygame.Rect(panel.right - 46, panel.top + 14, 32, 32)

    def _library_view(self) -> pygame.Rect:
        """Видимая область прокручиваемого списка внутри панели."""
        panel = self._library_rect()
        return pygame.Rect(panel.left + 30, panel.top + 78,
                           panel.width - 60, panel.height - 98)

    def _library_content(self) -> tuple[list[tuple[str, str]], int]:
        """Строки словаря (текст, вид) и полная высота контента в пикселях."""
        width = self._library_view().width - 24  # желоб под скроллбар
        lines: list[tuple[str, str]] = []
        for term, definition in glossary.terms(self.lang):
            lines.append((term, "term"))
            lines += [(s, "def") for s in _wrap(theme.font(16), definition,
                                                width)]
            lines.append(("", "gap"))
        height = sum(LIB_LINE_H[kind] for _, kind in lines)
        return lines, height

    # --------------------------------------------------- пасхалка: вечная война

    def _open_war(self) -> None:
        if self._war_samurai is None:
            # герои — те же спрайты, что у доски: самурай и ронин лицом друг
            # к другу (чёрный смотрит вправо, белый — влево)
            self._war_samurai = {BLACK: samurai.Samurai(BLACK, 172),
                                 WHITE: samurai.Samurai(WHITE, 172)}
        self.open_group = None  # панель настроек не живёт под модалкой
        self.war_open = True
        self._war_time = 0.0
        self._war_round = 0

    def _war_rect(self) -> pygame.Rect:
        """Панель модалки по центру окна, на малых окнах — с полями."""
        w = min(WAR_PANEL_W, theme.WINDOW_W - 120)
        h = min(WAR_PANEL_H, theme.WINDOW_H - 80)
        return pygame.Rect((theme.WINDOW_W - w) // 2,
                           (theme.WINDOW_H - h) // 2, w, h)

    def _war_fight_rect(self) -> pygame.Rect:
        panel = self._war_rect()
        rect = pygame.Rect(0, 0, 260, 52)
        rect.center = (panel.centerx, panel.bottom - 48)
        return rect

    def _draw_war(self, surf) -> None:
        """Модалка пасхалки: герои, легенда войны и кнопка призыва к битве."""
        dim = pygame.Surface((theme.WINDOW_W, theme.WINDOW_H), pygame.SRCALPHA)
        dim.fill((4, 6, 14, 190))
        surf.blit(dim, (0, 0))
        panel = self._war_rect()
        pygame.draw.rect(surf, theme.MENU_PANEL, panel, border_radius=14)
        pygame.draw.rect(surf, theme.NEON_MAGENTA, panel, 2, border_radius=14)
        theme.draw_glow(surf, tr(self.lang, "war.title"),
                        (panel.centerx, panel.top + 42), 30, theme.NEON_AMBER,
                        center=True)
        heroes_y = panel.top + 300
        left_x, right_x = panel.left + 150, panel.right - 150
        self._war_samurai[BLACK].draw(surf, left_x, heroes_y)
        self._war_samurai[WHITE].draw(surf, right_x, heroes_y)
        theme.draw_text(surf, tr(self.lang, "war.hero.black"),
                        (left_x, heroes_y + 24), 17, theme.NEON_CYAN,
                        bold=True, center=True)
        theme.draw_text(surf, tr(self.lang, "war.hero.white"),
                        (right_x, heroes_y + 24), 17, theme.NEON_MAGENTA,
                        bold=True, center=True)
        theme.draw_glow(surf, "VS", (panel.centerx, panel.top + 190), 32,
                        theme.NEON_MAGENTA, center=True)
        # легенда — по центру, перенос по словам
        f = theme.font(16)
        y = heroes_y + 54
        for line in _wrap(f, tr(self.lang, "war.text"), panel.width - 110):
            theme.draw_text(surf, line, (panel.centerx, y), 16, theme.TEXT,
                            center=True)
            y += 23
        rect = self._war_fight_rect()
        hovered = getattr(self, "war_fight_hover", False)
        fill = (52, 38, 14) if hovered else (34, 24, 10)
        pygame.draw.rect(surf, fill, rect, border_radius=10)
        pygame.draw.rect(surf, theme.NEON_AMBER, rect, 2, border_radius=10)
        color = theme.NEON_AMBER if hovered else (230, 200, 150)
        theme.draw_text(surf, tr(self.lang, "war.fight"), rect.center, 22,
                        color, bold=True, center=True)

    def _click(self, pos: tuple[int, int]) -> None:
        self.load_error = None  # любой клик гасит старую ошибку загрузки
        if self.war_open:  # пасхалка закрывается кнопкой призыва к битве
            if self._war_fight_rect().collidepoint(pos):
                self.war_open = False
            return
        if self.library_open:  # модалка: крестик или клик мимо панели закрывают
            if self._library_close_rect().collidepoint(pos) \
                    or not self._library_rect().collidepoint(pos):
                self.library_open = False
            return
        if self.library_rect.collidepoint(pos):
            self.open_group = None  # панель настроек не живёт под модалкой
            self.library_open = True
            self.lib_scroll = 0.0
            return
        if self.music_rect.collidepoint(pos):
            self._toggle_music()
            return
        if self.melody_rect.collidepoint(pos):
            self.melody = (self.melody + 1) % chiptune.theme_count()
            chiptune.select_theme(self.melody)
            self._build()  # _build заодно сохранит выбор мелодии
            return
        if self.lang_rect.collidepoint(pos):
            self.lang = "en" if self.lang == "ru" else "ru"
            self._build()  # пересобрать подписи; _build заодно сохранит язык
            return
        if self.fs_rect.collidepoint(pos):
            # тот же путь, что и физический Alt+Enter: переключение делает
            # только app.py, поэтому шлём ему синтетический KEYDOWN
            pygame.event.post(pygame.event.Event(
                pygame.KEYDOWN, {"key": pygame.K_RETURN,
                                 "mod": pygame.KMOD_ALT}))
            return
        if self.quit_rect.collidepoint(pos):
            self._quit()
            return
        for item in self._items:
            if item.rect.collidepoint(pos):
                # повторный клик по открытому пункту закрывает панель
                self.open_group = None if self.open_group == item.key else item.key
                self.fly_anim = min(self.fly_anim, 0.35)
                return
        for idx, (rect, _, _, cb) in enumerate(self._flyout_rows()):
            if rect.collidepoint(pos):
                if cb is None:
                    return  # выключенная строка — ничего не делает
                if self._is_save_row(idx) \
                        and self._row_del_rect(rect).collidepoint(pos):
                    self._delete_save(self._scan_saves()[idx][0])
                    return  # панель остаётся открытой — удобно чистить список
                cb()
                self.open_group = None
                return
        if self.start_rect.collidepoint(pos):
            self._start()
            return
        if self.load_rect.collidepoint(pos):
            self.open_group = None if self.open_group == "load" else "load"
            self.fly_anim = min(self.fly_anim, 0.35)
            return
        if self.art.top_black_stone_rect(self.time).collidepoint(pos):
            # пасхалка: серия быстрых кликов по верхнему чёрному камню
            if self.time - self._stone_click_at > WAR_CLICK_WINDOW:
                self._stone_clicks = 0
            self._stone_click_at = self.time
            self._stone_clicks += 1
            if self._stone_clicks >= WAR_CLICKS:
                self._stone_clicks = 0
                self._open_war()
            return
        self._stone_clicks = 0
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
        self._draw_play_button(surf)
        self._draw_load_button(surf)
        if self.load_error:
            theme.draw_text(surf, self.load_error,
                            (MENU_X, self.start_rect.top - 28), 16, theme.BAD)
        self._draw_music_button(surf)
        self._draw_melody_button(surf)
        self._draw_lang_button(surf)
        self._draw_quit_button(surf)
        self._draw_library_button(surf)
        self._draw_fs_button(surf)
        if self.open_group and self.fly_anim > 0.0:
            self._draw_flyout(surf)
        if self.library_open:
            self._draw_library(surf)  # модалка — последней, поверх всего
        if self.war_open:
            self._draw_war(surf)  # пасхалка — тоже поверх всего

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
        theme.draw_text(surf, tr(self.lang, "subtitle"),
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
            icon_color = theme.NEON_CYAN if opened else (
                theme.NEON_MAGENTA if hovered else theme.NEON_CYAN)
            ix = item.rect.left + 32
            if item.key == "color":
                # камень выбранного цвета; «случайно» — пара камней рядом
                if self.player_color == "random":
                    menu_art.draw_stone(surf, ix - 7, cy, 7, 0)
                    menu_art.draw_stone(surf, ix + 7, cy, 7, 1)
                else:
                    menu_art.draw_stone(
                        surf, ix, cy, 11,
                        0 if self.player_color == BLACK else 1,
                        glow_alpha=40 if hovered else 0)
            else:
                _draw_item_icon(surf, item.key, (ix, cy), icon_color)
            img = theme.font(21).render(item.caption, True, theme.TEXT)
            surf.blit(img, img.get_rect(left=item.rect.left + 52, centery=cy))
            value_color = theme.NEON_CYAN if opened else theme.TEXT_DIM
            img = theme.font(17).render(item.value, True, value_color)
            surf.blit(img, img.get_rect(right=item.rect.right - 20,
                                        centery=cy))
            if opened:
                pygame.draw.circle(surf, theme.NEON_CYAN,
                                   (item.rect.right - 14, item.rect.top + 14), 3)

    def _draw_play_button(self, surf) -> None:
        hovered = getattr(self, "start_hover", False)
        fill = (16, 44, 52) if hovered else (12, 26, 34)
        pygame.draw.rect(surf, fill, self.start_rect, border_radius=10)
        pygame.draw.rect(surf, theme.NEON_CYAN, self.start_rect, 2,
                         border_radius=10)
        color = theme.NEON_CYAN if hovered else theme.TEXT
        label = tr(self.lang, "play")
        f = theme.font(26, True)
        icon_w, gap = 22, 12
        gx = self.start_rect.centerx - (icon_w + gap + f.size(label)[0]) // 2
        ix, iy = gx + icon_w // 2, self.start_rect.centery
        if hovered:  # мягкий ореол вокруг треугольника
            halo = pygame.Surface((self.start_rect.h,) * 2, pygame.SRCALPHA)
            pygame.draw.circle(halo, (*theme.NEON_CYAN, 40),
                               (halo.get_width() // 2,) * 2, 16)
            pygame.draw.circle(halo, (*theme.NEON_CYAN, 22),
                               (halo.get_width() // 2,) * 2, 22)
            surf.blit(halo, (ix - halo.get_width() // 2,
                             iy - halo.get_height() // 2))
        pygame.draw.polygon(surf, color,
                            [(ix - 6, iy - 10), (ix - 6, iy + 10),
                             (ix + 11, iy)])
        img = f.render(label, True, color)
        surf.blit(img, img.get_rect(left=gx + icon_w + gap,
                                    centery=self.start_rect.centery))

    def _draw_load_button(self, surf) -> None:
        hovered = getattr(self, "load_hover", False)
        opened = self.open_group == "load"
        rect = self.load_rect
        if hovered or opened:
            pygame.draw.rect(surf, (16, 44, 52), rect, border_radius=10)
        border = theme.NEON_CYAN if (hovered or opened) else theme.BORDER
        pygame.draw.rect(surf, border, rect, 1, border_radius=10)
        color = theme.NEON_CYAN if (hovered or opened) else theme.TEXT_DIM
        ix, iy = rect.center
        # стрелка в лоток
        pygame.draw.line(surf, color, (ix, iy - 13), (ix, iy - 4), 2)
        pygame.draw.polygon(surf, color,
                            [(ix - 7, iy - 8), (ix + 7, iy - 8), (ix, iy - 1)])
        pygame.draw.line(surf, color, (ix - 12, iy + 3), (ix - 12, iy + 12), 2)
        pygame.draw.line(surf, color, (ix - 12, iy + 12), (ix + 12, iy + 12), 2)
        pygame.draw.line(surf, color, (ix + 12, iy + 3), (ix + 12, iy + 12), 2)

    def _draw_quit_button(self, surf) -> None:
        """Символ питания — неоновая магента; ореол и рамка при наведении."""
        rect = self.quit_rect
        hovered = getattr(self, "quit_hover", False)
        if hovered:
            pygame.draw.rect(surf, theme.MENU_PANEL, rect, border_radius=10)
            pygame.draw.rect(surf, theme.NEON_MAGENTA, rect, 1,
                             border_radius=10)
            halo = pygame.Surface((rect.width + 20, rect.height + 20),
                                  pygame.SRCALPHA)
            cc = (halo.get_width() // 2, halo.get_height() // 2)
            pygame.draw.circle(halo, (*theme.NEON_MAGENTA, 55), cc, 25)
            pygame.draw.circle(halo, (*theme.NEON_MAGENTA, 25), cc, 31)
            surf.blit(halo, (rect.centerx - cc[0], rect.centery - cc[1]))
        cx, cy = rect.center
        r = 11
        color = theme.NEON_MAGENTA if hovered else (172, 84, 152)
        # дуга с зазором сверху: 128°..52° против часовой (так вращает pygame)
        pygame.draw.arc(surf, color, (cx - r, cy - r, 2 * r, 2 * r),
                        math.radians(128), math.radians(52), 3)
        pygame.draw.line(surf, color, (cx, cy - r - 4), (cx, cy), 3)

    def _draw_library_button(self, surf) -> None:
        """Раскрытая книга — вход в библиотеку терминов.
        Панель и рамка видны только при наведении — как у музыки и языка."""
        rect = self.library_rect
        hovered = getattr(self, "library_hover", False)
        if hovered:
            pygame.draw.rect(surf, theme.MENU_PANEL, rect, border_radius=10)
            pygame.draw.rect(surf, theme.NEON_MAGENTA, rect, 1,
                             border_radius=10)
        color = theme.NEON_CYAN if hovered else theme.TEXT_DIM
        cx, cy = rect.center
        # два разворота от корешка и строки текста на страницах
        for dx in (-12, 0):
            pygame.draw.rect(surf, color, (cx + dx, cy - 9, 12, 18), 1)
        pygame.draw.line(surf, color, (cx, cy - 9), (cx, cy + 9), 2)
        for dy in (-4, 0, 4):
            pygame.draw.line(surf, color, (cx - 9, cy + dy), (cx - 3, cy + dy))
            pygame.draw.line(surf, color, (cx + 3, cy + dy), (cx + 9, cy + dy))

    def _draw_music_button(self, surf) -> None:
        """Динамик с волнами / перечёркнутый — переключатель темы."""
        menu_art.draw_music_icon(surf, self.music_rect, self.music_on,
                                 getattr(self, "music_hover", False))

    def _draw_melody_button(self, surf) -> None:
        """Нота — переключение мелодии темы (цикл по chiptune.THEMES)."""
        menu_art.draw_melody_icon(surf, self.melody_rect, self.melody,
                                  getattr(self, "melody_hover", False))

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

    def _draw_fs_button(self, surf) -> None:
        """Alt+Enter — общая с игровой сценой кнопка (menu_art)."""
        menu_art.draw_fs_button(surf, self.fs_rect,
                                getattr(self, "fs_hover", False))

    def _draw_divider(self, surf) -> None:
        h = theme.WINDOW_H
        strip = pygame.Surface((2, h), pygame.SRCALPHA)
        pygame.draw.line(strip, (*theme.NEON_CYAN, 60), (0, 0), (0, h))
        pygame.draw.line(strip, (*theme.BORDER, 160), (1, 0), (1, h))
        surf.blit(strip, (DIVIDER_X, 0))

    def _draw_flyout(self, surf) -> None:
        rows = self._flyout_rows()
        if not rows:
            return
        # затемнение арта за открытой панелью
        dim = pygame.Surface(self.art.rect.size, pygame.SRCALPHA)
        dim.fill((4, 6, 14, int(110 * self.fly_anim)))
        surf.blit(dim, self.art.rect)
        # панель и пункты — на прозрачной поверхности, иначе альфа цветов
        # на обычном экране молча отбрасывается
        panel = pygame.Rect(rows[0][0].left - 10, rows[0][0].top - 10,
                            rows[0][0].width + 20,
                            FLYOUT_ROW_H * len(rows) + 20)
        overlay = pygame.Surface(panel.size, pygame.SRCALPHA)
        pygame.draw.rect(overlay, (*theme.MENU_PANEL, 250), overlay.get_rect(),
                         border_radius=12)
        pygame.draw.rect(overlay, (*theme.NEON_CYAN, 210), overlay.get_rect(),
                         1, border_radius=12)
        for idx, (rect, label, active, cb) in enumerate(rows):
            local = rect.move(-panel.left, -panel.top)
            if idx == self.hover_option and not active and cb is not None:
                pygame.draw.rect(overlay, (255, 255, 255, 16), local,
                                 border_radius=8)
            if active:
                pygame.draw.rect(overlay, (*theme.NEON_MAGENTA, 70),
                                 local.inflate(0, -6), border_radius=8)
                pygame.draw.rect(overlay, (*theme.NEON_MAGENTA, 220),
                                 local.inflate(0, -6), 1, border_radius=8)
            color = theme.TEXT if active else (
                theme.TEXT_DIM if cb is not None else (100, 104, 118))
            # английские подписи файлов длиннее русских — мельче шрифт
            size = 17 if self.open_group == "load" else 19
            img = theme.font(size).render(label, True, color)
            overlay.blit(img, img.get_rect(left=local.left + 16,
                                           centery=local.centery))
            if active:
                pygame.draw.circle(overlay, theme.NEON_MAGENTA,
                                   (local.right - 16, local.centery), 4)
            if self._is_save_row(idx):
                self._draw_delete_cross(
                    overlay, self._row_del_rect(local),
                    idx == self.hover_option and self.hover_delete)
        surf.blit(overlay, panel)

    def _draw_delete_cross(self, overlay: pygame.Surface, rect: pygame.Rect,
                           hovered: bool) -> None:
        """Крестик удаления сохранения: приглушённо-красный, яркий при hover."""
        color = theme.NEON_MAGENTA if hovered else (160, 80, 80)
        cx, cy = rect.center
        r = 6
        pygame.draw.line(overlay, color, (cx - r, cy - r), (cx + r, cy + r), 2)
        pygame.draw.line(overlay, color, (cx + r, cy - r), (cx - r, cy + r), 2)

    def _draw_library(self, surf) -> None:
        """Модальная библиотека: затемнение, панель, словарь с прокруткой."""
        dim = pygame.Surface((theme.WINDOW_W, theme.WINDOW_H), pygame.SRCALPHA)
        dim.fill((4, 6, 14, 170))
        surf.blit(dim, (0, 0))
        panel = self._library_rect()
        pygame.draw.rect(surf, theme.MENU_PANEL, panel, border_radius=14)
        pygame.draw.rect(surf, theme.NEON_CYAN, panel, 2, border_radius=14)
        theme.draw_glow(surf, tr(self.lang, "library.title"),
                        (panel.left + 30, panel.top + 22), 28, theme.NEON_CYAN)
        # двухцветная черта под заголовком — как в шапке меню
        bar = pygame.Rect(panel.left + 30, panel.top + 60, 120, 3)
        pygame.draw.rect(surf, theme.NEON_MAGENTA, bar, border_radius=2)
        pygame.draw.rect(surf, theme.NEON_CYAN,
                         (bar.left, bar.top, bar.width // 2, bar.height),
                         border_radius=2)
        self._draw_library_close(surf)
        lines, height = self._library_content()
        view = self._library_view()
        self.lib_max_scroll = max(0.0, height - view.height)
        self.lib_scroll = max(0.0, min(self.lib_scroll, self.lib_max_scroll))
        surf.set_clip(view)
        y = view.top - self.lib_scroll
        for text, kind in lines:
            if y + LIB_LINE_H[kind] >= view.top and y <= view.bottom:
                if kind == "term":
                    img = theme.font(19, True).render(text, True,
                                                      theme.NEON_CYAN)
                elif kind == "def":
                    img = theme.font(16).render(text, True, theme.TEXT)
                else:
                    img = None
                if img is not None:
                    surf.blit(img, (view.left, y))
            y += LIB_LINE_H[kind]
        surf.set_clip(None)
        if self.lib_max_scroll > 0.0:
            self._draw_library_scrollbar(surf, view, height)

    def _draw_library_close(self, surf) -> None:
        """Крестик закрытия модалки: приглушённый, неоновый при наведении."""
        rect = self._library_close_rect()
        hovered = getattr(self, "lib_close_hover", False)
        if hovered:
            pygame.draw.rect(surf, theme.PANEL_LIGHT, rect, border_radius=8)
        color = theme.NEON_MAGENTA if hovered else theme.TEXT_DIM
        cx, cy = rect.center
        r = 7
        pygame.draw.line(surf, color, (cx - r, cy - r), (cx + r, cy + r), 2)
        pygame.draw.line(surf, color, (cx + r, cy - r), (cx - r, cy + r), 2)

    def _draw_library_scrollbar(self, surf, view: pygame.Rect,
                                content_h: int) -> None:
        track = pygame.Rect(view.right + 8, view.top, 4, view.height)
        pygame.draw.rect(surf, theme.PANEL_LIGHT, track, border_radius=2)
        thumb_h = max(30, view.height * view.height // content_h)
        k = self.lib_scroll / self.lib_max_scroll
        top = view.top + (view.height - thumb_h) * k
        pygame.draw.rect(surf, theme.NEON_CYAN,
                         (track.left, top, track.width, thumb_h),
                         border_radius=2)
