"""Zero-retry OTA transfer and offline fault injection."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time
from typing import Any, Callable, Protocol

import ota

DEFAULT_TIMEOUT_MS = 1000
FAULTS = ("none", "disconnect", "missing_ack", "wrong_ack", "readback", "receiver_abort", "finish_unknown")


class ReadbackFault(ota.OfflineReceiver):
    def readback(self, offset):
        data = super().readback(offset)
        if offset == ota.BLOCK_SIZE:
            data[0] ^= 1
        return data


def ack_result(raw, expected):
    if raw is None:
        return "response_unknown"
    if len(raw) != 33 or raw[0] != 5 or raw[2] != 1:
        return "unexpected_report"
    if int.from_bytes(raw[9:11], "little") != expected:
        return "unexpected_index"
    return "ack_observed"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class TransportError(RuntimeError):
    """Raised on low-level transport write/read failures or disconnects."""


class Transport(Protocol):
    def write_report(self, report: bytes) -> None: ...

    def read_report(self, timeout_ms: int) -> bytes | None: ...

    def close(self) -> None: ...


class OfflineModelTransport:
    """In-memory transport backed by ota.OfflineReceiver."""

    def __init__(
        self,
        active_bank: int = 0,
        fault: str = "none",
        fault_index: int = 1,
    ) -> None:
        if active_bank not in (0, ota.BANK_SIZE):
            raise ValueError("active_bank must be 0 or 0x20000")
        if fault not in FAULTS:
            raise ValueError(f"unsupported fault: {fault}")
        self.receiver = ReadbackFault(active_bank) if fault == "readback" else ota.OfflineReceiver(active_bank)
        self.fault = fault
        self.fault_index = fault_index
        self._pending_reply: bytes | None = None
        self._closed = False

    def _encode_ack(self, next_index: int) -> bytes:
        raw = bytearray(ota.REPORT_SIZE)
        raw[0] = 0x05
        raw[2] = 0x01
        raw[9:11] = next_index.to_bytes(2, "little")
        return bytes(raw)

    def write_report(self, report: bytes) -> None:
        if self._closed:
            raise TransportError("transport closed")
        if len(report) != ota.REPORT_SIZE:
            raise ValueError(f"expected {ota.REPORT_SIZE}-byte report, got {len(report)}")
        index = int.from_bytes(report[9:11], "little")
        self._pending_reply = None

        if self.fault == "disconnect" and index == self.fault_index:
            raise TransportError("simulated disconnect")
        if self.fault == "receiver_abort" and index == self.fault_index:
            damaged = bytearray(report)
            damaged[27] ^= 1
            report = bytes(damaged)

        try:
            ack = self.receiver.receive(report)
        except ValueError as exc:
            raise TransportError(f"receiver aborted: {exc}") from exc

        if index == ota.FINISH:
            if self.fault == "finish_unknown":
                self._pending_reply = None
            else:
                self._pending_reply = None
            return
        if self.fault == "missing_ack" and index == self.fault_index:
            self._pending_reply = None
            return
        if self.fault == "wrong_ack" and index == self.fault_index:
            self._pending_reply = self._encode_ack(index)
            return
        if ack is not None:
            self._pending_reply = self._encode_ack(ack)

    def read_report(self, timeout_ms: int) -> bytes | None:
        if self._closed:
            raise TransportError("transport closed")
        reply = self._pending_reply
        self._pending_reply = None
        return reply

    def close(self) -> None:
        self._closed = True


class DurableJournal:
    """Append-only JSONL journal with exclusive creation and per-event fsync."""

    def __init__(self, path: Path, on_write: Callable[[dict[str, Any]], None] | None = None) -> None:
        self.path = path
        self._seq = 0
        self._on_write = on_write
        self._stream = path.open("x", encoding="utf-8")

    def append(self, event_type: str, payload: dict[str, Any]) -> None:
        self._seq += 1
        record = {
            "seq": self._seq,
            "ts_utc": utc_now_iso(),
            "event": event_type,
            **payload,
        }
        if self._on_write is not None:
            self._on_write(record)
        self._stream.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._stream.flush()
        os.fsync(self._stream.fileno())

    def close(self) -> None:
        if not self._stream.closed:
            self._stream.close()


def classify_frame(frame: bytes) -> tuple[str, int | None, int]:
    """Return (frame_type, logical_index, expected_next_index)."""
    index = int.from_bytes(frame[9:11], "little")
    if index == ota.START:
        return "start", None, 0
    if index == ota.FINISH:
        return "finish", None, -1
    return "data", index, index + 1


def run_transfer(
    image: bytes,
    transport: Transport,
    journal: DurableJournal,
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute one zero-retry OTA transfer over transport with durable logging.

    On FINISH, the host never declares success on its own: it records any raw
    response bytes (or silence) and returns ``completion_unconfirmed`` so that
    re-enumeration and functional identity verification remain independent steps.
    """
    state: dict[str, Any] = {
        "status": "incomplete",
        "attempted_reports": 0,
        "retry_count": 0,
        "last_attempt": None,
        "last_confirmed": None,
        "last_received_hex": None,
        "last_received_len": None,
        "input_sha256": sha256_bytes(image),
    }

    try:
        journal.append("session_start", {
            "input_sha256": state["input_sha256"],
            "input_bytes": len(image),
            "retry_policy": "zero_retry",
            "timeout_ms": timeout_ms,
            **(metadata or {}),
        })
    except OSError as exc:
        state.update(status="journal_failed", reason=str(exc))
        return state

    for frame in ota.reports(image):
        frame_type, index, expected_next = classify_frame(frame)
        attempt = {"frame_type": frame_type, "index": index, "frame_len": len(frame)}

        try:
            journal.append("intent", {"attempt": attempt})
        except OSError as exc:
            state.update(status="journal_failed", reason=str(exc))
            return state

        state["last_attempt"] = attempt
        state["attempted_reports"] += 1
        t0 = time.monotonic()

        try:
            transport.write_report(frame)
        except TransportError as exc:
            elapsed_ms = round((time.monotonic() - t0) * 1000, 3)
            reason = str(exc)
            status = "receiver_aborted" if reason.startswith("receiver aborted:") else "disconnected"
            state.update(status=status, reason=reason)
            _safe_append(journal, "result", {
                "attempt": attempt,
                "status": status,
                "reason": reason,
                "elapsed_ms": elapsed_ms,
            })
            return _finish_session(journal, state)

        try:
            raw = transport.read_report(timeout_ms)
        except TransportError as exc:
            elapsed_ms = round((time.monotonic() - t0) * 1000, 3)
            state.update(status="disconnected", reason=str(exc))
            _safe_append(journal, "result", {
                "attempt": attempt,
                "status": "disconnected",
                "reason": str(exc),
                "elapsed_ms": elapsed_ms,
            })
            return _finish_session(journal, state)

        elapsed_ms = round((time.monotonic() - t0) * 1000, 3)
        state["last_received_hex"] = None if raw is None else raw.hex()
        state["last_received_len"] = None if raw is None else len(raw)

        if frame_type == "finish":
            status = "completion_unconfirmed"
        else:
            status = ack_result(raw, expected_next)

        try:
            journal.append("result", {
                "attempt": attempt,
                "status": status,
                "raw_hex": state["last_received_hex"],
                "raw_len": state["last_received_len"],
                "elapsed_ms": elapsed_ms,
            })
        except OSError as exc:
            state.update(status="journal_failed", reason=str(exc))
            return state

        if status != "ack_observed":
            state["status"] = status
            return _finish_session(journal, state)

        state["last_confirmed"] = attempt

    state["status"] = "evidence_incomplete"
    return _finish_session(journal, state)


def _safe_append(journal: DurableJournal, event_type: str, payload: dict[str, Any]) -> None:
    try:
        journal.append(event_type, payload)
    except OSError:
        pass


def _finish_session(journal: DurableJournal, state: dict[str, Any]) -> dict[str, Any]:
    try:
        journal.append("session_end", {
            "status": state["status"],
            "attempted_reports": state["attempted_reports"],
            "retry_count": state["retry_count"],
            "last_confirmed": state["last_confirmed"],
        })
    except OSError as exc:
        state.update(status="journal_failed", reason=str(exc))
    return state
