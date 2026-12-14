"""Per-visitor daily limit for the AI chat.

One visitor can send a few messages a day. The count lives in a small JSON file
on the server, so a page reload does not reset it. The file is in
``outputs/``, which is not in git.

The limit protects the shared daily quota of the AI provider. It is not a
security control: a visitor can clear their browser and get a new id.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
import threading
from pathlib import Path

DAILY_LIMIT = 10
KEEP_DAYS = 3  # drop older days, so the file stays small

_LOCK = threading.Lock()


def store_path(path: str | Path | None = None) -> Path:
    if path:
        return Path(path)
    return Path(__file__).resolve().parent / "outputs" / "ai_usage.json"


def today(now: dt.date | None = None) -> str:
    return (now or dt.date.today()).isoformat()


def read(path: str | Path | None = None) -> dict:
    """The whole store: {"YYYY-MM-DD": {"visitor": count}}."""
    try:
        data = json.loads(store_path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(store: dict, path: str | Path | None = None) -> None:
    target = store_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    stamps = []
    for day in store:
        try:
            stamps.append(dt.date.fromisoformat(day))
        except (TypeError, ValueError):
            pass
    base = max(stamps) if stamps else dt.date.today()
    keep = {(base - dt.timedelta(days=i)).isoformat() for i in range(KEEP_DAYS)}
    clean = {day: counts for day, counts in store.items() if day in keep}
    # Write to a temp file first, so a crash cannot leave a half-written file.
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(clean, handle)
        os.replace(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def used(visitor: str, day: str | None = None, path: str | Path | None = None) -> int:
    """How many messages this visitor has sent today."""
    entry = read(path).get(day or today(), {})
    try:
        return int(entry.get(visitor, 0))
    except (AttributeError, TypeError, ValueError):
        return 0


def status(visitor: str, limit: int = DAILY_LIMIT, day: str | None = None,
           path: str | Path | None = None) -> dict:
    """What is left, without using a message."""
    day = day or today()
    count = used(visitor, day, path)
    return {
        "allowed": count < limit,
        "used": count,
        "limit": limit,
        "remaining": max(limit - count, 0),
        "day": day,
    }


def take(visitor: str, limit: int = DAILY_LIMIT, day: str | None = None,
         path: str | Path | None = None) -> dict:
    """Use one message. Returns the same fields as status()."""
    day = day or today()
    with _LOCK:
        store = read(path)
        counts = store.get(day)
        if not isinstance(counts, dict):
            counts = {}
        count = 0
        try:
            count = int(counts.get(visitor, 0))
        except (TypeError, ValueError):
            count = 0
        if count >= limit:
            return {
                "allowed": False,
                "used": count,
                "limit": limit,
                "remaining": 0,
                "day": day,
            }
        counts[visitor] = count + 1
        store[day] = counts
        _write(store, path)
        return {
            "allowed": True,
            "used": count + 1,
            "limit": limit,
            "remaining": max(limit - (count + 1), 0),
            "day": day,
        }


def limit_message(result: dict) -> str:
    """The friendly text shown when the visitor is out of messages."""
    limit = result.get("limit", DAILY_LIMIT)
    return (
        f"You have used all {limit} AI messages for today. The limit resets "
        "tomorrow. The numbers, the score card, the DCF and the backtest still "
        "work without the AI."
    )
