"""Тесты i18n: паритет ключей, подстановка, заглушки."""

from gofighter.ui.i18n import STRINGS, tr


def test_both_languages_have_same_keys():
    assert set(STRINGS["en"]) == set(STRINGS["ru"])


def test_unknown_lang_and_key_fall_back():
    assert tr("fr", "play") == "Игра"  # неизвестный язык — русский
    assert tr("ru", "nope") == "nope"  # неизвестный ключ — сам ключ


def test_format_placeholder():
    assert tr("en", "moves", n=5) == "5 moves"
    assert tr("ru", "timer.minutes", n=10) == "10 мин"


def test_glossary_alphabetical_and_bilingual():
    from gofighter.ui.glossary import terms

    ru, en = terms("ru"), terms("en")
    assert len(ru) == len(en) >= 15  # паритет языков
    for entries in (ru, en):
        names = [term for term, _ in entries]
        assert names == sorted(names, key=str.casefold)  # алфавитный порядок
        assert all(text.strip() for _, text in entries)
    assert terms("fr") == ru  # неизвестный язык — русский
