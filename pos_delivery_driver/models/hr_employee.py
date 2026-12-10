from odoo import models, fields


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    assigned_warehouse_ids = fields.Many2many(
        comodel_name='stock.warehouse',
        relation='hr_employee_stock_warehouse_rel',
        column1='employee_id',
        column2='warehouse_id',
        string='Assigned Warehouses',
        help='Warehouses this employee is responsible for.',
    )
