"""Цвета, шрифты и общие константы интерфейса.

Шрифты грузим через pygame._freetype напрямую: на новых Python
модуль pygame.font ломается циклическим импортом (font ↔ sysfont),
а нижележащий C-модуль работает стабильно.
"""

import os

import pygame

WINDOW_W = 1120
WINDOW_H = 800
PANEL_W = 320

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
    global _ft
    if _ft is None:
        from pygame import _freetype as ft

        if not ft.get_init():
            ft.init()
        _ft = ft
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

    def render(self, text, antialias, color):
        surf, _ = self._font.render(str(text), fgcolor=tuple(color))
        return surf

    def size(self, text):
        rect = self._font.get_rect(str(text))
        return (rect.width, rect.height)


def font(size: int, bold: bool = False) -> _FontCompat:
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
