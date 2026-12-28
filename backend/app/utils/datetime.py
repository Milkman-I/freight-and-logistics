from datetime import UTC, datetime


def ensure_utc(value: datetime) -> datetime:
    """Normalize a naive or timezone-aware datetime into UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def parse_iso_datetime(raw: object) -> datetime | None:
    """Safely parse an ISO-8601 string or datetime into UTC, returning None if invalid."""
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return ensure_utc(raw)
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        parsed = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return ensure_utc(parsed)


def is_older_event(incoming: datetime | None, existing: datetime | None) -> bool:
    """Return True when both timestamps exist and incoming is strictly older than existing."""
    if incoming is None or existing is None:
        return False
    return ensure_utc(incoming) < ensure_utc(existing)
