# Ribbon Medal — Developer Manual

Version **18.0.2.7.30** · Target **Odoo 18** · Author **SM Ashraf**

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
| `models/workflow_presentation.py` | Escaped HTML panels and the default-closed material disclosure |
| `models/workflow_math.py` | ORM-independent recipe scaling and total supplied-medal deductions |
| `wizard/rm_sale_line_person_wizard.py` | Person selection, quantities, supplied-medal editor and consistent price preview |
| `views/rm_order_workflow_views.xml` | Sales workbench, production/delivery actions, options, thresholds and report extensions |
| `security/` | Existing ACLs plus role groups, company rule and option ACLs |
| `report_rack_order.xml` | Customer and production copies, including instructions and selected options |
| `tests/` | Standalone recipe tests and database-backed Odoo regression suite |

The earlier manuals are preserved under `docs/archive`. They do not describe current fulfillment behavior.

## Confirmation and design snapshots

`SaleOrder.action_confirm()` calls `_rm_freeze_design()` before standard confirmation. After standard confirmation, it calls the idempotent `_rm_ensure_delivery()` for each non-legacy rack line. It does not call a person's legacy issue cascade. Rack lines are excluded from automatic `_action_launch_stock_rule`; non-rack lines continue through standard Odoo sale procurement.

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

Staff choose a mode per line:

- `stock`: reserve the whole exact finished quantity or fail atomically.
- `mixed`: reserve finished stock, manufacture its shortage, and reuse exact intermediate stock before creating supporting MOs.
- `manufacture`: manufacture the full requirement and its manufactured subassemblies; use raw inventory normally.

`action_rm_start()` checks the user's role and record access, locks selected sale lines in ID order with `FOR UPDATE`, validates their state, freezes any revised design and validates tracked materials. Confirmation creates one standard waiting outgoing picking per rack line, linked to the sale's procurement group. Starting fulfillment reuses it. `_action_assign()` excludes managed moves until their originating line has explicitly started; picking validation also rejects unstarted requirements. Native sale delivery counters and invoice-delivered-quantity logic therefore retain their normal links.

Stock and manufacturing moves carry `rm_order_line_id`. Top-level delivery moves also carry `sale_line_id`. Manufactured components are linked through standard `move_dest_ids` / `move_orig_ids` chains. Native `_action_assign()` owns reservations and quant locking. Displayed `free_qty` is advisory; it is not the final reservation decision.

Rack moves use `make_to_stock` so standard MTO routes cannot create duplicate manufacturing work. `_adjust_procure_method()` and automatic scheduler triggering are filtered only for managed rack moves. Ordinary products retain their standard behavior. Raw shortages require normal manual purchasing/receiving; this patch does not create purchase orders.

Exact product IDs enforce exact row/part/rack matching. `find_best_stock_match()` no longer returns longer contiguous rows for trimming. Manual production batches are not exposed; only the automatic stock-versus-shortage split is supported.

## Customer-supplied medals and price

Deposits are a validated JSON map of award IDs to **total quantities for the whole sale line**. They create no receipts, inventory valuation or separate ownership tracking.

Pricing starts from the full standard rack price, subtracts only size-specific medal `lst_price × supplied quantity / rack quantity`, then adds accessory price adjustments. Company-currency amounts are converted to the sale currency. Ribbons, attachments and assembly are not removed by the deposit deduction.

The selected medal product IDs are resolved from the award and size. `deduct_supplied_medals()` subtracts only direct medal components from the scaled root recipe; it never changes the nested ribbon part or accessories. Excess quantities are rejected. Supplied-medal orders skip finished-rack reservation. Mixed mode can still reuse exact intermediate assemblies; stock-only mode is rejected.

## Completion, delivery and cancellation

The previous automatic child-MO completion override and automatic production from picking validation have been removed. For managed MOs, staff must complete supporting MOs first. The completion guard requires full MO quantities and sufficient tracked material reservations.

Production and delivery have independent role checks. Picking validation refuses open manufacturing work or incomplete rack-line quantities. Different order lines can be delivered separately; a started line is handled as a whole quantity.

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
- `_rm_ensure_delivery()` locks the line and reuses existing active managed delivery moves. Start is still explicit; confirmation produces no rack reservations or MOs. Normal book/non-rack procurement is unchanged.
- The `18.0.2.7.30` post-migration prepares missing waiting transfers only for frozen, confirmed, unstarted non-legacy requirements in one-step warehouses. It does not create MOs or reserve stock. Existing active transfers are skipped; multi-step warehouses are logged and skipped. Test this migration on staging.
- Tracking validation now applies to the finished rack and the direct materials of MOs actually created. Stock-only fulfillment does not require unused raw materials to be tracked.
- Full-order cancellation also cancels pending rack requirements, allowing standard picking cancellation afterward.

Additional focused checks: `python3 ribbon_medal/tests/test_patch30_standalone.py`. These need MarkupSafe and lxml, which are dependencies of Odoo. The tests exercise the actual extracted price/preview methods with controlled ORM doubles and the real presentation helper; they are not database integration tests.
