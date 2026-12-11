"""Private local token storage and a fixed-origin, allowlisted Bot API transport."""

import logging
import os
import re
import stat
from pathlib import Path

import httpx

TOKEN = re.compile(r"\d{5,20}:[A-Za-z0-9_-]{20,100}")
METHODS = {"getMe", "getUpdates", "sendMessage"}
ROOT = "https://api.telegram.org"



def omit_bot_urls(record):
    return f"{ROOT}/bot" not in record.getMessage()


# HTTPX logs request URLs at INFO and the Bot API puts credentials in the URL path.
logging.getLogger("httpx").addFilter(omit_bot_urls)


class BotError(Exception):
    def __init__(self, message, *, retry_after=None, uncertain=False):
        super().__init__(message)
        self.retry_after = retry_after
        self.uncertain = uncertain


class Bot:
    def __init__(self, directory):
        self.directory = Path(directory) / "telegram"

    def token(self):
        if not self.directory.exists():
            return None
        if self.directory.is_symlink() or not self.directory.is_dir() or self.directory.stat().st_mode & 0o077:
            raise BotError("The Telegram directory must have private permissions (0700).")
        try:
            descriptor = os.open(self.directory / "token", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return None
        except OSError:
            raise BotError("Check the local Telegram token file.") from None
        with os.fdopen(descriptor, "rb") as file:
            mode = os.fstat(file.fileno()).st_mode
            if not stat.S_ISREG(mode) or mode & 0o077:
                raise BotError("The Telegram token file must be a private regular file (0600).")
            try:
                value = file.read(180).decode("ascii").strip()
            except UnicodeError:
                raise BotError("The Telegram token format is invalid.") from None
        if not TOKEN.fullmatch(value):
            raise BotError("The Telegram token format is invalid.")
        return value

    async def call(self, token, method, **payload):
        if method not in METHODS:
            raise ValueError("Unsupported Bot API method")
        try:
            async with httpx.AsyncClient(timeout=20 if method == "getUpdates" else 8, trust_env=False) as client:
                response = await client.post(f"{ROOT}/bot{token}/{method}", json=payload)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            raise BotError("Telegram connection failed.", retry_after=15) from None
        except httpx.HTTPError:
            raise BotError("Telegram response was interrupted.", uncertain=True) from None
        if response.status_code == 429:
            try:
                delay = int(response.json().get("parameters", {}).get("retry_after", 30))
            except (ValueError, TypeError, AttributeError):
                delay = 30
            raise BotError("Telegram rate limit. Waiting before retrying.", retry_after=max(1, delay))
        if response.status_code >= 500:
            raise BotError("Telegram service error. Delivery could not be verified.", uncertain=True)
        try:
            result = response.json()
            if response.is_success and result.get("ok"):
                return result["result"]
        except (ValueError, TypeError, KeyError, AttributeError):
            raise BotError("Telegram returned an invalid response.", uncertain=True) from None
        raise BotError("Telegram rejected the request. Check the bot token or start a private chat with the bot.")
