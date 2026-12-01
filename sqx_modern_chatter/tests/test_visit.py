from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import SqxChatterCase


@tagged("post_install", "-at_install")
class TestChatterVisit(SqxChatterCase):

    def visit(self, user, record=None):
        record = record or self.partner
        return self.env["sqx.chatter.visit"].with_user(user)._sqx_mark_visited(record._name, record.id)["last_message_id"]

    def collapse(self, user, collapsed, record=None):
        record = record or self.partner
        return self.env["sqx.chatter.visit"].with_user(user)._sqx_set_collapsed(record._name, record.id, collapsed)

    def test_visits(self):
        self.assertEqual(self.visit(self.user_a), 0, "Nothing is new on a first visit")
        newest = self.env["mail.message"].search(
            [("model", "=", "res.partner"), ("res_id", "=", self.partner.id)], order="id desc", limit=1,
        )
        self.assertEqual(self.visit(self.user_a), newest.id)
        later = self.partner.with_user(self.user_b).message_post(body="Later", message_type="comment")
        self.assertEqual(self.visit(self.user_a), newest.id)
        self.assertEqual(self.visit(self.user_a), later.id)
        self.assertEqual(self.visit(self.user_b), 0, "Visits are per user")

    def test_visit_access(self):
        with self.assertRaises(AccessError):
            self.visit(self.portal_user)
        with self.assertRaises(UserError):
            self.env["sqx.chatter.visit"]._sqx_mark_visited("res.country", 1)

    def test_visit_of_deleted_record(self):
        partner = self.env["res.partner"].create({"name": "Gone"})
        partner.unlink()
        self.assertEqual(self.visit(self.user_a, partner), 0)

    def test_collapse_per_record(self):
        Visit = self.env["sqx.chatter.visit"]
        self.assertFalse(Visit.with_user(self.user_a)._sqx_mark_visited("res.partner", self.partner.id)["collapsed"])
        self.assertTrue(self.collapse(self.user_a, True))
        visit = Visit.with_user(self.user_a)._sqx_mark_visited("res.partner", self.partner.id)
        self.assertTrue(visit["collapsed"])
        self.assertTrue(visit["last_message_id"], "Collapsing keeps the last seen message")
        other = self.env["res.partner"].create({"name": "Other Customer"})
        self.assertFalse(Visit.with_user(self.user_a)._sqx_mark_visited("res.partner", other.id)["collapsed"])
        self.assertFalse(Visit.with_user(self.user_b)._sqx_mark_visited("res.partner", self.partner.id)["collapsed"])
        self.collapse(self.user_a, False)
        self.assertFalse(Visit.with_user(self.user_a)._sqx_mark_visited("res.partner", self.partner.id)["collapsed"])

    def test_collapse_before_first_visit(self):
        self.collapse(self.user_a, True)
        self.assertEqual(self.visit(self.user_a), 0, "Nothing was seen yet")
        with self.assertRaises(AccessError):
            self.collapse(self.portal_user, True)

    def test_users_only_read_their_visits(self):
        self.visit(self.user_a)
        self.visit(self.user_b)
        visits = self.env["sqx.chatter.visit"].with_user(self.user_a).search([])
        self.assertEqual(visits.user_id, self.user_a)
