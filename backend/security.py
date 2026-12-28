import base64
import hashlib
import hmac
import json
import logging
import secrets
import string
import time
import urllib.parse
from typing import Any

from fastapi import HTTPException

from backend.config import (
    BOT_TOKEN,
    BOT_USERNAME,
    MAX_INIT_DATA_AGE_SECONDS,
    PASSWORD_SALT,
    WEBAPP_SHORT_NAME,
)

logger = logging.getLogger("gift_randomizer.security")


def hash_password(password: str) -> str:
    return hashlib.sha256(f"{PASSWORD_SALT}:{password}".encode("utf-8")).hexdigest()


def verify_password(password: str, password_hash: str) -> bool:
    if not password or not password_hash:
        return False
    return hmac.compare_digest(hash_password(password), password_hash)


def generate_room_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(8))


def generate_secret_password() -> str:
    return secrets.token_urlsafe(12)


def encode_start_param(room_code: str, password: str) -> str:
    payload = json.dumps(
        {"r": room_code.strip().upper(), "p": password},
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return "g_" + base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def build_room_invite_url(room_code: str, password: str) -> str | None:
    clean_username = BOT_USERNAME.strip().lstrip("@")
    if not clean_username:
        return None
    start_param = encode_start_param(room_code, password)
    clean_short_name = WEBAPP_SHORT_NAME.strip("/")
    if clean_short_name:
        return f"https://t.me/{clean_username}/{clean_short_name}?startapp={start_param}"
    return f"https://t.me/{clean_username}?startapp={start_param}"


def _calc_hmac_hex(bot_token: str, pairs: dict[str, str]) -> str:
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    return hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_telegram_init_data(
    init_data: str | None,
    max_age_seconds: int = MAX_INIT_DATA_AGE_SECONDS,
) -> dict[str, Any]:
    if not init_data:
        logger.warning("INIT_DATA_401 | reason=missing_header")
        raise HTTPException(status_code=401, detail="Откройте приложение в Telegram (нет initData)")
    if not BOT_TOKEN:
        raise HTTPException(status_code=500, detail="BOT_TOKEN не настроен")

    raw_pairs: dict[str, str] = {}
    for chunk in init_data.split("&"):
        if not chunk or "=" not in chunk:
            continue
        key, val = chunk.split("=", 1)
        raw_pairs[key] = val

    received_hash = raw_pairs.pop("hash", None)
    raw_pairs.pop("signature", None)
    if not received_hash:
        logger.warning("INIT_DATA_401 | reason=missing_hash keys=%s", sorted(raw_pairs.keys()))
        raise HTTPException(status_code=401, detail="Отсутствует подпись hash в initData")

    # 1) Проверка по сырым (percent-encoded) значениям
    raw_hmac = _calc_hmac_hex(BOT_TOKEN, raw_pairs)
    is_valid = hmac.compare_digest(raw_hmac, received_hash)

    # 2) Fallback на декодированные значения (если клиент прислал уже unquoted строку)
    decoded_pairs = {k: urllib.parse.unquote(v) for k, v in raw_pairs.items()}
    decoded_hmac = ""
    if not is_valid:
        decoded_hmac = _calc_hmac_hex(BOT_TOKEN, decoded_pairs)
        is_valid = hmac.compare_digest(decoded_hmac, received_hash)

    if not is_valid:
        bot_id = BOT_TOKEN.split(":", 1)[0]
        logger.warning(
            "INIT_DATA_401 | reason=bad_hash bot_id=%s got=%s raw=%s dec=%s auth_date=%s has_user=%s keys=%s",
            bot_id,
            received_hash[:10],
            raw_hmac[:10],
            decoded_hmac[:10],
            decoded_pairs.get("auth_date"),
            "user" in decoded_pairs,
            sorted(decoded_pairs.keys()),
        )
        raise HTTPException(status_code=401, detail="Неверная подпись Telegram initData")

    auth_date_raw = decoded_pairs.get("auth_date")
    if auth_date_raw is not None and max_age_seconds > 0:
        try:
            auth_date = int(auth_date_raw)
        except ValueError as exc:
            logger.warning("INIT_DATA_401 | reason=invalid_auth_date raw=%r", auth_date_raw)
            raise HTTPException(status_code=401, detail="Некорректный auth_date в initData") from exc
        now = int(time.time())
        if auth_date > now + 300:
            logger.warning(
                "INIT_DATA_401 | reason=future_auth_date auth_date=%s now=%s",
                auth_date,
                now,
            )
            raise HTTPException(status_code=401, detail="Некорректное время auth_date в initData")
        if now - auth_date > max_age_seconds:
            logger.warning(
                "INIT_DATA_401 | reason=expired_auth_date age=%s max_age=%s",
                now - auth_date,
                max_age_seconds,
            )
            raise HTTPException(status_code=401, detail="Сессия initData устарела, перезапустите приложение")

    user_raw = decoded_pairs.get("user")
    if not user_raw:
        logger.warning("INIT_DATA_401 | reason=missing_user")
        raise HTTPException(status_code=401, detail="В initData отсутствуют данные пользователя")

    try:
        user = json.loads(user_raw)
        if not isinstance(user, dict) or "id" not in user:
            raise ValueError("Missing user id")
        telegram_id = int(user["id"])
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        logger.warning("INIT_DATA_401 | reason=bad_user err=%r", exc)
        raise HTTPException(status_code=401, detail="Некорректные данные пользователя в initData") from exc

    username = (user.get("username") or "").strip()
    full_name = " ".join(
        str(part).strip()
        for part in [user.get("first_name", ""), user.get("last_name", "")]
        if part and str(part).strip()
    ).strip()
    display_name = full_name or (f"@{username}" if username else "Участник")
    return {"telegram_id": telegram_id, "display_name": display_name}
