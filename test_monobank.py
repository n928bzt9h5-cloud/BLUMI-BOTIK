"""Checkout regression tests with an in-memory database and no live payments."""
import json
import os
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ["BOT_TOKEN"] = "123456789:localtest_token_abcdefghijklmnopqrstuvwxyz"
os.environ["DB_PATH"] = ":memory:"
import blumi_bot as bot


class MonobankCheckout(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.uid = 12345
        self.oid = bot.create_order(self.uid, "buy_stars", 50, 38.39)
        self.enterContext(patch.object(bot, "mini_check_init", return_value={"id": self.uid}))
        self.enterContext(patch.object(bot, "mono_available", return_value=True))
        self.enterContext(patch.object(bot, "monobank_transfer_details", return_value="1111222233334444"))
        self.enterContext(patch.object(bot, "notify_monobank_invoice_amount", new_callable=AsyncMock))

    def request(self, bank="monobank"):
        return SimpleNamespace(json=AsyncMock(return_value={
            "bank": bank, "provider": bank, "order_id": self.oid,
        }))

    async def test_no_alternative_invoices(self):
        for code in ("cryptobot_ton", "cryptobot_usdt", "tonkeeper", "mono", "private", ""):
            response = await bot._mini_h_pay(self.request(code))
            self.assertEqual(response.status, 400)
        self.assertIsNone(bot.get_order(self.oid)["invoice_id"])
        with patch.object(bot, "mono_available", return_value=False):
            self.assertEqual((await bot._mini_h_pay(self.request())).status, 503)
            self.assertEqual((await bot._mini_h_order(self.request())).status, 503)

    async def test_amount_retry_and_real_status_transition(self):
        request = self.request()
        data = json.loads((await bot._mini_h_pay(request)).body)
        self.assertEqual(data["details"], "1111222233334444")
        self.assertEqual(data["provider"], "monobank")
        self.assertRegex(data["amount"], r"^\d+\.\d\d$")
        self.assertTrue(0 < data["expires_in"] <= 120)
        repeated = json.loads((await bot._mini_h_pay(request)).body)
        self.assertEqual(repeated["amount"], data["amount"])
        self.assertFalse(json.loads((await bot._mini_h_pay_check(request)).body)["paid"])
        cents = int(data["amount"].replace(".", ""))
        transaction = dict(id="test_tx", time=int(time.time()), amount=cents, currencyCode=980)
        self.assertIsNone(bot.claim_monobank_transaction(dict(transaction, amount=cents+10000)))
        self.assertEqual(bot.claim_monobank_transaction(transaction)["id"], self.oid)
        self.assertIsNone(bot.claim_monobank_transaction(transaction))
        self.assertTrue(json.loads((await bot._mini_h_pay_check(request)).body)["paid"])
        self.assertNotEqual((await bot._mini_h_pay(request)).status, 200)

    async def test_private_order(self):
        with patch.object(bot, "mini_check_init", return_value={"id": 99}):
            self.assertEqual((await bot._mini_h_pay(self.request())).status, 404)
            self.assertEqual((await bot._mini_h_pay_check(self.request())).status, 404)

    async def test_chat_checkout(self):
        with patch.object(bot, "replace_screen", new_callable=AsyncMock) as screen:
            await bot.show_payment_screen(self.uid, self.oid)
        args = screen.await_args
        self.assertIn("1111222233334444", args.args[1])
        buttons = args.kwargs["reply_markup"].inline_keyboard
        self.assertEqual([[b.callback_data for b in row] for row in buttons], [[f"mono_check:{self.oid}"]])
