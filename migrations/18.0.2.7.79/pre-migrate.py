"""Keep the 18.0.2.7.78 batch IDs and protect existing personnel links."""

# Previous description, previous reference date and supplied date.
_BATCHES = {
    1: ('1st BCS — Joining date unverified', None, None),
    2: ('2nd BCS — Joining date unverified', None, None),
    3: ('3rd BCS — Joining date unverified', None, None),
    4: ('4th BCS — Joining date unverified', None, None),
    5: ('5th BCS — Police officer', '1986-01-21', None),
    6: ('6th BCS — Joining date unverified', None, None),
    7: ('7th BCS — Police officer', '1988-02-15', '1988-02-15'),
    8: ('8th BCS — Police officer', '1989-12-20', '1989-12-20'),
    9: ('9th BCS — Administration officer and Customs roster', '1991-01-26', None),
    10: ('10th BCS — Administration officer', '1991-12-11', None),
    11: ('11th BCS — Trade officer, Customs dates differ', '1993-04-01', None),
    12: ('12th BCS — Police officer', '1991-01-20', '1991-01-20'),
    13: ('13th BCS — Customs roster, recurring date', '1994-04-25', None),
    14: ('14th BCS — Education officer', '1993-11-14', None),
    15: ('15th BCS — Customs roster, recurring date', '1995-11-15', '1995-11-11'),
    16: ('16th BCS — Education officer', '1996-08-11', None),
    17: ('17th BCS — Police officer', '1998-02-22', '1998-02-22'),
    18: ('18th BCS — Police officer', '1999-01-25', '1999-01-25'),
    19: ('19th BCS — Joining date unverified', None, None),
    20: ('20th BCS — Police officer, other cadres differ', '2001-05-31', '2001-05-31'),
    21: ('21st BCS — Administration cohort', '2003-05-31', '2003-05-13'),
    22: ('22nd BCS — Customs roster, recurring date', '2003-12-10', '2003-12-10'),
    24: ('24th BCS — Customs roster, recurring date', '2005-07-02', '2005-07-02'),
    25: ('25th BCS — Customs roster, recurring date', '2006-08-21', '2006-08-21'),
    27: ('27th BCS — Joining deadline', '2008-11-30', '2008-11-20'),
    28: ('28th BCS — Customs roster, recurring date', '2010-12-01', '2010-12-01'),
    29: ('29th BCS — Customs roster, recurring date', '2011-08-01', '2011-08-01'),
    30: ('30th BCS — Customs roster, recurring date', '2012-06-03', '2012-06-03'),
    31: ('31st BCS — Batch anniversary', '2013-01-15', '2013-01-15'),
    32: ('32nd BCS — Health cohort', '2013-10-30', None),
    33: ('33rd BCS — Education cohort', '2014-08-07', '2014-08-07'),
    34: ('34th BCS — Livestock officer', '2016-06-02', '2016-06-01'),
    35: ('35th BCS — Joining instruction', '2017-05-02', '2017-05-02'),
    36: ('36th BCS — Joining report', '2018-09-03', '2018-09-03'),
    37: ('37th BCS — Joining deadline', '2019-04-07', '2019-04-07'),
    38: ('38th BCS — Joining instruction', '2021-02-14', '2021-02-14'),
    40: ('40th BCS — Customs roster, recurring date', '2022-12-04', '2022-12-04'),
    41: ('41st BCS — Tax cohort', '2024-04-28', '2024-04-28'),
    42: ('42nd BCS — Health service record', '2022-02-28', None),
    43: ('43rd BCS — Joining instruction', '2025-01-15', '2025-01-15'),
    44: ('44th BCS — Joining deadline', '2026-02-09', '2026-05-08'),
}


def migrate(cr, version):
    if not version:
        return
    for n in range(1, 52):
        old = f"bcs_batch_{n:02d}"
        new = f"record_bcs_{n}"
        cr.execute("""
            SELECT name, res_id FROM ir_model_data
            WHERE module = 'ribbon_medal' AND model = 'rm.bcs.batch'
            AND name IN (%s, %s)
        """, (old, new))
        ids = dict(cr.fetchall())
        if old not in ids:
            continue
        # Protect omitted batches from cleanup when retiring the CSV.
        cr.execute("""
            UPDATE ir_model_data SET noupdate = TRUE
            WHERE module = 'ribbon_medal' AND name = %s
        """, (old,))
        if n not in _BATCHES or new in ids:
            continue
        cr.execute("""
            UPDATE ir_model_data SET name = %s
            WHERE module = 'ribbon_medal' AND name = %s
        """, (new, old))
        prior_desc, prior_date, supplied = _BATCHES[n]
        suffix = "th" if 11 <= n <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        cr.execute("""
            UPDATE rm_bcs_batch
            SET name = COALESCE(NULLIF(name, ''), %s),
                description = CASE WHEN description = %s OR COALESCE(description, '') = ''
                                   THEN %s ELSE description END
            WHERE id = %s
        """, (f"{n}{suffix}", prior_desc, str(n), ids[old]))
        if supplied:
            cr.execute("""
                UPDATE rm_bcs_batch SET joining_date = %s
                WHERE id = %s AND (joining_date IS NULL OR joining_date = %s)
            """, (supplied, ids[old], prior_date))
