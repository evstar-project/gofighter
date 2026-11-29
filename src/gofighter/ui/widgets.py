"""Простые виджеты: кнопка и многострочное текстовое поле."""

from __future__ import annotations

import pygame

from . import theme


def init_clipboard() -> None:
    try:
        pygame.scrap.init()
    except pygame.error:
        pass


def copy_to_clipboard(text: str) -> bool:
    try:
        pygame.scrap.put(pygame.SCRAP_TEXT, text.encode("utf-8"))
        return True
    except pygame.error:
        return False


def paste_from_clipboard() -> str:
    try:
        data = pygame.scrap.get(pygame.SCRAP_TEXT)
    except pygame.error:
        return ""
    if not data:
        return ""
    if isinstance(data, bytes):
        return data.decode("utf-8", "ignore")
    return str(data)


class Button:
    def __init__(self, rect, text: str, size: int = 22, enabled: bool = True,
                 active: bool = False):
        self.rect = pygame.Rect(rect)
        self.text = text
        self.size = size
        self.enabled = enabled
        self.active = active
        self.hovered = False

    def draw(self, surf) -> None:
        base = theme.PANEL_LIGHT if self.enabled else (42, 44, 52)
        border = theme.ACCENT if self.active or (self.enabled and self.hovered) else theme.BORDER
        pygame.draw.rect(surf, base, self.rect, border_radius=7)
        pygame.draw.rect(surf, border, self.rect, 1, border_radius=7)
        color = theme.TEXT if self.enabled else theme.TEXT_DIM
        img = theme.font(self.size).render(self.text, True, color)
        surf.blit(img, img.get_rect(center=self.rect.center))

    def set_text(self, text: str) -> None:
        self.text = text

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled

    def handle(self, event) -> bool:
        """Вернуть True, если кликнули по включённой кнопке."""
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        return (
            self.enabled
            and event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and self.rect.collidepoint(event.pos)
        )


def _wrap(text: str, font: pygame.font.Font, width: int) -> list[str]:
    """Перенос слов; длинные неразрывные токены режутся посимвольно.

    Замеры — через size_fast (сумма ширин символов), а не get_rect:
    коды WebRTC — неразрывные ~1000 символов, get_rect на них
    квадратичный и просаживал отрисовку до «Не отвечает».
    """
    lines: list[str] = []
    for raw in text.split("\n"):
        words = raw.split(" ")
        current = ""
        for word in words:
            candidate = word if not current else current + " " + word
            if font.size_fast(candidate) <= width:
                current = candidate
                continue
            if current:
                lines.append(current)
                current = ""
            while font.size_fast(word) > width and word:
                # бинарный поиск самого длинного префикса, влезающего в width
                lo, hi = 1, len(word)
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if font.size_fast(word[:mid]) <= width:
                        lo = mid
                    else:
                        hi = mid - 1
                lines.append(word[:lo])
                word = word[lo:]
            current = word
        lines.append(current)
    return lines or [""]


class TextArea:
    """Многострочное поле с переносом. Ввод, Ctrl+V, Ctrl+C."""

    def __init__(self, rect, text: str = "", readonly: bool = False,
                 font_size: int = 16):
        self.rect = pygame.Rect(rect)
        self.text = text
        self.readonly = readonly
        self.font_size = font_size

    def draw(self, surf, focused: bool = False) -> None:
        pygame.draw.rect(surf, (26, 28, 36), self.rect, border_radius=6)
        pygame.draw.rect(
            surf, theme.ACCENT if focused else theme.BORDER, self.rect, 1, border_radius=6
        )
        f = theme.font(self.font_size)
        step = self.font_size + 4
        y = self.rect.top + 6
        for line in _wrap(self.text, f, self.rect.width - 14):
            if y + step <= self.rect.bottom:
                surf.blit(f.render(line, True, theme.TEXT), (self.rect.left + 7, y))
            y += step

    def fit_height(self) -> None:
        """Высота ровно под содержимое — без пустых строк снизу."""
        f = theme.font(self.font_size)
        n = len(_wrap(self.text, f, self.rect.width - 14))
        self.rect.height = 12 + n * (self.font_size + 4)

    def handle(self, event, focused: bool) -> None:
        if not focused or self.readonly:
            return
        if event.type != pygame.KEYDOWN:
            return
        if event.key == pygame.K_BACKSPACE:
            self.text = self.text[:-1]
        elif event.key == pygame.K_RETURN:
            self.text += "\n"
        elif event.key == pygame.K_v and event.mod & pygame.KMOD_CTRL:
            self.text += paste_from_clipboard().strip()
        elif event.key == pygame.K_c and event.mod & pygame.KMOD_CTRL:
            copy_to_clipboard(self.text)
        elif event.unicode and event.unicode.isprintable():
            self.text += event.unicode
