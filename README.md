# TrickRoom

**Full-body VTubing with a PS1 look.** Drive a low-poly character with a webcam, a phone
or a recorded video. Film live, or save the movement and choose the camera angles later.

![A scripted wave drives a skeleton and the headphone-wearing avatar, with a close-up of blinks, smiles and jaw movement](docs/images/pose-to-avatar.gif)

*One scripted gesture, three views. Follow the raised wrist from the pose to the built-in
avatar, then watch the wink in the face close-up. No webcam footage is used.*

[Quick start](#quick-start) · [Film in Godot](#perform-once-film-it-twice) ·
[Bring a Blender rig](docs/12-blender-models.md) · [Unity](docs/18-unity-bridge.md) ·
[All guides](docs/README.md)

## Quick start

Start with **Motion Studio** on Windows. You need Python 3.12 and an OpenGL 3.3-capable
graphics driver. Run these commands in PowerShell from the repository root:

```powershell
.\Setup-TrickRoom.ps1
.\Start-TrickRoom.ps1 -Demo
```

Setup creates `.venv`, installs dependencies and verifies two MediaPipe model downloads.
**Demo** opens a moving character without opening a camera. No game engine is required.

To try your own movements, choose a source under **Start**:

| Input | What to do |
|---|---|
| Laptop or USB webcam | Select **Laptop / USB camera**, try device `0`, then **Connect**. |
| Phone | Select **IP Webcam / video file**, enter the app's `/video` URL and any required authentication, then **Connect**. |
| Existing video | Click **Test from video...** and choose a file. Use the Studio timeline to pause or seek. |

Use **Disconnect** before switching sources. **Mirror output** changes the view, not the
tracking input. See the [camera and Studio guide](docs/01-camera-and-studio.md) for setup,
rotation and troubleshooting.

## Perform once, film it twice

The physical camera watches you. The **Godot** cameras watch the character. Move behind
the avatar during a wave and you'll see the back of its head, not a face turning to follow you.

![The bundled checkered rig performs the same wave in a fixed wide view and a close camera orbit](docs/images/one-take-two-cameras.gif)

*Two views of one saved motion take, lined up by timestamp. The left camera stays put.
The right camera circles the [included Blender test rig](examples/blender/README.md).
This is a scripted Godot rehearsal, not a live tracking benchmark.*

The paired launchers require a separately prepared **GodotTools** folder containing
`godot.py` and **Godot 4.5.1 Standard**. Set `GODOT_TOOLS_ROOT` to that folder if it's
not in the [default location](docs/21-godot-stage.md#scope-and-troubleshooting).

1. After setup, run `.\Start-Godot.cmd` **instead of** launching Studio separately.
   It opens Studio and TrickRoom Stage together. Drop a compatible GLB onto the launcher
   to use your own character instead of the test rig.
2. In **TrickRoom Stage**, press **T** to record motion. Perform a gesture, then press
   **T** again. You can practice with Demo before connecting a camera.
3. Press **Home** to cue the take, **1** for the wide shot, then **V** to play and film.
   The recording stops at the end of the take unless looping is on.
4. Press **Home** again, select **2** and press **V**. Orbit, fly or cut between cameras
   during playback. Click **Folder** to compare the two videos.

**Filming live?** Press **V** directly while tracking. Use **T** at the same time if you
also want to save the performance for another shoot. Each key stops its own recording.

| Stage controls | Action |
|---|---|
| **1 / 2** · **R** | Cut between two independent shots · reset the selected shot |
| Left drag · Right drag · Wheel | Orbit · look around · adjust the lens |
| **WASD** · **Q / E** · **Space** | Fly · change height · toggle automatic orbit |
| **O** · **P** · **L** · **B** | Open a take · play/pause · loop · return to input |
| **Shift+T** | Arm motion capture for the next **Test from video...** in Studio |
| **H** | Hide the controls and cursor. Built-in videos already exclude them. |

Recordings go to `.local\godot-recordings`. **Takes** are rig-specific `.trtake` files
with motion and expressions, not camera angles. **Videos** are silent 720p Motion JPEG
AVIs with a 30 fps time base. Slow frames may repeat. Recording is off by default.
Replaying a take does **not** turn off the webcam; disconnect it in Studio.

[Recording and playback guide](docs/21-godot-stage.md#record-motion-or-video) ·
[Frame shots in the editor](docs/21-godot-stage.md#frame-shots-in-the-godot-editor) ·
[Recording evidence](docs/evidence/godot-takes-validation.json)

## Choose your setup

| I want to... | Start here |
|---|---|
| Stream the built-in character | Open Studio's **clean output** for a separate synthetic view. [Studio controls](docs/19-studio-workspaces.md) |
| Animate my own Blender model | Load a prepared **Profile 1 GLB** under **Avatar / Blender Model**. [Import guide](docs/12-blender-models.md) · [86-page handbook](docs/TrickRoom-Blender-Authoring-Handbook.pdf) · [Offline HTML](docs/book/index.html) |
| Compose a shot before pressing Play | Drop the GLB onto `Open-Godot-Editor.cmd`. Frame **Wide** or **Portrait**, align with **Ctrl+Alt+M**, save, then press **F5**. [Editor walkthrough](docs/21-godot-stage.md#frame-shots-in-the-godot-editor) |
| Try Unity instead | Open [TrickRoomStudio](unity/TrickRoomStudio) in Unity 6.3 LTS. In Studio, use **Outputs / Unity output**. The sample drives its own mannequin, not Studio's GLB. [Unity setup](docs/18-unity-bridge.md) |
| Inspect tracking | Open the skeleton and face views under **Debug**. Use **Ctrl+F** to find a control. [Debug guide](docs/13-debug-views.md) · [Motion and calibration](docs/15-core-motion-upgrade.md) |

![Motion Studio in HarborDaylight and DeepSeaFoam at several window and text sizes](docs/images/studio-modern-contact-sheet.png)

*The [Studio interface](docs/20-modern-studio.md) in both themes, including a compact
window and larger text. These are actual app windows using the scripted demo.*

### Render a reference video without Studio

```powershell
.\.venv\Scripts\python.exe -m trickroom `
  --avatar 'C:\models\Character.glb' --source 'C:\references\movement.mp4' `
  --render-video '.local\review-v01.mp4' --snapshot '.local\review-v01-last.png'
```

This separate [offline renderer](docs/16-cli-video-rendering.md) processes every selected
source frame and writes a synthetic MP4, an aggregate JSON report and the requested PNG.
Use new output names. Add `--start-seconds 16 --seconds 3` to review just three seconds.

## Privacy and limits

- The camera image never enters the avatar renderer or clean output. Raw input is available
  only in a separate, explicitly enabled private debug window. Saved gestures can still be
  recognizable. Keep takes and recordings private unless you intend to share them.
- Tracking runs locally, but the prebuilt MediaPipe SDK has [usage telemetry](docs/05-validation.md#native-sdk-telemetry-caveat).
  Local inference is not a guarantee of network silence.
- This is a prototype, not a full-body scan. Cropping, distance and occlusion affect what
  the tracker can see. A different virtual camera can't recover a missing observation.
  The [built-in character](docs/10-reference-avatar.md) is procedural; the [room and shadows](docs/11-perspective-lab.md)
  are visual cues, not measurements of floor contact.

[Engineering docs](docs/README.md) · [Architecture](docs/02-architecture.md) ·
[Validation](docs/05-validation.md) · [Roadmap](TODO/00_INDEX.todo) ·
[Development journal](JOURNAL.md) · [Third-party notes](THIRD-PARTY.md)
