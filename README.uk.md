# AnyOCR

Пайплайн для витягування таблиць з PDF: Google Drive → MinerU OCR → Gemini AI → Markdown.

## Що робить

1. **Завантаження** — отримує PDF-файли зі спільної папки Google Drive
2. **OCR** — запускає MinerU для розпізнавання структури документа та зображень таблиць
3. **Витягування** — копіює зображення таблиць у іменовану папку для кожного документа
4. **Конвертація** — надсилає кожне зображення таблиці до Gemini і отримує Markdown-таблицю
5. **Злиття** — об'єднує всі посторінкові фрагменти в одну уніфіковану Markdown-таблицю

Кожен крок ідемпотентний. Повторний запуск пайплайну продовжується з того місця, де він зупинився.

## Вимоги

- Python 3.11+, встановлений в `mineru_env/`
- [MinerU](https://github.com/opendatalab/MinerU) (налаштовується через `setup_mineru_windows.bat`)
- Ключ Google Drive API
- Ключ(і) Gemini API

## Налаштування

```bash
# 1. Налаштувати MinerU (лише перший раз)
setup_mineru_windows.bat

# 2. Встановити залежності пайплайну
mineru_env/Scripts/pip install -r requirements.txt

# 3. Створити .env з прикладу
copy .env.example .env
# потім заповнити ключі
```

**.env**
```
GEMINI_API_KEY=ключ1,ключ2,ключ3
GOOGLE_DRIVE_API_KEY=AIza...
GDRIVE_FOLDER_URL=https://drive.google.com/drive/folders/...
```

## Використання

```bash
# Повний пайплайн (завантаження → OCR → витягування → конвертація → злиття)
mineru_env/Scripts/python pipeline.py

# Відновити з певного кроку (OCR вже виконано)
mineru_env/Scripts/python pipeline.py --from extract

# Обробити один документ
mineru_env/Scripts/python pipeline.py --doc "Назва мого документа"

# Пропустити завантаження з Google Drive
mineru_env/Scripts/python pipeline.py --skip-download

# Запуск окремих кроків
mineru_env/Scripts/python -m anyocr.download_gdrive
mineru_env/Scripts/python -m anyocr.extract_tables
mineru_env/Scripts/python -m anyocr.tables_to_md
mineru_env/Scripts/python -m anyocr.merge_tables
```

## Структура директорій

```
AnyOCR/
├── anyocr/                  # пакет пайплайну
│   ├── gemini.py            # спільний клієнт Gemini (ротація ключів)
│   ├── download_gdrive.py   # крок 1: завантаження з Drive
│   ├── extract_tables.py    # крок 3: витягування зображень таблиць
│   ├── tables_to_md.py      # крок 4: зображення → Markdown
│   └── merge_tables.py      # крок 5: злиття фрагментів
├── input/
│   └── {назва_документа}/   # окрема підпапка для кожного PDF
├── output/
│   └── {назва_документа}/auto/
│       ├── images/          # всі зображення MinerU
│       └── tables/
│           ├── *_page*_table*.jpg
│           ├── *_page*_table*.md
│           └── *_merged.md  ← фінальний результат
├── pipeline.py              # точка входу
├── requirements.txt
└── .env.example
```

## Розумне відновлення

Пайплайн перевіряє стан виводу для кожного документа і пропускає завершені кроки:

| Стан | Наступний крок |
|---|---|
| `_merged.md` існує | готово — пропустити |
| `*.md` є, merged немає | злиття |
| `*.jpg` є, `.md` немає | конвертація → злиття |
| `*_middle.json` є, `tables/` немає | витягування → конвертація → злиття |
| PDF в `input/`, виводу немає | OCR → витягування → конвертація → злиття |

## Ротація ключів Gemini

Вкажіть кілька API-ключів через кому. При перевищенні квоти (429) або помилці API пайплайн автоматично перемикається на наступний ключ.

```
GEMINI_API_KEY=ключ1,ключ2,ключ3
```

## Логи

Прогрес записується як у stdout, так і у файл `pipeline.log` (ротаційний, макс. 5 МБ × 3 файли).
