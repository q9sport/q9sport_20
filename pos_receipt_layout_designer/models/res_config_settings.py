# -*- coding: utf-8 -*-

from odoo import api, fields, models

from .pos_config import DESIGN_FIELDS


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    pos_receipt_design_layout = fields.Selection(related='pos_config_id.receipt_design_layout', readonly=False)
    pos_receipt_design_show_logo = fields.Boolean(related='pos_config_id.receipt_design_show_logo', readonly=False)
    pos_receipt_design_logo_size = fields.Selection(related='pos_config_id.receipt_design_logo_size', readonly=False)
    pos_receipt_design_font_size = fields.Selection(related='pos_config_id.receipt_design_font_size', readonly=False)
    pos_receipt_design_product_code = fields.Boolean(related='pos_config_id.receipt_design_product_code', readonly=False)
    pos_receipt_design_show_discount = fields.Boolean(related='pos_config_id.receipt_design_show_discount', readonly=False)
    pos_receipt_design_show_customer = fields.Boolean(related='pos_config_id.receipt_design_show_customer', readonly=False)
    pos_receipt_design_show_cashier = fields.Boolean(related='pos_config_id.receipt_design_show_cashier', readonly=False)
    pos_receipt_design_qr_mode = fields.Selection(related='pos_config_id.receipt_design_qr_mode', readonly=False)
    pos_receipt_design_qr_url = fields.Char(related='pos_config_id.receipt_design_qr_url', readonly=False)
    pos_receipt_design_qr_caption = fields.Char(related='pos_config_id.receipt_design_qr_caption', readonly=False)
    pos_receipt_design_preview = fields.Html(
        string='Receipt Preview', compute='_compute_pos_receipt_design_preview', sanitize=False)

    @api.depends(*['pos_' + field for field in DESIGN_FIELDS.values()],
                 'pos_receipt_header', 'pos_receipt_footer', 'pos_use_header_or_footer', 'pos_config_id')
    def _compute_pos_receipt_design_preview(self):
        for settings in self:
            if not settings.pos_config_id:
                settings.pos_receipt_design_preview = False
                continue
            design = {key: settings['pos_' + field] for key, field in DESIGN_FIELDS.items()}
            settings.pos_receipt_design_preview = settings.pos_config_id._receipt_design_preview_html(
                design,
                header=settings.pos_use_header_or_footer and settings.pos_receipt_header,
                footer=settings.pos_use_header_or_footer and settings.pos_receipt_footer,
            )
