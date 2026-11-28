"""Bounded Telegram /start polling for the GitHub-only personal bot.

Telegram's confirmed update offset persists server-side across workflow runs.
Only one poller may run at a time. Do not run telegram-setup alongside it.
"""
import json
import os
import time
import urllib.error
import urllib.request

OWNER_ID = 6720379538
NOTICE = (
    "سلام 👋\n"
    "این ربات دستیار شخصی است و فقط سازندهٔ آن امکان استفاده از قابلیت‌هایش را دارد.\n\n"
    "برای ارتباط با سازنده: @FLSCourse"
)


class TelegramError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(f"Telegram request failed (code {code}).")


def api(token, method, **payload):
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.load(response)
    except urllib.error.HTTPError as error:
        raise TelegramError(error.code) from None
    except (urllib.error.URLError, TimeoutError, ValueError):
        raise TelegramError("network-or-invalid-response") from None
    if not result.get("ok"):
        raise TelegramError(result.get("error_code", "unknown"))
    return result["result"]


def should_reply(update, username):
    message = update.get("message", {})
    sender = message.get("from", {})
    chat = message.get("chat", {})
    if (chat.get("type") != "private" or not isinstance(sender.get("id"), int)
            or sender.get("is_bot") or sender["id"] == OWNER_ID
            or chat.get("id") != sender["id"]):
        return False
    text = message.get("text", "")
    command = text.split(maxsplit=1)[0] if text else ""
    return command == "/start" or command.lower() == f"/start@{username}".lower()


def poll(call, max_updates=100, budget_seconds=100):
    if call("getWebhookInfo").get("url"):
        raise RuntimeError("A webhook is active; polling stopped without changing it.")
    username = call("getMe")["username"]
    offset = None
    replied = processed = 0
    deadline = time.monotonic() + budget_seconds
    while processed < max_updates and time.monotonic() < deadline:
        args = {"timeout": 0, "limit": 1, "allowed_updates": ["message"]}
        if offset is not None:
            args["offset"] = offset
        updates = call("getUpdates", **args)
        if not updates:
            break
        update = updates[0]
        if should_reply(update, username):
            try:
                call("sendMessage", chat_id=update["message"]["chat"]["id"], text=NOTICE)
                replied += 1
            except TelegramError as error:
                if error.code != 403:
                    # Leave this update pending for the next scheduled attempt.
                    raise
                # A blocked/deactivated chat must not block all other users.
        offset = update["update_id"] + 1
        # Confirm only the handled update. A returned next update stays pending.
        call("getUpdates", offset=offset, timeout=0, limit=1, allowed_updates=["message"])
        processed += 1
    return processed, replied


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("Missing TELEGRAM_BOT_TOKEN.")
    try:
        processed, replied = poll(lambda method, **args: api(token, method, **args))
    except (TelegramError, RuntimeError) as error:
        raise SystemExit(str(error)) from None
    print(f"Checked {processed} updates; sent {replied} private notices. Owner excluded.")


if __name__ == "__main__":
    main()
