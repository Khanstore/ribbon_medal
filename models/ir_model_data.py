"""Preserve referenced PRBs when a module stops declaring an external ID."""

import logging

from odoo import api, models
from odoo.tools import SQL

_logger = logging.getLogger(__name__)


def _reference(cr, prb_id):
    # Inspect actual FKs, including custom addons and archived business rows.
    # Avoid relying on previously hard-coded table lists or the importing user's
    # record rules. This runs only for obsolete PRB cleanup candidates.
    cr.execute("""
        SELECT DISTINCT n.nspname AS schema_name, t.relname AS table_name,
                        a.attname AS field_name
          FROM pg_constraint c
          JOIN pg_class t ON t.oid = c.conrelid
          JOIN pg_namespace n ON n.oid = t.relnamespace
          JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
          JOIN pg_attribute target ON target.attrelid = c.confrelid
                                  AND target.attnum = c.confkey[1]
         WHERE c.contype = 'f' AND c.confrelid = 'rm_prb'::regclass
           AND cardinality(c.conkey) = 1 AND target.attname = 'id'
         ORDER BY 1, 2, 3
    """)
    for schema, table, column in cr.fetchall():
        cr.execute(
            SQL(
                "SELECT EXISTS (SELECT 1 FROM %s.%s WHERE %s = %s)",
                SQL.identifier(schema),
                SQL.identifier(table),
                SQL.identifier(column),
                prb_id,
            )
        )
        if cr.fetchone()[0]:
            return f'{schema}.{table}.{column}'
    return None


class IrModelData(models.Model):
    _inherit = 'ir.model.data'

    @api.model
    def _process_end_unlink_record(self, record):
        # Odoo calls this for a single obsolete record after data loading.
        # Delegate normal cleanup and leave manual unlink/uninstall untouched.
        if record._name == 'rm.prb' and len(record) == 1:
            reference = _reference(self.env.cr, record.id)
            if reference:
                _logger.warning(
                    'Keeping PRB %s during module cleanup: referenced by %s', record.id, reference
                )
                return
        return super()._process_end_unlink_record(record)
