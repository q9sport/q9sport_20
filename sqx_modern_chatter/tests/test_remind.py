from datetime import date

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import SqxChatterCase


@tagged("post_install", "-at_install")
class TestChatterReminder(SqxChatterCase):

    def test_reminder_creates_own_activity(self):
        activity = self.msg_comment.with_user(self.user_b)._sqx_create_reminder("2030-01-15")
        self.assertEqual(activity.user_id, self.user_b)
        self.assertEqual(activity.date_deadline, date(2030, 1, 15))
        self.assertEqual((activity.res_model, activity.res_id), ("res.partner", self.partner.id))
        self.assertEqual(activity.activity_type_id, self.env.ref("mail.mail_activity_data_todo"))
        self.assertIn(f"/mail/message/{self.msg_comment.id}", activity.note)
        self.assertIn("Customer message body", activity.note)

    def test_reminder_escapes_the_message(self):
        message = self.partner.message_post(body="<b>bold</b> &lt;script&gt;alert(1)&lt;/script&gt;")
        activity = message._sqx_create_reminder("2030-01-15")
        self.assertNotIn("<script>", activity.note)

    def test_reminder_needs_a_date(self):
        with self.assertRaises(UserError):
            self.msg_comment._sqx_create_reminder(False)

    def test_reminder_access(self):
        with self.assertRaises(AccessError):
            self.msg_comment.with_user(self.portal_user)._sqx_create_reminder("2030-01-15")

    def test_reminder_needs_activities(self):
        record = self.env["mail.blacklist"].create({"email": "sqx.reminder@example.com"})
        message = record.message_post(body="No activity here")
        with self.assertRaises(UserError):
            message._sqx_create_reminder("2030-01-15")
