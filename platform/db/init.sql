CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT NOT NULL, price_cents INTEGER NOT NULL);
CREATE TABLE stock (product_id INTEGER PRIMARY KEY REFERENCES products(id), quantity BIGINT NOT NULL CHECK (quantity >= 0));
CREATE TABLE reservations (order_id TEXT PRIMARY KEY, items JSONB NOT NULL, released BOOLEAN NOT NULL DEFAULT FALSE);
CREATE TABLE orders (id TEXT PRIMARY KEY, customer TEXT NOT NULL, total_cents INTEGER NOT NULL, status TEXT NOT NULL,
                     request_id TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE payments (id BIGSERIAL PRIMARY KEY, order_id TEXT NOT NULL, amount_cents INTEGER NOT NULL,
                       status TEXT NOT NULL, provider TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now());

INSERT INTO products SELECT n, 'Product ' || n, 199 + (n * 137) % 4800 FROM generate_series(1, 20) AS n;
INSERT INTO stock SELECT id, 10000000 FROM products;
