# 08 - Source map

| Path | Responsibility |
|---|---|
| `src\trickroom\__main__.py` | Module entry point |
| `src\trickroom\cli.py` | Desktop/headless modes, explicit model setup and aggregate reports |
| `src\trickroom\video_export.py` | Lockstep owned inference, source-clock synthetic MP4 export and protected artifact publication |
| `src\trickroom\camera.py` | Safe source parsing, DirectShow devices, MJPEG/auth, latest capture, local-device errors and replay |
| `src\trickroom\models.py` | Official versioned model URLs, hashes and atomic downloads |
| `src\trickroom\state.py` | Image-free immutable points, expressions, face and observation contracts |
| `src\trickroom\tracking.py` | Same-frame pose/face inference, head crop, normalization and contours |
| `src\trickroom\filters.py` | Time-aware One Euro motion filtering and reacquisition resets |
| `src\trickroom\runtime.py` | Owned inference, coalesced replay commands, seek generations, latest observations and status |
| `src\trickroom\worker_lifetime.py` | Windows job ownership for the isolated native tracking process |
| `src\trickroom\face_response.py` | Session-only calibration, bounded response and immutable independent FaceSettings copies |
| `src\trickroom\face_topology.json` | Licensed static face connectivity; avoids native SDK imports in Studio |
| `src\trickroom\debug_views.py` | Isolated opt-in raw input and black skeleton/face diagnostics |
| `src\trickroom\credentials.py` | Windows-user-encrypted local defaults, never repository secrets |
| `src\trickroom\render.py` | Synthetic stage, character placement, optional diagnostics and HUD |
| `src\trickroom\graphics_worker.py` | Bounded single-owner rendering/control queue, status snapshots and OpenGL cleanup |
| `src\trickroom\avatar.py` | Reference-driven cached geometry, materials, expression parts and posing |
| `src\trickroom\raster.py` | OpenGL3.3 per-pixel depth, synthetic-alpha composition and resource lifecycle |
| `src\trickroom\room.py` | Pinhole-projected lab surfaces, bounded backdrop cache and decorative floor shadows |
| `src\trickroom\assets\profile.py` | Version1 humanoid names, shape controls, gaze mode and resource limits |
| `src\trickroom\assets\gltf.py` | Bounded GLB/accessor/node/skin/material/morph/clip validation and import |
| `src\trickroom\assets\animation.py` | Clip sampling, global transforms, morph-before-skin deformation |
| `src\trickroom\assets\retarget.py` | Fixed-length live FK, visibility, expressions/gaze and model mode state |
| `src\trickroom\bridge\` | Exact rest binding, independent role eligibility/rest-anchor rebasing, bounded image-free TRP1 and explicit sources |
| `src\trickroom\bridge\studio.py` | GUI-owned latest observation/configuration mailbox and bounded loopback pose-output worker |
| `Start-Godot.cmd` / `tools\start_godot.py` | Camera-free paired launch, static binding, Windows process ownership and linked shutdown |
| `Open-Godot-Editor.cmd` | Start Studio plus the editable stage with a non-serialized GLB rest preview and F5 pairing |
| `src\trickroom\bridge\godot.py` | Stage-specific metadata checks and compact, render-free control rig |
| `godot\project.godot` / `godot\stage.tscn` / `godot\stage.gd` | Authored 3D room, independent cameras, status and presentation lifecycle |
| `godot\pose_stream.gd` | Bounded TRP1 pull, validation, reflected rotation conversion and expiry |
| `godot\actor.gd` / `godot\region.gdshader` | Native GLB load, skeleton, expression bindings and dominant-role visibility |
| `godot\joggers.gd` | Optional garment-only spring physics, pin falloff and demo leg exercise |
| `godot\cameras.gd` / `godot\floor.gdshader` | Independent shot control and synthetic calibration grid |
| `godot\recording_bar.gd` | Source/take selection, two independent recording controls, playback clock, timeline and library |
| `godot\motion_take.gd` | Rig-bound TRT1 samples, visibility lifetime, sparse gaps, time index and validated random access |
| `godot\recording_store.gd` | Local directory reservation, library path checks and completed-file publication |
| `godot\stage_movie.gd` | Clean 3D preview texture, bounded JPEG work and segmented clocked silent AVI recording |
| `tools\check_godot.py` / `godot\tests\check_stage.gd` | Isolated Studio, native receiver, camera events, pixel and optional public-inference tests |
| `tools\check_godot_takes.py` / `godot\tests\check_takes.gd` | Native simultaneous recording, motion-only and film-only routes, loss, re-film, fresh load and independent AVI decoding |
| `unity\Packages\com.trickroom.posebridge\` | Portable C# receiver, main-thread avatar driver, independent camera and original technical studio |
| `unity\TrickRoomStudio\` | Ready-made Unity6.3 LTS project, authored room/rest-preview scene and persistent materials |
| `unity\Packages\com.trickroom.posebridge\Editor\CreateStudio.cs` | Non-destructive additive authoring and persistent material/scene assets |
| `unity\Packages\com.trickroom.posebridge\Editor\ValidateStudio.cs` | Native save/reload, strict rig/loss/camera/idempotence checks and player build |
| `unity\PortableTests\` | Real C# protocol/socket tests without Unity stubs or external test packages |
| `tools\generate_unity_fixtures.py` | Reproducible static sample rig and authored synthetic cross-language fixture |
| `tools\verify_unity_loopback.py` | Bounded actual Python CLI to actual C# receiver with aggregate-only timing |
| `tools\verify_unity_player.py` | Bounded real Unity standalone, GPU synthetic comparison and disconnect checks |
| `tools\check_studio_unity.py` | Actual GUI/native player, optional partial/head-expression GPU fixtures and image-free Runtime/debug/shutdown qualification |
| `Start-UnityDemo.ps1` / `.txt` | Explicit no-camera producer and optional owned standalone launcher |
| `src\trickroom\assets\motion.py` | Bounded rig-pose interpolation and explicit loss/reacquisition states |
| `src\trickroom\assets\kinematics.py` | Rest-aware limb aiming and bounded two-bone solving |
| `src\trickroom\assets\presentation.py` | Imported model scale calibration, stage placement and head view |
| `src\trickroom\demo.py` | Explicitly synthetic authored motion and cropped-body demonstration |
| `src\trickroom\studio.py` | Modern native sidebar/stage/inspector, mapped source-aware sizing, five persistent workspaces, private finder/auth disclosure and GUI Unity reset barrier |
| `src\trickroom\ui_theme.py` | HarborDaylight/DeepSeaFoam semantic palettes, precompiled native themes, cached corner/icon assets and retained control classes/bindings |
| `tests\test_studio_workspaces.py` | Privacy-safe matching/discovery, navigation state preservation and hidden-source/escape behavior |
| `tests\` | Network-free unit and local-loopback regression tests |
| `tools\verify_tracking.py` | Explicit actual-model/public-fixture and reacquisition checks |
| `tools\verify_stream.py` | Real MJPEG/inference/render loop on local public-fixture transport |
| `tools\check_studio.py` | Native keyboard/pointer/focus/search/replay/layout/scaling, mapped raw status, visible dark-stage pixels and own-window synthetic captures |
| `tools\check_studio_theme_performance.py` | Read-only Git-baseline comparison at identical drawable size; update/heartbeat/render throughput and unchanged50ms cached-switch gate |
| `tools\check_replay_timeline.py` | Native pause/seek/EOF/layout checks with generated or explicitly supplied recorded input |
| `tools\check_ui_responsiveness.py` | Background-timestamped Tk drag events and heartbeat latency in actual Studio |
| `tools\ui_capture.py` | Application-HWND-only UI evidence, invalid-handle rejection and unavailable-desktop skips |
| `tools\render_gallery.py` | Original synthetic documentation images/GIF/hash manifest |
| `tools\render_avatar_gallery.py` | Authored character/body/head turnarounds and expression review |
| `tools\render_room_gallery.py` | Perspective lab views, camera/projection parameters and visual hashes |
| `tools\blender\` | Real Blender fixture creation, source preflight, export and numerical sampling |
| `tools\verify_blender_models.py` | Blender/runtime numerical comparison and model rendering evidence |
| `tools\check_model_studio.py` | Native asynchronous import, mode, failure-retention and cleanup checks |
| `tools\check_motion_studio.py` | Native motion, calibration, loss-state and diagnostic-isolation checks |
| `tools\verify_motion_upgrade.py` | Explicit local-video every-frame rig comparison with synthetic/aggregate-only outputs |
| `tools\build_blender_handbook.py` | PDF/HTML authoring guide with source citations, page count and bounds gates |
| `tools\check_docs.py` | Local documentation links, TODO status/dependencies and cycles |
| `tools\record_evidence.py` | Sanitized aggregate receipts and an explicit working-tree hash |
| `Setup-TrickRoom.ps1` | Isolated Python/dependency/model setup |
| `Start-TrickRoom.ps1` | Source-runnable desktop launcher |
| `requirements-lock.txt` | Verified Windows/Python 3.12 dependency constraints |
| `TODO\` | Stable numbered workstreams and acceptance evidence |
| `JOURNAL.md` | Technical history, including failures and limitations |

`.txt` copies of the PowerShell scripts are byte-identical sharing copies, not separate
implementations. `models\*.task`, `.venv` and `.local` are ignored. `.agent-context` is
versioned here and must contain only publishable, non-sensitive continuity.

Ordinary Studio does not require a second project, OBS, Blender, a cloud service or GitHub.
The optional [Godot stage](21-godot-stage.md) uses the shared GodotTools launcher, not
another project's application environment.

For the task/control map, public research, source anchors and UI evidence boundaries, read
[Studio workspaces](19-studio-workspaces.md).
For current named themes, retained controls, scaling and the still-failing cached-switch target,
read [modern Studio](20-modern-studio.md).
