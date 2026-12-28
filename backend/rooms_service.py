import logging
import random
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import STALE_ROOM_DAYS
from backend.db import Room, RoomCase, RoomParticipant
from backend.security import generate_room_code, generate_secret_password, hash_password, verify_password
from backend.telegram_service import send_finished_report_to_host, send_organizer_invite

logger = logging.getLogger("gift_randomizer.rooms")

ALLOWED_QUEUE_MODES = {"random", "custom", "join_order", "first_x"}
STALE_ROOM_TTL = timedelta(days=STALE_ROOM_DAYS)
_HANDLE_RE = re.compile(r"@([A-Za-z0-9_]{3,})")


def _normalize_username(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip().lstrip("@")
    return cleaned or None


def _extract_host_username(room: Room, host_participant: RoomParticipant | None) -> str | None:
    for attr in ("creator_username", "host_username", "organizer_username"):
        val = _normalize_username(getattr(room, attr, None))
        if val:
            return val
    if host_participant:
        for attr in ("username", "telegram_username"):
            val = _normalize_username(getattr(host_participant, attr, None))
            if val:
                return val
        match = _HANDLE_RE.search(host_participant.display_name or "")
        if match:
            return match.group(1)
    return None


async def _load_room_bundle(
    session: AsyncSession,
    room_id: str,
) -> tuple[Room, list[RoomParticipant], list[RoomCase]]:
    room = await session.get(Room, room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Комната не найдена")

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


def _active_queue_participants(
    room: Room,
    participants: list[RoomParticipant],
) -> list[RoomParticipant]:
    host_participates = bool(getattr(room, "host_participates", True))
    eligible = (
        participants
        if host_participates
        else [p for p in participants if p.telegram_id != room.creator_telegram_id]
    )

    mode = getattr(room, "queue_mode", "join_order") or "join_order"
    if mode == "first_x":
        limit = max(1, getattr(room, "queue_first_x", None) or len(eligible))
        return eligible[:limit]
    return eligible


def serialize_room(
    room: Room,
    participants: list[RoomParticipant],
    cases: list[RoomCase],
    viewer_telegram_id: int,
) -> dict[str, Any]:
    host_participates = bool(getattr(room, "host_participates", True))
    queue_mode = getattr(room, "queue_mode", "join_order") or "join_order"
    queue_first_x = getattr(room, "queue_first_x", None)
    eligible_participants = _active_queue_participants(room, participants)
    eligible_ids = {p.telegram_id for p in eligible_participants}

    queue_items = [
        {
            "telegramId": p.telegram_id,
            "displayName": p.display_name,
            "queueOrder": p.queue_order,
            "pickedCaseNumber": p.picked_case_number,
            "isOrganizer": p.telegram_id == room.creator_telegram_id,
            "inActiveQueue": p.telegram_id in eligible_ids,
        }
        for p in participants
    ]

    host_participant = next(
        (p for p in participants if p.telegram_id == room.creator_telegram_id),
        None,
    )
    host_name = host_participant.display_name if host_participant else "Ведущий"
    host_username = _extract_host_username(room, host_participant)

    eligible_items = [item for item in queue_items if item["inActiveQueue"]]
    current_player = (
        eligible_items[room.current_turn_index]
        if room.status == "active" and 0 <= room.current_turn_index < len(eligible_items)
        else None
    )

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
    has_closed_cases = any(not c.is_opened for c in cases)
    can_pick = bool(
        room.status == "active"
        and has_closed_cases
        and current_player is not None
        and current_player["telegramId"] == viewer_telegram_id
        and viewer_telegram_id in eligible_ids
    )

    return {
        "roomId": room.id,
        "hostName": host_name,
        "hostUsername": host_username,
        "hostParticipates": host_participates,
        "isOrganizer": room.creator_telegram_id == viewer_telegram_id,
        "isMember": is_member,
        "maxParticipants": room.max_participants,
        "totalCases": room.total_cases,
        "closedCasesCount": sum(1 for c in cases if not c.is_opened),
        "queueMode": queue_mode,
        "queueFirstX": queue_first_x,
        "status": room.status,
        "currentTurnIndex": room.current_turn_index,
        "currentPlayer": current_player,
        "canPick": can_pick,
        "participants": queue_items,
        "cases": serialized_cases,
    }


async def delete_room_from_db(session: AsyncSession, room_code: str) -> None:
    await session.execute(delete(RoomCase).where(RoomCase.room_id == room_code))
    await session.execute(delete(RoomParticipant).where(RoomParticipant.room_id == room_code))
    await session.execute(delete(Room).where(Room.id == room_code))


async def purge_stale_open_rooms(session: AsyncSession) -> int:
    if not hasattr(Room, "created_at"):
        return 0
    cutoff = datetime.now(timezone.utc) - STALE_ROOM_TTL
    stale_ids_res = await session.execute(
        select(Room.id).where(
            Room.status != "finished",
            Room.created_at < cutoff,
        )
    )
    stale_ids = list(stale_ids_res.scalars().all())
    if not stale_ids:
        return 0

    await session.execute(delete(RoomCase).where(RoomCase.room_id.in_(stale_ids)))
    await session.execute(delete(RoomParticipant).where(RoomParticipant.room_id.in_(stale_ids)))
    await session.execute(delete(Room).where(Room.id.in_(stale_ids)))
    return len(stale_ids)


async def _safe_send_finished_report(
    organizer_telegram_id: int,
    host_name: str,
    participants: list[RoomParticipant],
    cases: list[RoomCase],
) -> None:
    try:
        await send_finished_report_to_host(organizer_telegram_id, host_name, participants, cases)
    except Exception as exc:
        logger.warning(
            "FINISHED_REPORT_SEND_ERR | host_id=%s reason=%r",
            organizer_telegram_id,
            exc,
        )


async def _finalize_and_delete_room(
    session: AsyncSession,
    room: Room,
    participants: list[RoomParticipant],
    cases: list[RoomCase],
    viewer_telegram_id: int,
) -> dict[str, Any]:
    room.status = "finished"
    payload = serialize_room(room, participants, cases, viewer_telegram_id)
    host_member = next((p for p in participants if p.telegram_id == room.creator_telegram_id), None)
    host_name = host_member.display_name if host_member else "Ведущий"
    room_code = room.id
    await delete_room_from_db(session, room_code)
    await session.commit()
    await _safe_send_finished_report(room.creator_telegram_id, host_name, participants, cases)
    return payload


async def create_room_service(
    session: AsyncSession,
    organizer_id: int,
    organizer_name: str,
    invite_message: str,
    max_participants: int,
    total_cases: int,
    prizes: list[dict[str, str]],
    queue_mode: str = "join_order",
    queue_first_x: int | None = None,
    host_participates: bool = True,
    organizer_username: str | None = None,
) -> dict[str, Any]:
    normalized_mode = (queue_mode or "join_order").strip().lower()
    if normalized_mode not in ALLOWED_QUEUE_MODES:
        raise HTTPException(status_code=400, detail="Недопустимый режим очереди")

    normalized_first_x: int | None = None
    if normalized_mode == "first_x":
        if queue_first_x is None or queue_first_x < 1 or queue_first_x > max_participants:
            raise HTTPException(
                status_code=400,
                detail="Для режима «первые Х» укажите X от 1 до лимита участников",
            )
        normalized_first_x = queue_first_x

    if len(prizes) > total_cases:
        raise HTTPException(status_code=400, detail="Подарков не может быть больше числа кейсов")
    if max_participants > total_cases:
        raise HTTPException(status_code=400, detail="Лимит участников не может превышать число кейсов")

    purged_count = await purge_stale_open_rooms(session)
    if purged_count:
        logger.info("PURGED_STALE_ROOMS | count=%d", purged_count)

    room_code = generate_room_code()
    while await session.get(Room, room_code) is not None:
        room_code = generate_room_code()

    generated_password = generate_secret_password()
    clean_username = _normalize_username(organizer_username)

    room_kwargs: dict[str, Any] = {
        "id": room_code,
        "password_hash": hash_password(generated_password),
        "creator_telegram_id": organizer_id,
        "max_participants": max_participants,
        "total_cases": total_cases,
        "status": "lobby",
        "current_turn_index": 0,
    }
    if hasattr(Room, "host_participates"):
        room_kwargs["host_participates"] = bool(host_participates)
    if hasattr(Room, "queue_mode"):
        room_kwargs["queue_mode"] = normalized_mode
    if hasattr(Room, "queue_first_x"):
        room_kwargs["queue_first_x"] = normalized_first_x
    if clean_username:
        for attr in ("creator_username", "host_username", "organizer_username"):
            if hasattr(Room, attr):
                room_kwargs[attr] = clean_username

    room = Room(**room_kwargs)
    session.add(room)

    if host_participates:
        organizer_kwargs: dict[str, Any] = {
            "room_id": room_code,
            "telegram_id": organizer_id,
            "display_name": organizer_name,
            "queue_order": 0,
            "picked_case_number": None,
        }
        if clean_username:
            for attr in ("username", "telegram_username"):
                if hasattr(RoomParticipant, attr):
                    organizer_kwargs[attr] = clean_username
        session.add(RoomParticipant(**organizer_kwargs))

    slots: list[dict[str, Any] | None] = list(prizes) + [None] * (total_cases - len(prizes))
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
    try:
        await send_organizer_invite(
            organizer_id,
            organizer_name,
            room_code,
            generated_password,
            invite_message,
        )
    except Exception as exc:
        logger.warning(
            "ORGANIZER_INVITE_SEND_ERR | room=%s host_id=%s reason=%r",
            room_code,
            organizer_id,
            exc,
        )

    loaded_room, participants, cases = await _load_room_bundle(session, room_code)
    return serialize_room(loaded_room, participants, cases, organizer_id)


async def join_room_service(
    session: AsyncSession,
    telegram_id: int,
    display_name: str,
    raw_room_code: str,
    password: str,
    username: str | None = None,
) -> dict[str, Any]:
    room_code = raw_room_code.strip().upper()

    stmt = select(Room).where(Room.id == room_code).with_for_update()
    room = (await session.execute(stmt)).scalar_one_or_none()
    if not room:
        raise HTTPException(status_code=404, detail="Комната не найдена")
    if not verify_password(password, room.password_hash):
        raise HTTPException(status_code=403, detail="Неверный доступ к комнате")

    clean_username = _normalize_username(username)
    if telegram_id == room.creator_telegram_id and clean_username:
        for attr in ("creator_username", "host_username", "organizer_username"):
            if hasattr(Room, attr):
                setattr(room, attr, clean_username)

    participants_res = await session.execute(
        select(RoomParticipant)
        .where(RoomParticipant.room_id == room_code)
        .order_by(RoomParticipant.queue_order.asc(), RoomParticipant.id.asc())
    )
    participants = list(participants_res.scalars().all())

    host_participates = bool(getattr(room, "host_participates", True))
    is_host_non_playing = telegram_id == room.creator_telegram_id and not host_participates

    already_in = any(p.telegram_id == telegram_id for p in participants)
    if already_in and clean_username:
        existing_member = next(p for p in participants if p.telegram_id == telegram_id)
        for attr in ("username", "telegram_username"):
            if hasattr(existing_member, attr):
                setattr(existing_member, attr, clean_username)
        await session.commit()
    elif not already_in and not is_host_non_playing:
        if room.status != "lobby":
            raise HTTPException(status_code=400, detail="Розыгрыш уже начат или завершён")
        if len(participants) >= room.max_participants:
            raise HTTPException(status_code=400, detail="Достигнут лимит участников в комнате")

        next_order = max((p.queue_order for p in participants), default=-1) + 1
        member_kwargs: dict[str, Any] = {
            "room_id": room_code,
            "telegram_id": telegram_id,
            "display_name": display_name,
            "queue_order": next_order,
            "picked_case_number": None,
        }
        if clean_username:
            for attr in ("username", "telegram_username"):
                if hasattr(RoomParticipant, attr):
                    member_kwargs[attr] = clean_username
        session.add(RoomParticipant(**member_kwargs))
        await session.commit()
    elif telegram_id == room.creator_telegram_id and clean_username:
        await session.commit()

    loaded_room, participants, cases = await _load_room_bundle(session, room_code)
    return serialize_room(loaded_room, participants, cases, telegram_id)


async def get_room_service(
    session: AsyncSession,
    raw_room_code: str,
    viewer_telegram_id: int,
) -> dict[str, Any]:
    room, participants, cases = await _load_room_bundle(session, raw_room_code.strip().upper())
    return serialize_room(room, participants, cases, viewer_telegram_id)


async def reorder_queue_service(
    session: AsyncSession,
    raw_room_code: str,
    actor_telegram_id: int,
    ordered_telegram_ids: list[int],
) -> dict[str, Any]:
    code = raw_room_code.strip().upper()

    stmt = select(Room).where(Room.id == code).with_for_update()
    room = (await session.execute(stmt)).scalar_one_or_none()
    if not room:
        raise HTTPException(status_code=404, detail="Комната не найдена")
    if room.creator_telegram_id != actor_telegram_id:
        raise HTTPException(status_code=403, detail="Менять очередь может только ведущий")
    if room.status != "lobby":
        raise HTTPException(status_code=400, detail="Изменить очередь можно только до старта розыгрыша")

    participants_res = await session.execute(
        select(RoomParticipant).where(RoomParticipant.room_id == code)
    )
    participants = list(participants_res.scalars().all())
    by_tg_id = {p.telegram_id: p for p in participants}

    if len(ordered_telegram_ids) != len(participants) or set(ordered_telegram_ids) != set(by_tg_id.keys()):
        raise HTTPException(status_code=400, detail="Список очереди должен содержать всех участников комнаты")

    for index, tg_id in enumerate(ordered_telegram_ids):
        by_tg_id[tg_id].queue_order = index

    if hasattr(room, "queue_mode"):
        room.queue_mode = "custom"

    await session.commit()
    loaded_room, participants, cases = await _load_room_bundle(session, code)
    return serialize_room(loaded_room, participants, cases, actor_telegram_id)


async def remove_participant_service(
    session: AsyncSession,
    raw_room_code: str,
    actor_telegram_id: int,
    target_telegram_id: int,
) -> dict[str, Any]:
    code = raw_room_code.strip().upper()

    stmt = select(Room).where(Room.id == code).with_for_update()
    room = (await session.execute(stmt)).scalar_one_or_none()
    if not room:
        raise HTTPException(status_code=404, detail="Комната не найдена")
    if room.creator_telegram_id != actor_telegram_id:
        raise HTTPException(status_code=403, detail="Исключать участников может только ведущий")
    if target_telegram_id == room.creator_telegram_id:
        raise HTTPException(status_code=400, detail="Ведущий не может исключить себя из комнаты")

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
        raise HTTPException(status_code=404, detail="Участник не найден в комнате")

    prev_eligible = _active_queue_participants(room, participants)
    removed_eligible_index = next(
        (idx for idx, p in enumerate(prev_eligible) if p.telegram_id == target_telegram_id),
        None,
    )

    remaining = [p for idx, p in enumerate(participants) if idx != removed_index]
    await session.execute(
        delete(RoomParticipant).where(
            RoomParticipant.room_id == code,
            RoomParticipant.telegram_id == target_telegram_id,
        )
    )

    for new_order, member in enumerate(remaining):
        member.queue_order = new_order

    eligible_remaining = _active_queue_participants(room, remaining)
    should_finish = False
    if removed_eligible_index is not None and removed_eligible_index < room.current_turn_index:
        room.current_turn_index = max(0, room.current_turn_index - 1)
    if room.current_turn_index >= len(eligible_remaining):
        room.current_turn_index = len(eligible_remaining)
        if room.status == "active":
            should_finish = True

    _, _, all_cases = await _load_room_bundle(session, code)
    if not any(not c.is_opened for c in all_cases) and room.status == "active":
        should_finish = True

    if should_finish:
        return await _finalize_and_delete_room(
            session=session,
            room=room,
            participants=remaining,
            cases=all_cases,
            viewer_telegram_id=actor_telegram_id,
        )

    await session.commit()
    loaded_room, participants, cases = await _load_room_bundle(session, code)
    return serialize_room(loaded_room, participants, cases, actor_telegram_id)


async def start_room_service(
    session: AsyncSession,
    raw_room_code: str,
    actor_telegram_id: int,
) -> dict[str, Any]:
    code = raw_room_code.strip().upper()

    stmt = select(Room).where(Room.id == code).with_for_update()
    room = (await session.execute(stmt)).scalar_one_or_none()
    if not room:
        raise HTTPException(status_code=404, detail="Комната не найдена")
    if room.creator_telegram_id != actor_telegram_id:
        raise HTTPException(status_code=403, detail="Запустить розыгрыш может только ведущий")
    if room.status != "lobby":
        raise HTTPException(status_code=400, detail="Розыгрыш уже запущен или завершён")

    participants_res = await session.execute(
        select(RoomParticipant)
        .where(RoomParticipant.room_id == code)
        .order_by(RoomParticipant.queue_order.asc(), RoomParticipant.id.asc())
    )
    participants = list(participants_res.scalars().all())
    eligible = _active_queue_participants(room, participants)
    if not eligible:
        raise HTTPException(status_code=400, detail="В комнате нет участников для розыгрыша")
    if len(eligible) > room.total_cases:
        raise HTTPException(status_code=400, detail="Участников больше, чем кейсов")

    mode = getattr(room, "queue_mode", "join_order") or "join_order"
    if mode == "random":
        shuffled_ids = [p.telegram_id for p in eligible]
        random.shuffle(shuffled_ids)
        by_tg_id = {p.telegram_id: p for p in participants}
        for idx, tg_id in enumerate(shuffled_ids):
            by_tg_id[tg_id].queue_order = idx
        participants.sort(key=lambda p: p.queue_order)

    room.status = "active"
    room.current_turn_index = 0
    await session.commit()

    loaded_room, participants, cases = await _load_room_bundle(session, code)
    return serialize_room(loaded_room, participants, cases, actor_telegram_id)


async def pick_case_service(
    session: AsyncSession,
    raw_room_code: str,
    actor_telegram_id: int,
    case_number: int,
) -> dict[str, Any]:
    code = raw_room_code.strip().upper()

    stmt = select(Room).where(Room.id == code).with_for_update()
    room = (await session.execute(stmt)).scalar_one_or_none()
    if not room:
        raise HTTPException(status_code=404, detail="Комната не найдена")
    if room.status != "active":
        raise HTTPException(status_code=400, detail="Розыгрыш не активен")

    participants_res = await session.execute(
        select(RoomParticipant)
        .where(RoomParticipant.room_id == code)
        .order_by(RoomParticipant.queue_order.asc(), RoomParticipant.id.asc())
    )
    all_participants = list(participants_res.scalars().all())
    active_queue = _active_queue_participants(room, all_participants)
    if room.current_turn_index >= len(active_queue):
        raise HTTPException(status_code=400, detail="Очередь участников завершена")

    current_participant = active_queue[room.current_turn_index]
    if current_participant.telegram_id != actor_telegram_id:
        raise HTTPException(
            status_code=403,
            detail=f"Ход вне очереди запрещён: сейчас ходит {current_participant.display_name}",
        )
    if current_participant.picked_case_number is not None:
        raise HTTPException(status_code=400, detail="Этот участник уже открыл свой кейс")

    case_stmt = (
        select(RoomCase)
        .where(RoomCase.room_id == code, RoomCase.case_number == case_number)
        .with_for_update()
    )
    target_case = (await session.execute(case_stmt)).scalar_one_or_none()
    if not target_case:
        raise HTTPException(status_code=404, detail="Кейс не найден")
    if target_case.is_opened:
        raise HTTPException(status_code=400, detail="Кейс уже открыт")

    now = datetime.now(timezone.utc)
    target_case.is_opened = True
    target_case.opened_by_telegram_id = actor_telegram_id
    target_case.opened_at = now
    current_participant.picked_case_number = case_number

    next_index = room.current_turn_index + 1
    room.current_turn_index = next_index

    await session.flush()
    _, updated_participants, updated_cases = await _load_room_bundle(session, code)
    no_closed_cases_left = not any(not c.is_opened for c in updated_cases)
    queue_exhausted = next_index >= len(active_queue)

    if no_closed_cases_left or queue_exhausted:
        return await _finalize_and_delete_room(
            session=session,
            room=room,
            participants=updated_participants,
            cases=updated_cases,
            viewer_telegram_id=actor_telegram_id,
        )

    await session.commit()
    return serialize_room(room, updated_participants, updated_cases, actor_telegram_id)


async def finish_room_service(
    session: AsyncSession,
    raw_room_code: str,
    actor_telegram_id: int,
) -> dict[str, Any]:
    code = raw_room_code.strip().upper()

    stmt = select(Room).where(Room.id == code).with_for_update()
    room = (await session.execute(stmt)).scalar_one_or_none()
    if not room:
        raise HTTPException(status_code=404, detail="Комната не найдена")
    if room.creator_telegram_id != actor_telegram_id:
        raise HTTPException(status_code=403, detail="Завершить розыгрыш может только ведущий")

    _, participants, cases = await _load_room_bundle(session, code)
    return await _finalize_and_delete_room(
        session=session,
        room=room,
        participants=participants,
        cases=cases,
        viewer_telegram_id=actor_telegram_id,
    )


async def delete_room_service(
    session: AsyncSession,
    raw_room_code: str,
    actor_telegram_id: int,
) -> dict[str, bool]:
    code = raw_room_code.strip().upper()
    room = await session.get(Room, code)
    if not room:
        raise HTTPException(status_code=404, detail="Комната не найдена")
    if room.creator_telegram_id != actor_telegram_id:
        raise HTTPException(status_code=403, detail="Удалить комнату может только ведущий")

    await delete_room_from_db(session, code)
    await session.commit()
    return {"ok": True}
