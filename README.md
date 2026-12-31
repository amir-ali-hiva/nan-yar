# NanYar | نان‌یار

Android Flutter client and Django REST backend for subsidized bread reservations, marketplace pickup and neighborhood or straight-line radius delivery. This is a development build. See [the approved plan](docs/v1-plan.md), [business decisions](docs/decisions.md) and [API notes](docs/api.md).

## Local setup on Windows

Use Python 3.14 and Flutter 3.50.4 with Dart 3.14.4. The example uses PowerShell from the repository root. With an existing virtual environment, skip creating it.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
$env:NANYAR_ENV = "local"
.\.venv\Scripts\python.exe backend/manage.py migrate
.\.venv\Scripts\python.exe backend/manage.py seed_demo
.\.venv\Scripts\python.exe backend/manage.py runserver 127.0.0.1:8000
```

V1 targets controlled testing and demonstration with synthetic accounts. Review [progress](docs/IMPLEMENTATION_PROGRESS.md) before testing. Real SMS is outside V1. No SMS credentials are needed. OTPs are random, time-limited and single-use. A simulated code does not prove phone ownership. Do not proxy or tunnel the local server to the Internet.

Local mode enables SQLite and displays the generated SMS code in the login dialog. Keep the server on loopback. Never use local mode for real customer accounts. In a separate terminal with the same environment, run `python backend/manage.py expire` every minute using the virtual environment interpreter to expire unpaid pending requests and flag missed windows. For local notification testing run `python backend/manage.py simulate_notifications` after the expiry sweep. Inspect Delivery in the MFA console. The command records simulated push and critical SMS attempts without marking notices viewed. No network service is contacted. Re-run the demo seed when slots or fresh batches run out of time.

In another terminal, with an Android emulator or device configured and Flutter available on PATH, run the following.

```powershell
Set-Location mobile
flutter pub get
flutter run
```

Debug builds use the Android emulator host alias 10.0.2.2. For a USB device, use `adb reverse tcp:8000 tcp:8000` and `flutter run --dart-define=API_URL=http://127.0.0.1:8000/api/v1`. Production builds require an HTTPS API URL. Set the Flutter storage and pub mirrors only if appropriate for the development network. The lockfile was generated using the Tsinghua pub mirror.

## Demo

Use a separate customer number such as `09000000009`. The bakery reservation owner is `09000000001`, the independent bakery owner is `09000000002`, and the home seller is `09000000003`. Use the account tab for seller operations. The client stores session tokens in platform secure storage. Signed-in marketplace carts are saved on the server. Guest selections are temporary.

1. Choose a bakery and quantities. Reserve a window or order ready-made bread for pickup.
2. On another client, sign in as the corresponding seller. Accept the pickup order, start preparation and mark it ready. For a reservation, wait for the booked window.
3. Refresh the customer history. Enter the customer's six-digit code or scan the QR on the seller device. For subsidized reservations, record handover separately after check-in.
4. For a partial subsidized handover select the shortfall action and enter actual quantities for every item. Create shared BreadType records in the admin before listing equivalent breads across bakeries. A customer can use a compensatory reservation on the same day. If check-in was missed, run expire, then submit an absence report as the bakery. Tap the customer notice to acknowledge viewing. Appeal from the reservation. Administrators record reasons before resolving escalated cases.

   A home business owner can preview location visibility, edit the pickup address, set a separate meeting point or suspend pickup in an emergency. Publishing exact information requires confirmation. Use synthetic addresses only. To change an accepted pickup, propose the saved location from that order and respond from the buyer account. Verify that declining preserves the earlier agreement.
5. For neighborhood delivery, add a fee and transport time under seller controls. Match the customer province, city and neighborhood exactly. For radius delivery, enter the dispatch coordinates and distance bands, then save an address with both coordinates. Select a server-quoted address at checkout. Remove all bands to resume neighborhood pricing. Dispatch after marking ready. The owner or manager can create a private courier link. Open it in a separate browser on the same host, request the courier code, verify it and use the customer's handover code at delivery. An emulator URL using 10.0.2.2 needs the equivalent loopback host when testing on the PC.
6. An owner can invite a manager or operator from the team section. Sign in with the invited synthetic number and accept in the account tab. Assign an operator from an active delivery order. Refresh the second client after any membership change.
7. Sellers can record collection separately from delivery. Customers can confirm or contest receipts and submit service and product reviews after handover. Review text flagged by configured terms or basic contact detection awaits admin review.

Receipt corrections retain the initial report. Check the original and proposed amounts before approving. An active dispute requires support review. Customers may request a refund from a receipt. The owner or manager may accept it or offer less. Only the buyer can accept that offer. Either side can refer the case to support. Run `expire` to refer unanswered requests at 48 hours. Record support findings in Refund reviews in the MFA console. Report external repayment and confirm receipt separately. Sellers may also record an existing external obligation.

### Ownership change

Use synthetic accounts only. The outgoing owner requests a fresh code from the transfer dialog. If login was recent, wait for the OTP cooldown. The recipient needs an existing account. They review the roster and choose each member's role. In the private admin, record a decision and mark verified only after checking identity and documentation separately. Then use the transfer approval or rejection action. Refresh both clients. Older reviews stay labeled while current averages restart.

### Marketplace production

Set fulfillment timing, enable pre-orders and add a production interval. On a product, configure the resource name, initial duration, batch size, additional minutes and freshness. A fixed duration uses zero additional minutes. Orders using that product require an interval. Review the quote before placing the order. The seller accepts, starts and finishes each scheduled job, then marks the order ready. Reuse a resource name for products sharing the same equipment. Production intervals also define opening hours once configured. For ready goods, configure preparation per product if the shop default is unsuitable. A zero additional time keeps preparation fixed. An administrator can set home and bakery response ranges and safety buffer bounds in the booking policy. The seller editor shows the permitted ranges. The customer selects from server-checked handover times, up to five candidates per request. Previewing times does not hold stock or production capacity.

### Scheduled capacity

Set both online share bounds in the booking policy to enable managed shifts. A seller can set the booking horizon, release hour and lead time before adding shifts. Capacity is per window and the grace period must fit before closing. Existing legacy windows remain on record but are unavailable for new bookings once the maximum share is configured. Use a fresh synthetic business or non-overlapping intervals. Without configured share bounds, manual demo slots remain available.

Use the catalog sort menu to choose a saved address. Shops with published coordinates show straight-line distance when the address has coordinates. Other shops use visible neighborhood and city matches. This sorting does not change delivery quotes.

### Batch entry and substitutions

In the MFA console, set a bread type’s minimum, default and maximum freshness together in minutes or leave all three empty. These are product quality targets. Choose the type and permitted product override in the seller editor. Enter ingredients and declared allergens. Existing orders retain the declarations recorded at checkout from migration 0036 onward.

For separate inventory, enter the batch total, online share and minutes since baking. Only free stock can change channels. Changing shared inventory mode affects future batches. Record walk-in sales against the relevant batch. For a ready stock shortfall, a compatible production substitute needs a pre-order slot ending at the promised handover. The customer may remove it or explicitly accept it. Unapproved work cannot start.

Before upgrading a populated copy, check each legacy production job has exactly one matching batch-free line by order, product and quantity. Migration 0035 stops on an inconsistent match. Investigate the original order and reconcile on an isolated copy before retrying. Retain an independently tested backup.

## Private administration

In a private interactive terminal, use `python backend/manage.py createsuperuser` and then `python backend/manage.py enroll_admin USERNAME` with the same interpreter and settings. Scan the QR with an authenticator and verify the code. Do not copy enrollment output to logs. Use the next code to log in at http://127.0.0.1:8000/admin/. Approve demo seller applications only after checking them. The initial local booking defaults of 5 loaves per reservation, 10 daily, two reservations per day and one simultaneous reservation are configurable examples for testing.

## Checks

```powershell
$env:NANYAR_ENV = "local"
$env:RUN_DART_SMOKE = (Get-Command dart.exe).Source
Set-Location backend
..\.venv\Scripts\python.exe manage.py test
..\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
Set-Location ../mobile
dart analyze
flutter test --no-pub
flutter build apk --debug --no-pub
```

Use the absolute Dart SDK executable path for RUN_DART_SMOKE if only dart.bat is available. The optional smoke test starts a temporary local Django server, exercises the mobile HTTP client against a separate test database and closes it. To include row-lock concurrency tests, set PGDATABASE, PGUSER, PGPASSWORD, PGHOST and PGPORT to an isolated PostgreSQL test instance with database creation permission. PGSSLMODE defaults to verify-full. Use disable only on a disposable loopback test instance. SQLite skips the seven PostgreSQL lock tests. The Django suite also runs a synthetic 0021 upgrade in the disposable test database. Never run migration rehearsal against customer data.

The pull request and manual [verification workflow](.github/workflows/verify.yml) runs PostgreSQL tests, Dart analysis, Flutter tests and a debug APK build on an Android-capable runner. It has not been run remotely. The example database password is only for the ephemeral CI service.

## Deployment preparation

Keep NANYAR_ENV unset outside development. Set a random SECRET_KEY of at least 50 characters, comma-separated ALLOWED_HOSTS and the PostgreSQL settings above. Outside local mode OTP issuance fails closed without an operational delivery adapter. The future HTTPS adapter interface is retained. Public account onboarding is unavailable until a secure verification channel is separately approved and tested. Collect static files, run migrations, run `manage.py check --deploy`, serve config.wsgi:application behind HTTPS and schedule the expiry command. Use a separate production database role without database creation privileges. Back up PostgreSQL before updates and verify recovery on an isolated instance. Configure release signing independently before distribution.

The deployment check leaves HSTS subdomains and preloading disabled by default. Review the real domain and HTTPS coverage before opting in with HSTS_SUBDOMAINS=1 and HSTS_PRELOAD=1. Redact courier paths from HTTP access logs. Local SMS simulation must never be exposed publicly.

## Android distribution checks

Debug and release require a configured Android SDK, JDK 17 and the Flutter toolchain. Check them with `flutter doctor -v`. Keep the existing application ID until distribution ownership is confirmed. Use a protected release environment with the Android build-tools directory and Flutter on PATH. Supply NANYAR_KEYSTORE as an absolute local path outside version control and NANYAR_STORE_PASSWORD, NANYAR_KEY_ALIAS and NANYAR_KEY_PASSWORD via the release secret store. Never paste passwords into source or commit signing material.

Run `./scripts/build-release.ps1 -ApiUrl $ApprovedHttpsEndpoint` on Windows with the approved endpoint ending in /api/v1. The script checks required inputs, builds, verifies the APK signature and prints the certificate and artifact hash. Compare the signer fingerprint to the approved one before installation. Direct Gradle builds without signing environment variables are unsuitable for distribution. This configuration is unverified until the SDK and signing credentials are available.

## Release gaps

The [re-audit](docs/RELEASE_REVIEW.md) lists evidence and remaining checks for every baseline finding. Pending work includes product photos, mapped discovery, cross-shift delay recovery, private identity and dispute evidence, retention, approved penalty tiers, real push delivery, Android qualification and recovery rehearsals. Use synthetic accounts only. Public deployment and a real pilot have not been approved.
