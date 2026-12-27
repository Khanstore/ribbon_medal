import secrets
from datetime import timedelta
from uuid import uuid4

from odoo import fields, http
from odoo.http import request

from ..tools.website_order_values import validate_order


class RibbonMedalWebsite(http.Controller):
    def _page_values(self, values=None, error=None):
        token = request.session.get('rm_order_token')
        if not token:
            token = uuid4().hex
            request.session['rm_order_token'] = token
        return {'form': values or {}, 'form_error': error, 'order_token': token}

    @http.route('/ribbon-medals', type='http', auth='public', website=True, sitemap=True, methods=['GET'])
    def showcase(self, **kwargs):
        return request.render('ribbon_medal.website_showcase', self._page_values())

    @http.route('/ribbon-medals/order', type='http', auth='public', website=True, methods=['POST'], csrf=True)
    def submit_order(self, **post):
        expected = request.session.get('rm_order_token', '')
        supplied = str(post.get('order_token', ''))
        if not expected or not secrets.compare_digest(expected.encode(), supplied.encode()):
            return request.render(
                'ribbon_medal.website_showcase',
                self._page_values(post, 'This form has expired. Review your details and submit it again.'),
            )
        orders = request.env['rm.website.order'].sudo()
        # A transaction lock serializes repeated submissions from the same form.
        request.env.cr.execute('SELECT pg_advisory_xact_lock(%s)', [int(expected[:15], 16)])
        existing = orders.search(
            [('submission_token', '=', expected), ('website_id', '=', request.website.id)], limit=1
        )
        if existing:
            request.session['rm_order_receipt'] = existing.reference
            return request.redirect('/ribbon-medals/received')
        try:
            if post.get('company_website'):
                raise ValueError('Please submit the order form manually.')
            values = validate_order(post)
            recent = request.session.get('rm_last_order')
            if recent and fields.Datetime.to_datetime(recent) > fields.Datetime.now() - timedelta(seconds=30):
                raise ValueError(
                    'Your last request was received. Please wait a moment before submitting another.'
                )
        except ValueError as error:
            return request.render('ribbon_medal.website_showcase', self._page_values(post, str(error)))
        values.update(
            {
                'reference': 'WEB-' + expected[:12].upper(),
                'submission_token': expected,
                'website_id': request.website.id,
                'company_id': request.website.company_id.id,
            }
        )
        order = orders.with_company(request.website.company_id).create(values)
        request.session['rm_order_receipt'] = order.reference
        request.session['rm_last_order'] = fields.Datetime.to_string(fields.Datetime.now())
        return request.redirect('/ribbon-medals/received')

    @http.route(
        '/ribbon-medals/received', type='http', auth='public', website=True, methods=['GET'], sitemap=False
    )
    def received(self, **kwargs):
        reference = request.session.get('rm_order_receipt')
        if not reference:
            return request.redirect('/ribbon-medals')
        request.session['rm_order_token'] = uuid4().hex
        return request.render('ribbon_medal.website_order_received', {'reference': reference})
