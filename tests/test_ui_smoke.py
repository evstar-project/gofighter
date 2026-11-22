"""Headless-смоук UI: главное меню (иконки, панель загрузки) и загрузка партии.

Видеодрайвер — dummy, реального окна нет. Сцены создаём, крутим handle/draw,
клики шлём событиями — как в app.py, но без дисплея.
"""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from gofighter import sgf
from gofighter.engine import Game, Point
from gofighter.ui import menu, theme
from gofighter.ui.game_scene import GameScene
from gofighter.ui.menu import MenuScene


@pytest.fixture()
def screen():
    pygame.init()
    surface = pygame.Surface((theme.WINDOW_W, theme.WINDOW_H))
    yield surface
    pygame.quit()


@pytest.fixture(autouse=True)
def isolate_settings(tmp_path, monkeypatch):
    """Настройки меню — из временного каталога: тесты не зависят от
    реального settings.json и не затирают его."""
    monkeypatch.setattr(menu, "_config_dir", lambda: tmp_path / "cfg")


def click(scene, pos):
    event = pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                               {"button": 1, "pos": pos})
    scene.handle([event], 0.016)


def move(scene, pos):
    scene.handle([pygame.event.Event(pygame.MOUSEMOTION, {"pos": pos})], 0.016)


def open_load_panel(scene):
    click(scene, scene.load_rect.center)
    for _ in range(20):  # докрутить анимацию выезда панели
        scene.handle([], 0.016)


def test_menu_layout_draw_and_hover(screen):
    scene = MenuScene()
    # выход — иконка в правом верхнем углу
    assert scene.quit_rect.topright == (theme.WINDOW_W - menu.SIDE_GAP,
                                        scene.quit_rect.top)
    assert scene.quit_rect.top < menu.ITEMS_Y
    # Игра и Загрузить — один ряд у нижнего края; Загрузить — квадрат-иконка
    assert scene.start_rect.left == menu.MENU_X
    assert scene.start_rect.bottom == scene.load_rect.bottom \
        == theme.WINDOW_H - 30
    assert scene.load_rect.right == menu.MENU_X + menu.MENU_W
    assert scene.load_rect.width == scene.load_rect.height == menu.ITEM_H
    assert scene.start_rect.width == menu.MENU_W - menu.ITEM_H - 12
    # подпись сложности — без слова «робота»
    captions = [item.caption for item in scene._items]
    assert "Сложность" in captions and "Сложность робота" not in captions
    # Alt+Enter: снизу правее разделителя, в один ряд с музыкой/языком
    assert scene.fs_rect.left > menu.DIVIDER_X
    assert scene.fs_rect.bottom == scene.music_rect.bottom
    # снизу справа в ряд: музыка, нота (мелодия), язык
    assert scene.melody_rect.right + 12 == scene.music_rect.left
    assert scene.lang_rect.right + 12 == scene.melody_rect.left
    assert scene.music_rect.bottom == scene.lang_rect.bottom \
        == scene.melody_rect.bottom
    # отрисовка без наведения и с наведением на каждую кнопку
    scene.draw(screen)
    for rect in (scene.start_rect, scene.load_rect, scene.quit_rect,
                 scene.music_rect, scene.melody_rect, scene.lang_rect,
                 scene.fs_rect):
        move(scene, rect.center)
        scene.draw(screen)


def test_quit_icon_posts_quit_event(screen):
    scene = MenuScene()
    click(scene, scene.quit_rect.center)
    assert any(e.type == pygame.QUIT for e in pygame.event.get())


def test_fs_button_posts_alt_enter(screen):
    scene = MenuScene()
    click(scene, scene.fs_rect.center)
    keys = [e for e in pygame.event.get() if e.type == pygame.KEYDOWN]
    assert any(e.key in (pygame.K_RETURN, pygame.K_KP_ENTER)
               and e.mod & pygame.KMOD_ALT for e in keys)


def test_melody_button_cycles_theme_and_persists(screen):
    from gofighter.ui import chiptune

    scene = MenuScene()
    total = chiptune.theme_count()
    start = scene.melody
    click(scene, scene.melody_rect.center)
    assert scene.melody == (start + 1) % total
    assert chiptune.theme_index() == scene.melody  # синтезатор переключился
    click(scene, scene.melody_rect.center)
    assert scene.melody == (start + 2) % total
    again = MenuScene()  # новая сцена читает сохранённый выбор мелодии
    assert again.melody == scene.melody
    assert chiptune.theme_index() == again.melody


def test_start_button_starts_configured_game():
    scene = MenuScene()
    move(scene, scene.start_rect.center)
    click(scene, scene.start_rect.center)
    assert isinstance(scene.next, GameScene)
    assert scene.next.config.mode == scene.mode
    assert scene.next.game.size == scene.size
    assert scene.next.game.records == []


def test_load_panel_lists_saves(tmp_path, monkeypatch, screen):
    game = Game(size=9)
    game.play(Point(2, 2))
    game.play(Point(3, 3))
    sgf.save(game, tmp_path / "go-20261122-010203.sgf")
    monkeypatch.setattr(menu, "SAVES_DIR", tmp_path)

    scene = MenuScene()
    open_load_panel(scene)
    assert scene.open_group == "load"
    scene.draw(screen)
    rows = scene._flyout_rows()
    assert len(rows) == 1
    assert "9×9" in rows[0][1] and "2 х." in rows[0][1]
    assert rows[0][3] is not None  # строка кликабельна


def test_click_save_row_loads_game(tmp_path, monkeypatch):
    game = Game(size=13)
    for i in range(4):
        game.play(Point(i + 2, i + 2))
    sgf.save(game, tmp_path / "go-20261122-010203.sgf",
             black_name="Аня", white_name="Боря")
    monkeypatch.setattr(menu, "SAVES_DIR", tmp_path)

    scene = MenuScene()
    open_load_panel(scene)
    click(scene, scene._flyout_rows()[0][0].center)

    loaded = scene.next
    assert isinstance(loaded, GameScene)
    assert loaded.game.size == 13
    assert len(loaded.game.records) == 4
    assert loaded.config.mode == "hotseat"      # продолжаем за одним ПК
    assert loaded.config.black_name == "Аня"    # имена из SGF
    assert loaded.timer is None                 # таймер в SGF не хранится


def test_empty_saves_panel_shows_stub(tmp_path, monkeypatch, screen):
    monkeypatch.setattr(menu, "SAVES_DIR", tmp_path)
    scene = MenuScene()
    open_load_panel(scene)
    scene.draw(screen)
    rows = scene._flyout_rows()
    assert len(rows) == 1
    assert rows[0][1] == "Нет сохранений"
    assert rows[0][3] is None  # не кликабельно
    click(scene, rows[0][0].center)
    assert scene.next is None
    assert scene.open_group == "load"  # панель не закрылась кликом по заглушке


def test_finished_save_loads_as_over(tmp_path, monkeypatch, screen):
    game = Game(size=9)
    game.play(Point(2, 2))
    game.play(Point(3, 3))
    game.play(None)
    game.play(None)  # два паса — партия окончена
    assert game.is_over
    sgf.save(game, tmp_path / "go-20261122-010203.sgf")
    monkeypatch.setattr(menu, "SAVES_DIR", tmp_path)

    scene = MenuScene()
    open_load_panel(scene)
    click(scene, scene._flyout_rows()[0][0].center)

    loaded = scene.next
    assert loaded.game.is_over
    assert loaded.game.result == game.result
    loaded.draw(screen)  # оверлей итога рисуется без ошибок


def test_broken_save_is_skipped(tmp_path, monkeypatch, screen):
    # SZ не числом — такой файл sgf.load отклонит с ValueError
    (tmp_path / "go-20261122-010203.sgf").write_text(
        "(;FF[4]GM[1]SZ[abc];B[dd])", encoding="utf-8")
    monkeypatch.setattr(menu, "SAVES_DIR", tmp_path)
    scene = MenuScene()
    open_load_panel(scene)
    scene.draw(screen)
    assert scene._flyout_rows()[0][1] == "Нет сохранений"


def test_lang_toggle_switches_menu_strings(screen):
    scene = MenuScene()
    assert scene.lang == "ru"
    click(scene, scene.lang_rect.center)
    assert scene.lang == "en"
    captions = [item.caption for item in scene._items]
    assert "Board size" in captions
    assert "Difficulty" in captions
    scene.draw(screen)  # подзаголовок и кнопка Play рисуются без ошибок
    click(scene, scene.lang_rect.center)
    assert scene.lang == "ru"
    captions = [item.caption for item in scene._items]
    assert "Размер доски" in captions
    scene.draw(screen)


def test_lang_persists_between_scenes():
    scene = MenuScene()
    click(scene, scene.lang_rect.center)
    assert scene.lang == "en"
    again = MenuScene()  # новая сцена читает сохранённый settings.json
    assert again.lang == "en"


def test_load_panel_in_english(tmp_path, monkeypatch, screen):
    game = Game(size=9)
    game.play(Point(2, 2))
    game.play(Point(3, 3))
    sgf.save(game, tmp_path / "go-20261122-010203.sgf")
    monkeypatch.setattr(menu, "SAVES_DIR", tmp_path)
    scene = MenuScene()
    click(scene, scene.lang_rect.center)  # -> en
    open_load_panel(scene)
    scene.draw(screen)
    rows = scene._flyout_rows()
    assert "2 moves" in rows[0][1]


def test_delete_cross_removes_save(tmp_path, monkeypatch, screen):
    game = Game(size=9)
    game.play(Point(2, 2))
    first = tmp_path / "go-20261122-010203.sgf"
    second = tmp_path / "go-20261122-040506.sgf"
    sgf.save(game, first)
    sgf.save(game, second)
    monkeypatch.setattr(menu, "SAVES_DIR", tmp_path)

    scene = MenuScene()
    open_load_panel(scene)
    row = scene._flyout_rows()[0][0]  # самое новое сохранение
    del_rect = scene._row_del_rect(row)
    assert row.contains(del_rect)  # крестик живёт внутри строки
    click(scene, del_rect.center)
    assert scene.open_group == "load"  # панель осталась открытой
    assert first.exists() and not second.exists()  # удалилось новое сохранение
    rows = scene._flyout_rows()
    assert len(rows) == 1
    scene.draw(screen)


def test_row_click_outside_cross_still_loads(tmp_path, monkeypatch):
    game = Game(size=9)
    game.play(Point(2, 2))
    sgf.save(game, tmp_path / "go-20261122-010203.sgf")
    monkeypatch.setattr(menu, "SAVES_DIR", tmp_path)
    scene = MenuScene()
    open_load_panel(scene)
    row = scene._flyout_rows()[0][0]
    label_pos = (row.left + 30, row.centery)  # далеко от крестика
    assert not scene._row_del_rect(row).collidepoint(label_pos)
    click(scene, label_pos)
    assert isinstance(scene.next, GameScene)  # загрузилось как раньше
