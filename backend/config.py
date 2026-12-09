import os
from pathlib import Path

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
BOT_USERNAME = os.getenv("BOT_USERNAME", "").strip().lstrip("@")
WEBAPP_SHORT_NAME = os.getenv("WEBAPP_SHORT_NAME", "").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
PASSWORD_SALT = os.getenv("PASSWORD_SALT", "").strip() or BOT_TOKEN or "gift-randomizer-salt"

BASE_DIR = Path(__file__).resolve().parent.parent
WEB_DIST_DIR = BASE_DIR / "web" / "dist"

RULES_RICH_HTML = (
    "<h3>Правила розыгрыша</h3>"
    "<ol>"
    "<li>Ведущий создаёт розыгрыш, задаёт число участников, число кейсов, подарки и текст приглашения.</li>"
    "<li>Бот отправляет ведущему сообщение с зелёной кнопкой <b>Участвовать</b> для приглашения участников.</li>"
    "<li>Участники заходят в комнату по ссылке приглашения до старта розыгрыша.</li>"
    "<li>Розыгрыш идёт строго по очереди: <b>1 участник — 1 кейс</b>.</li>"
    "<li>После завершения все участники видят итоги, ведущий получает отчёт в личку, а комната удаляется из базы.</li>"
    "</ol>"
    "<blockquote>Подсказка: один ведущий может запускать сколько угодно розыгрышей подряд.</blockquote>"
)


def set_bot_username(username: str) -> None:
    global BOT_USERNAME
    BOT_USERNAME = username.strip().lstrip("@")
