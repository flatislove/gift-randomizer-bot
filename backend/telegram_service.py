import html
import logging
from typing import Any

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.methods import SendRichMessage
from aiogram.types import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputRichMessage,
    WebAppInfo,
)

from backend.config import BOT_TOKEN, PUBLIC_BASE_URL, RULES_RICH_HTML
from backend.db import RoomCase, RoomParticipant
from backend.security import build_room_invite_url

logger = logging.getLogger("gift_randomizer.telegram")

bot = Bot(token=BOT_TOKEN) if BOT_TOKEN else None
dp = Dispatcher()

RULES_ACCORDION_HTML = (
    "<h4>Правила работы бота</h4>"
    "<details open>"
    "<summary>1. Создание и настройки розыгрыша</summary>"
    "<p>Ведущий задаёт число участников, число кейсов, подарки, текст приглашения и порядок очереди: "
    "<b>рандом</b>, <b>свой порядок</b>, <b>порядок присоединения</b> или <b>первые Х</b>.</p>"
    "<p>При создании нового розыгрыша незакрытые комнаты старше недели автоматически удаляются из базы.</p>"
    "</details>"
    "<details>"
    "<summary>2. Приглашение, вход и ход розыгрыша</summary>"
    "<p>Бот отправляет ведущему сообщение с кнопкой <b>Участвовать</b>. Участники заходят по ссылке "
    "приглашения до старта и открывают закрытые кейсы строго по очереди: <b>1 участник — 1 кейс</b>.</p>"
    "</details>"
    "<details>"
    "<summary>3. Завершение и отчёт ведущему</summary>"
    "<p>Розыгрыш завершается, когда <b>не осталось закрытых кейсов</b> или когда ведущий нажмёт "
    "<b>«Завершить розыгрыш»</b>. После этого участники видят итоги, ведущий получает отчёт в личку, "
    "а комната удаляется из базы.</p>"
    "</details>"
    "<blockquote>Подсказка: один ведущий может запускать сколько угодно розыгрышей подряд.</blockquote>"
)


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


async def _send_rich_or_html(
    chat_id: int,
    rich_html: str,
    fallback_html: str | None = None,
    reply_markup: InlineKeyboardMarkup | None = None,
    tag: str = "item",
) -> None:
    if not bot:
        return

    try:
        method_call = SendRichMessage(
            chat_id=chat_id,
            rich_message=InputRichMessage(html=rich_html),
            reply_markup=reply_markup,
        )
        sent_msg = await bot(method_call)
        sent_id = getattr(sent_msg, "message_id", None)
        logger.info("RICH_SEND_OK | tag=%s chat_id=%s sent_msg_id=%s", tag, chat_id, sent_id)
        return
    except Exception as exc:
        logger.warning("RICH_SEND_ERR | tag=%s chat_id=%s reason=%r", tag, chat_id, exc)

    try:
        sent = await bot.send_message(
            chat_id=chat_id,
            text=fallback_html if fallback_html is not None else rich_html,
            parse_mode="HTML",
            reply_markup=reply_markup,
        )
        logger.info("HTML_FALLBACK_OK | tag=%s chat_id=%s sent_msg_id=%s", tag, chat_id, sent.message_id)
    except Exception as exc:
        logger.warning("HTML_FALLBACK_ERR | tag=%s chat_id=%s reason=%r", tag, chat_id, exc)


def _render_html_table(
    caption: str,
    headers: list[str],
    rows: list[list[str]],
    alignments: list[str] | None = None,
    bordered: bool = True,
    striped: bool = True,
) -> str:
    aligns = alignments or ["left"] * len(headers)
    b_attr = ' bordered="true"' if bordered else ""
    s_attr = ' striped="true"' if striped else ""

    header_cells = "".join(
        f'<th align="{aligns[idx] if idx < len(aligns) else "left"}">{html.escape(col)}</th>'
        for idx, col in enumerate(headers)
    )
    body_rows: list[str] = []
    for row in rows:
        cells = "".join(
            f'<td align="{aligns[idx] if idx < len(aligns) else "left"}">{html.escape(val)}</td>'
            for idx, val in enumerate(row)
        )
        body_rows.append(f"<tr>{cells}</tr>")

    return (
        f"<table{b_attr}{s_attr}>"
        f"<caption>{html.escape(caption)}</caption>"
        f"<tr>{header_cells}</tr>"
        f"{''.join(body_rows)}"
        f"</table>"
    )


async def _send_welcome_rules_message(message: types.Message) -> None:
    if not message.chat:
        return

    keyboard = _build_create_app_keyboard()
    rich_rules = RULES_ACCORDION_HTML or RULES_RICH_HTML
    plain_rules = (
        "<b>Правила работы бота</b>\n\n"
        "1. Ведущий задаёт число участников, число кейсов, подарки, текст приглашения и режим очереди "
        "(рандом, свой порядок, порядок присоединения, первые Х). Незакрытые комнаты старше недели "
        "удаляются при создании нового розыгрыша.\n"
        "2. Бот отправляет ведущему сообщение с кнопкой <b>Участвовать</b>. Участники заходят по ссылке "
        "приглашения до старта и открывают закрытые кейсы (1 участник — 1 кейс).\n"
        "3. Розыгрыш завершается, когда не осталось закрытых кейсов или когда ведущий нажмёт "
        "<b>«Завершить розыгрыш»</b>. Ведущий получает отчёт в личку, комната удаляется из базы."
    )

    await _send_rich_or_html(
        chat_id=message.chat.id,
        rich_html=rich_rules,
        fallback_html=plain_rules,
        reply_markup=keyboard,
        tag="welcome_rules",
    )


@dp.message(Command("start"))
async def handle_start_command(message: types.Message) -> None:
    await _send_welcome_rules_message(message)


@dp.message(Command("info"))
async def handle_info_command(message: types.Message) -> None:
    await _send_welcome_rules_message(message)


@dp.message()
async def handle_bot_message(message: types.Message) -> None:
    await _send_welcome_rules_message(message)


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

    await _send_rich_or_html(
        chat_id=organizer_telegram_id,
        rich_html=rich_html,
        fallback_html=plain_text,
        reply_markup=reply_markup,
        tag="organizer_invite",
    )


def _build_finished_report_html_and_fallback(
    host_name: str,
    participants: list[RoomParticipant],
    cases: list[RoomCase],
) -> tuple[str, str]:
    cases_by_num = {c.case_number: c for c in cases}

    table_rows: list[list[str]] = []
    plain_lines: list[str] = [
        f"<b>Отчёт по розыгрышу</b> · Ведущий: <b>{html.escape(host_name)}</b>",
        "",
    ]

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

        table_rows.append([member.display_name, case_label, outcome])
        plain_lines.append(
            f"• {html.escape(member.display_name)} ({html.escape(case_label)}): {html.escape(outcome)}"
        )

    table_html = _render_html_table(
        caption=f"Итоги · Ведущий: {host_name}",
        headers=["Участник", "Кейс", "Результат"],
        rows=table_rows,
        alignments=["left", "center", "left"],
        bordered=True,
        striped=True,
    )
    rich_html = f"<h4>Отчёт по розыгрышу</h4>{table_html}"
    return rich_html, "\n".join(plain_lines)


async def send_finished_report_to_host(
    organizer_telegram_id: int,
    host_name: str,
    participants: list[RoomParticipant],
    cases: list[RoomCase],
) -> None:
    if not bot:
        return
    report_html, plain_report = _build_finished_report_html_and_fallback(
        host_name, participants, cases
    )
    await _send_rich_or_html(
        chat_id=organizer_telegram_id,
        rich_html=report_html,
        fallback_html=plain_report,
        tag="finished_report",
    )
