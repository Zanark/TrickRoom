---
title: "Private input and tracking debug views"
description: "Opt-in raw input plus black-background skeleton and connected facial landmarks."
---

# Private debug views

Under **Debug**, **Private Debug Windows** provides three independently controlled windows.
All start off on every launch; none is part of the avatar image or clean output.
**Outputs / 09 UNITY OUTPUT / Open tracking debug** is a shortcut for the two black numeric windows
only. It never enables raw input, starts capture or saves a frame. Use the individual06
checkboxes/window close buttons to disable them again.

| Option | What it shows |
|---|---|
| Raw input camera (private) | The actual rotated source frame paired with a completed inference result |
| Detected skeleton on black | Eligible pose points and their skeletal connections, without avatar/room/pixels |
| Detected face mesh on black | Detected facial points, tessellation, feature contours and iris connections |

## Orientation and freshness

The input is shown after the configured camera rotation and before model-specific downsampling/
face cropping. It is **unmirrored**, matching the coordinates used for inference. The black
tracking windows use that same input orientation; **Mirror output** affects the avatar, not these
diagnostics. The facial mesh is fitted for inspection using original image pixel proportions,
so portrait input does not squash the face.

Frame IDs identify the observation. Raw and numeric data are published together. A latest captured
frame can be ahead of this processed-input debug frame because inference intentionally skips
old capture frames. These are input diagnostics, not a sensor-to-display latency measurement.
The skeleton uses the same configured motion smoothing as the normal pose output; the facial
mesh uses the normalized detected landmark coordinates, not the avatar's mesh vertices.

The inference child sends raw frames only while enabled and at up to 15 Hz. Raw and numeric
debug views use the same paired snapshot when that preview is present. Face-connectivity data
is packaged statically, so these windows do not import the native SDK into the studio process.
Enhanced rig poses and calibrated facial response never replace the raw debug observations.

Old results clear after the existing600ms freshness boundary. Disconnect/stop clears the retained
raw frame immediately. Closing the raw window unchecks its option and disables retention.
If it remains checked through a reconnect, it resumes for the explicitly reconnected source.

Explicitly paused recorded input is the numeric-only exception: skeleton/face windows may retain
the selected sample, labelled **PAUSED REPLAY / unmirrored / no camera pixels**. Its timestamps
and detector counts do not advance. Raw preview still expires normally, even while paused.
Seeking discards old samples and their private preview before accepting the new generation.
This inspection mode never extends live-source freshness or survives a disconnect/error.

The scripted avatar demo is not a detection source: these windows wait for actual camera/replay
observations rather than inventing a detected face mesh from the avatar geometry.

```mermaid
%%{init: {"theme":"base","themeVariables":{"primaryColor":"#2d333b","primaryTextColor":"#e6edf3","primaryBorderColor":"#6d5dfc","lineColor":"#8b949e","background":"#161b22"}}}%%
flowchart TB
  I["Rotated input"] --> T["Tracking"]
  T --> O["Image-free observation"]
  O --> A["Avatar and clean output"]
  O --> B["Black skeleton / face debug"]
  O --> U["Explicit GUI Unity output: image-free pose"]
  T --> G{"Raw debug enabled?"}
  G -->|Yes| P["One private read-only frame copy"]
  P --> W["Separate raw-input window"]
  G -->|No| N["No retained debug pixels"]
```

## Privacy

Raw preview is deliberately unmasked. It can show your face, room and anyone else in frame.
Its window is an ordinary desktop window, **not capture-excluded**. A full-monitor recording
can capture it. Capture only the intended clean output and verify your capture application's
behavior; the application cannot guarantee every external screen-capture configuration.

Enabling a debug view does not start a camera, record video or save frames. There is no automatic
raw/landmark dump. Debug window rendering is capped at15updates/second to limit extra UI work.
The main output remains synthetic even when raw debug is open.
The persistent bottom strip reports **RAW CAMERA DEBUG OFF** or warns **RAW DEBUG ON**.
It remains visible when changing workspaces or folding sections. Folding/navigating does not
uncheck raw debug or close its window; use the checkbox/window close button.
The indicator is a warning, not a capture-exclusion guarantee.
Black numeric views render on the graphics worker; Tk only installs their completed images.
They share the same seek-epoch and stale-result rejection as the avatar. Raw pixels remain on
their separately enabled debug path and are never submitted to the avatar renderer.

![Visible raw-debug opt-in warning at minimum window size](images/studio-workspaces-raw-indicator.png)

*Own-window synthetic UI qualification with the raw option enabled but no capture source.
This tests indicator mapping/visibility, not real-camera raw preview; no raw pixels were saved.*

```mermaid
%%{init: {"theme":"base","themeVariables":{"primaryColor":"#2d333b","primaryTextColor":"#e6edf3","primaryBorderColor":"#6d5dfc","lineColor":"#8b949e","background":"#161b22"}}}%%
stateDiagram-v2
  [*] --> Off
  Off --> Enabled: Explicit checkbox
  Enabled --> Waiting: No current input
  Waiting --> Visible: Fresh processed frame
  Visible --> Waiting: Stale or disconnected
  Visible --> Off: Close window or uncheck
  Waiting --> Off: Close window or uncheck
```

## Local authentication defaults

Requested defaults are stored only in `.local\camera-auth.dpapi`, encrypted for the current
Windows user. The actual values are not documented, logged, hard-coded or stored in context.
Cloning the repository does not copy this ignored local file.

The CLI prefills the normal masked password field from these defaults. Explicit environment
variables take precedence; editing the fields changes only that session. A corrupt or
undecryptable local record fails explicitly instead of silently substituting another credential.
The camera address is never guessed or bundled.

## Verification

With GUI Unity output, distinguish **detected** data from **applied** presentation. The black
views and **Debug / 07** meters show eligible observations/raw facial controls.
**Outputs / 09 Last sent rig** describes
transmission, not receiver acceptance. Unity's **Show tracking details** HUD shows accepted
session/generation/sequence, node validity and applied expressions. A connection alone does
not establish a usable full-body rig; missing hips/torso can hide all descendants.

Paused numeric inspection is not live Unity input. Source stop/error/staleness clears both live
diagnostics and Unity geometry; Unity does not prolong the paused sample's original timestamps.
The normal scripted demo establishes connectivity only and intentionally has no detected points.

![Authored skeleton fixture rendered by the real Studio debug lifecycle](images/unity-tracking-skeleton-fixture.png)

*Injected image-free Runtime fixture with33eligible authored points, not camera inference.
The real GUI simultaneously routes that observation to Unity; no input pixels are present.*

![Authored facial fixture rendered on black](images/unity-tracking-face-fixture.png)

*478authored fixture points exercise the connected debug view and lifecycle. This is synthetic
test geometry, not a detected person or validation of facial tracking accuracy.*

Unit checks exercise DPAPI round-trip/non-plaintext storage, opt-in copies, atomic frame pairing,
stale clearing, black backgrounds, real connection indices and unchanged clean output.
`tools\check_debug_views.py` opens/closes all three windows with authored synthetic frames and
landmarks, verifies raw-disable/reopen/disconnect, and keeps the physical camera unopened.
Synthetic lifecycle evidence is not a claim of the owner's live feed being tested.
The [GUI/Unity receipt](evidence/studio-unity-integration-validation.json) separately records
real Tk/GraphicsWorker routing, native D3D11 output, stale clearing and owned shutdown.
The [workspace receipt](evidence/studio-workspaces-validation.json) separately qualifies
navigation/search/state preservation and actually visible raw-OFF/ON status in the revised UI.

Implementation: `src\trickroom\debug_views.py` (`face_mesh`),
`src\trickroom\runtime.py`, `src\trickroom\studio.py` (`Studio`),
`src\trickroom\graphics_worker.py`, `src\trickroom\bridge\studio.py`,
`src\trickroom\credentials.py` (`load_defaults`) and `src\trickroom\cli.py`.
