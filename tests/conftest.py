"""Test-wide safety guards."""

import os
from unittest.mock import patch

import pytest

from scraper.utils import notifications


@pytest.fixture(autouse=True)
def disable_telegram_credentials():
    """Never allow tests to send real Telegram messages.

    scripts/update_exchange_rates.sh exports TELEGRAM_BOT_TOKEN and
    TELEGRAM_CHAT_ID before running pytest, so tests must clear them even
    when invoked from that script.
    """

    with patch.dict(os.environ):
        os.environ.pop("TELEGRAM_BOT_TOKEN", None)
        os.environ.pop("TELEGRAM_CHAT_ID", None)
        yield


@pytest.fixture(autouse=True)
def isolate_telegram_send_log(tmp_path):
    """Keep test sends out of the real local Telegram trace log."""

    with patch.object(
        notifications,
        "SEND_LOG_FILE",
        tmp_path / "telegram_sends.jsonl",
    ):
        yield
