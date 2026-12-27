from base64 import b64decode, b64encode

from odoo import fields, models
from odoo.exceptions import UserError
from PIL import Image

from ..tools.catalog_images import _logger
from ..tools.image_library import digest, prepare_artwork


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    rm_image_stamp = fields.Char(copy=False, readonly=True, groups='base.group_system')

    def _rm_load_artwork(self, relative):
        self.ensure_one()
        template = self.sudo().with_context(bin_size=False, bin_size_image_1920=False)
        try:
            status, source, raw = prepare_artwork(
                relative, template.image_1920, template.rm_image_stamp
            )
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
            _logger.warning('Skipping ribbon_medal image %s (%s)', relative, error)
            return 'invalid'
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
