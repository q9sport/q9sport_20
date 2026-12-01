import csv
import io

from odoo.tests import tagged

from .common import SqxChatterCase


@tagged("post_install", "-at_install")
class TestChatterPreferences(SqxChatterCase):

    def test_clean_preferences(self):
        Users = self.env["res.users"]
        self.assertEqual(Users._sqx_clean_chatter_preferences("garbage"), {})
        cleaned = Users._sqx_clean_chatter_preferences({
            "sqx_chatter_position": "floating",
            "sqx_chatter_width": 50,
            "sqx_chatter_hide_logs": 1,
            "login": "hacked",
        })
        self.assertEqual(cleaned, {"sqx_chatter_width": 300, "sqx_chatter_hide_logs": True})
        self.assertEqual(Users._sqx_clean_chatter_preferences({"sqx_chatter_width": 0}), {"sqx_chatter_width": 0})
        self.assertEqual(Users._sqx_clean_chatter_preferences({"sqx_chatter_width": "x"}), {})
        self.assertEqual(
            Users._sqx_clean_chatter_preferences({"sqx_chatter_collapse_per_record": "yes"}),
            {"sqx_chatter_collapse_per_record": True},
        )

    def test_users_write_their_own_preferences(self):
        user = self.user_a.with_user(self.user_a)
        user.write(user._sqx_clean_chatter_preferences({"sqx_chatter_position": "bottom", "sqx_chatter_oldest_first": True}))
        prefs = user._sqx_chatter_preferences()
        self.assertEqual(prefs["position"], "bottom")
        self.assertTrue(prefs["oldest_first"])
        self.assertEqual(self.user_b._sqx_chatter_preferences()["position"], "auto")

    def test_hidden_models_setting(self):
        settings = self.env["res.config.settings"].create({
            "sqx_chatter_hidden_model_ids": [(6, 0, self.env["ir.model"]._get("res.partner").ids)],
        })
        settings.execute()
        self.assertEqual(self.user_a._sqx_chatter_preferences()["hidden_models"], ["res.partner"])
        self.assertEqual(
            self.env["res.config.settings"].create({}).sqx_chatter_hidden_model_ids.model, "res.partner",
        )


@tagged("post_install", "-at_install")
class TestChatterLogsAndChanges(SqxChatterCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Tracking values are created by the pre-commit hooks of the cursor,
        # which also hold the pending creation of the partner.
        cls.env.flush_all()
        cls.cr.flush()
        cls.partner.write({"email": "first@example.com"})
        cls.env.flush_all()
        cls.cr.flush()
        cls.partner.write({"phone": "+32 470 00 00 00"})
        cls.env.flush_all()
        cls.cr.flush()
        cls.email_field = cls.env["ir.model.fields"]._get("res.partner", "email")
        cls.phone_field = cls.env["ir.model.fields"]._get("res.partner", "phone")

    def fetch_thread(self, filters, user=None):
        Message = self.env["mail.message"].with_user(user or self.user_a)
        thread = self.partner.with_user(user or self.user_a)
        return Message._message_fetch(None, thread=thread, sqx_filters=filters, limit=100)

    def test_exclude_logs(self):
        messages = self.fetch_thread({"exclude_logs": True})["messages"]
        self.assertTrue(messages)
        self.assertFalse(messages.filtered(lambda message: message.message_type in ("notification", "tracking")))

    def test_tracked_field_filter(self):
        if "mail.tracking.value" not in self.env:
            self.skipTest("Changed values are stored apart with the Discuss Tracking module only")
        email_changes = self.fetch_thread({"tracked_field_ids": [self.email_field.id]})["messages"]
        self.assertEqual(len(email_changes), 1)
        self.assertEqual(email_changes.sudo().tracking_value_ids.field_id, self.email_field)
        data = self.env["mail.message"].with_user(self.user_a)._sqx_chatter_filter_data(self.partner)
        names = {field["id"]: field["count"] for field in data["tracked_fields"]}
        self.assertEqual(names, {self.email_field.id: 1, self.phone_field.id: 1})

    def test_export_csv(self):
        self.partner.with_user(self.user_a).message_post(
            body="=HYPERLINK(\"http://evil\")", message_type="comment", subtype_xmlid="mail.mt_note",
        )
        content = self.env["mail.message"].with_user(self.user_a)._sqx_export_csv(self.partner)
        rows = list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))
        self.assertEqual(rows[0][:3], ["Date", "Type", "Author"])
        contents = [row[4] for row in rows[1:]]
        self.assertIn("Internal note body", contents)
        self.assertIn("'=HYPERLINK(\"http://evil\")", contents)
        # Odoo writes the changed fields in the body of their message.
        self.assertTrue(any("first@example.com" in row[4] for row in rows[1:]))

    def test_export_with_filters(self):
        content = self.env["mail.message"].with_user(self.user_a)._sqx_export_csv(self.partner, {"type": "note"})
        rows = list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))[1:]
        self.assertEqual({row[1] for row in rows}, {"Note"})
        self.assertEqual(len(rows), 2)
