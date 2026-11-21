"""Сцена сетевой игры: создание/подключение по обмену кодами.

Хост создаёт код-предложение, гость отвечает кодом-ответом.
Оба кода пересылаются игроками сами — сервер не нужен.
"""

from __future__ import annotations

import pygame

from ..net import NetThread, accept_offer, available, create_offer, finish_offer
from . import theme
from .common import GameConfig
from .game_scene import GameScene
from .widgets import Button, TextArea, copy_to_clipboard


class NetSetupScene:
    def __init__(self, config: GameConfig):
        self.config = config
        self.next = None
        self.state = "choice" if available() else "no_aiortc"
        self.status = ""
        self.net = NetThread()
        self.fut = None
        self.peer = None
        self.focus = None
        cx = theme.WINDOW_W // 2
        self.code_display = TextArea((cx - 330, 240, 660, 150), readonly=True)
        self.code_input = TextArea((cx - 330, 430, 660, 110))
        self._build()

    # ------------------------------------------------------------- кнопки

    def _build(self):
        cx = theme.WINDOW_W // 2
        self.buttons = []
        if self.state == "choice":
            self.buttons = [
                Button((cx - 180, 300, 360, 52), "Создать игру (вы — чёрные)", 22),
                Button((cx - 180, 370, 360, 52), "Присоединиться к другу", 22),
                Button((cx - 180, 440, 360, 44), "Назад", 20),
            ]
        elif self.state in ("host_wait",):
            self.buttons = [
                Button((cx - 330, 396, 200, 36), "Копировать код", 18),
                Button((cx - 330, 556, 200, 40), "Подключиться", 20),
                Button((cx + 130, 556, 200, 40), "Назад", 20),
            ]
        elif self.state == "guest_wait":
            self.buttons = [
                Button((cx - 180, 396, 360, 36), "Копировать код ответа", 18),
                Button((cx - 180, 440, 360, 36), "Назад", 18),
            ]
        elif self.state == "no_aiortc":
            self.buttons = [Button((cx - 120, 380, 240, 44), "Назад", 20)]

    def _relayout(self) -> None:
        """Пересчитать геометрию после смены логического размера окна."""
        cx = theme.WINDOW_W // 2
        self.code_display = TextArea((cx - 330, 240, 660, 150),
                                     text=self.code_display.text,
                                     readonly=True)
        self.code_input = TextArea((cx - 330, 430, 660, 110),
                                   text=self.code_input.text)
        self._build()

    def _set_state(self, state: str, status: str = "") -> None:
        self.state = state
        self.status = status
        self._build()

    # ------------------------------------------------------------- логика

    def handle(self, events, dt) -> None:
        self._poll_future()
        self._poll_setup_message()
        for event in events:
            for i, btn in enumerate(self.buttons):
                if btn.handle(event):
                    self._on_button(i)
                    return
            self.code_input.handle(event, self.focus == "input")
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.focus = "input" if self.code_input.rect.collidepoint(event.pos) else None

    def _on_button(self, index: int) -> None:
        if self.state == "choice":
            if index == 0:
                self.fut = self.net.submit(create_offer())
                self._set_state("creating_offer", "Создаём код… (5–20 секунд)")
            elif index == 1:
                self._set_state("guest_offer", "Вставьте код друга (Ctrl+V) и получите код ответа")
                self._build_guest_offer()
            else:
                self.next = _menu_scene()
        elif self.state == "guest_offer":
            if index == 0:
                offer = self.code_input.text.strip()
                if not offer:
                    self.status = "Сначала вставьте код друга"
                    return
                self.fut = self.net.submit(accept_offer(offer))
                self._set_state("guest_answer_pending", "Проверяем код и собираем ответ…")
            else:
                self._cleanup()
                self.next = _menu_scene()
        elif self.state == "host_wait":
            if index == 0:
                ok = copy_to_clipboard(self.code_display.text)
                self.status = "Код скопирован в буфер обмена" if ok else "Не удалось скопировать"
            elif index == 1:
                answer = self.code_input.text.strip()
                if not answer:
                    self.status = "Сначала вставьте код-ответ друга"
                    return
                self.fut = self.net.submit(finish_offer(self.peer, answer))
                self._set_state("host_connecting", "Соединяемся…")
            else:
                self._cleanup()
                self.next = _menu_scene()
        elif self.state == "guest_wait":
            if index == 0:
                ok = copy_to_clipboard(self.code_display.text)
                self.status = "Код ответа скопирован" if ok else "Не удалось скопировать"
            else:
                self._cleanup()
                self.next = _menu_scene()
        elif self.state == "no_aiortc":
            self._cleanup()
            self.next = _menu_scene()

    def _build_guest_offer(self) -> None:
        cx = theme.WINDOW_W // 2
        self.buttons = [
            Button((cx - 180, 556, 360, 44), "Получить код ответа", 20),
            Button((cx - 180, 616, 360, 40), "Назад", 20),
        ]

    def _poll_future(self) -> None:
        if not self.fut or not self.fut.done():
            return
        fut, self.fut = self.fut, None
        try:
            result = fut.result()
        except Exception as exc:
            self._cleanup()
            self._set_state("choice", f"Ошибка: {exc}")
            return
        if self.state == "creating_offer":
            code, self.peer = result
            self.code_display.text = code
            self._set_state("host_wait", "Отправьте код другу и вставьте его ответ ниже")
        elif self.state in ("guest_offer", "guest_answer_pending"):
            code, self.peer = result
            self.code_display.text = code
            self._set_state("guest_wait", "Отправьте этот код другу и ждите подключения…")
        elif self.state == "host_connecting":
            self._start_host_game()

    def _poll_setup_message(self) -> None:
        if self.state != "guest_wait" or not self.peer:
            return
        if self.peer.closed:
            self._cleanup()
            self._set_state("choice", "Соединение разорвано")
            return
        for msg in self.peer.drain():
            if msg.get("t") == "setup":
                config = GameConfig(size=int(msg["size"]), komi=float(msg["komi"]), mode="net")
                self.next = GameScene(config, self.peer, net_role="guest")
                return

    def _start_host_game(self) -> None:
        self.peer.send({"t": "setup", "size": self.config.size,
                        "komi": self.config.komi})
        self.next = GameScene(self.config, self.peer, net_role="host")

    def _cleanup(self) -> None:
        if self.peer:
            self.peer.close()
            self.peer = None
        self.net.stop()

    def on_leave(self) -> None:
        # Переход в GameScene — ресурсы переходят туда, не закрываем.
        if self.next is not None:
            return
        self._cleanup()

    # ------------------------------------------------------------- отрисовка

    def draw(self, surf) -> None:
        surf.fill(theme.BG)
        cx = theme.WINDOW_W // 2
        theme.draw_text(surf, "СЕТЕВАЯ ИГРА", (cx, 90), 44, theme.NEON_AMBER, bold=True, center=True)
        theme.draw_text(surf, "P2P без серверов: коды пересылаются вами сами",
                        (cx, 140), 20, theme.TEXT_DIM, center=True)
        if self.state == "no_aiortc":
            theme.draw_text(surf, "Для сетевой игры нужен aiortc:",
                            (cx, 250), 20, theme.TEXT, center=True)
            theme.draw_text(surf, "pip install gofighter[net]",
                            (cx, 285), 20, theme.NEON_AMBER, center=True)
        elif self.state == "guest_offer":
            theme.draw_text(surf, "Код предложения друга:",
                            (cx - 330, 410), 18, theme.TEXT_DIM)
            self.code_input.draw(surf, self.focus == "input")
        else:
            if self.state in ("host_wait", "guest_wait"):
                caption = "Ваш код для друга:" if self.state == "host_wait" \
                    else "Ваш код ответа для друга:"
                theme.draw_text(surf, caption, (cx - 330, 212), 18, theme.TEXT_DIM)
                self.code_display.draw(surf)
            if self.state == "host_wait":
                theme.draw_text(surf, "Код-ответ друга (Ctrl+V):",
                                (cx - 330, 402), 18, theme.TEXT_DIM)
                self.code_input.draw(surf, self.focus == "input")
        if self.status:
            theme.draw_text(surf, self.status, (cx, 700), 19, theme.TEXT, center=True)
        for btn in self.buttons:
            btn.draw(surf)


def _menu_scene():
    from .menu import MenuScene

    return MenuScene()
