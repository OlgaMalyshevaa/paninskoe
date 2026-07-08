"""
Драйвер весов Масса-К серии R (MK-RP10) — протокол TCP по документации v6.44.
"""
from __future__ import annotations

import socket
import struct
import threading
from typing import Optional, Callable

DEFAULT_HOST = "192.168.1.223"
DEFAULT_PORT = 5001
TIMEOUT = 3.0
POLL_INTERVAL = 1.0

HEADER = bytes([0xF8, 0x55, 0xCE])

CMD_SET_WORK_MODE = 0x91
CMD_ACK_WORK_MODE = 0x51
CMD_GET_WEIGHT    = 0xA0
CMD_ACK_WEIGHT    = 0x10


def _crc16(data: bytes) -> int:
    crc = 0
    for byte in data:
        accumulator = 0
        temp = (crc >> 8) << 8
        for _ in range(8):
            if (temp ^ accumulator) & 0x8000:
                accumulator = (accumulator << 1) ^ 0x1021
            else:
                accumulator <<= 1
            temp <<= 1
        crc = (accumulator ^ (crc << 8) ^ (byte & 0xFF)) & 0xFFFF
    return crc


def _build_packet(command: int, data: bytes = b"") -> bytes:
    body = bytes([command]) + data
    length = len(body)
    crc = _crc16(body)
    return HEADER + struct.pack("<H", length) + body + struct.pack("<H", crc)


def _recv_packet(sock: socket.socket) -> Optional[bytes]:
    """Принять один пакет от весов."""
    raw = b""
    sock.settimeout(TIMEOUT)
    try:
        while len(raw) < 7:
            chunk = sock.recv(64)
            if not chunk:
                return None
            raw += chunk
        # читаем длину тела
        length = struct.unpack("<H", raw[3:5])[0]
        total = 5 + length + 2  # header(3) + len(2) + body + crc(2)
        while len(raw) < total:
            chunk = sock.recv(64)
            if not chunk:
                break
            raw += chunk
        return raw
    except socket.timeout:
        return None


def read_weight(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> Optional[float]:
    """Подключиться к весам и вернуть текущий вес в кг (или None при ошибке)."""
    try:
        with socket.create_connection((host, port), timeout=TIMEOUT) as sock:
            # 1. Установить режим работы
            sock.sendall(_build_packet(CMD_SET_WORK_MODE, bytes([0x04])))
            ack = _recv_packet(sock)
            if ack is None or len(ack) < 6 or ack[5] != CMD_ACK_WORK_MODE:
                return None

            # 2. Запросить вес
            sock.sendall(_build_packet(CMD_GET_WEIGHT))
            resp = _recv_packet(sock)
            if resp is None or len(resp) < 6 or resp[5] != CMD_ACK_WEIGHT:
                return None

            # Ответ: header(3) + len(2) + cmd(1) + weight(4) + division(1) + stable(1) + crc(2)
            if len(resp) < 14:
                return None

            weight_grams = struct.unpack("<i", resp[6:10])[0]
            division = resp[10]
            # stable = resp[11]  # 0=нестабилен, 1=стабилен

            # Перевод в кг с учётом цены деления
            divisors = {0: 1e6, 1: 1e3, 2: 100.0, 3: 10.0, 4: 1.0}
            divisor = divisors.get(division, 1e3)
            return weight_grams / divisor

    except (OSError, socket.timeout, struct.error):
        return None


class ScalesPoller:
    """Фоновый поток — опрашивает весы каждые POLL_INTERVAL секунд."""

    def __init__(
        self,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        on_weight: Optional[Callable[[float], None]] = None,
    ):
        self.host = host
        self.port = port
        self.on_weight = on_weight
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self.last_weight: Optional[float] = None

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        while not self._stop.is_set():
            weight = read_weight(self.host, self.port)
            if weight is not None:
                self.last_weight = weight
                if self.on_weight:
                    self.on_weight(weight)
            self._stop.wait(POLL_INTERVAL)


if __name__ == "__main__":
    print(f"Подключение к весам {DEFAULT_HOST}:{DEFAULT_PORT}...")
    w = read_weight()
    if w is not None:
        print(f"Вес: {w:.3f} кг")
    else:
        print("Нет ответа от весов. Проверь подключение.")
