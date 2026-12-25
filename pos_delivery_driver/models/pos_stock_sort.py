# -*- coding: utf-8 -*-
from odoo import api, models


class PosSession(models.Model):
    _inherit = "pos.session"

    @api.model
    def q9_get_product_stock_quantities(self, session_id):
        """
        Return Quantity On Hand grouped by product.product ID.

        Stock location:
        POS picking type source location and all its
        internal child locations.

        Quantity:
        stock.quant.quantity (on hand).
        Reserved quantity is NOT subtracted.
        """

        session = self.browse(
            int(session_id or 0)
        ).exists()

        if not session:
            return {}

        company = session.config_id.company_id

        if company not in self.env.companies:
            return {}

        picking_type = session.config_id.picking_type_id

        if not picking_type:
            return {}

        source_location = picking_type.default_location_src_id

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

        quantities = {}

        for product, quantity in grouped:
            if not product:
                continue

            quantities[product.id] = quantity or 0.0

        return quantities
