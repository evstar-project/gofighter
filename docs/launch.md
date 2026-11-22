# Запуск gofighter на Windows и Linux

Нужен Python **3.10 или новее** (проверка: `python --version`).
Дальше — общая часть и нюансы для каждой системы.

## Общая схема (один раз)

```bash
# 1. виртуальное окружение
python3 -m venv .venv          # Windows: py -m venv .venv

# 2. активация окружения
source .venv/bin/activate      # Linux (bash/zsh)
                               # Linux (fish): source .venv/bin/activate.fish
                               # Windows (cmd): .venv\Scripts\activate
                               # Windows (PowerShell): .venv\Scripts\Activate.ps1

# 3. установка игры
pip install -e ".[net,dev]"    # [net] — сетевая игра (aiortc), [dev] — pytest
                               # обязательны кавычки вокруг ".[net,dev]"
```

## Запуск

```bash
python -m gofighter
```

Откроется окно 1252×720 с меню: режим («С роботом» / «Два игрока» / «По сети»),
размер доски 9/13/19, сложность, таймер → «Игра». Рядом кнопка «Загрузить»
открывает панель сохранённых партий из папки `saves/` — клик по строке
продолжает партию с того же места (за одним ПК). Выход — иконка питания
в правом верхнем углу.

Проверка без окна: `pytest` (44 теста).

---

## Windows

1. Ставь Python с [python.org](https://www.python.org/downloads/) — при установке
   отметь галочку **«Add python.exe to PATH»**. Если `python` не находится —
   используй лаунчер `py` (команды вида `py -m venv .venv`, `py -m gofighter`).
2. **PowerShell не даёт активировать** (`Activate.ps1 не может быть загружен,
   выполнение сценариев запрещено`) — разреши скрипты для текущего пользователя:

   ```powershell
   Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
   ```

   (или используй cmd / Git Bash, либо запускай без активации:
   `.venv\Scripts\python -m gofighter`)
3. **Сетевая игра:** aiortc ставится из готовых колёс; на очень новых версиях
   Python (3.14+) колёс может не быть и pip попытается собрать пакет —
   тогда проще поставить Python 3.12–3.13, либо пропустить сеть:
   `pip install -e .` (без `[net]`).
4. При первом P2P-подключении брандмауэр Windows спросит про Python —
   разреши **частные сети** (нужен UDP для ICE).

## Linux

1. Системные зависимости (чтобы собрались pygame/aiortc):

   ```bash
   # Debian / Ubuntu
   sudo apt install python3-venv python3-dev libsdl2-dev libportmidi-dev \
                    libavformat-dev libavcodec-dev libavdevice-dev libavutil-dev

   # Fedora
   sudo dnf install python3-devel SDL2-devel portmidi-devel ffmpeg-devel

   # Arch
   sudo pacman -S python python-sdl2 portmidi ffmpeg
   ```

2. Оболочка **fish**: `source .venv/bin/activate` не сработает — бери
   `source .venv/bin/activate.fish` или запускай без активации:
   `.venv/bin/python -m gofighter`.
3. `error: externally-managed-environment` — забыл venv или не активировал его.

## Типичные проблемы (обе системы)

| Симптом | Причина / решение |
|---|---|
| `No module named 'gofighter'` | не активирован venv или не выполнен `pip install -e .` |
| `no video device` из SSH/TTY | нет графического сервера; для отладки: `SDL_VIDEODRIVER=dummy python -m gofighter` |
| Ctrl+C / Ctrl+V не работает в сетевом режиме | буфер обмена не всегда доступен (Wayland/SSH); код можно выделять мышкой |
| P2P не соединяется | UDP режет файрвол; если NAT у обоих «симметричный» — нужен TURN (см. README) |
| `pip install aiortc` падает со сборкой | не хватает dev-пакетов ffmpeg/SDL (см. шаги выше) |

## Обновление после правок кода

```bash
git pull                     # если репозиторий под git
pip install -e ".[net,dev]"  # пересобрать (достаточно одного раза, editable-установка подхватывает код сама)
```
