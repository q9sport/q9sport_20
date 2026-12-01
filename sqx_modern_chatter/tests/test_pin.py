from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import SqxChatterCase


@tagged("post_install", "-at_install")
class TestChatterPin(SqxChatterCase):

    def pin(self, message, pinned=True, user=None):
        return self.partner.with_user(user or self.user_a).set_message_pin(message.id, pinned)

    def test_pin_limit(self):
        self.env["ir.config_parameter"].set_int("sqx_modern_chatter.pin_limit", 2)
        self.pin(self.msg_comment)
        self.pin(self.msg_note)
        with self.assertRaises(UserError):
            self.pin(self.msg_log)
        # Pinning an already pinned message is not a new pin.
        self.pin(self.msg_note)
        self.pin(self.msg_note, pinned=False)
        self.assertTrue(self.pin(self.msg_log), "Unpinning makes room for another pin")

    def test_channel_pins_are_left_to_discuss(self):
        self.env["ir.config_parameter"].set_int("sqx_modern_chatter.pin_limit", 1)
        channel = self.env["discuss.channel"].create({"name": "General chatter test"})
        first = channel.message_post(body="First", message_type="comment")
        second = channel.message_post(body="Second", message_type="comment")
        channel.set_message_pin(first.id, True)
        self.assertTrue(channel.set_message_pin(second.id, True))

    def test_uninstall_hook_keeps_the_pins_of_odoo(self):
        from odoo.addons.sqx_modern_chatter.hooks import uninstall_hook
        self.pin(self.msg_note)
        uninstall_hook(self.env)
        self.msg_note.invalidate_recordset(["pinned_at"])
        self.assertTrue(self.msg_note.pinned_at)
        self.assertFalse(self.env["ir.config_parameter"].search([("key", "=like", "sqx_modern_chatter.%")]))


@tagged("post_install", "-at_install")
class TestChatterReplies(SqxChatterCase):

    def test_only_replies_made_on_purpose_are_flagged(self):
        automatic = self.partner.message_post(body="Posted without the Reply action", parent_id=self.msg_note.id)
        self.assertFalse(automatic.sqx_reply_to_id)
        reply = self.partner.with_user(self.user_b).with_context(sqx_chatter_reply=True).message_post(
            body="Answer", message_type="comment", subtype_xmlid="mail.mt_note", parent_id=self.msg_note.id,
        )
        self.assertEqual(reply.sqx_reply_to_id, self.msg_note)

    def test_parent_of_another_record_is_not_a_reply(self):
        other = self.env["res.partner"].create({"name": "Other"})
        message = other.with_context(sqx_chatter_reply=True).message_post(body="x", parent_id=self.msg_note.id)
        self.assertFalse(message.sqx_reply_to_id)
