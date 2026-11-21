"""Тесты движка: захват, ко, самоубийство, подсчёт, undo."""

import pytest

from gofighter.engine import BLACK, WHITE, Game, IllegalMoveError, Point


def P(row, col):
    return Point(row, col)


def test_first_player_is_black():
    game = Game(size=9)
    assert game.turn == BLACK


def test_simple_capture():
    game = Game(size=5)
    game.play(P(0, 0))  # B
    game.play(P(0, 1))  # W
    game.play(P(1, 1))  # B
    game.play(P(1, 0))  # W забирает камень (0,0)
    assert game.board.get(P(0, 0)) == 0
    assert game.captures[WHITE] == 1
    assert game.captures[BLACK] == 0


def test_multi_stone_capture():
    game = Game(size=5)
    game.play(P(1, 0))  # B
    game.play(P(0, 0))  # W
    game.play(P(1, 1))  # B
    game.play(P(0, 1))  # W — группа из двух камней
    game.play(P(0, 2))  # B забирает оба
    assert game.board.get(P(0, 0)) == 0
    assert game.board.get(P(0, 1)) == 0
    assert game.captures[BLACK] == 2


def test_suicide_is_illegal():
    game = Game(size=5)
    game.handicap_setup([P(0, 1), P(1, 0), P(1, 1)])  # чёрные вокруг угла
    game.play(P(3, 3))  # B — теперь ход белых
    # Белый камень в (0,0) не имеет свобод и ничего не захватывает.
    assert game.analyze_move(P(0, 0)) is None


def test_snapback_recapture_is_suicide():
    game = Game(size=5)
    # Чёрные окружают точку (0,1) с трёх сторон и занимают (1,1).
    game.handicap_setup([P(0, 0), P(0, 2), P(1, 0), P(1, 2)])
    game.play(P(1, 1))  # B
    # W в (0,1) не имеет свобод; группа чёрных ещё имеет свободы (2,0),(2,1),(2,2),
    # поэтому это не захват, а самоубийство.
    assert not game.is_legal(P(0, 1))


def test_ko_prohibits_immediate_recapture():
    game = Game(size=5)
    for color, p in [
        (BLACK, P(0, 1)), (WHITE, P(1, 1)),
        (BLACK, P(1, 0)), (WHITE, P(2, 0)),
        (BLACK, P(1, 2)), (WHITE, P(2, 2)),
        (BLACK, P(3, 3)), (WHITE, P(3, 1)),
    ]:
        assert game.turn == color
        game.play(p)
    # B забирает камень W на (1,1); у камня B на (2,1) остаётся одна свобода.
    game.play(P(2, 1))
    assert game.board.get(P(2, 1)) == BLACK
    assert game.captures[BLACK] == 1
    # Немедленный возврат W на (1,1) воссоздаёт прежнюю позицию — запрещён.
    assert not game.is_legal(P(1, 1))
    # Ходы в другом месте меняют позицию, и возврат становится легальным.
    game.play(P(4, 4))  # W
    game.play(P(0, 0))  # B
    assert game.is_legal(P(1, 1))


def test_two_passes_end_game_and_score():
    game = Game(size=5, komi=6.5)
    game.play(P(0, 0))
    game.play(P(4, 4))
    game.play(None)
    game.play(None)
    assert game.is_over
    assert game.result == "W+6.5"
    scores = game.score()
    assert scores[BLACK] == 1.0    # один камень, территории нет
    assert scores[WHITE] == 7.5    # один камень + коми 6.5


def test_undo_restores_everything():
    game = Game(size=5)
    game.play(P(0, 0))
    game.play(P(4, 4))
    game.play(P(0, 1))
    assert game.undo()
    assert game.board.get(P(0, 1)) == 0
    assert game.turn == BLACK
    assert game.undo()
    assert game.undo()
    assert not game.undo()
    assert game.board.count(BLACK) == 0
    assert game.board.count(WHITE) == 0
    assert game.records == []


def test_occupied_point_is_illegal():
    game = Game(size=5)
    game.play(P(2, 2))
    with pytest.raises(IllegalMoveError):
        game.play(P(2, 2))
    assert game.analyze_move(P(2, 2)) is None


def test_resign():
    game = Game(size=9)
    game.resign(BLACK)
    assert game.is_over
    assert game.result == "W+R"


def test_enclosed_territory_scoring():
    game = Game(size=5, komi=0.5)
    ring = [P(1, 2), P(2, 1), P(2, 3), P(3, 2)]
    game.apply_setup(ring, [P(0, 4)])  # чёрное кольцо + белый камень
    scores = game.score()
    assert scores[BLACK] == 5.0   # 4 камня + 1 пункт внутри кольца
    assert scores[WHITE] == 1.5   # камень + коми


def test_out_of_board_is_illegal():
    game = Game(size=5)
    assert game.analyze_move(P(5, 0)) is None
    assert game.analyze_move(P(-1, 0)) is None
