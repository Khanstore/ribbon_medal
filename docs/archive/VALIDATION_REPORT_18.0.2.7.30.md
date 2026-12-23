# Validation Report — 18.0.2.7.30

Date: 4 November 2026

| Check executed for this patch | Result |
|---|---|
| Python AST parsing | PASS — 61 Python files |
| XML parsing | PASS — 52 XML files |
| Odoo 18 XML data Relax NG schema | PASS — all manifest-loaded XML |
| Manifest data files and backend asset paths | PASS |
| Access CSV shape | PASS — 63 rows |
| Original recipe regression suite | PASS — 12 tests |
| Price preview and collapsed-panel regression suite | PASS — 8 tests |
| Managed stock reservation override signature | Matches official Odoo 18 `_action_assign(force_qty=False)` |
| ZIP integrity and single addon directory | Checked when packaged |

The new standalone suite executes the actual extracted `_rm_price_values()` and wizard `_compute_rack_total_price()` methods with controlled ORM doubles. It checks absent and unsaved orders, total supplied-medal deductions across several racks, option/currency handling and incomplete input. It also executes the real presentation helper to check default folding, visible assembly rows, empty-panel behavior and HTML escaping. These are focused checks, not an Odoo database simulation.

The Odoo 18 schema and stock method signature were checked against official source commit `a0a9ca6ae4b5190490b389ef522140e73a60776b`.

## Live validation still required

No PostgreSQL-backed Odoo instance is available here. The 20 database-backed regression test methods in `tests/test_order_workflow.py` are included but have **not** been executed. The new patch has not been installed/upgraded on a live Odoo database, and its browser views have not been rendered in a running Odoo application.

Test on staging: upgrade backfill, book-plus-rack confirmations, no rack reservation/MO before applying the choice, reuse of waiting transfers, stock-only/mixed/full production, pending cancellation, saved/unsaved wizard previews, three role-specific users, multi-company access, and the native disclosure in your Odoo HTML field renderer. Verify manufacturing, delivery, report PDFs and accounting with realistic data.

The 2.7.29 report is retained under `docs/archive` as historical evidence. Its Odoo import check does not certify this patch's runtime behavior.
