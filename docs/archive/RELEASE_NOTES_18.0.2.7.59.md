# Ribbon Medal 18.0.2.7.59

## Changes in 18.0.2.7.59 — Medal descriptions and personnel performance

Medal Part and Medal Rack descriptions now show awards in reverse sequence.
Repeated awards are printed repeatedly (Darfur + Darfur), and the size stays
at the end. Existing part descriptions are refreshed during upgrade in batches.
Existing combination identities, BOMs and stock are preserved. Historical frozen
order snapshots are not rewritten; new snapshots use the corrected medal text.

Personnel ledger searches and price/count calculations have been optimized.
All features from 18.0.2.7.58 remain included, including Access Order Notes,
DOCX/Bengali import, bulk preparation before quotation, point-rate reports,
stock reservation review and the website showcase.

Upgrade the existing module (do not uninstall). Back up the database and filestore,
replace the addon folder, stop Odoo and run its module upgrade against the correct
database. For your Docker service, from the compose directory:

```sh
docker compose stop odoo18
docker compose run --rm odoo18 odoo -d YOUR_DATABASE -u ribbon_medal --stop-after-init
docker compose up -d odoo18
```

Close old Personnel/bulk tabs and reload after upgrading: live ledger technical
row IDs have changed. Verify a repeated-medal person, both medal sizes, and bulk
Points/Products and Rates before generating new quotations.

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

