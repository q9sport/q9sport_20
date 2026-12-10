# -*- coding: utf-8 -*-

from odoo import api, models, Command


class ProductPricelist(models.Model):
    _inherit = 'product.pricelist'

    def _sync_to_pos_configs(self, configs=None):
        """Add compatible pricelists to POS configurations."""
        pricelists = self.sudo()
        PosConfig = self.env['pos.config'].sudo()

        if configs is None:
            configs = PosConfig.search([])
        else:
            configs = configs.sudo()

        for config in configs:
            compatible_pricelists = pricelists.filtered(
                lambda pricelist:
                    pricelist.currency_id == config.currency_id
                    and (
                        not pricelist.company_id
                        or pricelist.company_id == config.company_id
                    )
            )

            if not compatible_pricelists:
                continue

            existing_ids = config.available_pricelist_ids.ids
            missing_pricelists = compatible_pricelists.filtered(
                lambda pricelist: pricelist.id not in existing_ids
            )

            values = {}

            if missing_pricelists:
                values['available_pricelist_ids'] = [
                    Command.link(pricelist.id)
                    for pricelist in missing_pricelists
                ]

            if not config.use_pricelist:
                values['use_pricelist'] = True

            if values:
                config.write(values)

        return True

    @api.model_create_multi
    def create(self, vals_list):
        pricelists = super().create(vals_list)
        pricelists._sync_to_pos_configs()
        return pricelists

    def write(self, vals):
        result = super().write(vals)

        if {'currency_id', 'company_id'} & set(vals):
            self._sync_to_pos_configs()

        return result

    @api.model
    def _sync_all_pos_pricelists(self):
        """Synchronize existing pricelists after module installation."""
        pricelists = self.sudo().search([])
        pricelists._sync_to_pos_configs()
        return True
