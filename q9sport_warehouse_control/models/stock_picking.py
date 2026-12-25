from odoo import fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    q9_received_by_employee_id = fields.Many2one(
        'hr.employee', string='Approved By Employee', readonly=True,
        copy=False, tracking=True,
    )
    q9_received_at = fields.Datetime(
        string='Transfer Approval Date', readonly=True, copy=False, tracking=True,
    )
