import html
from typing import Any

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.methods import TelegramMethod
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


class _SendRichMessageMethod(TelegramMethod[Any]):
    __returning__: Any = Any
    __api_method__: str = "sendRichMessage"

    chat_id: int | str
    rich_message: dict[str, Any]
    reply_markup: dict[str, Any] | None = None


def _create_button_payload(
    text: str,
    *,
    url: str | None = None,
    web_app: WebAppInfo | None = None,
) -> dict[str, Any]:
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


async def _send_rich_payload(
    chat_id: int,
    rich_message_payload: dict[str, Any],
    plain_fallback: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    if not bot:
        return

    markup_dict = (
        reply_markup.model_dump(mode="json", exclude_none=True)
        if reply_markup is not None
        else None
    )

    try:
        method = _SendRichMessageMethod(
            chat_id=chat_id,
            rich_message=rich_message_payload,
            reply_markup=markup_dict,
        )
        await bot(method)
        return
    except Exception:
        pass

    try:
        await bot.send_message(
            chat_id=chat_id,
            text=plain_fallback,
            parse_mode="HTML",
            reply_markup=reply_markup,
        )
    except Exception:
        pass


async def _send_rules_message(message: types.Message) -> None:
    if not message.chat:
        return
    plain_rules = (
        "<b>Правила розыгрыша</b>\n\n"
        "1. Ведущий создаёт розыгрыш, задаёт число участников, число кейсов, подарки и текст приглашения.\n"
        "2. Бот отправляет ведущему сообщение с кнопкой <b>Участвовать</b> для приглашения участников.\n"
        "3. Участники заходят в комнату по ссылке приглашения до старта розыгрыша.\n"
        "4. Розыгрыш идёт строго по очереди: <b>1 участник — 1 кейс</b>.\n"
        "5. После завершения все участники видят итоги, ведущий получает отчёт в личку, а комната удаляется из базы."
    )
    await _send_rich_payload(
        chat_id=message.chat.id,
        rich_message_payload={"html": RULES_RICH_HTML},
        plain_fallback=plain_rules,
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
    plain_text = html.escape(raw_text)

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

    await _send_rich_payload(
        chat_id=organizer_telegram_id,
        rich_message_payload={"html": rich_html},
        plain_fallback=plain_text,
        reply_markup=reply_markup,
    )


def _cell(text: str) -> dict[str, Any]:
    return {
        "type": "paragraph",
        "text": [{"type": "text", "text": text}],
    }


def _build_finished_report_blocks_and_fallback(
    host_name: str,
    participants: list[RoomParticipant],
    cases: list[RoomCase],
) -> tuple[dict[str, Any], str]:
    cases_by_num = {c.case_number: c for c in cases}

    table_rows: list[list[dict[str, Any]]] = [
        [_cell("Участник"), _cell("Кейс"), _cell("Результат")]
    ]
    plain_lines: list[str] = [
        f"<b>Отчёт по розыгрышу</b> · Ведущий: <b>{html.escape(host_name)}</b>",
        "",
    ]

    prizes_count = 0
    empty_count = 0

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
            prizes_count += 1
            outcome = (
                f"{chosen_case.prize_title} — {chosen_case.prize_description}"
                if chosen_case.prize_description
                else chosen_case.prize_title
            )
        elif member.picked_case_number is not None:
            empty_count += 1
            outcome = "Пусто"
        else:
            outcome = "Не участвовал"

        table_rows.append(
            [_cell(member.display_name), _cell(case_label), _cell(outcome)]
        )
        plain_lines.append(
            f"• {html.escape(member.display_name)} ({html.escape(case_label)}): {html.escape(outcome)}"
        )

    # Демонстрация различных Rich-блоков (10.2–10.5):
    # заголовок секции, компактная таблица, разделитель, раскрывающийся спойлер и блок кода
    demo_summary_lines = [
        f"Участников: {len(participants)}",
        f"Выдано призов: {prizes_count}",
        f"Пустых кейсов открыто: {empty_count}",
        f"Всего кейсов в комнате: {len(cases)}",
    ]

    rich_blocks: list[dict[str, Any]] = [
        {
            "type": "section_heading",
            "text": [{"type": "text", "text": "Итоги розыгрыша"}],
        },
        {
            "type": "paragraph",
            "text": [
                {"type": "text", "text": "Ведущий: "},
                {"type": "text", "text": host_name, "style": "bold"},
            ],
        },
        {
            "type": "table",
            "is_compact": True,
            "rows": table_rows,
        },
        {
            "type": "divider",
        },
        {
            "type": "expandable_block_quotation",
            "blocks": [
                {
                    "type": "paragraph",
                    "text": [
                        {
                            "type": "text",
                            "text": "Сводка сессии (демо раскрывающегося блока с вложенными блоками):",
                        }
                    ],
                },
                {
                    "type": "list",
                    "is_ordered": False,
                    "items": [
                        {
                            "blocks": [
                                {
                                    "type": "paragraph",
                                    "text": [{"type": "text", "text": line}],
                                }
                            ]
                        }
                        for line in demo_summary_lines
                    ],
                },
            ],
        },
        {
            "type": "preformatted",
            "language": "text",
            "text": "\n".join(demo_summary_lines),
        },
    ]

    return {"blocks": rich_blocks}, "\n".join(plain_lines)


async def send_finished_report_to_host(
    organizer_telegram_id: int,
    host_name: str,
    participants: list[RoomParticipant],
    cases: list[RoomCase],
) -> None:
    if not bot:
        return
    report_payload, plain_report = _build_finished_report_blocks_and_fallback(
        host_name, participants, cases
    )
    await _send_rich_payload(
        chat_id=organizer_telegram_id,
        rich_message_payload=report_payload,
        plain_fallback=plain_report,
    )
