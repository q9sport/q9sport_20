from odoo import models, fields, api


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    # Warehouse belonging to the selected operation type
    responsible_warehouse_id = fields.Many2one(
        comodel_name='stock.warehouse',
        string='Responsible Warehouse',
        compute='_compute_responsible_warehouse',
        store=False,
    )

    # Responsible employee
    responsible_employee_id = fields.Many2one(
        comodel_name='hr.employee',
        string='Responsible Employee',
        domain="""
            [
                ('assigned_warehouse_ids', 'in',
                    responsible_warehouse_id and [responsible_warehouse_id] or []
                )
            ]
        """,
        tracking=True,
        index=True,
        ondelete='set null',
    )

    @api.depends('picking_type_id', 'picking_type_id.warehouse_id')
    def _compute_responsible_warehouse(self):
        for picking in self:
            picking.responsible_warehouse_id = (
                picking.picking_type_id.warehouse_id
            )

    def _is_internal_transfer(self):
        self.ensure_one()
        return self.picking_type_code == 'internal'

    def _get_employee_partner(self, employee):
        if employee and employee.work_contact_id:
            return employee.work_contact_id.id
        return False

    @api.onchange('picking_type_id')
    def _onchange_picking_type_id_responsible_employee(self):
        for picking in self:
            warehouse = picking.picking_type_id.warehouse_id

            if (
                picking.responsible_employee_id
                and warehouse
                and warehouse not in picking.responsible_employee_id.assigned_warehouse_ids
            ):
                picking.responsible_employee_id = False

            if picking._is_internal_transfer():
                picking.partner_id = picking._get_employee_partner(
                    picking.responsible_employee_id
                )

    @api.onchange('responsible_employee_id')
    def _onchange_responsible_employee_id(self):
        for picking in self:
            if picking._is_internal_transfer():
                picking.partner_id = picking._get_employee_partner(
                    picking.responsible_employee_id
                )

    @api.model_create_multi
    def create(self, vals_list):
        employees = self.env['hr.employee']

        for vals in vals_list:
            picking_type_id = vals.get('picking_type_id')

            if picking_type_id:
                picking_type = self.env['stock.picking.type'].browse(
                    picking_type_id
                )
                if picking_type.code == 'internal':
                    employee_id = vals.get('responsible_employee_id')
                    employee = employees.browse(employee_id).exists() if employee_id else False
                    vals['partner_id'] = self._get_employee_partner(employee)

        return super().create(vals_list)

    def write(self, vals):
        vals = vals.copy()

        if 'responsible_employee_id' in vals or 'picking_type_id' in vals:
            for picking in self:
                picking_type_id = vals.get(
                    'picking_type_id',
                    picking.picking_type_id.id
                )

                picking_type = self.env['stock.picking.type'].browse(
                    picking_type_id
                )

                if picking_type.code == 'internal':
                    employee_id = vals.get(
                        'responsible_employee_id',
                        picking.responsible_employee_id.id
                    )

                    employee = (
                        self.env['hr.employee'].browse(employee_id).exists()
                        if employee_id else False
                    )

                    picking.partner_id = self._get_employee_partner(employee)

        return super().write(vals)
