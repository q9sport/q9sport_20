# -*- coding: utf-8 -*-

from odoo import models


class PosOrder(models.Model):
    _inherit = 'pos.order'

    def order_receipt_generate_data(self, basic_receipt=False):
        """Receipts printed or sent from the backend use the design of the point of sale too."""
        data = super().order_receipt_generate_data(basic_receipt)
        data['extra_data']['receipt_design'] = self.config_id._receipt_design_extra_data(
            self.config_id._receipt_design_values(), self.pos_reference)
        return data
