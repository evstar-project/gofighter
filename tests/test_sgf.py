"""Тесты SGF: координаты, сохранение/загрузка."""

from gofighter.engine import BLACK, Point
from gofighter.sgf import from_sgf, load, save, to_sgf


def test_coordinate_roundtrip_skips_i():
    assert to_sgf(Point(0, 0)) == "aa"
    assert to_sgf(Point(0, 8)) == "ja"   # колонка 8 — это 'j', не 'i'
    assert to_sgf(Point(18, 18)) == "tt"
    assert to_sgf(None) == ""
    assert from_sgf("ja") == Point(0, 8)
    assert from_sgf("") is None


def test_save_load_roundtrip(tmp_path):
    from gofighter.engine import Game

    game = Game(size=9, komi=6.5)
    game.play(Point(2, 2))
    game.play(Point(3, 3))
    game.play(None)          # пас
    game.play(Point(6, 6))
    path = tmp_path / "party.sgf"
    save(game, path, black_name="Аня", white_name="Боря")

    loaded = load(path)
    assert loaded.game.board.snapshot() == game.board.snapshot()
    assert loaded.game.size == 9
    assert loaded.game.komi == 6.5
    assert len(loaded.game.records) == 4
    assert loaded.black_name == "Аня"
    assert loaded.game.turn == BLACK


def test_setup_stones_are_loaded(tmp_path):
    from gofighter.engine import Game

    path = tmp_path / "setup.sgf"
    path.write_text("(;FF[4]GM[1]SZ[9]KM[0]AB[dd][jj]AW[dj][jd])", encoding="utf-8")
    loaded = load(path)
    assert loaded.game.board.get(Point(3, 3)) == BLACK
    assert loaded.game.board.get(Point(4, 4)) != BLACK
