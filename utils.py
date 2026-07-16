import html
import json
import logging
import re
from pathlib import Path

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

BASE_DIR = Path(__file__).resolve().parent


def telegram_html(text: str) -> str:
    code_blocks: list[str] = []
    inline_code: list[str] = []

    def save_block(match: re.Match[str]) -> str:
        code_blocks.append(match.group(1).strip("\n"))
        return f"TGC0DEBLOCK{len(code_blocks) - 1}END"

    def save_inline(match: re.Match[str]) -> str:
        inline_code.append(match.group(1))
        return f"TGC0DEINLINE{len(inline_code) - 1}END"

    prepared = text.replace("\r\n", "\n")
    prepared = re.sub(r"```(?:[\w+-]+)?\n?(.*?)```", save_block, prepared, flags=re.DOTALL)
    prepared = re.sub(r"`([^`\n]+)`", save_inline, prepared)
    prepared = html.escape(prepared)

    prepared = re.sub(r"^#{1,6}\s+(.+)$", r"<b>\1</b>", prepared, flags=re.MULTILINE)
    prepared = re.sub(r"\*\*([^*\n]+)\*\*", r"<b>\1</b>", prepared)
    prepared = re.sub(r"__([^_\n]+)__", r"<b>\1</b>", prepared)
    prepared = re.sub(r"~~([^~\n]+)~~", r"<s>\1</s>", prepared)
    prepared = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<i>\1</i>", prepared)
    prepared = re.sub(r"(?<!_)_([^_\n]+)_(?!_)", r"<i>\1</i>", prepared)
    prepared = re.sub(
        r"\[([^\]\n]+)\]\((https?://[^\s)]+)\)",
        r'<a href="\2">\1</a>',
        prepared,
    )
    prepared = re.sub(r"^[*-]\s+", "• ", prepared, flags=re.MULTILINE)
    prepared = re.sub(r"^&gt;\s?(.+)$", r"<blockquote>\1</blockquote>", prepared, flags=re.MULTILINE)

    for index, value in enumerate(inline_code):
        prepared = prepared.replace(
            f"TGC0DEINLINE{index}END", f"<code>{html.escape(value)}</code>"
        )
    for index, value in enumerate(code_blocks):
        prepared = prepared.replace(
            f"TGC0DEBLOCK{index}END", f"<pre>{html.escape(value)}</pre>"
        )
    return prepared


def load_text(folder: str, name: str) -> str:
    return (BASE_DIR / folder / f"{name}.txt").read_text(encoding="utf-8").strip()


def load_persons() -> dict[str, dict[str, str]]:
    with (BASE_DIR / "persons.json").open(encoding="utf-8") as file:
        return json.load(file)


def keyboard(rows: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=text, callback_data=data) for text, data in row]
            for row in rows
        ]
    )


def main_menu() -> InlineKeyboardMarkup:
    return keyboard(
        [
            [("🎲 Случайный факт", "menu:random"), ("💬 ChatGPT", "menu:gpt")],
            [("🎭 Диалог с личностью", "menu:talk"), ("🧠 Квиз", "menu:quiz")],
            [("🌍 Переводчик", "menu:translate"), ("🎙 Голосовой чат", "menu:voice")],
        ]
    )


def finish_menu(prefix: str, repeat_text: str | None = None) -> InlineKeyboardMarkup:
    rows = []
    if repeat_text:
        rows.append([(repeat_text, f"{prefix}:again")])
    rows.append([("Закончить", "menu:start")])
    return keyboard(rows)


def setup_logger() -> logging.Logger:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[logging.FileHandler(BASE_DIR / "bot.log", encoding="utf-8"), logging.StreamHandler()],
    )
    return logging.getLogger("telegram_bot")
