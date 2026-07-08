-- Схема базы данных рыбного завода
-- MVP: упаковка, весы, баланс смены

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- Смены
CREATE TABLE IF NOT EXISTS shifts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    ended_at    TEXT,
    status      TEXT    NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    operator    TEXT,
    closed_by   TEXT
);

-- Ящики
CREATE TABLE IF NOT EXISTS boxes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    shift_id       INTEGER NOT NULL REFERENCES shifts(id),
    workstation_id INTEGER NOT NULL,
    store          TEXT,
    created_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    closed_at      TEXT,
    status         TEXT    NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    total_weight   REAL    NOT NULL DEFAULT 0.0,
    package_count  INTEGER NOT NULL DEFAULT 0
);

-- Упаковки (пакеты с рыбой)
CREATE TABLE IF NOT EXISTS packages (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    box_id         INTEGER NOT NULL REFERENCES boxes(id),
    barcode        TEXT    NOT NULL,
    weight         REAL    NOT NULL,
    scanned_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    workstation_id INTEGER NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_packages_barcode ON packages(barcode);

-- Показания весов
CREATE TABLE IF NOT EXISTS scale_readings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    scale_id    INTEGER NOT NULL,
    weight      REAL    NOT NULL,
    recorded_at TEXT    NOT NULL DEFAULT (datetime('now')),
    shift_id    INTEGER NOT NULL REFERENCES shifts(id)
);

CREATE INDEX IF NOT EXISTS idx_scale_readings_shift ON scale_readings(shift_id);

-- Баланс смены
CREATE TABLE IF NOT EXISTS shift_balance (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    shift_id            INTEGER NOT NULL UNIQUE REFERENCES shifts(id),
    total_scale_weight  REAL    NOT NULL DEFAULT 0.0,
    total_packed_weight REAL    NOT NULL DEFAULT 0.0,
    line_remainder      REAL    NOT NULL DEFAULT 0.0,
    difference          REAL    GENERATED ALWAYS AS
                            (total_scale_weight - total_packed_weight - line_remainder) VIRTUAL,
    calculated_at       TEXT    NOT NULL DEFAULT (datetime('now'))
);
