import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests

from scraper.utils import notifications


class TestStaleDayRules(unittest.TestCase):
    def test_sunday_and_monday_are_excluded(self):
        self.assertFalse(notifications.is_stale_check_day("2026-12-13"))
        self.assertFalse(notifications.is_stale_check_day("2026-12-14"))

    def test_tuesday_through_saturday_are_checked(self):
        for day in (
            "2026-12-15",
            "2026-12-16",
            "2026-12-17",
            "2026-12-18",
            "2026-12-19",
            "2026-12-12",
        ):
            with self.subTest(day=day):
                self.assertTrue(notifications.is_stale_check_day(day))

    def test_previous_day_crosses_month_boundary(self):
        self.assertEqual(
            notifications.previous_day("2026-01-01"),
            "2025-12-31",
        )

    def test_rates_match_uses_numeric_comparison(self):
        current = {"buy": "10.80", "sell": 12.13}
        same = {"buy": 10.8, "sell": 12.13}
        different = {"buy": 10.8, "sell": 12.14}

        self.assertTrue(notifications.rates_match(current, same))
        self.assertFalse(notifications.rates_match(current, different))


class TestStaleDetection(unittest.TestCase):
    def setUp(self):
        self.entities = [
            {
                "id": "fie",
                "name": "Banco FIE",
                "type": "commercial_bank",
            },
            {
                "id": "bcb",
                "name": "Banco Central de Bolivia",
                "type": "central_bank",
            },
        ]

    @patch.object(notifications.storage, "get_history_record")
    @patch.object(notifications.storage, "get_current_record")
    def test_detects_unchanged_commercial_bank(
        self,
        mock_current,
        mock_history,
    ):
        mock_current.return_value = {
            "date": "2026-12-15",
            "buy": 10.91,
            "sell": 12.26,
        }
        mock_history.return_value = {
            "date": "2026-12-14",
            "buy": 10.91,
            "sell": 12.26,
        }

        events = notifications.detect_stale_rates(
            "2026-12-15",
            self.entities,
        )

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["entity_id"], "fie")
        self.assertEqual(events[0]["previous_date"], "2026-12-14")
        self.assertEqual(events[0]["values"], "10.91/12.26")
        mock_current.assert_called_once_with("fie", "2026-12-15")
        mock_history.assert_called_once_with("fie", "2026-12-14")

    @patch.object(notifications.storage, "get_history_record")
    @patch.object(notifications.storage, "get_current_record")
    def test_skips_sunday_without_reading_storage(
        self,
        mock_current,
        mock_history,
    ):
        events = notifications.detect_stale_rates(
            "2026-12-13",
            self.entities,
        )

        self.assertEqual(events, [])
        mock_current.assert_not_called()
        mock_history.assert_not_called()

    @patch.object(notifications.storage, "get_history_record", return_value=None)
    @patch.object(notifications.storage, "get_current_record")
    def test_skips_bank_without_previous_record(
        self,
        mock_current,
        mock_history,
    ):
        mock_current.return_value = {
            "date": "2026-12-15",
            "buy": 10.91,
            "sell": 12.26,
        }

        self.assertEqual(
            notifications.detect_stale_rates("2026-12-15", self.entities),
            [],
        )


class TestMessage(unittest.TestCase):
    def test_build_message_includes_all_event_types(self):
        events = [
            {
                "kind": "failure",
                "entity_id": "fie",
                "name": "Banco FIE",
                "detail": "el servidor respondió HTTP 403",
            },
            {
                "kind": "stale",
                "entity_id": "union",
                "name": "Banco Unión",
                "previous_date": "2026-12-14",
                "values": "10.91/12.21",
            },
            {
                "kind": "recovered",
                "entity_id": "bisa",
                "name": "Banco BISA",
            },
        ]

        message = notifications.build_message(
            "2026-12-15",
            events,
            "11.91 → 11.87 vs 2026-12-14",
        )

        self.assertIn("FALLO — Banco FIE (fie)", message)
        self.assertIn("el servidor respondió HTTP 403", message)
        self.assertIn("SIN CAMBIO — Banco Unión (union)", message)
        self.assertIn("igual que el 2026-12-14 (10.91/12.21)", message)
        self.assertIn("RECUPERADO — Banco BISA (bisa)", message)
        self.assertIn("BCB: 11.91 → 11.87 vs 2026-12-14", message)


class TestTelegramDelivery(unittest.TestCase):
    @patch.object(notifications.requests, "post")
    def test_send_telegram_posts_expected_payload(self, mock_post):
        response = Mock()
        response.json.return_value = {"ok": True}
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
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.state_file = Path(self.temp_dir.name) / "notification_state.json"

        self.patches = [
            patch.object(notifications, "STATE_FILE", self.state_file),
            patch.dict(
                "os.environ",
                {
                    "TELEGRAM_BOT_TOKEN": "token",
                    "TELEGRAM_CHAT_ID": "chat",
                },
            ),
        ]
        for item in self.patches:
            item.start()
        self.addCleanup(self.temp_dir.cleanup)
        self.addCleanup(
            lambda: [item.stop() for item in reversed(self.patches)]
        )

    @patch.object(notifications, "send_telegram", return_value=True)
    @patch.object(notifications, "bcb_change_text", return_value=None)
    @patch.object(notifications, "detect_stale_rates", return_value=[])
    def test_sends_failure_and_reports_previous_recovery(
        self,
        mock_stale,
        mock_bcb,
        mock_send,
    ):
        self.state_file.write_text(
            json.dumps(
                {
                    "fie": {
                        "status": "failure",
                        "name": "Banco FIE",
                    }
                }
            ),
            encoding="utf-8",
        )
        incidents = [
            {
                "kind": "failure",
                "entity_id": "union",
                "name": "Banco Unión",
                "detail": "HTTP 403",
            }
        ]

        self.assertTrue(
            notifications.notify_run("2026-12-15", incidents, [])
        )

        message = mock_send.call_args.args[0]
        self.assertIn("FALLO — Banco Unión (union): HTTP 403", message)
        self.assertIn("RECUPERADO — Banco FIE (fie)", message)
        state = json.loads(self.state_file.read_text(encoding="utf-8"))
        self.assertEqual(
            state,
            {"union": {"status": "failure", "name": "Banco Unión"}},
        )

    @patch.object(notifications, "send_telegram", return_value=True)
    @patch.object(notifications, "bcb_change_text", return_value=None)
    @patch.object(notifications, "detect_stale_rates")
    def test_drops_stale_event_for_an_entity_that_already_failed(
        self,
        mock_stale,
        mock_bcb,
        mock_send,
    ):
        mock_stale.return_value = [
            {
                "kind": "stale",
                "entity_id": "fie",
                "name": "Banco FIE",
                "previous_date": "2026-12-14",
                "values": "10.91/12.26",
            }
        ]
        incidents = [
            {
                "kind": "failure",
                "entity_id": "fie",
                "name": "Banco FIE",
                "detail": "HTTP 403",
            }
        ]

        notifications.notify_run("2026-12-15", incidents, [])

        message = mock_send.call_args.args[0]
        self.assertIn("FALLO — Banco FIE (fie): HTTP 403", message)
        self.assertNotIn("SIN CAMBIO", message)

    @patch.object(notifications, "send_telegram", return_value=False)
    @patch.object(notifications, "bcb_change_text", return_value=None)
    @patch.object(notifications, "detect_stale_rates", return_value=[])
    def test_failed_delivery_keeps_the_previous_state(
        self,
        mock_stale,
        mock_bcb,
        mock_send,
    ):
        previous_state = {
            "fie": {"status": "failure", "name": "Banco FIE"}
        }
        self.state_file.write_text(
            json.dumps(previous_state),
            encoding="utf-8",
        )
        incidents = [
            {
                "kind": "failure",
                "entity_id": "union",
                "name": "Banco Unión",
                "detail": "HTTP 403",
            }
        ]

        self.assertFalse(
            notifications.notify_run("2026-12-15", incidents, [])
        )

        state = json.loads(self.state_file.read_text(encoding="utf-8"))
        self.assertEqual(state, previous_state)

    @patch.object(notifications, "send_telegram")
    def test_noop_without_credentials(self, mock_send):
        with patch.dict("os.environ", {}, clear=True):
            self.assertFalse(
                notifications.notify_run("2026-12-15", [], [])
            )

        mock_send.assert_not_called()
