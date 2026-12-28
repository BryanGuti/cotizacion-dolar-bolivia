import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests

from scraper.utils import notifications


def sample_reports():
    return [
        {
            "name": "Banco Central de Bolivia",
            "type": "central_bank",
            "quote": {"official_rate": 11.68},
            "events": ["Ejecutado correctamente"],
        },
        {
            "name": "Banco BISA",
            "type": "commercial_bank",
            "quote": {"buy": 10.98, "sell": 11.91},
            "events": ["Ejecutado correctamente"],
        },
        {
            "name": "Banco FIE",
            "type": "commercial_bank",
            "quote": {"buy": 10.67, "sell": 12.02},
            "events": [
                "Intento 1/5: el servidor respondió HTTP 500",
                "Intento 2/5: el servidor respondió HTTP 500",
                "Intento 3/5: el servidor respondió HTTP 500",
                "No se pudo obtener la cotización",
                "Continuidad: se reutilizó la última cotización conocida",
            ],
        },
    ]


class TestMessage(unittest.TestCase):
    def test_build_message_uses_expected_structure(self):
        message = notifications.build_message(
            "2026-12-24 15:00:00",
            sample_reports(),
        )

        self.assertEqual(
            message,
            "\n".join(
                [
                    "💱 Dollar Bolivia 2026-12-24",
                    "🕐 15:00:00",
                    "",
                    "🏛️ Banco Central de Bolivia",
                    "💵 Oficial: 11.68",
                    "✅ Ejecutado correctamente",
                    "",
                    "Bancos",
                    "",
                    "1. Banco BISA",
                    "💵 Venta: 11.91 / Compra: 10.98",
                    "✅ Ejecutado correctamente",
                    "",
                    "2. Banco FIE",
                    "💵 Venta: 12.02 / Compra: 10.67",
                    "⚠️ el servidor respondió HTTP 500 (×3)",
                    "❌ No se pudo obtener la cotización",
                    "♻️ Continuidad: se reutilizó la última cotización conocida",
                ]
            ),
        )

    def test_header_has_no_timezone_suffix(self):
        message = notifications.build_message(
            "2026-12-24 15:00:00",
            sample_reports(),
        )

        self.assertIn("💱 Dollar Bolivia 2026-12-24", message)
        self.assertIn("🕐 15:00:00", message)
        self.assertNotIn("-04", message)

    def test_banks_are_numbered_without_icons_and_bcb_is_not_numbered(self):
        message = notifications.build_message(
            "2026-12-24 15:00:00",
            sample_reports(),
        )

        self.assertIn("🏛️ Banco Central de Bolivia", message)
        self.assertIn("Bancos\n", message)
        self.assertIn("\n1. Banco BISA\n", message)
        self.assertIn("\n2. Banco FIE\n", message)

    def test_only_bcb_shows_official_rate(self):
        message = notifications.build_message(
            "2026-12-24 15:00:00",
            sample_reports(),
        )

        self.assertEqual(message.count("Oficial:"), 1)
        self.assertEqual(message.count("Venta:"), 2)
        self.assertEqual(message.count("Compra:"), 2)

    def test_repeated_errors_are_collapsed_even_with_recovery(self):
        reports = [
            {
                "name": "Banco BISA",
                "type": "commercial_bank",
                "quote": {"buy": 10.98, "sell": 11.91},
                "events": [
                    "Intento 1/5: el servidor respondió HTTP 500",
                    "Intento 2/5: el servidor respondió HTTP 500",
                    "Intento 3/5: el servidor respondió HTTP 500",
                    "Ejecutado correctamente",
                ],
            }
        ]

        message = notifications.build_message(
            "2026-12-24 15:00:00",
            reports,
        )

        self.assertIn("1. Banco BISA", message)
        self.assertIn("⚠️ el servidor respondió HTTP 500 (×3)", message)
        self.assertIn("✅ Ejecutado correctamente", message)
        self.assertEqual(message.count("HTTP 500"), 1)

    def test_distinct_errors_are_kept_separate(self):
        reports = [
            {
                "name": "Banco BISA",
                "type": "commercial_bank",
                "quote": {"buy": 10.98, "sell": 11.91},
                "events": [
                    "Intento 1/5: el servidor respondió HTTP 500",
                    "Intento 2/5: se agotó el tiempo de espera",
                    "Ejecutado correctamente",
                ],
            }
        ]

        message = notifications.build_message(
            "2026-12-24 15:00:00",
            reports,
        )

        self.assertIn("⚠️ el servidor respondió HTTP 500", message)
        self.assertIn("⚠️ se agotó el tiempo de espera", message)
        self.assertIn("✅ Ejecutado correctamente", message)

    def test_missing_quote_does_not_show_official_on_banks(self):
        reports = [
            {
                "name": "Banco FIE",
                "type": "commercial_bank",
                "quote": {"official_rate": 11.68},
                "events": ["Ejecutado correctamente"],
            }
        ]

        message = notifications.build_message(
            "2026-12-24 15:00:00",
            reports,
        )

        self.assertNotIn("Oficial:", message)
        self.assertNotIn("Venta:", message)

    def test_build_message_handles_empty_events(self):
        message = notifications.build_message(
            "2026-12-24 15:00:00",
            [{"name": "Banco BISA", "type": "commercial_bank"}],
        )

        self.assertIn("⚠️ Sin eventos registrados", message)

    def test_build_message_truncates_long_reports(self):
        reports = [
            {
                "name": f"Banco {index}",
                "type": "commercial_bank",
                "events": [f"x{index}" * 40] * 20,
            }
            for index in range(11)
        ]

        message = notifications.build_message(
            "2026-12-24 15:00:00",
            reports,
        )

        self.assertTrue(message.startswith("💱 Dollar Bolivia"))
        self.assertLessEqual(len(message), notifications.MAX_MESSAGE_LENGTH)


class TestTelegramDelivery(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.send_log = Path(self.temp_dir.name) / "telegram_sends.jsonl"
        patcher = patch.object(notifications, "SEND_LOG_FILE", self.send_log)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.temp_dir.cleanup)

    @patch.object(notifications.requests, "post")
    def test_send_telegram_posts_expected_payload_and_logs_it(self, mock_post):
        response = Mock()
        response.json.return_value = {"ok": True, "result": {"message_id": 87}}
        mock_post.return_value = response

        result = notifications.send_telegram(
            "mensaje de prueba",
            ("token123", "chat456"),
        )

        self.assertTrue(result)
        args, kwargs = mock_post.call_args
        self.assertEqual(
            args[0],
            "https://api.telegram.org/bottoken123/sendMessage",
        )
        self.assertEqual(kwargs["json"]["chat_id"], "chat456")
        self.assertEqual(kwargs["json"]["text"], "mensaje de prueba")
        self.assertEqual(
            kwargs["timeout"],
            notifications.REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status.assert_called_once_with()

        records = [
            json.loads(line)
            for line in self.send_log.read_text(encoding="utf-8").splitlines()
        ]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["message_id"], 87)
        self.assertEqual(records[0]["message"], "mensaje de prueba")

    @patch.object(notifications.logger, "error")
    @patch.object(notifications.requests, "post")
    def test_http_error_does_not_log_the_token(self, mock_post, mock_error):
        response = Mock(status_code=403)
        mock_post.return_value.raise_for_status.side_effect = requests.HTTPError(
            "403 for https://api.telegram.org/botsecret-token/sendMessage",
            response=response,
        )

        result = notifications.send_telegram(
            "mensaje",
            ("secret-token", "chat"),
        )

        self.assertFalse(result)
        logged = " ".join(str(call) for call in mock_error.call_args_list)
        self.assertNotIn("secret-token", logged)
        self.assertFalse(self.send_log.exists())

    @patch.object(notifications.logger, "error")
    @patch.object(notifications.requests, "post")
    def test_rejected_payload_is_reported(self, mock_post, mock_error):
        response = Mock()
        response.json.return_value = {
            "ok": False,
            "description": "chat not found",
        }
        mock_post.return_value = response

        self.assertFalse(
            notifications.send_telegram("mensaje", ("token", "chat"))
        )

        logged = " ".join(str(call) for call in mock_error.call_args_list)
        self.assertIn("chat not found", logged)


class TestNotifyRun(unittest.TestCase):
    def test_credentials_are_cleared_during_tests(self):
        self.assertNotIn("TELEGRAM_BOT_TOKEN", os.environ)
        self.assertNotIn("TELEGRAM_CHAT_ID", os.environ)

    @patch.object(notifications.requests, "post")
    def test_sends_exactly_one_message_for_all_banks(self, mock_post):
        response = Mock()
        response.json.return_value = {"ok": True, "result": {"message_id": 1}}
        mock_post.return_value = response

        reports = sample_reports()

        with patch.dict(
            "os.environ",
            {"TELEGRAM_BOT_TOKEN": "token", "TELEGRAM_CHAT_ID": "chat"},
        ):
            self.assertTrue(
                notifications.notify_run("2026-12-24 15:00:00", reports)
            )

        mock_post.assert_called_once()
        sent = mock_post.call_args.kwargs["json"]["text"]
        self.assertEqual(
            sent,
            notifications.build_message("2026-12-24 15:00:00", reports),
        )
        self.assertEqual(sent.count("HTTP 500"), 1)

    @patch.object(notifications, "send_telegram")
    def test_noop_without_credentials(self, mock_send):
        with patch.dict("os.environ", {}, clear=True):
            self.assertFalse(
                notifications.notify_run("2026-12-24 15:00:00", [])
            )

        mock_send.assert_not_called()
