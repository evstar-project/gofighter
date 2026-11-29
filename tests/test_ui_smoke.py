"""Headless-смоук UI: главное меню (иконки, панель загрузки) и загрузка партии.

Видеодрайвер — dummy, реального окна нет. Сцены создаём, крутим handle/draw,
клики шлём событиями — как в app.py, но без дисплея.
"""

import os
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from gofighter import sgf
from gofighter.engine import BLACK, WHITE, Game, Point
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


def test_wrap_long_unbroken_token_is_fast_and_correct(screen):
    """Регрессия: перенос кода WebRTC (~1000 неразрывных символов) в TextArea.

    Линейный посимвольный перебор в _wrap просаживал отрисовку до
    секунд на кадр — окно висло с «Не отвечает» при создании сетевой игры.
    """
    from gofighter.ui.widgets import _wrap

    f = theme.font(16)
    width = 300
    token = "A" * 2000  # как код-предложение: один длинный неразрывный токен
    t0 = time.monotonic()
    lines = _wrap(token, f, width)
    assert time.monotonic() - t0 < 0.5  # было ~секунды
    assert len(lines) > 1
    assert "".join(lines) == token       # ничего не потерялось
    assert all(f.size_fast(line) <= width for line in lines)


def test_net_scene_long_code_fits_display(screen):
    """Поле кода вмещает код WebRTC (~1000 символов) ровно в 8 строк без
    обрезки, высота поля ввода ответа равна высоте поля кода, кнопки
    не перекрывают поля (регрессия наложения «Копировать код» на подпись)."""
    from gofighter.ui.common import GameConfig
    from gofighter.ui.net_scene import NetSetupScene
    from gofighter.ui.widgets import _wrap

    scene = NetSetupScene(GameConfig())
    scene._set_state("host_wait", "status")
    alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
    scene._show_code((alphabet * 20)[:1020])  # типичная длина кода
    f = theme.font(scene.code_display.font_size)
    lines = _wrap(scene.code_display.text, f, scene.code_display.rect.width - 14)
    assert len(lines) <= 8  # код помещается в 8 строк
    step = scene.code_display.font_size + 4
    # высота поля — ровно под содержимое, без пустых строк; ввод той же высоты
    assert scene.code_display.rect.height == 12 + len(lines) * step
    assert scene.code_input.rect.height == scene.code_display.rect.height
    scene.draw(screen)
    for btn in scene.buttons:
        assert not scene.code_input.rect.colliderect(btn.rect)
        assert not scene.code_display.rect.colliderect(btn.rect)
    # экран гостя: ответ показывается в том же поле
    scene._set_state("guest_wait", "status")
    scene.draw(screen)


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


def test_library_button_toggles_modal(screen):
    scene = MenuScene()
    # кнопка в верхнем ряду справа от разделителя, напротив кнопки выхода
    assert scene.library_rect.left > menu.DIVIDER_X
    assert scene.library_rect.top == scene.quit_rect.top
    move(scene, scene.library_rect.center)
    scene.draw(screen)
    click(scene, scene.library_rect.center)
    assert scene.library_open
    scene.draw(screen)  # модалка рисуется поверх меню
    click(scene, scene._library_close_rect().center)  # крестик закрывает
    assert not scene.library_open
    click(scene, scene.library_rect.center)
    click(scene, (10, theme.WINDOW_H - 10))  # клик мимо панели тоже
    assert not scene.library_open


def test_library_blocks_menu_and_esc_closes(screen):
    scene = MenuScene()
    click(scene, scene.library_rect.center)
    # клик по месту кнопки «Игра» закрывает модалку, но игру не запускает
    click(scene, scene.start_rect.center)
    assert not scene.library_open and scene.next is None
    click(scene, scene.library_rect.center)
    scene.handle([pygame.event.Event(pygame.KEYDOWN,
                                     {"key": pygame.K_ESCAPE})], 0.016)
    assert not scene.library_open


def test_library_scrolls(screen):
    scene = MenuScene()
    click(scene, scene.library_rect.center)
    scene.draw(screen)  # первый кадр считает границы прокрутки
    assert scene.lib_max_scroll > 0  # словарь не помещается целиком
    wheel_down = pygame.event.Event(pygame.MOUSEWHEEL, {"y": -1})
    scene.handle([wheel_down], 0.016)
    assert scene.lib_scroll > 0
    scene.handle([wheel_down] * 200, 0.016)
    assert scene.lib_scroll == scene.lib_max_scroll  # упор в низ списка
    scene.handle([pygame.event.Event(pygame.MOUSEWHEEL, {"y": 1})], 0.016)
    assert 0 < scene.lib_scroll < scene.lib_max_scroll
    scene.draw(screen)  # прокрученный список и скроллбар рисуются


def test_library_in_english(screen):
    scene = MenuScene()
    click(scene, scene.lang_rect.center)  # -> en
    click(scene, scene.library_rect.center)
    scene.draw(screen)  # английский словарь рисуется без ошибок


def test_fullscreen_fallback_without_scaled(screen, monkeypatch):
    """Машины без аппаратного рендерера SDL: SCALED падает — откат на
    обычный FULLSCREEN, а не молча в окно."""
    from gofighter.ui import app

    calls = []

    def fake_set_mode(size, flags=0):
        calls.append((size, flags))
        if flags & pygame.SCALED:
            raise pygame.error("failed to create renderer")
        return pygame.Surface(size)  # подставная «поверхность экрана»

    monkeypatch.setattr(pygame.display, "set_mode", fake_set_mode)
    app._set_display(True)
    assert len(calls) == 2  # SCALED -> обычный FULLSCREEN
    assert calls[0][1] & pygame.SCALED
    assert calls[1][1] == pygame.FULLSCREEN
    theme.set_window_size(*app._DEFAULT_SIZE)  # не тащить размер в другие тесты


def test_fullscreen_double_failure_falls_back_to_window(screen, monkeypatch):
    from gofighter.ui import app

    calls = []

    def fake_set_mode(size, flags=0):
        calls.append((size, flags))
        if flags:
            raise pygame.error("no display mode works")
        return pygame.Surface(size)

    monkeypatch.setattr(pygame.display, "set_mode", fake_set_mode)
    app._set_display(True)
    assert calls[-1] == (app._DEFAULT_SIZE, 0)  # откат в окно
    assert (theme.WINDOW_W, theme.WINDOW_H) == app._DEFAULT_SIZE


def _hotseat_scene(size=9):
    from gofighter.ui.common import GameConfig

    return GameScene(GameConfig(size=size, mode="hotseat", clock=None))


def test_samurai_one_shots_return_to_idle_and_finals_hold(screen):
    from gofighter.ui import samurai

    sam = samurai.Samurai(BLACK, 200)
    surf = pygame.Surface((400, 400), pygame.SRCALPHA)
    for name, anim in samurai.ANIMATIONS.items():
        sam.play(name)
        assert sam.animation == name
        for _ in range(int(anim.duration / 0.016) + 3):
            sam.update(0.016)
        sam.draw(surf, 200, 380)  # любая фаза рисуется без ошибок
        if anim.loop:
            assert sam.animation == name  # циклические не кончаются
        elif anim.hold:
            assert sam.animation == name  # финальные держат позу
            sam.play("step")  # ...и не перебиваются
            assert sam.animation == name
        else:
            assert sam.animation == "idle"  # одноразовые возвращаются в идл
        sam2 = samurai.Samurai(BLACK, 200)  # сброс для следующей
        sam = sam2


def test_samurai_react_to_moves_and_capture(screen):
    scene = _hotseat_scene()
    black, white = scene._samurai[BLACK], scene._samurai[WHITE]
    scene._try_local_play(Point(5, 5))  # обычный ход чёрных
    assert black.animation == "step"
    scene._try_local_play(Point(0, 0))  # белый камень в угол
    scene._try_local_play(Point(0, 1))  # чёрные: атари (одна свобода)
    assert black.animation == "thrust"
    assert white.animation == "dodge"
    scene._try_local_play(Point(5, 6))  # белые уходят
    scene._try_local_play(Point(1, 0))  # чёрные снимают камень
    assert black.animation == "attack"
    assert white.animation == "defense"
    scene._try_local_play(None)  # пас белых
    assert white.animation == "pass"


def test_samurai_react_to_illegal_undo_and_game_end(screen):
    scene = _hotseat_scene()
    scene._try_local_play(Point(3, 3))
    scene._try_local_play(Point(3, 3))  # занято — недопустимо (ход белых)
    assert scene._samurai[WHITE].animation == "stop"
    scene._undo_local()
    assert scene._samurai[WHITE].animation == "rewind"
    assert scene._samurai[BLACK].animation == "rewind"
    scene._try_local_play(None)
    scene._try_local_play(None)  # два паса — конец, пустая доска: коми белым
    scene.handle([], 0.016)  # _update ловит конец партии
    assert scene._samurai[WHITE].animation == "victory"
    assert scene._samurai[BLACK].animation == "defeat"


def test_samurai_meditate_while_bot_thinks(screen):
    from gofighter.ui.common import GameConfig

    scene = GameScene(GameConfig(size=9, mode="bot", clock=None))
    scene._try_local_play(Point(4, 4))  # ход игрока → бот думает
    scene.handle([], 0.016)
    assert scene.bot_pending
    assert scene._samurai[scene.config.bot_color].animation == "meditate"


def test_game_scene_music_icons_synced_with_menu(screen):
    """Иконки музыки/мелодии в партии — те же настройки, что в меню."""
    from gofighter.ui import chiptune

    menu_scene = MenuScene()
    game = _hotseat_scene()
    # начальное состояние совпадает с настройками меню
    assert game.music_on == menu_scene.music_on
    assert game.melody == menu_scene.melody
    # иконки в правом нижнем углу панели, нота левее динамика
    assert game.music_rect.bottomright == (theme.WINDOW_W - 18,
                                           theme.WINDOW_H - 18)
    assert game.melody_rect.right + 12 == game.music_rect.left
    # клик по ноте крутит мелодию и пишет настройку — меню её подхватит
    start = game.melody
    click(game, game.melody_rect.center)
    assert game.melody == (start + 1) % chiptune.theme_count()
    assert chiptune.theme_index() == game.melody
    assert MenuScene().melody == game.melody
    # клик по динамику выключает музыку — и в новой сцене меню тоже
    click(game, game.music_rect.center)
    assert game.music_on is False
    assert MenuScene().music_on is False
    click(game, game.music_rect.center)
    assert game.music_on is True
    # отрисовка с наведением на обе иконки
    move(game, game.music_rect.center)
    move(game, game.melody_rect.center)
    game.draw(screen)


def test_game_scene_panel_layout(screen):
    """Дашборд панели: статус сверху, игроки полосой, кнопки блоком 3×2."""
    scene = _hotseat_scene()
    # статус — самый верхний тайл
    assert scene.status_rect.top == 20
    assert scene.status_rect.bottom < scene.player_rects[BLACK].top
    # игроки — два тайла в одной полосе, рядом, без подписей цвета
    br, wr = scene.player_rects[BLACK], scene.player_rects[WHITE]
    assert br.top == wr.top and br.height == wr.height
    assert wr.left - br.right == 12
    # кнопки — отдельный блок-пульт, три в ряд, два ряда
    cells = [b.rect for b in scene.buttons.values()]
    assert all(scene.button_block_rect.contains(c) for c in cells)
    rows = sorted({c.top for c in cells})
    assert len(rows) == 2
    for top in rows:
        row = [c for c in cells if c.top == top]
        assert len(row) == 3
        row.sort(key=lambda c: c.left)
        assert row[1].left - row[0].right == 10 \
            == row[2].left - row[1].right
    # ховер пиктограмм и отрисовка блока
    move(scene, scene.buttons["hint"].rect.center)
    scene.draw(screen)
    assert scene.buttons["hint"].hovered


def test_game_scene_resumes_menu_music(screen, monkeypatch):
    """Включённая в меню музыка продолжает играть в окне партии."""
    from gofighter.ui import chiptune

    calls = []
    monkeypatch.setattr(chiptune, "play_theme", lambda: calls.append(1))
    _hotseat_scene()  # music_on по умолчанию True
    assert calls, "тема должна запуститься при входе в партию"


def test_captives_caption_inflection():
    from gofighter.ui.game_scene import _captives_caption

    assert _captives_caption(0) == "пленных"
    assert _captives_caption(1) == "пленный"
    assert _captives_caption(2) == "пленных"
    assert _captives_caption(4) == "пленных"
    assert _captives_caption(5) == "пленных"
    assert _captives_caption(11) == "пленных"
    assert _captives_caption(21) == "пленный"
    assert _captives_caption(101) == "пленный"


def test_music_survives_game_start(screen, monkeypatch):
    """Меню не глушит тему при старте: GameScene создан раньше on_leave."""
    from gofighter.ui import chiptune

    stops = []
    monkeypatch.setattr(chiptune, "stop_theme", lambda: stops.append(1))
    scene = MenuScene()
    scene._start()      # создаёт GameScene — внутри __init__'а зовёт play_theme
    scene.on_leave()    # app.py зовёт после создания новой сцены
    assert stops == []  # пауза тут навсегда гасила бы музыку в партии
    assert isinstance(scene.next, GameScene)


def test_status_move_number_format(screen):
    scene = _hotseat_scene()
    assert scene.message == "Чёрные ходят"
    scene._try_local_play(Point(4, 4))
    assert scene.message == "Ход белых #2"
    scene._try_local_play(Point(3, 3))
    assert scene.message == "Ход чёрных #3"


def test_edge_stone_glow_stays_inside_board(screen):
    """Свечение крайнего камня не залезает на рамку за доской."""
    empty = _hotseat_scene()
    surf_empty = pygame.Surface((theme.WINDOW_W, theme.WINDOW_H))
    empty.draw(surf_empty)

    scene = _hotseat_scene()
    scene._try_local_play(Point(4, 0))  # чёрный камень у левого края
    scene.handle([], 0.016)
    surf = pygame.Surface((theme.WINDOW_W, theme.WINDOW_H))
    scene.draw(surf)

    rect = scene._board_rect()
    _, cy = scene._point_center(Point(4, 0))
    for dx in (-6, -10, -14):  # между телом доски и рамкой — чисто
        x = rect.left + dx
        assert surf.get_at((x, int(cy))) == surf_empty.get_at((x, int(cy)))


def test_war_easter_egg_modal(screen):
    """Пасхалка: серия кликов по верхнему чёрному камню открывает модалку
    о войне самурая и ронина; закрывает её только кнопка призыва к битве."""
    scene = MenuScene()
    pos = scene.art.top_black_stone_rect(scene.time).center
    for _ in range(4):
        click(scene, pos)
    assert not scene.war_open  # четырёх кликов мало
    click(scene, pos)
    assert scene.war_open
    for _ in range(170):  # дуэль тикает — герои атакуют по очереди
        scene.handle([], 0.016)
    move(scene, scene._war_fight_rect().center)  # ховер кнопки битвы
    scene.draw(screen)
    click(scene, (10, 10))  # клик мимо — модалка остаётся
    assert scene.war_open
    click(scene, scene._war_fight_rect().center)
    assert not scene.war_open
    # клики с паузой больше окна не накапливаются
    for _ in range(4):
        click(scene, pos)
        scene.handle([], 3.0)
    assert not scene.war_open


def test_game_scene_in_english(screen):
    """Язык English в меню — вся партия на английском (кроме ГО-ТРЕНАЖЁР)."""
    scene = MenuScene()
    click(scene, scene.lang_rect.center)  # -> en
    game = _hotseat_scene()
    assert game.message == "Black to move"
    game._try_local_play(Point(4, 4))
    assert game.message == "White to move #2"
    game._try_local_play(Point(4, 4))  # занято — недопустимый ход
    assert game.message.startswith("Illegal move")
    game._try_local_play(None)
    game._try_local_play(None)  # два паса — конец партии
    game.handle([], 0.016)
    assert game.message == "Game over"
    assert "wins" in game._result_text()
    move(game, game.fs_rect.center)  # ховер Alt+Enter и отрисовка панели
    game.draw(screen)
    click(game, game.fs_rect.center)  # постит синтетический Alt+Enter
    keys = [e for e in pygame.event.get() if e.type == pygame.KEYDOWN]
    assert any(e.key in (pygame.K_RETURN, pygame.K_KP_ENTER)
               and e.mod & pygame.KMOD_ALT for e in keys)
