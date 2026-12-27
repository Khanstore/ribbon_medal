from odoo import api, fields, models, tools


class RmAcquisition(models.Model):
    """Read-only, consolidated ledger of every award a person has actually
    acquired, combining four sources:

    * Personal Awards (`rm.personal.acquisition`) - individually entered.
    * Missions (`rm.personal.acquisition`) - individually entered.
    * Seniority (derived): any `rm.prb` whose `rule_category_id` is
      'seniority', for the person's own force, where the PRB's required
      `service_age` is at or below the person's actual years of service
      (computed from `service_confirmation_date`).
    * Batch (derived): any `rm.prb` whose `rule_category_id` is 'batch',
      for the person's own force, whose `starting_date` is after the
      person's own `service_confirmation_date`.

    `award_id` always points at the `rm.prb` record - that is true for
    Personal Awards and Missions (which are entered directly against a
    `rm.prb`) and for the two derived legs (the `rm.prb` record that
    satisfied the rule *is* the award). Exclusions in
    `rm.excluded.awards`, however, are keyed on `rm.decoration`
    (`decoration_name`), not `rm.prb`, so a PRB row is treated as
    excluded when its `medal_id` or `ribbon_id` matches an active
    exclusion for that person - this covers all four sources uniformly.

    `attachment_id` carries the SPECIFIC device attached at that
    acquisition (e.g. a repeat-award numeral), sourced from the source
    row for Personal Awards and Missions. When that's blank - always the
    case for Seniority and Batch, which have no per-instance row to hold
    one, and optionally for Personal Awards/Missions left unset - it
    falls back to the award type's own default (`rm.prb.attachment_id`).

    This is backed by a PostgreSQL VIEW (`_auto = False`) rather than a
    real table, so it always reflects live data with no sync/duplication
    work needed, and is inherently read-only.
    """

    _name = 'rm.acquisition'
    _description = 'Consolidated Award Acquisition Ledger'
    _auto = False
    _depends = {
        'rm.personal.acquisition': [
            'person_id',
            'prb_id',
            'acquisition_type',
            'award_year',
            'note',
            'active',
            'attachment_id',
            'add_to_ribbon',
            'add_to_big_medal',
            'add_to_mini_medal',
        ],
        'res.partner': ['force_id', 'is_person', 'service_confirmation_date', 'retirement_date'],
        'rm.prb': [
            'force_id',
            'rule_category_id',
            'service_age',
            'starting_date',
            'active',
            'attachment_id',
            'medal_id',
            'ribbon_id',
        ],
        'rm.rules.category': ['name'],
        'rm.excluded.awards': ['person_id', 'active', 'decoration_name'],
    }
    _order = 'person_id asc, source asc, year desc'

    person_id = fields.Many2one(
        'res.partner', string='Person', readonly=True, domain=[('is_person', '=', True)]
    )
    award_id = fields.Many2one('rm.prb', string='Award', readonly=True)
    source = fields.Selection(
        [
            ('personal', 'Personal Award'),
            ('mission', 'Mission'),
            ('seniority', 'Seniority'),
            ('batch', 'Batch'),
        ],
        string='Source',
        readonly=True,
    )
    year = fields.Integer(string='Year', readonly=True)
    note = fields.Char(string='Note', readonly=True)
    attachment_id = fields.Many2one('rm.attachment', string='Attachment', readonly=True)
    add_to_ribbon = fields.Boolean(string='Tunic Ribbon', readonly=True)
    add_to_big_medal = fields.Boolean(string='Tunic Medal', readonly=True)
    add_to_mini_medal = fields.Boolean(string='Mini/Meskit Medal', readonly=True)

    # Pass-through display fields for the Ribbon Rack widget: it reads
    # everything from rm.acquisition rows (not rm.prb directly) so that
    # attachment_id above - this specific acquisition's device, falling
    # back to rm.prb's default only when unset - is what the rack shows.
    name = fields.Char(related='award_id.name', readonly=True)
    sequence = fields.Float(related='award_id.sequence', readonly=True)
    is_ribbon = fields.Boolean(related='award_id.rm_ribbon_enabled', readonly=True)
    is_medal = fields.Boolean(related='award_id.rm_medal_enabled', readonly=True)
    ribbon_image = fields.Binary(related='award_id.ribbon_image', readonly=True)
    medal_image = fields.Binary(related='award_id.medal_image', readonly=True)
    ribbon_list_price = fields.Float(compute='_compute_ribbon_price', string='Ribbon Price')
    medal_list_price = fields.Float(compute='_compute_tunic_price', string='Tunic Medal Price')
    meskit_list_price = fields.Float(compute='_compute_meskit_price', string='Messkit Medal Price')
    attachment_list_price = fields.Float(
        related='attachment_id.rm_device_rate', readonly=True, string='Attachment Price'
    )

    @api.depends_context('company')
    @api.depends('award_id.rm_mini_rate', 'award_id.rm_medal_enabled')
    def _compute_meskit_price(self):
        prices = {award.id: award._rack_component_price('meskit_medal') for award in self.award_id}
        for row in self:
            row.meskit_list_price = prices.get(row.award_id.id, 0.0)

    @api.depends_context('company')
    @api.depends('award_id.rm_tunic_rate', 'award_id.rm_medal_enabled')
    def _compute_tunic_price(self):
        prices = {award.id: award._rack_component_price('tunic_medal') for award in self.award_id}
        for row in self:
            row.medal_list_price = prices.get(row.award_id.id, 0.0)

    @api.depends_context('company')
    @api.depends('award_id.rm_ribbon_rate', 'award_id.rm_ribbon_enabled')
    def _compute_ribbon_price(self):
        prices = {award.id: award._rack_component_price('ribbon') for award in self.award_id}
        for row in self:
            row.ribbon_list_price = prices.get(row.award_id.id, 0.0)

    # Stable source keys replace the global WindowAgg barrier. Personnel filters
    # can now reach all UNION branches. Derived PRBs have one rule category, so
    # (person, PRB) is unique across both derived branches; manual IDs are positive.
    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(
            """
            CREATE OR REPLACE VIEW %(table)s AS (
                SELECT
                    src.ledger_id AS id,
                    src.person_id AS person_id,
                    src.award_id AS award_id,
                    src.source AS source,
                    src.year AS year,
                    src.note AS note,
                    -- Fall back to the award type's own default
                    -- attachment (rm_prb.attachment_id) whenever this
                    -- specific acquisition didn't record its own -
                    -- covers Personal Awards/Missions left blank, and
                    -- Seniority/Batch which never have a per-instance one.
                    COALESCE(src.attachment_id, award_prb.attachment_id) AS attachment_id,
                    src.add_to_ribbon AS add_to_ribbon,
                    src.add_to_big_medal AS add_to_big_medal,
                    src.add_to_mini_medal AS add_to_mini_medal
                FROM (

                    -- The migrated primary key already equals the historical ledger key.
                    SELECT
                        pa.id::bigint AS ledger_id,
                        pa.person_id AS person_id,
                        pa.prb_id AS award_id,
                        CASE pa.acquisition_type WHEN 'mission' THEN 'mission'
                             ELSE 'personal' END AS source,
                        pa.award_year AS year,
                        pa.note AS note,
                        pa.attachment_id AS attachment_id,
                        COALESCE(pa.add_to_ribbon, TRUE) AS add_to_ribbon,
                        COALESCE(pa.add_to_big_medal, TRUE) AS add_to_big_medal,
                        COALESCE(pa.add_to_mini_medal, TRUE) AS add_to_mini_medal
                    FROM rm_personal_acquisition pa
                    WHERE pa.person_id IS NOT NULL AND pa.prb_id IS NOT NULL
                      AND pa.acquisition_type IN ('award', 'mission') AND pa.active IS TRUE

                    UNION ALL

                    -- Seniority (derived): PRB's required service_age
                    -- reached by the person's actual years of service,
                    -- within their own force. No per-instance row exists
                    -- to hold add_to_big_medal/add_to_mini_medal, so
                    -- both default TRUE (include on every Medal Rack).
                    SELECT
                        -(rp.id::bigint * 2147483648 + prb.id::bigint) AS ledger_id,
                        rp.id AS person_id,
                        prb.id AS award_id,
                        'seniority' AS source,
                        NULL::integer AS year,
                        NULL::varchar AS note,
                        NULL::integer AS attachment_id,
                        TRUE AS add_to_ribbon,
                        TRUE AS add_to_big_medal,
                        TRUE AS add_to_mini_medal
                    FROM rm_prb prb
                    JOIN rm_rules_category rule
                        ON rule.id = prb.rule_category_id AND rule.name = 'seniority'
                    JOIN res_partner rp
                        ON rp.force_id = prb.force_id AND rp.is_person IS TRUE
                    WHERE prb.active IS TRUE
                      AND prb.service_age IS NOT NULL
                      AND rp.service_confirmation_date IS NOT NULL
                      AND EXTRACT(YEAR FROM age(LEAST(CURRENT_DATE, rp.retirement_date), rp.service_confirmation_date)) >= prb.service_age

                    UNION ALL

                    -- Batch (derived): person's service_confirmation_date
                    -- is before the PRB's starting_date, within their own
                    -- force. Same TRUE/TRUE default as Seniority above.
                    SELECT
                        -(rp.id::bigint * 2147483648 + prb.id::bigint) AS ledger_id,
                        rp.id AS person_id,
                        prb.id AS award_id,
                        'batch' AS source,
                        NULL::integer AS year,
                        NULL::varchar AS note,
                        NULL::integer AS attachment_id,
                        TRUE AS add_to_ribbon,
                        TRUE AS add_to_big_medal,
                        TRUE AS add_to_mini_medal
                    FROM rm_prb prb
                    JOIN rm_rules_category rule
                        ON rule.id = prb.rule_category_id AND rule.name = 'batch'
                    JOIN res_partner rp
                        ON rp.force_id = prb.force_id AND rp.is_person IS TRUE
                    WHERE prb.active IS TRUE
                      AND prb.starting_date IS NOT NULL
                      AND rp.service_confirmation_date IS NOT NULL
                      AND rp.service_confirmation_date < prb.starting_date
                      AND (rp.retirement_date IS NULL OR prb.starting_date <= rp.retirement_date)

                ) src
                JOIN rm_prb award_prb
                    ON award_prb.id = src.award_id
                -- Deduct anything excluded for that person/decoration pair,
                -- across ALL four sources at once. Exclusions are keyed on
                -- rm.decoration, so match through the PRB's medal/ribbon.
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM rm_excluded_awards ex
                    JOIN rm_prb ex_prb
                        ON ex_prb.id = src.award_id
                       AND (ex_prb.medal_id = ex.decoration_name
                            OR ex_prb.ribbon_id = ex.decoration_name)
                    WHERE ex.person_id = src.person_id
                      AND ex.active IS TRUE
                )
            )
        """
            % {'table': self._table}
        )
