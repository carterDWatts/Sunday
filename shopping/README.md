# Private retailer browser — integration in progress

Purpose: the agent builds an actual retailer cart and submits a reviewed order on explicit approval. A meal plan or internal shopping list is not completion.

Current deployment: one isolated Chromium container for account `owner`, profile in its own Docker volume, no Sunday database or Codex credentials mounted. WebDriver binds the deployment server loopback 4445; desktop binds loopback 7901. An SSH tunnel on Carter's Mac exposes only local 17900 for sign-in. No public Funnel route. Other accounts require their own container, profile, ports, credentials and authenticated routing. Never share the owner's browser with another account.

`prepare_browser.py` provisions the browser, persists a private session descriptor at ~/sunday-shopping/<account>/browser.json, and does not enable checkout. The desktop is available only through SSH; it has no additional VNC password. Do not expose its port publicly. The agent must not retrieve passwords or session cookies. The user completes sign-in and any challenges in the browser.

Status: Amazon sign-in and live availability checks through Sunday chat are verified. Cart-add controls are implemented but not live-verified. Purchase dispatch remains disabled. Do not claim checkout readiness. Do not evade retailer access challenges.

Required checkout behavior: exact products and packs, live all-in total including fees/tax/tip, destination and delivery window reviewed by the user. Entire delivery window fits confirmed home availability. Approval binds to an immutable cart snapshot and expires if price, products, address or delivery change. Never retry an uncertain checkout submission without inspecting the retailer order history/confirmation first. Only a verified retailer confirmation can mark an order placed. Nothing enters inventory until received.

## Chat worker (2026-11-14)

`worker.py` is a separate private Unix-socket service, deployed with
`python3 shopping/deploy.py` then the main `deploy.py`. The authenticated Sunday
account selects its server-side connection; the model cannot choose an account.
Only accounts explicitly mapped in `runtime/shopping_connections.json` connect.
The worker has no app databases or Codex credentials. It reaches the existing
browser through loopback WebDriver and calls the isolated subscription adapter.

Supported tools: observed Amazon shopping links, grocery navigation, product
search, and exactly labelled Add to Cart controls in a cart-preparation request.
No arbitrary clicks, credential entry, checkout, payment, account settings, or
verification actions. Existing cart items must be preserved. Requests have a
private durable journal; an interrupted attempt cannot silently replay additions.

Sunday invokes this worker from chat and renders its observed outcomes as ordinary
conversation. Storefront delivery advertisements are not reserved delivery slots.
Human verification pauses shopping and asks the user to use the private desktop.
Purchase submission and delivery-slot booking are still disabled; do not represent
this implementation as end-to-end ordering. Exact product/quantity and checkout
verification remain required before enabling purchases. Source Sheets stay frozen.
