# 21 - Perform for one camera, film from another

**Start here for the Godot prototype.** Motion Studio runs the tracker. TrickRoom Stage is
the Godot game window with the character, lights and two virtual cameras. Moving a virtual
camera changes the shot, not the performance. One physical input is enough. This is not a
two-webcam depth system.

## First take on this Windows machine

1. Double-click `C:\devdesk\homedesk\TrickRoom\Start-Godot.cmd` for the included Blender
   conformance rig. To use a different trusted, compatible character, **drop its GLB onto the
   CMD file** instead. Or use the command below with your own path. Don't load a heavy GLB
   through Studio's separate Avatar panel.
2. Wait for both windows. The first shot should show a moving character and **Demo**. Nothing
   is recording. No Unity, manual port, Blender, separate Godot editor or second Studio is needed.
3. In **TrickRoom Stage**, press **2**, left-drag around to the back, then **1**. The first
   camera kept its framing. Press **Space** for an automatic orbit if your hands are in shot.
4. In **Motion Studio / Start**, use **Laptop / USB camera**, device **0**, then **Connect**.
   Windows may number devices differently. For the phone, choose **IP Webcam / video file**,
   enter the app's video endpoint in Studio, then **Connect**. For a rehearsal without a live
   camera, choose **Test from video...**. Disconnect before changing an active input.
5. Frame your face, shoulders, hands, hips and feet if possible. Godot shows **Live** or
   **Replay** and the eligible rig count. The simpler Studio preview is expected; it is not
   Godot's character. **Outputs / Godot connection / Open tracking debug** opens black
   skeleton and face views only. Keep private raw debug off when recording.
6. In **TrickRoom Stage**, **T** records movement, **V** records the current shot.
   Use either one or both. Check the **REC** labels and press each key again to stop
   its own recording. The built-in video needs neither OBS nor **H**.

```powershell
& 'C:\devdesk\homedesk\TrickRoom\Start-Godot.cmd' 'C:\models\Character.glb'
```

**Disconnect** stops the input. **Stop Godot output** only stops sending poses. **Run synthetic
demo** returns to scripted movement after disconnect. Closing either main window ends the
paired session; leave the launching terminal open until then.

![Godot wide, portrait, rear and face-only shots of the included Blender rig](images/godot-stage.png)

*Native Godot 4.5.1 viewport captures, December 31. The same scripted arm raise is viewed
from different angles. In the last panel the input supplies only a face, so the body vanishes.
This is the original test rig, not a private character or camera image.*

## Record motion or video

Choose what you want to keep. A **take** is how the character moved. A **video** is what
one camera saw. Only the take lets you choose an entirely different shot later. Both start
off, and each has its own start/stop button in the game window.

| Goal | In TrickRoom Stage |
|---|---|
| Keep the acting, decide on shots later | **T** or **Record motion**. Perform. **T** again. |
| Film live without saving motion | **V** or **Record video**. Move or switch cameras. **V** again. |
| Save both at once | Start **T** and **V**. Both **REC** labels should appear. Stop each independently. |
| Turn an existing source video into a take | **Shift+T** or **Arm next file**, then start the file in Studio. |
| Make a new video from a take | **Home**, compose, then **V**. A non-looping pass ends automatically. |

### Try two shots without a camera

1. Start the pair and wait for a moving **Demo** character. Press **T**, let the arm move
   for a few seconds, then press **T** again. Wait for **Motion saved**.
2. Press **Home** to load the last saved take at the beginning, paused. Press **1**, then
   **R** for the saved wide angle. Press **V**. The take starts playing and the video starts
   recording. Leave it alone until the movie stops at the end.
3. Press **Home** again. Press **2**, orbit with a left drag and press **V**. Cut to **1**
   during the gesture, fly with **WASD**, or press **Space** to orbit automatically.
   The actor follows the same performance. Neither pass changes the motion file.
4. Click **Folder**. Compare `Shot-001.avi` in the two new video folders. Use **O** or
   **Takes** after a later launch with the same rig. Select the dated entry, then **P** to
   watch or **V** to film. You do not have to connect the original source.

![One take from behind and in front, and the native recording and playback bars](images/godot-takes.png)

*January 1: the upper pair are decoded first frames of two separate shots of the scripted
checkerboard rig. Below, the game shows both recorders running, then a cued take with a
timeline. The controls never appear in the built-in recording.*

### Live or prerecorded input

For **live**, connect the phone or local camera in Studio and wait for **Live** and a
visible character in Godot before pressing **T** or **V**. Switching from Demo to Live ends
an existing Demo recording. If acting alone, use **Space** for hands-free camera movement,
or just record motion and operate the camera afterward. Stop the recordings, then use
**Disconnect** in Studio when you no longer need the camera. Opening a take suspends
Godot's pose requests; **it does not turn off the camera in Studio**.

For a **video you already have**, disconnect other active input first. Arm the next file
in Godot **before** selecting **Start / Test from video...** in Studio. Arming alone saves
nothing; click **Cancel arm** to disarm. A fresh Replay session starts motion capture, not
video capture. Let the file finish without pausing or seeking. For an excerpt, use **T**
while the file is already playing. **V** works during file playback too. This captures the
real-time stage performance, not every frame of the original. Use the separate
[offline reference renderer](16-cli-video-rendering.md) for frame-by-frame Python export.

### Direct a saved take

- **P** plays the last saved take or pauses/resumes the current one. **Home** cues the
  beginning without changing the camera. At the end, **P** or **V** starts again.
- Drag the **stage timeline** or tap **Left/Right** to seek one second. **L** toggles
  looping. The camera remains free while paused. These controls never seek Studio's file.
- **V** from a paused cue runs the take from that point. **V** while playing starts
  filming there. During filming, pausing holds the actor, not the camera or video clock.
  A scrub or loop becomes part of the movie. Use **V** to stop early or end a loop.
- **B** or **Input** returns to fresh Studio input. Stop video before using **Home**,
  switching takes or returning to input. Use **H** to restore hidden controls. The window
  title also shows active recording or arming.

**Need audio?** The built-in shot is silent. For a separate OBS workflow, hide controls
with **H**, select **Window Capture / TrickRoom Stage**, disable cursor capture and verify
the preview and chosen audio sources. Never select Display Capture, Studio, a terminal or
debug windows. Start/stop OBS yourself; it is not configured by the launcher.

### What is in the files

**Folder** opens `C:\devdesk\homedesk\TrickRoom\.local\godot-recordings`. Each start reserves
a new subfolder with local date, time, source type and a distinguishing suffix.

- `Takes\<session>\Motion.trtake`: replayable only on a matching skeleton/rest and expression
  binding. Use the same GLB. This is not a Blender action, a video or a general retargeter.
  It contains timed local bone rotations, which regions were visible, twelve expression weights
  and optional jogger offsets, **not** filming angles, webcam images, audio, raw landmarks,
  input paths, network addresses, passwords or personal calibration settings.
- `Videos\<session>\Shot-001.avi`: the active 3D view, **1280 x 720**, **30 fps** time base,
  silent Motion JPEG. It excludes the HUD, cursor and desktop. The view keeps a 16:9 frame
  when the window changes shape. Slow frames may repeat, so file fps is not tracking fps.
  Video is much larger than motion. Near 1.9 GB the recorder continues into `Shot-002.avi`
  and so on. Play or assemble these **in number order**.

These local files are Git-ignored, **not encrypted or anonymous**. Movement can be recognizable.
No automatic cleanup runs. Leave disk space and stop with **T/V** before **F8**, exiting or
closing the terminal. Normal paired game/Studio close asks the recorder to finish. A forced
exit, failed write or long render stall can leave a `.part`: it may still contain private
data, is not a finished recording and will not appear in Takes. Do not just rename it.
Previously completed files and segments are not overwritten.

## Shot controls

Give the Godot window focus. Position and lens are independent for each shot and last for
the current session. One camera is on screen at a time.

| Input | Action |
|---|---|
| `1` / `2` | Cut between A (wide) and B (three-quarter portrait) |
| Left drag | Orbit the selected shot around its fixed stage mark |
| Right drag | Look in any direction without moving the actor |
| `W A S D` | Fly relative to the view, without collision |
| `Q` / `E` | Descend / rise vertically; hold `Shift` for half speed |
| Wheel | Narrow or widen vertical field of view (15-105 degrees) |
| `Space` | Start or stop a slow orbit around the current mark |
| `J` | Toggle the scripted leg test in Demo with a supported pair of joggers |
| `C` | Toggle the jogger spring response; off by default |
| `Esc` | Stop drifting and release the pointer; does not disconnect |
| `R` | Restore the active shot if you flew outside the room |
| `H` | Toggle clean presentation; does not start a recording |

## Frame shots in the Godot editor

1. Save and close any other editor on this same project. Drag the trusted GLB onto
   **`C:\devdesk\homedesk\TrickRoom\Open-Godot-Editor.cmd`**. Alternatively, in PowerShell
   run `& 'C:\devdesk\homedesk\TrickRoom\Open-Godot-Editor.cmd' 'C:\models\Character.glb'`
   with the actual GLB path. No argument uses the checkerboard mannequin, not the joggers.
   This opens both the Godot editor and Motion Studio. Leave Studio open.
2. Switch to **3D** and **Local** if necessary. The launcher opens
   `C:\devdesk\homedesk\TrickRoom\godot\stage.tscn`. The scene tree contains **Actor**,
   **FramingMark**, **Cameras**, lights and **Room**. You should see an untracked T-pose
   before Play. If lost, select **FramingMark**, hover the viewport and press **F**.
3. Explore in **Perspective**: drag the middle mouse button to orbit, scroll to zoom, or
   hold the right mouse button, look around and fly with **WASD**, **Q/E**. Release the
   right button. *This moves the editor view only.*
4. To save that view as a real shot, select **Cameras > Wide** or **Portrait**. With the
   pointer over the 3D viewport, press **Ctrl+Alt+M** (Align Transform with View). This
   copies position and orientation, not field of view. Alternatively **W** selects the move
   gizmo, **E** selects rotation. Drag its colored handles or type position/rotation in
   **Inspector > Transform**. Do not transform Actor to compose the shot.
5. Toggle **Preview** on the selected camera (**Ctrl+P**) and tune its **FOV**. Turn Preview
   off before navigating again. Set its **Current** property if it should open first.
   **Ctrl+S** saves the scene. The model is a transient preview, not a serialized copy.
6. Press **F5** (Run Project); click inside the game to use the keys above. Record with
   **T** or **V** in that game, not in the editor viewport. Stop both before **F8** to
   end Play and adjust the shot. These shortcuts are the Windows defaults. Runtime flight
   never overwrites saved transforms. **R** in the game restores the saved active shot.
7. For live movement, select a source and **Connect** in Studio. **F8 does not disconnect a
   camera**. Disconnect in Studio when done. Closing Studio leaves this editor and unsaved
   changes alone. To re-pair or change GLB, save and close the editor, then relaunch with
   the chosen file. Closing the editor also ends the Studio it was paired with.

Opening `C:\devdesk\homedesk\TrickRoom\godot\project.godot` directly without the launcher
allows framing with the bundled rest figure only. Play needs the paired launch to receive
poses. Keep the two launch modes separate: `Start-Godot.cmd` is still the game-only shortcut
with Studio; it does not attach to an editor.

![Actual Godot editor 3D viewport showing the included rest rig and a camera gizmo](images/godot-editor.png)

*Editor viewport of the bundled figure, December 31. This is a framing reference, not a
detected person. The private character is not included in the project or this image.*

### Compare the joggers

In Play with the supplied cargo character, press **J** for alternating knee lifts without
a camera, then **C** to compare the exact same exercise with cloth on and off. Try a side
angle and look at the folds below the pockets as each leg slows. Both commands appear on the
upper-left HUD for a matching garment. **J** is local to Godot's Demo. It cannot drive a
live or replay pose. **C** works there too if the hips and both leg chains are available.
The effect waits for the legs if you are sitting out of frame. On a rig with no supported
pants surface the experiment is unavailable, not applied to the entire body.

To choose the starting setting, select the **TrickRoom** root in the Local tree, expand
**Joggers** in the Inspector, and set **Jogger Cloth** and **Cloth Strength** (0.25-1.75).
Start at **1.0**. Save and run again. This is intentionally small secondary motion, not
full fabric collision, new wrinkles, a walking tracker or an animation embedded in the GLB.

### How the editor and garment work

`actor.gd::_ready` runs the preview only under `Engine.is_editor_hint()`. Godot 4.5.1
[registers its importer-mesh converter only outside the editor](https://github.com/godotengine/godot/blob/4.5.1-stable/modules/gltf/register_types.cpp).
The first attempt found 13 import objects but no visible mesh instances. The tool now makes
renderable instances from those objects without changing the global import registry.
The preview has no edited-scene owner. No TCP client or capture runs in the editor scene.
The game instead binds the verified GLB and clears lost input as before. The two cameras
use Godot's [3D viewport controls](https://docs.godotengine.org/en/4.5/tutorials/3d/introduction_to_3d.html)
and [4.5.1 shortcut definitions](https://github.com/godotengine/godot/blob/4.5.1-stable/editor/scene/3d/node_3d_editor_plugin.cpp).

A [SoftBody3D](https://docs.godotengine.org/en/4.5/classes/class_softbody3d.html) can
simulate a separate pinned mesh. For this prototype we kept the original garment skinned:
48,373 exported vertices need not become physics particles. `joggers.gd` finds one separate
single-surface, two-leg garment named for cargo, joggers, trousers or pants, allowing hip
and leg drivers only. On activation it duplicates just its skin. A damped spring per leg
lags the motion of a point 30% of the way from knee to ankle. The offset falls to zero at
the hip and ankle joint centers; each side of the knee gets the same displacement. Godot
[composes each bone pose with the skin bind](https://github.com/godotengine/godot/blob/4.5.1-stable/scene/3d/skeleton_3d.cpp)
so this correction affects clothing only. The simulated displacement is capped at 25 mm.
No vertex simulation or mesh copying runs per frame. Toggling off, missing legs, source
expiry or a generation reset discards spring history and restores the original binding.
Overlaps with shoes, skin and pockets are still possible; individual cloth vertices are
not collision constrained. See [the editor and cloth receipt](evidence/godot-editor-cloth-validation.json).

## Why this split works

```mermaid
flowchart TB
    I["One explicit source"] --> C["Owned Python capture + inference child"]
    C --> O["Image-free observation"]
    D["Scripted demo"] --> O
    O --> S["Motion Studio: latest state + face settings"]
    S --> P["Python: solve this rig's local rotations + expressions"]
    P -->|"TRP1 / IPv4 loopback"| B["Godot: validate and pose Skeleton3D"]
    G["Same trusted GLB"] -->|"rest hierarchy only"| P
    G -->|"skins, shapes, materials"| B
    B -->|"T: save performance"| T["Rig-specific motion take"]
    T -->|"Replay instead of live"| W["One 3D room"]
    B -->|"Live"| W
    W --> V["Active Camera3D / viewport"]
    A["A or B: orbit, fly, lens"] --> V
    V -->|"V: clean 3D only"| R["Silent AVI"]
    V --> U["Operator view with optional HUD"]
```

*Figure G21-1. The tracking input is upstream of the character. The virtual shot controls
are downstream. There is no arrow from the viewer to the head, eyes or pose solver.*

### Research and decisions, December 31, 2026

**Use a real engine scene, not a projection of the Python preview.** A flat preview cannot
reveal the back of the hoodie. [Godot's camera contract](https://docs.godotengine.org/en/4.5/classes/class_camera3d.html)
allows one current camera per viewport. `godot\cameras.gd::cut` changes which camera is
current. Two stored viewpoints need only one rendered world, not two parallel render passes.
That is why this prototype cuts between angles rather than recording two simultaneous feeds.
`screen_relative` is an [unscaled mouse displacement](https://docs.godotengine.org/en/4.5/classes/class_inputeventmousemotion.html);
only key travel and automatic orbit use elapsed time. The stage has no look-at constraint on
the actor. Camera movement cannot recover information hidden from the physical sensor.

**Load visual data once, solve only the rig in Python.** The earlier model failed the
Python renderer's buffer, decoded-image, material and geometry checks. A camera-agnostic
motion solver does not need any of those visual arrays. `bridge\godot.py::load_stage_rig`
reads the GLB container, checks image headers and resource bounds, and constructs a
parent-first control skeleton. It does not silently enlarge the Python renderer's budgets.
The native [runtime glTF loader](https://docs.godotengine.org/en/4.5/tutorials/io/runtime_file_loading_and_saving.html#d-scenes)
handles skins, geometry, textures and shapes. `actor.gd::bind_character` hashes the same bytes
before `GLTFDocument.append_from_buffer` and disables animation creation, so an imported
idle clip cannot overwrite the live pose. No model copy goes into GodotTools or source control.

**Bind the rest pose, not just the bone names.** [Godot 4 includes rest in the bone pose](https://docs.godotengine.org/en/4.5/tutorials/assets_pipeline/retargeting_3d_skeletons.html).
TrickRoom checks the actual local rest transform and parent before driving
[local bone rotations](https://docs.godotengine.org/en/4.5/classes/class_skeleton3d.html#class-skeleton3d-method-set-bone-pose-rotation).
The existing [TRP1 wire format](18-unity-bridge.md#trp1-byte-contract-and-bounded-work)
reflects X for Unity. Godot restores the GLB basis with `(x, -y, -z, w)` on each wire
quaternion. Applying the rest rotation again would twist a non-identity shoulder twice.
Bone lengths stay authored. Twelve named expression channels reach **every**
[matching blend shape](https://docs.godotengine.org/en/4.5/classes/class_meshinstance3d.html)
including repeated blink and gaze targets on different meshes. A lost face zeros the weights.

**Keep real time bounded.** `Studio._update_unity` is the existing output publication hook,
also used by the Godot launch. `StudioBridge` binds an OS-assigned IPv4 loopback port
exclusively. One [StreamPeerTCP](https://docs.godotengine.org/en/4.5/classes/class_streampeertcp.html)
polls with [partial reads and writes](https://docs.godotengine.org/en/4.5/classes/class_streampeer.html)
and one outstanding request. A response must match the static rig digest, length, nonce,
session, source, ordering, finite values and 200 ms pull deadline. A new source gets a new
connection. Controls send no camera pixels, input address, auth, raw landmarks or deformed mesh.
Loopback is not authentication. Local inference still has the [SDK telemetry caveat](05-validation.md#native-sdk-telemetry-caveat).

**Preserve partial performance without inventing a body.** Each imported surface builds one
static lookup from vertex to dominant skin slot to skeleton bone to wire role. Its normal
material remains in use while all its roles are available. Otherwise `region.gdshader`
uses [VERTEX_ID](https://docs.godotengine.org/en/4.5/tutorials/shaders/shader_reference/spatial_shader.html)
and the bit mask to discard pixels contributed by missing corners. The masked material is
deliberately simpler (base color and roughness); lighting can change at a crop. The one-time
lookup is linear in vertices at four influences per vertex. Updates write bone rotations,
shape weights and, on availability changes, surface parameters rather than resending vertices.
Missing parents are invisible rest anchors, not observed positions.

**Record real time, not an offline movie clock.** Godot's
[Movie Maker](https://docs.godotengine.org/en/4.5/tutorials/animation/creating_movies.html)
advances a fixed simulation step for offline rendering. An external webcam does not wait
for that step. [OBS Window Capture](https://obsproject.com/kb/window-capture-sources)
remains an external option, not a requirement for the built-in recorder.

### Three clocks, January 1, 2027

**Input.** `recording_bar.gd::observe` records applied poses at monotonic offsets from
the start of the take. A gap is explicit. Each pose also has only its remaining freshness
budget, at most 600 ms. A paused/ended or stale file, seek generation change, source switch
or two seconds without fresh input ends source recording. A fresh observation with no visible
body is a gap, not a new session. Motion stops at six hours or one million samples.

**Playback.** `motion_take.gd` uses a 52-byte little-endian `TRT1` header containing
the rig fingerprint, joint and shape counts, source kind, sample count and duration.
Each sample has 8 bytes of visibility/lifetime/flags, 16 per joint, 4 per expression and
24 for the two optional displacements. The final table has one 32-bit millisecond offset
per sample. Opening validates header, size and strict time order. `at` binary-searches the
table for the last sample at or before the cursor, then reads one fixed-size sample.
Opening is linear in sample count; seeking is logarithmic plus one pose. An expired sample
or a lost pose stays invisible, even when scrubbing backward. Bad channels stop the take
without switching the screen to an unrelated live performer. Recorded cloth offsets replay
as part of that sample, without running a second simulation.

**Video.** `stage_movie.gd` mirrors the chosen camera into a
[SubViewport](https://docs.godotengine.org/en/4.5/classes/class_subviewport.html) sharing
the existing 3D world. During recording, this same texture is displayed under the game HUD
instead of drawing the character twice. After drawing, at most two detached images are
in flight for JPEG compression; frames are written in order. If compressed frames are late,
the previous picture fills elapsed slots rather than speeding up the action. A backlog over
two seconds aborts the current segment. Only complete, indexed parts are published.
There is no video readback when **V** is off.

### A useful failure to predict

**G21-W1.** The sender reports 250 ms since local decode. The pull takes 60 ms. A draw
240 ms later sees at most 550 ms of useful local age, within the 600 ms cutoff. The next
70 ms without a response would put it at 620 ms: the frame cannot be presented as current.
The independent 200 ms request timeout may already have removed it. Phone exposure and
upstream buffering are not part of this estimate.

**G21-R1.** On replay seek, media time goes backwards. Should the actor freeze or reject
every future frame? [Reason it through](#g21-answer).

### G21 answer

Compare media ordering within a generation only. After a seek the generation increases,
the solver discards prior history and the first frame of the new generation can have a
smaller media time. An older generation must still be rejected. On pause there is no new
performance: the stage clears even if Studio keeps a labelled inspection image.
[Return to G21-R1](#a-useful-failure-to-predict).

## Scope and troubleshooting

- **A room but no actor:** start through the CMD file; check the stage message and
  Studio's Outputs status. Stop other apps holding your selected camera. Do not start
  another producer, load the model in Studio, or enable private raw capture to fix the link.
- **Only the head or arms:** inspect the black skeleton and face views. Step back for
  knees and feet, with enough light for the face. The room mark is fixed: this prototype
  drives rotations and expressions, not measured root travel, foot contact or finger capture.
- **Rejected file:** use a trusted self-contained GLB with one upright, canonical
  [Profile 1 hierarchy](12-blender-models.md), direct bone parents, identity armature root,
  four weights, skinned triangles and all twelve standard `TR_` morphs. No custom mapping
  sidecars, embedded cameras, external images, extensions, competing animations or general VRM
  support. Stage preflight allows a 64 MiB file, 4 MiB JSON, at most 8 embedded PNG/JPEG images
  up to 4096 per side and 32 Mi pixels combined, and six million accessor elements total.
  This is not a sandbox or a universal compatibility guarantee. A failed launch never
  substitutes a different character.
- **Missing tools:** run [TrickRoom setup](01-camera-and-studio.md#setup-and-launch) if the
  project environment is absent. The launcher expects the prepared shared **Godot 4.5.1
  Standard** Windows installation at `C:\devdesk\gamedesk\GodotTools` or `GODOT_TOOLS_ROOT`.
  It starts `godot.py launch` on this project's own folder. Do not put character files,
  caches or this project into the shared installation. Different profiles do not isolate
  two editors writing the same `.godot` import cache.

### Repeatable engineering check

From the root, with a **new** local output directory:

```powershell
$env:PYTHONPATH = Join-Path $PWD 'src'
.\.venv\Scripts\python.exe tools\check_godot.py --output .local\my-stage-check
.\.venv\Scripts\python.exe tools\check_godot_takes.py --output .local\my-take-check
```

`--headless` checks application state but not graphics. `--previews` explicitly saves
synthetic viewport PNGs; leave it off for no images. `--avatar` selects an approved local
character. `--fixture` accepts only the pinned public fitness JPG for a temporary replay.
These flags describe the first command. Add **`--record-replay`** with `--fixture` and
graphics to explicitly save and check the temporary file's performance and shot. The second
command creates its own synthetic takes and, unless headless, clean shots and viewport
comparisons. The Live tag there is simulated. It checks container indices, decodes every
segment and exercises a forced small rollover. Neither command uses a physical camera.
Use [the recording receipt](evidence/godot-takes-validation.json) and
[workstream 36](../TODO/36_PERFORMANCE_TAKES.todo) for the separate qualification.
Use [the original stage receipt](evidence/godot-stage-validation.json) for the first cut,
[the editor/cloth receipt](evidence/godot-editor-cloth-validation.json) for the follow-up,
[the workstream](../TODO/34_GODOT_STAGE.todo) for scope, and [the journal](../JOURNAL.md)
for the initial blank partial frame and correction to the check.
