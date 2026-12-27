"""Keep both originals on a retry. Never replace a previous archive."""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    for table in ('rm_personal_awards', 'rm_mission_posting'):
        backup = table + '_before_84'
        retry = table + '_retry_85'
        cr.execute("""SELECT to_regclass(%s) IS NOT NULL AS live,
                             to_regclass(%s) IS NOT NULL AS archived,
                             to_regclass(%s) IS NOT NULL AS retry""", (table, backup, retry))
        current, saved, second = cr.fetchone()
        _logger.info('Ribbon migration %s: live=%s before_84=%s retry_85=%s',
                     table, current, saved, second)
        if not current:
            if not saved and not second:
                _logger.warning('No source or archive found for %s. Verify historical counts against a backup.', table)
            continue
        if saved and second:
            raise RuntimeError('All three source names are occupied: %s, %s, %s. '
                               'Reconcile the copies on a clone before retrying.' % (table, backup, retry))
        dest = retry if saved else backup
        cr.execute('ALTER TABLE "%s" RENAME TO "%s"' % (table, dest))
        # Remove outgoing foreign keys only from the table just archived.
        cr.execute("SELECT conname FROM pg_constraint WHERE conrelid = %s::regclass AND contype = 'f'", (dest,))
        for (constraint,) in cr.fetchall():
            cr.execute('ALTER TABLE "%s" DROP CONSTRAINT "%s"' % (dest, constraint.replace('"', '""')))
