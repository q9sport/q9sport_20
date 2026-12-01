from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestChatterRoutes(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(
            cls.env, login="sqx_chatter_http", password="sqx_chatter_http",
            groups="base.group_user,base.group_partner_manager",
        )
        cls.partner = cls.env["res.partner"].create({"name": "Chatter Tour Customer"})
        cls.msg_comment = cls.partner.message_post(
            body="Customer message body", message_type="comment", subtype_xmlid="mail.mt_comment",
        )
        cls.msg_note = cls.partner.message_post(
            body="Internal note body", message_type="comment", subtype_xmlid="mail.mt_note",
        )
        # Searched with its quote, which the search must send as typed.
        cls.msg_visit = cls.partner.message_post(
            body="Don't forget the site visit", message_type="comment", subtype_xmlid="mail.mt_comment",
        )
        cls.msg_reply = cls.partner.with_context(sqx_chatter_reply=True).message_post(
            body="Answer to the customer message", message_type="comment", subtype_xmlid="mail.mt_comment",
            parent_id=cls.msg_comment.id,
        )

    def fetch_messages(self, fetch_params=None):
        """The messages of the chatter, as the web client fetches them."""
        params = {"thread_model": "res.partner", "thread_id": self.partner.id}
        if fetch_params is not None:
            params["fetch_params"] = fetch_params
        result = self.make_jsonrpc_request("/mail/store", {
            "fetch_params": [["/mail/thread/messages", params, 1]],
        })
        return next(response for response in result["DataResponse"] if response["id"] == 1)

    def test_filtered_thread_messages(self):
        self.authenticate(self.user.login, self.user.login)
        result = self.fetch_messages({"sqx_filters": {"type": "note"}})
        self.assertEqual(result["messages"], [self.msg_note.id])
        self.assertEqual(result["count"], 1)
        self.assertIn(self.msg_comment.id, self.fetch_messages()["messages"])

    def test_full_text_search_route(self):
        self.authenticate(self.user.login, self.user.login)
        result = self.fetch_messages({"search_term": "body internal", "sqx_filters": {}})
        self.assertEqual(result["messages"], [self.msg_note.id])
        self.assertEqual(result["count"], 1)

    def test_filter_data_and_remind_routes(self):
        self.authenticate(self.user.login, self.user.login)
        data = self.make_jsonrpc_request("/sqx_modern_chatter/thread/filter_data", {
            "thread_model": "res.partner", "thread_id": self.partner.id,
        })
        self.assertEqual(data["counts"]["note"], 1)
        reminder = self.make_jsonrpc_request("/sqx_modern_chatter/message/remind", {
            "message_id": self.msg_note.id, "date_deadline": "2030-01-15",
        })
        self.assertTrue(self.env["mail.activity"].browse(reminder["activity_id"]).exists())
        self.assertEqual(self.make_jsonrpc_request("/sqx_modern_chatter/thread/visit", {
            "thread_model": "res.partner", "thread_id": self.partner.id,
        }), {"last_message_id": 0, "collapsed": False})
        self.assertTrue(self.make_jsonrpc_request("/sqx_modern_chatter/thread/collapse", {
            "thread_model": "res.partner", "thread_id": self.partner.id, "collapsed": True,
        }))
        self.assertTrue(self.make_jsonrpc_request("/sqx_modern_chatter/thread/visit", {
            "thread_model": "res.partner", "thread_id": self.partner.id,
        })["collapsed"])

    def test_export_and_preferences_routes(self):
        self.authenticate(self.user.login, self.user.login)
        response = self.url_open("/sqx_modern_chatter/thread/export", data={
            "thread_model": "res.partner",
            "thread_id": self.partner.id,
            "filters": '{"type": "note"}',
            "csrf_token": self.csrf_token(),
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response.headers["Content-Type"])
        self.assertIn("Internal note body", response.content.decode("utf-8-sig"))
        self.assertNotIn("Customer message body", response.content.decode("utf-8-sig"))
        prefs = self.make_jsonrpc_request("/sqx_modern_chatter/preferences", {
            "values": {"sqx_chatter_position": "side", "sqx_chatter_width": 480, "groups_id": [1]},
        })
        self.assertEqual((prefs["position"], prefs["width"]), ("side", 480))
        self.assertEqual(self.user.sqx_chatter_position, "side")

    def test_unknown_message(self):
        self.authenticate(self.user.login, self.user.login)
        response = self.url_open(
            "/sqx_modern_chatter/message/remind",
            data='{"jsonrpc": "2.0", "method": "call", "params": {"message_id": 999999999, "date_deadline": "2030-01-15"}}',
            headers={"Content-Type": "application/json"},
        )
        self.assertIn("error", response.json())

    def test_chatter_tour(self):
        self.partner.set_message_pin(self.msg_comment.id, True)
        self.start_tour(f"/odoo/res.partner/{self.partner.id}", "sqx_modern_chatter_tour", login=self.user.login)
