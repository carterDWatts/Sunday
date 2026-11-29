# Personal Strava imports

Sunday imports runs directly from Strava on the server. Recording can happen on a phone or any device that uploads to Strava. Apple Health, a Watch, and a separate AI coding tool are not required. Cardio adds independent running plans, scheduling and reviewed progression; see [Cardio](CARDIO.md).

## Setup

Register a personal API application at Strava's [API settings](https://www.strava.com/settings/api), with Sunday's public HTTPS host as its callback domain. Keep client credentials private. Authorize the athlete on the Mac:

```sh
python3 scripts/connect_strava.py --config runtime/strava.local.json --client-id YOUR_CLIENT_ID
```

The script prompts for the secret without echoing it and uses Strava's permitted localhost callback. It verifies OAuth state and activity permissions and writes a mode-0600 private configuration. Re-running it preserves webhook credentials and rejects a different athlete or Sunday account. The default Sunday account is `owner`; use `--account UUID` for an existing separate account.

Install that private file in the server's persistent runtime directory using an encrypted transfer, and set `SUNDAY_STRAVA_CONFIG_FILE=/app/runtime/strava.local.json` in its private service environment. Never commit the file. Deploy committed main normally; then run inside the service:

```sh
python strava_sync.py subscribe --origin https://YOUR_PUBLIC_SUNDAY_ORIGIN
python strava_sync.py status
```

The configured database and connection path come from the service environment. The subscription endpoint must be publicly reachable over HTTPS; a private tailnet address alone will not work. Subscription setup reuses an existing matching callback and refuses to replace a different one.

## Import behavior

- Initial and reconciliation imports cover the last 90 days of Run, TrailRun and VirtualRun activities. Other sports and lifting records are untouched.
- Webhooks enqueue changes durably and acknowledge immediately. A server worker fetches the current activity, so duplicate or reordered notifications cannot duplicate a run or overwrite an edit with stale data.
- A 15-minute reconciliation recovers missed events. Network failures and rate limits retry automatically; refresh-token rotation persists securely. The app can be closed throughout.
- Account → Strava shows connection status, imported runs and Sync now. Distances retain source precision and display in the account's chosen units. Phone requests never receive credentials.
- Deleted or newly inaccessible activities are removed after authoritative verification. Revoked access clears Strava imports and requires reauthorization. Unrefreshed cached records are hidden after seven days.
- Only run summaries are stored: ID, name, dates, distance, times, elevation and available heart-rate summaries. No route geometry is imported. Strava records remain separate from lifting. Cardio supplies account-owned run summaries to the agent, without credentials or routes; an imported activity never implies prescribed intervals were completed.

## Checks

```sh
python3 -m unittest tests.test_strava_sync tests.test_strava_web tests.test_strava_setup
python3 tests/strava_flow_server.py
node tests/test_strava_browser.cjs
```

The browser test requires Playwright. `StravaFlowUITests` uses the same disposable fixture on port 18801 for actual iOS WebView coverage. These fixtures never contact Strava or use production records.

Protocol references: [OAuth](https://developers.strava.com/docs/authentication/), [webhooks](https://developers.strava.com/docs/webhooks/), [API reference](https://developers.strava.com/docs/reference/).
