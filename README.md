# analytics-wiki-starter

Стартовый репозиторий продуктового аналитика в формате **OpenWiki** (к Лекции 2 курса «AI в работе продуктового аналитика»).

Внутри только чистая структура, правила агента (`AGENTS.md` / `CLAUDE.md` / `.cursor/rules/`), линтер вики (`scripts/wiki_check.py`), защитный скрипт (`scripts/guard.py`) и git-хуки (`.githooks/`). Никакого чужого контекста внутри нет — вы клонируете его, отвязываете от стартера, публикуете в свой **Private** репозиторий на GitHub и наполняете своими документами (или учебным пакетом «Вкусомат»).

## Быстрый старт (3 минуты)

1. Склонируйте стартовый репозиторий к себе на компьютер в папку `my-analytics-hq`:
   ```bash
   git clone https://github.com/zalisher/analytics-wiki-starter.git my-analytics-hq
   cd my-analytics-hq
   ```
2. Отвяжите папку от стартового репозитория (удалите старую историю `.git`), чтобы начать свой чистый репозиторий:
   - **macOS / Linux:** `rm -rf .git`
   - **Windows (PowerShell):** `Remove-Item -Recurse -Force .git`
3. Откройте папку `my-analytics-hq` в Cursor (**File → Open Folder**) → панель **Source Control** (`Cmd+Shift+G` / `Ctrl+Shift+G`):
   - Нажмите **Initialize Repository**
   - Нажмите `+` (**Stage All Changes**) → напишите `init analytics repo` → **Commit**
   - Нажмите **Publish Branch** → выберите **Publish to GitHub private repository**
4. Включите локальный git-хук `pre-commit` (проверка секретов и линтер вики перед каждым коммитом):
   ```bash
   chmod +x .githooks/pre-commit
   git config core.hooksPath .githooks
   python3 scripts/wiki_check.py --check
   ```
5. Дальше идите по шагам ДЗ 2: заполните `INSTRUCTIONS.md` (бриф и приоритеты), пропишите свой стиль в `AGENTS.md`, установите `scripts/guard.py` в домашнюю папку (`~/.cursor/hooks/guard.py` + `chmod 500`) и загрузите документы в `sources/`.

## Структура

```text
├── AGENTS.md                 # главные правила агента + ваш Tone of Voice
├── CLAUDE.md                 # ссылка @AGENTS.md для Claude Code
├── INSTRUCTIONS.md           # бриф владельца (пишет только человек)
├── quickstart.md             # точка входа и карта маршрутов для агента
├── index.md                  # автогенерируемое оглавление (не править руками)
├── log.md                    # журнал операций над вики
├── glossary.md               # словарь терминов и аббревиатур
├── sources/                  # сырые выгрузки (read-only для агента)
├── tracker/                  # задачи (tasks.md), вопросы (questions.md), archive/
├── context/                  # стратегия, OKR, приоритеты, стейкхолдеры
├── metrics/                  # дерево метрик (.md) и контракты (.yaml) + локальный AGENTS.md
├── data/                     # таблицы и витрины DWH, известные ловушки
├── queries/                  # проверенный SQL (golden SQL)
├── experiments/              # A/B-тесты и эксперименты
├── decisions/                # принятые решения и причины
├── studies/                  # ad-hoc исследования
├── scripts/
│   ├── wiki_check.py         # линтер OpenWiki + генерация index.md
│   └── guard.py              # заготовка защитного хука (переносится в ~/.cursor/hooks/)
├── .cursor/rules/tracker.mdc # правило трекера для Cursor
└── .githooks/
    ├── pre-commit            # сканер секретов + wiki_check.py --check
    └── pre-push.example      # шаблон запрета прямого push в main (для командных репо)
```
