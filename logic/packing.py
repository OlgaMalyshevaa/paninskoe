from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from db import models
from db.models import Box, Package


# ---------------------------------------------------------------------------
# Barcode parsing
# ---------------------------------------------------------------------------

def parse_weight(barcode: str) -> float:
    import re
    digits_only = ''.join(ch for ch in barcode if ch.isdigit())
    cleaned = ''.join(ch for ch in barcode if ch.isdigit() or ch in '()')

    if len(digits_only) == 13:
        # Весовой EAN-13: начинается с '2', вес в позициях 7–11
        if digits_only[0] == '2':
            try:
                return int(digits_only[7:12]) / 1000.0
            except ValueError:
                raise ValueError(f"Невозможно прочитать весовую часть из {barcode!r}")

        # Формат завода «Паниснкое»: начинается с '462', вес в позициях 7–11
        if digits_only[:3] == '462':
            try:
                return int(digits_only[7:12]) / 1000.0
            except ValueError:
                raise ValueError(f"Невозможно прочитать весовую часть из {barcode!r}")

    # GS1-128: идентификаторы применения (310n) или (330n)
    if '(' in cleaned and ')' in cleaned:
        match = re.search(r'\((?:310|330)(\d)\)(\d{6})', cleaned)
        if match:
            return int(match.group(2)) / (10 ** int(match.group(1)))

    raise NotImplementedError(
        f"Формат штрихкода не поддерживается: {barcode!r}. "
        "Поддерживаются: весовой EAN-13 (префикс '2'), EAN-13 завода (префикс '462'), GS1-128."
    )


# ---------------------------------------------------------------------------
# Packing modes
# ---------------------------------------------------------------------------

@dataclass
class PackingConfig:
    mode: str = "free"        # "free" | "fixed"
    target_weight: float = 0.0
    tolerance: float = 0.0


@dataclass
class ScanResult:
    accepted: bool            # упаковка принята в ящик
    reject_reason: str        # причина отказа, если accepted=False
    package: Optional[Package]
    box: Box
    box_ready: bool           # ящик набран, можно закрывать


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------

def scan_barcode(
    barcode: str,
    workstation_id: int,
    config: PackingConfig,
) -> ScanResult:
    shift = models.get_open_shift()
    if shift is None:
        raise RuntimeError("Нет активной смены")

    if models.barcode_exists(barcode):
        raise ValueError(f"Штрихкод уже отсканирован: {barcode!r}")

    weight = parse_weight(barcode)

    box = models.get_open_box(workstation_id)
    if box is None:
        box = models.create_box(shift_id=shift.id, workstation_id=workstation_id)

    if config.mode == "fixed":
        lower = config.target_weight - config.tolerance
        upper = config.target_weight + config.tolerance

        if lower <= box.total_weight <= upper:
            return ScanResult(
                accepted=False,
                reject_reason="Ящик готов к закрытию — нажмите «Закрыть ящик»",
                package=None,
                box=box,
                box_ready=True,
            )

        projected = box.total_weight + weight
        if projected > upper:
            return ScanResult(
                accepted=False,
                reject_reason="Упаковка не подходит, возьмите следующую",
                package=None,
                box=box,
                box_ready=False,
            )

    package = models.add_package(
        box_id=box.id,
        barcode=barcode,
        weight=weight,
        workstation_id=workstation_id,
    )
    box = models.get_box(box.id)

    if config.mode == "free":
        return ScanResult(
            accepted=True,
            reject_reason="",
            package=package,
            box=box,
            box_ready=False,
        )

    # режим fixed: проверяем попали ли в целевой диапазон
    box_ready = lower <= box.total_weight <= upper

    return ScanResult(
        accepted=True,
        reject_reason="",
        package=package,
        box=box,
        box_ready=box_ready,
    )


def close_box(workstation_id: int) -> Box:
    box = models.get_open_box(workstation_id)
    if box is None:
        raise RuntimeError("Нет открытого ящика на этом рабочем месте")

    closed = models.close_box(box.id)
    _print_label(closed)
    return closed


# ---------------------------------------------------------------------------
# Printing (stub)
# ---------------------------------------------------------------------------

def _print_label(box: Box) -> None:
    # TODO: реализовать печать этикетки через hardware/printer.py
    pass
