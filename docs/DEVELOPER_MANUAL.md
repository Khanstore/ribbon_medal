# 18.0.2.7.82 · Bulk review, delivery and production printing

Dispatch approval is bound to the originating picking, operation and linked MOs. Review flags support a filtered row action. See RELEASE_82.md for tests and migration notes.

# 18.0.2.7.81 · Police units, award selection and adhesive stock

The uploaded directory contains 749 police units. Personal Awards and Missions now use separate category filters. Adhesive stock, purchasing and recipes use grams. Rack Insights adds workshop closure days and optional labour estimates. See docs/RELEASE_81.md for upgrade steps and stock checks.

The pre-migration reserves product_set_gum_legacy_81 for historical items so the XML loader can create a fresh gram template. The post-migration updates rules and owned BoM lines and applies only changed unit defaults. Existing mass quantities use UoM conversion. Earlier counts retain their numeric recipe quantity under the one-gram assumption. Domains use rule_category_id.name with award or missions. Record access and historical ledger values are unchanged.

The opt-in tests/test_benchmark81.py seeds 20,000 contacts, imports 2,000 and advances the preparation cursor through all batches. Run only in staging. See RELEASE_81.md.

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

wizard/planning.py holds pure intent, recipe, forecast and queue helpers. wizard/rm_insights.py maps eight allowlisted topics to ORM queries. No model-generated SQL or unrestricted prompt execution is used. Source actions recompute the result under the current user. Manager access is checked server-side. Keep confirmed-line snapshot calculations separate from accounting reports.

controllers/rm_portal.py uses authenticated GET with exact partner, active company and standard sale record rules. No elevated access or supplied order ID is used. Test isolation with two customers including child contacts and shared companies. The Order Control Centre shows the separate assistant action when its model is registered.

rm.bulk.order.line groups candidate matching by bulk_id. One search_fetch covers the BP and mobile keys of a displayed group. Run python tests/benchmark_matching.py for the synthetic benchmark. Test on a staging database with fresh records and a second run to measure warm caches. Capture CSV reading, import, Prepare Rack Lines and Create Quotation separately. Compare duplicate flags, contacts and counts before comparing elapsed times.

Use the standalone discovery and Node test commands in the validation report. Update the operator guide, developer guide and cross-app roadmap when shipping a new version.

# 18.0.2.7.75 · Checkout, delivery and personnel

Includes invoice review before posting, representative handover and receipt, split fastenings with preference history, immediate personnel refresh, company ratings and comments, missing rate loading and warehouse audit. See docs/USER_MANUAL.md and UPGRADE_NOTES.md. The local assistant is optional and packaged separately. Earlier release notes below are historical.

models/rm_people.py extends the wizard after wizard registration. models/rm_preference.py implements the independent voting and quantity rules. The partner refresh flushes service inputs before invalidating ledger-dependent fields. Behaviour scores are company dependent and set by manager reviews. The control centre uses the order company.

models/rm_checkout.py checks draft details again before posting. Delivery uses the existing stock validation chain and writes the handover snapshot only after state done. wizard/rm_audit.py scans on demand. Keep audit actions behind manager access. Rate initialization checks stored company keys and records initialized columns. Do not register point_rates.csv as a native model CSV because it uses custom headers.

# 18.0.2.7.74 · Confirmation and payment

The private payment helper locks the sale order and its rack lines and checks the invoice links. Creating a new invoice touches the locked order row to serialize competing checkout requests. The standard invoice posting and payment wizard retain their separate transactions. No external payment gateway is invoked.

New confirmations reuse managed outgoing moves. Stock-only and mixed lines are assigned in separate batches. Mixed lines with shortages retain reserved stock but remain eligible for explicit production. The production list and preview subtract existing allocations. No backfill runs during upgrade.

Test in a copy of the database with two cashiers and with partial, zero and complete stock. Verify competing reservations, deposit exclusions, company boundaries, cancellation and revision. Test unpaid, paid, shared, cancelled, delivery-based and draft invoices. Verify the payment wizard can be cancelled and reopened without duplicating the invoice.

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

The decoration model matches 18.0.2.7.68. The Kanban selects the existing read-only image widgets through conditional templates. The standalone test compares field declarations in the decoration views with the model and checks references used by card expressions. Test both types, dual-type records, missing images and the List switch after a live upgrade.

# 18.0.2.7.69 · Decoration cards

The rm.decoration card uses a non-stored computed URI from the selected product template image_256. No full-resolution artwork is requested by the view. The existing action now defaults to Kanban and retains List and Form. Upgrade ribbon_medal and refresh the browser.

# 18.0.2.7.68 · Production shortages and CSV rates

The public sale.order.rm_control_run signature is unchanged. A dedicated RackMaterialShortage exception rolls back all MOs attempted inside the completion savepoint. The read-only rm.control.shortage transient computes a second temporary reservation preview under rollback. Only the internal constructor populates the reviewed move limits. Retrying and forcing repeat order locks, role and company checks, dependency checks and transfer selection checks. Approval is bound to move, MO, product, unit, location and shortage quantity. Only untracked shortages may be forced. Existing direct MO and delivery entry points retain their own policies.

The existing menu_rm_operations_root XML ID is reparented. The rm.rate.file transient reads the UTF-8 template on demand. This file is deliberately outside the manifest data list. Preview and Apply both parse the file in the current company, check IDs, validate amounts and use the existing manager-only PRB write path. Changed previews require a new review. No automatic updates run during upgrade.

Run the Odoo 18 module transaction suite on staging. Check partial stock, two dependent MOs, tracked stock, duplicate clicks, role separation, delivery failure rollback and the two CSV actions. Review a mixed-company database and export current prices before operational use.

# 18.0.2.7.67 · Active ribbon and medal rates

rm.prb stores rm_ribbon_enabled and rm_medal_enabled from the two PRB flags and the corresponding decoration flags. ORM dependencies invalidate linked acquisition fields. The live SQL view and underlying rate columns are unchanged. Inactive prices remain available to exports. Effective price and deposit helpers return zero for inactive types.

Create and write evaluate the resulting flags before accepting rate values. Writes group records by eligibility to preserve other fields during mixed edits. The manager wizard applies the source and destination intersection. Bulk calculations filter the design index in batches and preserve the original index for acquisition comparisons. A stale design blocks new bulk quotation creation or confirmation until refreshed.

On staging, upgrade from 18.0.2.7.66, test both linked and standalone awards, check zero rates, spreadsheet updates and multi-company visibility, then confirm a refreshed bulk quotation. Run the Odoo transaction test test_toggle_decoration_and_copy_only_active_rates.

# 18.0.2.7.66 · Image library

The last manifest XML function runs on installation and upgrades. The manager server action calls the same loader. Standard decoration, attachment and product XML IDs resolve to paths through their prefixes. The index is documentation and the standalone tests check it against seed data. Use an extracted module directory. Keep public artwork separate from customer data.

The loader compares a SHA-256 pair in product.template.rm_image_stamp against the file and the stored Odoo image so resampling does not defeat change detection. It never writes image_variant_1920. A custom decoration created without artwork receives shared defaults during product sync. For a custom record with distinct artwork, upload a template image in Odoo. Existing composites use explicit regeneration.

Run tests/test_image_library_standalone.py after changing files. On a staging database test fresh install, upgrade with uploaded images, manager permissions, source replacement, variant overrides, attachment transparency and rack regeneration. The transaction suite includes test_sample_artwork_and_variant_override.

# 18.0.2.7.65 · Pricing and upgrade

Back up the database and filestore and upgrade ribbon_medal on staging first. Restart Odoo and rebuild assets. Verify zero rates before allowing new quotes. The installation hook and post-migration use the standard PRB XML IDs in the environment company. They do not match by display name or update historic order lines. Avoid manually rerunning seed_rates after editing rates.

The five company-dependent fields on rm.prb are rm_ribbon_rate, rm_tunic_rate, rm_mini_rate, rm_tunic_deduction and rm_mini_deduction. rm.attachment.rm_device_rate supplies the separate fee. The manager wizard optionally stores future defaults on res.company. Negative or non-finite amounts and deductions above the corresponding rate are rejected.

The acquisition view resolves the device for each occurrence. The rate resolver reads company-context fields. Product variants still identify stock and BOM components. Rack sale lines bypass automatic pricelist unit price and discount calculations. Ordinary lines retain standard pricing. The quotation takes the total award deductions across all ordered copies, divides by the quantity once, adds applicable extras and converts to the order currency. The bulk manual resolver caps each deduction at the negotiated point rate. Attachments remain in the plan for deposited medals. Live Auto rate summaries can differ from previously saved prices and special overrides.

Run the database tests with an isolated Odoo 18 database using --test-enable --test-tags /ribbon_medal --stop-after-init. Check both fresh installation and upgrade, switch companies, test a foreign currency, change the pricelist on a mixed quotation and verify the accepted order remains unchanged after a rate edit. Check both personnel headings and the website after asset regeneration.

# Order Control Centre · 18.0.2.7.64

The client action ribbon_medal.control uses sale.order.rm_control_list, rm_control_detail and rm_control_run. Read calls never confirm or reserve. rm_control_stage is stored and indexed from the sale state and each rack line status. Schedule the first upgrade to allow recomputation on large databases. The UI paginates orders and lines. The scanner uses RM-<sale.order id> and the QR includes the installed client action ID and rm_scan parameter. Both identify one database. Regenerate printed codes if migrating records to different IDs.

State changes lock the order and rack lines before checking eligibility. The normal confirmation, bulk allocation, dependency ordering and delivery checks remain in use. Strict completion rejects insufficient quantities before the existing explicit shortage override. Review mixed transfers in Inventory. The combined RPC runs in one transaction and raises if any selected transfer remains open. Standard invoice and payment actions require a separate operator decision.

Run python -m unittest discover -s tests -p '*standalone.py' and node tests/control_client.mjs. Run the Odoo post-install suite using a disposable database with --test-enable --test-tags /ribbon_medal --stop-after-init. Test restricted roles, duplicate clicks and concurrent stations, raw shortages, tracked items, mixed transfers, cash and credit invoices, scanner focus and QR login on an actual phone. Review all printed copies with the installed wkhtmltopdf build.

# 18.0.2.7.63 — Ribbon fastening

The manager-maintained rm.fastening.rule data is seeded once in data/rm_fastening.xml. Each width is a stock variant. Rules use inclusive physical row counts, including repeated designs. Pin quantity is fixed at one. Conversion uses centimetres to inventory units without rounding up. Invalid rounding, ambiguous ranges and missing matches block application or confirmation.

The wizard persists rm_fastening_type and optional override fields on sale.order.line. Bulk lines inherit their choice at sale line creation. Custom charges are converted to the order currency separately from award points. The production recipe replaces one direct FASTENER node in the cloned catalogue tree. Its product and quantity participate in the existing configuration hash and manufacturing batch key. The existing pin_name snapshot stores the printed label. Recipe scaling, stock allocation and material reporting use the frozen tree. Standard row products and catalogue BOMs are unchanged.

Upgrade ribbon_medal in a test database. Verify the existing FASTENER component matches the generated BOM. Check the pin mapping, warehouse units and inventory. Test 1/2/3/4/5 rows, manual overrides, mixed bulk recipients, stock-only and partial supply, and a change of rule after confirmation. Compare MO raw moves, the production list, and delivery quantities. The legacy attachment repair path preserves already accepted orders.

# Ribbon Medal — Developer Manual

## 18.0.2.7.62 · Personnel overview and award editing

Both personnel views use a nonstored calendar duration and an inline date editor bound to service_confirmation_date. Integer service_age continues to drive the existing workflow. Editable One2many lists use native Odoo row deletion. Unlink access is enabled for manual award and mission records, with parent partner write access checked at deletion. Derived awards and master data are outside the change.

## 18.0.2.7.60 · Implementation and upgrade

The acquisition SQL view keeps its indexed source keys and four UNION ALL branches.
The seniority branch uses the earlier of CURRENT_DATE and retirement_date. Batch eligibility requires confirmation before the start and retirement on or after the start, when supplied.
The personnel compute and browser preview use matching calendar-year boundaries. Retirement edits are included in the widget and ledger dependencies.

The standard and custom medal widgets share one template. The Pillow medal renderer receives only the medal artwork.
The post-upgrade migration processes stored base medal variant pictures in batches of 100 and updates matching image copies on configured products linked by confirmed design snapshots.
A device-only composite is cleared when the rack has no medal artwork. The migration does not write source artwork, pricing overrides, or order amounts.


The wizard opens the personnel form in a FormViewDialog. A successful save updates preview_revision through the form onchange. The wizard preserves entered deposits up to the newly eligible quantity. Draft ribbon previews render the positioned acquisition rows and devices together, bypassing the shared variant image. Stock identity remains keyed by the award layout. The production QWeb table groups component rows under each sale line using row spans and reads the existing saved details and payment totals.

## 18.0.2.7.59 implementation and performance scope

The acquisition SQL view previously applied row_number() OVER () to the whole
union before the outer person filter. Removed this global WindowAgg barrier.
Manual award IDs are source_id * 2; mission IDs are source_id * 2 + 1. Derived
IDs are negative -(person_id::bigint * 2147483648 + prb_id::bigint). PostgreSQL
source IDs are positive int32. Each PRB belongs to one rule category, making the
derived person/PRB key unique across seniority and batch branches. This keeps
repeat manual awards separate and allows person predicates into the UNION legs.
The module does not persist foreign keys to live acquisition rows. External
customizations must not retain these synthetic IDs; use source/person/award keys.

Added person indexes to manual awards, missions and exclusions. Award and order
counts use grouped ORM queries. Four personnel ledger/price compute methods fetch
acquisitions once per recordset and group them by person with shared prefetch.
ACLs and record rules remain in force; no sudo or persistent price cache added.

Description generation iterates reverse-sorted junction rows, not a mapped
Many2one recordset that loses duplicates. Upgrade recomputes stored part labels
in 250-record batches and renames existing combination attribute values when
there is no name collision. It never replaces a product or rebuilds a BOM.

Performance limits: no live PostgreSQL/Odoo was available for EXPLAIN ANALYZE,
query-count integration tests or 20k-person benchmarks. These are code-supported
fixes, not a measured throughput guarantee. Other installed modules, worker/RAM
settings, image rendering and product-variant generation may still be bottlenecks.
Compare before/after on a restored database: personnel list, individual form,
100/2000-person prepare, quotation creation. Use Odoo SQL profiler and PostgreSQL
EXPLAIN (ANALYZE, BUFFERS) for SELECT * FROM rm_acquisition WHERE person_id = ...;
confirm scans are scoped by person and no global WindowAgg remains. Investigate
remaining slow queries before adding indexes or changing worker configuration.

Version **18.0.2.7.59** · Target **Odoo 18** · Author **SM Ashraf**

## Changes in 18.0.2.7.58

Added ordinary stored, optional `fields.Text` fields `rm_note` and
`rm_specials` to the existing `res.partner` extension, with the exact requested
labels. No compute, related field, index, default, tracking or recomputation
was added. Both Personnel form paths expose the fields in an Access Order
Notes section, hidden for non-personnel contacts. Normal res.partner ACLs
apply. Standard module upgrade creates columns; no custom SQL migration is
needed. This release is limited to these fields; medal text ordering and the
20,000-person performance investigation remain pending.


## Changes in 18.0.2.7.57

- `wizard/rm_reservation.py`: transient review, reservation entries, transfer
  confirmation and launcher inherited on the rack configuration wizard.
- The stock HTML uses an escaped server-generated product button. The scoped
  `rm_reservation_stock` OWL field saves the wizard before calling the launcher;
  the server checks that the product belongs to the current rack preview.
- ORM ACL/rules are respected (no sudo for stock transfers). Rack sales and
  production roles are checked; source and target sale lines, stock moves and
  source detail lines are locked. A completed wizard is idempotent. Native
  stock.move.line quantity writes/create move the reservation, preserving lot
  identity, without altering on-hand stock. Replacement MOs use the existing
  frozen recipe builder and move destination links.
- `models/reservation_math.py` contains pure replacement-coverage and recursive
  recipe lookup helpers. Only exclusive incoming production can offset the
  transferred quantity after covering the original shortage.
- Shared component batch transfers, shared incoming allocations, packaged,
  owner-restricted and picked stock are deliberately blocked. Open incoming
  supply on the receiving move must be resolved first. Automatic production
  cancellation/reassignment is not implemented in this release.
- `models/rm_bulk_reports.py` reads `_pricing_sets` and `_bulk_award_index`,
  reusing the screen's award counting and rate records. No sale orders are
  created while printing. `report_rm_bulk_summaries.xml` binds two QWeb PDF
  actions to rm.bulk.order. Monetary output uses the bulk order currency.
- `migrations/18.0.2.7.57/post-migrate.py` updates only the eight XML-linked
  seed product templates, via ORM. No raw stock adjustments or blanket
  product changes. Fresh-install XML also includes is_storable=True.

Run the included transaction tests on a disposable Odoo 18 database with this
module installed: `odoo -d TEST_DB -u ribbon_medal --test-enable
--test-tags /ribbon_medal --stop-after-init`. Confirm actual PDF pagination,
OWL popup lifecycle and simultaneous reservation requests in that environment.
The package's standalone checks do not establish database compatibility.


## Scope and file map

The app combines personnel decoration records with rack quotations and fulfillment. Personnel remain `res.partner` records marked `is_person`; the eligibility and acquisition machinery remains in place.

| File / area | Responsibility |
|---|---|
| `models/res_partner.py` | Personnel data, acquisition-derived layouts, variant resolution and baseline prices |
| `models/rm_acquisition*.py`, personal awards, missions, exclusions, PRB rules | Existing award sources, automatic eligibility and overrides |
| `models/rm_rack_line.py`, `rm_medal_part.py` | Exact intermediate assembly identities and standard BOM generation |
| `models/rm_rack_product.py`, `rm_medal_rack.py` | Complete assembly catalogues; catalogue counters now read actual product inventory |
| `models/sale_order.py` | Existing rack-line configuration, sale helpers, confirmation entry point |
| `models/rm_order_workflow.py` | Frozen recipes, accessory choices, workbench, native move/MO orchestration, permissions and lifecycle guards |
| `models/rm_bulk_order.py` | Responsible partner, retained personnel serials, independent row processing, quotation links and weighted pricing totals |
| `wizard/rm_bulk_order_import.py` | Bounded DOCX, CSV, XLSX and PDF table reading and editable column mapping |
| `wizard/rm_mo_completion.py` | Production role confirmation for linked orders and force consumption |
| `models/rm_production_list.py` and `report_rm_production_list.xml` | Grouped production and materials data and printout for bulk and individual rack sales |
| `models/workflow_presentation.py` | Escaped HTML panels and the default-closed material disclosure |
| `models/workflow_units.py` | Compatible inventory-unit conversion and explicit dimensional errors |
| `wizard/rm_material_uom_wizard.py` | Manager-reviewed fixed-rule unit corrections |
| `models/workflow_math.py` | ORM-independent recipe scaling and total supplied-medal deductions |
| `wizard/rm_sale_line_person_wizard.py` | Person selection, supplied medals, rack image, warehouse stock and fulfillment choice |
| `views/rm_order_workflow_views.xml` | Sales workbench, production/delivery actions, options, thresholds and report extensions |
| `security/` | Existing ACLs plus role groups, company rule and option ACLs |
| `report_rack_order.xml` | Customer and production copies, including instructions and selected options |
| `tests/` | Standalone recipe tests and database-backed Odoo regression suite |

The earlier manuals are preserved under `docs/archive`. They do not describe current fulfillment behavior.

The 18.0.2.7.34 catalogue uses unique external IDs in `data/rm.decoration.csv` and `data/rm.prb.csv`. Each legacy mission ID stays on the last row previously loaded under that ID. The other row receives a distinct ID and matching ribbon and medal references. The decoration data remains protected by `rm_decoration_noupdate.xml` so staff artwork and catalogue edits survive module upgrades.

## Confirmation and design snapshots

`SaleOrder.action_confirm()` calls `_rm_freeze_design()` before standard confirmation. After standard confirmation, it calls the idempotent `_rm_ensure_delivery()` once per order for its non-legacy rack lines. It does not call a person's legacy issue cascade. Rack lines are excluded from automatic `_action_launch_stock_rule`; non-rack lines continue through standard Odoo sale procurement.

`rm_snapshot` holds a JSON recipe tree with product IDs, frozen names, UoM IDs and per-parent ratios. It also retains the base product, person reference/name, description, ribbons/medals, backing/pin labels, special instructions, total supplied-medal quantities, accepted quantity and unit price.

The source product is the line's already chosen variant. Confirmation does not resolve a new award combination from the person's current ledger. Frozen recipe data is deep-copied before quantity scaling and deposit deduction.

Commercial and configuration fields are guarded on `sale.order.line.write()` once frozen. The technical fields `rm_snapshot`, `rm_started`, `rm_cancelled` and inverse fulfillment collections cannot be supplied through normal create/write RPC calls. Private `_rm_write_control()` is used internally; there is no client-controlled context bypass.

Explicit pre-MO revision releases open moves, posts the previous JSON snapshot to order chatter, and clears the freeze. Any existing managed MO, even if cancelled, prevents revision. Deletion of frozen lines is blocked so history is retained.

## Accessory configuration and recipe identities

`rm.rack.accessory` is company-scoped and manager-configurable. It supports a tracked stock product, kind, quantity, optional standard replacement products and a per-rack price adjustment in company currency.

An additive option is attached once per rack at the root. A replacement walks the standard recipe tree, substitutes compatible products in their original quantities, and converts the original inventory UoM into the replacement inventory UoM. Overlapping backing/pin substitutions are rejected.

Every changed assembly subtree gets a distinct product identity, not only the top-level rack. This prevents a row with one backing from matching a physically different row. Unchanged subassemblies retain their original products and can be reserved normally.

Configuration products use a SHA-256 recipe/company key, a unique SQL constraint and a transaction advisory lock to serialize creation of the same identity. They are simple one-variant templates; the shared base template's entire variant set is not copied.

Archived order-specific BOMs are created explicitly for MOs. They are passed directly as `bom_id` and excluded from normal active `_bom_find()` lookups, preventing one order's recipe from becoming another order's default.

## Stock and fulfillment

The configurator previews the exact award combination using existing catalogue identities and a read-only image compositor. Confirmed lines use their saved design and product IDs. Stock figures use the order company's stock location, Odoo's on-hand and free quantities, and unfilled quantities on open delivery and manufacturing moves. The wizard saves the existing `rm_supply_mode` field. The workbench carries out that choice with native inventory reservations.

Staff choose a mode per line:

- `stock`: reserve the whole exact finished quantity or fail atomically.
- `mixed`: reserve finished stock, manufacture its shortage, and reuse exact intermediate stock before creating supporting MOs.
- `manufacture`: manufacture the full requirement and its manufactured subassemblies; use raw inventory normally.

`action_rm_start()` checks the user's role and record access, locks selected sale lines in ID order with `FOR UPDATE`, validates their state, freezes any revised design and validates tracked materials. Confirmation creates or reuses one compatible waiting outgoing picking per order. Moves are batch-created with merge disabled and retain their individual sale-line and rack-line links. `_rm_get_delivery_picking()` checks the procurement group, company, operation type, recipient and locations. It serializes creation on the sale order and records the chosen transfer for retries. Starting fulfillment reuses the existing move. `_action_assign()` excludes managed moves until their originating line has explicitly started; picking validation also rejects unstarted requirements. Native sale delivery counters and invoice-delivered-quantity logic therefore retain their normal links.

Stock and manufacturing moves carry `rm_order_line_id`. Top-level delivery moves also carry `sale_line_id`. Manufactured components are linked through standard `move_dest_ids` / `move_orig_ids` chains. Native `_action_assign()` owns reservations and quant locking. Displayed `free_qty` is advisory; it is not the final reservation decision.

Rack moves use `make_to_stock` so standard MTO routes cannot create duplicate manufacturing work. `_adjust_procure_method()` and automatic scheduler triggering are filtered only for managed rack moves. Ordinary products retain their standard behavior. The rack MO completion dialog can authorize consuming remaining storable shortages through native stock moves. This can produce negative stock.

Exact product IDs enforce exact row/part/rack matching. `find_best_stock_match()` no longer returns longer contiguous rows for trimming. Manual production batches are not exposed; only the automatic stock-versus-shortage split is supported.

## Customer-supplied medals and price

Deposits are a validated JSON map of award IDs to **total quantities for the whole sale line**. They create no receipts, inventory valuation or separate ownership tracking.

Pricing starts from the full standard rack price, subtracts only size-specific medal `lst_price × supplied quantity / rack quantity`, then adds accessory price adjustments. Company-currency amounts are converted to the sale currency. Ribbons, attachments and assembly are not removed by the deposit deduction.

The selected medal product IDs are resolved from the award and size. `deduct_supplied_medals()` subtracts only direct medal components from the scaled root recipe; it never changes the nested ribbon part or accessories. Excess quantities are rejected. Supplied-medal orders skip finished-rack reservation. Mixed mode can still reuse exact intermediate assemblies; stock-only mode is rejected.

## Completion, delivery and cancellation

The previous automatic child-MO completion override and automatic production from picking validation have been removed. For managed MOs, staff must complete supporting MOs first. The completion guard requires full MO quantities and sufficient tracked material reservations.

Production and delivery have independent role checks. Picking validation refuses open manufacturing work or incomplete rack-line quantities. The shared delivery checks every active rack move and ignores completed or cancelled moves. When picked quantities have been entered, the guard checks the picked move lines in the stock move unit. The read-only **Rack Packing** tab groups moves by rack type. Existing split transfers retain their move links on upgrade.

Cancellation is routed through the originating sale line. Direct managed MO or picking cancellation is blocked. Open manufacturing work and moves for that line are cancelled, the line quantity becomes zero, and the frozen original requirement remains in the snapshot.

A manager and recovery note are required for in-progress, picked, consumed or completed manufacturing work. Completed MOs are not cancelled and no fictitious stock return is generated. Standard unbuild/return/scrap operations implement the manager's physical recovery decision. Delivered racks require standard returns and credit notes. Existing invoices and refunds are not silently changed.

Managed MO recipe/product/quantity changes and deletion are guarded after confirmation. Keep extensions aligned with these controls rather than adding context flags to bypass them.

## Availability calculations

Availability uses `product.product` in the sale company's warehouse context. `qty_available` and `free_qty` provide on-hand and unreserved quantities. Their difference is displayed once as reserved; awaiting-delivery commitments are descriptive details, not another quantity to subtract.

The details table expands the full recipe, groups demand by product in the inventory UoM, deducts supplied medals and shows shortages. It is a full-recipe visibility table, not a recursive net purchase planner after all available parent-stock alternatives.

`rm_low_stock_min` is a product-template threshold, shared by its variants. Each variant is evaluated separately. Non-stored quantities refresh by reloading the workbench. Products with disabled inventory tracking are flagged and fulfillment is blocked until their configuration is corrected.

The commitment list reads open stock moves for relevant products and allowed company, under the current user's record rules. It identifies the originating order, person and movement state. Catalogue rack counters now use native inventory rather than counting pending virtual unit records.

## Security and company behavior

- Rack Sales includes normal Sales User, Inventory User and Manufacturing User technical access needed to prepare recipes, read stock and create draft work. Actual managed production completion still requires the separate Rack Production role.
- Rack Production and Rack Delivery have separate menu visibility and server-side checks; they receive read ACLs for the originating sale line.
- Manager implies all three workflow roles and retains master-data administration.
- These groups extend standard Odoo permissions. They do not redesign the standard applications' entire security model or restrict non-rack operations beyond Odoo's own ACLs.
- Options are restricted by allowed companies, and relational fields use `check_company=True`.
- Snapshot identities, BOMs, MOs, pickings and moves use the sale company. Product stock is evaluated for the sale warehouse.
- SQL is used only for parameterized row/advisory locks; business record creation and changes use the ORM.
- No email, messaging, external API, cron or outbound notification was added.

## Installation and upgrade

1. Back up PostgreSQL and the filestore.
2. Copy the single `ribbon_medal` directory from the ZIP into a custom addons path.
3. Restart Odoo and upgrade the app on a staging database:

   ```bash
   odoo -d STAGING_DATABASE -u ribbon_medal --stop-after-init
   ```

4. Assign roles, configure backing/pin choices and thresholds, and review inventory-tracking settings on generated and accessory products.
5. Reconcile physical opening inventory. Legacy unit records do not become quants automatically.
6. Run the database-backed tests and acceptance checklist below before deploying to production.

Old lines with issued-unit links cannot be started again in the new workflow. Their documents and links remain available. Finish or cancel them deliberately using the existing documents. All existing delivery validation now requires explicit manufacturing completion. There is no destructive data migration or automatic stock reconciliation.

Stored sale-order-reference fields on pickings and MOs are company-scoped and searchable. Existing XML IDs and migrations are retained.

## Tests and acceptance

Standalone recipe regression tests:

```bash
python3 ribbon_medal/tests/test_recipe_math_standalone.py
```

Odoo integration regression tests on a disposable database:

```bash
odoo -d RM_TEST_DATABASE -i ribbon_medal --test-enable \
  --test-tags /ribbon_medal --stop-after-init
```

`tests/test_order_workflow.py` covers confirmation without fulfillment, snapshot immutability, direct-write protection, pre-MO revision, full/mixed/stock sourcing, shortage rollback, repeated-start blocking, line-only cancellation, delivery without automatic manufacturing, and MO recipe/cancellation guards.

Also verify real award declarations, automatic seniority and batch eligibility, bilingual names, repeat-award attachments, both medal sizes, supplied-medal pricing at quantity greater than one, alternative backing/pin UoMs, concurrent reservation, three separate users, multi-company record access, material recovery, invoice/return effects, and printed quotation/worksheet pagination.

See `VALIDATION_REPORT.md` for what was actually run. Import/syntax validation is not equivalent to installing or testing a live database.

## Warehouse configuration

This workflow uses a one-step Stock-to-Customer delivery warehouse. Starting rack fulfillment in a two-step or three-step delivery warehouse is blocked with a configuration message. Existing standard non-rack routes are unchanged.

## Patch 2.7.30 implementation notes

- `_rm_price_values()` is the shared scalar price calculator for the wizard and real lines. It takes the person, rack type, total supplied quantities, rack quantity, company, currency, date and options. The wizard never calls `sale.order.line.new()`, reads a temporary line description or flattens an unsaved order to an ID.
- `action_rm_confirm_order()` lets Sales confirm the whole draft quotation from the workbench. Draft and confirmed/unstarted explanations make the next action visible.
- `workflow_presentation.render_stock_panels()` escapes every dynamic cell and commitment with MarkupSafe. Assemblies remain outside a native `<details>` element; individual materials are inside a default-closed disclosure. `rm_stock_details` has sanitization disabled solely to retain native disclosure elements; no user HTML is accepted, and all dynamic inputs are escaped. Do not interpolate raw user HTML in this helper.
- `_rm_ensure_delivery()` locks the line and reuses existing active managed delivery moves. Confirmation now assigns available stock. MO creation remains explicit. Normal book/non-rack procurement is unchanged.
- The `18.0.2.7.31` post-migration prepares missing waiting transfers only for frozen, confirmed, unstarted non-legacy requirements in one-step warehouses. It does not create MOs or reserve stock. Existing active transfers are skipped; multi-step warehouses are logged and skipped. Test this migration on staging.
- Tracking validation now applies to the finished rack and the direct materials of MOs actually created. Stock-only fulfillment does not require unused raw materials to be tracked.
- Full-order cancellation also cancels pending rack requirements, allowing standard picking cancellation afterward.

Additional focused checks: `python3 ribbon_medal/tests/test_patch30_standalone.py`. These need MarkupSafe and lxml, which are dependencies of Odoo. The tests exercise the actual extracted price/preview methods with controlled ORM doubles and the real presentation helper; they are not database integration tests.

## Patch 2.7.31 implementation notes

### First-rack entitlements and persisted transient rows

`res.partner._rm_medal_source_rows(size)` flushes the source models before reading the SQL-view ledger and invalidates its row cache. It chooses custom rows where configured and otherwise uses current automatic/personal/mission eligibility. `_rm_medal_award_quantities()` aggregates by stable award ID. Medal selection now preserves repeated award occurrences rather than deduplicating them through `mapped()`.

The Add/Edit Rack actions create a persisted `rm.sale.line.person.wizard` and return its `res_id`. Creation and server-side person/rack-type changes synchronize actual child rows. Onchange supports the interactive form; `action_refresh_awards()` refreshes saved source changes. Each row has explicit `award_name` and `acquired_quantity` snapshots for reliable display. Maximum supply uses acquired-per-rack × rack count, while confirmation revalidates supplied quantities against live eligibility rather than trusting display snapshots. A wizard may initially have no person; the form and application action require one before applying.

### Dimensional validation and explicit remediation

`models/workflow_units.py:inventory_quantity()` rejects incompatible UoM categories and converts compatible quantities with `round=False`. The shared product-sync mixin exposes it to rack, row, medal-part and legacy set-order BOM builders. New generated BOM lines use the product's inventory UoM. Fixed-product template rules have a server-side compatibility constraint.

`_rm_catalog_bom()` prefers the catalogue's explicit BOM. Only stale incompatible generated BOMs are rebuilt from current rules; old records are archived, not deleted. If rules are still incompatible, generation stops with the exact product/category details. Confirmed snapshots and existing MOs are preserved. No cross-dimensional conversion ratio is invented.

`rm.material.uom.wizard` is manager-only and reviews incompatible fixed-product rules. The user must explicitly select a rule and enter a positive corrected quantity in its product stock unit. The action checks rule write dates and product identity before applying changes. Existing bad configuration is not silently changed during upgrade. Variable-product rules and manual BOMs may still need direct setup correction; the named validation message guides that review.

`_rm_medal_rack_stock_info()` is read-only and does not call `_rm_design()` or `_rm_bom_tree()`. Reports read frozen part identity when available, otherwise the existing rack catalogue. This prevents BOM configuration from breaking a draft stock report.

### Contact/personnel design

The inherited Contacts view consolidates this addon's six pages under a first-level Personnel workspace, preserving their page names and fields. It adds scoped metric/action cards and restores native contact fields instead of hiding and duplicating them. Third-party tabs are not replaced. The dedicated Personnel form shares the same overview styling. The modal's medals list is outside a narrow label group and displays explicit acquired/required/supplied columns. SCSS is scoped to addon wrappers, supports smaller screens and is compiled as part of validation.

Standalone checks: `python3 ribbon_medal/tests/test_patch31_standalone.py`. The current database regression suite includes new first-rack eligibility, server-side person selection, dimensional checking, report independence and unit-review safety checks. See the validation report for execution boundaries.
## Bulk order integration

`rm.bulk.order` belongs to one company and links to a single quotation. Each `rm.bulk.order.line` retains its serial and source values. An eligible row holds one verified Personnel contact and one `rm.bulk.order.rack` per requested type before quotation creation. The staged rack holds the resolved product, ordered quantity, currency, catalog price and priced unit amount. Unique constraints protect the quotation, person and prepared-line links. The stock and manufacturing workflow therefore uses the existing sale line actions.

The 18.0.2.7.43 pre-migration drops the old unique sale-line constraint on the bulk row. The model now enforces uniqueness by bulk row and rack type. The legacy requested quantity remains the ribbon quantity. The importer maps the three explicit quantities and accepts a legacy generic quantity column for ribbons. Rates are stored by bulk order, rack type and award. Prepared products or active quotation designs supply award IDs and ordered point quantities. The bulk order applies point rates before sale confirmation freezes the design.

The 18.0.2.7.44 migration converts the old header defaults to the corresponding type quantities. Draft personnel edits track the changed types so preparation updates the existing rack designs and leaves quantities edited separately on other quotation lines intact. Preparation applies each person’s changes within a savepoint and confirmation checks for pending edits.

A draft acquisition refresh previews the stored rack composition against current acquisitions and updates prepared racks or the same quotation lines under the draft lock. Corrected BP and mobile fields and the matching basis are stored separately from the imported values. Exclusive matching uses the selected identifier and skips updates from the other identifier.

Import saves at most 2,000 rows without resolving contacts or creating sale lines. Preparation uses the existing draft order lock. Each RPC attempts up to 50 rows and saves a cursor, attempted count and total. The client action continues only from the expected cursor, so replaying a stale RPC leaves the current progress intact. Per-person savepoints retain review notes while letting other rows proceed. A new run retries unresolved rows and skips already prepared lines. The duplicate check uses the full bulk list even when preparation runs in batches.

Stored normalized BP and mobile keys on contacts let each batch fetch only relevant matches. Rack product resolution caches identical award combinations within the batch. The cache is cleared after a failed row that may have rolled back product creation. Point rates are applied to prepared racks or quotation lines touched by that batch.

On a bulk order without a quotation, `action_create_quotation()` is the only action that creates the sale order. It locks the bulk, validates included rows and required rates, creates the quotation and its lines, and removes staged racks in the same transaction. Repeating the action opens the linked quotation. Bulk orders with an existing quotation still prepare directly against the draft lines. The ORM adds the staging model on upgrade. Existing linked quotes continue using their sale lines.

Header default changes update the requested quantities of the corresponding types across the draft bulk order. Prepared rows track these edits in `pending_quantity_types` until preparation applies them. Products rate fields retain six decimals in storage and use the bulk currency for display.

The import wizard reads headings, suggests editable mappings, and passes source rows to the persistent bulk order. Contact updates and rack preparation use separate savepoints. A contact can remain linked while its missing award information is corrected. Duplicate identities and business validation errors stay visible on their rows. Use the standard Rack Sales group and allowed-company record rules for the importer and bulk orders.

Bulk matching combines the exact normalized BP and mobile candidates before resolving rank. Rank and force play no part in narrowing those candidates. A unique match uses the saved contact rank, or a resolvable row rank if the contact has none. An unresolved rank can still require review when creating a contact.

The two date destinations store editable source strings on `rm.bulk.order.line`. The matching savepoint parses and writes supplied dates to `res.partner.rm_joining_date` and `res.partner.service_confirmation_date`. A malformed date raises a row review and keeps its source text for correction. Blank cells preserve populated contact dates.

`res.partner.create()` and the existing-person branch of bulk matching use `_rm_police_service_date_defaults()`. A Police rank enables the fallback. A ten-digit BP number supplies an estimated joining date from its third and fourth digits when the joining date is blank. A missing confirmation date can use a joining date on or before today. The creation path calculates these values from the final inputs on save. Bulk preparation also fills missing dates on linked draft rows in the matching savepoint before reading the award ledger. The row exposes the resulting dates as read-only related fields.

Service age and acquisition rules continue to read `service_confirmation_date`. Confirmed rack snapshots retain their recorded designs. Rows with no eligible ribbons report whether the rank, confirmation date, or verified awards need attention.

The bulk personnel list opens `view_rm_bulk_order_line_form` for row review. `action_insert_as_person()` locks the draft bulk order and calls the same matching and linking logic as the batch import. The single-row action lets an operator choose one row from a repeated input, while matching still checks existing contact identities and the unique personnel link. Quotation preparation uses the separate batch action and its list-wide duplicate checks.

The single-row action fills `selected_person_id` from the verified `person_id` when the selector is empty. The action can also fill an empty selector on a previously linked draft row. The bulk import keeps its own matching and duplicate checks.

`_rm_personnel_awards_action()` opens an editable `res.partner` dialog with the existing personal-award and mission ledgers. The bulk row opens the dialog in a mode that displays rank and confirmation date as read-only. Edit their source values on the bulk row so a later preparation uses the corrected details. The Personnel quote buttons open the same editor when a rack cannot be resolved. The next quote attempt resolves eligibility again. Ribbon design flushes the Personnel fields read by the live acquisition SQL view before querying it.

`wizard/personnel_ocr.py` isolates local OCR. It uses vector rules in outlined PDFs when available and detects printed grid lines in photos and raster scans. It assembles the cells with white space, reads Tesseract word coordinates, and retains empty cells and uncertainty flags in their physical rows. Tesseract runs with a bounded timeout and a selected language pack. `models/personnel_text.py` supplies Bangla header keys, digit normalization, and editable Latin name suggestions.

The import wizard stages OCR and Bangla names in `rm.bulk.order.import.row`. Only `action_import()` passes reviewed rows to `_import_rows()`. The wizard stores the original name on the bulk row, and the matching step updates `name_bng` and `name_eng` using the reviewed values. Keep transient rows scoped to the wizard and preserve the bulk order's existing match and draft-lock checks.

The production report reads the frozen recipe. Prior to fulfillment it uses the confirmed design for planning. After fulfillment it uses the linked manufacturing orders and raw moves for the quantities. A stock-supplied assembly contributes its stock quantity to the assembly totals and the open manufacturing orders contribute their material requirements.

## Contact form tabs

`views/res_partner_views.xml` declares the Contact Details page and sets the conditional Personnel page as the notebook's autofocus target. `res.partner._get_view()` moves the composed contact groups into Contact Details after Odoo has applied inherited views and local address formatting. This preserves the field options, modifiers and actions added to those groups, including localized fields and phone actions. Separate writer and publisher controls at the top level follow them into the tab.

When Personnel is hidden, Odoo opens the first visible page, Contact Details. Both tabs remain accessible on personnel records. The relocation runs only on a form with the Ribbon Medal Contact Details page.

## Release checklist

For **every version update**, update the version on `docs/USER_MANUAL.md` and revise the user procedures, examples, setup requirements, and troubleshooting affected by the release. Update this developer manual, the README, the validation report and the changelog for the same version. Include both current manuals in the version-suffixed ZIP and verify that the archive version matches `__manifest__.py`.

Bulk orders created independently can link several rack-specific quotations through `sale.order.rm_split_bulk_id`. The original quotation link supports existing bulk orders. The preview wizard recomputes readiness before committing. Confirmation shares the bulk lock and each sale line retains its unique personnel-row and rack-type link. Backorder review derives from requested types, staged records, point-rate readiness and existing quotation links.


Bulk preparation saves award and attachment quantities per rack design and copies them to sale lines. Quantity-only edits reuse the prepared product. Repeated preparation batches reuse duplicate checks until personnel identity inputs change. Older records can resolve the missing composition on demand.


Grouped MOs retain their original owner field and link every participating sale line through `rm_batch_line_ids`. Each line stores the quantity assigned to the shared finished-rack MO. Reporting counts the MO's component moves once and apportions the finished quantity across recipients. The bulk action groups by frozen recipe, rack type, instructions and fulfillment mode.


## Completing selected rack MOs

The standard Odoo 18 `mrp.production.button_mark_done` entry point opens a wizard for linked supporting work or shortages. Preview reservations run in a savepoint and roll back if the wizard opens. Confirmation checks production access again, locks the linked sale lines, reserves stock and completes supporting MOs in dependency order. Native move quantities and production posting account for consumed shortages, with the approved quantities recorded on the MO. Missing tracked quantities require actual lot or serial entry. Standard Odoo checks still run. A failure while posting the managed orders rolls back the confirmation transaction.

## Word personnel import in 18.0.2.7.56

The DOCX reader in `wizard/personnel_docx.py` reads `word/document.xml` with lxml. It supports transitional and strict WordprocessingML namespaces, text runs, paragraphs, hyperlinks and repeated headings. Archive expansion is limited to 48 MiB and 4,096 members. DTD input is rejected, entity resolution and network access are disabled. Editable table rows pass through the existing importer limits, mapping, Bengali digit conversion, transliteration and review flow.

The shared `imported_english_name` helper preserves an existing Latin contact name when an imported bilingual row contains the exact generated suggestion. A distinct reviewed English spelling can update the contact. This rule also applies to existing PDF, spreadsheet and image imports.

The standalone DOCX tests exercise repeated headers, leading zeros, Bangla names, two thousand rows, size limits, malformed files, merged cells and preservation of existing names. The Odoo transaction test covers DOCX upload through mapping, review, import and contact linking.

## Website orders in 18.0.2.7.56

The public GET /ribbon-medals route renders website.layout with a scoped responsive design. The POST /ribbon-medals/order route validates allowlisted values with website_order_values.validate_order and creates only an rm.website.order. Website and company come from the current request. The form uses Odoo CSRF protection, a session-bound random submission token, a honeypot, a session cooldown and a database advisory lock plus unique token constraint. Public and portal users have no model ACLs. Public responses disclose only the reference saved in their session.

Rack Sales users review requests under the global allowed-company record rule. The bulk conversion checks write access and the rack sales role, locks the request row, and reuses an existing linked bulk order on retry. Individual requests create one reviewable personnel row. Unit requests leave the personnel list for the existing importer. Contact matching, awards, quotations and production run through the established staff actions.

The generated product photograph is static illustrative artwork. Template, CSS and frontend JS are under views/website_showcase.xml and static/src/website. Upgrade the module to register the model, views, routes and frontend assets. The website integration requires live Odoo testing for inherited layouts, CSRF, session cookies, record rules and form submission.
