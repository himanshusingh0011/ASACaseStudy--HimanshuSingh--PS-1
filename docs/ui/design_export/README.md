# Invoice Agent UI — entire project

This project’s pages, files, and uploads as this browser tab had them at export.
Anything left out is listed below.

## Contents

### Process invoice

- `Main.dc.html` — Process · EC1 partial (R44 over-billing)
- `ProcessEC6.dc.html` — Process · EC6 fraud hold (look-alike vendor)
- `ProcessEC7.dc.html` — Process · EC7 vote-settled approve
- `ProcessRunning.dc.html` — Process · running (S5 in progress)
- `ProcessEmpty.dc.html` — Process · empty state
- `Picker.dc.html` — Scenario picker (⌘K)

### Evidence renderers

- `Evidence.dc.html` — Evidence renderers · all 10 + generic

### App pages

- `Scenarios.dc.html` — Scenario library
- `Queues.dc.html` — Work queues
- `Dashboard.dc.html` — Dashboard
- `History.dc.html` — Run history
- `Reference.dc.html` — Vendors & POs
- `Rules.dc.html` — Rules & policies

### States & components

- `States.dc.html` — States: skipped, error, replay, offline, validation, empty, long
- `Sidebar.dc.html` — Sidebar component

### Other files

- `canvas.json` — the canvas: its pages, where each artboard sits, its notes and shapes
- `_runtime/` — what runs the pages in a browser; not part of the design

## Viewing

To view a page, start a local web server in this folder (for example `python3 -m http.server`), then open an artboard’s `.dc.html` file through it. Opening the file directly may not work, because some browsers block its scripts.

## Left out of this export

The export never includes hidden files (files whose names start with a dot) or
files the editor keeps for its own use.
