# NanYar V1 technical audit

This is the historical baseline. See the [31 December re-audit](RELEASE_REVIEW.md) for current evidence and outstanding checks.

30 December 2026 · Windows · commit `2452edd0ab309ce469363b869bd5d5ea205ddacb`

**Release decision — hold the pilot.** A real Dart client completed one local pickup transaction against Django. The current system can lose visibility of live commitments, change a promised pickup location, and complete an order beyond the batch quality limit. Critical communications, exception handling and financial remedies remain incomplete. Neither Android build reached compilation.

## Scope and evidence

Compared the [plan](v1-plan.md), [confirmed decisions](decisions.md) D1–126, [glossary](../GLOSSARY.md), [payment ADR](adr/0001-payment-corrections.md) and [API notes](api.md) with the tracked Django application, migrations, templates, management commands, Flutter app, Android project, tests, dependencies, setup script and CI. The initial Git working tree was clean. No implementation changes. Development tools and generated caches are outside the product scope.

D numbers below are confirmed requirements. Architecture and unresolved planning defaults are identified separately. Refund authority and the proposed 48-hour rule in question 127 remain open. No gaps are assigned for excluded online payments, platform stores, chains, public website, advertising, iOS release or deferred live courier tracking. External repayment tracking and the private courier page are in scope.

**Evidence key** — T means repository test executed, P means a temporary local check described below, S means source inspection only, U means unverified. Missing means no corresponding path found across the models, routes, commands, templates and client. Successful checks establish only the stated assertions. No live accounts, external provider calls, penetration testing, dependency advisory scan, remote CI run or deployment. Security observations cover defensive controls and data handling. They do not establish exploitability or absence of other issues.

### Execution record

Python 3.14.8, PostgreSQL 17.12, Flutter 3.50.4, Dart 3.14.4. Used the existing virtual environment, cached SDK and resolved packages. Local Django settings and RUN_DART_SMOKE pointing to the absolute Dart executable for both test runs. PostgreSQL used a disposable cluster on 127.0.0.1 port 55489, subsequently stopped and removed. No development database migration was required.

| Check | Observed result | Boundary |
|---|---|---|
| `python -m pip check` | No broken requirements | Installed dependency consistency only |
| `python manage.py makemigrations --check --dry-run` | No changes detected | Local model drift check |
| SQLite `python manage.py test -v 2 --noinput` | 20 discovered, 18 passed, 2 skipped, 4.529 s | In-memory schema. Row lock tests skipped by decorator |
| PostgreSQL `migrate --noinput`, `migrate --check`, fresh test schema | All migrations applied including core 0001–0007. No pending migration reported | Clean install. No populated PostgreSQL upgrade or disaster recovery exercise |
| PostgreSQL same test command | 20 passed, 0 skipped, 4.815 s | Same suite, including both last-unit races and live Dart smoke |
| Non-local `manage.py check --deploy` with temporary key and host | W005 and W021 only | HSTS subdomains and preload disabled. No TLS endpoint tested |
| `dart analyze` | No issues found | Static analysis |
| `flutter test --no-pub -r expanded` | 3 passed | Narrow guest service switch and add, toman and Tehran date example, RTL banner tap |
| `flutter build apk --debug --no-pub` and `flutter build apk --release --no-pub --dart-define=API_URL=https://audit.invalid/api/v1` | Both stopped with “No Android SDK found”. No APK found under mobile/build | No SDK configured in Flutter or Android path variables. java, adb and sdkmanager unavailable on PATH. Release URL was a placeholder. Gradle, native plugins, signing and install remain U |

Reproduce from the [setup guide](../README.md) using backend as the Django working directory and mobile for Dart and Flutter. Use a disposable PostgreSQL role with test database creation rights. Omitting RUN_DART_SMOKE silently reduces coverage. The manual [workflow](../.github/workflows/verify.yml) specifies a debug artifact only. The repository has no evidence here of a clean runner build or signed release.

### Supplemental checks P

Ran ephemeral Python via standard input with Django test environment, SQLite in memory, migrated schema and synthetic fixtures. No additional test files committed. API checks reused `WorkflowTests.setUp` and forced mobile identities. Admin checks used Django's test client with a temporary superuser and TOTP device. Admin form checks used synthetic records, default test-client CSRF behavior and no browser.

| ID | Procedure | Observed |
|---|---|---|
| P1 | PATCH profile name, create address, change details with same ID, delete by ID | 200, returned updated details, 204 |
| P2 | Submit home pickup, accept, immediately request customer cancellation, then change Business.pickup and reread purchases | Cancellation 409. Same accepted order changed from “private” to “changed” without consent |
| P3 | On that accepted order advance Django clock three hours for a batch fresh for two. Prepare, mark ready, retrieve customer code and hand over | State completed. No quality exception recorded by transition |
| P4 | Reject a new pending order. On another set deadline to now and submit accept | First became rejected. Second returned HTTP 200 with state expired. Only customer had an expiry notice |
| P5 | Leave an order pending, insert 100 newer completed purchases for the same customer and shop, fetch both feeds | Each contained 100 rows. Neither included the pending order |
| P6 | POST admin login with password, selected device and current TOTP, follow redirect, open admin pages and submit changes | Dashboard 200. Business, purchase, policy, membership, review and dispute pages 200. Verified approval true, per-order limit 6, published true and dispute resolved with reviewer in DB. No interactive enrollment, least-privilege matrix or browser test |
| P7 | Capture Django queries for authenticated catalog with one shop then nine additional empty approved shops | 8 then 62 statements. This measures query growth, not response latency |
| P8 | On the synthetic database with one purchase, migrate core back to 0006 then forward to 0007 | Purchase count remained one. Cart table was empty. Reversing 0007 drops that table. No claim of data-preserving rollback |

## Workflow verification

Paths below are relative to [backend/core](../backend/core/) and [mobile/lib](../mobile/lib/). T names refer to [workflow tests](../backend/core/tests.py), [operations](../backend/core/test_operations.py), [concurrency](../backend/core/test_concurrency.py), [live server](../backend/core/test_live.py) and [widget tests](../mobile/test/widget_test.dart).

| Actor and journey | Supporting evidence | Remaining boundary |
|---|---|---|
| Guest and customer identity | T test_mobile normalizes Persian digits, rejects reused OTP, reads profile and rejects revoked bearer. P1 covers profile and address writes. S identity.py, authentication.py and main.dart provide expiring sessions and secure storage calls | Real SMS, secure persistence, expiry during refresh and recovery U |
| Browse and cart | T widget fixture switches services. T test_separate_carts checks independent carts, no early stock decrement and selective removal. S main.dart filters locally | Nearby discovery, grouped cart workspace and interrupted guest merge incomplete |
| Reservation customer and bakery | T test_slot_overlap_and_quota, test_move_and_checkin cover overlap rejection, one loaf cap, failed and successful move, early check-in rejection, arrival and completion. Test moves the start directly for arrival | No actual QR camera, cross-day quota matrix, missed-window adjudication or partial handover test |
| Seller onboarding and controls | T test_new_owner_pending excludes unapproved shop and blocks repeat application. P6 exercises approval separately. T test_seller_catalog creates product, batch and pauses shop. T test_operator denies pause. T test_revoke denies own checkout and revoked acceptance | Home and independent seller share most controls. Staff lifecycle, verification and transfers incomplete |
| Marketplace pickup | T test_mobile_order runs [smoke.dart](../mobile/tool/smoke.dart) over loopback HTTP using api.dart, seeded independent bakery, two local OTP sessions, cart, checkout, seller accept/prepare/ready, hidden code, receipt collection/confirmation, coded delivery, pickup removal, notice and logout | Exercises Dart transport without Flutter widgets. No live Android journey |
| Stock and retries | T test_rollback, test_retry_and_cancellation, test_expiry cover all-or-nothing shortage, same request replay, cancellation blocking acceptance and repeated expiry. T test_inventory and test_capacity each run five competing buyers for one unit on PostgreSQL | No concurrent cancel versus accept, expiry versus acceptance, move or collection race tested |
| Delivery and courier | T test_delivery_privacy checks fee, address snapshot after address deletion, pre-acceptance masking, operator denial, owner contact, dispatch code stability and terminal masking. T test_privacy_and_handover checks wrong code and replay. T test_courier_link checks replacement, local OTP, delivery, cash receipt and subsequent denial | Courier fixture directly sets ready and destination. Browser timer, live SMS, actual route and expiry U |
| Finance and reviews | T test_disputed_receipt_does_not_change_fulfillment checks role, timing, duplicate, mismatch and dispute. T test_independent_reviews covers separate service/product, withheld contact text, edit cap and individual withdrawal. P6 covers separate admin writes | No end-to-end resolution notification, correction, repayment, management change or moderation appeal |
| Administrator | T test_admin_requires_mfa checks redirect and injects verified session. P6 additionally submits a TOTP login. S admin.py and dashboard.html expose four superuser counts, history and model forms | No operational case queues for most exceptions, recovery drill or staff permission acceptance suite |

## Prioritized findings

Critical means a demonstrated catastrophic impact requiring immediate containment. High blocks safe V1 rollout or a core agreed journey. Medium affects reliability, control, scalability or a bounded requirement. Low concerns limited usability or maintenance. **No Critical finding established.** High issues alone justify the release hold.

### High

| ID | Evidence and impact | Required outcome |
|---|---|---|
| H01 | P5, views.py Purchases and Dashboard slice newest 100 across all states. No detail GET or pagination. Customers can lose access to a code and sellers to an outstanding commitment. Older review withdrawal also becomes inaccessible | Keep active work reachable independently of history. Provide scoped detail and cursor navigation |
| H02 | P2, views.show reads live Business.pickup. main.dart stores history and businesses until reload, with no expiry, resume or revocation invalidation. A changed location silently replaces the agreement. A stale screen can retain private details after remote completion or staff removal | Snapshot accepted pickup, obtain change consent, minimize disclosure and invalidate sensitive views on state and access changes |
| H03 | S admin.py registers editable Business, Window, Batch, Product and Membership directly. Seller checks in Manage and workflow are not shared by these edits. A booked window can change while Purchase.deadline stays fixed. The owner constraint ensures at most one active owner, permitting zero. PurchaseAdmin history includes stored destination without a purpose-specific read log | Route consequential edits through validated, audited commands. Protect commitments, scope historical reads and require accountable ownership |
| H04 | P3, workflow.checkout tests freshness through response deadline only. seller.Manage always uses current baking time. No scheduled handover, transport allowance, resource calendar, walk-in reconciliation or later quality check. Quality promises can be missed silently | Validate all batches against promised handover, record actual baking time and surface delays and quality exceptions |
| H05 | P2, workflow.transition permits customer change only pending or reserved. Accepted orders cannot be freely cancelled before scheduled work. No seller amendment, consent, support cancellation, reconciliation or delay path. Arrived and accepted work can remain open indefinitely | Implement D88–103 and explicit exception ownership, timeouts and stock accounting |
| H06 | S seller.WindowInput, workflow.reserve_window and models.Window use one manually supplied pool. No shifts, online share limits, independent lines, release schedule or closure handling. Creation horizon alone does not enforce release at booking | Derive availability and revalidate on checkout and move. Preserve existing commitments or execute audited emergency closure |
| H07 | S workflow.expire ends missed bookings at unresolved. Completion records no delivered quantities. No no-show report, appeal, penalty, shortfall or credit ledger. Full completion cannot express a partial handover | Implement per-item outcomes, quota restoration, compensation and appeal rules before enabling penalties |
| H08 | P4, workflow.record, seller.Inbox, identity.send_sms and expire command. Expiry targets customer only. No durable delivery attempts, confirmed SMS timestamps, push, viewed timestamps or reminder worker. Expiry processes at most 500 due records per invocation | Deliver to both sides, persist retries and evidence, monitor backlog and prevent deadlines based on unconfirmed delivery |
| H09 | S seller.Apply creates an owner and pending shop from basic fields. No verification evidence, invitation acceptance, immediate cross-session clearing, transfer or period model. Dashboard queries shop history regardless of ownership period | Verify sellers, implement scoped membership and transfer, segregate historical finance and current operations |
| H10 | S views.show, courier.Issue, courier.page and courier.html. No operator assignment, exceptional field grants, scheduled delivery anchor, controlled extensions or unconfirmed handover. Browser rechecks every 30 seconds. Courier collection only records full total during coded delivery | Implement scoped access, timed revocation, extension audit and fallback support. Permit separate actual collection without reopening personal details |
| H11 | S payments.py, Receipt, Dispute and admin.DisputeAdmin. One receipt and one dispute, free-text decision. No seller evidence, immutable adjustments, version deadlines, self-approval prevention workflow, refund lifecycle or reconciled reports. A known mismatch can be recorded but cannot be corrected | Implement ADR 0001 and D119–126 with independent fulfillment and financial histories. Resolve question 127 separately |
| H12 | S reviews.py and admin.Moderation. Simple pattern and term checks, flags for publication and invalidity. No private complaints, user reports, structured review decisions, independent appeals or senior exception evidence | Add triage, restricted evidence and reasoned decisions. Preserve valid stars when withholding text |
| H13 | Both APK attempts blocked. android/app/build.gradle.kts has no release signing configuration. api.dart defaults to an empty non-debug URL and rejects calls without an HTTPS definition | Demonstrate clean debug and signed release builds with correct environment, install and device journeys before distribution |

### Medium

| ID | Evidence and impact | Required outcome |
|---|---|---|
| M01 | P7, views.Catalog calls reviews.summary and related queries per shop. Summary groups historical rows in Python. show fetches lines, reviews and receipts per order. main.load chains six requests, eagerly loading seller data even in customer mode | Bound and page reads, prefetch, aggregate and fetch sensitive details on explicit need. Set measured query and latency budgets |
| M02 | S main.submit keeps one in-memory UUID per shop. A restart loses ambiguous checkout identity. Changing delivery choice does not rotate it. Login overwrites matching cart quantities sequentially. Generic retry invokes refresh only | Persist exact pending intent, reconcile unknown outcomes, separate new intent and define merge conflicts |
| M03 | S main.shopCard, purchase and change omit window end, actual cancellation cutoff and pre-submit response wait. Move remains offered after limits. reviews.dart and payment.dart allow expired submissions. P4 shows an expired action can return 200 and main.change discards the response | Expose eligibility, reasons and deadlines. Show actual transition outcome including expiry |
| M04 | S seller.dart collect requires positive fee while API permits zero. window truncates seconds so entering exactly lead time generally fails. Description absent from product editor. Per-product selection cap ignores combined quota and units. Market plus can exceed cart limit 100 | Align forms with API constraints and report field errors before submission |
| M05 | S main.body and models.py use text lookup and city/neighborhood equality. No province, distance, radius bands, coordinates, imagery or detailed product pages. Exact private pickup required on application | Add coverage and location options, product content and privacy preview. Maintain a map-independent route |
| M06 | S reviews.summary and Evaluate lack period attribution, service-only failure eligibility, product detail averages, separate sorting, outcome badges and seller replies. Edit label has no time | Implement period-aware aggregation and review lifecycle including replies and disclosure-safe labels |
| M07 | S workflow.record and Event cover selected transitions. Seller settings and catalog mutations lack equivalent actor history. No retention jobs for sensitive order details, expired challenges or grants identified. Login throttles have no shared cache configuration. Courier SMS runs inside the order transaction | Define retention, redact paths, log scoped actions, share abuse controls and decouple provider latency from locks |
| M08 | S single core app with domain modules, string transitions, nullable state-dependent fields and scattered validation. Flutter Home combines session, business logic, network calls and screen state through dynamic maps. API notes omit detailed response schemas and expiry precedence | Centralize transition invariants and permission decisions, constrain valid records, type client contracts and add schema tests |
| M09 | S manual CI only. No signed release job, automated migration rehearsal, backup restore verification, peak-load results, incident drill or representative device suite. Setup assumes an external scheduler | Automate checks and collect operational evidence. Review W005/W021 against actual domain coverage before changing settings |

### Low

| ID | Evidence and impact | Required outcome |
|---|---|---|
| L01 | S ui.dart uses fixed UTC+210 minutes and omits year. Labels omit moved and late_cancel, causing generic notice text | Test Tehran calendar boundaries and localize all event labels with sufficient date context |
| L02 | S Purchase.original_cutoff and Notice.read have no observed write path beyond defaults. Android Gradle file retains template ID TODO | Clarify authoritative fields, confirm package identity and remove obsolete scaffolding after approval |

## Decision traceability

Each row names the implemented subset and the remaining work. Ranges cover related decisions together. Later clarifications D24–26 and D39–40 supersede earlier wording. No row implies full compliance.

| Decisions | Implemented evidence | Missing or incomplete | Findings |
|---|---|---|---|
| 1–3 | T last capacity and quota tests, S shared weighted units and account limits | Walk-in protection, share bounds, bread-specific limits | H06 |
| 4–9 | T separate arrival, S grace, unresolved status and inbox | Escalation, report, proven notice, appeals and penalties | H07 H08 |
| 10–12 | T overlap check, S four durations | Configurable shift fit, change impact, emergency closure and restoration | H03 H06 |
| 13–15 | T full completion only | Actual quantities, attribution, one same-day compensation, no chaining | H07 |
| 16–20 | T move and capacity rollback, S late flag, quota and move count | Rolling late groups and reports, cross-day boundary tests | H07 M03 |
| 21–27 | S lead check and original created time in cancellation formula | Seller horizon, timed releases, configurable limits, preview and warning on move | H06 M03 |
| 28–32 | S atomic multi-line allocation using one pool | Independent pools, shortfall selection and restoration of selected entitlements | H06 H07 |
| 33–40 | S unresolved excluded from loaf sum while daily count retained | Same-day reversal, appeal credit selection and consent, eligible date, restoration, next-day and seven-day validity | H07 |
| 41–47 | T OTP, admin gate, own-order and revocation tests, P6 | Identity verification, staff invites, role limits, explicit context switching, termination notices | H02 H09 |
| 48–52 | S membership uniqueness and shop-wide ratings | Transfer review, roster, atomic succession, historical isolation and event-time attribution | H03 H09 M06 |
| 53–57 | T separate metrics, S per-experience then per-account means | Complaints, period boundaries, sorting, configurable threshold, product averages | H12 M06 |
| 58–62 | T edits and withdrawal, S completed-only seven-day rule and text limit | Other eligible events, admin settings, edit time and product pages | H01 M03 M06 |
| 63–68 | T screening, P6 publication | Reports, risk triage, correction opportunity, appeal and reviewer separation | H12 |
| 69–76 | S default anonymous attribution, optional first token | Official reply lifecycle, moderation, ownership restrictions, verified outcome badges | M06 H12 |
| 77–79 | T carts, atomic checkout and expiry, P4 | Grouped cart details, minimums, opening hours, response controls, advance wait display and seller notice | H08 M02 M03 |
| 80–87 | T batch stock, S earliest cutoff first | Pre-orders, resources, backward planning, buffers, freshness through handover, walk-in transfers | H04 |
| 88–93 | No proposal model or action | One amendment, response clock, price-safe substitutions, consent, release and fault reporting | H05 |
| 94–99 | T pending cancellation, S manual prepare | Race coverage, promised cutoff, consent, timeout, work and waste reconciliation, reminders | H05 H08 |
| 100–103 | S dispatch state only | Replanning, independent proposal limits, held alternatives, in-transit delay and support | H04 H05 |
| 104–109 | T local delivery and hidden pickup, P2 | Radius, four visibility levels, separate pickup, immutable agreement, consent and emergency removal | H02 M05 |
| 110–113 | T owner and operator masking, S AddressAccess | Assignment, first name in seller view, coordinates, contact grants and exceptional access notification | H02 H03 H10 |
| 114–118 | T courier link, local OTP, coded delivery and revocation | Scheduled expiry, extensions, QR on courier page, fallback, dispute and monitoring | H10 |
| 119–121 | T receipt confirmation and dispute, P6 decision | Independent courier entry, reports, availability-based configurable deadline, exceptional cases and evidence | H10 H11 |
| 122–126 | No adjustment or refund records | Linked corrections, approvals, notification clocks, revised portions, external refund states | H11 |

## Hardcoded values, simulations and UI boundaries

- **Development only.** settings.py enables SQLite, DEBUG and fallback key under local mode. identity.py and courier.py expose generated local OTPs there. seed_demo refuses non-local execution and uses fixed Tehran sellers, demo phones, prices, address, capacities and batches. The seeded home business inherits the model's 10-minute response default while Apply sets 20. CI credentials belong to its temporary database. Keep simulation isolated.
- **Client and tests.** api.dart defaults to the emulator host in debug. Debug manifest permits cleartext. widget_test.dart injects Fixture with fixed shops, price, stock and 2027 date. smoke.dart uses real loopback requests with demo numbers. No production in-app catalog mock found. The HTTPS SMS adapter exists, but no provider delivery was verified. Push, maps and media storage are absent.
- **Runtime policy.** BookingPolicy can persist per-order 5, daily 10 loaves, daily 2 bookings, active 1, grace 10 and moves 2. current() silently uses defaults without a row. These values require pilot review. Fixed values include 30/5 minute cancellation thresholds, 15/30/45/60 windows, today plus two creation horizon, 10/20 response defaults, review threshold 5, two edits, seven-day review/dispute windows, courier 60/180 limits and 50 notices. Some match initial decisions while lacking required controls.
- **UI.** No obvious empty button callbacks found in the reviewed Dart screens. M02–M04 describe controls that refresh instead of resubmitting, allow impossible actions or reject valid inputs. Missing controls are distinct from broken controls. S shows Persian localization, themes, Jalali formatting, camera scanner and manual fallback. Android camera permissions, secure storage, accessibility, large text, dark appearance, interruption and stale-data behavior remain U.

See the [completion roadmap](RELEASE_ROADMAP.md) for priorities and acceptance evidence.
