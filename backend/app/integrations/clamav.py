"""Minimal clamd INSTREAM client."""

import socket
import struct

from app.core.config import get_settings
from app.core.errors import AppError
from app.models.enums import ScanStatus

CHUNK = 64 * 1024


def scan(data: bytes) -> ScanStatus:
    """Scan bytes. When scanning is configured but unavailable, the upload is refused, not waved through."""
    s = get_settings()
    if not s.clamav_host:
        return ScanStatus.not_scanned
    try:
        with socket.create_connection((s.clamav_host, s.clamav_port), timeout=30) as sock:
            sock.sendall(b"zINSTREAM\0")
            for i in range(0, len(data), CHUNK):
                part = data[i : i + CHUNK]
                sock.sendall(struct.pack("!I", len(part)) + part)
            sock.sendall(struct.pack("!I", 0))
            reply = b""
            while not reply.endswith(b"\0") and (got := sock.recv(4096)):
                reply += got
    except OSError as exc:
        raise AppError(
            503,
            "scanner_unavailable",
            "Files cannot be checked for malware right now. Please try again shortly.",
        ) from exc
    text = reply.rstrip(b"\0").decode(errors="replace")
    if text.endswith("OK"):
        return ScanStatus.clean
    if text.endswith("FOUND"):
        raise AppError(422, "malware_detected", "This file was rejected by the malware scanner.")
    raise AppError(503, "scanner_unavailable", "The malware scanner could not check this file.")
