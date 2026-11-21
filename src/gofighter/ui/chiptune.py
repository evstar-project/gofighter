"""Восьмибитная тема главного меню — синтезируется кодом, без аудио-файлов.

Мелодия — собственная простая композиция (Am–F–C–G, арпеджио лидом),
поэтому лицензионных ограничений нет. Звук — квадратная волна как у NES:
два голоса (лид и бас), у каждой ноты короткая атака и спад громкости.

Воспроизведение — через pygame._sdl2.audio: pygame.mixer в этом билде pygame
отсутствует (как pygame.font), поэтому аудиоподсистему поднимаем сами через
init_subsystem и стримим PCM pull-колбэком.
"""

from __future__ import annotations

import io
import math
import sys
import wave

SAMPLE_RATE = 22050
THEME_VOLUME = 0.2
_BPM = 138
_BEAT = 60.0 / _BPM  # секунд на долю

# частоты нот, Гц; None — пауза
NOTE = {
    "F2": 87.31, "G2": 98.00, "A2": 110.00, "C3": 130.81,
    "D3": 146.83, "E3": 164.81, "F3": 174.61, "G3": 196.00,
    "A3": 220.00, "B3": 246.94, "C4": 261.63, "D4": 293.66,
    "E4": 329.63, "F4": 349.23, "G4": 392.00, "A4": 440.00,
    "B4": 493.88, "C5": 523.25, "D5": 587.33, "E5": 659.25,
    "F5": 698.46, "G5": 783.99, "A5": 880.00,
    None: 0.0,
}

# лид: арпеджио над Am F C G, финал на тонике — петля замыкается
_LEAD = [
    ("A4", .5), ("C5", .5), ("E5", .5), ("A5", .5),
    ("G5", .5), ("E5", .5), ("C5", .5), ("E5", .5),
    ("F4", .5), ("A4", .5), ("C5", .5), ("F5", .5),
    ("E5", .5), ("C5", .5), ("A4", .5), ("C5", .5),
    ("C4", .5), ("E4", .5), ("G4", .5), ("C5", .5),
    ("B4", .5), ("G4", .5), ("E4", .5), ("G4", .5),
    ("G4", .5), ("B4", .5), ("D5", .5), ("G5", .5),
    ("E5", .5), ("D5", .5), ("B4", .5), ("A4", .5),
]
# бас: октавы тоники, по 4 доли на аккорд
_BASS = [
    ("A2", 2), ("A3", 2),
    ("F2", 2), ("F3", 2),
    ("C3", 2), ("C4", 2),
    ("G2", 2), ("G3", 2),
]

_theme_bytes: bytes | None = None
_device = None
_muted = False
_pos = 0  # позиция цикла в байтах


def build_theme() -> bytes:
    """Отрисовать тему в PCM (моно, 16 бит) и вернуть байты."""
    lead = _render_voice(_LEAD, 0.50)
    bass = _render_voice(_BASS, 0.45)
    frames = bytearray()
    for i in range(max(len(lead), len(bass))):
        sample = (lead[i] if i < len(lead) else 0.0) \
            + (bass[i] if i < len(bass) else 0.0)
        value = int(max(-1.0, min(1.0, sample * THEME_VOLUME)) * 32000)
        frames += value.to_bytes(2, sys.byteorder, signed=True)
    return bytes(frames)


def to_wav(pcm: bytes) -> bytes:
    """Обернуть PCM в WAV (для отладки/прослушки вне игры)."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm)
    return buf.getvalue()


def _render_voice(notes: list, volume: float) -> list[float]:
    """Квадратная волна с атакой и спадом — читаемый 'plucky' чиптюн-звук."""
    out: list[float] = []
    attack = max(1, int(0.004 * SAMPLE_RATE))
    release = max(1, int(0.012 * SAMPLE_RATE))
    for name, beats in notes:
        freq = NOTE[name]
        n = int(beats * _BEAT * SAMPLE_RATE)
        if freq == 0.0:
            out.extend([0.0] * n)
            continue
        dur = n / SAMPLE_RATE
        for i in range(n):
            t = i / SAMPLE_RATE
            env = min(1.0, i / attack) * (1.0 - 0.55 * t / dur)
            if i > n - release:  # короткий спад в конце — без щелчка
                env *= (n - i) / release
            out.append(volume * env
                       * (1.0 if math.sin(2.0 * math.pi * freq * t) >= 0.0
                          else -1.0))
    return out


def _pull(_dev, mem) -> None:
    """Колбэк SDL: выдать следующий кусок зацикленной темы."""
    global _pos
    try:
        theme = _theme_bytes or b""
        n = len(mem)
        if not theme:
            mem[:] = b"\x00" * n
            return
        chunk = bytearray(n)
        filled = 0
        while filled < n:
            take = min(n - filled, len(theme) - _pos)
            chunk[filled:filled + take] = theme[_pos:_pos + take]
            filled += take
            _pos = (_pos + take) % len(theme)
        mem[:] = bytes(chunk)
    except Exception:
        try:
            mem[:] = b"\x00" * len(mem)
        except Exception:
            pass


def play_theme() -> None:
    """Зациклить тему меню; без аудиоустройства — тихо ничего не делает."""
    global _theme_bytes, _device
    if _device is not None:
        if not _muted:
            _device.pause(0)
        return
    try:
        import pygame
        import pygame._sdl2 as sdl2
        from pygame._sdl2 import audio as sdl_audio

        if not pygame.get_init():
            pygame.init()
        sdl2.init_subsystem(sdl2.INIT_AUDIO)
        if _theme_bytes is None:
            _theme_bytes = build_theme()
        names = sdl_audio.get_audio_device_names(False)
        if not names:
            return
        # allowed_changes=0: требуем точный формат, колбэк отдаёт его же
        _device = sdl_audio.AudioDevice(
            names[0], False, SAMPLE_RATE, sdl_audio.AUDIO_S16, 1, 1024, 0,
            _pull)
        if not _muted:  # устройство создано на паузе — включаем при звуке
            _device.pause(0)
    except Exception:
        _device = None


def stop_theme() -> None:
    if _device is not None:
        _device.pause(1)


def set_muted(muted: bool) -> None:
    """Выключить/включить тему без остановки устройства."""
    global _muted
    _muted = muted
    if _device is not None:
        _device.pause(1 if muted else 0)
