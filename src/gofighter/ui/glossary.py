"""Словарь терминов игры в Го для библиотеки главного меню.

Определения короткие и привязаны к тренажёру там, где это уместно
(коми 6.5, бёёми в таймере, позиционное суперко). Порядок в исходных
списках примерный — строгий алфавитный гарантирует terms().
"""

from __future__ import annotations

GLOSSARY: dict[str, list[tuple[str, str]]] = {
    "ru": [
        ("Атари", "«Шах» в Го: у камня или группы осталась одна свобода. "
                  "Следующим ходом их можно захватить."),
        ("Бёёми", "Запасное время после основного: несколько коротких "
                  "периодов (например, 3×30 секунд), каждый из которых "
                  "тратится на один ход."),
        ("Глаз", "Пустой пункт, полностью окружённый камнями одной группы. "
                 "Группа с двумя глазами неубиваема — её нельзя заполнить."),
        ("Группа", "Камни одного цвета, соединённые по сторонам клетки. "
                   "У группы общие свободы: её захватывают и спасают целиком."),
        ("Дамэ", "Нейтральные пустые пункты между чужими территориями. "
                 "Очков не приносят ни одной стороне."),
        ("Дан", "Степень мастерства выше кю. Чем больше данов, тем сильнее "
                "игрок: 1 дан сильнее 1 кю."),
        ("Жизнь и смерть", "Вопрос о том, может ли группа построить два глаза "
                           "и выжить. Мёртвая группа остаётся на доске, "
                           "но считается пленённой."),
        ("Захват", "Снятие с доски группы противника, у которой не осталось "
                   "свобод. Поставивший последний камень забирает пленников."),
        ("Ко", "Повторяющаяся позиция: ответный захват вернул бы доску "
               "в прошлое состояние. Правило ко запрещает немедленный ответ — "
               "сначала нужен ход в другом месте."),
        ("Коми", "Компенсация белым за второй ход — добавка к их счёту. "
                 "В тренажёре коми равно 6,5."),
        ("Кю", "Ученическая степень. Чем меньше число, тем сильнее игрок: "
               "1 кю — ступень перед первым даном."),
        ("Лестница (гэта)", "Приём погони: чередование атари загоняет группу "
                            "по диагонали к краю доски, где её не спасти."),
        ("Нигири", "Жеребьёвка цветов: один прячет в горсти камни, второй "
                   "называет чёт или нечет; угадавший выбирает цвет."),
        ("Пас", "Отказ от хода. Два паса подряд завершают партию "
                "и начинают подсчёт очков."),
        ("Сентэ", "Инициатива — ход, на который соперник вынужден отвечать. "
                  "Играть в сентэ — навязывать план, не теряя очереди."),
        ("Суперко", "Запрет повторять позиции из истории партии. В тренажёре "
                    "действует позиционное суперко: любое повторение "
                    "расстановки запрещено."),
        ("Сэки", "«Взаимная жизнь»: сплетённые группы без двух глаз, которые "
                 "невыгодно атаковать. Пустые пункты в сэки ничьи."),
        ("Территория", "Пустые пункты, огороженные камнями одного цвета. "
                       "По правилам площади счёт складывается из камней "
                       "на доске и территории."),
        ("Хандикап", "Фора слабейшему: чёрные заранее ставят несколько камней "
                     "на хоси, и первый ход делает белый."),
        ("Хоси", "«Звёздные точки» — отмеченные пересечения доски. На доске "
                 "19×19 их девять, малые доски размечены скромнее."),
    ],
    "en": [
        ("Atari", "Check in Go: a stone or group has one liberty left "
                  "and can be captured on the next move."),
        ("Byo-yomi", "Overtime after the main time: several short periods "
                     "(e.g. 3×30 seconds), each covering a single move."),
        ("Capture", "Removing an enemy group with no liberties left from "
                    "the board. The player who plays the last stone takes "
                    "the prisoners."),
        ("Dame", "Neutral empty points between the players' territories. "
                 "They score for neither side."),
        ("Dan", "A master rank above kyu. The more dans, the stronger "
                "the player: 1 dan is stronger than 1 kyu."),
        ("Eye", "An empty point fully surrounded by one group's stones. "
                "A group with two eyes is alive — it can never be filled in."),
        ("Group", "Stones of one color connected along the sides of the "
                  "grid. A group shares its liberties and is captured as "
                  "a whole."),
        ("Handicap", "A head start for the weaker player: Black pre-places "
                     "several stones on the hoshi points, and White moves "
                     "first."),
        ("Hoshi", "The marked 'star points' on the board. A 19×19 board has "
                  "nine of them; smaller boards have fewer."),
        ("Ko", "A repeating position: an immediate recapture would undo "
               "the previous move. The ko rule forbids it — play elsewhere "
               "first."),
        ("Komi", "Points given to White to compensate for moving second. "
                 "The trainer uses a komi of 6.5."),
        ("Kyu", "An apprentice rank. The smaller the number, the stronger "
                "the player: 1 kyu is one step below 1 dan."),
        ("Ladder (geta)", "A chasing technique: a series of ataris drives "
                          "a group diagonally to the board edge, where it "
                          "cannot escape."),
        ("Life and death", "The question of whether a group can make two "
                           "eyes and live. A dead group stays on the board "
                           "but counts as captured."),
        ("Nigiri", "The guessing ritual for colors: one player hides stones "
                   "in a fist, the other calls odd or even and picks "
                   "a color if right."),
        ("Pass", "Declining to move. Two passes in a row end the game "
                 "and start the scoring."),
        ("Seki", "'Mutual life': intertwined groups without two eyes that "
                 "neither side can profitably attack. Empty points in seki "
                 "belong to no one."),
        ("Sente", "The initiative — a move the opponent is forced to answer. "
                  "Playing sente means dictating the plan without losing "
                  "the turn."),
        ("Superko", "A ban on repeating any earlier position. The trainer "
                    "uses positional superko: recreating any past board "
                    "position is illegal."),
        ("Territory", "Empty points fenced in by one color's stones. Under "
                      "area scoring the result is stones on the board plus "
                      "territory."),
    ],
}


def terms(lang: str) -> list[tuple[str, str]]:
    """Пары (термин, определение) по алфавиту; неизвестный язык — русский."""
    entries = GLOSSARY.get(lang, GLOSSARY["ru"])
    return sorted(entries, key=lambda entry: entry[0].casefold())
