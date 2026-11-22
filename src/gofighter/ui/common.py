"""Общие данные, передаваемые между сценами."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..engine.core import WHITE
from ..timer import ClockSettings

SAVES_DIR = Path("saves")  # относительно рабочего каталога, как и раньше


@dataclass
class GameConfig:
    size: int = 9
    komi: float = 6.5
    mode: str = "bot"            # bot | hotseat | net
    difficulty: str = "medium"   # easy | medium | hard
    bot_color: int = WHITE       # кем играет робот
    clock: ClockSettings | None = None
    black_name: str = "Чёрные"
    white_name: str = "Белые"
