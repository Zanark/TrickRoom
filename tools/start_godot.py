"""Run the camera-free Studio demo and its own Godot stage; select live input in Studio."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import tkinter as tk
from pathlib import Path

from trickroom.assets.retarget import AvatarInstance
from trickroom.bridge.godot import load_stage_rig
from trickroom.bridge.rig import RigBinding
from trickroom.credentials import load_defaults
from trickroom.models import default_model_directory
from trickroom.studio import Studio
from trickroom.worker_lifetime import WorkerJob

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples" / "blender" / "TrickRoom-Conformance.glb"
TOOLS = Path(os.environ.get("GODOT_TOOLS_ROOT", r"C:\devdesk\gamedesk\GodotTools"))


def stage_environment(avatar, asset, port):
    # Pass only the OS launch environment and static binding, never Studio input/auth defaults.
    allowed = {
        "APPDATA",
        "COMSPEC",
        "HOMEDRIVE",
        "HOMEPATH",
        "LOCALAPPDATA",
        "OS",
        "PATH",
        "PATHEXT",
        "PROCESSOR_ARCHITECTURE",
        "PROGRAMDATA",
        "PROGRAMFILES",
        "SYSTEMDRIVE",
        "SYSTEMROOT",
        "TEMP",
        "TMP",
        "USERPROFILE",
        "WINDIR",
    }
    env = {key: value for key, value in os.environ.items() if key.upper() in allowed}
    env["TRICKROOM_STAGE"] = json.dumps(
        {
            "file": str(avatar.resolve()),
            "sha256": asset.digest,
            "port": port,
            **RigBinding(AvatarInstance(asset)).document,
        },
        ensure_ascii=False,
    )
    return env


def launch_stage(studio, avatar, *, editor=False, profile=None, flags=(), close_request=None):
    launcher = TOOLS.resolve() / "godot.py"
    if not launcher.is_file():
        raise FileNotFoundError(f"Missing {launcher}. Set GODOT_TOOLS_ROOT to the shared folder.")
    if studio.godot_rig is None or studio._unity_bridge is not None:
        raise RuntimeError("Start the stage with a fresh Godot Studio session.")
    studio.toggle_unity()
    if studio._unity_bridge is None:
        raise RuntimeError(studio.unity_info.get())
    command = [
        sys.executable,
        "-B",
        str(launcher),
        "launch",
        str(ROOT / "godot"),
        "--version",
        "4.5.1-stable",
    ]
    if profile is not None:
        command += ["--state-dir", str(profile)]
    command += ["--", "--audio-driver", "Dummy"]
    if editor:
        command += [
            "--editor",
            "--lsp-port",
            "6265",
            "--dap-port",
            "6266",
            "--debug-server",
            "tcp://127.0.0.1:6267",
            "res://stage.tscn",
        ]
    command += flags
    env = stage_environment(avatar, studio.godot_rig, studio._unity_bridge.port)
    if close_request is not None and not editor:
        env["TRICKROOM_STAGE_CLOSE"] = str(close_request)
    return subprocess.Popen(
        command,
        cwd=ROOT,
        env=env,
        creationflags=subprocess.CREATE_NO_WINDOW if editor and sys.platform == "win32" else 0,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("avatar", nargs="?", type=Path, default=FIXTURE, help="Trusted local GLB")
    parser.add_argument("--editor", action="store_true", help="Frame the shot in Godot, then F5")
    args = parser.parse_args()
    if args.editor:
        return _run(args)
    with tempfile.TemporaryDirectory(prefix="trickroom-stage-") as control:
        return _run(args, Path(control) / "close")


def _run(args, close_request: Path | None = None) -> int:
    rig = load_stage_rig(args.avatar)
    credentials = load_defaults()
    root = tk.Tk()
    studio = player = job = None
    try:
        studio = Studio(
            root, default_model_directory(), source="0", demo=True, mirror=False, godot_rig=rig
        )
        studio.username.set(credentials.username)
        studio.password.set(credentials.password)
        if args.editor:
            player = launch_stage(studio, args.avatar, editor=True)
            studio.message.set("Godot editor: frame a camera, save the scene and press F5.")
        else:
            player = launch_stage(studio, args.avatar, close_request=close_request)
            job = WorkerJob(int(player._handle))

        def watch_stage():
            if studio._closing:
                return
            if player.poll() is not None:
                if player.returncode:
                    studio.exit_code = 2
                studio.close()
            else:
                root.after(250, watch_stage)

        watch_stage()
        root.mainloop()
        return studio.exit_code
    finally:
        if studio is not None and not studio._closing:
            studio.close()
            root.mainloop()
        # Closing the job first would kill the game before it can finalize the take and AVI.
        # An editor is never in this job and may have unsaved changes.
        if not args.editor and player is not None:
            try:
                if job is not None and player.poll() is None:
                    close_request.touch(exist_ok=False)
                    player.wait(timeout=3)
            finally:
                if job is not None:
                    job.close()
                elif player.poll() is None:
                    player.terminate()
                if player.poll() is None:
                    player.wait(timeout=3)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired, tk.TclError) as error:
        print(f"TrickRoom Stage: {error}", file=sys.stderr)
        sys.exit(2)
