import math
import random
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

import requests

from scraper.config import (
    ENTITIES,
    SCRAPE_RETRY_DELAYS_SECONDS,
    SCRAPE_RETRY_JITTER_SECONDS,
    SOURCES,
)
from scraper.sources.registry import get_scraper, has_scraper
from scraper.utils import notifications
from scraper.utils.logger import get_logger, SUCCESS_LEVEL
from scraper.utils.validators import (
    VALID_ENTITY_TYPES,
    validate_quote,
)
from scraper.utils.storage import (
    get_current_record,
    get_latest_history_record,
    repair_quote_storage,
    save_quote,
)

logger = get_logger(__name__)

SCRAPE_MAX_ATTEMPTS = len(SCRAPE_RETRY_DELAYS_SECONDS) + 1
TIMEZONE = ZoneInfo("America/La_Paz")


def describe_error(error: Exception) -> str:
    """Return a short, source-independent explanation for a scraper error."""

    if isinstance(error, requests.HTTPError):
        status = error.response.status_code if error.response is not None else "?"
        return f"el servidor respondió HTTP {status}"
    if isinstance(error, requests.Timeout):
        return "se agotó el tiempo de espera al consultar la fuente"
    if isinstance(error, requests.ConnectionError):
        return "no se pudo establecer conexión con la fuente"
    if isinstance(error, requests.exceptions.JSONDecodeError):
        return "la fuente devolvió una respuesta que no es JSON válido"
    if isinstance(error, ValueError):
        return f"dato o respuesta inválida: {error}"
    detail = str(error).strip()
    return f"{type(error).__name__}: {detail}" if detail else type(error).__name__


def _local_date() -> str:
    """Return the current date in Bolivia's timezone."""

    return datetime.now(TIMEZONE).date().isoformat()


def _build_carried_forward_quote(
    entity: dict,
    record: dict,
    quote_date: str,
) -> dict:
    """Build a quote for quote_date using the last known rates."""

    quote = {
        "date": quote_date,
        "captured_at": (
            record.get("captured_at")
            or datetime.now(TIMEZONE).isoformat()
        ),
    }

    if entity.get("type") == "central_bank":
        quote["official_rate"] = record["official_rate"]

    elif entity.get("type") == "commercial_bank":
        quote["buy"] = record["buy"]
        quote["sell"] = record["sell"]

    else:
        raise ValueError(
            f"Unsupported entity type: {entity.get('type')!r}"
        )

    return quote


def ensure_quote_for_today(entity: dict) -> bool:
    """
    Keep a quotation available for the current date.

    If the entity has no quotation for today, reuse the last known rates
    and store them with today's date. An existing quotation for today is
    never replaced, so a successful earlier update survives later outages.

    Returns:
        True if a carried-forward quotation was saved.
        False if today's quotation already existed or no previous
        quotation is available.

    Raises:
        RuntimeError if today's quotation exists in history but cannot be
        restored, or if the carried-forward quotation cannot be saved.
    """

    entity_id = entity["id"]
    entity_name = entity["name"]
    today = _local_date()

    current_record = get_current_record(entity_id)

    if current_record is not None and current_record["date"] >= today:
        return False

    latest_record = get_latest_history_record(entity_id)

    if latest_record is not None and latest_record["date"] >= today:
        # Today's quotation is already in history, but current.json is
        # missing or outdated. Restore it without replacing the stored
        # values with an older quotation.
        if (
            latest_record["date"] == today
            and not repair_quote_storage(entity_id, today)
        ):
            raise RuntimeError(
                "No se pudo restaurar la cotización de hoy desde el "
                f"historial de {entity_id}."
            )

        return False

    known_records = [
        record
        for record in (current_record, latest_record)
        if record is not None
    ]

    previous_record = (
        max(
            known_records,
            key=lambda record: (
                record["date"],
                record.get("captured_at") or "",
            ),
        )
        if known_records
        else None
    )

    if previous_record is None:
        logger.warning(
            "[CARRY-FORWARD] No previous quotation is available for "
            "%s (%s); today's quotation cannot be kept.",
            entity_name,
            entity_id,
        )
        return False

    quote = _build_carried_forward_quote(
        entity,
        previous_record,
        today,
    )

    logger.warning(
        "[CARRY-FORWARD] No quotation for %s (%s) on %s; reusing "
        "the last known values from %s.",
        entity_name,
        entity_id,
        today,
        previous_record["date"],
    )

    if not process_quote(entity, quote):
        raise RuntimeError(
            "No se pudo guardar la cotización de continuidad de "
            f"{entity_id} para {today}."
        )

    logger.log(
        SUCCESS_LEVEL,
        "[CARRIED FORWARD] %s (%s) now has a quotation for %s using "
        "values from %s.",
        entity_name,
        entity_id,
        today,
        previous_record["date"],
    )

    return True


def _retry_after_seconds(error: requests.HTTPError) -> float | None:
    """Parse a Retry-After delta or HTTP date from a retryable response."""

    response = error.response
    if response is None:
        return None

    retry_after = response.headers.get("Retry-After")
    if not retry_after:
        return None

    try:
        delay = float(retry_after)
        if math.isfinite(delay):
            return max(0.0, delay)
    except (OverflowError, TypeError, ValueError):
        pass

    try:
        retry_at = parsedate_to_datetime(retry_after)
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        return max(
            0.0,
            (retry_at - datetime.now(timezone.utc)).total_seconds(),
        )
    except (TypeError, ValueError, OverflowError):
        return None


def _is_retryable_error(error: requests.RequestException) -> bool:
    """Return whether an exception represents a transient request failure."""

    if isinstance(
        error,
        (
            requests.ConnectionError,
            requests.Timeout,
            requests.exceptions.ChunkedEncodingError,
        ),
    ):
        return True

    if isinstance(error, requests.HTTPError) and error.response is not None:
        status_code = error.response.status_code
        return status_code in {408, 425, 429} or 500 <= status_code <= 599

    return False


def _retry_delay(attempt: int, error: requests.RequestException) -> float:
    """Return the server-requested delay or configured backoff plus jitter."""

    if isinstance(error, requests.HTTPError):
        retry_after = _retry_after_seconds(error)
        if retry_after is not None:
            return retry_after

    delay_index = min(attempt - 1, len(SCRAPE_RETRY_DELAYS_SECONDS) - 1)
    backoff = SCRAPE_RETRY_DELAYS_SECONDS[delay_index]
    jitter = random.uniform(0.0, SCRAPE_RETRY_JITTER_SECONDS)
    return backoff + jitter


def fetch_quote_with_retries(
    scraper,
    entity: dict,
    source: dict,
    events: list[str] | None = None,
) -> dict:
    """Retry transient request failures without accepting stale data."""

    for attempt in range(1, SCRAPE_MAX_ATTEMPTS + 1):
        logger.info(
            "Scrape attempt %d/%d for %s (%s).",
            attempt,
            SCRAPE_MAX_ATTEMPTS,
            entity["name"],
            entity["id"],
        )

        try:
            quote = scraper(entity, source)

            if not isinstance(quote, dict):
                raise ValueError(
                    "Scraper must return a dictionary containing "
                    "the quotation."
                )

            return quote

        except requests.RequestException as exc:
            if events is not None:
                events.append(
                    f"Intento {attempt}/{SCRAPE_MAX_ATTEMPTS}: "
                    f"{describe_error(exc)}"
                )

            if not _is_retryable_error(exc):
                logger.error(
                    "Non-retryable request failure on attempt %d/%d for %s (%s): %s",
                    attempt,
                    SCRAPE_MAX_ATTEMPTS,
                    entity["name"],
                    entity["id"],
                    describe_error(exc),
                )
                raise

            if attempt == SCRAPE_MAX_ATTEMPTS:
                logger.error(
                    "Scrape attempt %d/%d failed for %s (%s); no retries remain: %s",
                    attempt,
                    SCRAPE_MAX_ATTEMPTS,
                    entity["name"],
                    entity["id"],
                    describe_error(exc),
                )
                raise

            delay = _retry_delay(attempt, exc)
            logger.warning(
                "Fallo temporal al consultar %s (%s), intento %d/%d: %s. "
                "Retrying in %.2f second(s).",
                entity["name"],
                entity["id"],
                attempt,
                SCRAPE_MAX_ATTEMPTS,
                describe_error(exc),
                delay,
            )
            time.sleep(delay)

    raise RuntimeError("Scraper retry loop exited unexpectedly.")


def changed_rate_keys(
    entity: dict,
    previous_quote: dict | None,
    quote: dict,
) -> tuple[str, ...]:
    """Return commercial quote fields whose numeric values really changed."""

    if (
        entity.get("type") != "commercial_bank"
        or previous_quote is None
        or previous_quote.get("date") != quote.get("date")
    ):
        return ()

    changed = []
    for key in ("buy", "sell"):
        try:
            previous_value = Decimal(str(previous_quote.get(key)))
            current_value = Decimal(str(quote.get(key)))
        except (InvalidOperation, TypeError, ValueError):
            continue

        if (
            previous_value.is_finite()
            and current_value.is_finite()
            and previous_value != current_value
        ):
            changed.append(key)

    return tuple(changed)


def validate_configuration() -> bool:
    """Validate the basic project configuration."""

    logger.info("Validating scraper configuration...")

    if not isinstance(ENTITIES, (list, tuple)) or not ENTITIES:
        logger.error("Entities configuration must be a non-empty list.")
        return False

    if not isinstance(SOURCES, dict):
        logger.error("Sources configuration must be a dictionary.")
        return False

    entity_ids = []

    for index, entity in enumerate(ENTITIES):
        if not isinstance(entity, dict):
            logger.error(
                "Invalid entity configuration at position %d: "
                "expected a dictionary.",
                index,
            )
            return False

        entity_id = entity.get("id")
        entity_name = entity.get("name")
        entity_type = entity.get("type")

        if not isinstance(entity_id, str) or not entity_id.strip():
            logger.error(
                "Invalid entity ID at position %d.",
                index,
            )
            return False

        if not isinstance(entity_name, str) or not entity_name.strip():
            logger.error(
                "Invalid entity name for entity %s.",
                entity_id,
            )
            return False

        if entity_type not in VALID_ENTITY_TYPES:
            logger.error(
                "Invalid entity type for %s (%s).",
                entity_name,
                entity_id,
            )
            return False

        entity_ids.append(entity_id)

    if len(entity_ids) != len(set(entity_ids)):
        logger.error("Duplicate entity IDs detected.")
        return False

    for entity in ENTITIES:
        entity_id = entity["id"]
        entity_name = entity["name"]
        source = SOURCES.get(entity_id)

        if not isinstance(source, dict):
            logger.warning(
                "No valid data source configured for %s (%s).",
                entity_name,
                entity_id,
            )
            continue

        url = source.get("url")

        if not isinstance(url, str) or not url.strip():
            logger.warning(
                "No valid URL configured for %s (%s).",
                entity_name,
                entity_id,
            )
            continue

        logger.info(
            "Configuration found: %s (%s).",
            entity_name,
            entity_id,
        )

    return True


def process_quote(
    entity: dict,
    quote: dict,
    events: list[str] | None = None,
) -> bool:
    """
    Validate and save a quotation.

    A quote is successful only after it has been validated and saved.
    """

    entity_id = entity["id"]
    entity_name = entity["name"]

    logger.info(
        "Validating quotation for %s (%s)...",
        entity_name,
        entity_id,
    )

    is_valid, errors = validate_quote(entity, quote)

    if not is_valid:
        logger.error(
            "Quotation validation failed for %s (%s):",
            entity_name,
            entity_id,
        )

        for error in errors:
            logger.error("  - %s", error)
            if events is not None:
                events.append(f"Validación fallida: {error}")

        return False

    try:
        save_quote(entity, quote)

    except Exception as exc:
        logger.error(
            "No se pudo guardar la cotización de %s (%s): %s",
            entity_name,
            entity_id,
            describe_error(exc),
        )

        if events is not None:
            events.append(
                f"No se pudo guardar la cotización: {describe_error(exc)}"
            )

        return False

    if events is not None:
        events.append("Ejecutado correctamente")

    logger.log(
        SUCCESS_LEVEL,
        "Quotation successfully saved for %s (%s).",
        entity_name,
        entity_id,
    )

    return True


def log_execution_summary(
    processed: int,
    pending: int,
    failed: int,
    total: int,
    updated_today: int = 0,
    carried_forward: int = 0,
    continuity_failed: int = 0,
) -> None:
    """Display a summary of the scraping execution."""

    separator = "=" * 60

    logger.info(separator)
    logger.info("EXECUTION SUMMARY")
    logger.info(separator)

    logger.info("Total entities:           %d", total)
    logger.info("Successfully processed:   %d", processed)
    logger.info("Not implemented:          %d", pending)
    logger.info("Failed:                   %d", failed)
    logger.info("Updated today:            %d", updated_today)
    logger.info("Carried forward today:    %d", carried_forward)
    logger.info("Continuity failed:        %d", continuity_failed)

    logger.info(separator)

    if failed or continuity_failed:
        logger.error(
            "Execution finished with %d failure(s).",
            failed + continuity_failed,
        )

    elif pending:
        logger.warning(
            "Execution finished with %d scraper(s) not implemented.",
            pending,
        )

    else:
        logger.log(
            SUCCESS_LEVEL,
            "Execution completed successfully.",
        )


def main() -> int:
    """Run the scraper and return a failing status for incomplete runs."""

    separator = "=" * 60

    logger.info(separator)
    logger.info("USD EXCHANGE RATE SCRAPER")
    logger.info(separator)

    if not validate_configuration():
        logger.critical("Configuration validation failed.")
        return 1

    run_timestamp = datetime.now(TIMEZONE).strftime("%Y-%m-%d %H:%M:%S")
    logger.info("Configured entities: %d", len(ENTITIES))
    logger.info("-" * 60)

    processed_count = 0
    pending_count = 0
    failed_count = 0
    updated_today_count = 0
    carried_forward_count = 0
    continuity_failed_count = 0
    bank_reports = [
        {
            "name": entity["name"],
            "type": entity["type"],
            "events": [],
            "quote": None,
        }
        for entity in ENTITIES
    ]
    reports_by_entity = {
        entity["id"]: report
        for entity, report in zip(ENTITIES, bank_reports)
    }
    events_by_entity = {
        entity_id: report["events"]
        for entity_id, report in reports_by_entity.items()
    }

    for entity in ENTITIES:
        entity_id = entity["id"]
        entity_name = entity["name"]
        events = events_by_entity[entity_id]

        logger.info(
            "Processing entity: %s (%s)",
            entity_name,
            entity_id,
        )

        # Check whether a valid source is configured.
        source = SOURCES.get(entity_id)

        if (
            not isinstance(source, dict)
            or not isinstance(source.get("url"), str)
            or not source["url"].strip()
        ):
            logger.error(
                "Missing or invalid source configuration for %s (%s).",
                entity_name,
                entity_id,
            )

            failed_count += 1
            events.append("Configuración de fuente ausente o inválida")

        # Check whether an individual scraper is implemented.
        elif not has_scraper(entity_id):
            logger.warning(
                "[PENDING] %s (%s): scraper not implemented yet.",
                entity_name,
                entity_id,
            )

            pending_count += 1
            events.append("Scraper no implementado")

        else:
            # Retrieve and execute the entity-specific scraper.
            try:
                scraper = get_scraper(entity_id)

                logger.info(
                    "Fetching quotation from source for %s (%s)...",
                    entity_name,
                    entity_id,
                )

                quote = fetch_quote_with_retries(
                    scraper,
                    entity,
                    source,
                    events=events,
                )

            except Exception as exc:
                logger.error(
                    "No se pudo obtener la cotización de %s (%s): %s",
                    entity_name,
                    entity_id,
                    describe_error(exc),
                )

                failed_count += 1
                detail = (
                    ""
                    if events
                    else f": {describe_error(exc)}"
                )
                events.append(f"No se pudo obtener la cotización{detail}")

            else:
                # Validate and persist the quotation.
                try:
                    previous_quote = get_current_record(entity_id)
                    changed_keys = changed_rate_keys(
                        entity,
                        previous_quote,
                        quote,
                    )
                    changed_today = bool(changed_keys)
                    success = process_quote(entity, quote, events=events)

                except Exception as exc:
                    logger.error(
                        "Error al procesar la cotización de %s (%s): %s",
                        entity_name,
                        entity_id,
                        describe_error(exc),
                    )

                    failed_count += 1
                    events.append(
                        "Error al procesar la cotización: "
                        f"{describe_error(exc)}"
                    )

                else:
                    if success:
                        processed_count += 1
                        if changed_today:
                            updated_today_count += 1
                            changes = ", ".join(
                                f"{key}: {previous_quote[key]} → {quote[key]}"
                                for key in changed_keys
                            )
                            logger.log(
                                SUCCESS_LEVEL,
                                "[UPDATED] %s (%s) changed today: %s",
                                entity_name,
                                entity_id,
                                changes,
                            )
                    else:
                        failed_count += 1
                        if not events:
                            events.append(
                                "La cotización no pasó la validación "
                                "o no se pudo guardar"
                            )

        # Keep a quotation available for today even when the source fails,
        # returns an older quotation date, or is temporarily unavailable.
        try:
            if ensure_quote_for_today(entity):
                carried_forward_count += 1
                events.append(
                    "Continuidad: se reutilizó la última cotización conocida"
                )

        except Exception as exc:
            logger.error(
                "No se pudo mantener una cotización para hoy de %s (%s): %s",
                entity_name,
                entity_id,
                describe_error(exc),
            )

            continuity_failed_count += 1
            events.append(
                "No se pudo mantener una cotización para hoy: "
                f"{describe_error(exc)}"
            )

        try:
            current_record = get_current_record(entity_id)
        except Exception:
            current_record = None

        if isinstance(current_record, dict):
            reports_by_entity[entity_id]["quote"] = current_record

    log_execution_summary(
        processed=processed_count,
        pending=pending_count,
        failed=failed_count,
        total=len(ENTITIES),
        updated_today=updated_today_count,
        carried_forward=carried_forward_count,
        continuity_failed=continuity_failed_count,
    )

    try:
        notifications.notify_run(run_timestamp, bank_reports)
    except Exception as exc:
        logger.error(
            "No se pudo enviar el aviso de Telegram: %s",
            describe_error(exc),
        )

    return (
        1
        if failed_count or pending_count or continuity_failed_count
        else 0
    )


if __name__ == "__main__":
    raise SystemExit(main())
