"""TRP1: bounded little-endian request/snapshot protocol, independent of clock origins."""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass

HEADER = struct.Struct("<4sHH16s32sIQQQdffHH")
NODE = struct.Struct("<4fB")
REQUEST = struct.Struct("<4sQ")
LENGTH = struct.Struct("<I")
VERSION = 1
MAX_NODES = 256
MAX_MORPHS = 256
MAX_PACKET = HEADER.size + NODE.size * MAX_NODES + 4 * MAX_MORPHS
STALE_SECONDS = 0.6
MAX_ROUND_TRIP = 0.2


@dataclass(frozen=True)
class Packet:
    session: bytes
    rig: bytes
    generation: int
    sequence: int
    request: int
    sample_sequence: int
    source_time: float
    source_age: float
    processing_ms: float
    source_kind: int  # 1 demo, 2 reference file, 3 explicit live input
    face_valid: bool
    rotations: tuple[tuple[float, float, float, float], ...]
    valid: tuple[int, ...]
    morphs: tuple[float, ...]


def encode(packet: Packet) -> bytes:
    flags = packet.source_kind | (16 if packet.face_valid else 0)
    result = HEADER.pack(
        b"TRP1",
        VERSION,
        flags,
        packet.session,
        packet.rig,
        packet.generation,
        packet.sequence,
        packet.request,
        packet.sample_sequence,
        packet.source_time,
        packet.source_age,
        packet.processing_ms,
        len(packet.rotations),
        len(packet.morphs),
    )
    result += b"".join(
        NODE.pack(*q, valid) for q, valid in zip(packet.rotations, packet.valid, strict=True)
    )
    result += struct.pack(f"<{len(packet.morphs)}f", *packet.morphs)
    decode(result)
    return result


def decode(data: bytes) -> Packet:
    if not HEADER.size <= len(data) <= MAX_PACKET:
        raise ValueError("Pose packet length is outside bounds.")
    (
        magic,
        version,
        flags,
        session,
        rig,
        generation,
        sequence,
        request,
        sample_sequence,
        source_time,
        age,
        processing,
        nodes,
        morphs,
    ) = HEADER.unpack_from(data)
    if magic != b"TRP1" or version != VERSION or flags not in (1, 2, 3, 17, 18, 19):
        raise ValueError("Unsupported pose protocol or flags.")
    if (
        not 1 <= nodes <= MAX_NODES
        or morphs > MAX_MORPHS
        or len(data) != HEADER.size + NODE.size * nodes + 4 * morphs
        or session == bytes(16)
        or rig == bytes(32)
        or sequence == 0
    ):
        raise ValueError("Invalid pose layout or identity.")
    if not all(math.isfinite(x) and x >= 0 for x in (source_time, age, processing)):
        raise ValueError("Invalid pose timing.")
    rotations, valid = [], []
    for i in range(nodes):
        *q, state = NODE.unpack_from(data, HEADER.size + i * NODE.size)
        if (
            state not in (0, 1)
            or not all(math.isfinite(x) for x in q)
            or abs(sum(x * x for x in q) - 1) > 0.002
        ):
            raise ValueError("Invalid pose quaternion or validity.")
        rotations.append(tuple(q))
        valid.append(state)
    weights = struct.unpack_from(f"<{morphs}f", data, HEADER.size + NODE.size * nodes)
    if any(not math.isfinite(x) or not 0 <= x <= 1 for x in weights):
        raise ValueError("Invalid expression weight.")
    if not flags & 16 and any(weights):
        raise ValueError("Unavailable expressions must be zero.")
    return Packet(
        session,
        rig,
        generation,
        sequence,
        request,
        sample_sequence,
        source_time,
        age,
        processing,
        flags & 3,
        bool(flags & 16),
        tuple(rotations),
        tuple(valid),
        weights,
    )


class SequenceGate:
    """One per TCP connection. A new connection discards the old mailbox and this gate."""

    def __init__(self) -> None:
        self.previous: Packet | None = None

    def accept(self, packet: Packet, request: int, round_trip: float) -> None:
        if (
            packet.request != request
            or not math.isfinite(round_trip)
            or not (0 <= round_trip <= MAX_ROUND_TRIP)
        ):
            raise ValueError("Obsolete response or round-trip budget exceeded.")
        old = self.previous
        if old is not None and (
            packet.session != old.session
            or packet.rig != old.rig
            or len(packet.rotations) != len(old.rotations)
            or len(packet.morphs) != len(old.morphs)
            or packet.source_kind != old.source_kind
            or packet.sequence <= old.sequence
            or packet.generation < old.generation
            or (
                packet.generation == old.generation
                and (
                    packet.sample_sequence < old.sample_sequence
                    or packet.source_time < old.source_time
                )
            )
        ):
            raise ValueError("Reordered pose, generation, contract or session.")
        self.previous = packet


def useful_age(packet: Packet, round_trip: float, received_at: float, now: float) -> float:
    """Conservative local-decode age bound; never subtract unrelated machine clock origins."""
    return packet.source_age + round_trip + max(0, now - received_at)
