"""Главный цикл приложения."""

import pygame

from . import theme, widgets
from .menu import MenuScene


def _leave(scene) -> None:
    on_leave = getattr(scene, "on_leave", None)
    if callable(on_leave):
        on_leave()


def main() -> None:
    pygame.init()
    widgets.init_clipboard()
    screen = pygame.display.set_mode((theme.WINDOW_W, theme.WINDOW_H))
    pygame.display.set_caption("Го-тренажёр — gofighter")
    clock = pygame.time.Clock()
    scene = MenuScene()

    while True:
        dt = min(clock.tick(60) / 1000.0, 0.1)
        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                _leave(scene)
                pygame.quit()
                return
        scene.handle(events, dt)
        nxt = getattr(scene, "next", None)
        if nxt is not None:
            _leave(scene)
            scene = nxt
        scene.draw(screen)
        pygame.display.flip()


if __name__ == "__main__":
    main()
