"""Минимальная работа с SGF (Smart Game Format): сохранение и загрузка.

Поддерживаются одноигровые файлы без варииаций — именно такие
программа пишет сама; чужие простые файлы тоже открываются.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .engine.core import BLACK, WHITE, Point
from .engine.game import Game

# В SGF буква 'i' пропускается
LETTERS = "abcdefghjklmnopqrstuvwxyz"


def to_sgf(point: Point | None) -> str:
    if point is None:
        return ""
    return LETTERS[point.col] + LETTERS[point.row]


def from_sgf(coord: str) -> Point | None:
    if not coord:
        return None
    return Point(row=LETTERS.index(coord[1]), col=LETTERS.index(coord[0]))


def _esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace("]", "\\]")


def save(
    game: Game,
    path: str | Path,
    black_name: str = "Black",
    white_name: str = "White",
    result: str | None = None,
) -> None:
    parts = [
        "(;FF[4]GM[1]",
        f"SZ[{game.size}]",
        f"KM[{game.komi:g}]",
        f"DT[{date.today():%Y-%m-%d}]",
        f"PB[{_esc(black_name)}]PW[{_esc(white_name)}]",
    ]
    final = result if result is not None else game.result
    if final:
        parts.append(f"RE[{final}]")
    for rec in game.records:
        color = "B" if rec.color == BLACK else "W"
        parts.append(f";{color}[{to_sgf(rec.point)}]")
    parts.append(")")
    Path(path).write_text("".join(parts), encoding="utf-8")


@dataclass
class SgfGame:
    game: Game
    black_name: str = ""
    white_name: str = ""
    result: str | None = None


def _tokenize(text: str):
    """Выдать ('node', None) на каждый ';' и ('prop', (имя, [значения]))."""
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
        elif ch == ";":
            yield ("node", None)
            i += 1
        elif ch == "(":
            depth = 1
            i += 1
            while i < n and depth:
                if text[i] == "(":
                    depth += 1
                elif text[i] == ")":
                    depth -= 1
                i += 1
        elif ch.isalpha():
            j = i
            while j < n and text[j].isalpha():
                j += 1
            name = text[i:j]
            values: list[str] = []
            while j < n and text[j] == "[":
                j += 1
                buf: list[str] = []
                while j < n and text[j] != "]":
                    if text[j] == "\\" and j + 1 < n:
                        j += 1
                    buf.append(text[j])
                    j += 1
                j += 1  # пропуск ']'
                values.append("".join(buf))
            yield ("prop", (name, values))
            i = j
        else:
            i += 1


def _first_tree(text: str) -> str:
    """Выделить первое игровое дерево, отбросив внешние скобки."""
    text = text.strip()
    if not text.startswith("("):
        return text
    depth = 0
    for i, ch in enumerate(text):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[1:i]
    return text[1:]


def load(path: str | Path) -> SgfGame:
    text = _first_tree(Path(path).read_text(encoding="utf-8"))
    nodes: list[dict[str, list[str]]] = []
    current: dict[str, list[str]] | None = None
    for kind, payload in _tokenize(text):
        if kind == "node":
            current = {}
            nodes.append(current)
        elif current is not None:
            name, values = payload
            current.setdefault(name, []).extend(values)
    if not nodes:
        raise ValueError("пустой или битый SGF-файл")

    root = nodes[0]
    size = int(root.get("SZ", ["19"])[0] or 19)
    komi = float(root.get("KM", ["6.5"])[0] or 0)
    game = Game(size=size, komi=komi)
    game.apply_setup(
        [p for p in (from_sgf(c) for c in root.get("AB", [])) if p],
        [p for p in (from_sgf(c) for c in root.get("AW", [])) if p],
    )
    for node in nodes[1:]:
        if "B" in node:
            game.play(from_sgf(node["B"][0]))
        elif "W" in node:
            game.play(from_sgf(node["W"][0]))
    return SgfGame(
        game=game,
        black_name="".join(root.get("PB", [])),
        white_name="".join(root.get("PW", [])),
        result="".join(root.get("RE", [])) or None,
    )
