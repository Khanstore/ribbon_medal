# Ribbon Medal — Developer Manual
Version: 18.0.2.7.1
Target: Odoo 18

## Purpose and scope
This module manages personnel award eligibility, award acquisition history, visual ribbon/medal racks, sale quotations, stock-aware rack fulfillment, and manufacturing. Personnel data is integrated into `res.partner`, not a separate personnel table.

## Installation and upgrade
1. Back up the PostgreSQL database and filestore.
2. Place `ribbon_medal` in an enabled custom addons path.
3. Restart Odoo and update the Apps list.
4. Upgrade with `-u ribbon_medal` against a staging database first.
5. Review server logs and complete the regression checklist below before production deployment.

## Dependencies
Manifest dependencies include `base`, `sale`, `stock`, `mail`, `website_sale`, `purchase`, `product`, and `mrp`. Backend JavaScript, XML templates and SCSS are declared under `web.assets_backend`.

## Main model areas
- `models/res_partner.py`: extends `res.partner` with personnel identity, force/rank/workplace, service dates, award ledgers and rack pricing/counts. `is_retired` is a computed non-stored field; do not use it in search domains or group-by contexts unless redesigned as a properly maintained stored field.
- `models/rm_decoration.py`, `models/attachments.py`, `models/prb.py`, `models/rm_prb.py`, `models/rm_rules_category.py`: award catalog and eligibility configuration.
- `models/rm_acquisition.py`, `models/rm_personal_award.py`, `models/posting_mision.py`, `models/rm_acquisition_custom.py`, `models/rm_excluded_award.py`: acquisition sources, ledger and overrides/exclusions.
- `models/rm_rack_line.py`, `models/rm_rack_product.py`, `models/rm_medal_part.py`, `models/rm_medal_rack.py`: rack/line/part products and stock units.
- `models/rm_set_template.py`, `models/rm_set_order.py`, `models/rm_set_order_line.py`, `models/mrp_production.py`: templates, component selections and manufacturing integration.
- `models/sale_order.py`, `models/stock_picking.py`: sales and delivery integration.
- `models/rm_person_search_wizard.py`, `models/rm_partner_to_person_wizard.py`, `models/rm_sale_line_person_wizard.py`: transient workflows.

## Views and navigation
- XML views live in `views/`; menu hierarchy is declared in `views/ribbon_medal_menus.xml`.
- Personnel search uses searchable fields such as name, `name_eng`, `id_number`, rank, force, workplace and phone. Computed non-stored fields must not be used as searchable domain/group-by fields.
- Keep existing XML IDs stable when changing views/actions.

## Security and data
- Access control is defined in `security/ir.model.access.csv` and `security/ribbon_medal_security.xml`.
- Data and initial catalogs are in `data/`. Migration scripts are under `migrations/`; preserve existing migration directories.
- Avoid direct SQL changes to business records unless a migration requires them with safe transaction/rollback handling.

## Engineering guidelines
- Use Odoo ORM and `@api` conventions; avoid raw SQL for normal CRUD.
- Validate required data on the server side and keep user-facing errors actionable.
- Keep stock quantities/reservations consistent with Odoo stock moves and manufacturing states.
- Cancellation/release behavior must be idempotent and must not release delivered or otherwise committed units.
- Batch searches/creates for large datasets; avoid per-record search loops.
- Use Odoo 18 `<list>` views, direct expression modifiers such as `invisible="..."`, and avoid deprecated `attrs`/`states`.
- Add tests for reservation, manufacturing and award eligibility edge cases.

## Regression checklist
- Module install and upgrade on a production-like Odoo 18 database copy.
- Personnel create/edit, ID uniqueness per force, search by name and English name.
- Award acquisition, exclusion, custom ledger and rack rendering.
- Rack order wizard, quotation creation and sale confirmation.
- Exact stock reuse, line reuse/trimming, component shortages, manufacturing status.
- Delivery, cancellation and reservation release; retry actions to check idempotency.
- Access rights for ordinary users versus managers.
- Asset compilation and browser console after hard refresh.

## Validation boundary
This release removes invalid search filters on computed non-stored `is_retired`. Syntax checks can run offline, but registry loading and workflow behavior must be verified in the target Odoo environment.
