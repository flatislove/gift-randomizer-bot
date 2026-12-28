from contextlib import asynccontextmanager
from typing import Literal

from aiogram.types import Update
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import BOT_USERNAME, PUBLIC_BASE_URL, WEB_DIST_DIR, WEBHOOK_SECRET, set_bot_username
from backend.db import get_session, init_db
from backend.rooms_service import (
    create_room_service,
    delete_room_service,
    finish_room_service,
    get_room_service,
    join_room_service,
    pick_case_service,
    remove_participant_service,
    reorder_queue_service,
    start_room_service,
)
from backend.security import verify_telegram_init_data
from backend.telegram_service import bot, dp, setup_bot_commands


class PrizeInput(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=1000)


class CreateRoomRequest(BaseModel):
    invite_message: str = Field(default="", max_length=1500)
    max_participants: int = Field(ge=1, le=100)
    total_cases: int = Field(ge=1, le=100)
    host_participates: bool = True
    queue_mode: Literal["random", "custom", "join_order", "first_x"] = "join_order"
    queue_first_x: int | None = Field(default=None, ge=1, le=100)
    prizes: list[PrizeInput] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_queue_first_x(self) -> "CreateRoomRequest":
        if self.queue_mode == "first_x" and self.queue_first_x is not None:
            if self.queue_first_x > self.max_participants:
                raise ValueError("queue_first_x cannot exceed max_participants")
        return self


class JoinRoomRequest(BaseModel):
    room_code: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class ReorderQueueRequest(BaseModel):
    ordered_telegram_ids: list[int] = Field(min_length=1)


class PickCaseRequest(BaseModel):
    case_number: int = Field(ge=1)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()
    if bot:
        if not BOT_USERNAME:
            me = await bot.get_me()
            if me.username:
                set_bot_username(me.username)
        await setup_bot_commands()
        if PUBLIC_BASE_URL and WEBHOOK_SECRET:
            await bot.set_webhook(
                url=f"{PUBLIC_BASE_URL}/webhook/telegram",
                secret_token=WEBHOOK_SECRET,
                drop_pending_updates=True,
            )
    try:
        yield
    finally:
        if bot:
            await bot.session.close()


app = FastAPI(title="Gift Randomizer", lifespan=lifespan)


@app.get("/health")
async def health_check():
    return {"status": "ok"}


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
    cleaned_prizes = [
        {"title": p.title.strip(), "description": p.description.strip()}
        for p in body.prizes
        if p.title.strip()
    ]
    return await create_room_service(
        session=session,
        organizer_id=tg_user["telegram_id"],
        organizer_name=tg_user["display_name"],
        invite_message=body.invite_message,
        max_participants=body.max_participants,
        total_cases=body.total_cases,
        prizes=cleaned_prizes,
        queue_mode=body.queue_mode,
        queue_first_x=body.queue_first_x,
        host_participates=body.host_participates,
    )


@app.post("/api/rooms/join")
async def join_room(
    body: JoinRoomRequest,
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
):
    tg_user = verify_telegram_init_data(x_telegram_init_data)
    return await join_room_service(
        session=session,
        telegram_id=tg_user["telegram_id"],
        display_name=tg_user["display_name"],
        raw_room_code=body.room_code,
        password=body.password,
    )


@app.get("/api/rooms/{room_code}")
async def get_room(
    room_code: str,
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
):
    tg_user = verify_telegram_init_data(x_telegram_init_data)
    return await get_room_service(
        session=session,
        raw_room_code=room_code,
        viewer_telegram_id=tg_user["telegram_id"],
    )


@app.post("/api/rooms/{room_code}/queue")
async def reorder_queue(
    room_code: str,
    body: ReorderQueueRequest,
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
):
    tg_user = verify_telegram_init_data(x_telegram_init_data)
    return await reorder_queue_service(
        session=session,
        raw_room_code=room_code,
        actor_telegram_id=tg_user["telegram_id"],
        ordered_telegram_ids=body.ordered_telegram_ids,
    )


@app.delete("/api/rooms/{room_code}/participants/{target_telegram_id}")
async def remove_participant(
    room_code: str,
    target_telegram_id: int,
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
):
    tg_user = verify_telegram_init_data(x_telegram_init_data)
    return await remove_participant_service(
        session=session,
        raw_room_code=room_code,
        actor_telegram_id=tg_user["telegram_id"],
        target_telegram_id=target_telegram_id,
    )


@app.post("/api/rooms/{room_code}/start")
async def start_room(
    room_code: str,
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
):
    tg_user = verify_telegram_init_data(x_telegram_init_data)
    return await start_room_service(
        session=session,
        raw_room_code=room_code,
        actor_telegram_id=tg_user["telegram_id"],
    )


@app.post("/api/rooms/{room_code}/pick")
async def pick_case(
    room_code: str,
    body: PickCaseRequest,
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
):
    tg_user = verify_telegram_init_data(x_telegram_init_data)
    return await pick_case_service(
        session=session,
        raw_room_code=room_code,
        actor_telegram_id=tg_user["telegram_id"],
        case_number=body.case_number,
    )


@app.post("/api/rooms/{room_code}/finish")
async def finish_room(
    room_code: str,
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
):
    tg_user = verify_telegram_init_data(x_telegram_init_data)
    return await finish_room_service(
        session=session,
        raw_room_code=room_code,
        actor_telegram_id=tg_user["telegram_id"],
    )


@app.delete("/api/rooms/{room_code}")
async def delete_room(
    room_code: str,
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
):
    tg_user = verify_telegram_init_data(x_telegram_init_data)
    return await delete_room_service(
        session=session,
        raw_room_code=room_code,
        actor_telegram_id=tg_user["telegram_id"],
    )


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
