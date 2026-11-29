# Owner's ChatGPT connection

Sunday can use subscription-authenticated Codex for an explicitly configured account. This deployment uses gpt-6-astra and does not fall back to a different model. Other users do not inherit the owner's subscription connection.

On the deployment server, complete `codex login --device-auth` using the installed executable referenced in deploy_chat.py. Then run `python3 deploy_chat.py` and `python3 deploy.py`. The first script verifies login and a real inference before writing the account connection configuration. Credentials stay in Codex's managed credential store; do not copy them into service.env or application data.

The private sunday-codex container has no published ports, no application databases and no host workspace. It receives only the current account's conversation context through a filesystem-protected Unix socket. Codex is ephemeral, ignores user config/rules, and has shell, browser, app and multi-agent features disabled. It returns JSON proposals; Sunday validates the supported actions and requires the existing Save button before mutations. The container mounts the existing Codex home for managed sign-in and token refresh. Subscription usage limits apply; unavailable access causes a failed reply, never an API billing fallback.

Every turn includes the app contract, current settings, recipe catalogue, prepared stock, today's nutrition/daily records, recent grocery runs and the last 20 completed conversational turns. It does not load other users' records. Recipe and food strings are treated as untrusted data. Current chat writes are meals, standalone nutrition entries and recipe creation/edits; workout writes and grocery checkout are not implemented.

Connection configuration is runtime/chat_connections.json, keyed by authenticated internal account ID. Only server operators edit this file. To disconnect the owner, remove its entry and restart the app; stop sunday-codex if no accounts use it. The original Sheets remain disconnected.
