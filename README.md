# Telegram-бот с ChatGPT

Учебный проект на Python, `aiogram` и OpenAI API.

## Что умеет бот

- `/random` — показывает случайный факт;
- `/gpt` — отвечает на вопросы и запоминает диалог;
- `/talk` — ведёт ролевой диалог с выбранной личностью;
- `/quiz` — проводит квиз и считает правильные ответы;
- `/translate` — переводит текст на выбранный язык;
- `/voice` — распознаёт голосовое сообщение и присылает аудиоответ.

Все режимы также доступны через кнопки в команде `/start`.

## Запуск

Нужен Python 3.11 или новее.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python main.py
```

В `.env` нужно указать токен Telegram-бота и ключ OpenAI:

```dotenv
TELEGRAM_BOT_TOKEN=токен_от_BotFather
OPENAI_API_KEY=ключ_OpenAI
OPENAI_MODEL=gpt-5.4-mini
MAX_HISTORY=10
```

Файл `.env` добавлен в `.gitignore`, поэтому ключи не попадут в репозиторий.

## Структура

- `main.py` — запуск бота;
- `handlers.py` — команды и сценарии;
- `llm.py` — работа с текстом и аудио через OpenAI;
- `utils.py` — меню, файлы и логирование;
- `persons.json` — данные персонажей;
- `prompt`, `text`, `imag` — тексты, промпты и изображение.
