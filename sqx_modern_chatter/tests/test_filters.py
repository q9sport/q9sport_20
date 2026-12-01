from datetime import timedelta

from odoo import Command, fields
from odoo.tests import tagged

from .common import SqxChatterCase


@tagged("post_install", "-at_install")
class TestChatterFilters(SqxChatterCase):

    def test_type_filters(self):
        notes = self.fetch({"type": "note"})
        self.assertEqual(notes["messages"], self.msg_note | self.msg_mention)
        self.assertEqual(notes["count"], 2)
        messages = self.fetch({"type": "message"})["messages"]
        self.assertIn(self.msg_comment, messages)
        self.assertFalse(messages & (self.msg_note | self.msg_mention | self.msg_log))
        logs = self.fetch({"type": "log"})["messages"]
        self.assertIn(self.msg_log, logs)
        self.assertFalse(logs & (self.msg_note | self.msg_comment))

    def test_types_split_the_whole_chatter(self):
        everything = self.fetch({"type": "all", "author_ids": [], "pinned": False})
        # No active filter: the standard fetch, without count.
        self.assertNotIn("count", everything)
        split = sum(len(self.fetch({"type": kind})["messages"]) for kind in ("message", "note", "log"))
        self.assertEqual(split, len(everything["messages"]))

    def test_author_filter(self):
        messages = self.fetch({"author_ids": [self.user_b.partner_id.id]})["messages"]
        self.assertEqual(messages, self.msg_mention)

    def test_mentions_and_attachments(self):
        self.assertEqual(self.fetch({"mentions_me": True})["messages"], self.msg_mention)
        self.assertEqual(self.fetch({"attachments": True})["messages"], self.msg_mention)
        self.assertFalse(self.fetch({"mentions_me": True}, user=self.user_b)["messages"])

    def test_date_filters(self):
        self.msg_note.sudo().write({"date": fields.Datetime.now() - timedelta(days=40)})
        # The access check of mail.message runs its query without flushing "date".
        self.env.flush_all()
        recent = self.fetch({
            "type": "note",
            "date_from": fields.Datetime.to_string(fields.Datetime.now() - timedelta(days=7)),
        })["messages"]
        self.assertEqual(recent, self.msg_mention)
        old = self.fetch({
            "type": "note",
            "date_to": fields.Datetime.to_string(fields.Datetime.now() - timedelta(days=30)),
        })["messages"]
        self.assertEqual(old, self.msg_note)

    def test_pinned_and_starred(self):
        self.partner.with_user(self.user_a).set_message_pin(self.msg_note.id, True)
        self.assertEqual(self.fetch({"pinned": True})["messages"], self.msg_note)
        self.msg_comment.sudo().bookmarked_partner_ids = [Command.link(self.user_a.partner_id.id)]
        self.assertEqual(self.fetch({"starred": True})["messages"], self.msg_comment)
        self.assertFalse(self.fetch({"starred": True}, user=self.user_b)["messages"])

    def test_new_since_last_visit_skips_own_messages(self):
        new = self.fetch({"new_after_id": self.msg_comment.id})["messages"]
        self.assertIn(self.msg_mention, new)
        self.assertIn(self.msg_log, new)
        self.assertNotIn(self.msg_note, new, "Alice wrote this note herself")

    def test_filter_and_search_term(self):
        result = self.fetch({"type": "note"}, search_term="Alice")
        # The standard search of Odoo 20 also finds the notes that Alice wrote.
        self.assertEqual(result["messages"], self.msg_mention | self.msg_note)
        self.assertEqual(result["count"], 2)

    def test_malformed_filters_are_ignored(self):
        everything = self.fetch({})["messages"]
        result = self.fetch({
            "type": "unknown",
            "author_ids": ["x", None, "1; DROP TABLE"],
            "date_from": "not a date",
            "new_after_id": "abc",
        })
        self.assertEqual(result["messages"], everything)
        self.assertTrue(self.env["mail.message"]._sqx_chatter_filter_domain("garbage").is_true())

    def test_filters_do_not_bypass_access(self):
        result = self.fetch({"type": "note"}, user=self.portal_user)
        self.assertFalse(result["messages"])

    def test_filter_data(self):
        data = self.env["mail.message"].with_user(self.user_a)._sqx_chatter_filter_data(self.partner)
        counts = data["counts"]
        self.assertEqual(counts["note"], 2)
        self.assertEqual(counts["all"], counts["message"] + counts["note"] + counts["log"])
        authors = {author["id"]: author["count"] for author in data["authors"]}
        self.assertEqual(authors[self.user_a.partner_id.id], 2)
        self.assertEqual(authors[self.user_b.partner_id.id], 1)
