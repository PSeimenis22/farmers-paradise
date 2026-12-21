-- Farmer's Paradise database (SQLite)
-- Created automatically by init_db() in app.py the first time the app runs.

DROP TABLE IF EXISTS favourites;
DROP TABLE IF EXISTS reviews;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,            -- never the real password
    role          TEXT NOT NULL CHECK (role IN ('admin', 'producer', 'member', 'transporter')),
    blocked       INTEGER NOT NULL DEFAULT 0,
    address       TEXT,                     -- members: delivery address
    -- producers only
    farm_name     TEXT,
    specialty     TEXT,                     -- e.g. "Extra virgin olive oil"
    description   TEXT,
    location      TEXT,
    lat           REAL,
    lng           REAL,
    image         TEXT,                     -- path inside /static
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE products (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    producer_id INTEGER NOT NULL,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL,
    description TEXT,
    price       REAL NOT NULL CHECK (price > 0),
    unit        TEXT NOT NULL,              -- kg, jar, L, bunch ...
    stock       INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0),
    image       TEXT,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (producer_id) REFERENCES users(id)
);

-- one order = one member buying from one producer
CREATE TABLE orders (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id      INTEGER NOT NULL,
    producer_id    INTEGER NOT NULL,
    transporter_id INTEGER,
    status         TEXT NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending', 'ready', 'picked_up', 'delivered')),
    address        TEXT NOT NULL,
    total          REAL NOT NULL,
    created_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (member_id) REFERENCES users(id),
    FOREIGN KEY (producer_id) REFERENCES users(id),
    FOREIGN KEY (transporter_id) REFERENCES users(id)
);

CREATE TABLE order_items (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id   INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    quantity   INTEGER NOT NULL CHECK (quantity > 0),
    price      REAL NOT NULL,               -- price at the time of the order
    FOREIGN KEY (order_id) REFERENCES orders(id),
    FOREIGN KEY (product_id) REFERENCES products(id)
);

CREATE TABLE reviews (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id   INTEGER NOT NULL,
    producer_id INTEGER NOT NULL,
    rating      INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment     TEXT,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (member_id, producer_id),         -- one review per farm
    FOREIGN KEY (member_id) REFERENCES users(id),
    FOREIGN KEY (producer_id) REFERENCES users(id)
);

CREATE TABLE favourites (
    member_id   INTEGER NOT NULL,
    producer_id INTEGER NOT NULL,
    PRIMARY KEY (member_id, producer_id),
    FOREIGN KEY (member_id) REFERENCES users(id),
    FOREIGN KEY (producer_id) REFERENCES users(id)
);
