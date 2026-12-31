# Development API

Use JSON under /api/v1 without trailing slashes. All routes except catalog and authentication require a bearer token. Money is integer toman. Date fields use ISO 8601 timestamps. Window capacity uses integer production units.

| Method and route | Contract |
| --- | --- |
| POST auth/start | Supply phone. Loopback local mode returns local_code for synthetic accounts only. Outside local mode unavailable delivery returns 503 without a code. |
| POST auth/verify | Supply phone and code. Returns token. |
| POST auth/logout | Revoke this session. |
| GET or PATCH profile | Read the account or update name. |
| GET or POST addresses | List or save city, area, details and optional province, instructions and coordinates. Include id for editing. Supply latitude and longitude together or clear both with null. DELETE addresses?id=ID removes an owned address. |
| POST seller/{id}/zones | Set the fee for an area within the seller's city, or pass remove=true. |
| POST seller/{id}/fulfillment | Set preorder, response_minutes, prepare_minutes and buffer_minutes. |
| POST seller/{id}/production | Add non-overlapping start, end and capacity. End is promised handover. |
| POST quote | Submit marketplace purchase fields without request_id. Returns calculated total, deadline, free_until and promised_at. Validation uses a rolled-back allocation. The quote holds no stock. |
| GET catalog | Approved unpaused businesses, available windows and products. |
| GET, POST or PUT cart | List the signed-in customer's items or set product and quantity. Zero removes the product. POST items adds missing guest lines and returns preserved IDs for existing or ineligible products. Checkout removes matching cart lines only for submitted products. |
| POST seller/apply | name, kind (subsidized, bakery or home), city, area and pickup. Approval is separate. |
| GET or POST ownership | List pending transfers. To start, submit action start, business id, incoming account phone and current owner's fresh OTP code. To accept, submit transfer id and roles keyed by membership id with operator, manager or end. Either participant may cancel before resolution. |
| GET staff | Pending invitations and latest membership events for this account. |
| POST staff | action and id. For invite use business id, phone and role manager or operator. For accept, decline or withdraw use invitation id. For end use membership id. For assign use purchase id and operator membership id or null to unassign. |
| GET seller | Active memberships, products and current business history. |
| POST seller/{id}/pause | paused boolean. Existing orders remain visible to the seller. |
| POST seller/{id}/products | name, price, ingredients, description, units, active. Include id for partial update. |
| POST seller/{id}/batches | product, available and minutes of remaining freshness for a fresh batch baked now. |
| POST seller/{id}/schedule | Set horizon, lead_minutes and release_hour before creating shifts. |
| POST seller/{id}/shifts | Submit start and end timestamps, minutes per window, total units per window and share as an integer percentage within policy. |
| POST seller/{id}/close_shift | Submit shift id, emergency boolean, reason and affected count shown on dashboard. Ordinary closure preserves reservations. |
| POST seller/{id}/windows | start, minutes and capacity. |
| GET or POST notifications | GET returns the last 50 visible account events. POST id records the first explicit view, scoped to the recipient. |
| GET purchases | All active or unresolved purchases plus the latest 100 closed records, newest first. Use ?before=ID with the oldest closed ID for the next history page. The same rule applies per business on GET seller. |
| GET purchases/{id} | Customer or active approved business member, with role-specific masking. |
| POST purchases | Submit a UUID request_id, business ID, total and items. Each item contains product and quantity. For made_to_order include production_slot and the quoted expected_start from free_until. Include window ID only for a subsidized reservation. Repeat the same request ID and payload to recover an existing result. |
| POST purchases/{id}/actions | Supply current version and action. Use start_work or end_work with work ID for scheduled jobs. Include window for move or code for checkin and deliver. |
| POST purchases/{id}/courier | After dispatch an owner or manager supplies phone and estimated route minutes since dispatch. For new orders the scheduled handover anchors expiry. For legacy orders supply minutes. Send extend=true and a reason to rotate the link for the same phone with fresh verification. Additional extension requests return 202 pending support approval. Share the returned private URL with that courier. A new URL revokes the old one. |
| POST purchases/{id}/payment/collect | Seller reports amount and method (cash, pos or transfer). |
| POST purchases/{id}/payment/confirm | Customer confirms the existing receipt. |
| POST purchases/{id}/payment/dispute | Customer submits reason (amount, duplicate or other) and explanation. |
| POST purchases/{id}/payment/correct | Submit proposed total amount and reason. One open request per receipt. |
| POST purchases/{id}/payment/approve_correction or reject_correction | Supply correction id. An operator proposal goes to management. Management proposals go to the customer. Active disputes require support. |
| POST purchases/{id}/payment/dispute_adjustment | Supply adjustment id, reason and explanation. The new deadline covers that adjustment only. |
| POST purchases/{id}/payment/refund | Record an externally agreed obligation with amount, reason and unique request_id. No funds move. |
| POST purchases/{id}/payment/report_refund, confirm_refund or dispute_refund | Supply refund id. A manager or owner reports external repayment. Only the customer can confirm or dispute that report. |
| POST purchases/{id}/complaints | Customer submits private text. Only the customer sees complaints and decisions in purchase responses. |
| POST feedback/{review_id}/{action} | Send text for reply, an empty body for delete_reply or reason for report and report_reply. Anonymous catalog comments carry a review ID and outcome badge. |
| POST purchases/{id}/reviews | Send product (null for service), stars (1–5), optional text and named flag. Reuse for edits. |
| DELETE purchases/{id}/reviews | Withdraw all existing evaluations, or add ?id=ID to withdraw one. |

For subsidized products a bread_type ID links to a shared administrator-defined type. A reservation accepts an optional entitlement ID from profile. An empty quantities map means an appeal credit. Other keys match catalog bread_key. Selection consumes the entitlement, including any unselected balance. After arrival send shortfall with reason and delivered keyed by line ID, including zero for missing items. Full delivery uses complete. After unresolved the bakery may report_absence with reason. A customer may appeal with reason. The expiry command refers unseen reports for review and only counts undisputed reports after the view-based deadline.

Reservation states follow reserved → arrived → completed through checkin and complete. A customer can move or cancel a reserved booking. An expired window without check-in becomes unresolved. No automatic penalty is issued.

Pickup orders follow pending → accepted → preparing → ready → completed through accept, prepare, ready and deliver. For delivery, include address ID in checkout and include the quoted fee in total. The seller must dispatch a ready order before delivery. Only the owner and manager can see the exact destination during active fulfillment. Customers can cancel pending orders. For ready-made orders the response deadline also defines the initial scheduled start. Until free_until a customer can cancel accepted, preparing or ready orders. Later cancel requests set cancel_requested until approve_cancel, deny_cancel or timeout. Sellers POST purchases/{id}/reconcile with lines containing line, returned and wasted counts after accepted cancellation. Only fresh quantities can return to stock. quality_issue flags a missed freshness limit. Read the returned state even on HTTP 200 when a deadline has passed. Sellers can reject them. Pending orders expire at the seller response deadline. These transitions cover the current implementation only.

For an accepted ready-made order send amend with reason and changes. Each change includes line ID, keep quantity and an optional substitute product ID. Customers send accept_change with removed original line IDs to exclude unwanted substitutes, or reject_change to cancel. Prices and quantities are server-validated. The expiry command processes reminders and cancellations.

After actual handover without a usable code, a seller can submit unconfirmed with a reason from pickup ready or delivery dispatched. The courier form can report the same outcome. This closes destination access. Customers use confirm_delivery or dispute_delivery. Unanswered cases escalate after 24 hours via expire. A staff reviewer must record a decision before resolving an escalated case. Payments remain separate.

A stale version, invalid transition or shortage returns 409. Refresh before retrying. Validation failures return 400, invalid sessions 401 and disallowed access 403 or 404.

## Delivery coverage and home pickup

- GET `delivery-quotes/{business}` requires authentication. The array contains only eligible saved addresses of the caller with address `id`, `fee` in toman and transport `minutes`. Checkout checks coverage again and rejects a stale total. The delivery city, instructions and coordinate pair are copied at checkout. Older orders without a city retain the original courier-page fallback to the business city.
- POST `seller/{business}/coverage` accepts province, latitude, longitude and bands from an owner or manager. Each band requires an increasing upper limit in km, fee and transport_minutes. Distances use straight-line great-circle distance. Empty bands restore exact province, city and neighborhood matching. Owners and managers must explicitly confirm public location updates with `confirm: true` in mode D.
- POST `seller/{business}/privacy` is limited to the home business owner. Send visibility, pickup_enabled, separate_pickup and optionally pickup. A shows city, B and C show neighborhood, D publishes the main address and available coordinates with explicit confirmation. A and B require a separate site for pickup. Emergency suspension uses `emergency: true`, A and disabled pickup. It suppresses pickup details and proposals on subsequent reads.
- For active accepted pickup orders an owner or manager uses the versioned action `change_pickup` to propose the current site. Only the customer receives proposed_pickup and may use `accept_pickup` or `decline_pickup`. The latter retains the existing agreement. The proposal does not consume an item amendment.
- Pending delivery views omit the precise destination, point, instructions and contact. After acceptance eligible staff receive those fields with access logging. Completed orders omit them. Clients must refresh to observe changes made on another device.

GET `auth/access` returns an opaque account access revision. POST `auth/logout-all` revokes all mobile sessions for the authenticated account. POST `auth/logout` remains device-specific. A staff departure preserves personal access. Flutter checks every ten seconds in the foreground with a five-second timeout and closes dialogs on invalidation.

POST `purchases/{id}/access` with action `request`, a reason and fields from phone, address and point. Only an eligible owner, manager or assigned operator of an accepted and now closed delivery may request access. Support needs the change permission for AccessRequest in the MFA console. Record the decision, explanation, subset of fields and minutes within policy bounds (initially 5–60, default 15). Action `view` logs each successful read and returns fields and remaining_ms. Renewal requires a new request. No grant changes ordinary order responses.

Optional `pools` on seller windows or shifts contains entries with unique name, total and a nonempty products array of active local IDs. Assign each product at most once. Unassigned products are unavailable. Totals must add up to window capacity or shift total. Apply the online percentage separately to each shift line and round down to whole units. No pools preserves shared capacity. Catalog windows expose remaining units and product IDs by pool. Moves use the original unit weights.

GET `purchases/{id}/move-preview?window={id}` returns start, free_until and late for the buyer. It does not hold capacity. Include expected_late with a move to reject a crossed deadline. GET profile includes attendance with late cancellations over the rolling lookback, equivalent groups and all-time confirmed absences separately.

Run `expire` to create due notices and queue deliveries. The local-only `simulate_notifications` command records simulated attempts. Delivery rows are unique per notice and channel. Simulation has no effect on viewed_at. Operator-configurable reminder defaults for the demo are 30 minutes before pickup and five minutes before a production stage.

GET `seller/{business}/report` returns current management totals, a staff or courier grant ID breakdown and previous management aggregates. Reported includes adjustments. Pending correction is an overlapping subtotal. Refunds are separate. Receipt original_confirmed preserves the original confirmation when the adjusted amount differs.

POST `purchases/{id}/payment/request_refund` with amount, reason and request_id. Use the refund id with `accept_refund`, `offer_refund` (lower amount), `accept_offer` or `escalate_refund` (reason). The seller response window is 48 hours after creation. Review pauses ordinary actions. The MFA console records findings and notifies both parties. `reported` and `confirmed` still require separate actions. Run `expire` at least once a minute.

After handover the verified collector can POST `grant`, `amount` and `reason` to `/courier/collection/correct/` in the same browser session until grant expiry. This endpoint provides no destination and creates a seller-review request. The original amount is unchanged pending approval.

Seller fulfillment accepts optional minimum in toman before delivery fees. Catalog products return quality count and average. For a ready-stock preorder send production_slot and quote before purchase. Freshness must extend past the promise. Already baked goods consume stock and no oven capacity.

Versioned purchase actions accept timing_proposed or arrival_update with reason and delay_minutes from the later of now and the current promise. Before dispatch use accept_time or decline_time. The first proposed change has a 15-minute response window by default. delay_cancel requires a seller reason and is unavailable after dispatch. In-transit complaints have urgent priority. The stored promise is independent of transit ETA.

Products accept alternatives as an array of compatible resource names. Supply resource when starting work. The server checks availability under the business lock and keeps original_start. A buffer shift is internal and does not change the buyer promise.

POST `moderation/{decision}` with action correct or appeal and text. Customer history returns decisions and eligibility on each review. The MFA console requires a rejection category. Only the senior_moderation permission can permit a justified self-review when no other enabled MFA reviewer has change_moderationappeal. Filter moderation appeals by self_review for audit.

Seller actions `inventory_mode` (shared boolean for future batches), `batches` (product, available online, minutes, optional produced and baked timestamp) and `inventory` (batch, operation sale/to_online/to_walk_in, quantity, UUID request_id) require owner or manager. Retry the same inventory intent with the same UUID. Separate stock is the default. Transfers only use uncommitted stock.

Each seller dashboard bread type includes fresh_min, fresh_default and fresh_max (minutes). For configured types set fresh_minutes on the product within range or send null to reset to default. Omit minutes on new batches to inherit the product limit. Existing batch deadlines are preserved.

When catalog ratings.has_more is true, GET `catalog/{shop}/comments?before={last_id}&updated={encoded_last_timestamp}` returns comments and has_more. Refresh the catalog after edits.

The `amend` action can propose a made-to-order substitute for a batch line when a production slot ends at the original handover and capacity and freshness permit. The expiry is capped by production start. Proposed substitute data carries work and a null batch for this path. Production cannot start before consent. Removal, rejection or expiry releases its reservation.

Amendment original ingredients and allergens reflect checkout as of 0036. Null means unavailable on legacy lines. Blank means no declaration was supplied. Neither implies absence of allergens.

The seller dashboard includes response_bounds as inclusive minimum and maximum minutes. Fulfillment and catalog response_minutes use the effective current value. Existing order deadlines are frozen.

### Feasible handover options

Authenticated POST `quote/options` accepts business, items, total, optional address and an array named slots containing one to five production slot IDs. Zero selects immediate preparation. Do not pass production_slot, expected_start, entitlement or window. The response lists unique feasible options in requested order, each with slot, deadline, free_until, promised_at and total. Conflicts and unavailable candidates are omitted. An empty list grants no availability. Each preview rolls back checkout writes. Final submission revalidates everything and may fail if demand or terms change. For scheduled options, submit the selected production_slot and expected_start equal to free_until. Seller dashboards expose buffer_bounds in minutes.
