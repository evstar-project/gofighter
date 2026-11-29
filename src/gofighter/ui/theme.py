"""Цвета, шрифты и общие константы интерфейса.

Шрифты грузим через pygame._freetype напрямую: на новых Python
модуль pygame.font ломается циклическим импортом (font ↔ sysfont),
а нижележащий C-модуль работает стабильно.
"""

import os

import pygame

WINDOW_W = 1252
WINDOW_H = 720
PANEL_W = 320


def set_window_size(w: int, h: int) -> None:
    """Смена логического размера окна (полный экран под 16:9 / 16:10).

    Сцены пересчитывают геометрию через свой _relayout().
    """
    global WINDOW_W, WINDOW_H
    WINDOW_W, WINDOW_H = w, h

BG = (24, 26, 32)
PANEL = (35, 38, 46)
PANEL_LIGHT = (48, 52, 64)
BORDER = (80, 84, 96)
TEXT = (232, 234, 240)
TEXT_DIM = (152, 157, 170)
ACCENT = (216, 170, 86)

BOARD_WOOD = (222, 179, 113)
BOARD_WOOD_DARK = (198, 154, 90)
BOARD_LINE = (58, 42, 22)

# Неоновая палитра главного меню (киберпанк) — игровые сцены её не используют.
MENU_BG_TOP = (10, 8, 26)
MENU_BG_BOTTOM = (34, 12, 46)
MENU_PANEL = (18, 20, 34)
NEON_CYAN = (0, 240, 255)
NEON_MAGENTA = (255, 43, 214)
NEON_AMBER = (255, 176, 66)

STONE_BLACK = (30, 30, 34)
STONE_WHITE = (240, 238, 232)
MARKER = (214, 84, 66)
HINT = (92, 160, 220)
OK = (110, 175, 110)
BAD = (200, 96, 96)

_font_cache: dict = {}
_font_file: str | None = None
_ft = None


def _freetype():
    # pygame.quit() гасит и freetype (на Windows — всегда), поэтому проверка
    # get_init() обязана быть на каждый вызов, а не только при первом импорте.
    global _ft
    if _ft is None:
        from pygame import _freetype as ft

        _ft = ft
    if not _ft.get_init():
        _ft.init()
        _font_cache.clear()  # старые Font привязаны к закрытой библиотеке
    return _ft


def _find_font_file() -> str:
    global _font_file
    if _font_file is not None:
        return _font_file
    candidates = [os.path.join(os.path.dirname(pygame.__file__), "freesansbold.ttf")]
    preferred = {
        "dejavusans.ttf",
        "liberationsans-regular.ttf",
        "freesans.ttf",
        "arial.ttf",
    }
    for root in (
        "/usr/share/fonts",
        "/usr/local/share/fonts",
        os.path.expanduser("~/.fonts"),
        os.path.expanduser("~/.local/share/fonts"),
    ):
        for dirpath, _, files in os.walk(root):
            for name in files:
                if name.lower() in preferred:
                    candidates.append(os.path.join(dirpath, name))
    _font_file = next((p for p in candidates if os.path.exists(p)), "")
    return _font_file


class _FontCompat:
    """Интерфейс pygame.font.Font поверх pygame._freetype."""

    def __init__(self, size: int, bold: bool):
        ft = _freetype()
        path = _find_font_file() or None
        self._font = ft.Font(path, size=max(1, size))
        if bold:
            self._font.style |= ft.STYLE_STRONG
        self._widths: dict[str, int] = {}

    def render(self, text, antialias, color):
        surf, _ = self._font.render(str(text), fgcolor=tuple(color))
        return surf

    def size(self, text):
        rect = self._font.get_rect(str(text))
        return (rect.width, rect.height)

    def size_fast(self, text: str) -> int:
        """Ширина строки как сумма ширин символов.

        get_rect на длинных строках растёт квадратично — один замер
        1000-символьного кода WebRTC ~25 мс; сумма ширин символов линейна
        и кэшируется по символам. Кернинг игнорируется — на строке кода
        (~930px) расхождение с get_rect доходит до ~12px, поэтому для
        переноса TextArea добирает хвосты строк реальным замером.
        """
        return sum(self._char_width(c) for c in text)

    def _char_width(self, ch: str) -> int:
        if ch not in self._widths:
            self._widths[ch] = self.size(ch)[0]
        return self._widths[ch]


def font(size: int, bold: bool = False) -> _FontCompat:
    _freetype()  # после pygame.quit() библиотека могла быть выгружена
    key = (size, bold)
    if key not in _font_cache:
        _font_cache[key] = _FontCompat(size, bold)
    return _font_cache[key]


def draw_text(surf, text, pos, size=20, color=TEXT, bold=False, center=False):
    img = font(size, bold).render(str(text), True, color)
    rect = img.get_rect()
    if center:
        rect.center = pos
    else:
        rect.topleft = pos
    surf.blit(img, rect)
    return rect


def draw_glow(surf, text, pos, size=20, color=NEON_CYAN, bold=True,
              center=False):
    """Неоновый текст: базовая копия + 8 полупрозрачных смещений вокруг."""
    base = font(size, bold).render(str(text), True, color)
    rect = base.get_rect()
    if center:
        rect.center = pos
    else:
        rect.topleft = pos
    for dx, dy, a in ((3, 0, 70), (0, 3, 70), (-3, 0, 70), (0, -3, 70),
                      (2, 2, 45), (-2, 2, 45), (2, -2, 45), (-2, -2, 45)):
        ghost = base.copy()
        ghost.set_alpha(a)
        surf.blit(ghost, (rect.left + dx, rect.top + dy))
    surf.blit(base, rect)
    return rect
