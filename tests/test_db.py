import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from db.database import init_db, DB_PATH
from db import models


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    test_db = tmp_path / "test.db"
    monkeypatch.setattr("db.database.DB_PATH", test_db)
    import db.models as m
    import db.database as d
    monkeypatch.setattr(d, "DB_PATH", test_db)
    monkeypatch.setattr(m, "get_connection", d.get_connection)
    init_db()
    yield


def test_open_and_close_shift():
    shift = models.open_shift(operator="Иван")
    assert shift.status == "open"
    assert shift.operator == "Иван"

    closed = models.close_shift(shift.id)
    assert closed.status == "closed"
    assert closed.ended_at is not None


def test_get_open_shift():
    assert models.get_open_shift() is None
    shift = models.open_shift()
    found = models.get_open_shift()
    assert found.id == shift.id


def test_create_and_close_box():
    shift = models.open_shift()
    box = models.create_box(shift_id=shift.id, workstation_id=1)
    assert box.status == "open"
    assert box.total_weight == 0.0
    assert box.package_count == 0

    closed = models.close_box(box.id)
    assert closed.status == "closed"


def test_add_package_updates_box():
    shift = models.open_shift()
    box = models.create_box(shift_id=shift.id, workstation_id=1)

    models.add_package(box.id, barcode="BC001", weight=1.5, workstation_id=1)
    models.add_package(box.id, barcode="BC002", weight=2.3, workstation_id=1)

    updated = models.get_box(box.id)
    assert updated.package_count == 2
    assert abs(updated.total_weight - 3.8) < 0.001


def test_duplicate_barcode_raises():
    shift = models.open_shift()
    box = models.create_box(shift_id=shift.id, workstation_id=1)
    models.add_package(box.id, barcode="DUPE", weight=1.0, workstation_id=1)

    with pytest.raises(Exception):
        models.add_package(box.id, barcode="DUPE", weight=1.0, workstation_id=1)


def test_barcode_exists():
    shift = models.open_shift()
    box = models.create_box(shift_id=shift.id, workstation_id=1)
    assert not models.barcode_exists("NEW123")
    models.add_package(box.id, barcode="NEW123", weight=1.0, workstation_id=1)
    assert models.barcode_exists("NEW123")


def test_shift_balance():
    shift = models.open_shift()
    box = models.create_box(shift_id=shift.id, workstation_id=1)
    models.add_package(box.id, barcode="P1", weight=2.0, workstation_id=1)
    models.add_package(box.id, barcode="P2", weight=3.0, workstation_id=1)

    models.add_scale_reading(scale_id=1, weight=10.0, shift_id=shift.id)

    balance = models.calculate_shift_balance(shift_id=shift.id, line_remainder=1.5)
    assert balance.total_packed_weight == 5.0
    assert balance.total_scale_weight == 10.0
    assert balance.line_remainder == 1.5
    assert abs(balance.difference - 3.5) < 0.001
