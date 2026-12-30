# V1 implementation progress

Baseline [audit](AUDIT.md) and [roadmap](RELEASE_ROADMAP.md). Implementation approved with local-only SMS simulation. Public deployment remains on hold.

## Current milestone — P0

- Updated D7 and cross-cutting SMS scope, plan, API, README and acceptance gates. Added loopback and forwarding checks for the local backend and no-store API responses. Verification still requires the issued OTP.
- Remaining gates include Android builds, active work, safe retries, privacy, expiry, quality controls, P1 domain work and P2 qualification. All audit IDs remain open pending evidence.
- Risks include incomplete public verification, real push, support and retention decisions, device access and release signing. Real SMS delivery is excluded from V1.
- SQLite passed 4 targeted checks covering remote and forwarded denial, unavailable provider, local OTP, logout and courier verification.
- H01 implemented active plus paged history, detail permissions and Flutter navigation. M01 catalog prefetch and grouped ratings now meet a nine-query ceiling with 1 and 10 shops. SQLite workflow suite 14 passed. Dart analysis clean and Flutter 3 passed. Physical navigation still unverified. Question 127 remains open by owner choice.
- H02/H04/H05/H08 partial. Migrations 0008–0009 snapshot accepted pickup, backfill from current location where original unavailable, record cancellation deadlines, quality events and reconciliation. Ready-made preparation is scheduled at response deadline. After acceptance, uncertain stock stays held until seller accounting. Expiry notifies both sides and drains over 500. Quality exceptions are flagged, scheduling remains open. PostgreSQL 28 passed including live Dart and lock tests, SQLite 26 passed and 2 backend-specific skips. Flutter 3 passed and analysis clean. Rechecked reconciliation on SQLite after supporting the Flutter envelope. Ruff also reports style issues including mutable class metadata and dict constructors.
- H03 restricted stock and window admin edits, owner removal and historical address access. P6 login and admin forms now covered, 6 operations tests passed. CI now runs on pull requests and requires smoke, migrations and no skips on PostgreSQL. H13 blocked locally on both APK builds by missing Android SDK. No signed release or device evidence.
