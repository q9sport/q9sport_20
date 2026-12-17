# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


DELIVERY_PRODUCT_ID = 38
DELIVERY_PRODUCT_BARCODE = "10002"

CASH_COLLECTION_ACCOUNT_ID = 1769
VISA_COLLECTION_ACCOUNT_ID = 1664

PAYMENT_JOURNAL_ANALYTIC_MAPPING = {
    65: 2,
    67: 3,
    68: 5,
    69: 6,
}


# =============================================================
# HR EMPLOYEE
# =============================================================

class HrEmployee(models.Model):
    _inherit = "hr.employee"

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

    pos_order_ids = fields.Many2many(
        comodel_name="pos.order",
        compute="_compute_pos_order_ids",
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

    @api.depends("pos_config_id")
    def _compute_pos_order_ids(self):
        PosOrder = self.env["pos.order"]

        for employee in self:
            if employee.pos_config_id:
                employee.pos_order_ids = PosOrder.search([
                    ("config_id", "=", employee.pos_config_id.id),
                ])
            else:
                employee.pos_order_ids = PosOrder.browse()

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
            employee.pos_paid_order_count = len(valid_orders)

            employee.pos_cancelled_order_count = len(
                orders.filtered(lambda order: order.state == "cancel")
            )

            employee.pos_sales_total = sum(
                valid_orders.mapped("amount_total")
            )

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

    def _get_pos_sales_action(self, title, extra_domain=None):
        self.ensure_one()

        domain = [
            (
                "config_id",
                "=",
                self.pos_config_id.id if self.pos_config_id else False,
            ),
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
            "context": {"group_by": ["config_id"]},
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


# =============================================================
# POS ORDER
# =============================================================

class PosOrder(models.Model):
    _inherit = "pos.order"

    @api.model
    def _load_pos_data_fields(self, config_id):
        fields_list = list(super()._load_pos_data_fields(config_id))

        optional_zone_fields = (
            "delivery_zone_no",
            "delivery_zone_number",
            "delivery_zone_name",
            "delivery_zone_id",
            "zone_no",
            "zone_name",
            "zone_id",
            "zone",
        )

        for field_name in optional_zone_fields:
            if field_name in self._fields and field_name not in fields_list:
                fields_list.append(field_name)

        return fields_list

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

    # =========================================================
    # INVOICE PAYMENT DETAILS
    # =========================================================

    invoice_payment_method = fields.Char(
        string="Invoice Payment Method",
        compute="_compute_invoice_payment_details",
    )

    invoice_payment_details = fields.Char(
        string="Invoice Payment Details",
        compute="_compute_invoice_payment_details",
    )

    invoice_payment_cash_amount = fields.Monetary(
        string="Invoice Cash Paid",
        currency_field="currency_id",
        compute="_compute_invoice_payment_details",
    )

    invoice_payment_visa_amount = fields.Monetary(
        string="Invoice Visa Paid",
        currency_field="currency_id",
        compute="_compute_invoice_payment_details",
    )

    invoice_split_cash_amount = fields.Monetary(
        string="Invoice Split Cash Amount",
        currency_field="currency_id",
        related="invoice_payment_cash_amount",
        readonly=True,
    )

    invoice_split_visa_amount = fields.Monetary(
        string="Invoice Split Visa Amount",
        currency_field="currency_id",
        related="invoice_payment_visa_amount",
        readonly=True,
    )

    delivery_details_visible = fields.Boolean(
        string="Delivery Details Visible",
        default=False,
        copy=False,
    )

    delivery_cancel_refund_order_id = fields.Many2one(
        "pos.order",
        string="Cancellation Refund Order",
        readonly=True,
        copy=False,
        ondelete="restrict",
    )

    delivery_cancelled_at = fields.Datetime(
        string="Delivery Cancelled At",
        readonly=True,
        copy=False,
    )

    delivery_cancelled_by = fields.Many2one(
        "res.users",
        string="Delivery Cancelled By",
        readonly=True,
        copy=False,
    )

    # =========================================================
    # INVOICE PAYMENT COMPUTE
    # =========================================================

    @api.depends(
        "account_move",
        "account_move.line_ids",
        "account_move.payment_state",
    )
    def _compute_invoice_payment_details(self):
        method_labels = {
            "cash": "Cash",
            "visa": "Visa",
            "dibsy": "Dibsy",
            "fawrn": "Fawran",
            "split": "Split",
        }

        account_method_fallback = {
            1769: "Cash",
            1664: "Visa",
            1789: "Dibsy",
            1790: "Fawran",
        }

        for order in self:
            order.invoice_payment_method = False
            order.invoice_payment_details = False
            order.invoice_payment_cash_amount = 0.0
            order.invoice_payment_visa_amount = 0.0

            invoice = order.account_move

            if not invoice or invoice.state != "posted":
                continue

            payments = invoice._get_reconciled_payments()

            if not payments:
                continue

            method_totals = {}
            cash_total = 0.0
            visa_total = 0.0

            for payment in payments:
                if payment.is_split_collection:
                    cash_amount = payment.split_cash_amount or 0.0
                    visa_amount = payment.split_visa_amount or 0.0

                    if not payment.currency_id.is_zero(cash_amount):
                        method_totals["Cash"] = (
                            method_totals.get("Cash", 0.0) + cash_amount
                        )
                        cash_total += cash_amount

                    if not payment.currency_id.is_zero(visa_amount):
                        method_totals["Visa"] = (
                            method_totals.get("Visa", 0.0) + visa_amount
                        )
                        visa_total += visa_amount

                    continue

                method_type = payment.payment_method_type
                method_name = method_labels.get(method_type)

                if not method_name and payment.collection_account_id:
                    method_name = account_method_fallback.get(
                        payment.collection_account_id.id
                    )

                if not method_name:
                    method_name = (
                        payment.collection_account_id.display_name
                        if payment.collection_account_id
                        else payment.journal_id.display_name or "Other"
                    )

                amount = abs(payment.amount or 0.0)

                method_totals[method_name] = (
                    method_totals.get(method_name, 0.0) + amount
                )

                if method_name == "Cash":
                    cash_total += amount
                elif method_name == "Visa":
                    visa_total += amount

            order.invoice_payment_method = ", ".join(
                sorted(method_totals.keys())
            )

            order.invoice_payment_details = " | ".join(
                "%s: %s" % (
                    method,
                    order.currency_id.format(amount),
                )
                for method, amount in sorted(method_totals.items())
            )

            order.invoice_payment_cash_amount = cash_total
            order.invoice_payment_visa_amount = visa_total

    # =========================================================
    # DELIVERY COMPUTES
    # =========================================================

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
        "is_refund",
    )
    def _compute_is_delivery_order(self):
        for order in self:
            order.is_delivery_order = not order.is_refund and any(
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

    # =========================================================
    # DELIVERY EMPLOYEES
    # =========================================================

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

            employee = (
                self.env["hr.employee"].sudo().browse(driver_id).exists()
            )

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

    @api.model
    def _order_fields(self, ui_order):
        result = super()._order_fields(ui_order)

        driver_id = ui_order.get("delivery_employee_id") or False

        result.update({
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

    @api.constrains("delivery_employee_id")
    def _check_delivery_employee(self):
        for order in self:
            employee = order.delivery_employee_id

            if employee and (
                not employee.active or not employee.is_delivery_driver
            ):
                raise ValidationError(
                    _("The selected employee is not an active delivery driver.")
                )

    def write(self, vals):
        vals = dict(vals)

        if vals.get("delivery_employee_id"):
            employee = (
                self.env["hr.employee"]
                .sudo()
                .browse(vals["delivery_employee_id"])
                .exists()
            )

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

    # =========================================================
    # ASSIGN DRIVER
    # =========================================================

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

        wizard = self.env[
            "pos.delivery.driver.assign.wizard"
        ].sudo().create({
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

    # =========================================================
    # CANCEL DELIVERY ORDER
    # =========================================================

    def action_delivery_cancel_order(self):
        self.ensure_one()
        order = self

        if not order.is_delivery_order:
            raise UserError(_("This is not a delivery order."))

        if order.delivery_status == "cancelled":
            if order.delivery_cancel_refund_order_id:
                return {
                    "type": "ir.actions.act_window",
                    "name": _("Cancellation Refund"),
                    "res_model": "pos.order",
                    "view_mode": "form",
                    "res_id": order.delivery_cancel_refund_order_id.id,
                    "target": "current",
                }
            return True

        if order.state == "cancel":
            order.write({
                "delivery_status": "cancelled",
                "delivery_cancelled_at": fields.Datetime.now(),
                "delivery_cancelled_by": self.env.user.id,
            })
            return True

        if order.delivery_status == "delivered":
            raise UserError(
                _("A delivered order cannot be cancelled from Delivery Management.")
            )

        if (
            order.delivery_collected
            or not order.currency_id.is_zero(
                order.delivery_collected_amount or 0.0
            )
        ):
            raise UserError(
                _("The driver has a recorded collection. Reconcile it before cancelling this order.")
            )

        if order.state == "draft":
            if not order.currency_id.is_zero(order.amount_paid or 0.0):
                raise UserError(
                    _("This draft order contains a recorded payment. Review it before cancelling.")
                )

            if order.account_move:
                raise UserError(
                    _("A draft order unexpectedly has an accounting move. Review it before cancelling.")
                )

            pickings = (
                order.picking_ids
                if "picking_ids" in order._fields
                else self.env["stock.picking"]
            )

            if pickings.filtered(lambda picking: picking.state == "done"):
                raise UserError(
                    _("A completed stock transfer exists. It must be returned through the stock return workflow.")
                )

            open_pickings = pickings.filtered(
                lambda picking: picking.state not in ("cancel", "done")
            )

            if open_pickings:
                open_pickings.action_cancel()

            order.with_context(active_ids=order.ids).cancel_order_from_pos()

            order.write({
                "delivery_status": "cancelled",
                "delivery_cancelled_at": fields.Datetime.now(),
                "delivery_cancelled_by": self.env.user.id,
            })
            return True

        if order.state not in ("paid", "done"):
            raise UserError(
                _("Unsupported POS order status (%s). No cancellation was performed.")
                % order.state
            )

        if not order.partner_id:
            raise UserError(
                _("A customer is required to reverse the COD receivable.")
            )

        if not order.payment_ids:
            raise UserError(
                _("No POS payment method is recorded. The receivable method cannot be identified safely.")
            )

        non_pay_later = order.payment_ids.filtered(
            lambda payment: payment.payment_method_id.type != "pay_later"
        )

        if non_pay_later:
            methods = ", ".join(
                sorted(set(non_pay_later.mapped("payment_method_id.name")))
            )
            raise UserError(
                _("This order contains an actual collection method (%s). Automatic cancellation will not issue a Cash or Visa refund.")
                % methods
            )

        payment_methods = order.payment_ids.mapped("payment_method_id")

        if len(payment_methods) != 1:
            raise UserError(
                _("This COD order uses more than one Pay Later method. Review its payment allocation before cancelling.")
            )

        pay_later_method = payment_methods[0]

        if order.account_move and order.account_move.state != "posted":
            raise UserError(
                _("The linked invoice is not posted. Review it before creating a credit note.")
            )

        if not order.has_refundable_lines:
            raise UserError(
                _("There are no remaining refundable quantities. A refund may already exist.")
            )

        stockable_lines = order.lines.filtered(
            lambda line: line.product_id.is_storable
        )

        if stockable_lines and "picking_ids" not in order._fields:
            raise UserError(
                _("The POS Stock integration (pos_stock) is not installed. Install it before cancelling an order containing stockable products.")
            )

        refund_orders = order._refund()
        refund_order = refund_orders[:1]

        if not refund_order:
            raise UserError(_("Odoo could not create the POS refund order."))

        refund_amount = refund_order.amount_total

        if refund_order.currency_id.compare_amounts(
            refund_amount, 0.0
        ) >= 0:
            raise UserError(
                _("The generated refund is not negative. No cancellation was posted.")
            )

        refund_order.add_payment({
            "name": pay_later_method.name,
            "pos_order_id": refund_order.id,
            "amount": refund_amount,
            "payment_date": fields.Datetime.now(),
            "payment_method_id": pay_later_method.id,
        })

        refund_order.action_pos_order_paid()
        refund_order._set_product_qty_available()
        refund_order._compute_total_cost_in_real_time()

        if refund_order.to_invoice:
            refund_order._generate_order_invoice()

        order.write({
            "delivery_status": "cancelled",
            "delivery_cancel_refund_order_id": refund_order.id,
            "delivery_cancelled_at": fields.Datetime.now(),
            "delivery_cancelled_by": self.env.user.id,
        })

        order.message_post(
            body=_("Delivery cancelled through POS refund workflow. Refund POS Order: %s")
            % refund_order.display_name
        )

        return {
            "type": "ir.actions.act_window",
            "name": _("POS Cancellation Refund"),
            "res_model": "pos.order",
            "view_mode": "form",
            "res_id": refund_order.id,
            "target": "current",
        }

    # =========================================================
    # DELIVERY ACTIONS
    # =========================================================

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
                raise UserError(
                    _("Enter the collected amount first.")
                )

            if order.delivery_collected_amount > order.amount_total:
                raise UserError(
                    _("Collected amount cannot exceed the order total.")
                )

            order.write({"delivery_collected": True})

        return True

    # =========================================================
    # INVOICE PAYMENT
    # =========================================================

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


# =============================================================
# DELIVERY DRIVER ASSIGN WIZARD
# =============================================================

class PosDeliveryDriverAssignWizard(models.TransientModel):
    _name = "pos.delivery.driver.assign.wizard"
    _description = "Assign POS Delivery Driver"

    pos_order_id = fields.Many2one(
        "pos.order",
        string="Delivery Order",
        required=True,
        readonly=True,
    )

    delivery_employee_id = fields.Many2one(
        "hr.employee",
        string="Delivery Driver",
        required=True,
        domain=[
            ("active", "=", True),
            ("is_delivery_driver", "=", True),
        ],
        default=lambda self: self.env["pos.order"].browse(
            self.env.context.get("default_pos_order_id")
        ).delivery_employee_id.id,
    )

    def action_assign_driver(self):
        self.ensure_one()

        order = self.pos_order_id.sudo().exists()
        driver = self.delivery_employee_id.sudo()

        if not order or not order.is_delivery_order:
            raise UserError(
                _("The delivery order could not be found.")
            )

        if order.delivery_status in ("delivered", "cancelled"):
            raise UserError(
                _("A completed or cancelled order cannot be reassigned.")
            )

        if not driver or not driver.active or not driver.is_delivery_driver:
            raise UserError(
                _("Select an active employee marked as a Delivery Driver.")
            )

        order.write({
            "delivery_employee_id": driver.id
        })

        return {"type": "ir.actions.act_window_close"}


# =============================================================
# DELIVERY FAILURE WIZARD
# =============================================================

class PosDeliveryFailureWizard(models.TransientModel):
    _name = "pos.delivery.failure.wizard"
    _description = "POS Delivery Failure Reason"

    pos_order_id = fields.Many2one(
        "pos.order",
        string="Delivery Order",
        required=True,
        readonly=True,
    )

    failure_reason = fields.Text(
        string="Failure Reason",
        required=False,
    )

    def action_confirm_failure(self):
        self.ensure_one()

        reason = (self.failure_reason or "").strip()

        if not reason:
            raise UserError(
                _("Please enter the delivery failure reason.")
            )

        order = self.pos_order_id.sudo()

        order.write({
            "delivery_status": "failed",
            "delivery_failure_reason": reason,
        })

        return {"type": "ir.actions.act_window_close"}


# =============================================================
# PAYMENT REGISTER
# =============================================================

class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    payment_method_type = fields.Selection(
        selection=[
            ("cash", "Cash"),
            ("visa", "Visa"),
            ("dibsy", "Dibsy"),
            ("fawrn", "Fawran - Mr. Sherif"),
            ("split", "VISA-CASH Payment"),
        ],
        string="Payment Method",
        default=False,
    )

    collection_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Collection Account",
        compute="_compute_collection_account_id",
        readonly=True,
        check_company=True,
    )

    split_cash_amount = fields.Monetary(
        string="Cash Amount",
        currency_field="currency_id",
        default=0.0,
    )

    split_visa_amount = fields.Monetary(
        string="Visa Amount",
        currency_field="currency_id",
        default=0.0,
    )

    def _get_collection_account_mapping(self):
        return {
            "cash": 1769,
            "visa": 1664,
            "dibsy": 1789,
            "fawrn": 1790,
        }

    @api.depends(
        "payment_method_type",
        "journal_id",
        "payment_method_line_id",
    )
    def _compute_collection_account_id(self):
        Account = self.env["account.account"]

        for wizard in self:
            account = False

            if wizard.payment_method_type == "split":
                wizard.collection_account_id = False
                continue

            if wizard.payment_method_type:
                account_id = wizard._get_collection_account_mapping().get(
                    wizard.payment_method_type
                )

                if account_id:
                    account = Account.browse(account_id).exists()

                    if account and wizard.company_id not in account.company_ids:
                        account = False

            else:
                payment_method_line = wizard.payment_method_line_id

                if payment_method_line:
                    account = payment_method_line.payment_account_id

                if not account and wizard.journal_id:
                    account = wizard.journal_id.default_account_id

            wizard.collection_account_id = account

    @api.onchange("payment_method_type")
    def _onchange_payment_method_type(self):
        for wizard in self:
            if wizard.payment_method_type == "split":
                wizard.split_cash_amount = wizard.amount
                wizard.split_visa_amount = 0.0
                wizard.collection_account_id = False
                continue

            wizard.split_cash_amount = 0.0
            wizard.split_visa_amount = 0.0

            account_id = wizard._get_collection_account_mapping().get(
                wizard.payment_method_type
            )

            if account_id:
                account = (
                    self.env["account.account"]
                    .browse(account_id)
                    .exists()
                )

                if not account:
                    return {
                        "warning": {
                            "title": _("Invalid Collection Account"),
                            "message": _(
                                "The configured collection account does not exist."
                            ),
                        }
                    }

                if wizard.company_id not in account.company_ids:
                    return {
                        "warning": {
                            "title": _("Invalid Company"),
                            "message": _(
                                "The selected collection account does not belong "
                                "to the current company."
                            ),
                        }
                    }

                wizard.collection_account_id = account

    def _validate_split_payment(self):
        self.ensure_one()

        if self.payment_method_type != "split":
            return

        currency = self.currency_id
        cash_amount = self.split_cash_amount or 0.0
        visa_amount = self.split_visa_amount or 0.0
        total = self.amount or 0.0

        if cash_amount < 0 or visa_amount < 0:
            raise UserError(
                _("Cash and Visa amounts cannot be negative.")
            )

        if currency.is_zero(cash_amount + visa_amount):
            raise UserError(
                _("Enter a Cash Amount or a Visa Amount for the split payment.")
            )

        if not currency.is_zero((cash_amount + visa_amount) - total):
            raise UserError(
                _("Cash Amount plus Visa Amount must equal the payment amount.")
            )

        batches = self._get_batches()

        if (
            not self.can_edit_wizard
            or len(batches) != 1
            or (
                len(batches[0]["lines"]) != 1
                and not self.group_payment
            )
        ):
            raise UserError(
                _(
                    "VISA-CASH Payment can only be used when Odoo creates "
                    "one payment for the selected invoice lines. Select one "
                    "invoice/payment batch or enable grouped payment."
                )
            )

        Account = self.env["account.account"]

        for account_id, label in (
            (CASH_COLLECTION_ACCOUNT_ID, _("Cash")),
            (VISA_COLLECTION_ACCOUNT_ID, _("Visa")),
        ):
            account = Account.browse(account_id).exists()

            if not account:
                raise UserError(
                    _(
                        "%(method)s collection account (ID %(account)s) "
                        "does not exist.",
                        method=label,
                        account=account_id,
                    )
                )

            if self.company_id not in account.company_ids:
                raise UserError(
                    _(
                        "%(method)s collection account does not belong "
                        "to the current company.",
                        method=label,
                    )
                )

    def _get_split_payment_vals(self):
        if self.payment_method_type != "split":
            return {}

        return {
            "is_split_collection": True,
            "split_cash_amount": self.split_cash_amount,
            "split_visa_amount": self.split_visa_amount,
        }

    def _create_payment_vals_from_wizard(self, batch_result):
        if self.payment_method_type == "split":
            self._validate_split_payment()

        vals = super()._create_payment_vals_from_wizard(batch_result)

        if self.payment_method_type:
            vals["payment_method_type"] = self.payment_method_type

        if self.payment_method_type == "split":
            vals.update(self._get_split_payment_vals())

        elif self.collection_account_id:
            vals["collection_account_id"] = self.collection_account_id.id

        return vals

    def _create_payment_vals_from_batch(self, batch_result):
        if self.payment_method_type == "split":
            self._validate_split_payment()

        vals = super()._create_payment_vals_from_batch(batch_result)

        if self.payment_method_type:
            vals["payment_method_type"] = self.payment_method_type

        if self.payment_method_type == "split":
            vals.update(self._get_split_payment_vals())

        elif self.collection_account_id:
            vals["collection_account_id"] = self.collection_account_id.id

        return vals

    # =========================================================
    # Q9SPORT REAL-TIME DELIVERY INVOICE SYNC
    # =========================================================

    def _create_payments(self):
        self.ensure_one()
        self._validate_split_payment()

        # Create payments first.
        # No notification is sent if payment creation fails.
        payments = super()._create_payments()

        invoices = self.env["account.move"]

        # Get invoices reconciled with the created payments.
        if (
            payments
            and "reconciled_invoice_ids" in payments._fields
        ):
            invoices |= payments.mapped("reconciled_invoice_ids")

        # Fallback to active invoice records in the wizard context.
        if (
            self.env.context.get("active_model") == "account.move"
            and self.env.context.get("active_ids")
        ):
            invoices |= self.env["account.move"].browse(
                self.env.context["active_ids"]
            ).exists()

        if invoices:
            PosOrder = self.env["pos.order"].sudo()

            orders = PosOrder.search([
                ("account_move", "in", invoices.ids),
                ("is_delivery_order", "=", True),
            ])

            notified_partners = self.env["res.partner"]

            for order in orders:
                session = order.session_id

                if not session or not session.user_id:
                    continue

                partner = session.user_id.partner_id

                if not partner or partner in notified_partners:
                    continue

                self.env["bus.bus"]._sendone(
                    partner,
                    "q9_delivery_invoice_payment_updated",
                    {
                        "order_id": order.id,
                        "invoice_id": order.account_move.id,
                        "payment_state": order.account_move.payment_state,
                        "delivery_status": order.delivery_status,
                    },
                )

                notified_partners |= partner

        return payments


# =============================================================
# ACCOUNT PAYMENT
# =============================================================

class AccountPayment(models.Model):
    _inherit = "account.payment"

    payment_method_type = fields.Selection(
        selection=[
            ("cash", "Cash"),
            ("visa", "Visa"),
            ("dibsy", "Dibsy"),
            ("fawrn", "Fawran"),
            ("split", "VISA-CASH Payment"),
        ],
        string="Payment Method Type",
        copy=False,
        readonly=True,
    )

    collection_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Collection Account",
        check_company=True,
        copy=False,
    )

    is_split_collection = fields.Boolean(
        string="Split Cash and Visa Collection",
        default=False,
        copy=False,
    )

    split_cash_amount = fields.Monetary(
        string="Cash Amount",
        currency_field="currency_id",
        default=0.0,
        copy=False,
    )

    split_visa_amount = fields.Monetary(
        string="Visa Amount",
        currency_field="currency_id",
        default=0.0,
        copy=False,
    )

    # ---------------------------------------------------------
    # ANALYTIC ACCOUNT BY JOURNAL
    # ---------------------------------------------------------

    def _get_journal_analytic_distribution(self):
        self.ensure_one()

        analytic_account_id = PAYMENT_JOURNAL_ANALYTIC_MAPPING.get(
            self.journal_id.id
        )

        if not analytic_account_id:
            return {}

        analytic_account = self.env[
            "account.analytic.account"
        ].browse(analytic_account_id).exists()

        if not analytic_account:
            raise UserError(
                _(
                    "The analytic account with ID %(account_id)s configured "
                    "for journal %(journal_id)s does not exist.",
                    account_id=analytic_account_id,
                    journal_id=self.journal_id.id,
                )
            )

        if (
            analytic_account.company_id
            and analytic_account.company_id != self.company_id
        ):
            raise UserError(
                _(
                    "The analytic account %(account)s does not belong "
                    "to the payment company.",
                    account=analytic_account.display_name,
                )
            )

        return {
            str(analytic_account.id): 100.0,
        }

    # ---------------------------------------------------------
    # LIQUIDITY ACCOUNTS
    # ---------------------------------------------------------

    def _get_valid_liquidity_accounts(self):
        accounts = super()._get_valid_liquidity_accounts()
        self.ensure_one()

        if self.collection_account_id:
            accounts |= self.collection_account_id

        if self.is_split_collection:
            split_accounts = self.env["account.account"].browse([
                CASH_COLLECTION_ACCOUNT_ID,
                VISA_COLLECTION_ACCOUNT_ID,
            ]).exists()

            split_accounts = split_accounts.filtered(
                lambda account: self.company_id in account.company_ids
            )

            accounts |= split_accounts

        return accounts

    # ---------------------------------------------------------
    # SPLIT PAYMENT LIQUIDITY LINES
    # ---------------------------------------------------------

    def _prepare_move_liquidity_lines(self, default_values):
        self.ensure_one()

        normal_lines = super()._prepare_move_liquidity_lines(
            default_values
        )

        if not self.is_split_collection:
            return normal_lines

        cash_amount = self.split_cash_amount or 0.0
        visa_amount = self.split_visa_amount or 0.0
        total_amount = self.amount or 0.0

        if not self.currency_id.is_zero(
            cash_amount + visa_amount - total_amount
        ):
            raise UserError(
                _("Cash Amount plus Visa Amount must equal the payment amount.")
            )

        if not normal_lines:
            raise UserError(
                _("Odoo did not prepare a liquidity line.")
            )

        template = normal_lines[0]
        sign = 1.0 if self.payment_type == "inbound" else -1.0

        cash_amount_currency = sign * cash_amount

        visa_amount_currency = (
            default_values["amount_currency"] - cash_amount_currency
        )

        cash_balance = self.currency_id._convert(
            cash_amount_currency,
            self.company_id.currency_id,
            self.company_id,
            self.date,
        )

        visa_balance = default_values["balance"] - cash_balance

        analytic_distribution = self._get_journal_analytic_distribution()

        result = []

        if not self.currency_id.is_zero(cash_amount):
            cash_line = dict(template)

            cash_line.update({
                "account_id": CASH_COLLECTION_ACCOUNT_ID,
                "amount_currency": cash_amount_currency,
                "balance": cash_balance,
            })

            if analytic_distribution:
                cash_line["analytic_distribution"] = analytic_distribution

            result.append(cash_line)

        if not self.currency_id.is_zero(visa_amount):
            visa_line = dict(template)

            visa_line.update({
                "account_id": VISA_COLLECTION_ACCOUNT_ID,
                "amount_currency": visa_amount_currency,
                "balance": visa_balance,
            })

            if analytic_distribution:
                visa_line["analytic_distribution"] = analytic_distribution

            result.append(visa_line)

        if not result:
            raise UserError(
                _("The split payment amounts cannot both be zero.")
            )

        return result

    # ---------------------------------------------------------
    # NORMAL PAYMENT MOVE LINES + ANALYTIC DISTRIBUTION
    # ---------------------------------------------------------

    def _prepare_move_line_default_vals(
        self,
        write_off_line_vals=None,
        force_balance=None,
    ):
        self.ensure_one()

        line_vals_list = super()._prepare_move_line_default_vals(
            write_off_line_vals=write_off_line_vals,
            force_balance=force_balance,
        )

        if self.is_split_collection:
            return line_vals_list

        original_liquidity_account = (
            self.outstanding_account_id
            or self.journal_id.default_account_id
        )

        analytic_distribution = self._get_journal_analytic_distribution()

        if original_liquidity_account:
            for line_vals in line_vals_list:
                if (
                    line_vals.get("account_id")
                    == original_liquidity_account.id
                ):
                    if self.collection_account_id:
                        line_vals["account_id"] = (
                            self.collection_account_id.id
                        )

                    if analytic_distribution:
                        line_vals["analytic_distribution"] = (
                            analytic_distribution
                        )

                    break

        return line_vals_list
