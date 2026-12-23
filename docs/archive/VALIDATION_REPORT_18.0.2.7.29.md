# Validation Report — 18.0.2.7.29

Date: 4 November 2026

## Checks completed

| Check | Result |
|---|---|
| Python parsing across the addon | PASS — 58 Python files |
| XML parsing across the addon | PASS — 52 XML files |
| Odoo 18 XML data Relax NG schema | PASS — manifest-loaded XML files |
| Manifest data paths | PASS — 46 declared data files exist |
| Declared backend assets | PASS — all declared paths exist |
| Access CSV shape | PASS — 63 ACL rows |
| New standard-view inheritance XPath targets | PASS — checked against official Odoo 18 XML source |
| JavaScript syntax | PASS — 7 JavaScript files |
| Full addon import using official Odoo 18 Python source | PASS |
| Database-backed test module import | PASS — import only |
| Standalone recipe regression tests | PASS — 12 tests |

The Odoo source used for API/import/view checks was branch `18.0`, commit `a0a9ca6ae4b5190490b389ef522140e73a60776b`.

The standalone tests cover the supplied Shadhinata medal example, unchanged ribbon/accessory requirements, multiple-rack scaling, total rather than repeated deposit deductions, repeated medal products, invalid quantities, excess/unrelated deposits, unit ratios and preservation of the frozen source recipe.

## Not executed here

A functioning PostgreSQL-backed Odoo server was not available. Consequently, this package has **not** been installed or upgraded against a live database in this workspace. The 13 Odoo integration test methods are included but have **not** been executed.

UI rendering, OWL behavior, report PDF pagination, concurrent database reservation, multi-company access, manufacturing completion, delivery valuation and accounting effects remain staging acceptance checks. An import pass cannot establish these outcomes.

The source was reviewed against the agreed workflow and official Odoo 18 method signatures. These checks do not justify an “error-free” or production-certified claim. Back up and validate the upgrade on a staging copy before production use.

## Operational boundaries

- The explicit fulfillment workflow requires a one-step delivery warehouse.
- Product-template thresholds are shared by variants; quantities are checked per variant.
- Stock details expand the full recipe and do not act as a net purchase planner after alternative parent-stock reuse.
- Standard role permissions remain in effect outside the managed rack workflow.
- Legacy virtual unit records are retained but are not converted into inventory quants automatically.
- Cancellation records a recovery decision; physical recovery, invoice corrections and refunds use standard Odoo documents.
