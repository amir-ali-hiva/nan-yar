# V1 implementation progress

Baseline [audit](AUDIT.md) and [roadmap](RELEASE_ROADMAP.md). Implementation approved with local-only SMS simulation. Public deployment remains on hold.

## Current milestone — P1 acceptance and P2 qualification

The [re-audit](RELEASE_REVIEW.md) covers all 24 findings. Next inputs are approved pilot configuration, evidence access and retention rules, Android build and test devices, and staging provider availability. Continue using synthetic data only.

Through migration 0038 the controlled-test implementation includes support grants, session revocation, independent lines, reservation cutoffs and local notification processing. Gate A and Gate B are still open. Android tools, staging push, pilot parameters, and historical retention remain unresolved. D127 was subsequently approved by the owner. Historical notes below describe their respective commits.

## D81–85 preparation and window qualification

Migration 0038 adds administrator-defined buffer bounds. Existing preferences are clamped for new schedules. Sellers can set fixed or batch-based preparation for ready goods. Flutter requests pages of feasible options before confirmation. Mixed-basket tests exclude a short shift and a stale batch, deduplicate a feasible option, check rollback, and submit the selected schedule. The additional live Dart HTTP check on SQLite verifies the cart survives preview.

31 December verification passed 99 tests on PostgreSQL 17 and 92 on SQLite with seven PostgreSQL-only skips. Populated migration from 0021 through 0038 passed and no migration drift was detected. Flutter passed 13 tests and Dart reported no issues. Both Android builds stopped before compilation with no Android SDK. A release attempt used a non-routable test API URL and no distribution credentials. Real devices, provider trials, recovery and load tests remain blocked.

## H03 and D79 seller response limits

Migration 0037 adds separate administrator-configurable home and independent bakery response ranges. Seller settings validate the range and new commitments clamp existing preferences without changing prior deadlines. The general business form no longer edits timing settings. Regression covers both APIs and preserved deadlines. PostgreSQL 97 passed, SQLite 90 passed with seven concurrency skips, Flutter 13 passed, Dart analysis and migration drift checks passed.

## M05 nearby discovery

Select a saved address in the sort menu. The app computes straight-line distance locally using public points only. Shops without public coordinates use visible neighborhood and city matches. No destination is sent to a map provider. Flutter 13 passed including public-only sorting and province separation. Dart analysis exit 0. Map tiles, provider selection and physical usability remain unverified.

## H05 amendment declarations

Migration 0036 records ingredients and allergens at checkout and on accepted substitutes. Historical orders keep unknown values. Seller editing, catalog display and a comparison with explicit change labels are wired in Flutter. The API regression changes the catalog after checkout. The widget regression verifies missing information, changed declarations, total recalculation and removal before consent. PostgreSQL 96 passed including the populated upgrade, SQLite 89 passed with seven PostgreSQL skips. Flutter 12 passed, analysis exit 0. Migration drift check clean.

## PostgreSQL contention

Competing acceptance and cancellation reproduced an intermittent deadlock twice. Both actors locked their user rows before the business and the winning transaction needed a foreign key reference to the other actor for notices. FOR NO KEY UPDATE keeps user writes serialized and permits these references. Added a synchronization point after both actor locks. Seven targeted PostgreSQL tests then passed including expiry and resource contention. Full PostgreSQL 91 passed, SQLite 84 passed with seven lock tests skipped.

## Upgrade and release checks

The synthetic 0021 to 0033 upgrade passed on SQLite and PostgreSQL 17. It preserves cart quantity, remaining stock, production slot usage, receipt, adjustment and order state and suppresses replay of historical notices. Full run with Dart HTTP smoke passed 87 on PostgreSQL and 83 on SQLite with four PostgreSQL-only concurrency tests skipped. No migration drift detected. CI now compares core data before and after restoring a local fixture with a cart. YAML parsed locally. Hosted execution, pg_dump/pg_restore and application rollback are unverified. Debug and release APK retries both stopped at missing Android SDK.

## Failed access refresh

H02 follow-up. The client hides account content and notification controls during revalidation after a failed heartbeat or background transition. A widget test simulates network failure and recovery with the same revision. Dart analysis clean and Flutter passed 11 tests. Device-level screen capture and lifecycle testing remain open.

## Session revocation

P1.2 partial. Logout-all and access revision checks cover mobile bearer sessions. SQLite session regression passed with concurrent devices and an unrelated account. Dart analysis clean and seven Flutter checks passed including remote logout during an open dialog. Foreground detection is periodic and needs physical device and load checks.

## P1.2 exceptional access

D112–113 migration 0022 adds per-order requests, scoped decisions in the MFA admin, customer notices and view records. Rejoining cannot restore an ended grant. Tests covered denial before approval, field limits, expiry, rejoining and dialog removal. PostgreSQL 57 passed, SQLite 55 passed with two lock skips, Flutter 8 passed and Dart analysis clean. Retention and pilot support duties remain open.

## P1.3 independent production lines

D28–29 migration 0023 records product groups, limits and usage per window. Flutter seller forms configure groups and customer selection checks unit demand. Tested mixed-line rollback, movement, release, managed share rounding and five buyers racing for one line with capacity unused elsewhere. PostgreSQL 60 passed, SQLite 57 passed and 3 locking skips, Flutter 9 passed, Dart analysis clean. No model drift. Real bakery configurations remain unverified.

## P1.3 reservation timing and late cancellations

Migration 0024 snapshots D25 correction minutes at booking. D26 preview and stale late-status rejection preserve the original booking clock. D17 counts complete groups in a configurable rolling window separately from confirmed no-shows. PostgreSQL 62 passed, SQLite 59 passed with 3 lock skips, Flutter 9 passed and Dart analysis clean. No penalty tiers have been assumed or enabled.

## P1.1 notification queue and reminders

Migration 0025 adds reminder markers, durable notice routing, unique delivery rows, retry scheduling and a local-only simulator. Pre-upgrade notices are excluded from replay. Verified duplicate sweeps, outage retry, revocation and no simulated view evidence. PostgreSQL 66 passed, SQLite 63 passed with three locking skips, Flutter 9 passed and Dart analysis clean. No live push provider or delivery receipt was tested.

## P1.5 collection reporting

D43, D50 and D120 owner and manager reporting now separates original confirmation, effective amounts, pending changes, disputes, review and confirmed repayments. Prior management returns aggregates only. PostgreSQL 67 passed, SQLite 64 passed with three locking skips, Flutter 9 passed and analysis clean. Report totals were exercised via the API. Physical rendering remains unverified.

## P1.5 approved decision 127

Migration 0026 retains legacy external obligations and adds buyer requests, lower offers, explicit acceptance and support referrals. PostgreSQL 71 passed, SQLite 68 passed and 3 locking skips, Flutter 10 passed including buyer-only counteroffer acceptance, Dart analysis clean. A separate MFA support form regression passed on SQLite. Support findings resume the parties’ workflow without attributing a payment to the buyer. No banking integration.

## P1.5 courier correction requests

Migration 0027 enforces one requester identity per correction. Verified separate collection, isolated session, mismatched grant denial, replay denial, seller review and preservation of the original receipt. PostgreSQL 72 passed, SQLite 69 passed with three lock skips, Flutter 10 passed and Dart analysis clean. Physical courier browser testing remains open.

## P1.4 marketplace catalog and fulfillment

Migration 0028 adds an optional merchandise minimum (zero on upgrade), future pickup of ready stock and mixed preparation checks. Catalog production slots are prefetched. Product scores and independent service and quality sorting use current-period ratings. A 10-query failure was corrected by grouping experience ratings together. PostgreSQL 75 passed, SQLite 72 passed with 3 lock skips. After a narrow-phone regression the sort menu moved beside the cart filter. Flutter 10 passed and Dart analysis clean.

## P1.4 timing changes

D100–103 partial. Migration 0029 separates pre-dispatch consent from transit updates. The initial workflow retains ready stock or finished work and checks freshness, transport and business hours. Rejection or timeout creates seller-attributed cancellation and stock review. PostgreSQL 79 passed, SQLite 76 passed with three locking skips. Flutter 10 passed after resolving a Dart mounted-context warning. Replanning unfinished production and physical support response remain open.

The timing follow-up found that the stock endpoint excluded delay cancellations. The expanded SQLite regression verifies an operator cannot reconcile, a current manager or owner can reconcile once and duplicate submission cannot replenish twice. Flutter 10 passed and analysis clean.

## P1.4 production buffer and alternatives

Migration 0030 records the resource choices and original plan, shifts following work within the available buffer on stage transitions and flags infeasible work. SQLite 77 passed with 3 lock skips, PostgreSQL 80 passed, Flutter 10 passed and Dart analysis clean. Tested a five-minute delay, unchanged cancellation and promise times, resource collision and authorized switch. Cross-slot relocation and full load testing remain open.

## P1.6 review decisions and appeals

Migration 0031 adds reasoned moderation of buyer evaluations, one extra text-only correction, a seven-day appeal and a senior-only exception with justification. Active staff with confirmed MFA and appeal permission count as available reviewers. Self-reviews are separately filterable. PostgreSQL 83 passed, SQLite 80 passed with 3 lock skips, Flutter 10 passed and analysis clean. Seller reply appeals and abuse monitoring still need work.

## P1 inventory channels (0032)

New batches record production, completion, channel split and walk-in sales. Legacy production totals remain unknown. Seller changes record actor and period. PostgreSQL passed 85 tests including competing online and walk-in demand. SQLite passed 81 with 4 lock tests skipped. Dart analysis clean and Flutter passed 10. Physical seller entry and network failure recovery remain unverified.

## P1 category freshness (0033)

Optional ordered limits in the admin, product override in seller controls and enforcement for new batches and production scheduling. PostgreSQL 86 passed, SQLite 82 passed and four lock tests skipped, Flutter 10 passed and Dart analysis clean. Alternative window suggestions and real category values remain open.

## P1.6 older comments

Public reviews beyond the first ten are reachable from Flutter. Equal timestamp ordering and visibility rules passed API checks. PostgreSQL 88 passed, SQLite 84 passed with four concurrency skips. Dart analysis clean and Flutter passed 11. No device claim.

## P1.4 production substitution (0034–0035)

For ready-stock shortfalls with compatible production slots, hold scheduled work and capacity until buyer consent. Removal and expiry release capacity. Each produced line links to its job even when substitutes share a product. Migration 0035 stops on unmatched legacy work. PostgreSQL 95 passed including Dart HTTP smoke, seven contention tests and populated 0021 upgrade. SQLite 88 passed with seven concurrency skips. No model drift. Dart analysis clean and Flutter passed 11. Actual amendment screens, multiple delays and product images still need qualification.

## Earlier P1.2 delivery coverage

The controlled-test increment for D105–110 is complete through migration 0021. The wider P1.2 gate remains open. Work resumed from f1c4909 with migration 0020 already committed and an otherwise clean tree.

- Backend and courier page — added a destination city snapshot for cross-city radius delivery, restricted proposal text to the buyer, rejected one-sided coordinate edits, and enabled owner updates to the main pickup address. Older deliveries cannot reconstruct a missing city.
- Flutter — connected saved addresses to server quotes, added visibility preview, explicit opt-in to exact publication, separate pickup, emergency suspension, location-change consent and distance band editing. Display fees in toman. No SMS changes or external map service.
- Verification on 2026-12-30 — PostgreSQL 17.12 applied 0019–0021 and passed 53/53 tests including last-unit races and live Dart pickup and radius delivery. SQLite passed 51 with the two locking checks skipped. No migration drift detected. Dart analysis reported no issues and all six Flutter tests passed, including publication cancellation and Persian decimal entry with free delivery. Ruff import and Pyflakes checks passed.
- H02 and M05 remain partial. Server reads enforce privacy after suspension and handover. Immediate remote revocation on an already open client, open dialogs, exceptional access, retention and map discovery still need work or evidence. The Android SDK blocker recorded below remains unverified on devices. Use synthetic data only.
- Next acceptance checks include remote revocation across sessions, scoped support access and independent capacity pools. Follow the remaining roadmap gates before any deployment. Q127 remains open.

## Prior implementation history

- Updated D7 and cross-cutting SMS scope, plan, API, README and acceptance gates. Added loopback and forwarding checks for the local backend and no-store API responses. Verification still requires the issued OTP.
- Remaining gates include Android builds, active work, safe retries, privacy, expiry, quality controls, P1 domain work and P2 qualification. Full acceptance is tracked separately from partial implementation.
- Risks include incomplete public verification, real push, support and retention decisions, device access and release signing. Real SMS delivery is excluded from V1.
- SQLite passed 4 targeted checks covering remote and forwarded denial, unavailable provider, local OTP, logout and courier verification.
- H01 implemented active plus paged history, detail permissions and Flutter navigation. M01 catalog prefetch and grouped ratings now meet a nine-query ceiling with 1 and 10 shops. SQLite workflow suite 14 passed. Dart analysis clean and Flutter 3 passed. Physical navigation still unverified. Question 127 remains open by owner choice.
- H02/H04/H05/H08 partial. Migrations 0008–0009 snapshot accepted pickup, backfill from current location where original unavailable, record cancellation deadlines, quality events and reconciliation. Ready-made preparation is scheduled at response deadline. After acceptance, uncertain stock stays held until seller accounting. Expiry notifies both sides and drains over 500. Quality exceptions are flagged, scheduling remains open. PostgreSQL 28 passed including live Dart and lock tests, SQLite 26 passed and 2 backend-specific skips. Flutter 3 passed and analysis clean. Rechecked reconciliation on SQLite after supporting the Flutter envelope. Ruff also reports style issues including mutable class metadata and dict constructors.
- H03 restricted stock and window admin edits, owner removal and historical address access. P6 login and admin forms now covered, 6 operations tests passed. CI now runs on pull requests and requires smoke, migrations and no skips on PostgreSQL. H13 blocked locally on both APK builds by missing Android SDK. No signed release or device evidence.
- M02 added per-account secure checkout intent recovery, explicit retry and atomic guest cart merge preserving existing quantities. H02 clears loaded order lists on background and reloads on resume. M04 supports zero fees, descriptions, rounded starts and 100-item cap. L01 shows year and new event labels. SQLite merge regression passed. After correcting an unsupported test matcher, Dart analysis clean and Flutter 4 passed using a memory journal in the retry test. Secure storage and lifecycle behavior on device remain unverified.
- H08/H10 partial. Migration 0010 adds explicit first notice view and unconfirmed delivery cases. Seller and courier can report, customer can confirm or contest, silence escalates after 24 hours, staff can record a decision and resolve. SQLite workflow suite 21 passed plus courier revocation regression. After adding a mounted guard Dart analysis clean and Flutter 4 passed. No push, unusual-use alerting or courier extensions yet.
- H09/H10 partial. Migration 0011 adds account limits, owner invitations, acceptance, departure, event history and operator assignment. Staff API and Flutter controls implemented. SQLite operations 7 passed including cross-account denial, assignment and revocation. No model drift. Analyzer clean, Flutter 4 passed. Management transfer and historical period isolation remain open.
- H07 partial. Migration 0012 and workflows add typed bread limits, partial and zero handover accounting, compensatory reservations, attendance reports, explicit view-based appeal clocks, referral and support remedies. Product ID is used when no shared type is configured. PostgreSQL 36 passed, SQLite 34 passed and two skips, Flutter 4 passed, Dart analysis clean. Penalty configuration, full date-boundary matrix and operational metrics remain open.
- H11 partial. Migration 0013 preserves initial receipts and links signed changes, support and customer decisions, per-adjustment disputes and externally agreed repayments. No automated authority or negotiation rule for Q127. SQLite 38 passed with two lock skips and PostgreSQL 40 passed. Corrected a missing client field, then analyzer clean and Flutter 4 passed. Courier requests, evidence storage, financial summaries, dispute responses and repayment support processing remain open.
- H06 partial. Migration 0014 adds share bounds, timed releases, shift windows and emergency closures. Unconfigured legacy mode keeps manual windows. Configured shops recheck grace, horizon and release eligibility at read and checkout. PostgreSQL 42 passed and SQLite 40 passed with two lock skips. Analyzer clean and Flutter 4 passed. Independent lines, calendar editing and validation on pilot schedules remain.
- H12/M06 partial. Migration 0015 adds private complaints, report uniqueness, reply screening and revisions, outcome badges and configurable limits. Legacy publication time is approximated from last update. SQLite targeted checks 10 plus complaint and reply regression passed. After fixing a Dart expression, analyzer clean and Flutter 4 passed. Management periods, correction rights, senior appeal and abuse monitoring remain open.
- H13/L02 added conditional Gradle signing and scripts/build-release.ps1. PowerShell syntax parser returned no errors. Host execution policy blocked script execution and remained unchanged. Both direct build attempts still report missing Android SDK. No release credentials used, no APK or installation verified.
- H04/H05 partial. Migration 0016 and production.py implement dated pre-order slots, fixed or batch durations, backward scheduling by resource, transport and freshness checks, transactional quotes, actual job times and release on cancellation. SQLite 43 passed and two skips. PostgreSQL 45 passed including migrations 0015–0016. Dart analysis clean and Flutter 4 passed. Scheduling still needs delay and concurrency stress coverage, compatible alternative resources and production reminders.
- H10/H11 partial. Migration 0017 adds scheduled courier expiry and per-order extension limits with same-phone OTP rotation, notices and support approval. A verified completing courier can record actual collection separately using a session-bound form until grant expiry, without viewing a destination again. Twelve targeted SQLite checks passed, Dart analyzer clean and Flutter 4 passed. Browser behavior, extension abuse alerts and courier correction requests remain open.
- H09/M06 partial. Migration 0018 adds management periods, current-owner OTP reauthentication, incoming roster choices and admin verification. Active commitments move and prior orders are excluded from the new seller dashboard, detail and payment paths. Old reviews remain labeled and excluded from averages. PostgreSQL 47 passed. Analyzer clean and Flutter 4 passed. Targeted ownership and Dart smoke rerun on SQLite after period guard and demo response default alignment. Live document verification and historical performance reporting remain open.
- H05 partial. Migration 0019 enables one ready-made stock amendment including reductions and same-shop substitutes at no higher price, explicit acceptance and removal, reminders, automatic seller-side cancellation and service eligibility. SQLite targeted consent, removal and timeout checks passed, operations suite passed, analyzer clean and Flutter 4 passed. Made-to-order substitution and product images still open.
