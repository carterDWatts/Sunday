# Sunday

Sunday combines agent chat, daily nutrition and body trends, and workout templates, programs and logging. The iPhone app uses the same web interface with native keyboard, voice, photo, workout Live Activity and rest-notification integrations.

This repository contains the server, web client, iOS container, shared behavior and tests. It begins with a sanitized snapshot of the existing application; development before this baseline was not recorded in Git.

## Layout

- `web.py`, `grocery.py` and the other root Python modules: authenticated API, account databases, chat and domain operations.
- `web/`: interface, graphs, characters, service worker and offline workout storage.
- `ios/`: iPhone app, widget and native tests; generated using XcodeGen.
- `tests/`: Python and browser regressions, synthetic fixtures and disposable preview servers.
- `docs/`: design rules, program behavior and operational notes.

The native redesign under `ios/Sunday/Native` is retained as inactive source and excluded from the build. The active app uses the established web interface.

## Local development

Use Python 3.12 or newer. The core server and Python tests use the standard library. PDF processing additionally requires PyMuPDF; speech-worker dependencies are in `requirements-voice.txt`.

```sh
python3 web.py --dev --host 127.0.0.1 --origin http://localhost:8766
```

Open `http://localhost:8766` and create a local account. Accounts start empty. Development mode is for loopback use only. To claim an existing owner database, generate its one-time setup link with `python3 web.py --issue-link setup`; keep that link private.

Configuration is passed through environment variables; `.env.example` documents common settings but is not loaded automatically. Chat requires a separately configured model connection. The app does not provide retailer checkout.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

Public tests use `tests/fixtures/catalogue.json`, a synthetic recipe catalogue. The bundled starter movement list in `data/movements.json` contains 25 exercise definitions. An existing local `data/movement-catalogue.sqlite` takes precedence; it is not published. Account-owned custom exercises remain supported.

Browser regressions use Playwright. Start `python3 tests/serve_program_preview.py PORT` for a disposable account server; individual `.cjs` scripts specify their port or read a test URL. Some older browser scripts still depend on local `/tmp` fixtures and are not yet a portable test suite. Native build/test setup is documented in `ios/README.md`.

## Private files

Account databases, photos, imports, recipe exports, original movement database, recordings, signing credentials, deployment history and local settings are excluded from Git. Tests do not load private recipe exports. Source workbook mappings, if needed for an existing import, belong in `source-books.json` beside that database, with keys `recipes`, `groceries` and `fitness`.

The initial public snapshot captures web shell v199 and iOS source 0.3.1 (8). This describes source versions, not TestFlight availability. Keep release status and upload credentials outside the repository.

## Deployment and changes

`deploy.py` requires an explicit `SUNDAY_DEPLOY_ROOT` and `PUBLIC_ORIGIN`, preserves the existing runtime environment and mounts source read-only. Configure and validate a fresh server before using the deployment scripts. `backup.py` makes consistent local SQLite backups; offsite storage and restore checks are separate operational tasks.

Commit reviewed changes and relevant tests before deployment. Record the deployed commit with each release, bump the iOS build number for every upload, and keep database backups separate from source history. Never commit runtime files or private fixtures. Inspect staged changes and run a secret scan before pushing public source.
