# Recovery from a failed 18.0.2.7.84 upgrade

This release fixes the version 84 migration in place. Databases already fully upgraded to 84 do not replay that migration. The Access XML format and API remain the same as release 84.

1. Stop Odoo workers and imports. Back up the current database and filestore. Preserve the last known good backup from before the failed upgrade as well.
2. On a restored copy run CHECK_85.sql in pgAdmin. Save the counts. If the original, both archives and the unified table contain no records for a type you expect to have, locate a known good backup before proceeding. A missing table cannot be reconstructed from its name.
3. Replace the whole ribbon_medal directory with the new folder. Avoid a nested folder and check that the addons path does not contain an older copy. Use the same configuration and Python environment as your Odoo service. Do not uninstall the module or delete or rename any tables manually.
4. Run the upgrade with other workers stopped. Replace CONFIG and TEST_DB. If ribbon_access_bulk is already installed, use the 18.0.1.1.0 code and change the update list to ribbon_medal,ribbon_access_bulk.

       python odoo-bin -c CONFIG -d TEST_DB -u ribbon_medal --stop-after-init

5. Check the migration log for live, before_84 and retry_85 states. Compare the inserted and verified counts with your pre-upgrade snapshot and run CHECK_85.sql again. Identical records in both archives count once. The unified table can also include records entered after the first migration. Check a known person with each acquisition type. If source rows were missing, verify against the known good backup before using the upgraded database.
6. Restart normally only after a successful upgrade. If a conflict is reported, compare the named ID in the reported tables on the clone. Do not erase backup rows to silence a conflict. Restore the complete matching database, filestore and code for rollback.

The migration handles each table family separately. A live table is archived under _before_84 or, if already occupied, _retry_85. Existing snapshots are retained. With no source, existing unified records remain unchanged and a warning is logged. Unrelated rows in the unified table are kept. Same-key conflicts on links, flags, year or note stop the migration. Matching business rows preserve existing destination audit fields, then prefer the original snapshot for new inserts. See UPGRADE_84.md for model and client changes. Its original two-table count query applies only to ordinary first upgrades.
