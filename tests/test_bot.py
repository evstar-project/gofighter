"""Тесты эвристического бота."""

import random

from gofighter.bot import choose_move, hint
from gofighter.engine import BLACK, WHITE, Game, Point


def P(row, col):
    return Point(row, col)


def test_bot_saves_group_in_atari():
    game = Game(size=5)
    for color, p in [
        (BLACK, P(2, 2)), (WHITE, P(1, 2)),
        (BLACK, P(0, 0)), (WHITE, P(2, 1)),
        (BLACK, P(3, 3)), (WHITE, P(3, 2)),
    ]:
        assert game.turn == color
        game.play(p)
    # Чёрная группа на (2,2) в атари: единственная свобода (2,3).
    move = choose_move(game, level="hard", rng=random.Random(1))
    assert move == P(2, 3)


def test_bot_captures_when_possible():
    game = Game(size=5)
    for color, p in [
        (BLACK, P(1, 2)), (WHITE, P(2, 2)),
        (BLACK, P(2, 1)), (WHITE, P(4, 4)),
        (BLACK, P(3, 2)), (WHITE, P(4, 3)),
    ]:
        assert game.turn == color
        game.play(p)
    # Белый камень (2,2) в атари: бот-чёрный должен забрать его с (2,3).
    move = choose_move(game, level="hard", rng=random.Random(2))
    assert move == P(2, 3)
    game.play(move)
    assert game.captures[BLACK] == 1


def test_bot_selfplay_moves_are_legal():
    game = Game(size=9)
    rng = random.Random(42)
    for _ in range(60):
        if game.is_over:
            break
        move = choose_move(game, level="medium", rng=rng)
        assert move is None or game.is_legal(move)
        game.play(move)
    assert len(game.records) > 10


def test_hint_is_legal_move():
    game = Game(size=9)
    game.play(P(4, 4))
    move = hint(game, rng=random.Random(3))
    assert move is None or game.is_legal(move)
