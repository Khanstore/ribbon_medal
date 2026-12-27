# 18.0.2.7.29 — Explicit rack fulfillment

Date: 4 November 2026 · Odoo 18

- Confirmed quotation lines freeze their design, recipe, quantity and price without creating manufacturing orders.
- Added explicit revision before MO creation and cancellation of only the affected line afterward.
- Added stock-only, mixed stock/manufacturing, and manufacture-everything fulfillment choices for selected whole lines.
- Added live warehouse stock breakdown, commitments, shortages and configurable material thresholds.
- Added configurable backing/pin products and price adjustments, with distinct recipe identities for physically different assemblies.
- Added instructions and option labels to customer quotations and production information.
- Corrected customer-supplied medal handling to deduct only medal value and material quantities, once across the whole line.
- Removed automatic manufacturing completion during delivery and implicit child-MO completion.
- Added separate Sales, Production and Delivery screens and workflow permissions.
- Added manager-reviewed recovery notes for cancellation after work/material consumption.
- Removed longer-row trimming from exact stock matching.
- Switched finished catalogue stock counters to native inventory quantities.
- Updated current user/developer manuals; retained old manuals as historical reference.
- Added standalone recipe tests and an Odoo database-backed regression suite.

Upgrade on staging first. Review roles, Track Inventory, set-template materials and physical stock. Legacy issued lines are retained and blocked from duplicate new fulfillment. Invoices/refunds and physical recovery use standard Odoo operations.

See `docs/VALIDATION_REPORT.md` for the validation boundary.
