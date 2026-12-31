"""Bounded no-camera actual CLI -> real C# receiver check; aggregate evidence only."""

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New evidence directory.")
    parser.add_argument("--seconds", type=float, default=6)
    args = parser.parse_args()
    if not 3 <= args.seconds <= 60:
        parser.error("--seconds must be 3..60.")
    dotnet = shutil.which("dotnet")
    if not dotnet:
        parser.error("An existing .NET 8+ SDK is required; this check does not install tooling.")
    args.output.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), DOTNET_CLI_TELEMETRY_OPTOUT="1")
    project = ROOT / "unity" / "PortableTests" / "PortableTests.csproj"
    subprocess.run(
        [dotnet, "build", str(project), "--configuration", "Release", "--verbosity", "quiet"],
        cwd=ROOT,
        env=env,
        check=True,
        timeout=180,
    )
    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    producer_report = args.output.resolve() / "producer.json"
    consumer_report = args.output.resolve() / "consumer.json"
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "trickroom",
            "--unity-bridge",
            "--demo",
            "--unity-port",
            str(port),
            "--seconds",
            str(args.seconds + 3),
            "--report",
            str(producer_report),
        ],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        ready = False
        deadline = time.perf_counter() + 5
        while time.perf_counter() < deadline and process.poll() is None:
            try:
                # This deliberate readiness connection closes without a request.
                with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                    ready = True
                    break
            except OSError:
                time.sleep(0.05)
        if not ready:
            raise RuntimeError("The synthetic CLI did not expose its loopback listener.")
        dll = project.parent / "bin" / "Release" / "net8.0" / "PortableTests.dll"
        subprocess.run(
            [dotnet, str(dll), "--consume", str(port), str(args.seconds), str(consumer_report)],
            cwd=ROOT,
            env=env,
            check=True,
            timeout=args.seconds + 10,
        )
        stdout, stderr = process.communicate(timeout=10)
        if process.returncode:
            raise RuntimeError(f"Synthetic CLI failed: {stdout}\n{stderr}")
        report = json.loads(producer_report.read_text())
        if not report["shutdown_complete"] or report["packets"] <= 5:
            raise RuntimeError("Synthetic CLI did not complete useful work and clean shutdown.")
        print(json.dumps(report, indent=2))
        print(f"Aggregate synthetic evidence: {args.output.resolve()}")
    finally:
        if process.poll() is None:
            process.terminate()
            process.communicate(timeout=5)


if __name__ == "__main__":
    main()
