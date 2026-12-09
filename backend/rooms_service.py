import logging
import random
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db import Room, RoomCase, RoomParticipant
from backend.security import generate_room_code, generate_secret_password, hash_password, verify_password
from backend.telegram_service import send_finished_report_to_host, send_organizer_invite

logger = logging.getLogger("gift_randomizer.rooms")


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


def serialize_room(
    room: Room,
    participants: list[RoomParticipant],
    cases: list[RoomCase],
    viewer_telegram_id: int,
) -> dict[str, Any]:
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

    host_participant = next(
        (p for p in participants if p.telegram_id == room.creator_telegram_id),
        None,
    )
    host_name = host_participant.display_name if host_participant else "Ведущий"

    current_player = (
        queue_items[room.current_turn_index]
        if room.status == "active" and 0 <= room.current_turn_index < len(queue_items)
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
    can_pick = bool(
        room.status == "active"
        and current_player is not None
        and current_player["telegramId"] == viewer_telegram_id
    )

    return {
        "roomId": room.id,
        "hostName": host_name,
        "isOrganizer": room.creator_telegram_id == viewer_telegram_id,
        "isMember": is_member,
        "maxParticipants": room.max_participants,
        "totalCases": room.total_cases,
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


async def create_room_service(
    session: AsyncSession,
    organizer_id: int,
    organizer_name: str,
    invite_message: str,
    max_participants: int,
    total_cases: int,
    prizes: list[dict[str, str]],
) -> dict[str, Any]:
    if len(prizes) > total_cases:
        raise HTTPException(status_code=400, detail="Подарков не может быть больше числа кейсов")
    if max_participants > total_cases:
        raise HTTPException(status_code=400, detail="Лимит участников не может превышать число кейсов")

    room_code = generate_room_code()
    while await session.get(Room, room_code) is not None:
        room_code = generate_room_code()

    generated_password = generate_secret_password()

    room = Room(
        id=room_code,
        password_hash=hash_password(generated_password),
        creator_telegram_id=organizer_id,
        max_participants=max_participants,
        total_cases=total_cases,
        status="lobby",
        current_turn_index=0,
    )
    session.add(room)

    organizer_participant = RoomParticipant(
        room_id=room_code,
        telegram_id=organizer_id,
        display_name=organizer_name,
        queue_order=0,
        picked_case_number=None,
    )
    session.add(organizer_participant)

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
) -> dict[str, Any]:
    room_code = raw_room_code.strip().upper()

    stmt = select(Room).where(Room.id == room_code).with_for_update()
    room = (await session.execute(stmt)).scalar_one_or_none()
    if not room:
        raise HTTPException(status_code=404, detail="Комната не найдена")
    if not verify_password(password, room.password_hash):
        raise HTTPException(status_code=403, detail="Неверный доступ к комнате")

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
            raise HTTPException(status_code=400, detail="Достигнут лимит участников в комнате")

        next_order = max((p.queue_order for p in participants), default=-1) + 1
        session.add(
            RoomParticipant(
                room_id=room_code,
                telegram_id=telegram_id,
                display_name=display_name,
                queue_order=next_order,
                picked_case_number=None,
            )
        )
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

    remaining = [p for idx, p in enumerate(participants) if idx != removed_index]
    await session.execute(
        delete(RoomParticipant).where(
            RoomParticipant.room_id == code,
            RoomParticipant.telegram_id == target_telegram_id,
        )
    )

    for new_order, member in enumerate(remaining):
        member.queue_order = new_order

    should_finish = False
    if removed_index < room.current_turn_index:
        room.current_turn_index = max(0, room.current_turn_index - 1)
    elif room.current_turn_index >= len(remaining):
        room.current_turn_index = len(remaining)
        if room.status == "active":
            room.status = "finished"
            should_finish = True

    if should_finish:
        _, _, all_cases = await _load_room_bundle(session, code)
        host_member = next((p for p in participants if p.telegram_id == room.creator_telegram_id), None)
        host_name = host_member.display_name if host_member else "Ведущий"
        payload = serialize_room(room, remaining, all_cases, actor_telegram_id)
        await delete_room_from_db(session, code)
        await session.commit()
        await _safe_send_finished_report(room.creator_telegram_id, host_name, remaining, all_cases)
        return payload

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
        select(RoomParticipant).where(RoomParticipant.room_id == code)
    )
    participants = list(participants_res.scalars().all())
    if not participants:
        raise HTTPException(status_code=400, detail="В комнате нет участников")
    if len(participants) > room.total_cases:
        raise HTTPException(status_code=400, detail="Участников больше, чем кейсов")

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
    participants = list(participants_res.scalars().all())
    if room.current_turn_index >= len(participants):
        room.status = "finished"
        await session.commit()
        raise HTTPException(status_code=400, detail="Очередь участников завершена")

    current_participant = participants[room.current_turn_index]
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
    is_finished = next_index >= len(participants)
    if is_finished:
        room.status = "finished"

    await session.flush()
    _, updated_participants, updated_cases = await _load_room_bundle(session, code)
    response_payload = serialize_room(room, updated_participants, updated_cases, actor_telegram_id)

    if is_finished:
        host_member = next((p for p in updated_participants if p.telegram_id == room.creator_telegram_id), None)
        host_name = host_member.display_name if host_member else "Ведущий"
        await delete_room_from_db(session, code)
        await session.commit()
        await _safe_send_finished_report(
            room.creator_telegram_id,
            host_name,
            updated_participants,
            updated_cases,
        )
        return response_payload

    await session.commit()
    return response_payload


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
