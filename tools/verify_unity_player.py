"""Exercise an already-built native Unity player with synthetic CLI input and clean loss."""

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New evidence directory.")
    parser.add_argument(
        "--synthetic-preview", action="store_true", help="Save an opt-in synthetic room PNG."
    )
    parser.add_argument(
        "--player",
        type=Path,
        default=ROOT / ".local" / "unity-native" / "player" / "TrickRoomStudio.exe",
    )
    args = parser.parse_args()
    if not args.player.is_file():
        parser.error("Build the sample player with Unity first; this check installs nothing.")
    args.output.mkdir(parents=True, exist_ok=False)
    output = args.output.resolve()
    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    producer = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "trickroom",
            "--unity-bridge",
            "--demo",
            "--unity-port",
            str(port),
            "--seconds",
            "20",
            "--report",
            str(output / "producer.json"),
        ],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    player = None
    try:
        ready = False
        deadline = time.perf_counter() + 5
        while time.perf_counter() < deadline and producer.poll() is None:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                    ready = True
                    break
            except OSError:
                time.sleep(0.05)
        if not ready:
            raise RuntimeError("The synthetic CLI did not expose its loopback listener.")
        command = [
            str(args.player.resolve()),
            "-batchmode",
            "-force-d3d11",
            "-logFile",
            str(output / "player.log"),
            "--trickroom-qualification",
            str(output / "player.json"),
            "--trickroom-pose-port",
            str(port),
        ]
        if args.synthetic_preview:
            command += ["--trickroom-synthetic-preview", str(output / "synthetic-room.png")]
        player = subprocess.Popen(
            command,
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        stdout, stderr = player.communicate(timeout=35)
        if player.returncode:
            tail = (
                (output / "player.log")
                .read_text(encoding="utf-8", errors="replace")
                .splitlines()[-35:]
            )
            raise RuntimeError(
                f"Native player exit {player.returncode}: {stdout}\n{stderr}\n" + "\n".join(tail)
            )
        stdout, stderr = producer.communicate(timeout=10)
        if producer.returncode:
            raise RuntimeError(f"Synthetic CLI exit {producer.returncode}: {stdout}\n{stderr}")
        report = json.loads((output / "player.json").read_text(encoding="utf-8-sig"))
        if not (
            report["nativeRenderingQualified"]
            and report["cameraIndependent"]
            and report["lossCleared"]
            and report["snapshots"] > 10
            and report["errors"] == 0
        ):
            raise RuntimeError("Native qualification did not satisfy its explicit assertions.")
        print(json.dumps(report, indent=2))
        print(f"Native aggregate evidence: {output}")
    finally:
        for process in (player, producer):
            if process is not None and process.poll() is None:
                process.terminate()
                process.communicate(timeout=5)


if __name__ == "__main__":
    main()
