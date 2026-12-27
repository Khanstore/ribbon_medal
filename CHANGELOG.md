# 18.0.2.8.1 · Personnel measurements and Access notes

Personnel → Overview now labels the existing English and Bengali nameplate fields clearly, moves cap and belt sizes into Personal Details, and displays Internal Notes and Notes from Access. The Notes tab, existing field permissions, and Rack estimates default are retained. Pair with Ribbon Access Sync 18.0.1.1.5 to fill the measurement fields from Access. No new database fields or migration are needed.

# 18.0.2.8.0 · Combined production and partial delivery

Warehouse-scoped combined planning for confirmed individual and bulk orders, exact recipe groups, earliest delivery priority, smaller runs and optional extra stock. Finished-rack-only operations menu, retained supporting work, automatic dependency-first completion and shortage review. Shared MO links, separate recipient allocations, native partial delivery/backorders and handover history. Combined packing labels, two comparison controls and compact rack report spacing. See docs/PRODUCTION_100_BN.md and docs/DEVELOPER_MANUAL.md.

# 18.0.2.7.99 · Personnel form layout

Rack estimates is the default first tab. Show warehouse information above the tabs on the right. Keep the summary visible across tabs and display rack cards directly below the tab bar. Preserve image comparison, pricing and order workflows.

# 18.0.2.7.98 · Ribbon Rack variants

Rack Combination and Fastening are independent attributes on the original Ribbon Rack template. Select the fitting on drafts and create only requested pairs. Migrate verified legacy combinations without changing variant IDs. Rack Display opens first and compares the selected design to the latest confirmed order. See docs/RIBBON_VARIANTS_98_BN.md.

# 18.0.2.7.97 · Custom comparison and fastening stock

Compare the calculated and selected rack by type. Show exact alternative stock on demand. Rework through a production order with full reservations. Keep existing configured products and create new fitted ribbon variants on the shared template. See docs/FASTENING_97_BN.md.

# 18.0.2.7.96 · Personnel dashboard

Open the dedicated profile from Personnel. Compare current and previous rack designs, inspect stock and recent orders, and create drafts for selected racks. Full contact details remain accessible under More. See docs/PERSONNEL_96_BN.md for upgrade checks.

# 18.0.2.7.95 · Ready stock and additional production

Manufacture catalogue racks without a customer. Add optional units to an individual or bulk production run. Keep customer demand separate and deduct supplied medals once. Record usage per confirmed recipient line. Group Rack Sales by order and display the partner. Update artwork and PRB thumbnails. Batch pending transfer counts, reuse image layers and shared production report quantities, and normalize phone lookups.

# 18.0.2.7.94 · Bulk manufacturing and stock availability

Group identical quantities inside each production batch. Build the ordered delivery destination list once per batch. Fetch sibling assemblies together in the production preview. Look up commitments once per company in each stock panel computation. Keep stock reservation and supplied materials per recipient.

# 18.0.2.7.93 · Bulk order quantities and pricing

Group identical prepared attachment plans after resolving each person. Reuse manual pricing within one rate application for matching snapshots and quantity. Group simple positive header edits with per-row fallback on failure. Keep live quotation pricing and conflict handling separate.

# 18.0.2.7.92 · Bulk processing and confirmation performance

Reuse catalogue designs within a single order. Batch eligible ledger reads, compact repeated duplicate messages, group identical staging writes and reuse validated delivery moves. Reuse draft report details and standard pin labels. Add product lookup indexes and comparison tests. Matching rules, pricing, stock priority and approval steps remain unchanged.

# 18.0.2.7.91 · Ribbon artwork

Updated 24 ribbon files. Retained the separate Yugoslavia image. Catalog reload skips decoding when both source and saved image match the previous import. Custom product images stay protected.

# 18.0.2.7.88 · Retirement, RAB/SRB and rack printing

Shows the retirement date with completed service, adds a separate RAB/SRB mission and keeps production rows together. Pair with Ribbon Access Sync 18.0.1.1.2.

# 18.0.2.7.87 · Structure, live preview and bulk preparation

See [README](README.md) for the file index, workflow updates, validation and upgrade procedure. Earlier migration notes are in docs/upgrade/.

# 18.0.2.7.83 · Rack printing

Both copies share the QR and barcode layout. Award row dividers, currency labels, medal order and page breaks have been updated. See docs/archive/RELEASE_83.md for the upgrade and print checklist.

# 18.0.2.7.82 · Bulk review, delivery and production printing

Adds delivery shortage review, individual bulk row retry and production print changes. Updates Constable and Nirapotta. Reduces repeated bulk lookups and grouped dashboard counts.

# 18.0.2.7.81 · Police units, award selection and adhesive stock

The uploaded directory contains 749 police units. Personal Awards and Missions now use separate category filters. Adhesive stock, purchasing and recipes use grams. Rack Insights adds workshop closure days and optional labour estimates. See docs/archive/RELEASE_81.md for upgrade steps and stock checks.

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

# 18.0.2.7.75 · Checkout, delivery and personnel

Includes invoice review before posting, representative handover and receipt, split fastenings with preference history, immediate personnel refresh, company ratings and comments, missing rate loading and warehouse audit. See docs/USER_MANUAL.md and UPGRADE_NOTES.md. The local assistant is optional and packaged separately. Earlier release notes below are historical.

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

The Decorations Kanban uses the existing medal and ribbon fields directly. The temporary computed URI field and its import have been removed. The original action and view IDs are unchanged.

# 18.0.2.7.69 · Decoration cards

Open **Ribbon Medal → Decorations → Ribbons / Medals**. The default Kanban view shows the medal image when Is Medal is checked, including dual-type awards. Otherwise it shows the ribbon image. If artwork is missing, the card identifies the missing image. Click a card to open the existing form or switch to List for table view.

# 18.0.2.7.68 · Production shortages and CSV rates

Upgrade ribbon_medal on a test copy first. Preserve any replacement PNGs and edited CSV outside the module before installing a new release. Find Rack Operations inside Ribbon Medal. The Order Control Centre now offers a shortage review for Complete Production and Complete & Deliver. Point Rates supports an explicit CSV preview and update. No rates are imported automatically by this change. See the [user manual](docs/USER_MANUAL.md) and [validation report](docs/VALIDATION_REPORT.md).

# 18.0.2.7.67 · Active ribbon and medal rates

A rate is active when the PRB enables that type and the corresponding linked decoration also enables it. With no linked decoration the PRB flag alone applies. Deactivating a type preserves its saved prices. Upgrade ribbon_medal to create the stored eligibility fields. Review draft racks after changing award types and keep a backup of any custom artwork before deploying.

# Ribbon Medal 18.0.2.7.66

Includes replaceable sample artwork. Review the [image guide](static/src/images/README.md) and [file index](static/src/images/index.csv) before installation. Upgrade in staging and check the product images before publishing. For upgrades from before 18.0.2.7.65, also review the pricing instructions below.

# Ribbon Medal 18.0.2.7.65

**Before issuing new quotations**, open Ribbon Medal → Configuration → Point Rates and Attachment Rates for each company. Only the standard Rajat Jayanti and PPM awards receive initial rates in the installation or upgrade company. Check all zero rates. Zero is a valid price and there is no fallback to a product price.

This version adds five rates per award, a separate charge per attachment and a manager tool for copying rates. It removes the showcase font import, corrects rack padding and adjusts the Awards and Missions headings. See [the user manual](docs/USER_MANUAL.md) and [validation limits](docs/VALIDATION_REPORT.md).

## 18.0.2.7.64

Adds the Order Control Centre, Code 128 and QR tracking, rack packaging labels and a manufacturing confirmation dialog on eligible delivery orders. The shortcut checks material availability and keeps the existing manual shortage review separate.

## 18.0.2.7.63

Configurable ribbon rack safety pin and Velcro rules, per-order overrides, bulk defaults, frozen materials and production reporting. Reuses a single catalogue BOM read per design.

# 18.0.2.7.59

Reverse duplicate-preserving medal descriptions; remove global acquisition window; batch personnel counts, ledger and prices; index person lookups. Updated manuals and migration.

# Ribbon Medal 18.0.2.7.58

Add rm_note and rm_specials as optional stored text fields on res.partner.
Display both under Access Order Notes on the Personnel form and Contacts →
Personnel → Service Info. Update user and developer manuals.
Upgrade the module to create database columns. No acquisition, price or
manufacturing calculation is changed. Medal text reversal/repetition and
personnel performance work are pending, not included in this small release.

# Ribbon Medal 18.0.2.7.57

- Enable stock tracking for the eight requested standard products, with an upgrade migration.
- Click reserved stock quantities to inspect originating orders, recipients and stock operations.
- Transfer compatible unpicked reservations with confirmation and replacement production; log both orders.
- Rename Points and Products and Rates tabs.
- Add two independently printable bulk-order PDF reports, usable before quotation creation.
- Update user/developer manuals and include regression tests.

Limitations: shared production batches, picked/packaged/customer-owned stock and already-supplied receiving moves require manual review. Odoo installation, transaction tests, browser operation and PDF rendering have not been verified in a running Odoo environment here.

# 18.0.2.7.56

Add a ribbon and medal website showcase, bilingual online request form, confirmation references and a Website Orders inbox. Staff can convert verified requests to the existing bulk-order workflow.

# 18.0.2.7.55

Import editable Word DOCX personnel tables through the bulk-order mapping and review wizard. Reuse automatic Bengali transliteration, digit normalization and rank matching. Preserve existing English contact names when the import supplies an automatic spelling suggestion.

# 18.0.2.7.54

Complete selected rack MOs and their linked supporting orders from one confirmation. Review material shortages, reserve available stock first, and explicitly approve consuming any remaining shortage.

# 18.0.2.7.53

Identify finished rack manufacturing orders from catalogue links and delivery destinations as well as the product flag. Keep component orders in their own filter.

# 18.0.2.7.52

Add separate Manufacturing Orders filters for finished racks and supporting rack lines or medal parts.

# 18.0.2.7.51

Start Bulk Production previews inventory and groups compatible rack shortages into shared manufacturing orders. Production reports include attachments, show recipient rank and BP, and sort by List Serial.

# 18.0.2.7.50

Reduce repeated work when preparing or repricing bulk racks. Select the earliest BP row and defer later duplicates. Allow explicit zero rates and apply rate modes to attachments. Fix the production report serial cell and add a rack delivery recovery action.

# 18.0.2.7.49

Review ready racks in a quotation wizard, create drafts by rack type, and track deferred items on Backorder. Recalculate prepared quantities on save, preserve repeated ribbon occurrences, and itemize attachment charges. Add rack details, matching rack serials and section page breaks to the production reports.

# 18.0.2.7.48

Create one compatible outgoing transfer per sale order and show rack movements by type on its Rack Packing tab. Keep a separate stock move for each recipient line and validate whole rack quantities together.

# 18.0.2.7.47

Prepare rack designs, points and prices on a bulk order before using Create Quotation. Changed header defaults propagate to existing draft personnel rows. Rate fields and Products totals display in the bulk order currency.

# 18.0.2.7.46

Import up to 2,000 personnel rows without creating the quotation. Prepare racks in resumable batches with progress, indexed contact matching, and reuse of identical rack variants within each batch.

# 18.0.2.7.45

Apply saved individual point rates to draft quotation unit prices and refresh point prices when opening a writable draft from the bulk order.

# 18.0.2.7.44

Set ribbon, tunic medal and meskit medal defaults independently. Edit quantities on draft personnel rows and apply the changes with Prepare Rack Lines.

# 18.0.2.7.43

Add mixed bulk rack types, per-person quantities, point summaries, and independent Auto, Individual and Average pricing. Preview and refresh draft acquisitions. List affected serials in duplicate reviews and resolve contact conflicts and invalid mobile numbers with editable corrections.

# 18.0.2.7.42

Link a unique BP or mobile match regardless of the roster rank. Use the matched contact’s saved rank and retain review for conflicting identities.

# 18.0.2.7.41

Initialize missing Police Personnel service dates from a supplied joining date or the BP joining year. Fill blank dates on linked bulk rows when preparing racks. Show the saved dates on the row and give a specific review reason when the service rules cannot supply a rack.

# 18.0.2.7.40

Fill **Select Existing Personnel** after **Insert as Person** links a contact. Add **Review Awards** to bulk rows and open the same editor from Personnel quote buttons when a rack has no eligible awards. Read saved service details when calculating the first ribbon rack.

# 18.0.2.7.39

Add local OCR to Bulk Orders for JPG, PNG and PDFs whose visible tables need recognition. Review editable rows and Bangla-to-English name suggestions before import. Save the approved Latin spelling and the original Bangla name.

# 18.0.2.7.38

Give each bulk personnel row a dedicated form with its review reason, imported details, personnel match, ribbon rack and source notes. Add **Insert as Person** to create or link the contact for that row before quotation preparation.

# 18.0.2.7.37

Add separate **Joining Date** and **Service Confirmation Date** mappings to the bulk personnel importer. Suggest both from common column headings, save valid dates to Personnel, and flag invalid dates for row-level correction.

# 18.0.2.7.36

Move address, tax and contact controls into **Contact Details**. Open this tab for regular contacts and companies, and **Personnel** for records marked as personnel. Document where to find **Rack Operations** and which role gives access to Bulk Orders.

# 18.0.2.7.35

Add ribbon-only Bulk Orders with CSV, XLSX and searchable PDF mapping, verified personnel links, source serials and recoverable review rows. Prepare standard quotation lines, calculate weighted point and extension totals, and apply special unit rates. Print grouped rack, assembly and material quantities from confirmed designs and manufacturing orders.

# 18.0.2.7.34

Use the updated decoration CSV with blank seed image fields. Assign distinct external IDs to the four conflicting mission entries and link their award rows to the correct decorations. Keep the legacy IDs for the records imported under those IDs by previous versions.

# 18.0.2.7.33

Show the rack image and exact warehouse stock in Configure Rack. Show free stock, reservations and waiting demand separately. Save the line's fulfillment choice from the same dialog.

# 18.0.2.7.31

Persist first-rack wizard rows from current entitlements; retain repeat medals; validate/normalize compatible material units; add explicit manager unit review; rebuild stale invalid generated BOMs after setup correction; decouple rack reports from BOM creation; redesign personnel workspace and modal.

# 18.0.2.7.30

Fold material rows by default; fix saved/unsaved wizard price previews; show draft confirmation guidance/action; create waiting rack deliveries on confirmation and reuse them on start. Includes a guarded upgrade backfill for unstarted confirmed requirements.

# 18.0.2.7.29

Explicit per-line stock/manufacturing choices, frozen confirmed designs, controlled revisions/cancellations, live stock details, configurable backing/pins, separate workflow roles and staff-confirmed completion. See RELEASE_NOTES_18.0.2.7.29.md.

## 18.0.2.7.23 — BOM resolution and rack workflow fixes
- Repair missing medal product templates before Medal Rack BOM generation; restore/create the required Size L/S variant instead of dropping or bypassing the medal component.
- Force the shared Size attribute back to Odoo's `Always` variant creation mode when repairing legacy product templates.
- Make the Select Person row action explicitly write the chosen partner to the existing wizard's `person_id` field and reopen that wizard form.
- Extend the production copy of the Rack Report with plain-text BOM component names, required quantities and current stock levels; no ribbon or component images are printed.
- Keep report rendering read-only: component details are shown when the rack BOM already exists.
- Validation: Python syntax and non-empty XML well-formedness checks passed; live Odoo confirmation and PDF rendering tests still require staging verification.

## 18.0.2.7.20

- Moved the Rack Report action to the Sale Order header stat-button area beside the rack-unit controls.
- Kept the Rack Report hidden when the order has no rack lines.
- Updated the Rack Report production copy to match the requested compact layout.

# Changelog

## 18.0.2.7.1 — 2026-10-16
- Fixed personnel search-view registry error: removed filters/grouping on `is_retired`, a computed non-stored field that Odoo cannot search/group.
- Kept personnel lookup by name and English name, ID number, rank, force, workplace and phone.
- Added dedicated user and developer manuals under `docs/`.
- Updated manifest author and summary.
- No business-model or database-schema change in this hotfix.

## 18.0.2.7.2
- Added per-award deposited quantity entry to the rack-person wizard.
- Deducted only the deposited count from estimated medal-rack pricing instead of excluding every matching acquisition.
- Persisted deposit quantities on sale order lines and carried them to dedicated manufacturing adjustment without inventory receipts or stock movements.


## 18.0.2.7.3
- Fix required Medal / Award validation when editing deposited quantities: force-save the preselected readonly award field in the editable wizard list.

## 18.0.2.7.4
- Improve rack configuration wizard image: use existing order-line product image, person-specific variant image, or standard rack product image as fallback.
- Document reopening the wizard from an existing rack line and restoring saved deposit quantities.


## 18.0.2.7.5
- Repair missing S/L variant values on existing decoration product templates before resolving a Medal Rack BOM component; show an actionable error if a variant still cannot be materialized.
- Make customer-deposited medal manufacturing quantity-aware: reduce raw-material moves by the deposited count instead of removing the entire product move for any positive deposit. Shared BOMs remain untouched.
- Pass the saved per-award quantities from the sale order line into manufacturing and improve the line configuration button affordance.
- Updated the end-user and developer manuals with the new behavior and staging regression checks.
- Validation: offline static checks only; live Odoo registry and manufacturing regression checks remain required.


## 18.0.2.7.7 — rack-line pencil edit control
- Use a pencil-icon button on rack lines to reopen the custom person/deposit wizard.
- Keep the control conditional on `rack_type`; do not override the normal product configurator for ordinary products.
- Clarify that confirming an edit updates the existing line rather than creating a second line.
- Updated user and developer manuals.
- Validation: offline static checks only; live Odoo UI/registry behavior still requires staging verification.

## 18.0.2.7.8
- Hardened edit wizard defaults by reading the existing sale order line as the source of truth.
- Retained Odoo `soft_reload` after confirmation; the functional change is to load edit defaults from the persisted line.
- Updated user and developer manuals.


## 18.0.2.7.24
- Hardened Person Select button context propagation and immediate Many2one assignment in the rack-person wizard.
