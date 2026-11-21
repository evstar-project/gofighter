"""Главный цикл приложения."""

import os

import pygame

os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "best")

from . import menu_art, theme, widgets
from .menu import MenuScene

_DEFAULT_SIZE = (theme.WINDOW_W, theme.WINDOW_H)
# логическое разрешение полного экрана под формат монитора: совпадает
# с ним, поэтому SCALED масштабирует равномерно — без писеелизации
_FULLSCREEN_BY_ASPECT = ((16 / 9, (1600, 900)), (1.6, (1600, 1000)))


def _fullscreen_size(display_w: int, display_h: int) -> tuple[int, int]:
    for aspect, size in _FULLSCREEN_BY_ASPECT:
        if abs(display_w / display_h - aspect) < 0.02:
            return size
    return _DEFAULT_SIZE


def _set_display(fullscreen: bool) -> pygame.Surface:
    if not fullscreen:
        theme.set_window_size(*_DEFAULT_SIZE)
        return pygame.display.set_mode(_DEFAULT_SIZE)
    info = pygame.display.Info()
    theme.set_window_size(*_fullscreen_size(info.current_w, info.current_h))
    try:
        return pygame.display.set_mode(
            (theme.WINDOW_W, theme.WINDOW_H),
            pygame.FULLSCREEN | pygame.SCALED,
        )
    except pygame.error:
        # экзотический дисплей/драйвер — возвращаемся в окно
        theme.set_window_size(*_DEFAULT_SIZE)
        return pygame.display.set_mode(_DEFAULT_SIZE)


def _wants_fullscreen_toggle(event) -> bool:
    return (
        event.type == pygame.KEYDOWN
        and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER)
        and event.mod & pygame.KMOD_ALT
    )


def _leave(scene) -> None:
    on_leave = getattr(scene, "on_leave", None)
    if callable(on_leave):
        on_leave()


def main() -> None:
    pygame.init()
    widgets.init_clipboard()
    pygame.display.set_icon(menu_art.render_icon())
    screen = _set_display(False)
    pygame.display.set_caption("Го-тренажёр — gofighter")
    clock = pygame.time.Clock()
    scene = MenuScene()
    fullscreen = False

    while True:
        dt = min(clock.tick(60) / 1000.0, 0.1)
        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                _leave(scene)
                pygame.quit()
                return
            if _wants_fullscreen_toggle(event):
                screen = _set_display(not fullscreen)
                fullscreen = bool(screen.get_flags() & pygame.FULLSCREEN)
                relayout = getattr(scene, "_relayout", None)
                if callable(relayout):
                    relayout()
        scene.handle(events, dt)
        nxt = getattr(scene, "next", None)
        if nxt is not None:
            _leave(scene)
            scene = nxt
        scene.draw(screen)
        pygame.display.flip()


if __name__ == "__main__":
    main()
