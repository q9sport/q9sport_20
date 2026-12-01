from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

VISIT_RETENTION_DAYS = 365


class SqxChatterVisit(models.Model):
    _name = "sqx.chatter.visit"
    _description = "Last chatter visit of a user on a record"
    _log_access = False

    user_id = fields.Many2one("res.users", required=True, ondelete="cascade", index=True)
    res_model = fields.Char("Document Model", required=True)
    res_id = fields.Many2oneReference("Document ID", model_field="res_model", required=True)
    last_message_id = fields.Integer(
        "Last Seen Message", help="Newest message of the record when the user last opened it.",
    )
    visit_date = fields.Datetime(required=True, index=True)
    collapsed = fields.Boolean(help="The chatter of the record is collapsed, when collapsed per record.")

    _user_record_unique = models.Constraint(
        "UNIQUE(user_id, res_model, res_id)",
        "One visit per user and record.",
    )

    @api.model
    def _sqx_get_thread(self, res_model, res_id):
        """The record of a chatter, if it still exists and the user may read it."""
        if res_model not in self.env or not isinstance(self.env[res_model], self.env.registry["mail.thread"]):
            raise UserError(self.env._("This record has no chatter."))
        thread = self.env[res_model].browse(int(res_id)).exists()
        thread.check_access("read")
        return thread

    @api.model
    def _sqx_mark_visited(self, res_model, res_id):
        """Records that the current user opened the chatter of a record.

        Returns the newest message id seen on the previous visit, or 0 on the
        first one, so that the web client can flag what arrived in between,
        and whether the user collapsed the chatter of this record.
        """
        thread = self._sqx_get_thread(res_model, res_id)
        if not thread:
            return {"last_message_id": 0, "collapsed": False}
        newest = self.env["mail.message"].search(
            self.env["mail.message"]._sqx_thread_domain(thread), order="id desc", limit=1,
        )
        # An upsert, since two tabs can open the same record at once.
        self.env.cr.execute(SQL(
            """
            WITH previous AS (
                SELECT last_message_id, collapsed FROM sqx_chatter_visit
                 WHERE user_id = %(user)s AND res_model = %(model)s AND res_id = %(res_id)s
            ), upsert AS (
                INSERT INTO sqx_chatter_visit (user_id, res_model, res_id, last_message_id, visit_date)
                VALUES (%(user)s, %(model)s, %(res_id)s, %(newest)s, %(now)s)
                ON CONFLICT (user_id, res_model, res_id)
                DO UPDATE SET last_message_id = GREATEST(sqx_chatter_visit.last_message_id, EXCLUDED.last_message_id),
                              visit_date = EXCLUDED.visit_date
            )
            SELECT last_message_id, collapsed FROM previous
            """,
            user=self.env.uid,
            model=res_model,
            res_id=thread.id,
            newest=newest.id or 0,
            now=fields.Datetime.now(),
        ))
        row = self.env.cr.fetchone()
        return {
            "last_message_id": row and row[0] or 0,
            "collapsed": bool(row and row[1]),
        }

    @api.model
    def _sqx_set_collapsed(self, res_model, res_id, collapsed):
        """Collapses or expands the chatter of one record, for the current user."""
        thread = self._sqx_get_thread(res_model, res_id)
        if not thread:
            return False
        self.env.cr.execute(SQL(
            """
            INSERT INTO sqx_chatter_visit (user_id, res_model, res_id, last_message_id, visit_date, collapsed)
            VALUES (%(user)s, %(model)s, %(res_id)s, 0, %(now)s, %(collapsed)s)
            ON CONFLICT (user_id, res_model, res_id)
            DO UPDATE SET collapsed = EXCLUDED.collapsed
            """,
            user=self.env.uid,
            model=res_model,
            res_id=thread.id,
            now=fields.Datetime.now(),
            collapsed=bool(collapsed),
        ))
        self.invalidate_model(["collapsed"])
        return bool(collapsed)

    @api.autovacuum
    def _gc_old_visits(self):
        limit_date = fields.Datetime.now() - timedelta(days=VISIT_RETENTION_DAYS)
        self.sudo().search([("visit_date", "<", limit_date)]).unlink()
