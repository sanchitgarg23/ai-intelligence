"""What the pretend customers buy. A seeded generator gives the same sequence every run."""
import random
from typing import Any

PRODUCT_IDS = list(range(1, 21))
# A few products are much more popular than the rest, as in a real shop.
POPULARITY = [1 / rank for rank in range(1, len(PRODUCT_IDS) + 1)]
CUSTOMERS = ["Asha", "Ben", "Chen", "Divya", "Elena", "Farid", "Grace", "Hugo", "Isha", "Jonas"]


def next_checkout(rng: random.Random, available: set[int] | None = None) -> dict[str, Any]:
    """Customers only buy what the shop currently lists."""
    listed = [(p, w) for p, w in zip(PRODUCT_IDS, POPULARITY) if not available or p in available]
    ids, weights = zip(*listed)
    products = rng.choices(ids, weights=weights, k=rng.randint(1, 3))
    return {
        "customer": rng.choice(CUSTOMERS),
        "items": [{"product_id": p, "quantity": rng.randint(1, 3)} for p in dict.fromkeys(products)],
    }


def next_delay(rng: random.Random, per_second: float) -> float:
    """Time until the next customer. Random gaps (a Poisson process) look like real traffic."""
    return min(rng.expovariate(per_second), 5 / per_second)
