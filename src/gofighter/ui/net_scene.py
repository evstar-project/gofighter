"""Сцена сетевой игры: создание/подключение по обмену кодами.

Хост создаёт код-предложение, гость отвечает кодом-ответом.
Оба кода пересылаются игроками сами — сервер не нужен.

Обмен сделан «самообслуживающимся»: показанный код сразу копируется
в буфер обмена (остаётся только отправить его в мессенджер), а код
друга подставляется в поле сам — буфер опрашивается, и валидный код
нужного типа (offer/answer — см. classify_code) принимается автоматически.
Экраны оформлены шагами: что делать сейчас и что будет дальше.
"""

from __future__ import annotations

import pygame

from ..net import (NetThread, accept_offer, available, classify_code,
                   create_offer, finish_offer)
from . import theme
from .common import GameConfig
from .game_scene import GameScene
from .i18n import tr
from .menu import load_settings
from .widgets import Button, TextArea, copy_to_clipboard, paste_from_clipboard

# Геометрия полей кода: код WebRTC ~1000 символов должен помещаться
# ровно в 8 строк; ширина 940 и кегль 11 дают запас ~1100 символов.
_CODE_FONT = 11
_CODE_LINES = 8
_CODE_W = 940
_CODE_H = 12 + _CODE_LINES * (_CODE_FONT + 4)  # 132 — без пустых строк
_CAPTION_STEP = 26   # подпись шага над полем

# Хост: шаг 1 (код для отправки) сверху, шаг 2 (ответ друга) под ним.
_CODE_Y = 222
_COPY_Y = _CODE_Y + _CODE_H + 12               # 366 — запасная кнопка копия
_ANSWER_CAPTION_Y = _COPY_Y + 58               # 424
_INPUT_Y = _ANSWER_CAPTION_Y + 24              # 448
_ACTIONS_Y = _INPUT_Y + _CODE_H + 24           # 604

# Гость до ответа: один компактный шаг по центру экрана.
_JOIN_CAPTION_Y = 300
_JOIN_INPUT_Y = _JOIN_CAPTION_Y + _CAPTION_STEP        # 326
_JOIN_ACTIONS_Y = _JOIN_INPUT_Y + _CODE_H + 24         # 482

# Гость с готовым ответом: принятый код сверху, ответ под ним.
_WAIT_CAPTION1_Y = 180
_WAIT_INPUT_Y = _WAIT_CAPTION1_Y + 24                  # 204
_WAIT_CAPTION2_Y = _WAIT_INPUT_Y + _CODE_H + 26        # 362
_WAIT_CODE_Y = _WAIT_CAPTION2_Y + 24                   # 386
_WAIT_ACTIONS_Y = _WAIT_CODE_Y + _CODE_H + 16          # 534

_CLIPBOARD_POLL = 0.7  # период опроса буфера обмена, сек
_PENDING = ("creating_offer", "guest_answer_pending", "host_connecting")


def _code_x() -> int:
    # логический размер окна меняется (fullscreen) — считаем на лету
    return theme.WINDOW_W // 2 - _CODE_W // 2


class NetSetupScene:
    def __init__(self, config: GameConfig):
        self.config = config
        self.next = None
        self.lang = load_settings()["lang"]  # язык общий с меню
        self.state = "choice" if available() else "no_aiortc"
        self.status = ""
        self.net = NetThread()
        self.fut = None
        self.peer = None
        self.focus = None
        self.code_display = TextArea((_code_x(), _CODE_Y, _CODE_W, _CODE_H),
                                     readonly=True, font_size=_CODE_FONT)
        self.code_input = TextArea((_code_x(), _INPUT_Y, _CODE_W, _CODE_H))
        self._clip_timer = 0.0
        self._last_clipboard = ""
        self._build()

    # ------------------------------------------------------------- кнопки

    def _build(self):
        t = lambda key: tr(self.lang, key)  # noqa: E731 — короче в кнопках
        x = _code_x()
        cx = theme.WINDOW_W // 2
        self.buttons = []
        if self.state == "choice":
            self.buttons = [
                Button((cx - 180, 300, 360, 52), t("net.create"), 22),
                Button((cx - 180, 370, 360, 52), t("net.join"), 22),
                Button((cx - 180, 440, 360, 44), t("net.back"), 20),
            ]
        elif self.state == "guest_offer":
            self.buttons = [
                Button((cx - 180, _JOIN_ACTIONS_Y, 360, 44), t("net.get_answer"), 20),
                Button((cx - 180, _JOIN_ACTIONS_Y + 56, 360, 40), t("net.back"), 20),
                self._paste_button(_JOIN_CAPTION_Y),
            ]
        elif self.state == "host_wait":
            self.buttons = [
                Button((x, _COPY_Y, 200, 36), t("net.copy"), 18),
                Button((x, _ACTIONS_Y, 200, 40), t("net.connect"), 20),
                Button((x + _CODE_W - 200, _ACTIONS_Y, 200, 40), t("net.back"), 20),
                self._paste_button(_ANSWER_CAPTION_Y),
            ]
        elif self.state == "guest_wait":
            self.buttons = [
                Button((x, _WAIT_ACTIONS_Y, 240, 36), t("net.copy_answer"), 18),
                Button((x + _CODE_W - 200, _WAIT_ACTIONS_Y, 200, 36), t("net.back"), 18),
            ]
        elif self.state == "no_aiortc":
            self.buttons = [Button((cx - 120, 380, 240, 44), t("net.back"), 20)]

    def _paste_button(self, caption_y: int) -> Button:
        """Кнопка ручной вставки — на строке подписи к полю ввода
        (автоподстановка из буфера обычно делает её необязательной)."""
        return Button((_code_x() + _CODE_W - 200, caption_y - 5, 200, 28),
                      tr(self.lang, "net.paste"), 15)

    def _relayout(self) -> None:
        """Пересчитать геометрию после смены логического размера окна."""
        disp = self.code_display.rect
        inp = self.code_input.rect
        self.code_display = TextArea((_code_x(), disp.top, _CODE_W, disp.height),
                                     text=self.code_display.text,
                                     readonly=True, font_size=_CODE_FONT)
        self.code_input = TextArea((_code_x(), inp.top, _CODE_W, inp.height),
                                   text=self.code_input.text)
        self._build()

    def _set_state(self, state: str, status: str = "") -> None:
        self.state = state
        self.status = status
        # поля переезжают на свои места раскладки выбранного экрана
        disp_y = _WAIT_CODE_Y if state == "guest_wait" else _CODE_Y
        inp_y = {"guest_offer": _JOIN_INPUT_Y,
                 "guest_wait": _WAIT_INPUT_Y}.get(state, _INPUT_Y)
        self.code_display.rect.topleft = (_code_x(), disp_y)
        self.code_input.rect.topleft = (_code_x(), inp_y)
        self._build()

    # ------------------------------------------------------------- логика

    def handle(self, events, dt) -> None:
        self._poll_future()
        self._poll_setup_message()
        self._clip_timer += dt
        if self._clip_timer >= _CLIPBOARD_POLL:
            self._clip_timer = 0.0
            self._poll_clipboard()
        editable = self.state in ("guest_offer", "host_wait")
        for event in events:
            for i, btn in enumerate(self.buttons):
                if btn.handle(event):
                    self._on_button(i)
                    return
            self.code_input.handle(event, self.focus == "input" and editable)
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                hit = editable and self.code_input.rect.collidepoint(event.pos)
                self.focus = "input" if hit else None
            # Ctrl+C вне поля ввода и правый клик по полю кода копируют
            # показанный код обычными средствами ОС
            if (event.type == pygame.KEYDOWN
                    and event.key == pygame.K_c
                    and event.mod & pygame.KMOD_CTRL
                    and self.focus != "input"):
                self._copy_code()
            elif (event.type == pygame.MOUSEBUTTONDOWN
                    and event.button == 3
                    and self.code_display.rect.collidepoint(event.pos)):
                self._copy_code()

    def _copy_code(self) -> None:
        """Скопировать показанный код (кнопкой, Ctrl+C или правым кликом)."""
        if self.state not in ("host_wait", "guest_wait"):
            return
        ok = copy_to_clipboard(self.code_display.text)
        if ok:
            key = "net.copied" if self.state == "host_wait" \
                else "net.answer_copied"
        else:
            key = "net.copy_failed"
        self.status = tr(self.lang, key)

    def _paste_code(self) -> None:
        """Вставить код друга из буфера обмена в поле ввода (как Ctrl+V)."""
        text = paste_from_clipboard().strip()
        if not text:
            self.status = tr(self.lang, "net.clipboard_empty")
            return
        self.code_input.text += text
        self.status = tr(self.lang, "net.pasted")

    def _poll_clipboard(self) -> None:
        """Автоподстановка: код нужного типа из буфера — сразу в поле.

        Пользователь копирует код у друга в мессенджере — через долю
        секунды он уже в поле ввода, ручная вставка не нужна. Свой
        показанный код игнорируется: тип не тот (хосту нужен answer,
        гостю — offer)."""
        want = {"guest_offer": "offer", "host_wait": "answer"}.get(self.state)
        if not want:
            return
        text = paste_from_clipboard().strip()
        if not text or text == self._last_clipboard:
            return
        self._last_clipboard = text
        if classify_code(text) != want or self.code_input.text == text:
            return
        self.code_input.text = text
        self.status = tr(self.lang, "net.code_autopasted")

    def _on_button(self, index: int) -> None:
        if self.state == "choice":
            if index == 0:
                self.fut = self.net.submit(create_offer())
                self._set_state("creating_offer", tr(self.lang, "net.creating"))
            elif index == 1:
                self._set_state("guest_offer", "")
            else:
                self.next = _menu_scene()
        elif self.state == "guest_offer":
            if index == 0:
                offer = self.code_input.text.strip()
                if not offer:
                    self.status = tr(self.lang, "net.paste_first")
                    return
                self.fut = self.net.submit(accept_offer(offer))
                self._set_state("guest_answer_pending",
                                tr(self.lang, "net.checking"))
            elif index == 1:
                self._cleanup()
                self.next = _menu_scene()
            else:
                self._paste_code()
        elif self.state == "host_wait":
            if index == 0:
                self._copy_code()
            elif index == 1:
                answer = self.code_input.text.strip()
                if not answer:
                    self.status = tr(self.lang, "net.paste_answer_first")
                    return
                self.fut = self.net.submit(finish_offer(self.peer, answer))
                self._set_state("host_connecting", tr(self.lang, "net.connecting"))
            elif index == 2:
                self._cleanup()
                self.next = _menu_scene()
            else:
                self._paste_code()
        elif self.state == "guest_wait":
            if index == 0:
                self._copy_code()
            else:
                self._cleanup()
                self.next = _menu_scene()
        elif self.state == "no_aiortc":
            self._cleanup()
            self.next = _menu_scene()

    def _poll_future(self) -> None:
        if not self.fut or not self.fut.done():
            return
        fut, self.fut = self.fut, None
        try:
            result = fut.result()
        except Exception as exc:
            self._cleanup()
            self._set_state("choice", tr(self.lang, "net.error", err=exc))
            return
        if self.state == "creating_offer":
            code, self.peer = result
            self._set_state("host_wait")
            self._show_code(code)
        elif self.state in ("guest_offer", "guest_answer_pending"):
            code, self.peer = result
            self._set_state("guest_wait")
            self._show_code(code)
        elif self.state == "host_connecting":
            self._start_host_game()

    def _show_code(self, code: str) -> None:
        """Показать код: высота поля — ровно под содержимое; код сразу
        копируется в буфер обмена — пользователю остаётся отправить
        его другу в мессенджер."""
        self.code_display.text = code
        self.code_display.fit_height()
        self.code_input.rect.height = self.code_display.rect.height
        if copy_to_clipboard(code):
            self.status = tr(self.lang, "net.code_in_clipboard")

    def _poll_setup_message(self) -> None:
        if self.state != "guest_wait" or not self.peer:
            return
        if self.peer.closed:
            self._cleanup()
            self._set_state("choice", tr(self.lang, "status.disconnected"))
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
        x = _code_x()
        theme.draw_text(surf, tr(self.lang, "net.title"), (cx, 90), 44,
                        theme.NEON_AMBER, bold=True, center=True)
        theme.draw_text(surf, tr(self.lang, "net.subtitle"),
                        (cx, 140), 20, theme.TEXT_DIM, center=True)
        if self.state == "no_aiortc":
            theme.draw_text(surf, tr(self.lang, "net.need_aiortc"),
                            (cx, 250), 20, theme.TEXT, center=True)
            theme.draw_text(surf, "pip install gofighter[net]",
                            (cx, 285), 20, theme.NEON_AMBER, center=True)
        elif self.state == "guest_offer":
            # шаг 1 гостя: поле сам подхватывает код из буфера
            theme.draw_text(surf, tr(self.lang, "net.step1_guest"),
                            (x, _JOIN_CAPTION_Y), 18, theme.TEXT_DIM)
            self.code_input.draw(surf, self.focus == "input")
        elif self.state == "guest_wait":
            # шаг 1 принят (код друга наверху), шаг 2: отправить ответ
            theme.draw_text(surf, tr(self.lang, "net.step1_done"),
                            (x, _WAIT_CAPTION1_Y), 18, theme.TEXT_DIM)
            self.code_input.draw(surf)
            theme.draw_text(surf, tr(self.lang, "net.step2_guest"),
                            (x, _WAIT_CAPTION2_Y), 18, theme.TEXT_DIM)
            self.code_display.draw(surf)
        elif self.state in ("host_wait", "creating_offer", "host_connecting"):
            if self.state == "host_wait":
                theme.draw_text(surf, tr(self.lang, "net.step1_host"),
                                (x, 196), 18, theme.TEXT_DIM)
                self.code_display.draw(surf)
                theme.draw_text(surf, tr(self.lang, "net.step2_host"),
                                (x, _ANSWER_CAPTION_Y), 18, theme.TEXT_DIM)
                self.code_input.draw(surf, self.focus == "input")
            else:
                self._draw_pending(surf, cx)
        elif self.state == "guest_answer_pending":
            self._draw_pending(surf, cx)
        if self.status and self.state not in _PENDING:
            theme.draw_text(surf, self.status, (cx, 748), 19, theme.TEXT,
                            center=True)
        for btn in self.buttons:
            btn.draw(surf)

    def _draw_pending(self, surf, cx: int) -> None:
        """Экран ожидания: одна заметная строка статуса по центру."""
        theme.draw_text(surf, self.status, (cx, 400), 24, theme.NEON_AMBER,
                        center=True)


def _menu_scene():
    from .menu import MenuScene

    return MenuScene()
