"""Сетевой обмен: потокобезопасность отправки и классификация кодов.

aiortc — опциональная зависимость, поэтому тесты обходятся подделками
pc/channel: Peer сам по себе aiortc не трогает.
"""

import threading
import time

from gofighter.net import NetThread, classify_code
from gofighter.net.p2p import Peer, pack_sdp


class _FakeChannel:
    readyState = "open"

    def __init__(self):
        self.calls: list[tuple[str, str]] = []  # (имя потока, данные)

    def send(self, data: str) -> None:
        self.calls.append((threading.current_thread().name, data))


class _FakePc:
    connectionState = "connected"

    def on(self, *_args):
        return lambda fn: fn


def test_peer_send_runs_on_its_event_loop_thread():
    """Регрессия: send() из потока pygame зависал в bufferedAmount
    навсегда, потому что aiortc вызывался мимо своего event loop.
    Отправка обязана выполниться в потоке loop'а peer'а."""
    net = NetThread()
    try:
        async def make_peer():
            peer = Peer(_FakePc())
            peer.channel = _FakeChannel()
            return peer

        peer = net.submit(make_peer()).result(5)
        peer.send({"t": "setup", "size": 9})  # вызов из потока теста
        deadline = time.monotonic() + 5
        while not peer.channel.calls and time.monotonic() < deadline:
            time.sleep(0.02)
        assert peer.channel.calls \
            == [(net.thread.name, '{"t": "setup", "size": 9}')]
    finally:
        net.stop()


def test_peer_send_ignores_closed_channel():
    net = NetThread()
    try:
        async def make_peer():
            peer = Peer(_FakePc())
            peer.channel = _FakeChannel()
            peer.closed = True
            return peer

        peer = net.submit(make_peer()).result(5)
        peer.send({"t": "setup"})
        time.sleep(0.1)
        assert peer.channel.calls == []
    finally:
        net.stop()


def test_classify_code_offer_answer_and_garbage():
    """Автоподстановка в сетевой сцене принимает только код ожидаемого
    типа — отличие offer/answer по атрибуту a=setup DTLS."""
    offer = pack_sdp("v=0\r\n"
                     "m=application 9 UDP/DTLS/SCTP webrtc-datachannel\r\n"
                     "a=setup:actpass\r\n")
    answer = pack_sdp("v=0\r\n"
                      "m=application 9 UDP/DTLS/SCTP webrtc-datachannel\r\n"
                      "a=setup:active\r\n")
    passive = pack_sdp("v=0\r\na=setup:passive\r\n")
    assert classify_code(offer) == "offer"
    assert classify_code(answer) == "answer"
    assert classify_code(passive) == "answer"
    assert classify_code("  " + offer + "\n") == "offer"  # края не мешают
    for junk in ("", "hello", pack_sdp("v=0\r\n")):  # пусто/мусор/не SDP
        assert classify_code(junk) is None
