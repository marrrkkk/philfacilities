"""RFC 9562 UUIDv7 generator for monotonic primary keys.

Random UUIDv4 keys scatter inserts across every leaf page of a primary-key
B-tree. At national scale (millions of assertion rows) that random I/O is a
measurable ingestion bottleneck. UUIDv7 encodes a 48-bit Unix millisecond
timestamp in the high bits, so new keys append to the rightmost leaf pages.

The generator is process-local, thread-safe, and monotonic within a process:
calls in the same millisecond share the timestamp but increment a 12-bit
sequence, and the sequence rolls the timestamp forward on overflow. The random
tail keeps keys unpredictable enough for identifiers that are not secrets while
the version/variant bits remain standards-compliant. Existing UUIDv4 rows are
ordinary UUIDs and stay valid; no backfill is required.
"""

from __future__ import annotations

import os
import threading
import time
import uuid

_lock = threading.Lock()
_last_millis = -1
_sequence = 0
_MAX_SEQUENCE = 0x0FFF
_MASK_48 = (1 << 48) - 1
_MASK_62 = (1 << 62) - 1


def uuid7() -> uuid.UUID:
    """Return a time-ordered, monotonically increasing UUIDv7."""

    global _last_millis, _sequence
    with _lock:
        millis = int(time.time() * 1000)
        if millis > _last_millis:
            _last_millis = millis
            _sequence = 0
        else:
            _sequence += 1
            if _sequence > _MAX_SEQUENCE:
                # 4096 IDs in one millisecond is unlikely, but keep ordering by
                # borrowing from the next millisecond instead of wrapping back.
                _last_millis += 1
                _sequence = 0
        timestamp = _last_millis & _MASK_48
        random_tail = int.from_bytes(os.urandom(8), "big") & _MASK_62
        value = (
            (timestamp << 80)
            | (0x7 << 76)  # RFC 9562 version 7
            | (_sequence << 64)  # rand_a: monotonic sub-millisecond counter
            | (0b10 << 62)  # RFC 4122 variant
            | random_tail
        )
        return uuid.UUID(int=value)
