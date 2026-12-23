# Ribbon Medal — User Manual

Version **18.0.2.7.30** · Odoo **18** · SM Ashraf

This manual describes the current workflow. The previous manuals are retained under `docs/archive` for historical reference; their automatic issue, trimming and automatic production-completion instructions do not apply to new orders.

## 1. Purpose and personnel records

Use the app both as a personnel decorations register and as Khan Store's quotation, stock, production and delivery tool. Personnel are Contacts marked **Is Personnel**, with an ID number, force, rank, posting and service information.

Create or find a person before adding rack lines. Enter official award declarations when received; otherwise enter the customer's reported awards. Keep the source/reference in the award record's available notes or reference fields. This release does not introduce a separate declaration approval process.

The acquisition ledger continues to combine personal awards, missions, automatic seniority and batch rules, with existing exclusions and custom overrides. Automatic rules remain enabled. Changes to personnel or awards affect future rack designs, never silently change an accepted order.

The supported rack kinds remain Ribbon Rack, Tunic Medal Rack and Meskit Medal Rack. A **ribbon row** means an assembled row of ribbons; an **order line** means one customer's rack requirement on a sale order.

## 2. Initial setup

1. Assign the appropriate roles under the user's access rights: **Rack Sales**, **Rack Production**, and **Rack Delivery**. A single employee can hold all three. Ribbon Medal **Manager** includes all three and can configure master data and review material recovery.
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
4. For medal racks, enter customer-supplied medal quantities. These are **totals across the entire order line**, not a quantity repeated for every rack.
5. Open **Stock / Production** on the line. Select backing and pin, enter special instructions, and review **Stock Details**. These choices and instructions are printed on the quotation and rack worksheet.
6. Review the final price. Shortages are informational and do not prevent quotation preparation or acceptance.

Customer-supplied medals are not received into inventory, valued, tracked as customer property, or given their own stock movements. Only their medal selling value is deducted. Their ribbons, devices, backing, pins and assembly remain chargeable and consumable.

Example: for Shadhinata, Rajat Jayanti and Seniority 1, when the customer supplies the Shadhinata medal, only that medal is excluded from store consumption. All three ribbons, the other two medals and other configured materials remain required.

For several identical racks, one supplied medal reduces the total order charge once. Its value is divided by the line quantity when calculating the unit price.

## 4. Stock visibility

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

**Confirm** freezes the specific design, complete recipe, quantity, price, person reference, option labels and special instructions. It creates waiting rack delivery entries alongside normal products such as books. It does not reserve rack stock, create MOs or deliver anything. In the draft rack workbench, **Confirm Sale Order** confirms the entire quotation; its message explains why production cannot start yet.

If a correction is needed before any MO exists, open the workbench and click **Revise Before MO**. Existing reservations are released and the previous snapshot is recorded in the sale order chatter. Make the correction deliberately. To adopt newly changed awards, reselect the person using the configuration wizard. Applying the fulfillment choice freezes the revised design again.

Once any MO has been created for the line, including a subsequently cancelled MO, revision is prohibited. Cancel the affected line and add a replacement. Other order lines are unaffected.

## 6. Choose stock or manufacturing

Select a fulfillment choice for each line:

| Choice | Result |
|---|---|
| Reserve Stock Only | Reserve the full quantity of exact matching finished racks. If insufficient, nothing is committed and staff are asked to choose another mode. |
| Reserve Stock + Manufacture Rest | Reserve available finished racks; create MOs for the shortage. For production, reuse exact available rows or medal parts and manufacture their shortages. |
| Manufacture Everything | Manufacture the entire finished quantity and its manufactured subassemblies, even when matching stock exists. Raw materials are still consumed from inventory. |

Click **Apply Choice / Start Production**, or select whole lines in **Rack Operations → Sales** and click **Start Selected Lines**. Each selected line starts independently, but one click is one transaction: if a selected line fails, the request rolls back rather than leaving a partly applied selection.

There is no manual split into production batches. An automatic split between finished stock and a manufacturing shortage is allowed. Longer ribbon rows are never cut down to match shorter ones.

For orders using customer-supplied medals choose **Reserve Stock + Manufacture Rest** or **Manufacture Everything**. Mixed mode skips complete finished racks but can reuse matching medal parts and other subassemblies, then assembles the rack with the customer’s medals. Stock-only fulfillment is not appropriate when customer medals must be installed.

Starting manufacturing needs the Production role as well as Sales. One employee may have both. Starting stock-only fulfillment needs Sales. Shortages in purchased raw materials remain visible; staff arrange purchasing and receiving through normal Odoo operations.

## 7. Manufacture and deliver

1. Open **Rack Operations → Production**. Every MO has its originating rack line and special instructions.
2. Receive missing raw materials and reserve components.
3. Complete supporting row or medal-part MOs first, then the finished rack MO. Staff explicitly use the standard manufacturing completion action for each MO. The app does not silently complete supporting work.
4. Open **Rack Operations → Delivery**, reserve the full finished quantity and validate physical handover.

Delivery never completes manufacturing. Production is blocked when tracked materials are short, and delivery is blocked while the line still has open MOs. Rack MOs and delivery lines are handled in full quantities. Different finished lines on the same order can be handed over at different times; each started rack line has its own delivery transfer.

## 8. Cancellation and recovery

Use **Cancel This Line**, not direct cancellation of a managed MO or transfer. Open work and reservations for that line are cancelled; its commercial quantity becomes zero. The frozen snapshot and chatter retain its original requirement. Other lines continue.

If work has started, materials have been picked/consumed, or a supporting MO is complete, a Manager must record a **Cancellation / Recovery Decision** and perform the cancellation. The app does not invent stock returns. Completed goods remain in inventory; use standard stock returns, unbuild or scrap operations as appropriate and document them in the recovery decision.

Already delivered goods use standard returns and credit notes. Review any existing invoices or payments when cancelling a commercial requirement; cancellation does not automatically issue a credit or refund.

## 9. Upgrading existing installations

Back up and upgrade a staging copy first. Existing personnel and master records remain. Old issued units and MOs are retained as history, but new fulfillment uses standard inventory quantities and reservations.

A line with an older issued-unit link cannot start a second fulfillment through the new workbench. Finish or cancel that legacy work using its existing documents, then create a replacement line if necessary. Existing MOs must now be explicitly completed before delivery; delivery no longer completes them for you. Reconcile legacy virtual counts against physical inventory before relying on availability.

See `VALIDATION_REPORT.md` for completed checks and the live-database checks still required.

## Warehouse configuration

This workflow uses a one-step Stock-to-Customer delivery warehouse. Confirmation and starting rack fulfillment in a two-step or three-step delivery warehouse are blocked with a configuration message. Existing standard non-rack routes are unchanged.

## Fixes in 2.7.30

The person wizard preview now calculates the price directly and safely handles a saved, unsaved or absent sale order. It no longer builds a temporary sale line that could trigger the sale-order language singleton error.

On upgrade from 2.7.29, missing waiting deliveries are prepared for frozen, confirmed, unstarted rack lines in one-step warehouses. Existing active transfers and legacy issued units are preserved. Applying fulfillment reuses the waiting transfer. Ready-stock-only orders do not require tracking settings on raw materials that will not be consumed. Materials actually used in MOs must still be tracked.
