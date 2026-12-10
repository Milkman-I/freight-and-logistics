from datetime import datetime


def is_older_event(occurred_at: str | None, last_event_at: str | None) -> bool:
    """Return True if occurred_at is strictly older than last_event_at."""
    if not occurred_at or not last_event_at:
        return False
    try:
        return datetime.fromisoformat(occurred_at) < datetime.fromisoformat(last_event_at)
    except (ValueError, TypeError):
        return False
