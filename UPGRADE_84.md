# Ribbon Medal 18.0.2.7.84

## Before updating

This release targets the 18.0.2.7.83 schema. Back up the entire PostgreSQL database and filestore and rehearse on a restored copy. Stop imports and other writers. Record both source counts, including archived records. If the obsolete optional ribbon_access_dates module is installed, remove it on the test copy while the old models still exist. Export its optional custom timestamp field first if needed. The Access importers no longer use that module. Odoo audit timestamps of existing acquisitions are copied during migration.

Review external modules, automated actions, Studio fields, record rules and direct SQL integrations referring to either old model. Custom columns are preserved in the backup tables but do not automatically become fields on the new model. Update those integrations before production rollout. External database foreign keys to the old tables will follow the historical tables and require a separate mapping. No changes to business documents or the live database are made by extracting this archive.

## Upgrade

1. Replace the complete ribbon_medal folder. Do not uninstall it. If ribbon_access_bulk is installed, replace that folder with 18.0.1.1.0 at the same time.
2. With other workers stopped, use the same Odoo 18 Python environment and configuration as your running instance. Replace the sample database and config names. Omit the comma and ribbon_access_bulk when it is not installed.

       python odoo-bin -c odoo.conf -d TEST_DB -u ribbon_medal,ribbon_access_bulk --stop-after-init

3. Restart Odoo and hard-refresh the browser. For a new database, install the main module normally. Only existing databases run the migration.
4. In Ribbon Medal > Personnel > All Personal Acquisitions, check the Needs Review filter and separately look at Archived entries. On a personnel form, add an award and a mission, verify both tabs and the rack preview, then save and reopen. Check a quotation and a bulk order with a repeated award and a device. Verify an import twice on the test copy.
5. Switch the Access clients to the new VBA code after upgrading the server. The old model names and input field names are retired. See the Access package README.

## Migration details

One live table, rm_personal_acquisition, contains person_id, prb_id, acquisition_type, award_year, attachment_id, note, inclusion flags and active. The type is stored and derived from the PRB category. Award maps to award and missions maps to mission. Existing category mismatches follow the PRB. Rows lacking a supported category retain their original source until corrected. Incomplete historical rows are retained. New rows require a person and valid PRB. Repeated awards are kept.

The old table names gain a _before_84 suffix. The migration detaches their outgoing foreign keys so future edits do not cascade into the backups. Restrict access and apply your database backup retention policy. Do not run a manual second copy. Awards get old ID times two, missions get old ID times two plus one, preserving positive rm.acquisition ledger IDs. Odoo XML IDs and ir.attachment links are remapped. The automatic seniority and batch rules and custom rack model remain separate. The consolidated view still exposes award_id and sources personal and mission. The add_to_ribbon flag now controls the preview, ribbon pricing and bulk/production selection. Check any historical opt-outs.

Run these read-only checks immediately after the test upgrade, before adding records.

    SELECT (SELECT count(*) FROM rm_personal_awards_before_84)
         + (SELECT count(*) FROM rm_mission_posting_before_84) AS expected,
           (SELECT count(*) FROM rm_personal_acquisition) AS actual;

    SELECT acquisition_type, active, count(*) FROM rm_personal_acquisition
    GROUP BY acquisition_type, active;

    SELECT a.id, a.person_id, a.prb_id, a.legacy_type, a.acquisition_type
    FROM rm_personal_acquisition a
    LEFT JOIN rm_prb p ON p.id=a.prb_id
    LEFT JOIN rm_rules_category c ON c.id=p.rule_category_id
    WHERE a.person_id IS NULL OR COALESCE(c.name,'') NOT IN ('award','missions')
       OR a.legacy_type IS DISTINCT FROM a.acquisition_type;

If the counts differ or a key workflow fails, stop the rollout. Restore the complete backup, previous module versions and matching Access code together. Replacing the addon alone will not undo a completed schema upgrade.

## Validation scope

Standalone Python tests, PostgreSQL 16 migration and SQL ledger fixtures, JavaScript ledger checks, synthetic bulk-import planning, XML parsing and archive integrity were checked outside Odoo. The Odoo integration tests in tests/test_unified_acquisition.py require an Odoo 18 test instance. Actual Access execution, a live module upgrade, OWL form rendering and site-specific add-ons remain to be checked on the clone.
