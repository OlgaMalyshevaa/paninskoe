from __future__ import annotations

from typing import Optional

from db import models
from db.models import Shift, ShiftBalance


def close_shift_with_balance(
    line_remainder: float = 0.0,
    closed_by: Optional[str] = None,
) -> tuple[Shift, ShiftBalance]:
    shift = models.get_open_shift()
    if shift is None:
        raise RuntimeError("Нет активной смены")

    open_boxes = _get_open_boxes(shift.id)
    if open_boxes:
        raise RuntimeError(
            f"Есть незакрытые ящики ({len(open_boxes)} шт.) — закройте перед завершением смены"
        )

    balance = models.calculate_shift_balance(
        shift_id=shift.id,
        line_remainder=line_remainder,
    )
    closed_shift = models.close_shift(shift.id, closed_by=closed_by)

    return closed_shift, balance


def get_shift_balance(shift_id: int) -> ShiftBalance:
    balance = _fetch_balance(shift_id)
    if balance is None:
        raise RuntimeError(f"Баланс для смены {shift_id} не рассчитан")
    return balance


def _get_open_boxes(shift_id: int) -> list:
    from db.database import get_connection
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id FROM boxes WHERE shift_id = ? AND status = 'open'",
            (shift_id,),
        ).fetchall()
    return rows


def _fetch_balance(shift_id: int) -> ShiftBalance | None:
    from db.database import get_connection
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM shift_balance WHERE shift_id = ?", (shift_id,)
        ).fetchone()
    return models.ShiftBalance(**dict(row)) if row else None
