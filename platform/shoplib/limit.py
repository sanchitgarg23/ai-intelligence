"""A token bucket: each request takes a token, and tokens refill at a steady rate."""
import time
from collections.abc import Callable


class TokenBucket:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.tokens = 0.0
        self.rate: float | None = None
        self.updated = clock()

    def allow(self, per_second: float | None) -> bool:
        if not per_second:
            self.rate = None
            return True
        now = self.clock()
        if self.rate != per_second:
            self.rate, self.tokens = per_second, per_second
        self.tokens = min(per_second, self.tokens + (now - self.updated) * per_second)
        self.updated = now
        if self.tokens < 1:
            return False
        self.tokens -= 1
        return True
