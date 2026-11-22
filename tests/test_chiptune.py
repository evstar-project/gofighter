"""Тесты синтеза тем: все мелодии строятся, звучат (не тишина) и различаются."""

import sys

from gofighter.ui import chiptune


def teardown_function():
    # вернуть глобальное состояние синтезатора после тестов
    chiptune.select_theme(0)


def test_all_themes_build_to_audible_pcm():
    for theme in chiptune.THEMES:
        pcm = chiptune.build_theme(theme)
        assert len(pcm) > 2 * chiptune.SAMPLE_RATE  # дольше секунды звука
        peak = max(abs(int.from_bytes(pcm[j:j + 2], sys.byteorder, signed=True))
                   for j in range(0, len(pcm), 2))
        assert 0 < peak <= 32000


def test_themes_are_distinct():
    pcms = {chiptune.build_theme(theme) for theme in chiptune.THEMES}
    assert len(pcms) == chiptune.theme_count()


def test_every_note_exists():
    for theme in chiptune.THEMES:
        for voice in ("lead", "bass"):
            for name, _ in theme[voice]:
                assert name in chiptune.NOTE


def test_select_theme_switches_and_wraps():
    chiptune.select_theme(3)
    assert chiptune.theme_index() == 3
    chiptune.select_theme(chiptune.theme_count())  # оборачивается в ноль
    assert chiptune.theme_index() == 0


def test_select_theme_skips_rebuild_for_same_index():
    chiptune.select_theme(0)
    buf = chiptune._theme_bytes
    chiptune.select_theme(0)
    assert chiptune._theme_bytes is buf
