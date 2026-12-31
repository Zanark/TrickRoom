# 19 - Studio workspaces and control discovery

Workstream: [TODO32](../TODO/32_STUDIO_WORKSPACES.todo).
The goal is a simpler everyday workflow **without removing expert controls**. This is a
task-oriented layout over the existing Python/Tk Studio, not a replacement tracker or renderer.

**Historical TODO32 milestone:** its screenshots/counts below remain that qualification.
For the current rounded HarborDaylight/DeepSeaFoam shell and its separate evidence, including
the open50ms cached-switch gate, read [modern Studio](20-modern-studio.md).

![Revised Studio in camera-free synthetic demo mode](images/studio-workspaces.png)

*Actual native Studio window. Start is selected; source controls, body/face status and the
raw-debug OFF indicator remain visible. The character is scripted, not camera inference.*

## Everyday route

1. **Start:** choose Laptop / USB camera or IP Webcam / video file, then Connect. Source
   selection alone opens nothing. Use Test from video for an existing recording instead.
2. **Outputs:** start Unity output or open clean output. Open tracking debug enables only
   black skeleton/face windows, never raw camera input.
3. **Debug:** inspect detector availability, timing and expressions. Unity's applied HUD,
   not the sender's Last sent rig, establishes what the receiver accepted.
4. **Avatar / Motion:** load a prepared GLB or adjust rig/face behavior when needed.

Use the [camera guide](01-camera-and-studio.md) for framing and source errors, and the
[Unity guide](18-unity-bridge.md#morning-test-on-this-machine) for the supplied project.
These are routes through the controls, not enforced wizard steps.

## Control inventory and initial disclosure

Every existing numbered section survives. Widgets and variables are constructed once; pages
retain independent scroll positions and settings. These are the initial states:

| Workspace | Sections | Available controls |
|---|---|---|
| Start | 01 Input, open | IP/local choice; local device0..999; masked source/reveal; separate auth; rotation/smoothing for next connection; Connect/Disconnect; demo/crop; video picker/replay |
| Avatar | 02 Blender Model, open | GLB and optional mapping profile; live/bind/exported clips; recalibrate; built-in avatar; model report |
| Motion | 03 Rig Motion open; 04 Face Response folded | World/image coordinates; enhanced motion; limb constraints; labelled relaxed loss; face shaping; neutral/range/clear calibration; eight response gains |
| Outputs | 09 Unity Output and05 Presentation open; 08 Ghost Camera folded | Unity port/start/stop/status; safe debug shortcut; mirror/contour/joints/head detail/room; clean window; imported-model fly view/FOV/speed/reset |
| Debug | 07 Tracking Input open; 06 Private Debug Windows folded | Capture/inference/availability and expression meters; individually controlled raw input, black skeleton and black face windows |

Face gains cover left/right blink, jaw, smile, left/right brow and horizontal/vertical gaze.
Gain, FOV and speed sliders now show numeric values beside them. Gains span0.25..3,
FOV20..120degrees and fly speed0.5..8m/s. These remain presentation/response adjustments,
not corrections to sensor accuracy. Rig constraints do not retrofit enhanced motion into the
procedural Studio character; Unity evaluates its own fixed rig. See [motion](15-core-motion-upgrade.md).

Local mode hides the IP/auth fields instead of deleting their values. IP mode hides the local
device field. Disconnect before switching an active source; the source guards still apply.
Camera choice/device, page expansion and search are session-local, not newly saved preferences.

![Minimum-size Studio with laptop device0 selected](images/studio-workspaces-minimum.png)

*1020x720 native window, camera-free demo. Local fields replace IP/auth fields; the sidebar
scrolls while the privacy indicator remains mapped inside the window. No device was opened.*

## Finding a detailed control

Press **Ctrl+F**, type a label or a supported alias, then choose a result with Down/Up and
Enter, or double-click it. Try `Unity`, `jaw gain`, `password` or `raw`.
The finder selects the workspace, expands the section, scrolls and focuses the control;
**it never presses the button, changes a checkbox or connects a source**.

Matching uses case-insensitive AND terms and puts an exact label ahead of broader matches.
Only static labels, section/workspace names and predefined aliases are indexed. Widget values,
URLs, passwords, dynamic status, observations and model/dropdown values are excluded.
The native receipt has67static catalogue entries including section anchors; this is **not**
a claim that there are exactly67settings or that every possible query has been tested.

If an IP field is hidden for laptop input, discovery explains how to choose IP Webcam without
switching automatically. Locked controls focus their section and explain the lock. Search
Escape closes results only; it does not disconnect. Search and ordinary focused controls do
not feed ghost-camera movement keys.

## Keyboard, navigation and persistent status

| Action | Keyboard / behavior |
|---|---|
| Choose a workspace | Ctrl+1..5; native Ctrl+Tab / Ctrl+Shift+Tab |
| Find a control | Ctrl+F; Down/Up choose; Enter navigates; Escape closes finder |
| Fold a section | Tab to header, Space or Enter |
| Reach scrolled controls | Tab/Shift+Tab; focused interactive controls scroll into view |
| Fold everything | Collapse all also resets every page's scroll position |
| Leave captured fly view | Escape releases pointer; outside search, a later Escape disconnects |

Switching pages releases ghost pointer capture/held movement; it does **not** reset the source,
model, completed calibration, replay, gain values or independently opened debug windows.
Folding is not disabling: an enabled private debug window can remain open behind a folded section.

Connection/body/face status stays above the stage. The bottom privacy strip explicitly reports
raw camera debug OFF or warns when raw debug is ON. It reserves layout space before the expanding
preview, including at the minimum window size. The warning is not a screen-capture exclusion,
an anonymity promise or a network-silence guarantee.

![Advanced facial controls with numeric gains](images/studio-workspaces-motion.png)

*Real camera-free Studio with Face Response expanded and a test gain adjustment. Scroll and
focus checks exercise expert controls; no personal calibration or expression was recorded.*

## Research lens1: task structure and information architecture

The requested workflow is source -> presentation -> diagnose, with occasional model/response
adjustment. Five stable pages separate those tasks without asking a newcomer to understand all
nine technical sections at once. Important sections begin open **within their own workspace**;
secondary face/raw/fly controls remain one explicit disclosure away.

[NN/g progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/)
informed this separation of common and advanced choices.
[Microsoft NavigationView guidance](https://learn.microsoft.com/en-us/windows/apps/design/controls/navigationview)
informed stable task navigation, but this implementation uses a native Tk Notebook, not WinUI.
The five categories are a design hypothesis grounded in the requested workflow and actual
controls, not the result of measured user studies.

Source: `src\trickroom\studio.py:38-123` (`WORKSPACES`, section metadata and matching);
`Studio._build:375` constructs all existing sections in persistent page containers.

## Research lens2: state and data boundaries

Navigation must not masquerade as a camera operation. Pack-hidden source fields preserve the
session values, while source guards reject edits during active capture/shutdown. Discovery
indexes labels rather than personal configuration. Page state is separate from Runtime state;
changing a view cannot reset a recording or make an unavailable joint valid.

Source: `Studio._workspace_changed:916`, `_index_controls:974`, `reveal_control:1038`,
`_camera_input_controls:1440` and `_start_source:1528`.
Focused tests and actual active-replay navigation check these boundaries.

## Research lens3: integration and ownership

The layout leaves Tk on the UI thread, renderer/OpenGL mutations on GraphicsWorker and native
tracking in the owned child process. Outputs starts only the bounded image-free Unity bridge.
The same Runtime observation feeds Studio/debug and Unity; it does not open another camera.
Face configuration is copied from immutable graphics status behind the existing reset barrier.
See [architecture](02-architecture.md) and the [Unity contract](18-unity-bridge.md).

Source: `Studio.open_tracking_debug:1881`, `toggle_unity:1886`, `_update_unity:1910`,
`_render_command:1988` and `_tick:2146`; `src\trickroom\bridge\studio.py`.
Studio GLB selection, bind/clip, mirror and relaxed-loss presentation do not silently transfer
to Unity. The technical mannequin is not automatic Blender artwork import.

## Research lens4: interaction patterns and tradeoffs

[Microsoft keyboard guidance](https://learn.microsoft.com/windows/apps/develop/input/keyboard-interactions#custom-experiences-and-efficient-keyboarding)
and [W3C Focus Visible guidance](https://www.w3.org/WAI/WCAG22/Understanding/focus-visible.html)
informed reachable focus, explicit shortcuts and focus-following scroll.
[Legacy Win32 disclosure guidance](https://learn.microsoft.com/en-us/windows/win32/uxguide/ctrl-progressive-disclosure-controls)
was treated as historical Windows7-era guidance, not a current product requirement.

Keeping Tk preserves existing callbacks, variables, worker ownership and packaging. A framework
rewrite would add risk unrelated to the user's workflow. A sequential wizard would obstruct
replay/debug/model iteration; duplicated beginner/expert forms would risk state divergence.
The finder compensates for controls being on another page, at the cost of maintaining aliases
and page descriptions. Native checking found two real failures, not merely theoretical risks:

- Binding FocusIn to every container made non-interactive TFrames native tab stops. Focus-scroll
  bindings now target interactive ttk controls only; sibling stacking matches visual order.
- Packing the privacy footer after expanding content could unmap it. The footer now reserves
  space first; minimum-size raw-OFF and raw-ON assertions check actual mapping and bounds.

Source: `Studio._bind_workspace_controls:930`, the footer in `_build`,
and `tools\check_studio.py`. These are native Tk checks, not WinUI/WCAG certification or
screen-reader, high-DPI, contrast-ratio and multi-monitor qualification.

## Research lens5: synthesis, evidence and remaining uncertainty

The final changed-source batch passes134focused Python cases and Ruff. Actual native Studio
passes28check groups, retains all nine sections, exercises keyboard/search/active replay and
captures default/minimum/expert/privacy layouts with zero callback errors.
The final actual GUI -> installed D3D11 player run serves94requests and accepts95snapshots,
with1513changed avatar pixels,42renderers and zero Unity/Tk errors. The snapshot/request counters
come from different sides of the qualification; they are not a claimed one-to-one packet audit.
Camera independence, stale clearing and owned shutdown pass.

The [workspace receipt](evidence/studio-workspaces-validation.json) records final hashes,
scope and failed attempts. The [separate scene/GUI receipt](evidence/studio-unity-integration-validation.json)
records the earlier352-assertion Unity authoring/build milestone, not a new Editor build for this UI.
Only reviewed own-window synthetic images are published. No physical camera, personal model/
recording, raw pixels or pose samples were used for this increment.

**Unresolved:** human usability, physical-camera/framing/tracking quality and owner-art acceptance.
The old Python imported-model ghost branch's preprocessing/depth/winding defects remain untouched;
making its controls discoverable does not fix them. Root/floor/contact calibration, arbitrary Unity
avatar import and SDK telemetry policy remain separate work. No Blender export contract changed,
so the83-page authoring handbook was not rebuilt.

## Knowledge map

| Question | Evidence / next reading |
|---|---|
| Where is each setting? | Inventory above; [camera and Studio](01-camera-and-studio.md) |
| What is detector truth versus presentation? | [Tracking](03-tracking-and-confidence.md), [debug views](13-debug-views.md) |
| Who owns pixels, UI, graphics and sockets? | [Architecture](02-architecture.md), [source map](08-source-map.md) |
| Why do Unity and Studio show different characters? | [Unity setup and fixed-rig contract](18-unity-bridge.md) |
| What is automatic versus owner acceptance? | Two receipts above; [TODO32](../TODO/32_STUDIO_WORKSPACES.todo), [journal](../JOURNAL.md) |
