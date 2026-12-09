import base64
import hashlib
import hmac
import json
import secrets
import string
import urllib.parse
from typing import Any

from fastapi import HTTPException

from backend.config import BOT_TOKEN, BOT_USERNAME, PASSWORD_SALT, WEBAPP_SHORT_NAME


def hash_password(password: str) -> str:
    return hashlib.sha256(f"{PASSWORD_SALT}:{password}".encode("utf-8")).hexdigest()


def verify_password(password: str, password_hash: str) -> bool:
    return hmac.compare_digest(hash_password(password), password_hash)


def generate_room_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(8))


def generate_secret_password() -> str:
    return secrets.token_urlsafe(12)


def encode_start_param(room_code: str, password: str) -> str:
    payload = json.dumps({"r": room_code, "p": password}, separators=(",", ":")).encode("utf-8")
    return "g_" + base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def build_room_invite_url(room_code: str, password: str) -> str | None:
    if not BOT_USERNAME:
        return None
    start_param = encode_start_param(room_code, password)
    if WEBAPP_SHORT_NAME:
        return f"https://t.me/{BOT_USERNAME}/{WEBAPP_SHORT_NAME}?startapp={start_param}"
    return f"https://t.me/{BOT_USERNAME}?startapp={start_param}"


def verify_telegram_init_data(init_data: str | None) -> dict[str, Any]:
    if not init_data:
        raise HTTPException(status_code=401, detail="Откройте приложение в Telegram (нет initData)")
    if not BOT_TOKEN:
        raise HTTPException(status_code=500, detail="BOT_TOKEN не настроен")

    parsed = dict(urllib.parse.parse_qsl(init_data, strict_parsing=False))
    received_hash = parsed.pop("hash", None)
    if not received_hash:
        raise HTTPException(status_code=401, detail="Отсутствует подпись hash в initData")

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode("utf-8"), hashlib.sha256).digest()
    calculated_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(calculated_hash, received_hash):
        raise HTTPException(status_code=401, detail="Неверная подпись Telegram initData")

    user_raw = parsed.get("user")
    if not user_raw:
        raise HTTPException(status_code=401, detail="В initData отсутствуют данные пользователя")

    user = json.loads(user_raw)
    telegram_id = int(user["id"])
    username = (user.get("username") or "").strip()
    full_name = " ".join(
        part for part in [user.get("first_name", ""), user.get("last_name", "")] if part
    ).strip()
    display_name = full_name or (f"@{username}" if username else "Участник")
    return {"telegram_id": telegram_id, "display_name": display_name}
