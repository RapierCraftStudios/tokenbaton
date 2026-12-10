# Sketch panel

The copilot draws with ```` ```baton-sketch ```` blocks (Excalidraw skeleton elements, see the copilot system
prompt in `bin/tokenbaton-board-web`). baton cleans each block, keeps every version in
`$TOKENBATON_HOME/copilot/sketches/<id>.json`, and the page renders it as a sketch tile in the tab on screen (a panel
tile, see the README), or in the Sketch panel on a phone and from a tile's ▤ button.

- `view.html`, `view.js`: the frame that renders a sketch (served at `/sketch/`). Its CSP allows only baton's own
  origin, so nothing is loaded from a CDN. Read-only by default; Edit and PNG come from the tile or the panel.
- `vendor/`: the self-hosted Excalidraw + React bundle, built by `build.sh` (pinned versions; Mermaid left out,
  esm.sh font fallback pointed at baton's own fonts by `no-cdn.py`). Rebuild on a machine with npm (Legion):
  `bin/sketch/build.sh`, then commit `vendor/`.
- Tests: `tests/sketch.py` (cleaning, versions, drawn mid-stream) and `tests/sketch/e2e.mjs` (real browser;
  seed a test instance first with `tests/sketch/seed.py`).
