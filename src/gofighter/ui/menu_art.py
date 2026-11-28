"""Векторная неоновая графика главного меню: иллюстрация и иконка приложения.

Всё рисуется примитивами pygame — внешних картинок нет. Статичные слои
(градиент, звёзды, солнце, город) предвычисляются один раз, по кадру
дорисовываются только анимированные части: сетка пола, частицы, свечение.
"""

from __future__ import annotations

import math
import random

import pygame

from . import theme

# (столбец, строка, цвет) — мини-позиция на неоновой доске в меню.
BOARD_STONES = [
    (2, 2, 0), (6, 3, 0), (3, 6, 0), (7, 6, 0),
    (5, 5, 1), (4, 7, 1), (6, 6, 1),
]


def lerp_color(a: tuple[int, int, int], b: tuple[int, int, int], k: float):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def vgrad(surf: pygame.Surface, top, bottom) -> None:
    """Вертикальный градиент горизонтальными линиями (дешевле попиксельного)."""
    h = surf.get_height()
    for y in range(h):
        pygame.draw.line(surf, lerp_color(top, bottom, y / max(1, h - 1)), (0, y),
                         (surf.get_width(), y))


def draw_stone_glow(surf: pygame.Surface, x: float, y: float, r: float,
                    color: int, glow_alpha: int) -> None:
    """Ореол под камнем; color 0 — чёрный (циан), 1 — белый (магента)."""
    glow = theme.NEON_CYAN if color == 0 else theme.NEON_MAGENTA
    # три слоя с затуханием — мягкий ореол без резкого края
    for k, a in ((1.06, glow_alpha), (1.22, glow_alpha * 2 // 3),
                 (1.40, glow_alpha // 3)):
        pygame.draw.circle(surf, (*glow, a), (round(x), round(y)),
                           round(r * k))


def draw_stone_body(surf: pygame.Surface, x: float, y: float, r: float,
                    color: int) -> None:
    """Тело камня: градиент из 9 кругов, неоновая кайма, блик."""
    glow = theme.NEON_CYAN if color == 0 else theme.NEON_MAGENTA
    if color == 0:
        body = ((78, 82, 100), (20, 20, 30))
    else:
        body = ((252, 252, 255), (188, 190, 208))
    steps = 9
    for i in range(steps):
        k = i / (steps - 1)
        rr = r * (1.0 - 0.55 * k)
        pygame.draw.circle(surf, lerp_color(body[0], body[1], k),
                           (round(x), round(y + r * 0.06 * k)), round(rr))
    pygame.draw.circle(surf, (*glow, 220), (round(x), round(y)), round(r), 1)
    pygame.draw.circle(surf, (255, 255, 255, 150),
                       (round(x - r * 0.32), round(y - r * 0.34)),
                       max(1, round(r * 0.2)))


def draw_stone(surf: pygame.Surface, x: float, y: float, r: float,
               color: int, glow_alpha: int = 0) -> None:
    """Камень с неоновой каймой; color 0 — чёрный, 1 — белый.

    Рядом стоящие камни рисуют glow/body отдельными проходами, иначе ореол
    позднего камня наезжает на тело соседа.
    """
    if glow_alpha:
        draw_stone_glow(surf, x, y, r, color, glow_alpha)
    draw_stone_body(surf, x, y, r, color)


def _draw_icon_frame(surf: pygame.Surface, rect: pygame.Rect,
                     hovered: bool) -> None:
    """Подложка и рамка иконки-кнопки — видны только при наведении."""
    if hovered:
        pygame.draw.rect(surf, theme.MENU_PANEL, rect, border_radius=9)
        pygame.draw.rect(surf, theme.NEON_MAGENTA, rect, 1, border_radius=9)


def draw_music_icon(surf: pygame.Surface, rect: pygame.Rect, on: bool,
                    hovered: bool) -> None:
    """Динамик с волнами / перечёркнутый — переключатель музыки.
    Общая для меню и игровой сцены, состояние хранится в настройках."""
    _draw_icon_frame(surf, rect, hovered)
    cx, cy = rect.center
    color = theme.NEON_CYAN if on else theme.TEXT_DIM
    # корпус: кубик слева + раструб
    pygame.draw.rect(surf, color, (cx - 10, cy - 3, 4, 6))
    pygame.draw.polygon(surf, color,
                        [(cx - 6, cy - 5), (cx - 6, cy + 5),
                         (cx + 1, cy + 9), (cx + 1, cy - 9)])
    if on:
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


def draw_melody_icon(surf: pygame.Surface, rect: pygame.Rect, index: int,
                     hovered: bool) -> None:
    """Нота — переключение мелодии темы (цикл по chiptune.THEMES).
    Номер мелодии — мелкий бейдж в углу; общая для меню и игровой сцены."""
    _draw_icon_frame(surf, rect, hovered)
    color = theme.NEON_CYAN  # как у соседей в группе: Ru и динамик
    cx, cy = rect.center
    # восьмушка: головка, стебель и треугольный флажок вправо
    pygame.draw.ellipse(surf, color, (cx - 10, cy + 1, 11, 8))
    pygame.draw.line(surf, color, (cx + 1, cy + 4), (cx + 1, cy - 10), 2)
    pygame.draw.polygon(surf, color,
                        [(cx + 1, cy - 10), (cx + 11, cy - 7),
                         (cx + 1, cy - 2)])
    badge = theme.font(10, True).render(str(index + 1), True, color)
    surf.blit(badge, badge.get_rect(right=rect.right - 4,
                                    bottom=rect.bottom - 3))


def draw_fs_button(surf: pygame.Surface, rect: pygame.Rect,
                   hovered: bool) -> None:
    """Alt+Enter: четыре уголка «во весь экран» + подсказка-комбинация.
    Общая для меню и игровой сцены; панель и рамка — только при наведении."""
    if hovered:
        pygame.draw.rect(surf, theme.MENU_PANEL, rect, border_radius=9)
        pygame.draw.rect(surf, theme.NEON_MAGENTA, rect, 1, border_radius=9)
    color = theme.NEON_CYAN if hovered else theme.TEXT_DIM
    label = "Alt+Enter"
    f = theme.font(16)
    icon_w, gap = 24, 8
    gx = rect.centerx - (icon_w + gap + f.size(label)[0]) // 2
    ix, iy = gx + icon_w // 2, rect.centery
    # четыре уголка экрана: вершины снаружи, плечи внутрь
    a = 6  # длина плеча уголка
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        cx, cy = ix + dx * 9, iy + dy * 9
        pygame.draw.line(surf, color, (cx, cy), (cx - dx * a, cy), 2)
        pygame.draw.line(surf, color, (cx, cy), (cx, cy - dy * a), 2)
    img = f.render(label, True, color)
    surf.blit(img, img.get_rect(left=gx + icon_w + gap, centery=rect.centery))


class MenuArt:
    """Неоновая панорама: солнце с прорезями, город, сетка пола, доска Го."""

    def __init__(self, rect: pygame.Rect) -> None:
        self.rect = pygame.Rect(rect)
        w, h = self.rect.size
        self.horizon = int(h * 0.66)
        self.sun_c = (w // 2, int(h * 0.32))
        self.sun_r = int(min(w, h) * 0.225)
        self._rng = random.Random(20261121)
        self._static = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        self._scan = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        self._stars = [
            (self._rng.uniform(0, w), self._rng.uniform(0, self.horizon * 0.85),
             self._rng.uniform(0.7, 2.0), self._rng.uniform(0, 6.28),
             theme.NEON_CYAN if self._rng.random() < 0.3 else (220, 225, 255))
            for _ in range(70)
        ]
        self._particles = [
            (self._rng.uniform(0, 1), self._rng.uniform(14, 42),
             self._rng.uniform(1.0, 2.4),
             theme.NEON_CYAN if self._rng.random() < 0.5 else theme.NEON_MAGENTA)
            for _ in range(26)
        ]
        self._build_static()

    # ------------------------------------------------------------- статика

    def _build_static(self) -> None:
        s = self._static
        w, h = self.rect.size
        vgrad(s, theme.MENU_BG_TOP, theme.MENU_BG_BOTTOM)

        for x, y, r, _, c in self._stars:
            s.set_at((int(x), int(y)), c)
            if r > 1.5:
                pygame.draw.circle(s, (*c, 90), (int(x), int(y)), int(r))

        self._draw_sun(s)
        self._draw_skyline(s)
        self._draw_floor_base(s)
        self._draw_grid_verticals(s)

        # сканлайны — отдельная полупрозрачная плёнка поверх всего кадра
        self._scan = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        for y in range(0, h, 4):
            pygame.draw.line(self._scan, (0, 0, 0, 16), (0, y), (w, y))

    def _draw_sun(self, s: pygame.Surface) -> None:
        cx, cy = self.sun_c
        r = self.sun_r
        steps = 26
        for i in range(steps):  # снаружи магента, к центру янтарь
            k = i / (steps - 1)
            rr = round(r * (1 - 0.82 * k))
            pygame.draw.circle(s, lerp_color(theme.NEON_MAGENTA, theme.NEON_AMBER, k),
                               (cx, cy), rr)
        # классические прорези: растущие к низу солнца полосы фона
        y = cy + int(r * 0.12)
        gap = 5
        while y < cy + r:
            half = int(math.sqrt(max(0, r * r - (y - cy) ** 2)))
            pygame.draw.line(s, lerp_color(theme.MENU_BG_TOP, theme.MENU_BG_BOTTOM,
                                      y / self.rect.height),
                             (cx - half, y), (cx + half, y))
            y += 2 + gap
            gap = int(gap * 1.45)

    def _draw_skyline(self, s: pygame.Surface) -> None:
        w, _ = self.rect.size
        rng = random.Random(777)
        x = 0
        while x < w:
            bw = rng.randint(34, 78)
            bh = rng.randint(36, 132)
            top = self.horizon + 4 - bh
            pygame.draw.rect(s, (12, 9, 26), (x, top, bw, bh))
            if rng.random() < 0.35:  # антенна
                pygame.draw.line(s, (12, 9, 26), (x + bw // 2, top),
                                 (x + bw // 2, top - rng.randint(8, 22)), 2)
            for _ in range(rng.randint(3, 14)):
                wx = x + rng.randint(3, max(3, bw - 5))
                wy = top + rng.randint(4, max(4, bh - 8))
                wc = theme.NEON_CYAN if rng.random() < 0.6 else theme.NEON_MAGENTA
                s.set_at((wx, wy), (*wc, 200))
            x += bw + rng.randint(2, 10)

    def _draw_floor_base(self, s: pygame.Surface) -> None:
        w, h = self.rect.size
        for y in range(self.horizon, h):
            pygame.draw.line(s, lerp_color((22, 10, 38), (5, 4, 12),
                                      (y - self.horizon) / (h - self.horizon)),
                             (0, y), (w, y))

    def _draw_grid_verticals(self, s: pygame.Surface) -> None:
        w, h = self.rect.size
        cx = w // 2
        for i in range(-9, 10):
            xb = cx + i * (w / 9.0)
            pygame.draw.line(s, (*theme.NEON_CYAN, 46), (cx, self.horizon),
                             (xb, h), 1)

    # ------------------------------------------------------------- кадр

    def draw(self, surf: pygame.Surface, t: float) -> None:
        surf.blit(self._static, self.rect)
        # вся анимация — на прозрачный кадр, чтобы альфа работала одинаково
        frame = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        self._draw_grid_horizontals(frame, t)
        self._draw_particles(frame, t)
        self._draw_sun_pulse(frame, t)
        self._draw_board(frame, t)
        frame.blit(self._scan, (0, 0))
        surf.blit(frame, self.rect)

    def _draw_grid_horizontals(self, s: pygame.Surface, t: float) -> None:
        w, h = self.rect.size
        pygame.draw.line(s, (*theme.NEON_CYAN, 120), (0, self.horizon),
                         (w, self.horizon), 2)
        n = 12
        for k in range(n):
            p = ((k / n) + t * 0.045) % 1.0
            y = self.horizon + (h - self.horizon) * (p ** 2.6)
            pygame.draw.line(s, (*theme.NEON_CYAN, int(40 + 110 * p)),
                             (0, y), (w, y), 1)

    def _draw_particles(self, s: pygame.Surface, t: float) -> None:
        w, h = self.rect.size
        span = h - self.horizon
        for xf, speed, r, c in self._particles:
            x = xf * w
            yy = h - ((t * speed + xf * span * 3) % span)
            alpha = int(40 + 110 * (yy - self.horizon) / span)
            pygame.draw.circle(s, (*c, alpha), (int(x), int(yy)), int(r))

    def _draw_sun_pulse(self, s: pygame.Surface, t: float) -> None:
        cx, cy = self.sun_c
        for k, color in ((0, theme.NEON_MAGENTA), (1, theme.NEON_AMBER)):
            a = int(26 + 20 * math.sin(t * 1.4 + k * 2.1))
            r = self.sun_r + 10 + k * 8 + int(3 * math.sin(t * 0.9 + k))
            pygame.draw.circle(s, (*color, max(0, a)), (cx, cy), r, 2)

    def _board_layout(self, t: float) -> tuple[pygame.Rect, pygame.Rect, float]:
        """Геометрия парящей доски (рамка, сетка, шаг клетки) — с бобом.

        Координаты — в системе арта; экранные = + self.rect.topleft.
        """
        w, h = self.rect.size
        side = int(min(w, h) * 0.40)
        bob = math.sin(t * 0.8) * 6
        board = pygame.Rect(0, 0, side, side)
        board.center = (w // 2, int(h * 0.55) + bob)
        margin = side // 7
        cell = (side - 2 * margin) / 8
        grid = pygame.Rect(board.left + margin, board.top + margin,
                           side - 2 * margin, side - 2 * margin)
        return board, grid, cell

    def top_black_stone_rect(self, t: float) -> pygame.Rect:
        """Экранный rect верхнего чёрного камня доски — цель пасхалки меню."""
        blacks = [(c, r) for c, r, color in BOARD_STONES if color == 0]
        col, row = min(blacks, key=lambda p: (p[1], p[0]))
        _, grid, cell = self._board_layout(t)
        r = cell * 0.6  # с запасом вокруг тела камня — иначе трудно попасть
        x = self.rect.left + grid.left + col * cell
        y = self.rect.top + grid.top + row * cell
        return pygame.Rect(round(x - r), round(y - r),
                           round(r * 2), round(r * 2))

    def _draw_board(self, s: pygame.Surface, t: float) -> None:
        board, grid, cell = self._board_layout(t)
        cx, cy = board.centerx, board.centery
        side = board.width
        # мягкое свечение под доской и редкие тонкие кольца вокруг
        pygame.draw.circle(s, (*theme.NEON_MAGENTA, 26),
                           (cx, cy), int(side * 0.66))
        for i in range(4):
            rr = int(side * (0.72 + i * 0.10))
            color = theme.NEON_CYAN if i % 2 == 0 else theme.NEON_MAGENTA
            a = int(16 - i * 2.5 + 4 * math.sin(t * 1.2 + i))
            pygame.draw.circle(s, (*color, max(0, a)), (cx, cy), rr, 2)
        pygame.draw.rect(s, (11, 9, 26, 242), board, border_radius=10)
        pygame.draw.rect(s, (*theme.NEON_CYAN, 235), board, 2,
                         border_radius=10)
        for i in range(9):
            p = round(grid.left + i * cell)
            q = round(grid.top + i * cell)
            pygame.draw.line(s, (*theme.NEON_CYAN, 110), (p, grid.top),
                             (p, grid.bottom))
            pygame.draw.line(s, (*theme.NEON_CYAN, 110), (grid.left, q),
                             (grid.right, q))
        for hr, hc in ((2, 2), (6, 2), (4, 4), (2, 6), (6, 6)):
            pygame.draw.circle(s, (*theme.NEON_AMBER, 220),
                               (round(grid.left + hc * cell),
                                round(grid.top + hr * cell)), 3)
        for col, row, color in BOARD_STONES:
            x = grid.left + col * cell
            y = grid.top + row * cell
            pulse = int(70 + 30 * math.sin(t * 2.0 + col + row))
            draw_stone_glow(s, x, y, cell * 0.46, color, pulse)
        for col, row, color in BOARD_STONES:
            x = grid.left + col * cell
            y = grid.top + row * cell
            draw_stone_body(s, x, y, cell * 0.46, color)


def render_icon(size: int = 256) -> pygame.Surface:
    """Иконка приложения: тёмная плитка, неоновая доска, два камня."""
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    pad = max(6, size // 12)
    radius = size // 5
    tile = pygame.Rect(pad, pad, size - 2 * pad, size - 2 * pad)
    for i in range(3):  # мягкое внешнее свечение
        grow = 3 + i * 3
        grect = tile.inflate(grow * 2, grow * 2)
        pygame.draw.rect(surf, (*theme.NEON_CYAN, 26 - i * 7), grect, 2,
                         border_radius=radius + grow)
    pygame.draw.rect(surf, (13, 11, 28), tile, border_radius=radius)
    pygame.draw.rect(surf, theme.NEON_CYAN, tile, max(2, size // 80),
                     border_radius=radius)
    shifted = tile.inflate(-size // 32, -size // 32).move(size // 40, size // 40)
    pygame.draw.rect(surf, (*theme.NEON_MAGENTA, 150), shifted,
                     max(1, size // 128), border_radius=radius)
    # мини-доска
    inset = size // 4
    grid = pygame.Rect(inset, inset, size - 2 * inset, size - 2 * inset)
    for i in range(7):
        p = round(grid.left + i * grid.width / 6)
        q = round(grid.top + i * grid.height / 6)
        pygame.draw.line(surf, (*theme.NEON_CYAN, 110), (p, grid.top),
                         (p, grid.bottom))
        pygame.draw.line(surf, (*theme.NEON_CYAN, 110), (grid.left, q),
                         (grid.right, q))
    draw_stone(surf, grid.left + grid.width * 0.30,
                grid.top + grid.height * 0.30, size * 0.14, 1, 50)
    draw_stone(surf, grid.left + grid.width * 0.70,
                grid.top + grid.height * 0.70, size * 0.18, 0, 50)
    return surf
