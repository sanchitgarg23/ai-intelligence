CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT NOT NULL, price_cents INTEGER NOT NULL,
                       quarantined BOOLEAN NOT NULL DEFAULT FALSE);
CREATE TABLE stock (product_id INTEGER PRIMARY KEY REFERENCES products(id), quantity BIGINT NOT NULL CHECK (quantity >= 0),
                    packaging TEXT NOT NULL DEFAULT '{"units_per_pack": 1}');
CREATE TABLE reservations (order_id TEXT PRIMARY KEY, items JSONB NOT NULL, released BOOLEAN NOT NULL DEFAULT FALSE);
CREATE TABLE orders (id TEXT PRIMARY KEY, customer TEXT NOT NULL, total_cents INTEGER NOT NULL, status TEXT NOT NULL,
                     request_id TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE payments (id BIGSERIAL PRIMARY KEY, order_id TEXT NOT NULL, amount_cents INTEGER NOT NULL,
                       status TEXT NOT NULL, provider TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now());

INSERT INTO products (id, name, price_cents) SELECT n, 'Product ' || n, 199 + (n * 137) % 4800 FROM generate_series(1, 20) AS n;
INSERT INTO stock (product_id, quantity) SELECT id, 10000000 FROM products;

-- The next three functions stand in for expensive work (rating calculations, warehouse choice).
-- They wait a fixed time, so the shop has the same capacity on a fast and on a slow laptop.
CREATE FUNCTION all_product_ratings() RETURNS TABLE (product_id INTEGER, rating FLOAT) LANGUAGE plpgsql AS $$
BEGIN
  PERFORM pg_sleep(1.4);
  RETURN QUERY SELECT p.id, (30 + (p.id * 7) % 20) / 10.0::float FROM products p;
END $$;

CREATE FUNCTION product_rating(wanted INTEGER) RETURNS FLOAT LANGUAGE plpgsql AS $$
BEGIN
  PERFORM pg_sleep(0.12);
  RETURN (30 + (wanted * 7) % 20) / 10.0::float;
END $$;

CREATE FUNCTION allocate_warehouse() RETURNS INTEGER LANGUAGE plpgsql AS $$
BEGIN
  PERFORM pg_sleep(0.15);
  RETURN 1;
END $$;
