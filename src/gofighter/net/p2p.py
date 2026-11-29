"""P2P-соединение поверх WebRTC (aiortc) с ручным сигнальным обменом.

Один игрок создаёт предложение (offer) и получает короткий код.
Код отправляется другу любым мессенджером, друг вставляет его
у себя, получает код-ответ и отправляет обратно. Коды — это
zlib+base64 от SDP-описания. После рукопожатия ходы партии идут
по каналу данных (DataChannel) напрямую между игроками,
без игрового сервера. Единственная внешняя служба — публичный
STUN-сервер, который помогает узнать свой внешний адрес за NAT.
"""

from __future__ import annotations

import asyncio
import base64
import json
import queue
import threading
import zlib

try:
    from aiortc import RTCIceServer, RTCPeerConnection, RTCSessionDescription
except ImportError:  # aiortc ставится опционально: pip install gofighter[net]
    RTCPeerConnection = None

STUN_SERVERS = ["stun:stun.l.google.com:19302"]


def available() -> bool:
    return RTCPeerConnection is not None


def pack_sdp(sdp: str) -> str:
    return base64.urlsafe_b64encode(zlib.compress(sdp.encode())).decode()


def unpack_sdp(code: str) -> str:
    return zlib.decompress(base64.urlsafe_b64decode(code.strip().encode())).decode()


def classify_code(code: str) -> str | None:
    """Распознать тип упакованного SDP-кода: "offer", "answer" или None.

    Предложение от ответа отличает атрибут a=setup DTLS: в offer —
    actpass, в answer — active/passive. Используется сценой сетевой
    игры: автоподстановка из буфера обмена принимает только код
    ожидаемого типа (хост ждёт answer, гость — offer).
    """
    try:
        sdp = unpack_sdp(code)
    except Exception:
        return None
    if "a=setup:actpass" in sdp:
        return "offer"
    if "a=setup:active" in sdp or "a=setup:passive" in sdp:
        return "answer"
    return None


class Peer:
    """Открытый (или открывающийся) канал данных.

    У хоста канал известен сразу (createDataChannel), у гостя он
    привязывается позже — по событию datachannel, которое придёт,
    когда хост применит код-ответ и завершится рукопожатие DTLS.
    """

    def __init__(self, pc, channel=None):
        self.pc = pc
        self.channel = channel
        self.incoming: queue.Queue = queue.Queue()
        self.closed = False
        # loop, в котором живёт aiortc (Peer всегда создаётся в корутине)
        self._loop = asyncio.get_running_loop()
        if channel is not None:
            self._bind(channel)
        else:
            pc.on("datachannel")(self._bind)

    def _bind(self, channel) -> None:
        self.channel = channel
        channel.on("message")(self._on_message)
        channel.on("close")(self._on_close)

    def _on_message(self, message: str) -> None:
        try:
            self.incoming.put(json.loads(message))
        except ValueError:
            pass

    def _on_close(self) -> None:
        self.closed = True

    @property
    def is_failed(self) -> bool:
        state = self.pc.connectionState
        return state in ("failed", "closed") or self.closed

    def send(self, payload: dict) -> None:
        """Отправить JSON-сообщение по каналу.

        Зовётся из потока pygame, а aiortc потокобезопасен только со
        стороны своего event loop — отправку ставим в очередь loop'а
        peer'а (без этого данные зависали в bufferedAmount навсегда).
        """
        if self.channel is None or self.closed:
            return
        data = json.dumps(payload)
        self._loop.call_soon_threadsafe(self._send_soon, data)

    def _send_soon(self, data: str) -> None:
        if (self.channel is not None
                and not self.closed
                and self.channel.readyState == "open"):
            self.channel.send(data)

    def drain(self) -> list[dict]:
        out = []
        while True:
            try:
                out.append(self.incoming.get_nowait())
            except queue.Empty:
                return out

    async def wait_open(self, timeout: float = 30.0) -> None:
        while self.channel is None or self.channel.readyState != "open":
            await asyncio.sleep(0.05)
            timeout -= 0.05
            if timeout <= 0:
                raise TimeoutError("канал данных не открылся")

    def close(self) -> None:
        self.closed = True
        try:
            asyncio.run_coroutine_threadsafe(self.pc.close(), self._loop)
        except Exception:
            pass


def _make_pc():
    from aiortc import RTCConfiguration

    config = RTCConfiguration(iceServers=[RTCIceServer(urls=STUN_SERVERS)])
    return RTCPeerConnection(config)


async def _wait_ice(pc, timeout: float) -> None:
    if pc.iceGatheringState == "complete":
        return
    loop = asyncio.get_running_loop()
    done = loop.create_future()

    @pc.on("icegatheringstatechange")
    def _on_state():
        if pc.iceGatheringState == "complete" and not done.done():
            done.set_result(None)

    await asyncio.wait_for(done, timeout)


async def create_offer(timeout: float = 25.0) -> tuple[str, Peer]:
    """Создать предложение. Вернуть (код для друга, peer)."""
    pc = _make_pc()
    peer = Peer(pc, pc.createDataChannel("go"))
    await pc.setLocalDescription(await pc.createOffer())
    await _wait_ice(pc, timeout)
    return pack_sdp(pc.localDescription.sdp), peer


async def finish_offer(peer: Peer, answer_code: str) -> Peer:
    """Хост: вставить код-ответ друга и дождаться открытия канала."""
    await peer.pc.setRemoteDescription(
        RTCSessionDescription(sdp=unpack_sdp(answer_code), type="answer")
    )
    await peer.wait_open()
    return peer


async def accept_offer(offer_code: str, timeout: float = 25.0) -> tuple[str, Peer]:
    """Гость: вставить код предложения. Вернуть (код-ответ, peer).

    Канал данных у гостя привяжется сам, когда хост применит ответ.
    """
    pc = _make_pc()
    peer = Peer(pc)
    await pc.setRemoteDescription(
        RTCSessionDescription(sdp=unpack_sdp(offer_code), type="offer")
    )
    await pc.setLocalDescription(await pc.createAnswer())
    await _wait_ice(pc, timeout)
    return pack_sdp(pc.localDescription.sdp), peer


class NetThread:
    """Отдельный поток с event loop: pygame и aiortc живут по-разному."""

    def __init__(self):
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def submit(self, coro):
        """Запустить корутину в сетевом потоке; вернуть Future."""
        return asyncio.run_coroutine_threadsafe(coro, self.loop)

    def stop(self) -> None:
        self.loop.call_soon_threadsafe(self.loop.stop)
