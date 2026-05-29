"""Юнит-тесты sync-протокола Yjs (varint + sync messages)."""

from __future__ import annotations

import pytest

from app.realtime.protocol import (
    SyncMessageType,
    decode_sync_message,
    encode_sync_step_1,
    encode_sync_step_2,
    encode_update,
    read_var_uint8_array,
    read_varuint,
    write_var_uint8_array,
    write_varuint,
)


@pytest.mark.parametrize("value", [0, 1, 127, 128, 255, 16384, 2**20, 2**30])
def test_varuint_roundtrip(value: int) -> None:
    encoded = write_varuint(value)
    decoded, offset = read_varuint(encoded)
    assert decoded == value
    assert offset == len(encoded)


def test_varuint_truncated_raises() -> None:
    with pytest.raises(ValueError):
        # один байт с continuation-битом, дальше пусто
        read_varuint(bytes([0x80]))


def test_var_uint8_array_roundtrip() -> None:
    payload = b"hello world" * 10
    encoded = write_var_uint8_array(payload)
    decoded, offset = read_var_uint8_array(encoded)
    assert decoded == payload
    assert offset == len(encoded)


def test_decode_sync_step_1() -> None:
    sv = b"\x01\x02\x03"
    frame = encode_sync_step_1(sv)
    msg_type, payload = decode_sync_message(frame)
    assert msg_type is SyncMessageType.SYNC_STEP_1
    assert payload == sv


def test_decode_sync_step_2() -> None:
    update = b"\xff" * 100
    frame = encode_sync_step_2(update)
    msg_type, payload = decode_sync_message(frame)
    assert msg_type is SyncMessageType.SYNC_STEP_2
    assert payload == update


def test_decode_update() -> None:
    update = b"\x00\x01\x02"
    frame = encode_update(update)
    msg_type, payload = decode_sync_message(frame)
    assert msg_type is SyncMessageType.UPDATE
    assert payload == update


def test_unknown_message_type_raises() -> None:
    frame = write_varuint(99) + write_var_uint8_array(b"")
    with pytest.raises(ValueError, match="unknown sync message type"):
        decode_sync_message(frame)


def test_garbage_frame_raises() -> None:
    with pytest.raises(ValueError):
        decode_sync_message(b"\x80\x80\x80\x80\x80\x80")  # вечный varint