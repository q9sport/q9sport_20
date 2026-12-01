from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    def session_info(self):
        result = super().session_info()
        if self.env.user._is_internal():
            result["sqx_modern_chatter"] = self.env.user._sqx_chatter_preferences()
        return result
