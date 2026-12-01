from odoo.tests import TransactionCase, new_test_user


class SqxChatterCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_a = new_test_user(
            cls.env, login="sqx_chatter_a", name="Alice Chatter",
            groups="base.group_user,base.group_partner_manager",
        )
        cls.user_b = new_test_user(
            cls.env, login="sqx_chatter_b", name="Bob Chatter",
            groups="base.group_user,base.group_partner_manager",
        )
        cls.portal_user = new_test_user(cls.env, login="sqx_chatter_portal", groups="base.group_portal")
        cls.partner = cls.env["res.partner"].create({"name": "Chatter Customer"})
        partner_a = cls.partner.with_user(cls.user_a)
        partner_b = cls.partner.with_user(cls.user_b)
        cls.msg_comment = partner_a.message_post(
            body="Customer message body", message_type="comment", subtype_xmlid="mail.mt_comment",
        )
        cls.msg_note = partner_a.message_post(
            body="Internal note body", message_type="comment", subtype_xmlid="mail.mt_note",
        )
        cls.msg_log = cls.partner._message_log(body="Stage changed log")
        attachment = cls.env["ir.attachment"].create({
            "name": "offer.txt", "raw": b"offer", "res_model": "res.partner", "res_id": cls.partner.id,
        })
        cls.msg_mention = partner_b.message_post(
            body="Note for Alice with a file", message_type="comment", subtype_xmlid="mail.mt_note",
            partner_ids=cls.user_a.partner_id.ids, attachment_ids=attachment.ids,
        )

    def fetch(self, filters, user=None, search_term=None):
        Message = self.env["mail.message"].with_user(user or self.user_a)
        domain = [
            ("res_id", "=", self.partner.id),
            ("model", "=", "res.partner"),
            ("message_type", "!=", "user_notification"),
        ]
        return Message.with_context(sqx_chatter_filters=filters)._message_fetch(
            domain, search_term=search_term, limit=100,
        )
