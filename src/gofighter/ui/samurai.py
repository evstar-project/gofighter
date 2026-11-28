"""Пиксельные самураи у доски: процедурная анимация под события партии.

Внешних ассетов нет — фигура рисуется примитивами pygame по скелету из
12 точек. Поза — словарь «точка → (x, y)» в нормированном пространстве
(рост = 1.0, начало в стопах, y вверх, самурай смотрит в +x). Анимация —
список кейфреймов с плавной интерполяцией; реестр ANIMATIONS — данные,
не код.

Стиль — пиксель-арт (как в Songs of Conquest): чиби-самурай в ламеллярном
доспехе — кабуто с маэдатэ-полумесяцем, квадратные содэ, хакама-колокол,
в базовой стойке катана поднята вверх. Скелет рендерится в
низкоразмерный буфер (рост фигуры PIX_H пикселей) ограниченной палитрой
без сглаживания и растягивается nearest-neighbor — пиксели остаются
чёткими. Стороны различаются не только палитрой: чёрный (циан) — классика
с открытым лицом, белый (магента) — «ронин»: острый шлем с рогом назад,
маска вместо лица, округлые содэ, знамя-сашимоно, розоватое лезвие.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

import pygame

from ..engine.core import BLACK, WHITE
from . import theme

Point2 = tuple[float, float]
Pose = dict[str, Point2]

# Исходная боевая стойка: широкая, катана поднята вверх перед собой
# (как на референсе); катана — отрезок hand_f → sword.
BASE: Pose = {
    "hip": (0.00, 0.48), "chest": (0.02, 0.66), "head": (0.04, 0.80),
    "elbow_f": (0.11, 0.56), "hand_f": (0.16, 0.44),
    "elbow_b": (-0.08, 0.56), "hand_b": (-0.05, 0.44),
    "knee_f": (0.10, 0.26), "foot_f": (0.17, 0.01),
    "knee_b": (-0.10, 0.25), "foot_b": (-0.17, 0.02),
    "sword": (0.30, 0.98),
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
                    sword=(0.31, 0.99))),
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
ACCENT = theme.NEON_AMBER  # янтарь: крепление маэдатэ, узел оби, цуба, искры
BLADE = (235, 245, 255)    # лезвие катаны
SKIN = (224, 186, 140)     # кожа лица, кистей и стоп
HANDLE = (64, 44, 34)      # рукоять катаны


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
        hip = pose["hip"]
        if self.color == WHITE:  # сашимоно — знамя на древке за спиной
            top = pt((hip[0] - 0.10, hip[1] + 0.44))  # -x в pose = за спиной
            pygame.draw.line(pix, HANDLE, j["hip"], top, 2)
            pygame.draw.rect(pix, pal["outline"], (top[0], top[1], 10, 8))
            pygame.draw.rect(pix, pal["light"], (top[0] + 1, top[1] + 1, 8, 6))
            pix.set_at((top[0] + 5, top[1] + 4), ACCENT)
        # ноги: дальняя — теневым тоном, ближняя — базовым
        self._limb(pix, j["hip"], j["knee_b"], pal, w=9, inner="shade")
        self._limb(pix, j["knee_b"], j["foot_b"], pal, w=8, inner="shade")
        self._limb(pix, j["hip"], j["knee_f"], pal, w=9)
        self._limb(pix, j["knee_f"], j["foot_f"], pal, w=8)
        # хакама — мешковатые штаны: колокол от пояса почти до щиколоток
        # с разрезом между ногами (низ кроим по 70% длины голени)

        def hem(knee, foot, sign):
            return (knee[0] + (foot[0] - knee[0]) * 0.7 + sign * 0.08,
                    knee[1] + (foot[1] - knee[1]) * 0.7)

        hem_f = hem(pose["knee_f"], pose["foot_f"], 1)
        hem_b = hem(pose["knee_b"], pose["foot_b"], -1)
        skirt = [pt((hip[0] - 0.12, hip[1] + 0.04)),
                 pt((hip[0] + 0.12, hip[1] + 0.04)),
                 pt(hem_f), pt((hip[0], hip[1] - 0.20)), pt(hem_b)]
        pygame.draw.polygon(pix, pal["outline"], skirt)
        inner = [pt((hip[0] - 0.09, hip[1] + 0.02)),
                 pt((hip[0] + 0.09, hip[1] + 0.02)),
                 pt((hem_f[0] - 0.02, hem_f[1] + 0.01)),
                 pt((hip[0], hip[1] - 0.17)),
                 pt((hem_b[0] + 0.02, hem_b[1] + 0.01))]
        pygame.draw.polygon(pix, pal["shade"], inner)
        if self.color == WHITE:  # светлая кайма подола
            crotch = pt((hip[0], hip[1] - 0.20))
            pygame.draw.line(pix, pal["light"], pt(hem_f), crotch, 1)
            pygame.draw.line(pix, pal["light"], crotch, pt(hem_b), 1)
        waist = pt((hip[0], hip[1] + 0.02))
        for hem_pt in (hem_f, hem_b):  # складки
            pygame.draw.line(pix, pal["outline"], waist, pt(hem_pt), 1)
        for foot in (j["foot_f"], j["foot_b"]):  # сандалии
            pygame.draw.rect(pix, pal["outline"], (foot[0] - 4, foot[1], 9, 3))
            pygame.draw.rect(pix, SKIN, (foot[0] - 3, foot[1], 7, 1))
        # торс — ламеллярный доспех с поясом-оби
        self._limb(pix, j["hip"], j["chest"], pal, w=12)
        self._draw_lacing(pix, j["hip"], j["chest"], pal)
        pygame.draw.line(pix, pal["outline"], (j["hip"][0] - 6, j["hip"][1]),
                         (j["hip"][0] + 6, j["hip"][1]), 3)
        pygame.draw.rect(pix, ACCENT, (j["hip"][0] + face - 1,
                                       j["hip"][1] - 1, 3, 3))  # узел оби
        # руки: дальняя темнее; кисти — кожа
        self._limb(pix, j["chest"], j["elbow_b"], pal, w=6, inner="shade")
        self._limb(pix, j["elbow_b"], j["hand_b"], pal, w=5, inner="shade")
        self._limb(pix, j["chest"], j["elbow_f"], pal, w=6)
        self._limb(pix, j["elbow_f"], j["hand_f"], pal, w=5)
        for hand in (j["hand_f"], j["hand_b"]):
            pygame.draw.rect(pix, SKIN, (hand[0] - 2, hand[1] - 2, 4, 4))
        self._draw_sode(pix, j["chest"], pal, face)
        self._limb(pix, j["chest"], j["head"], pal, w=5)  # шея
        self._draw_kabuto(pix, j["head"], pal, face)
        self._draw_katana(pix, j["hand_f"], j["sword"], pal)
        if self._anim == "defense" and 0.18 <= self._t <= 0.5:
            self._draw_sparks(pix, j["hand_f"], j["sword"])
        # nearest-neighbor upscale: пиксели крупные и чёткие
        k = self.height / PIX_H
        out = pygame.transform.scale(
            pix, (round(pix.get_width() * k), round(pix.get_height() * k)))
        surf.blit(out, (x - round(self._pox * k), y - round(self._poy * k)))

    def _limb(self, pix: pygame.Surface, a, b, pal, w: int,
              inner: str = "base") -> None:
        """Сегмент спрайта: толстая контурная линия + заливка внутри."""
        pygame.draw.line(pix, pal["outline"], a, b, w)
        pygame.draw.line(pix, pal[inner], a, b, max(1, w - 3))

    def _draw_lacing(self, pix: pygame.Surface, hip, chest, pal) -> None:
        """Шнуровка доспеха — тёмные поперечные полосы на торсе."""
        dx, dy = chest[0] - hip[0], chest[1] - hip[1]
        ln = max(1.0, (dx * dx + dy * dy) ** 0.5)
        nx, ny = -dy / ln, dx / ln
        for k in (0.30, 0.55, 0.80):
            cx, cy = hip[0] + dx * k, hip[1] + dy * k
            pygame.draw.line(pix, pal["outline"],
                             (round(cx - nx * 5), round(cy - ny * 5)),
                             (round(cx + nx * 5), round(cy + ny * 5)), 1)

    def _draw_sode(self, pix: pygame.Surface, chest, pal, face: int) -> None:
        """Наплечники: у чёрного — квадратные пластины, у белого — округлые."""
        for sign, tone in ((1, "base"), (-1, "shade")):
            cx, cy = chest[0] + sign * face * 6, chest[1] + 1
            if self.color == WHITE:
                pygame.draw.circle(pix, pal["outline"], (cx, cy), 5)
                pygame.draw.circle(pix, pal[tone], (cx, cy), 4)
                pix.set_at((cx - 1, cy - 3), pal["light"])
            else:
                pygame.draw.rect(pix, pal["outline"], (cx - 5, cy - 4, 10, 8))
                pygame.draw.rect(pix, pal[tone], (cx - 4, cy - 3, 8, 6))
                pygame.draw.line(pix, pal["light"],
                                 (cx - 4, cy - 3), (cx + 4, cy - 3), 1)

    def _draw_kabuto(self, pix: pygame.Surface, head, pal, face: int) -> None:
        """У чёрного — кабуто с маэдатэ-полумесяцем: кольцо рисуем до купола,
        его низ прячется под куполом и читается как рог-U, как на референсе.
        У белого — свой шлем (см. _draw_kabuto_ronin)."""
        if self.color == WHITE:
            self._draw_kabuto_ronin(pix, head, pal, face)
            return
        hx, hy = head
        pygame.draw.circle(pix, pal["outline"], (hx, hy - 11), 9, 5)
        pygame.draw.circle(pix, pal["light"], (hx, hy - 11), 8, 3)
        # купол: контур, тень, база со смещением к лицу — простой объём
        pygame.draw.circle(pix, pal["outline"], (hx, hy - 2), 9)
        pygame.draw.circle(pix, pal["shade"], (hx, hy - 2), 8)
        pygame.draw.circle(pix, pal["base"], (hx + face, hy - 1), 7)
        # янтарное крепление гребня
        pygame.draw.rect(pix, ACCENT, (hx - 1, hy - 10, 3, 2))
        # поля шлема и боковые «крылья» фукигаэси
        pygame.draw.line(pix, pal["outline"], (hx - 8, hy + 2),
                         (hx + 8, hy + 2), 2)
        for dx in (-1, 1):
            pygame.draw.line(pix, pal["light"], (hx + dx * 7, hy + 1),
                             (hx + dx * 10, hy - 3), 2)
        # лицо в проёме шлема: кожа, янтарные глаза, менпо
        pygame.draw.rect(pix, SKIN, (hx - 4, hy + 3, 9, 4))
        for dx in (1, 4):
            pix.set_at((hx + face * dx, hy + 4), ACCENT)
        pygame.draw.line(pix, pal["outline"], (hx - 3, hy + 6),
                         (hx + 4, hy + 6), 1)

    def _draw_kabuto_ronin(self, pix: pygame.Surface, head, pal,
                           face: int) -> None:
        """Шлем белого самурая: гладкий острый купол с длинным рогом назад,
        лицо скрыто маской со светящимися глазами — контраст с открытым
        кабуто чёрного."""
        hx, hy = head
        # рог: два сегмента дугой назад-вверх
        base, mid, tip = (hx - face, hy - 9), (hx - face * 6, hy - 15), \
            (hx - face * 8, hy - 21)
        for w, col in ((4, pal["outline"]), (2, pal["light"])):
            pygame.draw.line(pix, col, base, mid, w)
            pygame.draw.line(pix, col, mid, tip, w)
        # острый купол: контур, тень, база со смещением к лицу
        pygame.draw.circle(pix, pal["outline"], (hx, hy - 2), 8)
        pygame.draw.polygon(pix, pal["outline"],
                            [(hx - 7, hy - 5), (hx + 7, hy - 5), (hx, hy - 12)])
        pygame.draw.circle(pix, pal["shade"], (hx, hy - 2), 7)
        pygame.draw.polygon(pix, pal["shade"],
                            [(hx - 5, hy - 5), (hx + 5, hy - 5), (hx, hy - 10)])
        pygame.draw.circle(pix, pal["base"], (hx + face, hy - 1), 6)
        # поля шлема
        pygame.draw.line(pix, pal["outline"], (hx - 7, hy + 2),
                         (hx + 7, hy + 2), 2)
        # маска вместо лица: тёмная, со светящимися глазами
        pygame.draw.rect(pix, pal["shade"], (hx - 4, hy + 3, 9, 4))
        for dx in (1, 4):
            pix.set_at((hx + face * dx, hy + 4), pal["light"])
        pygame.draw.line(pix, pal["outline"], (hx - 3, hy + 6),
                         (hx + 4, hy + 6), 1)

    def _draw_katana(self, pix: pygame.Surface, hand, tip, pal) -> None:
        blade = BLADE if self.color == BLACK else (255, 214, 244)
        dx, dy = tip[0] - hand[0], tip[1] - hand[1]
        ln = max(1.0, (dx * dx + dy * dy) ** 0.5)
        ux, uy = dx / ln, dy / ln
        butt = (round(hand[0] - ux * 6), round(hand[1] - uy * 6))
        pygame.draw.line(pix, HANDLE, butt, hand, 3)  # рукоять
        pygame.draw.line(pix, pal["outline"], hand, tip, 3)
        pygame.draw.line(pix, blade, hand, tip, 2)
        pygame.draw.rect(pix, ACCENT, (hand[0] - 1, hand[1] - 1, 3, 3))  # цуба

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
