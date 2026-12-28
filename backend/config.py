import os
from pathlib import Path

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
BOT_USERNAME = os.getenv("BOT_USERNAME", "").strip().lstrip("@")
WEBAPP_SHORT_NAME = os.getenv("WEBAPP_SHORT_NAME", "").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
PASSWORD_SALT = os.getenv("PASSWORD_SALT", "").strip() or BOT_TOKEN or "gift-randomizer-salt"

STALE_ROOM_DAYS = int(os.getenv("STALE_ROOM_DAYS", "7"))
MAX_INIT_DATA_AGE_SECONDS = int(os.getenv("MAX_INIT_DATA_AGE_SECONDS", "86400"))

BASE_DIR = Path(__file__).resolve().parent.parent
WEB_DIST_DIR = BASE_DIR / "web" / "dist"

RULES_RICH_HTML = (
    "<h4>Правила работы бота</h4>"
    "<details open>"
    "<summary>1. Создание и настройки розыгрыша</summary>"
    "<p>Ведущий задаёт число участников, число кейсов, участие ведущего (при отказе он не входит в список и лимит), "
    "подарки, текст приглашения и порядок очереди: <b>рандом</b>, <b>свой порядок</b>, "
    "<b>порядок присоединения</b> или <b>первые Х</b>.</p>"
    f"<p>Незакрытые комнаты старше {STALE_ROOM_DAYS} дней автоматически удаляются при создании нового розыгрыша.</p>"
    "</details>"
    "<details>"
    "<summary>2. Приглашение, вход и ход розыгрыша</summary>"
    "<p>Бот отправляет ведущему сообщение с кнопкой <b>Участвовать</b>. Участники заходят по ссылке "
    "приглашения до старта и открывают закрытые кейсы строго по очереди: <b>1 участник — 1 кейс</b>.</p>"
    "</details>"
    "<details>"
    "<summary>3. Завершение и отчёт ведущему</summary>"
    "<p>Розыгрыш завершается, когда <b>не осталось закрытых кейсов</b> или когда ведущий нажмёт "
    "<b>«Завершить розыгрыш»</b>. После этого ведущий получает отчёт в диалог с ботом, а комната удаляется из базы.</p>"
    "</details>"
)


def set_bot_username(username: str) -> None:
    global BOT_USERNAME
    BOT_USERNAME = username.strip().lstrip("@")
