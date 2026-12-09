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
    html, body {
      margin: 0;
      padding: 0;
      background: var(--tg-theme-secondary-bg-color, #141224);
      color: var(--tg-theme-text-color, #f4f1ff);
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: var(--tg-text-font-size, 15px);
      line-height: var(--tg-text-line-height, 1.45);
    }
    .wrap {
      padding: 14px 14px max(16px, env(safe-area-inset-bottom, 16px));
      padding-left: max(14px, var(--tg-content-safe-area-corner-left, 0px));
      padding-right: max(14px, var(--tg-content-safe-area-corner-right, 0px));
    }
    h3 {
      margin: 0 0 10px;
      font-size: 1.06em;
      font-weight: 700;
      color: var(--tg-theme-text-color, #ffffff);
    }
    ol {
      margin: 0 0 12px;
      padding-left: 18px;
      font-size: 0.87em;
    }
    li {
      margin-bottom: 6px;
    }
    li:last-child {
      margin-bottom: 0;
    }
    .note {
      font-size: 0.8em;
      color: var(--tg-theme-hint-color, #b4accf);
      border-left: 3px solid var(--tg-theme-button-color, #22c55e);
      padding-left: 10px;
    }
  </style>
</head>
<body>
  <div class="wrap">
    <h3>Правила розыгрыша</h3>
    <ol>
      <li>Ведущий создаёт розыгрыш, задаёт число участников, число кейсов, подарки и текст приглашения.</li>
      <li>Бот отправляет ведущему сообщение с зелёной кнопкой <b>Участвовать</b> для приглашения участников.</li>
      <li>Участники заходят в комнату по ссылке приглашения до старта розыгрыша.</li>
      <li>Розыгрыш идёт строго по очереди: <b>1 участник — 1 кейс</b>.</li>
      <li>После завершения все участники видят итоги, ведущий получает отчёт в личку, а комната удаляется из базы.</li>
    </ol>
    <div class="note">Один ведущий может запускать сколько угодно розыгрышей подряд.</div>
  </div>
</body>
</html>"""


def set_bot_username(username: str) -> None:
    global BOT_USERNAME
    BOT_USERNAME = username.strip().lstrip("@")
