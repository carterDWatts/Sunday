# Owner's ChatGPT connection

Sunday uses `gpt-6.3-astra` with high reasoning effort for subscription-connected chat. Sunday sets no output token budget or reply character limit. The model’s context and output limits, subscription usage limits and the adapter’s 150-second timeout still apply. Each account needs its own configured connection.

The Linux adapter uses the official Codex CLI 0.170.0. Version 0.162.1 cannot access this model. To upgrade the adapter client, install the matching `codex` and `codex-code-mode-host` executables together in a versioned directory and set `SUNDAY_CODEX_BIN_DIR` to that directory when running `deploy_chat.py`. Later deployments reuse those mounts. The release receipt records the client version.

On the deployment server, complete `codex login --device-auth` using the installed executable referenced in deploy_chat.py. Then run `python3 deploy_chat.py` and `python3 deploy.py`. The adapter release reuses existing mounts and checks its health and source hash. Verify real inference separately with the synthetic evaluation in `tests/evaluate_chat_reasoning.py`. Credentials stay in Codex's managed credential store; do not copy them into service.env or application data.

The private sunday-codex container has no published ports, no application databases and no host workspace. It receives only the current account's conversation context through a filesystem-protected Unix socket. Codex is ephemeral, ignores user config/rules, and has shell, browser, app and multi-agent features disabled. It returns JSON proposals; Sunday validates proposals and respects the account’s auto-save setting. Direct SQL changes always require review. The container mounts the existing Codex home for managed sign-in and token refresh. Subscription usage limits apply; unavailable access causes a failed reply, never an API billing fallback.

Every turn includes the app contract, current settings, recipe catalogue, prepared stock, today's nutrition/daily records, recent grocery runs and the last 20 completed conversational turns. It does not load other users' records. Recipe and food strings are treated as untrusted data. Chat can also manage training, workouts and other account records. Grocery checkout remains external.

Connection configuration is runtime/chat_connections.json, keyed by authenticated internal account ID. Only server operators edit this file. To disconnect the owner, remove its entry and restart the app; stop sunday-codex if no accounts use it. The original Sheets remain disconnected.
