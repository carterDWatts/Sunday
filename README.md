# Sunday

Sunday combines agent chat, daily nutrition and body trends, workout templates, programs and logging, and a separate Cardio section for running plans, schedules and progression. The iPhone app uses the same web interface with native keyboard, voice, photo, workout Live Activity and rest-notification integrations.

This repository contains the server, web client, iOS container, shared behavior and tests. It begins with a sanitized snapshot of the existing application; development before this baseline was not recorded in Git.

## Layout

- `web.py`, `grocery.py` and the other root Python modules: authenticated API, account databases, chat and domain operations.
- `web/`: interface, graphs, characters, service worker and offline workout storage.
- `ios/`: iPhone app, widget and native tests; generated using XcodeGen.
- `tests/`: Python and browser regressions, synthetic fixtures and disposable preview servers.
- `docs/`: design rules, program behavior and operational notes.

The native redesign under `ios/Sunday/Native` is retained as inactive source and excluded from the build. The active app uses the established web interface.

## Local development

Use Python 3.12 or newer. The core server uses the standard library. Encrypted reply notification tests use the same cryptography dependency as APNs delivery (included in the server image). PDF processing additionally requires PyMuPDF; speech-worker dependencies are in `requirements-voice.txt`.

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

Releases require a clean `main` matching `origin/main`. `deploy.py` exports committed files to an immutable source directory, backs up account databases, retains the prior container, and checks every source file and served web asset. A failed startup or verification restores the previous container. `/health` reports the running commit as `revision`.

Configure `SUNDAY_DEPLOY_ROOT` to the server checkout and keep its `runtime` directory (or symlink) outside Git. `PUBLIC_ORIGIN` comes from the existing runtime environment or an explicit override. `SUNDAY_MOVEMENT_CATALOGUE` can select an existing private catalogue, mounted read-only as data. `SUNDAY_IMAGE` can select an already verified Docker image; otherwise the committed Dockerfile is built. Release manifests and rollback records stay in `runtime/releases/`.

Use `python3 scripts/archive_ios.py` for release archives. It embeds the same commit as `SundaySourceRevision` in both the app and widget. Uploading and confirming Apple processing remain separate steps; an archive is not a distributed release. `backup.py` also makes consistent local SQLite backups; offsite storage and restore checks are separate operational tasks.

Commit reviewed changes and relevant tests before deployment. Record the deployed commit with each release, bump the iOS build number for every upload, and keep database backups separate from source history. Never commit runtime files or private fixtures. Inspect staged changes and run a secret scan before pushing public source.


### Password recovery

Choose **Forgot password?** on the sign-in screen. Get the one-time code from **Account → Password reset code** on a signed-in device. Codes expire after ten minutes. A successful reset keeps the account’s records and signs out its previous sessions.

If the user is signed out everywhere, an administrator can verify their identity and run `python3 web.py --issue-reset-code USERNAME` against the service database. Deliver the code privately to that user.
