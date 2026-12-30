# NanYar V1 decisions

## Confirmed in the project brief

- Deliver a production-oriented Android V1 in Flutter and Dart. Preserve future iOS compatibility.
- Support customers, sellers and administrators with role-based access, category-specific seller dashboards and a secure administration panel.
- Customers sign in with a mobile number. Support profiles, addresses, nearby discovery, ratings and reviews.
- Subsidized bakeries manage schedules, capacity and availability. Customers can reserve, reschedule and cancel, receive a unique code and reminders, and pay at pickup. Prevent overbooking.
- Independent bakeries and homemade sellers manage products, inventory and fulfillment. Customers can browse, use a cart, track orders and pay on receipt. Sellers can accept or reject orders and offer pickup or local delivery.
- Provide Persian RTL layouts, Jalali dates, toman prices, accessible navigation and light and dark themes.
- Use a modular architecture, a REST API, persistent storage, migrations, secure configuration, validation, audit logs and automated tests.
- Exclude online payments, NanYar stores, bakery chains, a public website, an iOS release and advertising from V1.
- Deliver source, setup and deployment instructions, demonstration data, test accounts and critical journey tests. Include an APK when the build environment permits.

## Approved SMS amendment for V1

This amendment supersedes every real SMS requirement below, including decisions 7, 8, 12, 41, 89, 101, 114, 118 and 124. Use local simulated delivery for controlled demonstrations, development and tests. Preserve OTP verification, attempt limits and expiry for customers, staff and couriers. No gateway credentials or live SMS acceptance test are required. Simulation never establishes phone ownership or confirmed delivery. In V1 only an actual in-app view starts a delivery-dependent clock. Keep existing escalation deadlines when no evidence arrives. Preserve the future gateway interface. Never expose simulated codes publicly. Push and in-app requirements remain in effect.

## Confirmed during the interview

1. A subsidized bread reservation commits baking capacity for the selected quantity and bread type within a pickup window. The bakery may bake on arrival if it can fulfill the commitment within that window. The bakery retains capacity for walk-in customers. The illustrative 30/70 split is not a requirement.

2. Administrators set the permitted range for the online share of baking capacity. Each subsidized bakery can set its share within that range by day and time interval. No numeric limit has been agreed.

3. Administrators can configure customer limits for subsidized bread reservations across bakeries. Limit loaves per reservation, loaves per day, reservations per day and simultaneous active reservations. Quantity limits can vary by bread type. Numeric defaults remain open. See decisions 12, 16 and 18 for cancellation rules.

4. Apply an administrator-configurable, escalating penalty policy for repeated customer no-shows on subsidized bread reservations. The proposed 30-day lookback and penalty schedule remain illustrative.

5. A subsidized bakery can check in a customer by scanning a QR code or entering a one-time numeric code. Either method confirms arrival for the same reservation. Check-in is separate from bread handover.

6. After the pickup window and grace period expire, a reservation without check-in awaits resolution. A missing check-in alone cannot trigger a penalty. The bakery must report a no-show and the customer must have an opportunity to dispute it. An undisputed report counts as a no-show once the appeal period expires. A timely dispute suspends any penalty from that report until an administrator resolves it.

7. V1 includes in-app notification history and push notifications. Use simulated SMS locally for login codes and critical events such as bakery cancellations, no-show reports and penalties. Use in-app and push notifications for reservation confirmations, reminders, new seller orders and order updates, as well as critical events other than login codes. Development may use clearly identified simulators. Verify push before public deployment.

8. The 24-hour appeal period begins at the earlier of confirmed SMS delivery and the customer viewing the no-show notice in the app. If neither event occurs within 48 hours of the report, refer the case to an administrator without an automatic penalty. Administrators can configure both durations.

9. A platform-wide, administrator-configurable grace period defaults to 10 minutes after the pickup window ends. The bakery must honor the reservation during that period. After it expires without arrival, the bakery may release the reserved share to walk-in customers and report a no-show under decisions 6 and 8.

10. Each subsidized bakery selects its pickup window duration from administrator-approved options. The initial choices are 15, 30, 45 and 60 minutes, with a default of 30 minutes.

11. Offer a pickup window only if the entire window and its grace period fit within the same working shift. The grace period may end exactly at shift closing. Apply this rule to every shift, including those followed by a midday break.

12. Ordinary working-hour changes apply to new bookings and preserve existing confirmed reservations. Show the bakery how many reservations the change affects. An emergency closure requires a recorded reason and cancels affected upcoming reservations. Notify customers by SMS and in-app and push notifications, restore their booking quotas and apply no customer penalties. Retain the closure history for administrator review.

13. Record the actual number of loaves handed over. For a partial handover caused by the bakery, record the reason, charge the customer in person only for loaves received, restore the undelivered quantity to the customer's daily loaf allowance and impose no customer penalty. Allow the customer to dispute the record and include the shortfall in bakery performance reports. If the bakery delivers nothing, record a bakery cancellation and restore the customer's quotas.

14. A partial handover caused by the bakery counts toward the daily reservation limit. Grant one compensatory reservation for up to the missing quantity of the same bread type, valid through the end of that day at any subsidized bakery offering it. Only the daily reservation count is waived. The daily loaf allowance, concurrent reservation limit, bakery capacity and normal queue priority still apply.

15. Each original reservation grants one compensation entitlement. If the bakery partially fulfills the compensatory reservation, record the actual quantity, restore the undelivered loaf allowance, allow a complaint and include the shortfall in the second bakery's performance report. No further compensatory reservation is issued after any handover. See decision 31 for bakery cancellations before handover.

16. Customers may cancel without penalty at least 30 minutes before the pickup window starts and recover both daily quotas. Later cancellations while the reservation is still valid and before check-in count as late cancellations. Customers cannot cancel after check-in.

17. For penalty calculations, each complete group of three eligible late cancellations in a rolling 30-day window counts as one no-show. Administrators can configure both the threshold and the window. Keep late cancellations distinct from actual no-shows in operational reports.

18. A late cancellation restores the full reserved quantity to the customer's daily loaf allowance and releases the active reservation slot. The cancelled reservation still counts toward the daily reservation limit.

19. Customers may reschedule a reservation at most twice. Each change must occur at least 30 minutes before the currently booked pickup window starts. The limit follows the original reservation across changes.

20. Customers may move a regular reservation to another bookable date at the same bakery, subject to the existing rescheduling limits. Check destination capacity and both daily quotas. On success, release the original date's capacity and quotas and consume them on the destination date. If the move fails, preserve the original reservation and quotas. Compensatory reservations cannot move to another day.

21. Each subsidized bakery selects a booking horizon within administrator-configurable limits. Initially, the minimum is today only, the default is today and tomorrow, and the maximum is three calendar days including today. The horizon applies to new reservations and rescheduling destinations.

22. Each subsidized bakery offering advance bookings selects a daily release time within administrator-configurable bounds. The default is 08:00 and the initial range is 06:00–10:00, all in Iran local time. At that time, publish all eligible pickup windows for the newest date in the booking horizon.

23. For bakeries accepting same-day bookings only, automatically release the day's pickup windows 30 minutes before the first working shift starts, even outside the standard release range. Administrators may adjust this lead time.

24. Introduce an administrator-configurable five-minute free cancellation period after booking, capped at the start of the pickup window. A free cancellation restores both daily quotas. Decision 25 supersedes the original restriction to last-minute reservations.

25. For every reservation, the free cancellation deadline is the later of 30 minutes before the pickup window starts and five minutes after booking, capped at the start of the pickup window. This extends decision 16 so that booking earlier cannot leave a customer with less time to correct a mistake.

26. Rescheduling never restarts the five-minute cancellation period. Recalculate the deadline in decision 25 using the original booking timestamp and the new pickup window. Before confirming the change, show the resulting deadline and warn the customer if cancellation would already count as late.

27. Each subsidized bakery sets its minimum booking lead time within administrator-configurable bounds. The initial range is 5–20 minutes and the default is 10 minutes. New reservations, compensatory reservations and rescheduling destinations must meet this minimum. Booking exactly at the cutoff is permitted. The separate 30-minute deadline for changing the original reservation still applies.

28. Each subsidized bakery can choose shared or independent baking capacity. Bread types using shared equipment draw from one capacity pool per pickup window according to their respective consumption factors. Independent production lines have separate capacity pools. The example factors are illustrative, not defaults.

29. A reservation may include multiple bread types from one bakery in one pickup window. It consumes one daily reservation slot and has one check-in code and one QR code. Check and reserve capacity for all items together. If any item is unavailable, obtain customer approval for a revised selection before booking. Record quantities delivered and missing separately for each bread type.

30. A customer may use the single compensatory reservation for all or part of a multi-item shortfall. Each quantity is capped at the recorded shortfall for that bread type. Substitutions are not allowed. Before confirmation, warn that confirming forfeits any unselected balance of the compensation entitlement.

31. Whenever a bakery cancels a compensatory reservation before handing over any bread, restore the same entitlement for the selected items and quantities only. The customer may rebook at another eligible bakery through the end of the original day. Previously forfeited items remain excluded. The cancellation does not extend the expiry or grant an additional entitlement.

32. When a customer cancels a compensatory reservation within the free cancellation period, restore the entitlement for the selected items only, with the original same-day expiry. A late cancellation or confirmed no-show forfeits the entitlement. Apply the same late cancellation and no-show penalty rules as for regular reservations.

33. If check-in is missing when the grace period expires, release the active reservation slot and restore the undelivered loaf allowance. Keep the original day's reservation count unchanged while the case is pending. Apply no penalty from the disputed report and do not reduce future daily quotas during review. If the appeal succeeds on the original pickup day, restore the daily reservation slot if one was consumed.

34. If a no-show appeal for an ordinary reservation succeeds after the original pickup day, exclude the erroneous no-show from penalty calculations and grant one non-transferable appeal credit valid for seven days from approval. Administrators may configure the validity period. The credit permits one extra reservation at any subsidized bakery, waiving only the daily reservation count. Daily loaf limits, concurrent reservation limits and bakery capacity still apply.

35. Use the pickup day's ordinary reservation quota first. Once exhausted, offer the earliest-expiring eligible appeal credit, display its expiry and require explicit customer confirmation. Consume the credit only when the reservation succeeds. A failed booking leaves the credit intact.

36. Appeal credit eligibility depends on the scheduled pickup date. The pickup date must fall within the credit's validity period, including its final day. A reservation using an appeal credit cannot be moved beyond that period.

37. Restore a used appeal credit if the customer cancels on time or the bakery cancels. Keep the original expiry unless the bakery cancels on the credit's final valid day, in which case extend the expiry by 24 hours. Late customer cancellation, a confirmed no-show and full or partial handover do not restore the credit. Bakery-caused partial handover remains eligible for compensation under decision 14.

38. Every successful no-show appeal removes the erroneous no-show from penalty calculations. For appeals upheld after the original pickup day, match the remedy to the original reservation. Apply decision 34 to ordinary bookings. For an appeal-credit booking, restore the same credit without shortening its remaining validity. For a compensatory booking, restore the same entitlement as an exception to decision 14. Neither restoration creates a new credit. Decision 39 defines the restoration deadline.

39. Replace the 24-hour restoration periods in decisions 37 and 38 with validity through the end of the calendar day following the qualifying cancellation or appeal approval, in Iran local time. Preserve any later existing expiry. This rule does not change the 24-hour appeal filing period in decision 8.

40. A new appeal credit is usable immediately and remains valid through the end of the seventh calendar day after issuance in Iran local time. The issuance day is day zero. For example, a credit issued at 22:00 on Saturday covers pickup dates through the following Saturday. Apply the same counting rule if administrators change the duration under decision 34.

41. Guests can browse bakeries and products. Customers must verify a mobile number by SMS to place marketplace orders or reserve subsidized bread. V1 enforces quotas and penalties per verified account. One person with multiple mobile numbers may hold multiple accounts. Sellers require additional identity checks and administrator approval. Administrators must use multi-factor authentication. Allow future mobile ownership and national ID matching without requiring that check for V1 customers.

42. Customers and sellers share one account and verified mobile number. Ordinary users start as customers and can switch to seller mode without signing in again after administrator approval. Seller access can be suspended independently of customer access. Administrators use separate accounts and sessions in the dedicated administration panel, with multi-factor authentication and audited actions.

43. V1 supports three predefined roles per seller business. The owner invites staff by mobile number and assigns a role. Staff accept using their own accounts. Access is scoped to the inviting business and the owner can revoke it immediately. Record the individual responsible for each action.

| Business permission | Owner | Store Manager | Operator |
| --- | --- | --- | --- |
| View reservations and orders | Yes | Yes | Yes |
| Record check-in and handover | Yes | Yes | Yes |
| Update order status | Yes | Yes | Yes |
| Report no-shows | Yes | Yes | Yes |
| Manage inventory and capacity | Yes | Yes | No |
| Manage products and prices | Yes | Yes | No |
| Change working hours | Yes | Yes | No |
| View financial reports | Yes | Yes | No |
| Manage staff | Yes | No | No |
| Change ownership information | Yes | No | No |
| View and report customer reviews | Yes | Yes | Yes |
| Post a public seller reply | Yes | Yes | No |
| Edit own seller reply from the current management period | Yes | Yes | No |
| Edit another staff member's reply from the current management period | Yes | No | No |
| Delete own seller reply from the current management period | Yes | Yes | No |
| Delete another staff member's reply from the current management period | Yes | No | No |

44. Administrators can configure how many businesses an account may own or work for. By default, an account can own one business and work for up to three others, with one role per business. Each business requires separate administrator approval. Users can switch businesses without signing out. Clearly identify the active business in the dashboard and isolate each business's data and permissions.

45. While a business membership is active, its owner, store managers and operators may browse that business's products, prices and availability but may not place orders, book reservations, rate or review it as customers. Apply this restriction independently to each business where the account has an active membership.

46. Activate an accepted business membership immediately, preserving the member's existing customer orders and reservations. The member cannot manage their own transactions in a seller role. Another authorized person must handle check-in, handover and other seller actions. Apply decision 45 from activation onward and retain valid reviews submitted before membership.

47. The owner, the staff member or a platform administrator may end a staff membership. Immediately revoke access to that business across all active sessions, preserving personal access, other memberships and activity history. Notify the owner and former staff member. Rejoining requires a new invitation and acceptance. An owner must transfer ownership or complete business closure before leaving.

48. The current owner initiates an ownership transfer and reauthenticates. The incoming owner must accept, pass identity and documentation checks and meet the ownership limit. A platform administrator approves or rejects the request. The current owner remains in control until approval. On approval, switch ownership and revoke the former owner's business access together, maintaining exactly one active owner. Preserve the business identity, orders, reservations and operational history. Record the transfer in the audit log.

49. Before an ownership transfer is finalized, the incoming owner reviews the staff roster and roles without gaining access to sensitive operational data. For each employee, the incoming owner chooses to retain the role, change it or end the membership. Apply these choices only when the transfer takes effect. Immediately revoke access for unapproved staff, cancel pending invitations from the former owner, notify staff of the transfer and their membership status, and preserve activity history.

50. After transfer, the new owner has full access to current products, prices, inventory and settings, plus the operational details needed to fulfill active orders and reservations. Historical sales and performance are available only in aggregate. Prior ratings and reviews remain visible. Restrict past customer personal data to what active commitments require. Exclude historical transaction-level financial details and the former owner's identity documents. Reserve sensitive audit logs for platform administrators. Preserve historical records for dispute resolution and administrative reporting.

51. Calculate public averages using only ratings attributed to the current management period. Preserve earlier reviews, label them as belonging to previous management and show the management change history. Identify new management after a transfer. Decision 55 defines the display threshold for each metric.

52. For both subsidized reservations and marketplace orders with an actual handover, attribute the rating and review to the management period in effect when the customer received the bread. Booking, order acceptance and review submission dates do not determine attribution.

53. Separate product quality ratings from seller service ratings for reservations and marketplace orders. Customers can also file private complaints for administrator review.

| Outcome | Product quality | Seller service |
| --- | --- | --- |
| Full or partial handover | Yes | Yes |
| Seller cancellation after acceptance | No | Yes |
| Seller stock shortfall cancellation | No | Yes |
| Non-delivery with confirmed seller fault | No | Yes |
| Customer cancellation or no-show | No | No |
| Initial rejection by seller | No | No |

54. Attribute a service rating to the management period responsible when the relevant event occurred. Use actual handover for full or partial fulfillment, the cancellation time for seller cancellations, the delivery deadline for undelivered orders and the end of the arrival grace period for unfulfilled reservations. Complaint and adjudication dates do not determine attribution. In disputed cases, an administrator may correct the attribution with a recorded reason and an audit entry.

55. On home cards, search results and business profiles, show product quality and seller service separately, each with its own rating count and no combined score. Display each average out of five only when that metric reaches the administrator-configurable minimum of five distinct customer accounts by default. Otherwise mark that metric as having insufficient ratings. Allow sorting by either metric independently.

56. Customers may rate each eligible experience. For each business, management period and metric, first average each customer account's ratings, then average those account-level means with equal weight. Count each account only once toward that metric's display threshold, regardless of how often it rated the business.

57. Customers may rate any subset of the products or subsidized bread types they received. Each rated item contributes equally to the quality score for that order or reservation, regardless of quantity. If no item is rated, omit that experience from quality calculations. Apply decision 56 to these experience scores to calculate seller quality. Each product also has its own quality average on its detail page. Allow at most one service rating per eligible order or reservation.

58. Customers may submit ratings and public reviews through the end of the seventh calendar day following the qualifying event, in Iran local time. Administrators may configure the duration. The period starts at full or partial handover, seller cancellation after acceptance, or administrator confirmation of seller fault for non-delivery. A delayed confirmation opens the review period without changing attribution under decision 54. Private complaint deadlines are separate.

59. Customers may edit each review or rating up to twice within its original submission period. Administrators may configure the edit limit. An edit does not extend the deadline. Show an edited label and the latest edit time, retain existing seller replies and preserve revision history for administrators. Only the latest valid rating contributes to averages.

60. Customers may withdraw their own review and rating at any time. Remove the withdrawn content and its seller replies from public view, recalculate affected averages and distinct-account counts, and prevent resubmission of the withdrawn evaluation. Sellers cannot directly delete customer reviews. Restrict access to deletion records for dispute resolution. The retention period remains open.

61. Customers may withdraw an individual product or bread-type evaluation, the service evaluation, or all submitted evaluations for an order or reservation together. Only withdrawn evaluations are barred from resubmission. Other evaluations remain valid, and previously unrated items remain eligible within the original submission period. Recalculate the experience quality score from remaining rated items under decision 57.

62. Each product or bread-type rating and the seller service rating may have its own optional review text of up to 500 characters. Text requires a star rating. Each review can be edited, withdrawn, reported and answered independently. Show quality reviews on the relevant product page and service reviews on the seller profile.

63. Screen customer reviews, seller replies and edits using administrator-configurable rules. Publish unflagged text immediately, including respectful criticism. Hold suspected abuse, personal information, advertising, links or spam for administrator review. Show customers their review status and allow users to report published content. Sellers cannot veto publication. A low rating alone must not trigger moderation. Count valid ratings independently of text review.

64. Keep reported reviews visible pending administrator review unless there are indications of high-risk content such as exposed personal information, threats or severe abuse. Temporarily hide such text and prioritize review. Multiple independent reports raise priority but report volume alone cannot remove a review. Allow one report per account per review, require a reason, keep reporter identities confidential from authors and sellers, and track repeated misuse. Hiding text alone does not invalidate its rating.

65. Remove offending text but retain an otherwise valid rating for insults, personal data disclosure or advertising. For confirmed fake reviews, sham transactions, collusion, rating manipulation or conflicts of interest, remove both the text and the rating from public display and calculations. Require an administrator to select a reason, audit the action, notify the author of the reason and allow an appeal. Authors may correct text-only violations within the permitted editing period. Keep confidential investigation details from sellers.

66. For a text-only rejection, allow one additional correction separate from the two ordinary edits. The deadline is the later of the original deadline and the end of the second calendar day after rejection notification, in Iran local time. Administrators may configure the correction period. This extra opportunity permits text changes only and requires renewed screening. Rejection of the correction does not renew the opportunity. Fraudulent evaluations are ineligible.

67. Allow one ordinary appeal per moderation decision within seven calendar days of notification. Prefer a reviewer other than the original decision-maker. A senior administrator may handle the appeal when staffing is limited. Audit all steps, record the final reason and notify the author. If upheld, restore valid content and ratings and recalculate affected averages.

68. Only a senior administrator may review their own moderation decision, and only when no qualified independent reviewer is available. Require a recorded justification for the exception, retain both the initial decision and the review outcome in the audit history, and list self-reviews in a separate administrative report. Ordinary administrators may never review their own decisions.

69. Only owners and store managers may post public replies on behalf of a business. Display the business name and a seller reply label publicly. Record the individual author internally. The permission table in decision 43 includes review and reply permissions.

70. Each written customer review may have at most one official seller reply. Replies are editable, subject to content moderation and reportable by users. Notify the review author when a reply is published. Do not allow public reply threads. Direct further disputes to the private complaints process.

71. Within the current management period, a seller reply may be edited by its original author while they retain reply permissions or by the owner, including after the author leaves. A new owner cannot edit replies from a previous management period. Record the editor and revision history and screen each edited reply again.

72. Sellers may submit their first official reply through the end of the 14th calendar day after the review is first published, in Iran local time. Administrators may configure this period. Notify the seller on publication. Pre-publication moderation does not consume the reply period, and customer edits do not restart it.

73. A seller reply may be edited at most twice through the end of the third calendar day after its first publication, in Iran local time. Administrators may configure both limits. Edits do not extend the deadline. Show an edited label and retain the revision history for administrators.

74. The owner or the original author with current reply permissions may delete a reply from the current management period at any time. Warn before deletion that no replacement reply will be allowed for that review. Record the deletion and actor in the audit history. Preserve the customer review and rating.

75. Public reviews default to anonymous attribution. Customers may opt to display their first name per review. Never display a surname, phone number or address as reviewer details. The seller's review interface must not identify an anonymous author. Authorized administrators may identify the account for investigations. Show a verification label appropriate to the underlying marketplace order or subsidized reservation.

76. Show a public review badge based on the verified outcome. Use “Verified purchase” for a fully delivered marketplace order, “Verified bread collection” for a fully fulfilled subsidized reservation, “Partial handover” for partial fulfillment, “Cancelled by seller” for cancellation after acceptance and “Confirmed non-delivery” for administrator-confirmed seller failure. Exclude order numbers, reservation codes, exact arrival times and customer identity from badges.

77. Customers may keep one active cart per marketplace seller and view all carts together, grouped by seller. Each cart has its own quantities, subtotal, delivery fee, applicable minimum order value, fulfillment method and timing. Customers check out each cart separately. Each resulting order has independent seller acceptance and payment status.

78. Adding products to a cart does not reserve stock. At final order submission, atomically recheck and reserve all requested quantities or leave stock unchanged if any item is short. The order awaits seller acceptance. Acceptance commits the reserved stock to the order. Rejection, cancellation or expiry while awaiting acceptance releases the hold.

79. During operating hours, each marketplace seller selects an order response period within administrator-configurable limits. Independent bakeries may choose 5–20 minutes (default 10). Homemade sellers may choose 10–30 minutes (default 20). Show the maximum wait before submission. If the seller does not respond by the deadline, expire the order automatically, release stock, notify both parties and record the expiry in seller performance metrics. Prevent late acceptance and allow the customer to reorder without penalty.

80. V1 supports optional pre-orders. Sellers configure eligible future dates, fulfillment windows and stock or production capacity by date. Customers select a date and window. At submission, reserve against the selected date's availability. For out-of-hours submissions, start the seller's response period at the next opening and show the expected response time before checkout. When pre-orders are disabled, customers can browse and add items to carts while the seller is closed, but cannot submit orders until reopening.

81. Each marketplace seller sets a default preparation time and can override it per product. Calculate the earliest pickup from the seller response deadline plus preparation time. For items that can be prepared concurrently, use the longest required preparation time. Add transport time for delivery.

82. Marketplace sellers choose fixed or batch-based preparation time per product. Fixed time is independent of quantity. For batch-based preparation, sellers specify units per batch, first-batch time and additional time per subsequent batch. Divide ordered quantity by batch size and round up. Total preparation time equals first-batch time plus the additional time multiplied by the number of batches after the first.

83. Marketplace sellers can assign products to shared or independent production resources. Automatically schedule non-overlapping work on each shared resource across products and orders. Independent resources may run concurrently. Reserve production time alongside stock at final submission and release both on rejection or expiry. Support a single default resource for simple operations. Ready-made products need no oven assignment.

84. Schedule pre-order production backward from the promised pickup or delivery time. Subtract transport time when applicable and a safety buffer of 15 minutes by default. Sellers can adjust the buffer within administrator-defined bounds. Choose the latest feasible production slot that respects working hours, resource capacity and existing commitments. Offer alternative fulfillment windows if no suitable slot is available.

85. Administrators define default freshness limits by bread category. Sellers may override the limit for each product within permitted bounds. Check every batch, including the earliest, against the scheduled customer handover time, including transport. Offer another fulfillment window if any batch would exceed its limit. The example durations remain pilot hypotheses. These limits express product quality expectations, not food safety expiry dates.

86. Track ready-made bread by production batch. Sellers record the quantity and baking completion time for each batch and can record walk-in sales. Allocate eligible stock in order of earliest freshness cutoff, checking freshness at scheduled handover. Exclude stock past its freshness limit from online sale and retain its history for reporting. Keep batch entry quick and simple.

87. Marketplace sellers may choose shared or separate inventory for online and walk-in sales. Separate inventory is the default. Sellers allocate an online quantity for each production batch, up to the entire batch, and may transfer uncommitted stock between channels. Stock held for pending orders or committed to accepted orders cannot be transferred to walk-in sales.

88. If stock falls short after acceptance, the seller may propose reduced quantities and must record the reason. Show the customer the revised quantities, charges and total. Apply changes only with explicit customer approval. Do not increase unit prices or require extra purchases to meet the original minimum order value. If the customer declines, cancel the order without a customer penalty. Record the shortfall in seller performance reports.

89. The administrator-configurable response period for a stock-shortfall proposal defaults to 15 minutes from submission. Cap it at the latest time that still permits on-time fulfillment within freshness limits. Notify the customer in-app, by push and by SMS, display the countdown and schedule a reminder five minutes before expiry when time permits. Hold the remaining usable stock pending a decision. If the customer does not respond, automatically cancel without customer penalty, release only saleable stock, record the seller-side shortfall and prevent unilateral reactivation by the seller.

90. A marketplace seller may propose an equal-priced or cheaper substitute from its own catalog without increasing the order total. Show the substitute's name, image, ingredients, quantity and price, highlighting differences in ingredients and declared allergens. Require explicit customer consent. Reserve substitute stock and any required production capacity before sending the proposal. Apply the response deadline in decision 89 and release substitute holds on rejection or expiry.

91. A seller may submit at most one amendment proposal per accepted order, before dispatch or in-person handover. It may combine quantity reductions, removal of unavailable items and multiple substitutions without increasing the order total. If the seller cannot fulfill the amended order after customer approval, the seller must cancel and record the reason.

92. Customers may remove unwanted substitutes and accept all remaining changes together. They cannot add products outside the proposal. Recalculate and display the final total before confirmation without increasing the delivery fee or reapplying the minimum order value. Release stock and production capacity for removed substitutes. If no items remain, cancel without a customer penalty.

93. Record a distinct seller stock shortfall cancellation when the customer rejects an amendment, the response deadline expires or removing substitutes leaves no items. Attribute the cancellation to the seller in performance and stock shortfall reports. Exclude it from the customer's cancellation rate and penalties. Allow a service rating and a private complaint, but no product quality rating.

94. Customers may cancel freely while an order awaits seller acceptance. Immediately release stock and production capacity, notify the seller and retain the cancellation in the order history without a customer penalty or adverse cancellation-rate impact. A cancelled order cannot be accepted. If acceptance and cancellation race, only the first committed transition succeeds. Return the updated order state to the other party.

95. After acceptance, customers may cancel freely until the scheduled start of the first preparation step across all items. Show this deadline before checkout. Early status changes or seller rescheduling cannot shorten the promised period. After the deadline, cancellation during preparation or while ready for handover requires seller consent. After dispatch, cancellation requires support intervention. Delivered orders permit complaints only.

96. After the free cancellation deadline, sellers have 10 minutes by default to respond to a cancellation request. Administrators may configure this period. A pending request does not pause preparation but must be resolved before dispatch or handover. On timeout, automatically deny the request, keep the order active and record the missed response in seller performance reports. Explain these terms when the customer requests cancellation and allow a complaint.

97. When a seller approves cancellation, automatically release unused stock and unconsumed production capacity for work that has not started. Do not release capacity already consumed. Keep work in progress unavailable until the seller accounts for it. Sellers record saleable quantities and waste separately. Return finished products to online stock only after seller confirmation and a freshness check using the original baking completion time. Cancellation never resets freshness. Retain a traceable history of all stock adjustments.

98. Sellers manually confirm actual preparation starts with a single action. Track scheduled and actual starts separately for each production stage. Automate reminders, flag unconfirmed starts for follow-up and notify customers of likely fulfillment delays. Administrators may configure reminder timing. Missing confirmation does not establish that production has not started. Early production does not shorten the free cancellation period in decision 95.

99. If production status is uncertain when an order is cancelled, complete the cancellation immediately and hold only the affected stock for reconciliation. Notify the seller to record unused, finished and wasted quantities. Send a reminder after 30 minutes if unresolved and list outstanding cases in the seller's end-of-shift report. Never return unresolved quantities to sale automatically.

100. Automatically recalculate affected production schedules after a delay. Use available buffers to preserve promised windows, suggest compatible alternative resources to the seller, prioritize accepted orders and exclude infeasible slots from new bookings. Require explicit customer consent before changing a promised pickup or delivery window. If the customer declines, cancel without customer penalty. Retain the original and revised commitments and record delays in seller performance reports. A timing proposal is independent of the single item amendment allowed under decision 91.

101. Before dispatch, give the customer 15 minutes by default to respond to a proposed fulfillment delay. Administrators may adjust this period. Notify the customer by SMS, push and in-app notification and temporarily hold the proposed slot. Silence is not consent. On expiry, cancel automatically without customer penalty, release the proposed slot and reconcile stock and production resources under decisions 97 and 99. Attribute the cancellation to the seller and allow a service rating and private complaint.

102. Administrators may configure the maximum number of seller proposals to change a promised fulfillment window, defaulting to one per order. Count each submitted proposal. Internal schedule changes that preserve the promise do not count. Keep this limit independent of item amendments. If the limit is exhausted and the seller cannot meet the commitment before dispatch, cancel with seller responsibility. Retain all delays in seller performance reports.

103. After dispatch, notify the customer of a delay and the revised estimated arrival time without changing the original delivery commitment used for performance reporting. Do not automatically cancel an order in transit for a delay or lack of response. Allow urgent support requests and require support intervention for cancellation. Record the delay and any findings on seller or courier responsibility. Flag a quality issue if the freshness limit is exceeded.

104. Marketplace sellers arrange and manage local delivery in V1. They may deliver personally, use staff or engage an external courier. NanYar tracks dispatch, handover, payment collection and delivery issues. V1 requires no separate courier account or app. Live courier tracking, automated assignment, direct courier integrations and independent courier settlement are deferred.

105. Each marketplace seller chooses either a list of covered neighborhoods within a city and province or a maximum straight-line radius from the dispatch origin. Neighborhood coverage works without a map service and supports fees by neighborhood. Radius coverage requires valid origin and destination coordinates and supports fees by distance band. Straight-line distance is not road distance. The example fees are illustrative.

106. Homemade bread sellers control how much of their address is visible to customers.

107. Homemade sellers may change address visibility at any time. Offer four levels: (A) city only, (B) city and neighborhood, (C, default) neighborhood publicly and exact pickup address only to customers with an accepted pickup order, and (D) exact public address and location. Show a public profile preview and require explicit confirmation after a warning before publishing an exact address. Enforce visibility in API responses. Sellers may disable pickup or specify a separate pickup location. Levels A and B require a separate pickup location when pickup is enabled.

108. Apply profile address and privacy changes immediately to new orders. Preserve the agreed pickup location separately for each accepted order. Show the proposed new location to the customer and require consent before changing it. If declined, the seller must honor the original location or cancel with seller responsibility. In a security emergency, the seller may immediately hide the address and suspend pickup.

109. Limit customer access to a private pickup address to accepted, active pickup orders. Immediately revoke access and clear the address and coordinates from the app's active local cache on completion, cancellation or expiry. Order history may show only the city and neighborhood permitted by the seller's privacy settings. Restrict and audit internal access to historical addresses for disputes. A publicly disclosed address remains available through the public profile.

110. Before a delivery order is accepted, show the seller only the city, neighborhood, approximate distance and delivery fee as location-related information. Check coverage and calculate the fee on the backend. After acceptance, authorized staff of that business may access the street address, building and unit numbers, exact coordinates and delivery instructions. Audit access to sensitive customer details. Never disclose a customer's home address to the seller for a pickup order.

111. All active staff of the seller business may see the order number, items, quantities, status and customer's first name. Restrict phone numbers and sensitive delivery details to the owner, store managers and the operator assigned to that order, subject to decision 110. Owners and store managers may assign or change the responsible operator. Reassignment immediately revokes the former operator's assignment-based access. In a one-person business the owner is responsible by default. Enforce restrictions in API responses and audit sensitive data access.

112. End seller access to customer contact and address details immediately on completion, cancellation or expiry. Hide personal details in seller order history while retaining permitted product, amount and financial records. Support should resolve disputes without renewed disclosure where possible. If necessary, support may approve a justified request granting an authorized individual temporary access to only the required fields for the specific order. Audit all exceptional access.

113. Support sets the duration of each temporary access grant within administrator-configured limits of 5–60 minutes initially, defaulting to 15 minutes. Scope each grant to one order and one individual, authorizing phone number, address and coordinates separately. Notify the customer when access is granted and log every view. Revoke access automatically at expiry or immediately when business membership ends. Renewal requires a new request and approval.

114. V1 includes a private delivery webpage for external couriers, separate from the excluded public website. The seller supplies the courier's mobile number. Issue a temporary link for one courier and one order and require an SMS one-time code sent to that number before displaying delivery details. No courier account is required. Show only the customer's first name, necessary contact number, destination address and coordinates, delivery instructions and amount to collect. Exclude customer account data, order history and the customer's handover code. Keep personal data out of the URL and log access. Revoke access on handover, cancellation, expiry or courier reassignment.

115. Courier access begins at dispatch and expires at the earlier of 60 minutes after scheduled delivery or three hours after dispatch. Administrators may configure both limits. Revoke access sooner upon handover, cancellation or courier reassignment. Enforce expiry on the server and clear customer details from the courier page. Expiry does not cancel the order. The seller may request a controlled extension for an exceptional delay, requiring fresh verification of the courier's mobile number.

116. For an order still in transit, the owner, store manager or assigned operator may extend the assigned courier's access once for 30 minutes, even beyond the normal three-hour cap. Further extensions require support approval. Administrators may configure the limits. Require a recorded reason, fresh verification of the same courier's mobile number, customer notification and an audit entry for every extension. Reassigning the courier does not reset the order's extension count.

117. For marketplace pickup and local delivery, issue a dedicated handover code to the customer when the order is ready. After checking and receiving the goods, the customer presents a QR code or a six-digit one-time code. The courier uses the private page or the seller uses the dashboard. Verify the order-specific code and the actor's authorization on the server, limit failed attempts and record the actor and time. Never expose the code to the seller or courier before customer presentation. Revoke courier access to customer details on handover. Record payment collection separately. A controlled fallback is needed when the code cannot be used.

118. If the handover code cannot be used, the courier or seller must record a reason and report an unconfirmed handover. Immediately revoke courier access to customer details and notify the customer by SMS and in-app notification. The customer may confirm or dispute receipt. Escalate disputes immediately and unanswered reports after 24 hours to support. Silence never confirms receipt. Keep payment collection separate. Monitor code-free handovers by seller and courier and alert administrators to unusual use.

119. For marketplace orders, the person collecting payment (seller or courier) records the amount and method. Show the final amount to both parties and provide a receipt the customer can confirm or dispute. Keep payment and handover statuses independent even when recorded on one form. Couriers must not need renewed access to customer details to record collection. Audit financial changes and do not store sensitive card data. Manual payment records do not constitute bank verification.

120. Track reported payment collection independently of customer confirmation. Silence never counts as confirmation and does not block completion of a delivered order. Seller reports include reported collections, identify the reporting party and distinguish customer-confirmed, unconfirmed, disputed and under-review amounts.

121. Customers may dispute a payment through the end of the seventh calendar day after the receipt is issued and made available to them, in Iran local time. Administrators may configure this internal deadline. Support may consider exceptional requests afterward. Require a reason and explanation, allow optional receipt images with sensitive banking details obscured, and let the seller submit a response and supporting evidence.

122. Correct reported payments through separate, linked, immutable adjustments. Preserve the original and every adjustment. Couriers, operators and store managers may request a correction with a reason. An owner or authorized store manager reviews it. An active customer dispute also requires support approval. Notify the customer of approved corrections and display the revised receipt. See [ADR 0001](adr/0001-payment-corrections.md).

123. When the correction requester would also be the approver, prohibit self-approval. Show the customer the original amount, proposed amount and reason. Require customer confirmation before applying the correction through this route. Refer rejection or non-response to support for review. Preserve the full decision history. An active dispute still requires support approval under decision 122.

124. For corrections requiring customer confirmation, notify the customer by SMS, push and in-app notification. Start the administrator-configurable 24-hour response period at the earlier of confirmed SMS delivery or the customer viewing the request. Remind after 12 hours if pending. Refer to support immediately on rejection, on expiry without a response, or if neither notification event occurs within 48 hours of submission. Silence never approves a correction. Keep the existing amount in reports and mark it as pending correction until resolution.

125. Each approved payment correction opens a fresh seven-calendar-day dispute window only for the corrected portion, starting when the revised receipt becomes available to the customer. Unchanged portions retain their existing deadlines. Rejected or cancelled requests do not extend any deadline. Customers can view all receipt versions and the correction history.

126. In V1 the seller returns funds outside NanYar. Track full and partial refunds separately from payment corrections. Record the amount and reason, then track the refund as pending payment, awaiting customer confirmation after the seller reports payment, confirmed by the customer, disputed or under support review. Sellers may attach supporting evidence. Notify the customer and allow confirmation or dispute. Refer disputes to support.

127. A customer may request a refund. The seller may accept or offer a lower amount. A counteroffer requires explicit customer acceptance. Either party may refer a disagreement to support. Refer unanswered requests automatically after 48 hours without seller response. The actual repayment takes place outside NanYar. Record it and obtain customer confirmation separately from any agreement or support finding.

## Approval

The owner approved starting implementation of the [V1 plan](v1-plan.md). The owner subsequently approved decision 127 during implementation.
