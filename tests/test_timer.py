"""Тесты таймера с бёёми."""

from gofighter.engine import BLACK, WHITE
from gofighter.timer import ClockSettings, MatchTimer, PlayerClock, format_time


def test_main_time_then_byo_yomi():
    clock = PlayerClock(ClockSettings(main_time=10, periods=2, period_time=5))
    assert not clock.tick(9.9)
    assert not clock.in_byo_yomi
    assert not clock.tick(0.2)       # основное время кончилось, вошли в бёёми
    assert clock.in_byo_yomi
    assert not clock.tick(4.8)       # период ещё не истёк (осталось 0.1)
    assert clock.periods_left == 2
    clock.on_move()                  # ход сбрасывает текущий период
    assert not clock.tick(4.9)
    assert not clock.tick(0.2)       # истёк первый период — остался ещё один
    assert clock.periods_left == 1
    assert clock.tick(5.0)           # истёк последний период — время вышло


def test_no_periods_means_timeout():
    clock = PlayerClock(ClockSettings(main_time=5, periods=0, period_time=5))
    assert not clock.tick(5)
    assert clock.tick(0.1)


def test_match_timer_ticks_only_moving_player():
    timer = MatchTimer(ClockSettings(main_time=60, periods=1, period_time=10))
    timer.tick(30, BLACK)
    assert timer.clocks[BLACK].main_remaining < 60
    assert timer.clocks[WHITE].main_remaining == 60


def test_format_time():
    assert format_time(65) == "1:05"
    assert format_time(0.2) == "0:01"
    assert format_time(-5) == "0:00"
