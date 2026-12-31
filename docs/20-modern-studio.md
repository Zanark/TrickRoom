# 20 - Modern Studio: HarborDaylight and DeepSeaFoam

Workstream: [TODO33](../TODO/33_STUDIO_VISUAL_DESIGN.todo).
The modern shell is implemented; **performance sign-off and owner aesthetic acceptance remain
open**. Measured steady-state rendering does not regress in the controlled demo comparison,
but one cached theme-switch sequence exceeds the unchanged50ms engineering target.

![Final native Studio in both themes, at minimum size and with doubled fonts](images/studio-modern-contact-sheet.png)

*Actual own-window synthetic captures: HarborDaylight, DeepSeaFoam,1020x720 laptop-source setup,
and DeepSeaFoam with2x startup font scaling. The bottom-right capture is1440x900, not the
1289x873 minimum measured in that run. Camera selection opened nothing; the character is
scripted. These are not mockups, physical-camera evidence or a multi-monitor DPI certification.*

## Start here

Restart an older GUI yourself; another running instance is not updated or terminated.
For a safe first look, run:

```powershell
& 'C:\devdesk\homedesk\TrickRoom\Start-TrickRoom.ps1' -Demo
```

The top **sun / HarborDaylight** and **moon / DeepSeaFoam** buttons select the themes.
Changing theme, page or disclosure does not connect a camera, reset calibration or change
rendered anatomical left/right. Theme choices are session-local.

The composition has three stable areas: task navigation on the left, the synthetic stage
in the centre, and one settings inspector on the right. Stage body/face labels, connection
mode and the bottom raw-debug warning remain outside the rendered image and clean output.
**Start, Avatar, Motion, Outputs and Debug** retain all nine numbered control sections.
The [workspace inventory](19-studio-workspaces.md#control-inventory-and-initial-disclosure)
explains the preserved settings; this chapter describes their current presentation.

## Laptop camera and Unity, together

1. Open the existing Unity project
   `C:\devdesk\homedesk\TrickRoom\unity\TrickRoomStudio` in Unity6.3 LTS.
   Load `C:\devdesk\homedesk\TrickRoom\unity\TrickRoomStudio\Assets\TrickRoomDemo.unity`.
   The Edit Mode mannequin is an explicitly untracked rest preview.
2. Press Unity **Play** and open **Game**. Use Editor or the standalone player, not both
   consumers on the same port. **Launch Player** is the standalone alternative, not required
   beside an already-playing Editor.
3. In the new GUI, choose **Outputs / Unity output / Start Unity output**. Keep the matching
   default port39570. The camera-free demo should now animate the technical Unity mannequin.
   There is no separate CLI camera producer to run alongside GUI output.
4. Choose **Start / Camera & input / Laptop / USB camera**, device number **0**, then
   **Connect** to explicitly replace the demo with real input. Windows may enumerate another
   camera at0; choose the appropriate number if necessary. Selection alone opens nothing.
5. For the phone instead, Disconnect and wait for shutdown, choose **IP Webcam / video file**,
   enter the same app's video endpoint, and Connect. **Authentication** unfolds username/
   password when needed; masked IP fields and their session values survive local selection.
6. In **Outputs**, choose **Open tracking debug** for black skeleton and connected-face
   windows. **Debug / Tracking input** shows availability, expressions and timing. Raw camera
   debug is a separate default-off option, never enabled by this shortcut.
7. Check Unity's applied-tracking HUD and accepted count, not only Studio's sender status.
   Eligible head/face, shoulders and arm segments can remain visible without hips; missing
   torso/legs stay hidden. Fixed rest anchors are authored placement, not measured body position.

The two renderers use the same Runtime observation, not two trackers or two camera sessions.
Unity's sample is not automatic import of the GLB selected in Python. See the
[Unity guide](18-unity-bridge.md) for rest-contract, shutdown, camera and partial-input limits;
see [camera setup](01-camera-and-studio.md) for permissions and framing.

## Detailed settings without a crowded first screen

**Connect** is early in camera setup, before secondary rotation/smoothing/demo options.
Source-specific fields replace irrelevant fields rather than showing both. Authentication,
face response, private debug and fly-camera controls unfold explicitly; nothing is removed
or secretly disabled by folding.

Press **Ctrl+F**, or the inspector's search icon, to expose the normally hidden finder.
Try `jaw gain`, `Unity`, `raw` or `password`. Results reveal/focus existing controls but never
press buttons, change checkboxes, switch source or read field values. **Ctrl+1..5** chooses
pages. Tab/Shift+Tab reaches controls and scrolls them into view; Space/Enter activates
disclosure headers. A finder Escape closes search only; ordinary Escape releases fly capture
first, then disconnects.

![Current native Motion inspector with a focused finder and exposed face controls](images/studio-modern-motion.png)

*Final-source HarborDaylight at1020x720, with Facial response expanded, a visible finder focus
outline and native full-width gain sliders. The inspector is deliberately scrolled: it does
not claim every control fits simultaneously. No personal calibration or expression was saved.*

Eight face gains still span0.25..3. FOV remains20..120degrees and fly speed0.5..8m/s.
Numeric readouts and existing variables/commands are preserved. No parallel beginner/expert
settings model was introduced. Folding preserves active input/replay, loaded assets, completed
calibration and independently opened debug windows; folding is not turning an option off.

## Visual system and implementation choice

HarborDaylight uses pale harbor surfaces, dark teal text and restrained seafoam accents.
DeepSeaFoam uses dark ocean surfaces, light text and brighter seafoam actions. Primary actions,
selected navigation, warnings, disabled states and keyboard focus have separate semantic colors.
Internal theme identifiers remain `light` and `dark` for compatibility.

| Token | HarborDaylight | DeepSeaFoam |
|---|---|---|
| Canvas | `#eef5f4` | `#081c23` |
| Surface | `#ffffff` | `#102c35` |
| Text | `#153638` | `#e7f5f1` |
| Muted text | `#536e70` | `#a7c7c5` |
| Border | `#c4d7d3` | `#31565c` |
| Accent | `#08776d` | `#70d9bd` |
| Accent-soft | `#d8eee8` | `#1c4946` |
| Warning | `#8a5100` | `#ffd08a` |

The complete tokens are `PALETTES` in `src\trickroom\ui_theme.py`. Segoe UI is preferred when
available, followed by locally installed SF Pro Text, Noto Sans, DejaVu Sans or Tk's default.
Fonts and original icons are not downloaded.

The Apple/Material-inspired request informs hierarchy, spacing, rounded surfaces and reduced
first-screen load; **it is not Apple, Material, WinUI or accessibility certification**.
The verified disclosure/navigation/keyboard/focus references and tradeoffs are recorded in
[guide19's research lenses](19-studio-workspaces.md#research-lens1-task-structure-and-information-architecture).
Earlier Apple layout Markdown informed the design; the Material3 page returned a script shell,
not a fully read specification. Two later guessed Apple data-endpoint refreshes returned404;
they provide no additional research evidence.

Native Tk/ttk was retained rather than adding Qt or a browser runtime. Buttons, fields,
notebook navigation and scales keep their native classes, focus and pointer bindings.
Pillow creates cached antialiased corner/icon assets in memory. Native fills plus four small
corner overlays replaced tiled button/card/field/badge backgrounds after actual repaint profiling.
The scale track uses a wide cached strip with explicit native minimum dimensions; it does not
enlarge the control. Both themes compile once before widgets are built.

`Studio._fit_setup_layout` waits until controls are actually mapped, then fits the taller
local/IP connection paths using the existing tick, not a new polling timer. The tested
normal/1.5x font runs use1440x900 startup and1020x720 minimum geometry;2x uses1440x900 startup
and1289x873 minimum. Screen capacity bounds fitting, while the inspector still scrolls.

## Performance: what passed, and what did not

`tools\check_studio_theme_performance.py` loads the Git baseline Studio without checking out
or reverting files. Legacy -> HarborDaylight -> DeepSeaFoam -> legacy each run for4seconds,
after warmup, with the same current renderer, authored demo and720x520 drawable viewport.
Heartbeat lateness is measured against a16ms schedule. Six cached switches include both the
theme command and native event/repaint processing.

| Current-source metric | Legacy brackets | HarborDaylight run | DeepSeaFoam run |
|---|---|---|---|
| Renderer calls/second | 19.74 /20.25 | 20.50 | 20.47 |
| Tk update p95, ms | 5.75 /5.43 | 4.81 | 4.34 |
| Heartbeat lateness p95, ms | 4.81 /4.23 | 5.43 | 4.48 |
| Cached theme switch p95, ms | Not sampled | **60.46: fail** | 49.43: pass |

Steady-state update/heartbeat/throughput budgets pass in both themes; assets are reused and
there are no callback errors. The **overall benchmark is false**, because the HarborDaylight-
initialized switch sequence exceeds50ms. Its median/max are53.53/61.14ms; the DeepSeaFoam-
initialized sequence's are46.37/49.52ms. Each sequence alternates light/dark three times:
these are run-level samples, not isolated proof that switching to one theme is always slower.
The target was not weakened. No claim of maximum FPS, guaranteed live latency, cold-start
improvement or complete performance qualification follows from these short shared-machine samples.

Earlier implementations and failed receipts are retained. Theme compilation and larger image
tiles helped, but native fills with fixed corners addressed the main tiled-button repaint cost.
Transparent-centre images, a single copied native theme and shared named fonts did not solve
the residual latency and were not retained as production shortcuts.
Further optimization should profile a remaining mechanism, not repeat those blind experiments.

## Scoped evidence and remaining work

Final native Windows checks pass35groups at normal,1.5x and2x startup font scaling, with zero
callback errors. They exercise native pointer/keyboard/focus/search, scrolling, replay,
minimum-size privacy status and theme asset reuse. A dark-stage pixel assertion, not merely
an allocated image object, proves visible synthetic content at every scale.
The last focused workspace/responsiveness batch passes30Python cases and Ruff; earlier70,
134and440counts belong to their earlier scopes, not a new full-suite run.

Fresh final-source GUI -> installed D3D11 player:98requests served,227snapshots,1519changed
avatar pixels and0Unity/Tk errors. Upper-body/shoulder/head-only/face-loss-arm comparisons are
570/210/145/415pixels; actual partial head movement and expression transforms pass.
Camera independence, stale/disconnect clearing, image-free Runtime/debug routing and owned
shutdown pass. Measured player startup was9.993s; no cause or startup-speed guarantee is inferred.
No Unity rebuild was necessary for this Tk-only change.

The [scoped receipt](evidence/studio-modern-validation.json) preserves source/report/image hashes,
native results, the failed current benchmark and optimization history separately.
No physical camera, private recording/model, raw/pose recording, new dependency or sibling
environment was used. No Blender export contract changed; the83-page authoring handbook was
not rebuilt.

**Still open:** the50ms cached-switch gate, owner visual/usability acceptance, live-camera/
tracking/art qualification and blocked GitHub mirroring. Existing imported ghost-renderer
depth/winding/preprocessing defects, root/floor/contact, arbitrary Unity avatar import and
SDK telemetry policy remain separate work.
