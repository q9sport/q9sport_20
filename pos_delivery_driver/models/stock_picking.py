from odoo import models, fields, api


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    # ==========================================
    # RESPONSIBLE WAREHOUSE
    # ==========================================

    responsible_warehouse_id = fields.Many2one(
        comodel_name='stock.warehouse',
        string='Responsible Warehouse',
        compute='_compute_responsible_warehouse',
        store=False,
    )

    # ==========================================
    # RESPONSIBLE EMPLOYEE
    # ==========================================

    responsible_employee_id = fields.Many2one(
        comodel_name='hr.employee',
        string='Responsible Employee',
        domain="[('assigned_warehouse_id', '=', responsible_warehouse_id)]",
        tracking=True,
        index=True,
        ondelete='set null',
    )

    # ==========================================
    # COMPUTE WAREHOUSE
    # ==========================================

    @api.depends(
        'picking_type_id',
        'picking_type_id.warehouse_id',
    )
    def _compute_responsible_warehouse(self):
        for picking in self:
            picking.responsible_warehouse_id = (
                picking.picking_type_id.warehouse_id
            )

    # ==========================================
    # AUTO SET PARTNER
    # ==========================================

    @api.onchange('responsible_employee_id')
    def _onchange_responsible_employee_id(self):
        for picking in self:
            if picking.responsible_employee_id:
                picking.partner_id = (
                    picking.responsible_employee_id.work_contact_id
                )
            else:
                picking.partner_id = False

    # ==========================================
    # CREATE
    # ==========================================

    @api.model_create_multi
    def create(self, vals_list):
        employees = self.env['hr.employee']

        for vals in vals_list:
            employee_id = vals.get('responsible_employee_id')

            if employee_id:
                employee = employees.browse(employee_id)
                vals['partner_id'] = employee.work_contact_id.id or False

        return super().create(vals_list)

    # ==========================================
    # WRITE
    # ==========================================

    def write(self, vals):
        vals = vals.copy()

        if 'responsible_employee_id' in vals:
            employee_id = vals.get('responsible_employee_id')

            if employee_id:
                employee = self.env['hr.employee'].browse(employee_id)
                vals['partner_id'] = employee.work_contact_id.id or False
            else:
                vals['partner_id'] = False

        return super().write(vals)
