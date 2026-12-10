from odoo import models, fields


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    assigned_warehouse_id = fields.Many2one(
        comodel_name='stock.warehouse',
        string='Assigned Warehouse',
        index=True,
    )
