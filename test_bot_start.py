import unittest
from bot_start import NOTICE, OWNER_ID, TelegramError, poll, should_reply


def update(uid=123, text="/start", chat_type="private", update_id=1):
    return {"update_id": update_id, "message": {
        "from": {"id": uid}, "chat": {"id": uid, "type": chat_type}, "text": text}}


class StartTests(unittest.TestCase):
    def test_private_start_variants(self):
        for text in ["/start", "/start referral", "/start@FLSDeskbot"]:
            self.assertTrue(should_reply(update(text=text), "FLSDeskbot"))

    def test_owner_and_noncommands_never_receive_notice(self):
        for item in [update(OWNER_ID), update(text="hello"), update(text="/starter"),
                     update(text="/start@anotherbot"), update(chat_type="group"), {},
                     {"edited_message": update()["message"]}]:
            self.assertFalse(should_reply(item, "FLSDeskbot"))

    def test_sender_must_match_private_chat(self):
        item = update()
        item["message"]["chat"]["id"] = OWNER_ID
        self.assertFalse(should_reply(item, "FLSDeskbot"))

    def run_fake(self, error=None, webhook=False):
        pending = [update(OWNER_ID, update_id=1), update(update_id=2)]
        calls = []
        def call(method, **args):
            calls.append((method, args))
            if method == "getWebhookInfo": return {"url": "https://existing" if webhook else ""}
            if method == "getMe": return {"username": "FLSDeskbot"}
            if method == "getUpdates":
                pending[:] = [u for u in pending if u["update_id"] >= args.get("offset", 0)]
                return pending[:1]
            if method == "sendMessage":
                if error: raise TelegramError(error)
                return {"message_id": 1}
        return call, calls, pending

    def test_reply_then_ack_and_no_repeat(self):
        call, calls, pending = self.run_fake()
        self.assertEqual(poll(call), (2, 1))
        sent = [args for method, args in calls if method == "sendMessage"]
        self.assertEqual(sent, [{"chat_id": 123, "text": NOTICE}])
        self.assertEqual(pending, [])
        self.assertEqual(poll(call), (0, 0))

    def test_failed_send_is_not_acknowledged(self):
        call, calls, pending = self.run_fake(error=429)
        with self.assertRaises(TelegramError): poll(call)
        self.assertEqual(pending[0]["update_id"], 2)

    def test_blocked_user_does_not_block_queue(self):
        call, _, pending = self.run_fake(error=403)
        self.assertEqual(poll(call), (2, 0))
        self.assertFalse(pending)

    def test_webhook_is_preserved(self):
        call, calls, _ = self.run_fake(webhook=True)
        with self.assertRaises(RuntimeError): poll(call)
        self.assertEqual([method for method, _ in calls], ["getWebhookInfo"])


if __name__ == "__main__":
    unittest.main()
