"""Request rate limits and the shared daily Spoonacular budget."""
import threading
import time
from collections import defaultdict, deque

from backend.config import SPOONACULAR_DAILY_POINTS
from db.models import DailyUsage, SessionLocal, utcnow


class RateLimiter:
    """Sliding window held in memory, so it applies per server process."""

    def __init__(self, limit: int, seconds: int):
        self.limit, self.seconds = limit, seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 10_000:
                self._hits = defaultdict(
                    deque, {k: v for k, v in self._hits.items() if v[-1] > now - self.seconds}
                )
            hits = self._hits[key]
            while hits and hits[0] <= now - self.seconds:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


_usage_lock = threading.Lock()


def budget_left() -> bool:
    with SessionLocal() as db:
        usage = db.get(DailyUsage, utcnow().date().isoformat())
        return usage is None or usage.points < SPOONACULAR_DAILY_POINTS


def record_usage(request_points: float, used_today: float = 0) -> None:
    """Add a call's cost, trusting Spoonacular's own daily total when it is higher."""
    with _usage_lock, SessionLocal() as db:
        day = utcnow().date().isoformat()
        usage = db.get(DailyUsage, day)
        if usage is None:
            usage = DailyUsage(day=day, points=0)
            db.add(usage)
        usage.points = max(usage.points + request_points, used_today)
        db.commit()
