
## Instacart handoff workflow

Sunday chat plans meals and saves immutable `shopping_brief` documents in each
account's own database. `shopping_handoff` takes a saved `run_id`, its
`expected_revision`, and a stable `request_id`; `shopping_briefs` retrieves the
account's drafts (optionally by `id`). Draft IDs are account-local, not public
access links. An external assistant must receive the full copied message or use
an authenticated account connection; the ID alone grants no access.

A saved plan produces a copyable message in chat. Snapshot changes (stock,
recipes, plan or preferences) produce a new draft; older copies remain snapshots.
`needs_details` means stock, budget or home availability still needs confirmation.
`ready_to_shop` means ready to assemble and review a retailer cart, not approved to
pay. No draft creates an order, records food, deducts stock or receives inventory.

Amazon browser calls are disabled in Sunday chat. The app does not inherit the
user's ChatGPT Instacart plugin. Shopping, current prices and delivery selection
happen in ChatGPT's Instacart app; payment requires approval of the actual cart.
