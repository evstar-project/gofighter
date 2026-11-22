"""Восьмибитные темы главного меню — синтезируются кодом, без аудио-файлов.

Пять мелодий в разных стилях (synthwave, восточная, скандинавская, русская,
американский блюз), каждая — два голоса (лид и бас) квадратной волны с
атакой и спадом, как у NES. Мелодия выбирается кнопкой-нотой в меню,
выбор хранится в настройках (`MenuScene` зовёт `select_theme`).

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
THEME_VOLUME = 0.01
_BPS = 60.0  # секунд в минуте — темп темы задаётся отдельно

# ладовые ступени в полутонах от C; октава — по Scientific pitch notation.
# Бемоли — псевдонимы диезов: в нотах тем удобнее писать тональность как в слухе.
_SEMITONES = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4,
              "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9,
              "A#": 10, "Bb": 10, "B": 11}


def _note_freq(name: str) -> float:
    midi = 12 * (int(name[-1]) + 1) + _SEMITONES[name[:-1]]
    return 440.0 * 2 ** ((midi - 69) / 12)


# частоты нот, Гц; None — пауза. A4 = 440 Гц, равномерная температура.
NOTE = {f"{pitch}{octave}": _note_freq(f"{pitch}{octave}")
        for octave in range(2, 6) for pitch in _SEMITONES}
NOTE[None] = 0.0

# Ноты темы — (имя ноты, длительность в долях). Дроби дают сваю и лилт.
THEMES = [
    {   # synthwave: арпеджио Am–F–C–G, петля замыкается на тонике
        "name": "neon", "bpm": 138,
        "lead": [
            ("A4", .5), ("C5", .5), ("E5", .5), ("A5", .5),
            ("G5", .5), ("E5", .5), ("C5", .5), ("E5", .5),
            ("F4", .5), ("A4", .5), ("C5", .5), ("F5", .5),
            ("E5", .5), ("C5", .5), ("A4", .5), ("C5", .5),
            ("C4", .5), ("E4", .5), ("G4", .5), ("C5", .5),
            ("B4", .5), ("G4", .5), ("E4", .5), ("G4", .5),
            ("G4", .5), ("B4", .5), ("D5", .5), ("G5", .5),
            ("E5", .5), ("D5", .5), ("B4", .5), ("A4", .5),
        ],
        "bass": [
            ("A2", 2), ("A3", 2),
            ("F2", 2), ("F3", 2),
            ("C3", 2), ("C4", 2),
            ("G2", 2), ("G3", 2),
        ],
    },
    {   # восточная: Е фригийский доминант, интонации каравана
        "name": "caravan", "bpm": 110,
        "lead": [
            ("E4", .5), ("F4", .5), ("E4", .5), ("D4", .5),
            ("E4", 1), ("G#4", .5), ("A4", .5), ("B4", 1),
            ("C5", .5), ("B4", .5), ("A4", .5), ("G#4", .5),
            ("A4", 1), ("F4", .5), ("E4", .5), ("D4", 1), ("E4", 2),
        ],
        "bass": [
            ("E2", 2), ("B2", 1), ("E2", 1),
            ("A2", 2), ("E2", 2),
            ("B2", 1), ("D3", 1), ("E3", 2),
        ],
    },
    {   # скандинавская: А дорийский, притоп нордической народной скрипки
        "name": "fjord", "bpm": 132,
        "lead": [
            ("A4", .5), ("C5", .5), ("B4", .5), ("A4", .5),
            ("F#4", 1), ("A4", .5), ("G4", .5), ("E4", 1),
            ("D4", .5), ("E4", .5), ("F#4", .5), ("G4", .5),
            ("A4", 1), ("B4", .5), ("C5", .5), ("B4", 1),
            ("A4", .5), ("G4", .5), ("E4", .5), ("F#4", .5),
            ("D4", 1.5), ("E4", .5), ("F#4", .5), ("E4", 1.5),
        ],
        "bass": [
            ("A2", 1.5), ("E3", .5), ("A2", 1),
            ("G2", 1.5), ("D3", .5), ("G2", 1),
            ("E2", 1.5), ("B2", .5), ("E3", 1),
            ("A2", 1.5), ("E3", .5), ("A2", 1),
        ],
    },
    {   # русская: D минор, распевная протяжная песня
        "name": "birch", "bpm": 96,
        "lead": [
            ("D4", 1), ("F4", .5), ("E4", .5),
            ("D4", 1), ("A3", .5), ("Bb3", .5),
            ("C4", 1), ("D4", 1),
            ("E4", .5), ("F4", .5), ("G4", 1),
            ("A4", .5), ("G4", .5),
            ("F4", .5), ("E4", .5), ("D4", 1.5),
            ("C4", .5), ("D4", .5),
            ("C4", .5), ("A3", .5), ("D4", 2.5),
        ],
        "bass": [
            ("D2", 1.5), ("A2", .5), ("D2", 1),
            ("F2", 1.5), ("C3", .5), ("F2", 1),
            ("G2", 1.5), ("D3", .5), ("G2", 1),
            ("A2", 1.5), ("E3", .5), ("A2", 1),
            ("D2", 2), ("A2", 1), ("D3", 1),
        ],
    },
    {   # американская: блюз в E с шаффлом — длинные короткие пары
        "name": "delta", "bpm": 112,
        "lead": [
            ("E4", .75), ("G4", .25), ("A4", .75), ("G4", .25),
            ("E4", .75), ("G4", .25), ("B4", .75), ("G4", .25),
            ("A4", .75), ("C5", .25), ("B4", .75), ("A4", .25),
            ("G4", .75), ("E4", .25), ("A4", .5), ("B4", .5), ("B4", 1),
            ("E4", .75), ("G4", .25), ("A4", .75), ("G4", .25),
            ("E4", 2), ("D4", .75), ("B3", .25), ("E4", 1),
        ],
        "bass": [
            ("E2", 1.5), ("E3", .5), ("G2", 1),
            ("A2", 1.5), ("A3", .5), ("G2", 1),
            ("E2", 1.5), ("E3", .5), ("B2", 1),
            ("A2", 1), ("B2", 1), ("E2", 1),
        ],
    },
]

_theme_index = 0
_theme_bytes: bytes | None = None
_device = None
_muted = False
_pos = 0  # позиция цикла в байтах


def theme_count() -> int:
    return len(THEMES)


def theme_index() -> int:
    return _theme_index


def select_theme(index: int) -> None:
    """Выбрать мелодию темы; буфер пересобирается только при смене."""
    global _theme_index, _theme_bytes, _pos
    index %= len(THEMES)
    if index == _theme_index and _theme_bytes is not None:
        return
    _theme_index = index
    _theme_bytes = build_theme(THEMES[_theme_index])
    _pos = 0


def build_theme(theme: dict) -> bytes:
    """Отрисовать тему в PCM (моно, 16 бит) и вернуть байты."""
    beat = _BPS / theme["bpm"]  # секунд на долю
    lead = _render_voice(theme["lead"], 0.50, beat)
    bass = _render_voice(theme["bass"], 0.45, beat)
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
    if _theme_bytes is None:
        select_theme(_theme_index)
    try:
        import pygame
        import pygame._sdl2 as sdl2
        from pygame._sdl2 import audio as sdl_audio

        if not pygame.get_init():
            pygame.init()
        sdl2.init_subsystem(sdl2.INIT_AUDIO)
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


def _render_voice(notes: list, volume: float, beat: float) -> list[float]:
    """Квадратная волна с атакой и спадом — читаемый 'plucky' чиптюн-звук."""
    out: list[float] = []
    attack = max(1, int(0.004 * SAMPLE_RATE))
    release = max(1, int(0.012 * SAMPLE_RATE))
    for name, beats in notes:
        freq = NOTE[name]
        n = int(beats * beat * SAMPLE_RATE)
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
