"""Send one consolidated Telegram status report per scraper execution."""

import json
import os
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import requests

from scraper.utils.logger import get_logger


logger = get_logger(__name__)

TELEGRAM_API_BASE = "https://api.telegram.org"
REQUEST_TIMEOUT_SECONDS = 10
TITLE = "💱 Dollar Bolivia"
BCB_ICON = "🏛️"
QUOTE_ICON = "💵"
MAX_MESSAGE_LENGTH = 4000
SEND_LOG_FILE = (
    Path(__file__).resolve().parent.parent.parent
    / "logs"
    / "telegram_sends.jsonl"
)
ATTEMPT_PREFIX = re.compile(r"^Intento \d+/\d+: ")
REPEAT_SUFFIX = re.compile(r" \(×\d+\)$")


def telegram_credentials() -> tuple[str, str] | None:
    """Return the configured Telegram bot token and chat ID."""

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

    if not token or not chat_id:
        return None

    return token, chat_id


def is_configured() -> bool:
    """Return whether Telegram alerts are enabled."""

    return telegram_credentials() is not None


def _event_key(event: str) -> str:
    """Return the comparable text of an event, ignoring attempt numbering."""

    return REPEAT_SUFFIX.sub("", ATTEMPT_PREFIX.sub("", event.strip()))


def _event_icon(event: str) -> str:
    """Choose an icon for a detail line."""

    key = _event_key(event)
    lowered = key.lower()

    if key == "Ejecutado correctamente":
        return "✅"
    if "Continuidad" in key:
        return "♻️"
    if any(
        word in lowered
        for word in (
            "no se pudo obtener la cotización",
            "no se pudo guardar",
            "no se pudo mantener",
            "error al procesar",
            "validación fallida",
            "no implementado",
            "ausente o inválida",
        )
    ):
        return "❌"
    return "⚠️"


def _deduplicate_events(events: list[str]) -> list[tuple[str, int]]:
    """Collapse repeated identical error events, preserving their order."""

    grouped: dict[str, int] = {}
    order: list[str] = []

    for event in events:
        key = _event_key(event)
        if key not in grouped:
            order.append(key)
            grouped[key] = 0
        grouped[key] += 1

    return [(key, grouped[key]) for key in order]


def _format_rate(value) -> str | None:
    """Format a stored exchange-rate value for display."""

    if value is None or value == "":
        return None

    try:
        return f"{Decimal(str(value)):.2f}"
    except (InvalidOperation, ValueError):
        return str(value)


def _quote_line(report: dict) -> str | None:
    """Build the quotation line for a bank or the central bank."""

    quote = report.get("quote")
    if not isinstance(quote, dict):
        return None

    if report.get("type") == "central_bank":
        official = _format_rate(quote.get("official_rate"))
        if official is not None:
            return f"{QUOTE_ICON} Oficial: {official}"
        return None

    sell = _format_rate(quote.get("sell"))
    buy = _format_rate(quote.get("buy"))
    if sell is None and buy is None:
        return None

    return f"{QUOTE_ICON} Venta: {sell or '—'} / Compra: {buy or '—'}"


def _detail_lines(report: dict) -> list[str]:
    """Build the deduplicated, icon-prefixed detail lines for an entity."""

    events = report.get("events") or []
    deduplicated = _deduplicate_events(events)

    if not deduplicated:
        deduplicated = [("Sin eventos registrados", 1)]

    lines = []
    for event, count in deduplicated:
        suffix = f" (×{count})" if count > 1 else ""
        lines.append(f"{_event_icon(event)} {event}{suffix}")

    return lines


def build_message(
    run_timestamp: str,
    bank_reports: list[dict],
) -> str:
    """Build the single per-execution status report for all configured banks."""

    run_date, _, run_time = str(run_timestamp).partition(" ")
    lines = [f"{TITLE} {run_date}".strip(), f"🕐 {run_time}".strip(), ""]

    central_banks = [
        report for report in bank_reports
        if report.get("type") == "central_bank"
    ]
    banks = [
        report for report in bank_reports
        if report.get("type") != "central_bank"
    ]

    for report in central_banks:
        name = report.get("name") or report.get("entity_id", "")
        lines.append(f"{BCB_ICON} {name}")

        quote_line = _quote_line(report)
        if quote_line:
            lines.append(quote_line)

        lines.extend(_detail_lines(report))
        lines.append("")

    if banks:
        lines.append("Bancos")
        lines.append("")

    for index, report in enumerate(banks, start=1):
        name = report.get("name") or report.get("entity_id", "")
        lines.append(f"{index}. {name}")

        quote_line = _quote_line(report)
        if quote_line:
            lines.append(quote_line)

        lines.extend(_detail_lines(report))
        lines.append("")

    return "\n".join(lines).strip()[:MAX_MESSAGE_LENGTH]


def _log_send(message: str, payload: dict) -> None:
    """Record each delivered message locally for traceability."""

    record = {
        "sent_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "message_id": payload.get("message_id"),
        "characters": len(message),
        "lines": message.count("\n") + 1,
        "message": message,
    }

    try:
        SEND_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with SEND_LOG_FILE.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        os.chmod(SEND_LOG_FILE, 0o600)
    except OSError as exc:
        logger.error(
            "No se pudo registrar el aviso enviado: %s",
            type(exc).__name__,
        )


def send_telegram(
    message: str,
    credentials: tuple[str, str] | None = None,
) -> bool:
    """Send one Telegram message without exposing the bot token in logs."""

    if credentials is None:
        credentials = telegram_credentials()

    if credentials is None:
        return False

    token, chat_id = credentials

    try:
        response = requests.post(
            f"{TELEGRAM_API_BASE}/bot{token}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": message,
                "disable_web_page_preview": True,
            },
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        payload = response.json()
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else "?"
        logger.error("Telegram respondió HTTP %s al enviar el aviso.", status)
        return False
    except (requests.RequestException, ValueError) as exc:
        logger.error(
            "No se pudo enviar el aviso de Telegram: %s",
            type(exc).__name__,
        )
        return False

    if not isinstance(payload, dict) or not payload.get("ok"):
        description = (
            payload.get("description", "respuesta inválida")
            if isinstance(payload, dict)
            else "respuesta inválida"
        )
        logger.error("Telegram rechazó el aviso: %s", description)
        return False

    _log_send(message, payload.get("result") or {})
    logger.info(
        "Aviso de Telegram enviado: message_id=%s, 1 mensaje, %d caracteres.",
        (payload.get("result") or {}).get("message_id"),
        len(message),
    )
    return True


def notify_run(
    run_timestamp: str,
    bank_reports: list[dict],
) -> bool:
    """Send the single consolidated report for a completed execution."""

    credentials = telegram_credentials()
    if credentials is None:
        return False

    return send_telegram(
        build_message(run_timestamp, bank_reports),
        credentials,
    )
