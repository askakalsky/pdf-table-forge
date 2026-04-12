# pdf-table-forge

Повний пайплайн для витягування та нормалізації таблиць провайдерів HMO з PDF-файлів.

```
PDF → MinerU OCR → Gemini multimodal → перевірка людиною → нормалізований Markdown
```

## Етапи пайплайну

| # | Скрипт | Що робить |
|---|--------|-----------|
| 1 | `pipeline.py` | Завантажує PDF з Google Drive, запускає MinerU OCR, витягує зображення таблиць, конвертує кожне через Gemini у Markdown, зливає посторінкові фрагменти в `*_merged.md` |
| 2 | `unify.py` | Надсилає всі зображення таблиць до Gemini одним мультимодальним запитом → єдиний `output/_unified/*.md` |
| 3 | `ui/` | Веб-інтерфейс **для всіх 4 етапів**: fuzzy-кластеризація назв провайдерів, людина підтверджує/об'єднує/розділяє → `name_map.json` |
| 4 | `normalize.py` | Застосовує `name_map.json` до уніфікованих таблиць → `*_normalized.md` |

Кожен етап можна запускати повторно незалежно. Етапи 1 і 2 визначають завершену роботу і пропускають її.

---

## Рекомендовано: Pipeline Orchestrator UI

Підпроект `ui/` — це повний оркестратор пайплайну. Усі 4 етапи запускаються з одного веб-інтерфейсу з живими логами.

```bat
ui\start.bat
```

Відкриває `http://localhost:5173`. Бічна панель показує статус кожного етапу в реальному часі.

---

## Ручний запуск через CLI

### Вимоги

- Python 3.11+ (використовуйте `mineru_env/Scripts/python` — venv для MinerU)
- [MinerU](https://github.com/opendatalab/MinerU) (`setup_mineru.bat`)
- Ключ(і) Gemini API
- Облікові дані Google Drive API (`credentials.json` + `token.json`)

### Перше налаштування

```bat
:: 1. Налаштувати MinerU venv
setup_mineru.bat

:: 2. Встановити залежності пайплайну у venv
mineru_env\Scripts\pip install -r requirements.txt

:: 3. Налаштувати середовище
copy .env.example .env
```

**.env**
```
GEMINI_API_KEY=ключ1,ключ2,ключ3
GOOGLE_DRIVE_API_KEY=AIza...
GDRIVE_FOLDER_URL=https://drive.google.com/drive/folders/...
```

### Етап 1 — Витягування

```bash
# Повний запуск (завантаження → OCR → витягування → конвертація → злиття)
mineru_env/Scripts/python pipeline.py

# Пропустити завантаження з Google Drive
mineru_env/Scripts/python pipeline.py --skip-download

# Тільки один документ
mineru_env/Scripts/python pipeline.py --doc "Назва документа"

# Відновити з певного кроку
mineru_env/Scripts/python pipeline.py --from extract
```

### Етап 2 — Уніфікація

```bash
# One-shot прохід Gemini по всіх зображеннях таблиць
mineru_env/Scripts/python unify.py

# З другим проходом перевірки
mineru_env/Scripts/python unify.py --review-pass

# Власна назва вихідного файлу
mineru_env/Scripts/python unify.py --out run2.md
```

### Етап 3 — Перевірка

Рекомендується через [Pipeline Orchestrator UI](#рекомендовано-pipeline-orchestrator-ui) — він покриває всі 4 етапи.

Якщо потрібен лише бекенд без фронтенду:
```bash
cd ui/backend
pip install -r requirements.txt
python main.py          # API на http://localhost:8766
```

Після підтвердження всіх кластерів — виклик `POST /api/export` або кнопка «Експорт JSON» у UI → `output/_unified/name_map.json`.

### Етап 4 — Нормалізація

```bash
# Застосувати name_map.json до уніфікованих таблиць
mineru_env/Scripts/python normalize.py --apply output/_unified/run2.md

# Сухий запуск: переглянути зміни без запису
mineru_env/Scripts/python normalize.py --dry-run output/_unified/run2.md

# Генерація map через LLM (замість UI)
mineru_env/Scripts/python normalize.py output/_unified/run2.md
```

---

## Структура директорій

```
pdf-table-forge/
├── anyocr/                        # бібліотека OCR
│   ├── gemini.py                  # клієнт Gemini з ротацією ключів
│   ├── gdrive.py                  # завантаження з Google Drive
│   ├── extract.py                 # MinerU output → зображення таблиць
│   ├── convert.py                 # зображення таблиці → Markdown (посторінково)
│   └── merge.py                   # злиття посторінкових фрагментів
│
├── pipeline.py                    # оркестратор Етапу 1
├── unify.py                       # Етап 2: one-shot уніфікація через Gemini
├── normalize.py                   # Етап 4: застосування name_map.json
│
├── ui/                            # Етап 3 + веб-оркестратор пайплайну
│   ├── start.bat                  # запуск всього
│   ├── backend/
│   │   ├── main.py                # FastAPI сервер (порт 8766)
│   │   ├── clustering.py          # fuzzy union-find кластеризація
│   │   └── runner.py              # менеджер підпроцесів + SSE потік логів
│   └── frontend/                  # React + Vite (порт 5173)
│       └── src/
│           ├── App.tsx            # layout shell з 4-етапною навігацією
│           ├── components/        # StageNav, Stage1–4 panels, LogViewer, ...
│           └── hooks/             # useApi, usePipelineApi, useLogStream
│
├── input/
│   └── {назва_документа}/         # PDF-файли одного документа
├── output/
│   ├── {назва_документа}/auto/tables/  # результати OCR
│   │   ├── *_page*_table*.jpg
│   │   ├── *_page*_table*.md
│   │   └── *_merged.md
│   └── _unified/                  # результати Етапів 2–4
│       ├── *.md                   # уніфіковані таблиці
│       ├── *_normalized.md        # фінальний результат
│       ├── name_map.json          # raw_name → canonical_name
│       └── validator_progress.json
│
├── mineru_env/                    # MinerU Python venv
├── requirements.txt
├── .env.example
└── setup_mineru.bat
```

---

## Розумне відновлення (Етап 1)

| Стан файлової системи | Наступний крок |
|---|---|
| `*_merged.md` існує | готово — пропустити |
| `*.md` є, merged немає | злиття |
| `*.jpg` є, `.md` немає | конвертація → злиття |
| `*_middle.json` є, `tables/` немає | витягування → конвертація → злиття |
| PDF в `input/`, виводу немає | OCR → всі кроки |

---

## Ротація ключів Gemini

```
GEMINI_API_KEY=ключ1,ключ2,ключ3
```

При перевищенні квоти (429) клієнт автоматично перемикається на наступний ключ.

## Логи

`pipeline.py` пише у stdout та `pipeline.log` (ротаційний, 5 МБ × 3 файли).  
UI транслює живі логи з будь-якого запущеного підпроцесу через SSE.
