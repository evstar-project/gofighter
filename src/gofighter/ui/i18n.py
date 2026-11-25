"""Строки интерфейса на двух языках: русский и английский.

Перевод подключается постепенно — сейчас покрыто главное меню, сцена игры
пока остаётся русской. Заголовок «ГО-ТРЕНАЖЁР» намеренно не переводится:
это фирменная надпись, а не описание.

Шаблоны с {placeholder} заполняются через tr(lang, key, **fmt).
"""

from __future__ import annotations

STRINGS: dict[str, dict[str, str]] = {
    "ru": {
        "subtitle": "Учитесь игре в Го",
        "item.size": "Размер доски",
        "item.mode": "Режим",
        "item.difficulty": "Сложность",
        "item.color": "Ваш цвет",
        "item.timer": "Таймер",
        "play": "Игра",
        "mode.bot": "С роботом",
        "mode.hotseat": "Два игрока",
        "mode.net": "По сети",
        "diff.easy": "Лёгкий",
        "diff.medium": "Средний",
        "diff.hard": "Сложный",
        "color.black": "Чёрные",
        "color.white": "Белые",
        "color.random": "Случайно",
        "timer.on": "Включён",
        "timer.off": "Выключен",
        "timer.on_preset": "Включён · {preset}",
        "timer.minutes": "{n} мин",
        "no_saves": "Нет сохранений",
        "library.title": "Библиотека",
        "more_saves": "… ещё {n}",
        "load_error": "Не удалось прочитать сохранение",
        "del_error": "Не удалось удалить сохранение",
        "moves": "{n} х.",
    },
    "en": {
        "subtitle": "Learn to play Go",
        "item.size": "Board size",
        "item.mode": "Mode",
        "item.difficulty": "Difficulty",
        "item.color": "Your color",
        "item.timer": "Timer",
        "play": "Play",
        "mode.bot": "vs Robot",
        "mode.hotseat": "Two players",
        "mode.net": "Network",
        "diff.easy": "Easy",
        "diff.medium": "Medium",
        "diff.hard": "Hard",
        "color.black": "Black",
        "color.white": "White",
        "color.random": "Random",
        "timer.on": "On",
        "timer.off": "Off",
        "timer.on_preset": "On · {preset}",
        "timer.minutes": "{n} min",
        "no_saves": "No saved games",
        "library.title": "Library",
        "more_saves": "… {n} more",
        "load_error": "Failed to read the save file",
        "del_error": "Failed to delete the save file",
        "moves": "{n} moves",
    },
}


def tr(lang: str, key: str, **fmt) -> str:
    """Строка интерфейса для языка; неизвестный язык или ключ — русский."""
    table = STRINGS.get(lang, STRINGS["ru"])
    text = table.get(key) or STRINGS["ru"].get(key) or key
    return text.format(**fmt) if fmt else text
