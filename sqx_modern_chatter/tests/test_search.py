from markupsafe import Markup

from odoo.tests import tagged

from .common import SqxChatterCase


@tagged("post_install", "-at_install")
class TestChatterSearch(SqxChatterCase):

    def search(self, search_term, filters=None, user=None):
        Message = self.env["mail.message"].with_user(user or self.user_a)
        thread = self.partner.with_user(user or self.user_a)
        return Message._message_fetch(
            None, thread=thread, sqx_filters=filters or {}, search_term=search_term, limit=100,
        )

    def test_every_word_anywhere(self):
        result = self.search("body customer")
        self.assertEqual(result["messages"], self.msg_comment, "Words are found in any order")
        self.assertEqual(result["count"], 1)
        self.assertFalse(self.search("customer internal")["messages"], "Every word must be found")

    def test_author_name(self):
        self.assertEqual(self.search("Bob")["messages"], self.msg_mention)

    def test_file_name_and_filters(self):
        self.assertEqual(self.search("offer.txt")["messages"], self.msg_mention)
        self.assertFalse(self.search("offer.txt", {"type": "message"})["messages"])

    def test_markup_is_not_searched(self):
        message = self.partner.with_user(self.user_a).message_post(
            body=Markup("<p><strong>Bold</strong> offer &amp; terms</p>"), message_type="comment",
        )
        self.assertFalse(self.search("strong")["messages"])
        self.assertEqual(self.search("bold offer")["messages"], message)
        self.assertEqual(self.search("offer & terms")["messages"], message)

    def test_quotes_typed_or_escaped(self):
        typed = self.partner.with_user(self.user_a).message_post(
            body=Markup("<p>Don't forget the site visit</p>"), message_type="comment",
        )
        # As an incoming email may store it.
        escaped = self.partner.with_user(self.user_a).message_post(
            body=Markup("<p>Don&#39;t forget the samples</p>"), message_type="comment",
        )
        self.assertEqual(self.search("don't forget")["messages"], escaped | typed)

    def test_email_of_the_sender(self):
        message = self.partner.message_post(
            body="Incoming mail", message_type="email", author_id=False, email_from="buyer@example.org",
        )
        self.assertEqual(self.search("buyer@example")["messages"], message)

    def test_wildcards_are_literal(self):
        self.assertFalse(self.search("%")["messages"])
        self.assertFalse(self.search("Cust%body")["messages"])

    def test_no_access_no_result(self):
        self.assertFalse(self.search("body", user=self.portal_user)["messages"])

    def test_standard_search_elsewhere(self):
        # Without the filters of the chatter, the standard search runs.
        result = self.fetch({}, search_term="Customer message")
        self.assertEqual(result["messages"], self.msg_comment)


@tagged("post_install", "-at_install")
class TestChatterSearchChanges(SqxChatterCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Tracking values are created by the pre-commit hooks of the cursor.
        cls.env.flush_all()
        cls.cr.flush()
        cls.partner.write({"email": "first@example.com"})
        cls.env.flush_all()
        cls.cr.flush()

    def search(self, search_term):
        Message = self.env["mail.message"].with_user(self.user_a)
        return Message._message_fetch(
            None, thread=self.partner.with_user(self.user_a), sqx_filters={}, search_term=search_term, limit=100,
        )

    def test_changed_values_and_labels(self):
        change = self.search("first@example.com")["messages"]
        self.assertEqual(len(change), 1)
        self.assertEqual(change.message_type, "tracking")
        self.assertIn(change, self.search("email")["messages"], "The label of the field is searched")

    def test_changed_numbers(self):
        if "mail.tracking.value" not in self.env:
            self.skipTest("Changed values are stored apart with the Discuss Tracking module only")
        message = self.partner._message_log(body="Location updated")
        latitude = self.env["ir.model.fields"]._get("res.partner", "partner_latitude")
        self.env["mail.tracking.value"].sudo().create({
            "mail_message_id": message.id, "field_id": latitude.id,
            "old_value_float": 0.0, "new_value_float": 50.8503,
        })
        self.assertEqual(self.search("50.8503")["messages"], message)
        self.assertIn(message, self.search("partner_latitude")["messages"], "The technical name is searched")
