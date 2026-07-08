import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from unittest.mock import patch

from db.database import init_db
import db.database as d
import db.models as m
from logic.packing import PackingConfig, scan_barcode, close_box


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    test_db = tmp_path / "test.db"
    monkeypatch.setattr(d, "DB_PATH", test_db)
    monkeypatch.setattr(m, "get_connection", d.get_connection)
    init_db()
    yield


def _mock_weight(weight: float):
    return patch("logic.packing.parse_weight", return_value=weight)


# --- режим free ---

def test_free_scan_adds_package():
    m.open_shift()
    with _mock_weight(1.5):
        result = scan_barcode("BC001", workstation_id=1, config=PackingConfig())

    assert result.accepted is True
    assert result.package.weight == 1.5
    assert result.box.total_weight == 1.5
    assert result.box_ready is False


def test_free_scan_accumulates_weight():
    m.open_shift()
    with _mock_weight(1.0):
        scan_barcode("BC001", workstation_id=1, config=PackingConfig())
    with _mock_weight(2.0):
        result = scan_barcode("BC002", workstation_id=1, config=PackingConfig())

    assert result.box.total_weight == 3.0
    assert result.box.package_count == 2


def test_duplicate_barcode_raises():
    m.open_shift()
    with _mock_weight(1.0):
        scan_barcode("DUPE", workstation_id=1, config=PackingConfig())
    with _mock_weight(1.0):
        with pytest.raises(ValueError, match="уже отсканирован"):
            scan_barcode("DUPE", workstation_id=1, config=PackingConfig())


def test_no_shift_raises():
    with _mock_weight(1.0):
        with pytest.raises(RuntimeError, match="Нет активной смены"):
            scan_barcode("BC001", workstation_id=1, config=PackingConfig())


# --- режим fixed ---

def test_fixed_reject_when_overflows():
    m.open_shift()
    cfg = PackingConfig(mode="fixed", target_weight=2.0, tolerance=0.1)

    with _mock_weight(1.9):
        scan_barcode("BC001", workstation_id=1, config=cfg)

    # следующая упаковка перельёт: 1.9 + 0.5 = 2.4 > 2.1
    with _mock_weight(0.5):
        result = scan_barcode("BC002", workstation_id=1, config=cfg)

    assert result.accepted is False
    assert result.package is None
    assert result.box.total_weight == 1.9  # не изменился


def test_fixed_accept_when_fits():
    m.open_shift()
    cfg = PackingConfig(mode="fixed", target_weight=2.0, tolerance=0.1)

    with _mock_weight(1.0):
        scan_barcode("BC001", workstation_id=1, config=cfg)
    with _mock_weight(0.95):
        result = scan_barcode("BC002", workstation_id=1, config=cfg)

    assert result.accepted is True
    assert result.box.total_weight == 1.95
    assert result.box_ready is True


def test_fixed_not_ready_below_target():
    m.open_shift()
    cfg = PackingConfig(mode="fixed", target_weight=4.0, tolerance=0.2)

    with _mock_weight(1.0):
        result = scan_barcode("BC001", workstation_id=1, config=cfg)

    assert result.accepted is True
    assert result.box_ready is False


# --- закрытие ящика ---

def test_close_box():
    m.open_shift()
    with _mock_weight(1.0):
        scan_barcode("BC001", workstation_id=1, config=PackingConfig())

    box = close_box(workstation_id=1)
    assert box.status == "closed"


def test_close_box_no_open_box_raises():
    with pytest.raises(RuntimeError, match="Нет открытого ящика"):
        close_box(workstation_id=1)
