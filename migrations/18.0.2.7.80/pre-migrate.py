"""Rename the rule before loading the new category and PRB CSVs."""


def migrate(cr, version):
    if not version:
        return
    cr.execute("""
        SELECT name, res_id FROM ir_model_data
         WHERE module = 'ribbon_medal' AND model = 'rm.rules.category'
           AND name IN ('rule_category_special', 'rule_category_award', 'rule_special')
    """)
    refs = dict(cr.fetchall())
    target = 'rule_category_award'
    if target not in refs:
        # Prefer the CSV record. Earlier XML-only installations used rule_special.
        for source in ('rule_category_special', 'rule_special'):
            if source in refs:
                cr.execute("""
                    UPDATE ir_model_data SET name = %s
                     WHERE module = 'ribbon_medal' AND name = %s
                """, (target, source))
                break
    elif 'rule_category_special' in refs:
        # Preserve a separately imported record and its existing relations.
        cr.execute("""
            UPDATE ir_model_data SET noupdate = TRUE
             WHERE module = 'ribbon_medal' AND name = 'rule_category_special'
        """)
    cr.execute("UPDATE rm_rules_category SET name = 'award' WHERE name = 'special'")
