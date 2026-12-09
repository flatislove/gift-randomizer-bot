import json
from typing import Any

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    WebAppInfo,
)

from backend.config import BOT_TOKEN, PUBLIC_BASE_URL, RULES_TEXT
from backend.db import RoomCase, RoomParticipant
from backend.security import build_room_invite_url

bot = Bot(token=BOT_TOKEN) if BOT_TOKEN else None
dp = Dispatcher()


def _build_app_keyboard() -> InlineKeyboardMarkup | None:
    if not PUBLIC_BASE_URL:
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Открыть розыгрыш",
                    web_app=WebAppInfo(url=PUBLIC_BASE_URL),
                )
            ]
        ]
    )


async def _send_rules_message(message: types.Message) -> None:
    await message.answer(
        RULES_TEXT,
        parse_mode="HTML",
        reply_markup=_build_app_keyboard(),
    )


@dp.message(Command("start"))
async def handle_start_command(message: types.Message) -> None:
    await _send_rules_message(message)


@dp.message(Command("info"))
async def handle_info_command(message: types.Message) -> None:
    await _send_rules_message(message)


@dp.message()
async def handle_bot_message(message: types.Message) -> None:
    await _send_rules_message(message)


async def setup_bot_commands() -> None:
    if not bot:
        return
    try:
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Правила и запуск"),
                BotCommand(command="info", description="Правила розыгрыша"),
            ]
        )
    except Exception:
        pass


async def send_organizer_invite(
    organizer_telegram_id: int,
    organizer_display_name: str,
    room_code: str,
    password: str,
    invite_message: str,
) -> None:
    if not bot:
        return
    invite_url = build_room_invite_url(room_code, password)
    clean_message = invite_message.strip()
    text = (
        clean_message
        if clean_message
        else f"Розыгрыш (создан пользователем {organizer_display_name})"
    )

    reply_markup = None
    if invite_url:
        reply_markup = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Участвовать",
                        url=invite_url,
                    )
                ]
            ]
        )
    try:
        await bot.send_message(
            chat_id=organizer_telegram_id,
            text=text,
            reply_markup=reply_markup,
        )
    except Exception:
        pass


def _build_rich_text_report(
    host_name: str,
    participants: list[RoomParticipant],
    cases: list[RoomCase],
) -> tuple[list[dict[str, Any]], str]:
    cases_by_num = {c.case_number: c for c in cases}
    rows: list[list[dict[str, Any]]] = [
        [
            {"type": "text", "text": "Участник"},
            {"type": "text", "text": "Кейс"},
            {"type": "text", "text": "Результат"},
        ]
    ]
    plain_lines = [f"Отчёт по завершённому розыгрышу. Ведущий: {host_name}"]

    for member in participants:
        case_label = (
            f"#{member.picked_case_number}" if member.picked_case_number is not None else "—"
        )
        chosen_case = (
            cases_by_num.get(member.picked_case_number)
            if member.picked_case_number is not None
            else None
        )

        if chosen_case and chosen_case.has_prize and chosen_case.prize_title:
            outcome = (
                f"{chosen_case.prize_title} — {chosen_case.prize_description}"
                if chosen_case.prize_description
                else chosen_case.prize_title
            )
        elif member.picked_case_number is not None:
            outcome = "Пусто"
        else:
            outcome = "Не участвовал"

        rows.append(
            [
                {"type": "text", "text": member.display_name},
                {"type": "text", "text": case_label},
                {"type": "text", "text": outcome},
            ]
        )
        plain_lines.append(f"• {member.display_name} ({case_label}): {outcome}")

    rich_text_blocks: list[dict[str, Any]] = [
        {"type": "text", "text": f"Розыгрыш завершён · Ведущий: {host_name}\n\n"},
        {
            "type": "table",
            "rows": rows,
        },
    ]
    return rich_text_blocks, "\n".join(plain_lines)


async def send_finished_report_to_host(
    organizer_telegram_id: int,
    host_name: str,
    participants: list[RoomParticipant],
    cases: list[RoomCase],
) -> None:
    if not bot:
        return
    rich_blocks, plain_fallback = _build_rich_text_report(host_name, participants, cases)
    try:
        await bot(
            "sendMessage",
            chat_id=organizer_telegram_id,
            rich_text=json.dumps(rich_blocks, ensure_ascii=False),
        )
    except Exception:
        try:
            await bot.send_message(
                chat_id=organizer_telegram_id,
                text=plain_fallback,
            )
        except Exception:
            pass
