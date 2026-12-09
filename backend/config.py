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
    details {
      margin-bottom: 8px;
      border-radius: 8px;
      background: var(--tg-theme-bg-color, #0d0b18);
      padding: 8px 10px;
    }
    details:last-of-type {
      margin-bottom: 10px;
    }
    summary {
      cursor: pointer;
      font-weight: 600;
      font-size: 0.9em;
      color: var(--tg-theme-text-color, #ffffff);
    }
    details p {
      margin: 6px 0 0;
      font-size: 0.84em;
      color: var(--tg-theme-text-color, #e6e1f8);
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
    <h3>Правила работы бота</h3>
    <details open>
      <summary>1. Создание и настройки розыгрыша</summary>
      <p>Ведущий задаёт число участников, число кейсов, подарки, текст приглашения и порядок очереди: <b>рандом</b>, <b>свой порядок</b>, <b>порядок присоединения</b> или <b>первые Х</b>.</p>
      <p>При создании нового розыгрыша незакрытые комнаты старше недели автоматически удаляются из базы.</p>
    </details>
    <details>
      <summary>2. Приглашение, вход и ход розыгрыша</summary>
      <p>Бот отправляет ведущему сообщение с кнопкой <b>Участвовать</b>. Участники заходят по ссылке приглашения до старта и открывают закрытые кейсы строго по очереди: <b>1 участник — 1 кейс</b>.</p>
    </details>
    <details>
      <summary>3. Завершение и отчёт ведущему</summary>
      <p>Розыгрыш завершается, когда <b>не осталось закрытых кейсов</b> или когда ведущий нажмёт <b>«Завершить розыгрыш»</b>. После этого участники видят итоги, ведущий получает отчёт в личку, а комната удаляется из базы.</p>
    </details>
    <div class="note">Один ведущий может запускать сколько угодно розыгрышей подряд.</div>
  </div>
</body>
</html>"""


def set_bot_username(username: str) -> None:
    global BOT_USERNAME
    BOT_USERNAME = username.strip().lstrip("@")
