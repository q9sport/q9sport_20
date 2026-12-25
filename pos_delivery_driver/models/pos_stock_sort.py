# -*- coding: utf-8 -*-
from odoo import api, models


class PosSession(models.Model):
    _inherit = "pos.session"

    @api.model
    def q9_get_product_stock_quantities(self, session_id):
        """Return available stock grouped by product template for this POS source location.

        Available quantity = on-hand quantity - reserved quantity.
        The source location is taken from the POS picking type, including its
        internal child locations (for example, sublocations/bins).
        """
        session = self.browse(int(session_id or 0)).exists()
        if not session:
            return {}

        company = session.config_id.company_id
        if company not in self.env.companies:
            return {}

        source_location = session.config_id.picking_type_id.default_location_src_id
        if not source_location:
            return {}

        domain = [
            ("location_id", "child_of", source_location.id),
            ("location_id.usage", "=", "internal"),
            ("company_id", "=", company.id),
            ("quantity", "!=", 0),
        ]

        grouped = self.env["stock.quant"].sudo()._read_group(
            domain,
            ["product_id"],
            ["quantity:sum", "reserved_quantity:sum"],
        )

        product_ids = [row[0].id for row in grouped if row[0]]
        products = self.env["product.product"].sudo().browse(product_ids)
        template_by_product = {
            product.id: product.product_tmpl_id.id
            for product in products
            if product.product_tmpl_id
        }

        quantities = {}
        for product, quantity, reserved_quantity in grouped:
            if not product:
                continue
            template_id = template_by_product.get(product.id)
            if not template_id:
                continue
            available = (quantity or 0.0) - (reserved_quantity or 0.0)
            quantities[template_id] = quantities.get(template_id, 0.0) + available

        return quantities
