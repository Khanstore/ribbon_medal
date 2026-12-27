# 18.0.2.8.1 — Personnel nameplates, measurements and notes

1. Open **Personnel**, choose an individual and select **Overview**. The first tab remains Rack estimates.
2. In Personal Details, enter the exact Nameplate (English) and Nameplate (Bengali) spellings separately from the contact name. Cap Size and Belt Size are text fields, so enter actual units or size notation, e.g. 56 cm, M or 34 1/2 in. The existing Rack Sales permission still controls visibility of these measurement fields.
3. Save the person. Internal Notes and Notes from Access are now accessible on Overview; the Notes tab is also retained. Both displays use the same existing records, not duplicate storage.
4. For Access data, upgrade both modules (Ribbon Medal 18.0.2.8.1 and Ribbon Access Sync 18.0.1.1.5). If your VBA was already updated to 18.0.1.1.4, no VBA replacement is required. The ZIP also includes the current compatible BAS file.
5. Close previously opened sync previews. Run `PreviewHolder <holder ID>` in Access. Inspect both nameplates, cap and belt sizes, and imported notes; apply only after reviewing the correct contact. Repeat for a small group before a larger export.
6. Nonblank source values update the mapped data; blank values keep the Odoo values. Access notes retain the history block and manual text outside it. Internal Notes are not written by the sync. Existing records previously imported with sizes only in Notes can be updated by re-exporting those holders. Upgrading alone does not import data.
7. Save/back up the database and filestore before upgrading. On a test database use `-u ribbon_medal,ribbon_access_sync --stop-after-init` if both modules are installed. Restart Odoo and refresh the browser. The sale, bulk order, production and delivery workflow remains unchanged.

# 18.0.2.8.0 — New production cycle

Start with [Combined Production Planner and Partial Handover (Bengali)](PRODUCTION_100_BN.md). That chapter supersedes the older delivery/production descriptions where they differ; the previous quotation, acquisition, price and bulk import rules are unchanged.

# 18.0.2.7.83 · Rack printing

Both copies share the QR and barcode layout. Award row dividers, currency labels, medal order and page breaks have been updated. See RELEASE_83.md for the upgrade and print checklist.

# 18.0.2.7.82 · Bulk review, delivery and production printing

**Bulk review.** Finish Prepare Rack Lines. Click Rows to Review or Show Review Only. Open a row, check the combined reasons and correct the contact, dates, quantities or awards. Use Resolve & Retry. The status follows the checks. Pending Preparation is counted separately. Retrying does not create a quotation. Use Create Quotation when ready.

**Delivery.** On a rack delivery with open production, choose to complete manufacturing and deliver. Missing materials open Review Material Availability. Cancel to leave that attempt unchanged, or receive the missing materials and choose Check Availability & Retry. If appropriate, select Force Availability & Confirm Delivery, then approve the warning. Supporting production runs first. The receipt form opens for the original delivery. Enter the recipient and confirm handover to validate the delivery.

**Stock warning.** Approved consumption can make stock negative. It does not create a purchase receipt. Required lots and serials still need entry. Closing the handover after successful production leaves production completed and the delivery open. Mixed transfers require separate review.

**Printing.** The production copy places the QR on the left, the order information in the middle and the barcode with its reference on the right. The ribbon rows keep their order and individual separators. The medal names print in reverse order at 105% size, preserving duplicates. Stored designs and manufacturing order are unchanged.

# Ribbon Medal 18.0.2.7.81

## Upgrade

Back up the database and filestore. Test the upgrade on a restored copy first. Replace the ribbon_medal directory with the one inside the ZIP, restart Odoo and upgrade Ribbon Medal from Apps. The manifest already loads the police units after forces and ranks. No manual CSV or XML import is needed.

## Personnel

Search Current Workplace for a police station. The directory includes 749 unit records from the supplied file. The upgrade keeps all 26 earlier external IDs, adds 723 IDs, and updates six names and three parent links across eight units only where the old default still matches. Existing manually entered units without these IDs can appear separately. Review duplicates before merging.

Personal Awards offers PRBs from Awards. Missions offers PRBs from Missions. This applies in the Personnel pages and the bulk review popup. A saved entry with an old category stays in the ledger. If a choice is missing, check the PRB Rules Category. Automatic seniority and batch calculations are unchanged. The BCS file still loads once.

## Adhesive stock

The supplied recipe quantity of 1 now means 1 gram per ribbon cell or medal. Check a physical sample before production. For example, five cells consume 5 g with the default rule. Adjust the template quantities if your actual usage differs. Module-owned bills of materials are updated during upgrade. Manual bills of materials outside the module require separate review.

An unused, uncosted single-variant item can change units in place. When existing stock, movements, cost, purchase or sales history requires a separate item, look for Gum / Adhesive Portion (legacy stock). Check the gram product's supplier, valuation, purchase price and cost per gram. Weigh remaining stock and reconcile quantity and value before using the gram product. The update does not infer physical weight or transfer existing balances. Keep the old product available for earlier orders. Review open production and frozen orders separately.

## Rack Insights

Select Production priority, enter daily rack capacity and choose the workshop schedule. You can exclude Friday, Friday and Saturday, or Sunday. The default keeps all days open. Estimates start on the next open day if today is closed. Review holidays, capacity and shortages before promising delivery.

Managers can enter optional labour per rack in the active company's currency under Estimated margin. For example, 60 in untaxed sales less 24 in materials and 5 labour each for three racks gives an estimated margin of 21. The default labour cost is zero. Estimates use current component costs. They do not change sale prices, accounting, inventory or production orders.



# 18.0.2.7.80 · Awards

The former Special category now appears as Awards. All 37 affected PRB entries use ribbon_medal.rule_category_award. The stored selection value is award. Back up your database and upgrade ribbon_medal so the migration can rename the category in place. Update any external custom filters that use the old selection value. If both CSV identifiers already exist, review the categories manually because the upgrade keeps both records.

# 18.0.2.7.79 · BCS batches

The manifest loads data/rm_bcs_batch_data.xml once. Its 41 records have ordinal names and numeric descriptions. Dates follow the supplied table. Fifteen dates are left open on new installations. Later upgrades preserve edits to these records.

Upgrading from 18.0.2.7.78 maps the matching CSV identifiers to record_bcs_N in place. Supplied dates replace previous defaults where applicable. Existing dates are retained for blank entries and dates that differ from prior defaults are preserved. Batches omitted from the XML remain available on existing installations. Review manually imported duplicates separately. Back up before upgrading. No separate import is needed.

# 18.0.2.7.78 · BCS batch reference data

The module loads data/rm.bcs.batch.csv for the 1st through 51st BCS. See docs/BCS_SOURCES.md for sources and limitations. Verify a person's actual joining date separately. This update does not write personnel service dates.

Before upgrading, back up the database and export existing batches. Match existing rows to the new external IDs ribbon_medal.bcs_batch_01 through ribbon_medal.bcs_batch_51 to avoid duplicates. The sample's exported ID and future first-batch date were omitted. Upgrading can overwrite manual edits to seeded dates. Keep verified corrections in your source CSV. No separate CSV import is needed.

# 18.0.2.7.77 · Rule categories from CSV

The manifest loads the four categories from data/rm.rules.category.csv before data/rm.prb.csv. The legacy data/ribbon_medal_data.xml entry is commented out. All 113 supplied PRB records reference the CSV identifiers. Earlier installations may retain the XML categories because they were marked noupdate. This release leaves existing records and custom references intact.

# Ribbon Medal · 18.0.2.7.76

Rack insights, grouped bulk contact checks, warehouse count review and a signed-in customer order status page. The optional local assistant adds multi-row image comparison, medal suggestions, on-device dictation where available and WhatsApp drafts. See docs/ROADMAP.md for outstanding tests.

## Ask about your shop

Open Order Control Centre → Rack insights or Rack Operations → Rack insights. Use a short question or leave the question empty and choose a topic. Fill the visible fields. Choose Show answer to preview. Open records reruns the query and opens its sources. The active company and normal access rules apply.

| Question | How to read the answer |
|---|---|
| কোন কোন অর্ডারের ডেলিভারি বাকি আছে? | Confirmed orders with open rack lines, earliest promised date first. Full ordered quantities are shown for open lines. |
| আজকে কতগুলো রিবন তৈরি করতে হবে? | Set racks per day. The open production queue uses the full quantities of eligible lines and counts today as day one. It excludes stock-only lines. Check actual reservations and materials before assigning work. |
| Customer history | Select the customer or wearer. The latest 40 orders show whole-order amounts. For personnel, check their usual fastening and any exceptions. |
| Duplicate contacts | Select one person. Compare other active contacts with equal BP or normalized mobile in this company and shared contacts. No automatic merge. |
| Review awards | Select a wearer. Compare current eligible ribbon names and repeated quantities with the last confirmed ribbon snapshot. Review custom layouts before making any corrections. |
| কোন রিবনের স্টক কম? | Managers select a warehouse. Check free quantities against minimums. Coverage includes tracked items used in recent rack production and products with configured minimums. |
| আগামী মাসে কী লাগবে? | Managers select a warehouse and days. Expected use is the previous 30 days of completed rack MO consumption multiplied by forecast days divided by 30. Gap is expected use plus minimum less free stock, floored at zero. Incoming deliveries are excluded. |
| গত মাসে কত লাভ? | Managers can see prior calendar month estimated material margin. Alternatively clear the question and use Past days or select a bulk order for all its confirmed lines. Values use untaxed line subtotals in company currency less current component costs. Deposits, missing recipes and zero or unavailable costs are excluded. Labour, overhead and returns are excluded. |

The summaries are rule-based. A question chooses a topic. Select the customer, warehouse, period or bulk order explicitly. Results show a limited preview. Use Open records to see source records. Review costs and inventory before taking action.

## Stock counts and customer access

Open Inventory Audit, scan the warehouse and choose Review count on a quant issue if you also have Inventory manager access. Verify the physical count, unit, location and pending transfers. The shortcut opens Odoo inventory review. Only apply an adjustment after independent confirmation. If the inventory action is unavailable, the quant opens for review only.

Signed-in customers can visit /my/rack-orders on the shop website. The page shows up to 50 confirmed orders linked directly to the user's contact in the current company, with the promised date and rack status. Shared unit contacts and individual wearers may have different visibility. No private review or recipient data is added to this page.

## Other modules

Install ribbon_medal_ai for photographs, dictation and messaging. Open Local assistant from the control centre with Rack Sales access. See its operator guide. Tailoring reads customer rating colours when both apps are installed and the user has Rack Sales access. Existing checkout and handover instructions follow.

# Ribbon Medal 18.0.2.7.75 · Operator guide

This section supersedes earlier instructions for payment collection, delivery, rates and fastenings. Older sections below describe previous versions.

## Create personnel and configure ribbons

Save the person with the correct rank, force and service dates. Check Acquired awards and the three rack estimates immediately. Open Acquisitions to verify an unexpected zero. Saving refreshes the ledger for that person. It does not grant unverified awards.

In Configure Rack, search directly in Person. Check the suggested fastening and last-order note. A person’s Preferred fastening takes priority. Otherwise each of the last ten confirmed ribbon orders gets one vote. With at least three orders, a majority decides between pin, Velcro and mixed. Mixed orders use the median pin proportion. Without a majority the latest order wins. With no history the company default applies, initially Safety Pin.

Set Rack Qty to 5 and Safety Pin to 3. Velcro should become 2. Editing Velcro balances Safety Pin in reverse. Use regular preference restores the suggestion. Repeat last mix scales the last order to this quantity. A warning draws attention to a mixed or unusual last order. Check the estimated price and stock before applying.

A mixed request creates two quotation lines so the correct materials follow each type through production. Edit each resulting line separately. A bulk line or one with special backing or instructions must be split at its source. Confirmed snapshots stay locked.

## Internal reviews

Open Review Customer on the partner or order. Enter a factual comment and optionally link the order. Managers can choose a rating. Scores run from 0 (Unrated), 1 (Very Bad), 2 (Bad), 3 (Rough), 4 (Excessive Bargaining), 5 (Bargaining), 6 (Average), 7 (Good), 8 (Better), 9 (Very Good) to 10 (Best). Leave the rating blank for a comment alone. Choose 0 to clear the colour.

The company rating appears on the customer and sale forms with a coloured accent. Internal Reviews shows author, date and order. Add a follow-up to correct a previous entry. Keep comments factual and private. Scores are manual and have no effect on pricing or stock. They are omitted from customer receipts.

## Collect payment

1. Confirm the quotation and open Order Control Centre → Collect payment with billing access.
2. For an invoiceable order without an invoice, review the new draft. An eligible existing draft is reused. Verify customer, quantities, prices, taxes and total. Cancel leaves the draft available.
3. Confirm Invoice & Continue posts the invoice and opens payment registration. An existing unpaid posted invoice goes directly to payment. Select the journal and actual amount received. Confirm only after receipt. Closing this second dialog leaves the posted balance unpaid.
4. Check Invoices & receipts for shared bills, credits, multiple drafts or incompatible billing details. Orders invoiced on delivery may require delivery first.

## Hand over goods

Finish production and reserve the full quantity. Validate the outgoing rack delivery. Choose Personnel, Representative, Unit representative or Courier. Select an existing contact or enter the collector’s details. Representatives and couriers need a name and mobile. Add rank, BP, workplace, relationship, notes and a signature as appropriate.

Verify the collector and goods, then choose Confirm Handover & Deliver. Details are saved against the validated transfer. One collector applies to the selected deliveries for a single order. Process different collectors separately. Cancelling this dialog leaves delivery pending. Production already completed by a combined action stays complete.

Use the delivery’s Handover tab or the sale order’s Handovers tab to print the receipt. The receipt contains personal details. Limit distribution to authorized recipients. Older transfers are not backfilled.

## Investigate missing stock

Managers can open Rack Operations → Inventory Audit. Choose the active company’s warehouse and reservation age and click Scan Warehouse. Review each finding and open Moves to trace receipts, component consumption, production and deliveries. Reservation age uses the move’s last update. Shared catalogue designs may appear.

For example, a negative ribbon row can result from forced consumption. Check the finished product’s output move and destination, then compare reservations and subsequent deliveries. Rebuild BOM is available for eligible missing bills of materials after confirmation. It cannot restore lost inventory. The scan never posts an adjustment, completes manufacturing or releases a reservation.

## Point rates and optional tools

The module now loads eligible missing company rates from the bundled point_rates.csv through a manifest XML loader. Compare existing rates, especially intentionally free items, against a pre-upgrade export. An old zero without a stored company value can appear missing. Restore intentional zeros using the rate editor.

The separate ribbon_medal_ai add-on provides local Bangla and English order suggestions and a ribbon photo comparison tool. See its README.md for setup and limitations.

# 18.0.2.7.74 · Confirmation and payment

**Collect payment** in Order Control Centre checks invoices on a confirmed order. With billing access, an eligible cashier can create and post an invoice in one step. An existing suitable draft is posted first. Open posted balances go to the payment wizard. Choose the journal and amount received, then confirm. Closing the wizard without payment leaves the posted invoice outstanding. Use Invoices & Receipts to review it. A partial payment leaves the balance due. Shared invoices, multiple drafts, credits and incompatible billing details require review. A delivery-based order may need delivery first. Use Create Invoice for a down payment when appropriate.

**Confirm quotation** reserves matching finished racks on the order delivery. Stock-only lines have priority. A fully reserved order is Ready. A partial reservation stays on the delivery. Read the shortage warning and use Check Availability after restocking. Stock-only lines never start an MO automatically. For mixed lines use Start Production for the shortfall. Manufacture Everything and customer-supplied medals remain production work. Confirm & Start Production combines these steps. Verify the actual goods before validating delivery.

The upgrade does not reprocess existing confirmed orders. Test a new quotation first. For an older unstarted order use its existing fulfillment action.

# 18.0.2.7.73 · Medal artwork and finished rack stock

This release includes 107 medal PNGs. IG Badges A through F are ribbon-only in the supplied decoration CSV. Their ribbon artwork stays available. The catalog index omits the six medal paths.

After upgrading ribbon_medal, open Configuration → Reload Module Images as a manager. Manually uploaded images are protected. Use Update Rack Images on affected decorations to rebuild saved previews. Check existing IG records if you previously customized their flags.

The six matching IG badge PRB seed records are also ribbon-only. Reload skips disabled artwork types.

In Configure Rack, select Safety Pin or Velcro and click Refresh Stock. Before selection the catalogue row shows the base product only. With a fastening selected, the panel looks up the matching production recipe without creating stock products. A missing match shows zero. Dashes indicate unavailable data or disabled tracking. Click an item name to see warehouse moves, or its reserved quantity to check reservations. Look for a completed move into this warehouse and any later deliveries before repeating production. A negative ribbon row is component consumption and does not prove a finished rack was received. This upgrade does not adjust quantities.

# 18.0.2.7.72 · Updated point rates

The bundled data/point_rates.csv contains five amounts for each of the 113 standard awards. To apply them, select the company and open Ribbon Medal → Configuration → Point Rates → Update from CSV. Leave the upload empty, select Preview Rates, review the changes and select Apply Rates. Repeat for each company as needed. Inactive fields remain protected. Upgrading alone does not apply the file.

The bundled amounts supersede earlier examples when applied. PPM now has 30, 600, 600, 500 and 500. Rajat Jayanti has 15, 150, 150, 100 and 100. The order is ribbon, tunic, mini, tunic deduction and mini deduction.

# 18.0.2.7.71 · Ribbon artwork

The main ribbons folder supplied 29 replacement PNGs. The other 84 ribbon files still contain sample artwork. Medal and attachment files are unchanged. The Kanban preview centres the artwork in a 120 × 120 area and keeps the original proportions. Dual-type cards still show the medal first.

Upgrade ribbon_medal and refresh the browser. To reload the files manually, use **Ribbon Medal → Configuration → Reload Module Images**. Existing manual uploads are protected. For saved rack combinations, open the affected decoration and click **Update Rack Images**.

# 18.0.2.7.70 · Decoration Kanban repair

Open Ribbon Medal → Decorations → Ribbons / Medals. The card shows the medal whenever Is Medal is checked, even if both types are selected. Otherwise it shows the ribbon. If the chosen image is missing, the card identifies it. Open the card to edit the artwork.

Stop the Odoo process that serves this database. Back up your database, filestore and locally edited module images or CSV. Replace the ribbon_medal directory with the extracted directory from this release. Restore local artwork and CSV changes before upgrading. Keep older copies outside the configured addons paths.

Run Odoo once using the normal configuration with -d YOUR_DATABASE -u ribbon_medal --stop-after-init. Verify the upgrade finishes successfully, then restart with the usual parameters. If the same missing URI field message returns, check the loaded addons path and XML file for an older copy.

# 18.0.2.7.69 · Decoration cards

Open **Ribbon Medal → Decorations → Ribbons / Medals**. The default Kanban view shows the medal image when Is Medal is checked, including dual-type awards. Otherwise it shows the ribbon image. If artwork is missing, the card identifies the missing image. Click a card to open the existing form or switch to List for table view.

# 18.0.2.7.68 · Production shortages and CSV rates

## Complete an order

Open **Ribbon Medal → Order Control Centre** and scan or select the order. After physical production, confirm **Complete Production**. If reserved stock is sufficient, production completes normally. When materials are short, review the manufacturing orders, required quantities, reservations and missing amounts. A component supplied by a supporting manufacturing order may appear short until that order finishes.

- **Check Availability & Retry** checks again after stock has been replenished and attempts normal completion.
- **Force Availability & Complete** records actual consumption even if recorded stock is short. Confirm only when the materials were physically used. Stock can become negative. The affected manufacturing orders record the override. Delivery stays open.
- **Force, Complete & Deliver** is offered only after choosing **Complete & Deliver**. Confirm physical handover before approving the listed deliveries. Payment remains separate.
- **Cancel** leaves the production attempt unapplied. For tracked materials, enter the actual lot or serial numbers in Manufacturing. Resolve partially picked materials there as well.

Rack Production access is required. Combined completion also requires Rack Delivery access. Use **Ribbon Medal → Rack Operations** for the existing Sales, Production, Delivery and bulk menus according to your roles. Refresh the browser after the upgrade.

## Set prices from a file

1. A Ribbon Medal manager opens **Ribbon Medal → Configuration → Point Rates → Update from CSV**. Check the active company. Download the template or use the included data/point_rates.csv.
2. In Excel keep the seven headings and the External ID column. Enter numerical amounts in company currency. Ribbon, Tunic and Mini are point prices. The two deduction amounts are subtracted for customer-supplied medals. A blank preserves the saved value. Zero explicitly sets a free rate or zero deduction.
3. Save as UTF-8 CSV and upload. Alternatively, edit the file deployed in the module and leave the upload empty. Choose **Preview Rates**. Review each old and new amount and the count of inactive cells skipped.
4. Choose **Apply Rates** and confirm. Close the window without applying to cancel. Inactive prices and unlisted records stay unchanged. The template includes 113 standard records. Use the editable list for custom awards and the separate Attachment Rates menu for devices.

Use a decimal point without currency symbols or thousands separators. The importer accepts comma or semicolon delimiters. Duplicate IDs, invalid amounts and excessive deductions block the update. Back up the file outside the module before upgrading.

# 18.0.2.7.67 · Active ribbon and medal rates

A rate is active when the PRB enables that type and the corresponding linked decoration also enables it. With no linked decoration the PRB flag alone applies. Deactivating a type preserves its saved prices. Upgrade ribbon_medal to create the stored eligibility fields. Review draft racks after changing award types and keep a backup of any custom artwork before deploying.

| Enabled type | Editable amounts |
| --- | --- |
| Ribbon only | Ribbon |
| Medal only | Tunic, mini and both deposit deductions |
| Both | All five |
| Neither | None |

Open **Ribbon Medal → Configuration → Point Rates**. Greyed cells show the saved amounts. The PRB form hides inactive fields and the list flags missing prices only for active types. Check both the PRB and its linked decoration if a rate is unexpectedly inactive. Re-enable the type to use the saved amount again.

**Set / Copy Rates** shows rates applicable to at least one target and, when selected, the source. Copying a ribbon-only award leaves every medal amount alone. The same rule applies to future-award defaults. An explicit zero still updates an active rate.

Exports retain saved amounts for backup. Include Ribbon rates active and Medal rates active to distinguish usable values. Imports ignore inactive price columns, including blanks and zeroes. When an import changes flags and prices together, the resulting flags govern the update.

New calculations skip disabled points, their linked device charges and associated deductions. Review existing draft quotations separately. For previously prepared bulk racks, run **Refresh from Acquisitions** and review the changes before quoting or confirming. Confirmed order prices stay unchanged.

# 18.0.2.7.66 · Image library


These numbered samples are placeholders. Their colours and symbols do not identify real awards. Replace them before issuing customer previews or publishing products.

1. Open index.csv in Excel and look up the exact award. PPM is sample 017. PPM (Sheba) is 010. Rajat Jayanti is 018.
2. Replace the PNG files under ribbon_medal/static/src/images/ on the Odoo server. Keep the same folder, spelling, case and extension. For PPM use ribbons/ppm.png and medals/ppm.png. Export a real PNG instead of renaming a JPEG. The CSV is a lookup guide. Editing it does not change the mapping.
3. Install or upgrade ribbon_medal once. For later PNG changes choose **Ribbon Medal → Configuration → Reload Module Images** as a Ribbon Medal manager. Check the result and reopen the product. Keep the same files on all servers.
4. Open the affected decoration and click **Update Rack Images** to rebuild previously saved rack combinations. The loader leaves generated rack variant artwork alone.
5. Keep your own copy of the artwork folder outside the module. Copy it back before upgrading to a later release. Back up both database and filestore for manually uploaded artwork.

| Folder | Recommended pixels | Use |
| --- | --- | --- |
| ribbons | 432 × 156 | Full ribbon, without device |
| medals | 240 × 640 | Full medal, transparent background |
| attachments | 432 × 156 | Centre the device on a transparent canvas for ribbon overlays |
| accessories | 512 × 384 | Catalog and material templates |
| defaults | Match the corresponding row above | Shared samples for custom records without a catalog mapping |

Use still PNG files up to 10 MB and at most 4096 pixels on either side. Different proportions may be cropped by the rack renderer. Odoo can resize uploaded files. Both Size S and L inherit the same template image unless the variant has its own image.

Empty template images are populated. Replacing a file updates templates that still use the last imported artwork. An existing manual upload is kept. To opt back into file management, back up that upload, remove the template image, save and reload. Missing or invalid source files are skipped and logged. Files in the static folder can be publicly accessible. Store only public product art here.

# 18.0.2.7.65 · Set prices before quoting

A Ribbon Medal manager should select the company and open **Ribbon Medal → Configuration → Point Rates**. Edit each award or mission in company currency. Mini means the messkit medal. The last two columns are deductions for a medal supplied by the customer.

| Standard award | Ribbon | Tunic | Mini | Tunic deduction | Mini deduction |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rajat Jayanti | 15 | 150 | 125 | 100 | 75 |
| PPM | 30 | 600 | 550 | 550 | 450 |

Only these standard records receive initial values in the active installation or upgrade company. PPM (Sheba) is separate. Check other companies, custom records and highlighted zero rates. An unpriced point contributes zero. Neither the product price nor the customer's pricelist fills it in.

1. Select similar awards and choose **Set / Copy Rates**. Choose a source or enter the applicable amounts. Applying updates only the active rates shared by the source and each target. Select **Also use these rates for future awards** to set defaults for new awards in this company.
2. Open **Configuration → Attachment Rates**. Enter each device charge separately. These start at zero. The acquisition's attachment takes priority over the award default. Each occurrence adds its fee and contributes no extra points.
3. For spreadsheet updates, export existing PRB or attachment records with External ID and the relevant rate fields. Keep External IDs unchanged and import through the corresponding record list. Verify a small sample first.
4. Review the personnel estimates and create a test quote. One of each example award costs 45 for ribbons, 750 for tunic medals or 675 for mini medals before extras. Depositing both medals leaves 100 for tunic or 150 for mini. Depositing only PPM leaves 200 for tunic or 225 for mini. Attachments and applicable fastening charges remain payable.
5. On a multiple-rack order enter the total quantity actually deposited across all copies. The deduction is spread across the copies. In bulk orders, Individual and Average rates take precedence, including explicit zero. A deposit can reduce a negotiated point to zero. Special rack prices remain separate overrides.

Changes apply to new calculations. Check previously prepared bulk lines and saved draft quotations separately. Refresh the design and review negotiated prices before confirmation. The upgrade does not rewrite accepted prices.

# Order Control Centre · 18.0.2.7.64

## Set up once

Upgrade ribbon_medal in a test database, restart Odoo and reload the backend assets. Open **Ribbon Medal → Order Control Centre** or use the button on a saved rack quotation. Give operators the required rack roles and standard Odoo access to the orders, companies, stock and manufacturing records they handle. Starting a manufacturing run requires Rack Sales and Rack Production. Completing manufacturing requires Rack Production. Delivering requires Rack Delivery. Combined completion requires both Production and Delivery. Use Billing access for payment registration.

Set your scanner to keyboard mode with Enter after each scan. Test on the same database that printed the slip. Code 128 holds RM- followed by the database order ID. The same code works after confirmation. QR opens the backend using the Odoo base URL. Use a phone-accessible server address and sign in with a staff account. A localhost URL on the shop computer will not reach it from a phone. A scan gives no additional permissions.

## Counter to workshop

1. Choose **New quotation**. Set the customer and add the rack lines. Check each recipient, fastening, stock choice, deposits and price. Save the quotation. Use **Order Control Centre → Print order** and retain the production copy. Packaging labels print on sheets, one per ordered rack.
2. Scan in the search box. You can also type a quotation number, name, BP, phone or mobile. Check the customer and number. Choose the correct result when several match. Scanning only retrieves information.
3. Expand a rack row for its notes and linked MOs. Use **Stock / Production** to review stock or revise permitted details. Standard Odoo forms are available through the order, manufacturing, delivery and invoice buttons. Return via the breadcrumb and refresh after changes.
4. Select **Confirm quotation** to defer production or **Confirm & Start Production** to use the saved stock choices immediately. A stock-only order may need no manufacturing. For an already confirmed order, **Start Production** acts on remaining unstarted lines.
5. After actual fabrication, choose **Complete Production**. Review shortages in the material wizard. Enter required tracking details and resolve other production checks in the MO.
6. Use **Collect payment** to create or reuse an eligible invoice and register the amount received. Odoo controls posting, journals and reconciliation. Check shared invoices and credits separately. Delivery never records a payment.
7. At handover select **Validate Delivery** or **Complete & Deliver**. Review the confirmation carefully. The combined action processes all outstanding rack-only deliveries on the order. Mixed transfers or partial shipments require review in Inventory. On a delivery form, Validate offers a choice for pending linked production to authorized users. That prompt applies only to the selected transfer. Cancel leaves production untouched.
8. Use **Deliveries & returns** for the standard return workflow. Use **Invoices & receipts** for accounting documents. A cancelled quotation can be reviewed via order history.

## Daily monitoring

Use the count buttons for workflow stages and overdue orders. Overdue means a commitment date before today. Due today uses the same commitment date. The shortage filter flags unreserved or partially reserved raw moves for review. Unpaid invoices shows posted customer invoices with a balance. The order stage describes rack fulfillment and is independent of invoice status. Lists load 30 orders at a time and details show 40 lines per page.

# Ribbon rack fastening in 18.0.2.7.63

1. Open **Ribbon Medal → Configuration → Fastening Rules** as a manager. Check the pin product before production. The supplied pin rule uses the existing **Ribbon Kathi (Mounting Bar)** stock item from the standard template. Select your actual safety pin product here if it has a separate inventory record. Leave the ribbon set template FASTENER slot in place.
2. Use a separate tracked product for each Velcro width. The supplied products are stocked in metres. Choose your existing inventory products if appropriate and enter opening stock or receive purchases before production. Width comes from the product, so include it in its name.
3. Set the first and last ribbon rows, product and centimetres per rack. Zero in Max Rows means unlimited. Avoid overlapping bands or gaps. Shrink an existing range before extending its neighbour. Rules apply across companies.

| Fastening | Ribbon rows | Per finished rack |
|---|---|---|
| Safety Pin | All | 1 pin |
| Velcro 0.75″ | 1–2 | 12 cm |
| Velcro 1.5″ | 3–4 | 12 cm |
| Velcro 4″ | 5 and above | 12 cm |

**Individual order.** In Add Ribbon Rack Line, select Safety Pin or Velcro. Review Per Rack. For a special request tick Override Fastening Material and select a width product, length in cm and optional extra selling price per rack in company currency. Apply Rack. The personnel quotation shortcut starts with Safety Pin. Reopen Configure Rack through Stock / Production → Rack Preview / Stock before confirming to change it. Use separate lines for different fastenings.

**Bulk order.** Choose Default Ribbon Fastening before generating quotations. Blank Fastening Override uses that default. Set a different choice on individual personnel rows as needed. After quotation creation edit the quotation line. Website requests converted to bulk orders follow this same staff selection process.

**Production.** Check the choice before confirming. Confirmation resolves the current rules and freezes the recipe. The production list identifies the fastening and groups raw materials by inventory product. For seven new 3-row racks, use 0.84 m of 1.5″ Velcro or seven pins. Finished stock supplied directly requires no new materials. Check exact finished stock for custom designs after confirmation. Use Revise Before MO for changes before production. Existing confirmed orders retain their saved design. Medal racks and award devices remain separate.

# Ribbon Medal — User Manual

## 18.0.2.7.62 · Personnel overview and award editing

The overview shows service duration in calendar years, months and days through today or retirement. When the date is missing, click **Edit Confirmation Date**, enter the date and save the personnel form. Under **Awards & Missions**, use the trash icon at the right of the appropriate Personal Awards or Missions row, then save. Discard cancels pending edits. Repeated entries can be removed individually.

## 18.0.2.7.60 · Rack prices, retirement and images

An attachment selected on the acquisition takes precedence over the PRB default.
An attachment can contribute to a medal rack price even though its image appears only on ribbons.
Individual and Average bulk rates, including an explicitly entered zero, still take precedence in their respective modes.
Previously prepared prices and confirmed quotations are not repriced by the upgrade.

Service age counts completed years from Service Confirmation Date through today or the retirement date, whichever comes first.
A Batch award may start on the retirement date. A later start falls outside service.
Manually recorded awards and missions remain on the ledger.

On the Decoration and PRB forms, each image and its label follow the corresponding Is Ribbon or Is Medal checkbox.
Re-enabling a checkbox shows the saved image. Upgrade the module from Apps after replacing the module directory and restarting Odoo.
The upgrade regenerates stored medal rack pictures, so allow time for existing racks.


In Configure Rack, choose **Edit personnel** next to the selected person. Save the personnel form to refresh the draft preview, estimated price, stock and medal quantities. Repeated awards display the device chosen on each acquisition. The preview leaves the shared stock product image intact.

The production copy prints a serial for each rack order line and a separate row for each ribbon line or medal part. Qty, Rate and Price appear once per rack order line. Rate is the sales unit price, Price is the line subtotal, and Total, Paid and Due use the same order and invoice amounts as the customer copy.

## Changes in 18.0.2.7.59 — Medal descriptions and personnel performance

Medal Part and Medal Rack descriptions now show awards in reverse sequence.
Repeated awards are printed repeatedly (Darfur + Darfur), and the size stays
at the end. Existing part descriptions are refreshed during upgrade in batches.
Existing combination identities, BOMs and stock are preserved. Historical frozen
order snapshots are not rewritten; new snapshots use the corrected medal text.

Personnel ledger searches and price/count calculations have been optimized.
All features from 18.0.2.7.58 remain included, including Access Order Notes,
DOCX/Bengali import, bulk preparation before quotation, point-rate reports,
stock reservation review and the website showcase.

Upgrade the existing module (do not uninstall). Back up the database and filestore,
replace the addon folder, stop Odoo and run its module upgrade against the correct
database. For your Docker service, from the compose directory:

```sh
docker compose stop odoo18
docker compose run --rm odoo18 odoo -d YOUR_DATABASE -u ribbon_medal --stop-after-init
docker compose up -d odoo18
```

Close old Personnel/bulk tabs and reload after upgrading: live ledger technical
row IDs have changed. Verify a repeated-medal person, both medal sizes, and bulk
Points/Products and Rates before generating new quotations.

Version **18.0.2.7.59** · Odoo **18** · SM Ashraf

## Changes in 18.0.2.7.58 — Access order notes

Two optional multiline fields are available on Personnel records:
- `rm_note`: **note saved from Access orders**
- `rm_specials`: **Specials from Access DB**

Find them in **Access Order Notes** on the dedicated Personnel form, and in
**Personnel → Service Info** when opening a person through Contacts. Both
fields are editable with the normal contact editing permissions and support
standard Odoo contact import/export. They store text only; they do not alter
awards, pricing or production instructions automatically. Existing records
start empty unless values are imported or entered.

Replace the addon and upgrade `ribbon_medal` in the correct database before
opening forms. An upgrade creates the two database columns. Restart alone
does not update the database schema.


## Changes in 18.0.2.7.57

### Inventory tracking
The eight standard products (Ribbon Kathi, Ribbon Rack, Tunic Medal Rack,
Meskit Medal Rack, Medal Set Backing, Gum, Rexcin for Ribbon and Packaging Box)
now have Track Inventory enabled. Fresh installations use the XML defaults;
upgrades update the existing XML-linked products once, including noupdate data.
Prices, units and opening quantities are not changed. Enter the actual opening
stock through Inventory when necessary. Other catalogue products keep their
existing settings.

### Review and use reserved stock
1. Open Configure Rack and click a nonzero **Reserved** quantity.
2. Reservation Details lists the order, person/customer, quantity and unit,
   deadline, delivery and component MO. Open Order / Open MO / Open Transfer
   lets you inspect each document. Viewing this list makes no stock changes.
3. Apply and confirm the receiving rack order first. Reopen Configure Rack,
   select the donor reservation and click **Use for This Order**.
4. Review both orders and the quantity. If several component moves match,
   select the receiving move. Click **Transfer and Replace** and confirm.
5. The selected quantity is unreserved from the original move and reserved
   on the receiving move. A replacement MO is linked to the original demand.
   Exclusively linked incoming MOs are reused where they already cover the
   additional shortage. Normal completion of that MO supplies the original
   demand; use Check Availability if reservation is not automatic.
6. For a receiving finished rack whose fulfillment has not started, the action
   starts mixed fulfillment, reserves remaining free stock and manufactures
   the balance. A stock-only donor is changed to mixed fulfillment.

Both sales and production permissions are required for transfer. The transfer
and replacement are one database transaction and both orders receive a log.
No delivery is validated and no MO is completed by this action.

Automatic transfer is limited to matching stock products in the same company,
warehouse and stock location. Picked, completed, packaged or customer-owned
stock, shared component batches and incoming supply shared across demands
require manual review. A receiving move with open incoming supply is blocked
to avoid duplicate production. Parts require an existing receiving component
move; start the receiving production first, then review its existing supply.
Opening reservations from an unsaved/new rack can inspect donors, but cannot
transfer until the rack line is applied and its sale order is confirmed.

### Points and Products and Rates reports
The tabs are now **Points** and **Products and Rates**. After Prepare Rack
Lines completes, use the bulk order Print menu for either report. A quotation
is not required. Points shows size, quantity, total points and a separate
attachment quantity list. Products and Rates shows award quantities/rates,
attachment quantities/rates, award amounts, attachment amounts and totals.
The average rate is award amount divided by award points; attachments never
enter this calculation. Zero prices remain valid. Both reports use the same
prepared/active data as the bulk order screens, with company and customer
headings. Refresh preparation after changing personnel acquisitions.

### Upgrade and acceptance checks
Replace the addon folder with this package and upgrade ribbon_medal in the
correct database. Restart Odoo and reload browser assets. For Docker Compose:

```bash
docker compose stop odoo18
docker compose run --rm odoo18 odoo -d YOUR_DATABASE -u ribbon_medal --stop-after-init && docker compose up -d odoo18
```

Use `-i ribbon_medal` instead of `-u` only for a fresh installation. Check both
reports before creating a quotation. In a test database reserve two identical
racks for order A, transfer one to confirmed order B, and verify A retains one,
B reserves one, and one replacement MO is linked to A. Complete the replacement
normally and check A's reservation. Verify a second click does not repeat the
same transfer. Database-backed tests are included but were not run here.


This manual describes the current workflow. The previous manuals are retained under `docs/archive` for historical reference; their automatic issue, trimming and automatic production-completion instructions do not apply to new orders.

For a unit list, start with [Bulk Rack Orders](#10-bulk-rack-orders). After confirming the quotation, use [Print the Production and Materials List](#11-print-the-production-and-materials-list) to prepare the workshop quantities.

## 1. Purpose and personnel records

Use the app both as a personnel decorations register and as Khan Store's quotation, stock, production and delivery tool. Personnel are Contacts marked **Is Personnel**, with an ID number, force, rank, posting and service information.

On a customer or contact record, use **Contact Details** for the main address, tax details, phone, mobile, email, website, language and tags. This tab opens first for ordinary contacts and companies. Records marked **Personnel** open on **Personnel → Service Info**. You can switch to **Contact Details** from there. **Contacts & Addresses** contains the related people and delivery or invoice addresses.

Create or find a person before adding rack lines. Enter official award declarations when received; otherwise enter the customer's reported awards. Keep the source/reference in the award record's available notes or reference fields. This release does not introduce a separate declaration approval process.

The acquisition ledger continues to combine personal awards, missions, automatic seniority and batch rules, with existing exclusions and custom overrides. Automatic rules remain enabled. Changes to personnel or awards affect future rack designs, never silently change an accepted order.

The supported rack kinds remain Ribbon Rack, Tunic Medal Rack and Meskit Medal Rack. A **ribbon row** means an assembled row of ribbons; an **order line** means one customer's rack requirement on a sale order.

The decoration catalogue includes separate entries for the four mission pairs that previously shared an identifier. Add ribbon and medal artwork on the decoration record so it can appear in rack previews.

## 2. Initial setup

1. Assign **Rack Sales**, **Rack Production**, and **Rack Delivery** as needed. A single employee can hold all three. Ribbon Medal **Manager** includes all three and can configure master data and review material recovery.
   In Odoo's standard access rights, give the employee who prepares new rack designs **Extra Rights → Product Creation**. Give the employee who confirms or starts designs that need new bills of materials **Manufacturing → Administrator**.
2. Review forces, ranks, decorations, PRB rules and automatic seniority/batch settings.
3. Review manufacturing set templates, component products, sizes and bills of materials. Configure the standard fixed materials and any required user-selected defaults. A missing product configuration must be resolved before starting work.
4. Enable **Track Inventory** on every ribbon, medal, row, medal part, complete rack and accessory that should be deducted from inventory. Record accurate opening stock using standard Inventory adjustments. An old virtual “unit” record is not an opening stock quantity.
5. On product templates set **Rack Low Stock Minimum**. Zero means that only unavailable stock is flagged. The setting is shared by that product template's variants; each variant's actual quantity is checked separately.
6. Under **Rack Operations → Backing and Pin Options**, configure your options. This requires Manager access.

### Backing and pin configuration

Each option has a name, kind, company, stock product, quantity and selling-price adjustment.

- With **Replace Standard Materials** empty, its quantity is added once per rack, in its product's inventory unit.
- With replacement products selected, the option replaces those existing BOM products in their existing quantities, with unit conversion. All replacements must use compatible UoM categories. The configured quantity is not used in replacement mode.
- **Price Adjustment per Rack** is an addition to or subtraction from the standard rack price, in company currency. For a replacement, enter the price difference rather than charging for the whole standard material again.
- Backing and pin cannot replace the same standard product.
- A backing or pin that changes an assembly's recipe creates a distinct stock identity. Standard stock with different materials is not treated as a match.

If a standard template intentionally omits a user-selected backing, add it as a configured per-rack option. Configure its quantity to cover the entire rack. Do not leave other required materials unresolved in the standard BOM.

## 3. Create a quotation

1. Open or create the sale order for the buyer.
2. Use **Add Ribbon Rack Line**, **Tunic Medal Rack**, or **Meskit Medal Rack**.
3. Select the person and enter the number of identical racks. Quantities must be positive whole numbers. Different people can have separate lines on the same order.
4. Review the image and warehouse stock in **Configure Rack**. Select the fulfillment choice. For medal racks, enter customer-supplied medals as totals for the order line. Click **Apply Rack**.
5. Open **Stock / Production** on the line. Select backing, review the ribbon fastening or medal pin, enter special instructions, and review **Stock Details**. These choices and instructions are printed on the quotation and rack worksheet.
6. Review the final price. Shortages are informational and do not prevent quotation preparation or acceptance.

The **Quote Ribbon Rack**, **Quote Tunic Medals** and **Quote Meskit Medals** buttons on a Personnel profile open **Review Personnel Awards** when the requested rack has no eligible awards. Enter verified awards or missions, or correct the rank and service confirmation date for automatic eligibility. Save, then click the quote button again.

Customer-supplied medals are not received into inventory, valued, tracked as customer property, or given their own stock movements. Only their medal selling value is deducted. Their ribbons, devices, backing, pins and assembly remain chargeable and consumable.

Example: for Shadhinata, Rajat Jayanti and Seniority 1, when the customer supplies the Shadhinata medal, only that medal is excluded from store consumption. All three ribbons, the other two medals and other configured materials remain required.

For several identical racks, one supplied medal reduces the total order charge once. Its value is divided by the line quantity when calculating the unit price.

## 4. Stock visibility

In **Configure Rack**, the top-right image shows the selected person's layout using the available award artwork. **Warehouse Stock** beside the person and quantity shows the complete rack and matching ribbon rows or medal part. **Free** is stock available to reserve. **Reserved** includes physical stock already allocated, with a separate label for quantities reserved for this line. **Waiting** shows other deliveries and manufacturing demands that still need stock. Use **Refresh Stock** to check again.

Open **Rack Preview / Stock** from the workbench to check the saved design. For a custom backing or pin, the exact stock figures appear after confirmation establishes the product identity.

**Stock Details** shows the selected order warehouse's live quantities for the complete rack and its components:

| Column | Meaning |
|---|---|
| Required | Full recipe quantity for this order line, less supplied medals |
| On hand | Physical inventory quantity |
| Reserved | Quantity already committed in standard inventory reservations |
| Available | On hand minus reservations |
| Shortage | Required minus available, never below zero |
| Status | Available, Low Stock, Out of Stock, or Untracked Inventory |

Exact ribbon rows, medal parts, finished racks and raw accessories appear in the breakdown. Parent assemblies and their components are separate alternatives: do not add their stock quantities together. The full recipe table is not a net purchase suggestion after every possible stock reuse.

The commitments section identifies orders, personnel, products and movement states for matching items awaiting fulfillment. A reserved rack awaiting delivery is the same stock, not an extra quantity. No rack stock is reserved just by viewing or accepting a quotation. Confirmation creates its waiting delivery entries; the fulfillment action reserves or manufactures.

The complete rack and intermediate assembly rows stay visible. **Materials and accessories** is collapsed by default; expand it to see the individual ribbons, medals and other materials, then collapse it again. Order commitments remain visible below.

Use **Refresh Availability** before making a fulfillment decision; another employee may have reserved stock since the screen was opened. Reservations are ultimately checked against actual stock moves, not the displayed estimate.

## 5. Confirm and revise

**Confirm** freezes the specific design, complete recipe, quantity, price, person reference, option labels and special instructions. It creates the rack delivery and reserves available stock as specified below. Confirmation alone does not manufacture or deliver racks. In the draft rack workbench, **Confirm Sale Order** confirms the entire quotation; its message explains why production cannot start yet.

If a correction is needed before any MO exists, open the workbench and click **Revise Before MO**. Existing reservations are released and the previous snapshot is recorded in the sale order chatter. Make the correction deliberately. To adopt newly changed awards, reselect the person using the configuration wizard. Applying the fulfillment choice freezes the revised design again.

Once any MO has been created for the line, including a subsequently cancelled MO, revision is prohibited. Cancel the affected line and add a replacement. Other order lines are unaffected.

## 6. Choose stock or manufacturing

Select a fulfillment choice in **Configure Rack** or **Stock / Production** for each line. **Apply Rack** saves your choice.

| Choice | Result |
|---|---|
| Reserve Stock Only | Reserve available matching racks immediately. After restocking, use Check Availability on the same delivery. No MO is created. |
| Reserve Stock + Manufacture Rest | Reserve available finished racks; create MOs for the shortage. For production, reuse exact available rows or medal parts and manufacture their shortages. |
| Manufacture Everything | Manufacture the entire finished quantity and its manufactured subassemblies, even when matching stock exists. Raw materials are still consumed from inventory. |

For quantities that require production, click **Apply Choice / Start Production**, or select whole lines in **Rack Operations → Sales** and click **Start Selected Lines**. Each selected line starts independently within one transaction. If a selected line fails, the request rolls back.

There is no manual split into production batches. An automatic split between finished stock and a manufacturing shortage is allowed. Longer ribbon rows are never cut down to match shorter ones.

For orders using customer-supplied medals choose **Reserve Stock + Manufacture Rest** or **Manufacture Everything**. Mixed mode skips complete finished racks but can reuse matching medal parts and other subassemblies, then assembles the rack with the customer’s medals. Stock-only fulfillment is not appropriate when customer medals must be installed.

Starting manufacturing needs the Production role as well as Sales. One employee may have both. Starting stock-only fulfillment needs Sales. Shortages in purchased raw materials remain visible; staff arrange purchasing and receiving through normal Odoo operations.

## 7. Manufacture and deliver

1. Open **Rack Operations → Production**. Every MO has its originating rack line and special instructions.
2. Receive missing raw materials and reserve components.
3. Select finished rack MOs in Manufacturing Orders and choose **Mark as Done**. Inside one MO, use **Produce All**. When a confirmation opens, review the supporting orders and material shortages.
4. Open **Rack Operations → Delivery**. Use **Rack Packing** to check the recipient, rack design and demand under **Ribbons**, **Tunic Medals** or **Meskit Medals**. Use **Operations** to check picked quantities and validate physical handover.

Delivery never completes manufacturing. Production is blocked when tracked materials are short, and delivery is blocked while the line still has open MOs. Rack MOs and delivery lines are handled in full quantities. New sales share one outgoing transfer for the racks and any compatible ordinary products, which appear under **Other Products**. Validate the transfer once all active rack lines are fully picked and their manufacturing is complete. If a rack line is cancelled, the other lines remain on the transfer. Previously created transfers retain their original stock documents.

## 8. Cancellation and recovery

Use **Cancel This Line**, not direct cancellation of a managed MO or transfer. Open work and reservations for that line are cancelled; its commercial quantity becomes zero. The frozen snapshot and chatter retain its original requirement. Other lines continue.

If work has started, materials have been picked/consumed, or a supporting MO is complete, a Manager must record a **Cancellation / Recovery Decision** and perform the cancellation. The app does not invent stock returns. Completed goods remain in inventory; use standard stock returns, unbuild or scrap operations as appropriate and document them in the recovery decision.

Already delivered goods use standard returns and credit notes. Review any existing invoices or payments when cancelling a commercial requirement; cancellation does not automatically issue a credit or refund.

## 9. Upgrading existing installations

Back up and upgrade a staging copy first. Existing personnel and master records remain. Old issued units and MOs are retained as history, but new fulfillment uses standard inventory quantities and reservations.

A line with an older issued-unit link cannot start a second fulfillment through the new workbench. Finish or cancel that legacy work using its existing documents, then create a replacement line if necessary. Existing MOs must now be explicitly completed before delivery; delivery no longer completes them for you. Reconcile legacy virtual counts against physical inventory before relying on availability.

See `VALIDATION_REPORT.md` for completed checks and the live-database checks still required.

## 10. Bulk Rack Orders

A bulk order has one **Responsible Partner** and one personnel row per recipient. Each prepared row can link one quotation line per requested type, including Ribbon Rack, Tunic Medal Rack and Meskit Medal Rack. The bulk list keeps the serial from the source file and shows the person, rack product, ordered quantity, points, extensions, and unit price.

Open **Ribbon Medal → Rack Operations**. The **Rack Sales** role gives access to **Bulk Orders** and the quotation's **Bulk Order** smart button.

### Create the order

1. Open a draft sale quotation and click **Bulk Order** in the smart buttons. The quotation's customer is suggested as the responsible partner. Use this route when the unit is already the customer on a quotation.
2. For a new quotation, go to **Rack Operations → Bulk Orders → New**, enter a recognizable name, and select **Responsible Partner**. This partner becomes the customer when you click **Create Quotation**.
3. Choose **Upload Personnel List** to use a file. For a manual batch, use **Add a line** in **Personnel**. Select an existing person or enter a name, ID number and mobile for matching. Set **Default Ribbon Quantity**, **Default Tunic Medal Quantity**, and **Default Meskit Medal Quantity** before adding rows. Open a row to enter its separate ribbon, tunic and meskit quantities, confirm a rank, or record notes.
4. Click **Prepare Rack Lines** after entering or correcting rows. Review the rack counts, points, and subtotal under **Prepared Totals**, the size breakdown under **Points**, and rates under **Products**. Open a personnel row to see each prepared rack and its unit price.
5. Click **Create Quotation** to preview ready and blocked items by rack type. **Create Ready Quotations** creates drafts for the ready racks. Use the **Quotations** tab to open them. Review the rest on **Backorder**, correct the personnel data or rates, then prepare changed designs before clicking **Process Backorder**. Newly ready racks join a matching editable quotation or go on a follow-up draft when the earlier quotation has been confirmed. Confirming each quotation creates its own delivery. For a bulk order started from an existing quotation, **Prepare Rack Lines** updates that draft directly.

The header displays requested quantities separately from prepared totals. Zero in a type's quantity field skips that type. On import, map **Ribbon Quantity**, **Tunic Medal Quantity**, and **Meskit Medal Quantity**. A supplied value, including zero, takes precedence over its header default. A generic Rack Quantity column maps to ribbon quantity. Changing a header default later updates that type on every existing draft personnel row, including rows with imported or manually entered quantities. Reapply any per-person exceptions after changing the header.

The three quantity fields stay editable on draft personnel rows after preparation. Click **Prepare Rack Lines** to apply changes to prepared racks or the linked draft quotation. A positive quantity adds a rack or updates the existing line. Zero removes that type. Clear any customer-supplied medals before removing their line. Resolve pending quantity changes before confirming.

### Upload and map a list

The importer accepts Word DOCX, UTF-8 CSV, XLSX, PDF, JPG and PNG. Use headings in the first row. XLSX uses the first worksheet. For a multi-page PDF, repeat the same columns and headings on each page. The file limit is 5 MB, with up to 2,000 personnel rows, 64 columns and 50 PDF pages.

PDF reading uses `pdfplumber` in Odoo's Python environment. The importer reads searchable tables directly and uses OCR for visible tables on scanned or print-to-PDF pages. PDF OCR uses the PDFium renderer supplied with current `pdfplumber` releases. The OCR path accepts up to five pages needing OCR per PDF, with up to 100 personnel rows and 24 columns per scanned table. Use a clear, upright image showing the complete ruled table. JPG and PNG images are limited to 20 megapixels.

1. Click **Upload Personnel List**, select the file, and click **Read File**. For OCR, choose **English** for an English-only roster or **Bangla and English** for a Bangla or mixed roster.
2. Check **Rows Found** and the **Column Mapping**. Adjust each **Map To** value using the example next to the source heading.
3. When **Review People** is available, open it. Compare the source and extracted rows. Edit the fields, check English name spellings, and clear **Include** for rows you want to skip. Use the optional columns to edit dates and notes or set a **Confirmed Rank**. Tick the review confirmation.
4. Click **Import People** to save the personnel rows. Review the saved list, then click **Prepare Rack Lines** to match contacts and calculate the requested racks and their pricing.
5. For larger orders, the preparation screen shows progress and runs batches of up to 50 rows. Use **Pause After This Batch** to stop safely. Return to the bulk order and click **Continue Preparation** to resume. If a browser request stops, completed batches remain saved.
6. After preparation, correct any rows marked **Review** and click **Prepare Rack Lines** again to retry them. Duplicate BP and mobile checks cover the entire bulk order.
7. Review points and rates, then click **Create Quotation** to review and process the ready items.

| Column in the unit list | Map to | How Ribbon Medal uses it |
|---|---|---|
| No., serial, or list number | Serial | Preserves the source identifier for review, production, and packing |
| Name or English transliteration | Name (English) | Updates the English name of a verified person and supplies the Contact Name on creation |
| Bangla name | Name (Bangla) | Preserves the original spelling and suggests an editable English spelling when one is missing |
| BP number or Personnel ID | BP / ID Number | Matches a personnel ID and supplies a missing ID when linking or creating |
| Mobile number | Mobile | Compares equivalent local and international Bangladesh formats and updates the verified contact |
| Rank | Rank | Resolves the rank by code or name, with aliases for common Police ranks |
| Joining date | Joining Date | Saves the actual joining date under Personnel → Service Info |
| Service confirmation date | Service Confirmation Date | Saves the date used by the personnel service age and seniority rules |
| Rack quantities | Ribbon Quantity, Tunic Medal Quantity, Meskit Medal Quantity | Blank cells use the corresponding header default |
| Extension count | Extensions per Rack | Supplies the count used in the pricing breakdown |
| Medal, Hill, Mission, RAB and other flags | Keep in Source Details | Retains the values with the row for review |

Map at least one of BP / ID Number and Mobile. Keep identifier cells as text in spreadsheets to preserve leading zeros. Use **Ignore** for columns you want to omit.

Date columns accept Excel dates, `DD/MM/YYYY`, and `YYYY-MM-DD`. The value `12/11/2000` means 12 November 2000. Blank cells preserve dates already saved on the Personnel record.

### Automatic Police service dates

When you save a new person with a Police rank, **Joining Date** uses the date you enter or import. If it is blank, the app reads digits 3 and 4 of a ten-digit BP number and uses 1 January of that year. Bangla digits work too. If **Service Confirmation Date** is blank, the app uses the joining date as its initial estimate for service awards. Enter the official confirmation date when available. The rules use that date in preference to the estimate.

The bulk row shows **Saved Joining Date** and **Saved Service Confirmation Date** under **Personnel Match**. After upgrading, run **Prepare Rack Lines** on an existing draft bulk order to fill missing dates and retry the rack. The app uses the selected Police rank or the rank already saved on the linked contact.

### Import a Bengali Word list

1. Save the list as **Word Document (.docx)**. Use an editable table with one row per person. Include Name and BP / ID Number or Mobile headings. Bengali headings such as নাম, বিপি নম্বর, মোবাইল নম্বর and পদবি are recognized.
2. In the bulk order choose **Upload Personnel List**, upload the DOCX and click **Read File**.
3. Review the column mapping, including Joining Date and Service Confirmation Date.
4. Choose **Review People**. The original Bangla name appears beside its suggested English spelling. Bengali digits in identifiers, quantities and dates become English digits. Leading zeros are retained.
5. Correct English spellings where necessary, check the confirmation box and click **Import People**. Then use **Prepare Rack Lines** to match contacts and calculate racks.

Multiple personnel tables must repeat the same headings. Repeated headings inside a table are removed. Unmerge personnel cells before import. The limit is 2,000 people and 5 MB per file.

When BP or mobile links an existing person, an existing Latin English name is retained if the imported English value equals the automatic suggestion. A manually edited English spelling is applied when it differs from that suggestion. Original Bangla names are saved separately. Bengali police ranks use the existing rank mapping.

The Word reader runs locally on the Odoo server using its existing XML libraries. For old .doc files, save as .docx first. For a Word file containing a photographed list, export to PDF or upload the picture to use the existing OCR importer. Bengali text must be Unicode. English spelling suggestions should be checked against official records.

### Set up local OCR

Install Tesseract 5 and its `eng` language data on the machine or in the container running Odoo. Add `ben` for Bangla. Run `tesseract --list-langs` on that machine to check the installed languages. Ribbon Medal finds Tesseract on the server `PATH` or in the standard Windows Tesseract-OCR installation folder. An administrator can set `ribbon_medal.tesseract_path` in Odoo's system parameters to the full executable path. For a Windows installation this can be `C:\Program Files\Tesseract-OCR\tesseract.exe`.

OCR runs on your Odoo server. The review screen marks uncertain OCR text, and the English suggestions can be corrected to match the person's official spelling. OCR and Bangla name imports require review confirmation before updating contacts.

### Match, correct and retry

Open a row with the form icon at the right of the **Personnel** list. The review reason appears under the person's name. Check the BP number, mobile and dates under **Imported Details**. Use **Personnel Match** to select an existing person or confirm the rank. Additional values from the upload are under **Source Notes**. If an older import stored a date there, copy it to the corresponding date field before inserting the person.

Click **Insert as Person** to process just the open row. A verified match links the existing contact. An unused ID and a name allow the app to create a new Personnel contact and link it. The contact appears in **Select Existing Personnel** and **Linked Personnel**. On an older draft row with a verified contact and an empty selector, click the same button to fill it.

- BP and normalized mobile determine the contact match regardless of the roster rank. A unique compatible match links the existing contact and uses its saved rank. If the contact has no rank, a valid rank from the row can fill it. Conflicting identifiers and multiple matches still require review.
- When both identifiers are unused, the importer creates and links a person from the name and ID. The standard Personnel record requires an ID even when a mobile number is available.
- Rows that share identifiers or serials, point at conflicting contacts, or need a rank decision show **Review** and explain the issue. Processing continues with the next row. For a date error, correct the date under **Imported Details** and retry.
- A linked row stays in **Review** when the available service details and awards produce no rack. Follow its review reason to select **Confirmed Rank**, supply the service confirmation date, or record verified awards and missions in **Review Awards**. Check **Source Notes** for uploaded service flags, then run **Prepare Rack Lines** again.
- To retain a duplicate row as a source reference, mark **Exclude from Order** on that row. If you inserted the person from one of the repeated rows, correct or exclude the extra row before preparing the rack.
- To change the quantity, backing, pin, instructions, or fulfillment choice on a prepared row, use its **Stock / Production** button. Edit the draft quotation line before confirmation. Prepared totals use the actual quantity on that line.

The bulk header and source rows lock when the quotation is confirmed. Review outstanding rows first if they belong on the same quotation.

### Resolve contact matches

Open **Resolve Contact Match** from a row in Review. Compare the BP and mobile results and use **Open Contact** to inspect a candidate. Enter any corrected identifiers, or choose **Match by BP Only** or **Match by Mobile Only**. **Save and Recheck** uses the corrected or chosen identifier and keeps the source fields visible. BP-only matching can create a new person with a name and BP. Mobile-only matching requires an existing contact. Duplicate warnings list the affected serials and the duplicated field.

### Points and rates

**Points** groups the prepared racks by size for ribbons, tunic medals and meskit medals. Each award on a rack contributes one point per ordered copy. Extensions apply to ribbons.

Choose a **Rate Mode** for each type in the bulk order header. On **Products**, each award shows its point count, rate and amount.

| Rate mode | Entry and calculation |
|---|---|
| Auto | Uses the existing rack pricing. The award table shows catalog rates. |
| Individual | Enter a positive rate per award point. The footer displays the weighted average, total amount divided by total points. |
| Average | Enter one positive per-point rate at the bottom of the table. Each award row displays that rate. |

Rates, rate per point, and amounts display in the bulk order currency. Saving a rate updates the prepared price as soon as all required rates for that rack are present. The row's **Priced** indicator shows whether its unit price is ready. **Prepared Subtotal** adds the currently priced racks before tax. Use **Apply Point Rates** to validate all required rates before creating the quotation. On an existing draft, saving rates or opening the quotation updates available point prices. The Products table shows award amounts before accessory adjustments, customer-supplied medal deductions, and taxes. The quotation shows the resulting unit prices and totals.

### Refresh from Acquisitions

On a draft bulk order or personnel row, click **Refresh from Acquisitions** to preview awards added to or removed from the prepared rack. Click **Apply Refresh** to update prepared racks or the existing draft quotation lines. The ordered quantities are kept. Existing individual rates are reused by award. Enter rates for any newly added awards before confirmation. Confirmed designs follow the existing revision and cancellation workflow.

## 11. Print the Production and Materials List

On a confirmed bulk order, click **Print Production and Materials**. For a regular confirmed sale containing ribbon or medal racks, click **Production List** on the sale order. The bulk printout uses its own personnel lines. The sale order printout covers its confirmed rack lines.

| Report section | What the workshop sees |
|---|---|
| Finished Racks | Exact rack configurations grouped together, with required, stock, made and to-make quantities |
| Ribbon Rack Lines and Medal Parts | Identical intermediate assemblies grouped across finished designs, with their combined requirement and stock/manufacturing split |
| Ribbons, Medals, Accessories and Other Materials | Required amounts for planned and open manufacturing, current material reservations and the shortage in the order warehouse |
| Recipient Allocation | The finished rack, original bulk serial, person and ordered quantity |

Before fulfillment starts, **Manufacture Everything** shows its planned recipe and **Reserve Stock + Manufacture Rest** shows the remaining requirement after finished stock reservations. **Reserve Stock Only** shows its waiting rack demand. After the fulfillment action, print again to use the actual manufacturing orders and stock allocation. **Made** shows completed manufacturing and **To Make** shows open manufacturing.

For example, if Rack 1 and Rack 4 use the same ribbon line, their quantities combine in the assembly section. A finished rack allocated from stock reduces the assembly requirement. A ribbon line allocated from stock reduces the raw material requirement for that line. The printout includes the accessories needed for the racks that still require assembly.

The materials table shows **Untracked inventory** for items with inventory tracking turned off. For those items, the workshop still sees the quantity required.

Use **Apply Choice / Start Production** or **Start Selected Lines** to allocate stock and create the manufacturing orders. Use the printout to prepare work and the recipient allocation to pack it.

## Warehouse configuration

This workflow uses a one-step Stock-to-Customer delivery warehouse. Confirmation and starting rack fulfillment in a two-step or three-step delivery warehouse are blocked with a configuration message. Existing standard non-rack routes are unchanged.

## Fixes in 2.7.30

The person wizard preview now calculates the price directly and safely handles a saved, unsaved or absent sale order. It no longer builds a temporary sale line that could trigger the sale-order language singleton error.

On upgrade from 2.7.29, missing waiting deliveries are prepared for frozen, confirmed, unstarted rack lines in one-step warehouses. Existing active transfers and legacy issued units are preserved. Applying fulfillment reuses the waiting transfer. Ready-stock-only orders do not require tracking settings on raw materials that will not be consumed. Materials actually used in MOs must still be tracked.

## Changes in 2.7.31: first racks, material units and the personnel workspace

**Customer-supplied medals:** the selector now opens a saved configuration wizard. Award names and acquired quantities are read directly from the person's current automatic/personal/mission/custom entitlement sources, not from previously generated racks. Columns distinguish **Acquired per Rack**, **Required for Order**, and **Customer Supplies**. Choose **Refresh Awards** after saving changes to personnel eligibility. A person with no eligible medals gets an empty-state explanation, not blank award rows.

**Existing grams-versus-Units errors:** go to **Rack Operations → Material Unit Review** as a Ribbon Medal Manager, or use the same button in the rack workbench. It lists incompatible fixed-product template rules. Enter the actual quantity in the product's stock unit, tick **Apply**, and click **Apply Reviewed Quantities**. Nothing is changed until you explicitly supply that quantity. If the material should actually be stocked by weight, select/create a suitable weight-based stock product in Set Templates instead. Never assume 1 gram equals 1 portion or 1 Unit.

After correcting rules, refresh stock details or confirm again. Invalid cached generated row/part/rack BOMs are rebuilt using the corrected rules; their old records are archived and retained. Confirmed snapshots and existing manufacturing orders are not rewritten. For a variable-product rule (such as ribbon or medal) or a manually created BOM, use the exact material/BOM named by the error to correct its setup in Set Templates or Manufacturing.

**Rack Report:** printing now reads product and part stock directly. It no longer generates or validates a BOM, so a draft order can be printed while material configuration is being reviewed.

**Personnel form:** a service/decoration overview shows posting, acquired award count, rack order lines, pending deliveries and rack quotation shortcuts. A single **Personnel** workspace groups Service Info, Awards & Missions, all three Rack Displays, Acquisitions, Customisation and Compare. Native contact/address/business fields and other apps' tabs remain available. The rack modal now uses the full width for the medal list and hides an empty preview image.

Saving a default quantity refreshes points and rates for prepared or linked draft personnel. Prepare new personnel once to resolve their rack designs. Use **Refresh from Acquisitions** to rebuild older drafts after award changes. Repeat ribbons contribute one point per occurrence. The **Products** tab shows attachment product quantities and charges separately from award points and the average rate. Ribbon attachment requirements also appear on **Points**.

The **Production and Materials List** numbers each finished rack and repeats its number on the recipient rows. Rack lines and medal parts, and then recipient allocation, each start on a fresh page when present. Finished quantities from stock reflect actual delivery allocation. Made shows completed production, To Make shows planned or open production, and Waiting shows uncovered demand. Reprint after stock or production changes.

The rack order's **Production Copy** prints ribbon rows and the medal part details. Long copies start on separate pages. The print layout estimates the space needed from row content.


For duplicate BP numbers, the earliest numbered row is eligible for preparation and later duplicates go to Backorder. An already quoted row keeps priority on reruns. Correct contact conflicts before preparing the selected row.

In **Products**, attachments follow the rack type's rate mode. Auto uses the attachment catalog price. Individual uses the product's entered rate. Average uses the separate **Rate per Attachment Unit**. Use **Rate Set**, **Award Rate Set**, or **Attachment Rate Set** to mark a deliberate zero when the field already displays 0.00. Reopen **Create Quotation** to initialize attachment rates on prepared orders from earlier versions.

Use **Rack Delivery** on a confirmed sales order to open its transfer or create the missing one. Start manufacturing through **Apply Choice / Start Production** in the Rack Workbench.


### Start Bulk Production

Open a confirmed sales order and select **Start Bulk Production**. The preview estimates finished stock, production quantities and material shortages using each rack line's fulfillment choice. Select **Start Production** to reserve stock and create MOs. Compatible lines share a finished-rack MO within the sales order. Lines with customer-supplied medals keep their own MO. Select the finished rack MOs and choose **Mark as Done**.

- If a confirmation opens, review the linked ribbon rows, medal parts and material shortages. Shortages shown are measured before the supporting orders produce stock.
- Choose **Force Availability & Complete** to complete the supporting orders first and then the selected racks. Odoo reserves available stock before consuming the remaining material shortage. This can create negative stock at the source location. The MO chatter records the approved shortage.
- Choose **Cancel** to close the confirmation. To consume a tracked material, enter its actual lot or serial and quantity on the affected MO.
- After production, open **Rack Delivery** to review and validate the transfer.

Cancel all active lines in an open shared MO together. Each line keeps its own delivery allocation. The production report lists attachments with the other material requirements and orders recipient allocations by List Serial. The recipient label includes the rank and BP when available.

## Website showcase and online requests

After upgrading Ribbon Medal, visit **/ribbon-medals** on your Odoo website. The first website's navigation includes **Ribbons & Medals**. For another website, add a menu link to the same path from the website menu editor.

The page showcases ribbon racks, tunic medal racks and messkit medal racks. Visitors can choose quantities, enter contact and optional personnel details, add instructions in Bangla or English and send a request. A confirmation page gives a request reference. Prices and delivery are agreed through your quotation.

Open **Rack Operations → Website Orders** to receive requests. Select or create the Responsible Customer from the submitted contact details, then click **Create / Open Bulk Order**. For an individual request, the app creates one personnel row with the requested quantities. Check BP, rank and awards before preparing racks. For a unit request, the app creates a bulk-order heading and records the requested totals in its chatter. Upload the unit's personnel list there and allocate quantities before preparing racks.

Continue with **Prepare Rack Lines → Create Quotation**, then your usual confirmation, production and delivery workflow. The confirmation reference lets you find the original website request. Repeating Create / Open Bulk Order opens the linked record.

The product photography is an AI-generated illustrative arrangement, labelled on the page. Replace it with your own product photography when available. The page uses the website's existing header and footer.
