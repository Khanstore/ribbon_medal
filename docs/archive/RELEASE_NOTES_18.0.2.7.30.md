# 18.0.2.7.30 — Stock details and order workflow corrections

- Keep complete racks and intermediate assemblies visible; collapse the individual ribbons, medals and accessory rows by default under **Materials and accessories**. Expand/collapse remains available without extra JavaScript.
- Fix the person-wizard price preview's `Expected singleton: sale.order()` error. Share a direct price calculation with real order lines; handle unsaved and absent orders without constructing a temporary sale line.
- Add a **Confirm Sale Order** action and a clear draft explanation in the workbench. Confirmation remains separate from starting manufacturing.
- Create waiting rack delivery entries on sale confirmation, including orders containing normal products such as books. These entries do not reserve stock or create MOs until fulfillment starts.
- Reuse the waiting rack transfer on Start Production; prevent ordinary Check Availability from reserving an unstarted requirement.
- Backfill missing waiting deliveries for existing confirmed, frozen, unstarted 2.7.29 requirements in one-step delivery warehouses. Preserve existing transfers and legacy issued units.
- Allow stock-only fulfillment without requiring tracking on raw materials that are not used. Validate materials when their MOs are actually created.
- Keep pending-order cancellation compatible with the waiting transfers.
- Update manuals, upgrade notes and regression coverage.

Validation: 20 standalone checks pass, including exact price/preview methods exercised with ORM doubles. Python/XML/manifest/access checks and the official Odoo XML data schema pass. Twenty database-backed regression methods are included but not executed here. Install and upgrade on staging before production.
