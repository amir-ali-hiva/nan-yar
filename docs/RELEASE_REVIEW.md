# V1 implementation review, 31 December 2026

This re-audit maps all 24 [baseline findings](AUDIT.md) to current evidence and unresolved work. Finding IDs retain the original severity. Automated checks use synthetic data. Each test name below identifies a scenario in backend/core/test*.py or mobile/test. Source inspection alone does not establish operational readiness. All release gates remain open.

## Reproduction and scope

Implementation through migration 0038. See README for the environment. Run Django tests with RUN_DART_SMOKE set to the Dart executable on SQLite and an isolated PostgreSQL cluster. On PostgreSQL require all tests including lock contention. Run Dart analysis and Flutter tests from mobile. The Django live test starts a local HTTP server. It does not run a physical Android application.

- PostgreSQL 17 passed all 99 tests including seven concurrent scenarios and the Dart HTTP smoke test. SQLite passed 92 tests and skipped the seven lock tests.
- A disposable database was migrated from 0021 with synthetic rows through 0038. The test verifies the cart, production slot, original job association, batch, order, corrected total and non-replay of old notices. No migration drift was detected. This is separate from restoring a backup.
- Dart analysis exited successfully. All 13 Flutter tests passed, including changed ingredient declarations and nearby sorting.
- Both APK attempts stopped before compilation because the Android SDK was missing. No signed artifact, device journey, staged push receipt, real enrollment, hosted workflow or timed recovery was verified.
- The baseline had 13 High, nine Medium and two Low findings. No additional Critical finding was established by these checks. A residual check in the right column keeps that acceptance item open. An implemented control with a passing test establishes only the behavior exercised.

## High

| ID | Evidence or change | Remaining acceptance work |
| --- | --- | --- |
| H01 | active_feed_and_detail covers active work and scoped retrieval past history limits | Navigate long histories on devices under intermittent connectivity |
| H02 | pickup_consent_and_emergency, test_sessions, test_support and Flutter expiry and revocation tests | Foreground access checks are periodic. Test multiple physical devices, OS snapshots and historical deletion |
| H03 | real_admin_forms_and_protected_records and ownership_switch_is_atomic_and_history_is_private | Review least privilege with separate operators, transfer races and retention |
| H04 | delivery_transport_freshness, category_freshness, feasible_handover_choices_do_not_reserve, buffer_bounds_and_ready_preparation, backward_schedule_and_release, buffer_replan_and_compatible_resource, same_resource_with_spare_count_capacity and walk_in_against_checkout | Verify overlapping delays, cross-shift recovery, preview latency and reconciliation during real service |
| H05 | early_cancellation_and_stock_review, acceptance/cancel races, substitute and timing tests, amendment_uses_checkout_ingredients and amendment_test.dart | Qualify amendment presentation on real devices, images and recovery after delay under load |
| H06 | test_operations pool and shift cases, independent_capacity and move_cutoff_snapshot_and_rollback | Approve online shares, representative shifts and pilot policy |
| H07 | partial_and_single_compensation, unseen_report_and_appeal, late_group_boundary | Cover all extension day boundaries and obtain penalty policy. Keep automatic sanctions off |
| H08 | late_accept_and_backlog and test_notifications cover local queue, retry, reminders and simulation boundaries | Real push acknowledgments, offline devices, backlog alarms and on-call response. Real SMS is outside V1 |
| H09 | staff_assignment_and_revocation, scoped_revocation, ownership transfer and support grant tests | Approve private identity evidence handling, retention and roles. Verify recovery and concurrent changes |
| H10 | courier_link, delivery_without_code, extension_same_phone_fresh_verification_and_separate_collection | Exercise physical courier browser, expiry, replacement, emergency and QR flows |
| H11 | financial_scope_and_reconciliation, receipt_history_and_refund, refund_48_hours, counteroffer_requires_customer, support_finding_is_not_payment | Qualify private evidence, parallel collections and reconciliation with authorized support. Payments remain external |
| H12 | independent_reviews, complaint_privacy_and_single_official_reply, older_public_comments and test_moderation | Check abuse triage, reply review and escalation operations with separate reviewers |
| H13 | Signing configuration and validation script exist. Local debug and release builds stopped before compilation | Supply Android SDK, JDK, approved application identity, endpoint and signing custody. Verify artifact, install and device journeys |

## Medium and Low

| ID | Evidence or change | Remaining acceptance work |
| --- | --- | --- |
| M01 | catalog_query_budget, grouped ratings and bounded comments | Measure volume, memory and latency with representative histories |
| M02 | checkout_test.dart and guest_merge_preserves_server_quantity | Verify actual secure storage, process death, cart conflicts and ambiguous HTTP outcomes |
| M03 | response_range_changes_only_future_promises, late acceptance expiry, move preview and cancellation tests | Verify every disabled action, countdown, outcome and deadline in the app |
| M04 | Seller inputs, descriptions and capacity_test.dart | Compare all server and phone field boundaries, especially combined quotas |
| M05 | radius_quotes_and_address_snapshot, zone_requires_matching_province and location_test.dart plus nearby_test.dart | Mapped discovery and target network availability |
| M06 | product_and_experience_weights and ownership change separation | Qualify all performance denominators and management history with pilot data |
| M07 | SellerChange, review history, event, support and grant logs | Verify field coverage, retention, exports and authorized access |
| M08 | Separate production, timing, amendment, moderation, access and payment modules | Transition rules remain distributed. Exercise invalid state combinations and simplify large view and widget files |
| M09 | test_upgrade, HTTP smoke and pull request workflow | Hosted CI, verified restore and timed rollback including cart integrity |
| L01 | Jalali year, moved and late cancellation labels, RTL and currency widget tests | Historical offset handling and exhaustive localization review |
| L02 | Checkout writes original_cutoff and notice acknowledgment writes read and viewed_at | Confirm package identity and signed artifact |

## Decision coverage

Use the decision groups in the original audit with this update. D1–40 map to H06–07, D41–52 to H02–03 and H09, D53–76 to H12 and M06, D77–103 to H04–05 and M02–04, D104–118 to H02, H10 and M05, and D119–127 to H11. D127 is approved including referral by either participant and automatic referral after 48 hours of seller silence. This mapping does not certify individual acceptance of 127 decisions.

## Rollout decision

Keep demonstrations on loopback with synthetic accounts. Run the expiry worker and inspect the local notification queue. Do not enroll real users, claim verified delivery from simulation, impose pilot penalties or distribute an APK. Follow the [roadmap](RELEASE_ROADMAP.md) for staging and recovery evidence. See [progress](IMPLEMENTATION_PROGRESS.md) for exact run counts and limitations.
