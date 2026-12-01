from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    sqx_chatter_pin_limit = fields.Integer(
        "Pinned messages per record",
        config_parameter="sqx_modern_chatter.pin_limit",
        default=5,
    )
    sqx_chatter_hidden_model_ids = fields.Many2many(
        "ir.model",
        string="Models without chatter",
        compute="_compute_sqx_chatter_hidden_model_ids",
        inverse="_inverse_sqx_chatter_hidden_model_ids",
        domain=[("is_mail_thread", "=", True)],
    )

    @api.depends("company_id")
    def _compute_sqx_chatter_hidden_model_ids(self):
        names = self.env["ir.config_parameter"].sudo().get_str("sqx_modern_chatter.hidden_models")
        hidden = self.env["ir.model"].search([("model", "in", [name for name in names.split(",") if name])])
        for settings in self:
            settings.sqx_chatter_hidden_model_ids = hidden

    def _inverse_sqx_chatter_hidden_model_ids(self):
        for settings in self:
            self.env["ir.config_parameter"].sudo().set_str(
                "sqx_modern_chatter.hidden_models",
                ",".join(sorted(settings.sqx_chatter_hidden_model_ids.mapped("model"))),
            )
