import base64
import hashlib
import hmac
import json
import os
import random
import secrets
import string
import urllib.parse
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from aiogram import Bot, Dispatcher, types
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Update, WebAppInfo
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db import Room, RoomCase, RoomParticipant, get_session, init_db

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
BOT_USERNAME = os.getenv("BOT_USERNAME", "splus_gift_bot").strip().lstrip("@")
WEBAPP_SHORT_NAME = os.getenv("WEBAPP_SHORT_NAME", "gift").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
PASSWORD_SALT = os.getenv("PASSWORD_SALT", "").strip() or BOT_TOKEN or "gift-randomizer-salt"

BASE_DIR = Path(__file__).resolve().parent.parent
WEB_DIST_DIR = BASE_DIR / "web" / "dist"

bot = Bot(token=BOT_TOKEN) if BOT_TOKEN else None
dp = Dispatcher()


class PrizeInput(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=1000)


class CreateRoomRequest(BaseModel):
    description: str = Field(default="", max_length=1000)
    max_participants: int = Field(ge=1, le=100)
    total_cases: int = Field(ge=1, le=100)
    prizes: list[PrizeInput] = Field(default_factory=list)


class JoinRoomRequest(BaseModel):
    room_code: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class ReorderQueueRequest(BaseModel):
    ordered_telegram_ids: list[int] = Field(min_length=1)


class PickCaseRequest(BaseModel):
    case_number: int = Field(ge=1)


def _hash_password(password: str) -> str:
    return hashlib.sha256(f"{PASSWORD_SALT}:{password}".encode("utf-8")).hexdigest()


def _verify_password(password: str, password_hash: str) -> bool:
    return hmac.compare_digest(_hash_password(password), password_hash)


def _generate_room_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(6))


def _generate_access_token() -> str:
    return secrets.token_urlsafe(9)


def _encode_start_param(room_code: str, password: str) -> str:
    payload = json.dumps({"r": room_code, "p": password}, separators=(",", ":")).encode("utf-8")
    return "g_" + base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def _build_room_invite_url(room_code: str, password: str) -> str | None:
    if not BOT_USERNAME:
        return None
    start_param = _encode_start_param(room_code, password)
    if WEBAPP_SHORT_NAME:
        return f"https://t.me/{BOT_USERNAME}/{WEBAPP_SHORT_NAME}?startapp={start_param}"
    return f"https://t.me/{BOT_USERNAME}?startapp={start_param}"


async def _send_organizer_invite(
    organizer_telegram_id: int,
    room_code: str,
    password: str,
    description: str,
) -> None:
    if not bot:
        return
    invite_url = _build_room_invite_url(room_code, password)
    clean_desc = description.strip()
    text = (
        f"Розыгрыш создан. Сообщение можно переслать участникам."
        f"{f'\n{clean_desc}' if clean_desc else ''}"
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


def verify_telegram_init_data(init_data: str | None) -> dict[str, Any]:
    if not init_data:
        raise HTTPException(status_code=401, detail="Откройте приложение в Telegram")
    if not BOT_TOKEN:
        raise HTTPException(status_code=500, detail="BOT_TOKEN не настроен")

    parsed = dict(urllib.parse.parse_qsl(init_data, strict_parsing=False))
    received_hash = parsed.pop("hash", None)
    if not received_hash:
        raise HTTPException(status_code=401, detail="Отсутствует подпись hash")

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode("utf-8"), hashlib.sha256).digest()
    calculated_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(calculated_hash, received_hash):
        raise HTTPException(status_code=401, detail="Неверная подпись Telegram")

    user_raw = parsed.get("user")
    if not user_raw:
        raise HTTPException(status_code=401, detail="Отсутствуют данные пользователя")

    user = json.loads(user_raw)
    telegram_id = int(user["id"])
    display_name = (
        " ".join(
            part for part in [user.get("first_name", ""), user.get("last_name", "")] if part
        ).strip()
        or "Участник"
    )
    return {"telegram_id": telegram_id, "display_name": display_name}


async def _load_room_bundle(
    session: AsyncSession,
    room_id: str,
) -> tuple[Room, list[RoomParticipant], list[RoomCase]]:
    room = await session.get(Room, room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Розыгрыш не найден")

    participants_res = await session.execute(
        select(RoomParticipant)
        .where(RoomParticipant.room_id == room_id)
        .order_by(RoomParticipant.queue_order.asc(), RoomParticipant.id.asc())
    )
    participants = list(participants_res.scalars().all())

    cases_res = await session.execute(
        select(RoomCase)
        .where(RoomCase.room_id == room_id)
        .order_by(RoomCase.case_number.asc())
    )
    cases = list(cases_res.scalars().all())
    return room, participants, cases


def serialize_room(
    room: Room,
    participants: list[RoomParticipant],
    cases: list[RoomCase],
    viewer_telegram_id: int,
    description: str = "",
) -> dict[str, Any]:
    organizer_member = next(
        (p for p in participants if p.telegram_id == room.creator_telegram_id),
        None,
    )
    organizer_name = organizer_member.display_name if organizer_member else "Организатор"

    queue_items = [
        {
            "telegramId": p.telegram_id,
            "displayName": p.display_name,
            "queueOrder": p.queue_order,
            "pickedCaseNumber": p.picked_case_number,
            "isOrganizer": p.telegram_id == room.creator_telegram_id,
        }
        for p in participants
    ]

    current_player = (
        queue_items[room.current_turn_index]
        if room.status == "active" and 0 <= room.current_turn_index < len(queue_items)
        else None
    )

    remaining_prizes = sum(1 for c in cases if c.has_prize and not c.is_opened)

    serialized_cases = []
    for c in cases:
        if c.is_opened:
            serialized_cases.append(
                {
                    "caseNumber": c.case_number,
                    "isOpened": True,
                    "hasPrize": c.has_prize,
                    "prizeTitle": c.prize_title,
                    "prizeDescription": c.prize_description,
                    "openedByTelegramId": c.opened_by_telegram_id,
                }
            )
        else:
            serialized_cases.append(
                {
                    "caseNumber": c.case_number,
                    "isOpened": False,
                    "hasPrize": None,
                    "prizeTitle": None,
                    "prizeDescription": None,
                    "openedByTelegramId": None,
                }
            )

    is_member = any(p.telegram_id == viewer_telegram_id for p in participants)
    can_pick = bool(
        room.status == "active"
        and current_player is not None
        and current_player["telegramId"] == viewer_telegram_id
    )

    return {
        "roomId": room.id,
        "description": description,
        "organizerName": organizer_name,
        "isOrganizer": room.creator_telegram_id == viewer_telegram_id,
        "isMember": is_member,
        "maxParticipants": room.max_participants,
        "totalCases": room.total_cases,
        "remainingPrizes": remaining_prizes,
        "status": room.status,
        "currentTurnIndex": room.current_turn_index,
        "currentPlayer": current_player,
        "canPick": can_pick,
        "participants": queue_items,
        "cases": serialized_cases,
    }


@dp.message()
async def handle_bot_message(message: types.Message) -> None:
    if PUBLIC_BASE_URL:
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Участвовать",
                        web_app=WebAppInfo(url=PUBLIC_BASE_URL),
                    )
                ]
            ]
        )
        await message.answer(
            "Откройте приложение розыгрыша по кнопке ниже.",
            reply_markup=keyboard,
        )
    else:
        await message.answer("Откройте приложение розыгрыша.")


@asynccontextmanager
async def lifespan(_: FastAPI):
    global BOT_USERNAME
    await init_db()
    if bot:
        if not BOT_USERNAME:
            me = await bot.get_me()
            BOT_USERNAME = (me.username or "").strip()
        if PUBLIC_BASE_URL and WEBHOOK_SECRET:
            await bot.set_webhook(
                url=f"{PUBLIC_BASE_URL}/webhook/telegram",
                secret_token=WEBHOOK_SECRET,
            )
    yield
    if bot:
        await bot.session.close()


app = FastAPI(title="Gift Randomizer", lifespan=lifespan)


@app.post("/webhook/telegram")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
):
    if not bot:
        raise HTTPException(status_code=503, detail="Bot not configured")
    if WEBHOOK_SECRET and x_telegram_bot_api_secret_token != WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Invalid webhook secret")

    payload = await request.json()
    update = Update.model_validate(payload, context={"bot": bot})
    await dp.feed_update(bot, update)
    return JSONResponse({"ok": True})


@app.post("/api/rooms")
async def create_room(
    body: CreateRoomRequest,
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
):
    tg_user = verify_telegram_init_data(x_telegram_init_data)
    organizer_id = tg_user["telegram_id"]

    cleaned_prizes = [
        {"title": p.title.strip(), "description": p.description.strip()}
        for p in body.prizes
        if p.title.strip()
    ]
    if len(cleaned_prizes) > body.total_cases:
        raise HTTPException(status_code=400, detail="Подарков не может быть больше числа коробок")
    if body.max_participants > body.total_cases:
        raise HTTPException(status_code=400, detail="Лимит участников не может превышать число коробок")

    room_code = _generate_room_code()
    while await session.get(Room, room_code) is not None:
        room_code = _generate_room_code()

    generated_password = _generate_access_token()
    clean_description = body.description.strip()

    room = Room(
        id=room_code,
        password_hash=_hash_password(generated_password),
        creator_telegram_id=organizer_id,
        max_participants=body.max_participants,
        total_cases=body.total_cases,
        status="lobby",
        current_turn_index=0,
    )
    session.add(room)

    organizer_participant = RoomParticipant(
        room_id=room_code,
        telegram_id=organizer_id,
        display_name=tg_user["display_name"],
        queue_order=0,
        picked_case_number=None,
    )
    session.add(organizer_participant)

    slots: list[dict[str, Any] | None] = list(cleaned_prizes) + [None] * (
        body.total_cases - len(cleaned_prizes)
    )
    random.shuffle(slots)

    case_rows = [
        RoomCase(
            room_id=room_code,
            case_number=idx + 1,
            has_prize=slot is not None,
            prize_title=slot["title"] if slot else None,
            prize_description=slot["description"] if slot else None,
            is_opened=False,
        )
        for idx, slot in enumerate(slots)
    ]
    session.add_all(case_rows)

    await session.commit()
    await _send_organizer_invite(organizer_id, room_code, generated_password, clean_description)

    room, participants, cases = await _load_room_bundle(session, room_code)
    return serialize_room(room, participants, cases, organizer_id, clean_description)


@app.post("/api/rooms/join")
async def join_room(
    body: JoinRoomRequest,
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
):
    tg_user = verify_telegram_init_data(x_telegram_init_data)
    telegram_id = tg_user["telegram_id"]
    room_code = body.room_code.strip().upper()

    stmt = select(Room).where(Room.id == room_code).with_for_update()
    room = (await session.execute(stmt)).scalar_one_or_none()
    if not room:
        raise HTTPException(status_code=404, detail="Розыгрыш не найден")
    if not _verify_password(body.password, room.password_hash):
        raise HTTPException(status_code=403, detail="Недействительная ссылка приглашения")

    participants_res = await session.execute(
        select(RoomParticipant)
        .where(RoomParticipant.room_id == room_code)
        .order_by(RoomParticipant.queue_order.asc(), RoomParticipant.id.asc())
    )
    participants = list(participants_res.scalars().all())

    already_in = any(p.telegram_id == telegram_id for p in participants)
    if not already_in:
        if room.status != "lobby":
            raise HTTPException(status_code=400, detail="Розыгрыш уже начат или завершён")
        if len(participants) >= room.max_participants:
            raise HTTPException(status_code=400, detail="Достигнут лимит участников")

        next_order = max((p.queue_order for p in participants), default=-1) + 1
        session.add(
            RoomParticipant(
                room_id=room_code,
                telegram_id=telegram_id,
                display_name=tg_user["display_name"],
                queue_order=next_order,
                picked_case_number=None,
            )
        )
        await session.commit()

    room, participants, cases = await _load_room_bundle(session, room_code)
    return serialize_room(room, participants, cases, telegram_id)


@app.get("/api/rooms/{room_code}")
async def get_room(
    room_code: str,
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
):
    tg_user = verify_telegram_init_data(x_telegram_init_data)
    room, participants, cases = await _load_room_bundle(session, room_code.strip().upper())
    return serialize_room(room, participants, cases, tg_user["telegram_id"])


@app.post("/api/rooms/{room_code}/queue")
async def reorder_queue(
    room_code: str,
    body: ReorderQueueRequest,
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
):
    tg_user = verify_telegram_init_data(x_telegram_init_data)
    code = room_code.strip().upper()

    stmt = select(Room).where(Room.id == code).with_for_update()
    room = (await session.execute(stmt)).scalar_one_or_none()
    if not room:
        raise HTTPException(status_code=404, detail="Розыгрыш не найден")
    if room.creator_telegram_id != tg_user["telegram_id"]:
        raise HTTPException(status_code=403, detail="Менять очередь может только организатор")
    if room.status != "lobby":
        raise HTTPException(status_code=400, detail="Изменить очередь можно только до старта розыгрыша")

    participants_res = await session.execute(
        select(RoomParticipant).where(RoomParticipant.room_id == code)
    )
    participants = list(participants_res.scalars().all())
    by_tg_id = {p.telegram_id: p for p in participants}

    if len(body.ordered_telegram_ids) != len(participants) or set(body.ordered_telegram_ids) != set(by_tg_id.keys()):
        raise HTTPException(status_code=400, detail="Список очереди должен содержать всех участников")

    for index, tg_id in enumerate(body.ordered_telegram_ids):
        by_tg_id[tg_id].queue_order = index

    await session.commit()
    room, participants, cases = await _load_room_bundle(session, code)
    return serialize_room(room, participants, cases, tg_user["telegram_id"])


@app.delete("/api/rooms/{room_code}/participants/{target_telegram_id}")
async def remove_participant(
    room_code: str,
    target_telegram_id: int,
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
):
    tg_user = verify_telegram_init_data(x_telegram_init_data)
    code = room_code.strip().upper()

    stmt = select(Room).where(Room.id == code).with_for_update()
    room = (await session.execute(stmt)).scalar_one_or_none()
    if not room:
        raise HTTPException(status_code=404, detail="Розыгрыш не найден")
    if room.creator_telegram_id != tg_user["telegram_id"]:
        raise HTTPException(status_code=403, detail="Исключать участников может только организатор")

    participants_res = await session.execute(
        select(RoomParticipant)
        .where(RoomParticipant.room_id == code)
        .order_by(RoomParticipant.queue_order.asc(), RoomParticipant.id.asc())
    )
    participants = list(participants_res.scalars().all())
    removed_index = next(
        (idx for idx, p in enumerate(participants) if p.telegram_id == target_telegram_id),
        None,
    )
    if removed_index is None:
        raise HTTPException(status_code=404, detail="Участник не найден")

    remaining = [p for idx, p in enumerate(participants) if idx != removed_index]
    await session.execute(
        delete(RoomParticipant).where(
            RoomParticipant.room_id == code,
            RoomParticipant.telegram_id == target_telegram_id,
        )
    )

    for new_order, member in enumerate(remaining):
        member.queue_order = new_order

    if removed_index < room.current_turn_index:
        room.current_turn_index = max(0, room.current_turn_index - 1)
    elif room.current_turn_index >= len(remaining):
        room.current_turn_index = len(remaining)
        if room.status == "active":
            room.status = "finished"

    await session.commit()
    room, participants, cases = await _load_room_bundle(session, code)
    return serialize_room(room, participants, cases, tg_user["telegram_id"])


@app.post("/api/rooms/{room_code}/start")
async def start_room(
    room_code: str,
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
):
    tg_user = verify_telegram_init_data(x_telegram_init_data)
    code = room_code.strip().upper()

    stmt = select(Room).where(Room.id == code).with_for_update()
    room = (await session.execute(stmt)).scalar_one_or_none()
    if not room:
        raise HTTPException(status_code=404, detail="Розыгрыш не найден")
    if room.creator_telegram_id != tg_user["telegram_id"]:
        raise HTTPException(status_code=403, detail="Запустить розыгрыш может только организатор")
    if room.status != "lobby":
        raise HTTPException(status_code=400, detail="Розыгрыш уже запущен или завершён")

    participants_res = await session.execute(
        select(RoomParticipant).where(RoomParticipant.room_id == code)
    )
    participants = list(participants_res.scalars().all())
    if not participants:
        raise HTTPException(status_code=400, detail="В комнате нет участников")
    if len(participants) > room.total_cases:
        raise HTTPException(status_code=400, detail="Участников больше, чем коробок")

    room.status = "active"
    room.current_turn_index = 0
    await session.commit()

    room, participants, cases = await _load_room_bundle(session, code)
    return serialize_room(room, participants, cases, tg_user["telegram_id"])


@app.post("/api/rooms/{room_code}/pick")
async def pick_case(
    room_code: str,
    body: PickCaseRequest,
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
):
    tg_user = verify_telegram_init_data(x_telegram_init_data)
    telegram_id = tg_user["telegram_id"]
    code = room_code.strip().upper()

    stmt = select(Room).where(Room.id == code).with_for_update()
    room = (await session.execute(stmt)).scalar_one_or_none()
    if not room:
        raise HTTPException(status_code=404, detail="Розыгрыш не найден")
    if room.status != "active":
        raise HTTPException(status_code=400, detail="Розыгрыш не активен")

    participants_res = await session.execute(
        select(RoomParticipant)
        .where(RoomParticipant.room_id == code)
        .order_by(RoomParticipant.queue_order.asc(), RoomParticipant.id.asc())
    )
    participants = list(participants_res.scalars().all())
    if room.current_turn_index >= len(participants):
        room.status = "finished"
        await session.commit()
        raise HTTPException(status_code=400, detail="Очередь участников завершена")

    current_participant = participants[room.current_turn_index]
    if current_participant.telegram_id != telegram_id:
        raise HTTPException(
            status_code=403,
            detail=f"Сейчас ходит {current_participant.display_name}",
        )
    if current_participant.picked_case_number is not None:
        raise HTTPException(status_code=400, detail="Этот участник уже открыл коробку")

    case_stmt = (
        select(RoomCase)
        .where(RoomCase.room_id == code, RoomCase.case_number == body.case_number)
        .with_for_update()
    )
    target_case = (await session.execute(case_stmt)).scalar_one_or_none()
    if not target_case:
        raise HTTPException(status_code=404, detail="Коробка не найдена")
    if target_case.is_opened:
        raise HTTPException(status_code=400, detail="Коробка уже открыта")

    now = datetime.now(timezone.utc)
    target_case.is_opened = True
    target_case.opened_by_telegram_id = telegram_id
    target_case.opened_at = now
    current_participant.picked_case_number = body.case_number

    next_index = room.current_turn_index + 1
    room.current_turn_index = next_index
    if next_index >= len(participants):
        room.status = "finished"

    await session.commit()
    room, participants, cases = await _load_room_bundle(session, code)
    return serialize_room(room, participants, cases, telegram_id)


@app.delete("/api/rooms/{room_code}")
async def delete_room(
    room_code: str,
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
):
    tg_user = verify_telegram_init_data(x_telegram_init_data)
    code = room_code.strip().upper()
    room = await session.get(Room, code)
    if not room:
        raise HTTPException(status_code=404, detail="Розыгрыш не найден")
    if room.creator_telegram_id != tg_user["telegram_id"]:
        raise HTTPException(status_code=403, detail="Удалить розыгрыш может только организатор")

    await session.execute(delete(Room).where(Room.id == code))
    await session.commit()
    return {"ok": True}


if WEB_DIST_DIR.exists():
    assets_dir = WEB_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")


@app.get("/{full_path:path}")
async def serve_spa(full_path: str):
    if full_path.startswith("api/") or full_path.startswith("webhook/"):
        raise HTTPException(status_code=404, detail="Not found")
    index_file = WEB_DIST_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return JSONResponse({"status": "Frontend build not found"}, status_code=503)
