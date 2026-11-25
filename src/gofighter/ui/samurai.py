"""Пиксельные самураи у доски: процедурная анимация под события партии.

Внешних ассетов нет — фигура рисуется примитивами pygame по скелету из
12 точек. Поза — словарь «точка → (x, y)» в нормированном пространстве
(рост = 1.0, начало в стопах, y вверх, самурай смотрит в +x). Анимация —
список кейфреймов с плавной интерполяцией; реестр ANIMATIONS — данные,
не код.

Стиль — пиксель-арт (как в Songs of Conquest): скелет рендерится в
низкоразмерный буфер (рост фигуры PIX_H пикселей) ограниченной палитрой
без сглаживания и растягивается nearest-neighbor — пиксели остаются
чёткими. Чёрные — циановая палитра, белые — магентовая.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

import pygame

from ..engine.core import BLACK, WHITE
from . import theme

Point2 = tuple[float, float]
Pose = dict[str, Point2]

# Исходная боевая стойка; катана — отрезок hand_f → sword.
BASE: Pose = {
    "hip": (0.00, 0.48), "chest": (0.02, 0.66), "head": (0.04, 0.80),
    "elbow_f": (0.11, 0.56), "hand_f": (0.16, 0.44),
    "elbow_b": (-0.08, 0.56), "hand_b": (-0.05, 0.44),
    "knee_f": (0.07, 0.26), "foot_f": (0.12, 0.01),
    "knee_b": (-0.07, 0.25), "foot_b": (-0.12, 0.02),
    "sword": (0.36, 0.12),
}


def _pose(**over: Point2) -> Pose:
    return BASE | over


@dataclass(frozen=True)
class Anim:
    """Кейфреймы (t, поза); loop — по кругу, hold — держать последний кадр,
    trail — рисовать неоновый след кончика катаны."""

    keys: tuple[tuple[float, Pose], ...]
    loop: bool = False
    hold: bool = False
    trail: bool = False

    @property
    def duration(self) -> float:
        return self.keys[-1][0]


ANIMATIONS: dict[str, Anim] = {
    "idle": Anim((
        (0.0, _pose()),
        (1.2, _pose(chest=(0.02, 0.67), head=(0.04, 0.81),
                    sword=(0.37, 0.11))),
        (2.4, _pose()),
    ), loop=True),
    "meditate": Anim((
        (0.0, _pose(chest=(0.0, 0.67), head=(0.0, 0.81),
                    elbow_f=(0.10, 0.55), hand_f=(0.12, 0.60),
                    elbow_b=(0.02, 0.55), hand_b=(0.12, 0.56),
                    sword=(0.12, 1.02))),
        (1.6, _pose(chest=(0.0, 0.68), head=(0.0, 0.82),
                    elbow_f=(0.10, 0.56), hand_f=(0.12, 0.61),
                    elbow_b=(0.02, 0.56), hand_b=(0.12, 0.57),
                    sword=(0.12, 1.03))),
        (3.2, _pose(chest=(0.0, 0.67), head=(0.0, 0.81),
                    elbow_f=(0.10, 0.55), hand_f=(0.12, 0.60),
                    elbow_b=(0.02, 0.55), hand_b=(0.12, 0.56),
                    sword=(0.12, 1.02))),
    ), loop=True),
    "step": Anim((
        (0.0, _pose()),
        (0.25, _pose(hip=(0.06, 0.50), chest=(0.09, 0.68), head=(0.11, 0.82),
                     knee_f=(0.16, 0.30), foot_f=(0.22, 0.06),
                     sword=(0.48, 0.30))),
        (0.50, _pose(hip=(0.08, 0.49), chest=(0.10, 0.68), head=(0.12, 0.82),
                     knee_f=(0.18, 0.27), foot_f=(0.24, 0.01),
                     sword=(0.46, 0.20))),
        (0.70, _pose()),
    )),
    "attack": Anim((
        (0.00, _pose()),
        (0.20, _pose(hip=(-0.02, 0.50), chest=(-0.03, 0.69), head=(0.00, 0.83),
                     elbow_f=(0.00, 0.64), hand_f=(0.05, 0.62),
                     sword=(-0.22, 0.86))),
        (0.38, _pose(hip=(0.10, 0.48), chest=(0.14, 0.66), head=(0.16, 0.80),
                     elbow_f=(0.20, 0.52), hand_f=(0.26, 0.44),
                     knee_f=(0.18, 0.26), foot_f=(0.26, 0.01),
                     sword=(0.58, 0.22))),
        (0.55, _pose(hip=(0.10, 0.48), chest=(0.14, 0.66), head=(0.16, 0.80),
                     elbow_f=(0.20, 0.52), hand_f=(0.26, 0.44),
                     knee_f=(0.18, 0.26), foot_f=(0.26, 0.01),
                     sword=(0.56, 0.20))),
        (0.75, _pose()),
    ), trail=True),
    "combo": Anim((
        (0.00, _pose()),
        (0.18, _pose(chest=(-0.03, 0.69), head=(0.00, 0.83),
                     elbow_f=(0.00, 0.64), hand_f=(0.05, 0.62),
                     sword=(-0.22, 0.86))),
        (0.34, _pose(hip=(0.10, 0.48), chest=(0.14, 0.66), head=(0.16, 0.80),
                     elbow_f=(0.20, 0.52), hand_f=(0.26, 0.44),
                     knee_f=(0.18, 0.26), foot_f=(0.26, 0.01),
                     sword=(0.58, 0.22))),
        (0.52, _pose(hip=(0.04, 0.48), chest=(0.02, 0.67), head=(0.04, 0.81),
                     elbow_f=(0.06, 0.48), hand_f=(0.02, 0.42),
                     sword=(-0.18, 0.28))),
        (0.68, _pose(hip=(0.10, 0.50), chest=(0.12, 0.70), head=(0.14, 0.84),
                     elbow_f=(0.20, 0.58), hand_f=(0.28, 0.54),
                     knee_f=(0.18, 0.27), foot_f=(0.26, 0.01),
                     sword=(0.60, 0.80))),
        (1.10, _pose()),
    ), trail=True),
    "defense": Anim((
        (0.00, _pose()),
        (0.18, _pose(hip=(-0.06, 0.50), chest=(-0.06, 0.68), head=(-0.04, 0.82),
                     elbow_f=(0.10, 0.60), hand_f=(0.16, 0.56),
                     hand_b=(0.10, 0.52), elbow_b=(0.02, 0.56),
                     sword=(0.16, 0.94))),
        (0.50, _pose(hip=(-0.06, 0.50), chest=(-0.06, 0.68), head=(-0.04, 0.82),
                     elbow_f=(0.10, 0.60), hand_f=(0.16, 0.56),
                     hand_b=(0.10, 0.52), elbow_b=(0.02, 0.56),
                     sword=(0.17, 0.93))),
        (0.80, _pose()),
    )),
    "thrust": Anim((
        (0.00, _pose()),
        (0.15, _pose(chest=(-0.02, 0.68), hand_f=(0.08, 0.52),
                     sword=(0.10, 0.40))),
        (0.32, _pose(hip=(0.12, 0.48), chest=(0.16, 0.66), head=(0.18, 0.80),
                     elbow_f=(0.22, 0.58), hand_f=(0.30, 0.56),
                     knee_f=(0.20, 0.24), foot_f=(0.30, 0.01),
                     knee_b=(-0.06, 0.22),
                     sword=(0.66, 0.58))),
        (0.65, _pose()),
    ), trail=True),
    "dodge": Anim((
        (0.00, _pose()),
        (0.18, _pose(hip=(-0.12, 0.54), chest=(-0.12, 0.70), head=(-0.10, 0.84),
                     foot_f=(0.06, 0.04), foot_b=(-0.24, 0.04),
                     knee_f=(0.02, 0.30), knee_b=(-0.16, 0.28),
                     elbow_f=(0.08, 0.62), hand_f=(0.16, 0.56),
                     sword=(0.28, 0.72))),
        (0.55, _pose()),
    )),
    "pass": Anim((
        (0.00, _pose()),
        (0.30, _pose(hand_f=(0.02, 0.48), elbow_f=(0.06, 0.56),
                     sword=(-0.24, 0.52))),
        (0.60, _pose(hip=(0.02, 0.48), chest=(0.12, 0.60), head=(0.18, 0.66),
                     hand_f=(0.02, 0.46), elbow_f=(0.06, 0.54),
                     sword=(-0.22, 0.50))),
        (0.85, _pose(hip=(0.02, 0.48), chest=(0.12, 0.60), head=(0.18, 0.66),
                     hand_f=(0.02, 0.46), elbow_f=(0.06, 0.54),
                     sword=(-0.22, 0.50))),
        (1.10, _pose()),
    )),
    "rewind": Anim((
        (0.00, _pose()),
        (0.25, _pose(hip=(-0.08, 0.50), chest=(-0.06, 0.68),
                     foot_b=(-0.22, 0.01), knee_b=(-0.14, 0.24),
                     hand_f=(0.22, 0.56), sword=(0.50, 0.60))),
        (0.50, _pose(hip=(-0.08, 0.50), chest=(-0.08, 0.68),
                     foot_b=(-0.22, 0.01), knee_b=(-0.14, 0.24),
                     elbow_f=(0.00, 0.64), hand_f=(0.02, 0.60),
                     sword=(-0.10, 0.90))),
        (0.70, _pose()),
    ), trail=True),
    "stop": Anim((
        (0.00, _pose()),
        (0.15, _pose(elbow_b=(0.10, 0.62), hand_b=(0.24, 0.64),
                     head=(0.06, 0.82))),
        (0.30, _pose(elbow_b=(0.10, 0.62), hand_b=(0.24, 0.64),
                     head=(0.02, 0.82))),
        (0.45, _pose(elbow_b=(0.10, 0.62), hand_b=(0.24, 0.64),
                     head=(0.08, 0.82))),
        (0.70, _pose()),
    )),
    "victory": Anim((
        (0.00, _pose()),
        (0.35, _pose(hip=(0.00, 0.46), chest=(0.00, 0.64), head=(0.02, 0.78),
                     knee_f=(0.10, 0.24), knee_b=(-0.10, 0.22),
                     sword=(0.30, 0.30))),
        (0.70, _pose(hip=(0.00, 0.52), chest=(0.02, 0.72), head=(0.03, 0.86),
                     elbow_f=(0.06, 0.66), hand_f=(0.10, 0.78),
                     hand_b=(-0.12, 0.56), elbow_b=(-0.12, 0.62),
                     sword=(0.14, 1.14))),
        (1.30, _pose(hip=(0.00, 0.52), chest=(0.02, 0.72), head=(0.03, 0.86),
                     elbow_f=(0.06, 0.66), hand_f=(0.10, 0.78),
                     hand_b=(-0.12, 0.56), elbow_b=(-0.12, 0.62),
                     sword=(0.13, 1.13))),
    ), hold=True),
    "defeat": Anim((
        (0.00, _pose()),
        (0.50, _pose(chest=(-0.04, 0.66), head=(0.00, 0.80))),
        (1.00, _pose(hip=(0.00, 0.28), chest=(0.04, 0.46), head=(0.08, 0.56),
                     knee_f=(0.12, 0.14), foot_f=(0.20, 0.02),
                     knee_b=(-0.06, 0.08), foot_b=(-0.22, 0.04),
                     elbow_f=(0.12, 0.40), hand_f=(0.18, 0.34),
                     sword=(0.26, 0.02))),
        (1.40, _pose(hip=(0.00, 0.28), chest=(0.04, 0.46), head=(0.09, 0.54),
                     knee_f=(0.12, 0.14), foot_f=(0.20, 0.02),
                     knee_b=(-0.06, 0.08), foot_b=(-0.22, 0.04),
                     elbow_f=(0.12, 0.40), hand_f=(0.18, 0.34),
                     sword=(0.26, 0.02))),
    ), hold=True),
}

FINAL_NAMES = ("victory", "defeat")  # финальные позы не перебиваются

PIX_H = 86  # рост фигуры в пикселях низкоразмерного буфера
# Пиксельные палитры сторон: контур, тень, база, свет.
PALETTES: dict[int, dict[str, tuple[int, int, int]]] = {
    BLACK: {"outline": (8, 34, 44), "shade": (0, 96, 112),
            "base": (0, 190, 210), "light": (150, 240, 255)},
    WHITE: {"outline": (46, 10, 38), "shade": (120, 26, 92),
            "base": (225, 55, 175), "light": (255, 175, 230)},
}
ACCENT = theme.NEON_AMBER  # янтарь: гребень, цуба, искры
BLADE = (235, 245, 255)    # лезвие катаны


def _pose_at(anim: Anim, t: float) -> Pose:
    keys = anim.keys
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, p0), (t1, p1) in zip(keys, keys[1:]):
        if t <= t1:
            k = (t - t0) / max(1e-6, t1 - t0)
            k = k * k * (3 - 2 * k)  # smoothstep — мягкие входы и выходы
            return {name: (p0[name][0] + (p1[name][0] - p0[name][0]) * k,
                           p0[name][1] + (p1[name][1] - p0[name][1]) * k)
                    for name in p0}
    return keys[-1][1]


class Samurai:
    """Один самурай: конечный автомат анимаций + отрисовка неоновым скелетом.

    `play()` запускает одноразовую анимацию (после — возврат в базовую),
    `set_base()` переключает базовый цикл (idle ↔ meditate).
    """

    def __init__(self, color: int, height: int):
        self.color = color  # BLACK — циан, смотрит вправо; WHITE — магента
        # рост кратен PIX_H: целочисленный upscale, пиксели не «плывут»
        self.height = max(2, round(height / PIX_H)) * PIX_H
        self._base = "idle"
        self._anim = "idle"
        self._t = 0.0
        self._trail: list[list[float]] = []  # [x, y, alpha] кончика катаны
        # низкоразмерный буфер: сюда рисуем пиксель-арт, отсюда растягиваем
        self._pix = pygame.Surface((int(1.3 * PIX_H), int(1.3 * PIX_H)),
                                   pygame.SRCALPHA)
        self._pox = int(0.40 * self._pix.get_width())  # стопы по x
        self._poy = self._pix.get_height() - int(0.06 * PIX_H)  # стопы по y

    @property
    def animation(self) -> str:
        return self._anim

    def play(self, name: str) -> None:
        if self._anim in FINAL_NAMES:
            return  # победа/поражение — до конца сцены
        self._anim = name
        self._t = 0.0
        if not ANIMATIONS[name].trail:
            self._trail.clear()

    def set_base(self, name: str) -> None:
        if self._base == name:
            return
        self._base = name
        if self._anim in ("idle", "meditate"):
            self._anim = name
            self._t = 0.0

    def update(self, dt: float) -> None:
        self._t += dt
        anim = ANIMATIONS[self._anim]
        if anim.loop:
            self._t %= anim.duration
        elif self._t >= anim.duration:
            if anim.hold:
                self._t = anim.duration
            else:
                self._anim = self._base
                self._t = 0.0
        if anim.trail:
            sword = _pose_at(anim, min(self._t, anim.duration))["sword"]
            self._trail.append([sword[0], sword[1], 1.0])
            del self._trail[:-24]
        for p in self._trail:
            p[2] -= dt * 2.2
        self._trail = [p for p in self._trail if p[2] > 0.0]

    # ------------------------------------------------------------- отрисовка

    def _palette(self) -> dict[str, tuple[int, int, int]]:
        """Палитра стороны; побеждённый самурай блёкнет до теневых тонов."""
        pal = PALETTES[self.color]
        if self._anim == "defeat" \
                and self._t > ANIMATIONS["defeat"].duration * 0.6:
            return {**pal, "base": pal["shade"], "light": pal["base"]}
        return pal

    def draw(self, surf: pygame.Surface, x: int, y: int) -> None:
        """x, y — точка пола под стопами самурая на целевой поверхности."""
        pix = self._pix
        pix.fill((0, 0, 0, 0))
        pal = self._palette()
        face = 1 if self.color == BLACK else -1
        pose = _pose_at(ANIMATIONS[self._anim], self._t)

        def pt(p: Point2) -> tuple[int, int]:
            return (round(self._pox + p[0] * PIX_H * face),
                    round(self._poy - p[1] * PIX_H))

        j = {name: pt(p) for name, p in pose.items()}
        self._draw_trail(pix, pal, pt)
        # хакама — трапеция от пояса к коленям
        hip = pose["hip"]
        skirt = [pt((hip[0] - 0.09, hip[1] + 0.03)),
                 pt((hip[0] + 0.09, hip[1] + 0.03)),
                 pt((pose["knee_f"][0] + 0.05, pose["knee_f"][1] - 0.05)),
                 pt((pose["knee_b"][0] - 0.05, pose["knee_b"][1] - 0.05))]
        pygame.draw.polygon(pix, pal["outline"], skirt)
        inner = [pt((hip[0] - 0.06, hip[1] + 0.01)),
                 pt((hip[0] + 0.06, hip[1] + 0.01)),
                 pt((pose["knee_f"][0] + 0.03, pose["knee_f"][1] - 0.06)),
                 pt((pose["knee_b"][0] - 0.03, pose["knee_b"][1] - 0.06))]
        pygame.draw.polygon(pix, pal["shade"], inner)
        self._bone(pix, j["hip"], j["knee_f"], pal)
        self._bone(pix, j["knee_f"], j["foot_f"], pal)
        self._bone(pix, j["hip"], j["knee_b"], pal)
        self._bone(pix, j["knee_b"], j["foot_b"], pal)
        for foot in (j["foot_f"], j["foot_b"]):  # сандалии
            pygame.draw.line(pix, pal["outline"], (foot[0] - 2, foot[1] + 1),
                             (foot[0] + 3, foot[1] + 1), 2)
        self._bone(pix, j["hip"], j["chest"], pal, w=6)
        # оби — пояс с янтарным узлом
        pygame.draw.line(pix, pal["outline"], (j["hip"][0] - 4, j["hip"][1]),
                         (j["hip"][0] + 4, j["hip"][1]), 3)
        pix.set_at((j["hip"][0] + face, j["hip"][1]), ACCENT)
        # содэ — наплечник со стороны доски
        sode = (j["chest"][0] + face * 2 - 3, j["chest"][1] - 2, 7, 5)
        pygame.draw.rect(pix, pal["outline"], sode)
        pygame.draw.rect(pix, pal["shade"], sode, 1)
        # ножны (сая) за поясом
        pygame.draw.line(pix, pal["outline"], j["hip"], pt((-0.16, 0.44)), 2)
        self._bone(pix, j["chest"], j["elbow_b"], pal)
        self._bone(pix, j["elbow_b"], j["hand_b"], pal)
        self._bone(pix, j["chest"], j["elbow_f"], pal)
        self._bone(pix, j["elbow_f"], j["hand_f"], pal)
        for hand in (j["hand_f"], j["hand_b"]):  # кисти рук
            pygame.draw.rect(pix, pal["light"],
                             (hand[0] - 1, hand[1] - 1, 3, 3))
        self._bone(pix, j["chest"], j["head"], pal)  # шея
        self._draw_head(pix, j["head"], pal, face)
        self._draw_katana(pix, j["hand_f"], j["sword"], pal)
        if self._anim == "defense" and 0.18 <= self._t <= 0.5:
            self._draw_sparks(pix, j["hand_f"], j["sword"])
        # nearest-neighbor upscale: пиксели крупные и чёткие
        k = self.height / PIX_H
        out = pygame.transform.scale(
            pix, (round(pix.get_width() * k), round(pix.get_height() * k)))
        surf.blit(out, (x - round(self._pox * k), y - round(self._poy * k)))

    def _bone(self, pix: pygame.Surface, a, b, pal, w: int = 4) -> None:
        """Кость спрайта: контурная линия + базовый цвет внутри."""
        pygame.draw.line(pix, pal["outline"], a, b, w)
        pygame.draw.line(pix, pal["base"], a, b, max(1, w - 2))

    def _draw_head(self, pix: pygame.Surface, head, pal, face: int) -> None:
        hx, hy = head
        r = 6
        # кабуто: купол шлема, лицо выглядывает из-под него
        pygame.draw.circle(pix, pal["outline"], (hx, hy - 1), r)
        pygame.draw.circle(pix, pal["shade"], (hx, hy - 1), r - 1)
        pygame.draw.circle(pix, pal["base"], (hx + face, hy + 2), r - 3)
        # визор-глаза и менпо (маска на нижней части лица)
        pix.set_at((hx + face * 1, hy + 1), pal["light"])
        pix.set_at((hx + face * 3, hy + 1), pal["light"])
        pygame.draw.line(pix, pal["outline"], (hx + face, hy + 3),
                         (hx + face * 3, hy + 3), 1)
        # рога-кувагата и янтарный гребень
        for dx in (-1, 1):
            pygame.draw.line(pix, pal["light"], (hx + dx * 2, hy - r + 2),
                             (hx + dx * 5, hy - r - 4), 1)
        pygame.draw.line(pix, ACCENT, (hx, hy - r + 1),
                         (hx + face, hy - r - 5), 2)

    def _draw_katana(self, pix: pygame.Surface, hand, tip, pal) -> None:
        pygame.draw.line(pix, pal["outline"], hand, tip, 3)
        pygame.draw.line(pix, BLADE, hand, tip, 2)
        pygame.draw.rect(pix, ACCENT, (hand[0] - 1, hand[1] - 1, 3, 3))

    def _draw_trail(self, pix: pygame.Surface, pal, pt) -> None:
        """След катаны — дизерингованные квадратики по пути кончика."""
        for i, (x, y, age) in enumerate(self._trail):
            if i % 2:
                continue
            s = 3 if age > 0.5 else 2
            sx, sy = pt((x, y))
            color = pal["light"] if age > 0.5 else pal["base"]
            pygame.draw.rect(pix, color, (sx - s // 2, sy - s // 2, s, s))

    def _draw_sparks(self, pix: pygame.Surface, hand, tip) -> None:
        rng = random.Random(int(self._t * 30))  # детерминированные искры
        mx, my = (hand[0] + tip[0]) // 2, (hand[1] + tip[1]) // 2
        for _ in range(5):
            dx, dy = rng.randint(-4, 4), rng.randint(-4, 4)
            pygame.draw.line(pix, ACCENT, (mx, my), (mx + dx, my + dy), 1)
