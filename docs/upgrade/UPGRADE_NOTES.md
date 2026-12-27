# 18.0.2.7.83 · Rack printing

Both copies share the QR and barcode layout. Award row dividers, currency labels, medal order and page breaks have been updated. See docs/RELEASE_83.md for the upgrade and print checklist.

# 18.0.2.7.82 · Bulk review, delivery and production printing

Back up the database and filestore and test the module upgrade on a copy. See docs/RELEASE_82.md for schema and data changes.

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

Back up the database, filestore and current code. Test on a copy. Replace each module folder without renaming it, stop normal workers and upgrade ribbon_medal first. Upgrade or install khan_tailoring and ribbon_medal_ai as needed. Use -u for installed modules and -i for new modules. Check for conflicting old directories such as ribbon_medal_ai_chatbot. Keep custom files outside the extracted folders until reviewed. Restart and refresh the browser. Test all user roles before releasing to staff.

# 18.0.2.7.75 · Checkout, delivery and personnel

Includes invoice review before posting, representative handover and receipt, split fastenings with preference history, immediate personnel refresh, company ratings and comments, missing rate loading and warehouse audit. See docs/USER_MANUAL.md and UPGRADE_NOTES.md. The local assistant is optional and packaged separately. Earlier release notes below are historical.

Back up the database, filestore, local assets and module directories. Export each company's point rates including intentional zeros. Use a staging copy first. Stop the serving Odoo process, replace the ribbon_medal folder, check addons paths, then run Odoo using your normal configuration with -d YOUR_DATABASE -u ribbon_medal --stop-after-init. Check the log for successful module upgrade before restarting. For a new installation use -i ribbon_medal. Refresh the browser assets.

The manifest calls data/load_point_rates.xml after the PRB records. Verify old rates, including intentional zeros with no stored company key. Review permissions and test the flows in docs/VALIDATION_REPORT.md. Install the optional assistant only after this upgrade. To roll back, restore matching code, database and filestore together.

# 18.0.2.7.70 · Decoration Kanban repair

Stop the Odoo process that serves this database. Back up your database, filestore and locally edited module images or CSV. Replace the ribbon_medal directory with the extracted directory from this release. Restore local artwork and CSV changes before upgrading. Keep older copies outside the configured addons paths.

Run Odoo once using the normal configuration with -d YOUR_DATABASE -u ribbon_medal --stop-after-init. Verify the upgrade finishes successfully, then restart with the usual parameters. If the same missing URI field message returns, check the loaded addons path and XML file for an older copy.

# 18.0.2.7.68 · Production shortages and CSV rates

Upgrade ribbon_medal on a test copy first. Preserve any replacement PNGs and edited CSV outside the module before installing a new release. Find Rack Operations inside Ribbon Medal. The Order Control Centre now offers a shortage review for Complete Production and Complete & Deliver. Point Rates supports an explicit CSV preview and update. No rates are imported automatically by this change. See the [user manual](docs/USER_MANUAL.md) and [validation report](docs/VALIDATION_REPORT.md).

# 18.0.2.7.67 · Active ribbon and medal rates

A rate is active when the PRB enables that type and the corresponding linked decoration also enables it. With no linked decoration the PRB flag alone applies. Deactivating a type preserves its saved prices. Upgrade ribbon_medal to create the stored eligibility fields. Review draft racks after changing award types and keep a backup of any custom artwork before deploying.

# Ribbon Medal 18.0.2.7.66

Includes replaceable sample artwork. Review the [image guide](static/src/images/README.md) and [file index](static/src/images/index.csv) before installation. Upgrade in staging and check the product images before publishing. For upgrades from before 18.0.2.7.65, also review the pricing instructions below.

# Ribbon Medal 18.0.2.7.65

**Before issuing new quotations**, open Ribbon Medal → Configuration → Point Rates and Attachment Rates for each company. Only the standard Rajat Jayanti and PPM awards receive initial rates in the installation or upgrade company. Check all zero rates. Zero is a valid price and there is no fallback to a product price.

This version adds five rates per award, a separate charge per attachment and a manager tool for copying rates. It removes the showcase font import, corrects rack padding and adjusts the Awards and Missions headings. See [the user manual](docs/USER_MANUAL.md) and [validation limits](docs/VALIDATION_REPORT.md).

# Upgrade to 18.0.2.7.31

Back up and upgrade staging first. Restart Odoo and upgrade ribbon_medal so new wizard fields, security and views load. Reload backend assets. Reopen rack selectors rather than retaining an old open modal. Review existing incompatible material rules through Rack Operations → Material Unit Review; enter real product-unit quantities before retrying confirmation. This upgrade does not guess grams-to-Units conversions or rewrite confirmed manufacturing history.

# Upgrade to 18.0.2.7.30

Back up and upgrade on staging. Restart Odoo and upgrade ribbon_medal. Clear/reload browser assets if necessary. Frozen, confirmed, unstarted 2.7.29 rack lines receive missing waiting deliveries in one-step warehouses; existing active transfers and issued legacy units are retained. No rack stock is reserved and no MOs are created by that backfill. Review docs/VALIDATION_REPORT.md and the current manuals.

# Upgrade to 18.0.2.7.29

Use docs/USER_MANUAL.md and docs/DEVELOPER_MANUAL.md for current behavior. Back up and upgrade staging first. Assign Rack Sales/Production/Delivery roles, use a one-step delivery warehouse, configure stock tracking, backing/pin options and thresholds, and reconcile physical inventory. Confirmation now freezes designs; fulfillment and manufacturing completion are separate staff actions. Existing issued lines are not automatically migrated or fulfilled again. Read docs/VALIDATION_REPORT.md before deployment.

## Historical upgrade notes

# Upgrade notes — 18.0.2.7.1

## Fix
Odoo rejected the personnel search view because `is_retired` is computed with `store=False`, making it unsearchable. The invalid filters and group-by option have been removed. Personnel search still supports name/English name, ID number, rank, force, workplace and phone.

## Upgrade
1. Back up the database and filestore.
2. Replace the module directory with this release.
3. Restart Odoo and upgrade `ribbon_medal` on a staging database first.
4. Confirm registry loads successfully and test personnel search and grouping.

No schema migration is included. If retirement filters are needed later, implement a correctly maintained stored status or a search method; simply storing a date-dependent Boolean is insufficient unless refreshed when dates roll over.


## 18.0.2.7.2
Upgrade the module normally after backing up database and filestore. Existing sale lines with the legacy `deposited_award_ids` relation are not migrated automatically into the new quantity map; review any open quotations that already have deposits and re-enter their deposit quantities in the person wizard. No inventory records are created by this feature.


## 18.0.2.7.3
No schema migration is intended. Upgrade the module so the wizard view includes `force_save="1"` on the Medal / Award field. Test the deposit quantity workflow in a staging database before production use.

## Upgrade to 18.0.2.7.4
This is a code-only wizard display improvement. Back up the database and filestore, replace the module files, restart Odoo, and upgrade `ribbon_medal`. Ensure the standard Ribbon/Tunic/Meskit rack products have product images configured for the fallback to display. Test editing an existing line and restoring deposited quantities on a database copy first.


## Upgrade to 18.0.2.7.5
No explicit schema migration is introduced. Back up the database and filestore, upgrade in staging first, and review Size attributes on existing decoration products if variant resolution still fails. The module may add a missing `S` or `L` value to an existing product template's `Size` attribute line so Odoo can generate the corresponding variant. This does not alter the shared BOM. After upgrade, test a normal rack and a rack with a partial customer deposit before production rollout.
