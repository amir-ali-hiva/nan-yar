# NanYar V1 completion roadmap

30 December 2026 · Approved for implementation · Baseline [technical audit](AUDIT.md) at `2452edd`

**Hold deployment.** See the [current re-audit](RELEASE_REVIEW.md) for test coverage and open acceptance work. Track execution in [implementation progress](IMPLEMENTATION_PROGRESS.md). V1 accepts local OTP simulation with synthetic accounts, no SMS credentials, verified expiry and replay protection, and no mock codes outside loopback development. Public deployment remains separate and requires a secure means of proving phone control. Priorities order delivery. All confirmed V1 workflows remain in scope. Workstream owners below are suggested responsibilities. Calendar estimates require staffing, pilot volume and provider decisions.

## Decisions and prerequisites

| Owner | Decision or input | Needed before |
|---|---|---|
| Operations and sellers | Select pilot city and participating sellers in all three categories, representative shifts, release traffic, capacity shares, quotas, penalty tiers, delivery buffers and quality limits | Configuration sign-off and load targets |
| Privacy and support | Approve evidence access, historical address retention, deletion, exceptional access, reviewer duties, urgent coverage and escalation ownership | Live personal data, verification documents or disputes |
| Platform and product | Confirm package ID, signing custody, environments, hosting, budget, push and map availability on target networks with and without Google services | Release build and provider trials |

No vendor commitments, real customer enrollment or rollout follow from technical approval alone.

## P0 — Restore verifiability and protect current commitments

P0 is in progress. Active queues, scoped detail and history navigation have landed. Pickup snapshots, late quality alerts, cancellation and stock review have regression coverage. Mobile retry recovery has a restart test. Scheduling and device qualification remain open. Independent work on staff invitations, assignment, notification evidence and unconfirmed handover is tracked under 1.1 and 1.4. Keep the environment synthetic until privacy and provider gates pass.

| Work and audit IDs | Responsible team | Exit evidence |
|---|---|---|
| 0.1 Reproducible Android and server checks. H13 M09 L02 | Platform and mobile | Pin tested Android SDK, JDK and Flutter dependencies. Run PostgreSQL migrations, tests with mandatory Dart smoke, analysis, widget tests and debug build on clean CI. Fail on missing SDK, skipped required tests or absent artifact. Build signed release with environment validation and record install, signature and checksum. Keep secrets outside Git |
| 0.2 Active work and checkout recovery. H01 M02 M03 | API and mobile | Add scoped detail, active queue and paginated history. With 100+ newer rows both parties can retrieve and finish the earlier order. Simulate lost response, restart, changed address and repeated submit. One intent yields one purchase. Cart conflicts are visible. Expired acceptance displays actual outcome |
| 0.3 Sensitive data and administrative edits. H02 H03 H09 M07 | Backend, mobile and administration | Freeze pickup agreement, mask unnecessary details, clear on terminal state, revocation and resume, restrict historical reads and audit purpose. Test two sessions and offline return. Direct edits cannot silently move booked windows, reassign product history or orphan a business. Exercise allowed and denied roles |
| 0.4 Quality and expiry containment. H04 H08 | Backend and operations | Reproduce P3 and P4 in permanent tests. Require credible handover timing for new commitments, surface quality exceptions for existing work and preserve in-transit responsibility. Notify both sides once on expiry. Demonstrate backlog drain beyond 500 and safe duplicate worker execution |

**Gate A.** Preserve every passing baseline assertion. Convert P1–P7 into isolated regression cases with corrected expectations and agreed query budgets. Require review of migrations, authorization and recovery behavior. Do not equate P0 completion with V1 readiness.

## P1 — Shared services and approved business workflows

Deliver vertical slices through database, API, Flutter or private web, operations and automated tests. Every transition needs an actor, valid source states, retry behavior, audit event and explicit error response. Test all deadlines in Iran local time at, before and after the boundary.

### 1.1 Policy, delivery evidence and platform controls

Dependencies are Gate A and approved policy ownership. Covers H08 M01 M07 M08 M09 L01 L02.

- Version defaults, validate seller bounds and retain the policy used for each promise. Document schemas, server time, allowed actions, error codes, expiry precedence and idempotency. Separate Flutter feature state from HTTP and presentation. Consolidate Django transition rules across staff, jobs and API.
- Build a durable outbox, due-work processing, retry and deduplication, delivery acknowledgments, in-app read events and reminders. Separate login verification from business messages. Add shared throttling, audit retention, private evidence storage, media handling and redacted logs.
- Accept after provider outage, duplicate callback and worker restart tests show no lost commitments or duplicate effects. Exercise real app views, no confirmed delivery from simulated SMS, no view by 48 hours and escalation without automatic penalty or approval. Demonstrate Tehran day boundaries and meaningful localized notices.

### 1.2 Identity, business administration and privacy

Home privacy settings, publication confirmation, emergency suspension, pickup changes by consent and server-side delivery pricing have automated coverage through migration 0021. Verify immediate removal across devices, open dialogs, exceptional access and historical retention before signing off H02. M05 still requires discovery and map verification.

Transfer requests now support reauthentication, roster decisions and administrative verification. Document storage, transfer race testing and historical aggregate reporting remain open.

Depends on 1.1. Covers H02 H03 H09 H10 M05 M07 and D41–52, D106–116.

- Deliver verification, invitations, explicit business context, configurable membership limits, suspension, exit and atomic transfer with roster review and management periods. Add scoped administrator roles, support cases and reasoned decisions.
- Implement four home-address modes, preview, publication confirmation, separate pickup, emergency suspension, location-change consent, operator assignment and field-specific time-limited grants.
- Accept with two businesses and multiple sessions. Verify own-transaction exclusion, continuity of prior personal commitments, exactly one owner after transfer, aggregate-only prior finances, immediate reassignment masking, grant expiry and audited customer notification. Verify real enrollment, login and recovery with least-privilege accounts.

### 1.3 Subsidized reservation lifecycle

Partial handover, entitlement use and attendance review are implemented for controlled checks. Managed shift generation, release timing and emergency closure have initial checks. Pilot penalty rules and capacity configuration sign-off remain open.

Depends on 1.1 and seller permissions in 1.2. Covers H06 H07 H08 M03 M04 and D1–40.

- Generate windows from shifts, breaks, grace, bounded online shares, independent or shared pools, release time, horizon and lead. Show per-item capacity, cutoff and impact of edits. Preserve bookings on ordinary changes. Process emergency closures with reason, quota restoration and notices.
- Implement per-item delivery, missing quantities, one compensatory entitlement, same-day rules, appeals, credits and configurable late/no-show calculations. Keep penalty automation disabled until delivery evidence and dispute handling pass.
- Accept with parallel final-capacity requests, multi-bread rollback, exact-cutoff moves across days, unchanged original correction period, partial compensation without chaining, successful appeals on different days, next-day extensions and seventh-day expiry. Verify no penalty from missing check-in alone.

### 1.4 Marketplace, discovery and delivery

A marketplace quote, dated production slots and shared-resource scheduling now have initial regression tests. Verified courier extensions and isolated post-handover collection have API tests. One ready-made amendment now supports reductions, alternative holds and removal. Conditional production substitution and buffer recovery are tested below. Cross-shift recovery remains open.

Depends on 1.1–1.2. Can proceed alongside 1.3. Covers H04 H05 H10 M02–M05 and D77–118.

- Deliver product pages, photos, nearby search, grouped carts, fees, minimums, opening hours, neighborhood and radius quotes. Support zero fees and validate the same bounds on both clients and server.
- Introduce batch completion timestamps, channel inventory ledger, date-specific pre-orders, non-overlapping resource bookings, backward scheduling, buffers and quality checks. Then implement amendments, substitute removal, cancellation consent, waste reconciliation and delay proposals with independent limits.
- Complete dispatch, operator and courier paths, scheduled access expiry, controlled re-verification, code-free incident reports and support escalation.
- Accept after PostgreSQL races for cancel versus accept, expiry, stock transfer and resource conflicts. Test refusal, silence, missed preparation, unchanged promised deadline, no automatic in-transit cancellation, courier replacement without extension reset, QR/manual handover, revocation and unanswered fallback after 24 hours.

### 1.5 Collections, corrections and external refunds

Original reports, linked adjustments and external obligation tracking are available for synthetic testing. D127 is approved. Verify lower offers, explicit buyer agreement, referral by either party and the exact 48-hour seller timeout separately from repayment.

Depends on 1.1–1.2 and delivery identities in 1.4. Covers H10 H11 and D119–127.

- Separate courier payment recording from address access and delivery. Implement original receipt plus immutable linked adjustments under [ADR 0001](adr/0001-payment-corrections.md), versioned receipts, evidence, dispute review and seller reporting. Track refunds separately.
- Accept with parallel reports, duplicate submissions, mismatched amounts, self-approval prevention, active disputes requiring support, rejection, 12-hour reminder, 24-hour timeout and 48-hour undelivered escalation. Unchanged portions keep their deadlines. Reconcile each report to original plus approved adjustments. Silence cannot confirm payment or repayment.

### 1.6 Trust, complaints and reporting

Private complaints, official replies and content reports have initial coverage. Full moderation decisions, management attribution and independent appeals remain open.

Depends on 1.1–1.4 for identity and event attribution. Integrate finance reporting after 1.5. Covers H12 M06 and D51–76.

- Add eligible failure events, period-specific metrics, product averages, sorting, badges, edit timestamps, official replies, reporting, correction rights, appeal independence and private complaint queues. Expose seller performance, stock shortfalls, expiry, exceptional access and support aging.
- Accept with repeated ratings by one account, threshold crossings, changed ownership between order and handover, service-only eligibility, text-only suppression, anonymous display, reply edit/delete permissions and reviewer separation. Verify historical withdrawal via pagination.

**Gate B.** Link every D1–127 row in the audit to an accepted scenario, automated result or explicit owner-approved deviation. Require customer, operator, manager, owner, courier and administrator journeys against the same staging API. Resolve all High findings and record any residual Medium or Low risk with an owner and review date.

P1.2 verification now includes multi-session logout and a foreground dialog test. Check propagation latency on pilot networks.

P1.2 exceptional-access checks cover field selection, expiry and departure. Keep historical retention and support staffing as pilot prerequisites.

P1.3 now includes an independent-line concurrency check and rollback of multi-bread bookings. Verify real shifts and shares before launch.

P1.3 rescheduling shows the resulting cancellation deadline and checks late-status changes. Thresholds are configurable and enforcement still awaits pilot policy.

P1.1 has local outbox and reminder verification through 0025. Live push provider selection, receipts, callback deduplication and outage tests remain open.

P1.5 reports reconcile approved corrections and separate previous management. Financial evidence remains open.

D127 checks include a duplicate request, direct agreement, lower offer, explicit acceptance, referral by either participant, exact timeout, repeated sweeps and the separation between support findings and money received.

P1.5 courier corrections use a payment-only session after handover. Browser and expiry qualification remain open.

P1.4 and P1.6 verification covers the merchandise minimum, future ready stock, customer-weighted ratings and a nine-query catalog budget with preorders enabled. Performance under real load is unverified.

D100–103 initial consent tests cover approval, independent proposal limits, decline, auto-expiry and transit protection. Production replanning and operational follow-up remain open.

D100 buffer and resource switching have regression coverage. Verify cross-slot recovery, active-work reconciliation and concurrent delays before sign-off.

D65–68 buyer moderation tests cover text-only scope, non-renewal, appeal expiry, restoration and independent review. Validate reviewer staffing and retention before handling real cases.

D86–87 channel accounting tested under competing demand on PostgreSQL. Reconcile physical counts during the pilot.

D85 category policy and seller overrides tested. Validate pilot ranges and handover alternatives before acceptance.

H02 failed access refresh now has a Flutter recovery test. Repeat offline and revoked sessions on devices.

H12 older review pagination tested for timestamp ties, visibility exclusions and paused business denial.

P1.4 PostgreSQL tests cover acceptance versus cancellation both before and after the deadline, and conflicting resource demand despite spare count capacity. Verify production load separately.

D90–92 compatible production holds tested for consent, split batches, removal and expiry through migration 0035. Verify user presentation and simultaneous delays.

D90 declaration snapshots and comparison have API and widget coverage. Product photos and device testing remain open.

M05 proximity sorting has a local test. Confirm mapped discovery separately with approved services.

D79 response ranges passed boundary and existing commitment tests.

D81–85 preparation overrides and bounded window previews now exercise mixed ready and made-to-order items. Measure preview latency and contention under approved peak traffic.

## P2 — Release qualification

Synthetic 0021 upgrade passed through 0038 on both database engines. Require a successful hosted restore comparison and a timed staging recovery before closing M09.

| Gate | Required evidence |
|---|---|
| Data and recovery | Upgrade a populated PostgreSQL copy from the previous release, verify constraints, counts, stock, quota and financial totals. Rehearse restore and application rollback without losing carts. Record recovery time and data-loss tolerance |
| Performance and operations | Measure catalog and dashboard query counts, p95 latency, lock contention, expiry backlog and provider delivery under agreed peak release traffic. Reconcile inventory and capacity after the run. Exercise alerts, incident ownership and rollback |
| Android and private web | Install signed release on representative physical devices. Complete all seller categories and customer journeys with Persian RTL, large text, screen reader, dark mode, weak network, process restart, camera denial, QR, secure storage and logout. Verify courier page clearing and admin forms in actual browsers |
| Production boundaries | Validate HTTPS, trusted hosts, cookie and HSTS decisions, provider failure handling, access logs, retention, backups, dependency review and separation of local OTP and seed data. Confirm live push delivery receipts on pilot networks with approved test accounts |
| Release packet | Attach revision, locked dependencies, migration and restoration logs, test and load reports, signed APK identity and checksum, device results, updated setup/API/support runbooks and decision log. Obtain separate owner go-live approval |

Stop rollout on unexpected disclosure, lost or duplicate commitments, unexplained stock or receipt differences, missing appeal evidence, failed recovery or unavailable urgent support. Preserve evidence, restrict affected operations and reconcile outstanding work before resuming.
