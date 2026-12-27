## Version 18.0.2.7.86

Read [RECOVERY_86.md](RECOVERY_86.md) for referenced PRB protection and [CHECK_86.sql](CHECK_86.sql) for the rack item check.

## Version 18.0.2.7.85

Read [RECOVERY_85.md](RECOVERY_85.md) for the retry procedure and [CHECK_85.sql](CHECK_85.sql) for a read-only table inventory.

## Version 18.0.2.7.84

Read [UPGRADE_84.md](UPGRADE_84.md) before upgrading. Personal awards and missions share one model.

# 18.0.2.7.83 · Rack printing

Both copies share the QR and barcode layout. Award row dividers, currency labels, medal order and page breaks have been updated. See docs/RELEASE_83.md for the upgrade and print checklist.

# 18.0.2.7.82 · Bulk review, delivery and production printing

See docs/RELEASE_82.md for upgrade instructions, daily operation and testing.

# 18.0.2.7.81 · Police units, award selection and adhesive stock

The uploaded directory contains 749 police units. Personal Awards and Missions now use separate category filters. Adhesive stock, purchasing and recipes use grams. Rack Insights adds workshop closure days and optional labour estimates. See docs/RELEASE_81.md for upgrade steps and stock checks.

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

# 18.0.2.7.72 · Updated point rates

The bundled data/point_rates.csv contains five amounts for each of the 113 standard awards. To apply them, select the company and open Ribbon Medal → Configuration → Point Rates → Update from CSV. Leave the upload empty, select Preview Rates, review the changes and select Apply Rates. Repeat for each company as needed. Inactive fields remain protected. Upgrading alone does not apply the file.

The bundled amounts supersede earlier examples when applied. PPM now has 30, 600, 600, 500 and 500. Rajat Jayanti has 15, 150, 150, 100 and 100. The order is ribbon, tunic, mini, tunic deduction and mini deduction.

# 18.0.2.7.71 · Ribbon artwork

The main ribbons folder supplied 29 replacement PNGs. The other 84 ribbon files still contain sample artwork. Medal and attachment files are unchanged. The Kanban preview centres the artwork in a 120 × 120 area and keeps the original proportions. Dual-type cards still show the medal first.

Upgrade ribbon_medal and refresh the browser. To reload the files manually, use **Ribbon Medal → Configuration → Reload Module Images**. Existing manual uploads are protected. For saved rack combinations, open the affected decoration and click **Update Rack Images**.

# 18.0.2.7.70 · Decoration Kanban repair

Stop the Odoo process that serves this database. Back up your database, filestore and locally edited module images or CSV. Replace the ribbon_medal directory with the extracted directory from this release. Restore local artwork and CSV changes before upgrading. Keep older copies outside the configured addons paths.

Run Odoo once using the normal configuration with -d YOUR_DATABASE -u ribbon_medal --stop-after-init. Verify the upgrade finishes successfully, then restart with the usual parameters. If the same missing URI field message returns, check the loaded addons path and XML file for an older copy.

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

# Ribbon Medal 18.0.2.7.64

Open **Ribbon Medal → Order Control Centre**. See [setup and daily operation](docs/USER_MANUAL.md) and [validation scope](docs/VALIDATION_REPORT.md).

# Ribbon Medal 18.0.2.7.63

See [fastening setup](docs/USER_MANUAL.md) before upgrading production. Review the safety pin product mapping and stock for each Velcro width.

# Ribbon Medal — Personnel Decorations

**18.0.2.7.56 · Odoo 18 · SM Ashraf · LGPL-3**

Personnel decoration records, automatic seniority and batch eligibility, ribbon/medal rack design, quotations, stock visibility, explicit manufacturing and staff-confirmed delivery.

The contact form opens on **Contact Details** for regular partners and **Personnel** for personnel records. Address and communication fields are available in **Contact Details** for both.

The per-line fulfillment choices are reserve exact stock, reserve stock and manufacture the shortage, or manufacture everything. Confirmation freezes the design and creates the delivery and reserves matching finished racks for stock and mixed choices. Revisions are allowed before MO creation. Customer-supplied medals remove the corresponding medal value and inventory requirement.

The **Rack Operations** screens separate Sales, Production and Delivery. Backing and pin options are configurable. Stock details show the selected warehouse's quantities, shortages, thresholds and existing order commitments.

**Bulk Orders** prepare ribbon rack quotations for a responsible buyer and a list of recipients. Upload CSV, Excel, PDF, JPG or PNG, then map the columns. Local Tesseract OCR reads visible tables in images and PDFs that need recognition. An editable review preserves Bangla names and offers English spelling suggestions. The Production and Materials List groups identical racks, assemblies and raw materials for workshop planning.

Use **Insert as Person** to create or match a contact and fill **Select Existing Personnel**. Open **Review Awards** on the bulk row to record awards or missions before preparing its rack.

For Police Personnel, the app estimates missing service dates using a supplied joining date or the BP joining year. **Prepare Rack Lines** also fills missing dates on existing draft bulk rows and applies the configured award rules.

- [User manual](docs/USER_MANUAL.md)
- [Developer manual](docs/DEVELOPER_MANUAL.md)
- [Changelog](CHANGELOG.md)
- [Validation report](docs/VALIDATION_REPORT.md)

Back up the database and filestore, replace the addon directory, restart Odoo, and upgrade `ribbon_medal` on staging first. Assign the roles and verify opening stock and Track Inventory settings before starting fulfillment. See the user manual for PDF import setup.

Patch 2.7.30 fixes the price-preview singleton error, folds individual materials by default, adds confirmation guidance and a Confirm Sale Order button, and reuses waiting deliveries when fulfillment starts. See the current manuals for upgrade backfill behavior.

Patch 2.7.31 adds first-rack entitlement rows, an improved personnel/contact workspace, product-specific material-unit checks and a manager review tool. Rack reports no longer construct BOMs. Existing grams-versus-Units configuration requires an explicitly reviewed material quantity; see the user manual.

Bulk orders support ribbon, tunic and meskit quantities and separate Auto, Individual and Average point pricing. Draft acquisition refresh previews award changes. Contact review lists duplicate serials and offers editable corrections.

Personnel import accepts up to 2,000 rows. **Prepare Rack Lines** calculates racks, points and pricing in resumable batches. Review rates on **Products**, then use **Create Quotation** to review ready items, create drafts by rack type, and defer issues to Backorder.

Rack orders use one outgoing transfer per sale order for compatible items. The **Rack Packing** tab groups the recipient rows by rack type.
