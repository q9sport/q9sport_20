# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

DELIVERY_PRODUCT_ID = 38
DELIVERY_PRODUCT_BARCODE = "10002"

CASH_COLLECTION_ACCOUNT_ID = 1769
VISA_COLLECTION_ACCOUNT_ID = 1664

# Journal ID -> Analytic Account ID
PAYMENT_JOURNAL_ANALYTIC_MAPPING = {
    65: 2,
    67: 3,
    68: 5,
    69: 6,
}


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    # =====================================================
    # EMPLOYEE ROLES
    # =====================================================

    is_delivery_driver = fields.Boolean(
        string="Delivery Driver",
        default=False,
        index=True,
    )

    is_pos_cashier = fields.Boolean(
        string="POS Cashier",
        default=False,
        index=True,
    )

    # =====================================================
    # DELIVERY ORDERS
    # =====================================================

    delivery_order_ids = fields.One2many(
        "pos.order",
        "delivery_employee_id",
        string="Delivery Orders",
        readonly=True,
    )

    delivery_order_count = fields.Integer(
        string="Total Delivery Orders",
        compute="_compute_delivery_statistics",
    )

    delivery_pending_count = fields.Integer(
        string="Open Deliveries",
        compute="_compute_delivery_statistics",
    )

    delivery_delivered_count = fields.Integer(
        string="Delivered Orders",
        compute="_compute_delivery_statistics",
    )

    delivery_failed_count = fields.Integer(
        string="Failed Orders",
        compute="_compute_delivery_statistics",
    )

    # =====================================================
    # POS SALES ORDERS
    # Cashier is an hr.employee, no res.users required.
    # =====================================================

    pos_order_ids = fields.One2many(
        "pos.order",
        "employee_id",
        string="POS Sales Orders",
        readonly=True,
    )

    pos_order_count = fields.Integer(
        string="Total Sales Orders",
        compute="_compute_pos_sales_statistics",
    )

    pos_paid_order_count = fields.Integer(
        string="Paid Orders",
        compute="_compute_pos_sales_statistics",
    )

    pos_cancelled_order_count = fields.Integer(
        string="Cancelled Orders",
        compute="_compute_pos_sales_statistics",
    )

    pos_sales_total = fields.Monetary(
        string="Total Sales",
        currency_field="currency_id",
        compute="_compute_pos_sales_statistics",
    )

    currency_id = fields.Many2one(
        "res.currency",
        related="company_id.currency_id",
        string="Currency",
        readonly=True,
    )

    pos_config_id = fields.Many2one(
        "pos.config",
        string="Assigned Point of Sale",
        domain="[('company_id', '=', company_id)]",
        index=True,
        help="Point of Sale assigned to this cashier.",
    )

    # =====================================================
    # DELIVERY STATISTICS
    # =====================================================

    @api.depends(
        "delivery_order_ids",
        "delivery_order_ids.delivery_status",
        "delivery_order_ids.is_delivery_order",
    )
    def _compute_delivery_statistics(self):
        for employee in self:
            orders = employee.delivery_order_ids.filtered(
                lambda order: order.is_delivery_order
            )

            employee.delivery_order_count = len(orders)

            employee.delivery_pending_count = len(
                orders.filtered(
                    lambda order: order.delivery_status in (
                        "pending",
                        "assigned",
                        "in_delivery",
                    )
                )
            )

            employee.delivery_delivered_count = len(
                orders.filtered(
                    lambda order: order.delivery_status == "delivered"
                )
            )

            employee.delivery_failed_count = len(
                orders.filtered(
                    lambda order: order.delivery_status == "failed"
                )
            )

    # =====================================================
    # POS SALES STATISTICS
    # =====================================================

    @api.depends(
        "pos_order_ids",
        "pos_order_ids.state",
        "pos_order_ids.amount_total",
    )
    def _compute_pos_sales_statistics(self):
        for employee in self:
            orders = employee.pos_order_ids

            valid_orders = orders.filtered(
                lambda order: order.state in (
                    "paid",
                    "done",
                    "invoiced",
                )
            )

            employee.pos_order_count = len(valid_orders)

            employee.pos_paid_order_count = len(
                valid_orders.filtered(
                    lambda order: order.state in (
                        "paid",
                        "done",
                        "invoiced",
                    )
                )
            )

            employee.pos_cancelled_order_count = len(
                orders.filtered(
                    lambda order: order.state == "cancel"
                )
            )

            employee.pos_sales_total = sum(
                valid_orders.mapped("amount_total")
            )

    # =====================================================
    # DELIVERY ACTIONS
    # =====================================================

    def _get_delivery_action(self, title, extra_domain=None):
        self.ensure_one()

        domain = [
            ("is_delivery_order", "=", True),
            ("delivery_employee_id", "=", self.id),
        ]

        if extra_domain:
            domain += extra_domain

        return {
            "type": "ir.actions.act_window",
            "name": title,
            "res_model": "pos.order",
            "view_mode": "kanban,list,form",
            "domain": domain,
            "context": {
                "group_by": [
                    "delivery_employee_id",
                    "delivery_status",
                ],
            },
        }

    def action_view_delivery_orders(self):
        self.ensure_one()
        return self._get_delivery_action(
            _("Delivery Orders - %s") % self.name
        )

    def action_view_open_delivery_orders(self):
        self.ensure_one()
        return self._get_delivery_action(
            _("Open Delivery Orders"),
            [
                (
                    "delivery_status",
                    "in",
                    ["pending", "assigned", "in_delivery"],
                )
            ],
        )

    def action_view_delivered_delivery_orders(self):
        self.ensure_one()
        return self._get_delivery_action(
            _("Delivered Orders"),
            [("delivery_status", "=", "delivered")],
        )

    def action_view_failed_delivery_orders(self):
        self.ensure_one()
        return self._get_delivery_action(
            _("Failed Orders"),
            [("delivery_status", "=", "failed")],
        )

    # =====================================================
    # POS SALES ACTIONS
    # =====================================================

    def _get_pos_sales_action(self, title, extra_domain=None):
        self.ensure_one()

        domain = [
            ("employee_id", "=", self.id),
            ("state", "in", ["paid", "done", "invoiced"]),
        ]

        if extra_domain:
            domain += extra_domain

        return {
            "type": "ir.actions.act_window",
            "name": title,
            "res_model": "pos.order",
            "view_mode": "list,form",
            "domain": domain,
            "context": {
                "group_by": ["employee_id"],
            },
        }

    def action_view_pos_sales_orders(self):
        self.ensure_one()

        return self._get_pos_sales_action(
            _("POS Sales Orders - %s") % self.name
        )

    def action_view_pos_paid_orders(self):
        self.ensure_one()

        return self._get_pos_sales_action(
            _("Paid POS Orders"),
            [("state", "in", ["paid", "done", "invoiced"])],
        )


class PosOrder(models.Model):
    _inherit = "pos.order"

    # =====================================================
    # CASHIER EMPLOYEE
    # Does NOT depend on res.users.
    # =====================================================

    employee_id = fields.Many2one(
        "hr.employee",
        string="Cashier / Sales Employee",
        index=True,
        copy=False,
        ondelete="set null",
        domain=[
            ("active", "=", True),
            ("is_pos_cashier", "=", True),
        ],
    )

    # =====================================================
    # DELIVERY FIELDS
    # =====================================================

    is_delivery_order = fields.Boolean(
        string="Delivery Order",
        compute="_compute_is_delivery_order",
        store=True,
        index=True,
        copy=False,
    )

    delivery_employee_id = fields.Many2one(
        "hr.employee",
        string="Delivery Driver",
        index=True,
        copy=False,
        ondelete="restrict",
        domain=[
            ("active", "=", True),
            ("is_delivery_driver", "=", True),
        ],
    )

    delivery_status = fields.Selection(
        [
            ("pending", "Created"),
            ("assigned", "Dispatched"),
            ("in_delivery", "Driver Enroute"),
            ("delivered", "Delivered"),
            ("failed", "Failed"),
            ("cancelled", "Cancelled"),
        ],
        string="Delivery Status",
        default="pending",
        index=True,
        copy=False,
    )

    delivery_failure_reason = fields.Text(
        string="Delivery Failure Reason",
        copy=False,
        readonly=False,
    )

    delivery_assigned_date = fields.Datetime(
        string="Assigned Date",
        readonly=True,
        copy=False,
    )

    delivery_date = fields.Datetime(
        string="Delivered Date",
        readonly=True,
        copy=False,
    )

    is_cash_on_delivery = fields.Boolean(
        string="Cash on Delivery",
        default=True,
        copy=False,
    )

    delivery_collected = fields.Boolean(
        string="Collected by Driver",
        default=False,
        copy=False,
    )

    delivery_collected_amount = fields.Monetary(
        string="Collected Amount",
        currency_field="currency_id",
        default=0.0,
        copy=False,
    )

    delivery_payment_status = fields.Selection(
        [
            ("unpaid", "Unpaid"),
            ("partial", "Partially Paid"),
            ("paid", "Paid"),
        ],
        string="Payment Status",
        compute="_compute_delivery_payment_status",
        store=True,
    )

    delivery_customer_address = fields.Char(
        string="Customer Address",
        related="partner_id.contact_address",
        readonly=True,
    )

    delivery_latitude = fields.Float(
        string="Customer Latitude",
        related="partner_id.partner_latitude",
        readonly=True,
    )

    delivery_longitude = fields.Float(
        string="Customer Longitude",
        related="partner_id.partner_longitude",
        readonly=True,
    )

    delivery_location_url = fields.Char(
        string="Customer Map",
        compute="_compute_delivery_location_url",
    )

    account_move_payment_state = fields.Selection(
        related="account_move.payment_state",
        string="Invoice Payment Status",
        readonly=True,
    )

    delivery_details_visible = fields.Boolean(
        string="Delivery Details Visible",
        default=False,
        copy=False,
    )

    # =====================================================
    # DELIVERY COMPUTES
    # =====================================================

    def action_toggle_delivery_details(self):
        self.ensure_one()
        self.write({
            "delivery_details_visible": not self.delivery_details_visible
        })
        return {
            "type": "ir.actions.client",
            "tag": "reload",
        }

    @api.depends(
        "lines",
        "lines.product_id",
        "lines.product_id.barcode",
    )
    def _compute_is_delivery_order(self):
        for order in self:
            order.is_delivery_order = any(
                line.product_id and (
                    line.product_id.id == DELIVERY_PRODUCT_ID
                    or (
                        line.product_id.barcode or ""
                    ).strip() == DELIVERY_PRODUCT_BARCODE
                )
                for line in order.lines
            )

    @api.depends("amount_paid", "amount_total")
    def _compute_delivery_payment_status(self):
        for order in self:
            paid = order.amount_paid or 0.0
            total = order.amount_total or 0.0

            if paid <= 0 or total <= 0:
                order.delivery_payment_status = "unpaid"
            elif paid >= total:
                order.delivery_payment_status = "paid"
            else:
                order.delivery_payment_status = "partial"

    @api.depends("delivery_latitude", "delivery_longitude")
    def _compute_delivery_location_url(self):
        for order in self:
            if order.delivery_latitude and order.delivery_longitude:
                order.delivery_location_url = (
                    "https://www.google.com/maps?q=%s,%s"
                    % (
                        order.delivery_latitude,
                        order.delivery_longitude,
                    )
                )
            else:
                order.delivery_location_url = False

    # =====================================================
    # DELIVERY EMPLOYEE METHODS
    # =====================================================

    @api.model
    def get_active_delivery_employees(self):
        employees = self.env["hr.employee"].sudo().search(
            [
                ("active", "=", True),
                ("is_delivery_driver", "=", True),
            ],
            order="name asc",
        )

        result = []

        for employee in employees:
            orders = self.sudo().search([
                ("is_delivery_order", "=", True),
                ("delivery_employee_id", "=", employee.id),
            ])

            open_orders = orders.filtered(
                lambda order: order.delivery_status in (
                    "pending",
                    "assigned",
                    "in_delivery",
                )
            )

            result.append({
                "id": employee.id,
                "name": employee.name,
                "order_count": len(orders),
                "open_count": len(open_orders),
                "delivered_count": len(
                    orders.filtered(
                        lambda order: order.delivery_status == "delivered"
                    )
                ),
                "failed_count": len(
                    orders.filtered(
                        lambda order: order.delivery_status == "failed"
                    )
                ),
            })

        return result

    @api.model
    def q9_assign_delivery_driver_from_pos(self, order_id, driver_id=False):
        try:
            order_id = int(order_id)
        except (TypeError, ValueError):
            raise UserError(_("Invalid POS order."))

        order = self.sudo().browse(order_id).exists()

        if not order:
            raise UserError(_("The POS order could not be found."))

        if not order.is_delivery_order:
            raise UserError(_("This is not a delivery order."))

        if order.delivery_status in ("delivered", "cancelled"):
            raise UserError(
                _("A delivered or cancelled order cannot be reassigned.")
            )

        employee = False

        if driver_id:
            try:
                driver_id = int(driver_id)
            except (TypeError, ValueError):
                raise UserError(_("Invalid delivery driver."))

            employee = self.env["hr.employee"].sudo().browse(
                driver_id
            ).exists()

            if (
                not employee
                or not employee.active
                or not employee.is_delivery_driver
            ):
                raise UserError(
                    _("Select an active employee marked as a Delivery Driver.")
                )

        order.write({
            "delivery_employee_id": employee.id if employee else False,
        })

        order.invalidate_recordset([
            "delivery_employee_id",
            "delivery_status",
            "delivery_assigned_date",
        ])

        return {
            "success": True,
            "order_id": order.id,
            "driver_id": employee.id if employee else False,
            "driver_name": employee.name if employee else "",
            "delivery_status": order.delivery_status,
        }

    # =====================================================
    # POS ORDER IMPORT
    # =====================================================

    @api.model
    def _order_fields(self, ui_order):
        result = super()._order_fields(ui_order)

        driver_id = ui_order.get("delivery_employee_id") or False
        cashier_employee_id = ui_order.get("employee_id") or False

        if cashier_employee_id:
            try:
                cashier_employee_id = int(cashier_employee_id)
            except (TypeError, ValueError):
                raise UserError(_("Invalid cashier employee."))

            cashier_employee = self.env["hr.employee"].sudo().browse(
                cashier_employee_id
            ).exists()

            if not cashier_employee or not cashier_employee.active:
                raise UserError(
                    _("The selected cashier employee is invalid or inactive.")
                )

        result.update({
            "employee_id": cashier_employee_id or False,
            "delivery_employee_id": driver_id,
            "delivery_status": (
                ui_order.get("delivery_status")
                or ("assigned" if driver_id else "pending")
            ),
            "is_cash_on_delivery": bool(
                ui_order.get("is_cash_on_delivery", True)
            ),
        })

        if driver_id:
            result["delivery_assigned_date"] = fields.Datetime.now()

        return result

    # =====================================================
    # DELIVERY VALIDATION
    # =====================================================

    @api.constrains("delivery_employee_id")
    def _check_delivery_employee(self):
        for order in self:
            employee = order.delivery_employee_id

            if employee and (
                not employee.active or not employee.is_delivery_driver
            ):
                raise ValidationError(
                    _(
                        "The selected employee is not an active delivery driver."
                    )
                )

    def write(self, vals):
        vals = dict(vals)

        if vals.get("delivery_employee_id"):
            employee = self.env["hr.employee"].sudo().browse(
                vals["delivery_employee_id"]
            ).exists()

            if (
                not employee
                or not employee.active
                or not employee.is_delivery_driver
            ):
                raise UserError(
                    _("Select an active employee marked as a Delivery Driver.")
                )

            vals.setdefault(
                "delivery_assigned_date",
                fields.Datetime.now(),
            )
            vals.setdefault("delivery_status", "assigned")

        elif "delivery_employee_id" in vals:
            vals.setdefault("delivery_status", "pending")
            vals.setdefault("delivery_assigned_date", False)

        if vals.get("delivery_status") == "delivered":
            vals.setdefault("delivery_date", fields.Datetime.now())
        elif "delivery_status" in vals:
            vals.setdefault("delivery_date", False)

        return super().write(vals)

    # =====================================================
    # DELIVERY ACTIONS
    # =====================================================

    def action_open_delivery_driver_wizard(self):
        self.ensure_one()

        if not self.is_delivery_order:
            raise UserError(_("This is not a delivery order."))

        if self.delivery_status in ("delivered", "cancelled"):
            raise UserError(
                _("A completed or cancelled order cannot be reassigned.")
            )

        view = self.env.ref(
            "pos_delivery_driver.view_pos_delivery_driver_assign_wizard_form"
        )

        wizard = self.env["pos.delivery.driver.assign.wizard"].sudo().create({
            "pos_order_id": self.id,
            "delivery_employee_id": self.delivery_employee_id.id or False,
        })

        return {
            "type": "ir.actions.act_window",
            "name": _("Assign Delivery Driver"),
            "res_model": "pos.delivery.driver.assign.wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "new",
        }

    def action_delivery_start(self):
        for order in self:
            if not order.is_delivery_order:
                raise UserError(_("This is not a delivery order."))

            if not order.delivery_employee_id:
                raise UserError(_("Assign a delivery driver first."))

            if order.delivery_status in ("delivered", "cancelled"):
                raise UserError(_("This order can no longer be started."))

            order.write({"delivery_status": "in_delivery"})

        return True

    def action_delivery_mark_delivered(self):
        for order in self:
            if not order.is_delivery_order:
                raise UserError(_("This is not a delivery order."))

            if not order.delivery_employee_id:
                raise UserError(_("Assign a delivery driver first."))

            if order.delivery_status in ("cancelled", "failed"):
                raise UserError(
                    _("This order cannot be marked as delivered.")
                )

            order.write({"delivery_status": "delivered"})

        return True

    def action_delivery_mark_failed(self):
        self.ensure_one()
        self.sudo().write({
            "delivery_status": "failed",
        })
        return True

    def action_delivery_record_collection(self):
        for order in self:
            if not order.is_delivery_order:
                raise UserError(_("This is not a delivery order."))

            if order.delivery_collected:
                raise UserError(
                    _("Collection has already been confirmed.")
                )

            if order.delivery_collected_amount <= 0:
                raise UserError(_("Enter the collected amount first."))

            if order.delivery_collected_amount > order.amount_total:
                raise UserError(
                    _("Collected amount cannot exceed the order total.")
                )

            order.write({"delivery_collected": True})

        return True

    def action_register_payment(self):
        self.ensure_one()

        invoice = self.account_move

        if not invoice:
            raise UserError(
                _("There is no invoice linked to this POS order.")
            )

        if invoice.state != "posted":
            raise UserError(
                _("You can only register payment for a posted invoice.")
            )

        if invoice.payment_state == "paid":
            raise UserError(
                _("This invoice is already fully paid.")
            )

        return invoice.action_register_payment()

    def action_view_delivery_payments(self):
        self.ensure_one()

        return {
            "type": "ir.actions.act_window",
            "name": _("POS Payments"),
            "res_model": "pos.payment",
            "view_mode": "list,form",
            "domain": [("pos_order_id", "=", self.id)],
            "target": "current",
        }

    def action_view_delivery_location(self):
        self.ensure_one()

        if not self.delivery_location_url:
            raise UserError(
                _("No GPS coordinates are available for this customer.")
            )

        return {
            "type": "ir.actions.act_url",
            "url": self.delivery_location_url,
            "target": "new",
        }
