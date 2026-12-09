import os
import random
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command
from aiogram.types import Message, Update
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BOT_TOKEN = os.environ["BOT_TOKEN"]
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "change-me-secret")
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
router = Router()
dp.include_router(router)

gift_queue: list[dict[str, Any]] = []
drawn_history: list[dict[str, Any]] = []
next_entry_id = 1


class GiftEntryOut(BaseModel):
    id: int
    label: str
    author: str


class GiftBoardStateOut(BaseModel):
    botName: str
    queue: list[GiftEntryOut]
    drawn: list[GiftEntryOut]
    queueLength: int
    drawnCount: int


@router.message(Command("join"))
async def handle_join(message: Message) -> None:
    global next_entry_id
    gift_label = (message.text or "").removeprefix("/join").strip()
    author_name = (
        message.from_user.username
        if message.from_user and message.from_user.username
        else (message.from_user.first_name if message.from_user else "guest")
    )
    entry_label = gift_label if gift_label else f"Подарок от @{author_name}"

    entry = {
        "id": next_entry_id,
        "label": entry_label,
        "author": author_name,
    }
    next_entry_id += 1
    gift_queue.append(entry)
    await message.answer(
        f"Gift Randomizer Bot: добавлено #{entry['id']} — «{entry['label']}». В очереди: {len(gift_queue)}"
    )


@router.message(Command("draw"))
async def handle_draw(message: Message) -> None:
    if not gift_queue:
        await message.answer("Очередь подарков пуста. Добавьте участника через /join <подарок>.")
        return

    picked_index = random.randrange(len(gift_queue))
    picked = gift_queue.pop(picked_index)
    drawn_history.append(picked)
    await message.answer(
        f"Выпало #{picked['id']}: «{picked['label']}» (автор @{picked['author']}). Осталось в очереди: {len(gift_queue)}"
    )


@router.message(Command("list"))
async def handle_list(message: Message) -> None:
    if not gift_queue:
        await message.answer("Очередь подарков пуста.")
        return

    lines = [
        f"{idx + 1}. [#{item['id']}] {item['label']} (@{item['author']})"
        for idx, item in enumerate(gift_queue)
    ]
    await message.answer("\n".join(lines))


@router.message(Command("reset"))
async def handle_reset(message: Message) -> None:
    gift_queue.clear()
    drawn_history.clear()
    await message.answer("Очередь и история розыгрыша Gift Randomizer Bot очищены.")


@router.message(F.text)
async def handle_help(message: Message) -> None:
    await message.answer("Gift Randomizer Bot: /join <подарок>, /draw, /list, /reset")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if PUBLIC_BASE_URL:
        await bot.set_webhook(
            url=f"{PUBLIC_BASE_URL}/webhook/telegram",
            secret_token=WEBHOOK_SECRET,
            drop_pending_updates=True,
        )
    yield
    await bot.session.close()


app = FastAPI(lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/webhook/telegram")
async def telegram_webhook(request: Request) -> dict[str, bool]:
    header_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if header_secret != WEBHOOK_SECRET:
        return {"ok": False}

    payload = await request.json()
    update = Update.model_validate(payload, context={"bot": bot})
    await dp.feed_update(bot, update)
    return {"ok": True}


@app.get("/api/state", response_model=GiftBoardStateOut)
async def get_state() -> GiftBoardStateOut:
    return GiftBoardStateOut(
        botName="Gift Randomizer Bot",
        queue=[GiftEntryOut(**item) for item in gift_queue],
        drawn=[GiftEntryOut(**item) for item in drawn_history],
        queueLength=len(gift_queue),
        drawnCount=len(drawn_history),
    )


dist_dir = Path(__file__).resolve().parent.parent / "web" / "dist"
if dist_dir.exists():
    assets_dir = dist_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str) -> FileResponse:
        return FileResponse(dist_dir / "index.html")
