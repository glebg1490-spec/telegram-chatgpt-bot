import logging
import re
import tempfile
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, FSInputFile, Message

from llm import LLM, LLMError
from utils import (
    BASE_DIR,
    finish_menu,
    keyboard,
    load_persons,
    load_text,
    main_menu,
    telegram_html,
)

router = Router()
logger = logging.getLogger("telegram_bot")
BANNER = BASE_DIR / "imag" / "bot-banner.png"


class GptState(StatesGroup):
    model = State()
    chat = State()


class TalkState(StatesGroup):
    person = State()
    chat = State()


class QuizState(StatesGroup):
    topic = State()
    answer = State()


class TranslateState(StatesGroup):
    language = State()
    custom_language = State()
    text = State()


class VoiceState(StatesGroup):
    listening = State()


async def send_banner(message: Message, caption: str) -> None:
    if BANNER.exists():
        await message.answer_photo(FSInputFile(BANNER), caption=caption)
    else:
        await message.answer(caption)


async def wait_message(message: Message) -> Message:
    return await message.answer("Подождите, готовлю ответ...")


async def answer_formatted(message: Message, text: str, **kwargs) -> Message:
    return await message.answer(
        telegram_html(text), parse_mode=ParseMode.HTML, **kwargs
    )


async def safe_chat(
    message: Message,
    llm: LLM,
    history: list[dict[str, str]],
    prompt: str | None = None,
    model: str | None = None,
) -> str | None:
    waiting = await wait_message(message)
    try:
        answer = await llm.chat(history, prompt, model)
    except LLMError as error:
        await waiting.edit_text(str(error))
        logger.warning("Ошибка запроса: %s", error)
        return None
    await waiting.delete()
    return answer


async def show_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    name = message.from_user.first_name if message.from_user else "друг"
    await message.answer(f"Привет, {name}! Выбери режим:", reply_markup=main_menu())


@router.message(CommandStart())
async def start_command(message: Message, state: FSMContext) -> None:
    await show_start(message, state)


@router.callback_query(F.data == "menu:start")
async def start_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await show_start(callback.message, state)


async def send_random(message: Message, state: FSMContext, llm: LLM) -> None:
    await state.clear()
    history = [{"role": "user", "content": "Расскажи случайный факт"}]
    answer = await safe_chat(message, llm, history, load_text("prompt", "random"))
    if answer:
        await answer_formatted(
            message, answer, reply_markup=finish_menu("random", "Хочу ещё факт")
        )


@router.message(Command("random"))
async def random_command(message: Message, state: FSMContext, llm: LLM) -> None:
    await send_banner(message, "Случайный факт")
    await send_random(message, state, llm)


@router.callback_query(F.data.in_({"menu:random", "random:again"}))
async def random_callback(callback: CallbackQuery, state: FSMContext, llm: LLM) -> None:
    await callback.answer()
    await send_random(callback.message, state, llm)


async def show_models(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(GptState.model)
    await message.answer(
        "Выбери модель:",
        reply_markup=keyboard(
            [
                [("GPT-5.4 mini", "model:gpt-5.4-mini")],
                [("GPT-5.4 nano", "model:gpt-5.4-nano")],
                [("Закончить", "menu:start")],
            ]
        ),
    )


@router.message(Command("gpt"))
async def gpt_command(message: Message, state: FSMContext) -> None:
    await send_banner(message, "Обычный диалог с ChatGPT")
    await show_models(message, state)


@router.callback_query(F.data == "menu:gpt")
async def gpt_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await show_models(callback.message, state)


@router.callback_query(GptState.model, F.data.startswith("model:"))
async def choose_model(callback: CallbackQuery, state: FSMContext) -> None:
    model = callback.data.split(":", 1)[1]
    await state.update_data(model=model, history=[])
    await state.set_state(GptState.chat)
    await callback.message.edit_text("Модель выбрана. Напиши свой вопрос.")
    await callback.answer()


@router.message(GptState.chat, F.text)
async def gpt_chat(message: Message, state: FSMContext, llm: LLM) -> None:
    data = await state.get_data()
    history = data.get("history", [])
    history.append({"role": "user", "content": message.text})
    answer = await safe_chat(message, llm, history, model=data.get("model"))
    if answer:
        history.append({"role": "assistant", "content": answer})
        await state.update_data(history=history)
        await answer_formatted(message, answer, reply_markup=finish_menu("gpt"))


async def show_persons(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(TalkState.person)
    persons = load_persons()
    rows = [[(person["name"], f"person:{key}")] for key, person in persons.items()]
    rows.append([("Закончить", "menu:start")])
    await message.answer("С кем хочешь поговорить?", reply_markup=keyboard(rows))


@router.message(Command("talk"))
async def talk_command(message: Message, state: FSMContext) -> None:
    await send_banner(message, "Диалог с известной личностью")
    await show_persons(message, state)


@router.callback_query(F.data == "menu:talk")
async def talk_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await show_persons(callback.message, state)


@router.callback_query(TalkState.person, F.data.startswith("person:"))
async def choose_person(callback: CallbackQuery, state: FSMContext) -> None:
    key = callback.data.split(":", 1)[1]
    person = load_persons().get(key)
    if not person:
        await callback.answer("Персонаж не найден", show_alert=True)
        return
    await state.update_data(person=person, history=[])
    await state.set_state(TalkState.chat)
    photo = BASE_DIR / person.get("photo", "")
    await callback.message.answer_photo(
        FSInputFile(photo if photo.exists() else BANNER),
        caption=telegram_html(
            f"**{person['name']}**\n\n{person['description']}\n\nМожно начинать разговор."
        ),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.message(TalkState.chat, F.text)
async def talk_chat(message: Message, state: FSMContext, llm: LLM) -> None:
    data = await state.get_data()
    person = data["person"]
    history = data.get("history", [])
    history.append({"role": "user", "content": message.text})
    answer = await safe_chat(message, llm, history, person["prompt"])
    if answer:
        history.append({"role": "assistant", "content": answer})
        await state.update_data(history=history)
        await answer_formatted(message, answer, reply_markup=finish_menu("talk"))


TOPICS = {
    "sport": "Спорт",
    "geography": "География",
    "history": "История",
    "science": "Наука",
}


async def show_quiz_topics(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(QuizState.topic)
    rows = [[(title, f"topic:{key}")] for key, title in TOPICS.items()]
    rows.append([("Закончить", "menu:start")])
    await message.answer(load_text("text", "quiz"), reply_markup=keyboard(rows))


@router.message(Command("quiz"))
async def quiz_command(message: Message, state: FSMContext) -> None:
    await send_banner(message, "Квиз")
    await show_quiz_topics(message, state)


@router.callback_query(F.data.in_({"menu:quiz", "quiz:topics"}))
async def quiz_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await show_quiz_topics(callback.message, state)


async def ask_quiz_question(message: Message, state: FSMContext, llm: LLM) -> None:
    data = await state.get_data()
    topic = data["topic"]
    history = data.get("history", [])
    history.append({"role": "user", "content": f"Задай один новый вопрос по теме {topic}. Не пиши ответ."})
    prompt = "Ты ведущий квиза. Задавай один короткий вопрос по выбранной теме без ответа и без вариантов."
    answer = await safe_chat(message, llm, history, prompt)
    if answer:
        history.append({"role": "assistant", "content": answer})
        await state.update_data(history=history)
        await state.set_state(QuizState.answer)
        await message.answer(answer)


@router.callback_query(QuizState.topic, F.data.startswith("topic:"))
async def choose_quiz_topic(callback: CallbackQuery, state: FSMContext, llm: LLM) -> None:
    topic = TOPICS[callback.data.split(":", 1)[1]]
    await state.update_data(topic=topic, score=0, total=0, history=[])
    await callback.answer()
    await ask_quiz_question(callback.message, state, llm)


@router.message(QuizState.answer, F.text)
async def check_quiz_answer(message: Message, state: FSMContext, llm: LLM) -> None:
    data = await state.get_data()
    history = data.get("history", [])
    history.append({"role": "user", "content": message.text})
    answer = await safe_chat(message, llm, history, load_text("prompt", "quiz"))
    if not answer:
        return
    correct = bool(re.search(r"SCORE\s*:\s*1", answer, re.IGNORECASE))
    answer = re.sub(r"\s*SCORE\s*:\s*[01]\s*$", "", answer, flags=re.IGNORECASE)
    total = data.get("total", 0) + 1
    score = data.get("score", 0) + int(correct)
    history.append({"role": "assistant", "content": answer})
    await state.update_data(history=history, total=total, score=score)
    await answer_formatted(
        message,
        f"{answer}\n\nСчёт: {score}/{total}",
        reply_markup=keyboard(
            [
                [("Ещё вопрос", "quiz:again")],
                [("Сменить тему", "quiz:topics")],
                [("Закончить", "menu:start")],
            ]
        ),
    )


@router.callback_query(QuizState.answer, F.data == "quiz:again")
async def next_quiz_question(callback: CallbackQuery, state: FSMContext, llm: LLM) -> None:
    await callback.answer()
    await ask_quiz_question(callback.message, state, llm)


LANGUAGES = {"en": "английский", "de": "немецкий", "es": "испанский", "fr": "французский"}


async def show_languages(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(TranslateState.language)
    rows = [[(language.title(), f"lang:{code}")] for code, language in LANGUAGES.items()]
    rows.extend([[("Другой язык", "lang:custom")], [("Закончить", "menu:start")]])
    await message.answer("Выбери язык перевода:", reply_markup=keyboard(rows))


@router.message(Command("translate"))
async def translate_command(message: Message, state: FSMContext) -> None:
    await send_banner(message, "Переводчик")
    await show_languages(message, state)


@router.callback_query(F.data.in_({"menu:translate", "translate:language"}))
async def translate_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await show_languages(callback.message, state)


@router.callback_query(TranslateState.language, F.data.startswith("lang:"))
async def choose_language(callback: CallbackQuery, state: FSMContext) -> None:
    code = callback.data.split(":", 1)[1]
    await callback.answer()
    if code == "custom":
        await state.set_state(TranslateState.custom_language)
        await callback.message.answer("Напиши название языка.")
        return
    await state.update_data(language=LANGUAGES[code])
    await state.set_state(TranslateState.text)
    await callback.message.answer("Отправь текст для перевода.")


@router.message(TranslateState.custom_language, F.text)
async def custom_language(message: Message, state: FSMContext) -> None:
    await state.update_data(language=message.text.strip())
    await state.set_state(TranslateState.text)
    await message.answer("Теперь отправь текст для перевода.")


@router.message(TranslateState.text, F.text)
async def translate_text(message: Message, state: FSMContext, llm: LLM) -> None:
    language = (await state.get_data())["language"]
    prompt = f"Переведи текст на {language}. Верни только перевод, без пояснений."
    answer = await safe_chat(message, llm, [{"role": "user", "content": message.text}], prompt)
    if answer:
        await answer_formatted(
            message,
            answer,
            reply_markup=keyboard(
                [[("Сменить язык", "translate:language")], [("Закончить", "menu:start")]]
            ),
        )


async def start_voice(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(VoiceState.listening)
    await message.answer("Отправь голосовое сообщение. Я распознаю его и отвечу аудиофайлом.")


@router.message(Command("voice"))
async def voice_command(message: Message, state: FSMContext) -> None:
    await send_banner(message, "Голосовой чат")
    await start_voice(message, state)


@router.callback_query(F.data == "menu:voice")
async def voice_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await start_voice(callback.message, state)


@router.message(VoiceState.listening, F.voice)
async def voice_message(message: Message, state: FSMContext, bot: Bot, llm: LLM) -> None:
    waiting = await wait_message(message)
    temp_path: Path | None = None
    try:
        telegram_file = await bot.get_file(message.voice.file_id)
        with tempfile.NamedTemporaryFile(delete=False, suffix=".ogg") as temp:
            temp_path = Path(temp.name)
        await bot.download_file(telegram_file.file_path, destination=temp_path)
        transcript = await llm.speech_to_text(temp_path)
        answer = await llm.chat([{"role": "user", "content": transcript}])
        audio = await llm.text_to_speech(answer)
        await waiting.delete()
        await answer_formatted(
            message, f"**Вы сказали:** {transcript}\n\n**Ответ:** {answer}"
        )
        await message.answer_audio(
            BufferedInputFile(audio, filename="answer.mp3"),
            title="Ответ бота",
            reply_markup=finish_menu("voice"),
        )
    except (LLMError, OSError) as error:
        await waiting.edit_text(f"Не удалось обработать сообщение: {error}")
        logger.warning("Ошибка голосового режима: %s", error)
    finally:
        if temp_path:
            temp_path.unlink(missing_ok=True)


@router.message(VoiceState.listening)
async def voice_wrong_type(message: Message) -> None:
    await message.answer("Нужно отправить именно голосовое сообщение.")


@router.message(StateFilter(None), F.text)
async def unknown_text(message: Message) -> None:
    await message.answer("Сначала выбери режим через /start.")
