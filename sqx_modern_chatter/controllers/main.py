import json

from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request
from odoo.http.stream import content_disposition


class SqxModernChatterController(http.Controller):
    def _sqx_get_message(self, message_id):
        # search, not browse: mail.message access rules hide what the user cannot read.
        message = request.env["mail.message"].search([("id", "=", int(message_id))])
        if not message:
            raise NotFound()
        return message

    @http.route("/sqx_modern_chatter/thread/filter_data", methods=["POST"], type="jsonrpc", auth="user", readonly=True)
    def thread_filter_data(self, thread_model, thread_id):
        if thread_model not in request.env:
            raise NotFound()
        thread = request.env[thread_model]._get_thread_with_access(int(thread_id))
        if not thread:
            raise NotFound()
        return request.env["mail.message"]._sqx_chatter_filter_data(thread)

    @http.route("/sqx_modern_chatter/thread/visit", methods=["POST"], type="jsonrpc", auth="user")
    def thread_visit(self, thread_model, thread_id):
        return request.env["sqx.chatter.visit"]._sqx_mark_visited(thread_model, thread_id)

    @http.route("/sqx_modern_chatter/thread/collapse", methods=["POST"], type="jsonrpc", auth="user")
    def thread_collapse(self, thread_model, thread_id, collapsed):
        return request.env["sqx.chatter.visit"]._sqx_set_collapsed(thread_model, thread_id, collapsed)

    @http.route("/sqx_modern_chatter/message/remind", methods=["POST"], type="jsonrpc", auth="user")
    def message_remind(self, message_id, date_deadline):
        activity = self._sqx_get_message(message_id)._sqx_create_reminder(date_deadline)
        return {"activity_id": activity.id, "date_deadline": activity.date_deadline}

    @http.route("/sqx_modern_chatter/thread/export", methods=["POST"], type="http", auth="user")
    def thread_export(self, thread_model, thread_id, filters="{}", search_term="", **kwargs):
        if thread_model not in request.env:
            raise NotFound()
        thread = request.env[thread_model]._get_thread_with_access(int(thread_id))
        if not thread:
            raise NotFound()
        try:
            filters = json.loads(filters)
        except ValueError:
            filters = {}
        content = request.env["mail.message"]._sqx_export_csv(thread, filters, search_term)
        filename = f"{thread.display_name or 'chatter'}.csv"
        return request.make_response(content, headers=[
            ("Content-Type", "text/csv; charset=utf-8"),
            ("Content-Disposition", content_disposition(filename)),
        ])

    @http.route("/sqx_modern_chatter/preferences", methods=["POST"], type="jsonrpc", auth="user")
    def save_preferences(self, values):
        user = request.env.user
        if not user._is_internal():
            raise NotFound()
        user.write(user._sqx_clean_chatter_preferences(values))
        return user._sqx_chatter_preferences()
