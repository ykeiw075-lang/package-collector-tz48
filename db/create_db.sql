PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS shipment (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    code       TEXT NOT NULL UNIQUE,
    date       TEXT NOT NULL,
    recipient  TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS file (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    shipment_id INTEGER NOT NULL REFERENCES shipment(id),
    code        TEXT NOT NULL,
    size_mb     INTEGER NOT NULL CHECK(size_mb > 0),
    position    INTEGER NOT NULL,
    UNIQUE(shipment_id, code)
);

CREATE TABLE IF NOT EXISTS plan (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    shipment_id INTEGER NOT NULL REFERENCES shipment(id),
    number      INTEGER NOT NULL,
    state       TEXT NOT NULL CHECK(state IN ('prepared','sent','confirmed','cancelled')),
    algorithm   TEXT NOT NULL DEFAULT 'v1'
);

CREATE TABLE IF NOT EXISTS package (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    code       TEXT NOT NULL UNIQUE,
    plan_id    INTEGER NOT NULL REFERENCES plan(id),
    status     TEXT NOT NULL CHECK(status IN ('prepared','sent','confirmed','cancelled')),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS package_item (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    package_id INTEGER NOT NULL REFERENCES package(id),
    file_id    INTEGER NOT NULL REFERENCES file(id),
    position   INTEGER NOT NULL,
    UNIQUE(package_id, file_id)
);

CREATE TABLE IF NOT EXISTS receipt (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    package_id INTEGER NOT NULL REFERENCES package(id),
    moment     TEXT NOT NULL,
    result     TEXT NOT NULL CHECK(result IN ('ok','fail')),
    reason     TEXT
);

CREATE TABLE IF NOT EXISTS event (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    moment      TEXT NOT NULL,
    user_name   TEXT NOT NULL,
    object_type TEXT NOT NULL,
    object_id   INTEGER NOT NULL,
    old_state   TEXT,
    new_state   TEXT,
    reason      TEXT,
    command_id  TEXT
);

CREATE TABLE IF NOT EXISTS command (
    id         TEXT PRIMARY KEY,
    kind       TEXT NOT NULL,
    payload    TEXT,
    result     TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_event_object ON event(object_type, object_id);
CREATE INDEX IF NOT EXISTS idx_package_plan ON package(plan_id);
CREATE INDEX IF NOT EXISTS idx_file_shipment ON file(shipment_id);

CREATE TABLE IF NOT EXISTS import_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    filename   TEXT NOT NULL,
    author     TEXT NOT NULL,
    accepted   INTEGER NOT NULL DEFAULT 0,
    skipped    INTEGER NOT NULL DEFAULT 0,
    reason     TEXT,
    moment     TEXT NOT NULL
);