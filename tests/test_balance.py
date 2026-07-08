import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from unittest.mock import patch

from db.database import init_db
import db.database as d
import db.models as m
from logic.shift_balance import close_shift_with_balance, get_shift_balance


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    test_db = tmp_path / "test.db"
    monkeypatch.setattr(d, "DB_PATH", test_db)
    monkeypatch.setattr(m, "get_connection", d.get_connection)
    import logic.shift_balance as sb
    monkeypatch.setattr(sb, "_get_open_boxes", lambda shift_id: _get_open_boxes_real(shift_id))
    monkeypatch.setattr(sb, "_fetch_balance", lambda shift_id: _fetch_balance_real(shift_id))
    init_db()
    yield


def _get_open_boxes_real(shift_id):
    with d.get_connection() as conn:
        return conn.execute(
            "SELECT id FROM boxes WHERE shift_id = ? AND status = 'open'", (shift_id,)
        ).fetchall()


def _fetch_balance_real(shift_id):
    with d.get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM shift_balance WHERE shift_id = ?", (shift_id,)
        ).fetchone()
    return m.ShiftBalance(**dict(row)) if row else None


def test_close_shift_calculates_balance():
    shift = m.open_shift()
    box = m.create_box(shift_id=shift.id, workstation_id=1)
    m.add_package(box.id, barcode="P1", weight=2.0, workstation_id=1)
    m.add_package(box.id, barcode="P2", weight=3.0, workstation_id=1)
    m.close_box(box.id)

    m.add_scale_reading(scale_id=1, weight=6.0, shift_id=shift.id)

    closed_shift, balance = close_shift_with_balance(line_remainder=0.5)

    assert closed_shift.status == "closed"
    assert balance.total_packed_weight == 5.0
    assert balance.total_scale_weight == 6.0
    assert balance.line_remainder == 0.5
    assert abs(balance.difference - 0.5) < 0.001


def test_close_shift_no_open_shift_raises():
    with pytest.raises(RuntimeError, match="Нет активной смены"):
        close_shift_with_balance()


def test_close_shift_with_open_boxes_raises():
    shift = m.open_shift()
    m.create_box(shift_id=shift.id, workstation_id=1)  # не закрыт

    with pytest.raises(RuntimeError, match="незакрытые ящики"):
        close_shift_with_balance()


def test_get_shift_balance():
    shift = m.open_shift()
    box = m.create_box(shift_id=shift.id, workstation_id=1)
    m.add_package(box.id, barcode="P1", weight=1.0, workstation_id=1)
    m.close_box(box.id)

    close_shift_with_balance(line_remainder=0.0)
    balance = get_shift_balance(shift.id)

    assert balance.shift_id == shift.id
    assert balance.total_packed_weight == 1.0


def test_get_shift_balance_not_calculated_raises():
    shift = m.open_shift()
    with pytest.raises(RuntimeError, match="не рассчитан"):
        get_shift_balance(shift.id)
