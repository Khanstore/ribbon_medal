# Release validation · 18.0.2.7.87

The baseline is 18.0.2.7.86. The installable add-on name, ORM model identifiers and existing XML and CSV ID declarations remain in place. One search view was added. The obsolete seed_rates import in the 18.0.2.7.65 upgrade now calls the current missing-rate loader. The 84 migration and PRB cleanup protection are retained.

| Isolated check | Earlier behavior | Current behavior |
|---|---|---|
| Select included rows, 2,000 eligible rows and 40 complete batches | 80,000 row visits for inclusion filtering | 3,988 rows across first scan and pages including lookahead |
| Simultaneous ribbon and two medal previews with identical inputs | 3 calls | 1 pending RPC |
| Exact identity lookup for six matching rack rows | 6 searches | 1 search_fetch |

Counts describe the specified steps only. Sparse lists, elapsed-time cutoffs, user edits and retries change the counts. The first pass still checks duplicates for the whole order. Contact ownership checks are limited to candidates and explicit selections. The list uses grouped review counts. Detailed totals are optional. Rack metadata requests ask for image sizes to check presence.

Run from the add-on folder with Python, its test dependencies and Node available.

```sh
python -m unittest discover -s tests -p "*standalone*.py"
python tests/benchmark_matching.py
node tests/control_client.mjs
node tests/rack_preview.mjs
node tests/bulk_preparation.mjs
```

The isolated tests use stubs for Odoo. The matching simulation uses 2,000 rows, 20,000 contacts and one simulated search_fetch. Independent PostgreSQL 16 fixtures checked ledger equivalence, mixed source and backup tables, repeat migration, conflicts, archived rows and foreign keys including two references to PRB 567. The fixture used the module's reference detection helper with a cursor adapter. These checks do not establish registry loading, browser rendering, production throughput or compatibility with local modifications.

Use a disposable Odoo 18 database for installation, upgrade and integration testing. The optional test_roster_benchmark.py creates a large dataset under the rm_benchmark test tag. Compare the same anonymized roster and database snapshot before and after. Measure import, preparation, review and quotation separately. Check row counts and totals alongside elapsed time.

## Development references

- [Odoo 18 coding guidelines](https://www.odoo.com/documentation/18.0/contributing/development/coding_guidelines.html)
- [Odoo 18 performance](https://www.odoo.com/documentation/18.0/developer/reference/backend/performance.html)
