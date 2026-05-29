"""Yjs sync protocol v1 — message types и хелперы (lib0 varint)."""

from __future__ import annotations

import enum


class SyncMessageType(enum.IntEnum):
    SYNC_STEP_1 = 0
    SYNC_STEP_2 = 1
    UPDATE = 2


# --- lib0 varint (тот же формат, что использует Yjs) ---


def write_varuint(value: int) -> bytes:
    out = bytearray()
    while value > 0x7F:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value & 0x7F)
    return bytes(out)


def read_varuint(buf: bytes, offset: int = 0) -> tuple[int, int]:
    """Возвращает (значение, новый offset)."""
    value = 0
    shift = 0
    while True:
        if offset >= len(buf):
            raise ValueError("varint truncated")
        b = buf[offset]
        offset += 1
        value |= (b & 0x7F) << shift
        if not (b & 0x80):
            break
        shift += 7
        if shift > 35:
            raise ValueError("varint too long")
    return value, offset


def write_var_uint8_array(payload: bytes) -> bytes:
    return write_varuint(len(payload)) + payload


def read_var_uint8_array(buf: bytes, offset: int = 0) -> tuple[bytes, int]:
    length, offset = read_varuint(buf, offset)
    end = offset + length
    if end > len(buf):
        raise ValueError("uint8 array truncated")
    return buf[offset:end], end


def encode_sync_step_1(state_vector: bytes) -> bytes:
    return write_varuint(SyncMessageType.SYNC_STEP_1) + write_var_uint8_array(state_vector)


def encode_sync_step_2(update: bytes) -> bytes:
    return write_varuint(SyncMessageType.SYNC_STEP_2) + write_var_uint8_array(update)


def encode_update(update: bytes) -> bytes:
    return write_varuint(SyncMessageType.UPDATE) + write_var_uint8_array(update)


def decode_sync_message(frame: bytes) -> tuple[SyncMessageType, bytes]:
    """Разбирает один sync-фрейм в (тип, payload).

    Поднимает ValueError если фрейм некорректен.
    """
    msg_type_int, offset = read_varuint(frame)
    try:
        msg_type = SyncMessageType(msg_type_int)
    except ValueError as e:
        raise ValueError(f"unknown sync message type: {msg_type_int}") from e
    payload, _ = read_var_uint8_array(frame, offset)
    return msg_type, payload