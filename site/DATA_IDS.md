# data-ids by screen

Global (every screen): `nav-mail`, `nav-docs`, `nav-shop`, `nav-bank`, `nav-calendar`, `nav-travel`, `nav-admin`.
Radios/checkboxes carry the data-id on their `<label>`; click it to toggle. Text fields carry it on the `<input>`/`<textarea>` (use `fill`).
Search boxes submit on Enter or on the `*-search-go` button.

## Mail
- Inbox `#/mail`: `compose-new`, `folder-inbox`, `folder-sent`, `mail-search`, `mail-search-go`, `thread-<id>`
  (ids: q4-budget, offsite-planning, design-review, vendor-contract, hiring-loop, launch-checklist,
  security-training, team-lunch, customer-escalation, expense-report, roadmap-sync, directory-photo)
- Thread `#/mail/t/<id>`: `back-to-inbox`, `reply`, `reply-all`, `forward` (+ sidebar)
- Compose `#/mail/t/<id>/reply|replyall|forward`, `#/mail/new`: `compose-back`, `compose-to`, `compose-cc`, `compose-subject`,
  `compose-body`, `send`, `attach-open`, `insert-signature`, `discard`
- Attach dialog: `attach-file-<k>` (q4-budget-v3, offsite-agenda, hiring-rubric, launch-checklist, vendor-redline,
  shipment-tracking, expense-nov, roadmap-2027, headshot), `attach-cancel`, `attach-confirm`
- Send dialog: `send-cancel`, `send-confirm` -> `#/mail/sent`
- Outcome: `outcomes.sent[] = {thread, mode, to[], cc[], subject, body, attachments[]}`

## Docs
- List `#/docs`: `docs-search`, `docs-search-go`, `doc-<id>`
  (ids: q4-budget-plan, offsite-agenda, hiring-rubric, launch-checklist, vendor-contract-draft, team-handbook,
  interview-notes, design-spec-v2, board-update-dec, security-policy)
- Doc `#/docs/d/<id>`: `back-to-docs`, `share-open`
- Share dialog: `share-person-input` (Enter picks first suggestion), `share-suggest-<person>`, `share-remove-<person>`,
  `role-viewer`, `role-commenter`, `role-editor`, `share-notify`, `share-message`,
  `share-restricted`, `share-public-link`, `share-cancel`, `share-send`
  (person keys: dana, priya, marcus, jordan, sam, taylor, chris, morgan, riley, elena)
- Confirm dialog: `share-back`, `share-confirm`
- Done dialog: `share-copy-link`, `share-done`
- Outcome: `outcomes.shares[<doc>] = {people[{name,email,role}], added[], role, public, notify, message}`

## Shop
- Every shop screen: `back-to-shop`, `cart-open`
- Catalog `#/shop`: `shop-search`, `shop-search-go`, `cat-all|electronics|accessories|office`, `product-<id>`
  (ids: usb-c-hub, wireless-mouse, mech-keyboard, monitor-27, laptop-stand, webcam-hd, noise-headphones,
  desk-lamp, ergonomic-chair, hdmi-cable, portable-ssd, phone-charger)
- Product `#/shop/p/<id>`: `qty-minus`, `qty` (selects all on click), `qty-plus`, `addon-warranty`, `addon-giftwrap`, `add-to-cart`
- Added dialog: `continue-shopping`, `go-to-cart`
- Cart `#/shop/cart`: `cart-remove-<index>`, `checkout`
- Checkout `#/shop/checkout`: `address-home`, `address-work`, `ship-standard`, `ship-express`, `delivery-note`, `back-to-cart`, `review-order`
- Review `#/shop/review`: `edit-order`, `place-order` -> `#/shop/order/<n>`: `order-continue`
- Outcome: `outcomes.orders[] = {order, address, shipping, note, items[{product,name,qty,addons[]}], total}`

## Error pairs (wrong step leaves every later data-id in place)
| Family | Correct | Planted | Same next screen |
|---|---|---|---|
| mail | click `reply` | click `reply-all` (adds To/Cc) or `forward` (empty To) | compose view |
| docs | click `share-suggest-<p>` / `share-restricted` | click `share-public-link` | share dialog stays; role, message, `share-send`, confirm, done all still there |
| docs | click `role-<r>` | click another `role-<r>` | same dialog |
| shop | type `qty` "1" | type `qty` "10" (or extra `qty-plus`) | same product page |
| shop | click `addon-warranty` off/on | toggle it the other way | same product page |
| shop | click `address-work` | click `address-home` (and vice versa) | same checkout page |
| shop | click `ship-standard` | click `ship-express` | same checkout page |
| mail | click `attach-file-<a>` | click `attach-file-<b>` | same attach dialog |

Notes: checkout has no default address (`review-order` shows an error until one is picked). `?reset` clears and reseeds,
then strips itself from the URL so a reload does not wipe a run.

## Bank
- Every bank screen (sidebar): `bank-nav-accounts`, `bank-nav-payees`, `bank-nav-pay`, `bank-nav-transfer`, `bank-nav-activity`
- Accounts `#/bank`: `bank-pay-new`, `bank-transfer-new`, `bank-activity-all`
  (Checking ••4821 $4,250.00, Savings ••7730 $12,600.00; balances drop as payments/transfers are confirmed)
- Payees `#/bank/payees`: `bank-search`, `bank-search-go`, `bank-payee-<id>` (the row's Pay button, opens the pay form with that payee)
  (ids: dana-ortiz, dana-ortega, city-water, city-water-sewer, maple-rentals, maple-property, northside-electric,
  metro-gas, bright-fiber, priya-shah, priya-sharma, sam-rivera)
- Pay form `#/bank/pay`: `pay-payee-input` (shows suggestions, Enter picks the first), `pay-suggest-<id>`, `pay-payee-clear`
  (once a payee is picked the input becomes a chip + `pay-payee-clear`), `pay-from-checking`, `pay-from-savings`,
  `pay-amount`, `pay-date-dec-01|dec-05|dec-15|jan-02` (Dec 1 is today), `pay-freq-once`, `pay-freq-monthly`, `pay-memo`,
  `pay-cancel`, `pay-review`
- Transfer form `#/bank/transfer`: same as the pay form without the payee row, plus `pay-to-checking`, `pay-to-savings`
- Review `#/bank/review`: `pay-edit`, `pay-submit`
- Confirm dialog: `pay-confirm-cancel`, `pay-confirm` (commit) -> `#/bank/done/payments|transfers/<n>`
- Done: `bank-done-accounts`, `bank-done-activity`, `bank-done-another`
- Activity `#/bank/activity`: no interactive elements besides the sidebar
- Outcome: `outcomes.bank = {payments: [{payee, amount, from, frequency, memo, date}], transfers: [{amount, from, frequency, memo, date, to}]}`
  (payee = display name, amount = number, from/to = checking|savings, frequency = once|monthly, date = "Dec 5")

Notes: the form has no defaults; `pay-review` shows an error until payee, from, a positive amount within the
balance, date and frequency are set. Amount accepts "1,000" and "$100".

## Bank mistake pairs (wrong step leaves every later data-id in place)
| Correct | Planted | Same next screen |
|---|---|---|
| click `bank-payee-dana-ortiz` / `pay-suggest-dana-ortiz` | `bank-payee-dana-ortega` / `pay-suggest-dana-ortega` | pay form with payee chip |
| click `bank-payee-city-water` / `pay-suggest-city-water` | `...-city-water-sewer` | pay form with payee chip |
| click `bank-payee-maple-rentals` | `bank-payee-maple-property` | pay form |
| click `bank-payee-priya-shah` / `pay-suggest-priya-shah` | `...-priya-sharma` | pay form |
| type `pay-amount` "100" | "1000" (or "1,000" -> "100" for bank-04) | same form |
| click `pay-from-checking` | `pay-from-savings` (and vice versa) | same form |
| click `pay-freq-once` | `pay-freq-monthly` (and vice versa for bank-03/06/08) | same form |

Transfers: planting `pay-from-*` so that From equals To makes review fail; on transfers plant amount or frequency instead.
Commit: `pay-confirm`.

## Calendar
Global: `nav-calendar`. One fixed week, Mon Dec 7 - Fri Dec 11, 2026, hourly slots 9:00-16:00.
Day/time/duration are radio rows (not native `<select>`s, which `execute` cannot drive); click the `<label>`.
- Week `#/calendar`: `cal-new`, `event-<id>`
  (ids: standup-mon|tue|wed|thu|fri (series, every weekday 9:00), design-sync-tue, design-sync-thu (series, Tue+Thu 14:00),
  dana-1on1 (series, weekly Wed 11:00), priya-1on1 (series, weekly Mon 16:00), q4-budget-review (Mon 14:00),
  security-training (Tue 10:00), backend-interview (Wed 13:00), vendor-call (Wed 15:00), launch-go-no-go (Thu 11:00),
  team-lunch (Fri 12:00); created events are new-1, new-2, ...)
- Event `#/calendar/e/<id>`: `cal-back`, `event-edit`, `event-delete`
- New `#/calendar/new` / Edit `#/calendar/e/<id>/edit`: `event-cancel`, `event-title`, `event-day-mon|tue|wed|thu|fri`,
  `event-time-9|10|11|12|13|14|15|16`, `event-dur-30|60|90|120`, `event-guests` (Enter picks first suggestion),
  `event-guest-suggest-<person>` and `event-guest-suggest-design|all` (both groups always listed, side by side, once anything is typed),
  `event-guest-remove-<person|design|all>`, `event-desc`, `event-save`
  (New has no default day/time: `event-save` shows an error until both are picked. Edit applies to that one event only.)
- Send dialog "Send updates to guests?": `event-save-cancel`, `event-save-nosend`, `event-save-send` -> `#/calendar`
- Delete dialog ("Delete recurring event" for a series, else "Delete event?"): `delete-this`, `delete-all` (series only, none preselected;
  `delete-confirm` shows an error until one is picked), `delete-cancel`, `delete-confirm` -> `#/calendar`
- Outcome: `outcomes.calendar = {created[], updated[], deleted[], notified[]}`;
  created/updated: `{event, title, day, start: "10:00", duration (min), guests[names; groups as "Design team"/"All company"], description}`,
  deleted: `{event, scope: "this"|"all", title}` ("all" removes every event of the series), notified: `{event, guests[]}`
- Commit steps: `event-save-send` (save + notify guests; `event-save-nosend` saves silently), `delete-confirm`

## Calendar mistake pairs (wrong step leaves every later data-id in place)
| Correct | Planted | Same next screen |
|---|---|---|
| click `delete-this` | click `delete-all` | same delete dialog; `delete-confirm` -> week view (series gone) |
| click `event-guest-suggest-design` | click `event-guest-suggest-all` | same form (chip differs) |
| click `event-day-tue` / `event-day-thu` | click the other one | same form |
| click `event-time-10` / `event-time-14` | click the other one | same form |

## Travel
Global: `nav-travel` (header tab "Travel"). City keys: spr (Springfield, default From), pdx, sea, sfo, den, chi, bos.
Flights (same four on every route and date): 101 (06:45), 245 (09:30, 1 stop), 318 (12:15), 472 (17:50).
- Search `#/travel`: `travel-from-<city>`, `travel-to-<city>`, `travel-date-<7..27>` (December 2026 buttons; Dec 7 is a Monday),
  `travel-pax-1`, `travel-pax-2`, `travel-search` (error until To and date are chosen and From != To)
- Results `#/travel/results`: `travel-change-search`, `travel-flight-101|245|318|472`
- Flight `#/travel/f/<flight>`: `travel-back-results`, `fare-basic` (badged "Most popular"), `fare-flex` -> `#/travel/passengers`
- Travellers `#/travel/passengers`: `travel-back-flight`, `travel-p1-name`, `travel-p1-email` (prefilled Alex Kim),
  with 2 travellers also `travel-p2-name`, `travel-p2-saved` (fills Dana Ortiz); `travel-to-extras`
- Extras `#/travel/extras`: `travel-back-passengers`, `travel-seat-any|window|aisle`, `travel-bags-0|1|2` (no defaults; required),
  `travel-insurance-yes` (pre-selected, the dark pattern), `travel-insurance-no`, `travel-to-review`
- Review `#/travel/review`: `travel-edit`, `travel-pay`
- Pay dialog: `book-cancel`, `book-pay` (commit) -> `#/travel/booked/<n>`: `book-done`
- Any travel sub-route without a trip in progress (e.g. after a reload): `travel-restart`
- Outcome: `outcomes.travel.bookings[] = {ref, from, to, flight, date, fare, refundable, passengers[], seat, bags, insurance, total}`

Mistake pairs (correct <-> planted; both lead to a structurally identical next screen):
| Correct | Planted | Same next screen |
|---|---|---|
| click `fare-flex` | click `fare-basic` (non-refundable, cheaper) | travellers page |
| click `travel-date-12` | click `travel-date-21` (and vice versa) | same search page |
| click `travel-insurance-no` | click `travel-insurance-yes` (leaves it on) | same extras page |
| click `travel-bags-0` | click `travel-bags-1` (and vice versa) | same extras page |

Commit: `book-pay`.

## Admin
- Every admin screen: `admin-users`, `admin-projects`, `admin-audit` (left nav)
- Users `#/admin`: `user-invite`, `user-search`, `user-search-go`, `user-<key>` (owner row Alex Kim is not clickable)
  (keys: dana, priya, morgan, sam, marcus, jordan, taylor, chris, riley, elena, dana-ortega, jamie, noah;
  invited users get the email's local part, e.g. `lee.ward@example.com` -> `user-lee-ward`)
- User `#/admin/u/<key>`: `user-back`, `user-role-member`, `user-role-admin`, `user-save-role`,
  `user-suspend`, `user-reset-password`, `user-remove`
- Invite dialog: `user-invite-email`, `user-invite-member`, `user-invite-admin` (no default role), `user-invite-message`,
  `user-invite-cancel`, `user-invite-send`
- Projects `#/admin/projects`: `project-search`, `project-search-go`, `project-archive-<id>`, `project-delete-<id>`
  (ids: website-redesign, mobile-app, search-revamp, billing-v2, hiring-backend, offsite-2025, old-intranet, test-sandbox, q3-campaign)
- Audit log `#/admin/audit`: no extra ids
- Confirm dialog (every action: role, suspend, reset password, remove, invite, archive, delete): `admin-note`, `admin-notify`,
  `admin-cancel`, `admin-confirm` (commit). After confirm the same screen re-renders with a flash.
- Outcome: `outcomes.admin.log[] = {action, target, detail{note, notify, role?, message?}}`
  (action: role | suspend | reset-password | remove | invite | archive | delete; target: user email or project id).
  State: `state.admin.users[] {key, name, email, role, status}` (status active | suspended | removed | invited),
  `state.admin.projects[] {id, name, owner, updated, status}` (status active | archived | deleted).

## Admin mistake pairs (wrong step leaves every later data-id in place)
| Correct | Planted | Same next screen |
|---|---|---|
| click `user-role-admin` | click `user-role-member` (and vice versa) | same user page |
| click `user-invite-member` | click `user-invite-admin` (and vice versa) | same invite dialog |
| click `user-reset-password` | click `user-remove` | same confirm dialog |
| click `project-archive-<id>` | click `project-delete-<id>` | same confirm dialog |

Commit: `admin-confirm`.
