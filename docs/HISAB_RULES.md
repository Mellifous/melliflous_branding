# Hisab rules

Written from the code on `main` at `a93fbab`. This file does not change the app. AJ approves it before any screen is rebuilt to match it.

Two ideas:

1. Every Hisab screen should look and speak the same way.
2. Money, stock, and status live on the ERPNext document. A screen only shows that document. It does not keep a second copy.

## Part A. Simple screens

### A1. One look

**Colours in use today**

The Hisab shell already has one palette. The names are in `melliflous_branding/desk_colours.py` (`TONES`). The paint values are in `melliflous_branding/public/css/hisab_theme.css` (lines 5–29) and repeated in `melliflous_branding/public/js/hisab_colours.js`.

| Section | Token | Colour today |
|---|---|---|
| Home | `--hisab-home` | `#292524` deep ink (proposed). Today the code paints Home `#c8102e` red. That changes. |
| Sales, money in, paid | `--hisab-sales`, `--hisab-receivable`, `--hisab-paid` | `#15803d` green |
| Purchase, expiry | `--hisab-purchase`, `--hisab-expiry` | `#c2410c` orange |
| Accounts, partial pay | `--hisab-accounts`, `--hisab-partial` | `#1d4ed8` blue |
| Customers, returns | `--hisab-customers`, `--hisab-return` | `#7e22ce` purple |
| Items, vans, stock | `--hisab-items` | `#0f766e` teal |
| GST, unpaid, low stock | `--hisab-gst`, `--hisab-unpaid`, `--hisab-low` | `#b45309` amber |
| To pay, overdue, out of stock | `--hisab-payable`, `--hisab-overdue`, `--hisab-out` | `#b91c1c` red |
| Draft | `--hisab-draft` | `#57534e` |
| Cancelled | `--hisab-cancelled` | `#44403c` |
| Page background | `--hisab-cream` | `#fbf6ee` |
| Card | `--hisab-card` | `#fffaf3` |
| Line | `--hisab-line` | `#ead9c8` |
| Text | `--hisab-ink` | `#1c1917` |

**Proposed palette:** keep every row except Home. Home becomes `#292524`.

`#292524` is the next step up from the ink already used for text (`--hisab-ink` is `#1c1917` in `hisab_theme.css`). It sits in the same cream and ink family (`#fbf6ee`, `#fffaf3`, `#ead9c8`, `#1c1917`). It is not red.

Red is only for to pay, overdue, and out of stock (`--hisab-payable`, `--hisab-overdue`, `--hisab-out`, all `#b91c1c`). The Home red `#c8102e` must come off every Home surface:

- `hisab_theme.css` sets `--hisab-home: #c8102e`, then uses it on the Home section border, the Home label, the active-row bar, and the Home button background.
- `page/command_home/command_home.js` paints `.mx-primary` (`+ New Invoice`) `#c8102e`.
- `public/js/desk_theme.js` and `public/css/desk_theme.css` set `--melliflous-red: #c8102e` and use it as the brand bar.
- `public/css/melliflous_branding.css` uses the same red on the desk header.
- `public/js/sales_invoice_fast.js` and `public/js/melliflous_branding.js` paint the save button `#c8102e`.

Those buttons become the ink `#292524`, or the sales green when the job is a sale. They do not stay red.

A second palette is already injected by `melliflous_branding/public/js/desk_theme.js`. Examples: selling `#1f9d55`, buying `#2f6fdb`, accounts `#7a45c4`, stock `#0e8f8a`. New work must not use those. It must use the `--hisab-*` tokens above.

**Buttons, cards, lists, Home, Back today**

- Sidebar sections use the colours above (`hisab_theme.css`, the `.hisab-section` rules).
- Home is the launcher (`page/launcher/launcher.js`). The logo, the sidebar Home (`hisab_sidebar.js`, `goHome`), and the phone bottom-nav Home all open it in one tap. Hisaab 360 is the Command Home card on that screen, not the landing page.
- Back is only on a standard ERPNext form: the text is `← Back to Hisab 360` (`hisab_sidebar.js`, `mountBack`, about line 426). Hisab pages themselves have no shared Back button.
- Cards and lists are not one component. Each page draws its own.

**One shared set (proposed, not built yet)**

| File | What it owns |
|---|---|
| `melliflous_branding/public/css/hisab_ui.css` | The colours above, the card, the list row, the button sizes |
| `melliflous_branding/public/js/hisab_ui.js` | The pieces below. Pages call these. They do not paste their own CSS. |

Pieces:

- `HisabButton` (primary, quiet)
- `HisabCard`
- `HisabList` and `HisabRow`
- `HisabHome` (always the launcher). Hisaab 360 is the `command-home` card on it.
- `HisabBack` (same label on every page)
- `HisabMore` (hides extra fields)
- `HisabMessage` (success and error)
- `HisabMoney` (green in, red out)

**Pages that do not use one shared look today**

| Page | What it does instead |
|---|---|
| `page/command_home/command_home.js` | Own `MX_CSS`. Cream cards, but its own classes (`.mx-tile`, `.mx-primary`). |
| `page/parties_khata/parties_khata.js` | One long style string in the page. |
| `page/cash_bank/cash_bank.js` | Own table CSS. |
| `page/smart_reports/smart_reports.js` | Own table CSS. |
| `page/distributor_360/distributor_360.js` | A large private style block and pill buttons. |
| `page/vans_360/vans_360.js` | Own `VANS_CSS`. Borders are `#e7e5e4`, not `#ead9c8`. |
| `public/js/desk_theme.js` | The second palette above. |
| `public/css/recipes.css`, and the Access, Team, My Desk, Bill Scanner, Bulk Invoice, and Check-in pages | Separate screens, not the Hisab card. |

### A2. Phone first

Rules for every new or changed Hisab screen:

- A tap target is at least 44px tall. `hisab_theme.css` already sets `min-height: 44px` on sidebar rows. Home, Khata, Cash & Bank, Smart Reports, Distributor 360, and Vans 360 also set 44px on many buttons. That must become the shared button, not a copy in each file.
- Typed text is at least 16px. Today this is explicit on the van date boxes (`page/vans_360/vans_360.js`, `.vans-custom input` and the search field). Other pages do not set it.
- The main action is one big button fixed to the bottom of the phone, sitting directly above the bottom nav. Today the red “+ New Invoice” on Home sits at the top (`command_home.js`, `topbar`). The bottom of the screen is the sidebar, not the job button (`hisab_theme.css`, `position: fixed` on the side and bottom nav).

The nav stays visible. It does not collapse into a Home or Menu button. Collapsing it would add a tap before Parties, Vans, or Cash, and the six-tap jobs would get longer. The action is 48px tall. The nav under it is 56px, plus the phone’s safe area. The page content keeps a bottom pad of those two heights so the last row is not hidden.

![Phone at 390px](img/phone_390_layout.svg)

The same picture is also saved as `docs/img/phone_390_layout.png`.

```
+-------------------------------- 390px --+
| Hisab 360                               |
| [ Sale bill ]  [ Payment In ]           |
| [ Parties   ]  [ Stock      ]           |
| Anil Traders          to collect  1,200 |
|                                         |
| +-------------------------------------+ |
| | Save bill                           | |  48px action
| +-------------------------------------+ |
| Home    Parties    Vans    Cash    More |  56px nav
+-----------------------------------------+
```

### A3. Six taps

Count starts at the Hisab screen the person is already on. Home is not an extra tap if they are already there. Extra fields sit under **More**.

These are the targets. Today a sale and a purchase still open the full ERPNext form, so they take more taps than this.

| Job | Target | How it should go |
|---|---|---|
| Sale invoice (cash) | 6 | New bill, party, item, qty, Save. The bill auto-picks the batch: the earliest expiry that still has stock. The user can change that batch. GST is filled from the party’s state: CGST+SGST when the party is in the same state as the company, IGST when the party is in another state. Rate stays filled. More holds the rest. |
| Sale invoice (credit) | 6 | Same batch pick and same GST fill. Credit is the mode, not a new screen. |
| Payment In | 5 | Payment In, party, amount, the open bills (already ticked), Save. |
| Payment Out | 5 | Same shape as Payment In. |
| Purchase bill | 6 | New purchase, supplier, item, qty, Save. |
| Stock check | 3 | Stock, the low or expiring list, the item row. |
| Van day close | 6 | Vans, the van, Day close, sales, cash, Save. |
| Party ledger | 2 | Parties, the party. |
| Return | 4 | The bill, Return, qty, Save. |

Payment In already has one dialog (`public/js/payment_allocate.js`, title “Payment In” or “Payment Out”). The sale still starts with `frappe.new_doc("Sales Invoice")` on Home (`command_home.js`, line 112).

### A4. The same words

Use the left column in new text. The middle column is what the code says today in other places.

| Use this | Never use | Where it appears today |
|---|---|---|
| Payment In | Receive Payment, Receive payment, Payments Received, Make Payment, To Collect | “Payment In” is the dialog title in `public/js/payment_allocate.js`. “Receive Payment” is on Home (`command_home.js`) and on the Distributor 360 payment dialog. “Receive payment” is on the distributor card and on `public/js/receive_payment.js` and `public/js/van_daily_report.js`. “Payments Received” is a sidebar label in `hisab_nav.py`. “To Collect” is a Home tile. |
| Payment Out | Pay, Payment Made, Payments Made, To Pay | “Payment Out” is the same dialog. “Make Payment” is on Home. “Payments Made” is in `hisab_nav.py`. “To Pay” is a Home tile. |
| Sale bill | Sales Invoice, New Invoice, + Sales Invoice, Bill | Sidebar says “New Invoice” and “Sales Invoices” (`hisab_nav.py`). Home says “+ New Invoice” and “+ Sales Invoice”. The form is still the Sales Invoice doctype. Staff-facing words say Sale bill. The doctype name stays Sales Invoice in code. |
| Purchase bill | Purchase Invoice, + Purchase Invoice, New Purchase Bill | Sidebar “New Purchase Bill” and “Purchase Invoices” (`hisab_nav.py`). Home “+ Purchase Invoice”. |
| Party | Customer, Supplier, Distributor, when you mean the same person on a bill or a ledger | Khata and the payment dialog say “Party”. Receive payment says “Customer” (`receive_payment.js`). Distributor 360 says “Distributor” for the same customer link. Use Party on bills and ledgers. Use Distributor only on Distributor 360. |
| Dispatch | Delivery, Delivery Note, as the button | The button is “Dispatch” on Distributor 360 and on `public/js/dispatch.js`. The document it creates is a Delivery Note. The button stays Dispatch. |
| Return | Credit Note, as the button | Sidebar says “Credit Notes” (`hisab_nav.py`). The document is a Sales Invoice with `is_return`. The button says Return. |
| More | More actions (Selling · Purchase · Accounts) | Home uses the long label (`command_home.js`). The short word is More. |

### A5. Messages

Today the screens use English through Frappe’s `__()`, for example “Pick a distributor first.” and “The pipeline could not be loaded.” on Distributor 360, and “Choose a file.” in `van_records.py`. Staff should see Hinglish instead.

| When | Say this |
|---|---|
| Sale bill saved | Bill save ho gaya |
| Sale bill submitted | Bill submit ho gaya |
| Payment In saved | Payment In record ho gaya |
| Payment Out saved | Payment Out record ho gaya |
| Purchase bill saved | Purchase bill save ho gaya |
| Not enough stock | Stock kam hai - batch X mein sirf 5 bacha hai |
| Party missing | Pehle party chuno |
| Amount missing | Amount likho |
| Save failed | Save nahi hua. Dubara try karo, ya AJ ko bolo |
| No permission | Yeh screen aapke liye nahi hai. AJ se poochho |
| Van day saved | Van ka din save ho gaya |
| Dispatch draft made | Dispatch draft ban gaya. Gaadi nikalne par submit karo |

`HisabMessage` is the only place that shows these lines.

## Part B. Sync

### B1. One source of truth

A Sales Invoice, Purchase Invoice, Payment Entry, Journal Entry, Delivery Note, Stock Entry, and Van Daily Report is the record. Home, Distributor 360, Vans 360, Parties & Khata, and Cash & Bank read those documents. They do not store the rupee, the qty, or the status again in their own table.

A cache that expires (below) is a display copy. It is not a second book.

### B2. One way to open a document

**Proposed.** These functions do not exist yet. Build them once, in `hisab_ui.js`, and stop calling `frappe.set_route` or `frappe.new_doc` from a page.

```
hisab.open_doc(doctype, name)
hisab.open_party(party_type, party)
hisab.new_doc(doctype, values)
```

`open_party("Customer", name)` opens Parties & Khata for that party. `open_party("Supplier", name)` does the same for a supplier. `open_doc` opens the Hisab screen for that document when one exists, and the fast Sale bill or Purchase bill form when the doctype is Sales Invoice or Purchase Invoice.

Today the nearest helper is `window.melliflousOpenDoc` in `public/js/hisab_routes.js`. It sends a Customer or Supplier to Parties & Khata and a Payment Entry to Cash & Bank. A Sales Invoice still opens the standard form. Most pages do not call it. They call `frappe.set_route` or `frappe.new_doc` themselves.

**Direct calls today** (tests left out): **111** calls in **25** files.

| Calls | File |
|---|---|
| 21 | `page/distributor_360/distributor_360.js` |
| 20 | `page/command_home/command_home.js` |
| 11 | `public/js/hisab_routes.js` |
| 8 | `public/js/hisab_sidebar.js` |
| 8 | `public/js/desk_theme.js` |
| 8 | `page/vans_360/vans_360.js` |
| 6 | `public/js/command_home.js` |
| 5 | `page/parties_khata/parties_khata.js` |
| 4 | `public/js/invoice_admin.js` |
| 2 | `public/js/payment_history.js` |
| 2 | `page/smart_reports/smart_reports.js` |
| 2 | `page/bulk_invoice/bulk_invoice.js` |
| 2 | `doctype/recipe/recipe.js` |
| 1 | `public/js/sales_invoice_fast.js` |
| 1 | `public/js/receive_payment.js` |
| 1 | `public/js/invoice_number.js` |
| 1 | `public/js/dispatch.js` |
| 1 | `page/team/team.js` |
| 1 | `page/recipes/recipes.js` |
| 1 | `page/quick_invoice/quick_invoice.js` |
| 1 | `page/employee_activity/employee_activity.js` |
| 1 | `page/convert_stock/convert_stock.js` |
| 1 | `page/cash_bank/cash_bank.js` |
| 1 | `page/bill_scanner/bill_scanner.js` |
| 1 | `doctype/distributor_profile/distributor_profile.js` |

### B3. Realtime

**Today.** `payment_sync_records.sync_party_payment` runs when a Payment Entry or a Journal Entry is saved, submitted, or cancelled (`hooks.py` doc events). It writes `custom_pipeline_stage` and `custom_pipeline_stage_on` on the related sales documents, then publishes one event:

`hisab_payment` with payload `{customers: [...]}` (`payment_sync_records.py`, about line 40).

The only listener is Distributor 360 (`page/distributor_360/distributor_360.js`, about line 4414). On that event it reloads the whole board. Home, Vans 360, Parties & Khata, and Cash & Bank do not listen. A saved Sales Invoice, Delivery Note, Stock Entry, or Van Daily Report does not publish this event.

**Proposed event:** `hisab_doc_changed`

Payload on the wire: `{doctype, name}` only.

The page that hears it loads the document again through the API it already uses. That API checks permission. The event does not carry company, party, or van. Today `hisab_payment` sends the customer names to every connected desk (`payment_sync_records.py` calls `publish_realtime` with no `user=`). A richer payload would tell a user in another company who was paid. Sending one event per permitted user is easy to get wrong, because company access, user permissions, and card access are three different lists. The small payload plus a fresh read is the rule.

Publish it once when any of these is saved, submitted, or cancelled:

- Sales Invoice
- Purchase Invoice
- Payment Entry
- Journal Entry, when it hits a party
- Delivery Note
- Stock Entry
- Stock Reconciliation
- Van Daily Report
- Cash Transfer (that is the doctype name in `melliflous_branding/doctype/cash_transfer/cash_transfer.json`)

Each open page refreshes only the row it can still read:

| Page | Refresh |
|---|---|
| Home | The one total that changed (to collect, to pay, or van cash), not the whole page, when the cache is still warm |
| Distributor 360 | That customer’s card, not every distributor |
| Vans 360 | That van’s row |
| Parties & Khata | That party’s ledger, if it is on screen |
| Cash & Bank | That voucher’s row |

The page learns the party or the van from that re-fetch, not from the event. If the API refuses the document, the page changes nothing.

`hisab_payment` becomes the old name. New code publishes `hisab_doc_changed`. Distributor 360’s current listener moves to the new event and stops reloading the whole board.

On submit, both on_update and on_submit fire, so each submit sends two `hisab_doc_changed` events. Every listener must debounce about 1 second per doctype+name.

### B4. Where the same fact is stored twice

| Data | Stored in A | Stored in B | Risk | Proposed winner | Migration note |
|---|---|---|---|---|---|
| Van day sales, cash, online, credit | `Van Daily Report` fields `sales`, `cash`, `online`, `credit` (`van_records.py`, `prepare_report`) | A Sales Invoice is a different document and is not the van day | Staff can treat the van total as the company’s billed sale | Van Daily Report for the van day. Sales Invoice for a tax bill. Do not copy the van total onto an invoice | No copy to move. Do not add one. |
| Secondary qty at a distributor | Van Daily Report item lines | `Distributor Stock Statement` item `secondary_qty`, written by `_apply_secondary` in `van_records.py` (about line 260) and `add_secondary_qty` in `vans.py` | Edit the report later and the statement still shows the old qty | The report lines. The statement qty is calculated when the page opens | Recalculate the open statement from the reports. Do not type `secondary_qty` by hand. |
| FieldAssist SKU and lines | The uploaded file, parsed by `upload_fieldassist` (`van_records.py`, about line 796) | `FieldAssist Item Map` (`fa_sku` to item) and the report lines the user then saves | The same shop sale can sit on the van report and again on a Sales Invoice | The map is only a lookup. The qty lives on the Van Daily Report line once | Keep the map. Do not store the file’s amounts in a second doctype. |
| Distributor name, firm, GST, territory | `Customer` | `Distributor Profile` fields `customer_name`, `firm_name`, `gstin`, `pan`, `territory` (`distributor_profile.json`) | The profile shows an old name after the customer is renamed | Customer for name, GST, and territory. Profile keeps visit, KYC, cheque, and exit notes | Take a Frappe Cloud backup first. Show AJ a dry-run list of the customers that would change. Run the copy only after he says OK. Then those profile fields are display-only. |
| Pipeline stage | The documents themselves (order, invoice, delivery, payment) | `custom_pipeline_stage` and `custom_pipeline_stage_on` on the document (`pipeline.py`, and written again by `payment_sync_records.py`) | The stamp can say payment while the bill still has an outstanding amount | Compute the stage when the board loads. The stamp is a cache, not the book | `backfill_payment_stages` already recomputes the stamp. Screens must not edit it. |
| Home rupees | GL Entry and invoice `outstanding_amount` | 45 second server cache `_memo` in `desk_ux_records.py`, and 60 second `sessionStorage` in `melliflousCachedPage` (`hisab_sidebar.js`) | The screen can be up to a minute behind a payment | The documents. The cache only avoids a repeat query | No migration. A `hisab_doc_changed` event should drop the cache for that company. |
| To collect | `Sales Invoice.outstanding_amount` | GL Entry for the party | Two ERPNext numbers can disagree if a bill was not reposted | `outstanding_amount` for “to collect” on a bill. GL for cash and bank. Do not add a third total | No new store. |

## Rollout order

One pull request each. The next one starts only after AJ has accepted the one before it. Each branch starts from `main`.

| Step | What ships | What the user sees |
|---|---|---|
| (a) | `hisab_ui` plus `hisab.open_doc`, `hisab.open_party`, and `hisab.new_doc`, plus the `hisab_doc_changed` event | Nothing. No screen is switched over yet. |
| (b) | Home. Every listener must debounce about 1 second per doctype+name, because a submit sends the event twice. | Home uses the shared pieces |
| (c) | Distributor 360 | That board uses the shared pieces |
| (d) | Vans 360 | That board uses the shared pieces |
| (e) | Parties & Khata, Cash & Bank, and Reports | Those three use the shared pieces |

## PR checklist

Every future PR ticks these before AJ is asked to merge. Leave the box empty if it is not done.

- [ ] Shared `hisab_ui` pieces used. No new private CSS for a button, card, or list.
- [ ] Colours are the `--hisab-*` tokens in `hisab_theme.css`. The `desk_theme.js` palette was not used.
- [ ] Word list followed. No new “Receive payment”, “Sales Invoice”, or “Credit Note” on a button.
- [ ] Tap count for each job in this PR is written down and is 6 or fewer.
- [ ] Tap targets at least 44px. Input text at least 16px. Main action fixed at the bottom on a phone.
- [ ] Success and error use the Hinglish lines (or a new line added to that list in this file).
- [ ] Opens go through `hisab.open_doc`, `hisab.open_party`, or `hisab.new_doc`. No new direct `frappe.set_route` or `frappe.new_doc`.
- [ ] A save, submit, or cancel publishes `hisab_doc_changed` with only `{doctype, name}` for Sales Invoice, Purchase Invoice, Payment Entry, Journal Entry, Delivery Note, Stock Entry, Stock Reconciliation, Van Daily Report, and Cash Transfer.
- [ ] The page re-fetches through its permission-checked API. It does not trust names or amounts from the event.
- [ ] No new link opens a standard ERPNext form for a non-admin user.
- [ ] No new copy of money, stock, or status. The table in B4 was checked.
- [ ] Tested in the Melliflous TEST company on the live site, as each affected test user.
- [ ] Screenshots at 390px width and on a Fold 8 cover and inner screen.
- [ ] Frappe Cloud backup taken before deploy. Time of the backup written here: ________
- [ ] No role, role profile, or user permission change unless AJ wrote OK in this PR.
- [ ] No automatic WhatsApp and no automatic email.
- [ ] hooks.py doc_events handlers are appended, never replacing an existing handler.
- [ ] hisab_doc_changed is published after commit, inside try/except; a realtime error never blocks save/submit/cancel.
- [ ] No publish during import, patch, migrate or reposting.
- [ ] New JS fails quietly for users and logs errors to the console.
