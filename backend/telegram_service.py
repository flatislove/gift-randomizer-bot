import html
from typing import Any

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    WebAppInfo,
)

from backend.config import BOT_TOKEN, PUBLIC_BASE_URL, RULES_RICH_HTML
from backend.db import RoomCase, RoomParticipant
from backend.security import build_room_invite_url

bot = Bot(token=BOT_TOKEN) if BOT_TOKEN else None
dp = Dispatcher()


def _create_button_payload(text: str, *, url: str | None = None, web_app: WebAppInfo | None = None) -> dict[str, Any]:
    button: dict[str, Any] = {
        "text": text,
        "style": "success",
    }
    if url is not None:
        button["url"] = url
    if web_app is not None:
        button["web_app"] = {"url": web_app.url}
    return button


def _build_create_app_keyboard() -> InlineKeyboardMarkup | None:
    if not PUBLIC_BASE_URL:
        return None
    create_url = f"{PUBLIC_BASE_URL}?mode=create"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton.model_validate(
                    _create_button_payload(
                        "Создать розыгрыш",
                        web_app=WebAppInfo(url=create_url),
                    )
                )
            ]
        ]
    )


async def _send_rich_message(
    chat_id: int,
    rich_html: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    if not bot:
        return
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "rich_message": {"html": rich_html},
    }
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup.model_dump(mode="json", exclude_none=True)
    await bot("sendRichMessage", **payload)


async def _send_rules_message(message: types.Message) -> None:
    if not message.chat:
        return
    await _send_rich_message(
        chat_id=message.chat.id,
        rich_html=RULES_RICH_HTML,
        reply_markup=_build_create_app_keyboard(),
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
    raw_text = (
        clean_message
        if clean_message
        else f"Розыгрыш (создан пользователем {organizer_display_name})"
    )
    rich_html = f"<p>{html.escape(raw_text)}</p>"

    reply_markup = None
    if invite_url:
        reply_markup = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton.model_validate(
                        _create_button_payload("Участвовать", url=invite_url)
                    )
                ]
            ]
        )

    await _send_rich_message(
        chat_id=organizer_telegram_id,
        rich_html=rich_html,
        reply_markup=reply_markup,
    )


def _build_rich_table_report_html(
    host_name: str,
    participants: list[RoomParticipant],
    cases: list[RoomCase],
) -> str:
    cases_by_num = {c.case_number: c for c in cases}
    body_rows: list[str] = []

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

        body_rows.append(
            "<tr>"
            f"<td>{html.escape(member.display_name)}</td>"
            f"<td>{html.escape(case_label)}</td>"
            f"<td>{html.escape(outcome)}</td>"
            "</tr>"
        )

    table_html = (
        "<table>"
        "<thead>"
        "<tr><th>Участник</th><th>Кейс</th><th>Результат</th></tr>"
        "</thead>"
        f"<tbody>{''.join(body_rows)}</tbody>"
        "</table>"
    )
    return (
        f"<h3>Отчёт по розыгрышу</h3>"
        f"<p>Ведущий: <b>{html.escape(host_name)}</b></p>"
        f"{table_html}"
    )


async def send_finished_report_to_host(
    organizer_telegram_id: int,
    host_name: str,
    participants: list[RoomParticipant],
    cases: list[RoomCase],
) -> None:
    if not bot:
        return
    report_html = _build_rich_table_report_html(host_name, participants, cases)
    await _send_rich_message(
        chat_id=organizer_telegram_id,
        rich_html=report_html,
    )
