# NanYar V1 implementation plan

The project brief and [126 confirmed decisions](decisions.md) define the scope. The owner approved starting implementation. The planning defaults below remain distinct from individually confirmed decisions. See the [implementation status](../README.md) for what works today.

## Open decisions with proposed defaults

| Area | Recommendation | Why it matters |
| --- | --- | --- |
| Refund authority, unanswered question 127 | Let the seller accept or offer a partial amount. Require customer agreement to a counteroffer. Let either side escalate disagreement to support. Escalate after 48 hours without a seller response. Track a support decision separately from actual repayment. | NanYar cannot move funds in V1. A recorded obligation must never imply that the customer received money. |
| Pilot footprint and cost | Start in one city with a small group covering all three seller categories. Keep city, geography and seller eligibility configurable. Confirm participating sellers, support coverage, peak demand and a monthly operating budget before committing to providers. | Capacity releases and push traffic determine peak load and variable cost. |
| Subsidized reservations | Configure quotas, maximum online share and penalty tiers per pilot policy before activation. Run the proposed limits against real shift schedules. Avoid imposing illustrative figures as nationwide rules. | A short shift may leave no valid windows once lead time and grace periods are applied. |
| Production and delivery | Validate freshness, preparation durations, coverage, fees and opening hours with each seller. Reject impossible configurations and show the constraint to the seller. | A delivery route may consume the entire freshness allowance. |
| Customer privacy and support | Define retention periods by record type, a process for deleting or de-identifying expired records, who can resolve disputes and a fallback for urgent cases outside staffed hours. Review local obligations before collecting live documents. | Historical receipts, audit trails and short-lived address access require different retention policies. |
| Local services | Use local OTP simulation without credentials. Test push, maps and hosting from the pilot area on Android devices with and without Google services. Compare delivery success, cost, failure handling and data location before selecting vendors. | Notifications affect appeal deadlines. A provider accepting a request does not establish delivery. |

## Proposed architecture

Use one Flutter application for customers and seller staff, organized by feature with separate presentation, domain and data layers. Use a Django modular monolith with Django REST Framework, PostgreSQL and PostGIS. Build the private administration workflows and temporary courier page with server-rendered views. This keeps deployments and transactional boundaries manageable for a small team. Keep provider adapters separate from business rules, including future payments, promotions, commissions and courier integration.

Start with PostgreSQL-backed durable tasks and an outbox for notifications, expiries and reminders. Run workers separately from the API. Scale workers and stateless API instances independently. Use private object storage for evidence and separate public product images. Keep development simulators and sample accounts out of production.

### Data and API boundaries

| Domain | Main records and relationships | REST resources under /api/v1 |
| --- | --- | --- |
| Identity and sellers | Account, address, business, management period, membership, invitation, verification, access grant | auth, profiles, businesses, memberships |
| Reservations | Shift, window, capacity pool, allocation, reservation, items, check-in, handover, quota entries, appeals, credits | availability, reservations, appeals, credits |
| Marketplace | Product, cart per customer and seller, order, item price snapshots, batch, stock hold, resource booking, amendment | products, carts, orders, amendments |
| Delivery | Delivery zone, fulfillment window, assigned courier, expiring grant, receipt confirmation | delivery-quotes, deliveries, handovers |
| Finance | Collection, immutable adjustments, versioned receipts, disputes, external refunds | collections, receipts, disputes, refunds |
| Trust and operations | Reviews, replies, moderation cases, notification attempts, configuration versions, audit events | reviews, reports, notifications, settings |

Use explicit transition endpoints such as POST /api/v1/orders/{id}/accept. Enforce actor permissions and expected state on the server. Use idempotency keys, transactions and database constraints for scarce capacity, stock and financial changes. Enforce non-overlap for production resource bookings. Store timestamps in UTC and evaluate local business days in Iran time. Represent V1 prices in integer toman and require explicit conversion at future payment boundaries.

## Delivery sequence after approval

1. Define state transitions, permissions, schema migrations and API contracts. Establish environments, secret handling, backups, audit logging, Persian RTL components and automated checks.
2. Deliver authentication, seller onboarding, role switching, administrator workflows, discovery and notification delivery. Test revocation and address visibility.
3. Deliver reservations, atomic capacity changes, shift exceptions, arrival, shortfalls, cancellations, appeals and credits. Test simultaneous requests for the last available capacity.
4. Deliver carts, inventory, production scheduling, pre-orders, substitutions and customer-approved changes. Test overselling, conflicting batches, retries and expiry races.
5. Deliver pickup, private courier access, handover, payment records, corrections and external refund tracking. Test disputed delivery, access expiry and financial reconciliation.
6. Complete reviews, moderation, complaints, reporting, settings and operational dashboards. Verify all roles on real Android devices, including large text, dark mode and interrupted connectivity.
7. Rehearse deployment, rollback and backup restoration. Run peak-release load tests and full customer, seller, courier and admin journeys. Deliver source, migrations, tests, demo fixtures, setup and deployment documentation, and an APK if the build environment supports it.

## Approval boundary

Development is authorized. Deployment readiness requires verified local service access, a tested incident and support process, agreed pilot limits and a measured capacity target. Vendor purchases and live rollout are outside this approval.
