from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

CONFIG_PATH = Path(__file__).parent / "config.json"

_DEFAULTS = {
    "workstation_id": 1,
    "mode": "free",
    "target_weight": 0.0,
    "tolerance": 0.2,
}


@dataclass
class WorkstationConfig:
    workstation_id: int = 1
    mode: str = "free"          # "free" | "fixed"
    target_weight: float = 0.0
    tolerance: float = 0.2


def load_config() -> WorkstationConfig:
    if not CONFIG_PATH.exists():
        cfg = WorkstationConfig()
        _save(cfg)
        return cfg
    with CONFIG_PATH.open(encoding="utf-8") as f:
        data = json.load(f)
    merged = {**_DEFAULTS, **data}
    return WorkstationConfig(
        workstation_id=int(merged["workstation_id"]),
        mode=str(merged["mode"]),
        target_weight=float(merged["target_weight"]),
        tolerance=float(merged["tolerance"]),
    )


def _save(cfg: WorkstationConfig) -> None:
    with CONFIG_PATH.open("w", encoding="utf-8") as f:
        json.dump(asdict(cfg), f, ensure_ascii=False, indent=2)
