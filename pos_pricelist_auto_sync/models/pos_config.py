# -*- coding: utf-8 -*-

from odoo import api, models


class PosConfig(models.Model):
    _inherit = 'pos.config'

    @api.model_create_multi
    def create(self, vals_list):
        configs = super().create(vals_list)

        pricelists = self.env['product.pricelist'].sudo().search([])
        pricelists._sync_to_pos_configs(configs=configs)

        return configs

    def write(self, vals):
        result = super().write(vals)

        if {'company_id', 'currency_id'} & set(vals):
            pricelists = self.env['product.pricelist'].sudo().search([])
            pricelists._sync_to_pos_configs(configs=self)

        return result
