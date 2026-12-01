from odoo import api, fields, models

CHATTER_POSITIONS = [
    ("auto", "Automatic"),
    ("side", "On the side"),
    ("bottom", "Below the form"),
]
MIN_CHATTER_WIDTH = 300
MAX_CHATTER_WIDTH = 2000


class ResUsers(models.Model):
    _inherit = "res.users"

    sqx_chatter_position = fields.Selection(
        CHATTER_POSITIONS, "Chatter position", default="auto", required=True,
        help="Automatic puts the chatter on the side of wide screens and below the form otherwise.",
        user_writeable=True,
    )
    sqx_chatter_width = fields.Integer(
        "Chatter width", help="Width in pixels of the chatter on the side, 0 for the default.",
        user_writeable=True,
    )
    sqx_chatter_collapsed = fields.Boolean("Chatter collapsed", user_writeable=True)
    sqx_chatter_collapse_per_record = fields.Boolean(
        "Collapse the chatter per record",
        help="Collapsing the chatter of a record keeps the chatter of the other records open.",
        user_writeable=True,
    )
    sqx_chatter_hide_logs = fields.Boolean(
        "Hide system logs", help="Field changes and automatic notifications are hidden from the chatter.",
        user_writeable=True,
    )
    sqx_chatter_oldest_first = fields.Boolean("Oldest messages first", user_writeable=True)
    sqx_chatter_flat = fields.Boolean(
        "Flat chatter", help="Replies are shown in date order instead of below the message they answer.",
        user_writeable=True,
    )

    @api.model
    def _sqx_clean_chatter_preferences(self, values):
        """Keeps the known chatter preferences, with valid values only."""
        if not isinstance(values, dict):
            return {}
        cleaned = {}
        position = values.get("sqx_chatter_position")
        if position in dict(CHATTER_POSITIONS):
            cleaned["sqx_chatter_position"] = position
        if "sqx_chatter_width" in values:
            try:
                width = int(values["sqx_chatter_width"] or 0)
            except (TypeError, ValueError):
                width = None
            if width is not None:
                cleaned["sqx_chatter_width"] = width and min(max(width, MIN_CHATTER_WIDTH), MAX_CHATTER_WIDTH)
        for key in (
            "sqx_chatter_collapsed", "sqx_chatter_collapse_per_record", "sqx_chatter_hide_logs",
            "sqx_chatter_oldest_first", "sqx_chatter_flat",
        ):
            if key in values:
                cleaned[key] = bool(values[key])
        return cleaned

    def _sqx_chatter_preferences(self):
        self.ensure_one()
        hidden_models = self.env["ir.config_parameter"].sudo().get_str("sqx_modern_chatter.hidden_models")
        return {
            "position": self.sqx_chatter_position,
            "width": self.sqx_chatter_width,
            "collapsed": self.sqx_chatter_collapsed,
            "collapse_per_record": self.sqx_chatter_collapse_per_record,
            "hide_logs": self.sqx_chatter_hide_logs,
            "oldest_first": self.sqx_chatter_oldest_first,
            "threaded": not self.sqx_chatter_flat,
            "hidden_models": [model for model in hidden_models.split(",") if model],
        }
