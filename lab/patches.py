"""Code changes the lab releases into shop-repo: harmful ones and harmless ones."""
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Patch:
    service: str
    file: str
    edits: tuple[tuple[str, str], ...]
    message: str  # what a normal developer would write; it must not give anything away

    def apply(self, repo: Path) -> None:
        path = repo / self.service / self.file
        text = path.read_text(encoding="utf-8")
        for old, new in self.edits:
            if text.count(old) != 1:
                raise RuntimeError(f"cannot change {self.service}/{self.file}: expected text not found once")
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8", newline="\n")


HARMLESS = (
    Patch("shop", "settings.py", (("PRODUCT_REFRESH_SECONDS = 10", "PRODUCT_REFRESH_SECONDS = 12"),),
          "Adjust product list refresh interval"),
    Patch("shop", "settings.py", (("DOWNSTREAM_TIMEOUT_SECONDS = 3.0", "DOWNSTREAM_TIMEOUT_SECONDS = 3.2"),),
          "Tune downstream call settings"),
    Patch("shop", "checkout.py", (('"checkout started"', '"checkout received"'),), "Rename a checkout log event"),
    Patch("inventory", "main.py", (('"stock reserved", order_id', '"stock reserved for order", order_id'),),
          "Clarify reservation log message"),
    Patch("inventory", "settings.py", (("LOCK_WAIT_LIMIT_SECONDS = 10", "LOCK_WAIT_LIMIT_SECONDS = 12"),),
          "Update inventory configuration"),
    Patch("payments", "charge.py", (('"payment approved"', '"payment approved by provider"'),),
          "Improve payment log wording"),
    Patch("payments", "settings.py", (('(no secrets)."""', '(no secrets). One set per environment."""'),),
          "Document payments configuration"),
)

_INSERT = '''            await conn.execute(
                "INSERT INTO payments (order_id, amount_cents, status, provider) VALUES ($1, $2, $3, $4)",
                order_id, amount_cents, status, self.provider)
'''

KEEP_CONNECTIONS = Patch("payments", "main.py", ((
    "        async with self.pool.acquire(timeout=ACQUIRE_TIMEOUT_SECONDS) as conn:\n" + _INSERT,
    "        conn = await self.pool.acquire(timeout=ACQUIRE_TIMEOUT_SECONDS)\n"
    "        try:\n" + _INSERT +
    "        except Exception:\n"
    "            await self.pool.release(conn)\n"
    "            raise\n"),), "Simplify payment record persistence")

QUERY_PER_PRODUCT = Patch("shop", "catalog.py", ((
    "    return await cached_products(cache, pool, ttl, logger)\n",
    "    products = await cached_products(cache, pool, ttl, logger)\n"
    "    async with pool.acquire(timeout=3) as conn:\n"
    "        for product in products:\n"
    '            product["rating"] = await conn.fetchval("SELECT product_rating($1)", product["id"])\n'
    "    return products\n"),), "Show up-to-date ratings in the product list")

SHORT_TIMEOUT = Patch("payments", "settings.py", ((
    "PROVIDER_TIMEOUT_SECONDS = 2.0", "PROVIDER_TIMEOUT_SECONDS = 0.015"),), "Tidy payments configuration")

WRONG_ADDRESS = Patch("shop", "settings.py", ((
    'INVENTORY_URL = "http://inventory:8000"', 'INVENTORY_URL = "http://inventory-service:8000"'),),
    "Align internal service naming")

GROWING_MEMORY = Patch("inventory", "main.py", (
    ('logger = setup_logging("inventory")\n',
     'logger = setup_logging("inventory")\nrecent_requests: list[bytes] = []  # kept to help with debugging\n'),
    ('async def reserve(request: ReserveRequest) -> JSONResponse:\n',
     'async def reserve(request: ReserveRequest) -> JSONResponse:\n'
     '    recent_requests.append(request.model_dump_json().encode().ljust(1_000_000))\n'),
), "Keep recent reservation requests for debugging")
