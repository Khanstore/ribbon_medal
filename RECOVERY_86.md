# Ribbon Medal 18.0.2.7.86

Odoo attempted to remove a PRB during end-of-update data cleanup. An existing rack line item still referenced the PRB. The module now skips that cleanup operation for PRBs with inbound, single-column PostgreSQL foreign keys to their ID and logs the referencing table and column. It does not delete or reassign any rack lines, disable constraints, change the PRB category, archive the PRB or override normal manual unlink operations. A retained active PRB may still appear in selectors. Review its name and external ID before deciding whether it should be archived.

1. Stop other Odoo workers, preserve a full database and filestore backup, and rehearse on a restored copy. Run CHECK_86.sql in pgAdmin to record the PRB and its rack item IDs before and after upgrading. The sample ID 567 is only in the diagnostic query and tests. Use CHECK_85.sql for the acquisition table counts if the unification upgrade is unfinished.
2. Replace the complete ribbon_medal directory. Verify that the active addons path contains only one copy and that the manifest reads 18.0.2.7.86. Restart the Python process so it imports the cleanup hook.
3. With your normal Odoo Python environment and actual configuration file, run the following from the server directory. Substitute the clone name and config path as appropriate.

       python odoo-bin -c CONFIG -d TEST_DB -u ribbon_medal --stop-after-init

4. If ribbon_access_bulk is installed and has not yet been upgraded for unified acquisitions, deploy version 18.0.1.1.0 and update both using -u ribbon_medal,ribbon_access_bulk. No changes to the Access VBA are required from the version 84 client.
5. Verify successful registry loading and compare rack item IDs and acquisition counts. A warning such as "Keeping PRB 567 during module cleanup" is expected when that record is still selected for cleanup. Start Odoo normally and check an affected rack. See RECOVERY_85.md for the earlier data migration. If the update fails, keep the complete first error and traceback. Do not delete PRB 567, related items or their foreign keys.

The PostgreSQL regression used synthetic records and actual FK discovery. The standalone tests cover the cleanup decision. A full Odoo registry upgrade on the affected Windows database remains unverified.
