# Upgrade notes — 18.0.2.7.1

## Fix
Odoo rejected the personnel search view because `is_retired` is computed with `store=False`, making it unsearchable. The invalid filters and group-by option have been removed. Personnel search still supports name/English name, ID number, rank, force, workplace and phone.

## Upgrade
1. Back up the database and filestore.
2. Replace the module directory with this release.
3. Restart Odoo and upgrade `ribbon_medal` on a staging database first.
4. Confirm registry loads successfully and test personnel search and grouping.

No schema migration is included. If retirement filters are needed later, implement a correctly maintained stored status or a search method; simply storing a date-dependent Boolean is insufficient unless refreshed when dates roll over.
