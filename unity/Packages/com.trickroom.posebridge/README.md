# TrickRoom pose bridge (Unity 6.3 LTS)

Open the ready-made project at `C:\devdesk\homedesk\TrickRoom\unity\TrickRoomStudio`
in Unity Hub. Its original technical mannequin is a **synthetic test rig**, not an imported
user avatar. Press Play, then start the explicit Python `--unity-bridge --demo` producer.

For another Built-in 3D project, add this `package.json` through Package Manager's
**Install package from disk**, then choose **TrickRoom / Create Demo Studio (new additive scene)**.
It preserves existing scenes. Save the new scene and press Play; no camera input opens.
Disable other scene cameras if they obscure this sample.

Right-drag to look, WASD to fly, Q/E vertically, Shift for half speed, Esc to release.
The camera never writes the actor, head, eyes, retargeter or observation.

The receiver runs sockets on its owned worker and applies only the latest valid, fresh
parent-local pose on Unity's main thread. Loss hides the affected geometry; disconnected/stale
input hides the complete actor. Face loss clears expressions. The room remains visible.

The detailed setup, exact binary/rest contract, clocks, validation commands, evidence and
limitations are in the repository's `docs\18-unity-bridge.md`.
No Unity GLB importer, arbitrary humanoid compatibility, measured floor/contact or physical
root translation is provided by this milestone. Loopback does not authenticate local processes.

`Tests\Editor` contains optional Unity Test Framework cases. `Editor\ValidateStudio.cs`
also provides a real-engine batch check/build without a Test Framework dependency.
`SampleQualification` is activated only by an explicit `--trickroom-qualification <new-report>`
argument in a standalone sample player; it never writes pose samples or camera pixels.
An additional explicit `--trickroom-synthetic-preview <new-PNG>` argument opts into one
synthetic-only preview during qualification. SRP materials are not qualified by this sample.
Windows builds restrict Unity's separate native player/profiler listener to loopback and
disable multicast discovery in their generated boot configuration.
