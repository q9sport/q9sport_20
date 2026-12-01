from odoo import api, fields, models


class PosConfig(models.Model):
    _inherit = 'pos.config'

    screensaver_image = fields.Binary(
        string='Screensaver Image',
        help='Image to display when the POS is idle. If not set, the default logo is shown.',
    )
    has_screensaver_image = fields.Boolean(
        string='Has Screensaver Image',
        compute='_compute_has_screensaver_image',
        store=True,
    )

    @api.depends('screensaver_image')
    def _compute_has_screensaver_image(self):
        for config in self:
            config.has_screensaver_image = bool(config.screensaver_image)

    def _load_pos_data_read(self, records, config):
        # pos.config loads every field into the POS; the image itself is
        # served by /web/image (see saver_screen_patch.js), so only the
        # has_screensaver_image flag travels with the session data.
        result = super()._load_pos_data_read(records, config)
        for record in result or []:
            record.pop('screensaver_image', None)
        return result
