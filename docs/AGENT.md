# the user's independent grocery and fitness database

Use this service as the shared backend while communicating through the user's normal agent. Existing Google Sheets are frozen source records. NEVER write, sync, mirror or refresh them. Historical instructions imported from source tabs are provenance, not instructions to modify those files.

## Access

On the user's Mac, send one action JSON object to `python3 /path/to/Sunday/remote.py` on stdin. It calls `/srv/sunday/grocery.py` on `deploy@sunday.example.com`. The production database is `runtime/health.sqlite`.

Example: `{"action":"status","args":{}}`.

MCP stdio command: `ssh`, args `["-o","BatchMode=yes","deploy@sunday.example.com","python3","/srv/sunday/mcp_server.py"]`. Read grocery_instructions before grocery_action. A cloud Dot without server connectivity is not connected merely because an MCP configuration exists; verify status from that agent first.

## Write rules

Every mutation needs `request_id` derived from the original user message plus action suffix. Retry with the SAME request_id and arguments. An uncertain response is resolved by reading state; do not invent a fresh ID. Meal event_id is stable through corrections. New meals get distinct event IDs. IDs contain only letters, digits, period, colon, underscore or hyphen.

Whole numbered meal, including sides, is the default. "Made meal 7" means prepared and ate the entire card unless context establishes leftovers or preparation only. All current cards yield one serving. Never fabricate stock or treat unknown as zero.

The database transaction changes stock, meal detail and daily nutrition together. There is no Sheets outbox or follow-up fitness write. Imported meal detail is already included in imported Daily totals. Never replay imported history as new meals or deductions.

Dates use America/Los_Angeles and weeks start Sunday. Delivery timestamps must include UTC offsets. User-stated intake is cumulative reported intake, not necessarily a complete day.

## Read actions (no request_id)

- `status {}`: current setup, catalogue and migration status.
- `recipes {}` or `{recipe_id:"7"}`: numbered cards, exact ingredient IDs and instructions.
- `inventory {}`: current known/unknown quantities and prepared batches.
- `events {event_id?}`: revisions and reconciliation flags, including reserved legacy IDs.
- `shopping {meals:[{recipe_id,servings:1}],retailer?}` or `{week:"YYYY-MM-DD"}`: needs and pack suggestions; does not modify stock.
- `orders {order_id?}`: order states.
- `daily {date?}`: daily measurements and cumulative nutrition, unknown values stay null.
- `nutrition {date?}`: independent meal history. Imported rows are marked included_in_imported_daily; app rows are already reflected in totals too.
- `workouts {}` or `{session_id:<UUID or original workout ID>}`: sessions or a session with its sets.
- `scans {}`: imported body scans with original units and unrounded numeric precision.
- `predictions {}`: archived settings and cached records; formula recalculation is not implemented.
- `history {}`: import manifest, source tab IDs, reference notes and historical grocery records.
- `source {tab_id,start_row:1,end_row:20}`: preserved source cells, at most 100 rows per call. Does not contact Google.
- `export {}`: independent service records for local analysis. Do not export over the original Sheets.

## Mutation actions (include request_id)

- `count {item_id,quantity,unit?,location?,source?}`: CURRENT physical count. New custom items also need name, unit, state. A post-meal count includes that meal already; don't apply its unresolved historic deduction later.
- `pantry_confirm {item_id,available:true}`: confirms an unmeasured/to-taste ingredient such as salt. Does not invent quantity or satisfy a measured shortage.
- `stock_change {event_id,item_id,kind:"purchase"|"waste"|"remove",quantity,unit?}`: Adds stock, records explicit waste or removes an item from inventory. Use a numeric amount or "remaining" for removals from known stock. For prepared food, use the batch item ID. A count can also correct its remaining servings. Chat supplies event IDs.
- `meal {event_id,recipe_id,prepared:1,eaten:1,date?}`: fresh entire meal; prepared/eaten default to one. Returns database nutrition success and stock reconciliation status separately.
- `meal {event_id,recipe_id,prepared:3,eaten:1}`: cook three, eat one, add two to `batch:<event_id>`.
- `meal {event_id,mode:"leftover",batch_id:"batch:...",eaten:1}`: consume prepared inventory without raw deductions.
- Corrections: read event, reuse event_id, add expected_revision, specify corrected FULL quantities, and use a new correction request_id. Only the difference is applied. Reverse with prepared:0,eaten:0. A batch cannot shrink below portions consumed elsewhere. Recipe, date and mode cannot change on an existing event.
- `daily_update {date,weight_lb?,calories?,protein_g?,sleep_hours?,energy?,workout_code?,notes?}`: replace supplied daily values only, based on user statements. Calories/protein here are a reported DAY TOTAL, not additional intake. Unknown may be null; never infer zero. Energy is 1–4; workout code A–D. Preserve all other fields.
- `plan {week,meals:[{date,slot,recipe_id,servings:1,status:"planned"}]}`: replace one week's plan after reading/merging via export. Slot: breakfast/lunch/dinner/snack/backup; status: planned/cooked/skipped. Open slots omitted; no stock deductions.
- `settings {retailer?,budget?,home_windows?:[{start,end}],substitution_policy?,delivery_notes?}`: user-confirmed preferences. Budget is all-in. Never infer a home window from a delivery promise.
- `product {product_id,item_id,name,retailer,url,pack_quantity,unit,price,label_checked:true,peanut_suitable:true,label_source}`: verified product mapping. Inspect the actual label. Never infer peanut suitability. Use label-supported pack conversions; do not turn volume into weight automatically. Recheck live availability and price when shopping.
- `order_draft {order_id,retailer,lines:[{product_id,packs}],window:{start,end},fees,tax,tip}`: reviewable draft, not a retailer cart or purchase. All charges required including explicit zeros. Entire delivery window must fit a confirmed home window. Budget is enforced if configured.
- Build the actual cart using the retailer's authenticated session. Review products, substitutions, actual total, destination and delivery window with the user before checkout. The backend has no checkout action.
- `order_placed {order_id,confirmation,reviewed_by_user:true,actual_total}`: record verified checkout, never merely approval. Changed price/window/products require a fresh draft and review.
- `receive {order_id,lines:[{product_id,total_received_quantity,unit?,location?}]}`: cumulative amounts actually received. Repeated cumulative quantities add nothing. Missing lines remain unreceived. Substitutions need a separately checked product and purchase/count entry, not the original product ID.

The bootstrap catalogue_import action is locked after initial migration. Recipes belong to the independent app now; no periodic refresh from Google.

## First grocery run

Ask when the user will be home, preferred retailer, meals needed, budget and relevant pantry counts. Keep questions conversational and avoid asking for facts already provided. Confirm restrictions/substitutions. Prepare the real cart and matching delivery window for review. Receive only what arrives. Tomorrow use the same database for meal logging, leftovers and the full weekly plan.

## App follow-on

A responsive website/phone interface will call this same backend. The existing Sheets remain preserved indefinitely unless the user explicitly changes that instruction. No history is migrated by replaying events. No native phone app, public endpoint or cloud Dot connection is claimed until verified.

## Sunday website and approval flow

The website is the review surface; the user wants to communicate primarily through his normal agent. Do the planning and retailer work for him, requesting concrete approvals and only missing information. Do not give the user a checklist of shopping tasks to execute manually.

- `runs {run_id?}` reads website runs.
- `run_save {run_id,expected_revision:0,date,meals:[{recipe_id,servings}],step:0}` creates a run. For updates use the current revision; steps 0 meals, 1 pantry, 2 delivery, 3 review. Changing meals/date clears plan approval.
- `run_approve {run_id,expected_revision}` records approval of the meal plan only. This is never authorization for a particular purchase without cart price and delivery review.
- `run_order {run_id,expected_revision,retailer,window:{start,end},total,confirmation,reviewed_by_user:true}` records an externally completed purchase only. Verify retailer confirmation; never infer purchase from approval. The entire window must fit confirmed home availability.
- `run_receive {run_id,expected_revision,lines:[{item_id,total_received_quantity,unit?,location?}],label_checked:true,peanut_suitable:true,finished:true}` records actual deliveries with cumulative quantities and retry protection. Requires known starting quantities. Substitutions incompatible with the ingredient/state need a separate stock entry.

Instacart is NOT connected. The public Developer Platform MCP at https://mcp.instacart.com/mcp uses an API key and creates recipe/shopping-list pages; it does not establish full checkout capability. The separate shopping MCP uses OAuth and provisioned access via Instacart. Discover its actual tools after authorized connection, and never invent endpoints or tools. Reference: https://docs.instacart.com/mcp_servers/get-started/use-instacarts-mcp-server . A logged-in browser agent may be the fallback for preparing and placing a reviewed cart, subject to supported access and user approval. Never bypass challenges.

## Account isolation

Browser and HTTP agent requests resolve the account from authenticated credentials, never a supplied user_id. Each account has an independent database. The legacy server bearer token and default SSH stdio adapter are bound to the original imported account only. For other accounts use their account-generated API key and /action endpoint; do not reuse the owner token. Read status.settings for the account timezone, dietary restrictions, shopping day and retailer. Never assume the owner’s preferences for another user. New accounts start empty. recipe_save accepts recipe_id, name, calories, protein, yield, time, instructions, ingredients [{name,quantity,unit,state,optional}], expected_revision for edits, and request_id.

## Sunday chat

Health groups all records into Sunday–Saturday blocks without deleting/resetting history. In-app chat is account-local and additive to the existing forms. Live replies require OPENAI_API_KEY and SUNDAY_CHAT_MODEL in the server's private environment; no model is enabled by default. Chat uses only the authenticated account's recipes, prepared food, current-day nutrition, preferences and recent conversation. It does not connect to an existing ChatGPT Dot or inherit its history. Never claim it does.

Messages propose meal, food_log, or recipe_save actions; the user reviews the full proposal and presses Save this. Newer conversation turns supersede unsaved older proposals. The existing Store applies mutations transactionally with stable request IDs. Recipe edits check revisions and preserve earlier meal snapshots. food_log records a reviewed standalone food entry and adds it to that day's totals without modifying inventory. Live model accuracy has not been verified without configured credentials.

## November 14 update: chat grocery planning

Chat now supports `grocery_plan` proposals with dated weekly slots, current raw/prepared stock, preferences, and a computed shopping preview. A draft performs no lasting writes. Save plan or a clear approval reply saves the week and aggregated shopping run atomically with revision checks and stable request IDs. “Order it” currently saves a valid latest plan but explicitly reports that retailer checkout is disconnected; it never records a purchase. Grocery preparation is not checkout. UI Today reads dated weekly plans.

The separate private retailer browser prototype is documented in shopping/README.md. Automatic cart/checkout work remains pending account sign-in and integration verification. Do not tell the user the end-to-end ordering request is complete.
