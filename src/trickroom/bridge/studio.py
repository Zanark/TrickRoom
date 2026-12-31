"""GUI-owned image-free pose output; no Tk, native inference or OpenGL on this worker."""

from __future__ import annotations

import logging
import socket
import threading
import time
from dataclasses import dataclass

from trickroom.assets.motion import MotionOptions
from trickroom.assets.retarget import AvatarInstance
from trickroom.assets.types import Asset
from trickroom.bridge.producer import PoseProducer, receive_exact
from trickroom.bridge.protocol import LENGTH, REQUEST, encode
from trickroom.bridge.rig import sample_asset
from trickroom.face_response import FaceSettings
from trickroom.state import Observation

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class BridgeInput:
    source_key: tuple[str, int]
    kind: int
    observation: Observation | None
    motion: MotionOptions
    face: FaceSettings


@dataclass(frozen=True)
class BridgeStatus:
    connection: str = "WAITING FOR UNITY"
    packets: int = 0
    valid_nodes: int = 0
    face_valid: bool = False
    processing_ms: float = 0
    kind: int = 1
    error: str = ""
    sent_at: float = 0


class StudioBridge:
    def __init__(
        self, port: int = 39570, rate: int = 30, *, godot_rig: Asset | None = None
    ) -> None:
        self.target = "Godot" if godot_rig is not None else "Unity"
        automatic_port = port == 0 and godot_rig is not None
        if (not automatic_port and not 1 <= port <= 65535) or not 1 <= rate <= 60:
            raise ValueError(f"{self.target} port must be 1..65535 and rate 1..60.")
        self.rate = rate
        self._rig = godot_rig if godot_rig is not None else sample_asset()
        self.status = BridgeStatus(connection=f"WAITING FOR {self.target.upper()}")
        self._input: BridgeInput | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            listener.bind(("127.0.0.1", port))
            self.port = listener.getsockname()[1]
            listener.listen(1)
            listener.settimeout(0.1)
            self._listener = listener
            self._thread = threading.Thread(
                target=self._run, name="trickroom-pose-output", daemon=True
            )
            self._thread.start()
        except Exception:
            listener.close()
            raise

    @property
    def alive(self) -> bool:
        return self._thread.is_alive()

    def publish(self, item: BridgeInput) -> None:
        if item.kind not in (1, 2, 3) or item.motion.relax_missing:
            raise ValueError("Pose output requires a known source and strict loss visibility.")
        with self._lock:
            self._input = item

    def _latest(self) -> BridgeInput | None:
        with self._lock:
            return self._input

    def close(self) -> None:
        self._stop.set()
        with self._lock:
            self._input = None

    def join(self, timeout: float = 1.0) -> None:
        self._thread.join(timeout)

    def _serve(self, peer, initial: BridgeInput, producer: PoseProducer) -> None:
        packets = self.status.packets
        next_send = time.perf_counter()
        while not self._stop.is_set():
            # Consume the outstanding pull before checking for a source change. Closing with
            # unread request bytes can abort the old socket on Windows instead of returning EOF.
            try:
                request = receive_exact(peer, REQUEST.size, time.perf_counter() + 0.5)
            except OSError:
                return
            magic, nonce = REQUEST.unpack(request)
            if magic != b"TRQ1":
                return
            if self._stop.wait(max(0, next_send - time.perf_counter())):
                return
            item = self._latest()
            if (
                item is None
                or (item.source_key, item.kind) != (initial.source_key, initial.kind)
                or self._stop.is_set()
            ):
                return
            producer.kind = item.kind
            producer.instance.configure_motion(item.motion)
            packet = producer.snapshot(
                item.observation, time.perf_counter(), nonce, face_settings=item.face
            )
            payload = encode(packet)
            peer.settimeout(0.1)
            try:
                peer.sendall(LENGTH.pack(len(payload)) + payload)
            except OSError:
                return
            packets += 1
            self.status = BridgeStatus(
                f"SERVING {self.target.upper()}",
                packets,
                sum(packet.valid),
                packet.face_valid,
                packet.processing_ms,
                packet.source_kind,
                sent_at=time.perf_counter(),
            )
            next_send = time.perf_counter() + 1 / self.rate

    def _run(self) -> None:
        producer = None
        source_key = None
        try:
            with self._listener as listener:
                while not self._stop.is_set():
                    try:
                        peer, address = listener.accept()
                    except TimeoutError:
                        continue
                    with peer:
                        initial = self._latest()
                        if address[0] != "127.0.0.1" or initial is None:
                            continue
                        if source_key != (initial.source_key, initial.kind):
                            producer = PoseProducer(AvatarInstance(self._rig), kind=initial.kind)
                            source_key = (initial.source_key, initial.kind)
                        peer.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                        self._serve(peer, initial, producer)
                        self.status = BridgeStatus(
                            connection=f"WAITING FOR {self.target.upper()}",
                            packets=self.status.packets,
                            kind=self.status.kind,
                        )
        except Exception as error:
            LOGGER.error("%s output worker failed (%s).", self.target, type(error).__name__)
            self.status = BridgeStatus(
                connection="ERROR",
                packets=self.status.packets,
                error=f"{self.target} output failed ({type(error).__name__}). Stop and restart.",
            )
        finally:
            with self._lock:
                self._input = None
