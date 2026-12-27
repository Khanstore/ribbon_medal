# Developer manual — Ribbon Medal 18.0.2.8.1

## Personnel Overview (18.0.2.8.1)

- views/res_partner_dashboard_views.xml: the overview page inside view_rm_profile reuses name_eng and name_bng with nameplate-specific view labels; rm_cap_size and rm_belt_size move from Preferences to Personal Details. Both keep the previously applied Rack Sales view restriction. rm_note and comment are exposed on Overview and the existing Notes page; one field each in storage.
- models/res_partner.py and models/res_partner_dashboard.py: the field declarations remain unchanged, with no new SQL columns, constraints, compute work or data conversion.
- Companion ribbon_access_sync 18.0.1.1.5 uses personnel_text_values in policy.py from the existing _access_one method. _describe includes both sizes in the normal preview snapshot. The legacy VBA payload already sends the four values; its wire format is unchanged. Reimport to populate existing records. No contact-matching or acquisition behavior changes.
- tests/test_personnel_dashboard_standalone.py verifies the view locations, labels, access groups, retention of existing tabs and shared notes. Offline tests do not validate the full Odoo UI. On Odoo 18, verify a Rack Sales user and a basic personnel user, edit/save the fields in Overview, and confirm changes in Notes. Test companion browser preview, applying, repeat export and preservation of saved values when incoming measurements are blank.

## 18.0.2.8.0 production cycle

The historical developer manual is in archive/DEVELOPER_MANUAL.md. The following section records the production cycle changes from 18.0.2.8.0.

## Source map
- models/sale_order_workflow.py: per-order fulfillment, combined-planner entry and delivery creation.
- wizard/rm_production_pool.py + views XML: warehouse-scoped preview and revalidated creation; request lock; exact recipe grouping; greedy allocation; native move splitting to cap linked destination demand; no client-controlled privileges.
- tools/production_pool.py: pure date ordering, recipe signature, stock netting, partial allocation.
- models/sale_order_line_workflow.py: frozen BOM creation, shared origins, rm_pool_managed marker, recomputed statuses; standard previous per-order path preserved.
- models/mrp_production_workflow.py: stored rm_rack_stage classifier, explicit rm_recipe_level for new MOs, rm_pool_allocations JSON per finished run, shared sale order references and dependency-first completion. Explicit shortage approval; supporting MOs retained; none are silently deleted. Ready-stock uses the same completion logic.
- models/stock_move.py: native backorder/split source attribution and finished-output reservation gate for pooled manufacture-only lines.
- models/stock_picking_checkout.py, models/stock_picking_workflow.py, wizard/rm_handover*: validated reserved whole set quantities, native backorder validation, handover snapshot. No standalone stock adjustment is created.
- report/rm_production_run.xml: print bound to mrp.production, summaries and actual frozen material demand.
- models/sale_order.py, report/rm_labels_templates.xml, tools/order_control.py: one combined label per personnel/order, package suffix accepted by existing order scanner.
- static/src/components/rm_person_profile/profile.xml: acquired/customized left comparison and previous-order right comparison.
- report/rack_order_templates.xml: removes the unconditional fixed half-page whitespace; existing nonbroken rows and separate pages retained.
- tests/test_production_pool_standalone.py and tests/test_order_workflow.py: pure and ORM integration tests.

## Invariants
Group by exact recipe and warehouse, never title alone. Existing reservations are preserved and open work excluded. Separate customer-owned materials; no new recipient quantity or price for extra stock. Only allocate whole sets. Native stock move splitting preserves the sum of original demand and old reservations; refuse on inconsistent native result. The root MO records only this run's recipient allocations. Supporting MO stock links remain native. No fake receipts are created to cover shortages. The order stage derives from lines/moves, not from a manual status override. When a run is smaller than the entire demand, finish it and then replan the leftover; no native backorder for a partly completed frozen MO is enabled in this release. Existing per-order production can still be used, except partially planned lines must return to the combined planner. Sale prices, rule tables and acquisitions are unchanged.

Authorization: existing Rack Sales and Rack Production permission for planning; Rack Production for completion; Rack Delivery for handover. Model ACL and standard record rules remain in effect. No sudo for new actions. Explicit approval dialogs may be created by authorized production staff. New fields are introduced by module upgrade; computed stored classification must be verified for old records. Legacy ordinary Odoo manufacturing menu is not globally filtered. Existing open cross-order MOs require coordinated cancellation, as frozen recipes cannot be altered individually.

## Verification
Run standalone checks from tests directory: python -m unittest discover -p '*standalone.py'.
Run test_order_workflow.py on an Odoo 18 test database with module test tags and verify source order/recipient allocations, raw consumption, stock moves, partial delivery/backorders and print PDFs. Deployment validation must check the warehouse configuration, access rights, database migration and actual report rendering. Static checks do not replace live Odoo testing.
