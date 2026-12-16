from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class PosOrderCashier(models.Model):
    _inherit = "pos.order"

    pos_cashier_employee_id = fields.Many2one(
        comodel_name="hr.employee",
        string="POS Cashier",
        copy=False,
        index=True,
    )

    pos_cashier_employee_name = fields.Char(
        string="Cashier Name",
        related="pos_cashier_employee_id.name",
        store=True,
        readonly=True,
    )

    @api.model
    def get_active_pos_cashiers(self, config_id):
        try:
            config_id = int(config_id)
        except (TypeError, ValueError):
            return []

        config = self.env["pos.config"].sudo().browse(
            config_id
        ).exists()

        if not config:
            return []

        employees = self.env["hr.employee"].sudo().search(
            [
                ("active", "=", True),
                ("is_pos_cashier", "=", True),
                ("pos_config_id", "=", config.id),
            ],
            order="name asc",
        )

        return [
            {
                "id": employee.id,
                "name": employee.name,
            }
            for employee in employees
        ]

    @api.model
    def set_pos_cashier_from_ui(self, order_uuid, cashier_id=False):
        order_uuid = str(order_uuid or "").strip()

        if not order_uuid:
            raise ValidationError(_("Invalid order UUID."))

        order = self.sudo().search(
            [("uuid", "=", order_uuid)],
            limit=1,
        )

        if not order:
            raise ValidationError(_("POS order not found."))

        if order.state != "draft":
            raise ValidationError(
                _("Only draft POS orders can change cashier.")
            )

        # Clear cashier when SELECT CASHIER is selected.
        if not cashier_id:
            order.write({
                "employee_id": False,
                "pos_cashier_employee_id": False,
            })
            return True

        try:
            cashier_id = int(cashier_id)
        except (TypeError, ValueError):
            raise ValidationError(_("Invalid cashier."))

        cashier = self.env["hr.employee"].sudo().browse(
            cashier_id
        ).exists()

        if not cashier or not cashier.active:
            raise ValidationError(
                _("Invalid or inactive POS cashier.")
            )

        if not cashier.is_pos_cashier:
            raise ValidationError(
                _("Selected employee is not registered as a POS cashier.")
            )

        if cashier.pos_config_id.id != order.session_id.config_id.id:
            raise ValidationError(
                _("Cashier is not assigned to this POS.")
            )

        order.write({
            "employee_id": cashier.id,
            "pos_cashier_employee_id": cashier.id,
        })

        return True
