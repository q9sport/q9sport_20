# -*- coding: utf-8 -*-
from odoo import api, models


class PosSession(models.Model):
    _inherit = "pos.session"

    @api.model
    def q9_get_product_stock_quantities(self, session_id):
        """Return physical on-hand stock per product.product variant for this POS source."""
        session = self.browse(int(session_id or 0)).exists()
        if not session:
            return {}
        company = session.config_id.company_id
        if company not in self.env.companies:
            return {}
        picking_type = session.config_id.picking_type_id
        source_location = picking_type.default_location_src_id if picking_type else False
        if not source_location:
            return {}

        domain = [
            ("location_id", "child_of", source_location.id),
            ("location_id.usage", "=", "internal"),
            ("company_id", "=", company.id),
            ("product_id", "!=", False),
        ]
        grouped = self.env["stock.quant"].sudo()._read_group(
            domain,
            ["product_id"],
            ["quantity:sum"],
        )
        # Return physical quantity, not free quantity. The frontend subtracts
        # the current order quantity live, allowing the displayed QOH to go negative.
        return {
            product.id: (quantity or 0.0)
            for product, quantity in grouped
            if product
        }
