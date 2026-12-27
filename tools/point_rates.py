from odoo import _
from odoo.exceptions import AccessError

RATE_FIELDS = ('rm_ribbon_rate', 'rm_tunic_rate', 'rm_mini_rate', 'rm_tunic_deduction', 'rm_mini_deduction')


def eligible_values(values, ribbon, medal):
    """Preserve non-price fields and omit inapplicable rates, including import blanks."""
    return {
        key: value
        for key, value in values.items()
        if key not in RATE_FIELDS or (ribbon if key == RATE_FIELDS[0] else medal)
    }


def check_manager(env):
    if not env.su and not env.user.has_group('ribbon_medal.group_ribbon_medal_manager'):
        raise AccessError(_('Only a Ribbon Medal manager can set point rates.'))


def invalidate_estimates(env):
    env['res.partner'].invalidate_model(
        ['rack_total_price', 'tunic_medal_rack_price', 'meskit_medal_rack_price']
    )
    env['rm.bulk.order.rate'].invalidate_model(['rate', 'points', 'amount', 'deposit_amount'])
