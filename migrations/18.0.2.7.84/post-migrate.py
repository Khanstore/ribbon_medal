"""Resume the two independent copies using the original ledger keys."""
import logging

_logger = logging.getLogger(__name__)

_SOURCES = (
    ('rm.personal.awards', 'award_id', 0, 'award'),
    ('rm.mission.posting', 'mission_id', 1, 'mission'),
)


def _sources(cr, old, column, offset, kind):
    tables = []
    for suffix in ('_before_84', '_retry_85'):
        table = old.replace('.', '_') + suffix
        cr.execute('SELECT to_regclass(%s) IS NOT NULL', (table,))
        if not cr.fetchone()[0]:
            continue
        cr.execute(f'SELECT count(*), min(id), max(id) FROM {table}')
        count, low, high = cr.fetchone()
        if not count:
            continue
        if low < 1 or high > 1073741823:
            raise RuntimeError('Legacy IDs outside the safe ledger range in ' + table)
        tables.append(table)
    if not tables:
        return None
    cols = f"""id, person_id, {column} AS prb_id, award_year, attachment_id, note,
               active, add_to_ribbon, add_to_big_medal, add_to_mini_medal,
               create_uid, create_date, write_uid, write_date"""
    # Only fixed identifiers from _SOURCES are interpolated.
    raw = ' UNION ALL '.join(f'SELECT {cols} FROM {t}' for t in tables)
    if len(tables) == 2:
        cr.execute(f"""SELECT min(id) FROM (
            SELECT id FROM ({raw}) s GROUP BY id
            HAVING count(DISTINCT (person_id, prb_id, award_year, attachment_id, note,
                                   active, add_to_ribbon, add_to_big_medal, add_to_mini_medal)) > 1
        ) conflicts""")
        conflict = cr.fetchone()[0]
        if conflict is not None:
            raise RuntimeError(f'Conflicting {old} ID {conflict} in {tables[0]} and {tables[1]}. '
                               'Both copies retained. Compare this row before proceeding.')
        # On identical business rows keep the first snapshot's audit fields.
        raw = (f'SELECT {cols} FROM {tables[0]} UNION ALL SELECT {cols} FROM {tables[1]} b '
               f'WHERE NOT EXISTS (SELECT 1 FROM {tables[0]} a WHERE a.id=b.id)')
    cr.execute(f"""SELECT min(s.id) FROM ({raw}) s
                   JOIN rm_personal_acquisition t ON t.id = s.id * 2 + {offset}
                   WHERE t.legacy_type IS DISTINCT FROM %s OR
                    (t.person_id,t.prb_id,t.award_year,t.attachment_id,t.note,t.active,
                     t.add_to_ribbon,t.add_to_big_medal,t.add_to_mini_medal)
                    IS DISTINCT FROM
                    (s.person_id,s.prb_id,s.award_year,s.attachment_id,s.note,s.active,
                     s.add_to_ribbon,s.add_to_big_medal,s.add_to_mini_medal)""", (kind,))
    conflict = cr.fetchone()[0]
    if conflict is not None:
        raise RuntimeError(f'{old} ID {conflict} conflicts with unified ID {conflict * 2 + offset}. '
                           'No existing row was overwritten. Review both records.')
    return raw


def migrate(cr, version):
    if not version:
        return
    # Validate all sources before writing either type.
    plans = [(old, offset, kind, _sources(cr, old, column, offset, kind))
             for old, column, offset, kind in _SOURCES]
    for old, offset, kind, raw in plans:
        if not raw:
            _logger.warning('No historical rows available for %s. Existing unified records kept.', old)
            continue
        cr.execute(f"""
            INSERT INTO rm_personal_acquisition
              (id, person_id, prb_id, acquisition_type, legacy_type, award_year, attachment_id,
               note, active, add_to_ribbon, add_to_big_medal, add_to_mini_medal,
               create_uid, create_date, write_uid, write_date)
            SELECT a.id * 2 + {offset}, a.person_id, a.prb_id,
                   CASE c.name WHEN 'award' THEN 'award' WHEN 'missions' THEN 'mission'
                       ELSE %s END, %s, a.award_year, a.attachment_id,
                   a.note, a.active, a.add_to_ribbon, a.add_to_big_medal, a.add_to_mini_medal,
                   a.create_uid, a.create_date, a.write_uid, a.write_date
              FROM ({raw}) a
              LEFT JOIN rm_prb p ON p.id = a.prb_id
              LEFT JOIN rm_rules_category c ON c.id = p.rule_category_id
             WHERE NOT EXISTS (SELECT 1 FROM rm_personal_acquisition t WHERE t.id=a.id*2+{offset})
        """, (kind, kind))
        inserted = cr.rowcount
        cr.execute(f"""SELECT count(*) AS expected, count(t.id) AS actual FROM ({raw}) a
                       LEFT JOIN rm_personal_acquisition t ON t.id=a.id*2+{offset} AND t.legacy_type=%s""", (kind,))
        expected, actual = cr.fetchone()
        if actual != expected:
            raise RuntimeError(f'{old}: expected {expected} mapped records, found {actual}.')
        for table, field in [('ir_model_data', 'model'), ('ir_attachment', 'res_model')]:
            cr.execute(f"""
                UPDATE {table} t SET {field} = 'rm.personal.acquisition', res_id = a.id * 2 + {offset}
                  FROM ({raw}) a WHERE t.{field} = %s AND t.res_id = a.id
            """, (old,))
        _logger.info('%s: %s inserted, %s verified in total', old, inserted, actual)
    cr.execute("""SELECT setval(pg_get_serial_sequence('rm_personal_acquisition','id'),
                        MAX(id), true) FROM rm_personal_acquisition
                  HAVING MAX(id) > COALESCE(pg_sequence_last_value(
                      pg_get_serial_sequence('rm_personal_acquisition','id')::regclass), 0)""")
    cr.execute("""SELECT count(*) FROM rm_personal_acquisition a
                 LEFT JOIN rm_prb p ON a.prb_id=p.id
                 LEFT JOIN rm_rules_category c ON p.rule_category_id=c.id
                 WHERE a.person_id IS NULL OR COALESCE(c.name,'') NOT IN ('missions','award')""")
    review = cr.fetchone()[0]
    if review:
        _logger.warning('%s migrated personal acquisitions need review. Use the Needs Review filter.', review)
