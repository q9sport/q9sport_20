from odoo import models
from odoo.exceptions import UserError


class MailThread(models.AbstractModel):
    _inherit = "mail.thread"

    def message_post(self, *, parent_id=False, **kwargs):
        message = super().message_post(parent_id=parent_id, **kwargs)
        # Set by the Reply action of the chatter, see thread_model_patch.js.
        if parent_id and self.env.context.get("sqx_chatter_reply"):
            replied = self.env["mail.message"].sudo().browse(parent_id).exists()
            if (replied.model, replied.res_id) == (self._name, self.id):
                # sudo: the author of a message cannot write it, the link is display only.
                message.sudo().sqx_reply_to_id = replied
        return message

    def set_message_pin(self, message_id, pinned):
        # Pins of a record are shown to the whole team: a few, not a second chatter.
        if pinned and self._name != "discuss.channel":
            limit = self.env["mail.message"]._sqx_pin_limit()
            pinned_count = self.env["mail.message"].search_count([
                ("model", "=", self._name),
                ("res_id", "=", self.id),
                ("pinned_at", "!=", False),
                ("id", "!=", message_id),
            ])
            if pinned_count >= limit:
                raise UserError(self.env._(
                    "A record can have up to %(limit)s pinned messages. Unpin one first.",
                    limit=limit,
                ))
        return super().set_message_pin(message_id, pinned)
