# Blender authoring handbook sources

The original authoring guide is `AUTHORING.md`. `AUTHORING-resolved.md` adds verified file/line
citations from the current implementation. Output: `..\TrickRoom-Blender-Authoring-Handbook.pdf`
and self-contained `index.html`. `edition-manifest.json` records pages, hashes and chapter starts.

## Rebuild

From the repository root, install the explicitly optional documentation dependencies:

```powershell
.\.venv\Scripts\python.exe -m pip install -c requirements-lock.txt -e ".[book]"
$env:PUPPETEER_SKIP_DOWNLOAD = 'true'
npm install --prefix docs\book --no-audit --no-fund
```

`puppeteer.json` points to the installed Windows Edge executable. Adjust only if your controlled
documentation environment uses a different local browser.

```powershell
& .\docs\book\node_modules\.bin\mmdc.cmd `
  -i docs\book\diagrams\pipeline.mmd -o docs\book\diagrams\pipeline.png `
  -p docs\book\puppeteer.json -b '#161b22'
& .\docs\book\node_modules\.bin\mmdc.cmd `
  -i docs\book\diagrams\validation.mmd -o docs\book\diagrams\validation.png `
  -p docs\book\puppeteer.json -b '#161b22'
.\.venv\Scripts\python.exe tools\build_blender_handbook.py
```

The build resolves source citations through Python AST definitions, generates PDF/HTML,
requires50-100actual PDF pages, checks empty/text-overflow pages and emits review images.
Inspect those images and the final document; automated bounds do not prove readability.
The current book is an implementation-specific local engineering edition, not a promise of
universal Blender feature compatibility or a qualification of the owner's camera setup.

January 1, 2027 edition: see `edition-manifest.json` for the verified page map and hashes.
It includes 35 chapters/workshops and 185 resolved implementation citations in 86 A5 pages.
Chapter 23 separates container and byte-field limits. Chapter 24 (pp. 58-60) teaches
the [Godot filming route](../21-godot-stage.md), with a synthetic rig illustration, a
saved editor shot, a jogger spring exercise and a linked prediction/answer. Its new
page 61 explains why a motion take can be filmed from another angle and how seeking
into missing input works. Chapter 26 distinguishes the strict stage from Studio's
optional loss relaxation. These are presentation changes, not a new Blender export schema.
The [original stage receipt](../evidence/godot-stage-validation.json) and
[editor follow-up](../evidence/godot-editor-cloth-validation.json) predate
[the motion and video receipt](../evidence/godot-takes-validation.json).
The [camera-03 diary](../journal/manuscript.json) is a separate selected history.

Preserve older editions before using the rebuild commands: the existing builder writes
the current filenames. For this edition the candidate was built from the manuscript,
referenced figures, builder and cited sources in a separate project-local folder.
The 83-page and both December 31 85-page editions remain archived locally. The two original
Mermaid diagrams were unchanged. `G24-Q1` and `G24-A1` link pages 59 and 60. `G24-Q2` and
`G24-A2` both land on page 61, so check the destination height as well as the page.

Local reading copies on the authoring machine:

- `C:\devdesk\homedesk\TrickRoom\docs\TrickRoom-Blender-Authoring-Handbook.pdf`
- `C:\devdesk\homedesk\TrickRoom\docs\book\index.html`
- `C:\devdesk\homedesk\TrickRoom\docs\book\AUTHORING.md`
- `C:\devdesk\homedesk\TrickRoom\docs\journal\manuscript.json`
- `C:\devdesk\homedesk\TrickRoom\.local\godot-journal\camera-03\journal.pdf`
- `C:\devdesk\homedesk\TrickRoom\.local\godot-journal\camera-03\manifest.json`

The browser check `node tools\check_handbook_html.cjs` verifies the self-contained HTML,
including all embedded figures and chapter navigation without external-image dependencies.
