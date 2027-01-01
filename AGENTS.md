# Repository Guide (`aula-smart-ha`)

MIT-licensed, 100% read-only Home Assistant HACS integration (`domain: aula_smart`) exposing a local `ai_task` backed by `DKAnord/aula-local-engine`, optional child entities/`todo.*`/`calendar.*`, blueprints, and a bundled Lovelace card (`custom_components/aula_smart/frontend/aula-smart-card.js`).

## Architecture & Entry Points
- Integration: `custom_components/aula_smart/` (`manifest.json`, `const.py`, `coordinator.py`, `sensor.py`, `brand/`, `frontend/aula-smart-card.js`).
- Blueprints & dashboards: `blueprints/`, `dashboards/`.
- Tests: `tests/` (`test_*.py`, `tests/test_card_render.mjs`, `tests/test_card_scanner_a11y.mjs`).

## Hard Invariants
- Strictly read-only against Aula: never write to Aula and never mark messages or posts as read.
- Keep sensor attributes below Home Assistant Recorder's 16 KB limit; deliver rich payloads on demand over WebSocket (`aula_smart/get_rich_data`), and keep admin guards on media-parsing and admin endpoints.
- Keep `manifest.json` keys ordered with `domain` and `name` first, followed by the remaining keys sorted alphabetically.
- Keep `hacs.json` clean (`country: "DK"`, `zip_release: true`, `filename: "aula_smart.zip"`, and omit deprecated `render_readme`).
- Keep brand icons present in `custom_components/aula_smart/brand/` (`icon.png`, `icon@2x.png`, `logo.png`, `logo@2x.png`).
- Keep version strings synchronized across `custom_components/aula_smart/manifest.json`, `custom_components/aula_smart/const.py` (`VERSION`), and `custom_components/aula_smart/frontend/aula-smart-card.js` (`CARD_VERSION`).
- Keep zero commercial promos/links (neutral MIT attribution only), zero private LAN/tailnet IP addresses, zero local filesystem paths, zero notification webhook URLs, and zero real child/school names in tracked files or tests.
- Never create or push release tags unless explicitly requested.

## Verification & Cloud Setup
- Cloud/CI dependencies (Python 3.13+ and Node 22):
  ```sh
  pip install aiohttp pyyaml
  ```
- Python syntax check:
  ```sh
  python3 -m compileall -q custom_components/aula_smart
  ```
- Full portable check (unit tests, JS syntax, version parity, card render/a11y tests, and manifest/HACS checks):
  ```sh
  make check
  ```
