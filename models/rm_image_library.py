import logging
from base64 import b64decode, b64encode
from collections import Counter

from PIL import Image

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from .image_library import decision, digest, read_png, source_path

_logger = logging.getLogger(__name__)


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    rm_image_stamp = fields.Char(copy=False, readonly=True, groups='base.group_system')

    def _rm_load_artwork(self, relative):
        self.ensure_one()
        template = self.sudo().with_context(bin_size=False, bin_size_image_1920=False)
        try:
            raw = read_png(relative)
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
            _logger.warning('Skipping ribbon_medal image %s (%s)', relative, error)
            return 'invalid'
        source = digest(raw)
        status = decision(template.image_1920, template.rm_image_stamp, source)
        if status != 'load':
            return status
        # Odoo may resize an upload. Compare against the stored bytes on the next run.
        try:
            with self.env.cr.savepoint():
                template.image_1920 = b64encode(raw)
                template.rm_image_stamp = source + ':' + digest(b64decode(template.image_1920))
        except UserError as error:
            _logger.warning('Cannot apply ribbon_medal image %s (%s)', relative, error)
            return 'invalid'
        return 'loaded'


class Decoration(models.Model):
    _inherit = 'rm.decoration'

    @api.model
    def action_reload_catalog_images(self):
        if not self.env.su and not self.env.user.has_group('ribbon_medal.group_ribbon_medal_manager'):
            raise AccessError(_('Only Ribbon Medal managers can reload artwork.'))
        stats = Counter()
        refs = self.env['ir.model.data'].sudo().search([
            ('module', '=', 'ribbon_medal'),
            ('model', 'in', ['rm.decoration', 'rm.attachment', 'product.template'])])
        names = {(ref.model, ref.res_id): ref.name for ref in refs}
        targets = {}
        for model, slots in [('rm.decoration', ('ribbon_product_tmpl_id', 'medal_product_tmpl_id')),
                             ('rm.attachment', ('device_product_tmpl_id',))]:
            for row in self.env[model].search([]):
                key = names.get((model, row.id), '')
                for slot in slots:
                    if model == 'rm.decoration':
                        enabled = row.is_medal if slot == 'medal_product_tmpl_id' else row.is_ribbon
                        if not enabled:
                            continue
                    template = row[slot]
                    if template and template.active:
                        targets[template.id] = source_path(slot, key)
        for (model, rid), key in names.items():
            if model == 'product.template' and key.startswith('product_'):
                targets.setdefault(rid, 'accessories/' + key[len('product_'):] + '.png')
        for template in self.env['product.template'].browse(list(targets)).exists():
            stats[template._rm_load_artwork(targets[template.id])] += 1
        message = _('Updated %(loaded)s, unchanged %(unchanged)s, custom images kept %(protected)s, missing or invalid files %(invalid)s.',
                    loaded=stats['loaded'], unchanged=stats['unchanged'],
                    protected=stats['protected'], invalid=stats['invalid'])
        _logger.info('Ribbon Medal artwork. %s', message)
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'title': _('Image Library'), 'message': message,
                           'type': 'warning' if stats['invalid'] else 'success', 'sticky': True}}
