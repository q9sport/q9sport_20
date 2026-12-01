from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    pos_screensaver_image = fields.Binary(
        related='pos_config_id.screensaver_image',
        readonly=False,
    )
