# 18 - Python tracking, Unity studio and an independent camera

Workstream: [TODO30](../TODO/30_UNITY_BRIDGE.todo). Unity is an additional rendering client.
Studio now feeds it from the **same** camera/replay Runtime while retaining the existing
synthetic preview and tracking debug windows. Blender Profile1 export is unchanged.

To drive a GLB inside Godot instead, use [the paired Godot launcher](21-godot-stage.md).
It reuses the TRP1 format with that character's own binding, not this Unity sample rig.

## Open the supplied project

1. Use Unity Hub and Unity **6.3 LTS**, already installed/activated on this machine.
   This checkout targets **6000.3.28f1** (`8f082d2fe476`).
2. In Hub choose **Add / Add project from disk**, selecting
   `C:\devdesk\homedesk\TrickRoom\unity\TrickRoomStudio`. You do **not** need to create a project.
3. Stop Play in an older Editor, let scripts/assets finish importing, and reopen
   `C:\devdesk\homedesk\TrickRoom\unity\TrickRoomStudio\Assets\TrickRoomDemo.unity`.
   The saved scene now contains **Generated Studio**: room, camera, light, depth props and
   the original 21-node mannequin, with persistent material assets. Select that child and
   press **F** in Scene view to frame it. The visible Edit Mode mannequin is an **untracked
   rest preview**, not a detector result. No camera or connection starts in Edit Mode.
4. Press **Play** and select **Game**. The room remains visible; the actor immediately hides
   until fresh usable input arrives. This is intentional fail-closed visibility, not another
   empty-scene defect. Do not save the temporarily hidden Play Mode actor as your rest preview.

### Morning test on this machine

Restart an older TrickRoom GUI to load the workspace layout. With the Editor already in
Play/Game, start the GUI explicitly without opening any camera:

```powershell
& 'C:\devdesk\homedesk\TrickRoom\Start-TrickRoom.ps1' -Demo
```

1. Select **Outputs / 09 UNITY OUTPUT** and click **Start Unity output**, keeping port **39570**.
   The scripted demo should animate the technical mannequin in Unity. This is a no-camera
   connectivity demonstration, not live tracking or your imported Blender character.
2. For actual input, select **Start / 01 Input**, choose **Laptop / USB camera**, device **0**,
   then **Connect**. Or select **IP Webcam / video file** and use your existing masked URL/auth
   fields, then Connect. Do not start a separate Unity CLI producer: this GUI owns the one
   camera/inference Runtime and feeds both presentations.
3. In **Outputs / 09**, click **Open tracking debug** for the black-background skeleton and face mesh.
   It never enables raw camera pixels. **Debug / 07 Tracking Input** supplies detector counts,
   timing and expression meters; **Debug / 06 Private Debug Windows** closes individual views.
   The scripted avatar demo has no detected landmarks, so black debug views wait for a real
   camera/replay observation. Explicit raw input remains a separate default-off checkbox.
4. In Unity's Game HUD, enable **Show tracking details** to see applied node availability
   and expression channels. GUI **Last sent rig** describes transmission, not Unity acceptance.
   The technical mannequin now supports **partial input**: head/expressions, detected shoulders
   and eligible arm segments remain visible without hips. Face-only input can show just the
   expressive head. Missing torso/legs stay hidden; **0/21** now means no eligible rig roles
   were sent/applied, not that framing hips is mandatory.
5. Right-drag looks; WASD flies; Q/E moves vertically; Shift halves speed; Esc releases controls.
   Moving this camera never steers the actor, head or eyes. The sample uses invisible, explicitly
   **untracked rest anchors** for missing ancestors. Cropped lower limbs remain unavailable,
   and tracking older than600ms clears.
6. **Stop Unity output** stops only the bridge, not camera/debug. **Disconnect** stops input.
   Closing the GUI stops its owned workers. Paused/ended/error/disconnected replay sends unavailable
   Unity input; labelled paused numeric debug is inspection only, never freshly tracked motion.

Use **Editor Play or the standalone**, not both consumers on one port. The rebuilt standalone is
`C:\devdesk\homedesk\TrickRoom\.local\unity-native\player\TrickRoomStudio.exe`;
its complete sibling data/build directory must remain intact. Start it instead of Editor Play
and use the same GUI steps. The GUI never launches a player or activates a camera automatically.

![Actual Outputs workspace with an explicitly synthetic source](images/studio-workspaces-outputs.png)

*Own-window revised-GUI evidence from the synthetic qualification run. Studio's clothed preview and
Unity's technical mannequin are different presentation assets; only image-free motion is shared.*

![Unity room and technical mannequin driven by synthetic input](images/unity-authored-studio.png)

*Native Unity RenderTexture view of the authored room, grid, props and segmented actor.
Not a camera image, final avatar or proof of physical tracking accuracy.*

The repository Python3.12 environment, MediaPipe package metadata and both pinned task-file
hashes were checked for this handoff without importing the SDK or opening a camera.
Actual device permission, inference startup, framing and tracking accuracy remain owner checks.
No Blender re-export or new reference recording is required for the technical demo.

### Partial input and the missing-hips correction

Both the Python sender and Unity driver previously propagated ancestor loss through the whole
rig. Missing hips therefore erased otherwise eligible head/neck/arm availability, even when
face coefficients arrived. The sender now reports independently eligible roles and resets
unavailable nodes to authored rest. It rebases each eligible child's local quaternion against
the sanitized parent chain, preserving its current global orientation rather than inheriting
an unavailable parent's old rotation.

The supplied **segmented sample** explicitly enables `AvatarDriver.independentRegions`, including
already-saved Generated Studio scenes through idempotent `SampleStudio.Build`. No scene replacement
is required. Its renderers still require their actual endpoint roles; two shoulder spheres also
accept current neck eligibility, which proves usable nose and both shoulders. An elbow is not
required for a shoulder marker, but a missing upper-arm direction is **not** counted as tracked.

The head and limb orientations/expressions react to input. Their fixed bone lengths, shoulder
spacing and invisible rest placement are authored presentation, not measured root/shoulder
translation, floor contact or held tracking. Missing torso/leg geometry is not filled in.
The existing image-confidence rules, minimum-pose support and600ms clearing are unchanged.
Continuous/custom rigs retain conservative ancestry gating by default; do not enable this sample
policy on an unmasked continuous skin.

![Synthetic upper-body, shoulder-only, face-only and face-loss arm states](images/unity-partial-synthetic.png)

*Four actual D3D11 RenderTexture views driven through the Python GUI with authored partial fixtures.
Head/arms, head/shoulder markers, head alone and arms after face loss remain visible as eligible;
torso/legs are absent. No camera image, personal tracking screenshot or sensing-accuracy claim.*

To load the correction, restart the GUI, stop Unity Play, allow compilation and press Play again.
Then **Outputs / Start Unity output**, and reconnect the explicitly chosen source under **Start**.
The same scene/port/debug controls apply. The installed standalone is also rebuilt; its previous
complete build is preserved under `.local\unity-native\player-before-partial-20261108`.

Room/camera/prop edits are now persistent. Do **not** edit the bound mannequin's bone hierarchy,
rest positions/scales or presentation-root scale: the exact fingerprint intentionally rejects
incompatible rigs. Change the port on the root **TrickRoom Demo Studio / SampleStudio / Port**,
not just the child receiver; Awake applies the root setting. Rebuilding detects Generated Studio
and does not duplicate geometry or replace your authored room/camera layout.

### CLI alternative: separate producer, not alongside GUI output

`Start-UnityDemo.ps1` remains a bounded, no-camera CLI demo with an optional owned player:

```powershell
& 'C:\devdesk\homedesk\TrickRoom\Start-UnityDemo.ps1' -LaunchPlayer -Seconds 300
```

Omit `-LaunchPlayer` for Editor Play. Stop GUI Unity output before using this alternative.
The launcher installs nothing and opens no camera; its `.txt` sharing copy is byte-identical.
It restores `PYTHONPATH` and closes only its own optional player when the bounded producer ends.
Ordinary player diagnostics go to an owned `.local\unity-demo` log, not a media/pose recording.
Direct `--unity-bridge` CLI default port is **39570**, rate cap **30 snapshots/s**,
duration **10 seconds** if omitted.
`--seconds` is bounded to one day; `--unity-rate` accepts 1..60. Match the receiver's port if
changing `--unity-port`. Processing and pull waits also affect delivered rate; this is not
an achieved-FPS guarantee. The producer never starts automatically from Unity.
These controls write only the camera transform. Camera position is never a retargeting input.
An initial camera LookAt aims the **camera**, not the actor.

The reusable local package is
`C:\devdesk\homedesk\TrickRoom\unity\Packages\com.trickroom.posebridge`.
In another **Built-in** 3D project, use Package Manager **Install package from disk** on its
`package.json`, then **TrickRoom / Create Demo Studio (new additive scene)**. It immediately
authors a room and persists materials; save this new scene explicitly. The menu never replaces,
closes or saves over existing scenes. No Cinemachine/Input System dependency is needed.
Only one process can own a Unity project lock; close the Editor before batch-validating it.
The supplied sample uses an original resource-retained Built-in shader and explicit primitive
component references so player stripping does not remove its geometry/materials. URP/HDRP
sample materials are not qualified here. The receiver/driver contract is renderer-independent.
`--trickroom-pose-port <port>` explicitly overrides the standalone sample's receiver port.

## Explicit CLI real inputs (not automatically qualified)

Python retains the existing owned inference child and its capture, tracking, smoothing,
confidence rules, RigMotion, FaceResponse and retargeting. The Unity bridge extracts the pose
**before CPU morph/deform**, without reproducing the separate ghost-rendering pipeline.
There is no camera reconnect: capture failure ends this explicit session.

After explicitly preparing the normal Python dependencies/models, an owner may run:

```powershell
$env:PYTHONPATH = 'C:\devdesk\homedesk\TrickRoom\src'
& 'C:\devdesk\homedesk\TrickRoom\.venv\Scripts\python.exe' -m trickroom `
  --unity-bridge --unity-source $env:KARDBOARD_CAMERA_URL --seconds 60 --face-response
```

For the laptop/USB camera instead, use the existing numeric local-device source:

```powershell
$env:PYTHONPATH = 'C:\devdesk\homedesk\TrickRoom\src'
& 'C:\devdesk\homedesk\TrickRoom\.venv\Scripts\python.exe' -m trickroom `
  --unity-bridge --unity-source 0 --seconds 60 --face-response
```

Device0 is usually the built-in camera; Windows driver ordering can differ. Close another
TrickRoom capture session before starting this explicit producer. Real-camera qualification is still required; synthetic Unity evidence does not qualify it.
The Studio selector now feeds Unity through GUI output as described above; these CLI commands
are an **alternative**, not a second tracker to run beside that GUI. `Start-UnityDemo.ps1`
remains no-camera synthetic input only.

Do not echo the IP environment variable. The explicit `--unity-source` can also be a local
reference-file path; that is labelled **REFERENCE REPLAY**, not live or frame-by-frame export.
The bridge ignores implicit camera/default-avatar environment settings. Exactly one of
`--demo` and `--unity-source` is required. No camera/source URL or credentials are sent to Unity.
Auth defaults stay in the existing ignored Windows-user-encrypted store.

## Rig, rest pose and units: exact binding, not arbitrary Humanoid

The shipped original 21-node mannequin is the supported demonstration. Existing Profile1 GLBs
can supply Python poses and an explicit static manifest:

```powershell
& 'C:\devdesk\homedesk\TrickRoom\.venv\Scripts\python.exe' -m trickroom `
  --unity-bridge --demo --avatar 'C:\models\Character.glb' `
  --unity-rig 'C:\devdesk\homedesk\TrickRoom\.local\character-unity-rest-v1.json' --seconds 60
```

Existing outputs are refused. This does **not** import the mesh into Unity: there is no Unity
GLB importer in this milestone. A separately imported Unity asset needs an exactly equivalent
rest hierarchy, explicit `AvatarDriver.nodes` and renderer/expression bindings. Imported user
artwork is not qualified merely because the Python loader accepts it.

- Profile1/glTF: Y-up, anatomical left+X, forward+Z, metres.
- Unity basis conversion reflects X: `pU=(-pX,pY,pZ)`,
  quaternion `qU=(qX,-qY,-qZ,qW)`, equivalently `MU=S*MG*S`, `S=diag(-1,1,1,1)`.
  This reflects presentation coordinates, **not anatomical observation identities**.
- Evaluate world matrices with the existing retargeter. Derive each actual local transform as
  `inverse(parentGlobal)*childGlobal`. When unavailable ancestors are reset to authored rest,
  derive an eligible child's output local rotation relative to the sanitized presented parent,
  then reflect that quaternion. Never assign a global quaternion directly to `Transform.localRotation`.
- Retain exact authored translations and **positive uniform** scales per node. The actor root/
  ancestors must have unit world scale. The bridge rejects animated translations/scales,
  shears, negative/nonuniform scales, hierarchy/rest differences and contract mismatches.
  Bind/clip/relaxed presentation modes are not accepted by this strict bridge.
- A SHA256 fingerprint binds the topological nodes, roles, rest translations/rotations/scales,
  units/basis and ordered morph channels. The manifest contains `rig` plus `definition`, the
  canonical JSON string whose exact UTF8 SHA256 is checked before use.
- Unity sets **localRotation only**, on the main thread. No Animator, IK or second script should
  compete for these bones. Do not parent the cinematographer camera beneath the actor.
- Every avatar Renderer must be registered with explicit node-validity dependencies.
  Segmented renderers can hide missing regions. A continuous skinned mesh needs conservative
  whole-mesh gating against all required bones; partial triangle masking is **not** implemented.
  Blend shape bindings explicitly map a channel to a named shape on a SkinnedMeshRenderer.
  Face-unavailable channels become zero immediately.
- Generic rigs conservatively hide descendants of unavailable ancestors. The explicitly segmented
  sample instead gates independent regions; hidden ancestors receive rest in producer and receiver,
  never fabricated observations or visible held poses. The technical face demonstrates
  blink/wink, jaw, smile, brows and gaze with primitive indicators rather than final facial art.

The fixed actor presentation root is **not** room calibration, floor/contact measurement,
physical root translation or completed StageAnchor integration. Floor and grid are authored
presentation. Final art, physics, mobile inference, cinematic paths and OBS are separate work.
The Blender export contract did not change; the handbook/PDF is intentionally not rebuilt.

## TRP1 byte contract and bounded work

IPv4 TCP **127.0.0.1 only**. Python cannot bind broadly through a CLI option, and the C# client
cannot choose a remote destination. One client, one outstanding pull request, one latest mailbox.
No interpolation/playback queue exists in Unity. Python's existing motion processing uses zero
added interpolation delay here; useful latest state wins.

All integers/floats are little-endian. Request:12 bytes, ASCII `TRQ1` then uint64 request nonce.
Response: uint32 payload length, then:

| Offset | Field |
|---|---|
|0|`TRP1` (4 bytes)|
|4|uint16 schema version1|
|6|uint16 flags: source1 synthetic/2 reference/3 explicit live; bit4 face-valid|
|8|16-byte producer session UUID|
|24|32-byte exact rig SHA256|
|56|uint32 source generation|
|60|uint64 transport sequence|
|68|uint64 echoed request nonce|
|76|uint64 source-observation sequence|
|84|float64 source time, seconds|
|92|float32 local-decode age, seconds|
|96|float32 pose processing duration, milliseconds|
|100|uint16 node count|
|102|uint16 morph count|
|104|per-node4 float32 quaternion xyzw + uint8 availability|
|after nodes|per-channel float32 weight0..1|

Maximum256 nodes/256 morphs:5480 payload bytes. Sample:509 payload bytes plus4 length bytes.
No frame pixels, raw landmarks, CPU-skinned vertices, source URL or credentials cross this link.
No pose samples/recording are written by default. Explicit manifest export writes only static
authored rest data. Shipped cross-language fixtures contain authored **synthetic** values only.

Malformed/truncated/oversized/version-mismatched/nonfinite data, nonunit quaternions, invalid
weights/flags/availability, request mismatch, reordered sequence/generation/source time and
within-connection session/rig/count/source-kind changes are rejected. Face-invalid nonzero
expression weights are rejected. A rejected/closed/timed-out connection discards its mailbox.
TCP connection ownership isolates producer incarnations: a new session requires a **new
connection** and sequence gate; delayed old-connection packets cannot enter its replacement.
Loopback is not authentication/encryption or a barrier against a malicious local process.
The Windows build callback also restricts Unity's **separate native profiler/player-connection**
listener to127.0.0.1 and disables multicast discovery in the produced `boot.config`; otherwise
Unity advertises the player on the LAN even in a non-development build. This is not a firewall
change or a general network-silence guarantee. Editor/Hub licensing and SDK telemetry are distinct.

Unity connect deadline150ms; complete response deadline/RTT budget200ms; receiver reconnect
wait250ms. Only the local bridge reconnects, **not the source camera**. Python request deadline
500ms, bounded send timeout100ms, one-client backlog1. Threads/processes have explicit shutdown.

### Receiver shutdown and Play Mode reloads

The worker exclusively owns the TcpClient from creation through connection, I/O and disposal.
Unity's main thread only signals cancellation and joins for at most one second. The existing
150ms connect, 100ms write and 200ms complete-response deadlines bound outstanding work; stop
checks before and after the connect wait prevent further work after observed cancellation.

The original receiver violated this ownership by closing the client from Dispose. A loopback
connect/shutdown regression on the installed Unity Mono reproduced the owner's exact
`NullReferenceException` inside `TcpClient.EndConnect`. The correction removes cross-thread
socket closing, not the exception through a broad catch. The same actual-source scenarios now
pass: 1000 connect/dispose iterations, shutdown with no response and shutdown with only a
partial response prefix. The complete portable suite passes 558 assertions; Unity Mono passes
the nine focused lifecycle assertions. These are not Unity Test Framework case counts.

Source and the morning standalone are both corrected. For an already-open Editor, **stop Play**,
allow Unity to finish recompiling, **clear the old Console errors**, then **press Play again**.
An old red Console entry does not disappear merely because its source was fixed. Re-exporting
an avatar or changing camera inputs is unnecessary for this receiver correction.

### Three different clocks

1. `source_time`: reference media time, or capture time relative to producer start. It is not
   the receiver's clock. A higher source generation may restart media time/observation sequence.
2. `source_age`: producer-local time since **local decode/rotation**, plus pose processing.
3. Receiver request RTT and mailbox residence use only its own monotonic clock.

Useful age bound = `source_age + completeRequestRTT + receiverMailboxResidence`.
There is no subtraction between clock origins, and this deliberately conservative bound includes
the pull wait. Regions become unavailable above600ms even if the last packet was well-formed.
It excludes phone exposure/encoding/network/upstream buffering: **not sensor/end-to-end latency**.

## Reproducible checks and evidence boundaries

From the repository root with its isolated Python 3.12 environment selected. These source-checkout
checks require `PYTHONPATH` below when the package is not installed in the selected interpreter:

```powershell
$env:PYTHONPATH = 'C:\devdesk\homedesk\TrickRoom\src'
& 'C:\devdesk\homedesk\TrickRoom\.venv\Scripts\python.exe' `
  'C:\devdesk\homedesk\TrickRoom\tools\generate_unity_fixtures.py' --check
& 'C:\Program Files\dotnet\dotnet.exe' run --project `
  'C:\devdesk\homedesk\TrickRoom\unity\PortableTests\PortableTests.csproj' --configuration Release
& 'C:\devdesk\homedesk\TrickRoom\.venv\Scripts\python.exe' `
  'C:\devdesk\homedesk\TrickRoom\tools\verify_unity_loopback.py' `
  --output 'C:\devdesk\homedesk\TrickRoom\.local\unity-loopback-new' --seconds 6
```

The portable .NET8 project links the actual C# protocol/socket sources; it has no external NuGet
package sources or Unity stubs. It is **not Unity component/visual qualification**.
The loopback tool starts the actual Python CLI and actual C# consumer, builds with the existing
SDK, probes readiness, reports aggregate-only timing and stops all owned bounded processes.
Use a new output directory. Deliberate readiness/disconnect probes can count as peer failures.
Synthetic timings include no inference and are not live FPS/latency promises.

Native checks use the installed licensed Editor, `Editor\ValidateStudio.cs` for real-engine
rest/camera/loss checks and a Windows standalone build, and the standalone's explicit bounded
`--trickroom-qualification <new aggregate report>` mode for Python-to-Unity application,
camera independence, synthetic RenderTexture pixel-difference evidence and disconnect hiding.
No desktop capture, camera pixels or pose samples are saved. Optional Test Framework cases are in
the package's `Tests\Editor`; they are distinct from the dependency-free native harness.

Prepare a **new owned staging copy**, preserving this relative layout:
`project\TrickRoomStudio` with Assets/Packages/ProjectSettings, and
`project\Packages\com.trickroom.posebridge` with the complete local package.
Do not copy Library/Temp/Logs or target the user's open project. The paths below deliberately
build a new staged player, not the installed morning player. No Editor may own the staged
project lock.

```powershell
$stage = 'C:\devdesk\homedesk\TrickRoom\.local\unity-qualification-new'
$project = Join-Path $stage 'project\TrickRoomStudio'
$player = Join-Path $stage 'player\TrickRoomStudio.exe'
$arguments = @(
  '-batchmode', '-nographics', '-projectPath', "`"$project`"",
  '-executeMethod', 'TrickRoom.Bridge.Editor.ValidateStudio.Run',
  '--trickroom-editor-report', "`"$stage\editor.json`"",
  '--trickroom-build', "`"$player`"",
  '-logFile', "`"$stage\editor.log`""
)
$build = Start-Process -FilePath `
  'C:\Program Files\Unity\Hub\Editor\6000.3.28f1\Editor\Unity.exe' `
  -ArgumentList $arguments -Wait -PassThru
if ($build.ExitCode -ne 0) { throw 'Unity qualification failed; inspect the staged log/report.' }
if (-not (Test-Path -LiteralPath "$stage\editor.json")) { throw 'No completed Editor report.' }
$report = Get-Content -LiteralPath "$stage\editor.json" -Raw | ConvertFrom-Json
if ($report.buildResult -ne 'Succeeded') { throw 'The staged player build did not succeed.' }
& 'C:\devdesk\homedesk\TrickRoom\.venv\Scripts\python.exe' `
  'C:\devdesk\homedesk\TrickRoom\tools\verify_unity_player.py' `
  --player $player --output "$stage\player-check"
```

Use fresh report/output names and an owned staging copy of the supplied project/package layout.
The build harness intentionally authors/saves the supplied scene/materials and configures its
Windows Mono build settings. Do not run it over a user's edited project or unrelated scenes.
The player check requires real graphics (**no** `-nographics`), launches only owned processes
and stops them within its bounded run. `--synthetic-preview` additionally opts into one 256px
image of the original synthetic room only, never a desktop/camera capture. It is off by default.

Current results and outstanding owner/manual qualification are tracked in
[TODO30](../TODO/30_UNITY_BRIDGE.todo) and the [journal](../JOURNAL.md).
The [aggregate validation receipt](evidence/unity-bridge-validation.json) records 163 focused
Python tests, 549 portable C# assertions, 158 native Editor checks/build and the actual 427-snapshot
D3D11 player run: 1521 visible/hidden avatar pixel differences, 0 errors, independent camera and
disconnect clearing. The normal graphical morning launcher separately delivered 214 packets in
12.01s and left no owned player/environment changes. Ruff, documentation links/TODO catalogue and
deterministic fixture checks pass.
The Unity Test Framework suite was not run; the real-engine harness was.

The later receiver correction has its own section in that receipt, preserving the first
milestone's results above. A fresh licensed native build passed 158 assertions; its new D3D11
player accepted 217 synthetic snapshots with 1527 changed avatar pixels, 42 visible renderers,
zero errors, independent camera and disconnect clearing. The qualified build is installed at
the existing morning-player path, with both bridge DLLs byte-matched. The earlier complete
build is retained at
`C:\devdesk\homedesk\TrickRoom\.local\unity-native\player-before-disposal-fix-20261108`.
These checks did not activate a camera or establish owner Play Mode/manual acceptance.

The [GUI/authored-scene receipt](evidence/studio-unity-integration-validation.json) records
the latest separate increment:91focused Python cases/Ruff,352native assertions and saved-scene/
material/idempotence checks, plus actual Tk -> D3D11 player qualification.98requests served,
97snapshots accepted,1510changed avatar pixels,42visible renderers,0Unity/Tk errors,
independent camera and loss clearing. An authored Runtime fixture simultaneously populates
black skeleton/face views and exercises stale/stop/shutdown without camera/SDK initialization.
All48package files and227player files byte-match staging; scene/meta also match. The previous
complete build is retained at
`C:\devdesk\homedesk\TrickRoom\.local\unity-native\player-before-gui-integration-20261108`.
The original bootstrap scene is preserved under
`C:\devdesk\homedesk\TrickRoom\.local\unity-studio-gui-20261108\before-assets`.
The initial misplaced-import compile failure and premature-readiness harness run are retained;
the corrected final run does not claim those attempts succeeded. A slow-source-reset regression
also prevents copied old calibration. Final physical-camera and owner-art acceptance remain open.

The later [workspace receipt](evidence/studio-workspaces-validation.json) qualifies the revised
UI separately:134focused Python cases,28native Studio groups and a fresh GUI-to-installed-player
run with94served requests/95snapshots,1513changed avatar pixels and0Unity/Tk errors.
Keyboard/search/replay preservation and minimum-size raw-status mapping are included.
The prior352-assertion Editor build was not repeated for a Tk-only layout change.
See [the workspace design and control inventory](19-studio-workspaces.md).

The separate [partial-input receipt](evidence/unity-partial-validation.json) records66focused
Python cases/Ruff, unchanged deterministic rig/wire fixtures,440real-Editor assertions/build
and230accepted D3D11 snapshots. All four partial conditions render, head rotation and facial
indicator transforms actually change/apply, camera remains independent, and loss clears.
Pixel differences are556upper-body,209shoulders,138head-only and397face-loss arms. These are
synthetic engineering evidence, not physical-camera accuracy or owner acceptance. The existing
saved scene is configured without replacing its room/camera layout;48package files and the
complete227-file installed player match qualified staging. Earlier receipts remain historical.

Synthetic-only CLI/C# RTT p50/p95 was 32.05/39.48ms, conservative local-decode age p95 was 54.70ms,
and producer pose p50/p95 was 6.30/7.13ms. With the actual native player running, producer pose
p50/p95 was 9.99/14.73ms. Different runs/workloads, no inference, no sensor latency or live FPS.

![Explicitly synthetic Unity room and technical mannequin, not live inference or owner artwork](images/unity-bridge-synthetic-room.png)

An automated synthetic render/build is not subjective model-art or owner-camera approval.
Issue mirroring was attempted and refused by the current Enterprise Managed User authorization;
Project inspection also lacks `read:project`. No issue/Project synchronization is claimed and
no account switching/authentication changes were attempted.
Pre-existing Python ghost depth/winding defects are unrelated and intentionally untouched.
Native MediaPipe usage telemetry remains [workstream18](../TODO/18_SDK_TELEMETRY_POLICY.todo);
local inference and suppressed logging do not establish network silence.
