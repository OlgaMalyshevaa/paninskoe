from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from db.database import get_connection


# ---------------------------------------------------------------------------
# Dataclasses (plain Python — без ORM)
# ---------------------------------------------------------------------------

@dataclass
class Shift:
    id: int
    started_at: str
    ended_at: Optional[str]
    status: str
    operator: Optional[str]
    closed_by: Optional[str] = None


@dataclass
class Box:
    id: int
    shift_id: int
    workstation_id: int
    store: Optional[str]
    created_at: str
    closed_at: Optional[str]
    status: str
    total_weight: float
    package_count: int


@dataclass
class Package:
    id: int
    box_id: int
    barcode: str
    weight: float
    scanned_at: str
    workstation_id: int


@dataclass
class ScaleReading:
    id: int
    scale_id: int
    weight: float
    recorded_at: str
    shift_id: int


@dataclass
class ShiftBalance:
    id: int
    shift_id: int
    total_scale_weight: float
    total_packed_weight: float
    line_remainder: float
    difference: float
    calculated_at: str


# ---------------------------------------------------------------------------
# Shifts
# ---------------------------------------------------------------------------

def open_shift(operator: Optional[str] = None) -> Shift:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO shifts (operator) VALUES (?)", (operator,)
        )
        shift_id = cur.lastrowid
    return get_shift(shift_id)


def close_shift(shift_id: int, closed_by: Optional[str] = None) -> Shift:
    with get_connection() as conn:
        conn.execute(
            "UPDATE shifts SET status = 'closed', ended_at = datetime('now'), closed_by = ? WHERE id = ?",
            (closed_by, shift_id),
        )
    return get_shift(shift_id)


def reopen_shift(shift_id: int) -> Shift:
    with get_connection() as conn:
        conn.execute(
            "UPDATE shifts SET status = 'open', ended_at = NULL WHERE id = ?",
            (shift_id,),
        )
        conn.execute("DELETE FROM shift_balance WHERE shift_id = ?", (shift_id,))
    return get_shift(shift_id)


def get_shift(shift_id: int) -> Optional[Shift]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM shifts WHERE id = ?", (shift_id,)).fetchone()
    return _row_to_shift(row) if row else None


def get_open_shift() -> Optional[Shift]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM shifts WHERE status = 'open' ORDER BY id DESC LIMIT 1"
        ).fetchone()
    return _row_to_shift(row) if row else None


def _row_to_shift(row: sqlite3.Row) -> Shift:
    return Shift(**dict(row))


# ---------------------------------------------------------------------------
# Boxes
# ---------------------------------------------------------------------------

def create_box(shift_id: int, workstation_id: int, store: Optional[str] = None) -> Box:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO boxes (shift_id, workstation_id, store) VALUES (?, ?, ?)",
            (shift_id, workstation_id, store),
        )
        box_id = cur.lastrowid
    return get_box(box_id)


def get_box(box_id: int) -> Optional[Box]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM boxes WHERE id = ?", (box_id,)).fetchone()
    return _row_to_box(row) if row else None


def get_open_box(workstation_id: int) -> Optional[Box]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM boxes WHERE workstation_id = ? AND status = 'open' ORDER BY id DESC LIMIT 1",
            (workstation_id,),
        ).fetchone()
    return _row_to_box(row) if row else None


def close_box(box_id: int) -> Box:
    with get_connection() as conn:
        conn.execute(
            "UPDATE boxes SET status = 'closed', closed_at = datetime('now') WHERE id = ?",
            (box_id,),
        )
    return get_box(box_id)


def reopen_box(box_id: int) -> Box:
    with get_connection() as conn:
        conn.execute(
            "UPDATE boxes SET status = 'open', closed_at = NULL WHERE id = ?",
            (box_id,),
        )
    return get_box(box_id)


def _update_box_totals(conn: sqlite3.Connection, box_id: int) -> None:
    conn.execute(
        """UPDATE boxes
           SET total_weight  = (SELECT COALESCE(SUM(weight), 0) FROM packages WHERE box_id = ?),
               package_count = (SELECT COUNT(*) FROM packages WHERE box_id = ?)
           WHERE id = ?""",
        (box_id, box_id, box_id),
    )


def _row_to_box(row: sqlite3.Row) -> Box:
    return Box(**dict(row))


# ---------------------------------------------------------------------------
# Packages
# ---------------------------------------------------------------------------

def add_package(box_id: int, barcode: str, weight: float, workstation_id: int) -> Package:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO packages (box_id, barcode, weight, workstation_id) VALUES (?, ?, ?, ?)",
            (box_id, barcode, weight, workstation_id),
        )
        pkg_id = cur.lastrowid
        _update_box_totals(conn, box_id)
    return get_package(pkg_id)


def get_package(package_id: int) -> Optional[Package]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM packages WHERE id = ?", (package_id,)).fetchone()
    return _row_to_package(row) if row else None


def get_packages_in_box(box_id: int) -> list[Package]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM packages WHERE box_id = ? ORDER BY scanned_at", (box_id,)
        ).fetchall()
    return [_row_to_package(r) for r in rows]


def remove_package(package_id: int) -> None:
    pkg = get_package(package_id)
    if pkg is None:
        raise ValueError(f"Упаковка {package_id} не найдена")
    with get_connection() as conn:
        conn.execute("DELETE FROM packages WHERE id = ?", (package_id,))
        _update_box_totals(conn, pkg.box_id)


def barcode_exists(barcode: str) -> bool:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM packages WHERE barcode = ?", (barcode,)
        ).fetchone()
    return row is not None


def _row_to_package(row: sqlite3.Row) -> Package:
    return Package(**dict(row))


# ---------------------------------------------------------------------------
# Scale readings
# ---------------------------------------------------------------------------

def add_scale_reading(scale_id: int, weight: float, shift_id: int) -> ScaleReading:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO scale_readings (scale_id, weight, shift_id) VALUES (?, ?, ?)",
            (scale_id, weight, shift_id),
        )
        row = conn.execute(
            "SELECT * FROM scale_readings WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
    return ScaleReading(**dict(row))


def get_total_scale_weight(shift_id: int) -> float:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COALESCE(MAX(weight), 0) FROM scale_readings WHERE shift_id = ? AND scale_id = 1",
            (shift_id,),
        ).fetchone()
    return row[0]


# ---------------------------------------------------------------------------
# Shift balance
# ---------------------------------------------------------------------------

def calculate_shift_balance(shift_id: int, line_remainder: float = 0.0) -> ShiftBalance:
    with get_connection() as conn:
        scale_row = conn.execute(
            "SELECT COALESCE(SUM(weight), 0) FROM scale_readings WHERE shift_id = ?",
            (shift_id,),
        ).fetchone()
        packed_row = conn.execute(
            """SELECT COALESCE(SUM(p.weight), 0)
               FROM packages p
               JOIN boxes b ON p.box_id = b.id
               WHERE b.shift_id = ?""",
            (shift_id,),
        ).fetchone()

        total_scale = scale_row[0]
        total_packed = packed_row[0]

        conn.execute(
            """INSERT INTO shift_balance
                   (shift_id, total_scale_weight, total_packed_weight, line_remainder)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(shift_id) DO UPDATE SET
                   total_scale_weight  = excluded.total_scale_weight,
                   total_packed_weight = excluded.total_packed_weight,
                   line_remainder      = excluded.line_remainder,
                   calculated_at       = datetime('now')""",
            (shift_id, total_scale, total_packed, line_remainder),
        )

        row = conn.execute(
            "SELECT * FROM shift_balance WHERE shift_id = ?", (shift_id,)
        ).fetchone()

    return ShiftBalance(**dict(row))
