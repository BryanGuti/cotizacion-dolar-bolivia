"""Send Telegram alerts for failed scrapers and stagnant exchange rates."""

import json
import os
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

import requests

from scraper.utils import storage
from scraper.utils.logger import get_logger


logger = get_logger(__name__)

TELEGRAM_API_BASE = "https://api.telegram.org"
REQUEST_TIMEOUT_SECONDS = 10
STATE_FILE = (
    Path(__file__).resolve().parent.parent.parent
    / "logs"
    / "notification_state.json"
)

# Sunday and Monday keep Friday/Saturday's BCB rate, so unchanged bank
# rates on those days are not considered an anomaly.
QUIET_WEEKDAYS = (6, 0)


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


def previous_day(record_date: str) -> str:
    """Return the calendar day before record_date."""

    return (date.fromisoformat(record_date) - timedelta(days=1)).isoformat()


def is_stale_check_day(record_date: str) -> bool:
    """Return whether unchanged rates should be reported on this date."""

    return date.fromisoformat(record_date).weekday() not in QUIET_WEEKDAYS


def _as_decimal(value: object) -> Decimal | None:
    """Convert a stored rate into a finite Decimal."""

    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None

    return number if number.is_finite() else None


def rates_match(current: dict, previous: dict) -> bool:
    """Return whether both commercial rates are numerically identical."""

    for field in ("buy", "sell"):
        current_value = _as_decimal(current.get(field))
        previous_value = _as_decimal(previous.get(field))

        if (
            current_value is None
            or previous_value is None
            or current_value != previous_value
        ):
            return False

    return True


def detect_stale_rates(run_date: str, entities: list[dict]) -> list[dict]:
    """Find commercial banks whose rates did not change since yesterday."""

    if not is_stale_check_day(run_date):
        return []

    yesterday = previous_day(run_date)
    events = []

    for entity in entities:
        if entity.get("type") != "commercial_bank":
            continue

        entity_id = entity["id"]

        try:
            current = storage.get_current_record(entity_id, run_date)
            previous = storage.get_history_record(entity_id, yesterday)
        except Exception as exc:
            logger.warning(
                "No se pudo comparar la cotización de %s (%s): %s",
                entity.get("name", entity_id),
                entity_id,
                type(exc).__name__,
            )
            continue

        if current is None or previous is None:
            continue

        if rates_match(current, previous):
            events.append(
                {
                    "kind": "stale",
                    "entity_id": entity_id,
                    "name": entity.get("name", entity_id),
                    "previous_date": yesterday,
                    "values": f"{current.get('buy')}/{current.get('sell')}",
                }
            )

    return events


def bcb_change_text(run_date: str) -> str | None:
    """Return a short BCB comparison to include as message context."""

    yesterday = previous_day(run_date)

    try:
        current = storage.get_current_record("bcb", run_date)
        previous = storage.get_history_record("bcb", yesterday)
    except Exception as exc:
        logger.warning(
            "No se pudo obtener el contexto del BCB: %s",
            type(exc).__name__,
        )
        return None

    if current is None or previous is None:
        return None

    current_rate = _as_decimal(current.get("official_rate"))
    previous_rate = _as_decimal(previous.get("official_rate"))

    if current_rate is None or previous_rate is None:
        return None

    if current_rate == previous_rate:
        return f"sin cambio vs {yesterday} ({current_rate})"

    return f"{previous_rate} → {current_rate} vs {yesterday}"


def build_message(
    run_date: str,
    events: list[dict],
    bcb_change: str | None = None,
) -> str:
    """Build a readable Telegram message from the collected events."""

    lines = [f"🚨 Alertas de cotizaciones — {run_date}"]

    if bcb_change:
        lines.append(f"BCB: {bcb_change}")

    lines.append("")

    for event in events:
        entity_id = event.get("entity_id", "")
        name = event.get("name") or entity_id
        label = f"{name} ({entity_id})" if entity_id else name
        kind = event.get("kind")

        if kind == "failure":
            detail = event.get("detail") or "error desconocido"
            lines.append(f"• FALLO — {label}: {detail}")

        elif kind == "stale":
            lines.append(
                f"• SIN CAMBIO — {label}: igual que el "
                f"{event.get('previous_date')} ({event.get('values', 'n/d')})"
            )

        elif kind == "recovered":
            lines.append(
                f"✅ RECUPERADO — {label}: volvió a capturar correctamente"
            )

    return "\n".join(lines)[:4000]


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

    return True


def _read_state() -> dict:
    """Read the previous alert status from the local ignored state file."""

    if not STATE_FILE.exists():
        return {}

    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}

    return state if isinstance(state, dict) else {}


def _write_state(state: dict) -> None:
    """Persist the current alert status for recovery detection."""

    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(
            json.dumps(state, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.chmod(STATE_FILE, 0o600)
    except OSError as exc:
        logger.error(
            "No se pudo guardar el estado de los avisos: %s",
            type(exc).__name__,
        )


def notify_run(
    run_date: str,
    incidents: list[dict],
    entities: list[dict],
) -> bool:
    """Send one alert message per run when something needs attention."""

    credentials = telegram_credentials()
    if credentials is None:
        return False

    events = list(incidents)
    failed_ids = {
        event.get("entity_id")
        for event in events
        if event.get("kind") == "failure"
    }

    events.extend(
        event
        for event in detect_stale_rates(run_date, entities)
        if event.get("entity_id") not in failed_ids
    )

    previous_state = _read_state()
    current_state = {}

    for event in events:
        if event.get("kind") in {"failure", "stale"}:
            current_state[event["entity_id"]] = {
                "status": event["kind"],
                "name": event.get("name") or event["entity_id"],
            }

    for entity_id, saved in previous_state.items():
        if entity_id in current_state or not isinstance(saved, dict):
            continue

        events.append(
            {
                "kind": "recovered",
                "entity_id": entity_id,
                "name": saved.get("name") or entity_id,
            }
        )

    if not events:
        if previous_state:
            _write_state({})
        return False

    message = build_message(run_date, events, bcb_change_text(run_date))

    if not send_telegram(message, credentials):
        return False

    _write_state(current_state)
    return True
