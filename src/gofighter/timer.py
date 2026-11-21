"""Шахматные часы с японским бёёми для двух игроков."""

from __future__ import annotations

from dataclasses import dataclass

from .engine.core import BLACK, WHITE


@dataclass
class ClockSettings:
    main_time: float = 600.0  # основное время, секунд
    periods: int = 3  # количество периодов бёёми
    period_time: float = 30.0  # длина одного периода, секунд


class PlayerClock:
    def __init__(self, settings: ClockSettings):
        self.settings = settings
        self.main_remaining = settings.main_time
        self.periods_left = settings.periods
        self.period_remaining = settings.period_time

    def tick(self, dt: float) -> bool:
        """Списать dt секунд. Возвращает True, если время вышло."""
        if self.main_remaining > 0:
            self.main_remaining -= dt
            if self.main_remaining >= 0:
                return False
            dt = -self.main_remaining
            self.main_remaining = 0
        if self.periods_left == 0:
            return True
        self.period_remaining -= dt
        if self.period_remaining <= 0:
            if self.periods_left <= 1:
                return True
            self.periods_left -= 1
            self.period_remaining = self.settings.period_time
        return False

    def on_move(self) -> None:
        """Ход сделан: текущий период бёёми начинается заново."""
        if self.main_remaining <= 0:
            self.period_remaining = self.settings.period_time

    @property
    def in_byo_yomi(self) -> bool:
        return self.main_remaining <= 0

    def format(self) -> str:
        if not self.in_byo_yomi:
            return format_time(self.main_remaining)
        return f"{format_time(self.period_remaining)}×{self.periods_left}"


class MatchTimer:
    """Пара часов; тикают только у игрока, чей сейчас ход."""

    def __init__(self, settings: ClockSettings | None = None):
        settings = settings or ClockSettings()
        self.clocks = {BLACK: PlayerClock(settings), WHITE: PlayerClock(settings)}

    def tick(self, dt: float, turn: int) -> bool:
        return self.clocks[turn].tick(dt)

    def on_move(self, color: int) -> None:
        self.clocks[color].on_move()


def format_time(seconds: float) -> str:
    seconds = max(0, int(seconds + 0.999))
    return f"{seconds // 60}:{seconds % 60:02d}"
