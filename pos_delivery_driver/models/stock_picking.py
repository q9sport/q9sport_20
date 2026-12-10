from odoo import models, fields


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    responsible_employee_id = fields.Many2one(
        comodel_name='hr.employee',
        string='Responsible Employee',
        domain="[('assigned_warehouse_id', '=', picking_type_id.warehouse_id)]",
        tracking=True,
        index=True,
    )
