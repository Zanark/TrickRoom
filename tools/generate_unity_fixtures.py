"""Reproduce the original technical mannequin contract and synthetic cross-language fixture."""

import argparse
import base64
import json
from dataclasses import replace
from pathlib import Path

from trickroom.assets.retarget import AvatarInstance
from trickroom.bridge.producer import PoseProducer
from trickroom.bridge.protocol import encode
from trickroom.bridge.rig import sample_asset
from trickroom.demo import demo_observation

ROOT = Path(__file__).resolve().parents[1]


def artifacts():
    producer = PoseProducer(AvatarInstance(sample_asset()), started=100)
    packet = replace(
        producer.snapshot(demo_observation(1.25, 101.25), 101.25, 42),
        session=bytes(range(1, 17)),
        source_age=0.025,
        processing_ms=0.25,
    )
    fixture = {
        "provenance": "Original synthetic demonstration only; not camera or biometric evidence.",
        "payloadBase64": base64.b64encode(encode(packet)).decode(),
        "rig": producer.binding.digest.hex(),
        "nodeCount": len(packet.rotations),
        "morphCount": len(packet.morphs),
        "request": 42,
        "sourceTime": 1.25,
    }
    return {
        ROOT
        / "unity"
        / "Packages"
        / "com.trickroom.posebridge"
        / "Runtime"
        / "Resources"
        / "TrickRoomSampleRig.json": producer.binding.document,
        ROOT / "unity" / "PortableTests" / "synthetic-pose.json": fixture,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for path, data in artifacts().items():
        expected = json.dumps(data, indent=2, allow_nan=False) + "\n"
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != expected:
                raise SystemExit(f"Regenerate synthetic Unity artifact: {path.name}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(expected, encoding="utf-8")
        print(f"{'Checked' if args.check else 'Generated'} {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
