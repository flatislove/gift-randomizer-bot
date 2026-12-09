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

WELCOME_WIDGET_HTML = """<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <style>
    body {
      margin: 0;
      padding: 14px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: #141224;
      color: #f4f1ff;
      line-height: 1.45;
    }
    h3 {
      margin: 0 0 10px;
      font-size: 16px;
      color: #ffffff;
    }
    ol {
      margin: 0 0 12px;
      padding-left: 18px;
      font-size: 13px;
    }
    li {
      margin-bottom: 6px;
    }
    .note {
      font-size: 12px;
      color: #b4accf;
      border-left: 3px solid #22c55e;
      padding-left: 10px;
    }
  </style>
</head>
<body>
  <h3>Правила розыгрыша</h3>
  <ol>
    <li>Ведущий создаёт розыгрыш, задаёт число участников, число кейсов, подарки и текст приглашения.</li>
    <li>Бот отправляет ведущему сообщение с зелёной кнопкой <b>Участвовать</b> для приглашения участников.</li>
    <li>Участники заходят в комнату по ссылке приглашения до старта розыгрыша.</li>
    <li>Розыгрыш идёт строго по очереди: <b>1 участник — 1 кейс</b>.</li>
    <li>После завершения все участники видят итоги, ведущий получает отчёт в личку, а комната удаляется из базы.</li>
  </ol>
  <div class="note">Один ведущий может запускать сколько угодно розыгрышей подряд.</div>
</body>
</html>"""


def set_bot_username(username: str) -> None:
    global BOT_USERNAME
    BOT_USERNAME = username.strip().lstrip("@")
