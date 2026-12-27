from odoo import http
from odoo.http import request


class RackStatus(http.Controller):
    @http.route('/my/rack-orders', type='http', auth='user', website=True, methods=['GET'], sitemap=False)
    def my_racks(self, **kwargs):
        env = request.env
        orders = env['sale.order'].search(
            [
                ('partner_id', '=', env.user.partner_id.id),
                ('company_id', '=', env.company.id),
                ('state', '=', 'sale'),
                ('rm_control_stage', '!=', False),
            ],
            order='date_order desc,id desc',
            limit=50,
        )
        response = request.render(
            'ribbon_medal.portal_rack_status', {'rack_orders': orders, 'page_name': 'rack_orders'}
        )
        response.headers['Cache-Control'] = 'private, no-store'
        return response
